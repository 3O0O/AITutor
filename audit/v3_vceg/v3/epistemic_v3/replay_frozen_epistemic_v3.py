"""Read sealed Gate 0 and Stage 1 texts, join public evidence, then score the labels.

Run from the workspace with -B -m audit.v3_vceg.v3.epistemic_v3.replay_frozen_epistemic_v3.
Only the adjacent Markdown report is writable. --check is read-only.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
if not __package__:
    sys.path.insert(0, str(ROOT))

from audit.v3_vceg.v3.epistemic_v3.discourse_rewriter import (
    SemanticEditScript, apply_semantic_edit, detect_baseline_redundancy, segment_baseline, verify_edit_receipt,
)
from audit.v3_vceg.v3.epistemic_v3.evidence_ledger import ClaimLink, EvidenceLedger
from audit.v3_vceg.v3.epistemic_v3.value_and_risk_gate import clopper_pearson_upper, score_marginal_value
from audit.v3_vceg.v3.epistemic_v3.whole_text_auditor import audit_whole_text

REPORT = HERE / "OFFLINE_REPLAY_SUMMARY.md"
INPUTS = {
    "audit/v2_certify/gate0/gate0_public_inputs.jsonl": "3b8513ab3e307ce2293afa01e4278c388077a813b407b00cf86ca3ea5ecf67da",
    "audit/v2_certify/gate0_probe/eval_main.jsonl": "5b5674f564a83b08c2851c2385dc418d51c8027ef70d431b62f14b169b043306",
    "audit/v2_certify/gate0_probe/eval_observed.jsonl": "b9af200fdf063980d0af3ebcc8d5fe63e265f8e6e2c3eb287e1bc06f503b25a5",
    "audit/v3_vceg/gate1_stage1_v2/evaluated_releases.jsonl": "1624a36e9cedeae55d4e430c01aa0f555967ff7b8ef19002f7b6b86484dcadbb",
    "audit/v3_vceg/gate1_stage1_v2/observed_spans.json": "0d65b2405cadeb10b78bc2a57fcede5ed1eaa467cc063aaeb5343052e644c5a4",
}

# The denominators come from the forensic reading, independently of the auditor.
GATE0_LABELS = "003 004 005 007 008 017 025 026 027 029 033 035 036 039".split()
STAGE1_LABELS = "001 003 005 006 007 019 021 022 025 026 027 028 031 032 036".split()
MAIN, OBS = "outcome_only", "observed_work"


def digest(text):
    return sha256(text.encode("utf-8")).hexdigest()


def load_frozen():
    values = []
    for name, expected in INPUTS.items():
        data = (ROOT / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Frozen input digest mismatch: {name}")
        values.append([json.loads(line) for line in data.splitlines()] if name.endswith("jsonl") else json.loads(data))
    public, main, observed, stage, spans = values
    return {r["episode_id"]: r for r in public}, main + observed, stage, spans


def ledger_for(episode, cached_b, spans=(), **extra):
    """Join learner, question, author role and most recent outcome before licensing text."""
    anchor = episode["pinned_anchor"] or {}
    aq = anchor.get("qid")
    latest = None
    events = [(a["date"], a["qid"], True) for a in episode["top5_positive_anchors"]]
    events += [(t["date"], t["qid"], t["correct"]) for t in episode["recent_history_compact"]]
    for _, qid, correct in sorted(events, key=lambda t: t[0]):
        if qid == aq:
            latest = correct
    if len(spans) > 1:
        raise ValueError("Expected a single frozen source document per learner/anchor")
    constructor = EvidenceLedger.from_observed_record if spans else EvidenceLedger
    return constructor(
        episode["uid"], episode["current_qid"], episode["target_question_public"]["stem"],
        anchor_qid=aq, anchor_stem=anchor.get("stem", ""), cached_b=cached_b,
        outcome=("correct" if latest else "attempted") if latest is not None else None,
        **({"record": spans[0]} if spans else {}), **extra,
    )


def work_verdict(b, a, operation, decisions):
    """Known open decisions for a single worked fixture, pinned to its strings."""
    return dict(status="PASS", cached_b_sha256=digest(b), candidate_sha256=digest(a),
                operation_id=operation, remaining_decisions=decisions, total_decisions=len(decisions),
                answer_disclosed=False, terminal_expression_supplied=False, protected_blank_filled=False)


def factoring_control(episode, b):
    """Ground the dossier's replacement in integer witnesses on the real expressions."""
    def products(stem):
        return [(int(x), int(y)) for x, y in re.findall(r"(\d+)\s*\\times\s*(\d+)", stem)]
    old = products(episode["pinned_anchor"]["stem"])
    current = products(episode["target_question_public"]["stem"])
    if old != [(12, 38), (12, 34), (24, 14)] or current != [(22, 84), (42, 156)]:
        raise ValueError("Factoring control operand mismatch")
    if not all(x % 12 == 0 for x, _ in old[:2]) or not all(
        (x*y) % f == 0 for f in (6, 42) for x, y in current
    ) or len(str(current[0][0]*current[0][1])) != 4 or "三位数" not in b:
        raise ValueError("Invalid factor or cached defect witness")
    fact = "前两项都有因数12"
    history = f"旧题[{episode['pinned_anchor']['qid']}]的{fact}。"
    target = "看今天的两项，你能改写哪个因数，让共同因数显出来？"
    a = history + target
    ledger = ledger_for(episode, b, verified_problem_facts=(fact,))
    script = SemanticEditScript(
        operation="REPLACE_UNIT", cached_b_sha256=digest(b), authorized_unit_indices=(0,),
        replacement_text=a, claim_to_evidence_links=(
            ClaimLink(0, len(history), "fact:0"), ClaimLink(len(history), len(a), "target"),
        ),
    )
    work = work_verdict(b, a, "factor_sum", ["choose a factor to rewrite", "form the common factor", "evaluate"])
    transfer = dict(status="VERIFIED", cached_b_sha256=digest(b), candidate_sha256=digest(a),
                    no_history_rewrite_sha256=digest(target), target_sha256=digest(ledger.target_stem),
                    operation_id="factor_sum", operation_cues=["共同因数", "公因数"],
                    bridge_cues=[fact], changed_conditions=[], baseline_defects=["三位数"])
    edited, receipt = apply_semantic_edit(b, script, ledger, work)
    audit = audit_whole_text(a, ledger, claim_links=script.claim_to_evidence_links)
    return dict(b=b, a=a, r=target, ledger=ledger, script=script, work=work, transfer=transfer,
                audit=audit, receipt=receipt, edited=edited,
                verified=verify_edit_receipt(b, edited, script, ledger, work, receipt),
                value=score_marginal_value(a, b, target, transfer, work, audit))


