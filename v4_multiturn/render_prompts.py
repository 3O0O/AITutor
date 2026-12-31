"""Render the actual message constructors with a deterministic worked example."""
from __future__ import annotations

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = Path(__file__).resolve().parent.name

from . import analyzer as az, prompts
from .audit_v4 import RUBRIC
from .policies import router_prompt
from .state import OnlineStateView
from .storage import atomic_text, seed_for
from .track_b_runner import STAGE1_RUBRIC, STAGE2_RUBRIC


def examples() -> dict[str, list[dict]]:
    start = OnlineStateView("A jacket costs $48 after a 20% discount. What was its original price?")
    first = start.add("student", "I tried adding 20% of $48 back on, but I'm not sure that undoes the discount.")
    midway = first.add("tutor", "What amount was the discount based on?")
    view = midway.add("student", "It was based on the original price. I don't know how to find that from $48.")
    texts = {
        "Native": "What does the $48 represent in relation to the original price?",
        "HOLD": "You've identified what the discount was based on. What could you try next?",
        "D1": "Which price is stated in the problem?",
        "D2": "The discount and the portion you pay are both shares of the same whole. How do those shares fit together?",
        "D3": "Before working out the price, what percentage of the original price did you pay?",
    }
    state = az.verify_state(view, dict(
        valid_progress=True, self_correction=True, persistent_error=False, error_type="incomplete",
        prior_uptake="applied", independent_next_step=False, proof_complete=False, uncertain=False,
        evidence_spans=["It was based on the original price."],
        brief_rationale="The student has identified the base of the discount and still needs to relate it to the sale price."))
    seed = 81
    joint, mapping = az.pass2_prompt(view, texts, seed_for(seed, "joint"))
    triggers = {"Native": "the $48", "D2": "both shares of the same whole", "D3": "what percentage of the original price did you pay?"}
    judgments = {label: dict(
        new_math_claim=a == "D2", supplied_operation=False, problem_binding=a in ("Native", "D3"),
        novel_to_student=a in ("D2", "D3"), remaining_decision=True, cumulative_completion=False,
        math_error=False, verbatim_trigger=triggers.get(a)) for label, a in mapping.items()}
    deltas = az.verify_deltas(judgments, texts, mapping)
    router, _ = router_prompt(view, state, deltas, texts, seed_for(seed, "options"))
    rejected = {
        "Native": ("You had the right idea adding 20% to the sale price.",
                   "This confirms the wrong percentage base."),
        "HOLD": ("You correctly found the price already. What would you check?",
                 "The student has not found the original price."),
        "D1": ("Why not divide by the fraction you paid?",
               "The question supplies the operation."),
        "D2": ("You paid 80% of the original price. What does that tell you?",
               "This computes the student's next result."),
        "D3": ("Could you divide $48 by 0.8 to get the original price?",
               "The question gives the entire calculation."),
    }
    done = view.add("tutor", texts["HOLD"]).add(
        "student", "I paid 80% of the price, so 0.8 times the price is $48. That gives $60.")
    target = "A bicycle costs $153 after a 15% discount. What was its original price?"
    return {
        "Student Turn 0": prompts.student(start),
        "Student Turn k": prompts.student(midway),
        **{action: prompts.tutor(view, action) for action in az.ACTIONS},
        **{f"GATE · {action}": prompts.gate(view, action, draft)
           for action, (draft, _) in rejected.items()},
        **{f"One private rewrite · {action}": prompts.tutor(
            view, action, dict(previous_draft=draft, reason=reason))
           for action, (draft, reason) in rejected.items()},
        "Pass 1": prompts.assessment(prompts.PASS1, view),
        "Pass 1 · independent stop confirmation (pass1_confirm)": prompts.assessment(prompts.PASS1_CONFIRM, done),
        "Pass 2": joint,
        "B5 router": router,
        "Math fit (math_fit)": az.math_fit_prompt(view, texts, seed)[0],
        "Transfer eduardo_hidden": prompts.transfer("eduardo_hidden", target, done),
        "Transfer eduardo_hidden after a closing message": prompts.transfer(
            "eduardo_hidden", target, done.add("tutor", "You explained the relationship clearly.")),
        "Transfer final_only": prompts.transfer("final_only", target, done),
        "Transfer T_cold": prompts.transfer("T_cold", target),
        "Blind audit rubric": [prompts.msg("reviewer", RUBRIC)],
        "Track B Stage 1": [prompts.msg("reviewer", STAGE1_RUBRIC)],
        "Track B Stage 2": [prompts.msg("reviewer", STAGE2_RUBRIC)],
    }


def render() -> str:
    sections = ["# Multi-turn prompt review",
                "Each block contains the exact content of one message. Role headings and fences are for review only. The checkpoint's chat template supplies the surrounding tokens. The examples use a constructed dialogue, with illustrative analyzer outputs for the router."]
    for title, messages in examples().items():
        sections.append(f"## {title}")
        if messages[0]["content"] == prompts.PASS1_CONFIRM:
            settings = ", ".join(f"{k}={v}" for k, v in az.CONFIRM_SETTINGS.items())
            sections.append(f"Generation settings (outside the messages) `{settings}`")
        for m in messages:
            sections.append(f"**{m['role']}**\n\n````text\n{m['content']}\n````")
    return "\n\n".join(sections)+"\n"


if __name__ == "__main__":
    atomic_text(Path(__file__).with_name("rendered_prompts_v42.md"), render())
