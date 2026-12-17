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
from .run import P, H


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


from functools import lru_cache

@lru_cache(maxsize=1)
def dependencies():
    import importlib.util
    from .wave11_alignment import compile_math_pair
    folder = P / "src/p1_public_adapter"
    if not (folder / "p1_arms.py").is_file():
        folder = H.parents[1] / "p1_supply_24"
    spec = importlib.util.spec_from_file_location("wave18_p1_adapter", folder / "p1_arms.py")
    adapter = importlib.util.module_from_spec(spec)
    original = sys.path[:]
    try:
        sys.path[:0] = [str(folder), str(P / "src")]
        spec.loader.exec_module(adapter)
    finally:
        sys.path[:] = original
    adapter.compile_math_pair=compile_math_pair
    return adapter


class LocalTransport:
    def __init__(self, engine, cap=8192, input_cap=131072):
        self.engine = engine
        self.cap = cap
        self.input_cap = input_cap
        self.log = []
        from .wave9_compiler import BlindCompiler
        self.blind = BlindCompiler(self)

    def ask(self, key, model, system, payload, max_tokens=2048):
        from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

        from .port_grammar import COMPILER, schema_for
        schema = schema_for(system, key)
        agent = self.engine
        if schema is COMPILER:
            return self.blind.ask(key,payload,max_tokens)
        if "rewrite/" in key and not key.startswith("rewrite/current"):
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
        p = agent.prompt(dict(messages=msgs)) + ("```json\n" + prefix if prefix else "")
        n = len(agent.tokenizer.encode(p, add_special_tokens=False))
        wire_cap = 256 if key.startswith("rewrite/current") else 768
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
        g = agent.generate([p], cap, [], max_time=16.0)[0]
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
            from .port_grammar import read_object
            body = g["text"].lstrip()
            # The prefixed JSON fence is part of the assistant turn. Keep any
            # suffix visible to the decoder so a second answer cannot be hidden.
            if prefix and not body.startswith("```"):
                body = body if body.startswith("{") else prefix + body
                if "```" in body:
                    body = "```json\n" + body
            response,style=read_object(body)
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


def target_paths(target, stem):
    """Enumerate both constraint DAGs and every supplied pedagogical path."""
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph, SolutionGraph
    from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
    from audit.v3_vceg.v3.formal_v3.work_left_guard import coverage_obligations

    if target.get("request_contract",{}).get("family")=="open_domain":
        from .wave9_compiler import sha
        if (target["request_contract"]["public_sha256"]!=sha(stem)
                or target["alignment"]["status"]!="VERIFIED" or target["f3_status"]!="pass"
                or len(target["paths"])!=2):
            raise ValueError("failed_projection")
        return target["paths"]
    arms = dependencies()
    paths = []
    for side in ("primary", "independent"):
        graph = ExecutableProblemGraph.from_dict(target[side])
        if graph.stem != stem:
            raise ValueError("failed_projection")
        dag = synthesize_dag(graph)
        paths.append(dict(executable_graph=target[side], solution_graph=dag.solution.to_dict(),
                          public_facts=arms._json_exact(dag.public_facts),
                          protected_answers=arms._json_exact(dag.protected_answers),
                          source="constraint_dag_" + side))
    existing = arms.work_context({}, arms.pedagogical_view(target), public_stem=stem)
    for item in (existing, *existing["additional_paths"]):
        # Empty optional views denote no additional representation. Never drop
        # an incomplete path which actually declares an output.
        if item["solution_graph"]["steps"] or item["solution_graph"]["requested_outputs"]:
            paths.append(item)
    for path in paths:
        g = SolutionGraph.from_dict(path["solution_graph"])
        if not g.steps:
            raise ValueError("empty_graph")
        obligations = coverage_obligations(g, path["public_facts"], path["protected_answers"])
        path["coverage_obligations"] = obligations
        path["coverage_complete"] = bool(obligations)
    return paths


