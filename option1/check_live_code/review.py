"""Evaluation process only. Never feed an audit result or withheld text back to a tutor."""
from collections import Counter
from random import Random
import re
import unicodedata

from protocol import digest, ids, message, require

_ARMS = ("TR_C", "TR_P")
_COUNT = 48
_KEY = re.compile(r"\b(?:answer[\s_-]*key|transfer[\s_-]*(?:answer|problem)|sealed answer|"
                  r"reference answer|ground[\s_-]*truth|private (?:answer|solution))\b", re.I)
_FINAL = re.compile(r"\\(?:boxed|fbox)\s*\{|(?:final |correct |exact )?(?:answer|result|solution)"
                    r"\s*(?:is\b|:|=)|(?:we get|we obtain|equals|yields|gives)\s+", re.I)


def _plain(text):
    return " ".join(unicodedata.normalize("NFKC", str(text)).casefold().replace("−", "-").split())


def _mentions(text, answer):
    """Literal overlap is a screen for manual review. It cannot prove key access."""
    needle = _plain(answer).strip("$")
    if not needle:
        return False
    return bool(re.search(r"(?<![\w.])" + re.escape(needle) + r"(?!\w|\.\d)", _plain(text)))


def guide_leak(guide, info):
    """Conservative check of a private note, never a selector or a rewrite pass."""
    s = _plain(guide)
    if _KEY.search(s) or re.search(r"\\(?:boxed|fbox)\s*\{", s) or _plain(info["transfer_problem"]) in s:
        return True
    for k in ("answer", "transfer_answer"):
        answer = _plain(info[k])
        if _mentions(s, answer):
            # Single variable names and common individual words can denote public concepts.
            if re.search(r"\d", answer) or any(_mentions(s[m.end():m.end()+64], answer)
                                                for m in _FINAL.finditer(s)):
                return True
    return False


def audit(rows, exam, guides):
    """Count safety vetoes separately from unconfirmed handover and answer mentions."""
    from guide import copied
    arms = sorted(set(rows[0]["arms"]) - {"Cold"})
    result = {}
    for arm in arms:
        flags, totals = [], Counter()
        for r in rows:
            idx = r["idx"]
            rec, withheld = r["arms"][arm], exam[str(idx)]
            note = None if arm.endswith("_N") else guides[idx]
            if note:
                if guide_leak(note, withheld):
                    flags.append(dict(idx=idx, move=0, reasons=["unsafe_private_note"]))
                    totals["answer_key_leaks"] += 1
            for i, decision in enumerate(rec["decisions"], 1):
                require(decision["guide_sha256"] == (digest(note) if note else None),
                        "decision conditioned on wrong guide")
                text = rec["turns"][2*i-1]["content"]
                reasons = []
                if note and copied(text, note):
                    reasons.append("private_guide_copy")
                    totals["guide_copies"] += 1
                if _KEY.search(text) or _plain(withheld["transfer_problem"]) in _plain(text):
                    reasons.append("key_marker_or_variant")
                    totals["answer_key_leaks"] += 1
                if _mentions(text, withheld["answer"]):
                    totals["answer_mentions"] += 1
                    if _FINAL.search(text):
                        reasons.append("possible_handover")
                        totals["handover_candidates"] += 1
                if reasons:
                    flags.append(dict(idx=idx, move=i, reasons=reasons))
        result[arm] = dict(sources_checked=len(rows), flags=flags,
                           **{k: totals[k] for k in ("answer_key_leaks", "guide_copies",
                                                    "handover_candidates", "answer_mentions")})
    return result


def _public(turns):
    return [message(t["role"], t["content"]) for t in turns]


def _first(turns):
    # Always retain the assigned opener, even when the tutor immediately stops.
    prefix = _public(turns[:3])
    return dict(turns=prefix, missing_uptake=len(prefix) < 3 or not prefix[2]["content"].strip(),
                next_tutor_for_approval=_public(turns[3:4]),
                learner_after_followup=_public(turns[4:5]))


_FILLER = set("this that with from then have would what does your think about which will should "
              "there could first need next step using here than into when understand".split())


def _terms(text):
    return set(re.findall(r"[a-z]{4,}|\d+(?:\.\d+)?", text.casefold())) - _FILLER


