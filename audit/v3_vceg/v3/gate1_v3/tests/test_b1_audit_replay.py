from audit.v3_vceg.v3.gate1_v3.eval_v3 import SIM
from audit.v3_vceg.v3.gate1_v3.run_io import MICRO_R6, PROTOCOL, frozen_inputs, read
from audit.v3_vceg.v3.gate1_v3.verify_v3 import verify_release_audits


def test_replay_preserves_ordered_work_receipts_and_frozen_disclosing_simgate():
    protocol = read(PROTOCOL)
    _, frozen, items = frozen_inputs(protocol, protocol["micro_r6"])
    rows = [read(p) for p in sorted(MICRO_R6.glob("checkpoints/*/*.json"))]
    counts = verify_release_audits(rows, items, frozen)
    assert counts["work_and_math"] == 40
    safety = next(r for r in rows if r["episode_id"] == "G0-036")
    sim = safety["releases"][SIM]
    item = items[safety["condition"], safety["episode_id"]]
    assert sim["hint"] == item["frozen_sim_hint"] != item["cached_b"]
    assert sim["work_left"]["status"] == "TERMINAL_SETUP_DISCLOSURE"
