"""Measure completed work only. ETA is diagnostic and cannot change the gate or panel."""
import os
import time
from protocol import read, save
from watch import LIMIT

# Pivot §4 stress estimates, until batches in the corresponding stratum are available.
BUDGET = {"TR": 11520, "Cold": 3840, "E": 7680}
INITIAL = {"TR": 1.30, "Cold": .534, "E": 1.30}
DIALOGUE = {"TR": (360, 2580.), "E": (240, 8436.)}


def estimate(records):
    left = {"TR": 0., "E": 0.}
    for tag, (total, prior) in DIALOGUE.items():
        moves = [r for r in records if r["phase"] == tag+"_live"]
        last = moves[-1]["complete"] if moves else 0
        spent = sum(r["seconds"] for r in moves)
        if last < total:
            left[tag] = max(0., prior-spent, spent*(total-last)/max(last, total/4))
    post, rates = {}, {}
    for tag, n in BUDGET.items():
        done = [r for r in records if r["phase"] == tag+"_draws"]
        draws = sum(r["draws"] for r in done)
        seconds = sum(r["seconds"] for r in done)
        # Two six-source groups of prior weight temper the effect of an extreme first batch.
        pseudo = {"TR":576,"Cold":192,"E":384}[tag]
        ref = rates.get("TR", INITIAL[tag]) if tag == "E" else INITIAL[tag]
        rates[tag] = (seconds + pseudo*ref)/(draws+pseudo)
        post[tag] = (n-draws)*rates[tag]
    gate = left["TR"] + max(0,post["TR"]-5760*rates["TR"])
    reserve = 15 + (45 if gate else 0) + (90 if post["Cold"] == 3840*rates["Cold"] else 0)
    return dict(remaining_gate_work_s=gate, remaining_if_go_s=sum(left.values())+sum(post.values())+reserve,
                rates_s_per_draw=rates, remaining_draw_s=post, remaining_live_s=left, swap_gate_tail_s=reserve)


def record(root, phase, started, **fields):
    dest = root / "summary/cost.json"
    if dest.exists():
        cost = read(dest)
    else:
        guide_s = read(root / "summary/guide.json")["elapsed_s"]
        cost = dict(records=[], guide_preparation_s=guide_s, standalone_guide_debit_s={
            "TR_N":0, "TR_C":guide_s, "TR_P":guide_s, "E_N":0, "E_P":guide_s, "Cold":0}, CA=0)
    now = time.monotonic()
    elapsed = now-float(os. environ["LIVE_ORIGIN"])
    records = cost["records"]
    records.append(dict(phase=phase, seconds=now-started, elapsed_s=elapsed, **fields))
    forecast = estimate(records)
    cost.update(forecast, remaining_allocation_s=LIMIT-elapsed)
    records[-1]["projected_slack_if_go_s"] = LIMIT-elapsed-forecast["remaining_if_go_s"]
    save(dest,cost)
