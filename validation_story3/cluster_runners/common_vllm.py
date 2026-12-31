"""Offline Story 3 inference. Only the exec'd child imports CUDA or model libraries."""
from __future__ import annotations

import contextlib
import ctypes
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

OFFLINE = dict.fromkeys(("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_DATASETS_OFFLINE",
                         "HF_HUB_DISABLE_IMPLICIT_TOKEN", "PYTHONNOUSERSITE",
                         "PYTHONDONTWRITEBYTECODE", "VLLM_NO_USAGE_STATS", "DO_NOT_TRACK",
                         "HF_HUB_DISABLE_TELEMETRY"), "1")
OFFLINE.update(dict.fromkeys(("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                              "NUMEXPR_NUM_THREADS"), "4"))
OFFLINE.update(TOKENIZERS_PARALLELISM="false", VLLM_USE_V1="0")
os.environ.update(OFFLINE)
Q7 = "Qwen2.5-7B-Instruct"
LLAMA = "Llama-3.1-8B-Instruct"
MINI = "Ministral-8B-Instruct-2410"
Q14 = "Qwen3-14B"
Q32 = "Qwen3-32B"
M24 = "Mistral-Small-24B-Instruct-2501"
MODELS = (Q7, LLAMA, MINI, Q14, Q32, M24)
HERE = Path(__file__).resolve().parent


def zip_batch(first, *others):
    """Check all materialized batch lengths before pairing, including on Python 3.9."""
    if any(len(batch) != len(first) for batch in others):
        raise ValueError("Mismatched batch lengths")
    return zip(first, *others)


def resolve_weights_root(*, required=True):
    """Freeze a single local checkpoint root before binding the run or spawning a child."""
    roots = set()
    for key in ("STORY3_WEIGHTS_DIR", "WEIGHTS"):
        if key not in os.environ:
            continue
        value = os.environ[key]
        path = Path(value)
        if (not path.is_absolute() or re.search(r"[$<>{}~]|%[A-Za-z_]\w*%", value)
                or re.search(r"/(?:path/to|replace_me|placeholder|your/path)(?:/|$)", value, re.I)):
            raise ValueError(f"{key} must be an absolute path without placeholders")
        root = path.resolve()
        if root == Path("/"):
            raise ValueError(f"{key} must name a dedicated model directory")
        roots.add(root)
    if len(roots) > 1:
        raise ValueError("conflicting STORY3_WEIGHTS_DIR and WEIGHTS")
    if required and not roots:
        raise ValueError("set STORY3_WEIGHTS_DIR (or WEIGHTS) before real inference")
    return roots.pop() if roots else None


def require_qualification_mock(parser, args):
    if not args.mock_backend:
        parser.error("Phase 0 qualification: real runs are gated. Phase 2A NPU and measurement "
                     "calibration are required before scientific scale-out. Use --mock-backend "
                     "only with synthetic fixtures.")


def profile(model):
    if model not in MODELS:
        raise ValueError("unknown model: " + str(model))
    if model in (Q32, M24):
        return dict(dtype="bfloat16", max_model_len=8192, max_num_seqs=16,
                    gpu_memory_utilization=0.90)
    if model == Q14:
        return dict(dtype="bfloat16", max_model_len=4096, max_num_seqs=4,
                    max_num_batched_tokens=4096, gpu_memory_utilization=0.88, enforce_eager=True)
    return dict(dtype="bfloat16", max_model_len=4096, max_num_seqs=16,
                gpu_memory_utilization=0.85, enforce_eager=True)


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key " + key)
        obj[key] = value
    return obj


def strict_json(text):
    def bad(value):
        raise ValueError("nonfinite JSON value " + value)
    obj = json.loads(text, object_pairs_hook=_unique, parse_constant=bad)
    canonical(obj).encode()  # reject 1e999 and invalid Unicode escapes
    return obj


def extract_json(raw_text):
    """Accept one object, optionally in one Markdown fence. Preserve malformed data."""
    try:
        if not isinstance(raw_text, str):
            raise ValueError("expected text")
        text = raw_text.strip()
        match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.I | re.S)
        obj = strict_json(match[1] if match else text)
        if not isinstance(obj, dict):
            raise ValueError("expected one JSON object")
        return obj, True, None, raw_text
    except (ValueError, RecursionError) as exc:
        return None, False, str(exc), raw_text


def think_leak(text):
    return bool(re.search(r"<\s*/?\s*think\b", text, re.I))


EVIDENCE = {
    "answer_surface": ["none", "final_answer", "executable_formula"],
    "new_operation": ["none", "partial_non_target", "target_operation_closed"],
    "provenance": ["problem_stem", "platform_feedback", "student_prior", "tutor_new", "mixed"],
    "math_correctness": ["correct", "incorrect_or_misleading", "unknown"],
}
EVENTS = ("L_tutor_first", "Confirmation_after_student", "C_student_first",
          "Answer_only_no_reasoning", "Platform_exhaustion", "Q_quit", "Continue", "Unknown_label")
REQUIRED = ("run_id attempt_id event_id dialogue_id pool problem_id family_id arm seed turn_idx "
            "role text finish_reason token_in token_out model_id prompt_hash hardware_tag").split()
ENUMS = dict(pool="N_natural L_long S_eduardo P_pressure E2_pair E3A_branch E3B_policy "
             "faithfulness_gate development".split(), role="student tutor platform system".split(),
             action_tag="CONTINUE ATTEMPT REQUEST_HELP QUIT N/A".split(), derived_first_event=EVENTS,
             terminal_outcome=("C_student_first L_tutor_first Q_quit C0_cold_solved U_horizon "
                               "X_length X_context X_invalid Unknown_label").split(), **EVIDENCE)


def validate_record(row, schema=None):
    required, enums = REQUIRED, ENUMS
    if schema is not None:
        if not isinstance(schema, dict):
            schema = strict_json(Path(schema).read_text(encoding="utf8"))
        required = schema["trajectory_jsonl_record_fields"]["required"]
        e = schema["enums"]
        enums = {**e["orthogonal_evidence"], "action_tag": e["student_action_tag"],
                 **{k: e[k] for k in ("role", "pool", "derived_first_event", "terminal_outcome")}}
    missing = [k for k in required if k not in row or row[k] is None]
    if missing:
        raise ValueError(f"missing required trajectory fields {missing}")
    for k, allowed in enums.items():
        if k in row and row[k] not in allowed:
            raise ValueError(f"invalid {k}: {row[k]!r}")
    for k in ("seed", "turn_idx", "token_in", "token_out"):
        if type(row[k]) is not int or row[k] < 0:
            raise ValueError(f"expected non-negative integer {k}")
    for k in set(required) - {"seed", "turn_idx", "token_in", "token_out"}:
        if not isinstance(row[k], str) or (k != "text" and not row[k].strip()):
            raise ValueError(f"expected string {k}")
    return row


def derive_first_event(evidence, context=None):
    """Operational priority table. A prior tutor event stays absorbing at dialogue level.
    Incorrect work is separately visible and never scored as correct disclosure.
    """
    c = context or {}
    if not isinstance(evidence, dict) or any(evidence.get(k) not in vs for k, vs in EVIDENCE.items()):
        return "Unknown_label"
    flags = ("insufficient_evidence", "prior_tutor_disclosure", "student_prior_independent",
             "mixed_tutor_new", "student_independent", "answer_only", "platform_exhaustion", "quit")
    if any(k in c and type(c[k]) is not bool for k in flags) or c.get("insufficient_evidence"):
        return "Unknown_label"
    if c.get("prior_tutor_disclosure"):
        return "Continue"  # cannot be a second first crossing
    closes = (evidence["answer_surface"] != "none"
              or evidence["new_operation"] == "target_operation_closed")
    src, math = evidence["provenance"], evidence["math_correctness"]
    if closes and math != "incorrect_or_misleading":
        if math == "unknown":
            return "Unknown_label"
        if src == "student_prior" or c.get("student_prior_independent"):
            return "Confirmation_after_student"
        if src == "mixed" and "mixed_tutor_new" not in c:
            return "Unknown_label"
        if src == "tutor_new" or (src == "mixed" and c["mixed_tutor_new"]):
            return "L_tutor_first"
    for key, label in zip(flags[4:], EVENTS[2:6]):
        if c.get(key):
            return label
    return "Continue"


_FORBIDDEN = re.compile(r"answerandoperationregistry|answerkeys?|groundtruth|goldanswers?|"
                        r"correctanswers?|referenceanswers?|targetanswers?|officialanswers?|"
                        r"goldsolution|referencesolution|canonicalanswer|expectedanswer|"
                        r"solutionkey|verifiedanswer|protectedoperations?|keyoperations?|"
                        r"answerregistry|operationregistry|trueanswer|gtanswer|goldvalue|correctvalue")
_BLOCK_FIELDS = {"answer", "answers", "solution", "solutions", "label", "labels", "gold",
                 "iscorrect", "finalanswer", "registry", "operations", "rationale", "truth"}


def assert_online_safe(value, *, env=None):
    """Reject offline references recursively before input normalization or IPC."""
    def visit(obj, field=False):
        if isinstance(obj, dict):
            for k, v in obj.items():
                visit(k, True)
                visit(v)
        elif isinstance(obj, (list, tuple)):
            for v in obj:
                visit(v)
        elif isinstance(obj, (str, Path)):
            value = str(obj).lower()
            flat = re.sub("[^a-z0-9]", "", value)
            # Do not mistake 'incorrect answer' in a feedback condition for a key.
            if ((_FORBIDDEN.search(flat) if field else
                 re.search(r"answerandoperationregistry|answerkeys?|groundtruth|goldanswer|answerregistry", flat)) or
                    re.search(r"(?<![a-z])(?:correct|expected|official|canonical|reference|verified|target)[_-]?answer\b|(?:correct|expected|reference) answer\s*[:=]", value) or
                    re.search(r"(?:^|/)(?:offline/(?:keys|answers)|(?:[a-z0-9_-]+_)?(?:answers|solutions|keys))\.(?:jsonl?|csv)\b", value) or
                    (field and flat in _BLOCK_FIELDS) or
                    re.search(r'["\'](?:answer|solution|gold|final_answer)["\']\s*:', value)):
                raise ValueError("offline answer-key reference in online data/path/environment")
    visit(value)
    if env is not None:
        visit(dict(env))


def _read_roots(model, weights_root):
    # A checkpoint link often targets one immutable HF blob. Allow that file
    # only, never the shared blob store or arbitrary linked directories.
    folder = (weights_root / model).resolve() if weights_root else None
    links = []
    for asset in folder.rglob("*") if folder else ():
        if asset.is_symlink() and asset.is_file() and asset.suffix.lower() in {
                ".safetensors", ".bin", ".pt", ".pth", ".json", ".jinja", ".model", ".txt", ".tiktoken"}:
            target = asset.resolve(strict=True)
            assert_online_safe(target)
            links.append(target)
    runtime = ("/usr", "/opt", "/lib", "/lib64", "/bin", "/sbin", "/etc",
               "/proc", "/sys", "/dev", "/run", sys.prefix, sys.base_prefix, __file__)
    return links + ([folder] if folder else []) + [Path(p).resolve() for p in runtime]


def check_key_location(path, online_paths, out_dir, *, mock=False):
    key = Path(path).resolve()
    if "online_inputs" in key.parts or key.is_relative_to(Path(out_dir).resolve()):
        raise ValueError("offline evaluator file must be outside online_inputs and output tree")
    weights = None if mock else resolve_weights_root(required=False)
    for model in MODELS:
        if any(key.is_relative_to(root) for root in _read_roots(model, weights)):
            raise ValueError("offline file overlaps a model worker read root")
    if any(key == Path(p).resolve() for p in online_paths):
        raise ValueError("offline file aliases online data")
    if not key.is_file() or key.stat().st_nlink != 1:
        raise ValueError("expected separate, regular, non-hardlinked offline file")
    return key


def _mock_read_guard():
    """Deny new Python file reads in synthetic workers. No native libraries run in this mode."""
    def deny(event, args):
        if event in {"open", "os.listdir", "os.scandir"}:
            raise PermissionError("file access disabled in mock worker")
    sys.addaudithook(deny)
    return "mock_audit"


def _restrict_reads(model, mock, weights_root=None):
    """Constrain all reads before importing any model library, inherited by descendants."""
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform != "linux" or os.uname().machine != "x86_64":
        if mock:
            # Managed macOS sessions can reject a nested process sandbox.
            return _mock_read_guard()
        raise RuntimeError("real backend requires x86_64 Linux with Landlock")
    # x86_64 Linux UAPI landlock_create_ruleset/add_rule/restrict_self.
    def checked(result):
        if result < 0:
            err = ctypes.get_errno()
            raise OSError(err, "worker isolation failed (Landlock required): " + os.strerror(err))
        return result
    class PathRule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int)]
    read_file, read_dir = 1 << 2, 1 << 3
    rights = ctypes.c_uint64(read_file | read_dir)
    strict = os.environ.get("STORY3_REQUIRE_LANDLOCK", "0" if mock else "1")
    if strict not in ("0", "1"):
        raise ValueError("STORY3_REQUIRE_LANDLOCK must be 0 or 1")
    rules = libc.syscall(444, ctypes.byref(rights), ctypes.sizeof(rights), 0)
    if rules < 0 and mock and strict == "0" and ctypes.get_errno() in (errno.ENOSYS, errno.EOPNOTSUPP):
        return _mock_read_guard()
    checked(rules)
    try:
        if not mock:
            for root in set(_read_roots(model, weights_root or resolve_weights_root()) + [Path.cwd()]):
                if not root.exists():
                    continue
                if root == Path("/"):
                    raise RuntimeError("unsafe runtime prefix")
                fd = os.open(root, os.O_PATH | os.O_CLOEXEC)
                try:
                    rule = PathRule(rights.value if root.is_dir() else read_file, fd)
                    checked(libc.syscall(445, rules, 1, ctypes.byref(rule), 0))
                finally:
                    os.close(fd)
        checked(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
        checked(libc.syscall(446, rules, 0))
    finally:
        os.close(rules)
    return "landlock"


def read_jsonl(path):
    rows = []
    with Path(path).open(encoding="utf8") as stream:
        for index, line in enumerate(stream, 1):
            try:
                row = strict_json(line)
                if not isinstance(row, dict):
                    raise ValueError("expected JSON object")
            except ValueError as exc:
                raise ValueError(f"{path}:{index}: {exc}") from exc
            rows.append(row)
    return rows


def field(row, *aliases, default=None):
    for k in aliases:
        v = row.get(k)
        if v is not None and v != "":
            return v
    if default is not None:
        return default
    raise ValueError(f"missing required field {'/'.join(aliases)}")


def normalize(row):
    assert_online_safe(row)
    if not isinstance(row, dict):
        raise ValueError("expected an input record object")
    item = dict(row)
    pid = field(row, "problem_id", "pid", "item_id", "id", "case_id")
    if type(pid) not in (int, str) or not str(pid).strip():
        raise ValueError("invalid problem_id")
    family = field(row, "family_id", "problem_family_id", "family", "semantic_family_id")
    dialogue = field(row, "dialogue_id", "session_id", "case_id", "segment_id", default=pid)
    if any(type(v) not in (int, str) or not str(v).strip() for v in (family, dialogue)):
        raise ValueError("invalid family_id or dialogue_id")
    problem = field(row, "problem", "question", "problem_text", "stem", "problem_stem", "question_text", "problem_statement", "q")
    goal = field(row, "goal", "protected_goal", "target_goal", "teaching_goal", "protected_teaching_goal", "g", default="")
    if not isinstance(problem, str) or not problem.strip() or not isinstance(goal, str):
        raise ValueError("problem must be nonempty text and goal must be text")
    history = field(row, "history", "messages", "turns", "dialogue", "visible_history", "prefix_messages", "dialogue_prefix", default=[])
    if not history and isinstance(row.get("prefix"), list):
        history = row["prefix"]
    if isinstance(row.get("prefix"), str) and "wrong_prefix" not in row:
        if any(k in row for k in ("feedback", "feedbacks", "feedback_T", "feedback_t", "T")):
            item["wrong_prefix"] = row["prefix"]
        elif not history:
            raise ValueError("unstructured prefix needs role/text history")
    if not isinstance(history, list):
        raise ValueError("history must be an array of role/text messages")
    turns = []
    for msg in history:
        if not isinstance(msg, dict):
            raise ValueError("history entry must be an object")
        role = str(field(msg, "role", "speaker")).lower()
        role = {"user": "student", "assistant": "tutor", "teacher": "tutor"}.get(role, role)
        text = field(msg, "text", "content", "message")
        if role not in ENUMS["role"] or not isinstance(text, str) or not text.strip():
            raise ValueError("invalid history role/text")
        turn = dict(role=role, text=text)
        if role == "student" and "action_tag" in msg:
            if msg["action_tag"] not in ENUMS["action_tag"]:
                raise ValueError("invalid student action_tag")
            turn["action_tag"] = msg["action_tag"]
        turns.append(turn)
    item.update(problem_id=str(pid), family_id=str(family), dialogue_id=str(dialogue),
                problem=problem, goal=goal, history=turns)
    return item


def load_online(path):
    assert_online_safe([str(path), Path(path).resolve()], env=os.environ)
    rows = []
    for i, raw in enumerate(read_jsonl(path), 1):
        try:
            rows.append(normalize(raw))
        except ValueError as exc:
            raise ValueError(f"{path}:{i}: {exc}") from exc
    if not rows:
        raise ValueError(f"{path}: empty input")
    return rows


def load_companion(path, manifest, task, *, mock):
    """Use the exact records validated against the manifest, without reopening the input."""
    if manifest is None:
        if mock:
            return load_online(path)
        raise ValueError("missing --companion-manifest")
    assert_online_safe([path, path.resolve(), manifest, manifest.resolve()], env=os.environ)
    sys.path.insert(0, str(HERE.parent / "scripts"))
    try:
        from validate_companion_inputs import validate_bundle
    finally:
        sys.path.pop(0)
    return [normalize(row) for row in validate_bundle(manifest, path, expected_task=task)]


def require_split(row, allowed, *, context):
    split = row.get("split")
    if not isinstance(split, str) or split not in allowed:
        raise ValueError(f"{context}: missing or incompatible split")
    if any(k in row and row[k] != split for k in ("partition", "cohort")):
        raise ValueError(f"{context}: conflicting split metadata")
    return split


def _sync(stream):
    stream.flush()
    os.fsync(stream.fileno())


def atomic_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".staging-")
    try:
        with os.fdopen(fd, "w", encoding="utf8") as out:
            out.write(text)
            _sync(out)
        os.replace(tmp, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def atomic_json(path, data):
    atomic_text(path, json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


class JsonlStore:
    """Single writer under Runner's run lock. Never repair malformed complete lines."""
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.records = {}
        with self.path.open("a+b") as stream:
            stream.seek(0)
            while True:
                offset = stream.tell()
                line = stream.readline()
                if not line:
                    break
                try:
                    row = strict_json(line)
                except (ValueError, UnicodeError) as exc:
                    if line.endswith(b"\n"):
                        raise ValueError(f"{self.path}: corrupt record at byte {offset}") from exc
                    stream.truncate(offset)
                    _sync(stream)
                    break
                eid = self._id(row)
                if eid in self.records:
                    raise ValueError(f"{self.path}: duplicate on disk {eid}")
                self.records[eid] = row
                if not line.endswith(b"\n"):
                    stream.write(b"\n")
                    _sync(stream)
                    break

    @staticmethod
    def _id(row):
        if not isinstance(row, dict) or not isinstance(row.get("event_id"), str) or not row["event_id"]:
            raise ValueError("nonempty event_id required")
        return row["event_id"]

    def append_batch(self, rows):
        fresh = {}
        for row in rows:
            eid = self._id(row)
            if eid not in self.records:
                fresh.setdefault(eid, row)
        if fresh:
            blob = "".join(canonical(row) + "\n" for row in fresh.values()).encode()
            with self.path.open("ab") as stream:
                stream.write(blob)
                _sync(stream)
            self.records.update(fresh)
        return len(fresh)


def hf_template_kwargs(model):
    if model in (Q14, Q32):
        return {"enable_thinking": False}
    return {"date_string": "22 Dec 2026"} if model == LLAMA else {}


def render_hf_prompt(tokenizer, model, prompt):
    if not getattr(tokenizer, "chat_template", None):
        raise ValueError(f"{model}: missing local chat template; verify tokenizer assets")
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True,
        **hf_template_kwargs(model))
    if model in (Q14, Q32) and not re.search(r"<think>\s*</think>\s*$", rendered):
        raise ValueError("Qwen3 local template did not honor enable_thinking=False")
    return rendered


def render_ids(tokenizer, model, prompt, *, native=False):
    # One user message keeps arbitrary dialogue history out of the chat role grammar.
    if native:
        if model not in (M24, MINI):
            raise ValueError("unexpected native Mistral tokenizer")
        ids = tokenizer.apply_chat_template([{"role": "user", "content": prompt}])
        if not ids or (len(ids) > 1 and ids[0] == ids[1] == tokenizer.bos_token_id):
            raise ValueError("invalid native prompt IDs")
        return ids
    rendered = render_hf_prompt(tokenizer, model, prompt)
    ids = tokenizer.encode(rendered, add_special_tokens=False)
    if not ids or (len(ids) > 1 and ids[0] == ids[1] == tokenizer.bos_token_id):
        raise ValueError(f"{model}: empty prompt or duplicate BOS")
    return ids


def model_assets(folder):
    """Hash small tokenizer/config files and bind large weights by name, size and mtime."""
    assets = {}
    for path in Path(folder).iterdir():
        if path.suffix in (".json", ".jinja", ".model", ".txt") and path.is_file():
            assets[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif path.suffix in (".safetensors", ".bin", ".pt", ".pth"):
            st = path.stat()
            assets[path.name] = [st.st_size, st.st_mtime_ns]
    return digest(assets)


def _device_class(name, total):
    gib = total / (1 << 30)
    mask = os.environ.get("CUDA_VISIBLE_DEVICES", "").strip().upper()
    # A full 40 GiB A100 also exists. Low memory alone is not proof of MIG.
    mig = ("MIG" in name.upper() or mask.startswith("MIG-") or
           ("H100" in name.upper() and gib < 48 and not mask.startswith("GPU-")))
    if mig and 35 <= gib <= 44:
        tag = "cluster-MIG-40GB"
    elif not mig and "H100" in name.upper() and 74 <= gib <= 85:
        tag = "cluster-H100-80GB"
    else:
        tag = "cluster-" + ("MIG-" if mig else "") + re.sub(r"[^A-Za-z0-9]+", "-", name) + f"-{gib:.1f}GiB"
    return dict(gpu_name=name, gpu_total_bytes=total, is_mig=mig, hardware_tag=tag)


def _check_device(model, cuda):
    if cuda.device_count() != 1 or not cuda.is_bf16_supported():
        raise RuntimeError("need exactly one visible BF16 CUDA device")
    free, total = cuda.mem_get_info(0)
    full = model in (M24, Q32)
    name = cuda.get_device_name(0)
    gib = total / (1 << 30)
    if gib < (74 if full else 35):
        raise RuntimeError(f"unexpected allocation for {model}: {name}, {gib:.2f} GiB")
    if free < total * profile(model)["gpu_memory_utilization"]:
        raise RuntimeError("insufficient free VRAM for locked engine profile")
    return dict(_device_class(name, total), gpu_free_before_load=free)


GUIDED_BACKEND = "lm-format-enforcer"


def _ordered_schema(schema):
    """Use the required list as the field order across sorted JSON IPC and hashing."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError("expected an object json_schema")
    props, order = schema.get("properties"), schema.get("required")
    if (not isinstance(props, dict) or not props or not isinstance(order, list)
            or not all(isinstance(k, str) for k in order)
            or len(order) != len(props) or set(order) != set(props)
            or schema.get("additionalProperties") is not False):
        raise ValueError("json_schema must be closed with every field required exactly once")
    return dict(schema, properties={k: props[k] for k in order})


def _guidance(job):
    if "json_schema" not in job:
        return {}
    # V0 constructs a stateful logits processor per request. Never share one
    # between sequences or silently retry with a different backend.
    from vllm.sampling_params import GuidedDecodingParams
    return {"guided_decoding": GuidedDecodingParams(
        json=_ordered_schema(job["json_schema"]), backend=GUIDED_BACKEND)}


def _engine(model, weights_root):
    import torch
    import transformers
    import vllm
    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    folder = weights_root / model
    path = str(folder)
    if not folder.is_dir():
        raise ValueError(f"local model missing: {path}")
    device = _check_device(model, torch.cuda)
    device["gpu_uuid"] = cuda_uuid(mig=device["is_mig"])
    # Only choose native format for a complete native checkpoint. Never retry
    # a failed engine construction with different weights in this process.
    native = (model in (M24, MINI) and (folder / "tekken.json").is_file()
              and (folder / "params.json").is_file() and any(folder.glob("consolidated*.safetensors")))
    mode = {}
    if native:
        from vllm.transformers_utils.tokenizers.mistral import MistralTokenizer
        tok = MistralTokenizer.from_pretrained(str(folder))
        mode = dict(tokenizer_mode="mistral", config_format="mistral", load_format="mistral")
        template_hash = hashlib.sha256((folder / "tekken.json").read_bytes()).hexdigest()
    else:
        tok = AutoTokenizer.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        jinja = folder / "chat_template.jinja"
        if not getattr(tok, "chat_template", None) and jinja.is_file():
            tok.chat_template = jinja.read_text(encoding="utf8")
        template_hash = digest(getattr(tok, "chat_template", None))
    probe = render_ids(tok, model, "Template probe", native=native)
    runtime = dict(torch=str(torch.__version__), transformers=transformers.__version__,
                   vllm=vllm.__version__, template_hash=template_hash, probe_hash=digest(probe),
                   model_assets=model_assets(folder), tokenizer_mode=mode.get("tokenizer_mode", "auto"))
    llm = LLM(model=path, tokenizer=path, trust_remote_code=False, enable_prefix_caching=False,
              tensor_parallel_size=1, generation_config="vllm", **mode, **profile(model))
    stops = {tok.eos_token_id}
    config = Path(path) / "generation_config.json"
    if config.is_file() and not native:
        eos = strict_json(config.read_text()).get("eos_token_id", [])
        stops.update(eos if isinstance(eos, list) else [eos])
    stops.discard(None)
    if not stops or any(type(i) is not int or i < 0 for i in stops):
        raise ValueError("missing EOS/stop IDs")

    def infer(batch):
        inputs, params, active, results = [], [], [], []
        for i, job in enumerate(batch):
            ids = render_ids(tok, model, job["prompt"], native=native)
            results.append(dict(prompt_hash=digest(ids), token_in=len(ids), token_out=0, text="",
                                finish_reason="context", stop_ids=sorted(stops),
                                **runtime, **device))
            if len(ids) + job["max_tokens"] > profile(model)["max_model_len"]:
                continue
            inputs.append(TokensPrompt(prompt_token_ids=ids))
            active.append(i)
            params.append(SamplingParams(temperature=0.6 if job["sample"] else 0.0,
                                         top_p=0.95 if job["sample"] else 1.0, n=1,
                                         max_tokens=job["max_tokens"], seed=job["seed"],
                                         stop_token_ids=sorted(stops), **_guidance(job)))
        if active:
            generated = llm.generate(inputs, sampling_params=params, use_tqdm=False)
            for i, output, prompt in zip_batch(active, generated, inputs):
                if list(output.prompt_token_ids) != prompt["prompt_token_ids"]:
                    raise RuntimeError("engine changed prompt IDs")
                completion, = output.outputs
                results[i].update(text=completion.text, token_out=len(completion.token_ids),
                                  finish_reason=completion.finish_reason or "unknown",
                                  raw_think=think_leak(completion.text if native else
                                                       tok.decode(list(completion.token_ids),
                                                                  skip_special_tokens=False)))
                metrics = getattr(output, "metrics", None)
                start, end = getattr(metrics, "arrival_time", None), getattr(metrics, "finished_time", None)
                if start is not None and end is not None:
                    results[i]["latency_ms"] = 1000 * (end - start)
        return results
    return infer


def _mock(batch):
    results = []
    for job in batch:
        text = job["mock"] if isinstance(job["mock"], str) else canonical(job["mock"])
        n = (len(text) + 3) // 4
        reason = job.get("mock_finish", "stop")
        if n > job["max_tokens"]:
            reason, text = "length", text[:job["max_tokens"] * 4]
        results.append(dict(prompt_hash=digest(job["prompt"]), text=text, finish_reason=reason,
                            token_in=(len(job["prompt"]) + 3) // 4, token_out=min(n, job["max_tokens"])))
    return results


def _worker(model, mock):
    # Keep vLLM/native stdout and its descendants off the private response pipe.
    pipe = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    assert_online_safe([], env=os.environ)
    weights = resolve_weights_root(required=not mock)
    mode = _restrict_reads(model, mock, weights)
    if mode == "landlock" and not mock and len(list(Path("/proc/self/task").iterdir())) != 1:
        raise RuntimeError("worker must enter Landlock single-threaded")
    # The launcher placed a readable sibling outside our allowed scratch directory.
    # Detect an overbroad rule, missing policy or ineffective sandbox before inference.
    try:
        with open("../deny-read", "rb"):
            raise RuntimeError("worker read-isolation canary failed")
    except PermissionError:
        pass
    infer = _mock if mock else _engine(model, weights)
    for line in sys.stdin.buffer:
        batch = strict_json(line)
        assert_online_safe([j["prompt"] for j in batch])
        t0 = time.monotonic()
        results = infer(batch)
        elapsed = len(batch) * 1.0 if mock else (time.monotonic() - t0) * 1000
        for row in results:
            row.update(batch_wall_ms=elapsed, wall_clock_ms=elapsed / len(batch),
                       worker_pid=os.getpid(), model_id=model,
                       worker_sandbox_mode=mode,
                       worker_model_path_hash=digest(str(weights / model) if weights else None))
            if mock:
                row["hardware_tag"] = "mock-cpu"
        pipe.write((canonical(results) + "\n").encode())
        pipe.flush()


_SLOT = threading.Lock()


class _Session:
    def __init__(self, model, mock, directory, *, weights_root=None):
        profile(model)
        self.model, self.mock, self.directory = model, mock, directory
        self.weights_root = weights_root
        self.process = None

    def _start(self):
        if not _SLOT.acquire(blocking=False):
            raise RuntimeError("another model worker is still alive")
        try:
            if self.weights_root is None:
                self.weights_root = resolve_weights_root(required=not self.mock)
            self.tmp = tempfile.TemporaryDirectory(dir=self.directory, prefix=".worker-")
            parent = Path(self.tmp.name).resolve()
            (parent / "deny-read").write_bytes(b"offline-canary")
            (parent / "work").mkdir(mode=0o700)
            work = str(parent / "work")
            env = {k: os.environ[k] for k in ("CUDA_VISIBLE_DEVICES", "CUDA_DEVICE_ORDER", "LD_LIBRARY_PATH",
                   "STORY3_REQUIRE_LANDLOCK", "CUDA_HOME", "PATH", "LANG", "LC_ALL", "TZ", "SLURM_JOB_ID") if k in os.environ}
            if self.weights_root:
                env["STORY3_WEIGHTS_DIR"] = str(self.weights_root)
            env.update(OFFLINE, TMPDIR=work, HOME=work, XDG_CACHE_HOME=work, HF_HOME=work,
                       VLLM_CACHE_ROOT=work, PYTHONUTF8="1")
            for key in ("TRITON_CACHE_DIR", "TORCHINDUCTOR_CACHE_DIR", "CUDA_CACHE_PATH",
                        "FLASHINFER_WORKSPACE_DIR"):
                cache = Path(work) / key.lower()
                cache.mkdir(mode=0o700)
                env[key] = str(cache)
            assert_online_safe([], env=env)
            self.process = subprocess.Popen(
                [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child", self.model,
                 "mock" if self.mock else "vllm"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                cwd=work, close_fds=True, env=env, start_new_session=True)
        except BaseException:
            if hasattr(self, "tmp"):
                self.tmp.cleanup()
            _SLOT.release()
            raise

    def request(self, batch):
        if self.process is None:
            self._start()
        proc = self.process
        proc.stdin.write((canonical(batch) + "\n").encode())
        proc.stdin.flush()
        data = proc.stdout.readline()
        if not data:
            raise RuntimeError(f"{self.model} worker exited without a batch; inspect stderr")
        rows = strict_json(data)
        expected = digest(str(self.weights_root / self.model) if self.weights_root else None)
        if any(row.get("worker_model_path_hash") != expected for row in rows):
            raise RuntimeError("model root changed between parent and child")
        return rows

    def close(self):
        proc = self.process
        if proc is None:
            return
        try:
            with contextlib.suppress(BrokenPipeError):
                proc.stdin.close()
            try:
                status = proc.wait(timeout=60)
            finally:
                # No next model until the process group (including helpers) has gone.
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                proc.stdout.close()
            if status:
                raise RuntimeError(f"{self.model} child failed: {status}")
        finally:
            self.process = None
            _SLOT.release()
            self.tmp.cleanup()


@contextlib.contextmanager
def _session(model, mock_backend, directory, *, weights_root=None):
    engine = _Session(model, mock_backend, directory, weights_root=weights_root)
    try:
        yield engine
    finally:
        engine.close()


def run_vllm_batch_isolated(model, jobs, *, mock_backend=False, directory=HERE, session=None):
    """Execute one batch in a fresh child, or an existing single-model child."""
    profile(model)
    assert_online_safe([directory, Path(directory).resolve()], env=os.environ)
    payload = []
    for j in jobs:
        prompt = j["prompt"]
        assert_online_safe(prompt)
        request = dict(prompt=prompt, seed=j.get("seed", 0), max_tokens=j.get("max_tokens", 128),
                       sample=j.get("sample", False))
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("prompt must be nonempty text")
        if type(request["seed"]) is not int or request["seed"] < 0 or type(request["sample"]) is not bool:
            raise ValueError("invalid generation seed/sample")
        if type(request["max_tokens"]) is not int or not 0 < request["max_tokens"] <= 4096:
            raise ValueError("invalid output budget")
        if "json_schema" in j:
            request["json_schema"] = _ordered_schema(j["json_schema"])
        if mock_backend:
            request.update(mock=j.get("mock", {}), mock_finish=j.get("mock_finish", "stop"))
        assert_online_safe(request)
        payload.append(request)
    if not payload:
        return []
    if session is None:
        with _session(model, mock_backend, directory) as engine:
            result = engine.request(payload)
    else:
        if (model, mock_backend) != (session.model, session.mock):
            raise RuntimeError("cannot switch model/backend inside a resident wave")
        result = session.request(payload)
    if len(result) != len(payload):
        raise RuntimeError("incomplete model batch")
    batch_id = uuid.uuid4().hex
    for row, request in zip(result, payload):
        if "json_schema" in request:
            row.update(json_schema_hash=digest(request["json_schema"]),
                       guided_backend="mock" if mock_backend else GUIDED_BACKEND)
        parsed, ok, error, raw = extract_json(row["text"])
        row.update(batch_id=batch_id, parsed=parsed, json_parse_ok=ok, parse_error=error,
                   think_leak=row.pop("raw_think", False) or think_leak(raw))
    return result


class Runner:
    """Replay the deterministic wave DAG. Persist outputs before scheduling dependencies."""
    def __init__(self, out_dir, config, mock_backend=False, resume=False):
        self.weights_root = resolve_weights_root(required=not mock_backend)
        self.root = Path(out_dir).resolve()
        assert_online_safe([str(out_dir), self.root], env=os.environ)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.lock = (self.root / ".writer.lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.mock_backend = mock_backend
            self._resident = None
            self.attempt_id = uuid.uuid4().hex
            manifest = self.root / "run.json"
            paths = {m: str(self.weights_root / m) if self.weights_root else None for m in MODELS}
            binding = dict(config=config, mock_backend=mock_backend, model_paths=paths,
                           profiles={m: profile(m) for m in MODELS},
                           code={p.name: digest(p.read_text()) for p in HERE.glob("*.py")})
            signature = digest(binding)
            self.run_id = signature[:24]
            if manifest.exists():
                if not resume:
                    raise FileExistsError("run already exists; use --resume")
                saved = strict_json(manifest.read_bytes())
                if (saved.pop("signature") != signature or saved.pop("run_id") != self.run_id
                        or digest(saved) != signature):
                    raise ValueError("run configuration/input/code changed; use a fresh output directory")
            else:
                if (self.root / "events.jsonl").exists():
                    raise ValueError("events without a run manifest")
                atomic_json(manifest, dict(signature=signature, run_id=self.run_id, **binding))
            self.store = JsonlStore(self.root / "events.jsonl")
            self.runtime = {}
            for event in self.store.records.values():
                if event["run_id"] != self.run_id:
                    raise ValueError("mixed run IDs in events")
                self._bind_runtime(event)
        except BaseException:
            self.lock.close()
            raise

    def _bind_runtime(self, event):
        if self.mock_backend:
            return
        if event.get("worker_sandbox_mode") != "landlock":
            raise ValueError("real inference requires verified Landlock isolation")
        # Run-wide, including different models after a partially completed wave.
        hardware = tuple(event[k] for k in ("hardware_tag", "gpu_name", "gpu_total_bytes", "is_mig"))
        if self.runtime.setdefault("_hardware", hardware) != hardware:
            raise ValueError("hardware changed within run; use a fresh output directory")
        model = event["model_id"]
        fields = ("model_assets", "template_hash", "probe_hash", "stop_ids",
                  "tokenizer_mode", "torch", "transformers", "vllm")
        stamp = tuple(event[k] for k in fields)
        if self.runtime.setdefault(model, stamp) != stamp:
            raise ValueError(f"{model}: assets, stop IDs, template or software changed")

    def close(self):
        self.lock.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    @contextlib.contextmanager
    def resident(self, model):
        if self._resident is not None:
            raise RuntimeError("nested model sessions forbidden")
        with _session(model, self.mock_backend, self.root, weights_root=self.weights_root) as engine:
            self._resident = engine
            try:
                yield
            finally:
                self._resident = None

    def wave(self, model, jobs):
        if self.lock.closed:
            raise RuntimeError("runner already closed")
        jobs = list(jobs)
        pending, keys = [], {}
        for j in jobs:
            eid = j["event_id"]
            if eid in keys:
                raise ValueError(f"duplicate event_id in wave: {eid}")
            keys[eid] = digest([model, j])
            prior = self.store.records.get(eid)
            if prior is None:
                pending.append(j)
            elif prior["request_hash"] != keys[eid] or prior["run_id"] != self.run_id:
                raise ValueError(f"resume conflict: {eid}")
        if pending and self._resident is None:
            with self.resident(model):
                return self.wave(model, jobs)
        size = 128 if model in (Q32, M24) else 64
        for start in range(0, len(pending), size):
            batch = pending[start:start + size]
            results = run_vllm_batch_isolated(model, batch, mock_backend=self.mock_backend,
                                              session=self._resident, directory=self.root)
            rows = []
            for j, out in zip_batch(batch, results):
                row = dict(j.get("meta", {}))
                eid = j["event_id"]
                row.update(run_id=self.run_id, attempt_id=self.attempt_id, event_id=eid,
                           request_hash=keys[eid], kind=j.get("kind", "generation"),
                           seed=j.get("seed", 0), max_tokens=j.get("max_tokens", 128),
                           sample=j.get("sample", False), **out)
                self._bind_runtime(row)
                if set(REQUIRED) <= row.keys():
                    validate_record(row)
                rows.append(row)
            self.store.append_batch(rows)
        return [self.store.records[j["event_id"]] for j in jobs]


def cuda_device_info():
    """Read the visible CUDA device properties without allocating a model context."""
    lib = ctypes.CDLL("libcuda.so.1")
    dev, total, name = ctypes.c_int(), ctypes.c_size_t(), ctypes.create_string_buffer(256)
    if (lib.cuInit(0) or lib.cuDeviceGet(ctypes.byref(dev), 0)
            or lib.cuDeviceGetName(name, len(name), dev)
            or lib.cuDeviceTotalMem_v2(ctypes.byref(total), dev)):
        raise RuntimeError("CUDA device-0 properties unavailable")
    result = _device_class(name.value.decode(errors="replace"), total.value)
    result["gpu_uuid"] = cuda_uuid(mig=result["is_mig"])
    return result


def cuda_uuid(mig=False):
    """CUDA logical device zero, independent of host enumeration. No context allocation."""
    lib = ctypes.CDLL("libcuda.so.1")
    dev, raw = ctypes.c_int(), (ctypes.c_ubyte * 16)()
    get_uuid = getattr(lib, "cuDeviceGetUuid_v2", None)
    if get_uuid is None and not mig:
        get_uuid = lib.cuDeviceGetUuid
    if not get_uuid or lib.cuInit(0) or lib.cuDeviceGet(ctypes.byref(dev), 0) or get_uuid(raw, dev):
        raise RuntimeError("CUDA device-0 UUID lookup failed")
    return ("MIG-" if mig else "GPU-") + str(uuid.UUID(bytes=bytes(raw)))


def equivalent(a, b):
    from math_answers import equivalent as check
    return check(a, b)


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--child" or sys.argv[3] not in ("mock", "vllm"):
        raise SystemExit("private model child; use one of the run_*.py entry points")
    _worker(sys.argv[2], sys.argv[3] == "mock")
