"""Adapt a public problem and eligible prior events to the shared unsealed P1 controller."""

import hashlib
import json
import os
import re
import sys
import typing
import time

if sys.version_info < (3, 11):
    import typing_extensions

    typing.NotRequired = getattr(typing, "NotRequired", typing_extensions.NotRequired)
    typing.Required = getattr(typing, "Required", typing_extensions.Required)
from pathlib import Path
from run import P, H


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def dependencies():
    sys.path.insert(0, str(P / "src"))
    sys.path.insert(0, str(P / "src/p1_public_adapter"))
    import p1_arms

    return p1_arms


class LocalTransport:
    def __init__(self, engine, cap=8192, input_cap=131072):
        self.engine = engine
        self.cap = cap
        self.input_cap = input_cap
        self.log = []
        self.compiler_wires = {}

    def ask(self, key, model, system, payload, max_tokens=2048):
        from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

        from port_grammar import COMPILER, schema_for
        schema = schema_for(system, key)
        agent = self.engine
        compiler = os.getenv("WAVE3_BLIND_COMPILER", agent.model_id)
        if schema is COMPILER and compiler != agent.model_id:
            if compiler != "Qwen2.5-Math-7B-Instruct":
                raise ValueError("unknown local blind compiler")
            if not hasattr(agent, "blind_compiler"):
                from run import Engine
                agent.blind_compiler = Engine(compiler)
            agent = agent.blind_compiler
        if schema is COMPILER:
            # Preserve the two independent modelling roles. Verify against the untouched
            # public source in the native compiler; simplify typesetting for generation only.
            stem = payload["stem"]
            marker=r"question_\d+-image_\d+"
            options=payload.get("options") or {}
            choices=list(options.values()) if isinstance(options,dict) else list(options)
            visual_choices=bool(choices) and all(re.search(marker,str(v),re.I) for v in choices)
            figure_reference=re.search(r"下图|如图|地图如下|格纸上|图中|shown (?:below|in the figure)",stem,re.I)
            if visual_choices or (figure_reference and re.search(marker,stem,re.I)):
                reason="Required public figure or diagram choices unavailable in the text input"
                self.log.append(dict(stage=key,model=agent.model_id,adapter_abstention=reason,
                                     sha256=sha(stem),**{"in":0,"out":0}))
                return {"unsupported":reason}
            payload = dict(payload, stem=stem.replace("$$", ""))
            side=key.split("/repair_",1)[0]
            if "compiler_feedback" in payload and side in self.compiler_wires:
                # Blind repairs see only this side's own last attempt and its native diagnostic.
                payload["previous_attempt"]=self.compiler_wires[side]
                if "underconstrained" in str(payload["compiler_feedback"]).lower():
                    payload["repair_instruction"]=(
                        "The previous wire left nuisance coordinates free. If the public facts determine only "
                        "the requested expression, model that aggregate as one coordinate or use a direct sourced "
                        "arithmetic expression. Eliminate the free coordinates algebraically. Do not pin any "
                        "unobserved amount or insert a calculated answer. Preserve the original feasible projection.")
            role = system.split("Return one JSON object.",1)[0].strip()
            system = role + (
                " Return a JSON model of the public problem. If every requested quantity follows directly "
                "from known quantities, use only reason, goal public_arithmetic and requested: a list of "
                "unevaluated arithmetic expressions in the given numbers, in blank order. Do not name unknown "
                "absolute amounts when a requested difference or sum follows directly from the given changes. "
                "If the problem requires unknowns or optimization, choose ONE goal: expression, equations, "
                "minimize, maximize, or count_tuples. Name the fields reason, goal, variables, constraints and "
                "requested. Each entry in requested must be an executable expression in public quantities "
                "and declared symbols. Never copy a type name or a schema description into a math field. Write strict JSON without comments. "
                "For minimize/maximize add objective_expr containing the expression to optimize. If only its value is asked, requested can be [\"$objective\"], referring to that exact expression; omit optimizing coordinates. For count_tuples "
                'use requested ["count"]. For exact answers keep requested in blank order. Variables must be '
                'records like {"name":"x","domain":"real","lb":null,"ub":null}; domains int, nonneg_int, pos_int, real, bool. '
                "Constraints are strings using ==, <=, >=, +, -, *, /, ** and declared ASCII names. Write multiplication explicitly between every factor; juxtaposed letters form a different identifier. "
                "Keep source arithmetic unevaluated. Use public relations only, no solved answers or guessed bounds. "
                "Use empty variables and constraints for a direct expression in public quantities. Model only "
                "identifiable quantities. Return a single unsupported reason if facts are missing."
            )
            system += (
                " Emit one compact JSON object, no markdown, prose, LaTeX, or comments. "
                "Declare every free name, including all constraint variables. Never use single =. "
                "Use == for equality. For Mod or % each operand must have a publicly justified integer domain. "
                "Never turn a real-valued quantity into an integer to satisfy the parser. "
                "Do not introduce irrelevant radii, pi, or other quantities if a known measure suffices. "
                "For optimization use an objective_expr string containing exactly the public expression, "
                "and requested [\"$objective\"]. Keep the original feasible set. "
                "Do not add stationary-point constraints, unobserved values or guessed bounds."
            )
            if re.search(r"[\u3400-\u9fff]",stem):
                system += " 区分变化前后和变化方向。题目只确定差或总量时直接以该差或总量建模，不要求两个绝对量分别唯一。算式保留题给数值和未计算的运算。"
        elif "rewrite/" in key and not key.startswith("rewrite/current"):
            system += " 用自然中文写一个有依据的本题动作。证据编号、候选编号取自当前输入，不把做对过题等同于用过某种解法。"
        msgs = [
            dict(
                role="system",
                content=system
                if "Return one JSON object." in system
                else system.rstrip() + "\nReturn one JSON object.",
            ),
            dict(
                role="user",
                content=json.dumps(
                    payload,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                ),
            ),
        ]
        prefix = "{\n" if schema is not None else ""
        p = agent.prompt(dict(messages=msgs)) + (prefix if schema is COMPILER else ("```json\n" + prefix if prefix else ""))
        n = len(agent.tokenizer.encode(p, add_special_tokens=False))
        wire_cap = 512 if schema is COMPILER else (144 if key.startswith("rewrite/current") else 768)
        cap = min(max_tokens, wire_cap, agent.window-n, self.cap - sum(x["out"] for x in self.log))
        if (
            len(self.log) >= 24
            or cap <= 0
            or sum(x["in"] for x in self.log) + n > self.input_cap
        ):
            raise InvalidModelReply("per-row budget exhausted")
        start = time.monotonic()
        trace = os.getenv("WAVE4_DIAGNOSTIC") == "1"
        if trace:
            print(f"call_start {key} model={agent.model_id} input={n} cap={cap} window={agent.window}",flush=True)
        # Bound greedy generation first. Only the native parser/solver can admit the
        # completed wire. No recursive token-grammar callback runs inside this call.
        g = agent.generate([p], cap, ["\n```"] if prefix else [], max_time=16.0)[0]
        elapsed = time.monotonic() - start
        if trace:
            print(f"call_end {key} tokens={g['output_tokens']} seconds={elapsed:.3f}",flush=True)
        self.log.append(
            {
                "stage": key,
                "grammar": False, "requested_schema":schema is not None, "seconds":elapsed, "window":agent.window, "cap":cap,
                "model":agent.model_id,
                "sha256": sha(p),
                "in": g["input_tokens"],
                "out": g["output_tokens"],
            }
        )
        try:
            from port_grammar import native_compiler_object, read_object
            body = g["text"].lstrip()
            if schema is COMPILER:
                from wave5_wire import extract_envelope, math_wire, objective_wire
                try:
                    response,style=read_object(prefix+body)
                except ValueError:
                    response,style=read_object(body if body.startswith("```") else extract_envelope(body))
            else:
                response,style=read_object(body if body.startswith(("{", "```")) else prefix + body)
            if schema is COMPILER:
                if trace:
                    self.log[-1]["compiler_goal"]=response.get("goal",response.get("mode"))
                    self.log[-1]["compiler_objective"]=response.get("objective_expr",response.get("objective"))
                self.compiler_wires[side]=response
                response=math_wire(native_compiler_object(objective_wire(response)))
                if trace:
                    self.log[-1]["compiler_wire"]=response
            self.log[-1]["json_format"]=style
            return response
        except (ValueError, SyntaxError, RecursionError) as exc:
            self.log[-1]["json_format"] = "invalid"
            if trace:
                self.log[-1]["invalid_wire_excerpt"] = (prefix+g["text"])[:400]
                self.log[-1]["wire_error"] = str(exc)[:400]
                self.log[-1]["raw_model_output"] = g["text"]
            raise InvalidModelReply("invalid JSON") from exc


