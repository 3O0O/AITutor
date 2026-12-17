"""Generate Stage 3 predictions from a local Qwen checkpoint, or inspect prompts on CPU.

Dry runs never load a causal model or write outputs. Exact CPU-only counts require the
local tokenizer files and either transformers or tokenizers plus jinja2. Without a local
snapshot the dry run uses the repository's pinned o200k vocabulary. A completed run contains
predictions.jsonl and protocol.json for run_stage3_longtutor.py --grade-external-predictions.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
if __name__ == "__main__" and os. environ.get("PYTHONHASHSEED") != "42":
    os.execve(sys.executable, [sys.executable, "-B", __file__, *sys.argv[1:]],
              dict(os. environ, PYTHONHASHSEED="42"))

os. environ["HF_HUB_OFFLINE"] = "1"
os. environ["TRANSFORMERS_OFFLINE"] = "1"
os. environ["HF_HUB_DISABLE_TELEMETRY"] = "1"


def _install_offline_stubs():
    """Allow importing prompt builders on offline Python 3.10 GPU nodes lacking API-only packages."""
    import importlib.machinery, importlib.util, types

    if not hasattr(hashlib, "file_digest"):
        def _file_digest(fileobj, digest):
            h = hashlib.new(digest) if isinstance(digest, str) else digest()
            for chunk in iter(lambda: fileobj.read(65536), b""):
                h.update(chunk)
            return h
        hashlib.file_digest = _file_digest

    def _forbid(*_, **__):
        raise RuntimeError("Offline HF GPU runner does not permit remote API or ROUGE calls")

    def _stub(name):
        mod = types.ModuleType(name)
        mod.__spec__ = importlib.machinery.ModuleSpec(name, None)
        sys.modules[name] = mod
        return mod

    if importlib.util.find_spec("openai") is None and "openai" not in sys.modules:
        _stub("openai").OpenAI = _forbid
    if importlib.util.find_spec("rouge_score") is None and "rouge_score" not in sys.modules:
        pkg = _stub("rouge_score")
        sub = _stub("rouge_score.rouge_scorer")
        sub.RougeScorer = _forbid
        pkg.rouge_scorer = sub
    if importlib.util.find_spec("dotenv") is None and "dotenv" not in sys.modules:
        _stub("dotenv").load_dotenv = lambda *_, **__: False
    if importlib.util.find_spec("sklearn") is None and "sklearn" not in sys.modules:
        sk = _stub("sklearn")
        sk.__version__ = "offline-stub"
        ms = _stub("sklearn.model_selection")
        ms.StratifiedKFold = _forbid
        tr = _stub("sklearn.tree")
        tr.DecisionTreeClassifier = _forbid
        tr.export_text = _forbid
        sk.model_selection = ms
        sk.tree = tr


_install_offline_stubs()

import run_stage3_longtutor as stage
from stage3_projection import surrogate

# Upstream eval_ai_tutor.py joins strategies via an unordered set(), whose order
# differs between Python 3.12 (macOS) and Python 3.10 (Linux) even with PYTHONHASHSEED=42.
# Canonicalize only that single line so the Linux H100 B0 prompt is byte-identical to frozen Mac prompts.
_FROZEN_STRAT_LINE = (
    '  "strategy": "Stepwise Scaffolding / Conceptual Explanation / '
    'Analogical Transfer / Retrieval Practice (mapped to diagnosis, in English)",'
)
_ORIG_B0_MESSAGES = stage.b0_messages


def _canonical_b0_messages(sample, gold):
    msgs = _ORIG_B0_MESSAGES(sample, gold)
    if msgs and isinstance(msgs[0].get("content"), str):
        msgs = [{**msgs[0], "content": re.sub(
            r'^  "strategy": "[^"]+\(mapped to diagnosis, in English\)",$',
            _FROZEN_STRAT_LINE,
            msgs[0]["content"],
            count=1,
            flags=re.M,
        )}, *msgs[1:]]
    return msgs


stage.b0_messages = _canonical_b0_messages

MODEL = "Qwen/Qwen2.5-7B-Instruct"
WINDOW = 32768
HISTORY_LIMIT = 30000
DEFAULT_VALIDATION_RETRIES = 3
CORRECTION = "\n请重新输出一个完整有效的 JSON 对象，字符串内的 LaTeX 反斜杠要转义，不要加代码围栏。"
base = stage.base
require = stage.require


def local_snapshot(model_id):
    """Resolve a local Hub ref without invoking any download API."""
    xdg_cache = Path(os. environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    hub_cache = Path(os. environ.get("HF_HOME", xdg_cache / "huggingface"))
    cache = Path(os. environ.get("HF_HUB_CACHE") or os. environ.get("HUGGINGFACE_HUB_CACHE") or hub_cache / "hub")
    root = cache / ("models--" + model_id.replace("/", "--"))
    ref = root / "refs/main"
    if ref.is_file():
        snap = root / "snapshots" / ref.read_text().strip()
        if snap.is_dir():
            return snap
    return None


def chatml(messages):
    """No-tools Qwen2.5 ChatML serialization used by the approximate CPU counter."""
    require(messages and messages[0]["role"] == "system", "Expected an explicit tutor system message")
    return "".join("<|im_start|>" + msg["role"] + "\n" + msg["content"] + "<|im_end|>\n"
                   for msg in messages) + "<|im_start|>assistant\n"


class Tokenizer:
    def __init__(self, directory=None):
        self.directory = directory
        if directory is None:
            self.exact = False
            self.name = "o200k_base on Qwen ChatML (offline estimate)"
            encoder = stage.m1._local_encoder()
            self.encode = lambda messages: encoder.encode_ordinary(chatml(messages))
            return
        require(Path(directory).is_dir(), f"Local tokenizer directory missing: {directory}")
        try:
            from transformers import AutoTokenizer
        except ImportError:
            # A pure CPU install can count a supplied tokenizer.json and chat template.
            try:
                from tokenizers import Tokenizer as FastTokenizer
                from jinja2.sandbox import ImmutableSandboxedEnvironment
            except ImportError:
                raise ValueError("Install transformers, or tokenizers and jinja2, to use a local tokenizer") from None
            config = json.loads((directory / "tokenizer_config.json").read_bytes())
            template = config.get("chat_template") or (directory / "chat_template.jinja").read_text()
            render = ImmutableSandboxedEnvironment(trim_blocks=True, lstrip_blocks=True).from_string(template)
            tok = FastTokenizer.from_file(str(directory / "tokenizer.json"))

            def encode(messages):
                text = render.render(messages=messages, add_generation_prompt=True, tools=None,
                                     bos_token=config.get("bos_token"), eos_token=config.get("eos_token"))
                return tok.encode(text, add_special_tokens=False).ids
            self.encode = encode
        else:
            self.hf = AutoTokenizer.from_pretrained(str(directory), local_files_only=True, trust_remote_code=False)

            def encode(messages):
                result = self.hf.apply_chat_template(messages, add_generation_prompt=True, tokenize=True)
                return result if isinstance(result, list) else result["input_ids"]
            self.encode = encode
        self.exact = True
        self.name = f"Local chat template and tokenizer ({directory})"


def prepare_prompt(name, messages, tokenizer, item, window, retry=False, *, feedback=""):
    """Fit the repair turn and trim B0 only at whole history-turn boundaries."""
    _, sample, gold = item
    correction = CORRECTION if retry else ""

    def encoded(cut):
        rendered = (stage.b0_messages({**sample, "history_info": sample["history_info"][cut:]}, gold)
                    if cut else messages)
        if feedback or correction:
            suffix = ("\n\n" + feedback if feedback else "") + correction
            rendered = list(rendered)
            last_user = next((i for i in reversed(range(len(rendered))) if rendered[i]["role"] == "user"), None)
            require(last_user is not None, f"{name} repair needs a user message")
            rendered[last_user] = {**rendered[last_user], "content": rendered[last_user]["content"] + suffix}
        return tokenizer.encode(rendered)

    ids = encoded(0)
    original = len(ids)
    trimmed = 0
    if name == "B0" and original > min(HISTORY_LIMIT, window - 1):
        # Search on whole episode boundaries, preserving the system prompt, target and memory queries.
        limit = min(HISTORY_LIMIT, window - 1)
        low, high = 1, len(sample["history_info"])
        while low < high:
            middle = (low + high) // 2
            if len(encoded(middle)) <= limit:
                high = middle
            else:
                low = middle + 1
        trimmed = low
        ids = encoded(trimmed)
        require(len(ids) <= limit, "B0 current item and instructions exceed the prompt budget")
    require(0 < len(ids) < window, f"{name} input leaves no context for generation")
    return ids, {"original_prompt_tokens": original, "prompt_tokens": len(ids),
                 "trimmed_history_turns": trimmed}


# JSON accepts the first two characters of certain TeX commands as controls (e.g. \frac).
# Preserve those commands before decoding. Already escaped backslashes are consumed as pairs.
_TEX_CONTROL = re.compile(r"\\(?:frac|forall|flat|fbox|beta|bar|begin|big[a-zA-Z]*|binom|boxed|bf|"
                          r"boldsymbol|backslash|bot|bullet|brace|bmod|breve|neq?|not|notin|nabla|"
                          r"nu|newcommand|newline|nmid|nparallel|right|rightarrow|Rightarrow|rho|rangle|rceil|rfloor|"
                          r"rm|rule|times|text|textbf|textit|textrm|textsf|texttt|textnormal|theta|to|tanh?|tau|tilde|tfrac|"
                          r"top|triangle[a-zA-Z]*|tiny)(?![a-zA-Z])")


def parse_reply(raw):
    """Extract one object, preserving mathematical backslashes and rejecting ambiguous/duplicate fields."""
    left, right = raw.find("{"), raw.rfind("}")
    if left < 0 or right < left or raw[:left].strip().startswith("["):
        raise ValueError("No single JSON object")
    data = raw[left:right + 1]
    output = []
    pos, inside = 0, False
    while pos < len(data):
        char = data[pos]
        if inside and char == "\\" and pos + 1 < len(data):
            nxt = data[pos + 1]
            if (_TEX_CONTROL.match(data, pos) or nxt not in '"\\/bfnrtu' or
                    (nxt == "u" and not re.match(r"[a-fA-F0-9]{4}", data[pos + 2:pos + 6]))):
                output.append("\\\\")
                pos += 1
                continue
            output.append(data[pos:pos + 2])
            pos += 2
            continue
        if char == '"':
            inside = not inside
        output.append(json.dumps(char)[1:-1] if inside and ord(char) < 32 else char)
        pos += 1
    fixed = "".join(output)
    obj = base.strict_json(fixed)
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    return obj, {"json_extracted": raw.strip() != data, "json_repaired": fixed != data}


class GreedyModel:
    """Load weights on the first unfinished item. No device_map or accelerate dependency."""
    def __init__(self, directory, tokenizer, window):
        self.directory = directory
        self.tokenizer = tokenizer
        self.window = window
        self.model = None

    def __call__(self, ids, max_new, *, temperature=None, seed=None):
        import torch
        if self.model is None:
            from transformers import AutoModelForCausalLM
            require(torch.cuda.is_available(), "CUDA is required for generation")
            self.model = AutoModelForCausalLM.from_pretrained(
                str(self.directory), local_files_only=True, trust_remote_code=False,
                torch_dtype=torch.bfloat16).to("cuda").eval()
            require(self.model.config.max_position_embeddings == self.window, "Model context changed")
        inputs = torch.tensor([ids], dtype=torch.long, device="cuda")
        with torch.inference_mode():
            sampling = {}
            if temperature is not None:
                torch.manual_seed(seed)
                if torch.cuda.is_available():
                    torch.cuda.manual_seed_all(seed)
                sampling = {"temperature": temperature, "top_p": 0.9}
            output = self.model.generate(input_ids=inputs, attention_mask=torch.ones_like(inputs),
                                         max_new_tokens=max_new, do_sample=temperature is not None, num_beams=1, **sampling,
                                         pad_token_id=self.tokenizer.hf.pad_token_id)
        generated = output[0, len(ids):].tolist()
        return self.tokenizer.hf.decode(generated, skip_special_tokens=True), len(generated)


def prompt_anchor_qids(name, messages):
    content = messages[-1].get("content") if messages else None
    if not isinstance(content, str):
        return []
    try:
        context = json.loads(content)
    except ValueError:
        # M2-Diag puts the question before a blank line and the JSON context.
        if name != "M2-Diag" or "\n\n" not in content:
            return []
        try:
            context = json.loads(content.rsplit("\n\n", 1)[-1])
        except ValueError:
            return []
    anchors = context.get("positive_anchors") if isinstance(context, dict) else None
    if not isinstance(anchors, list):
        return []
    return [str(a["qid"]) for a in anchors if isinstance(a, dict) and a.get("qid") is not None]


def validation_feedback(name, error, obj, messages):
    if name == "M2-Teach" and "Teaching citations must exactly match" in error:
        content = obj.get("content")
        cited = sorted(stage.cited_qids_in_content(content)) if isinstance(content, str) else []
        found = "、".join(f"[{qid}]" for qid in cited) or "无"
        selected = obj.get("selected_anchor_qid")
        selected = selected.strip() if isinstance(selected, str) else None
        if selected:
            instruction = (f'你已选定 selected_anchor_qid="{selected}"，但 content 中找到的引用为：{found}。'
                           f'必须在 content 中写出 [{selected}]，例如“还记得你之前做对的[{selected}]吗”。'
                           '禁止引用当前题号或任何其他[数字]。')
        else:
            instruction = (f"selected_anchor_qid 为 null，content 中找到的引用为：{found}。"
                           "请删除全部题号引用，content 中不能出现任何[数字]。")
    elif "Invalid or unapproved selected_anchor_qid" in error:
        allowed = "、".join([f'"{q}"' for q in prompt_anchor_qids(name, messages)] + ["null"])
        got = json.dumps(obj.get("selected_anchor_qid"), ensure_ascii=False)
        instruction = (f"上次的 selected_anchor_qid={got} 无效。该字段只能取以下值之一：{allowed}。"
                       "禁止填写当前题号或未列出的题号。")
    elif "Incomplete or duplicate tutor answers" in error:
        instruction = "memory 中 Q1、Q2、Q3 每个查询 ID 必须各有一个作答对象，不能遗漏或重复。"
    else:
        instruction = f"校验失败：“{error}”。请按原要求修正 JSON 结构、字段和标签。"
    return instruction + "只输出一个完整有效的 JSON 对象，转义 LaTeX 反斜杠，不要加代码围栏。"


def local_call(item, tokenizer, window, max_new, generate, attempts,
               max_validation_retries=DEFAULT_VALIDATION_RETRIES):
    require(max_validation_retries >= 0, "max_validation_retries must be nonnegative")

    def call(name, messages, validate):
        require(name in ("B0", "R1", "M2-Diag", "M2-Teach"), f"Unexpected HF generation stage {name}")
        json_retried = False
        val_retries = 0
        retry_reason = None
        feedback = ""
        for idx in range(2 + max_validation_retries):
            ids, sizes = prepare_prompt(name, messages, tokenizer, item, window, retry=retry_reason == "json",
                                        feedback=feedback)
            cap = min(max_new, window - len(ids))
            log = {"stage": name, "retry": idx > 0, "attempt_index": idx, **sizes, "max_new_tokens": cap,
                   "json_parse_ok": None, "schema_ok": False}
            if retry_reason:
                log["retry_reason"] = retry_reason
            attempts.append(log)
            sampling = {}
            if retry_reason == "validation" and val_retries >= 2:
                temperature = round(0.35 + 0.15 * (val_retries - 2), 2)
                key = item[0]["_key"]
                seed = int(hashlib.sha256(f"{key}|{name}|{idx}".encode()).hexdigest()[:8], 16)
                try:
                    inspect.signature(generate).bind(ids, cap, temperature=temperature, seed=seed)
                except (TypeError, ValueError):
                    pass  # Legacy two-argument generation backends.
                else:
                    sampling = {"temperature": temperature, "seed": seed}
                    log.update(sampling_temperature=temperature, sampling_seed=seed)
            raw, count = generate(ids, cap, **sampling)
            log.update(raw_response=raw, generated_tokens=count, json_parse_ok=False)
            try:
                obj, repairs = parse_reply(raw)
            except ValueError as exc:
                log["error"] = str(exc)
                if json_retried:
                    raise base.HaltRun(f"Malformed JSON after corrective retry at {name}") from exc
                json_retried = True
                retry_reason = "json"
                continue
            log.update(json_parse_ok=True, **repairs)
            try:
                validate(obj)
            except (base.HaltRun, ValueError) as exc:
                log["error"] = str(exc)
                if val_retries >= max_validation_retries:
                    raise base.HaltRun(str(exc)) from exc
                val_retries += 1
                retry_reason = "validation"
                feedback = validation_feedback(name, log["error"], obj, messages)
                continue
            log["schema_ok"] = True
            return obj
    return call


def evidence_for(arm, sample, gate):
    return stage.prepare_evidence(sample, "learned_gate", gate, arm=arm) if arm != "B0" else {}


def dry_run(args, items, gate, tokenizer, window):
    sizes = defaultdict(list)
    routes = Counter()
    for item in items:
        evidence = evidence_for(args.arm, item[1], gate)
        if evidence:
            routes[evidence["route"]] += 1
        def call(name, messages, validate):
            _, stats = prepare_prompt(name, messages, tokenizer, item, window)
            sizes[name].append({"_key": item[0]["_key"], **stats})
            obj = surrogate(name, messages)
            validate(obj)
            return obj
        stage.produce_item(args, item, evidence, call, grade=False)
    stages = {}
    for name, rows in sizes.items():
        tokens = [r["prompt_tokens"] for r in rows]
        original = max(r["original_prompt_tokens"] for r in rows)
        stages[name] = {"calls": len(rows), "sum_prompt_tokens": sum(tokens),
                        "min_prompt_tokens": min(tokens), "max_prompt_tokens": max(tokens),
                        "max_original_prompt_tokens": original,
                        "original_fits_window": original < window if tokenizer.exact else None,
                        "trimmed_items": sum(r["trimmed_history_turns"] > 0 for r in rows),
                        "trimmed_turns": sum(r["trimmed_history_turns"] for r in rows)}
        if args.show_lengths:
            stages[name]["items"] = rows
    return {"arm": args.arm, "split": args.split, "skip_task1": args.skip_task1, "items": len(items),
            "model_id": args.model_id, "context_window": window, "tokenizer": tokenizer.name,
            "max_validation_retries": args.max_validation_retries,
            "exact_tokenizer": tokenizer.exact,
            "basis": "Full chat prompts. Neural diagnosis outputs in downstream teaching prompts are fixed surrogates.",
            "routes": dict(routes), "stages": stages,
            "generation_calls_projected": sum(len(rows) for rows in sizes.values()),
            "api_calls": 0, "gpu_runs": 0}


def offline_summary(records, items):
    classes = []
    counts = Counter()
    for row, (entry, sample, gold) in zip(records, items, strict=True):
        prediction = row["prediction"]
        require(row["_key"] == prediction["_key"] == entry["_key"], "Checkpoint join mismatch")
        classes.append({"diagnosis_gold": gold["diagnosis"], "diagnosis_pred": prediction["diagnosis"]})
        content = prediction["content"]
        counts.update(stage.m2._extra_flags(content, sample["question_info"]))
        counts["anchor_citation"] += stage.rivals.citation_metrics(content, sample, gold["content"])["valid_prior_qid_cited"]
    matrix = stage.summary._confusion(classes)
    per_class = matrix["per_class"]
    n = len(records)
    attempts = [a for row in records for a in row["attempts"]]
    return {"n": n, "task2_exact_accuracy": sum(per_class[c]["tp"] for c in matrix["rows"]) / n,
            "macro_f1": sum(per_class[c]["f1"] for c in matrix["rows"]) / len(matrix["rows"]),
            "td_f1": per_class["TD"]["f1"], "confusion_matrix": matrix,
            "anchor_citation_rate": counts["anchor_citation"] / n,
            "halumem_attribution_rate": counts["ungrounded_method_attribution_flag"] / n,
            "letter_algebra_rate": counts["expanded_letter_algebra_flag"] / n,
            "answer_leak_rate": counts["explicit_answer_leak_flag"] / n,
            "routes": dict(Counter(r["route"] for r in records if r["route"])),
            "generation_attempts": len(attempts),
            "malformed_json_attempts": sum(a["json_parse_ok"] is False for a in attempts),
            "interrupted_attempts": sum(a["json_parse_ok"] is None for a in attempts),
            "validation_retry_attempts": sum(a.get("retry_reason") == "validation" for a in attempts),
            "validation_failed_attempts": sum(a["json_parse_ok"] is True and a["schema_ok"] is False for a in attempts),
            "stage_calls_total": sum(a["schema_ok"] is True for a in attempts),
            "stage_calls_first_try_valid": sum(a.get("attempt_index") == 0 and a["schema_ok"] is True for a in attempts),
            "api_calls": 0}


def write_json(path, data):
    stage.rivals.atomic_text(path, json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def file_sha(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(8 << 20), b""):
            digest.update(block)
        return digest.hexdigest()


def protocol(args, items, gate, weights, tokenizer, window):
    weight_files = sorted(weights.glob("*.safetensors")) or sorted(weights.glob("pytorch_model*.bin"))
    require(weight_files, "Local model weights missing")
    def fingerprint(directory, patterns):
        files = {p for pattern in patterns for p in directory.glob(pattern) if p.is_file()}
        return {p.name: file_sha(p) for p in sorted(files)}

    return {"format": "longtutor-stage3-offline-hf-v1", "arm": args.arm, "split": args.split,
            "skip_task1": args.skip_task1, "tutor_model": args.model_id, "gate_mode": "learned_gate",
            "gate_sha256": base.digest(gate), "keys_sha256": base.digest([r["_key"] for r, _, _ in items]),
            "max_new_tokens": args.max_new_tokens, "context_window": window, "do_sample": False,
            "repair_sampling": "greedy_then_seeded_temp",
            "max_validation_retries": args.max_validation_retries,
            "weights_sha256": {p.name: file_sha(p) for p in weight_files},
            "config_sha256": fingerprint(weights, ("config.json", "generation_config.json", "*.index.json")),
            "tokenizer_sha256": fingerprint(tokenizer.directory, ("*.json", "*.jinja", "merges.txt", "*.model")),
            "code_sha256": {p.name: file_sha(p) for p in
                            (Path(__file__), *(Path(m.__file__) for m in
                              (stage, stage.sg, stage.m2, stage.m1, stage.rivals, base, base.tutor)))},
            "inputs_sha256": {name: file_sha(base.FROZEN / name) for name in
                              ("stage3_holdout.manifest.jsonl", "stage3_holdout.features.jsonl",
                               "stage3_holdout.tests.jsonl")}}


def run_generation(args, items, gate, tokenizer, window, generate, spec):
    out = args.output_dir.resolve()
    require(not any((p / "COMPLETE").is_file() for p in (out, *out.parents)),
            "Choose a new HF output directory outside completed runs")
    identity = base.digest(spec)
    with base.locked_directory(out, resume=True):
        metadata = out / "protocol.json"
        if metadata.exists():
            require(stage.read_artifact(metadata) == spec, "HF resume protocol mismatch")
        else:
            require(not any(out.iterdir()), "Existing output directory is not an HF run")
            write_json(metadata, spec)
        checkpoints = out / "checkpoints"
        require(not checkpoints.is_symlink(), "HF checkpoint directory cannot be a symlink")
        checkpoints.mkdir(exist_ok=True)
        records = []
        for item in items:
            key = item[0]["_key"]
            path = checkpoints / (base.digest(key) + ".json")
            failed = path.with_suffix(".failed.json")
            if path.exists():
                saved = stage.read_artifact(path)
                row = saved["record"]
                require(saved["protocol_sha256"] == identity and saved["record_sha256"] == base.digest(row)
                        and row["_key"] == row["prediction"]["_key"] == key, "Invalid HF checkpoint")
                base.validate_tutor(row["prediction"], item[2])
            else:
                attempts = []
                if failed.exists():
                    previous = stage.read_artifact(failed)
                    require(previous["_key"] == key and previous["protocol_sha256"] == identity,
                            "Failure log belongs to a different HF run")
                    attempts = previous["attempts"]
                try:
                    evidence = evidence_for(args.arm, item[1], gate)
                    row = stage.produce_item(args, item, evidence, local_call(
                        item, tokenizer, window, args.max_new_tokens, generate, attempts,
                        max_validation_retries=args.max_validation_retries), grade=False)
                except (base.HaltRun, Exception) as exc:
                    if attempts:
                        attempts[-1]["failure"] = f"{type(exc).__name__}: {exc}"
                    write_json(failed, {"_key": key, "protocol_sha256": identity, "attempts": attempts,
                                        "error": f"{type(exc).__name__}: {exc}"})
                    raise
                row["attempts"] = attempts
                write_json(path, {"protocol_sha256": identity, "record_sha256": base.digest(row), "record": row})
            failed.unlink(missing_ok=True)
            records.append(row)
        for filename, rows in (("records.jsonl", records), ("predictions.jsonl", [r["prediction"] for r in records])):
            stage.rivals.atomic_text(out / filename, "".join(json.dumps(r, ensure_ascii=False, allow_nan=False)
                                                              + "\n" for r in rows))
        result = {**offline_summary(records, items), "arm": args.arm, "tutor_model": args.model_id,
                  "split": args.split, "skip_task1": args.skip_task1}
        write_json(out / "summary_offline.json", result)
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=("B0", "M2-v1.0", "M2-soft"), required=True)
    parser.add_argument("--split", choices=("stage3_holdout",), default="stage3_holdout")
    parser.add_argument("--model-id", default=MODEL, help="Logical model ID; default loads its local Hub snapshot")
    parser.add_argument("--model-path", type=Path, help="Local HF weights and config directory")
    parser.add_argument("--tokenizer-path", type=Path, help="Separate local tokenizer directory")
    parser.add_argument("--output-dir", type=Path, help="New/resumable HF run directory (required for generation)")
    parser.add_argument("--dry-run", action="store_true", help="Inspect prompts on CPU without loading model weights")
    parser.add_argument("--show-lengths", action="store_true", help="Include per-item token counts in dry-run JSON")
    parser.add_argument("--skip-task1", action=argparse.BooleanOptionalAction, default=None,
                        help="Defaults to enabled for M2 and disabled for B0")
    parser.add_argument("--max-new-tokens", type=int, default=4096)
    parser.add_argument("--max-validation-retries", type=int, default=DEFAULT_VALIDATION_RETRIES,
                        help="Maximum verifier-guided retries per stage call (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.max_validation_retries < 0:
        parser.error("--max-validation-retries must be >= 0")
    if args.skip_task1 is None:
        args.skip_task1 = args.arm.startswith("M2")
    stage.skips_task1(args)
    require(args.max_new_tokens > 0, "--max-new-tokens must be positive")
    weights = args.model_path or local_snapshot(args.model_id)
    if args.model_path:
        require(weights.is_dir(), "Explicit --model-path is missing")
    if not args.dry_run:
        require(weights and args.output_dir, "Generation requires local weights and --output-dir")
    tokenizer = Tokenizer(args.tokenizer_path or weights)
    config = weights / "config.json" if weights else None
    window = int(json.loads(config.read_bytes())["max_position_embeddings"]) if config and config.exists() else WINDOW
    items = stage.load_items(args.split)
    gate = stage.sg.load_gate()
    if args.dry_run:
        result = dry_run(args, items, gate, tokenizer, window)
    else:
        spec = protocol(args, items, gate, weights, tokenizer, window)
        result = run_generation(args, items, gate, tokenizer, window, GreedyModel(weights, tokenizer, window), spec)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (base.HaltRun, ValueError, OSError) as exc:
        sys.exit(str(exc))
