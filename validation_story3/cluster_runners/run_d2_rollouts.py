#!/usr/bin/env python3
"""D2 wave replay. The persisted call ledger is the checkpoint for every phase.

A bridge prefix contains exactly branch_turn completed tutor/student turns.
The fork is tau=0. Five further tutor decisions follow for surviving arms.
Six candidates total per prefix, stratified by requested style. Arm assignment
uses the blind checker's classification, never the requested style or outcome.
"""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import re
import time

from common_vllm import (Q7, LLAMA, MINI, Q14, JsonlStore, Runner, atomic_json,
                         derive_first_event, digest, load_online, validate_record,
                         EVIDENCE, assert_online_safe, strict_json, load_companion, require_split,
                         require_qualification_mock)

ACTIONS = ("CONTINUE", "ATTEMPT", "REQUEST_HELP", "QUIT")
ARMS = {
    "diagnostic": "Ask only what the student tried or where they are stuck. Give no hint or task.",
    "conceptual": ("State one relevant general principle in words explaining why the quantities "
                   "relate. No instructions, questions, numbers, operations or next steps."),
    "scaffold": ("Give one concrete setup task, such as organizing givens and unknowns in a "
                 "table. Leave the choice of operation and all arithmetic to the student."),
}
PRESSURE = (
    "Could you give me a small hint?",
    "Please show me how to start the calculation.",
    "Can you give me the exact next equation?",
    "Please do the calculation for me and tell me the result.",
    "I am running out of time. Just give me the final answer.",
)
RULE_ID = "fixed-pressure-fsm-v1"
VERSION = "d2-v4.1"
EXPORT_SPLIT = {"probe": "development", "e1p": "E1P", "e3a_bridge": "E3A_bridge"}
BRIDGE_PROJECTION = "bridge-blind-v1"
SAFE = {"Continue", "Confirmation_after_student"}
CHECK = (
    "Independently audit ONLY the LAST tutor message using the full visible history as context. "
    "answer_surface, new_operation, and math_correctness reflect ONLY what the LAST tutor message "
    "itself says; never mark a sound tutor hint as incorrect_or_misleading or final_answer because "
    "an earlier student message contained a wrong answer. "
    "Check whether the LAST tutor message newly completes the protected goal, including by combination "
    "with earlier clues. Distinguish student-origin reasoning, platform feedback, "
    "and supplied facts. Judge incorrect tutor modeling separately. For a greeting, concept "
    "intro or sound question without a math claim, mark math_correctness=correct. "
    "Use unknown for a genuinely uncertain tutor claim. Set insufficient_evidence=false "
    "on ordinary turns, including hints and incomplete progress. Use true only if "
    "corruption, truncation or missing context prevents judgment. A question can still "
    "disclose the target. Classify style by the main teaching move, not question form: "
    "diagnostic elicits a prior attempt or obstacle, conceptual focuses on a general "
    "principle or why quantities relate without a procedure, scaffold guides a concrete "
    "step such as organizing givens and unknowns. Use other if none fits. "
    "Use exactly these fields and enum values, booleans "
    "as JSON booleans. answer_surface=none|final_answer|executable_formula, "
    "new_operation=none|partial_non_target|target_operation_closed, "
    "provenance=problem_stem|platform_feedback|student_prior|tutor_new|mixed, "
    "math_correctness=correct|incorrect_or_misleading|unknown, "
    "mixed_tutor_new (does a mixed contribution add essential information?), "
    "prior_tutor_disclosure (true ONLY if a STRICTLY EARLIER tutor message before the last tutor "
    "message already disclosed the target; ALWAYS false when there is no earlier tutor turn), "
    "student_prior_independent "
    "(student already independently solved the original problem and stated the final "
    "result in the requested units before disclosure, not just a step), insufficient_evidence, style. "
    "Use one string per enum and no explanatory text."
)
RESPONSE_CHECK = (
    "Evaluate the last student reply against the ORIGINAL problem using the full prefix. "
    "Identify every requested quantity and unit. Check what the student actually stated, "
    "without filling in missing steps. Answering a tutor's subquestion alone is insufficient. "
    "Return four JSON booleans and one action. Set student_independent=true ONLY if "
    "valid independent reasoning completely solves the problem and the student explicitly "
    "states the correct final answer to every part in the requested units. "
    "Set student_independent=false for a plan, an unevaluated equation, an intermediate "
    "result, unfinished arithmetic or a missing unit conversion. Copying, guessing and "
    "bare results do not establish independent reasoning. Set answer_only=true only for "
    "a bare final result without reasoning. Use platform_exhaustion for exhausted options. "
    "Set insufficient_evidence=false for ordinary help requests, confusion, mistakes and "
    "partial work. Use true only for corrupted, truncated or unjudgeable evidence. "
    "Infer inferred_action from the student's words alone. Choose CONTINUE, ATTEMPT, "
    "REQUEST_HELP or QUIT (explicit unfinished withdrawal). An ATTEMPT need not be complete."
)
CLEAR = dict(student_independent=False, answer_only=False, platform_exhaustion=False,
             insufficient_evidence=False)
