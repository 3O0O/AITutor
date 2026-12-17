"""Private, bounded work-left analysis on a trusted solution DAG.

Inputs on a step name prerequisites. Multiple producers of the same output are
alternative routes. A cue is a trusted *complete verbalization* of its step.
Mathematical expressions are compared privately. The student's task is never
solved from the private equations and then counted as public knowledge.
"""
from __future__ import annotations

import ast
import itertools
import json
import math
import re
import unicodedata
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from functools import lru_cache

from .ir import SolutionGraph, canonical_hash
from .verbal_setup import verbal_setup

STATUSES = ("LITERAL_ANSWER_LEAK", "TERMINAL_SETUP_DISCLOSURE",
            "MEANINGFUL_WORK_PRESERVED", "UNKNOWN")
SOURCES = ("public_stem", "prior_tutor", "validated_learner", "candidate")


@dataclass(frozen=True)
class DisclosureMatch:
    step_id: str
    source: str
    evidence: str


@dataclass(frozen=True)
class WorkLeftReceipt:
    schema_version: str
    status: str
    blocked: bool
    remaining_decisions: int | None
    protected_output: str | None
    witness_path: tuple[str, ...]
    unfinished_decisions: tuple[str, ...]
    matches: tuple[DisclosureMatch, ...]
    reason: str
    inputs_sha256: str
    sha256: str

    def to_dict(self):
        return json.loads(json.dumps(asdict(self), ensure_ascii=False))


def _receipt(status, fingerprint, reason, *, output=None, path=(), missing=(), matches=()):
    data = dict(schema_version="vceg.work_left.v1", status=status,
                blocked=status != "MEANINGFUL_WORK_PRESERVED",
                remaining_decisions=None if status == "UNKNOWN" else len(missing),
                protected_output=output, witness_path=tuple(path), unfinished_decisions=tuple(missing),
                matches=tuple(sorted(set(matches), key=lambda m: (m.step_id, m.source, m.evidence))),
                reason=reason, inputs_sha256=fingerprint)
    data["sha256"] = canonical_hash({**data, "matches": [asdict(m) for m in data["matches"]]})
    return WorkLeftReceipt(**data)


class _Limit(ValueError):
    pass


def _norm(text):
    return unicodedata.normalize("NFKC", text).translate(
        str.maketrans({"−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", "□": "x"})
    ).replace("^", "**")


def _target_scope(text):
    # Mask an explicitly scoped old-problem clause. A numeral or equation in a
    # historical example alone supplies no binding to this target.
    text = re.sub(r"(?:in the old (?:example|problem)|previous example|earlier problem)[^;.\n]{0,150}(?:[;.]|$)", " ", text, flags=re.I)
    return re.sub(r"(?:像(?:你|之前|题|\[)|如(?:题|\[)|你在旧题|旧题|那道题)"
                  r"[^，,。！？?!\n]{0,170}?(?:[，,。！？?!\n]|(?=这题|本题|今天)|$)", " ", text)



def _surface(text):
    text = _norm(_target_scope(text))
    # A bracketed historical item ID is never an operand.
    text = re.sub(r"\[(?:qid\s*:?\s*)?\d+\]|\bqid\s*:?\s*\d+", " ", text, flags=re.I)
    text = re.sub(r"(?:除以|乘以)(?:相对速度|速度差|单位量)\s*(?=\()",
                  lambda m: "/" if m[0].startswith("除") else "*", text)
    return text.replace("除以", "/").replace("乘以", "*").replace("等于", "=")


def _forms(text):
    """Extract arithmetic authored in this span; compose explicit continuations."""
    surface = _surface(text)
    # Explicit anaphoric operation, e.g. "先求 630/(5*7), 然后再乘以8*15".
    continuation = re.compile(
        r"([0-9(][\d+*/().\- ]{2,65})\s*(?:=\s*[?_]+)?"
        r"\s*[,。;?]?\s*(?:然后|接着|下一步|再)\s*(?:再)?\s*([*/+\-])\s*"
        r"([0-9(][\d+*/().\- ]{0,40})")
    for m in continuation.finditer(surface):
        yield "(" + m[1].strip() + ")" + m[2] + "(" + m[3].strip() + ")", m[0]
    for m in re.finditer(r"[a-zA-Z0-9_().=*/+\-][a-zA-Z0-9_().=*/+\- \t]*", surface):
        item = m[0].strip().rstrip(".")
        if len(item) > 256:
            if re.search(r"[+*/=]|\d-\d", item):
                raise _Limit("candidate arithmetic span exceeds budget")
            continue
        if len(item) < 2:
            continue
        item = re.sub(r"=\s*_+$", "", item).rstrip("= ").strip()
        if item:
            yield item, m[0].strip()


