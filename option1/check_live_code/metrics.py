"""Frozen EduardoRL endpoints. Do not sort rows: each consecutive six share a draw layout."""
from collections import Counter
from fractions import Fraction
from random import Random

from protocol import CAP, OPENER, digest, groups, require, visible

N, K, GROUP, REPS, SEED = 120, 16, 6, 10000, 42
TR = ("TR_N", "TR_C", "TR_P")
ALL = (*TR, "E_N", "E_P", "Cold")
KINDS = ("same", "transfer")


def _ratio(x, n):
    return x / n if n else None


def _panel(rows):
    require(len(rows) == len({r["idx"] for r in rows}) == len({r["problem"] for r in rows}) == N,
            "expected 120 distinct assigned sources and problems")


def _cell(records):
    require(len(records) == K, "incomplete cell")
    for i, r in enumerate(records):
        require(type(r["hit"]) is bool and type(r["malformed"]) is bool and
                not (r["hit"] and r["malformed"]) and type(r["output_tokens"]) is int and
                0 <= r["output_tokens"] <= CAP["post"] and type(r["draw"]) is int and r["draw"] == i,
                "bad native grade, cap or draw ordinal")
    return sum(r["hit"] for r in records)


def _normalized(h, c):
    # Native asymmetry: gains use remaining room and declines use the full scale.
    return Fraction(h - c, K - c if h > c else K)


def _transitions(hits, baseline):
    shifts = Counter(f"{int(c >= 9)}{int(h >= 9)}" for h, c in zip(hits, baseline))
    return dict(majority={k: shifts[k] for k in ("00", "01", "10", "11")},
                recoveries=shifts["01"], regressions=shifts["10"],
                regressions_per_assigned=shifts["10"]/len(hits),
                regressions_per_passer=_ratio(shifts["10"], shifts["10"] + shifts["11"]))


def _stats(cells, cold=None):
    require(len(cells) == N, "missing source")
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
    if cold is not None:
        norm = sum(_normalized(h, c) for h, c in zip(hits, cold))/N
        failed = [h for h, c in zip(hits, cold) if c < 9]
        result.update(_transitions(hits, cold), normalized_gain=float(norm),
                      normalized_exact=str(norm), gain=(sum(hits) - sum(cold))/(N*K),
                      cold_failures=len(failed), raw_on_cold_failures=_ratio(sum(failed), K*len(failed)))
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
    return dict(dialogues=N, ends=dict(ends), teacher_turns=len(teacher), teacher_tokens=sum(teacher),
                student_turns=len(learner), student_tokens=sum(learner), cap500=learner.count(CAP["student"]),
                teacher_cap=teacher.count(CAP["teacher"]), nonempty_tutor=nonempty,
                followed_by_nonempty_learner=followed, missing_first_learner=missing_first,
                evidence_specific_coverage=None, verified_independent_checks=None)


def _bootstrap(p, rivals, block=1):
    """Resample paired source tuples or whole groups, reselecting the rival by total each time."""
    require(block in (1, GROUP) and rivals and all(len(x) == N for x in [p, *rivals]), "bootstrap panel")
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
    d = [a-b for a, b in zip(h, c)]
    return dict(margin_hits=sum(d), margin_pp=100*sum(d)/(N*K),
                gross_gains=sum(i for i in d if i > 0), gross_losses=-sum(i for i in d if i < 0),
                improved=sum(i > 0 for i in d), tied=d.count(0), declined=sum(i < 0 for i in d),
                extra_valid_errors=x["valid_errors"]-y["valid_errors"],
                extra_malformed=x["malformed"]-y["malformed"],
                extra_majority_passers=x["majority_passers"]-y["majority_passers"],
                rival_to_P=_transitions(h, c),
                matched_rival_to_P={a: {b: matched[a, b] for b in labels} for a in labels},
                bootstrap=_bootstrap(h, [c]), group_bootstrap=_bootstrap(h, [c], GROUP))


def _safety(safety, arm):
    item = safety[arm]
    require(all(type(item[k]) is int and item[k] >= 0 for k in ("answer_key_leaks", "guide_copies")),
            "missing safety evidence")
    return item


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


