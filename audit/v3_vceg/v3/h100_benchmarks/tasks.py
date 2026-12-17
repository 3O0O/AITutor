"""Pinned native prompt preparation without importing network clients."""

import ast
import contextlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

COUNTS = {
    "problem_solving": 1319,
    "socratic_questioning": 1319,
    "student_solution_correctness": 2004,
    "mistake_location": 2004,
    "mistake_correction": 1002,
    "scaffolding_generation": 1150,
    "scaffolding_generation_hard": 327,
    "pedagogy_following": 1150,
    "pedagogy_following_hard": 327,
}


# Only the public *learner's* work is an input on the StepVerify tasks.
# Demonstrations come from the pinned configuration, never from a test row.
_MTB_INPUTS = {
    "problem_solving": ("question",),
    "socratic_questioning": ("question",),
    "student_solution_correctness": ("question", "dialog_history", "student_chat_solution"),
    "mistake_location": ("question", "student_solution"),
    "mistake_correction": ("question", "dialog_history", "student_chat_solution"),
    "scaffolding_generation": ("question", "dialog_history"),
    "scaffolding_generation_hard": ("question", "dialog_history"),
    "pedagogy_following": ("question", "dialog_history"),
    "pedagogy_following_hard": ("question", "dialog_history"),
}


def public_text(value):
    """Do not serialize arbitrary nested metadata as a public text field."""
    if not isinstance(value, str):
        raise ValueError("expected public text")
    return value


def mtb_prompt(template, name, row, shots):
    context = {key: public_text(row[key]) for key in _MTB_INPUTS[name]}
    return template.render(**context, shots=public_text(shots))


def rows(path):
    with path.open() as f:
        for line in f:
            yield json.loads(line)


def definitions(path, names, scope, cls=None):
    """Load named pure definitions from the staged upstream Python file."""
    source = path.read_text()
    nodes = ast.parse(source).body
    if cls:
        nodes = next(
            n.body for n in nodes if isinstance(n, ast.ClassDef) and n.name == cls
        )
    for n in nodes:
        if isinstance(n, ast.FunctionDef) and n.name in names:
            exec(
                compile(ast.Module(body=[n], type_ignores=[]), str(path), "exec"), scope
            )
        if (
            isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in names
        ):
            exec(
                compile(ast.Module(body=[n], type_ignores=[]), str(path), "exec"), scope
            )
    if not names <= scope.keys():
        raise KeyError(names - scope.keys())


def mtb(up, fixtures, name):
    import yaml
    from jinja2 import Template, StrictUndefined

    cfg = yaml.safe_load((up / "configs" / (name + ".yaml")).read_text())
    template = Template(cfg["system_prompt"], undefined=StrictUndefined)
    target = Template(cfg["ground_truth_format"], undefined=StrictUndefined)
    scope = globals().copy()
    chat = name not in list(COUNTS)[:4]
    dialogue = name.startswith(("scaffolding", "pedagogy"))
    if dialogue:
        examples = []
        for r in json.loads((up / cfg["dataset_path"]).read_text()):
            turns = r["dialog_history"]
            if turns[-1]["user"] not in ("Tutor", "Teacher"):
                raise ValueError("unexpected reference speaker")
            hist = "\n".join(
                ("Student" if t["user"] == "Student" else "Teacher") + ": " + t["text"]
                for t in turns[:-1]
            )
            examples.append(
                dict(
                    question=r["problem"],
                    dialog_history=hist,
                    history=turns[:-1],
                    teacher=turns[-1]["text"],
                    solution=r["reference_solution"],
                )
            )
    elif cfg["dataset_path"] == "gsm8k":
        examples = list(
            rows(
                fixtures / "decoded" / ("gsm8k-" + cfg["dataset_name"] + "-test.jsonl")
            )
        )
    else:
        module = cfg["name"]
        cls = {
            "solution_correctness": "SolutionCorrectnessTask",
            "mistake_correction": "MistakeCorrectionTask",
            "mistake_location": "MistakeLocationTask",
        }[module]
        definitions(up / "tasks" / (module + ".py"), {"_format_dataset"}, scope, cls)
        examples = scope["_format_dataset"](
            None, rows(fixtures / "decoded/stepverify-default-train.jsonl")
        )
    assert len(examples) == COUNTS[name]
    for i, r in enumerate(examples):
        prompt = mtb_prompt(template, name, r, cfg["few_shot_samples"])
        yield dict(
            key=f"{name}/{i}",
            prompt=prompt,
            chat=chat,
            stop=cfg["stop"],
            # Evaluation only. Never forward the target or score_context to Jinja
            # when rendering the generation prompt.
            target=target.render(**r),
            score_context={
                k: r[k]
                for k in ("question", "history", "teacher", "solution")
                if k in r
            },
        )