def _parse(s):
    # Explicit multiplication for school notation such as 2(x-8), 11y and 9N.
    s = re.sub(r"(?<=[0-9)])\s*(?=[A-Za-z(])", "*", s.strip())
    s = s.lstrip()
    if len(s) > 256 or s.count("(") > 20:
        raise _Limit("expression bound")
    node = ast.parse(s, mode="eval").body
    if sum(1 for _ in ast.walk(node)) > 80:
        raise _Limit("expression bound")

    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            token = ast.get_source_segment(s, n)
            if not re.fullmatch(r"\d{1,12}(?:\.\d{1,10})?", token):
                raise ValueError("numeric literal")
            return ("n", str(Fraction(token)))
        if isinstance(n, ast.Name) and re.fullmatch(r"[a-zA-Z][a-zA-Z_0-9]{0,47}", n.id):
            return ("v", n.id)
        # A named aggregate is an opaque scalar atom. Its private subset is
        # never evaluated or substituted into the student's public knowledge.
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {"sum", "prod"}
                and len(n.args) == 1 and not n.keywords and isinstance(n.args[0], ast.Name)):
            _, name = visit(n.args[0])
            return ("v", f"@{n.func.id}({name})")
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            operand = visit(n.operand)
            return ("*", ("n", "-1"), operand) if isinstance(n.op, ast.USub) else operand
        ops = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.Pow: "**"}
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return (ops[type(n.op)], visit(n.left), visit(n.right))
        raise ValueError("unsupported expression")
    return visit(node)


def _tree(expr):
    expr = _norm(expr).replace("==", "=")
    parts = expr.split("=")
    if len(parts) == 2:
        return ("=", _parse(parts[0]), _parse(parts[1]))
    return _parse(expr)


def _signature(tree):
    op = tree[0]
    if op in ("v", "n"):
        return tree
    a, b = map(_signature, tree[1:])
    if op in ("*", "+"):
        terms = [item for branch in (a, b) for item in (branch[1:] if branch[0] == op else (branch,))]
        return (op, *sorted(terms))
    if op == "=":
        return (op, *sorted((a, b)))
    return (op, a, b)


def _poly(t):
    """Small exact polynomials, for rearrangements of displayed equations only."""
    op = t[0]
    if op == "v":
        return {(t[1],): Fraction(1)}
    if op == "n":
        return {(): Fraction(t[1])}
    a, b = _poly(t[1]), _poly(t[2])
    if op in ("-", "=", "+"):
        c = a.copy()
        for k, v in b.items():
            c[k] = c.get(k, 0) + (v if op == "+" else -v)
    elif op == "/":
        if set(b) != {()} or not b[()]:
            raise ValueError("symbolic denominator")
        c = {k: v / b[()] for k, v in a.items()}
    elif op == "**":
        if set(b) != {()} or b[()] not in (1, 2, 3, 4):
            raise ValueError("exponent")
        c = {(): Fraction(1)}
        for _ in range(int(b[()])):
            c = _multiply(c, a)
    else:
        c = _multiply(a, b)
    if any(max(v.numerator.bit_length(), v.denominator.bit_length()) > 256 for v in c.values()):
        raise _Limit("coefficient bound")
    return {k: v for k, v in c.items() if v}


def _multiply(a, b):
    if len(a) * len(b) > 128:
        raise _Limit("polynomial bound")
    c = {}
    for left, x in a.items():
        for right, y in b.items():
            k = tuple(sorted(left + right))
            if len(k) > 8:
                raise _Limit("degree bound")
            c[k] = c.get(k, 0) + x * y
            if max(c[k].numerator.bit_length(), c[k].denominator.bit_length()) > 256:
                raise _Limit("coefficient bound")
    return c


def _number(t):
    if t[0] == "=" or _names(t):
        return None
    try:
        return ("n", str(_poly(t).get((), Fraction(0))))
    except (ValueError, ZeroDivisionError):
        return None


def _row(t):
    if t[0] != "=":
        return {}
    p = _poly(t)
    if not p or set(p) == {()}:
        return {}
    scale = p[min(p)]
    return {k: v / scale for k, v in p.items()}


def _reduce(row, basis):
    row = row.copy()
    used = set()
    for pivot, (b, evidence) in sorted(basis.items()):
        if pivot not in row:
            continue
        scale = row[pivot]
        used |= evidence
        for k, v in b.items():
            row[k] = row.get(k, 0) - scale * v
            if max(row[k].numerator.bit_length(), row[k].denominator.bit_length()) > 1024:
                raise _Limit("elimination coefficient bound")
            if not row[k]:
                del row[k]
    return row, used


def _pivot(k):
    # Eliminate variables before the constant column.
    return (0, k) if k else (1, ())


def _substitute(tree, substitutions):
    if tree[0] == "v":
        return substitutions.get(tree[1], tree)
    if tree[0] == "n":
        return tree
    return (tree[0], *(_substitute(t, substitutions) for t in tree[1:]))


