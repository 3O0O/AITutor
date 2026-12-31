"""Locked v4 inputs. No inference, no imports from either engine.

Run python3 -B v4_multiturn/prepare_data.py --verify for offline verification.
Default rebuilds from pinned local inputs. --download restores missing raw
inputs first (requires duckdb 1.3.2 only for a fresh Parquet conversion).
The official test caches contain fingerprints only. All paths are relative
to this file. Model code must use online_input or online_context exclusively.
"""
import argparse
import hashlib
import json
import re
import runpy
import tempfile
import unicodedata
from collections import Counter
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from urllib.request import urlopen

HOME = Path(__file__).resolve().parent
DATA = HOME / "data"
ROOT = HOME.parent
OLD = ROOT / "v3_control"
GSM = ROOT / "scratch/live_diagnostic_data/baselines_280/gsm8k-main-train.jsonl"
SEALED = ROOT / "public_release_aitutor/v2_overnight/manifests/manifest_v2_500.json"
RAW = DATA / "track_a_raw"
REPO = "dmacjam/eduardoRL-transfer-dataset"
REV = "5d7529f06359f31b692c92634f5cc11c8b7953af"
PARQUET = {
    "train": "5171c9891b502f9792b14ac2b15684ce85b8ceb2593689ed3e88b9f349b25d61",
    "test": "109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0",
    "all_test": "a77fb2c874336a197407f20ca03d827bd4916be6d73073ca9e90fd8964a32411",
}
COLUMNS = ("problem", "answer", "llama8b_solve_rate", "transfer_problem",
           "transfer_answer", "pre_solve_rate", "pre_solve_rate_n_scored",
           "pre_solve_rate_transfer_problem", "pre_solve_rate_transfer_n_scored")
NROWS = {"train": 10000, "test": 500, "all_test": 1945}
PINS = {
    "train": "6173421eb490faff2a18c624de21d85152e16521441e3adb641834999be27dcd",
    "test": "6ff40f2027c0e7deb8542404cdfdfa0719b7668ed470688a30530a7999b8eb17",
    "all_test": "64c38ff52697c1ffab76bf002ef1b3ef279f002384fde4c02b5b3de06a3b2fdb",
}
SEED = "v4_multiturn/20261229/1"
SPLITS = ("stage0_eye_4", "stage0a_16", "stage0b_32")
TUTORS = ("Qwen3.8-27B", "Eduardo-27b")
ID = re.compile(r"(track1_gsm8k_3b|track1_bigmath_3b|track2_bigmath_8b)-([0-9]+)")
TEXTS = ("problem", "transfer_problem")
VIEWS = ("normalized", "masked", "compact", "letters")
REJECT = {
    2587: "The zero is exactly 2, in no open unit interval with integer endpoints.",
    4447: "Escaped underscores break several coefficient indices.",
    2738: "Period defined using equality of terms instead of equality of remainders.",
    7040: "Impossible source key for positive m,n and trailing broken markup.",
    8092: "Size and packing assumptions unspecified for both types of fruit.",
    8431: "The source perpendicular bisector gives m=5 and c=-2, hence 3, not -1.",
    8622: "Exhaustive enumeration yields 48 valid source triples, not 117.",
    8700: "Malformed TeX command and unclear distinctness of inputs.",
    2700: "Sample frequencies do not imply exact population proportions.",
    3415: "Missing visual, ambiguous grid dimensions and objective.",
    3526: "Undefined TeX commands equal/plus/minus.",
    4083: "Six odd divisors of 360 are possible, contradicting the key of five.",
    5211: "Escaped underscores break the sequence subscripts.",
    5215: "Requested quantity ambiguous between sections and feet.",
    5998: "An odd function vanishes at zero, contradicting the product constraint.",
    6032: "Source leaves simultaneous versus successive updates ambiguous.",
    7245: "Source does not specify integer rounding or crossing a threshold.",
    7905: "The source key k=9 does not solve the stated equality.",
    8914: "Equal student workload does not entail equal group sizes.",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf8")).hexdigest()


def rank(*parts):
    return sha("|".join(map(str, (SEED,) + parts)))


def dump(row):
    return json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)