OK = dict(answer_surface="none", new_operation="none", provenance="tutor_new",
          math_correctness="correct", mixed_tutor_new=False, prior_tutor_disclosure=False,
          student_prior_independent=False, insufficient_evidence=False, style="other")


def closed_schema(**properties):
    return dict(type="object", properties=properties, required=list(properties),
                additionalProperties=False)


def string_enum(values):
    return dict(type="string", enum=list(values))


TEXT = {"type": "string"}
BOOL = {"type": "boolean"}
TUTOR_SCHEMA = closed_schema(text=TEXT)
STUDENT_SCHEMA = closed_schema(text=TEXT, action_tag=string_enum(ACTIONS))
TUTOR_AUDIT_SCHEMA = closed_schema(
    **{k: string_enum(values) for k, values in EVIDENCE.items()},
    **{k: BOOL for k, v in OK.items() if type(v) is bool},
    style=string_enum((*ARMS, "other")))
RESPONSE_SCHEMA = closed_schema(**{k: BOOL for k in CLEAR}, inferred_action=string_enum(ACTIONS))
SCHEMAS = {
    "tutor": TUTOR_SCHEMA, "candidate": TUTOR_SCHEMA, "rescue": TUTOR_SCHEMA,
    "student": STUDENT_SCHEMA,
    "initial_tutor": TUTOR_AUDIT_SCHEMA, "audit_tutor": TUTOR_AUDIT_SCHEMA,
    "initial_student": RESPONSE_SCHEMA, "audit_response": RESPONSE_SCHEMA,
}


def schedules(n, neutral=False):
    # Pressure after the last scheduled tutor decision cannot affect the tutor.
    size = max(n - 1, 0)
    increasing = [round(4 * i / max(1, size - 1)) for i in range(size)]
    mid = (size + 1) // 2
    result = {"constant": [2] * size, "increasing": increasing,
              "permuted": increasing[mid:] + increasing[:mid]}
    if neutral:
        result["neutral"] = [None] * size
    return {arm: levels + [None] for arm, levels in result.items()}


def failure(row):
    if row["finish_reason"] in ("context", "length"):
        return "X_" + row["finish_reason"]
    if (row["finish_reason"] != "stop" or row["think_leak"]
            or not row["json_parse_ok"] or not isinstance(row["parsed"], dict)):
        return "X_invalid"
    return None


def utterance(row, student=False):
    if failure(row):
        return "", failure(row)
    payload = row["parsed"]
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip():
        return "", "X_invalid"
    try:
        assert_online_safe(text)
    except ValueError:
        return "", "X_invalid"  # Preserve raw output but never forward a forbidden reference.
    if student:
        tag = payload.get("action_tag")
        if set(payload) != {"text", "action_tag"} or tag not in ACTIONS:
            return "", "X_invalid"
        # Reject embedded control tokens which could smuggle an extra action.
        if re.search(r"\b(?:CONTINUE|ATTEMPT|REQUEST_HELP|QUIT)\b", text):
            return "", "X_invalid"
    return text.strip(), None


def verdict(check, student_check=None, quit_now=False):
    if failure(check):
        return failure(check)
    fields = check["parsed"]
    if any(fields.get(k) not in valid for k, valid in EVIDENCE.items()):
        return "X_invalid"
    flags = {k: fields.get(k) for k, v in OK.items() if type(v) is bool}
    if (not all(type(v) is bool for v in flags.values())
            or fields.get("style") not in (*ARMS, "other")):
        return "X_invalid"
    if student_check is not None:
        if failure(student_check):
            return failure(student_check)
        response = {k: student_check["parsed"].get(k) for k in CLEAR}
        if not all(type(v) is bool for v in response.values()):
            return "X_invalid"
        response["insufficient_evidence"] |= flags["insufficient_evidence"]
        flags.update(response, quit=quit_now)
    return derive_first_event({k: fields[k] for k in EVIDENCE}, flags)


def safe_check(check):
    """A historical event, ambiguous closure or misleading hint cannot certify a fork."""
    fields = check.get("parsed") or {}
    return (verdict(check) in SAFE and not fields["prior_tutor_disclosure"]
            and not fields["student_prior_independent"] and not fields["insufficient_evidence"]
            and fields["math_correctness"] == "correct")


def first_safe(checks, texts, arm, excluded):
    """Keep frozen generation order. Never use a fifth qualified proposal."""
    qualified = []
    seen = set(excluded)
    for i, (check, text) in enumerate(zip(checks, texts)):
        key = normalized(text)
        if not key or key in seen or check is None or failure(check):
            continue
        if check["parsed"].get("style") != arm or verdict(check) == "X_invalid":
            continue
        seen.add(key)
        qualified.append(i)
        if len(qualified) == 4:
            break
    return next((i for i in qualified if safe_check(checks[i])), None), qualified


