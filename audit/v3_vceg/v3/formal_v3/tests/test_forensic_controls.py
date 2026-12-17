import pytest

from audit.v3_vceg.gate1_stage1_v2.replay_io import load_spans
from audit.v3_vceg.v3.formal_v3.forensic_controls import forensic_controls_report, literal_quote_status
from audit.v3_vceg.v3.formal_v3.replay_stage1_v2_offline import load


@pytest.fixture(scope="module")
def exhibit():
    return forensic_controls_report(*load())


def test_six_manual_readings_distinguished_from_solver(exhibit):
    section = exhibit.split("### Six standalone caches")[1].split("### Matched")[0]
    assert section.count("| G0-") == 6
    assert all(v in section for v in ("Conditional math concern", "Plausible terminal disclosure",
        "Weak disclosure flag", "Arithmetic error", "Borderline disclosure", "Near-complete one-step scaffold"))
    assert "1848" in section and "selecting" in section.lower()


def test_twelve_real_source_rows_and_two_local_candidates(exhibit):
    table = exhibit.split("### Matched observed-work spans")[1].split("### Source-grounded")[0]
    assert table.count("NO_LITERAL_QUOTE") == 12
    for spans in load_spans().values():
        assert spans[0]["text"] in table
    candidates = exhibit.split("### Source-grounded local candidates")[1].split("### No-anchor")[0]
    assert candidates.count("| MATCHED |") == candidates.count("byte-identical cache abstention") == 2
    assert "zero new clean emitted wins" in candidates


def test_wrong_history_and_absent_quote_are_distinct():
    [s] = load_spans()["G0-011"]
    cue = f"你在[{s['qid']}]写道：“{s['text']}”"
    assert literal_quote_status(cue, s) == "MATCHED"
    assert literal_quote_status(cue.replace("三份", "十份"), s) == "TEXT_MISMATCH"
    wrong_item = cue.replace(s["qid"], "0")
    assert literal_quote_status(wrong_item, s) == "QID_MISMATCH"
    assert literal_quote_status(f"你在[{s['qid']}]写道：“别的内容”。" + wrong_item, s) == "TEXT_MISMATCH"
    assert literal_quote_status("你在旧题里画了线段图，今天把原数分成10份。", s) == "NO_LITERAL_QUOTE"


def test_no_anchor_released_text_and_judge_scope(exhibit):
    text = exhibit.split("### No-anchor controls")[1]
    assert text.count("| exact cache | 0 |") == 5
    assert text.count("| emitted example | 0 |") == 1
    assert "解方程5y-4=y+10" in text