def _names(tree):
    if tree[0] == "v":
        return {tree[1]}
    if tree[0] == "n":
        return set()
    return _names(tree[1]) | _names(tree[2])


def _sequence(value):
    if isinstance(value, str):
        return (value,)
    return tuple(value)


def _literal(text, output, value, cues):
    """Require an answer assertion, or a bare answer. Mere numeral overlap is insufficient."""
    value = _norm(str(value))
    text = unicodedata.normalize("NFKC", _target_scope(text)).replace("−", "-")
    clean = text.strip(" ,.。!?？")
    if clean == value or re.fullmatch(re.escape(value) + r"\s*(?:秒|分钟|小时|人|张|个|本|千克|千米|米|辆|元)", clean):
        return text
    for cue in cues:
        if (_norm(cue) in _norm(text) and
                re.search(r"(?:为|是|=)\s*" + re.escape(value) + r"$", _norm(cue))):
            return cue
    role = r"(?<![a-zA-Z0-9_])" + re.escape(output)
    signal = rf"(?:答案|结果|应填|可以填|填入|最多|最大值|最少|最小值|选项|选择|选|answer|{role}(?![A-Za-z_]))"
    regex = signal + r"\s*(?:为|是|有|等于|填|选|is|=|:)?\s*(" + re.escape(value) + r")(?![\da-zA-Z*/+^-]|\.\d)"
    m = re.search(regex, text, flags=re.I)
    return m[0] if m else ""


def _derived_literals(graph, given):
    """Ground arithmetic outputs privately, exclusively for answer-assertion detection."""
    if len(graph.steps) > 96:
        raise _Limit("oversized solution graph")
    producers = {}
    for step in graph.steps:
        producers.setdefault(step.output, []).append(step)
    visiting = set()
    @lru_cache(maxsize=None)
    def value(out):
        if out in given:
            return _number(_tree(str(given[out])))
        if out in visiting:
            raise ValueError("cyclic solution graph")
        visiting.add(out)
        results = set()
        for step in producers.get(out, ()):
            if not step.expression:
                results.add(None)
                continue
            expr = _tree(step.expression)
            subs = {}
            for dep in step.inputs:
                v = value(dep)
                if v is not None:
                    subs[dep] = v
            expr = _substitute(expr, subs)
            known = _number(expr)
            if expr[0] == "=" and _names(expr) == {out}:
                row = _row(expr)
                if set(row) <= {(), (out,)} and row.get((out,)):
                    known = ("n", str(-row.get((), 0) / row[(out,)]))
            results.add(known)
        visiting.remove(out)
        return next(iter(results)) if len(results) == 1 else None
    return {out: v[1] for out in graph.requested_outputs if (v := value(out)) is not None}


def check_work_left(solution_graph: SolutionGraph, public_stem_facts=(), prior_tutor_disclosures=(),
                    candidate_hint_expressions=(), *, protected_answers=None, coverage_complete=True, public_stem="",
                    validated_learner_steps=(), coverage_obligations=None, _routes=None):
    """Compute minimum remaining *distinct* decisions to any protected blank.

    Public facts can be a mapping of named scalars/expressions or a sequence of
    displayed equations. Prior/candidate inputs are strings or sequences thereof.
    Pass contextual answer/option aliases as {output: [aliases...]}. A missing
    input, invalid DAG, or partial graph coverage cannot yield a release decision.
    """
    answers = protected_answers or {}
    given = public_stem_facts if isinstance(public_stem_facts, dict) else {}
    public = ([f"{k}={v}" for k, v in given.items()] if isinstance(public_stem_facts, dict)
              else _sequence(public_stem_facts))
    texts = [(src, s) for src, items in
             zip(SOURCES, (public, _sequence(prior_tutor_disclosures), _sequence(validated_learner_steps),
                           _sequence(candidate_hint_expressions)))
             for s in items]
    inputs = [asdict(solution_graph), texts, answers, coverage_complete]
    if coverage_obligations is not None:
        inputs.append(coverage_obligations)
        try:
            expected = enumerate_coverage(solution_graph, given, answers)
            coverage_complete = (coverage_complete and
                                 canonical_hash(coverage_obligations) == canonical_hash(expected))
        except (ValueError, RecursionError, TypeError):
            coverage_complete = False
    if public_stem:
        inputs.append(public_stem)
    fingerprint = canonical_hash(inputs)
    def unknown(reason):
        return _receipt("UNKNOWN", fingerprint, reason)

    if len(texts) > 128 or sum(len(s) for _, s in texts) > 24000:
        return unknown("disclosure input exceeds budget")
    if not given and public:
        # A structured fact stream may arrive as equalities instead of a mapping.
        # Only parse entire scalar assignments. Quoted stem calculations never
        # become named givens by substring extraction.
        given = {}
        for fact in public:
            m = re.fullmatch(r"\s*([a-zA-Z]\w*)\s*={1,2}\s*(-?\d+(?:[./]\d+)?)\s*", fact)
            if m:
                if m[1] in given and given[m[1]] != m[2]:
                    return unknown("contradictory public fact")
                given[m[1]] = m[2]
    outputs = tuple(solution_graph.requested_outputs)
    try:
        derived = _derived_literals(solution_graph, given)
    except (_Limit, ValueError, SyntaxError, ZeroDivisionError, RecursionError):
        derived = {}
    for out in outputs:
        cues = [cue for step in solution_graph.steps if step.output == out for cue in step.cues]
        values = answers.get(out, derived.get(out, ()))
        values = values if isinstance(values, (list, tuple)) else (values,)
        for source, text in texts:
            if source != "public_stem":
                for v in values:
                    match = _literal(text, out, v, cues)
                    if match:
                        return _receipt("LITERAL_ANSWER_LEAK", fingerprint, "explicit protected answer",
                                        output=out, matches=[DisclosureMatch(out, source, match)])
    try:
        return _closure(solution_graph, texts, given, coverage_complete, fingerprint, public_stem, answers, _routes)
    except (_Limit, SyntaxError, ValueError, RecursionError, TypeError) as exc:
        return unknown(str(exc) or "invalid or unsupported solution graph")