_LT_FEATURES = frozenset({
    "related_concept_acc", "related_concept_count", "related_last_correct_interval_days",
    "related_last_correct_question_info", "recent_acc", "recent_count",
    "cur_question_error_rate", "overall_acc",
})


def longtutor_prompt_inputs(sample, gold):
    # The upstream formatter iterates features.items(). Preserve the source
    # order while filtering before the formatter sees the sample.
    features = {k: v for k, v in sample["features"].items() if k in _LT_FEATURES}
    if any(v is not None and not isinstance(v, (str, float, int)) for v in features.values()):
        raise ValueError("expected scalar LongTutor features")
    public = {
        "question_info": public_text(sample["question_info"]),
        "history_info": [public_text(x) for x in sample["history_info"]],
        "related_history": [public_text(x) for x in sample["related_history"]],
        "features": features,
    }
    queries = {"memory": [{"query": public_text(m["query"])} for m in gold["memory"]]}
    return public, queries


def longtutor(scripts, data, arm, work):
    scope = dict(
        globals(),
        _iter_jsonl=rows,
        _parse_ts=lambda ts: datetime.fromisoformat(ts.replace("Z", "+00:00")),
    )
    h = scripts / "compute_history_stats.py"
    definitions(
        h,
        {
            "_render_qinfo_str",
            "load_questions_map",
            "compute_global_error_rates",
            "build_history_features",
        },
        scope,
    )
    src = (
        h.read_text()
        .split("# def _concept_segments", 1)[1]
        .split("\ndef _concept_segments", 1)[0]
    )
    exec(
        "def _concept_segments"
        + "\n".join(s.removeprefix("# ") for s in src.splitlines()),
        scope,
    )
    gen = scripts / "gpt_memory_diagnose.py"
    definitions(
        gen,
        {
            "_sample_key",
            "_get_history_slice_text",
            "_format_features_values",
            "DIAGNOSTIC_SCHEMA",
            "FEATURES_DESC_MAP",
        },
        scope,
    )
    definitions(scripts / "eval_ai_tutor.py", {"_build_prompts"}, scope)
    goldpath = data / "human_an_updated.jsonl"
    assert (
        hashlib.sha256(goldpath.read_bytes()).hexdigest()
        == "03f72952c60aa3ec016670bbdc0c702f9a97b031b31140191087934469ddf828"
    )
    gold = {r["_key"]: r for r in rows(goldpath)}
    assert len(gold) == 1000
    seq = data / "sequences_long.jsonl"
    features = work / "features.jsonl"
    with open("/dev/null", "w") as quiet, contextlib.redirect_stdout(quiet):
        scope["build_history_features"](
            seq,
            scope["load_questions_map"](data / "questions.jsonl"),
            scope["compute_global_error_rates"](seq),
            features,
        )
    found = set()
    for s in rows(features):
        k = scope["_sample_key"](s)
        if k not in gold:
            continue
        assert k not in found and len(s["history_info"]) == 199
        found.add(k)
        g = gold[k]
        public, queries = longtutor_prompt_inputs(s, g)
        strong = arm == "strong"
        system, user = scope["_build_prompts"](
            public, queries, "filter" if strong else "long", strong, strong
        )
        yield dict(
            key=k,
            messages=[
                dict(role="system", content=system),
                dict(role="user", content=user),
            ],
            target={k: g[k] for k in ("memory", "diagnosis")},
        )
    assert found == gold.keys()
