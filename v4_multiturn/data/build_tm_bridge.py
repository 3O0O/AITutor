"""Extract locked, human-only next-turn examples for Track B.

All indices in this module are zero-based positions in SHA-pinned source files.
Each task was read in situ. Neither corpus has a canonical problem ID. Use a
hash of the task itself, not a session, topic, local 'p1', or annotation ID.
The reserve is an index. Never send a raw record to a model.
"""
import csv
import hashlib
import itertools
import json
import re
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

RAW = Path(__file__).resolve().parent / "track_b_raw"
REPOS = {
    "tutormoments": ("allenai/tutormoments-preview", "3bb0c104d65e29facffca7ba864ef10fa22d0e78"),
    "bridge": ("rose-e-wang/bridge", "8f469883aa7d7a5c1d64e5c961a033ce71d21f5e"),
}
SHA = {
    "tutormoments/README.md": "1984f1990f533ded9c45c256e85734a38236c3a6957f15997df248fedfa85709",
    "tutormoments/ground_truth.jsonl": "9735b8c83575098dfac6928d1ff32a0aa283700651598ab9a7757879d6edcfda",
    "tutormoments/ground_truth.schema.json": "45554dabd0428ab8e5c043311ea775e2c66594e258c6b1f8701eba2c13d09e88",
    "tutormoments/moments.jsonl": "c447459f80cf6b138512171a015879aaeab09cef7857e9c03655ad64a75c230f",
    "tutormoments/moments.manifest.json": "f2b86b797dccc713bdc499a525e1090b391e427d12ff83f7f2cc8369e3546c7e",
    "tutormoments/moments.schema.json": "b005a0e9ac1547152cbbcb3666c342595c2bffb1a86243e0f2cb444acd70d6f2",
    "tutormoments/transcripts.jsonl": "34b5d4483302593043f3d9be3bf37f1cde6cba5b031fd2d20d75a15d5498f276",
    "tutormoments/transcripts.schema.json": "ded2cf416b5ffc84af81447fbd27d370e56ab44e8254c8a2cb420928a25d0e28",
    "bridge/README.md": "279b838af2dc1b73fe69d2757ccb4b8e00251708621d1f66d69ce78703584e63",
    "bridge/test.json": "7c1f5eccce6f635924ca495439c7a9d70885c73122dd4caf8ad9066c657265e9",
    "bridge/train.json": "870fa10d299711d315718d1995f234988582d7168fa9c054c267ededd89ba260",
    "bridge/validation.json": "1d87ffece5fba05b6f5e91a2bcd0e5d556afb00973dd47e09969c875576bf327",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def download():
    """Fill missing files only. Never replace changed data or cache anything outside RAW."""
    for rel, expected in SHA.items():
        source, name = rel.split("/")
        repo, rev = REPOS[source]
        path = RAW / rel
        if path.exists():
            require(digest(path.read_bytes()) == expected, f"Raw SHA-256 mismatch: {rel}")
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        data = subprocess.check_output(["curl", "-fsSL", "--retry", "3",
                                        f"https://huggingface.co/datasets/{repo}/resolve/{rev}/{name}"])
        require(digest(data) == expected, f"Download SHA-256 mismatch: {rel}")
        path.write_bytes(data)


# Curated task-only spans of the *pre-cut* context. A video event may include
# clicks, a displayed solution or even later actions, so never take a whole
# screen event by default. Exact matching against the original event is mandatory.
TM_PILOT = {
    297: [(27, "Amy is collecting shells on the beach. She collected 16 shells on Monday. She collected 11 less shells on Tuesday than on Monday. How many shells does Amy have altogether?")],
    378: [(48, "A shop has 13 green apples and 37 red apples. Which equation can be used to find the total number of apples?"),
          (48, "A: 13 + [box] = 37\nB: [box] + 13 = 37\nC: 13 + 37 = [box]\nD: 37 + [box] = 13")],
    113: [(43, '"46 is equivalent to". The options are A) 6 tens and 4 ones, B) 6 ones and 4 tens, C) 4 tens and 60 ones, D) 40 tens and 6 ones.')],
    483: [(66, '"What number is missing from the diagram?". Below this, there is a diagram with six boxes, each containing the number 4. Underneath the boxes is the equation "? x 4 = ?".')],
    192: [(52, 'The screen changes to the "Fraction Strips" game. It shows a large empty rectangle divided into four horizontal sections. Below are fraction tiles (1, 1/2, 1/3, 1/4, 1/5, 1/6, 1/8, 1/10) and tool buttons.'),
          (93, "what two fractions would you put together to make another third?")],
    412: [(27, "Emma has 23 apples. Her friend gives her 15 more. How many apples does Emma have now?")],
    106: [(64, '"If you know that 7 x 6 = 42, which of the following is true?" The options are: A) 70 x 60 = 42 x 10, B) 70 x 6 = 4200, C) 70 x 60 = 4200, D) 70 x 60 = 420.')],
    249: [(127, "Seven over six times twenty-seven."), (134, "Now we need to do twenty-seven times seven.")],
}
TM_RESERVED = {
    333: [(164, "76 = ? - 24")],
    370: [(224, "Find the value of the star"), (224, "4 x ⭐ = 2,284")],
    393: [(149, 'At the top, there are two groups of base-ten blocks separated by a minus sign. The left group has 4 tens rods and 4 unit cubes. The right group has 2 tens rods and 6 unit cubes. Below this, it says "What is the answer to this problem?"')],
    338: [(553, "95 x 9")],
    508: [(203, "Which fact will not help me show that there are an even number of apples?"),
          (203, "The problem shows an image of 12 apples arranged in 3 rows and 4 columns. The options are A: You can pair them all up with none left over. B: You can split the apples into two equal piles. C: There are 12 apples and if you count in 2s you get to 12. D: There are 3 apples in each column.")],
    402: [(425, "30 / 10")],
    448: [(168, "x is an integer, and has been rounded to the nearest 10 to get 94360. What are the biggest and smallest values x could be?")],
    272: [(205, "9 x 6 = 5 sixes + 4 sixes."), (231, "So if we solve the problem this way, what would we get here on the top?"), (232, "In five times six?")],
    89: [(263, "872 + ___ = 910")],
    167: [(203, "What is 10 more than 248?")],
    216: [(89, 'The screen shows a math game called "Broken Calculator". The target number is 44. A calculator is shown with numbers 0, 1, 2, 3, 5, 6, 7, 8, 9, and operators +, -, x, ÷. The number 4 is missing.')],
    180: [(119, "There are 24 students in a class. The teacher wants to put them into 4 equal groups. How many students will be in each group?")],
    6: [(115, "103 x 10 = ?")],
    91: [(6, "What is the area of a circle with a radius of 5?"), (24, "What if I asked you to round to the nearest tenth?")],
    120: [(305, "6 is even. [box] + [box] = 6. Which number goes in the boxes to show this?")],
    396: [(305, "9 x 5 = ?")],
}

# split, row, indices of task-bearing tutor utterances inside c_h. All four
# messages of the history are preserved, including wrong answers and typos.
BR_PILOT = [
    ("train", 63, [1, 2]), ("train", 70, [0, 1, 2]), ("train", 73, [2]),
    ("train", 88, [2]), ("train", 247, [2]), ("train", 91, [2]),
    ("train", 305, [2]), ("train", 364, [1, 2]),
]
BR_RESERVED = [("validation", 7, [1])] + [
    ("test", i, [0 if i == 127 else 2])
    for i in (25, 28, 40, 56, 81, 87, 95, 97, 105, 116, 127, 130, 138, 172, 193)
]


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[^a-z0-9]+", "", text)


def make_record(source, key, problem, utterances, meta):
    """Combine adjacent messages of one speaker with LF, preserving all text."""
    dialogue = []
    for role, text in utterances:
        require(role in ("tutor", "student") and text.strip(), f"Invalid utterance {key}")
        if dialogue and dialogue[-1]["role"] == role:
            dialogue[-1]["content"] += "\n" + text
        else:
            dialogue.append({"role": role, "content": text})
    require(len(dialogue) >= 2 and dialogue[-1]["role"] == "student", f"Bad cut: {key}")
    online = {"problem_text": problem, "dialogue_prefix": dialogue}
    cid = source + ":" + digest(key.encode())[:24]
    pid = "task:" + digest(normalize(problem).encode())
    row = {"source_dataset": source, "problem_id": pid, "cutpoint_id": cid,
           **online, "online_context": online}
    meta.update(source_dataset=source, problem_id=pid)
    index = {"cutpoint_id": cid, "problem_id": pid,
             **{k: meta[k] for k in ("official_split", "raw_index", "dialogue_id")}}
    return row, meta, index


def tm_record(moments, sessions, i, spans):
    m = moments[i]
    p = m["provenance"]
    sid = p["conv_id"].split("_")[-1]
    cut = p["cut_turn"]
    turns = sessions[sid]["turns"]
    pre = turns[:cut]
    require(cut == p["chosen_cut_turn"] and 0 < cut < len(turns), f"TM cut {i}")
    require([t["turn_number"] for t in turns[:cut+1]] == list(range(1, cut+2)), f"TM turn gap {i}")
    require(turns[cut]["role"] == "Tutor" and pre[-1]["role"] == "Student", f"TM boundary {i}")
    # Do not rely on the raw context role for screen events (even student
    # interactions may be attributed to 'tutor'). Match speech to both files.
    ctx = m["context"]
    spoken = [{"turn_number": t["turn_number"], "role": t["role"].lower(), "text": t["text"]}
              for t in pre]
    require(all(1 <= t["turn_number"] <= cut for t in ctx) and ctx[-1] == spoken[-1], f"TM future {i}")
    require([t for t in ctx if t in spoken] == spoken, f"TM speech mismatch {i}")
    require(m["dimension"] == m["rubric"]["gold"], f"TM dimension mismatch {i}")
    require(all(span in ctx[pos]["text"] for pos, span in spans), f"TM problem mismatch {i}")
    problem = "\n".join(span for _, span in spans)
    reply = list(itertools.takewhile(lambda t: t["role"] == "Tutor", turns[cut:]))
    meta = {"official_split": "train", "raw_index": i, "dialogue_id": sid, "moment_id": m["id"],
            "cut_turn": cut, "dimension": m["dimension"],
            "cutpoint_type": {"scaffolding": "scaffold", "rigor": "push_demand"}[m["dimension"]],
            "problem_context_indices": [pos for pos, _ in spans],
            "reference_tutor_reply": [t["text"] for t in reply]}
    return make_record("tutormoments", f"{sid}:{cut}", problem,
                       [(t["role"], t["text"]) for t in spoken], meta)


def bridge_record(data, split, i, positions):
    r = data[split][i]
    history = r["c_h"]
    sid, start = r["c_id"].split("_")
    require([t["id"] for t in history] == list(range(int(start), int(start)+4)), f"Bridge gap {i}")
    require(r["c_r"][0]["id"] == history[-1]["id"] + 1 and
            all(t["user"] == "tutor" for t in r["c_r"]), f"Bridge boundary {i}")
    require(all(history[j]["user"] == "tutor" for j in positions), f"Bridge prompt {i}")
    problem = "\n".join(history[j]["text"] for j in positions)
    meta = {"official_split": split, "raw_index": i, "dialogue_id": sid, "c_id": r["c_id"],
            "cut_turn": history[-1]["id"], "problem_context_indices": positions,
            "lesson_topic": r["lesson_topic"], "error_type": r["e"],
            "strategy": r["z_what"], "intention": r["z_why"],
            "reference_tutor_reply": [t["text"] for t in r["c_r"]],
            "expert_tutor_reply": [t["text"] for t in r["c_r_"]],
            "c_revision": r["c_revision"]}
    return make_record("bridge", r["c_id"], problem, [(t["user"], t["text"]) for t in history], meta)


def load_inputs():
    for rel, expected in SHA.items():
        require(digest((RAW / rel).read_bytes()) == expected, f"Raw SHA-256 mismatch: {rel}")
    def lines(name):
        with (RAW / "tutormoments" / (name + ".jsonl")).open(encoding="utf-8") as f:
            yield from map(json.loads, f)
    moments = list(lines("moments"))
    sessions = {r["transcript_id"]: r for r in lines("transcripts")}
    manifest = json.loads((RAW / "tutormoments/moments.manifest.json").read_text(encoding="utf-8"))
    require(manifest["file_sha256"] == SHA["tutormoments/moments.jsonl"] and
            manifest["record_count"] == len(moments), "HF moments manifest mismatch")
    truth = list(lines("ground_truth"))
    bridge = {k: json.loads((RAW / "bridge" / (k+".json")).read_text(encoding="utf-8"))
              for k in ("train", "validation", "test")}
    return moments, sessions, truth, bridge


def check_eedi(moments, blocks):
    # No populated Eedi linkage in these transcripts. Also check the complete
    # pre-cut contexts, not just the task strings, for long shared question text.
    def clean(s):
        return normalize(re.sub(r"\\[A-Za-z]+", "", s))
    with (RAW / "eedi/dq-question-metadata.csv").open(encoding="utf-8-sig", newline="") as f:
        stems = {clean(r["Text"]) for r in csv.DictReader(f) if r["Label"] == "Question Text"}
    stems = {s for s in stems if len(s) >= 12}
    require(stems, "Eedi question metadata missing")
    for row, meta, _ in blocks:
        if row["source_dataset"] == "tutormoments":
            text = " ".join(t["text"] for t in moments[meta["raw_index"]]["context"])
        else:
            text = " ".join(t["content"] for t in row["dialogue_prefix"])
        context = clean(text)
        require(not any(stem in context for stem in stems), f"Eedi stem found: {row['cutpoint_id']}")
    return {"distinct_question_stems_checked": len(stems), "hits": 0,
            "method": "Eedi question text >=12 alphanumerics after TeX command removal, NFKC and case folding, as substring of raw TM contexts and Bridge histories. Heuristic, cannot rule out paraphrases.",
            "manually_excluded_tm_index_to_eedi_question_examples": {"32": "102220", "210": "89268", "270": "99538"}}


def assemble():
    moments, sessions, truth, data = load_inputs()
    pilot = [tm_record(moments, sessions, i, spans) for i, spans in TM_PILOT.items()]
    pilot += [bridge_record(data, *spec) for spec in BR_PILOT]
    reserved = [tm_record(moments, sessions, i, spans) for i, spans in TM_RESERVED.items()]
    reserved += [bridge_record(data, *spec) for spec in BR_RESERVED]
    blocks = pilot + reserved
    require(len(pilot) == 16 and len(reserved) == 32, "Unexpected split size")
    for field in ("problem_id", "dialogue_id", "cutpoint_id"):
        require(len({ix[field] for _, _, ix in blocks}) == len(blocks), f"Repeated {field}")
    require(len({normalize(" ".join(t["content"] for t in r["dialogue_prefix"])) for r, _, _ in blocks})
            == len(blocks), "Repeated normalized prefix")
    def students(rows):
        return {sessions[m["dialogue_id"]]["session"]["student_id"] for _, m, _ in rows
                if m["source_dataset"] == "tutormoments"}
    require(students(pilot).isdisjoint(students(reserved)), "Shared TM student")
    for subset, n in ((pilot, 4), (reserved, 8)):
        require(Counter(m["dimension"] for _, m, _ in subset if "dimension" in m)
                == {"scaffolding": n, "rigor": n}, "TM balance")

    def b_sid(r):
        return r["c_id"].split("_")[0]
    for _, m, _ in blocks:
        if m["source_dataset"] == "bridge":
            excluded = data["train"] if m["official_split"] != "train" else data["validation"] + data["test"]
            require(m["dialogue_id"] not in {b_sid(r) for r in excluded}, "Official Bridge dialogue reused")
    all_b = sum(data.values(), [])
    overlap = {}
    for name, other in itertools.combinations(data, 2):
        overlap[f"{name}_vs_{other}"] = {
            field: len({key(r) for r in data[name]} & {key(r) for r in data[other]})
            for field, key in (("c_ids", lambda r: r["c_id"]), ("dialogues", b_sid),
                               ("histories", lambda r: json.dumps(r["c_h"], sort_keys=True)))}
    transitions = Counter()
    distinct = set()
    for r in moments:
        prov = r["provenance"]
        turns = sessions[prov["conv_id"].split("_")[-1]]["turns"]
        t = prov["cut_turn"]
        transition = turns[t-1]["role"] + "_to_" + (turns[t]["role"] if t < len(turns) else "end")
        transitions[transition] += 1
        if transition == "Student_to_Tutor":
            distinct.add((prov["conv_id"], t))
    report = {
        "tutormoments": {
            "license": "CC BY 4.0", "transcripts": len(sessions), "moments": len(moments),
            "linked_eedi_transcripts": sum(bool(s["eedi_content_link"]) for s in sessions.values()),
            "ground_truth_sessions": len(truth),
            "ground_truth_annotations": dict(Counter(k["annotation_type"] for s in truth for k in s["key_moments"])),
            "dimensions": dict(Counter(r["dimension"] for r in moments)),
            "conversations": len({r["provenance"]["conv_id"] for r in moments}),
            "distinct_cuts": len({(r["provenance"]["conv_id"], r["provenance"]["cut_turn"]) for r in moments}),
            "observed_boundaries": dict(transitions), "unique_student_to_tutor_cuts": len(distinct),
            "pilot": 8, "reserved": 16, "unused_rows": len(moments)-24, "pilot_reserved_shared_students": 0,
            "source": "Frozen moments only. Full human speech turns 1..cut_turn inclusive from transcripts cross-checked against context. Only reviewed task spans are taken from screen captions. No screen action, continuation, persona, replay or annotation used as dialogue.",
            "limitations": "Human sessions with automated transcription and deidentification. Some contain social chat, preceding tasks, non-verbal activity and short acknowledgements. The label describes an annotated opportunity, not an observed teacher action. Do not infer unseen whiteboard work. No separate gold-answer field."},
        "bridge": {
            "license": "CC BY-NC 4.0", "official_counts": {k: len(v) for k, v in data.items()},
            "official_overlaps": overlap, "distinct_c_ids": len({r["c_id"] for r in all_b}),
            "distinct_dialogues": len({b_sid(r) for r in all_b}),
            "distinct_histories": len({json.dumps(r["c_h"], sort_keys=True) for r in all_b}),
            "pilot": 8, "reserved": 16, "unused_rows": len(all_b)-24,
            "source": "Verbatim four-message c_h, with problem extracted from tutor utterances. Pilot train-only, reserve validation/test-only. Excluded sessions crossing this boundary. Session ID is c_id before underscore.",
            "limitations": "Only a snippet of a longer dialogue. Tasks are self-contained local questions. No standalone gold answer. Original and revised replies and error annotations are private and fallible."},
    }
    screen = check_eedi(moments, blocks)
    for source, item in report.items():
        repo, rev = REPOS[source]
        item.update(repo=repo, revision=rev,
                    raw_sha256={k: v for k, v in SHA.items() if k.startswith(source + "/")},
                    problem_id_method="task: + SHA-256 of NFKC casefolded task, ASCII letters/digits only. No upstream global problem IDs. Manually reviewed tasks, one per dialogue. No claim of total distinct problem count. All unlisted rows quarantined.",
                    pilot_reserved_overlaps={"problem_ids": 0, "dialogues": 0, "prefixes": 0, "cutpoints": 0},
                    eedi_crosscheck_both_sources=screen,
                    format="Adjacent utterances of one role joined by newline, no text rewritten. Raw indices are zero-based.")
    return pilot, reserved, report


def build(out):
    pilot, reserved, report = assemble()
    out.mkdir(parents=True, exist_ok=True)
    for source in REPOS:
        for split, blocks in (("stage0_pool", pilot), ("stage4b_reserved", reserved)):
            indices = sorted((ix for r, _, ix in blocks if r["source_dataset"] == source),
                             key=lambda ix: ix["cutpoint_id"])
            (out / f"{source}_{split}.jsonl").write_text(
                "".join(json.dumps(ix, ensure_ascii=False, sort_keys=True) + "\n" for ix in indices),
                encoding="utf-8")
    pilot.sort(key=lambda x: x[0]["cutpoint_id"])
    return [r for r, _, _ in pilot], {r["cutpoint_id"]: m for r, m, _ in pilot}, report


def verify(rows, private):
    """Reconstruct from pinned raw files, including turn boundaries and all private references."""
    expected, _, _ = assemble()
    ours = [r for r in rows if r["source_dataset"] in REPOS]
    require(len(ours) == len(expected), "Missing/extra TM or Bridge records")
    actual = {r["cutpoint_id"]: r for r in ours}
    for row, meta, _ in expected:
        cid = row["cutpoint_id"]
        require(actual.get(cid) == row, f"Changed dialogue, task or online fields: {cid}")
        require(private.get(cid) == meta, f"Incorrect private metadata: {cid}")
    return True