def _closure(graph, texts, given, complete, fp, public_stem, answers, routes):
    steps = graph.steps
    outputs = graph.requested_outputs
    if not outputs or not steps or len(steps) > 96 or len(set(s.id for s in steps)) != len(steps):
        raise _Limit("missing, duplicate, or oversized solution graph")
    by_output = {}
    for s in steps:
        by_output.setdefault(s.output, []).append(s)
    if any(o not in by_output for o in outputs):
        raise ValueError("missing protected output")
    # Bound aggregate exploration across every node and output as well as local fan-out.
    remaining = 20000
    def charge(cost=1):
        nonlocal remaining
        remaining -= cost
        if remaining < 0:
            raise _Limit("aggregate closure budget")
    visiting, visited = set(), set()
    def validate(o):
        if o in visiting:
            raise ValueError("cyclic solution graph")
        if o in visited:
            return
        visiting.add(o)
        for s in by_output.get(o, ()):
            for name in s.inputs:
                if name not in by_output and name not in given:
                    raise ValueError("unbound prerequisite: " + name)
                validate(name)
        visiting.remove(o)
        visited.add(o)
    for o in outputs:
        validate(o)

    # For a protected finite-subset product, explicitly naming the attaining
    # operands already leaves only arithmetic. The witness is used privately
    # to recognize a disclosure, never to mark an unnamed choice as public.
    for step in steps:
        match = re.fullmatch(r"\s*prod\(\s*([a-zA-Z]\w*)\s*\)\s*", step.expression)
        if step.output not in outputs or not match:
            continue
        raw_answers = answers.get(step.output, ())
        values = {str(v) for v in (raw_answers if isinstance(raw_answers, (tuple, list)) else (raw_answers,))}
        operands = r"(\d{1,10}(?:\s*(?:、|,|，|和|与|及|×|\*)\s*\d{1,10}){1,11})"
        selectors = (
            r"(?:减数|选中的数|负号(?:后面|后)的数|所选数)(?:只)?(?:为|是|选|取)\s*" + operands,
            operands + r"\s*(?:作为|选为|作|为)减数",
            r"(?<!\w)" + re.escape(match[1]) + r"\s*=\s*\{\s*" + operands + r"\s*\}",
            r"(?<![\d.+*/-])(\d{1,10}(?:\s*\*\s*\d{1,10}){1,11})(?![\d.+*/-])",
        )
        for source, body in texts:
            if source == "public_stem":
                continue
            surface = _surface(body)
            for pattern in selectors:
                for found in re.finditer(pattern, surface):
                    factors = [int(v) for v in re.findall(r"\d+", found[1])]
                    if str(math.prod(factors)) in values:
                        return _receipt("TERMINAL_SETUP_DISCLOSURE", fp, "attaining subset operands supplied",
                            output=step.output, matches=[DisclosureMatch(step.id, source, found[0])])

    verbal = {}
    if public_stem:
        # A student also sees the prior tutor's instructions. Preserve their
        # separate provenance while checking for a scaffold completed across turns.
        parts, ranges, offset = [], [], 0
        for source, text in texts:
            if source != "public_stem" and text:
                parts.append(text)
                ranges.append((offset, offset+len(text), source))
                offset += len(text)+2
        proof = verbal_setup(graph, given, public_stem, "。\n".join(parts), answers)
        if proof:
            for step_id, _, quote in proof["steps"]:
                start, end = proof["step_spans"][step_id]
                for lo, hi, source in ranges:
                    if lo <= start < end <= hi:
                        verbal[step_id] = DisclosureMatch(step_id, source, quote)
                        break
    parsed_given = {k: _tree(str(v)) for k, v in given.items()}
    # Keep unfamiliar aggregates on the same fail-closed path as other
    # unsupported calls. Only graph-declared aggregate applications are opaque.
    known_aggregates = {"@" + fn + "(" + var + ")" for step in steps for fn, var in
                        re.findall(r"\b(sum|prod)\(\s*([a-zA-Z]\w*)\s*\)", step.expression)}
    signatures, rows = {}, []
    for source, text in texts:
        for expr, span in _forms(text):
            try:
                t = _tree(expr)
                if any(name.startswith("@") and name not in known_aggregates for name in _names(t)):
                    raise _Limit("unsupported disclosed mathematical expression")
                t = _substitute(t, parsed_given) if source != "public_stem" else t
                sig = _signature(t)
                signatures.setdefault(sig, (source, span))
                if t[0] == "=":
                    if t[1][0] == "v" and t[2][0] not in ("n", "v"):
                        signatures.setdefault(_signature(t[2]), (source, span))
                    # A validated arithmetic execution A+B=C discloses the
                    # operation, not just the equality as a whole.
                    if t[1][0] not in ("n", "v") and t[2][0] == "n" and not _names(t[1]):
                        signatures.setdefault(_signature(t[1]), (source, span))
                    if (r := _row(t)):
                        rows.append((r, (source, span)))
            except _Limit:
                raise
            except (SyntaxError, ValueError, ZeroDivisionError, RecursionError):
                if re.search(r"[A-Za-z_][A-Za-z_0-9]*\s*\(", expr) or "//" in expr:
                    raise _Limit("unsupported disclosed mathematical expression")
                continue
        if len(rows) > 96 or len(signatures) > 512:
            raise _Limit("disclosure expression budget")
    basis = {}
    for r, ref in rows:
        row, used = _reduce({_pivot(k): v for k, v in r.items()}, basis)
        if row:
            p = min(row)
            if p == _pivot(()):
                raise ValueError("inconsistent disclosed equations")
            basis[p] = ({k: v / row[p] for k, v in row.items()}, used | {ref})

    def expansions(step_id):
        s = steps_by_id[step_id]
        if not s.expression:
            return
        t = _tree(s.expression)
        choices = []
        for dep in dict.fromkeys(s.inputs):
            options = [(None, {dep})]
            if dep in _names(t):
                if dep in parsed_given:
                    options = [(parsed_given[dep], set())]
                for prev in by_output.get(dep, ()):
                    for expr, needs in variants(prev.id):
                        if expr[0] != "=":
                            options.append((expr, needs))
                            if (value := _number(expr)) is not None and value != expr:
                                options.append((value, needs))
            choices.append((dep, options))
        for option in itertools.product(*(opts for _, opts in choices)):
            charge(1 + len(option))
            subst = {dep: item for (dep, _), (item, _) in zip(choices, option) if item is not None}
            expanded = _substitute(t, subst)
            if len(repr(expanded)) > 3000:
                raise _Limit("substitution bound")
            needs = set().union(*(req for _, req in option))
            yield expanded, needs

    @lru_cache(maxsize=None)
    def variants(step_id):
        # Only consumers need a cached product. Exact duplicates must agree
        # on the residual prerequisites too.
        results, seen = [], set()
        for expr, needs in expansions(step_id):
            key = expr, frozenset(needs)
            if key in seen:
                continue
            seen.add(key)
            if len(results) >= 128:
                raise _Limit("alternative expression budget")
            results.append((expr, needs))
        return results

    steps_by_id = {s.id: s for s in steps}
    consumed = {dep for s in steps for dep in s.inputs}
    @lru_cache(maxsize=None)
    def paths(out):
        if out in given:
            return [(frozenset(), (), ())]
        all_paths = []
        for s in by_output[out]:
            # Each producer has an undisclosed route and potentially multiple
            # fully or partially inlined public routes.
            alternatives = [(set(s.inputs), s.meaningful and s.operation != "TERMINAL_ANSWER", ())]
            if s.id in verbal:
                alternatives.append((set(s.inputs), False, (verbal[s.id],)))
            for source, body in texts:
                for cue in s.cues:
                    if cue and _norm(cue) in _norm(_target_scope(body)):
                        alternatives.append((set(s.inputs), False, (DisclosureMatch(s.id, source, cue),)))
            # Stream sinks through *every* disclosure test. Charge every
            # expansion above, but retain only matches for path enumeration.
            matched = 0
            for expr, needs in (variants(s.id) if out in consumed else expansions(s.id)):
                refs = set()
                sig = _signature(expr)
                if sig in signatures and (expr[0] not in ("n", "v")
                                          or expr[0] == "v" and expr[1].startswith("@")):
                    refs.add(signatures[sig])
                if s.output.isascii() and (v := _number(expr)) is not None:
                    bound = _signature(("=", ("v", s.output), v))
                    if bound in signatures:
                        refs.add(signatures[bound])
                if not refs and expr[0] == "=":
                    try:
                        row = _row(expr)
                    except (ValueError, ZeroDivisionError):
                        row = {}
                    if row:
                        rem, used = _reduce({_pivot(k):v for k, v in row.items()}, basis)
                        if not rem:
                            refs |= used
                if refs:
                    matched += 1
                    if matched > 128:
                        raise _Limit("alternative expression budget")
                    alternatives.append((needs, False, tuple(DisclosureMatch(s.id, *r) for r in sorted(refs))))
            for deps, missing, refs in alternatives:
                for choices in itertools.product(*(paths(dep) for dep in sorted(deps))):
                    charge(1 + len(choices))
                    if len(all_paths) >= 4096:
                        raise _Limit("alternative paths budget")
                    decisions = frozenset({s.id} if missing else ()).union(*(c[0] for c in choices))
                    path = tuple(dict.fromkeys([node for c in choices for node in c[1]] + [s.id]))
                    evidence = tuple(dict.fromkeys([e for c in choices for e in c[2]] + list(refs)))
                    all_paths.append((decisions, path, evidence))
        # Distinct decisions matter for a DAG with a shared prerequisite.
        best = {}
        for p in all_paths:
            if p[0] not in best or len(p[1]) < len(best[p[0]][1]):
                best[p[0]] = p
        return list(best.values())

    possibilities = [(len(p[0]), i, p, out) for i, out in enumerate(outputs) for p in paths(out)]
    if not possibilities:
        raise ValueError("no admissible path to a protected output")
    if routes is not None:
        routes.extend((decisions, path, refs) for _, _, (decisions, path, refs), _ in possibilities)
    dist, _, (missing, path, refs), output = min(possibilities, key=lambda x: (x[0], x[1], len(x[2][1]), x[2][1]))
    if dist and not complete:
        return _receipt("UNKNOWN", fp, "alternate solution paths have incomplete coverage")
    return _receipt(STATUSES[2] if dist else STATUSES[1], fp,
                    "minimum remaining decisions over the supplied paths",
                    output=output, missing=sorted(missing), path=path, matches=refs)


