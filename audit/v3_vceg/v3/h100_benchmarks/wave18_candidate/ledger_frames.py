"""Two controlled readers for a single owner's balance and priced transactions.

The request grammar consumes the entire question in one match. The event
reader locates the question first, splits the narrative into transactions
and checks each actor and unit before binding any occurrence. It neither
calls the request reader nor consults a declarative expression.
"""
from fractions import Fraction
import re


# Two or three changes to one stock. Each entry describes the direction in
# narrative order. Separate occurrences remain separate even at equal value.
_FLOW = ("first_flow", "second_flow", "third_flow")
FORMS = {}
for _kind in ("cash", "stock"):
    for _signs in ("pp", "pm", "mp", "mm", "ppp", "ppm", "pmp", "pmm", "mpp", "mpm", "mmp", "mmm"):
        _form = "opening" + "".join((" + " if s == "p" else " - ") + v
                                   for s, v in zip(_signs, _FLOW))
        _alt = {"pp": "opening + (first_flow + second_flow)",
                "pm": "opening + (first_flow - second_flow)",
                "mp": "opening - (first_flow - second_flow)",
                "mm": "opening - (first_flow + second_flow)"}.get(_signs)
        FORMS[f"ledger_{_kind}_{_signs}"] = (_form, _alt) if _alt else (_form,)

FORMS.update({
    "ledger_purchase": ("opening - item_count * unit_price",),
    "ledger_sale": ("opening + item_count * unit_price",),
    "ledger_change": ("tender - item_count * unit_price",),
    "ledger_total": ("item_count * unit_price + single_price",),
})


def valid(family, facts):
    """All intervened states must exist, including the one before a later deposit."""
    if family not in FORMS or any(x <= 0 for x in facts.values()):
        return False
    for k, x in facts.items():
        scale = 1 if family.startswith("ledger_stock_") or k == "item_count" else 100
        if (Fraction(x) * scale).denominator != 1:
            return False
    if "item_count" in facts:
        if family in ("ledger_purchase", "ledger_change"):
            funds = facts["opening" if family == "ledger_purchase" else "tender"]
            return funds >= facts["item_count"] * facts["unit_price"]
        return True
    stock = facts["opening"]
    for s, role in zip(family.split("_")[-1], _FLOW):
        stock += facts[role] if s == "p" else -facts[role]
        if stock < 0:
            return False
    return True


def cues(Cue):
    out = {}
    for family in FORMS:
        if family.startswith(("ledger_stock_", "ledger_cash_")):
            signs = family.split("_")[-1]
            money = family.startswith("ledger_cash_")
            label = "amount of money" if money else "number of items"
            expr = "opening + first_flow" if signs[0] == "p" else "opening - first_flow"
            wrong = "opening - first_flow" if signs[0] == "p" else "opening + first_flow"
            remaining = "d" + "".join((" + " if s == "p" else " - ") + v
                                       for s, v in zip(signs[1:], _FLOW[1:]))
            out[family] = Cue("first_balance", expr, remaining, wrong, "USD" if money else "items",
                "the starting " + label,
                "How does the first change affect the starting " + label + "?",
                "Which operation gives the " + label + " after the first change?")
        else:
            action = "sale" if family == "ledger_sale" else "purchase"
            out[family] = Cue("unit_value", "item_count * unit_price",
                {"ledger_purchase": "opening - d", "ledger_sale": "opening + d",
                 "ledger_change": "tender - d", "ledger_total": "d + single_price"}[family],
                "unit_price", "USD", "the price per item",
                "Which quantity goes with the unit price to find the value of that " + action + "?",
                "How would you use the price per item to find the subtotal for that group?")
    return out


# Count objects are open-class plural words. Exclude dimensional measures
# from the integer stock interpretation even if their spelling is plural.
_GOODS = (r"(?!(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
          r"dollars?|cents?|pounds?|ounces?|(?:kilo)?grams?|(?:milli)?liters?)\b)[a-z]{2,31}s")
_SINGLE = r"(?:an? [a-z]{2,32})"
_EXPENSE = r"(?:an? )?[a-z]{2,32}"
_COUNT = r"[1-9][0-9]{0,7}"
_USD = r"\$(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d{0,7})(?:\.\d{1,2})?"
_ACTOR = r"(?P<owner>[A-Z][a-z]{1,30})"
_SAME = r"(?:(?P=owner)|he|she)"
_BEGIN = r"(?:had|has|started with|starts with|began with|originally had)"
_BOUNDARY = r"(?:\. +(?:then,? +)?"+_SAME+r" +(?:then +)?|,? +(?:and +(?:then +)?|then +)(?:"+_SAME+r" +)?)"


