"""Ground English interventions in two independent DAGs and replay each native edit."""
import ast
from collections import Counter
from dataclasses import asdict, replace
from itertools import permutations
from fractions import Fraction
import hashlib
import json
import re

from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import (
    _evaluate, segment_draft, render_local_patches, evaluate_local_patches)
from audit.v3_vceg.v3.epistemic_v3.evidence_ledger import DiscoursePatch
from audit.v3_vceg.v3.epistemic_v3.whole_text_auditor import (
    dependency_neighborhood, positive_endorsement)
from audit.v3_vceg.v3.formal_v3.ir import SolutionGraph
from audit.v3_vceg.v3.formal_v3.work_left_guard import (
    check_work_left, coverage_obligations, public_closure, require_open_decision)
from audit.v3_vceg.v3.gate1_v3 import rewrite_gen_v3 as native

from .wave7_grounding import Quantity, number, unit, compatible

STOP = set("and or than to in for from at with without who where when that which will would need needs can could has have had are is was were he she they it but per if then more fewer less left each remaining another times equal equals does do should".split())
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.]|\.\d)")
WORDS = re.compile(r"\s+([A-Za-z]+)")


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def digest(value):
    return sha(json.dumps(value,ensure_ascii=False,separators=(",",":"),sort_keys=True))


def quantity_phrases(stem):
    """Only unambiguous numeral occurrences with a short, contiguous public noun phrase."""
    out={}
    for m in NUMBER.finditer(stem):
        if stem[:m.start()].endswith(("$", "€", "£", "¥", ",")):
            continue
        words=[]
        pos=m.end()
        while len(words)<5:
            w=WORDS.match(stem,pos)
            if not w or w[1].lower() in STOP:break
            words.append(w[1].lower())
            pos=w.end()
        if not words or words[0]=="of" or words[-1]=="of" or len(words)==5:continue
        val=Fraction(m[0])
        out.setdefault(val,set()).add((stem[m.start():pos],tuple(words)))
    return {v:next(iter(vals)) for v,vals in out.items() if len(vals)==1}


def plans(path, stem, history, tainted=False, diagnostics=None):
    diagnostics = [] if diagnostics is None else diagnostics
    graph=SolutionGraph.from_dict(path["solution_graph"])
    facts=path["public_facts"]
    phrases=quantity_phrases(stem)
    mentioned={Fraction(m[0]) for s in [stem,*history] for m in NUMBER.finditer(s)}
    roots=set(graph.requested_outputs)
    ancestors=set(roots)
    for _ in range(len(graph.steps)):
        prior=len(ancestors)
        for step in graph.steps:
            if step.output in ancestors:ancestors.update(step.inputs)
        if len(ancestors)==prior:break
    choices={}
    for st in graph.steps:
        if not st.meaningful or st.output in roots or st.output not in ancestors:continue
        try:
            expr=ast.parse(st.expression,mode="eval").body
            if not isinstance(expr,ast.BinOp) or not isinstance(expr.op,(ast.Add,ast.Sub)):continue
            if not isinstance(expr.left,ast.Name) or not isinstance(expr.right,ast.Name):continue
            a,b=(Fraction(str(facts[n.id])) for n in (expr.left,expr.right))
            left,u=phrases[a];right,v=phrases[b]
        except (SyntaxError,KeyError,ValueError,ZeroDivisionError) as exc:
            diagnostics.append(dict(reason="ambiguous_binding", step=st.id, detail=type(exc).__name__))
            continue
        if u!=v or a==b:
            diagnostics.append(dict(reason="ambiguous_binding" if a==b else "incompatible_domains", step=st.id))
            continue
        symbol="sum" if isinstance(expr.op,ast.Add) else "difference"
        result=a+b if symbol=="sum" else a-b
        if result in mentioned or any(str(result)==str(val) for val in path["protected_answers"].values()):
            diagnostics.append(dict(reason="completed_action" if result in mentioned else "terminal_only", step=st.id))
            continue
        check=check_work_left(replace(graph,requested_outputs=(st.output,)),facts,history,"",
                              protected_answers={st.output:str(result)},coverage_complete=path["coverage_complete"],public_stem=stem)
        if check.status!="MEANINGFUL_WORK_PRESERVED":
            diagnostics.append(dict(reason="completed_action", step=st.id, detail=check.status))
            continue
        source_order = (left, right)
        # The existing sum template names the smaller addend first. Record
        # the commutative permutation explicitly. Never reorder subtraction.
        terms = (right, left) if symbol == "sum" and a > b else source_order
        choices[(symbol,*terms)]=dict(step=st.id,output=st.output,operation=symbol,terms=terms,
                                      source_order=source_order, reordered=terms != source_order,
                                      subgoal_receipt=check.to_dict())
    from .wave7_grounding import extended_plans
    choices.update(extended_plans(path,stem,history,tainted,diagnostics))
    if tainted:
        from .wave11_decision import allocation_check
        choices.update(allocation_check(path,stem,history))
    from .wave15_scope import reconciliation
    choices.update(reconciliation(path,stem,history,tainted))
    return choices