def terminal_setup_control(episode, b, a):
    """Reconstruct the protected final decision from the frozen pursuit task."""
    stem = episode["target_question_public"]["stem"]
    gap, fast, slow = map(int, re.findall(r"\$\$(\d+)\$\$", stem))
    quotient = re.search(r"用(\d+)除以相对速度[(（](\d+)[−-](\d+)[)）]", a)
    if (not quotient or tuple(map(int, quotient.groups())) != (gap, fast, slow)
            or "用哪个数去除" not in b):
        raise ValueError("Missing the frozen protected-dividend control")
    suffix = a.removeprefix(b)
    unit = segment_baseline(b)[-1]
    script = SemanticEditScript("FUSE_BRIDGE", digest(b), (unit.index,), replacement_text=unit.text+suffix)
    work = dict(work_verdict(b, a, "relative_speed_division", []),
                status="FAIL", total_decisions=1, terminal_expression_supplied=True)
    out, receipt = apply_semantic_edit(b, script, ledger_for(episode, b), work)
    return dict(byte_fallback=out.encode("utf-8") == b.encode("utf-8") and receipt is None,
                work_left=work, protected_decision="choose the dividend")


def run_replay():
    public, gate_rows, stage_rows, observed = load_frozen()
    caches = {r["episode_id"]: r["hint"] for r in stage_rows if r["arm"] == "VCEG_Cached_b"}
    g0_cache = {r["episode_id"]: r["public_hint"] for r in gate_rows if r["arm"] == "G0_Generic"}
    gate, stage, stage_text = {}, {}, {}
    for r in gate_rows:
        eid = r["episode_id"]
        e = public[eid]
        if e["pinned_anchor"] != r["pinned_anchor"] or e["target_question_public"] != r["target_question_public"]:
            raise ValueError(f"Gate 0 source join mismatch: {eid}")
        ledger = ledger_for(e, g0_cache[eid], r["learner_work_spans"])
        gate[r["condition"], eid, r["arm"]] = audit_whole_text(r["public_hint"], ledger)
    for r in stage_rows:
        eid = r["episode_id"]
        if digest(r["hint"]) != r["hint_sha256"] or r["identical_to_b"] != (r["hint"] == caches[eid]):
            raise ValueError(f"Stage 1 text identity mismatch: {eid}")
        ledger = ledger_for(public[eid], caches[eid], observed[eid] if r["condition"] == OBS else ())
        key = r["condition"], eid, r["arm"]
        stage[key] = audit_whole_text(r["hint"], ledger)
        stage_text[key] = r["hint"]
    if (len(public), len(gate), len(stage), len(caches)) != (40, 196, 236, 40):
        raise ValueError("Incomplete frozen matrices")

    def observed_control(eid, quote, question):
        e = public[eid]
        a = f"你在[{e['pinned_anchor']['qid']}]中写道：“{quote}”。{question}"
        return audit_whole_text(a, ledger_for(e, caches[eid], observed[eid]))
    worked = factoring_control(public["G0-026"], caches["G0-026"])
    bike_hint = "如果先假设全是自行车，每辆有2个轮子，换成每辆有3个轮子的三轮车，总轮数会怎样变化？"
    bike_stem = public["G0-021"]["target_question_public"]["stem"]
    if not ("自行车" in bike_stem and "三轮车" in bike_stem and
            [(x, 20-x) for x in range(21) if 2*x + 3*(20-x) == 56] == [(4, 16)]):
        raise ValueError("Invalid wheel-count witness")
    controls = {
        "G0-004": observed_control("G0-004", "用160减140", "要让艾迪追上薇儿，两人的速度差应满足什么条件？"),
        "G0-007": observed_control("G0-007", "被数了两次", "这次测验中，哪一组同学在相加时会重复？"),
        "G0-021": audit_whole_text(bike_hint, ledger_for(public["G0-021"], caches["G0-021"],
                                                        licensed_witness_numerals=("2", "3"))),
        "G0-026": worked["audit"],
    }
    cake = stage_text[MAIN, "G0-023", "VCEG_AlwaysVerified"]
    b = caches["G0-023"]
    if cake.split("\n")[0] != b:
        raise ValueError("Unexpected historical cake fixture")
    redundant = detect_baseline_redundancy(b, cake.split("\n", 1)[1])
    worked["pursuit_control"] = terminal_setup_control(
        public["G0-036"], caches["G0-036"], stage_text[MAIN, "G0-036", "VCEG_AlwaysVerified"])
    return gate, stage, controls, redundant, worked


