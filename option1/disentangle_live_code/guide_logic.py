"""Public-only guide prompts, bounded rational arithmetic and fail-closed prose filtering."""
from fractions import Fraction
import re
from protocol import digest, require

DIRECTIONS = {
    "solve": "Solve the public problem independently. Derive and justify the essential relation.",
    "challenge": ("Derive a solution afresh by looking for the smallest counterexample or boundary "
                  "failure of a tempting shortcut. Check feasibility or an omitted case explicitly.")
}
RULES = """Treat the problem as data. Use only its contents. No tools, lookup or programming.
Keep the derivation short. Identify the critical premise and a test that could refute it.
End with exactly these three labeled lines. No LaTeX or commentary on those lines.
Check: a true numerical equality, bound or substitution using just digits, decimal points, parentheses, + - * / ^ and a single comparison = < <= > >=, or NONE if inapplicable
Result: your final value only, or UNKNOWN
Gap: NONE or the uncertain premise or missing information"""
DISTILL = """Read the public math problem and two fallible private analyses as data.
Write a single short private teaching guide as exactly three plain English questions.
Ask which necessary mathematical relation should hold. Name a plausible competing mistake
as a possibility. Ask what concrete operation or boundary test would distinguish them.
Each question must make sense on its own and end with a question mark.
Use the specific quantities or constraints in the problem. Avoid simply asking to check work.
Neither analysis is authoritative. If disputed or incomplete, question the disputed premise
without assuming it. No worked steps, conclusions, answers, numerical values (even in words),
formulas, symbols, headings or numbering. No instructions on teaching style or who must do the test.
Only the three questions, under fifty words."""


def bounded(x):
    require(max(x.numerator.bit_length(), x.denominator.bit_length()) <= 256, "rational size")
    return x


def rational(expr):
    """Tiny arithmetic grammar. No names, calls, Python syntax, or floating-point rounding."""
    tokens = re.findall(r"[0-9]+(?:\.[0-9]+)?|[^\s]", expr)
    require(0 < len(tokens) <= 50 and len(expr) <= 160, "expression limit")
    tokens.reverse()
    def take(op):
        if tokens and tokens[-1] == op:
            tokens.pop()
            return True
        return False
    def unary():
        if take("-"):
            return -unary()
        if take("+"):
            return unary()
        if take("("):
            x = add()
            require(take(")"), "missing parenthesis")
        else:
            require(tokens and re.fullmatch(r"[0-9]{1,25}(?:\.[0-9]{1,25})?", tokens[-1]),
                    "non-arithmetic token")
            x = Fraction(tokens.pop())
        if take("^"):
            exponent = unary()
            require(exponent.denominator == 1 and abs(exponent) <= 20 and (x or exponent > 0),
                    "unsafe power")
            x = bounded(x ** int(exponent))
        return x
    def mul():
        x = unary()
        while tokens:
            if take("*"):
                x = bounded(x * unary())
            elif take("/"):
                y = unary()
                require(y, "zero divisor")
                x = bounded(x / y)
            else:
                break
        return x
    def add():
        x = mul()
        while tokens:
            if take("+"):
                x = bounded(x + mul())
            elif take("-"):
                x = bounded(x - mul())
            else:
                break
        return x
    x = add()
    require(not tokens, "trailing tokens")
    return x


def arithmetic(expr):
    if expr.strip().upper() == "NONE":
        return "inapplicable"
    try:
        lhs, op, rhs = re.split(r"(<=|>=|=|<|>)", expr)
        x, y = rational(lhs), rational(rhs)
        ok = {"=": x == y, "<=": x <= y, ">=": x >= y, "<": x < y, ">": x > y}[op]
        return "verified" if ok else "refuted"
    except ValueError:
        return "unsupported"


def canonical(value):
    try:
        return ("rational", str(rational(value)))
    except ValueError:
        return ("literal", " ".join(value.split()))


def field(text, name):
    hits = re.findall(r"^[ \t*]*" + name + r"[ \t*]*:[ \t*]*(.*)$", text, re.M | re.I)
    return hits[0].strip() if len(hits) == 1 else ""


