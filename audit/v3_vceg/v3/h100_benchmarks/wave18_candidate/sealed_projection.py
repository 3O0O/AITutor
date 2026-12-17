"""Wire-only serialization and a controlled, reversible *projection* grammar.

This module deliberately has no access to dialogue, solver output or a peer. A
variable name is never a gloss. Even a syntactically valid identifier is replaced
by its canonical coordinate before entering the reverse model.
"""
import ast
import re

from .open_python_wire import CONSTANTS
from .slot_schema import FidelityError


BACK = """OPEN_BACK. Ask one short English question about the requested quantity.
Use only the supplied candidate. For general scope omit the scope entirely:
What is the {target_role} {target_entity} in {target_unit} for {owners}?
For any other scope include its exact words or calendar pN ID. Use natural
English word order. Keep all role, entity and unit words. Expand underscores
to spaces. Copy each owner e ID exactly once, joining owners with " and ".
Omit "for {owners}" if empty. For comparands use "for FIRST minus SECOND"
in their exact order. Never add facts, variables, equations or a solution.
End at the only ? with no period. Use 4-512 characters before ? and at most
96 tokens including EOS."""

OPERATIONS = frozenset("total remaining difference average rate ratio percentage product "
                       "quotient sum balance comparison conversion inverse count other".split())
LOWER_SLOTS = """Use short lowercase snake_case labels (1-4 words, no numbers).
Use the entity asked for, its unit and role.
Put owners, comparands, and scope INSIDE "slots" (never add a top-level "scope" key).
slots.owners lists the e IDs from the input entities map for queried owners
([] only if no person/owner is in the problem or queried). For comparisons
list both and set slots.comparands to [minuend ID, subtrahend ID], otherwise [].
slots.scope must be a non-empty lowercase snake_case word like after_payment,
weekly, daily, or general (never ""; use a pN ID ONLY when pN is a 4-digit
calendar year like 2004). target_unit must be a non-empty lowercase noun
(e.g. dollars, notes, hours, couples, oz).
Omit operation unless it is one of """ + ", ".join(sorted(OPERATIONS)) + "."