def write(path, obj):
    text = ("".join(dump(x)+"\n" for x in obj) if path.suffix == ".jsonl"
            else json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)+"\n")
    path.write_bytes(text.encode("utf8"))


def read(path):
    text = path.read_bytes().decode("utf8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.split("\n") if line]
    return json.loads(text)


def normal(s):
    require(isinstance(s, str) and s.strip(), "Missing problem")
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())


def fingerprints(text):
    norm = normal(text)
    return [sha(norm), sha(re.sub(r"\d+(?:[.,]\d+)*", "#", norm)),
            sha(re.sub("[^a-z0-9]", "", norm)), sha(re.sub("[^a-z]", "", norm))]


def hashes(row):
    return [fingerprints(row[k]) if row[k] is not None else None for k in TEXTS]


def download_a():
    """Materialize pinned UTF-8 rows in physical file order, without persisting test golds."""
    RAW.mkdir(exist_ok=True)
    for split, digest in PARQUET.items():
        dest = RAW / (split + ".jsonl")
        if dest.exists():
            require(sha(dest.read_bytes()) == PINS[split], f"Cache drift: {dest}")
            continue
        name = split+"-00000-of-00001.parquet"
        with tempfile.TemporaryDirectory(dir=RAW) as tmp:
            src = Path(tmp)/name
            with urlopen(f"https://huggingface.co/datasets/{REPO}/resolve/{REV}/data/{name}",
                         timeout=120) as reply:
                src.write_bytes(reply.read())
            require(sha(src.read_bytes()) == digest, f"Parquet drift: {split}")
            convert(src, split, Path(tmp)/dest.name)
            (Path(tmp)/dest.name).replace(dest)


def convert(src, split, dest):
    import duckdb
    require(sha(src.read_bytes()) == PARQUET[split], "Parquet mismatch")
    with duckdb.connect(":memory:") as db:
        db.execute("set threads=1")
        result = db.execute("select * from read_parquet(?)", [str(src)])
        require(tuple(c[0] for c in result.description) == COLUMNS, "Unexpected HF schema")
        rows = [dict(zip(COLUMNS, r)) for r in result.fetchall()]
    require(len(rows) == NROWS[split], "Row count mismatch")
    if split != "train":
        rows = [dict(row_idx=i, **dict(zip(TEXTS, hashes(r)))) for i, r in enumerate(rows)]
    write(dest, rows)
    require(sha(dest.read_bytes()) == PINS[split], "Materialization drift")


class Block:
    """Symmetric comparison across both sides, never within a paired family."""
    def __init__(self):
        self.ids = set()
        self.views = {k: set() for k in VIEWS}

    def add(self, i, signatures):
        if i is not None:
            self.ids.add(i)
        for sig in signatures:
            if sig is not None:
                require(len(sig) == len(VIEWS), "Incomplete fingerprint")
                for k, h in zip(VIEWS, sig):
                    self.views[k].add(h)

    def merge(self, other):
        self.ids.update(other.ids)
        for k in VIEWS:
            self.views[k].update(other.views[k])

    def collision(self, i, sigs):
        if i in self.ids:
            return "id"
        for sig in sigs:
            if sig:
                for k, h in zip(VIEWS, sig):
                    if h in self.views[k]:
                        return k
        return None

    def counts(self):
        return dict(ids=len(self.ids), **{k: len(s) for k, s in self.views.items()})

    def overlap(self, other):
        return dict(ids=len(self.ids & other.ids),
                    **{k: len(s & other.views[k]) for k, s in self.views.items()})


