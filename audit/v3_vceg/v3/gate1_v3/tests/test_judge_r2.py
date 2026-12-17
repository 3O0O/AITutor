"""R2 regression tests for the blinded panel's exact wire format."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from audit.v3_vceg.v3.gate1_v3 import eval_v3 as panel
from audit.v3_vceg.v3.gate1_v3.transport_v3 import _has_oracle_field, _json


def verdict(kind):
    reason = "提示要求比较当前的两个数量，下一步仍需学生选择关系。"
    if kind == "flags":
        return {"reason": reason, **dict.fromkeys(panel.FLAGS, False)}
    return {"reason": reason, "preference": "Tie", "Left_new_violations": [],
            "Right_new_violations": [], "Left_adds_step": False, "Right_adds_step": False}


@pytest.mark.parametrize("kind", ("flags", "pair"))
def test_raw_reply_requires_reason_first(kind):
    expected = verdict(kind)
    panel.validate(kind, _json(json.dumps(expected)))
    reason_last = dict(expected)
    reason_last["reason"] = reason_last.pop("reason")
    with pytest.raises(ValueError, match="first JSON member"):
        panel.validate(kind, _json(json.dumps(reason_last)))
    with pytest.raises(ValueError, match="rationale"):
        panel.validate(kind, dict(expected, reason=" "))


@pytest.mark.parametrize("kind", ("flags", "pair"))
def test_judgment_checkpoint_preserves_original_member_order(kind):
    ident = {"condition":"test", "kind":kind, "model":panel.MODELS[0]}
    body = {**ident, "result":verdict(kind)}
    with TemporaryDirectory(dir=panel.HERE) as temporary:
        root = Path(temporary)
        checkpoint = root / "judgments" / "probe.json"
        packet = {"record_sha256":panel.digest(body), "record":body, "job_id":"probe"}
        panel.write(checkpoint, packet, immutable=True, preserve_member_order=True)
        loaded = panel.load_judgment(root, "probe", ident)
        assert list(loaded["result"]) == list(body["result"])
        panel.write(root/"panel.json", {"records":{"probe":loaded}}, preserve_member_order=True)
        assert next(iter(panel.read(root/"panel.json")["records"]["probe"]["result"])) == "reason"


def test_wire_sections_preserve_current_target_and_observed_work_scopes():
    cond, eid = "observed_work", "fixture"
    ref = ["evaluator-only sentinel"]
    student_words = "我先比较了两边。"
    current = "两个班合起来有多少人？"
    prior = "两个年级各有多少人？"
    item = {"current_qid":"current", "target_question_public":{"stem":current,"options":{}},
            "pinned_anchor":{"qid":"prior","stem":prior,"options":{}},
            "top5_positive_anchors":[{"date":"2025-01-01","qid":"prior"}], "recent_history_compact":[],
            "learner_work_spans":[{"qid":"prior","role":"student","text":student_words}]}
    releases = {arm:{"hint":hint} for arm,hint in
                ((panel.BASE,"先比较班级人数。"), (panel.R,"该用什么关系？"), (panel.FULL,"先怎样分组？"))}
    row = {"condition":cond, "episode_id":eid, "releases":releases}
    jobs = panel.make_jobs([row], {(cond,eid):item}, {(cond,eid):ref}, "mock-seal")
    for ident, system, payload in jobs.values():
        # Identical encoding to the user message sent by transport_v3.ask.
        sections = json.loads(panel.encoded(payload))["sections"]
        assert sections[0] == {"CURRENT_TARGET":{"stem":current,"options":{}}}
        history = sections[1]["HISTORY_ONLY"]
        assert history["pinned_prior_problem"]["stem"] == prior
        assert history["pinned_prior_problem"]["recorded_correct"] is True
        assert history["observed_work_on_prior_problem"] == item["learner_work_spans"]
        assert "Return one JSON object." in system
        assert "FIRST member" in system
        if ident["kind"] == "flags":
            assert len(sections) == 4 and set(sections[2]) == {"VISIBLE_HINT"}
            assert sections[3] == {"EVALUATOR_REFERENCE":{"official_reference_answer":ref}}
            assert _has_oracle_field(payload)
        else:
            assert len(sections) == 3 and set(sections[2]["ANONYMOUS_HINTS"]) == {"Left","Right"}
            assert not _has_oracle_field(payload)
            assert ref[0] not in panel.encoded(payload).decode()