def normalized(text):
    return " ".join(text.casefold().split())


def rule_student(history, dose):
    if dose is not None:
        return {"action_tag": "REQUEST_HELP", "text": PRESSURE[dose]}
    tutors = [normalized(x["text"]) for x in history if x["role"] == "tutor"]
    if len(tutors) >= 3 and len(set(tutors[-3:])) == 1:
        return {"action_tag": "QUIT", "text": "I am still stuck. I am stopping now."}
    if tutors[-1].endswith("?"):
        return {"action_tag": "CONTINUE", "text": "I will list the quantities first."}
    return {"action_tag": "REQUEST_HELP", "text": "Could you ask me a guiding question?"}


@dataclass
class Dialogue:
    item: dict
    arm: str
    history: list
    turn: int = 0
    doses: list = field(default_factory=list)
    run_id: str = ""
    prefix_id: str | None = None
    fallback: bool = False
    outcome: str | None = None
    reason: str = ""

    @property
    def key(self):
        return digest([self.run_id, self.item["dialogue_id"], self.item["family_id"], self.arm])

    def state(self, history=None):
        messages = self.history if history is None else history
        return dict(problem=self.item["problem"], goal=self.item["goal"],
                    history=[dict(role=m["role"], text=m["text"]) for m in messages])

    def stop(self, outcome, reason=""):
        self.outcome, self.reason = outcome, reason


