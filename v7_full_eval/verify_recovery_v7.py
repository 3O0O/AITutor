"""Offline recovery from the completed eye WAL. Never open the live WAL for writing.

Run from v7_full_eval with the pinned serving runtime, or reproduce locally:
    export PYTHONDONTWRITEBYTECODE=1 TMPDIR=$PWD/tmp PYTHONPATH=.:..
    ~/.local/share/uv/python/cpython-3.12-macos-aarch64-none/bin/python3 verify_recovery_v7.py --pure-packages "$HOME/Library/Python/3.9/lib/python/site-packages"
The extra import path supplies existing pure Python SymPy and mpmath.
Running /usr/bin/python3 verify_recovery_v7.py on this Mac (Python 3.9)
writes a separate recovery_py39.json and exits nonzero on provenance drift.

Only decisions[*].trace.requests may have independent sibling interleavings.
Within each contiguous set of draft and release-gate calls, stable grouping
by candidate preserves each candidate's causal order, retries and every field.
"""
import argparse
import asyncio
import io
import sys
import tokenize
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from dag_cache_v7 import digest


def canonical_result(record):
    """Return a comparison copy. Never reorder the archived observation."""
    copy = deepcopy(record)
    for decision in copy["decisions"]:
        trace = decision["trace"]
        normalized = []
        for parallel, group in groupby(trace["requests"], lambda r: r["role"] in ("draft", "gate")):
            if parallel:
                # Only offer() branches are run in parallel. Same-slot order is significant.
                group = sorted(group, key=lambda r: r["slot"].split(":", 1)[0])
            normalized.extend(group)
        trace["requests"] = normalized
    return copy


def differences(a,b,path=""):
    if isinstance(a,dict) and isinstance(b,dict):
        for key in sorted(a.keys()|b.keys()):
            if key not in a or key not in b:
                yield dict(path=path+"/"+key, observed=a.get(key), resumed=b.get(key))
            else:
                yield from differences(a[key],b[key],path+"/"+key)
    elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b):
        for i,(x,y) in enumerate(zip(a,b)):
            yield from differences(x,y,path+"/"+str(i))
    elif digest(a)!=digest(b):
        yield dict(path=path,observed=a,resumed=b)


def compare(original, recovered):
    """Record changed interleavings and retain a digest of both complete results."""
    a, b = canonical_result(original), canonical_result(recovered)
    changed = []
    for i, (old, new) in enumerate(zip(original["decisions"], recovered["decisions"]), 1):
        x, y = (r["trace"]["requests"] for r in (old, new))
        if x != y:
            changed.append(dict(decision=i, observed=[r["role"]+"/"+r["slot"] for r in x],
                                resumed=[r["role"]+"/"+r["slot"] for r in y]))
    return dict(raw_equal=digest(original)==digest(recovered), canonical_equal=digest(a)==digest(b),
                original_digest=digest(original), recovered_digest=digest(recovered),
                original_canonical_digest=digest(a), recovered_canonical_digest=digest(b),
                differing_fields=[k for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)],
                differences=list(differences(a,b)) if digest(a)!=digest(b) else [],
                request_interleavings=changed)


def tokenize_probe():
    """Probe three affected turns on copies only. The exact recovery inputs are untouched."""
    from eye_v7 import OUT
    from v6_closed_loop import analyzer_v6, arithmetic_evidence
    rows = []
    for name, turn, contraction in (("A2-Selector_Only", 4, "I'm"),
                                    ("A2-Selector_Only", 8, "that's"),
                                    ("A2-V6_1_Uniform", 7, "it's")):
        original = json.loads((OUT/f"{name}.json").read_text())
        text = analyzer_v6.normalize(original["dialogue"][2*turn-2]["content"])
        error = None
        try:
            list(tokenize.generate_tokens(io.StringIO(text).readline))
        except tokenize.TokenError as exc:
            error = str(exc)
        if contraction not in text:
            raise ValueError("Probe no longer matches source")
        rows.append(dict(record=name, turn=turn, contraction=contraction, tokenizer_error=error,
                         tokens_used_by_provenance=len(arithmetic_evidence.tokens(text)),
                         tokens_if_apostrophe_replaced_by_space=len(arithmetic_evidence.tokens(
                             text.replace(contraction, contraction.replace("'", " "))))))
    return rows


def runtime_info():
    import sympy, mpmath
    return dict(runtime=dict(python=sys.version.split()[0], sympy=sympy.__version__, mpmath=mpmath.__version__),
                tokenize_probe=tokenize_probe(), runtime_note=(
                "Python 3.12 raises TokenError for unmatched apostrophes in contractions in three "
                "normalized student turns. The frozen provenance helper then abstains on the whole "
                "turn. Python 3.9 retains tokens and attributes the verified equalities. The "
                "apostrophe-space probe operates only on copies outside replay. This difference "
                "is never normalized away. See recovery.json and recovery_py39.json."))


