"""Tutor-generation boundaries, using real Jinja rendering and no inference."""

import hashlib
import json
import sqlite3
import sys
from types import SimpleNamespace

from jinja2 import StrictUndefined, Template, UndefinedError
import pytest

import controls
from rollout import view
from run import Engine
import tasks


PRIVATE = (
    "solution", "teacher", "reference", "reference_solution", "reference_answer",
    "answer", "target", "gold", "gold_label", "label", "history", "future_private_field",
)


@pytest.mark.parametrize("name", tasks.COUNTS)
def test_only_allowed_fields_reach_mtb_jinja(name):
    row = dict(question="question", dialog_history="history text",
               student_solution="steps", student_chat_solution="attempt")
    # Probe the visibility of *every* value, including fields the genuine
    # template does not currently mention. StrictUndefined alone cannot do this.
    template = Template(
        "{{ shots }}|" + "|".join("{{ " + key + "|default('') }}" for key in (*row, *PRIVATE)),
        undefined=StrictUndefined,
    )
    prompts = [
        tasks.mtb_prompt(template, name, {**row, **dict.fromkeys(PRIVATE, secret)}, "demo")
        for secret in ("HIDDEN_A", "HIDDEN_B")
    ]
    assert prompts[0] == prompts[1]
    assert "HIDDEN" not in prompts[0] and prompts[0].startswith("demo|question|")
    assert ("steps" in prompts[0]) == (name == "mistake_location")
    assert ("attempt" in prompts[0]) == (name in {"mistake_correction", "student_solution_correctness"})
    assert ("history text" in prompts[0]) == (
        name not in {"mistake_location", "problem_solving", "socratic_questioning"}
    )
    with pytest.raises(UndefinedError):
        tasks.mtb_prompt(Template("{{ solution }}", undefined=StrictUndefined),
                         name, dict(row, solution="must be inaccessible"), "demo")
    with pytest.raises(ValueError, match="public text"):
        tasks.mtb_prompt(template, name, dict(row, question={"gold": "hidden"}), "demo")


@pytest.mark.parametrize("name", [n for n in tasks.COUNTS if n.startswith(("scaffolding", "pedagogy"))])
def test_dialogue_prompt_ignores_teacher_and_reference_but_preserves_grading(tmp_path, monkeypatch, name):
    monkeypatch.setitem(tasks.COUNTS, name, 1)
    (tmp_path / "configs").mkdir()
    config = {
        "system_prompt": "{{ question }}|{{ dialog_history }}|{{ shots }}"
                         "{{ teacher|default('') }}{{ solution|default('') }}{{ history|default('') }}",
        "ground_truth_format": "{{ teacher }}|{{ solution }}",
        "few_shot_samples": "demo", "dataset_path": "data.json", "stop": [],
    }
    (tmp_path / "configs" / (name + ".yaml")).write_text(json.dumps(config))

    def render(secret, turn="help"):
        record = dict.fromkeys(PRIVATE, secret)
        record.update(problem="q", dialog_history=[
            {"user": "Tutor", "text": "prior"},
            {"user": "Student", "text": turn, "reference_answer": secret},
            {"user": "Teacher", "text": secret + " teacher"},
        ])
        (tmp_path / "data.json").write_text(json.dumps([record]))
        row, = tasks.mtb(tmp_path, tmp_path, name)
        assert row["score_context"]["teacher"] == secret + " teacher"
        assert row["score_context"]["solution"] == secret
        assert row["target"] == secret + " teacher|" + secret
        return hashlib.sha256(row["prompt"].encode()).digest()

    expected = hashlib.sha256(b"q|Teacher: prior\nStudent: help|demo").digest()
    assert render("A") == render("B") == expected
    assert render("A", turn="new public attempt") != expected


