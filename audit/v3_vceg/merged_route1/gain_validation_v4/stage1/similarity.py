"""Reproduction of the project split_utils.py normalize, form and near rules.
Original SHA-256 8b2bd0bd8e0cac0f5ed49f45b103c76c978b31f9f23c34373951bbb2ebdc0104.
"""
from collections import Counter
from dataclasses import dataclass
import re, unicodedata

def require(ok, message):
    if not ok: raise ValueError(message)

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
