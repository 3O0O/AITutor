"""Bind private formal proofs to the exact public strings consumed by Module 2."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import re
import unicodedata

from ..epistemic_v3 import EvidenceLedger, audit_whole_text
from ..formal_v3 import audit_baseline_math, check_work_left
from ..formal_v3.ir import ExecutableProblemGraph, SolutionGraph, canonical_hash
from ..formal_v3.work_left_guard import (coverage_obligations as enumerate_coverage, public_closure,
                                         require_open_decision)
from ..formal_v3.transfer_verify_v3 import verify_transfer_v3


def text_sha256(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def _sealed(receipt, version):
    data = dict(receipt) if isinstance(receipt, Mapping) else receipt.to_dict()
    if (data.get("schema_version") != version
            or data.get("sha256") != canonical_hash({k: v for k, v in data.items() if k != "sha256"})):
        raise ValueError("formal receipt schema or commitment mismatch")
    return data


def _aligned_graphs(pair):
    """Consume a trusted compiler's alignment, checking both committed graph digests."""
    if not pair or pair.get("alignment", {}).get("status") != "VERIFIED":
        return ()
    graphs = {}
    for side in ("primary", "independent"):
        graph = ExecutableProblemGraph.from_dict(pair[side])
        trace = pair.get("compilation_attempts", {}).get(side, [])
        result = pair["alignment"].get(side + "_result") or {}
        if not (result.get("status") == "VERIFIED" and trace
                and trace[-1].get("admitted") is True and trace[-1].get("graph_sha256") == graph.sha256):
            return ()
        graphs[graph.sha256] = graph
    return tuple(graphs.values())


def verify_aligned_subgraph_transfer(anchor_pair, target_pair, *, timeout_ms=2000):
    """Return an algebraic proof with an independent decision verdict.

    An alignment commits both encodings. For a universal action we require
    *all* representations to agree on the action, its bindings, and the
    solution DAG. Unknown correspondence cannot be resolved by picking the
    most convenient successful representation.
    """
    anchors, targets = _aligned_graphs(anchor_pair), _aligned_graphs(target_pair)
    if not anchors or not targets:
        return None
    checked = [verify_transfer_v3(a, t, timeout_ms=timeout_ms) for a in anchors for t in targets]
    relations = [c for c in checked if c.status == "VERIFIED"]
    if not relations:
        return checked[0]
    first = relations[0]
    def key(c):
        return canonical_hash([c.operation, c.decision_binding, c.matched_decision_ids_by_route,
                               c.subgraph["ordered_target_slots"], c.coverage_obligations,
                               c.subgraph["anchor_solution_sha256"], c.subgraph["target_solution_sha256"]])
    if not any(c.decision_status == "VERIFIED" for c in relations):
        return first
    if (len(relations) == len(checked) and all(c.decision_status == "VERIFIED" and key(c) == key(first)
                                               for c in relations)
            and len({a.stem for a in anchors}) == len({t.stem for t in targets}) == 1):
        return first
    reason = "incomplete_routes: no common action across the committed representations"
    downgraded = replace(first, reason="algebraic relation only. " + reason, decision_status="UNKNOWN",
                         decision_reason=reason, unfinished_target_operation=None,
                         matched_decision_ids_by_route={}, decision_binding={})
    return replace(downgraded, sha256=canonical_hash({k:v for k,v in downgraded.to_dict().items()
                                                     if k != "sha256"}))


def bound_graph(pair, digest):
    return next(g for g in _aligned_graphs(pair) if g.sha256 == digest)