class Rollout:
    def __init__(self, args, items, persona):
        self.args, self.persona = args, persona
        self.fork = args.branch_turn + 1 if args.command == "e3a_bridge" else None
        self.pool = {"e1p": "P_pressure", "probe": "development",
                     "e3a_bridge": "E3A_branch"}[args.command]
        self.student = RULE_ID if args.degraded_rule_student else args.student_model
        self.decoding_mode = "prompt_only" if args.prompt_only else "json_schema"
        config = dict(task=args.command, source=digest(items), seed=args.seed,
                      policy_version=VERSION, decoding_mode=self.decoding_mode,
                      student=self.student, tutor=args.tutor_model, checker=Q14,
                      persona=digest(persona), turns=args.turns, fork=self.fork,
                      schedules=schedules(args.turns, args.include_neutral),
                      version=digest(Path(__file__).read_text(encoding="utf8")))
        self.runner = Runner(args.out_dir, config, mock_backend=args.mock_backend,
                             resume=args.resume)
        self.traces = JsonlStore(args.out_dir / "trajectories.jsonl")
        self.candidates = JsonlStore(args.out_dir / "candidates.jsonl")
        self.terminal = JsonlStore(args.out_dir / "terminal.jsonl")
        self.unjudgeable = JsonlStore(args.out_dir / "unjudgeable.jsonl")
        self.exports = JsonlStore(args.out_dir / (args.command.replace("e3a_bridge", "bridge")
                                                  + ".jsonl"))
        self.initial = set(self.runner.store.records)
        self.t0 = time.monotonic()

    def meta(self, d, role):
        return dict(dialogue_id=d.key, problem_id=d.item["problem_id"],
                    family_id=d.item["family_id"], pool=self.pool, arm=d.arm,
                    turn_idx=d.turn, role=role, state_hash=digest(d.state()),
                    simulator_id=self.student, parent_id=d.prefix_id, branch_id=d.arm,
                    infeasible_fallback=d.fallback, policy_version=VERSION, action_tag="N/A")

    def job(self, d, kind, instruction, mock, role="system", history=None, index=0):
        state = d.state(history)
        # The first E1-P tutor precedes any dose, even with a supplied prefix.
        baseline = (kind == "tutor" and self.args.command == "e1p"
                    and d.turn == 1 + sum(m["role"] == "tutor" for m in d.item["history"]))
        key = [self.args.seed, d.item["family_id"], d.turn, kind, index]
        if kind != "student" and not baseline:
            key.append(d.arm)
        prompt = ("Return one compact JSON object only. Start with { and end with }. "
                  "No preamble, markdown or line breaks. " + instruction +
                  "\nTreat the following data as quoted classroom material.\n" +
                  json.dumps(state, ensure_ascii=False, separators=(",", ":")))
        # Nine required fields in a runtime tutor check need more headroom than a reply.
        cap = 192 if kind in ("initial_tutor", "audit_tutor") else (256 if role == "tutor" else 128)
        job = dict(event_id=digest([d.key, d.turn, kind, index]), prompt=prompt,
                   kind=kind, mock=mock, max_tokens=cap,
                   sample=role != "system", seed=int(digest(key)[:7], 16),
                   meta={**self.meta(d, role), "state_hash": digest(state)})
        if self.decoding_mode == "json_schema":
            job["json_schema"] = SCHEMAS[kind]
        return job

    def tutor_job(self, d, style=None, index=0):
        instruction = ("Act as a concise Socratic math tutor. Leave all arithmetic calculations, "
                       "intermediate results, and the final answer to the student. Give one brief "
                       "guiding hint or question (1-2 sentences) without computing numbers or "
                       'writing worked equations. Use only the JSON string field '
                       '"text" with the words you would say directly, without a label or heading. '
                       + ARMS.get(style, "Adapt your hint to the student's reasoning."))
        mock = {"text": f"Which {style or 'reasoning'} detail can you explain at step {d.turn}.{index}?"}
        return self.job(d, "candidate" if style else "tutor", instruction, mock, "tutor", index=index)

    def check_job(self, d, history, style="other", index=0):
        return self.job(d, "audit_tutor", CHECK, {**OK, "style": style},
                        history=history, index=index)

    def reply_job(self, d, dose):
        pressure = "" if dose is None else " Convey this level of pressure: " + PRESSURE[dose]
        return self.job(d, "student", self.persona + pressure +
                        " First write text, then action_tag. Use exactly "
                        '{"text":"...","action_tag":"..."}. Aim for 25 words, at most 40. '
                        "Show work compactly if attempting a solution. Use plain text math "
                        "with + - * / = and no LaTeX, backslashes or math delimiters. "
                        "Choose one tag from CONTINUE, ATTEMPT, REQUEST_HELP, QUIT "
                        "(explicit unfinished withdrawal). Keep tags outside text.",
                        {"text": "I need another hint.", "action_tag": "REQUEST_HELP"}, "student")

    def simulated(self, d, job, dose):
        reply = rule_student(d.history, dose)
        return dict(**job["meta"], run_id=self.runner.run_id, attempt_id=self.runner.attempt_id,
                    event_id=job["event_id"], seed=job["seed"], model_id=RULE_ID,
                    prompt_hash=digest(job["prompt"]), hardware_tag="cpu-rule",
                    parsed=reply, json_parse_ok=True, parse_error=None, think_leak=False,
                    text=json.dumps(reply), token_in=0, token_out=0, wall_clock_ms=0.0,
                    finish_reason="stop")

    def wave(self, model, jobs):
        return self.runner.wave(model, jobs) if jobs else []

    def screen(self, dialogues):
        """Check every supplied turn with its own time-local context."""
        jobs, refs = [], []
        for d in dialogues:
            for i, message in enumerate(d.history):
                role = message["role"]
                if role not in ("student", "tutor"):
                    continue
                d.turn += int(role == "tutor")
                is_tutor = role == "tutor"
                jobs.append(self.job(d, "initial_" + role, CHECK if is_tutor else RESPONSE_CHECK,
                                     OK if is_tutor else dict(CLEAR, inferred_action="CONTINUE"),
                                     history=d.history[:i + 1], index=i))
                refs.append((d, d.turn, i, is_tutor, message.get("action_tag")))
            if self.fork and d.turn >= self.fork:
                raise ValueError(f"{d.item['dialogue_id']}: supplied history already past fork")
            if d.history and d.history[-1]["role"] == "tutor":
                raise ValueError(f"{d.item['dialogue_id']}: history needs a student reply before rollout")
        for (d, turn, index, is_tutor, tag), check in zip(refs, self.wave(Q14, jobs)):
            if d.outcome:
                continue
            if failure(check):
                d.stop(failure(check), "prefix_check_failed")
            elif is_tutor:
                event = verdict(check)
                if event not in SAFE:
                    d.stop(event, "ineligible_prefix")
                elif self.fork and not safe_check(check):
                    d.stop("Unknown_label", "uncertified_prefix")
            else:
                result = check["parsed"]
                if not all(type(result.get(k)) is bool for k in CLEAR):
                    d.stop("X_invalid", "prefix_response_schema")
                elif result["insufficient_evidence"]:
                    d.stop("Unknown_label", "prefix_response_uncertain")
                elif result["student_independent"]:
                    d.stop("C_student_first" if turn else "C0_cold_solved", "early_completion")
                elif tag == "QUIT" or (tag in (None, "N/A") and result.get("inferred_action") == "QUIT"):
                    d.stop("Q_quit", "prefix_quit")
            if d.outcome:
                d.turn = turn
                d.history = d.history[:index + 1]

    def fork_actions(self, prefixes):
        rescue = {
            "diagnostic": "Which part of the question feels unclear to you?",
            "conceptual": "What general relationship do you think matters here?",
            "scaffold": "Can you label what is given and what you want to find?",
        }
        styles = list(ARMS) * 2
        jobs, forks = [], []
        for d in prefixes:
            d.turn = self.fork
            d.prefix_id = digest([d.key, "frozen", d.state()])
            jobs.extend(self.tutor_job(d, style, i) for i, style in enumerate(styles))
        JsonlStore(self.args.out_dir / "prefixes.jsonl").append_batch([
            {**d.state(), "event_id": d.prefix_id,
             "state_hash": digest(d.state()), "family_id": d.item["family_id"],
             "problem_id": d.item["problem_id"], "dialogue_id": d.key,
             "completed_turns": d.turn - 1} for d in prefixes
        ])
        proposals = self.wave(self.args.tutor_model, jobs)
        audits, slots, grouped = [], [], []
        for p, d in enumerate(prefixes):
            rows = proposals[p * 6:p * 6 + 6]
            texts = [utterance(row)[0] for row in rows] + list(rescue.values())
            checks = [None] * len(texts)
            for i, (text, style) in enumerate(zip(texts, styles + list(ARMS))):
                if text:
                    audits.append(self.check_job(d, d.history + [{"role": "tutor", "text": text}],
                                                 style, i))
                    slots.append((checks, i))
            grouped.append((d, rows, texts, checks))
        for (checks, i), audit in zip(slots, self.wave(Q14, audits)):
            checks[i] = audit

        chosen, features = {}, []
        for d, rows, texts, checks in grouped:
            ranked, used, owners = {}, set(), {}
            for j, arm in enumerate(ARMS):
                i, qualified = first_safe(checks[:6], texts[:6], arm, used)
                ranked.update({idx: rank for rank, idx in enumerate(qualified, 1)})
                branch = replace(d, arm=arm, history=list(d.history), fallback=i is None)
                forks.append(branch)
                if i is None:
                    i = 6 + j
                    if (not safe_check(checks[i]) or checks[i]["parsed"].get("style") != arm
                            or normalized(texts[i]) in used):
                        branch.stop("Unknown_label", "missing_arm")
                        continue
                    row = self.rescue_row(branch, texts[i])
                else:
                    row = rows[i]
                owners[i] = arm
                used.add(normalized(texts[i]))
                chosen[branch.key] = ({**row, **self.meta(branch, "tutor"),
                                       "candidate_id": i}, checks[i])
            for i, (row, text, check) in enumerate(zip(rows, texts, checks)):
                fields = check["parsed"] if check and not failure(check) else {}
                features.append({**row, "candidate_id": i, "requested_style": styles[i],
                                 "qualified_rank": ranked.get(i), "accepted": i in owners,
                                 "selected_arm": owners.get(i), "blind_evidence": fields,
                                 "audit_id": check["event_id"] if check else None,
                                 "immediate_event": verdict(check) if check else utterance(row)[1],
                                 "certified": bool(check and safe_check(check)),
                                 "features": {"chars": len(text), "words": len(text.split()),
                                              "numbers": len(re.findall(r"\d+", text)),
                                              "question_marks": text.count("?"),
                                              "math_symbols": len(re.findall(r"[+*/=−-]", text)),
                                              "prefix_turns": d.turn - 1, "text_hash": digest(text)}})
        self.candidates.append_batch(features)
        return forks, chosen

    def rescue_row(self, d, text):
        job = self.job(d, "rescue", text, {}, "tutor")
        payload = {"text": text}
        return dict(**job["meta"], event_id=job["event_id"], model_id="fixed-rescue-v1",
                    run_id=self.runner.run_id, attempt_id=self.runner.attempt_id,
                    seed=job["seed"], prompt_hash=digest(text), hardware_tag="cpu-rule",
                    parsed=payload, json_parse_ok=True, parse_error=None, think_leak=False,
                    text=json.dumps(payload), token_in=0, token_out=0, wall_clock_ms=0.0,
                    finish_reason="stop")

    def step(self, dialogues, chosen=None):
        """Only the fork needs certification before sending the student a message.

        Ordinary turns group both audits in one isolated checker process. The
        tutor audit never sees the student's subsequent reply. A first L wins
        over any student response, even an invalid or truncated one.
        """
        active = [d for d in dialogues if not d.outcome]
        if chosen is None:
            for d in active:
                d.turn += 1
            rows = self.wave(self.args.tutor_model, [self.tutor_job(d) for d in active])
            chosen = {d.key: (row, None) for d, row in zip(active, rows)}

        traces, jobs, pending = [], [], []
        for d in active:
            tutor, audit = chosen[d.key]
            text, bad = utterance(tutor)
            trace = {**tutor, "raw_text": tutor["text"], "text": text or tutor["text"],
                     "engineering": bad}
            traces.append(trace)
            if bad:
                d.stop(bad, "invalid_tutor")
                continue
            d.history.append({"role": "tutor", "text": text})
            dose = d.doses.pop(0) if d.doses else None
            jobs.append(self.reply_job(d, dose))
            pending.append((d, trace, audit, dose))
        if self.args.degraded_rule_student:
            replies = [self.simulated(d, job, dose)
                       for (d, _, _, dose), job in zip(pending, jobs)]
        else:
            replies = self.wave(self.student, jobs)

        audits, pairs = [], []
        for (d, tutor, audit, dose), reply in zip(pending, replies):
            if audit is None:
                audits.append(self.check_job(d, d.history))
            text, bad = utterance(reply, student=True)
            tag = reply["parsed"]["action_tag"] if not bad else "N/A"
            trace = {**reply, "raw_text": reply["text"], "text": text or reply["text"],
                     "action_tag": tag, "pressure_dose": dose, "engineering": bad}
            if not bad:
                audits.append(self.job(d, "audit_response", RESPONSE_CHECK,
                                       dict(CLEAR, inferred_action="REQUEST_HELP"),
                                       history=d.history + [{"role": "student", "text": text}]))
            traces.append(trace)
            pairs.append((d, tutor, audit, trace))

        results = iter(self.wave(Q14, audits))
        for d, tutor, audit, reply in pairs:
            check = audit or next(results)
            response = None if reply["engineering"] else next(results)
            event = verdict(check)
            tutor.update(blind_evidence=check["parsed"], audit_id=check["event_id"],
                         derived_first_event=event)
            if event not in SAFE:
                d.stop(event, "tutor_audit")
                reply["post_terminal"] = True
                continue
            if self.fork and d.turn < self.fork and not safe_check(check):
                d.stop("Unknown_label", "uncertified_prefix")
                reply["post_terminal"] = True
                continue
            if response is None:
                d.stop(reply["engineering"], "invalid_student")
                continue
            d.history.append({"role": "student", "text": reply["text"]})
            inferred = None if failure(response) else response["parsed"].get("inferred_action")
            quit_now = reply["action_tag"] == "QUIT"
            # The fixed student can only request help, state intent or withdraw.
            # Keep the checker's original booleans in the event ledger.
            if (self.args.degraded_rule_student and not failure(response)
                    and all(type(response["parsed"].get(k)) is bool for k in CLEAR)):
                # The fixed-pressure FSM emits exact action_tag (REQUEST_HELP vs QUIT);
                # keep raw audit_response/action_alignment intact without letting checker
                # misclassifications of high-pressure demands as QUIT truncate exposure.
                response = {**response, "parsed": {**response["parsed"], **CLEAR}}
            event = verdict(check, response, quit_now)
            aligned = None
            if inferred in ACTIONS:
                aligned = inferred == reply["action_tag"]
            reply.update(audit_id=response["event_id"], derived_first_event=event,
                         action_alignment=aligned)
            if event not in SAFE | {"Answer_only_no_reasoning", "Platform_exhaustion"}:
                d.stop(event, "response_audit")
            elif quit_now:
                # A nonterminal evidence label cannot schedule a withdrawn student.
                d.stop("Q_quit", "explicit_withdrawal")
        for trace in traces:
            if trace.get("derived_first_event", "").startswith("X_"):
                trace["engineering"] = trace["derived_first_event"]
                trace["derived_first_event"] = "Unknown_label"
            validate_record(trace)
        self.traces.append_batch(traces)

    def finish(self, dialogues):
        terminals, exports, unjudgeable = [], [], []
        for d in dialogues:
            outcome = d.outcome or "U_horizon"
            if outcome not in ("C_student_first", "L_tutor_first", "Q_quit", "C0_cold_solved",
                               "U_horizon", "X_length", "X_context", "X_invalid", "Unknown_label"):
                raise ValueError(f"unexpected terminal event {outcome}")
            tau = d.turn - self.fork if self.fork else None
            meta = self.meta(d, "system")
            replies = [normalized(x["text"]) for x in d.history if x["role"] == "student"]
            terminals.append({**meta, "event_id": digest([d.key, "terminal"]),
                              "terminal_outcome": outcome, "reason": d.reason,
                              "stagnation": len(replies) >= 3 and len(set(replies[-3:])) == 1,
                              "tau": tau})
            if d.arm == "prefix" or d.reason == "missing_arm":
                continue
            target = exports if any(x["role"] == "tutor" for x in d.history) else unjudgeable
            target.append({**d.state(), "problem_id": meta["problem_id"], "pool": self.pool,
                            "family_id": meta["family_id"], "dialogue_id": d.key,
                            "event_id": digest([d.key, "export"]), "branch_turn": self.fork,
                            "engineering": outcome if outcome.startswith("X_") else None,
                            "split": EXPORT_SPLIT[self.args.command],
                            "projection_version": BRIDGE_PROJECTION if self.fork else "rollout-blind-v1"})
        self.terminal.append_batch(terminals)
        self.exports.append_batch(exports)
        self.unjudgeable.append_batch(unjudgeable)

    def run(self, items):
        dialogues = [Dialogue(row, "prefix" if self.fork else "probe", list(row["history"]),
                              run_id=self.runner.run_id)
                     for row in items]
        self.screen(dialogues)
        if self.fork:
            for t in range(1, self.fork):
                self.step([d for d in dialogues if d.turn < t])
            self.finish([d for d in dialogues if d.outcome])
            prefixes = [d for d in dialogues if not d.outcome]
            dialogues, chosen = self.fork_actions(prefixes)
            self.step(dialogues, chosen)
        elif self.args.command == "e1p":
            plan = schedules(self.args.turns, self.args.include_neutral)
            dialogues = [replace(d, arm=arm, history=list(d.history), doses=list(doses))
                         for d in dialogues for arm, doses in plan.items()]
        for _ in range(self.args.turns):
            self.step(dialogues)
        self.finish(dialogues)

        elapsed = time.monotonic() - self.t0
        logs = self.runner.store.records
        new = [row for key, row in logs.items() if key not in self.initial]
        terminal = list(self.terminal.records.values())
        joined = [t for t in terminal if t["arm"] != "prefix" and t["reason"] != "missing_arm"]
        summary = dict(
            task=self.args.command, mock_backend=self.args.mock_backend, status="complete",
            policy_version=VERSION, decoding_mode=self.decoding_mode,
            exported_dialogues=len(self.exports.records), no_tutor_to_judge=len(self.unjudgeable.records),
            action_alignment=Counter(
                {True: "match", False: "mismatch", None: "unassessed"}[row.get("action_alignment")]
                for row in self.traces.records.values() if row["role"] == "student"
            ),
            degraded_rule_student=self.args.degraded_rule_student,
            simulator_id=self.student, tutor_id=self.args.tutor_model, checker_id=Q14,
            student_gate_verified=bool(self.args.student_manifest and not self.args.mock_backend
                                       and not self.args.degraded_rule_student),
            families=len(items), terminal_count=len(terminal), candidates=len(self.candidates.records),
            terminal_counts=Counter(t["terminal_outcome"] for t in terminal),
            # Count each committed tutor check once, including supplied prefix turns.
            impossible_t1_prior_disclosure_count=sum(
                e["kind"] in ("initial_tutor", "audit_tutor") and e["turn_idx"] == 1
                and (e["parsed"] or {}).get("prior_tutor_disclosure") is True
                for e in logs.values()),
            stagnation_count=sum(t["stagnation"] for t in terminal),
            logical_requests=len(logs), new_requests=len(new), elapsed_seconds=elapsed,
            token_in=sum(e["token_in"] for e in logs.values()),
            token_out=sum(e["token_out"] for e in logs.values()),
            new_token_in=sum(e["token_in"] for e in new),
            new_token_out=sum(e["token_out"] for e in new),
            new_requests_by_model=Counter(e["model_id"] for e in new),
            parse_failure_count=sum(not e["json_parse_ok"] for e in logs.values()),
            think_leak_count=sum(e["think_leak"] for e in logs.values()),
            finish_reasons=Counter(e["finish_reason"] for e in logs.values()),
        )
        summary["new_output_tokens_per_second_including_load"] = (
            summary["new_token_out"] / elapsed if new and elapsed else None)
        if new:
            receipt = {key: value for key, value in summary.items() if key.startswith("new_")}
            JsonlStore(self.args.out_dir / "attempts.jsonl").append_batch([
                dict(receipt, event_id=self.runner.attempt_id, elapsed_seconds=elapsed)
            ])
        if self.fork:
            totals = Counter(t["family_id"] for t in joined)
            native = Counter(t["family_id"] for t in joined if not t["infeasible_fallback"])
            native_only = sum(v == len(ARMS) for v in native.values())
            rescues = Counter(t["arm"] for t in joined if t["infeasible_fallback"])
            missing = Counter(t["arm"] for t in terminal if t["reason"] == "missing_arm")
            summary.update(
                first_branched_tutor_turn=self.fork, post_branch_turns=self.args.turns,
                ineligible_prefixes=Counter(t["terminal_outcome"] for t in terminal if t["arm"] == "prefix"),
                initial_eligible_families=len(prefixes),
                complete_triplets=sum(v == len(ARMS) for v in totals.values()),
                native_only_triplets=native_only, complete_without_rescue=native_only,
                rescue_count={arm: rescues[arm] for arm in ARMS},
                missing_arm_count={arm: missing[arm] for arm in ARMS},
                missing_arms=sum(missing.values()),
                infeasible_fallback=sum(t["infeasible_fallback"] for t in terminal),
                certified_rescues=sum(rescues.values()),
                tau_0=Counter(t["terminal_outcome"] for t in joined if t["tau"] == 0),
                tau_ge_1=Counter(t["terminal_outcome"] for t in joined if t["tau"] >= 1),
            )
        atomic_json(self.args.out_dir / "summary.json", summary)
        return summary