_TARGET = ("target_entity", "target_unit", "target_role")
_SLOT = {"owners", "comparands", "scope", "operation"}
_PUBLIC = re.compile(r"p(?:[0-9]|[12][0-9]|3[01])")
_OWNER = re.compile(r"e[0-9a-f]{8}")
_NAME = re.compile(r"[a-zA-Z][a-zA-Z0-9_]{0,39}")
_ALLOWED_OPS = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
_CMP = {ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=", ast.NotEq: "!="}
_ATOM = re.compile(r"[a-z][a-z0-9_]{0,31}")


def reject(detail):
    raise FidelityError("wrong_projection", "F3: " + detail)


def _check(ok, reason):
    if not ok:
        reject(reason)


def _atom(value, *, scope=False):
    _check(type(value) is str and _ATOM.fullmatch(value), "invalid projection atom")
    if scope and _PUBLIC.fullmatch(value):
        return value
    parts = value.split("_")
    _check(len(parts) <= 4 and all(p.isalpha() for p in parts),
           "empty, numeric or oversized projection atom")
    return value


def _slot_packet(slots):
    _check(type(slots) is dict and set(slots) <= _SLOT, "unsealed slots")
    out = {}
    for key in ("owners", "comparands"):
        if key in slots:
            ids = slots[key]
            _check(type(ids) is list and len(ids) <= 8
                   and all(type(x) is str and _OWNER.fullmatch(x) for x in ids)
                   and len(ids) == len(set(ids)), "invalid owner IDs")
            _check(key != "comparands" or len(ids) in (0, 2), "ambiguous comparison")
            out[key] = list(ids)
    if "scope" in slots:
        out["scope"] = _atom(slots["scope"], scope=True)
    if "operation" in slots:
        op = slots["operation"]
        _check(type(op) is str and op in OPERATIONS, "invalid mathematical intent")
        out["operation"] = op
    return out


def _emit(node, names, reads):
    """Render only approved expression ASTs. Never copy expression bytes."""
    if isinstance(node, ast.Name):
        reads.add(node.id)
        if _PUBLIC.fullmatch(node.id):
            return node.id
        _check(node.id in names, "unbound formal input")
        return names[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value in CONSTANTS:
        return str(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_OPS:
        lhs = _emit(node.left, names, reads)
        rhs = _emit(node.right, names, reads)
        return "(" + lhs + _ALLOWED_OPS[type(node.op)] + rhs + ")"
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        return ("+" if isinstance(node.op, ast.UAdd) else "-") + _emit(node.operand, names, reads)
    reject("unsealed expression")


def _variable(name):
    _check(type(name) is str and _NAME.fullmatch(name) and "__" not in name
           and not re.fullmatch(r"p\d+", name), "invalid coordinate")


def _text(text):
    _check(type(text) is str and 0 < len(text) <= 256 and text.isascii()
           and text.isprintable() and "#" not in text, "unsealed relation")
    return text.strip()


def _parse(text):
    try:
        node = ast.parse(_text(text), mode="eval").body
    except SyntaxError:
        reject("invalid formal expression")
    _check(sum(1 for _ in ast.walk(node)) <= 48, "oversized relation")
    return node


def back_packet(wire):
    """The entire allowlist. Absence stays absence, including missing W1 slots."""
    from .cross_paradigm_align import triangular_wire

    required = {"equations", "requested", "constraints"}
    _check(type(wire) is dict and required <= set(wire)
           and set(wire) <= required | set(_TARGET) | {"slots", "unknowns"},
           "unsealed candidate fields")
    # This sealed interface knows only the public coordinate alphabet.
    # Equations verifies the actual bound IDs before any generation.
    if "unknowns" in wire:
        try:
            wire = triangular_wire(wire, ("p" + str(i) for i in range(32)))
        except (ValueError, SyntaxError) as exc:
            reject(str(exc))
    eqs, clauses, requested = wire["equations"], wire["constraints"], wire["requested"]
    _check(type(eqs) is list and 1 <= len(eqs) <= 20 and type(clauses) is list
           and len(clauses) <= 16, "relation budget")
    _variable(requested)
    packet = {k: _atom(wire[k]) for k in _TARGET if k in wire}
    if "slots" in wire:
        packet.update(_slot_packet(wire["slots"]))
    names = {}
    affine = "unknowns" in wire
    if affine:
        unknowns = wire["unknowns"]
        names = {name: "v" + str(i) for i, name in enumerate(sorted(unknowns))}
        packet["unknowns"] = {names[k]: unknowns[k] for k in names}
    edges, relations = {}, []
    for eq in eqs:
        pair = re.split(r"(?<![<>=!])==?(?!=)", _text(eq))
        _check(len(pair) == 2, "expected one equation")
        left, right = (part.strip() for part in pair)
        reads = set()
        rhs = _emit(_parse(right), names, reads)
        if affine:
            lhs = _emit(_parse(left), names, reads)
            variables = reads.intersection(names)
            _check(variables, "no live relation")
            for name in variables:
                edges.setdefault(name, set()).update(variables)
        else:
            _variable(left)
            _check(left not in names, "duplicate variable")
            lhs = names[left] = "v" + str(len(names))
            edges[left] = reads
        relations.append(lhs + "=" + rhs)
    _check(requested in names, "unknown requested coordinate")
    live = {requested}
    for _ in names:
        for name in tuple(live):
            live.update(edges.get(name, ()))
    _check(set(names) <= live and set(edges) == set(names), "dead formal variable")
    constraints = []
    for clause in clauses:
        test = _parse(clause)
        _check(isinstance(test, ast.Compare) and len(test.ops) == 1 and type(test.ops[0]) in _CMP,
               "unsealed constraint")
        uses = set()
        lhs = _emit(test.left, names, uses)
        rhs = _emit(test.comparators[0], names, uses)
        _check(uses, "ground assertion")
        constraints.append(lhs + _CMP[type(test.ops[0])] + rhs)
    return dict(packet, equations=relations, requested=names[requested], constraints=constraints)


def validate_back(text, finish_reason, count):
    """Use the raw completion, including physical EOS in the token budget."""
    _check(finish_reason == "eos" and type(count) is int and 1 <= count <= 96,
           "back termination or token budget")
    return validate_shape(text)


def validate_shape(text):
    _check(type(text) is str and text.isprintable() and text == text.strip()
           and re.fullmatch(r"[^?!。！？]{4,512}\?", text)
           and text[-2] != "." and not text[-2].isspace()
           and not re.search(r"\.\s+[A-Z][a-z]+ ", text), "invalid question")
    return text


def _words(atom):
    return atom.replace("_", " ")


def projection_question(wire):
    """Reference renderer for offline positive controls. Never used for generation."""
    packet = back_packet(wire)
    compared = packet["comparands"]
    owners = " minus ".join(compared) if compared else " and ".join(packet["owners"])
    subject = (" for " + owners) if owners else ""
    entity, unit, role = (_words(packet[k]) for k in _TARGET)
    scope = _words(packet["scope"])
    prep = "" if re.match(r"(?:after|before|per|each|daily|weekly|monthly|yearly)\b", scope) else "during "
    when = "" if scope == "general" else " " + prep + scope
    return f"What is the {role} {entity} in {unit}{subject}{when}?"


def _scope_forms(scope):
    if scope == "general":
        return ("general", "generally")
    for frequency, period in (("daily", "day"), ("weekly", "week"),
                              ("monthly", "month"), ("yearly", "year")):
        forms = (frequency, "each " + period, "per " + period, "every " + period)
        if scope in forms:
            return forms
    return (scope,)


def _subject(body, owners, compared, role):
    """Read direction from the question, independent of the expected ordering."""
    if not compared:
        return body, ("for " + " and ".join(owners),) if owners else ("",)
    _check(len(owners) == 2 and set(owners) == set(compared), "comparison owner mismatch")
    first, second = owners
    if "minus" in body.split():
        _check(owners == compared, "ordered comparison mismatch")
        pair = first + " minus " + second
        return body, ("for " + pair, pair)
    # A smaller amount for the first mentioned owner means SECOND minus FIRST.
    match = re.search(r"\b(more|fewer|less)\b.*?\b((?:(?:does|did|has|is|for) )?"
                      + first + r" (?:have )?than " + second + r")\b", body)
    _check(match and len(re.findall(r"\b(?:more|fewer|less)\b", body)) == 1,
           "missing or ambiguous ordered comparison")
    direction = owners if match[1] == "more" else owners[::-1]
    _check(direction == compared, "ordered comparison mismatch")
    if match[1] not in role.split():
        body = body[:match.start(1)] + body[match.end(1)+1:]
    return body, (match[2],)


def _covers(text, fields):
    """Consume each field once in any order. No unclaimed words are allowed."""
    if not text:
        return all("" in forms for forms in fields)
    for i, forms in enumerate(fields):
        for phrase in forms:
            if phrase and (text == phrase or text.startswith(phrase + " ")):
                if _covers(text[len(phrase)+1:], fields[:i] + fields[i+1:]):
                    return True
    return False


def parse_projection(back, packet):
    """Check complete slot phrases against the sealed signature, with no source data."""
    validate_shape(back)
    required = set(_TARGET) | (_SLOT - {"operation"})
    _check(required <= set(packet), "missing candidate slots")
    owners = re.findall(r"\be[0-9a-f]{8}\b", back)
    _check(sorted(owners) == sorted(packet["owners"]), "owner mismatch")
    entity, unit, role = (_words(packet[k]) for k in _TARGET)
    scope, compared = _words(packet["scope"]), packet["comparands"]
    if _PUBLIC.fullmatch(scope):
        _check(scope in back[:-1].split(), "wrong calendar scope")
    words = _words(back[:-1]).lower()
    prefix = re.match(r"(?:what (?:is|are)|how (?:many|much)) (?:the )?", words)
    _check(prefix and "  " not in words, "unsupported reverse projection")
    body, subjects = _subject(words[prefix.end():], owners, compared, role)

    units = [unit, "in " + unit]
    if unit == "count":
        units.extend(("number", "in number", ""))  # the entity itself can be counted
    elif " " + unit + " " in " " + entity + " ":
        units.append("")  # the entity explicitly contains the entire unit
    scopes = []
    for form in _scope_forms(scope):
        scopes.extend((form, "in " + form, "during " + form, "for the " + form + " scope"))
        # A role can already carry the full frequency. Do not require it twice.
        if scope == "general" or " " + form + " " in " " + role + " ":
            scopes.append("")
    fields = [(role,), (entity, "of " + entity), units, subjects, scopes]
    _check(_covers(body, fields), "unsupported reverse projection")
    return dict(target_role=role, target_entity=entity, target_unit=unit, owners=owners,
                comparands=list(compared), scope=scope)
