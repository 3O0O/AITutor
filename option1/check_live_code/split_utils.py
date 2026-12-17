"""Deterministic CPU roster. Inputs are only IDs and two text columns.

Self-pairs are intentional in the benchmark. Compare across DIFFERENT source
IDs, including invalid/held-out IDs and all four source/variant pairings.
Drop both ends of every match, so no bridge or singleton representative of
a repeated family survives. A near-duplicate screen is not a semantic oracle.
"""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import re
import unicodedata

from protocol import digest, require

RULE = {
    "normalization": "NFKC, casefold, LaTeX display/spacing insensitive, remove Asymptote blocks",
    "template": "mask numeric literals and number words, alphabetic single-letter variables",
    "cross_side": "all problem/problem, problem/variant, variant/problem, variant/variant",
    "reject": "both ends of every cross-index link including excluded indices",
    "thresholds": "template exact, 70% token bigram Dice, 72% char 5-gram Dice, "
                  "82% token multiset Dice or 90% bigram containment (>=10 unique bigrams)",
    "sampling": "ascending SHA256 of canonical JSON [42, purpose, source_index]",
}
NUMBER = frozenset(("zero one two three four five six seven eight nine ten eleven twelve "
                    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty "
                    "thirty forty fifty sixty seventy eighty ninety hundred thousand million").split())


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"\\(?:,|;|!|:| |(?:left|right|quad|qquad|displaystyle|text|mathrm)\b)", " ", text)
    text = re.sub(r"\\[dt]frac\b", r"\\frac", text)
    # Shared diagram boilerplate can dominate the wording of geometry tasks.
    words = re.sub(r"\[asy\].*?\[/asy\]", " ", text, flags=re.S)
    if words.strip():
        text = words
    return text.replace("−", "-").replace("×", "*").replace(r"\times", "*").replace(r"\cdot", "*")


@dataclass(frozen=True)
class Form:
    shape: tuple
    chars: frozenset
    pairs: frozenset
    counts: Counter


def form(text):
    require(isinstance(text, str) and text.strip(), "missing source")
    words = re.findall(r"\d+(?:\.\d+)?|[a-z]+|[^\s$\\{},.;:!?~]", normalize(text))
    shape = tuple("#" if w[0].isdecimal() or w in NUMBER else
                  "@" if len(w) == 1 and w.isalpha() else w for w in words)
    require(bool(shape), "empty normalized stem")
    joined = " ".join(shape)
    return Form(shape, frozenset(joined[i:i+5] for i in range(len(joined)-4)),
                frozenset(zip(shape, shape[1:])), Counter(shape))


def near(a, b):
    if a.shape == b.shape:
        return "template"
    pairs = len(a.pairs & b.pairs)
    if pairs and 200*pairs >= 70*(len(a.pairs) + len(b.pairs)):
        return "bigram"
    smaller = min(len(a.pairs), len(b.pairs))
    if smaller >= 10 and 100*pairs >= 90*smaller:
        return "contained"
    if min(len(a.chars), len(b.chars))*200 >= 72*(len(a.chars)+len(b.chars)) > 0:
        if 200*len(a.chars & b.chars) >= 72*(len(a.chars)+len(b.chars)):
            return "character"
    if 200*min(len(a.shape), len(b.shape)) >= 82*(len(a.shape)+len(b.shape)):
        if 200*sum((a.counts & b.counts).values()) >= 82*(len(a.shape)+len(b.shape)):
            return "multiset"
    return None


def links(tasks):
    """Use the same rule on every pair. Never rely on a prior pass over exposed IDs."""
    forms = {}
    for i, row in sorted(tasks.items()):
        require(type(i) is int and set(row) == {"problem", "transfer_problem"}, "unexpected split input")
        forms[i] = [form(row["problem"])]
        if (row["transfer_problem"] or "").strip():
            forms[i].append(form(row["transfer_problem"]))
    edges = []
    for i, j in combinations(forms, 2):
        for side_i, a in enumerate(forms[i]):
            for side_j, b in enumerate(forms[j]):
                reason = near(a, b)
                if reason:
                    edges.append([i, j, side_i, side_j, reason])
    return edges


def order(indices, purpose):
    return sorted(indices, key=lambda i: (digest([42, purpose, i]), i))


def roster(tasks, blocked):
    require(set(blocked) <= tasks.keys(), "missing exclusion")
    require(all((r["transfer_problem"] or "").strip() or i in blocked
                for i, r in tasks.items()), "unexpected incomplete variant")
    edges = links(tasks)
    repeats = {i for edge in edges for i in edge[:2]}
    eligible = sorted(tasks.keys() - set(blocked) - repeats)
    require(len(eligible) >= 120, "insufficient fresh families")
    panel = order(eligible, "panel")[:120]
    blind = order(panel, "blind")[:48]
    audit = dict(rule=RULE, side_legend=["problem", "transfer_problem"], edges=edges,
                 duplicate_indices=sorted(repeats), additional_removals=sorted(repeats - set(blocked)),
                 eligible=eligible, before_dedup=len(tasks)-len(set(blocked)))
    return panel, blind, audit