def _single_owner(owner, source):
    return (re.fullmatch(r"[A-Z][a-z]{1,30}", owner) and
            owner.lower() not in {"he", "she", "it", "one", "they", "we", "you", "there", "then"} and
            len(set(re.findall(r"\b(?:he|she)\b", source.lower()))) <= 1)


def request_frame(stem, request):
    text = stem.strip()
    prefix = _ACTOR + " " + _BEGIN + " "
    final_cash = (r"(?P<query>How much(?: money)? (?:does " + _SAME +
                  r" (?:have (?:left|remaining|now|in total)|still have)|is (?:left|remaining))\?)")
    final_stock = (r"(?P<query>How many (?P=goods) (?:does " + _SAME +
                   r" have(?: left| remaining| now| in total)?|are (?:left|remaining))\?)")
    for cash in (True, False):
        start = _USD if cash else _COUNT + r" (?P<goods>" + _GOODS + ")"
        change = ((r"(?:earned|earns|received|receives|won|spent|spends|paid|lost) " +
                  _USD + r"(?: (?:on|for) " + _EXPENSE + ")?") if cash else
                  (r"(?:received|bought|buys|found|sold|sells|gave away|used|lost) " +
                   _COUNT + r" (?:more )?(?P=goods)"))
        pattern = (prefix + start + _BOUNDARY + "(?P<f1>" + change + ")" +
                   _BOUNDARY + "(?P<f2>" + change + ")(?:" + _BOUNDARY + "(?P<f3>" +
                   change + r"))?\. +" + (final_cash if cash else final_stock))
        m = re.fullmatch(pattern, text, re.I)
        if not m or not _single_owner(m["owner"], text):
            continue
        entries = [m["f1"], m["f2"]] + ([m["f3"]] if m["f3"] else [])
        signs = ""
        for movement in entries:
            verb = movement.lower().split()[0]
            if cash and re.search(" (?:on|for) ", movement, re.I) and verb not in ("spent","spends","paid"):
                return None
            signs += "p" if verb in ("earned","earns","received","receives","won","bought","buys","found") else "m"
        kind = "cash" if cash else "stock"
        return request("ledger_" + kind + "_" + signs, "opening " + " ".join(_FLOW[:len(signs)]),
                       re.escape(m["query"]), "balance", m["owner"], "money" if cash else m["goods"].lower(),
                       "USD" if cash else "items", "after transactions", signs,
                       "same owner", "nonnegative balances", domain="rational" if cash else "integer")

    purchase = _COUNT + " " + _GOODS + " (?:at|for) " + _USD + " each"
    m = re.fullmatch(prefix + _USD + _BOUNDARY + r"(?P<verb>bought|sold) " + purchase +
                     r"\. +" + final_cash, text, re.I)
    if m and _single_owner(m["owner"], text):
        trade = "sale" if m["verb"].lower() == "sold" else "purchase"
        return request("ledger_" + trade, "opening item_count unit_price", re.escape(m["query"]),
                       "balance", m["owner"], "money", "USD", "after transaction", trade,
                       "price per item", "same owner", domain="rational")
    m = re.fullmatch(_ACTOR + " bought " + purchase + _BOUNDARY +
                     r"paid with (?:a " + _USD + " bill|" + _USD +
                     r")\. +(?P<query>How much change (?:did|will|should) " + _SAME +
                     r" (?:get|receive)(?: back)?\?)", text, re.I)
    if m and _single_owner(m["owner"], text):
        return request("ledger_change", "item_count unit_price tender", re.escape(m["query"]),
                       "change", m["owner"], "money", "USD", "after payment", "tender less price",
                       "price per item", "same owner", domain="rational")
    m = re.fullmatch(_ACTOR + " bought " + purchase + " and " + _SINGLE + " for " + _USD +
                     r"\. +(?P<query>How much(?: money)? did " + _SAME +
                     r" spend (?:in total|altogether)\?)", text, re.I)
    if m and _single_owner(m["owner"], text):
        return request("ledger_total", "item_count unit_price single_price", re.escape(m["query"]),
                       "total", m["owner"], "money", "USD", "purchase", "total cost",
                       "price per item", "single additional purchase", domain="rational")
    return None


