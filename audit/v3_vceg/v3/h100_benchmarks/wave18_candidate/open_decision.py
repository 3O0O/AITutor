"""Construct two native work-left paths from checked, independently produced data flows."""
import ast
from fractions import Fraction
import re

from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph, SolutionStep, canonical_hash
from audit.v3_vceg.v3.formal_v3.work_left_guard import coverage_obligations, public_closure, require_open_decision
from .open_domain_screen import stem_numbers_with_spans


def paths_for(stem,values,left,right,actual,observed,matches):
    from .cross_paradigm_align import inputs
    facts={k:str(v) for k,v in values.items()}
    paths=[]
    for side,defs,state in (("primary",left,actual),("independent",right,observed)):
        result=next(reversed(defs))
        steps=[]
        for k,expr in defs.items():
            # A requested calculation remains substantial downstream work.
            # The frontier always excludes its output, even when meaningful.
            substantive=isinstance(expr,ast.BinOp)
            steps.append(SolutionStep(k,"calculate" if substantive else "copy",
                          ast.unparse(expr),k,inputs(expr),substantive))
        graph=SolutionGraph(tuple(steps),(result,))
        targets={result:str(state[result])}
        obligations=coverage_obligations(graph,facts,targets)
        cuts=[m for m in matches if m[side]!=result and all(
            m[side] in r["step_ids"][:-1] for r in obligations)]
        paths.append(dict(source="open_"+side, public_stem_sha256=canonical_hash(stem),
                          solution_graph=graph.to_dict(), public_facts=facts, protected_answers=targets,
                          coverage_complete=bool(obligations), coverage_obligations=list(obligations),
                          cuts=cuts))
    return paths


def guard(plan,path,turns,stem,text):
    from .english_edit import _evidence
    side=path["source"].removeprefix("open_")
    if "expanded_path" in plan:
        from .semantic_plans import _visible_veto
        extra = _subtotal(path, plan["component"], turns, stem)
        if extra != plan["expanded_path"]:
            raise ValueError("failed_projection")
        _check_disclosures(path, extra, turns, stem, text)
        _visible_veto(extra, turns, text, stem)
        path = extra
    cut=plan["cut"]
    graph=SolutionGraph.from_dict(path["solution_graph"])
    if (path["public_stem_sha256"]!=canonical_hash(stem) or cut not in path["cuts"]
            or cut[side]!=plan["step"] or cut["kind"]!="MEANINGFUL_DECISION"
            or cut[side] in graph.requested_outputs):
        raise ValueError("terminal_only")
    prior,verified=_evidence(turns)
    disputed=[t["text"] for t in turns if t["role"] in ("student","learner")]
    for body in [t["text"] for t in turns]+[text]:
        for p in stem_numbers_with_spans(body):
            if not re.search(r'\d',p["text"]):
                continue
            value=Fraction(p["value"])/(100 if p["kind"]=="percentage" else 1)
            if value==Fraction(cut["value"]):
                raise ValueError("completed_action")
            if value in map(Fraction,path["protected_answers"].values()):
                raise ValueError("terminal_disclosure")
    obligations=path["coverage_obligations"]
    matched={r["route"]:[plan["step"]] for r in obligations}
    for visible in ([disputed+[text],text] if disputed else [text]):
        closure=public_closure(graph,path["public_facts"],prior,visible,public_stem=stem,
                    protected_answers=path["protected_answers"],coverage_obligations=obligations,
                    validated_learner_steps=verified,disputed_learner_steps=disputed)
        try:
            require_open_decision(closure,matched)
        except ValueError:
            raise ValueError("completed_action") from None
    return dict(step=plan["step"],kind=cut["kind"], matched_decision_ids_by_route=matched,
                intervention=cut, **closure,
                **({"expanded_path": path} if "expanded_path" in plan else {}))


def _cite(stem,p):
    a,b=p["span"]
    if a and stem[a-1] in "$€£¥":
        a-=1
        prefix=re.search(r"(?:price per [a-z]+ (?:is|was)|total of) $",stem[:a],re.I)
        if prefix:
            a=prefix.start()
    words=re.match(r"(?:[ -]?(?!and\b|as\b|or\b|of\b|to\b|in\b|for\b|on\b|is\b|was\b|with\b|per\b|each\b|that\b|at\b)[a-z]+){1,2}",stem[b:])
    if words and not stem[a] in "$€£¥" and p["kind"]!="percentage":
        b+=len(words[0])
    value=stem[a:b].strip()
    if len(value)>32 or not value or len(re.findall(re.escape(value)+r"(?![\w.]*\d)",stem))!=1:
        raise ValueError("ambiguous_binding")
    return dict(id=p["id"],span=[a,a+len(value)],quote=value)