def render(plan,n):
    if plan["operation"] in ("scope_question","certified_calculation","semantic_decision","open_decision"):
        q,=plan["terms"]
        return [q] if n==1 else [plan["lead"],q]
    if plan["operation"]=="allocation_check":
        objects,=plan["terms"]
        question=f"How could you check that the {objects} already prepared and a proposed new batch would give everyone exactly one?"
        return [question] if n==1 else [f"Consider the {objects} already prepared.","How could you check whether adding a proposed batch would give everyone exactly one?"]
    if plan["operation"]=="equation_check":
        a,b=plan["terms"]
        question=f"How would you test proposed values of {a} and {b} against the stated relation?"
        return [question] if n==1 else [f"Consider the relation involving {a} and {b}.",question]
    if plan["operation"]=="scope_check":
        phrase,=plan["terms"]
        question=f"How would you check whether your equation accounts for the {phrase} in the requested amount?"
        return [question] if n==1 else [f"Consider the wording about the {phrase}.",question]
    a,b=plan["terms"]
    if plan["operation"] in ("product","quotient"):
        question=f"What intermediate quantity does the {plan['operation']} of “{a}” and “{b}” represent here?"
        return [question] if n==1 else [f"Compare the units in “{a}” and “{b}”.",f"What would their {plan['operation']} measure in this problem?"]
    noun = _measure(plan)
    word="subtotal" if plan["operation"]=="sum" else "difference"
    if n==1:
        return [f"What {word} can you find by comparing the quantities “{a}” and “{b}”?"]
    question = (f"What {word} in {noun} do these two quantities give?" if noun.startswith("dollars")
                else f"What {word} of {noun} do these two amounts give?")
    return [f"Consider the quantities “{a}” and “{b}” together.", question]


def audit_english(text, certified):
    if positive_endorsement(text):
        raise ValueError("unverified learner endorsement")
    if text!=" ".join(certified):
        raise ValueError("whole text contains a claim or action outside the certified intermediate step")
    if not 1<=len(certified)<=2 or len(text)>160:
        raise ValueError("whole reply exceeds the English surface budget")


def ledger_for(ledger, cache):
    return type(ledger).from_dict(dict(ledger.to_dict(),cached_b=cache))


_MONEY = re.compile(r"\$([0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]{1,2})?(?: per ([a-z]+))?", re.I)
_NAMED = re.compile(r"([0-9]+(?:,[0-9]{3})*(?:\.\d+)?|[a-z]+) ([a-z-]+(?: [a-z-]+)*?)(?: per ([a-z-]+))?", re.I)


def _amount(label):
    if m := _MONEY.fullmatch(label):
        return Quantity(number(label[1:].lower().partition(" per ")[0]), "dollar", label, m[2] or ""), "dollars"
    if m := _NAMED.fullmatch(label):
        try:
            value = number(m[1])
        except (ValueError, ZeroDivisionError):
            raise ValueError("ambiguous_binding") from None
        name = " ".join(unit(w) for w in m[2].split())
        return Quantity(value, name, label, m[3] or ""), m[2]
    raise ValueError("ambiguous_binding")