def episode(key, uid, qid, stem, options=None, anchors=()):
    return dict(
        episode_id=key,
        uid=str(uid),
        current_qid=str(qid),
        target_question_public=dict(stem=stem, options=options or {}),
        pinned_anchor=anchors[0] if anchors else None,
        top5_positive_anchors=list(anchors),
        recent_history_compact=[],
    )


def release(engine, ep, b, sim=None, *, cap=8192, transport=None, baseline=None):
    arms = dependencies()
    t = transport if transport is not None else LocalTransport(engine, cap)
    sim = sim or dict(hint=b, decision="abstain", reason="no eligible prior problem")
    frozen = dict(
        episode_id=ep["episode_id"],
        condition="outcome_only",
        learner_work_spans=[],
        baseline=baseline
        if baseline is not None
        else dict(cached_b=b, cached_b_sha256=sha(b)),
        releases={"VCEG_SimGate": sim},
    )
    protocol = dict(
        threshold=0.5,
        certification_stage="diagnostic_dev_unsealed",
        require_deployment_certificate=False,
        generation_model=engine.model_id,
    )
    source = Path(arms.__file__)
    result = arms.build_episode(
        ep,
        "outcome_only",
        frozen,
        t,
        protocol,
        pipeline_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    result["local_calls"] = t.log
    return result


def public_baseline(engine, ep, transport):
    from audit.v3_vceg.gate1_stage1_v2.formal_generation import build_baseline

    def ask(eid, arm, condition, stage, messages, validate, cap):
        from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

        obj = transport.ask(
            stage,
            engine.model_id,
            messages[0]["content"],
            json.loads(messages[1]["content"]),
            max_tokens=cap,
        )
        try:
            validate(obj)
        except (TypeError, ValueError, KeyError) as exc:
            raise InvalidModelReply("legacy schema rejected") from exc
        return obj

    return build_baseline(
        {k: ep[k] for k in ("episode_id", "current_qid", "target_question_public")}, ask
    )


def current_release(engine, ep, cached, history, *, cap=8192, native_turn_cap=None):
    """Verify a target-only semantic edit. No historical-transfer certificate is claimed."""
    arms = dependencies()
    from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph, SolutionGraph
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
    from audit.v3_vceg.v3.epistemic_v3 import verify_edit_receipt
    from run import visible_hint

    q = ep["target_question_public"]
    tr = LocalTransport(engine, cap)
    def ask(stage, system, payload):
        if stage.startswith("rewrite/"):
            system = ("Edit the English tutor reply. Replace one existing unit with one useful English question "
                      "or focused imperative, at most 160 characters. Use one concrete term from the public problem. "
                      "Invite a decision, check or explanation the learner can do next. Do not calculate, state "
                      "the final operation with its operands, praise an unverified answer, or attribute a prior action. "
                      "Choose a unit containing unsupported praise or claims of correctness before editing an already useful question. Return JSON with unit (an existing integer index), operation REPLACE_UNIT and question. "
                      "If no safe edit exists, return only abstain with its reason. Use the verifier feedback on retries.")
            payload = dict(payload, visible_dialogue=history)
        try:
            return tr.ask(stage,engine.model_id,system,payload)
        except arms.InvalidModelReply as exc:
            if stage.startswith("rewrite/"):
                return {"wire_error": str(exc)}
            raise

    if q["stem"].strip():
        target = arms.compile_math_pair(ask, "target", q["stem"], q.get("options"))
    else:
        target = {"alignment":{"status":"UNKNOWN","reason":"missing public question"},
                  "compilation_attempts":{"primary":[],"independent":[]}}

    aligned = target["alignment"]["status"] == "VERIFIED"
    out = dict(branch="current_problem_verified_revision", target_admitted=aligned,
               formal={"target":target}, cached_b_sha256=sha(cached), local_calls=tr.log,
               work_pass=None, epistemic_pass=None, candidate_attempted=False)
    def finish(reason, candidate=None):
        hint = cached if candidate is None else candidate
        out["releases"] = {arms.FULL: dict(hint=hint, hint_sha256=sha(hint),
                             decision="abstain" if candidate is None else "edit",reason=reason)}
        return arms._json_exact(out)
    if not aligned or not cached.strip():
        return finish("blind target alignment unavailable" if not aligned else "empty baseline")
    # A proved constraint DAG must cover both independent compilations. Preserve
    # all existing nonempty pedagogical routes as additional disclosure checks.
    paths = []
    for side in ("primary","independent"):
        graph = ExecutableProblemGraph.from_dict(target[side])
        try:
            dag = synthesize_dag(graph)
        except (ValueError, ArithmeticError) as exc:
            return finish(f"{side} target DAG unavailable: {exc}")
        paths.append(dict(solution_graph=dag.solution.to_dict(),public_facts=arms._json_exact(dag.public_facts),
                          protected_answers=arms._json_exact(dag.protected_answers),coverage_complete=True,source="constraint_dag_"+side))
    existing = arms.work_context({}, arms.pedagogical_view(target),public_stem=q["stem"])
    paths.extend(path for path in (existing,*existing["additional_paths"]) if path["solution_graph"]["steps"])
    context = dict(paths[0], public_stem=q["stem"], additional_paths=paths[1:])
    ledger = arms.build_ledger(learner_id=ep["uid"],target_qid=ep["current_qid"],target_stem=q["stem"],cached_b=cached)
    out["candidate_attempted"] = True
    from english_edit import write_english_candidate, verify_chain
    candidate = write_english_candidate(ask,ledger,context,[t["text"] for t in history])
    out["candidate_receipt"] = candidate
    if candidate["decision"] != "edit":
        return finish(candidate["reason"])
    hint = candidate["hint"]
    prior = [t["text"] for t in history if t["role"]=="teacher"]
    guard = [check_work_left(SolutionGraph.from_dict(path["solution_graph"]),path["public_facts"],prior,hint,
                protected_answers=path["protected_answers"],coverage_complete=path["coverage_complete"],
                public_stem=q["stem"]).to_dict() for path in paths]
    out["cumulative_work"] = guard
    out["work_pass"] = all(r["status"]=="MEANINGFUL_WORK_PRESERVED" for r in guard)
    out["epistemic_pass"] = candidate["whole_text_audit"]["passed"] and verify_chain(cached,hint,ledger,candidate["edit_receipt"],context)
    if not out["work_pass"] or not out["epistemic_pass"]:
        return finish("cumulative work or edit receipt rejected")
    if native_turn_cap is None:
        if visible_hint(hint,engine.tokenizer) != hint:
            return finish("MathTutorBench visible length or sentence limit")
    elif len(engine.tokenizer.encode(hint, add_special_tokens=False)) > native_turn_cap:
        return finish("EduardoRL native tutor-turn length limit")
    return finish("verified current-problem semantic edit",hint)
