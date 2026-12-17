"""Generate all matched arms for one episode, keeping the key outside this module."""
from __future__ import annotations

from fractions import Fraction

from ..epistemic_v3 import release_with_v3_gate, score_marginal_value, verify_edit_receipt
from ..epistemic_v3.discourse_rewriter import segment_baseline
from ..formal_v3.ir import ExecutableProblemGraph
from .transport_v3 import InvalidModelReply
from .bridge import (add_symbolic_work_context, bound_graph, build_ledger, project_receipts, text_sha256,
                     symbolic_change_cues, verify_aligned_subgraph_transfer)
from .formal_gen_v3 import compile_math_pair, normalized_check
from .pedagogy_r3 import pedagogical_view, transfer_flat
from .rewrite_gen_v3 import (_history_menu, _selected_work, public_anchor_facts,
                             release_record, work_context, write_candidate)

BASE, R, U, SIM, NORMAL, ALWAYS, FULL = (
    'VCEG_v3_'+suffix for suffix in ('Cached_b','NoHistory_Rewrite','Unfamiliar_Analogy',
                                     'SimGate','Normalized_v2','AlwaysVerified','Full'))


def _json_exact(obj):
    if isinstance(obj, Fraction):
        return obj.numerator if obj.denominator == 1 else str(obj)
    if isinstance(obj, (tuple,list)):
        return [_json_exact(x) for x in obj]
    if isinstance(obj, dict):
        return {k:_json_exact(v) for k,v in obj.items()}
    return obj


def _make_ledger(ep, row, *, history=False, transfer=None, facts=()):
    b = row['baseline']['cached_b']
    base = dict(learner_id=ep['uid'],target_qid=ep['current_qid'],
                target_stem=ep['target_question_public']['stem'],cached_b=b)
    anchor = ep['pinned_anchor']
    if not history or not anchor:
        return build_ledger(**base)
    dates = [(a['date'],a['qid'],True) for a in ep['top5_positive_anchors']]
    dates += [(t['date'],t['qid'],t['correct']) for t in ep['recent_history_compact']]
    outcomes = [correct for _,qid,correct in sorted(dates,key=lambda d:d[0]) if qid == anchor['qid']]
    observed = row['learner_work_spans']
    if len(observed) > 1:
        raise ValueError('unexpected second observed source')
    return build_ledger(**base,anchor_qid=anchor['qid'],anchor_stem=anchor['stem'],
                        observed_record=observed[0] if observed else None,
                        outcome=('correct' if outcomes[-1] else 'attempted') if outcomes else None,
                        transfer=transfer,verified_problem_facts=tuple(dict.fromkeys((*facts,*public_anchor_facts(anchor["stem"])))))


def _verified_facts(cert, proposal, source):
    if cert is None or cert.status != 'VERIFIED':
        return ()
    if cert.operation == 'factor':
        return (f'各项都有公因数{proposal.anchor_factor.factor}',)
    values = source['alignment']['primary_result']['witness']
    roles = {s['role']:values.get(s['name']) for s in source['primary']['symbols'] if s['role']}
    if cert.operation == 'signed_balance' and type(roles.get('positive_total')) is int:
        return (f"正号总和{roles['positive_total']}要减去负号各数之和的两倍",)
    if cert.operation == 'assume_one_type' and all(type(roles.get(k)) is int for k in ('count','base_rate')):
        return (f"假设{roles['count']}个都按每个{roles['base_rate']}计",)
    return ()


_CUES = {
    'signed_balance': ['负号','正负','减去','两倍'], 'factor':['公因数','共同因数','公因子','分配律'],
    'assume_one_type':['假设全是','假设都是','替换','假设所有'],
    'count_parts':['非增','分拆','从大到小','枚举'], 'replacement_increment':['替换','相差'],
    'relative_speed':['速度差','相对速度','追及','每小时缩短','速度相减'],
    'inclusion_exclusion':['重复计算','数了两次','重叠','减去重复','数了两遍'],
}
_CHANGES = {
    ('containers_distinguishable', False):['相同','一样','不区分','不计顺序'],
    ('containers_distinguishable', True):['不同','区分','顺序'],
    ('total_conserved', True):['总量不变','总数不变'], ('total_conserved', False):['总量改变','总数改变'],
    ('allow_empty_parts',False):['非空','至少','正整数'],
}