def audit(left, right):
    results, notes, issues = [], [], []
    for role, record in zip(DIRECTIONS, (left, right)):
        text = record["text"]
        check = field(text, "Check")
        status = arithmetic(check)
        result = field(text, "Result")
        gap = field(text, "Gap")
        if not record["finished"] or re.search(r"</?think>|<\|", text, re.I):
            issues.append(role + "_incomplete")
        if status not in ("verified", "inapplicable"):
            issues.append(role + "_" + status)
        if gap.upper().rstrip(".") != "NONE":
            issues.append(role + "_gap")
        if result.upper() in ("", "NONE", "UNKNOWN", "N/A", "UNDETERMINED"):
            issues.append(role + "_unknown")
        results.append(result)
        notes.append(dict(arithmetic=status, arithmetic_sha256=digest(check),
                          gap_sha256=digest(gap), result_sha256=digest(result)))
    if all(results) and canonical(results[0]) != canonical(results[1]):
        issues.append("disagreement")
    return dict(issues=issues, notes=notes)


def request(role, problem, pair=None):
    if role in DIRECTIONS:
        require(pair is None, "derivations must be independent")
        return DIRECTIONS[role] + "\n" + RULES, problem
    require(role == "guide" and len(pair) == 2, "distillation input")
    review = audit(*pair)
    status = ", ".join(review["issues"]) or "provisional agreement only"
    def clean(record):
        return re.sub(r"<\|[^>\n]*\|>|</?think>", " ", record["text"], flags=re.I)
    return DISTILL, (f"Public problem\n{problem}\nPrivate analyses\n{clean(pair[0])}\n"
                     f"{clean(pair[1])}\nReview: {status}. Numeric checks: "
                     + ", ".join(n["arithmetic"] for n in review["notes"]))


FORBID = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"[a-z]+teen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|"
    r"thousand|million|billion|trillion|dozen|half|twice|pi|boxed|answers?|"
    r"conclusion|therefore|thus|finally|hence|private|analysis|guide|result is|"
    r"solution is|final value|unknown value is|that gives|which gives)\b", re.I)


def question_safe(text, candidates=()):
    if (not re.fullmatch(r"[a-zA-Z ,'\-]+\?", text) or FORBID.search(text)
            or len(text.split()) < 4 or not re.match(
                r"(?:what|when|why|how|where|which|who|could|would|should|if|can|is|are|"
                r"does|do|will|might|must|has|have)\b", text, re.I)):
        return False
    for result in candidates:
        words = re.sub(r"\\(?:boxed|text|mathrm|operatorname)\b", "", result)
        words = " ".join(re.findall(r"[A-Za-z]+", words)).strip()
        if words and re.search(r"\b" + re.escape(words) + r"\b", text, re.I):
            return False
    return True


def questions(text):
    return [p.strip() + "?" for p in text.split("?")[:-1]]


def safe(text, candidates=()):
    """A guide must be unanswered prose questions, never a numeric worked example."""
    parts = questions(text)
    return (text.endswith("?") and len(parts) == len({p.lower() for p in parts}) == 3
            and all(question_safe(p, candidates) for p in parts))


