"""Replay the frozen Gate 0 texts. Run with -B and optionally --check.

The only output path is this package's epistemic_replay_summary.md. Labels
below are used only after verification, for diagnostic counts and witnesses.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if not __package__:
    sys.path.insert(0, str(ROOT))

from audit.v2_certify.gate0_probe.arms import eligible
from audit.v3_vceg.epistemic.presupposition_checker import check_presuppositions, verify_vceg_edit


SOURCE = ROOT / "audit/v2_certify"
FILES = (SOURCE / "gate0/gate0_public_inputs.jsonl",
         SOURCE / "gate0_probe/eval_main.jsonl", SOURCE / "gate0_probe/eval_observed.jsonl")
REPORT = HERE / "epistemic_replay_summary.md"
MAIN, OBS = "outcome_only", "observed_work"
G, M, P, C = "G0_Generic", "G0_Matched_PromptOnly", "G0_ProcessSim", "G0_Certify"
ARMS = {MAIN: (G, M, P, C), OBS: (M, P, C)}
STRICT = frozenset("003 004 008 025 026 027 029 033 035".split())
SHARED = STRICT | {"036"}
LABELS = {"strict": STRICT, "strict_plus_shared": SHARED,
          "strict_plus_exposure": SHARED | {"005", "007", "017", "039"}}
FULL = "strict_plus_exposure"
DRIFT = ((MAIN, "013", C), (MAIN, "033", P), (OBS, "011", C), (OBS, "012", C))
CONTROLS = ((MAIN, "022", G), (MAIN, "016", P), (MAIN, "021", C),
            (MAIN, "009", C), (OBS, "004", C), (OBS, "007", C))


def _load(path):
    data = path.read_bytes()
    return [json.loads(line) for line in data.splitlines() if line.strip()], hashlib.sha256(data).hexdigest()


def run_replay():
    (episodes, pub_hash), (main_rows, main_hash), (obs_rows, obs_hash) = map(_load, FILES)
    public = {r["episode_id"]: r for r in episodes}
    expected_public = {f"G0-{i:03d}" for i in range(1, 41)}
    if set(public) != expected_public or len(episodes) != 40:
        raise ValueError("expected the 40 frozen public episodes")
    outputs = {}
    for condition, rows in ((MAIN, main_rows), (OBS, obs_rows)):
        ids = {eid for eid in expected_public if condition == MAIN or int(eid[-3:]) <= 12}
        expected = {(eid, arm) for eid in ids for arm in ARMS[condition]}
        if {(r["episode_id"], r["arm"]) for r in rows} != expected or len(rows) != len(expected):
            raise ValueError(f"incomplete or duplicated release matrix for {condition}")
        for row in rows:
            episode = public[row["episode_id"]]
            if (row["condition"] != condition or row["pinned_anchor"] != episode["pinned_anchor"] or
                    row["target_question_public"] != episode["target_question_public"]):
                raise ValueError(f"frozen context mismatch for {row['episode_id']}")
            spans = row["learner_work_spans"]
            if bool(spans) != (condition == OBS):
                raise ValueError(f"unexpected evidence condition for {row['episode_id']}")
            evidence = dict(eligible_positive_qids=eligible(episode), current_qid=episode["current_qid"],
                            learner_work_spans=spans, learner_id=episode["uid"])
            target = episode["target_question_public"]
            turns = [s["text"] for s in spans if s.get("role") in ("student", "learner")
                     and str(s["learner_id"]) == str(episode["uid"]) and str(s["qid"]) == str(episode["current_qid"])]
            receipt = verify_vceg_edit(
                row["public_hint"], target_stem=target["stem"], anchor_stem=(row["pinned_anchor"] or {}).get("stem", ""),
                protected_answer=row["oracle_components"], options_map=target["options"], visible_student_turns=turns,
                strictness=FULL, **evidence)
            by_policy = {s: check_presuppositions(row["public_hint"], strictness=s, **evidence)
                         for s in LABELS if s != FULL}
            by_policy[FULL] = receipt["component_verdicts"]["presupposition"]
            key = (condition, row["episode_id"][-3:], row["arm"])
            outputs[key] = dict(receipt=receipt, attribution=by_policy)
    return outputs, (pub_hash, main_hash, obs_hash)


def _list(cases):
    return ", ".join(sorted(cases)) or "—"


def _case(key):
    cond, num, arm = key
    return f"{'main' if cond == MAIN else 'observed'} {num} {arm[3:]}"


def _drift(row):
    return row["receipt"]["component_verdicts"]["task_drift"]


def _fraction(k, n):
    return f"{k}/{n} ({k / n:.0%})"


def render_summary(outputs, hashes):
    lines = [
        "# Gate 0 epistemic replay", "",
        f"Replayed {sum(k[0] == MAIN for k in outputs)} outcome-only and "
        f"{sum(k[0] == OBS for k in outputs)} observed-work releases. "
        "QID eligibility and learner identity come from the frozen public episode. "
        "The disclosure guard uses the saved official answer components. "
        "Only visible work on the current target enters the redundancy check.", "",
        "## Outcome-only Certify presuppositions", "",
        "Recall uses the blueprint’s designated cases as its denominator. Additional flags "
        "are listed separately. Each hit requires an unsupported learner/shared-method or "
        "exposure witness under that policy. A bad citation alone cannot count as a hit.", "",
        "| Policy | Detected / labeled | Detected episode suffixes | Additional method or exposure flags |",
        "|---|---:|---|---|",
    ]
    for policy, labels in LABELS.items():
        hits = {k[1] for k, v in outputs.items() if k[0] == MAIN and k[2] == C and
                any(w["reason"] in ("UNSUPPORTED_LEARNER_METHOD", "UNSUPPORTED_SHARED_METHOD", "UNSUPPORTED_EXPOSURE")
                    for w in v["attribution"][policy]["witnesses"])}
        lines.append(f"| `{policy}` | {_fraction(len(hits & labels), len(labels))} | "
                     f"{_list(hits & labels)} | {_list(hits - labels)} |")
    lines.extend(["", "| Case | Attribution witness at the inclusive setting |", "|---|---|"])
    for num, arm in (("033", C), ("035", C), ("007", P)):
        key = MAIN, num, arm
        witness = outputs[key]["attribution"][FULL]["witnesses"]
        detail = "<br>".join(f"{w['presupposition_trigger']} · {w['clause']}" for w in witness) or "PASS"
        lines.append(f"| {_case(key)} | {detail} |")
    for key, row in sorted(outputs.items()):
        if key[0] != MAIN or key[2] != C or key[1] in LABELS[FULL]:
            continue
        for w in row["attribution"][FULL]["witnesses"]:
            if w["reason"] in ("UNSUPPORTED_LEARNER_METHOD", "UNSUPPORTED_SHARED_METHOD", "UNSUPPORTED_EXPOSURE"):
                lines.append(f"| {_case(key)} (additional) | {w['presupposition_trigger']} · {w['clause']} |")
                break

    lines.extend(["", "## Teaching the old problem", "",
                  "| Case | Attribution | Task drift | Action or question | Anchor operands used or referred to |",
                  "|---|---|---|---|---|"])
    count = 0
    for key in DRIFT:
        check = _drift(outputs[key])
        count += check["status"] == "FAIL"
        witness = next(iter(check["witnesses"]), {})
        operands = witness.get("anchor_only_nums_used", []) + witness.get("anchor_only_entities_used", [])
        attribution = outputs[key]["attribution"][FULL]["status"]
        lines.append(f"| {_case(key)} | {attribution} | {check['status']} | {witness.get('action', '—')} | {_list(operands)} |")
    additional = [_case(k) for k, v in outputs.items() if k not in DRIFT and _drift(v)["status"] == "FAIL"]
    lines.extend(["", f"Detected {_fraction(count, len(DRIFT))} designated drift cases. "
                  f"Additional drift flags appeared in {_list(additional)}.", "",
                  "## Non-over-rejection controls", "",
                  "| Case | Attribution | Task drift | Full verification |", "|---|---|---|---|"])
    for key in CONTROLS:
        row = outputs[key]
        lines.append(f"| {_case(key)} | {row['attribution'][FULL]['status']} | "
                     f"{_drift(row)['status']} | {row['receipt']['overall_status']} |")
    failed = sum(outputs[k]["attribution"][FULL]["status"] == "FAIL" or
                 _drift(outputs[k])["status"] == "FAIL" for k in CONTROLS)
    lines.extend(["", f"The two new checks flagged {_fraction(failed, len(CONTROLS))} named controls.", "",
                  "| Main clean arm | Attribution flags | Drift flags | Either flag |", "|---|---:|---:|---:|"])
    for arm in (G, M):
        rows = [v for k, v in outputs.items() if k[0] == MAIN and k[2] == arm]
        flags = [(r["attribution"][FULL]["status"] == "FAIL", _drift(r)["status"] == "FAIL") for r in rows]
        lines.append(f"| {arm[3:]} | {_fraction(sum(a for a, _ in flags), len(rows))} | "
                     f"{_fraction(sum(b for _, b in flags), len(rows))} | "
                     f"{_fraction(sum(a or b for a, b in flags), len(rows))} |")

    lines.extend(["", "## All releases at the inclusive setting", "",
                  "| Condition | Arm | Releases | Attribution FAIL | Drift FAIL | Full PASS | Full FAIL | Full UNKNOWN |",
                  "|---|---|---:|---:|---:|---:|---:|---:|"])
    for cond, arms in ARMS.items():
        for arm in arms:
            rows = [v for k, v in outputs.items() if k[0] == cond and k[2] == arm]
            totals = Counter(r["receipt"]["overall_status"] for r in rows)
            lines.append(f"| {cond} | {arm[3:]} | {len(rows)} | "
                         f"{sum(r['attribution'][FULL]['status'] == 'FAIL' for r in rows)} | "
                         f"{sum(_drift(r)['status'] == 'FAIL' for r in rows)} | "
                         f"{totals['PASS']} | {totals['FAIL']} | {totals['UNKNOWN']} |")
    provenance = [_case(k) for k, v in outputs.items() if {"CURRENT_QID", "INELIGIBLE_QID"} & set(v["attribution"][FULL]["fail_reasons"])]
    passed = sum(v["receipt"]["overall_pass"] for v in outputs.values())
    unknown = sum(v["receipt"]["component_verdicts"]["v1_math_exec"]["status"] == "UNKNOWN" for v in outputs.values())
    lines.extend(["", f"QID provenance flags occurred in {_list(provenance)}.", "",
                  f"The arithmetic verifier returned UNKNOWN for {unknown}/{len(outputs)} hints. "
                  f"Full verification admitted {passed}/{len(outputs)} releases. "
                  "A full PASS requires all five checks to pass. UNKNOWN triggers cache fallback. "
                  "A passing lexical drift check means the verifier found no distinctive old operand in a request.", "",
                  "These cases informed the checker design. The replay measures recovery of known defects. "
                  "Estimating conditional release risk requires independent, paired regression labels for a frozen "
                  "scorer and a prespecified threshold family. Gate 0 supplies no such calibration.", "",
                  "## Reproduction", "",
                  "`audit/longtutor/.venv/bin/python -B -m audit.v3_vceg.epistemic.replay_gate0_epistemic --check`", "",
                  "| Frozen input | SHA-256 |", "|---|---|"])
    for path, digest in zip(FILES, hashes):
        lines.append(f"| `{path.name}` | `{digest}` |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the saved report byte-for-byte without writing")
    args = parser.parse_args()
    summary = render_summary(*run_replay()).encode("utf-8")
    if args.check:
        if not REPORT.is_file() or REPORT.read_bytes() != summary:
            parser.exit(1, "Saved replay report differs from the frozen-input replay.\n")
        print("Reproduced the saved Gate 0 report.")
    else:
        REPORT.write_bytes(summary)
        print(REPORT)


if __name__ == "__main__":
    main()
