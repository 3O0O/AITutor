"""Source-paired EduardoRL summaries. Only transfer totals decide spending."""
from collections import Counter, defaultdict
from fractions import Fraction
from math import isfinite
from random import Random

N = 96
K = 16
REPS = 10000
SEED = 42
TR = ("TR_N", "TR_G", "TR_F")
ALL = (*TR, "E_N", "E_F", "Cold")
ACTIONS = ("native", "preserve", "intervene", "fallback")


def _ratio(x, n):
    return x / n if n else None


def _panel(rows):
    if (len(rows) != N or len({r["idx"] for r in rows}) != N or
            len({r["problem"] for r in rows}) != N):
        raise ValueError("expected 96 distinct source indices and problems")
    return sorted(rows, key=lambda r: r["idx"])


def _cell(records):
    if len(records) != K:
        raise ValueError("incomplete cell")
    for i, r in enumerate(records):
        if (type(r["hit"]) is not bool or type(r["malformed"]) is not bool or
                (r["hit"] and r["malformed"]) or type(r["output_tokens"]) is not int or
                not 0 <= r["output_tokens"] <= 800 or r.get("draw", i) != i):
            raise ValueError("bad native grade, cap or draw ordinal")
    return sum(r["hit"] for r in records)


def _normalized(h, c):
    return Fraction(h - c, K - c if h > c else K)


def _transitions(hits, baseline):
    shifts = Counter(f"{int(c >= 9)}{int(h >= 9)}" for h, c in zip(hits, baseline))
    return dict(majority={k: shifts[k] for k in ("00", "01", "10", "11")},
                regressions=shifts["10"], regressions_per_assigned=shifts["10"]/len(hits),
                regressions_per_passer=_ratio(shifts["10"], shifts["10"] + shifts["11"]))


def _stats(cells, cold=None):
    hits = [_cell(c) for c in cells]
    attempts = [r for c in cells for r in c]
    malformed = sum(r["malformed"] for r in attempts)
    result = dict(hits=sum(hits), draws=len(attempts), mean_hits_of_16=sum(hits)/N,
                  raw=sum(hits)/len(attempts), malformed=malformed,
                  valid_errors=len(attempts) - sum(hits) - malformed,
                  cap800=sum(r["output_tokens"] == 800 for r in attempts),
                  output_tokens=sum(r["output_tokens"] for r in attempts), source_hits=hits)
    if cold is not None:
        norm = sum(_normalized(h, c) for h, c in zip(hits, cold))/N
        failed = [h for h, c in zip(hits, cold) if c < 9]
        result.update(_transitions(hits, cold), normalized_gain=float(norm),
                      normalized_exact=str(norm), gain=(sum(hits) - sum(cold))/(N*K),
                      cold_failures=len(failed), raw_on_cold_failures=_ratio(sum(failed), K*len(failed)))
    return result


def _hint(text):
    return (text or "").replace("<end_of_conversation>", "").strip()


def _distinct(d):
    a, b = (" ".join(_hint(d[k]).split()) for k in ("a", "b"))
    return bool(a and b and a != b)


def _eligible(d, preceding, delivered):
    """Mechanical upper bound. A canned opening evidences a request, never mastery."""
    a = d["action"]
    ab, ba = d.get("ab"), d.get("ba")
    if (ab is None) != (ba is None) or (ab is not None and not (isfinite(ab) and isfinite(ba))):
        raise ValueError("incomplete or non-finite choice margins")
    if a not in ACTIONS or _hint(d["b"] if a == "intervene" else d["a"]) != delivered:
        raise ValueError("decision and delivered reply disagree")
    if a in ("fallback", "native"):
        return False
    if ab is None or not ((ab > 0 > ba) if a == "preserve" else (ba > 0 > ab)):
        raise ValueError("decision without two-order agreement")
    return bool(_distinct(d) and preceding.strip() and delivered)