def _cues(proposal, ledger, primary, metadata):
    step = next(s for s in primary.solution.steps if s.id == proposal.target_step)
    def phrases(items):
        if not isinstance(items,(list,tuple)):
            return []
        return [v for v in items if isinstance(v,str) and 2 <= len(v.strip()) <= 120]
    operations = _CUES.get(proposal.operation) or phrases(step.cues) or phrases(metadata['operation_cues'])
    evidence = [*ledger.verified_problem_facts]
    if ledger.observed_work:
        evidence += [s.verbatim_text.rstrip('。？！') for s in ledger.licenses if s.evidence_id == 'observed']
    for cue in phrases(metadata['bridge_cues']):
        if any(cue in s.verbatim_text for s in ledger.licenses if s.evidence_id not in ('target','outcome')):
            evidence.append(cue)
    changes = []
    for field,value in proposal.changed_conditions.items():
        known = _CHANGES.get((field,value)) if isinstance(value,(str,int,bool)) else None
        changes.append(known or [f'{field}={value}'])
    return dict(operation_cues=operations,bridge_cues=evidence,changed_conditions=changes)


def _matches_normalized_outputs(normalized, context):
    alignment = normalized['alignment']
    if not alignment['aligned']:
        return False
    def quantity(value):
        try:
            return Fraction(str(value))
        except (ValueError, ZeroDivisionError):
            return str(value)
    answers = alignment['primary_result']['answer']
    ordered = tuple(map(quantity, answers if isinstance(answers,(tuple,list)) else [answers]))
    for path in (context,*context.get('additional_paths',[])):
        names = path['solution_graph']['requested_outputs']
        if any(name not in path['protected_answers'] for name in names):
            return False
        protected = tuple(quantity(path['protected_answers'][name]) for name in names)
        if not path['coverage_complete'] or ordered != protected:
            return False
    return True


def select_full_release(candidate, b, rewrite, transfer, work, ledger, protocol, *,
                        pipeline_sha256, policy_certificate=None, certificate_sha256=""):
    a = candidate["hint"]
    threshold = protocol["threshold"]
    stage = protocol["certification_stage"]
    require_certificate = protocol["require_deployment_certificate"]
    if type(require_certificate) is not bool or (not require_certificate and stage != "diagnostic_dev_unsealed"):
        raise ValueError("Uncertified release requires an explicit diagnostic development protocol")
    if policy_certificate and policy_certificate.get("threshold") != threshold:
        raise ValueError("Certificate threshold differs from locked protocol threshold")
    score = score_marginal_value(a, b, rewrite, transfer, work, candidate["whole_text_audit"])
    threshold_emit = score["eligible"] and score["score"] >= threshold
    baseline = b.encode("utf-8")
    full = baseline
    reason = "no verified candidate" if a == b else "marginal-value policy abstained"
    edit = candidate.get("edit_receipt", {})
    if require_certificate:
        full = release_with_v3_gate(baseline, a, rewrite, transfer, work, candidate.get("script", {}),
                                    ledger, edit, policy_certificate or {}, pipeline_sha256=pipeline_sha256,
                                    certificate_sha256=certificate_sha256)
        reason = ("certified frozen marginal-value policy" if full != baseline
                  else "deployment certificate or evidence rejected candidate")
    elif candidate["decision"] == "edit" and threshold_emit:
        if (transfer.get("target_sha256") == text_sha256(ledger.target_stem) and
                edit.get("whole_text_audit") == candidate["whole_text_audit"] and
                verify_edit_receipt(b, a, candidate["script"], ledger, work, edit)):
            full = a.encode("utf-8")
            reason = "verified edit passed the diagnostic marginal-value threshold"
        else:
            reason = "diagnostic edit receipt or target binding failed verification"
    if full not in (baseline, a.encode("utf-8")):
        raise ValueError("Release gate returned unrelated bytes")
    status = dict(certification_stage=stage, require_deployment_certificate=require_certificate,
                  certificate_present=bool(policy_certificate), threshold=threshold,
                  threshold_would_emit=threshold_emit, released=full != baseline,
                  deployment_risk_certified=bool(require_certificate and full != baseline))
    return full, score, status, reason


