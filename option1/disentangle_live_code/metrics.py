"""Frozen EduardoRL endpoints. Do not sort rows: each consecutive six share a draw layout."""
from collections import Counter
from random import Random

from protocol import ARMS, roster, CAP, OPENER, digest, groups, require, visible

K, GROUP, REPS, SEED = 16, 6, 10000, 42
def _ratio(x, n):
    return x / n if n else None


def _cell(records):
    require(len(records) == K, "incomplete cell")
    for i, r in enumerate(records):
        require(type(r["hit"]) is bool and type(r["malformed"]) is bool and
                not (r["hit"] and r["malformed"]) and type(r["output_tokens"]) is int and
                0 <= r["output_tokens"] <= CAP["post"] and type(r["draw"]) is int and r["draw"] == i,
                "bad native grade, cap or draw ordinal")
    return sum(r["hit"] for r in records)


def _transitions(hits, baseline):
    shifts = Counter(f"{int(c >= 9)}{int(h >= 9)}" for h, c in zip(hits, baseline))
    return dict(majority={k: shifts[k] for k in ("00", "01", "10", "11")},
                recoveries=shifts["01"], regressions=shifts["10"],
                regressions_per_assigned=shifts["10"]/len(hits),
                regressions_per_passer=_ratio(shifts["10"], shifts["10"] + shifts["11"]))


def _stats(cells):
    N = len(cells)
    hits = [_cell(c) for c in cells]
    attempts = [r for c in cells for r in c]
    malformed = sum(r["malformed"] for r in attempts)
    result = dict(hits=sum(hits), draws=len(attempts), mean_hits_of_16=sum(hits)/N,
                  raw=sum(hits)/len(attempts), malformed=malformed,
                  valid_errors=len(attempts) - sum(hits) - malformed,
                  cap800=sum(r["output_tokens"] == 800 for r in attempts),
                  capped_hits=sum(r["hit"] and r["output_tokens"] == 800 for r in attempts),
                  output_tokens=sum(r["output_tokens"] for r in attempts), source_hits=hits,
                  majority_passers=sum(h >= 9 for h in hits))
    return result


def _dialogues(rows, arm):
    ends = Counter()
    teacher, learner = [], []
    nonempty = followed = missing_first = 0
    for r in rows:
        rec = r["arms"][arm]
        turns, decisions = rec["turns"], rec["decisions"]
        require(1 <= len(turns) <= 22 and len(decisions) == len(turns)//2 and
                len(rec["student_calls"]) == len(turns[2::2]) and
                turns[0]["content"] == OPENER + r["problem"] and
                all(t["role"] == ("teacher" if j % 2 else "student") for j, t in enumerate(turns)),
                "invalid dialogue layout")
        ends[rec["end"]] += 1
        missing_first += int(len(turns) < 3 or not turns[2]["content"].strip())
        learner.extend(x["output_tokens"] for x in rec["student_calls"])
        for j, d in enumerate(decisions):
            reply = turns[2*j+1]["content"]
            require(d["arm"] == arm[-1] and visible(d["text"]) == reply and
                    d["prefix_sha256"] == digest(dict(problem=r["problem"], turns=turns[:2*j+1])),
                    "policy, prefix or delivery mismatch")
            teacher.append(d["call"]["output_tokens"])
            nonempty += int(bool(reply.strip()))
            followed += int(2*j+2 < len(turns) and bool(turns[2*j+2]["content"].strip()))
    require(all(0 <= x <= CAP["student"] for x in learner) and all(0 <= x <= CAP["teacher"] for x in teacher),
            "dialogue token cap")
    return dict(dialogues=len(rows), ends=dict(ends), teacher_turns=len(teacher), teacher_tokens=sum(teacher),
                student_turns=len(learner), student_tokens=sum(learner), cap500=learner.count(CAP["student"]),
                teacher_cap=teacher.count(CAP["teacher"]), nonempty_tutor=nonempty,
                followed_by_nonempty_learner=followed, missing_first_learner=missing_first,
                evidence_specific_coverage=None, verified_independent_checks=None)


