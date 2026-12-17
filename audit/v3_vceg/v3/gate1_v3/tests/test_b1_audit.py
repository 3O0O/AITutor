from audit.v3_vceg.v3.gate1_v3.b1_audit import _arm_record, slot_score, slot_summary
from audit.v3_vceg.v3.gate1_v3.eval_v3 import ALWAYS, FULL, SIM
from audit.v3_vceg.v3.gate1_v3.run_io import MICRO_R6, read


def test_slot_accuracy_counts_missing_predictions_and_detects_order_and_extra_blanks():
    reference = ["2","0.5"]
    values = [["2","1/2"],[0.5,2],[2,0.5,9],None]
    episodes = [{"episode_id":str(i), "slots":{"blind_aligned":slot_score(value,reference,{})}}
                for i,value in enumerate(values)]
    group = slot_summary(episodes)["blind_aligned"]
    assert group["correct_over_all"] == {"count":1,"denominator":4,"rate":0.25}
    assert group["correct_if_available"]["denominator"] == 3
    assert group["components_over_all"]["count"] == 4
    assert group["unavailable"] == ["3"]
    assert slot_score(["0.5"],["A"],{"A":"1/2","B":"1"})["ordered_correct"]


def test_unmodified_simgate_disclosure_and_shared_attempt_accounting():
    row = read(MICRO_R6 / "checkpoints/outcome_only/G0-036.json")
    b = row["releases"]["VCEG_v3_Cached_b"]["hint"]
    record = _arm_record(SIM,row["releases"][SIM],b)
    assert record["decision"] == "edit" and not record["identical_to_cache"]
    assert record["work_blocked"] and record["flags"]["answer_disclosure"]
    rel = dict(row["releases"][ALWAYS], attempts=[
        {"accepted":False,"reason":"TERMINAL_SETUP_DISCLOSURE：需要选择"},
        {"accepted":False,"reason":"整段提示未通过来源或目标核查：X"},
        {"accepted":True}])
    assert _arm_record(ALWAYS,rel,b)["candidate_rejections"] == {"work_left":1,"whole_text":1}
    assert _arm_record(FULL,rel,b)["recorded_candidate_attempts"] == 0