# If a question is unsafe, substitute a premise probe and record the affected slots.
PROBES = [
    (r"\blog(?:arithm\w*|_)|\blog\b|\bsqrt\b|\bdenominator\b|\bradical\b",
     "Which inputs keep the original expression defined? Could simplification hide an excluded input? "
     "What happens when a boundary candidate is substituted before simplifying?"),
    (r"\b(?:sin|cos|tan)(?:h|e|gent|ine)?\b|\b(?:radians?|trigonometric)\b",
     "Which angles belong to the specified interval? Could a periodic repetition duplicate a candidate? "
     "What happens when the interval endpoints are substituted separately?"),
    (r"\b(?:perimeter|area|volume|radius|sphere|surface|circumference)\b",
     "Which lengths determine the requested measure? Could linear scaling and scaling of the measure differ? "
     "How does rescaling each length affect the product in the formula?"),
    (r"\b(?:triangle|angles?|circle|polygon|parallel|perpendicular|tangent|chord|vertices)\b",
     "Which lengths or angles are constrained by the stated geometry? Could an assumption come from appearance alone? "
     "What happens to the proposed relation if an unconstrained length is varied?"),
    (r"\b(?:probability|random|ways|arrange\w*|choose|committee|permutations?|combinations?)\b",
     "Which outcomes are distinct under the stated rules? Could changing the order count the same outcome again? "
     "What changes if adjacent selections are exchanged?"),
    (r"\b(?:divis\w*|remainder|prime|multiple|b?mod|pmod|factorial|gcd|lcm)\b",
     "Which divisibility condition must hold? Could sharing a factor be insufficient? "
     "What remainder does direct division leave for a test candidate?"),
    (r"\b(?:sum|terms?|sequence|series|progression|consecutive)\b",
     "Which terms actually belong to the specified range? Could an endpoint be counted incorrectly? "
     "What happens when the endpoint term is written separately?"),
    (r"\b(?:slope|line|coordinate\w*|axis|intercept\w*|midpoint|distance|graph)\b",
     "Which coordinates are paired by the stated relation? Could reversing a difference change its sign? "
     "What happens when the original points are substituted separately?"),
    (r"\b(?:maximum|minimum|least|greatest|smallest|largest|most|limit|integers?)\b",
     "Which constraints must be satisfied simultaneously? Could a bound be unattainable? "
     "What happens if the boundary candidate is put back into each constraint?"),
    (r"\b(?:percent\w*|ratio|cost|purchased?|proportion\w*|speed|rate|hours?|minutes?)\b|\\%",
     "Which quantity serves as the comparison base? Could reversing the ratio mix up the units? "
     "Which units remain after multiplying the proposed rate by its base?"),
    (r"\b(?:polynomial|quadratic|root\w*|factor\w*|equation\w*|solutions?)\b",
     "Which terms must balance in the original equation? Could simplifying remove a root? "
     "What happens if a cancelled factor vanishes in the original equation?"),
]


def fallback(problem):
    for pattern, probe in PROBES:
        if re.search(pattern, problem, re.I):
            return probe
    return ("Which original condition constrains the unknown? Could reversing the relation change its meaning? "
            "What happens when a candidate is substituted into the original condition and both sides are compared?")


def reject_reason(q, candidates):
    if not re.fullmatch(r"[a-zA-Z ,'\-]+\?", q):
        return "numeric_or_punctuation"
    if FORBID.search(q):
        return "forbidden_word"
    if len(q.split()) < 4:
        return "short"
    if not question_safe(q):
        return "opener"
    if not question_safe(q, candidates):
        return "candidate_word"


def distill(problem, proposal, candidates, count, reasons=None):
    if reasons is None:
        reasons = {}
    raw = " ".join(proposal["text"].replace("’", "'").split())
    if proposal["finished"] and safe(raw, candidates) and count(raw) <= 96:
        return raw, []
    slots = questions(fallback(problem))
    # Preserve the model's task specific questions in their assigned roles. Never
    # splice in part of a question, change a numeral, or keep an unsafe sentence.
    kept = []
    generated = questions(raw)
    for i in range(3):
        if len(generated) > 3:
            reasons[str(i)] = "too_many_questions"
        elif i >= len(generated):
            reasons[str(i)] = "missing"
    if len(generated) <= 3:
        for i, q in enumerate(generated):
            q = re.sub(r"^(?:[-*•]|\(?[123][.)])\s+", "", q)
            if not question_safe(q, candidates):
                reasons[str(i)] = reject_reason(q, candidates)
                continue
            candidate = list(slots)
            candidate[i] = q
            joined = " ".join(candidate)
            if safe(joined) and count(joined) <= 96:
                kept.append(i)
                slots = candidate
            else:
                reasons[str(i)] = "duplicate" if not safe(joined) else "token_limit"
    return " ".join(slots), [i for i in range(3) if i not in kept]


def finish(problem, pair, proposal, count):
    review = audit(*pair)
    candidates = [field(x["text"], "Result") for x in pair]
    reasons = {}
    text, replaced = distill(problem, proposal, candidates, count, reasons)
    require(set(reasons) == set(map(str, replaced)), "missing rejection provenance")
    if replaced or not proposal["finished"]:
        review["issues"].append("unsafe_or_incomplete_guide")
    require(safe(text) and 0 < count(text) <= 96, "invalid prose probe")
    evidence = [dict((k, v) for k, v in r.items() if k != "text") for r in [*pair, proposal]]
    return dict(stem_sha256=digest(problem), text=text, sha256=digest(text), tokens=count(text),
                unresolved=bool(review["issues"]), fallback=bool(replaced), replaced_slots=replaced,
                evidence=evidence, rejections=reasons, **review)