def _measure(plan):
    """Validate both dimensions and preserve the two ordered surface labels."""
    (a, noun), (b, _) = map(_amount, plan["terms"])
    if a.value == b.value:
        raise ValueError("ambiguous_binding")
    if plan["operation"] not in ("sum", "difference") or not compatible(plan["operation"], a, b):
        raise ValueError("incompatible_domains")
    if "dimensions" in plan and [tuple(d) for d in plan["dimensions"]] != [
            (v.unit, v.denominator) for v in (a, b)]:
        raise ValueError("incompatible_domains")
    return noun + (" per " + a.denominator if a.denominator else "")


_FAILURES = {
    "unverified_residual", "no_defect_detected", "malformed_patch", "writer_abstain",
    "empty_graph", "incomplete_routes", "ambiguous_binding", "completed_action",
    "terminal_only", "incompatible_domains", "failed_projection", "no_defect",
    "exception", "budget_exhaustion", "provenance_failure", "link_failure",
    "empty_baseline", "unrepaired_dependency", "unsupported_constraint", "uncertain_source",
    "malformed_encoding", "unbound_symbol", "domain", "wrong_projection", "math_failure",
    "no_shared_action", "policy_scope", "terminal_disclosure", "redundant_edit"
}


def failure_code(reason):
    if reason in _FAILURES:
        return reason
    for phrase, cause in (
        ("link", "link_failure"), ("provenance", "provenance_failure"), ("budget", "budget_exhaustion"),
        ("dependency", "unrepaired_dependency"), ("coverage", "incomplete_routes"),
        ("route", "incomplete_routes"), ("redundant", "redundant_edit"),
        ("terminal", "terminal_disclosure"), ("literal_answer", "terminal_disclosure"),
        ("projection", "failed_projection"), ("slot", "failed_projection")):
        if phrase in reason.lower():
            return cause
    return "exception"


_OK = "MEANINGFUL_WORK_PRESERVED"


def _dialogue(context, history):
    turns = context.get("dialogue", history)
    if history and "dialogue" in context and history != turns and history != [t["text"] for t in turns]:
        raise ValueError("provenance_failure")
    # Legacy strings are prior public disclosures, never validated learner steps.
    turns = [dict(role="teacher", text=t) if isinstance(t, str) else t for t in turns]
    if any(t.get("role") not in {"teacher", "student", "learner", "tutor"}
           or not isinstance(t.get("text"), str) for t in turns):
        raise ValueError("uncertain_source")
    return turns


def _evidence(turns):
    prior = [t["text"] for t in turns if t["role"] in ("teacher", "tutor")]
    # Only independently checked closed arithmetic is admitted as learner work.
    # Other utterances still participate in the disclosure scan during planning.
    learned = []
    for turn in turns:
        if turn["role"] in ("student", "learner") and not re.search(
                r'\b(?:never|not|if|said|guessed)\b|["“”]', turn["text"], re.I):
            for claim in native.audit_baseline_math(turn["text"]).claims:
                if claim["kind"] == "arithmetic_equality" and claim["correct"] is True:
                    learned.append(claim["text"])
    return prior, learned


def _cumulative(text, context, turns):
    prior, learned = _evidence(turns)
    checks = []
    for path in (context, *context.get("additional_paths", ())):
        graph = SolutionGraph.from_dict(path["solution_graph"])
        if not graph.steps:
            raise ValueError("empty_graph")
        obligations = coverage_obligations(graph, path["public_facts"], path["protected_answers"])
        if (not path["coverage_complete"] or not obligations or
                digest(obligations) != digest(path.get("coverage_obligations"))):
            raise ValueError("incomplete_routes")
        checked = check_work_left(graph, path["public_facts"], prior, text,
            protected_answers=path["protected_answers"], public_stem=context["public_stem"],
            coverage_obligations=obligations, validated_learner_steps=learned)
        if checked.status != _OK:
            if "budget" in checked.reason.lower():
                raise ValueError("budget_exhaustion")
            raise ValueError("incomplete_routes" if checked.status == "UNKNOWN" else "terminal_disclosure")
        checks.append(checked.to_dict())
    return checks