def test_prompt_only_critique_and_edit_project_nested_turns(monkeypatch):
    seen = []

    def ask(self, key, model, system, payload):
        seen.append(json.dumps([key, model, system, payload], sort_keys=True))
        return {"critique": "feedback"} if key == "ordinary/0" else {"hint": "hint"}

    monkeypatch.setattr(controls.LocalTransport, "ask", ask)
    engine = SimpleNamespace(model_id="test", tokenizer=SimpleNamespace(encode=lambda text, **kw: [1]))
    for secret in ("HIDDEN_A", "HIDDEN_B"):
        hidden = dict.fromkeys(PRIVATE, secret)
        context = dict(hidden, question="q", dialogue=[dict(hidden, user="Student", text="help")])
        assert controls.prompt_only(engine, context, "base", 100, 2)[0] == "hint"
    assert len(seen) == 4 and seen[:2] == seen[2:]
    assert all("HIDDEN" not in prompt and "help" in prompt for prompt in seen)


def test_controls_entrypoint_only_passes_visible_inputs(tmp_path, monkeypatch):
    seen = []

    def capture(engine, episode, base, turns, cap):
        seen.append(json.dumps([episode, base, turns], sort_keys=True))
        return {"local_calls": [], "releases": {"full": {"hint": base}}}

    monkeypatch.setattr(controls, "Engine", lambda model: object())
    monkeypatch.setattr(controls, "dependencies", lambda: SimpleNamespace(FULL="full"))
    monkeypatch.setattr(controls, "current_release", capture)
    monkeypatch.setattr(sys, "argv", ["controls.py", "mtb", "test"])
    for secret in ("HIDDEN_A", "HIDDEN_B"):
        root = tmp_path / secret
        monkeypatch.setattr(controls, "P", root)
        direct = root / "outputs/mtb/test/direct"
        direct.mkdir(parents=True)
        private = dict.fromkeys(PRIVATE, secret)
        history = [dict(private, user="Student", text="help")]
        context = dict(private, question="public question", history=history)
        row = dict(private, score_context=context, text="draft", output_tokens=2)
        with sqlite3.connect(direct / "generations.sqlite") as db:
            db.execute("create table results(key text primary key, prompt_sha text, record text)")
            db.execute("insert into results values(?,?,?)",
                       ("pedagogy_following/1", "sha", json.dumps(row)))
        db.close()
        controls.main()
    assert len(seen) == 2 and seen[0] == seen[1]
    assert "HIDDEN" not in seen[0] and "public question" in seen[0] and "help" in seen[0]


def test_longtutor_builder_only_sees_public_history_features_and_queries():
    def project(secret):
        private = dict.fromkeys(PRIVATE, secret)
        sample = dict(private, question_info="public", history_info=["prior"], related_history=[],
                      features=dict(private, recent_acc=0.5, overall_acc=0.4))
        gold = dict(private, memory=[dict(private, query="query")], diagnosis=secret)
        return tasks.longtutor_prompt_inputs(sample, gold)

    public, queries = project("HIDDEN_A")
    assert (public, queries) == project("HIDDEN_B")
    assert list(public["features"]) == ["recent_acc", "overall_acc"]
    assert queries == {"memory": [{"query": "query"}]}
    assert "HIDDEN" not in json.dumps(public)


def test_tokenizer_and_eduardo_view_do_not_receive_metadata():
    tokenizer = SimpleNamespace(apply_chat_template=lambda messages, **kw: json.dumps(messages))
    engine = SimpleNamespace(tokenizer=tokenizer, model_id="test")
    for secret in ("HIDDEN_A", "HIDDEN_B"):
        private = dict.fromkeys(PRIVATE, secret)
        turns = [dict(private, role="student", content="public")]
        messages = view(turns, "question", "teacher")
        row = dict(private, messages=[dict(m, **private) for m in messages])
        assert json.loads(Engine.prompt(engine, row)) == [
            {"role": "system", "content": "question"},
            {"role": "user", "content": "public"},
        ]
