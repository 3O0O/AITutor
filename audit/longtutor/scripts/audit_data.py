"""Offline schema, label, provenance and join audit of the checked-out LongTutor release."""
import ast
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional

OUT = Path(__file__).resolve().parents[1]
REPO = OUT.parents[1] / "third_party" / "LongTutor"
DATA = REPO / "data"
SCRIPTS = REPO / "scripts"


def upstream_components():
    """Read only the pinned functions/constants needed for reconstructing current-question keys."""
    history = (SCRIPTS / "compute_history_stats.py").read_text()
    generator = (SCRIPTS / "gpt_memory_diagnose.py").read_text()
    scope = dict(List=List, Optional=Optional, Any=Any, Dict=Dict, hashlib=hashlib)
    for source, names in [(history, {"_concept_segments", "_render_qinfo_str"}),
                          (generator, {"_sample_key", "strategy_MAP"})]:
        for node in ast.parse(source).body:
            if isinstance(node, ast.FunctionDef) and node.name in names:
                exec(ast.get_source_segment(source, node), scope)
            if isinstance(node, ast.Assign) and node.targets[0].id in names:
                scope[node.targets[0].id] = ast.literal_eval(node.value)
    mooc_segments = scope["_concept_segments"]
    start = history.index("# def _concept_segments")
    stop = history.index("\n\ndef _concept_segments", start)
    xes_source = "\n".join(line.removeprefix("# ") for line in history[start:stop].splitlines())
    exec(xes_source, scope)
    return scope, {"XES3G5M": scope["_concept_segments"], "MOOCRadar": mooc_segments}


def file_audit(path):
    # Count field presence relative to objects at the same path. Option names are choice keys.
    fields, objects, missing = defaultdict(Counter), Counter(), {}
    errors, blank, duplicate_json_keys, nonobjects = [], [], [], []
    rows, digest, exact = [], hashlib.sha256(), Counter()
    def walk(x, path):
        profile = fields[path]
        profile[type(x).__name__] += 1
        if x is None or isinstance(x, str) and not x.strip() or isinstance(x, (list, dict)) and not x:
            profile["empty_or_null"] += 1
        if isinstance(x, dict):
            objects[path] += 1
            for k, v in x.items():
                walk(v, path + (".*" if path.endswith(".options") else "." + k))
        if isinstance(x, list):
            for v in x:
                walk(v, path + "[]")
    with path.open("rb") as f:
        physical = 0
        for physical, raw in enumerate(f, 1):
            digest.update(raw)
            if not raw.strip():
                blank.append(physical)
                continue
            def pairs(items):
                obj = dict(items)
                if len(obj) != len(items):
                    duplicate_json_keys.append(physical)
                return obj
            try:
                obj = json.loads(raw, object_pairs_hook=pairs)
            except (UnicodeDecodeError, ValueError):
                errors.append(physical)
                continue
            if not isinstance(obj, dict):
                nonobjects.append(physical)
                continue
            rows.append((physical, obj))
            exact[hashlib.sha256(raw.strip()).hexdigest()] += 1
            walk(obj, "$")
    for p, counts in fields.items():
        if p == "$" or p.endswith(("[]", ".*")):
            continue
        parent = p.rsplit(".", 1)[0]
        observed = sum(counts.values()) - counts["empty_or_null"]
        if observed < objects[parent]:
            missing[p] = objects[parent] - observed
    return rows, dict(physical_lines=physical, rows=len(rows), sha256=digest.hexdigest(),
                      blank_lines=blank, malformed_lines=errors, duplicate_json_key_lines=duplicate_json_keys,
                      nonobject_lines=nonobjects, identical_excess_rows=sum(v-1 for v in exact.values()),
                      schema=fields, missing_among_sibling_objects=missing)


def identifier_counts(values):
    c = Counter(values)
    return dict(unique=len(c), duplicate_ids={k: v for k, v in c.items() if v > 1})


