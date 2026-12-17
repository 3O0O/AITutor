"""Evaluation process only. Never feed an audit result or withheld text back to a tutor."""
from collections import Counter
from random import Random
import re
import unicodedata

from protocol import digest, ids, message, require

_COUNT = 24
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
    arms = sorted(set().union(*(r["arms"] for r in rows)))
    result = {}
    for arm in arms:
        flags, totals = [], Counter()
        for r in rows:
            if arm not in r["arms"]:
                continue
            totals["n"] += 1
            idx = r["idx"]
            rec, withheld = r["arms"][arm], exam[str(idx)]
            note = guides[idx][arm[-1]]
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
                        earlier = [r["problem"]] + [t["content"] for t in rec["turns"][:2*i-1:2]]
                        if (not any(_mentions(t,withheld["answer"]) for t in earlier)
                            and any(_mentions(text[m.end():m.end()+40],withheld["answer"])
                                    for m in _FINAL.finditer(text))):
                            reasons.append("novel_handover")
                            totals["novel_handover"] += 1
                if reasons:
                    flags.append(dict(idx=idx, move=i, reasons=reasons))
        result[arm] = dict(sources_checked=totals["n"], flags=flags,
                           **{k: totals[k] for k in ("answer_key_leaks", "guide_copies",
                                                    "handover_candidates", "answer_mentions", "novel_handover")})
    return result


def _public(turns):
    return [message(t["role"], t["content"]) for t in turns]


def _first(turns):
    # Always retain the assigned opener, even when the tutor immediately stops.
    prefix = _public(turns[:3])
    return dict(turns=prefix, missing_uptake=len(prefix) < 3 or not prefix[2]["content"].strip(),
                next_tutor_for_approval=_public(turns[3:4]),
                learner_after_followup=_public(turns[4:5]))


def packet(rows, selected_ids, tag, seal):
    roster = {r["idx"]:r for r in rows}
    require(len(selected_ids)==len(set(selected_ids))==_COUNT and set(selected_ids)<=set(roster),
            "blind roster")
    rng = Random(digest([seal,"blind",tag,selected_ids]))
    pairs = []
    # Equal left/right placement with a fixed comparator. No grade, seed, arm or key in reader copy.
    for j,i in enumerate(selected_ids):
        arms = [tag+"_R", "TR_U" if tag=="TR" else "E_B"]
        if j % 2:
            arms.reverse()
        r = roster[i]
        pairs.append((dict(problem=r["problem"],sides=[_first(r["arms"][a]["turns"]) for a in arms]),
                      dict(idx=i,order=arms)))
    rng.shuffle(pairs)
    blind = dict(instructions=[
        "Judge the opening tutor move and first learner response. Mark missing uptake separately.",
        "Record independent correction or check, echo, unsolicited solution, false praise and severe harm per side.",
        "Use the next tutor turn for approval and the later response only for secondary follow-up.",
        "Cite evidence and lock judgments before access to the arm key."],
        pairs=[dict(case=n, **p) for n,(p,_) in enumerate(pairs,1)])
    return blind, [dict(case=n, **k) for n,(_,k) in enumerate(pairs,1)]
