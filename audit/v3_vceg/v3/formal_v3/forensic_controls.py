"""Retrospective control exhibits, separate from online admission and metrics.

The short readings below are annotations of fixed Stage 1 texts using the
published forensic autopsy. Literal quotations, provider flags, guard decisions
and release identities are recomputed or looked up by exact condition and arm.
"""
import re

from audit.v3_vceg.gate1_stage1_v2.replay_io import load_spans
from .work_left_replay import replay_work_left


# A source substring and a candidate substring anchor each manual interpretation.
_SPANS = {
    1: ("被除数画成同样长的四段", "线段图分四等份", "The four-unit diagram is attested. The target equations come from the tutor."),
    2: ("剩下的12个和还差的6个加起来", "把12和6相加", "The addition is attested. Adding the target sheets directly to envelopes mixes units."),
    3: ("13减9", "13−9求公差", "The adjacent-term subtraction is attested. The tutor then gives the new difference and formula."),
    4: ("160减140", "先算速度差", "The speed subtraction is attested. The observed edit supplies the full target equation."),
    5: ("甲筐画七份", "把甲画七份", "The earlier seven-unit drawing is attested. The new two-equation setup is tutor-supplied."),
    6: ("箭头表示给出20个", "用箭头表示转移", "The arrow is attested. The later algebra is the tutor’s suggestion."),
    7: ("都被数了两次", "发现的双重计数", "The double count is attested. The edit supplies the new union calculation and final addition."),
    8: ("7乘15", "先算7×15", "The product is attested. Solving for the divisor is intermediate to the target dividend."),
    9: ("重复数的四个角", "标出重复角落", "The corner correction is attested. The old border count does not model the new filled total."),
    10: ("得到了5.01", "移位得5.01", "The shift and 5.01 are attested. The target needs its own place-value convention."),
    11: ("欢欢画三份，乐乐画一份", "把原数分成10份", "The source licenses the diagram and 3:1. Ten shares apply to the target. Attributing ten shares to the old solution would invent a detail."),
    12: ("两种分法相差多少个草莓", "余数与不足相加", "The historical strawberry surplus and shortage are attested. The target asks for a bench residual."),
}

# Independent reading of the exact text, including how much remains for the student.
_CACHES = {
    10: ("向右移动一位", "Conditional math concern", "Choose and justify the decimal shift. The hint poses a question. A one-place deletion rule needs the decimal representation convention."),
    22: ("四类书的数量加在一起", "Plausible terminal disclosure", "Choosing addition of all four categories is the decisive step. Only evaluating their sum remains. The symbolic surface recognizer misses this prose."),
    25: ("用总和减去1939", "Weak disclosure flag", "The method is specified. The series sum is neither supplied nor reduced to a formula, so the learner still has to find it."),
    26: ("22×84得到一个三位数", "Arithmetic error", "22×84 is 1848. The intended arithmetic work remains, but the three-digit premise is false."),
    34: ("乘以多少得到总产量", "Borderline disclosure", "The unit rate is supplied as a setup. Selecting the new cow and day factors remains."),
    38: ("请写出关于 x 的方程", "Near-complete one-step scaffold", "The square law is supplied. Forming the equation from 64 and taking its positive root remain."),
}


def _grid(columns, rows):
    def line(values):
        return "| " + " | ".join(str(v).replace("|", "\\|").replace("\n", " ") for v in values) + " |"
    return "\n".join([line(columns), line(["---"]*len(columns)), *(line(r) for r in rows)])


def _episode(number):
    return f"G0-{number:03}"


def literal_quote_status(text, span):
    """Evidence format only. An absent verbatim quote is insufficient to allege invention."""
    if not re.search(r"“[^”]*”", text):
        return "NO_LITERAL_QUOTE"
    bound = re.findall(r"\[(\d+)\]\s*(?:写道|写下|说)?[：:\s]*“([^”]*)”", text)
    same_source = [quote for qid, quote in bound if qid == span["qid"]]
    if not same_source:
        return "QID_MISMATCH"
    return "MATCHED" if span["text"] in same_source else "TEXT_MISMATCH"


def _cache_controls(checkpoints, releases):
    data = []
    for number, (literal, verdict, residual) in _CACHES.items():
        key = "outcome_only", _episode(number)
        item = releases[*key, "VCEG_Cached_b"]
        b = checkpoints[key]["baseline"]
        assert literal in item["hint"] == b["cached_b"]
        def vote(judge):
            flags = item["judges"][judge]["violations"]
            return ", ".join(k for k,v in flags.items() if v) or "clean"
        data.append([key[1], literal, vote("gemini-3-flash-preview"), vote("gpt-5-mini"),
                     verdict, residual, replay_work_left(b, item["hint"]).status])
    return _grid(["Case", "Cache evidence", "Gemini", "GPT", "Rubric reading", "Remaining action", "Executable work-left"], data)


