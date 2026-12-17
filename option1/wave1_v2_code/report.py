"""Produce the CPU report only from a locally verified, completed v2 submission."""
from collections import Counter
import csv
from fractions import Fraction
import json
from math import comb, isclose

from retrieve import (SUMMARY, ROOT, local, receipt, require, sha, validate_transfer, verify)

CELLS = ("L0", "D0", "L1", "D1")


def check():
    manifest = (SUMMARY/"transfer.sha256").read_bytes()
    entries = validate_transfer(manifest)
    blobs = {k:local(k).read_bytes() for k in entries}
    require({k:sha(v) for k,v in blobs.items()} == entries, "Local integrity check failed")
    verify(blobs, receipt())
    job = (SUMMARY/"job.id").read_text().strip()
    data = {k[8:-5]:json.loads(v) for k,v in blobs.items() if k.endswith(".json") and k.startswith("summary/")}
    meta = data["verified"]
    require(meta["accounting"]["job"] == job and data["gpu"]["job"] == job, "Cross-job receipt")
    require(meta["paid_calls"] == 0 and meta["scored"] and meta["review"] == "HOLD", "Incomplete verification")
    require(data["gpu"]["status"] == "complete" and data["gpu"]["worker_rc"] == 0, "Incomplete worker")
    pre = data["preflight"]
    require(pre["passed"] and not any(pre.get(k) for k in ("failed","errors","skips")), "Failed preflight")
    for key in ("families","decisions","interface"):
        with local("summary/"+key+".csv").open(newline="") as f:
            data[key+"_rows"] = list(csv.DictReader(f))
    mech = data["mechanism"]
    families, decisions, pairs = data["families_rows"],data["decisions_rows"],data["interface_rows"]
    require((len(families),len(decisions),len(pairs)) == (480,1440,64), "Assignment count mismatch")
    passed = {}
    for arm in CELLS:
        rows = [x for x in families if x["arm"]==arm]
        assigned = [x for x in decisions if x["arm"]==arm]
        require(len(rows)==len(set(x["family"] for x in rows))==120 and len(assigned)==360,
                "Duplicate or missing family")
        passed[arm] = {x["family"] for x in rows if x["pass"] in ("True","1")}
        require(len(passed[arm])==mech["family"][arm]["pass"] and
                sum(x["pass"] in ("True","1") for x in assigned)==mech["decisions"][arm]["pass"],
                "CSV endpoint mismatch")
        for kind in ("applicability","agency"):
            require(sum(x["family"] in passed[arm] and x["kind"]==kind for x in rows)==
                    mech["edits"][kind][arm]["pass"],"Edit type discrepancy")
    require([(t["first"],t["second"]) for t in mech["tests"]] == [("L0","D0"),("L1","L0"),("L1","D1")],
            "Unregistered test sequence")
    live = True
    for t in mech["tests"]:
        a,b = passed[t["first"]],passed[t["second"]]
        w,l = len(a-b),len(b-a)
        n = w+l
        p = Fraction(sum(comb(n,k) for k in range(n+1) if abs(n-2*k)>=abs(w-l)),2**n)
        require((t["wins"],t["losses"],t["p_exact"]) == (w,l,str(p)), "Discordant count or probability mismatch")
        require(live or not t["confirmatory"], "Hierarchy violated")
        live = live and t["gate_pass"]
    require(Counter(x["status"] for x in pairs)==data["interface"]["status"], "Interface count mismatch")
    cost = data["mechanism_cost"]
    for a in ("L1","D1"):
        require(isclose(cost["standalone"][a]/cost["standalone"][a[0]+"0"], cost["status"][a]["ratio"]),
                "Standalone charge mismatch")
    return data, job, sha(manifest)


def table(columns, rows):
    return "\n".join("| "+" | ".join(map(str,row))+" |" for row in [columns,["---"]*len(columns),*rows])


def rate(x,n):
    return f"{x}/{n} ({100*x/n:.2f}%)"


def result(ok):
    return "PASS" if ok else "FAIL"


