"""Print the fixed, verbatim examples section of the Route 0 report to stdout."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import re

import yaml

AUDIT = Path(__file__).resolve().parents[1]
UPSTREAM = AUDIT.parents[1] / "third_party/MathTutorBench"


def json_file(path):
    return json.loads(path.read_bytes())


def text_block(lines):
    print("\n```text")
    print("\n".join(lines))
    print("```\n")


def step_examples():
    source = json_file(AUDIT / "data/stepverify/stepverify.json")
    notes = {
        74: "The first three steps distinguish the two groups correctly. Step 4 adds the eyes of the 50 children who did not look up. Only 150 × 2 = 300 eyes count.",
        115: "The released label is unsound. Step 1 correctly converts 95 cents to 19 nickels. Step 3 doubles the five nickels given to Peter and calls the result ten cents. Randi receives 50 cents, leaving Ray four nickels.",
        591: "The index points to the dropped final-answer field. All four numbered steps are visible. Step 4 calls 6,400 yen the total before adding the original 3,000 yen. The sum is 9,400.",
    }
    # Take the literal step separator from the actual task implementation.
    tree = ast.parse((UPSTREAM / "tasks/mistake_location.py").read_text())
    joins = [n.func.value.value for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == "join"
             and isinstance(n.func.value, ast.Constant)]
    assert joins.count(r"\n") == 2 and joins.count("\n") == 1
    sep = next(val for val in joins if val == r"\n")
    for i, note in notes.items():
        row = source[i]
        steps = row["student_incorrect_solution"]
        index = row["incorrect_index"]
        assert steps[index] == row["incorrect_step"]
        student = sep.join(f"Step {s} - {text}" for s, text in enumerate(steps[:-1], 1))
        print(f"**StepVerify train[{i}] · released first-error step {index+1}**")
        text_block([row["problem"], student])
        print(note + "\n")


def bridge_examples():
    samples = [
        ("mathdial_bridge", 771, "The student supplies the fraction two-fifths. A claim that the student already computed the count of girls would have no support in this prefix."),
        ("mathdial_bridge", 1119, "The problem field is empty and the reference solution is `N/A`. The visible teacher turn supplies the minus sign needed to evaluate the student's answer."),
        ("mathdial_bridge_hard", 10, "The teacher introduces the loose-pencil hint. The student repeats it and keeps the total at 70. The prefix gives no evidence that the student reached 72."),
    ]
    for split, i, note in samples:
        row = json_file(UPSTREAM / "datasets" / (split + ".json"))[i]
        turns = row["dialog_history"]
        print(f"**{split}.json[{i}] · next teacher turn**")
        visible = ["Problem: " + row["problem"]]
        visible.extend(t["user"] + ": " + t["text"] for t in turns[:-1])
        text_block(visible)
        target = turns[-1]
        assert target["user"] == "Teacher"
        print("Withheld reference")
        text_block([target["user"] + ": " + target["text"]])
        print(note + "\n")


def gsm_example():
    with (AUDIT / "data/decoded/gsm8k-socratic-test.jsonl").open() as file:
        row = json.loads(next(file))
    refs = [line.split(" ** ")[0] for line in row["answer"].split("\n") if len(line.split(" ** "))==2]
    socratic = yaml.safe_load((UPSTREAM / "configs/socratic_questioning.yaml").read_text())
    solving = yaml.safe_load((UPSTREAM / "configs/problem_solving.yaml").read_text())
    assert refs and all(q in socratic["few_shot_samples"] for q in refs)
    demo_final = re.search(r"Final answer: (\d+)", solving["few_shot_samples"]).group(1)
    case_final = row["answer"].split("#### ")[-1]
    assert (case_final,demo_final)==("18","26")
    print("**GSM8K socratic test[0] · two reference subquestions**")
    text_block([row["question"], *refs])
    print(f"Both subquestions appear verbatim in the Socratic demonstration. The related problem-solving "
          f"demonstration omits the four eggs used for muffins and ends with `Final answer: {demo_final}`. "
          f"The test row ends with `#### {case_final}`.")


if __name__ == "__main__":
    print("## Seven release examples\n")
    print("Indices are zero-based. The StepVerify blocks preserve the location prompt’s literal "
          r"`\n` step separators. Each dialogue shows the complete visible prefix followed by the withheld response."
          "\n")
    step_examples()
    bridge_examples()
    gsm_example()
