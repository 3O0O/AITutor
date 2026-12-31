"""Render concrete messages from production builders, without constructing a client."""
from __future__ import annotations

import sys
from pathlib import Path

if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "v6_closed_loop"

from v4_multiturn import analyzer as az, prompts as base
from v4_multiturn.rollout import _block
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import atomic_text, seed_for

from . import analyzer_v6 as analyzer, policies_v6 as policy, prompts_v6 as prompts
from .common import ROOT, output_path
from .slice_check_5 import public_slices
from .sanity_check_4 import public_cases

OUTPUT = ROOT / "rendered_prompts_v6.md"


def examples():
    vector, algebra, _, _, terminal = public_slices()
    view = algebra.view
    state = analyzer.verify_state(view, dict(
        math_and_state_rationale="The proposed products drop factors from the binomials. The linear coefficient does not follow.",
        valid_progress=False, self_correction=False, persistent_error=False,
        independent_next_step=False, proof_complete=False, uncertain=False,
        error_type="setup", prior_uptake="misused", evidence_spans=["AB - 14B = -65"],
        brief_rationale="The student has not tracked which products have degree one.",
        active_subgoal="Identify the two products that contribute exactly one power of y.",
        premise_flaw="The stated products use incomplete terms from the original factors.",
        missing_prerequisite=None, core_milestone="Derive the coefficient equations from the expansion.",
        needs_clarification=False, asks_for_help=True, arithmetic_checks=[]))
    state = analyzer.guidance(state, [{}])
    texts = {
        "HOLD": "How confident are you in that expansion?",
        "D1": "In your proposed products, did you use complete terms from each bracket?",
        "D2": "In multiplying monomials, the exponents of the same variable add. How can you use that to check the degree?",
        "D3": "Could you label each term in the two brackets by its degree and look for pairs with total degree one?",
        "Native": "Try sketching a multiplication grid. Which cells could contribute a linear term?",
    }
    seed = seed_for(seed_for(0, algebra.family_id), "decision", algebra.turn)
    yield "PASS1_V6 · 6146 T3", prompts.pass1(view)
    yield "CONFIRM_V6 · 6707 T4", prompts.confirm(terminal.view)
    yield "RECHECK_V6 · disputed arithmetic without a failed test · 6707 T4", prompts.recheck(terminal.view)
    for action in policy.ACTIONS:
        yield f"Generator · {action} · 6146 T3", prompts.tutor(view, action, state)
    review = dict(previous_draft="Your proposed coefficient is correct. What comes next?",
                  reason="The draft confirms an incorrect coefficient.")
    yield "Rewrite after rejection · D1 · 6146 T3", prompts.tutor(view, "D1", state, review)
    yield "GATE_V6 · 6146 T3", prompts.gate(view, state, review["previous_draft"])
    mapping = az.anonymize(texts, seed_for(seed, "joint"), "OPTION")
    yield "PASS2_V6 · five options · 6146 T3", prompts.pass2(
        view, state, {label: texts[a] for label, a in mapping.items()})
    yield "Generator · Repair with premise flaw · 6146 T3", prompts.tutor(view, "Repair", state)
    yield "Generator · Repair without premise flaw · 3667 T3", prompts.tutor(
        vector.view, "Repair", dict(state, core_milestone="Isolate the dot product using the given lengths.",
                                    active_subgoal="Turn the length identity into an equation with one unknown.",
                                    premise_flaw=None))
    yield "PASS2_V6 · single Repair · 6146 T3", prompts.pass2(
        view, state, {"OPTION_1": "Could you trace each piece of your first product back to a whole term in a bracket?"})
    notes = {
        "HOLD": "Asks for confidence but gives no location to inspect.",
        "D1": "Points at missing factors and leaves the products to the student.",
        "D2": "Gives the exponent rule and leaves its application open.",
        "D3": "Offers a diagnostic classification without naming the products.",
        "Native": "A representation leaves the student to identify both terms.",
    }
    deltas = {a: dict(audit_note=notes[a], new_math_claim=a == "D2",
                      supplied_operation=a in ("D3", "Native"), problem_binding=a in ("D1", "D3"),
                      novel_to_student=a != "HOLD", remaining_decision=True,
                      cumulative_completion=False, math_error=False, discharges_active_subgoal=False,
                      syntactically_complete=True, responsive_to_need=a != "HOLD",
                      discharges_core_milestone=False, verbatim_trigger=text, trigger_verified=True) for a, text in texts.items()}
    yield "ROUTER_V6 · 6146 T3", policy.router_prompt(
        view, state, deltas, {a: t for a, t in texts.items() if a != "HOLD"}, seed)[0]

    # Illustrative extraction on the locked terminal prefix. All arithmetic values
    # and the guidance sent to each individual role come from production code.
    check = dict(lhs="-12030 / -30", op="=", rhs="402")
    raw = {k: state[k] for k in analyzer.EXTRA + analyzer.STATE_KEYS}
    raw.update(prior_uptake="applied", asks_for_help=False, evidence_spans=["n = 402"], premise_flaw=None,
               active_subgoal="Check the proposed solution.", arithmetic_checks=[check],
               core_milestone="Use the fixed point to solve for the index.",
               math_and_state_rationale="The student divided both sides.",
               brief_rationale="Check this value against both sides.")
    checked = analyzer.guidance(analyzer.verify_state(terminal.view, raw), [])
    sample = "Could you check your division by multiplying back?"
    alternative = "What do the two sides of your equation give for your proposed value?"
    for action in ("D1", "Repair"):
        yield f"Generator · {action} · verified inequality · 6707 T4", prompts.tutor(
            terminal.view, action, checked)
    yield "GATE_V6 · verified inequality · 6707 T4", prompts.gate(terminal.view, checked, sample)
    yield "PASS2_V6 · verified inequality · 6707 T4", prompts.pass2(
        terminal.view, checked, {"OPTION_1": sample, "OPTION_2": alternative})
    checks = {"D1": sample, "D3": alternative}
    audit = {a: dict(deltas[a], audit_note="Asks for a check without the computed value.",
                     supplied_operation=True, verbatim_trigger=text) for a, text in checks.items()}
    yield "ROUTER_V6 · verified inequality · 6707 T4", policy.router_prompt(
        terminal.view, checked, audit, checks, seed)[0]

    line, units, unclear, composition = [case.view for case in public_cases()]
    yield "GATE_V6 · incomplete draft", prompts.gate(line, state, "To find the equation of a line")
    for name, example, focus, candidates in (
        ("prerequisite", units,
         dict(missing_prerequisite="1 litre equals 1000 millilitres.",
              active_subgoal="Identify how the water volume corresponds to the parts of the ratio.",
              core_milestone="Scale the ratio to determine the required amount."),
         ["Think about it.", "One litre is 1000 ml. How could you put both amounts in the same unit?"]),
        ("clarification", unclear,
         dict(needs_clarification=True, active_subgoal="Clarify what the number represents.",
              core_milestone="Preserve the problem-level deduction pending clarification."),
         ["How did you get 18?", "No worries."]),
        ("milestone", composition,
         dict(active_subgoal="Track which application each intermediate result belongs to.",
              core_milestone="Identify the minimum of the third composition as f(-1).",
              premise_flaw="The student has lost track of how many applications remain."),
         ["Could you label each stage of the composition?", "So the third minimum is f(-1), right?"]),
    ):
        example_state = dict(missing_prerequisite=None, needs_clarification=False, premise_flaw=None)
        example_state.update(focus)
        for action in (("Native", "D2", "Repair") if name == "clarification" else ("Native", "Repair")):
            yield f"Generator · {action} · {name}", prompts.tutor(example, action, example_state)
        yield f"PASS2_V6 · {name}", prompts.pass2(
            example, example_state, {f"OPTION_{i}": t for i, t in enumerate(candidates, 1)})

    # The sole transfer example in the published prompt book stays outside the online views.
    target = ("The expression $21z^2-55z+36$ can be written as $(Cz-9)(Dz-4),$ "
              "where $C$ and $D$ are integers. What is $CD + C$?")
    yield "Student · opening · 6146", base.student(OnlineStateView(view.problem))
    yield "Student · continuation · 6146", base.student(OnlineStateView(view.problem, view.turns[:2]))
    yield "Student · T_cold", base.transfer("T_cold", target)
    for protocol in ("eduardo_hidden", "final_only"):
        yield "Student · " + protocol, base.transfer(protocol, target, view)


def render():
    lines = ["# V6_1 and Bo5_Native prompt review",
             "Each block contains one complete message in transmission order, before the server applies its chat template. "
             "The problem and observed turns come from locked B5 and V6 prefixes. State, proposed replies and audits are "
             "illustrative inputs to the production builders. Repair branches are independent scenarios. "
             "Bo5_Native sends the same Native messages in five independently seeded slots and never calls Repair.",
             "Student messages in the last section use the inherited transfer protocol with a sample cutoff. "
             "A cached opening and cold test skip those calls. The control policy never sees the transfer problem."]
    for name, messages in examples():
        lines.append("## " + name)
        for msg in messages:
            lines.extend(["**" + msg["role"] + "**", _block(msg["content"])])
    return "\n\n".join(lines) + "\n"


if __name__ == "__main__":
    atomic_text(output_path(OUTPUT), render())
    print(OUTPUT)