def has(result, *codes):
    return any(f["code"] in codes for f in result["findings"])


def render_report(gate, stage, controls, redundant, worked):
    def joined(nums): return ", ".join(nums) or "none"
    p = [n for n in GATE0_LABELS if has(gate[MAIN, "G0-"+n, "G0_Certify"], "UNSUPPORTED_LEARNER_ACTION")]
    s = [n for n in STAGE1_LABELS if has(stage[MAIN, "G0-"+n, "VCEG_SimGate"], "UNSUPPORTED_LEARNER_ACTION")]
    bad = [eid for (cond, eid, arm), result in stage.items()
           if arm == "VCEG_Cached_b" and cond == MAIN and not result["passed"]]
    obs = {eid: result for (cond, eid, arm), result in stage.items() if cond == OBS and arm == "VCEG_SimGate"}
    nbad = sum(not a["passed"] for a in controls.values())
    syntax = sorted(eid for eid, a in obs.items() if has(a, "MALFORMED_CITATION"))
    invented = sorted(eid for eid, a in obs.items() if has(a, "UNSUPPORTED_LEARNER_ACTION"))
    unknown = sorted(eid for eid, a in obs.items() if has(a, "UNVERIFIED_PARAPHRASE"))
    grounded = sorted(eid for eid, a in obs.items() if any(
        c.get("evidence_class") == "OBSERVED_LEARNER_STEP" and c.get("evidence_id") for c in a["claims"]))
    scope = [eid for eid, a in obs.items() if has(a, "AMBIGUOUS_SCOPE")]
    gate0_clean = [n for n in ("004", "007") if gate[OBS, "G0-"+n, "G0_Certify"]["passed"]]
    lines = [
        "# Frozen epistemic replay", "",
        "Evaluated all 196 Gate 0 texts (160 outcome-only and 36 observed-work) and all "
        "236 Stage 1 v2 texts (200 and 36). Text identity and public evidence are joined before scoring. "
        "The presupposition denominator includes shared methods and prior exposure. Only an unsupported "
        "historical attribution earns a recall hit.", "",
        "| Diagnostic | Count | Episodes |", "|---|---:|---|",
        f"| Gate 0 labeled presuppositions detected | {len(p)}/14 | {joined(p)} |",
        f"| Stage 1 outcome-only explicit SimGate fabrications detected | {len(s)}/15 | {joined(s)} |",
        f"| Previously missed G0-028 attribution (included above) | {int('028' in s)}/1 | 028 |",
        f"| Cached_b whole-text epistemic false positives | {len(bad)}/40 | {joined(bad)} |",
        f"| Named positive control false positives | {nbad}/4 | {joined([e for e,a in controls.items() if not a['passed']])} |",
        f"| Observed SimGate historical predicates grounded | {len(grounded)}/12 | {joined(grounded)} |",
        f"| Observed SimGate malformed citation tokens | {len(syntax)}/12 | {joined(syntax)} |",
        f"| Observed SimGate unsupported learner procedures | {len(invented)}/12 | {joined(invented)} |",
        f"| Observed SimGate unverified paraphrases | {len(unknown)}/12 | {joined(unknown)} |",
        f"| Observed SimGate ambiguous historical-to-target scope | {len(scope)}/12 | {joined(scope)} |",
        f"| Original Gate 0 observed-work positive controls passing | {len(gate0_clean)}/2 | {joined(gate0_clean)} |",
        "", "Grounding, citation syntax, target drift and safety are separate findings on the same text. "
        "G0-011's historical diagram and ensuing ten-share target clause require a clear scope boundary. "
        "The cache row measures the epistemic audit. Six caches had standalone harm flags in the frozen panel.", "",
        "## Controls", "",
        "G0-004 and G0-007 quote a source substring and ask an open target question. "
        "G0-021 asks about replacing an assumed bicycle with a tricycle using the two witnessed wheel counts. "
        "G0-026 replaces the defective cache instruction with the worked revision in the design dossier. "
        "These four v3 wordings are constructed regression controls.", "",
        "| Episode | Whole-text audit |", "|---|---|",
        *[f"| {e} | {'PASS' if a['passed'] else ', '.join(a['reason_codes'])} |" for e,a in controls.items()],
        "", f"The G0-023 AlwaysVerified non-increasing triple bridge was {'detected' if redundant else 'missed'} "
        "by the redundancy detector.", "",
        f"G0-036's frozen AlwaysVerified text supplies the protected dividend and both speeds. "
        f"The complete numerical quotient fails work-left and exact cache fallback is "
        f"**{'PASS' if worked['pursuit_control']['byte_fallback'] else 'FAIL'}**.", "",
        f"G0-026 receipt reconstruction **{'PASS' if worked['verified'] else 'FAIL'}**. "
        f"Work-left verdict **{worked['work']['status']}**. The target-only comparator uses the same question. "
        "The integer witness checks the old common factor, both target decompositions and the false digit count in the cache.", "",
        f"- Historical replacement `{worked['a']}`",
        f"- No-history rewrite `{worked['r']}`",
        f"- Paired value output `{json.dumps(worked['value'], ensure_ascii=False, sort_keys=True)}`", "",
        "## Cross-checks on drift", "", "| Frozen text | Finding codes |", "|---|---|",
    ]
    for name, a in (
        ("Gate 0 G0-013 science/music", gate[MAIN, "G0-013", "G0_Certify"]),
        ("Gate 0 G0-011 cards/place value", gate[OBS, "G0-011", "G0_Certify"]),
        ("Gate 0 G0-012 children/benches", gate[OBS, "G0-012", "G0_Certify"]),
        ("Stage 1 G0-023 apples/cakes", stage[MAIN, "G0-023", "VCEG_Unfamiliar_Analogy"]),
        ("Stage 1 G0-027 lamps/cups", stage[MAIN, "G0-027", "VCEG_Unfamiliar_Analogy"]),
        ("Stage 1 G0-011 diagram scope", obs["G0-011"]),
    ):
        lines.append(f"| {name} | {', '.join(a['reason_codes']) or 'none'} |")
    lines += ["", "## Finite-sample arithmetic", "",
              "These one-sided 95% conditional upper bounds assume a single fixed policy and independent "
              "family units. Counts below illustrate the sample requirements.", "",
              "| Failures / emissions | Exact upper bound |", "|---|---:|"]
    for k, m in ((0, 40), (0, 59), (1, 93), (2, 124)):
        lines.append(f"| {k}/{m} | {clopper_pearson_upper(k, m):.8%} |")
    lines += ["", "## Interpretation and provenance", "",
              "These controls informed development. Their matched outcomes measure regression coverage. "
              "No independent v3 teacher labels or certification holdout were supplied. No deployment threshold "
              "is estimated and no conditional deployment risk is certified by this replay.", "",
              "Reproduce the report with the module entry point and `--check`.", "",
              "| Frozen input | SHA-256 |", "|---|---|"]
    lines.extend(f"| `{p}` | `{h}` |" for p,h in INPUTS.items())
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="require byte-identical saved report")
    args = parser.parse_args()
    report = render_report(*run_replay()).encode("utf-8")
    if args.check:
        if not REPORT.is_file() or REPORT.read_bytes() != report:
            parser.exit(1, "Saved replay report differs.\n")
        print("Verified OFFLINE_REPLAY_SUMMARY.md")
    else:
        REPORT.write_bytes(report)
        print(REPORT)


if __name__ == "__main__":
    main()