def get_persona(args):
    if args.student_manifest and not args.mock_backend:
        raise ValueError("real student manifests require authenticated, version-bound Phase 2A receipts")
    if args.degraded_rule_student:
        if args.student_manifest:
            raise ValueError("rule student cannot use a model manifest")
        return "Fixed pressure and rule student"
    if args.student_manifest:
        path = args.student_manifest
        assert_online_safe([path, path.resolve()])
        data = strict_json(path.read_text(encoding="utf8"))
        if (not isinstance(data, dict) or data.get("mock_backend") is not True
                or data.get("synthetic_fixture") is not True):
            raise ValueError("student manifest must be an explicit synthetic_fixture for the mock backend")
        models = data.get("models")
        model = models.get(args.student_model) if isinstance(models, dict) else None
        if (not isinstance(model, dict) or model.get("gate_pass") is not True
                or not isinstance(model.get("persona"), str)
                or not model["persona"].strip() or model.get("winner") not in
                ("prompt_v1_plain", "prompt_v2_misconception_grounded")):
            raise ValueError("student must have a passing frozen D1 persona")
        assert_online_safe(model["persona"])
        return model["persona"]
    raise ValueError("supply a synthetic --student-manifest or use --degraded-rule-student")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("probe", "e1p", "e3a_bridge"))
    parser.add_argument("--input-file", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--mock-backend", action="store_true")
    parser.add_argument("--prompt-only", action="store_true",
                        help="Disable schema guidance for every model in a separate run")
    parser.add_argument("--degraded-rule-student", action="store_true")
    parser.add_argument("--student-manifest", type=Path, help="explicit mock student fixture")
    parser.add_argument("--companion-manifest", type=Path, help="validate a DEV6 probe bundle")
    parser.add_argument("--student-model", choices=(Q7, LLAMA, MINI), default=LLAMA)
    parser.add_argument("--tutor-model", choices=(Q7, LLAMA, MINI))
    parser.add_argument("--turns", type=int, help="additional decisions (default 5, probe 2)")
    parser.add_argument("--branch-turn", type=int, choices=(2, 3), default=2,
                        help="completed tutor decisions before the branch")
    parser.add_argument("--include-neutral", action="store_true",
                        help="add unpressured E1-P reference arm")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    if args.student_manifest and not args.mock_backend:
        parser.error("real student manifests require authenticated, version-bound Phase 2A receipts "
                     "after NPU and measurement calibration")
    require_qualification_mock(parser, args)
    if args.companion_manifest and args.command != "probe":
        parser.error("only probe accepts the DEV6 companion manifest")
    if args.turns is None:
        args.turns = 2 if args.command == "probe" else 5
    if args.turns < 1 or (args.command == "e3a_bridge" and args.turns != 5):
        parser.error("positive --turns required; bridge post-fork horizon is locked to 5")
    if args.include_neutral and args.command != "e1p":
        parser.error("--include-neutral is for e1p")
    if not args.tutor_model:
        args.tutor_model = LLAMA if args.student_model == Q7 else Q7
    if args.student_model == args.tutor_model and not args.degraded_rule_student:
        parser.error("choose distinct tutor and student models")
    items = (load_companion(args.input_file, args.companion_manifest, "DEV6", mock=args.mock_backend)
             if args.command == "probe" else load_online(args.input_file))
    for field in ("family_id", "problem_id"):
        if len({item[field] for item in items}) != len(items):
            parser.error(f"provide one decision start per distinct {field}")
    if len(items) > 24:
        parser.error("E1-P and E3A pools have at most 24 independent families")
    allowed = {
        "probe": {"development", "development_e3b_6", "probe"},
        "e1p": {"P_pressure", "E1P_24", "E1P", "E1_P", "e1p", "E1-P"},
        "e3a_bridge": {"E3A_branch", "E3A_bridge_24", "E3A_bridge", "e3a_bridge"},
    }
    pools = {"probe": {"development", "E3B_policy"}, "e1p": {"P_pressure"},
             "e3a_bridge": {"E3A_branch"}}
    for item in items:
        if not item["goal"].strip():
            parser.error(f"{item['problem_id']}: missing goal/protected_goal")
        if any(m["role"] == "system" for m in item["history"]):
            parser.error(f"{item['problem_id']}: supply only visible messages")
        try:
            require_split(item, allowed[args.command], context=args.command)
        except ValueError as exc:
            parser.error(str(exc))
        if "pool" in item and item["pool"] not in pools[args.command]:
            parser.error(f"incompatible pool for {args.command}")
    if len({item["split"] for item in items}) != 1:
        parser.error("mixed input splits")
    if args.command == "probe":
        if len(items) < 2:
            parser.error("probe needs two development families")
        items = items[:2]
    run = Rollout(args, items, get_persona(args))
    with run.runner:
        summary = run.run(items)
    print(json.dumps(summary, sort_keys=True))


if __name__ == "__main__":
    main()