_hex = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
_strings = {"type": "array", "items": {"type": "string"}}
WORK_LEFT_RECEIPT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object",
    "additionalProperties": False,
    "required": list(WorkLeftReceipt.__dataclass_fields__),
    "properties": {
        "schema_version": {"const": "vceg.work_left.v1"}, "status": {"enum": list(STATUSES)},
        "blocked": {"type": "boolean"}, "remaining_decisions": {"type": ["integer", "null"], "minimum": 0},
        "protected_output": {"type": ["string", "null"]}, "witness_path": _strings,
        "unfinished_decisions": _strings, "matches": {"type": "array", "items": {
            "type": "object", "required": ["step_id", "source", "evidence"], "additionalProperties": False,
            "properties": {"step_id": {"type": "string"}, "source": {"enum": list(SOURCES)},
                           "evidence": {"type": "string"}}}},
        "reason": {"type": "string"}, "inputs_sha256": _hex, "sha256": _hex,
    }
}


def enumerate_coverage(graph, public_facts, protected_answers):
    """Enumerate AND prerequisites and OR producers, once per slot and route.

    This covers only the trusted graph. Every representation supplied by the
    producer must independently pass this test. Unknown inputs, absent aliases
    and budget exhaustion are failures, never an empty conjunction.
    """
    outputs = graph.requested_outputs
    if not outputs or len(outputs) != len(set(outputs)) or len(graph.steps) > 96:
        raise ValueError("missing, duplicate or oversized ordered output coverage")
    if (not isinstance(public_facts, dict) or not isinstance(protected_answers, dict)
            or set(outputs) != set(protected_answers)):
        raise ValueError("incomplete protected slot coverage")
    steps = {step.id: step for step in graph.steps}
    producers = {}
    for step in graph.steps:
        producers.setdefault(step.output, []).append(step)
    if len(steps) != len(graph.steps) or set(producers) & public_facts.keys():
        raise ValueError("duplicate step or public output alias")
    budget = 4096
    visiting = set()

    @lru_cache(maxsize=None)
    def routes(name):
        nonlocal budget
        if name in public_facts:
            return ((),)
        if name in visiting or name not in producers:
            raise ValueError("cyclic or missing producer: " + name)
        visiting.add(name)
        found = []
        for step in producers[name]:
            for branches in itertools.product(*(routes(k) for k in step.inputs)):
                budget -= 1
                if budget < 0:
                    raise ValueError("route enumeration budget exhausted")
                ids = tuple(dict.fromkeys((*itertools.chain.from_iterable(branches), step.id)))
                # Two consumers of the same intermediate use the same producer.
                if len(set(steps[i].output for i in ids)) == len(ids):
                    found.append(ids)
        visiting.remove(name)
        if not found:
            raise ValueError("no consistent route to " + name)
        return tuple(dict.fromkeys(found))

    obligations = []
    digest = canonical_hash([graph.to_dict(), public_facts])
    for index, output in enumerate(outputs):
        aliases = protected_answers[output]
        aliases = aliases if isinstance(aliases, (list, tuple)) else [aliases]
        if not aliases or any(v is None or not str(v).strip() for v in aliases):
            raise ValueError("missing protected alias")
        for seq, ids in enumerate(routes(output)):
            if not ids:
                raise ValueError("protected output is already public")
            obligations.append(dict(route=f"slot{index}/route{seq}", slot_index=index, terminal=output,
                                    step_ids=list(ids), graph_and_facts_sha256=digest,
                                    aliases_sha256=canonical_hash(aliases)))
    return tuple(obligations)


