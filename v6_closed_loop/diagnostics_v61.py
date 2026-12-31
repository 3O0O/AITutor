"""Read-only operating counts for the two Track B arms. No scoring or new judgments."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from v4_multiturn.storage import read_jsonl, seed_for
from .policies_v6 import ACTIONS, NATIVE_SLOTS
from .track_b_v6 import HISTORY, MERGED, ROOT, _prepare


def _read(path):
    return json.loads(path.read_text(encoding="utf8"))


def _matches(binding):
    return dict(Counter(item["match"] for item in binding["assignments"].values()))


def counts(decisions, ledger):
    """Count gate attempts separately from candidate slots and joint audit flags."""
    slots = [v for d in decisions for v in d["candidates"].values()]
    gates = [attempt["gate"] for c in slots for attempt in c["attempts"]]
    deltas = [flags for d in decisions for flags in d.get("pass2", {}).values()]
    served = Counter(row["role"] for row in ledger)
    tasks = Counter(row["task"] for row in ledger)
    rejected = Counter(g.get("rejection", "unparsed") for g in gates if not g["passed"])
    triggers = Counter(d["v6_repair_reason"] for d in decisions if d["v6_repair_injected"])
    return dict(
        cutpoints=len(decisions), calls=len(ledger), by_role=served, by_task=tasks,
        retries=sum(len(row["retries"]) for row in ledger),
        retry_routes=Counter(attempt["route"] for row in ledger for attempt in row["retries"]),
        errors=sum(bool(row.get("error")) for row in ledger),
        token_limits=sum(row["truncated"] for row in ledger),
        completion_tokens={r: sum((row.get("usage") or {}).get("completion_tokens", 0)
                                  for row in ledger if row["role"] == r) for r in served},
        slots=len(slots), attempts=len(gates), gates_rejected=sum(rejected.values()),
        rejection_reasons=rejected, slots_exhausted=sum(bool(c.get("fallback")) for c in slots),
        joint_audits=len(deltas), audit_fragments=sum(not f["syntactically_complete"] for f in deltas),
        unresponsive=sum(not f["responsive_to_need"] for f in deltas),
        disclosed_local=sum(f["discharges_active_subgoal"] for f in deltas),
        disclosed_core=sum(f["discharges_core_milestone"] for f in deltas),
        fallbacks=Counter(k for d in decisions for k, where in (
            ("state", "pass1_fallback" in d["pass1"]),
            ("joint", "pass2_fallback" in d.get("joint_audit", {})),
            ("repair", "pass2_fallback" in d.get("repair_audit", {})),
            ("router", d.get("fallback") == "router_invalid_twice")) if where),
        tiers=Counter(str(d["router"]["tier"]) if not d["stop"] else "STOP" for d in decisions),
        selected=Counter(d["selected_candidate"] for d in decisions),
        repairs=sum(triggers.values()), repair_reasons=triggers,
        repairs_selected=sum(d["selected_candidate"] == "Repair" for d in decisions),
    )


def verify_slots(rows, policy):
    """Check the implemented design, without assigning a quality label to any text."""
    slots = NATIVE_SLOTS if policy == "Bo5_Native" else ACTIONS
    for row in rows:
        d = row["decisions"][policy]
        if d["stop"]:
            if d["candidates"] or d["action"] != "STOP" or d["requested"] != "STOP":
                raise ValueError("Unexpected draft or action after verified stop")
            continue
        expected = set(slots)
        if d["v6_repair_injected"]:
            if policy != "V6_1":
                raise ValueError("Repair outside V6_1")
            expected.add("Repair")
        if set(d["candidates"]) != expected:
            raise ValueError("Wrong draft slots")
        initial = set()
        for slot, offer in d["candidates"].items():
            attempts = offer["attempts"]
            if not 1 <= len(attempts) <= (1 if slot == "Repair" else 2):
                raise ValueError("Unexpected number of drafts")
            for i, attempt in enumerate(attempts):
                if attempt["draft"]["seed"] != seed_for(row["seed"], "draft", slot, bool(i)):
                    raise ValueError("Unexpected slot seed")
            if slot in slots:
                initial.add(attempts[0]["draft"]["seed"])
        if len(initial) != len(slots):
            raise ValueError("Initial draft seeds collided")
        selected = d["selected_candidate"]
        if selected == "SAFE":
            if (d["requested"], d["action"], d["router"]["tier"]) != ("SAFE", "HOLD", 4):
                raise ValueError("Unexpected last resort")
            continue
        if (selected not in d["router"]["eligible"]
                or d["text"] != d["candidates"][selected]["text"]):
            raise ValueError("Released text does not match the selected option")
        if policy == "Bo5_Native" and (d["action"], d["requested"]) != ("Native", "Native"):
            raise ValueError("Internal slot leaked into public action")


def verify_arm(run: Path, audit: Path, policy: str):
    """Rebuild the export from the archive and assert identical packets and locked contexts."""
    binding, packets, locked, _ = _prepare(run, MERGED, policy=policy)
    if (_read(audit / "private.json") != binding
            or read_jsonl(audit / "stage2/packets.jsonl") != packets
            or read_jsonl(audit / "stage2/stage1_locked.jsonl") != locked):
        raise ValueError("Blind export differs from its sources")
    rows = read_jsonl(run / "results.jsonl")
    verify_slots(rows, policy)
    stats = counts([r["decisions"][policy] for r in rows], read_jsonl(run / "call_ledger.jsonl"))
    if len(rows) != 32 or len(packets) != _matches(binding).get("novel", 0):
        raise ValueError("Incomplete Track B grid or unmatched packet count")
    stats.update(merged_matches=_matches(binding), wave1_only_matches=_matches(_prepare(
        run, HISTORY, policy=policy)[0]), packets=len(packets),
        stage2_verdicts_present=(audit / "stage2/verdicts.jsonl").exists())
    return stats, [(r["cutpoint_id"], r["seed"], r["observed_sha256"]) for r in rows]


def report():
    report, inputs = {}, []
    for policy, suffix in (("V6_1", "v61"), ("Bo5_Native", "bo5")):
        name = "track_b_val32_eduardo_" + suffix
        report[policy], grid = verify_arm(ROOT / "runs" / name, ROOT / "runs" / ("audit_" + name), policy)
        inputs.append(grid)
    if inputs[0] != inputs[1]:
        raise ValueError("Track B observed inputs or seeds do not match")
    return report


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
