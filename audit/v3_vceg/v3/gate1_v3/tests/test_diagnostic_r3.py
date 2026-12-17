"""Same candidate receipts under diagnostic and deployment policy enforcement."""
from copy import deepcopy

import pytest

from audit.v3_vceg.v3.epistemic_v3 import replay_frozen_epistemic_v3 as replay
from audit.v3_vceg.v3.gate1_v3.arms_v3 import select_full_release
from audit.v3_vceg.v3.gate1_v3.run_io import ARCHIVE_R2, PROTOCOL, output_path, read


@pytest.fixture
def gate_packet():
    public, _, stage, _ = replay.load_frozen()
    baseline = next(r['hint'] for r in stage if r['episode_id'] == 'G0-026' and r['arm'] == 'VCEG_Cached_b')
    x = replay.factoring_control(public['G0-026'], baseline)
    receipt = x['receipt'].to_dict()
    candidate = dict(decision='edit', hint=x['a'], script=x['script'].to_dict(),
                     edit_receipt=receipt, whole_text_audit=deepcopy(receipt['whole_text_audit']))
    return dict(candidate=candidate, b=baseline, rewrite=x['r'], transfer=x['transfer'], work=x['work'],
                ledger=x['ledger'], protocol=read(PROTOCOL), pipeline_sha256='a'*64)


def test_diagnostic_replays_receipts_and_honors_inclusive_threshold(gate_packet):
    packet = gate_packet
    hint, score, status, _ = select_full_release(**packet)
    assert hint == packet['candidate']['hint'].encode() and score['eligible'] and score['score'] >= .50
    assert status['released'] and not status['certificate_present'] and not status['deployment_risk_certified']
    for threshold, expected in ((score['score'], hint), (score['score'] + .001, packet['b'].encode())):
        modified = dict(packet, protocol={**packet['protocol'], 'threshold':threshold})
        assert select_full_release(**modified)[0] == expected
    packet['candidate']['edit_receipt']['candidate_sha256'] = '0'*64
    assert select_full_release(**packet)[0] == packet['b'].encode()


def test_deployment_keeps_certificate_requirement(gate_packet):
    packet = gate_packet
    packet['protocol'] = dict(packet['protocol'], require_deployment_certificate=True)
    hint, _, status, _ = select_full_release(**packet)
    assert hint == packet['b'].encode() and not status['released']
    packet['protocol'].update(require_deployment_certificate=False, certification_stage='deployment')
    with pytest.raises(ValueError, match='diagnostic development'):
        select_full_release(**packet)


def test_r2_archive_is_read_only():
    for path in (ARCHIVE_R2, ARCHIVE_R2/'checkpoints'/'example.json'):
        with pytest.raises(ValueError,match='writable'):
            output_path(path)


def test_flat_math_to_diagnostic_full_and_native_certificate_replay():
    from audit.v3_vceg.v3.gate1_v3.arms_v3 import ALWAYS, FULL, build_episode
    from audit.v3_vceg.v3.gate1_v3.report_v3 import mutated_transfer
    from audit.v3_vceg.v3.gate1_v3.run_io import frozen_inputs
    protocol = read(PROTOCOL)
    key = ('outcome_only','G0-026')
    public,rows,_ = frozen_inputs(protocol,{key[0]:[key[1]]})

    class FixtureTransport:
        def ask(self,key,model,system,payload):
            if '/target/' in key or '/anchor/' in key:
                expression = '22*84+42*156' if '/target/' in key else '12*38+12*34+24*14'
                return dict(mode='expression',reason='Add the products.',variables=[],constraints=[],
                            objective=dict(kind='exact',expr=None),requested=[expression])
            if '/rewrite/verified' in key:
                return dict(unit=0,operation='REPLACE_UNIT',evidence_index=0,
                            question='看今天的两项，你能改写哪个因数，让共同因数显出来？')
            return {'abstain':'No other edit specified by this offline control'}

    row = build_episode(public[key[1]],key[0],rows[key],FixtureTransport(),protocol,pipeline_sha256='a'*64)
    assert row['formal']['target']['primary']['solution']['steps'] == []
    assert row['formal']['target']['pedagogy']['primary']['status'] == 'VERIFIED'
    assert row['formal']['transfer']['status'] == mutated_transfer(row)['status'] == 'VERIFIED'
    assert row['releases'][ALWAYS]['decision'] == row['releases'][FULL]['decision'] == 'edit'
    assert row['releases'][ALWAYS]['hint'] == row['releases'][FULL]['hint']
    assert row['policy_status']['released'] and not row['policy_status']['deployment_risk_certified']
