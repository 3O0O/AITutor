"""Work estimates are descriptive only. No interim decisions or partial-panel inference."""
import os
import time
from protocol import RUN, read, save
import watch

PRIOR = dict(parity=220, guide=780, MTB=800, LT=4000, E_live=108*35.15,
             E_draws=1728*1.30, handoff=90, S=300, TR_live=660*4491/360,
             TR_draws=10560*7110/5760, seal=60)


def record(phase, start, **fields):
    dest = RUN / "summary/cost.json"
    report = read(dest) if dest.exists() else dict(records=[], prior=PRIOR, CA=0)
    now = time.monotonic()
    elapsed = now-float(os. environ["LIVE_ORIGIN"])
    records = report["records"]
    records.append(dict(phase=phase, seconds=now-start, elapsed_s=elapsed, **fields))
    remaining = sum(list(PRIOR.values())[list(PRIOR).index(phase)+1:])
    if phase.endswith("_draws"):
        target = 1728 if phase == "E_draws" else 10560
        done = [r for r in records if r["phase"] == phase]
        n = sum(r["draws"] for r in done)
        rate = (sum(r["seconds"] for r in done)+576*1.30)/(n+576)
        remaining += (target-n)*rate
    if phase.endswith("_live"):
        spent = sum(r["seconds"] for r in records if r["phase"] == phase)
        remaining += max(0., PRIOR[phase]-spent)
    records[-1].update(forecast_remaining_s=remaining, slack_s=watch.LIMIT-elapsed-remaining)
    save(dest,report)