def _check_disclosures(path, extra, turns, stem, text):
    """Veto shortcuts on the original path even in disputed utterances."""
    from audit.v3_vceg.v3.formal_v3.work_left_guard import (
        check_work_left, _disclosures, _number, _tree)

    prior = _disclosures([t["text"] for t in turns if t["role"] in ("teacher", "tutor")])
    disputed = _disclosures([t["text"] for t in turns if t["role"] in ("student", "learner")] + [text])
    work = check_work_left(SolutionGraph.from_dict(path["solution_graph"]), path["public_facts"],
                           prior, disputed, public_stem=stem, protected_answers=path["protected_answers"],
                           coverage_obligations=path["coverage_obligations"])
    if work.blocked:
        raise ValueError("terminal_disclosure")
    # A displayed arithmetic expression may supply the grouped value without
    # writing out the result. This check never credits a new learner premise.
    for body in (*prior, *disputed):
        if re.fullmatch(r"[\d\s.()+*/×÷−-]+", body):
            value = _number(_tree(body))
            if value and value[1] in (extra["cuts"][0]["value"], extra["protected_answers"]["answer"]):
                raise ValueError("completed_action")


def _subtotal(path, cut, turns, stem):
    """Reassociate a witnessed difference into a distinct, checkable subtotal.

    Only handle a learner's explicit two-part balance, with a known component
    in place of the whole subtotal. Never promote that component to an open
    decision. Prove the new grouping on each original DAG, including repeats.
    """
    from .cross_paradigm_align import _expr, inputs, symbolic_pair, tree
    from .english_edit import native

    def require(ok):
        if not ok:
            raise ValueError("ambiguous_binding")

    graph = SolutionGraph.from_dict(path["solution_graph"])
    side = path["source"].removeprefix("open_")
    facts = {k: Fraction(v) for k, v in path["public_facts"].items()}
    defs = {s.output: tree(s.expression) for s in graph.steps}
    terminal, = graph.requested_outputs
    require(cut in path["cuts"] and cut["kind"] == "MEANINGFUL_DECISION"
            and len(defs) == len(graph.steps) and next(reversed(defs)) == terminal
            and len(path["coverage_obligations"]) == 1 and all(v > 0 for v in facts.values()))
    # Separate the whole from the subtrahends. Preserve every occurrence.
    parts = []
    def collect(node):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            collect(node.left)
            collect(node.right)
        else:
            require(isinstance(node, ast.Name))
            parts.append(node.id)

    whole = defs[terminal]
    while isinstance(whole, ast.BinOp) and isinstance(whole.op, ast.Sub):
        collect(whole.right)
        whole = whole.left
    require(parts.count(cut[side]) == 1 and len(parts) >= 2)
    # Expand only a bounded sum of positive terms over public coordinates.
    remaining = 40
    def expand(node):
        nonlocal remaining
        remaining -= 1
        require(remaining >= 0)
        if isinstance(node, ast.Name):
            return node if node.id in facts else expand(defs[node.id])
        require(isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mult)))
        return ast.BinOp(expand(node.left), node.op, expand(node.right))

    total = expand(whole)
    require(isinstance(total, ast.Name))
    subtotal = expand(tree("+".join(parts)))
    require(total.id not in inputs(subtotal))
    group = "subtotal"
    require(group not in defs and group not in facts)
    reduced = {group: subtotal, "answer": tree(total.id + "-" + group)}
    symbolic_pair(defs, reduced, tuple(facts))
    value = _expr(subtotal, facts, Fraction)
    target = Fraction(path["protected_answers"][terminal])
    component = Fraction(cut["value"])
    require(_expr(expand(defs[cut[side]]), facts, Fraction) == component
            and facts[total.id] - value == target > 0 and 0 < component < value
            and value != target and value not in facts.values())
    # A live alternative must explain the actual mismatch, on both wires.
    require(turns and turns[-1]["role"] in ("student", "learner"))
    # Use this as a disputed counterfactual only. It supplies no premise.
    reply = turns[-1]["text"]
    audit = native.audit_baseline_math(reply)
    claim, = audit.claims
    require(claim["kind"] == "arithmetic_equality" and claim["correct"] is True)
    balance = re.fullmatch(r"\s*(\d+)\s*\+\s*(\d+)\s*=\s*(\d+)\s*", claim["text"])
    rival = facts[total.id] - component
    require(balance and Fraction(balance[3]) == facts[total.id] and rival != target
            and sorted(map(Fraction, balance.groups()[:2])) == sorted((component, rival)))
    # The equality itself can be true. Require a separate, conflicting
    # quantity bound to the named output in the question and learner reply.
    label = terminal.replace("_", " ").casefold()
    conclusion = reply.partition(claim["text"])[2].casefold()
    require(re.search(r"\b" + re.escape(label) + r"\b", stem.casefold())
            and re.search(r"(?<![\w.+-])" + re.escape(f"{rival} {label}") + r"\b", conclusion)
            and not re.search(r"[?\"“”]|\b(?:if|not|never|maybe|isn['’]t)\b", conclusion))
    steps = tuple(SolutionStep(k, "calculate", ast.unparse(expr), k, inputs(expr))
                  for k, expr in reduced.items())
    extra = SolutionGraph(steps, ("answer",))
    answers = {"answer": str(target)}
    obligations = coverage_obligations(extra, path["public_facts"], answers)
    witness = dict(primary=group, independent=group, kind="MEANINGFUL_DECISION",
                   value=str(value), intervention=str(component), changed_target=str(rival))
    return dict(source=path["source"], public_stem_sha256=path["public_stem_sha256"],
                solution_graph=extra.to_dict(), public_facts=path["public_facts"],
                protected_answers=answers, coverage_obligations=list(obligations),
                coverage_complete=True, cuts=[witness], whole=total.id, component=cut)