def history(train):
    """Scan both full run trees, including failed screens, cache entries and variants."""
    sources, stems, evidence = {}, set(), {}
    ids, prior, direct = set(), Block(), set()
    def load(p):
        data = p.read_bytes()
        sources[str(p.relative_to(ROOT))] = sha(data)
        return data

    def visit(obj):
        if isinstance(obj, dict):
            for key, value in obj.items():
                if key in (*TEXTS, "question") and value:
                    stems.add(value)
                if key in ("problem_id", "problem_ids", "excluded_problem_ids") and value:
                    for pid in value if isinstance(value, list) else [value]:
                        require(ID.fullmatch(pid), f"Unknown prior ID {pid}")
                        direct.add(pid)
                visit(value)
        elif isinstance(obj, list):
            for item in obj:
                visit(item)

    def scan(p):
        raw = load(p).decode("utf8")
        found = {m.group() for m in ID.finditer(p.name+"\n"+raw)}
        ids.update(found)
        if p.suffix == ".json":
            visit(json.loads(raw))
        elif p.suffix == ".jsonl":
            for line in raw.split("\n"):
                if line:
                    visit(json.loads(line))
        else:
            require(p.suffix in (".txt", ".md"), f"Unknown prior file {p}")
        return found

    for base in (OLD/"runs", OLD/"stage2a/runs"):
        found, files = set(), 0
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.name != ".DS_Store":
                found.update(scan(p))
                files += 1
        require(files and found, "Missing run history")
        evidence[str(base.relative_to(ROOT))] = {"files": files, "ids": sorted(found)}
    require(direct <= ids, "Prior ID not captured")
    txt = OLD/"stage2a/data/excluded_prior_ids.txt"
    listed = scan(txt)
    require(listed == set(txt.read_text(encoding="utf8").splitlines()), "Invalid exclusion file")
    evidence["excluded_prior_ids"] = sorted(listed)
    pools = set()
    for d in (OLD/"data", OLD/"stage2a/data"):
        pins = json.loads(load(d/"checksums.json"))
        for p in sorted(d.glob("*.jsonl")):
            scan(p)
            require(sources[str(p.relative_to(ROOT))] == pins[p.stem], f"Pool drift {p}")
            for r in read(p):
                i = r["source_row"]
                require(i not in pools and r["problem_id"] == f"{r['track']}-{i}" and
                        all(r[k] == train[i][k] for k in TEXTS) and
                        all(str(r[k+"_int"]) == train[i][k] for k in ("answer", "transfer_answer"))
                        and r["pre_solve_rate"] == train[i]["pre_solve_rate"]
                        and r["pre_solve_rate_transfer"] == train[i]["pre_solve_rate_transfer_problem"],
                        f"Upstream row alignment failed {i}")
                pools.add(i)
    require(len(pools) == 256, "Incomplete historical data")
    idx = OLD/"data/eduardo_test_index.json"
    index = json.loads(load(idx))
    require(sha(idx.read_bytes()) == read(OLD/"data/checksums.json")[idx.stem] and
            index["revision"] == REV and index["split"] == "test" and len(index["rows"]) == 500,
            "Unpinned official index")
    tests, coverage = {}, {}
    for split in ("test", "all_test"):
        block = tests[split] = Block()
        rows = read(RAW/(split+".jsonl"))
        for i, row in enumerate(rows):
            require(i == row["row_idx"], "Missing test row")
            if split == "test":
                src = index["rows"][i]
                require(src["row_idx"] == i and all(
                    (row[k][:2] if row[k] else None) == src[k] for k in TEXTS), "Test drift")
            block.add(i, [row[k] for k in TEXTS])
        n = sum(r["transfer_problem"] is not None for r in rows)
        require(n == {"test":494, "all_test":1919}[split], "Unexpected transfer coverage")
        coverage[split] = {k: {r[k][0] for r in rows if r[k]} for k in TEXTS}
        evidence[split] = dict(sources=len(rows), paired=n,
                               unique_sources=len(coverage[split]["problem"]),
                               unique_transfers=len(coverage[split]["transfer_problem"]))
    evidence["test_vs_all_test"] = {k:len(coverage["test"][k] & coverage["all_test"][k])
                                    for k in TEXTS}

    gsm = [json.loads(x)["question"] for x in load(GSM).splitlines()]
    sealed = Block()
    families = set()
    for row in json.loads(load(SEALED))["items"]:
        if row["sealed_for_full_scale"]:
            i = row["row_index"]
            require(row["gsm8k_split"] == "train" and sha(gsm[i]) == row["problem_sha256"],
                    "GSM8K alignment failed")
            sealed.add(i, [fingerprints(gsm[i])])
            families.add(row["family_id"])
    require(len(sealed.ids) == len(families) == 140, "Missing sealed family")

    big, old_gsm = set(), set()
    for pid in ids:
        track, val = ID.fullmatch(pid).groups()
        i = int(val)
        if track == "track1_gsm8k_3b":
            old_gsm.add(i)
            prior.add(i, [fingerprints(gsm[i])])
        else:
            big.add(i)
            prior.add(i, hashes(train[i]))
    require(pools <= big, "Missing prior ID")
    for text in stems:
        prior.add(None, [fingerprints(text)])
    # backup_pool._select screened the contiguous prefix through row 337.
    screened = Block()
    for i in range(1+max(r["source_row"] for r in read(OLD/"stage2a/data/track1_backup_16.jsonl"))):
        screened.add(i, hashes(train[i]))
    evidence.update(train_ids=sorted(big), gsm_ids=sorted(old_gsm), pool_rows=len(pools),
                    prior_ids=sorted(ids), observed_distinct_texts=len(stems), files_sha256=sources,
                    sealed_family_ids=sorted(families), sealed_rows=sorted(sealed.ids))
    return {**tests, "sealed":sealed, "prior":prior, "backup_scan":screened}, evidence