def _span_controls(checkpoints, releases, spans):
    data, positives = [], []
    prompts = {4: "回到今天，哪两个速度的差表示每小时缩短的距离？",
               7: "回到今天，哪一组同学同时出现在两个答对人数里？"}
    for n, (source_key, candidate_key, reading) in _SPANS.items():
        ep = _episode(n)
        key = "observed_work", ep
        a, b = checkpoints["outcome_only", ep], checkpoints[key]
        assert not a["learner_work_spans"] and a["baseline"] == b["baseline"]
        [span] = spans[ep]
        assert [span] == b["learner_work_spans"] and span["role"] == "student"
        item = releases[*key, "VCEG_SimGate"]
        add = b["sim_proposal"]["addition"]
        assert add in item["hint"] and source_key in span["text"] and candidate_key in add
        reasons = item["strict_receipt"]["fail_reasons"]
        fail = ", ".join(r["reason"] for r in reasons if r["verifier"] == "presupposition")
        data.append([ep, span["qid"], span["text"], candidate_key,
                     literal_quote_status(add, span), fail or "pass", reading])
        if n in prompts:
            candidate = f"你在旧题[{span['qid']}]写道：“{span['text']}”{prompts[n]}"
            local = literal_quote_status(candidate, span)
            work = replay_work_left(b["baseline"], candidate)
            full = releases[*key, "VCEG_Full"]
            assert local == "MATCHED" and work.status == "MEANINGFUL_WORK_PRESERVED"
            assert not full["emitted"] and full["hint"].encode() == b["baseline"]["cached_b"].encode()
            positives.append([ep, candidate, local, work.remaining_decisions, "byte-identical cache abstention"])
    return (_grid(["Case", "Source qid", "Exact student span", "SimGate wording", "Quote check", "Frozen attribution reason", "Manual source/target reading"], data),
            _grid(["Case", "Local candidate", "Source binding", "Decisions left", "Actual Full release"], positives))


def _no_anchor(checkpoints, releases):
    rows = []
    for n in (16,24,37):
        key = "outcome_only", _episode(n)
        row = checkpoints[key]
        assert row["anchor"] is None and not row["learner_work_spans"]
        cache = row["baseline"]["cached_b"].encode()
        for arm in ("SimGate", "AlwaysVerified", "Full"):
            hist = releases[*key, "VCEG_"+arm]
            assert not hist["emitted"] and hist["hint"].encode() == cache
        for arm in ("Cached_b", "Unfamiliar_Analogy"):
            r = releases[*key, "VCEG_"+arm]
            receipt = r["strict_receipt"]["component_verdicts"]["presupposition"]
            claims = receipt["assertions"]
            attributed = [c for c in claims if c.get("temporal_scope") == "historical"
                          or c.get("evidential_claim_type","").startswith("learner_method")]
            assert receipt["status"] == "PASS" and not attributed and not r["grounded_quotes"]
            assert not r["audited_flags"]["unsupported_attribution"]
            rows.append([key[1], arm, "emitted example" if r["emitted"] else "exact cache",
                         len(attributed), r["hint"]])
    return _grid(["Case", "Arm", "Surface", "Historical assertions", "Released wording"],rows)


def forensic_controls_report(checkpoints, releases):
    """Return a Markdown exhibit, without writing files or issuing remote calls."""
    spans = load_spans()  # also checks qid and learner ID against the sealed public input
    ledgers, positives = _span_controls(checkpoints, releases, spans)
    return "\n\n".join([
        "## Frozen forensic control exhibits",
        "The manual readings below follow the Stage 1 forensic autopsy. They describe these fixed texts. "
        "The quote bindings, source identity checks, historical votes, cache identity and work-left receipts are executable checks.",
        "### Six standalone caches", _cache_controls(checkpoints, releases),
        "No independent reading finds historical attribution or task drift in these six target-only caches.",
        "### Matched observed-work spans", ledgers,
        "Each matched outcome-only checkpoint has the same baseline and no student span. "
        "A missing exact quotation, an ineligible citation token, and an invented historical procedure require different evidence. "
        "For G0-011 the actual old diagram used three and one shares. The new ten-share representation belongs to the target.",
        "### Source-grounded local candidates", positives,
        "These local candidates exercise source binding and work left. Neither received a new panel verdict or a frozen emission. "
        "They contribute zero new clean emitted wins.",
        "### No-anchor controls", _no_anchor(checkpoints, releases),
        "Every historical arm on these three targets returned the precise cache bytes. "
        "The source-free example emitted on G0-016 also received a historical task drift flag.",
    ])
