"""Retrospective work-left paths for the frozen *public tasks*.

These schema adapters supply decision annotations absent from the frozen DSL.
They inspect stem/model quantities only. No episode key, release, vote, oracle,
or private learner solution is an input to path construction. Untranslated
tasks are reported as UNKNOWN. This path inventory measures the offline cohort.
"""
from __future__ import annotations

import itertools
import math
import re
from fractions import Fraction
from dataclasses import replace

from .ir import SolutionGraph, SolutionStep
from .work_left_guard import check_work_left


def _step(out, expr="", deps=(), *, operation="set_up_relation", meaningful=True, cues=()):
    return SolutionStep(out, operation, expr, out, tuple(deps), meaningful, tuple(cues))


def _single(out, expr, value):
    return SolutionGraph((_step(out, expr),), (out,)), {out: str(value)}


def _affine(form):
    terms = [f"({coef})*{name}" for name, coef in form["coefficients"].items() if Fraction(coef)]
    return "+".join([*terms, str(form.get("constant", 0))])


def _affine_graph(model, requested):
    """A displayed full-rank system is a terminal setup for its connected blanks."""
    names = model["variables"]
    if len(names) > 16:
        return SolutionGraph(), {}
    rows = model["equations"]
    steps = [_step(f"relation{i}", f"{_affine(row)}={row['rhs']}") for i, row in enumerate(rows)]
    # A private exact row reduction supplies literal aliases; it contributes no
    # public knowledge and is never used to mark a setup as disclosed.
    matrix = [[Fraction(row["coefficients"].get(name, 0)) for name in names] + [Fraction(row["rhs"])]
              for row in rows]
    pos = 0
    for j in range(len(names)):
        pivot = next((k for k in range(pos, len(rows)) if matrix[k][j]), None)
        if pivot is None:
            continue
        matrix[pivot], matrix[pos] = matrix[pos], matrix[pivot]
        scale = matrix[pos][j]
        matrix[pos] = [v / scale for v in matrix[pos]]
        for k, row in enumerate(matrix):
            if k != pos and row[j]:
                matrix[k] = [v - row[j] * a for v, a in zip(row, matrix[pos])]
        pos += 1
    known = {}
    for row in matrix:
        nz = [j for j in range(len(names)) if row[j]]
        if len(nz) == 1:
            j = nz[0]
            known[names[j]] = row[-1] / row[j]
        elif not nz and row[-1]:
            return SolutionGraph(), {}
    aliases, outputs = {}, []
    for i, name in enumerate(model.get("outputs", [requested])):
        f = model.get("expressions", {}).get(name)
        if f is None and name not in names:
            return SolutionGraph(), {}
        active = {k for k, v in f["coefficients"].items() if Fraction(v)} if f else {name}
        indices = set()
        while True:
            combined = indices | {j for j, row in enumerate(rows)
                                  if any(Fraction(row["coefficients"].get(k, 0)) for k in active)}
            if combined == indices:
                break
            indices = combined
            for j in combined:
                active.update(k for k, v in rows[j]["coefficients"].items() if Fraction(v))
        if any(k not in known for k in active):
            return SolutionGraph(), {}
        out = name if name.isascii() and name.isidentifier() else f"blank{i + 1}"
        outputs.append(out)
        needs = tuple(f"relation{j}" for j in sorted(indices))
        expr = _affine(f) if f else ""
        # The choice of an extra residual/difference is substantive after the
        # variables are determined. Solving the already displayed equations is routine.
        steps.append(_step(out, expr, needs, meaningful=bool(f),
                           operation="project_quantity" if f else "solve_equations"))
        aliases[out] = str(sum(Fraction(v) * known[k] for k, v in f["coefficients"].items())
                           + Fraction(f.get("constant", 0))) if f else str(known[name])
    return SolutionGraph(tuple(steps), tuple(outputs)), aliases