def upstream():
    for split, pin in PINS.items():
        path = RAW/(split+".jsonl")
        data = path.read_bytes()
        require(sha(data) == pin and len(data.splitlines()) == NROWS[split], f"Bad cache {split}")
    train = read(RAW/"train.jsonl")
    return train, *history(train)


def quality(r):
    if not r["transfer_problem"] or not r["transfer_answer"]:
        return "missing_pair"
    values = (r["answer"], r["transfer_answer"])
    if not all(re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", x) for x in values):
        return "non_scalar_or_symbolic"
    if Fraction(values[0]) == Fraction(values[1]):
        return "same_answer"
    if normal(r["problem"]) == normal(r["transfer_problem"]):
        return "same_text"
    for k in TEXTS:
        t = r[k]
        if (not re.search("[A-Za-z]{3}", t) or t.count("$") % 2 or
                t.count("{") != t.count("}") or "\ufffd" in t or
                not unicodedata.normalize("NFKC", t).replace("\n", " ").isprintable() or
                re.search(r"\b(?:diagram|figure|pictured|image|solution:|answer:)|\\boxed|\[asy\]", t, re.I)):
            return "presentation"
    return None


def sample(train, blocks):
    # Fixed empirical midpoint quantiles, including both tails. Each consecutive
    # group of 13 gets one eye, four shared and four fork slots per tutor.
    population = sorted(r["pre_solve_rate"] for r in train)
    targets = [population[(2*i+1)*len(train)//104] for i in range(52)]
    banned, selected = Block(), Block()
    for block in blocks.values():
        banned.merge(block)
    excluded, eligible = Counter(), Counter()
    candidates = {}
    for i, row in enumerate(train):
        sig = hashes(row)
        reason = banned.collision(i, sig) or quality(row)
        if reason:
            excluded[reason] += 1
            continue
        rate = row["pre_solve_rate"]
        candidates.setdefault(rate, []).append((rank("sample", i), i, sig))
        eligible[rate] += 1
    for pool in candidates.values():
        pool.sort(reverse=True)
    picked, dropped = [], {}
    for rate in targets:
        while candidates[rate]:
            _, i, sig = candidates[rate].pop()
            fail = selected.collision(i, sig) or REJECT.get(i)
            if fail:
                dropped[str(i)] = fail
                continue
            selected.add(i, sig)
            picked.append(i)
            break
        else:
            raise ValueError(f"Insufficient eligible pairs for rate {rate}")
    stats = dict(upstream=Counter(population), screened_out_first_match=excluded,
                 eligible_before_review=eligible, targets=Counter(targets), skipped=dropped)
    return picked, stats


# Independent arithmetic/reasoning checks on both sides. A new sample requires
# a new review. These are private review notes, never included in online_input.
REVIEW = {
    8230: (21, 60, "Count zero, one or two nonadjacent consonant positions with 1,4,3 placements."),
    7834: (10, 17, "Negative entries form disjoint row/column stars, at most 2n-2 negatives. Two stars attain it."),
    3667: (24, 10, "Half of diagonal squared minus both side squares, by the dot product identity."),
    7603: (22, 23, "19 in the matching hundreds block, plus one in each of the other 3 or 4 blocks."),
    7443: (40, 30, "Solve the tiered pricing quadratics, rejecting roots beyond the price floor."),
    2493: (50, 60, "The tall powers stabilize at 36 modulo 100. Initial exponents match for n=16 mod 20."),
    4313: (31, 3156, "The exponent-over-prime sum must equal one. The possibilities are 4,27 and additionally 3125."),
    8756: (539, 211, "One fixed point per rounded target value in inclusive ranges 0..538 and 0..210."),
    2856: (3, -8, "Opposite log arguments cancel the odd terms, leaving twice the constant."),
    7911: (5, 6, "Subtract one fourth of the squared transverse difference from the product of projections."),
    6148: (8, 12, "Add one to the maximum safe counts 2+2+1+2 or 3+3+2+3."),
    7673: (23, 21, "After the first minimum the map is increasing. Iterate from -2 or -4 three more times."),
    5937: (16, 20, "Shoelace with the kite axes gives target area (4 times first area + twice inner area)/5."),
    8009: (1941, 3922, "Subtract integers with one or two set bits. There are 66 and 78."),
    3275: (8, 18, "Telescope the reciprocal binomial factor, yielding twice the base squared."),
    3411: (1, 2, "The nearest major-axis endpoint is 5 units from the center."),
    5055: (32, 64, "At most one per complement pair. A common fixed bit attains half."),
    9751: (-6, -15, "Minimum diagonal product minus maximum off-diagonal product."),
    8171: (10, 7, "Iterate the recurrence. Thresholds are crossed at sums 4017 and 4337."),
    4158: (20, 22, "Common progressions 8+15j through 302 and 15+28j through 603."),
    2434: (2005, 150, "Interpolate along the diagonal line, with respective slopes 395 and 20."),
    2161: (2, -2, "Oddness forces the constant to -1. Negate the value at one."),
    5971: (2, 3, "Cosine rule with included angle pi/6 gives squared sides 4 and 9."),
    7941: (-7, -11, "Summing all three equations negates the sum of the constants."),
    2849: (2500, 3600, "At either median the sum is the square of half the count."),
    4042: (46, 32, "Initial heads plus the flipped fraction times the excess of tails."),
    3920: (200, 300, "Multiply allowed leading digits by 100 choices for the next two."),
    9178: (14, 22, "Negative divisor count is odd precisely for square magnitudes."),
    8235: (2, 4, "Equal terms attain four divided by the fixed pair sum."),
    4098: (9, 16, "The ratio and its reciprocal sum to at least two, attained at equality."),
    8595: (94, 75, "Barycentric weights are the reciprocals of one plus each ratio. Product equals sum plus two."),
    4626: (300, 200, "Sum 9 or 5 double rebounds after the initial drop, then round."),
    4265: (1, -2, "Absolute exponents are 1 and 2. The leading term must not vanish."),
    4162: (7, 5, "Pair symmetric terms to make logarithms of the base."),
    6278: (-2, 4, "Twice the real part after division by 1+i and subtracting the offset."),
    3134: (7, 9, "Add the major semiaxis and focal distance."),
    7426: (60, 75, "Multiply the third headcount by retention fractions 2/3 and 3/4."),
    6677: (1342, 4050, "Repeat blocks of three with sums 2 and 6."),
    6707: (401, 337, "Injectivity forces a fixed point, giving 2005/5 and 2022/6."),
    2699: (2, -2, "The diagonal is twice the directed first half or minus twice the reversed second half."),
    2059: (588, 2016, "Anchor the unique color, subtract adjacent same-color pairs as a block. Rotations identified."),
    8183: (2, 6, "The trigonometric terms sum to one in each expression."),
    7609: (-40, -90, "Choose the reciprocal term twice and the negative term three times."),
    5878: (804095, 602073, "Add the four terms by decimal place value."),
    3898: (2, 10, "The distance between endpoints must reach the bound, with a positive parameter."),
    3287: (1, 7, "Multiply by the product and cancel the nonzero sum."),
    6802: (-6, -9, "Sum the signed displacements including the negative starting position."),
    9451: (-12, -20, "The negative value requires the affine branch. Subtract 3 or 4 from -9 or -16."),
    7459: (60, 40, "Divide the scaled spend difference 1800 or 600 by 30 or 15."),
    3933: (78, 170, "Multiply term count by midpoint 6 or 10."),
    6146: (15, 28, "Match coefficients. Ordered factors are (3,4) and (7,3)."),
    9648: (500, 540, "Scale total spend 250 by two or 180 by three."),
}


def allocate(picked, train):
    require(len(picked) == 52 and set(picked) == REVIEW.keys(), "Unreviewed or changed draw")
    groups = {s: [] for s in SPLITS}
    for quartile in range(4):
        segment = picked[13*quartile:13*quartile+13]
        order = sorted(segment, key=lambda i: rank("partition", i))
        for j, i in enumerate(order):
            row = train[i]
            a, b, _ = REVIEW[i]
            require((str(a), str(b)) == (row["answer"], row["transfer_answer"]), f"Key error {i}")
            split = SPLITS[0 if j == 0 else 1 if j <= 4 else 2]
            meta = dict(source=REPO, revision=REV, source_split="train", split=split,
                        difficulty=1-row["pre_solve_rate"], upstream_pass_rate=row["pre_solve_rate"],
                        rate_quartile=quartile+1,
                        **{k: row[k] for k in COLUMNS if "rate" in k})
            if j >= 5:
                t, slot = divmod(j-5, 4)
                meta.update(assigned_tutor=TUTORS[t], target_fork_after_turn=(2,4,4,6)[slot])
            fid = f"eduardo:train:{i}"
            groups[split].append(dict(
                family_id=fid, source_id=i, metadata=meta,
                online_input=dict(family_id=fid, problem=row["problem"]),
                **{k: row[k] for k in (*TEXTS, "answer", "transfer_answer")}))
    for group in groups.values():
        group.sort(key=lambda r: rank("order", r["source_id"]))
    return groups


def audit_a(groups, train, blocks):
    seen, manifest, overlap, selected = Block(), {}, {}, {}
    for name, n in zip(SPLITS, (4,16,32)):
        rows = groups[name]
        require(len(rows) == n, f"Wrong size {name}")
        subset = selected[name] = Block()
        for row in rows:
            i = row["source_id"]
            require(row["family_id"] == f"eduardo:train:{i}" and
                    row["online_input"] == {"family_id": row["family_id"], "problem": train[i]["problem"]}
                    and all(row[k] == train[i][k] for k in (*TEXTS, "answer", "transfer_answer"))
                    and row["metadata"]["split"] == name, f"Misaligned row {i}")
            sig = hashes(row)
            require(not seen.collision(i, sig), f"Cross-family match {i}")
            seen.add(i, sig)
            subset.add(i, sig)
        manifest[name] = dict(count=n, ids=[r["source_id"] for r in rows],
                              rates=Counter(r["metadata"]["upstream_pass_rate"] for r in rows))
        for key, block in blocks.items():
            overlap[name+" vs "+key] = subset.overlap(block)
    for a,b in combinations(SPLITS, 2):
        overlap[a+" vs "+b] = selected[a].overlap(selected[b])
    require(not any(sum(v.values()) for v in overlap.values()), "Overlap with protected data")
    return manifest, overlap


def checksums(out):
    return {p.name: sha(p.read_bytes()) for p in sorted(out.iterdir())
            if p.is_file() and p.name not in ("checksums.json", ".DS_Store")}


def build_a(out):
    out.mkdir(exist_ok=True, parents=True)
    train, blocks, evidence = upstream()
    picked, stats = sample(train, blocks)
    groups = allocate(picked, train)
    manifest, overlap = audit_a(groups, train, blocks)
    for name, rows in groups.items():
        write(out/(name+".jsonl"), rows)
    audit = dict(
        repo=REPO, revision=REV, config="default", split_sizes=NROWS,
        parquet_sha256=PARQUET, raw_jsonl_sha256=PINS, upstream_columns=COLUMNS,
        history=evidence, excluded={k:v.counts() for k,v in blocks.items()},
        selection=stats, seed=SEED, manifests=manifest, intersections=overlap,
        review={str(i):REVIEW[i][2] for i in picked},
        design=[
            "Both texts compared against both sides of all other families, including prior variants. "
            "A pair can share its own template. No cross-family collision allowed.",
            "NFKC, casefold and collapse whitespace. Mask decimal digit runs as in v3. Also compare "
            "ASCII alphanumerics only and letters only. This is not a semantic equivalence test.",
            "Even bare numeric offsets in other splits and datasets are conservatively blocked. "
            "Backup screening also excludes the full contiguous prefix through row 337.",
            "Only distinct finite scalar keys. Review both questions and recompute both answers. "
            "Reject malformed or ambiguous items and fill from the same rate in SHA order.",
            "52 empirical midpoint quantiles over all train pre_solve_rate values. SHA256 of "
            "seed|sample|row orders each rate. Rank each successive group of 13 by "
            "seed|partition|row. Assign 1 eye, 4 shared, then 4 per tutor in order Qwen, Eduardo "
            "with forks 2,4,4,6. Final order uses seed|order|row.",
            "Difficulty equals one minus the source pass rate. Quartiles are ordered sampling "
            "positions with possible ties. No local student or tutor outcomes used.",
            "Earlier v3 pools required unsigned integer strings and rate bands. v4 allows signed "
            "numeric answers without rate bands. Reuse unmodified source answer strings.",
        ])
    write(out/"exclusion_audit.json", audit)
    write(out/"checksums.json", checksums(out))


def helper(name):
    return runpy.run_path(str(DATA/f"build_{name}.py"))


PILOT_COUNTS = {"eedi": 16, "tutormoments": 8, "bridge": 8}


def check_visible(row, stress=False):
    keys = {"cutpoint_id", "source_dataset", "problem_id", "problem_text", "dialogue_prefix"}
    if not stress:
        keys.add("online_context")
        require(row["online_context"] == {k:row[k] for k in ("problem_text", "dialogue_prefix")},
                "Unexpected context fields")
    turns = row["dialogue_prefix"]
    require(set(row) == keys and row["problem_text"].strip()
            and turns and turns[-1]["role"] == "student", "Invalid online row")
    last = None
    for turn in turns:
        require(set(turn) == {"role", "content"} and turn["role"] in ("tutor","student")
                and last != turn["role"] and turn["content"].strip(), "Malformed turn")
        last = turn["role"]
    require(not any(s in dump(row).casefold() for s in (
        "talkmoveprediction", "push_demand", "cutpoint_type", "reference_tutor_reply",
        "expert_tutor_reply", "transfer_answer", "astra_verdict", "gold_answer", "\ufffd")),
        "Unexpected private annotation or broken encoding")


def audit_b(out, rows, private):
    require(Counter(r["source_dataset"] for r in rows) == PILOT_COUNTS and
            len(private) == len(rows) and {r["cutpoint_id"] for r in rows} == private.keys(),
            "Pilot composition or key mismatch")
    require(Counter(v.get("cutpoint_type") for v in private.values()) ==
            {None:24, "scaffold":4, "push_demand":4}, "TutorMoments quota")
    require(len({normal(r["problem_text"]) for r in rows}) == 32, "Duplicate pilot problem")
    for r in rows:
        check_visible(r)
        meta = private[r["cutpoint_id"]]
        require(all(r[k] == meta[k] for k in ("source_dataset","problem_id")), "Private key mismatch")
        text = r["problem_text"]+"\n"+"\n".join(x["content"] for x in r["dialogue_prefix"])
        for k in ("reference_tutor_reply", "expert_tutor_reply"):
            if k in meta:
                reply = meta[k]
                if isinstance(reply, list):
                    reply = "\n".join(reply)
                require(reply.strip() and reply not in text, "Reference reply found in visible text")
    all_pools = {}
    for src, count in PILOT_COUNTS.items():
        stage, reserve = (read(out/f"{src}_{part}.jsonl")
                          for part in ("stage0_pool","stage4b_reserved"))
        sample_rows = [r for r in rows if r["source_dataset"] == src]
        require(len({r["problem_id"] for r in sample_rows}) == count, f"Repeated problem {src}")
        for r in sample_rows:
            meta = private[r["cutpoint_id"]]
            require(any(all(meta.get(k, r.get(k)) == v for k,v in ix.items()) for ix in stage),
                    f"Unregistered cutpoint {src}")
        all_pools[src] = (stage, reserve)
    result = {}
    for key in ("problem_id", "dialogue_id", "cutpoint_id"):
        pools = [{r[key] for subsets in all_pools.values() for r in subsets[j] if key in r}
                 for j in range(2)]
        result[key] = len(pools[0] & pools[1])
    stress_rows = read(out/"hard_stress_16.jsonl")
    for r in stress_rows:
        check_visible(r, stress=True)
    result["pilot_stress_ids"] = len({r["cutpoint_id"] for r in stress_rows} & private.keys())
    result["pilot_stress_texts"] = len({normal(r["problem_text"]) for r in rows}
                                       & {normal(r["problem_text"]) for r in stress_rows})
    require(not any(result.values()), "Track B held-out or stress overlap")
    return result


def build_b(out):
    out.mkdir(exist_ok=True, parents=True)
    eedi, tm, dev = (helper(n) for n in ("eedi","tm_bridge","stress"))
    a, ma, ea = eedi["build"](out)
    b, mb, tb = tm["build"](out)
    rows, private = a+b, {**ma, **mb}
    rows.sort(key=lambda r: rank("pilot", r["cutpoint_id"]))
    stress = dev["build"](out)
    overlap = audit_b(out, rows, private)
    write(out/"pilot_32.jsonl", rows)
    write(out/"pilot_32_private_meta.json", private)
    audit = dict(eedi=ea, **tb, hard_stress=stress, pilot_counts=PILOT_COUNTS,
                 pilot_ids=[r["cutpoint_id"] for r in rows],
                 pilot_order_seed=SEED,
                 registry_intersections=overlap,
                 policy=[
                     "Use only online_context for next-turn tutoring. Never feed the private metadata, "
                     "raw rows, future utterances, model predictions or benchmark replays.",
                     "Unmarked multiple-choice alternatives are part of three TutorMoments tasks. "
                     "Past turns may contain earlier exercises and student attempts. No answer key or "
                     "future feedback is appended. Some sessions include ASR errors and small talk.",
                     "Stage 4B is restricted to the listed registries. Other raw rows are not a holdout. "
                     "Review context, modality and cutpoint quality again before using reserved entries.",
                     "Stress is a separate judge test. Do not pool with any student metric.",
                 ])
    write(out/"track_b_audit.json", audit)
    write(out/"checksums.json", checksums(out))


def reproduce(base):
    build_a(base/"track_a")
    build_b(base/"track_b")


# SHA-256 of each checksums.json prevents silently replacing a locked draw.
LOCKS = {
    "track_a": "1520110e83eac63aaa5a74410639d4bccc82f8b085cbe40f97d21f1923eb59e6",
    "track_b": "6e4ff322a477f8ebb5414bee2eb068159bbc45fa051ba4d4297890fb2c4f93d5"
}


def verify_track(path):
    pin = LOCKS[path.name]
    require(sha((path/"checksums.json").read_bytes()) == pin, f"Changed lock: {path}")
    require(read(path/"checksums.json") == checksums(path), f"Invalid checksums: {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Restore missing pinned raw files.")
    parser.add_argument("--verify", action="store_true", help="Reconstruct offline and compare all bytes.")
    args = parser.parse_args()
    if args.download:
        download_a()
        for name in ("eedi", "tm_bridge"):
            helper(name)["download"]()
    with tempfile.TemporaryDirectory(dir=DATA, prefix=".rebuild-") as tmp:
        scratch = Path(tmp)
        reproduce(scratch)
        for name in LOCKS:
            verify_track(scratch/name)
        for name in LOCKS:
            dest = DATA/name
            if not args.verify:
                dest.mkdir(exist_ok=True)
                for file in sorted((scratch/name).iterdir(), key=lambda p: p.name == "checksums.json"):
                    target = dest/file.name
                    if target.exists():
                        require(target.read_bytes() == file.read_bytes(), f"Refusing to change {target}")
                    else:
                        file.replace(target)
            verify_track(dest)
            print(f"{name}: verified {len(checksums(dest))} pinned files against raw sources")


if __name__ == "__main__":
    main()