def current_release(engine, ep, cached, history, *, cap=8192, native_turn_cap=None,
                    local_span_policy=False):
    """Verify a target-only intervention. Native delivery must preserve the accepted bytes."""
    from .english_edit import verify_chain, write_english_candidate, failure_code
    from .wave3_hash import code_hash
    arms = dependencies()
    q = ep["target_question_public"]
    tr = LocalTransport(engine, cap)

    def ask(stage, system, payload):
        return tr.ask(stage, engine.model_id, system, payload)

    out = dict(branch="wave18_current_problem_verified_revision", target_admitted=False,
               formal={}, cached_b_sha256=sha(cached), local_calls=tr.log,
               work_pass=None, epistemic_pass=None, candidate_attempted=False,
               abstention_counters={})

    def finish(reason, candidate=None):
        hint = cached if candidate is None else candidate
        if candidate is None:
            out["abstention_counters"] = {failure_code(reason): 1}
        out["releases"] = {arms.FULL: dict(hint=hint, hint_sha256=sha(hint),
                             decision="abstain" if candidate is None else "edit", reason=reason)}
        return arms._json_exact(out)

    try:
        if not q["stem"].strip():
            return finish("uncertain_source")
        target = arms.compile_math_pair(ask, "target", q["stem"], q.get("options"))
        out["formal"]["target"] = target
        if target["alignment"]["status"] != "VERIFIED":
            return finish(target["alignment"].get("reason") or "failed_projection")
        out["target_admitted"] = True
        if not cached.strip():
            return finish("empty_baseline")
        paths = target_paths(target, q["stem"])
        context = dict(paths[0], public_stem=q["stem"], additional_paths=paths[1:],
                       public_options=q.get("options"), run_sha256=code_hash(),
                       episode_id=ep["episode_id"], dialogue=history,
                       native_turn_cap=native_turn_cap, local_span_policy=local_span_policy,
                       visible_tokenizer=getattr(engine.tokenizer, "name_or_path",
                                                 type(engine.tokenizer).__qualname__))
        ledger = arms.build_ledger(learner_id=ep["uid"], target_qid=ep["current_qid"],
                                   target_stem=q["stem"], cached_b=cached)
        out["candidate_attempted"] = True
        candidate = write_english_candidate(ask, ledger, context, tokenizer=engine.tokenizer)
        out["candidate_receipt"] = candidate
        if candidate["decision"] != "edit":
            return finish(candidate["reason"])
        hint = candidate["hint"]
        proof = candidate["edit_receipt"]
        if not verify_chain(cached, hint, ledger, proof, context, tokenizer=engine.tokenizer):
            return finish("provenance_failure")
        accepted = [v for v in candidate["attempts"] if v.get("accepted")]
        checks = proof["checks"]
        if (len(accepted) != 1 or accepted[0]["attempt_id"] != proof["attempt_id"]
                or checks["audit"]["value"] != candidate["whole_text_audit"]):
            return finish("provenance_failure")
        out["cumulative_work"] = checks["cumulative"]["value"]
        out["accepted_attempt_id"] = proof["attempt_id"]
        out["work_pass"] = out["epistemic_pass"] = True
        return finish("verified current-problem semantic edit", hint)
    except Exception as exc:
        out["failure_type"] = type(exc).__name__
        return finish(failure_code(str(exc)))


def bounded_release(*, draft_model, verifier_models, writer, visible_tokenizer, public_cache,
                    ep, cached, history, run_sha256, calls):
    """Current-turn pilot path. No history transfer or draft-model compilation."""
    from .bounded import propose
    from .english_edit import digest, failure_code
    from .wave9_compiler import GENERAL, MATH
    from .wave11_alignment import compile_math_pair
    math, general = verifier_models
    if (math.model_id, general.model_id) != (MATH, GENERAL):
        raise ValueError("unexpected verifier handles")
    q = ep["target_question_public"]
    tr = LocalTransport(general)
    tr.public_cache = public_cache
    tr.math_engine = math
    tr.log = calls

    def ask(stage, system, payload):
        return tr.blind.ask(stage, payload, 384)

    result = dict(hint=cached, template=cached, admitted=False, rank=0,
                  receipt=None, template_receipt=None, family="unsupported", attempts=[], diagnostics=[])
    try:
        target = compile_math_pair(ask, "target", q["stem"], q.get("options"), open_transport=tr)
        result["f3_status"] = target.get("f3_status", "not_run")
        result["formal"] = target
        result["family"] = target.get("request_contract", {}).get("family", "unsupported")
        if target["alignment"]["status"] != "VERIFIED":
            return dict(result, reason=failure_code(target["alignment"].get("reason", "failed_projection")))
        result["admitted"] = True
        paths = target_paths(target, q["stem"])
        context = dict(paths[0], additional_paths=paths[1:], public_stem=q["stem"], public_options={},
                       episode_id=ep["episode_id"], dialogue=history, local_span_policy=False,
                       run_sha256=run_sha256, formal_sha256=digest(target), draft_model=draft_model,
                       verifier_models=[MATH, GENERAL], writer=writer.model_id,
                       visible_tokenizer=visible_tokenizer.name_or_path)
        ledger = dependencies().build_ledger(learner_id=ep["uid"], target_qid=ep["current_qid"],
                                              target_stem=q["stem"], cached_b=cached)
        result.update(propose(ledger, context, visible_tokenizer, writer))
        return result
    except Exception as exc:
        return dict(result, reason=failure_code(str(exc)), error=type(exc).__name__)