def add_symbolic_work_context(context, target_pair, receipt):
    """Rebuild the proved route alongside every pre-existing disclosure guard."""
    if receipt.get("status") != "VERIFIED" or "subgraph" not in receipt:
        return context
    from ..formal_v3.dag_solution_graph import synthesize_dag
    graph = bound_graph(target_pair, receipt["target_sha256"])
    dag = synthesize_dag(graph, timeout_ms=receipt["timeout_ms"])
    if dag.solution.sha256 != receipt["subgraph"]["target_solution_sha256"]:
        raise ValueError("different target solution DAG")
    paths = []
    for representation in _aligned_graphs(target_pair):
        route = synthesize_dag(representation, timeout_ms=receipt["timeout_ms"])
        obligations = list(enumerate_coverage(route.solution, route.public_facts, route.protected_answers))
        if (receipt.get("decision_status") == "VERIFIED" and
                (route.solution.sha256 != dag.solution.sha256 or obligations != receipt["coverage_obligations"])):
            raise ValueError("incomplete symbolic representation coverage")
        paths.append(dict(solution_graph=route.solution.to_dict(), public_facts=route.public_facts,
                          protected_answers=route.protected_answers, coverage_complete=bool(obligations),
                          coverage_obligations=obligations, representation_sha256=representation.sha256,
                          source="verified_constraint_dag"))
    if context["source"] == "no_grounded_path":
        return {**paths[0], "public_stem": graph.stem, "additional_paths": paths[1:]}
    return {**context, "additional_paths": [*context["additional_paths"], *paths]}


def symbolic_change_cues(data, target):
    """Realize a proved change without passing private terminal formulas to a writer."""
    groups = []
    for field, value in data["changed_conditions"].items():
        aliases = []
        if field == "objective":
            aliases = {"minimize": ["至少", "最小", "minimum"], "maximize": ["至多", "最大", "maximum"],
                       "exact": ["确切数量", "exact quantity"]}.get(value, [])
        elif field == "requested_arity":
            size = len(target.requested_slots)
            aliases = (["只求一个量", "只需要求", "single requested quantity"] if size == 1 else
                       [f"依次求出{size}个量", "按题目顺序", "in the requested order"])
        elif field in {"rate_units", "requested_units"}:
            aliases = [str(value)]
            if "/" in str(value):
                num, den = str(value).split("/", 1)
                aliases.append(f"每{den}多少{num}")
        elif field == "stock_conservation":
            aliases = (["总数不变", "总量不变", "total is conserved"] if value == "total is conserved" else
                       ["总数改变", "总量变化", "两边的增减不同", "net change of both stocks"])
        elif field == "requested_change":
            aliases = ["比原来增加", "现在与原来的差", "最后减去原来", "change from the initial quantity"]
        elif field == "target_complement":
            aliases = ["两者都没有", "都不属于", "用总数减去并集", "neither"]
        elif field == "offset_polarity":
            aliases = (["两次都有剩余", "两种分法都有剩余", "two surpluses"]
                       if value == "two offsets with the same sign" else ["一盈一亏", "一剩一缺", "surplus and deficit"])
        elif field == "target_scale":
            aliases = ["按新的数量和时间", "用新的份数换算", "rescale the unit rate"]
        elif field == "requested_coordinate":
            aliases = (["较大的量", "较多的那个", "larger quantity"] if str(value).startswith("larger") else
                       ["较小的量", "较少的那个", "smaller quantity"])
        elif field == "target_final_projection":
            # Source citations can name the last public seating rule, for
            # example. Never hand a closed solver expression to the generator.
            literals = set(re.findall(r"\d+", str(value)))
            clauses = re.split(r"[，,。；;？?！!]", target.stem.replace("$", ""))
            cited = [c.strip() for c in clauses if 3 <= len(c.strip()) <= 80 and
                     literals.intersection(re.findall(r"\d+", c)) and
                     not re.search(r"[=+×÷*/]|\\times|\\div", c)]
            aliases = cited[-1:] or ["按最后一个条件", "evaluate the final requested quantity"]
        elif field == "place_scale":
            aliases = ["按新的位数移动", "本题的位值", "target place-value scale"]
        else:
            aliases = [str(value)]
        groups.append(aliases)
    return groups


def _symbolic_cues(data, ledger, target):
    historical = [s.verbatim_text for s in ledger.licenses if s.evidence_id not in {"target", "outcome"}]
    bridges = [p for p in data["bridge_cues"] if any(p in s for s in historical)]
    if ledger.observed_work:
        bridges.extend(s.verbatim_text for s in ledger.licenses if s.evidence_id == "observed")
    return (data["operation_cues"], list(dict.fromkeys(bridges)),
            symbolic_change_cues(data, target))