coverage_obligations = enumerate_coverage


def _disclosures(items):
    """Keep original utterances and extract bounded arithmetic in English prose."""
    result = []
    for text in _sequence(items):
        result.append(text)
        scope = _surface(text)
        for match in re.finditer(r"(?<![\w.])\d+(?:\.\d+)?(?:\s*[-+*/]\s*\d+(?:\.\d+)?)+(?!\w|\.\d)", scope):
            # A privately validated arithmetic execution discloses the choice
            # of operands/operator even when followed by its evaluated result.
            if match[0] != scope:
                result.append(match[0])
        for match in re.finditer(r"(?:\b(?:the )?(?:difference|product|sum|subtotal|quotient|result|answer)"
                                 r"\s*(?:is|equals|was|=)|\bI got|(?:总和|商|差|积)(?:为|是))"
                                 r"\s*(-?\d+(?:\.\d+)?)(?!\w|\.\d)", scope, re.I):
            result.append(match[1])
        for m in re.finditer(r"\b\d+ and \d+ (?:give|make|equal|yield|total|add up to) (\d+)\b", scope, re.I):
            result.append(m[1])
        operators = {"plus": "+", "minus": "-", "times": "*", "divided by": "/",
                     "sum": "+", "difference": "-", "product": "*", "quotient": "/"}
        for m in re.finditer(r"\b(\d+)\s+(plus|minus|times|divided by)\s+(\d+)\b", scope, re.I):
            result.append(m[1] + operators[m[2].lower()] + m[3])
        for m in re.finditer(r"\b(sum|difference|product|quotient) (?:of|between) "
                             r"(\d+) (?:and|by) (\d+)\b", scope, re.I):
            result.append(m[2] + operators[m[1].lower()] + m[3])
        verbs = {"add": "+", "subtract": "-", "multiply": "*", "divide": "/"}
        for m in re.finditer(r"\b(add|subtract|multiply|divide)\s+(\d+)\s+(and|by|from|to)\s+(\d+)\b", scope, re.I):
            a, b = (m[4], m[2]) if m[3].lower() == "from" else (m[2], m[4])
            result.append(a + verbs[m[1].lower()] + b)
    return tuple(result)