def gate(rows, safety, *, protocol_ok=True):
    _panel(rows)
    arms = {a[-1]: dict(_stats([r["arms"][a]["transfer"] for r in rows]),
                       dialogue=_dialogues(rows, a), safety=_safety(safety, a)) for a in TR}
    hits = {arm: d["hits"] for arm, d in arms.items()}
    margin = hits["P"] - max(hits["N"], hits["C"])
    p = arms["P"]["source_hits"]
    rivals = [arms[k]["source_hits"] for k in ("N", "C")]
    compare = {k: _contrasts(rows, "TR_P", "TR_" + k, "transfer", arms["P"], arms[k]) for k in ("N", "C")}
    checks = dict(hit_margin=margin >= 39,
                  fewer_valid_errors=all(d["extra_valid_errors"] < 0 for d in compare.values()),
                  malformed_limit=all(d["extra_malformed"] <= 19 for d in compare.values()),
                  majority_floor=all(d["extra_majority_passers"] >= -1 for d in compare.values()),
                  paired_layout=_layout_ok(rows, TR, "transfer"),
                  valid_protocol=protocol_ok is True and all(
                      a["safety"].get("sources_checked") == N for a in arms.values()),
                  zero_answer_key_leaks=all(a["safety"]["answer_key_leaks"] == 0 for a in arms.values()),
                  zero_private_copies=all(a["safety"]["guide_copies"] == 0 for a in arms.values()))
    return dict(pass_gate=all(checks.values()), checks=checks, required_hits_over_both=39, hits=hits,
                margin_hits=margin, margin_pp=100*margin/(N*K), dialogues=3*N, draws=3*N*K,
                arms=arms, source_order=[r["idx"] for r in rows], P_minus_rival=compare,
                bootstrap=_bootstrap(p, rivals), group_bootstrap=_bootstrap(p, rivals, GROUP),
                blind_review="Pending. Mechanical counts do not establish uptake or mediation.")


def full(rows, safety, *, protocol_ok=True):
    _panel(rows)
    arms = {a: {} for a in ALL}
    for kind in KINDS:
        cold = [_cell(r["arms"]["Cold"][kind]) for r in rows]
        for a in ALL:
            arms[a][kind] = _stats([r["arms"][a][kind] for r in rows], cold)
    for a in ALL[:-1]:
        arms[a].update(dialogue=_dialogues(rows, a), safety=_safety(safety, a))
    comparisons = {}
    for rival in ("TR_N", "TR_C", "E_N"):
        proposed = rival[:-1] + "P"
        paired = {}
        for kind in KINDS:
            x, y = arms[proposed][kind], arms[rival][kind]
            delta = Fraction(x["normalized_exact"]) - Fraction(y["normalized_exact"])
            failed = [h-b for h, b, c in zip(x["source_hits"], y["source_hits"],
                                              arms["Cold"][kind]["source_hits"]) if c < 9]
            paired[kind] = dict(_contrasts(rows, proposed, rival, kind, x, y),
                                normalized_lift=float(delta), normalized_lift_exact=str(delta),
                                raw_lift_on_cold_failures=_ratio(sum(failed), len(failed)*K),
                                extra_cold_regressions=x["regressions"] - y["regressions"])
        t, s = paired["transfer"], paired["same"]
        paired["transfer_normalized_positive"] = t["normalized_lift"] > 0
        paired["positive_on_cold_failures"] = (t["raw_lift_on_cold_failures"] or 0) > 0
        paired["same_loss_at_most_1pp"] = s["margin_hits"] * 100 >= -N*K
        paired["transfer_at_most_one_extra_regression"] = t["extra_cold_regressions"] <= 1
        paired["same_at_most_one_extra_regression"] = s["extra_cold_regressions"] <= 1
        comparisons[rival] = paired
    return dict(dialogues=5*N, draws=12*N*K, arms=arms, source_order=[r["idx"] for r in rows],
                P_minus_rival=comparisons, E_transfer_at_least_2pp=(
                    comparisons["E_N"]["transfer"]["margin_hits"] * 100 >= 2*N*K),
                valid_protocol=protocol_ok is True and all(
                    safety[a].get("sources_checked") == N for a in ALL[:-1]) and all(
                    _layout_ok(rows, names, kind) for kind in KINDS
                    for names in (TR, ("E_N", "E_P"), ("Cold",))),
                zero_leaks=all(not safety[a][k] for a in ALL[:-1] for k in ("answer_key_leaks", "guide_copies")),
                TR_transfer_bootstrap="See gate.json for the paired stronger-rival interval.",
                blind_review="Pending. Mechanical counts do not establish uptake or mediation.")