def build_ledger(*, learner_id, target_qid, target_stem, cached_b, anchor_qid=None,
                 anchor_stem="", outcome=None, observed_record=None, transfer=None,
                 verified_problem_facts=(), target_entities=(), anchor_entities=(),
                 required_target_groups=(), tutor_solution=""):
    """Only typed learner records and verified transfer witnesses add licenses.

    verified_problem_facts, if supplied, are strings from an independent verifier,
    never unverified statements proposed by the writer.
    """
    cert = _sealed(transfer, "transfer.v3.1") if transfer is not None else {}
    nums = cert.get("licensed_witness_numerals", ()) if cert.get("status") == "VERIFIED" else ()
    fields = dict(anchor_qid=anchor_qid, anchor_stem=anchor_stem, cached_b=cached_b,
                  outcome=outcome, licensed_witness_numerals=tuple(nums),
                  verified_problem_facts=verified_problem_facts, tutor_solution=tutor_solution,
                  target_entities=target_entities, anchor_entities=anchor_entities,
                  required_target_groups=required_target_groups)
    if observed_record is not None:
        return EvidenceLedger.from_observed_record(learner_id, target_qid, target_stem,
                                                   record=observed_record, **fields)
    return EvidenceLedger(learner_id, target_qid, target_stem, **fields)


@lru_cache(maxsize=256)
def baseline_defects(cached_b):
    """Return the exact defective cache literals, restoring mathematical typography."""
    claims = [x["text"] for x in audit_baseline_math(cached_b).claims if x["correct"] is False]
    if not claims:
        return ()
    # Module 1 audits normalized mathematics. The value scorer tests membership
    # in the original text, so preserve the source interval of each normalized glyph.
    chars, starts, ends = [], [], []
    replacements = {r"\times": "*", r"\div": "/", "$": ""}
    offsets = 0
    while offsets < len(cached_b):
        original = next((k for k in replacements if cached_b.startswith(k, offsets)), cached_b[offsets])
        norm = replacements.get(original, unicodedata.normalize("NFKC", original)
                                .translate(str.maketrans("×÷−", "*/-")))
        chars.append(norm)
        starts.extend([offsets] * len(norm))
        ends.extend([offsets + len(original)] * len(norm))
        offsets += len(original)
    normalized = "".join(chars)
    output = []
    for claim in claims:
        pos = normalized.find(claim)
        if pos < 0:
            raise ValueError("verified baseline defect has no corresponding cache interval")
        literal = cached_b[starts[pos]:ends[pos + len(claim) - 1]]
        if literal not in output:
            output.append(literal)
    return tuple(output)


def project_work(work, *, cached_b, candidate, operation_id, solution_graph, public_facts=(),
                 prior_disclosures=(), protected_answers=None, coverage_complete=True, public_stem="", strategy_transfer=None,
                 validated_learner_steps=(), coverage_obligations=None):
    """Recompute on the exact context before adding the public string commitments.

    protected_answers may contain locally solved values and their aliases only.
    The work denominator counts distinct meaningful steps on the guard's selected,
    least-work path to the most exposed blank.
    """
    data = _sealed(work, "vceg.work_left.v1")
    checked = check_work_left(solution_graph, public_facts, prior_disclosures, candidate,
                              protected_answers=protected_answers, coverage_complete=coverage_complete, public_stem=public_stem,
                              validated_learner_steps=validated_learner_steps, coverage_obligations=coverage_obligations)
    if data["sha256"] != checked.sha256:
        raise ValueError("work-left receipt belongs to a different candidate, graph or disclosure context")
    ids = set(checked.witness_path)
    total = sum(step.meaningful is True and step.id in ids for step in solution_graph.steps)
    remaining = list(checked.unfinished_decisions)
    if len(remaining) > total or not isinstance(operation_id, str) or not operation_id.strip():
        raise ValueError("invalid work-left path or operation")
    binding = {}
    if strategy_transfer is not None:
        transfer = _sealed(strategy_transfer, "transfer.v3.1")
        if transfer["status"] != "VERIFIED" or transfer["operation"] != operation_id:
            raise ValueError("strategy replacement requires a verified transfer for the selected operation")
        if "subgraph" in transfer:
            _matched_closure(transfer, solution_graph, public_facts, protected_answers,
                             prior_disclosures, validated_learner_steps, candidate, public_stem)
        elif "decision_status" in transfer:
            _proposal_closure(transfer, prior_disclosures, validated_learner_steps, candidate)
        elif not transfer.get("unfinished_target_operation"):
            raise ValueError("missing historical action")
        binding["strategy_transfer_sha256"] = transfer["sha256"]
    return dict(**binding, status="PASS" if not checked.blocked else "FAIL",
                cached_b_sha256=text_sha256(cached_b), candidate_sha256=text_sha256(candidate),
                operation_id=operation_id, remaining_decisions=remaining, total_decisions=total,
                answer_disclosed=checked.status == "LITERAL_ANSWER_LEAK",
                terminal_expression_supplied=checked.status == "TERMINAL_SETUP_DISCLOSURE",
                protected_blank_filled=checked.status == "LITERAL_ANSWER_LEAK")


