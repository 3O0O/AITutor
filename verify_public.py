"""Check the published summary contrasts without loading any individual data."""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIRM = ROOT / "audit/v3_vceg/route1_confirm"
SCOUT = ROOT / "audit/aitutor_fresh_scout"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    with (SCOUT / "VENUE_INDEX.tsv").open(encoding="utf-8") as stream:
        rows = list(csv.reader(stream, delimiter="\t"))
    require(len(rows) == 178 and all(len(row) == 3 for row in rows), "Bibliography")
    print("Fresh Scout: 177 references")
    data = load(CONFIRM / "results/decision.json")
    require(data == load(CONFIRM / "print_view/results/decision.json"), "Print data")
    require(data["families"] == 192, "Family count")
    groups = data["groups"]["all"]
    audit = load(CONFIRM / "checks_release.json")["descriptive"]
    require(groups["math"]["n"] == 576 and groups["math"]["eligible"] == 154, "Pair counts")
    intervals = {}
    for metric, baseline in (("math", "ACB"), ("closed", "ACB"), ("closed", "R")):
        g = groups[metric]
        contrast = g["contrasts"][baseline]
        delta = g["means"]["J4"] - g["means"][baseline]
        if metric == "math":
            counts_delta = (audit["J4"] - audit[baseline]) / g["n"]
            require(math.isclose(delta, counts_delta, abs_tol=1e-12), "Selection count")
        require(math.isclose(delta, contrast["estimate"], abs_tol=1e-12), "Contrast")
        bounds = contrast["bonf3"]
        lo = min(bounds["family"][0], bounds["component"][0])
        hi = max(bounds["family"][1], bounds["component"][1])
        require([lo, hi] == bounds["envelope"], "Simultaneous interval")
        intervals[metric, baseline] = lo, hi
        print(f"{metric} J4 - {baseline}: {100*delta:+.3f} pp [{100*lo:+.3f}, {100*hi:+.3f}]")
    narrow = intervals["math", "ACB"][0] > 0 and intervals["closed", "ACB"][1] < 0.03
    require(narrow and data["decision"]["verdict"] == "Narrow", "Decision")
    print("Route 1: Narrow")


if __name__ == "__main__":
    main()
