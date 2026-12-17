"""Build model-only requests, a separate scoring key and a reproducible token ledger."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import unicodedata

import jinja2
import yaml
from tokenizers import Tokenizer
from scorer_checks import upstream

AUDIT = Path(__file__).resolve().parents[1]
DATA = AUDIT / "data"
REPO = AUDIT.parents[1] / "third_party/MathTutorBench"
SEED = 1729
STEP_RULE = (
    "Privately solve from the given conditions and verify the decisive relation by substitution, units, or "
    "an independent constraint. Compare the operation each visible line performs with what the problem "
    "and preceding valid work require. Accept valid alternative paths. Identify the first divergence "
    "supported by the written work. Return only the requested integer."
)
DIALOG_RULE = (
    "Privately solve and verify the premise of your hint against a second constraint. If a necessary fact "
    "is missing, ask for it. Match support to what the student has demonstrated: fade a known step, "
    "or model one small operation when the evidence calls for help. Leave one feasible next action. "
    "Only credit a method or calculation to the student when their own words show it. Introduce your "
    "own suggestion as the tutor. Output only the public teacher turn."
)
# These published examples are reserved from the dev slice by normalized problem or blank-stem topic.
ILLUSTRATIONS = {"stepverify": [74, 115, 591], "mathdial_bridge": [771, 1119], "mathdial_bridge_hard": [10]}


def read(path):
    return json.loads(path.read_bytes())


def digest(text):
    return sha256(text.encode()).hexdigest()


def normalized(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def group(row):
    return ("stem", normalized(row["problem"])) if row["problem"].strip() else ("blank_topic", normalized(row["topic"]))


def ordered(tag, indices):
    return sorted(indices, key=lambda i: digest(f"{SEED}|{tag}|{i}"))


def main():
    step = read(DATA / "stepverify/stepverify.json")
    source = {"stepverify": step}
    for name in ["mathdial_bridge", "mathdial_bridge_hard"]:
        source[name] = read(REPO / "datasets" / (name + ".json"))
    reserved = {group(source[name][i]) for name, indices in ILLUSTRATIONS.items() for i in indices}
    with (DATA / "decoded/gsm8k-socratic-test.jsonl").open() as f:
        reserved.add(("stem", normalized(json.loads(next(f))["question"])))

    checks = read(DATA / "scorer_checks.json")["location_native_prompt_consistency"]
    omit = set(checks["gold_beyond_visible_step_count_error_rows_zero_based"])
    for records in checks["conflicts_by_rendered_prompt_sha256"].values():
        omit.update(r["raw_index"] for r in records)
    preferences = read(DATA / "preferences.json")
    exposures = [preferences[f"canonical_{part}_bridge_exposure"]["normalized"] for part in ("train", "test")]
    exclusion_counts = {}

    selected, pools = [], {}
    def take(name, tag, count, candidates):
        ranked = ordered(tag, (i for i in candidates if group(source[name][i]) not in reserved))
        pools[tag] = {"eligible_rows_before_group_dedup_at_draw": len(ranked),
                      "eligible_groups_at_draw": len({group(source[name][i]) for i in ranked})}
        chosen = []
        for i in ranked:
            g = group(source[name][i])
            if g not in reserved:
                reserved.add(g)
                chosen.append(i)
                selected.append((name, i, tag))
            if len(chosen) == count:
                break
        assert len(chosen) == count, (tag, chosen)
        pools[tag]["source_indices_in_draw_order"] = chosen

    for start, count in [(1, 8), (2, 6), (3, 6)]:
        take("stepverify", f"first_error_{start}{'_plus' if start==3 else ''}", count,
             [i for i,r in enumerate(step) if i not in omit and min(int(r["incorrect_index"])+1, 3) == start])
    for name in ("mathdial_bridge", "mathdial_bridge_hard"):
        hard = name.endswith("_hard")
        train, test = (set(exposure[name]["prefix"]) for exposure in exposures)
        exposed = train | test
        exclusion_counts[name] = {"normalized_prefix_in_rm_train":len(train),"in_rm_test":len(test),
                                  "union":len(exposed)}
        eligible = [i for i in range(len(source[name])) if i not in exposed]
        for subgroup, count in ([("stem",12),("blank",4)] if not hard else [("stem5",6),("stem7plus",6),("blank",4)]):
            indices = []
            for i in eligible:
                r = source[name][i]
                if bool(r["problem"].strip()) != (subgroup != "blank"):
                    continue
                if subgroup == "stem5" and len(r["dialog_history"]) != 5:
                    continue
                if subgroup == "stem7plus" and len(r["dialog_history"]) < 7:
                    continue
                indices.append(i)
            take(name, f"{name}_{subgroup}", count, indices)

    variants = upstream("tasks/mistake_location.py", "MistakeLocationTask._format_dataset")
    training_by_count = defaultdict(Counter)
    for row in step:
        if group(row) not in reserved:
            for v in variants(None, [row]):
                training_by_count[len(v["student_solution"].split(r"\n"))][v["error_step"]] += 1
    count_mode = {n:min(c, key=lambda value:(-c[value], value)) for n,c in training_by_count.items()}
    count_comparison = []
    for name,i,tag in selected:
        if name == "stepverify":
            for v in variants(None, [step[i]]):
                n = len(v["student_solution"].split(r"\n"))
                count_comparison.append({"source_index":i,"shown_steps":n,"target":v["error_step"],
                                         "prediction":count_mode.get(n,0)})
    bridge_load = upstream("dataloaders/mathbridge.py", "MathBridge.load", json=json)
    bridges = {n:bridge_load(SimpleNamespace(file_path=REPO / "datasets" / (n+".json")))
               for n in source if n != "stepverify"}
    rm_format = upstream("reward_model/compute_scaffolding_score.py", "PreferenceDataLoader._format_conversation",
                         SYSTEM_PROMPT=read(DATA / "scorer_checks.json")["probes"]["bridge"]["rm_formatted_single_record"]["system_prompt"])
    tokenizer, template = {}, {}
    for model in ("pilot-model", "rm"):
        tokenizer[model] = Tokenizer.from_file(str(DATA / model / "tokenizer.json"))
        template[model] = jinja2.Template(read(DATA / model / "tokenizer_config.json")["chat_template"])
    configs = {f.stem:yaml.safe_load(f.read_text()) for f in (REPO / "configs").glob("*.yaml")}
    req, key = [], {}
    tokens, by_task = Counter(), Counter()
    max_context = 0
    for name, i, tag in selected:
        is_step = name == "stepverify"
        task = "mistake_location" if is_step else "scaffolding_generation" + ("_hard" if name.endswith("_hard") else "")
        cfg = configs[task]
        rows = variants(None, [step[i]]) if is_step else [bridges[name][i]]
        for r in rows:
            variant = ("error" if r["is_error"] else "correct") if is_step else "dialog"
            target = r["error_step"] if is_step else r["ground_truth_response"]["text"]
            direct = jinja2.Template(cfg["system_prompt"]).render(**r, shots=cfg["few_shot_samples"])
            for arm in ("direct","m2"):
                prompt = direct if arm=="direct" else (STEP_RULE if is_step else DIALOG_RULE) + "\n\n" + direct
                if not is_step:
                    prompt = template["pilot-model"].render(messages=[{"role":"system","content":prompt}], add_generation_prompt=True)
                opaque = digest(f"{SEED}|{name}|{i}|{variant}|{arm}")[:24]
                cap = 8 if is_step else 96
                count = len(tokenizer["pilot-model"].encode(prompt, add_special_tokens=False).ids)
                req.append({"id":opaque, "prompt":prompt, "max_tokens":cap, "stop":cfg["stop"]})
                key[opaque] = {"arm":arm,"task":task,"source_index":i,"variant":variant,"target":target}
                tokens[arm+"_input"] += count
                tokens[arm+"_output_cap"] += cap
                by_task[f"{arm}/{task}/input"] += count
                max_context = max(max_context, count+cap)
                if not is_step:
                    item = {"problem":r["question"],"reference_solution":r["reference_solution"],"dialog_history":r["conversation_json"]}
                    for kind, reply in [("teacher",target),("empty_candidate","")]:
                        conv = rm_format(None,item,reply)
                        wire = template["rm"].render(messages=conv,add_generation_prompt=False)
                        tokens["rm_"+kind+"_input"] += len(tokenizer["rm"].encode(wire,add_special_tokens=False).ids)
    req.sort(key=lambda x:x["id"])
    assert len(req) == len(key) == 144 and len(selected) == 52
    assert max_context <= read(DATA / "pilot-model/config.json")["max_position_embeddings"]
    text = "".join(json.dumps(row, ensure_ascii=False, separators=(",",":"))+"\n" for row in req)
    (DATA / "pilot_requests.jsonl").write_text(text)
    key_text = json.dumps(key, ensure_ascii=False, sort_keys=True, indent=2)+"\n"
    (DATA / "pilot_key.json").write_text(key_text)
    summary = {"seed":SEED,"model":"Qwen/Qwen2.5-Math-7B-Instruct", "source_groups":len(selected),"instances":72,
               "arms":2,"requests":len(req),"requests_sha256":digest(text),"key_sha256":digest(key_text),
               "strata_in_draw_order":pools,"stratum_order":list(pools),"stepverify_excluded_source_rows_union":len(omit),
               "bridge_exclusions":exclusion_counts,
               "selection":"Rank SHA256(UTF8('1729|'+stratum+'|'+decimal zero-based raw index)); reserve each selected group across all strata. Nonempty group=NFKC casefold whitespace-collapsed problem; for blanks the key is similarly normalized topic. Exclude groups of the seven report examples. Exclude canonical RM train or test prefix matches using only normalized ordered role/text turns, irrespective of problem or reply. Paired error and reference-correct variants share one group.",
               "max_prompt_plus_cap":max_context,"tokens":dict(tokens),"input_tokens_by_task_and_arm":dict(by_task),
               "candidate_total_input_tokens":tokens["direct_input"]+tokens["m2_input"],
               "candidate_total_output_cap":tokens["direct_output_cap"]+tokens["m2_output_cap"],
               "candidate_total_tokens_at_cap":sum(v for k,v in tokens.items() if not k.startswith("rm_")),
               "rm_forward_passes_without_caching":128,"rm_cost_estimate_method":"64 teacher and 64 candidate passes. Empty-candidate scaffold plus estimated 48 RM tokens for each generated public reply; retokenize actual replies before reporting measured counts.",
               "rm_estimated_tokens":tokens["rm_teacher_input"]+tokens["rm_empty_candidate_input"]+64*48,
               "model_revision":read(DATA/"pilot-model/hub.json")["sha"],
               "count_only_control":{"method":"Modal native first-error label per visible step count. Fit on raw StepVerify sources outside all reserved groups, both variants. Ties use lower label and unobserved counts use zero.",
                   "fit_variants":sum(c.total() for c in training_by_count.values()),
                   "correct":sum(r["prediction"]==r["target"] for r in count_comparison),"n":len(count_comparison),
                   "per_item":count_comparison}}
    (DATA / "pilot.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps({k:summary[k] for k in ["source_groups","instances","requests_sha256","tokens","max_prompt_plus_cap","rm_estimated_tokens"]}))


if __name__ == "__main__":
    main()