def _phrases(items):
    if not isinstance(items, (list, tuple)) or any(type(x) is not str or not x.strip() for x in items):
        raise ValueError("cue realization must be an array of nonempty phrases")
    return list(items)


def observed_comparisons(ledger, baseline, rewrite):
    """Identify which licensed learner-work spans are already grounded in each control."""
    span = next((s for s in ledger.licenses if s.evidence_id == "observed"), None)
    if span is None:
        return {}
    controls = {}
    for text in dict.fromkeys((baseline, rewrite)):
        claims = audit_whole_text(text, ledger)["claims"]
        controls[text_sha256(text)] = [[c["source_start"], c["source_end"]] for c in claims
            if c["supported"] and c["evidence_class"] == "OBSERVED_LEARNER_STEP"
            and c["qid"] == span.qid]
    return {"qid": span.qid, "start": span.span_start, "text": span.verbatim_text,
            "grounded_ranges": controls}


def project_receipts(*, transfer, work, cached_b, candidate, no_history_rewrite, ledger,
                     target_graph, operation_cues=None, bridge_cues=None, changed_conditions=None,
                     public_facts=(), prior_disclosures=(), protected_answers=None,
                     coverage_complete=True, anchor_graph=None, proposal=None, solution_graph=None, public_stem="",
                     strategy_replacement=False, validated_learner_steps=(), coverage_obligations=None):
    """Project trusted producer outputs; mismatched bindings cannot acquire fresh hashes."""
    data = _sealed(transfer, "transfer.v3.1")
    if (data["target_sha256"] != target_graph.sha256 or target_graph.stem != ledger.target_stem
            or ledger.cached_b != cached_b):
        raise ValueError("transfer, target stem or cache binding mismatch")
    if anchor_graph is not None and (data["anchor_sha256"] != anchor_graph.sha256
                                     or anchor_graph.stem != ledger.anchor_stem):
        raise ValueError("transfer anchor graph or evidence stem mismatch")
    if "subgraph" in data:
        if anchor_graph is None or proposal is not None:
            raise ValueError("symbolic projection requires its bound mathematical graphs")
        expected = _symbolic_cues(data, ledger, target_graph)
        for supplied, proved in zip((operation_cues, bridge_cues, changed_conditions), expected):
            if supplied is not None and supplied != proved:
                raise ValueError("cue vocabulary differs from verified symbolic transfer")
        operation_cues, bridge_cues, changed_conditions = expected
        from ..formal_v3.dag_solution_graph import synthesize_dag
        dag = synthesize_dag(target_graph, timeout_ms=data["timeout_ms"])
        if dag.solution.sha256 != data["subgraph"]["target_solution_sha256"]:
            raise ValueError("symbolic target DAG commitment mismatch")
        decision = _matched_closure(data, dag.solution, dag.public_facts, dag.protected_answers,
                                    prior_disclosures, validated_learner_steps, candidate, target_graph.stem)
        replay = verify_transfer_v3(anchor_graph, target_graph, timeout_ms=data["timeout_ms"])
        if replay.sha256 != data["sha256"]:
            raise ValueError("symbolic replay differs from committed decision")
        derived_work = check_work_left(dag.solution, dag.public_facts, prior_disclosures, candidate,
                                       validated_learner_steps=validated_learner_steps,
                                       protected_answers=dag.protected_answers,
                                       coverage_complete=coverage_complete, public_stem=public_stem)
        if derived_work.blocked and _sealed(work, "vceg.work_left.v1")["status"] == "MEANINGFUL_WORK_PRESERVED":
            raise ValueError("symbolic target DAG blocks this edit")
        if solution_graph is None:
            solution_graph, public_facts, protected_answers = dag.solution, dag.public_facts, dag.protected_answers
    elif data["status"] == "VERIFIED":
        if proposal is None or anchor_graph is None:
            raise ValueError("missing bound transfer proposal")
        replay = verify_transfer_v3(anchor_graph, target_graph, proposal, timeout_ms=data["timeout_ms"])
        if replay.sha256 != data["sha256"]:
            raise ValueError("different or unbound action proof")
        decision = _proposal_closure(data, prior_disclosures, validated_learner_steps, candidate)
    if not isinstance(changed_conditions, (list, tuple)):
        raise ValueError("expected changed-condition cue groups")
    changes = [_phrases(aliases) for aliases in changed_conditions]
    if any(not group for group in changes):
        raise ValueError("empty changed-condition realization")
    if proposal is not None and (canonical_hash(proposal) != data["proposal_sha256"] or
                                 len(proposal.changed_conditions) != len(changes)):
        raise ValueError("transfer proposal or changed-condition count mismatch")
    nums = data["licensed_witness_numerals"] if data["status"] == "VERIFIED" else []
    if tuple(nums) != ledger.licensed_witness_numerals:
        raise ValueError("ledger witness numerals differ from verified transfer")
    if data["status"] == "VERIFIED" and not ledger.anchor_qid:
        raise ValueError("a verified historical transfer requires pinned evidence")
    projected = dict(status=data["status"], cached_b_sha256=text_sha256(cached_b),
                     candidate_sha256=text_sha256(candidate),
                     no_history_rewrite_sha256=text_sha256(no_history_rewrite),
                     target_sha256=text_sha256(ledger.target_stem), operation_id=data["operation"],
                     operation_cues=_phrases(operation_cues), bridge_cues=_phrases(bridge_cues),
                     changed_conditions=changes, baseline_defects=list(baseline_defects(cached_b)))
    if "subgraph" in data:
        projected["symbolic_relation_proved"] = True
    if data["status"] == "VERIFIED":
        projected.update(decision)
        projected["matched_decision_ids_by_route"] = data["matched_decision_ids_by_route"]
    if ledger.observed_work:
        projected["learner_evidence"] = observed_comparisons(ledger, cached_b, no_history_rewrite)
    if strategy_replacement:
        projected["transfer_receipt_sha256"] = data["sha256"]
    return projected, project_work(work, strategy_transfer=transfer if strategy_replacement else None, cached_b=cached_b, candidate=candidate,
                                   operation_id=data["operation"], solution_graph=solution_graph or target_graph.solution,
                                   public_facts=public_facts, prior_disclosures=prior_disclosures,
                                   protected_answers=protected_answers, coverage_complete=coverage_complete, public_stem=public_stem,
                                   validated_learner_steps=validated_learner_steps, coverage_obligations=coverage_obligations)