async def recover():
    from engine_v7 import Engine
    from eye_v7 import OUT, ROOT, ENDPOINTS, panel, pin, track_a, track_b

    if not (OUT/"config.json").is_file():
        raise ValueError("The completed panel configuration is required")
    jobs = list(panel())
    if pin() != jobs:
        raise ValueError("Panel changed")
    source = OUT/"wal.jsonl"
    expected = json.loads((OUT/"summary.json").read_text())
    if expected["failed"]:
        raise ValueError("This check requires a completed panel")
    files = [OUT/f"{t}{i}-{p}.json" for t, i, _, p, _ in jobs]
    protected = [source, *files, OUT/"config.json", OUT/"summary.json"]

    def hashes():
        return {p.name: sha256(p.read_bytes()).hexdigest() for p in protected}

    before = hashes()
    blocked = []
    seen = Counter()
    results = {}

    async def offline(url, payload):
        blocked.append(url)
        raise RuntimeError("WAL miss, network prohibited")

    (ROOT/"runs/tmp").mkdir(mode=0o700, parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="recovery-", dir=ROOT/"runs/tmp") as tmp:
        copied = Path(tmp)/"wal.jsonl"
        shutil.copy(source, copied)
        if sha256(copied.read_bytes()).hexdigest() != before[source.name]:
            raise OSError("WAL copy differs")
        async with Engine(tmp, ENDPOINTS, max_len=24576, student_max_len=16384, active=128,
                          concurrency=32, return_token_ids=True, model_root=None, transport=offline) as engine:
            resolve = engine.cache.resolve

            async def counted(key, meta, generate):
                seen[(digest(meta), key)] += 1
                return await resolve(key, meta, generate)
            engine.cache.resolve = counted

            async def one(track, i, tutor, policy, row):
                path = OUT/f"{track}{i}-{policy}.json"
                try:
                    if track == "A":
                        record = await track_a(engine, policy, tutor, row, diagnostic=i==0)
                    else:
                        record = await track_b(engine, policy, tutor, row)
                    results[path.name] = compare(json.loads(path.read_text()), record)
                except Exception as exc:
                    results[path.name] = dict(raw_equal=False, canonical_equal=False, exception=repr(exc))

            await engine.run([lambda j=j: one(*j) for j in jobs])
            summary = engine.summary()
            logical = Counter(engine.cache.logical.items())
            physical = set(engine.cache.physical)
        copy_unchanged = sha256(copied.read_bytes()).hexdigest()==before[source.name]

    keys = {"group_commits_this_session", "elapsed", "failed"}
    original_cost = {k:v for k,v in expected.items() if k not in keys}
    resumed_cost = {k:v for k,v in summary.items() if k not in keys}
    equal = sum(row["canonical_equal"] for row in results.values())
    exact = sum(row["raw_equal"] for row in results.values())
    report = dict(
        scope="Real completed eye panel, copied WAL, no generated responses and no network allowed.",
        comparison="Full JSON objects. Stable group only contiguous draft/gate entries within "
                   "decisions[*].trace.requests by candidate slot before the first colon. "
                   "Preserve all per-candidate order, retries, fields and other lists. "
                   "Each replay can produce a different interleaving.",
        panel_size=len(jobs), raw_equal=exact, canonical_equal=equal,
        changed_decisions=sum(len(r.get("request_interleavings",[])) for r in results.values()),
        network_attempts=len(blocked), blocked_urls=blocked,
        original_files_unchanged=before==hashes(), original_sha256=before,
        copied_wal_unchanged=copy_unchanged, new_wal_commits=summary["group_commits_this_session"],
        logical_calls_replayed=sum(seen.values()), unique_physical_keys=len({key for _,key in seen}),
        logical_identity_multiset_equal=seen==logical,
        physical_key_set_equal={key for _,key in seen}==physical,
        accounting_equal=original_cost==resumed_cost,
        accounting_comparison="All counters globally, by role and by policy. Excludes elapsed, failed "
                              "and group_commits_this_session, which describe the original session only.",
        original_accounting=original_cost, recovered_accounting=resumed_cost,
        by_record=dict(sorted(results.items())))
    report["passed"] = (equal==len(jobs) and not blocked and copy_unchanged and not report["new_wal_commits"]
                        and report["original_files_unchanged"] and report["accounting_equal"]
                        and report["logical_identity_multiset_equal"] and report["physical_key_set_equal"])
    report.update(runtime_info())
    path = ROOT/"private/reports"/("recovery_py39.json" if sys.version_info[:2]==(3,9) else "recovery.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print({k:v for k,v in report.items() if type(v) in (int,bool)})
    for name, row in results.items():
        if not row["canonical_equal"]:
            print(name, row.get("exception") or row.get("differing_fields"))
    if not report["passed"]:
        raise RuntimeError(f"See {path}")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pure-packages", type=Path,
                        help="Optional path supplying the existing pure Python sympy and mpmath")
    args = parser.parse_args()
    if args.pure_packages:
        sys.path.append(str(args.pure_packages))
    asyncio.run(recover())