def event_frame(stem, get, act, answer):
    """Parse the request from the tail and simulate individual transaction verbs."""
    parts = re.split(r"\. +(?=how (?:many|much) )", stem.strip(), flags=re.I)
    if len(parts) != 2:
        return None
    body, query = parts
    clauses = re.split(r"\. +|,? +and(?: then)? +|, +then +", body, flags=re.I)
    if not 2 <= len(clauses) <= 4:
        return None
    owner, _, initial = clauses[0].partition(" ")
    if not _single_owner(owner, stem):
        return None
    actor = "(?:" + re.escape(owner) + "|she|he)"
    quoted = re.escape(query)
    moves = []
    for raw in clauses[1:]:
        moves.append(re.sub(r"^(?:then,? )?(?:" + actor + " )?(?:then )?", "", raw, flags=re.I))
    amount = _USD.removeprefix(r"\$")
    def bind(role, match, group, unit):
        # Exact source offset, even for repeated amounts and verbs.
        index = match.start(group)
        return get(role, r"\A[\s\S]{" + str(index) + "}(" + re.escape(match[group]) + ")", unit)

    cash = re.fullmatch("How much(?: money)? (?:is (?:left|remaining)|does " + actor +
                        r" (?:still have|have (?:now|in total|left|remaining)))\?", query, re.I)
    stock = re.fullmatch("How many (" + _GOODS + ") (?:are (?:left|remaining)|does " + actor +
                         r" have(?: now| in total| left| remaining)?)\?", query, re.I)
    first = re.fullmatch(r"(?:has|had|originally had|starts? with|started with|began with) (.+)", initial, re.I)
    money = list(re.finditer(r"\$(" + amount + ")", stem))
    counts = list(re.finditer(r"(?<![\d$.,])(" + _COUNT + r")\b", stem))
    if first and len(moves) >= 2 and (cash or stock):
        obj = "money" if cash else stock[1].lower()
        unit = "USD" if cash else "items"
        measure = _USD if cash else _COUNT + " " + obj
        readings = money if cash else counts
        if not re.fullmatch(measure, first[1], re.I) or len(readings) != len(clauses):
            return None
        signs = ""
        for move in moves:
            if cash:
                income = re.fullmatch(r"(?:won|receives?|received|earned|earns) " + _USD, move, re.I)
                expense = re.fullmatch(r"(?:lost|spent|spends|paid) " + _USD +
                                       "(?: (?:for|on) " + _EXPENSE + ")?", move, re.I)
            else:
                quantity = _COUNT + " (?:more )?" + obj
                income = re.fullmatch(r"(?:bought|received|found|buys) " + quantity, move, re.I)
                expense = re.fullmatch(r"(?:used|sold|lost|gave away|sells) " + quantity, move, re.I)
            if not income and not expense:
                return None
            signs += "p" if income else "m"
        current = bind("opening", readings[0], 1, unit if cash else obj)
        for index, sign in enumerate(signs):
            delta = bind(("first_flow","second_flow","third_flow")[index], readings[index+1], 1,
                         unit if cash else obj)
            current = act("balance_" + str(index+1), "add" if sign == "p" else "sub", current, delta, unit)
        return answer(quoted, "balance", owner, obj, unit, "after transactions", signs,
                      ("same owner", "nonnegative balances"), current, domain="rational" if cash else "integer")
    if len(moves) != 1 or len(money) != 2 or len(counts) != 1:
        return None
    trade = moves[0] if first else initial
    detail = re.fullmatch(r"(bought|sold) " + _COUNT + " (" + _GOODS + ") (?:for|at) " + _USD + " each", trade, re.I)
    if not detail:
        return None
    if first:
        if not cash or not re.fullmatch(_USD, first[1]):
            return None
        op, when, direction = "balance", "after transaction", "sale" if detail[1].lower() == "sold" else "purchase"
        extra, action, other = "opening", "add" if direction == "sale" else "sub", 0
    elif detail[1].lower() != "bought":
        return None
    elif re.fullmatch("paid with (?:" + _USD + "|a " + _USD + " bill)", moves[0], re.I) and re.fullmatch(
            r"How much change (?:should|will|did) " + actor + r" (?:receive|get)(?: back)?\?", query, re.I):
        op, when, direction = "change", "after payment", "tender less price"
        extra, action, other = "tender", "sub", 1
    elif re.fullmatch(_SINGLE + " for " + _USD, moves[0], re.I) and re.fullmatch(
            r"How much(?: money)? did " + actor + r" spend (?:altogether|in total)\?", query, re.I):
        op, when, direction = "total", "purchase", "total cost"
        extra, action, other = "single_price", "add", 1
    else:
        return None
    bind("item_count", counts[0], 1, detail[2].lower())
    bind("unit_price", money[1-other], 1, "USD/" + detail[2].lower())
    bind(extra, money[other], 1, "USD")
    act("subtotal", "mul", "item_count", "unit_price", "USD")
    act("balance", action, extra, "subtotal", "USD")
    assumption = "single additional purchase" if extra == "single_price" else "same owner"
    return answer(quoted, op, owner, "money", "USD", when, direction,
                  ("price per item", assumption), "balance", domain="rational")