def _matched_closure(transfer, graph, facts, answers, history, learner, candidate, stem):
    """Bind the exact candidate to the same decision, before and after it."""
    if transfer.get("decision_status") != "VERIFIED" or not transfer.get("unfinished_target_operation"):
        raise ValueError("verified relation has no actionable matched decision")
    action = transfer["unfinished_target_operation"]
    if (graph.sha256 != transfer["subgraph"]["target_solution_sha256"]
            or list(graph.requested_outputs) != transfer["reachable_terminals"]
            or action["step_id"] != transfer["decision_binding"].get("step_id")
            or any(ids != [action["step_id"]] for ids in transfer["matched_decision_ids_by_route"].values())):
        raise ValueError("action and solution DAG binding mismatch")
    closure = public_closure(graph, facts, history, candidate, protected_answers=answers,
                             validated_learner_steps=learner, public_stem=stem,
                             coverage_obligations=transfer["coverage_obligations"])
    require_open_decision(closure, transfer["matched_decision_ids_by_route"])
    # A cue belonging only to an old example does not elicit a target choice.
    patterns = {
        "add": r"\b(?:add|sum|combine|together|total)\b|一起|相加|合并|合计|总数|分类",
        "subtract": r"\b(?:subtract|difference|fewer|less|intervals?)\b|减|差|间隔",
        "multiply": r"\b(?:multiply|product|groups?)\b|乘|积|几组",
        "divide": r"\b(?:divide|share|quotient)\b|除|平分|商",
    }
    from ..formal_v3.work_left_guard import _target_scope
    current = _target_scope(candidate)
    questions = re.findall(r"[^.。!?！？]*[?？]", current)
    cue = patterns[action["operation"]]
    # In this fragment the learner has to select the operands. Numeric
    # prescriptions, assertions and questions about different operands fail.
    selector = r"\b(?:which|what) (?:two )?(?:quantities|amounts|numbers|terms|values|groups)\b|哪|哪些|如何|怎样|什么"
    if not any(re.search(cue, clause, re.I) and re.search(selector, clause, re.I)
               and not re.search(r"\d", clause) for clause in questions):
        raise ValueError("candidate does not elicit the matched choice")
    return closure