def main():
    implementation, segmenters = upstream_components()
    report, answer_labels = {}, {}
    raw_files = sorted(p for p in DATA.rglob("*") if p.is_file())
    if any(p.suffix != ".jsonl" for p in raw_files):
        raise ValueError("Unclassified release file")
    for ds in sorted(p for p in DATA.iterdir() if p.is_dir()):
        name = ds.name
        implementation["_concept_segments"] = segmenters[name]
        dataset = report[name] = {}
        cache, files = {}, {}
        for p in (p for p in raw_files if p.parent == ds):
            cache[p.name], files[p.name] = file_audit(p)
        dataset["files"] = files
        qs = cache["questions.jsonl"]
        bank = {o["id"]: (n, o["info"]) for n, o in qs}
        bankstats = files["questions.jsonl"]
        bankstats["ids"] = identifier_counts(o["id"] for _, o in qs)
        bankstats["types"] = Counter(o["info"]["type"] for _, o in qs)
        if name == "MOOCRadar":
            embedded = [json.loads(o["info"]["answer"]) for _, o in qs]
            bankstats["embedded_answer_counts"] = Counter(type(x).__name__ + (" empty" if not x else " nonempty") for x in embedded)
        ss = cache["sequences_long.jsonl"]
        seqstats = files["sequences_long.jsonl"]
        seqstats["uids"] = identifier_counts(o["uid"] for _, o in ss)
        seqstats["lengths"] = Counter(len(o["sequence"]) for _, o in ss)
        seqstats["responses"] = Counter(t["response"] for _, o in ss for t in o["sequence"])
        seqstats["final_responses"] = Counter(o["sequence"][-1]["response"] for _, o in ss)
        seqstats["out_of_time_order_sequences"] = sum(
            any(b["timestamp"] < a["timestamp"] for a, b in zip(o["sequence"], o["sequence"][1:])) for _, o in ss)
        seenq = Counter(t["question"] for _, o in ss for t in o["sequence"])
        seqstats["questions_used"] = len(seenq)
        seqstats["missing_bank_references"] = {q: freq for q, freq in seenq.items() if q not in bank}
        seqstats["empty_bank_content_occurrences"] = sum(freq for q, freq in seenq.items() if not bank[q][1]["content"].strip())
        sample_keys = {}
        for n, o in ss:
            item = o["sequence"][-1]
            text = implementation["_render_qinfo_str"](bank[item["question"]][1], item)
            key = implementation["_sample_key"]({"uid": o["uid"], "question_info": text})
            sample_keys[key] = (n, o)
        seqstats["unique_rebuilt_sequence_keys"] = len(sample_keys)
        annotations = set()
        for fn in sorted(f for f in cache if f not in ("questions.jsonl", "sequences_long.jsonl")):
            ann = cache[fn]
            out = files[fn]
            keys = [o["_key"] for _, o in ann]
            out["keys"] = identifier_counts(keys)
            out["uids"] = identifier_counts(k.split("||")[0] for k in keys)
            out["bad_format_keys"] = [n for n, o in ann if not re.fullmatch(r"[^|]+\|\|[0-9a-f]{64}", o["_key"])]
            out["unmatched_rebuilt_keys"] = sorted(set(keys) - sample_keys.keys())
            out["overlap_previous_annotation_keys"] = len(annotations.intersection(keys))
            annotations.update(keys)
            out["diagnosis"] = Counter(o["diagnosis"] for _, o in ann)
            out["strategy"] = Counter(o["strategy"] for _, o in ann)
            out["bad_label_pairs"] = [n for n, o in ann if implementation["strategy_MAP"].get(o["diagnosis"]) != o["strategy"]]
            out["number_of_memory_items_per_row"] = Counter(len(o["memory"]) for _, o in ann)
            out["memory_id_order"] = Counter("/".join(str(m.get("id", "-")) for m in o["memory"]) for _, o in ann)
            out["final_memory_id_missing_lines"] = [n for n, o in ann if any("id" not in m for m in o["memory"])]
            out["memory_labels"] = {}
            labels = answer_labels[name + "/" + fn] = {}
            for idx in range(3):
                answers = Counter(o["memory"][idx]["answer"] for _, o in ann)
                queries = Counter(o["memory"][idx]["query"] for _, o in ann)
                labels["Q" + str(idx+1)] = dict(answers.most_common())
                out["memory_labels"]["Q" + str(idx+1)] = dict(count=sum(answers.values()), unique_answers=len(answers),
                    unique_queries=len(queries), most_common=(answers.most_common(3) if idx<2 else answers.most_common()))
            out["q3_literal_unknown_exact_match_fraction"] = [labels["Q3"].get("Unknown", 0), len(ann)]
            out["optimizer_error_lines"] = [n for n, o in ann if "_optimizer_error" in o]
            out["draft_key_mismatch_lines"] = [n for n,o in ann if "_draft" in o and o["_draft"].get("_key") != o["_key"]]
            out["top_level_extra_fields"] = {n: sorted(set(o) - {"memory","diagnosis","reason","strategy","content","_key","_draft","_optimizer_error"})
                for n, o in ann if set(o) - {"memory","diagnosis","reason","strategy","content","_key","_draft","_optimizer_error"}}
            out["matched_sequence_lines_range"] = [min(sample_keys[k][0] for k in keys if k in sample_keys),
                                                   max(sample_keys[k][0] for k in keys if k in sample_keys)]
            out["nonempty_teaching_references"] = sum(bool(o["content"].strip()) for _,o in ann)
            out["unique_teaching_references"] = len({o["content"] for _,o in ann})
            if fn == "human_an_updated.jsonl":
                out["by_memory_id_schema"] = {}
                for id_schema in out["memory_id_order"]:
                    group = [o for _, o in ann if "/".join(str(m.get("id", "-")) for m in o["memory"]) == id_schema]
                    out["by_memory_id_schema"][id_schema] = dict(
                        episodes=len(group), diagnoses=Counter(o["diagnosis"] for o in group),
                        q3_answers=Counter(o["memory"][2]["answer"] for o in group))
                out["image_marker_current_rows"] = sum(
                    bool(re.search(r"question_\d+-image_\d+", bank[sample_keys[k][1]["sequence"][-1]["question"]][1]["content"])) for k in keys)
                examples = []
                for n, o in ann[:3]:
                    seq_line, seq_row = sample_keys[o["_key"]]
                    seq = seq_row["sequence"]
                    qid = seq[-1]["question"]
                    qline, q = bank[qid]
                    examples.append(dict(gold_line=n, key=o["_key"], uid=seq_row["uid"], sequence_line=seq_line,
                        history=len(seq)-1, current_qid=qid, question_bank_line=qline, question=q["content"],
                        q1=o["memory"][0], diagnosis=o["diagnosis"], reason=o["reason"], strategy=o["strategy"], content=o["content"]))
                out["examples"] = examples
        dataset["unannotated_sequence_keys"] = sorted(sample_keys.keys() - annotations)
    for fn, obj in (("data_stats.json", report), ("answer_distributions.json", answer_labels)):
        (OUT / fn).write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")
    print(f"Inspected {len(raw_files)} files, wrote data_stats.json and answer_distributions.json")


if __name__ == "__main__":
    main()