def _discover(ledger, context, turns, diagnostics):
    from .wave12_grounding import add_plans
    history = [t["text"] for t in turns]
    base = ledger.cached_b
    if not base.strip():
        raise ValueError("empty_baseline")
    if ledger.target_stem != context.get("public_stem"):
        raise ValueError("provenance_failure")
    if not context.get("additional_paths"):
        raise ValueError("incomplete_routes")
    paths = (context, context["additional_paths"][0])
    for path in paths:
        graph = SolutionGraph.from_dict(path["solution_graph"])
        if not graph.steps:
            raise ValueError("empty_graph")
        if not any(s.meaningful and s.output not in graph.requested_outputs for s in graph.steps):
            raise ValueError("terminal_only")
    _cumulative("", context, turns)
    units = native.segment_baseline(base)
    atomic = len(units) > 2
    if atomic:
        if not context.get("local_span_policy") or not context.get("native_turn_cap"):
            raise ValueError("policy_scope")
        units = segment_draft(base)
    roots = tuple(i for i, u in enumerate(units) if positive_endorsement(u.text)
                  or native.audit_baseline_math(u.text).status == "ERROR"
                  or native._selected_work(u.text, context)[0].status in
                  ("TERMINAL_SETUP_DISCLOSURE", "LITERAL_ANSWER_LEAK"))
    if not roots:
        raise ValueError("no_defect")
    if atomic:
        indices, _ = dependency_neighborhood(units, roots)
        if len(indices) > 2:
            raise ValueError("unrepaired_dependency")
    else:
        indices = tuple(range(len(units)))
    tainted = bool(roots)
    side = [plans(p, ledger.target_stem, history, tainted, diagnostics) for p in paths]
    add_plans(side, paths, ledger.target_stem, history, tainted, diagnostics=diagnostics)
    shared = sorted(side[0].keys() & side[1].keys(), key=lambda k:
                    (0 if k[0] == "certified_calculation" else 1 if k[0] in ("sum", "difference",
                     "product", "quotient") else 2, k))
    if not shared:
        raise ValueError("no_shared_action" if any(side) else
                         diagnostics[0]["reason"] if diagnostics else "no_defect")
    for key in shared:
        orders = [indices] if atomic else permutations(indices)
        for order in orders:
            yield dict(key=list(key), order=list(order), atomic=atomic), [s[key] for s in side], units, roots


def _arithmetic_action(plan, path, turns, stem, text):
    """Check this intermediate on every route that actually contains it.

    English current-task prompts can invite one decomposition. They make no
    historical or universal-action claim for a shortcut that bypasses it.
    Every supplied route still receives the independent cumulative guard.
    """
    graph = SolutionGraph.from_dict(path["solution_graph"])
    steps = {s.id: s for s in graph.steps}
    target = plan["step"]
    prior, learned = _evidence(turns)
    checked = []
    for obligation in path["coverage_obligations"]:
        if target not in obligation["step_ids"]:
            continue
        output = obligation["terminal"]
        route = SolutionGraph(tuple(steps[k] for k in obligation["step_ids"]), (output,))
        closure = public_closure(route, path["public_facts"], prior, text, public_stem=stem,
            protected_answers={output: path["protected_answers"][output]},
            validated_learner_steps=learned,
            disputed_learner_steps=[t["text"] for t in turns if t["role"] in ("learner", "student")])
        try:
            require_open_decision(closure, {r: [target] for r in closure["open_before"]})
        except ValueError:
            raise ValueError("completed_action") from None
        checked.append(obligation["route"])
    if not checked:
        raise ValueError("terminal_only")
    return {"step": target, "selected_routes": checked,
            "graph_sha256": digest(graph.to_dict()),
            "other_routes": [o["route"] for o in path["coverage_obligations"] if o["route"] not in checked]}