def _bootstrap(p, rivals, block=1):
    """Resample paired source tuples or whole groups, reselecting the rival by total each time."""
    N = len(p)
    require(N > 0 and not N % block and block in (1, GROUP) and rivals and all(len(x) == N for x in [p, *rivals]), "bootstrap panel")
    units = N//block
    # min of the resampled P-rival totals is exactly P minus the strongest resampled rival.
    deltas = [[sum(p[i:i+block]) - sum(r[i:i+block]) for i in range(0, N, block)] for r in rivals]
    rng = Random(SEED)
    samples = []
    for _ in range(REPS):
        ix = rng.choices(range(units), k=units)
        samples.append(min(sum(delta[i] for i in ix) for delta in deltas))
    samples.sort()
    lo, hi = samples[REPS//40-1], samples[REPS - REPS//40-1]
    return dict(seed=SEED, paired_sources=N, unit_size=block, units=units, replicates=REPS,
                ci95_hits=[lo, hi], ci95_pp=[100*x/(N*K) for x in (lo, hi)],
                percentile="nearest rank", rival="maximum resampled arm total")


def _contrasts(rows, proposed, rival, kind, x, y):
    def outcome(r):
        return "hit" if r["hit"] else ("malformed" if r["malformed"] else "valid_error")
    matched = Counter((outcome(a), outcome(b)) for row in rows for a, b in
                      zip(row["arms"][rival][kind], row["arms"][proposed][kind]))
    labels = ("hit", "valid_error", "malformed")
    h, c = x["source_hits"], y["source_hits"]
    N = len(rows)
    d = [a-b for a, b in zip(h, c)]
    return dict(margin_hits=sum(d), margin_pp=100*sum(d)/(N*K),
                gross_gains=sum(i for i in d if i > 0), gross_losses=-sum(i for i in d if i < 0),
                improved=sum(i > 0 for i in d), tied=d.count(0), declined=sum(i < 0 for i in d),
                extra_valid_errors=x["valid_errors"]-y["valid_errors"],
                extra_malformed=x["malformed"]-y["malformed"],
                extra_majority_passers=x["majority_passers"]-y["majority_passers"],
                rival_to_candidate=_transitions(h, c),
                matched_rival_to_candidate={a: {b: matched[a, b] for b in labels} for a in labels},
                bootstrap=_bootstrap(h, [c]), group_bootstrap=_bootstrap(h, [c], GROUP))


def _layout_ok(rows, arms, kind):
    """Reconstruct the paired RNG and padded draw slots before releasing the GO bit."""
    from assessment import chunks, draw_seed, layout
    for group in groups(rows, GROUP):
        spec = layout([r["idx"] for r in group], kind, arms == ("Cold",))
        cells = [[r["arms"][arm][kind] for arm in arms] for r in group]
        widths = []
        for siblings in cells:
            for cell in siblings:
                n, stamp = cell[0].get("input_tokens"), cell[0].get("prompt_sha256")
                if (type(n) is not int or n <= 0 or not isinstance(stamp, str) or len(stamp) != 64
                        or any(r.get("input_tokens") != n or r.get("prompt_sha256") != stamp for r in cell)):
                    return False
            widths.extend([max(cell[0]["input_tokens"] for cell in siblings)] * K)
        base = spec["group_seed"]
        for lo, hi, width in chunks(widths, spec["microbatch"]):
            seed = draw_seed(base, lo)
            for slot in range(lo, hi):
                i, draw = divmod(slot, K)
                for cell in cells[i]:
                    r = cell[draw]
                    if (r.get("batch_cells") != spec["batch_cells"] or r.get("batch_position") != i or
                            r.get("group_seed") != base or r.get("batch_seed") != seed or
                            r.get("microbatch_start") != lo or r.get("microbatch_size") != hi-lo or
                            r.get("padded_width") != width):
                        return False
    return True


def gates(arms, contrasts, tag):
    out = {f"R_over_{a}": arms["R"]["hits"]-arms[a]["hits"] >= (39 if tag=="TR" else 12)
           for a in ("NBU" if tag=="TR" else "NB")}
    if tag == "TR":
        rn = contrasts["R-N"]
        out.update(source_positive=rn["bootstrap"]["ci95_hits"][0]>0,
                   block_positive=rn["group_bootstrap"]["ci95_hits"][0]>0,
                   routing_positive=contrasts["R-U"]["bootstrap"]["ci95_hits"][0]>0,
                   fewer_valid_errors=rn["extra_valid_errors"]<0,
                   malformed=rn["extra_malformed"]<=19, majority=rn["extra_majority_passers"]>=0,
                   replacement_allowed=contrasts["C-R"]["margin_hits"]<39)
    return out


def panel(rows, tag, safety, complete=True):
    from collections import defaultdict
    n = len(rows)
    require(n and n%6==0 and len({r["idx"] for r in rows})==n and
            len({r["problem"] for r in rows})==n and
            all(set(row["arms"])==set(roster(tag,j)) for j,row in enumerate(rows)), "roster drift")
    for j,g in enumerate(groups(rows,6)):
        require(_layout_ok(g,roster(tag,6*j),"transfer"), "draw layout")
    result = {}
    for arm in ARMS[tag]:
        part = [r for r in rows if arm in r["arms"]]
        require(safety[arm]["sources_checked"] == len(part), "incomplete leak audit")
        result[arm[-1]] = dict(_stats([r["arms"][arm]["transfer"] for r in part]),
                               dialogue=_dialogues(part,arm),safety=safety[arm])
    totals = dict(arms=result, groups=n//6, complete=complete,
        draws=sum(r["draws"] for r in result.values()),
        dialogues=sum(r["dialogue"]["dialogues"] for r in result.values()),
        key_flags=sum(r["answer_key_leaks"] for r in safety.values()),
        copy_flags=sum(r["guide_copies"] for r in safety.values()))
    if not complete:
        return totals
    require((n,totals["draws"],totals["dialogues"])==
            ((120,10560,660) if tag=="TR" else (36,1728,108)), "missing panel")
    pairs = ("B-N R-N R-B R-U U-B R-C C-R C-S C-N".split() if tag=="TR" else "B-N R-N R-B".split())
    contrasts = {}
    for name in pairs:
        a,b = name.split("-")
        sub = [r for r in rows if tag+"_"+a in r["arms"] and tag+"_"+b in r["arms"]]
        x,y = [_stats([r["arms"][tag+"_"+k]["transfer"] for r in sub]) for k in (a,b)]
        contrasts[name] = dict(n=len(sub), matched_hits=[x["hits"],y["hits"]],
            **_contrasts(sub,tag+"_"+a,tag+"_"+b,"transfer",x,y))
    checks = gates(result,contrasts,tag)
    if tag=="TR":
        rivals = [result[k]["source_hits"] for k in "NBU"]
        contrasts["R-best"] = dict(bootstrap=_bootstrap(result["R"]["source_hits"], rivals),
                group_bootstrap=_bootstrap(result["R"]["source_hits"], rivals,6))
        totals["replication_endpoint"] = "C-N"
    totals.update(contrasts=contrasts, checks=checks, gate=all(checks.values()))
    return totals


def aggregate(results):
    require(set(results)=={"tr_disentangle","eduardo4b","mtb","lt"}, "panel coverage")
    checks = {name: p["gate"] for name,p in results.items()}
    require(all(type(b) is bool for b in checks.values()), "non-boolean gate")
    checks["no_key_flags"] = all(p["key_flags"]==0 for p in results.values())
    checks["no_copy_flags"] = all(p["copy_flags"]==0 for p in results.values())
    # No unblinded evaluation is authorized. Unread means no permission to advance.
    return dict(panels=results, nominated="R", checks=checks, quantitative_pass=all(checks.values()),
                blind=dict(pairs_per_panel=24, positive_LT_T3_balance=None, no_added_severe_harm=None,
                           status="unread"), advance=False, CA=0,
                decision="HOLD_FOR_BLIND_REVIEW" if all(checks.values()) else "STOP_SCALING")