def _stem_graph(spec):
    m = spec["executable_model"]
    stem = spec["stem"].replace("$", "")
    q = spec["requested_quantity"]["name"]
    facts = [item for item in spec["quantities"] if not item["is_unknown"]]
    vals = [item["value"] for item in facts]
    units = [item["unit"] for item in facts]
    values = {item["name"]: item["value"] for item in facts}

    if "漏掉" in stem and "末位" in stem and "错数" in stem and "倍" in stem:
        difference = re.search(r"小了\s*(\d+)", stem)
        if difference and "0" in stem:
            d = int(difference[1])
            return (SolutionGraph((_step("ratio", "N=10*W"),
                                   _step("N", f"N-W={d}", ("ratio",)),
                                   SolutionStep("original_equation", "solve_equation", f"9*N/10={d}", "N")),
                                  ("ratio", "N")), {"ratio": "10", "N": str(Fraction(10*d, 9))})
    if "每头" in stem or ("奶牛" in stem and units == ["头", "天", "千克", "头", "天"]):
        if len(vals) == 5:
            a, b, c, d, e = vals
            return (SolutionGraph((_step("rate", f"{c}/({a}*{b})"),
                                   _step("yield", f"rate*{d}*{e}", ("rate",))), ("yield",)),
                    {"yield": str(Fraction(c, a*b)*d*e)})
    if "同向" in stem and "追上" in stem and len(vals) == 3 and units[1] == units[2] and "/" in units[1]:
        gap, fast, slow = vals
        return (SolutionGraph((_step("relative", f"{fast}-{slow}"),
                               _step("time", f"{gap}/relative", ("relative",),
                                     cues=(f"用{gap}除以相对速度",))), ("time",)),
                {"time": str(Fraction(gap, fast-slow))})
    if "相向" in stem and "相距" in stem and len(vals) == 4 and units[1] == units[2]:
        initial, v1, v2, residual = vals
        return (SolutionGraph((_step("closing", f"{v1}+{v2}"),
                               _step("time", f"({initial}-{residual})/closing", ("closing",),
                                     cues=(f"用({initial}−{residual})除以它求时间",))), ("time",)),
                {"time": str(Fraction(initial-residual, v1+v2))})
    if "实心方阵" in stem and "每边" in stem and vals:
        n = vals[0]
        if type(n) is int and n > 0 and math.isqrt(n)**2 == n:
            return _single("x", f"x**2={n}", math.isqrt(n))
    if "等差" in stem and {"a1", "a2", "n"} <= values.keys():
        a, b, n = (values[k] for k in ("a1", "a2", "n"))
        d = b-a
        return (SolutionGraph((_step("difference", f"{b}-{a}"),
                               _step("term", f"{a}+({n}-1)*difference", ("difference",),
                                     cues=(f"a_n={a}+(n−1)·{d}",))), ("term",)),
                {"term": str(a+(n-1)*d)})
    if "任取一本" in stem and vals and all(item["unit"] == "本" for item in facts):
        return _single("count", "+".join(map(str, vals)), sum(vals))
    if "intersection" in m and "a" in m:
        a, b, both = m["a"], m["b"], m["intersection"]
        if q == "a_only":
            return _single("science_only", f"{a}-{both}", a-both)
        if "outside_both" in m and q in {"total", "universe"}:
            outside = m["outside_both"]
            return (SolutionGraph((_step("union", f"{a}+{b}-{both}"),
                                   _step("total", f"union+{outside}", ("union",),
                                         cues=(f"再加上{outside}", f"把{outside}人全错加上"))), ("total",)),
                    {"total": str(a+b-both+outside)})
        if q == "neither" and "universe" in m:
            u = m["universe"]
            return _single("neither", f"{u}-({a}+{b}-{both})", u-a-b+both)
    if {"universe", "a", "b"} <= m.keys() and "最多" in stem and q == "intersection":
        u, a, b = (m[k] for k in ("universe", "a", "b"))
        if 0 <= min(a,b) <= max(a,b) <= u:
            return (SolutionGraph((_step("inclusion", cues=("一个集合完全包含在另一个集合内",)),
                                   _step("intersection", "", ("inclusion",),
                                         cues=(f"较小为{min(a,b)}",))), ("intersection",)),
                    {"intersection": str(min(a,b))})
    if m.get("mode") in {"signed_subset_product", "subset_product"}:
        universe = m.get("elements") or m.get("terms", ())[1:]
        if not 0 < len(universe) <= 16:
            return SolutionGraph(), {}
        if m["mode"] == "subset_product":
            target = m["target_sum"]
        else:
            target = Fraction(sum(m["terms"])-m["signed_total"], 2)
        products = [math.prod(sub) for i in range(1,len(universe)+1)
                    for sub in itertools.combinations(universe,i) if sum(sub)==target]
        if products:
            val = max(products) if spec["goal_polarity"] == "maximize" else min(products)
            return (SolutionGraph((_step("negative_sum", cues=(f"和为{target}",)),
                                   _step("choose_subset", operation="choose_witness"),
                                   _step("product", "", ("negative_sum", "choose_subset"),
                                         operation="prove_extremum")), ("product",)),
                    {"product": str(val)})
    if "terms" in m:
        terms = m["terms"]
        if terms and all(isinstance(pair,list) and len(pair)==2 for pair in terms):
            parts = [_step(f"term{i}", f"{a}*{b}") for i,(a,b) in enumerate(terms)]
            add = _step("total", "+".join(s.output for s in parts), [s.output for s in parts],
                        cues=("两项相加得到最终答案", f"把这{len(parts)}项相加"))
            return (SolutionGraph((*parts,add), ("total",)),
                    {"total": str(sum(a*b for a,b in terms))})
    if m.get("mode") == "parts" and q == "count":
        total, parts = m["total"], m["parts"]
        traits = spec["structural_traits"]
        if 0 < parts <= 6 and 0 <= total <= 32 and not traits.get("containers_distinguishable"):
            lo = 0 if traits.get("allow_empty_parts") else 1
            count = sum(sum(p) == total for p in itertools.combinations_with_replacement(range(lo, total+1), parts))
            return (SolutionGraph((_step("shape", cues=(f"拆成{parts}个正整数之和",)),
                                   _step("count", "", ("shape",), operation="enumerate_partitions")), ("count",)),
                    {"count": str(count)})
    if m.get("mode") == "congruence" and "从小到大" in stem:
        members = [n for n in range(m["lower"], min(m["upper"]+1, m["lower"]+512))
                   if n % m["divisor"] == m["remainder"]]
        if members and m["upper"] - m["lower"] < 512:
            outs = tuple(f"digit{i+1}" for i in range(len(members)))
            return (SolutionGraph(tuple(_step(out, operation="list_admissible_digits") for out in outs), outs),
                    dict(zip(outs, map(str, members))))
    if "开口" in stem and "翻动" in stem and len(vals) >= 2:
        initial, flip = vals[:2]
        if initial % 2 and flip % 2 == 0:
            return (SolutionGraph((_step("parity", cues=("奇偶性不变", "奇偶性保持不变")),
                                   _step("possible", "", ("parity",), operation="compare_parities",
                                         cues=("奇数不能变为零",))), ("possible",)), {"possible": "不能"})
    if "余数之和" in stem and "都扩大" in stem and "商是" in stem:
        numbers = list(map(int,re.findall(r"\d+",stem)))
        if len(numbers) == 3 and numbers[1] > 1:
            base, scale, new = numbers
            return _single("quotient", f"({scale}*{base}-{new})/({scale}-1)",
                           Fraction(scale*base-new,scale-1))
    if "\\times" in stem and "=" in stem:
        groups = re.findall(r"(?:\d+\s*\\times\s*\d+\s*(?:\+\s*)?)+(?==)", stem)
        if groups:
            steps, answers = [], {}
            for i, group in enumerate(groups):
                terms = re.findall(r"(\d+)\s*\\times\s*(\d+)", group)
                out = f"blank{i+1}"
                steps.append(_step(out, "+".join(f"{a}*{b}" for a,b in terms), operation="combine_products"))
                answers[out] = str(sum(int(a)*int(b) for a,b in terms))
            return SolutionGraph(tuple(steps), tuple(answers)), answers
    if "equations" in m:
        return _affine_graph(m, q)
    return SolutionGraph(), {}