def _proposal_closure(transfer, history, learner, candidate):
    binding = transfer.get("decision_binding")
    if not binding or transfer.get("decision_status") != "VERIFIED":
        raise ValueError("verified relation has no actionable matched decision")
    graph = SolutionGraph.from_dict(binding["solution"])
    action = transfer["unfinished_target_operation"]
    if (not action or action["step_id"] != binding["step_id"]
            or any(ids != [action["step_id"]] for ids in transfer["matched_decision_ids_by_route"].values())):
        raise ValueError("mismatched proposal action")
    closure = public_closure(graph, binding["facts"], history, candidate,
                             protected_answers=binding["protected_answers"],
                             validated_learner_steps=learner, public_stem=binding["public_stem"],
                             coverage_obligations=transfer["coverage_obligations"])
    require_open_decision(closure, transfer["matched_decision_ids_by_route"])
    from ..formal_v3.work_left_guard import _target_scope
    cues = {
        "factor": r"公因[数子式]|共同因数|\bfactors?\b",
        "signed_balance": r"正号|负号|减数|\bsigns?\b",
        "relative_speed": r"速度差|相对速度|\brelative speed\b",
        "assume_one_type": r"假如|假设|都[是为]|\bassume\b",
        "inclusion_exclusion": r"重复|两次|容斥|\boverlap\b",
        "deduplicate": r"重复|两次|容斥|\boverlap\b",
        "ratio_share": r"比例|份数|\bratio\b",
    }
    op = transfer["operation"]
    current = _target_scope(candidate)
    if op not in cues or not any(re.search(cues[op], text, re.I)
                                 for text in re.findall(r"[^.。!?！？]*[?？]", current)):
        raise ValueError("candidate does not elicit the matched choice")
    if op == "factor":
        # Both a supplied divisor and a stated divisibility fact can close
        # factor selection. Keep the operand lists themselves permissible.
        supplied = (r"(?:factor(?: out)?|divisible by)\s*(?:is\s*)?\d+|"
                    r"(?:提出|提取|整除|(?:公|共同)因数(?:是|为)?)\s*\d+|"
                    r"\d+\s*(?:作[为]?公因数|的倍数|整除)")
        for text in (history, learner, candidate):
            for turn in ((text,) if isinstance(text, str) else text):
                if re.search(supplied, _target_scope(turn), re.I):
                    raise ValueError("matched factor choice already supplied")
    return closure