def build_episode(episode, condition, frozen_row, transport, protocol, *,
                  pipeline_sha256, policy_certificate=None, certificate_sha256=''):
    if condition != frozen_row['condition'] or episode['episode_id'] != frozen_row['episode_id']:
        raise ValueError('input condition or episode mismatch')
    if condition != 'observed_work' and frozen_row['learner_work_spans']:
        raise ValueError('unexpected learner span in outcome-only evidence')
    b = frozen_row['baseline']['cached_b']
    if text_sha256(b) != frozen_row['baseline']['cached_b_sha256']:
        raise ValueError('immutable cache digest mismatch')
    def ask(stage,system,payload):
        try:
            return transport.ask(f"{condition}/{episode['episode_id']}/{stage}",
                                 protocol['generation_model'],system,payload)
        except InvalidModelReply as exc:
            if stage.startswith(("target/", "anchor/")):
                raise
            field = 'abstain' if stage.startswith('rewrite/') else 'unsupported'
            return {field:str(exc)}

    question = episode['target_question_public']
    target = compile_math_pair(ask,'target',question['stem'],question.get('options'))
    anchor = episode['pinned_anchor']
    source = compile_math_pair(ask,'anchor',anchor['stem'],anchor.get('options')) if anchor else None
    transfer, cert, proposal = transfer_flat(None,source,target)
    symbolic = None
    if cert is None or cert.status != 'VERIFIED':
        symbolic = verify_aligned_subgraph_transfer(source, target)
        if symbolic is not None:
            cert, transfer, proposal = symbolic, symbolic.to_dict(), None
    normalized = normalized_check(frozen_row,question['stem'])
    context = work_context(frozen_row['baseline'],pedagogical_view(target),public_stem=question['stem'])
    if symbolic is not None and symbolic.status == 'VERIFIED':
        source_math = bound_graph(source, symbolic.anchor_sha256)
        target_math = bound_graph(target, symbolic.target_sha256)
        context = add_symbolic_work_context(context, target, transfer)
        facts = [cue for cue in cert.bridge_cues if cue in source_math.stem]
    else:
        facts = _verified_facts(cert, proposal, pedagogical_view(source))
    neutral = _make_ledger(episode, frozen_row)
    licensed = _make_ledger(episode,frozen_row,history=True,transfer=cert,
                            facts=facts)
    frozen_ledger = _make_ledger(episode, frozen_row, history=True)
    releases = {BASE:release_record(b,'baseline','frozen Cached_b',neutral,context)}
    releases[R] = write_candidate(ask,'rewrite/no_history','no_history',neutral,context,
                                  operation='target_only_rewrite')
    sim = frozen_row['releases']['VCEG_SimGate']
    releases[SIM] = release_record(sim['hint'], sim['decision'], 'frozen SimGate: '+sim['reason'],
                                   frozen_ledger,context)
    bound = _matches_normalized_outputs(normalized, context)
    normalized['protected_slots_match'] = bound
    if normalized['transfer']['status'] == 'PASS' and bound:
        mapping = frozen_row['proposed_mapping']
        releases[NORMAL] = write_candidate(
            ask,'rewrite/normalized_v2','historical',frozen_ledger,context,operation=mapping['anchor_op'],
            pedagogical={'anchor_operation':mapping['anchor_op'],'changed_conditions':mapping['changed_conditions'],
                         'role_correspondences':[pair for pair in mapping['role_correspondences']
                           if len(pair)==2 and str(pair[0]) in anchor['stem'] and str(pair[1]) in question['stem']]})
    else:
        reason = (normalized['transfer']['reason'] if normalized['transfer']['status'] != 'PASS'
                  else 'work guard does not bind all normalized solver outputs')
        releases[NORMAL] = release_record(b,'abstain',reason,frozen_ledger,context)
    if cert is not None and cert.status == 'VERIFIED':
        changes = (symbolic_change_cues(transfer, target_math) if symbolic is not None
                   else proposal.changed_conditions)
        releases[ALWAYS] = write_candidate(ask,'rewrite/verified','historical',licensed,context,
                                           operation=cert.operation, transfer_cert=cert, pedagogical={
                                               'operation':cert.operation,'changed_conditions':changes,
                                               'licensed_numerals':cert.licensed_witness_numerals})
    else:
        releases[ALWAYS] = release_record(b,'abstain',transfer['reason'],licensed,context)
    candidate = releases[ALWAYS]
    if condition == 'outcome_only':
        if candidate['decision'] == 'edit':
            length = len(candidate['script']['replacement_text'])
            matched = 'verified historical replacement'
        else:
            attempted = [a['replacement_length'] for a in candidate.get('attempts',[]) if a.get('replacement_length')]
            if attempted:
                length, matched = attempted[0], 'first attempted historical replacement'
            else:
                # Without a historical attempt, match the budget for one source
                # sentence plus one action in this same cache. The comparator
                # only receives the scalar length, never the historical source.
                lengths = [len(text) for _,text in _history_menu(frozen_ledger)]
                source_length = min(lengths) if lengths else 0
                length = min(120, max(len(u.text) for u in segment_baseline(b)) + source_length)
                matched = 'baseline unit + shortest available historical sentence (no attempted historical edit)'
        releases[U] = write_candidate(ask,'rewrite/unfamiliar','analogy',neutral,context,
                                      operation='unfamiliar_example', match_length=length, target_rewrite=releases[R])
        releases[U].update(length_reference=matched, match_length=length)

    a, rewrite = candidate['hint'], releases[R]['hint']
    projected, work = {}, {}
    if candidate['decision'] == 'edit':
        if symbolic is not None:
            primary, anchor_graph = target_math, source_math
            cues = {}
        else:
            primary, anchor_graph = (ExecutableProblemGraph.from_dict(pedagogical_view(p)['primary']) for p in (target,source))
            cues = _cues(proposal, licensed, primary, transfer)
        rechecked, args, _ = _selected_work(a,context)
        projected, work = project_receipts(transfer=cert, work=rechecked, cached_b=b, candidate=a,
            no_history_rewrite=rewrite,ledger=licensed,target_graph=primary,anchor_graph=anchor_graph,
            strategy_replacement=bool(candidate["script"].get("strategy_transfer_sha256")),
            proposal=proposal,**cues,**args)
        if work != candidate['projected_work']:
            raise ValueError('receipt replay changed work verdict')
    full, score, policy_status, reason = select_full_release(candidate,b,rewrite,projected,work,licensed,protocol,
            pipeline_sha256=pipeline_sha256,policy_certificate=policy_certificate,certificate_sha256=certificate_sha256)
    releases[FULL] = (dict(candidate,reason=reason) if full != b.encode('utf-8')
                      else release_record(b,'abstain',reason,licensed,context))
    return _json_exact(dict(episode_id=episode['episode_id'],condition=condition,
        cached_b_sha256=text_sha256(b),baseline_math=releases[BASE]['math_audit'],
        formal={'target':target,'anchor':source,'transfer':transfer,'normalized_v2':normalized},
        work_context=context, releases=releases, marginal_value=score, projected_transfer=projected,
        policy_status=policy_status))