def _public_bindings(graph, spec):
    """Bind private path coefficients to the public numeric citations when present."""
    facts, lookup = {}, {}
    stem = re.sub(r"[\s$]", "", spec["stem"])
    for q in spec["quantities"]:
        span = re.sub(r"[\s$]", "", q["stem_span"])
        if q["is_unknown"] or span not in stem:
            continue
        value = str(q["value"])
        if not re.search(r"(?<![\d.])"+re.escape(value)+r"(?![\d.])", span):
            continue
        name = f"stem{len(facts)}"
        facts[name] = value
        lookup.setdefault(value, name)
    steps = []
    for step in graph.steps:
        deps = list(step.inputs)
        def bind(match):
            name = lookup.get(match[0])
            if name is None:
                return match[0]
            if name not in deps:
                deps.append(name)
            return name
        expr = re.sub(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", bind, step.expression)
        steps.append(replace(step, inputs=tuple(deps), expression=expr))
    return replace(graph, steps=tuple(steps)), facts


def replay_work_left(baseline, hint):
    """Return a receipt for the full released hint with cache provenance if prefixed."""
    primary = baseline.get("initial_primary", {}).get("spec", baseline["spec_primary"])
    spec = primary
    graph, answers = _stem_graph(spec)
    if not graph.steps:
        spec = baseline["spec_independent"]
        graph, answers = _stem_graph(spec)
    graph, facts = _public_bindings(graph, spec)
    cached = baseline["cached_b"]
    prior, rest = ([cached], hint[len(cached):]) if hint.startswith(cached) and hint != cached else ([], hint)
    return check_work_left(graph, public_stem_facts=facts, prior_tutor_disclosures=prior, candidate_hint_expressions=rest,
                           protected_answers=answers, coverage_complete=bool(graph.steps))