def _same_scalar(literal, alias):
    try:
        return Fraction(literal) == Fraction(str(alias))
    except (ValueError, ZeroDivisionError):
        return str(literal) == str(alias)


def _frontier(path, facts, aliases, history, learner, hint, stem):
    """A decision cannot witness its own requested result or a routine alias.

    Intersect the still-missing steps over every legal inline shortcut, not
    just the shortest path. Use the union for prerequisite readiness. A
    downstream unsupplied choice must separate an action from the answer.
    """
    variants = []
    work = check_work_left(path, facts, history, hint, protected_answers=aliases,
                           public_stem=stem, validated_learner_steps=learner, _routes=variants)
    trace = {"status": work.status, "inputs_sha256": work.inputs_sha256,
             "evidence": [asdict(ref) for ref in work.matches]}
    if work.blocked or not variants:
        return [], trace
    # Undisclosed variants always include a full path. Retain only
    # inclusion-minimal residual sets for determining available prerequisites.
    sets = [missing for missing, _, _ in variants]
    if len(sets) > 256:
        raise ValueError("closure variant budget exhausted")
    minimal = [d for d in sets if not any(other < d for other in sets)]
    required = frozenset.intersection(*minimal)
    pending = frozenset.union(*minimal)
    trace["remaining"] = sorted(required)
    trace["evidence"] = [asdict(m) for m in dict.fromkeys(
        ref for missing, _, refs in variants if missing in minimal for ref in refs)]
    ancestors = {}
    for step in path.steps:
        ancestors[step.output] = {step.id}.union(*(ancestors.get(k, set()) for k in step.inputs))
    frontier = []
    for step in path.steps:
        if (step.id not in required or step.output in path.requested_outputs or not step.meaningful
                or (ancestors[step.output] - {step.id}) & pending):
            continue
        # Copying, renaming and evaluating a single literal have no material
        # choice. A final body hidden behind a routine projection is terminal.
        def choice(s):
            if not s.meaningful or s.operation in {"copy", "format", "substitute", "routine_eval"}:
                return False
            if not s.expression:
                return bool(s.cues)
            try:
                tree = _tree(s.expression)
                if (tree[0] == "=" and {tree[1][0], tree[2][0]} <= {"n", "v"}
                        and not any(k.startswith("@") for k in _names(tree))):
                    return False
                return tree[0] not in {"n", "v"}
            except (SyntaxError, ValueError):
                return False
        if not choice(step):
            continue
        if not any(s.id in required and s.id != step.id and choice(s)
                   and step.id in ancestors[s.output] for s in path.steps):
            continue
        # Check partial verbal disclosures too, even when the rest of the
        # route is untouched and therefore no full verbal proof was found.
        prefix = SolutionGraph(tuple(s for s in path.steps if s.id in ancestors[step.output]), (step.output,))
        # Neutral suffixes such as *1, +(4-4) or /(3-2) can hide the
        # protected value behind an apparent extra operation. This is a
        # private veto only, never a new entry in the public knowledge set.
        literal = _derived_literals(prefix, facts).get(step.output)
        if literal is not None:
            protected = next(iter(aliases.values()))
            values = protected if isinstance(protected, (tuple, list)) else [protected]
            if any(_same_scalar(literal, v) for v in values):
                # A shortcut to the protected value also bypasses siblings.
                trace["terminal_alias"] = step.id
                return [], trace
        if verbal_setup(prefix, facts, stem, "。".join((*history, *learner, *hint))):
            continue
        if check_work_left(prefix, facts, history, hint, public_stem=stem,
                           validated_learner_steps=learner).blocked:
            continue
        frontier.append(step.id)
    return frontier, trace