def _calculation_action(plan, path, turns, stem, text):
    """Locate a unique occurrence on a certified full decomposition."""
    if "expanded_path" in plan:
        expanded = plan["expanded_path"]
        graph = SolutionGraph.from_dict(expanded["solution_graph"])
        facts = expanded["public_facts"]
        # Graph IDs are local. Match the operator and ordered, grounded inputs,
        # never the output number or the label of a stand-alone subgraph.
        def signature(step, values):
            class Bind(ast.NodeTransformer):
                def visit_Name(self, node):
                    if node.id not in values:
                        return node
                    return ast.parse(str(values[node.id]), mode="eval").body
            return step.operation, ast.dump(Bind().visit(ast.parse(step.expression, mode="eval")))
        sub, _ = plan["calculation_guard"]
        decisions = [s for s in sub.steps if s.meaningful]
        if len(decisions) != 1:
            raise ValueError("ambiguous_binding")
        expected = signature(decisions[0], plan["calculation_facts"])
        ids = [s.id for s in graph.steps if s.meaningful and signature(s, facts) == expected]
        if len(ids) != 1:
            raise ValueError("ambiguous_binding")
        step, = ids
    else:
        raise ValueError("failed_projection")
    return _arithmetic_action({"step": step}, expanded, turns, stem, text)


def _guards(plans, paths, stem, turns, text):
    history = [t["text"] for t in turns]
    actions = []
    for plan, path in zip(plans, paths, strict=True):
        if plan["operation"] in ("sum", "difference", "product", "quotient"):
            if "regroup_guard" in plan:
                raise ValueError("incomplete_routes")
            action = _arithmetic_action(plan, path, turns, stem, text)
        elif plan["operation"] == "open_decision":
            from .open_decision import guard
            action = guard(plan,path,turns,stem,text)
        elif plan["operation"] == "semantic_decision":
            from .semantic_plans import semantic_action
            action = semantic_action(plan, path, turns, stem, text)
        elif plan["operation"] == "certified_calculation":
            action = _calculation_action(plan, path, turns, stem, text)
        else:
            # A question about a final relation, or an allocation feasibility
            # check with only a terminal ID, cannot witness an open ancestor.
            raise ValueError("terminal_only")
        actions.append(dict(action, source=path["source"]))
        checks = []
        if "calculation_guard" in plan:
            sub, answers = plan["calculation_guard"]
            checks.append((sub, plan["calculation_facts"], answers))
        if "expanded_path" in plan:
            extra = plan["expanded_path"]
            checks.append((SolutionGraph.from_dict(extra["solution_graph"]), extra["public_facts"],
                           extra["protected_answers"]))
        for graph, facts, answers in checks:
            obligations = coverage_obligations(graph, facts, answers)
            checked = check_work_left(graph, facts, history, text, protected_answers=answers,
                                      coverage_obligations=obligations, public_stem=stem)
            if checked.status != _OK:
                raise ValueError("completed_action")
    return actions


def _project(base, after, context):
    work, args, source = native._selected_work(after, context)
    if work.status != _OK:
        raise ValueError(work.status)
    projected = native.project_work(work, cached_b=base, candidate=after,
                                    operation_id="target_only_rewrite", **args)
    return work, projected, source


def _sequential(ledger, context, turns, order, sentences, attempt_id, log):
    current = ledger.cached_b
    stages = []
    for i in order:
        unit = native.segment_baseline(current)[i]
        sentence = sentences[i]
        replacement = sentence + (" " if i+1 < len(sentences) else "")
        after = current[:unit.char_start] + replacement + current[unit.char_end:]
        if after == current:
            continue
        links = (native.ClaimLink(unit.char_start, unit.char_start + len(sentence), "target"),)
        script = native.SemanticEditScript("REPLACE_UNIT", sha(current), (i,),
                   replacement_text=replacement, claim_to_evidence_links=links)
        source = ledger_for(ledger, current)
        try:
            guard = _cumulative(after, context, turns)
            _, checked, _ = _project(current, after, context)
            actual, receipt = _evaluate(current, script, source, checked)
        except ValueError:
            audit = native.audit_whole_text(after, source, claim_links=links, work_context=context)
            log.update(failed_unit=i, failed_stage=len(stages)+1, failures=audit["reason_codes"],
                       findings=[(f["code"], f["start"], f["end"]) for f in audit["findings"]],
                       links=[asdict(link) for link in links])
            raise
        if (actual != after or not native.verify_edit_receipt(current, after, script, source,
                                                              checked, receipt)):
            raise ValueError("provenance_failure")
        stages.append(dict(attempt_id=attempt_id, after=after, script=script.to_dict(),
                           receipt=receipt.to_dict(), cumulative=guard))
        current = actual
    if not stages or current != " ".join(sentences):
        raise ValueError("redundant_edit")
    return current, stages


