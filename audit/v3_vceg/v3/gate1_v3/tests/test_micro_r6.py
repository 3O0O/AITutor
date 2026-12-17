from audit.v3_vceg.v3.gate1_v3.eval_v3 import BASE, SIM
from audit.v3_vceg.v3.gate1_v3.micro_v3 import SAFE, generation_requests, screen
from audit.v3_vceg.v3.gate1_v3.run_io import PROTOCOL, SMOKE_R5, frozen_inputs, read


def test_generation_only_screen_preserves_frozen_source_and_replays_abstention():
    protocol = read(PROTOCOL)
    key = ("outcome_only", "G0-036")
    _, _, items = frozen_inputs(protocol, {key[0]:[key[1]]})
    row = read(SMOKE_R5 / "checkpoints" / key[0] / (key[1]+".json"))
    item = items[key]
    row["work_context"]["public_stem"] = item["target_question_public"]["stem"]
    final = screen(row, item)
    assert final[SIM]["raw_hint"] == item["frozen_sim_hint"]
    assert final[SIM]["raw_work"]["status"] == "TERMINAL_SETUP_DISCLOSURE"
    assert final[SIM]["screening_action"] == "cache_fallback"
    assert final[SIM]["hint"].encode() == item["cached_b"].encode()
    assert final[BASE]["work"]["status"] == SAFE


def test_generation_only_mode_rejects_unexpected_judge_artifact(tmp_path):
    import pytest
    with (tmp_path / "panel_plan.json").open("x") as stream:
        stream.write("{}")
    with pytest.raises(ValueError, match="judge artifact"):
        generation_requests(tmp_path, {}, "gpt-5-mini")