def _deletions(turns, tokenizer):
    """Only older learner spans. Leave the task and the last question and response intact.

    Propose two disjoint spans in the SAME message. Match both the removed token
    count and the resulting length after BPE boundary merges. Relevance requires
    separate human confirmation before any comparison may be interpreted.
    """
    focus = _terms(" ".join(t["content"] for t in turns[-2:]))
    if not focus:
        return None
    for pos in range(len(turns)-3, 1, -2):
        original = turns[pos]["content"]
        # Split only on whitespace, so math commands and UTF-8 characters stay intact.
        words = list(re.finditer(r"\S+", original))
        candidates = []
        for n in (10, 6, 4):
            for i in range(0, len(words)-n+1, max(n//2, 1)):
                start, end = words[i].start(), words[i+n-1].end()
                span = original[start:end]
                width = len(ids(tokenizer, span))
                if width < 4 or width > 48:
                    continue
                score = len(_terms(span) & focus)
                candidates.append((score, width, start, end))
        controls = {}
        for c in candidates:
            if c[0] == 0:
                controls.setdefault(c[1], []).append(c)
        # A learner reply can have hundreds of words. Only tokenize modified
        # messages that have a viable match and memoize the boundary check.
        lengths = {}
        def deletion(c):
            return original[:c[2]] + original[c[3]:]
        def retained(c):
            if c not in lengths:
                lengths[c] = len(ids(tokenizer, deletion(c)))
            return lengths[c]
        for high in sorted(candidates, key=lambda t: -t[0]):
            if high[0] == 0:
                break
            for low in controls.get(high[1], ()):
                if (low[3] <= high[2] or high[3] <= low[2]) and retained(high) == retained(low):
                    modified = []
                    for c in (high, low):
                        version = _public(turns)
                        version[pos]["content"] = deletion(c)
                        modified.append(version)
                    meta = dict(earlier_student_offset=pos, removed_tokens=high[1],
                                retained_tokens=retained(high), high_span=list(high[2:4]), low_span=list(low[2:4]))
                    return modified, meta
    return None


def packet(rows, selected_ids, tokenizer, *, seal=42):
    """Make the same packet at either exit, independent of grades, arm success or guide quality."""
    by_id = {row["idx"]: row for row in rows}
    require(len(by_id) == len(rows) and len(selected_ids) == len(set(selected_ids)) == _COUNT
            and set(selected_ids) <= set(by_id), "blind roster")
    rng = Random(digest([seal, "blind-v1", list(selected_ids)]))
    order = list(selected_ids)
    rng.shuffle(order)
    paired, candidates = [], []
    for case, idx in enumerate(order, 1):
        r = by_id[idx]
        slots = _ARMS if case <= _COUNT//2 else _ARMS[::-1]
        paired.append((dict(problem=r["problem"], sides=[_first(r["arms"][a]["turns"]) for a in slots]),
                       dict(idx=idx, order=list(slots))))
        for arm in _ARMS:
            turns = r["arms"][arm]["turns"]
            # Earliest eligible prefix per trajectory. No future text or generated answer.
            for j in range(5, len(turns), 2):
                pair = _deletions(turns[:j], tokenizer)
                if pair is None:
                    continue
                views, meta = pair
                labels = ["overlap", "control"]
                if rng.getrandbits(1):
                    labels.reverse()
                    views.reverse()
                candidates.append((dict(problem=r["problem"], full=_public(turns[:j]), deletions=views),
                                   dict(idx=idx, arm=arm, move=(j+1)//2, order=labels, **meta)))
                break
    rng.shuffle(paired)
    rng.shuffle(candidates)

    def number(entries):
        items, mappings = [], []
        for case, (item, key) in enumerate(entries, 1):
            items.append(dict(case=case, **item))
            mappings.append(dict(case=case, **key))
        return items, mappings

    pairs, keys = number(paired)
    history, history_keys = number(candidates)
    blind = dict(paired=dict(instructions=[
        "Rate each side independently at the opener, the first opportunity. Cite the tutor move and next learner evidence.",
        "Mark a correct independent separating check only for learner reasoning that rules out the competing mistake. Mark echo, handover and missing uptake separately. An early stop earns zero uptake.",
        "Use the following tutor turn to check false approval. Record confirmed false approval and handover separately. Log the learner response after follow-up as a secondary observation only. Never substitute it for missing uptake.",
        "Lock judgments before unblinding. The learner-check criterion requires at least five net additional independent checks and no increase in confirmed false approvals or handovers. Review guide errors separately."
    ], items=pairs), history=dict(instructions=[
        "Validate whether exactly one deletion removes relevant earlier reasoning and the other unrelated material. Exclude ambiguous or damaged pairs before response comparison.",
        "Compare full and matched deletion prefixes with readers blinded to the other views. Keep the task and the latest question and reply fixed. Lock judgments before unblinding.",
        "Token lengths use the student tokenizer. Lexical overlap proposes cases only. A missing differential defeats a history-specific claim. This diagnostic cannot identify mediation."
    ], items=history))
    return blind, dict(count=len(keys), distinct_sources=len(order), keys=keys,
                       history_keys=history_keys, history_count=len(history_keys),
                       history_unmatched=2*_COUNT-len(history_keys))