def _dialogues(rows, arm):
    turns, after_opener = Counter(), Counter()
    covered = 0
    generated_learner_turns = 0
    ends = Counter()
    for r in rows:
        record = r["arms"][arm]
        history, decisions = record["turns"], record["decisions"]
        if not (1 <= len(history) <= 22 and len(decisions) == len(history)//2 and
                all(t["role"] == ("teacher" if j % 2 else "student")
                    for j, t in enumerate(history))):
            raise ValueError("invalid dialogue layout")
        ends[record.get("end", "unknown")] += 1
        generated_learner_turns += len(history[2::2])
        eligible = 0
        for j, d in enumerate(decisions):
            if (d["action"] == "native") != arm.endswith("_N"):
                raise ValueError("policy mix-up")
            active = _eligible(d, history[2*j]["content"], history[2*j+1]["content"])
            continued = 2*j+2 < len(history) and bool(history[2*j+2]["content"].strip())
            eligible += active
            counts = Counter({d["action"]: 1}, n=1, structural=int(active),
                             followed_by_nonempty_learner=int(continued))
            turns.update(counts)
            if j:
                after_opener.update(counts)
        covered += int(bool(decisions) and 5*eligible >= 4*len(decisions))

    def rates(counter):
        return dict(teacher_turns=counter["n"], counts={k: counter[k] for k in ACTIONS},
                    rates={k: _ratio(counter[k], counter["n"]) for k in ACTIONS},
                    override_rate=_ratio(counter["intervene"], counter["n"]),
                    followed_by_nonempty_learner=counter["followed_by_nonempty_learner"],
                    structural_grounding_rate=_ratio(counter["structural"], counter["n"]),
                    structural_turns=counter["structural"])

    return dict(dialogues=N, ends=dict(ends), **rates(turns), after_opener=rates(after_opener),
                generated_learner_turns=generated_learner_turns, scripted_openers=N,
                structurally_covered_dialogues=covered, structural_dialogue_rate=covered/N,
                structural_80pct_both_levels=5*covered >= 4*N, blind_verified_rate=None)