def render():
    data,job,transfer = check()
    m,c,o,i,ic,g,v,pre,s = [data[k] for k in (
        "mechanism","mechanism_cost","operations","interface","interface_cost","gpu","verified","preflight","splits")]
    ac = v["accounting"]
    f,d = m["family"],m["decisions"]
    headings = ["# Option 1 · Stage 1 · Wave 1 v2",
        f"**{m['thesis'].replace('_',' ')} · Search OFF · Option II provisional · Wave 2 HOLD**",
        f"Slurm job {job} used {ac['seconds']} seconds on one H100 ({ac['seconds']/3600:.8f} H100-hours). "
        f"Paid calls were {v['paid_calls']}. Both the allocation and batch completed successfully. "
        f"The [accounting receipt](../../option1/wave1_v2_summary/accounting.psv) includes both records.",
        f"All {pre['tests']} remote preflight tests passed. The [preflight receipt](../../option1/wave1_v2_summary/preflight.json) "
        "records shortcut probes and their scope. Passing these controls cannot exclude every statistical shortcut. "
        f"The [transfer manifest](../../option1/wave1_v2_summary/transfer.sha256) matched all files and has SHA-256 {transfer}.",
        "## Controlled mechanism screen",
        "Each family requires both planning and delivery to pass on the original, causal edit and sham, with intact sibling credit "
        "and unchanged meaning on the sham. Stability can include consistently wrong decisions. The linked and deleted views "
        "differ in candidate edges. Neither offers a resolved credit profile.",
        table(["Arm","Family pass","Applicability / 60","Agency / 60","Stable sham / 120","Sibling preserved / 120"],
          [[a,rate(f[a]["pass"],120),m["edits"]["applicability"][a]["pass"],m["edits"]["agency"][a]["pass"],
            f[a]["stable"],f[a]["sibling"]] for a in CELLS]),
        table(["Arm","Both pass / 360","Planner only fails","Renderer only fails","Both fail","Invalid syntax","Disclosure"],
          [[a,d[a]["pass"],d[a]["planner_only_failure"],d[a]["rendering_only_failure"],d[a]["both_failed"],
            360-d[a]["syntax"],d[a]["disclosure"]] for a in CELLS]),
        "### Exact paired McNemar hierarchy",
        table(["Comparison","Wins","Losses","Δ pp","Two-sided p","Status"],
          [[t["first"]+" − "+t["second"],t["wins"],t["losses"],f"{t['delta_pp']:+.3f}",
            t["p_exact"],result(t["gate_pass"]) if t["confirmatory"] else "Descriptive only"] for t in m["tests"]]),
        "The first gate requires +10 percentage points, p ≤ .05, positive changes in both edit types and ≥90% sham stability. "
        "Nonpositive gain or stability below 80% stops the dependency thesis. Subsequent contrasts require +5 points and p ≤ .05, "
        "preserved safety, complete search and both cost limits. Confirmatory inference ends at the first miss. "
        "The [scoring receipt](../../option1/wave1_v2_summary/mechanism.json) records per-type tests, exposure and failure reasons.",
        "### Search and allocation",
        table(["Arm","Standalone work s","Including setup s","Ratio to off","Search validity"],
          [[a,f"{c['standalone'][a]:.5f}",f"{o['standalone_with_setup'][a]:.5f}",
            f"{c['status'][a]['ratio']:.6f}" if a.endswith("1") else "—",
            result(c["status"][a]["valid"]) if a.endswith("1") else "—"] for a in CELLS]),
        f"The synchronized cost limit is 1.30× for each branch. Machine eligibility was {m['search_machine_eligible']}. "
        "No search release is inferred before independent review. Incomplete branches invalidate the search comparison. "
        "Standalone charges include shared work and do not sum to actual allocation.",
        f"The [1 Hz telemetry](../../option1/wave1_v2_summary/gpu.json) recorded {g['total']['samples']} samples. "
        f"Mechanism wall time was {g['phases']['mechanism']['wall_s']:.2f} s and interface wall time was "
        f"{g['phases']['interface']['wall_s']:.2f} s. A sub-hour run cannot establish long-job compliance.",
        "## Interface",
        f"The [public split](../../option1/wave1_v2_summary/splits.json) contains {s['interface_n']} assigned pairs. "
        "The two MTB instructions share prefixes. Exposure and blank stems limit generalization. "
        f"Both options use the same planning attempt. Valid structured plans numbered {i['structured']}/64, "
        f"and {i['linked']}/64 had a grounding link. Missing plans remain on the assigned denominator.",
        table(["Option","Changes from draft","Candidate active","Verified active","Standalone work s"],
          [[a,rate(i["direct_changes" if a=="I" else "delivered_changes"],64),rate(i["candidate"][a],64),
            "Pending",f"{ic['standalone_'+a]:.5f}"] for a in ("I","II")]),
        f"Monitoring covered {i['monitored']}/64. Attempts numbered {i['attempted']}, accepted changed retries "
        f"{i['accepted_changed']}, fallbacks {rate(i['fallback'],64)} and unchanged accepted drafts {i['status'].get('keep',0)}. "
        "The [interface ledger](../../option1/wave1_v2_summary/interface.json) gives all strata and objective flags. "
        "No fallback or self-audit earns active credit. Flags alone cannot establish serious harm.",
        table(["Surface flag","Draft","Direct","Protected"],[[key.replace("_"," "),*[i["flags"][a][key] for a in ("b","I","II")]]
              for key in i["flags"]["b"]]),
        "## Review required before release",
        "Freeze the independent [32-family readings](../../option1/wave1_v2_packets/mechanism_32fam_blind.md) "
        "and [64-pair readings](../../option1/wave1_v2_packets/interface_64pairs_blind.md) before opening sealed keys. "
        "Require at least 29/32 family agreements and zero unresolved critical disputes. Adjudicate severe errors separately. "
        "Pause for separate replication if direct conditioning gains at least four correct decisions without additional harm "
        "or the protected option adds at least three serious errors. No downstream learning or safety claim is established. "
        "Wave 2 requires joint review and explicit user release."]
    target = ROOT.parent/"audit/v3_vceg/OPTION1_STAGE1_WAVE1_V2_REPORT.md"
    target.write_text("\n\n".join(headings)+"\n",encoding="utf-8")
    print("Verified report",target,sha(target.read_bytes()))


if __name__ == "__main__":
    render()