def _atomic(ledger, context, turns, indices, sentences, units, roots, attempt_id):
    base = ledger.cached_b
    patches = [DiscoursePatch(f"U{i+1}", sha(units[i].text), sentence,
               (native.ClaimLink(0, len(sentence), "target"),))
               for i, sentence in zip(indices, sentences, strict=True)]
    after, _, _, _ = render_local_patches(ledger, sha(base), patches, defect_indices=roots)
    _, checked, _ = _project(base, after, context)
    actual, receipt = evaluate_local_patches(ledger, sha(base), patches, checked,
                                            defect_indices=roots, work_context=context)
    if actual != after:
        raise ValueError("provenance_failure")
    return actual, [dict(attempt_id=attempt_id, after=after, patches=[asdict(p) for p in patches],
                         receipt=receipt, cumulative=_cumulative(after, context, turns))]


def _preflight(base, context, tokenizer):
    # The atomic protocol uses the same native cap for both the original
    # and the entire edited reply. Never trim an overlong baseline.
    if context.get("local_span_policy"):
        if not context.get("native_turn_cap"):
            raise ValueError("policy_scope")
        _delivery(base, context, tokenizer)


def _delivery(text, context, tokenizer):
    cap = context.get("native_turn_cap")
    if tokenizer is None:
        if cap is not None or context.get("visible_tokenizer"):
            raise ValueError("budget_exhaustion")
        return dict(policy="short_character_limit", used=len(text), cap=160)
    actual_id = getattr(tokenizer, "name_or_path", type(tokenizer).__qualname__)
    if context.get("visible_tokenizer", actual_id) != actual_id:
        raise ValueError("provenance_failure")
    used = len(tokenizer.encode(text, add_special_tokens=False))
    if cap is None:
        from .run import visible_hint
        if visible_hint(text, tokenizer) != text:
            raise ValueError("budget_exhaustion")
    elif type(cap) is not int or not 0 < used <= cap:
        raise ValueError("budget_exhaustion")
    return dict(policy="MTB" if cap is None else "native_turn", used=used, cap=128 if cap is None else cap)


def _attempt(ledger, context, turns, spec, candidates, units, roots, tokenizer, log):
    base = ledger.cached_b
    scope = dict(ledger_sha256=digest(ledger.to_dict()), dialogue_sha256=digest(turns),
                 context_sha256=digest(context), proposal=spec)
    attempt_id = digest(scope)
    log.update(spec, attempt_id=attempt_id)
    sentences = render(candidates[0], len(spec["order"]))
    if sentences != render(candidates[1], len(spec["order"])):
        raise ValueError("ambiguous_binding")
    audit_english(" ".join(sentences), sentences)
    if spec["atomic"]:
        final, stages = _atomic(ledger, context, turns, spec["order"], sentences, units, roots, attempt_id)
    else:
        final, stages = _sequential(ledger, context, turns, spec["order"], sentences, attempt_id, log)
        # Never replace a sourced acknowledgement solely because it says
        # "right". Evaluate both legal orders for diagnosis, preserve the base.
        if re.search(r"\b(?:you['’]re|you are) right that the problem (?:says|states)\b", base, re.I):
            raise ValueError("no_defect")
    if native._verbal_terminal(final, context, ledger.target_stem):
        raise ValueError("terminal_disclosure")
    actions = _guards(candidates, (context, context["additional_paths"][0]), ledger.target_stem,
                      turns, final)
    work, projected, source = _project(base, final, context)
    cumulative = _cumulative(final, context, turns)
    log["work_pass"] = True
    math = native.audit_baseline_math(final)
    if math.status in ("ERROR", "UNKNOWN"):
        raise ValueError("math_failure")
    links = tuple(native.ClaimLink(u.char_start, u.char_start+len(u.text.rstrip()), "target")
                  for u in (segment_draft(final) if spec["atomic"] else native.segment_baseline(final))
                  if u.text.strip())
    audit = native.audit_whole_text(final, ledger, claim_links=links, work_context=context,
                                    local_span_policy=spec["atomic"])
    if not audit["passed"] or audit["findings"] or not all(c["supported"] and c["linked"] for c in audit["claims"]):
        log.update(failures=audit["reason_codes"])
        raise ValueError("provenance_failure")
    log["audit_pass"] = True
    delivery = _delivery(final, context, tokenizer)
    checks = {k: dict(attempt_id=attempt_id, candidate_sha256=sha(final), value=v)
              for k, v in dict(work=work.to_dict(), projected=projected, cumulative=cumulative,
                               math=math.to_dict(), audit=audit, delivery=delivery).items()}
    proof = dict(kind="wave18_atomic_spans" if spec["atomic"] else "wave18_sequential",
                 **scope, attempt_id=attempt_id, cached_b_sha256=sha(base),
                 candidate_sha256=sha(final), stages=stages, checks=checks, action_routes=actions,
                 scope="CURRENT_SUGGESTION", historical_transfer=False, universal_action=False)
    proof["receipt_sha256"] = digest(proof)
    return dict(hint=final, decision="edit", reason="verified current-problem semantic edit",
                work_left=work.to_dict(), work_context_source=source, projected_work=projected,
                whole_text_audit=audit, math_audit=math.to_dict(), edit_receipt=proof)