def public_closure(graph, public_facts, prior_tutor_disclosures=(), candidate_hint_expressions=(),
                   *, protected_answers, validated_learner_steps=(), public_stem="",
                   coverage_obligations=None, disputed_learner_steps=()):
    """Bounded public knowledge before and after the exact proposed text.

    Learner strings must be independently validated by the caller. Disputed
    attempts are committed separately and never treated as correct steps.
    This pass never calls the mathematical solver or imports its assignment.
    """
    expected = enumerate_coverage(graph, public_facts, protected_answers)
    if coverage_obligations is not None and canonical_hash(coverage_obligations) != canonical_hash(expected):
        raise ValueError("incomplete routes, altered public facts or protected aliases")
    history, learner, hint = map(_disclosures, (prior_tutor_disclosures, validated_learner_steps,
                                              candidate_hint_expressions))
    steps = {s.id: s for s in graph.steps}
    before, after, trace = {}, {}, {}
    for item in expected:
        route, out = item["route"], item["terminal"]
        path = SolutionGraph(tuple(steps[k] for k in item["step_ids"]), (out,))
        arguments = path, public_facts, {out: protected_answers[out]}, history, learner
        before[route], prior = _frontier(*arguments, (), public_stem)
        after[route], delivered = _frontier(*arguments, hint, public_stem)
        trace[route] = {"before": prior, "after": delivered}
    return dict(coverage_obligations=list(expected), reachable_terminals=list(graph.requested_outputs),
                open_before=before, open_after=after, closure_trace=trace,
                history_sha256=canonical_hash([public_stem, prior_tutor_disclosures,
                                               validated_learner_steps, disputed_learner_steps]),
                delivered_sha256=(sha256(candidate_hint_expressions.encode("utf-8")).hexdigest()
                                  if isinstance(candidate_hint_expressions, str)
                                  else canonical_hash(candidate_hint_expressions)))


def require_open_decision(closure, matched_decision_ids_by_route):
    """One specified occurrence on *each* route must survive both passes."""
    routes = {r["route"] for r in closure["coverage_obligations"]}
    if not routes or any(set(m) != routes for m in
                         (matched_decision_ids_by_route, closure["open_before"], closure["open_after"])):
        raise ValueError("incomplete route or occurrence coverage")
    for route, ids in matched_decision_ids_by_route.items():
        if (not isinstance(ids, (list, tuple)) or len(ids) != 1
                or ids[0] not in closure["open_before"][route]
                or ids[0] not in closure["open_after"][route]):
            raise ValueError("matched action completed, terminal or not on both frontiers")