def add_plans(sides,paths,stem,turns,diagnostics,disputed=()):
    params={p["id"]:p for p in stem_numbers_with_spans(stem)}
    if len(paths)!=2 or paths[0]["cuts"]!=paths[1]["cuts"]:
        raise ValueError("incomplete_routes")
    for cut in paths[0]["cuts"]:
        if disputed and cut["primary"] not in disputed:
            continue
        try:
            pair=[]
            for path in paths:
                side=path["source"].removeprefix("open_")
                step,=[s for s in path["solution_graph"]["steps"] if s["id"]==cut[side]]
                if not set(step["inputs"])<=set(params) or not step["meaningful"]:
                    raise ValueError("completed_action")
                pair.append(step)
            if set(pair[0]["inputs"])!=set(pair[1]["inputs"]):
                raise ValueError("ambiguous_binding")
            refs=[_cite(stem,params[k]) for k in pair[0]["inputs"]]
            if not 1<=len(refs)<=2:
                raise ValueError("ambiguous_binding")
            focus=" and ".join("“"+p["quote"]+"”" for p in refs)
            question=("How would you decide which operation connects "+focus+"?"
                      if len(refs)==2 else "How would you use "+focus+" in your next step?")
            variant="What would the result of combining "+focus+" represent?" if len(refs)==2 else (
                "Which operation would you apply to "+focus+" first?")
            plans=[]
            for path,step in zip(paths,pair,strict=True):
                plan=dict(step=step["id"],operation="open_decision",cut=cut,terms=(question,),
                          variants=[variant],lead="Check the units first.",evidence_spans=refs,
                          role_names=[p["id"] for p in refs])
                guard(plan,path,turns,stem,"")
                plans.append(plan)
            for side,plan in zip(sides,plans,strict=True):
                side[("open_decision",cut["primary"],cut["independent"])]=plan
        except (ValueError,ArithmeticError) as exc:
            diagnostics.append(dict(reason=str(exc),step=cut["primary"]))
    if not disputed and not any(sides) and len(paths[0]["cuts"]) == 1:
        cut, = paths[0]["cuts"]
        try:
            pair = [_subtotal(path, cut, turns, stem) for path in paths]
            if pair[0]["cuts"] != pair[1]["cuts"] or pair[0]["whole"] != pair[1]["whole"]:
                raise ValueError("ambiguous_binding")
            ref = _cite(stem, params[pair[0]["whole"]])
            focus = "“" + ref["quote"] + "”"
            plans = []
            for path, extra in zip(paths, pair, strict=True):
                plan = dict(step="subtotal", operation="open_decision", component=cut,
                            cut=extra["cuts"][0], expanded_path=extra,
                            terms=(f"Which quantities belong in the subtotal when accounting for {focus}?",),
                            variants=[f"Which quantities already account for part of the {focus}?"],
                            lead="Check the total first.", evidence_spans=[ref], role_names=[ref["id"]])
                guard(plan, path, turns, stem, "")
                plans.append(plan)
            for side, plan in zip(sides, plans, strict=True):
                side[("open_decision", "subtotal", "subtotal")] = plan
        except (ValueError, ArithmeticError, KeyError, SyntaxError) as exc:
            if str(exc) in ("completed_action", "terminal_disclosure"):
                diagnostics.append(dict(reason=str(exc), step="subtotal"))
    if not paths[0]["cuts"]:
        diagnostics.append(dict(reason="terminal_only"))


def alignment(text,path):
    """Identify exact claims about a checked public operation, allowing gaps."""
    from .cross_paradigm_align import tree
    facts=path["public_facts"]
    rows=[]
    for s in path["solution_graph"]["steps"]:
        if s["id"] not in {c["primary"] for c in path["cuts"]} or not set(s["inputs"])<=set(facts):
            continue
        expr=tree(s["expression"])
        if not isinstance(expr,ast.BinOp) or not all(isinstance(e,ast.Name) for e in (expr.left,expr.right)):
            continue
        op={ast.Add:r"\+",ast.Mult:r"[*×]",ast.Sub:"[-−]",ast.Div:"[/÷]"}[type(expr.op)]
        a,b=[Fraction(facts[k.id]) for k in (expr.left,expr.right)]
        for m in re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?)\s*"+op+r"\s*(\d+(?:\.\d+)?)\s*=\s*(\d+(?:\.\d+)?)(?!\d)",text):
            x,y,z=map(Fraction,m.groups())
            if (x,y)==(a,b) or isinstance(expr.op,(ast.Add,ast.Mult)) and (y,x)==(a,b):
                result=next(c["value"] for c in path["cuts"] if c["primary"]==s["id"])
                rows.append(dict(step=s["id"], interval=list(m.span()),
                                 match="supported" if Fraction(result)==z else "unsupported"))
    return rows