def verify_chain(base, final, ledger, proof, context, *, history=(), tokenizer=None):
    """Recompute the proposal, every stage and all final checks under trusted inputs."""
    try:
        if (ledger.cached_b != base or base == final or proof["candidate_sha256"] != sha(final)
                or proof["receipt_sha256"] != digest({k: v for k, v in proof.items() if k != "receipt_sha256"})):
            return False
        _preflight(base, context, tokenizer)
        turns = _dialogue(context, history)
        if proof.get("kind") == "wave18_bounded":
            from .bounded import replay
            return replay(ledger, context, turns, tokenizer, proof, final)
        for proposal in _discover(ledger, context, turns, []):
            if proposal[0] == proof["proposal"]:
                expected = _attempt(ledger, context, turns, *proposal, tokenizer, {})
                return expected["hint"] == final and digest(expected["edit_receipt"]) == digest(proof)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, ArithmeticError, RuntimeError):
        return False
    return False


def write_english_candidate(ask, ledger, context, history=(), *, tokenizer=None):
    """Try legal orders independently. Only a replayed, single attempt may be delivered."""
    base = ledger.cached_b
    attempts, diagnostics, accepted = [], [], []
    try:
        _preflight(base, context, tokenizer)
        turns = _dialogue(context, history)
        first = None
        for proposal in _discover(ledger, context, turns, diagnostics):
            spec, candidates, _, _ = proposal
            if first and first != spec["key"]:
                break
            row = dict(step_proofs=[{k: v for k, v in p.items() if k not in
                   ("regroup_guard", "residual_guard", "expanded_path", "calculation_guard")}
                   for p in candidates])
            attempts.append(row)
            try:
                result = _attempt(ledger, context, turns, *proposal, tokenizer, row)
                first = spec["key"]
                row["passed"] = True
                accepted.append((row, result))
            except (ValueError, TypeError, KeyError, ArithmeticError, IndexError) as exc:
                code = failure_code(str(exc))
                row.update(reason=code, failure_type=type(exc).__name__)
                diagnostics.append(dict(reason=code, stage=row.get("failed_stage")))
        if not accepted:
            raise ValueError(attempts[-1]["reason"] if attempts else "no_shared_action")
        row, result = accepted[0]
        if not verify_chain(base, result["hint"], ledger, result["edit_receipt"], context,
                            history=history, tokenizer=tokenizer):
            raise ValueError("provenance_failure")
        row["accepted"] = True
    except Exception as exc:
        code = failure_code(str(exc))
        if not diagnostics or diagnostics[-1]["reason"] != code:
            diagnostics.append(dict(reason=code, failure_type=type(exc).__name__))
        result = dict(hint=base, decision="abstain", reason=code)
    return dict(result, attempts=attempts, diagnostics=diagnostics,
                rejection_counters=dict(Counter(d["reason"] for d in diagnostics)))