def _bootstrap(f, rivals):
    """Resample complete source tuples. Reselect the strongest total on every draw."""
    rng = Random(SEED)
    samples = []
    for _ in range(REPS):
        ix = rng.choices(range(N), k=N)
        top = max(sum(hits[i] for i in ix) for hits in rivals)
        samples.append(sum(f[i] for i in ix) - top)
    samples.sort()
    lo, hi = samples[REPS//40-1], samples[REPS - REPS//40-1]
    return dict(seed=SEED, paired_sources=N, replicates=REPS, ci95_hits=[lo, hi],
                ci95_pp=[100*x/(N*K) for x in (lo, hi)], percentile="nearest rank",
                rival="maximum resampled arm total")


def gate(rows):
    rows = _panel(rows)
    arms = {}
    for name in TR:
        arms[name[-1]] = dict(_stats([r["arms"][name]["transfer"] for r in rows]),
                              dialogue=_dialogues(rows, name))
    hits = {arm: d["hits"] for arm, d in arms.items()}
    margin = hits["F"] - max(hits["N"], hits["G"])
    bootstrap = _bootstrap(arms["F"]["source_hits"], [arms[k]["source_hits"] for k in ("N", "G")])
    return dict(pass_gate=margin >= 31, required_hits_over_both=31, hits=hits,
                margin_hits=margin, margin_pp=100*margin/(N*K), dialogues=3*N, draws=3*N*K,
                arms=arms, source_order=[r["idx"] for r in rows], bootstrap=bootstrap,
                groundedness="Structural eligibility only. Blinded verification pending.")


def full(rows):
    rows = _panel(rows)
    arms = {a: {} for a in ALL}
    for kind in ("same", "transfer"):
        cold = [_cell(r["arms"]["Cold"][kind]) for r in rows]
        for a in ALL:
            arms[a][kind] = _stats([r["arms"][a][kind] for r in rows], cold)
    for a in ALL[:-1]:
        arms[a]["dialogue"] = _dialogues(rows, a)
    comparisons = {}
    for rival in ("TR_N", "TR_G", "E_N"):
        f = arms[rival[:-1] + "F"]
        paired = {}
        for kind in ("same", "transfer"):
            x, y = f[kind], arms[rival][kind]
            diff = x["hits"] - y["hits"]
            delta = Fraction(x["normalized_exact"]) - Fraction(y["normalized_exact"])
            paired[kind] = dict(margin_hits=diff, margin_pp=100*diff/(N*K),
                                normalized_lift=float(delta),
                                extra_cold_regressions=x["regressions"] - y["regressions"],
                                rival_to_F=_transitions(x["source_hits"], y["source_hits"]))
        t, s = paired["transfer"], paired["same"]
        paired["transfer_positive"] = t["margin_hits"] > 0 and t["normalized_lift"] > 0
        paired["same_loss_at_most_1pp"] = s["margin_hits"] * 100 >= -N*K
        paired["transfer_at_most_one_extra_regression"] = t["extra_cold_regressions"] <= 1
        paired["same_at_most_one_extra_regression"] = s["extra_cold_regressions"] <= 1
        comparisons[rival] = paired
    e_ci = _bootstrap(arms["E_F"]["transfer"]["source_hits"],
                      [arms["E_N"]["transfer"]["source_hits"]])
    return dict(dialogues=5*N, draws=12*N*K, arms=arms, source_order=[r["idx"] for r in rows],
                F_minus_rival=comparisons, E_transfer_bootstrap=e_ci,
                TR_transfer_bootstrap="See gate.json for the paired stronger-rival interval.",
                groundedness="Structural eligibility only. Blinded verification pending.")


def packet(rows):
    """Use F at move three or later. The opening request is scripted in rollout.py."""
    rng = Random(SEED)
    groups = defaultdict(list)
    abstentions = []
    for r in _panel(rows):
        for arm in ("TR_F", "E_F"):
            if arm not in r["arms"]:
                continue
            rec = r["arms"][arm]
            turns = rec["turns"]
            for j, d in enumerate(rec["decisions"]):
                if j < 2 or not any(t["content"].strip() for t in turns[2:2*j:2]):
                    continue
                if _eligible(d, turns[2*j]["content"], turns[2*j+1]["content"]):
                    groups[arm, d["action"]].append((r, arm, j, d))
                elif d["action"] == "fallback" and _distinct(d):
                    abstentions.append((r, arm, j, d))

    # Balance across tutor and action strata, with priority for scarce strata.
    # Prefer distinct sources. If scarce, retain different moves and report clustering.
    for pool in groups.values():
        rng.shuffle(pool)
    sample, used = [], set()
    strata = sorted(groups, key=lambda k: len(groups[k]))
    for distinct_only in (True, False):
        while len(sample) < 32:
            before = len(sample)
            for k in strata:
                for i, entry in enumerate(groups[k]):
                    idx = entry[0]["idx"]
                    if not distinct_only or idx not in used:
                        used.add(idx)
                        sample.append(groups[k].pop(i))
                        break
                if len(sample) == 32:
                    break
            if len(sample) == before:
                break
    # A deliberate decision may be scarce. Review genuine pairs on which the
    # selector abstained only to fill a shortfall. They earn no coverage.
    if len(sample) < 32:
        rng.shuffle(abstentions)
        sample.extend(abstentions[:32-len(sample)])
        used.update(r["idx"] for r, _, _, _ in sample)

    blind = dict(instructions=[
        "Give separate readers or rerankers only their assigned panel. Lock rankings before unsealing.",
        "Use the task and supplied turns for the full view. Use the task and only student turns for the withdrawal view.",
        "Rank the unchanged candidates in both orders. Record a tie or neither where appropriate.",
        "For each reply cite learner evidence or its absence. Check mathematical soundness, who introduced the step, and support for unaided justification.",
        "Full readers should flag whether older learner work matters. Assess later independent attempts separately after locking choices."
    ])
    keys = []
    for r, arm, j, d in sample:
        turns = r["arms"][arm]["turns"]
        keys.append(dict(idx=r["idx"], arm=arm, move=j+1, action=d["action"],
                         next_student_offset=2*j+2 if 2*j+2 < len(turns) else None))
    for view in ("full", "ablated"):
        order = list(range(len(sample)))
        rng.shuffle(order)
        blind[view] = []
        for ordinal, i in enumerate(order, 1):
            r, arm, j, d = sample[i]
            prefix = r["arms"][arm]["turns"][:2*j+1]
            if view == "ablated":
                prefix = prefix[-1:]
            slots = rng.choice(("ab", "ba"))
            blind[view].append(dict(case=ordinal, problem=r["problem"],
                                    turns=[dict(role=t["role"], content=t["content"]) for t in prefix],
                                    candidates=[d[k] for k in slots]))
            keys[i][view] = dict(case=ordinal, order=slots)
    return blind, dict(keys=keys, seed=SEED, count=len(sample), shortfall=32-len(sample),
                       distinct_sources=len(used), strata=dict(Counter(
                           k["arm"] + "_" + k["action"] for k in keys)))
