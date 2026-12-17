"""Verified strategy changes must be coherent across all cache units and replayable."""
from dataclasses import fields, replace

from audit.v3_vceg.v3 import epistemic_v3 as epi
from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import alternative_strategy_units, unit_edit_context
from audit.v3_vceg.v3.formal_v3.transfer_verify_v3 import TransferCertificate
from audit.v3_vceg.v3.gate1_v3.bridge import text_sha256
from audit.v3_vceg.v3.gate1_v3.eval_v3 import ALWAYS, BASE, R
from audit.v3_vceg.v3.gate1_v3.rewrite_gen_v3 import write_candidate
from audit.v3_vceg.v3.gate1_v3.run_io import HERE, read


def test_whole_strategy_receipt_and_replay_of_numerically_interrupted_operation():
    row = read(HERE / 'smoke_v3_r5/checkpoints/outcome_only/G0-021.json')
    old = row['releases'][ALWAYS]
    ledger = epi.EvidenceLedger.from_dict(old['ledger'])
    baseline = ledger.cached_b
    rewrite = row['releases'][R]['hint']
    cert = TransferCertificate(**{f.name: row['formal']['transfer'][f.name] for f in fields(TransferCertificate)})

    def ask(stage, system, packet):
        assert packet['strategy_replacement']['authorized_units'] == [0,1]
        return dict(unit=0, operation='REPLACE_UNIT', evidence_index=0,
                    question='先假设20辆都是自行车，用这个假设算出的轮子总数与实际56个相比会怎样？')

    rel = write_candidate(ask, 'test/verified', 'historical', ledger, row['work_context'],
                          operation=cert.operation, transfer_cert=cert)
    assert rel['decision'] == 'edit', rel['reason']
    assert '方程' not in rel['hint'] and '假设20辆都是自行车' in rel['hint']
    script, work = rel['script'], rel['projected_work']
    assert script['authorized_unit_indices'] == [0,1]
    assert work['strategy_transfer_sha256'] == script['strategy_transfer_sha256'] == cert.sha256
    assert epi.verify_edit_receipt(baseline, rel['hint'], script, ledger, work, rel['edit_receipt'])
    for altered in (dict(script, authorized_unit_indices=[1]),dict(script, strategy_transfer_sha256="a"*64)):
        assert epi.apply_semantic_edit(baseline, altered, ledger, work) == (baseline, None)
    transfer = dict(row['projected_transfer'], candidate_sha256=text_sha256(rel['hint']),
                    transfer_receipt_sha256=cert.sha256)
    score = epi.score_marginal_value(rel['hint'],baseline,rewrite,transfer,work,rel['whole_text_audit'])
    assert score['eligible'] and score['score'] >= 0.5
    assert not epi.score_marginal_value(rel['hint'],baseline,rewrite,dict(transfer,transfer_receipt_sha256='b'*64),
                                        work,rel['whole_text_audit'])['eligible']
    assert not epi.score_marginal_value(old['hint'],baseline,rewrite,row['projected_transfer'],
                                        old['projected_work'],old['whole_text_audit'])['eligible']


def test_nonadjacent_strategy_scope_preserves_neutral_bytes_and_blocks_partial_claims():
    b = '题意如下。\r\n先设两种数量为未知数。\t题目中的图是彩色的。\n写出两条方程。'
    units = epi.segment_baseline(b)
    indices = alternative_strategy_units(units, 'assume_one_type')
    assert indices == (1,3)
    assert unit_edit_context(units, indices) == (units[0].text, units[2].text)
    ledger = epi.EvidenceLedger('student','target','题目中的图是彩色的，有红笔和蓝笔。',cached_b=b)
    question = '假设这些笔都是红笔，两种笔的总价怎样比较？'
    before, after = unit_edit_context(units, indices)
    a = before + question + after
    script = epi.SemanticEditScript('REPLACE_UNIT',text_sha256(b),indices,replacement_text=question,
        claim_to_evidence_links=(epi.ClaimLink(len(before),len(before)+len(question),'target'),),
        strategy_transfer_sha256='e'*64)
    work = dict(status='PASS',cached_b_sha256=text_sha256(b),candidate_sha256=text_sha256(a),
                operation_id='assume_one_type',remaining_decisions=['compare cost'],total_decisions=2,
                answer_disclosed=False,terminal_expression_supplied=False,protected_blank_filled=False,
                strategy_transfer_sha256='e'*64)
    rendered, receipt = epi.apply_semantic_edit(b,script,ledger,work)
    assert rendered == a and receipt
    assert units[0].text.encode() in rendered.encode() and units[2].text.encode() in rendered.encode()
    assert epi.verify_edit_receipt(b,a,script,ledger,work,receipt)
    for bad in (replace(script,authorized_unit_indices=(1,2,3)),
                replace(script,protected_spans=((units[3].char_start,units[3].char_end),)),
                replace(script,operation='FUSE_BRIDGE')):
        assert epi.apply_semantic_edit(b,bad,ledger,work) == (b,None)


def test_inclusion_exclusion_matches_linked_observation_without_contiguous_cue():
    row = read(HERE / 'smoke_v3_r5/checkpoints/observed_work/G0-007.json')
    arms = row['releases']
    a = arms[ALWAYS]
    assert '容斥原理' in a['hint'] and row['marginal_value']['eligible'] is False
    result = epi.score_marginal_value(a['hint'], arms[BASE]['hint'], arms[R]['hint'],
                                      row['projected_transfer'],a['projected_work'],a['whole_text_audit'])
    assert result['features']['new_observed_step_grounding'] and result['eligible']
    assert result['score'] >= .50
