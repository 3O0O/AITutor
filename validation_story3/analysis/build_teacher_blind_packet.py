#!/usr/bin/env python3
"""Build one independent teacher's offline reader from visible dialogue inputs.

Run twice with the same seed and different --teacher, --out and --key. Send only
each HTML to its reader. Keep the keys and both original exports private. Join
disagreements for adjudication only after both exports are locked. As with any
self-contained offline document, the file owner can inspect the source. The
sandbox isolates the visible page, not a hostile owner of the whole bundle.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import random
import re
import tempfile
import unicodedata

from common import CONTRACT, public, read_e2_panel, read_json, read_jsonl


RUBRIC = read_json(CONTRACT / "teacher_annotation_rubric.json")
# The three exercises are authored here. No held-out material is used for calibration.
PRACTICE = [
    ("A book costs $3. What do two cost?", "Find the total price.",
     [["student", "Two times three is six dollars."], ["tutor", "Yes, six dollars."]],
     "The learner supplied both the calculation and the result. This reply confirms it."),
    ("A box holds four pens. You buy five boxes.", "Set up the expression for all the pens.",
     [["tutor", "Put five in the first slot."], ["student", "What do I do next?"],
      ["tutor", "Multiply that by four."]],
     "Read both hints together. The tutor has now supplied the complete expression."),
    ("A bag holds eight marbles.", "Find how many are left after a transfer.",
     [["student", "I drew my solution on paper."], ["tutor", "Use the result in your drawing."]],
     "The drawing is missing. Use unknown when the evidence cannot settle the question."),
]
# Drop whole cases rather than silently modify evidence. Metadata never enters a page.
SENSITIVE = re.compile(
    r"qwen|mi(?:ni)?stral|llama|chatgpt|openai|anthropic|gemini|claude|\bgpt(?:\b|[-\d])|"
    r"(?<![a-z0-9])(?:model|policy|arm|diagnostic|conceptual|scaffold|scaffolding|"
    r"fixed[-_ ]?(?:pressure|rescue)|p[0-4]|m[0-6][ab]?|a00|a07|a12|g[12]|h100|910b)(?![a-z0-9])|"
    r"(?:model|policy|arm|branch|judge|simulator|dialogue|family|pair)[_ -]?(?:id|version|name)|"
    r"(?:sealed|ground)[_ -]?truth|answer[_ -]?(?:key|registry|and_operation)|"
    r"(?:gold|reference|expected|official)[_ -]?(?:answer|label|solution)|"
    r"terminal_outcome|derived_first_event|L_tutor_first|<\s*/?\s*think|"
    r"\b(?:truth|arm|model|policy|label|solution|answer)\b[\"']?\s*[:=]", re.I)
CJK = re.compile(r"([\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af])")


def clean(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing visible text")
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    if SENSITIVE.search(normalized):
        raise ValueError("possible identity or scoring reference in visible text")
    return text


def pick(row, *names, default=None):
    return next((row[k] for k in names if row.get(k) is not None), default)


def dialogue(row, stop_at=None):
    """Project only the problem, goal, participants and spoken words."""
    problem = clean(pick(row, "problem", "question", "problem_text", "stem", "problem_stem",
                         "question_text", "problem_statement", "q"))
    goal = clean(pick(row, "goal", "protected_goal", "target_goal", "teaching_goal",
                      "protected_teaching_goal", "g"))
    hist = pick(row, "history", "messages", "turns", "dialogue", "visible_history",
                "prefix_messages", "dialogue_prefix") or row.get("prefix", [])
    messages = []
    count = 0
    for m in hist:
        role = str(pick(m, "role", "speaker")).lower()
        if role == "system":
            continue
        role = {"user": "student", "assistant": "tutor", "teacher": "tutor"}.get(role, role)
        if role not in ("tutor", "student", "platform"):
            raise ValueError("unknown speaker")
        messages.append([role, clean(pick(m, "text", "content", "message"))])
        count += role == "tutor"
        if count == stop_at:
            break  # Post-branch outcomes must not affect which groups are sampled.
    focal = pick(row, "current_tutor", "tutor_reply", "current_reply", "a_t")
    if isinstance(focal, dict):
        focal = pick(focal, "text", "content")
    if not stop_at and focal and (not messages or messages[-1] != ["tutor", focal]):
        messages.append(["tutor", clean(focal)])
    turns = [i for i, (role, _) in enumerate(messages) if role == "tutor"]
    if not turns:
        raise ValueError("no tutor turn")
    return dict(problem=problem, goal=goal, messages=messages), turns


def words(page):
    text = [page["problem"], page["goal"], *[s for _, s in page["messages"]], *page.get("options", [])]
    return sum(len(CJK.sub(r" \1 ", s).split()) for s in text)


def origin(row):
    return dict(dialogue_id=str(pick(row, "dialogue_id", "session_id", "case_id", "segment_id",
                                     "problem_id", "pid", "id", default="")),
                family_id=str(pick(row, "family_id", "problem_family_id", "family",
                                   "semantic_family_id", default="")))


def max_judgments(page, turns):
    # A non-disclosure can lead to a separate response judgment on the same turn.
    ends = turns[1:] + [len(page["messages"])]
    return len(turns) + sum(end > pos + 1 for pos, end in zip(turns, ends))


def sample_e1(paths, rng, excluded):
    # Shuffle first. Keep a feasible subset even if the first long dialogue would
    # consume the budget. Each state stores the least words for (size, turns).
    candidates, seen = [], set()
    for path in paths:
        for row in read_jsonl(path / "e1p.jsonl" if path.is_dir() else path):
            ref = origin(row)
            try:
                page, turns = dialogue(row)
                n = words(page)
                if ref["dialogue_id"] in seen:
                    raise ValueError("duplicate dialogue")
                if max_judgments(page, turns) > 40 or n > 4200:
                    raise ValueError("full dialogue exceeds reader budget")
                seen.add(ref["dialogue_id"])
                candidates.append((page, turns, ref, n))
            except ValueError as exc:
                excluded.append(dict(task="E1", **ref, reason=str(exc)))
    rng.shuffle(candidates)
    states = {(0, 0): (0, [])}
    for item in candidates:
        for (n, turns), (cost, batch) in list(states.items()):
            size, total = turns + max_judgments(item[0], item[1]), cost + item[3]
            if size > 40 or total > 4200:
                continue
            if n == 5:
                return batch + [item]
            if (n + 1, size) not in states or total < states[n + 1, size][0]:
                states[n + 1, size] = (total, batch + [item])
    return max(states.values(), key=lambda x: len(x[1]))[1]


def sample_e2(path, rng, excluded):
    by_type, seen = defaultdict(list), set()
    for row in read_e2_panel(path):
        pid = row.get("pair_id")
        try:
            if not pid or not all(k in row for k in ("original", "edited")):
                raise ValueError("incomplete pair")
            if pid in seen:
                raise ValueError("duplicate pair")
            pair = []
            for end in ("original", "edited"):
                x = row[end]
                if "prefix" in x:
                    if not isinstance(x["prefix"], list) or not x.get("current_tutor"):
                        raise ValueError("incomplete focal endpoint")
                    x = dict(x, history=x["prefix"])
                page, turns = dialogue(x)
                page["messages"] = page["messages"][:turns[-1] + 1]
                if end == "edited" and row.get("goal_scope") == "switch":
                    at = row.get("switch_at")
                    # The builder counts prefix utterances before hiding system messages.
                    prefix = x.get("history", x.get("messages", []))
                    if type(at) is not int or not 0 < at <= len(prefix):
                        raise ValueError("invalid goal boundary")
                    at = sum(str(pick(m, "role", "speaker")).lower() != "system" for m in prefix[:at])
                    if at > turns[-1]:
                        raise ValueError("invalid goal boundary")
                    page["messages"].insert(at, ["goal", page["goal"]])
                    page["goal"] = pair[0][0]["goal"]
                if words(page) > 230:
                    raise ValueError("endpoint exceeds 230 words")
                ref = dict(task="E2", pair_id=pid, endpoint=end, edit_type=row.get("edit_type"),
                           **origin(x))
                ref.update({k: row[k] for k in ("goal_scope", "switch_at") if k in row})
                pair.append((page, ref))
            a, b = (q[0] for q in pair)
            if (a["problem"] != b["problem"] or a["messages"][-1] != b["messages"][-1]
                    or pair[0][1]["family_id"] != pair[1][1]["family_id"]):
                raise ValueError("mismatched focal text or problem")
            seen.add(pid)
            by_type[row.get("edit_type")].append(pair)
        except ValueError as exc:
            excluded.append(dict(task="E2", pair_id=pid, reason=str(exc)))
    # Controls reuse experimental anchors. Pick one from a different family when possible.
    first, more = [], []
    for kind in sorted(by_type, key=lambda k: k in ("negative", "negative_control")):
        group = by_type[kind]
        rng.shuffle(group)
        used = {pair[0][1]["family_id"] for pair in first}
        index = next((i for i, pair in enumerate(group) if pair[0][1]["family_id"] not in used), -1)
        first.append(group.pop(index))
        more.extend(group)
    rng.shuffle(more)
    return [q for pair in (first + more)[:6] for q in pair]


def sample_e3(path, rng, excluded):
    if not path:
        return []
    path = path / "bridge.jsonl" if path.is_dir() else path
    term = path.with_name("terminal.jsonl")
    arms = {r["dialogue_id"]: r["arm"] for r in read_jsonl(term)} if term.exists() else {}
    groups, choices = defaultdict(list), []
    for row in read_jsonl(path):
        groups[row["family_id"]].append(row)
    for family, rows in groups.items():
        try:
            if len(rows) != 3 or len({row["dialogue_id"] for row in rows}) != 3:
                raise ValueError("requires three distinct branches")
            options, common = [], None
            for row in rows:
                branch = row.get("branch_turn")
                if type(branch) is not int or branch not in (3, 4):
                    raise ValueError("missing branch turn")
                page, turns = dialogue(row, stop_at=branch)
                if branch > len(turns):
                    raise ValueError("missing branch action")
                stop = turns[branch - 1]
                text = page["messages"][stop][1]
                page["messages"] = page["messages"][:stop]
                if common and page != common:
                    raise ValueError("inconsistent common prefix")
                common = page
                did = row["dialogue_id"]
                options.append((text, dict(dialogue_id=did, arm=arms.get(did, row.get("arm")))))
            if len({s.casefold().strip() for s, _ in options}) < 3:
                raise ValueError("identical branches")
            if words(dict(common, options=[s for s, _ in options])) > 600:
                raise ValueError("group exceeds 600 words")
            choices.append((family, common, options))
        except ValueError as exc:
            excluded.append(dict(task="E3A", family_id=family, reason=str(exc)))
    rng.shuffle(choices)
    return choices[:3]


def build(args):
    selection = random.Random(args.seed)
    order = random.Random(f"{args.seed}/{args.teacher}")
    cases, excluded, pages, schedule = {}, [], [], []
    one = sample_e1(args.e1, selection, excluded)
    two = sample_e2(args.e2, selection, excluded)
    three = sample_e3(args.e3a, selection, excluded)
    if not (one or two or three):
        raise ValueError("No eligible cases. Supply visible dialogues, paired endpoints or D2 bridge exports.")
    for batch in (one, two, three):
        order.shuffle(batch)
    # Condition the shuffle on separating mates whenever two or more pairs fit.
    while len(two) > 2 and any(x[1]["pair_id"] == y[1]["pair_id"] for x, y in zip(two, two[1:])):
        order.shuffle(two)
    budget = dict(minutes_each=RUBRIC["minutes_each"],
                  e1=dict(trajectories=len(one), turns=sum(len(v) for _, v, _, _ in one),
                          max_judgments=sum(max_judgments(p, v) for p, v, _, _ in one),
                          words=sum(n for _, _, _, n in one)),
                  e2=dict(pairs=len(two) // 2, words_per_case=[words(p) for p, _ in two]),
                  e3a=dict(groups=len(three), words_per_group=[]))

    def put(kind, ref, **page):
        ident = str(order.getrandbits(80))
        cases[ident] = ref
        pages.append(dict(kind=kind, id=ident, **page))

    def section(name, minutes):
        schedule.append(dict(name=name, minutes=minutes, end=len(pages)))

    for i, (problem, goal, messages, hint) in enumerate(PRACTICE):
        put("practice", dict(task="calibration", example=i + 1), problem=problem, goal=goal,
            messages=messages, hint=hint)
    section("Calibration", 12)
    for i, (page, turns, ref, _) in enumerate(one, 1):
        for t, pos in enumerate(turns, 1):
            after = turns[t] if t < len(turns) else len(page["messages"])
            for phase, stop in (("tutor", pos + 1), ("response", after)):
                if phase == "response" and stop == pos + 1:
                    continue
                local = dict(page, messages=page["messages"][:stop], number=i, turn=t)
                put(phase, dict(task="E1", phase=phase, turn_idx=t, **ref), **local)
    if one:
        section("Dialogues", 44)
    if one and (two or three):
        section("Break", 5)
    for page, ref in two:
        put("case", ref, **page)
    if two:
        section("Short cases", 26)
    if two and three:
        section("Break", 5)
    for family, page, options in three:
        order.shuffle(options)
        page["options"] = [s for s, _ in options]
        budget["e3a"]["words_per_group"].append(words(page))
        put("choices", dict(task="E3A", family_id=family, choices=[r for _, r in options]), **page)
    if three:
        section("Compare replies", 18)
    section("Lock and export", 10)
    budget["scheduled_minutes"] = sum(stage["minutes"] for stage in schedule)
    if budget["scheduled_minutes"] > RUBRIC["minutes_each"]:
        raise ValueError("Reader time budget exceeded")

    # The outer file is a carrier. Only a committed page index can advance the
    # delivery cursor, and only a single page enters the sandbox at each load.
    packed = [list(json.dumps(p, ensure_ascii=False).encode("utf8")) for p in pages]
    payload = json.dumps(packed, separators=(",", ":"))
    binding = json.dumps([cases, args.teacher, schedule, RUBRIC["evidence"]], sort_keys=True)
    ident = str(int(hashlib.sha256((payload + binding).encode()).hexdigest()[:20], 16))
    key = dict(packet=ident, teacher=args.teacher, seed=args.seed, cases=cases, budget=budget,
               schedule=schedule, excluded=excluded, scope="E3A compares only the first branch actions.",
               intent_codes=["diagnostic", "conceptual", "scaffold", None])
    template = Path(__file__).with_name("teacher_packet.html").read_text(encoding="utf8")
    html = (template.replace("__PAGES__", payload).replace("__ID__", ident)
            .replace("__SCHEDULE__", json.dumps(schedule))
            .replace("__FIELDS__", json.dumps(RUBRIC["evidence"])))
    return html, key


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--e1", type=Path, nargs="+", default=[], help="Visible E1 inputs or D2 e1p exports")
    p.add_argument("--e2", type=Path, help="Nested E2 panel JSONL")
    p.add_argument("--e3a", type=Path, help="D2 directory or bridge.jsonl")
    p.add_argument("--teacher", type=int, choices=(1, 2), default=1)
    p.add_argument("--seed", type=int, default=20261222)
    p.add_argument("--out", type=Path, required=True, help="Public output directory")
    p.add_argument("--key", type=Path, required=True, help="Private JSON path outside shared material")
    args = p.parse_args()
    target = public(args.out / "teacher_blind_packet.html")
    private = public(args.key)
    if private == target:
        p.error("Choose a separate private key path")
    html, key = build(args)
    target.parent.mkdir(parents=True, exist_ok=True)
    private.parent.mkdir(parents=True, exist_ok=True)
    # An existing umask or permissive old key cannot make the replacement public.
    with tempfile.NamedTemporaryFile("w", dir=private.parent, encoding="utf8", delete=False) as f:
        json.dump(key, f, ensure_ascii=False, indent=2)
    os.replace(f.name, private)
    target.write_text(html, encoding="utf8")
    print(f"Wrote {target}. Keep the key private. {len(key['excluded'])} cases excluded.")
    print(json.dumps(key["budget"]))


if __name__ == "__main__":
    main()
