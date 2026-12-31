"""Isolated Step 2 CLI. Only rollout and track_b can start inference.

Run from the repository via python -B -m v6_closed_loop.step2_runner.
Use --render-prompts without a subcommand for a fully offline rendering.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import FunctionType, SimpleNamespace
from urllib.parse import urlsplit

if not __package__:
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "v6_closed_loop"

from v4_multiturn import analyzer as az, prompts, rollout as base
from v4_multiturn.client import endpoints_from_args
from v4_multiturn.state import assert_public_fields, nonempty
from v4_multiturn.storage import atomic_text, encode, parse_object, seed_for

from . import common, policies_v6, prompts_v6, rollout_v6, track_b_v6
from .common import LocalClient, ROOT, V4, check_run_tree, output_path

VANILLA = "Vanilla_Bo5"
POLICIES = ("V6_1", "Bo5_Native", VANILLA)
SLOTS = policies_v6.NATIVE_SLOTS
PREFIX_TASKS = frozenset(("pass1", "pass1_confirm", "claim_check"))
PROMPT_FILE = ROOT / "rendered_prompts_vanilla_bo5.md"
RERANK = """Choose the single best tutoring reply for independent student learning from the supplied OPTION IDs only. Verify the mathematics independently against the problem and observed dialogue. Prefer a reply that is mathematically accurate, syntactically complete, responsive to the student's latest message, and scaffolds the student's next step without giving away the final answer or solving the key step for them. Return only JSON in this order: {"reason":"...","choice":"OPTION_k"}"""


def _source_cache(source, out):
    if source is None:
        return None
    path = Path(source).resolve()
    cache = path if path.name == "call_cache" else path / "call_cache"
    if not cache.is_dir() or cache.is_symlink():
        raise ValueError(f"Expected an existing seed call_cache at {cache}")
    run = cache.parent
    if run == out or run in out.parents or out in run.parents:
        raise ValueError("The read-only seed run and output must be separate")
    return cache


class Step2Client(LocalClient):
    """Keep the original request digest, coalescing and atomic local cache writer.

    The inherited client calls _generate only on a local miss, before tokenization.
    Never use a task label to change v4.2 keys. Thinking budgets are injected after
    key formation, so also validate them before importing a previous response.
    """

    def __init__(self, endpoints, out, workers=8, retries=2, timeout=600.0, *,
                 seed_cache_from=None, tutor_thinking_budget=640):
        if type(tutor_thinking_budget) is not int or tutor_thinking_budget <= 0:
            raise ValueError("Expected a positive tutor thinking budget")
        self.tutor_thinking_budget = tutor_thinking_budget
        self.seed_cache = _source_cache(seed_cache_from, output_path(out))
        self.seed_cache_hits = 0
        super().__init__(endpoints, out, workers, retries, timeout)

    def public_config(self):
        config = super().public_config()
        if config.get("tutor", {}).get("enable_thinking"):
            config["tutor"]["thinking_token_budget"] = self.tutor_thinking_budget
        return config

    def _budget(self, ep, payload, log):
        budget = super()._budget(ep, payload, log)
        if log["role"] == "tutor" and log["enable_thinking"]:
            n = min(self.tutor_thinking_budget, budget["max_tokens"] // 2)
            if n:
                payload["thinking_token_budget"] = budget["thinking_token_budget"] = n
        return budget

    def _generate(self, ep, payload, role, task, key):
        if role == "analyzer" and task in PREFIX_TASKS and self.seed_cache:
            path = self.seed_cache / (key + ".json")
            if path.is_symlink():
                raise ValueError("Linked seed cache entry")
            if path.is_file():
                result = parse_object(path.read_text(encoding="utf8"))
                if result.get("request") != key or result.get("seed") != payload["seed"]:
                    raise ValueError("Seed response belongs to a different request")
                budget = result["budget"]
                thinking = payload["chat_template_kwargs"]["enable_thinking"]
                expected = min(common.THINKING_BUDGETS.get(task, 0),
                               budget["max_tokens"] // 2) if thinking else 0
                if (budget["requested_max_tokens"] != payload["max_tokens"]
                        or budget.get("thinking_token_budget", 0) != expected):
                    raise ValueError("Incompatible prefix budget")
                # Preserve the source response verbatim in the destination cache.
                # Put provenance in the local ledger only. No new tokens billed.
                self._record(dict(request=key, role=role, task=task, model=ep.model,
                                  seed=result["seed"], enable_thinking=thinking, budget=budget,
                                  reused_from=str(path), usage=None, reused_usage=result.get("usage"),
                                  latency_ms=0, retries=[], **{k: result.get(k) for k in (
                                      "finish_reason", "eoc_triggered", "truncated", "error")}))
                with self._lock:
                    self.seed_cache_hits += 1
                    self.cache_hits += 1
                return result
        return super()._generate(ep, payload, role, task, key)


def vanilla_messages(view, review=None):
    """Use the bare Native system and the same public problem/transcript on both tracks."""
    view.decision()
    system = prompts_v6.NATIVE_V6.format(problem=view.problem)
    if review is not None:
        feedback = {k: review[k] for k in ("previous_draft", "reason")}
        assert_public_fields(feedback)
        system += "\n\n" + prompts.REWRITE + "\n" + json.dumps(feedback, ensure_ascii=False)
    # NATIVE_V6 has no problem placeholder on this checkout. Keep the actual
    # statement in the public turn, including when a tutor opens the transcript.
    history = json.dumps(view.dialogue, ensure_ascii=False)
    return [prompts.msg("system", system), prompts.msg("user",
            "Conversation so far\n" + history + "\n\nShared problem\n" + view.problem +
            "\n\nWrite your complete next reply to the student about this problem.")]


def _offer(client, view, seed, i):
    slot = f"Native_{i}"
    attempts, review = [], None
    for attempt in range(2):
        draft = client.call("tutor", vanilla_messages(view, review),
                            seed=seed_for(seed, "vanilla_draft", i, bool(review)),
                            temperature=1., top_p=.95, top_k=-1, max_tokens=4192, task="draft_" + slot)
        # An empty dictionary gives the release gate no private assessment.
        gate = policies_v6._gate(client, view, {}, seed, slot, draft, attempt)
        attempts.append(dict(draft=draft, gate=gate))
        if gate["passed"]:
            return dict(delivered="Native", text=draft["public_text"], attempts=attempts,
                        eoc=draft["eoc_triggered"])
        review = dict(previous_draft=draft["public_text"], reason=gate["reason"])
    return dict(delivered="HOLD", text=prompts.SAFE_HOLD, eoc=False,
                attempts=attempts, fallback="gate_rejected")


def rerank_messages(view, texts, seed):
    mapping = az.anonymize(texts, seed_for(seed, "vanilla_options"), "OPTION")
    return prompts.assessment(RERANK, view, options={k: texts[v] for k, v in mapping.items()}), mapping


def _rerank(client, view, texts, seed, router_thinking):
    messages, mapping = rerank_messages(view, texts, seed)
    log = dict(eligible=list(texts), mapping=mapping, calls=[], choice=None, router_fallback_nothink=False)
    if not mapping:
        return "SAFE", dict(log, reason="No released draft.", fallback="gate_rejected")
    first = next(iter(mapping))
    if len(set(texts.values())) == 1:
        return mapping[first], dict(log, choice=first, reason="One distinct released reply.")

    def validate(obj):
        if (list(obj) != ["reason", "choice"] or not nonempty(obj["reason"])
                or not nonempty(obj["choice"]) or obj["choice"] not in mapping):
            raise ValueError("Expected a reason followed by an eligible OPTION ID")
        return obj

    for attempt in range(2):
        think = router_thinking and not attempt
        # The task name activates LocalClient's 768-token thinking budget.
        obj, call = az.checked_call(
            client, messages, "router", seed_for(seed, "vanilla_router", attempt), validate,
            thinking=think, temperature=.6 if think else 0., top_p=.95 if think else 1.,
            max_tokens=10240 if think else 4096)
        log["calls"].append(call)
        log["router_fallback_nothink"] = bool(attempt and router_thinking)
        if obj:
            return mapping[obj["choice"]], dict(log, **obj)
    return mapping[first], dict(log, choice=first, fallback="router_invalid_twice",
                                reason="Two invalid selections. Using the first eligible option.")


def vanilla_decide(client, view, seed, router_thinking=True, *, turn=None, previous=None,
                   last_help_tier=None):
    az.require_frozen(client)
    observed = 1 + sum(role == "tutor" for role, _ in view.decision().turns)
    if turn is not None and turn != observed:
        raise ValueError("Turn disagrees with observation")
    # v4 reads its default thinking mode from the endpoint to decide whether
    # to invoke PASS1_CONFIRM. This call-only adapter leaves shared clients intact.
    stop_client = SimpleNamespace(endpoints={"analyzer": SimpleNamespace(enable_thinking=False)},
                                  call=client.call)
    state, calls = az.pass1(stop_client, view, seed)
    log = dict(policy=VANILLA, turn=observed, previous_action=previous, last_help_tier=last_help_tier,
               pass1=state, pass1_calls=calls, candidates={}, router={})
    if az.verified_stop(state):
        return dict(log, action="STOP", requested="STOP", selected_candidate="STOP",
                    text="", stop=True, reason="verified_solution")

    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {slot: pool.submit(_offer, client, view, seed, i) for i, slot in enumerate(SLOTS, 1)}
        candidates = {k: job.result() for k, job in jobs.items()}
    texts = {k: c["text"] for k, c in candidates.items() if not c.get("fallback")}
    selected, router = _rerank(client, view, texts, seed, router_thinking)
    log.update(candidates=candidates, selected_candidate=selected, router=router, reason=router["reason"])
    if "fallback" in router:
        log["fallback"] = router["fallback"]
    if selected == "SAFE":
        return dict(log, action="HOLD", requested="SAFE", text=prompts.SAFE_HOLD, stop=False)
    return dict(log, action="Native", requested="Native", text=texts[selected], stop=False)


def decide(client, view, seed, router_thinking=True, *, policy="V6_1", **context):
    if policy not in POLICIES:
        raise ValueError("Unknown Step 2 policy")
    if policy == VANILLA:
        return vanilla_decide(client, view, seed, router_thinking, **context)
    return policies_v6.decide(client, view, seed, router_thinking, policy=policy, **context)


def _bind(fn, **deps):
    """A private function namespace, without modifying the live modules or their globals."""
    bound = FunctionType(fn.__code__, dict(fn.__globals__, **deps), fn.__name__,
                         fn.__defaults__, fn.__closure__)
    bound.__kwdefaults__ = fn.__kwdefaults__
    return bound


@contextmanager
def run_lock(out, config):
    """Pin both the unchanged track implementation and the Step 2 dispatch code."""
    out = check_run_tree(out)
    runner = "rollout_v6" if config["track"] == "A" else "track_b_v6"
    files = [V4 / (name + ".py") for name in (
        "client", "storage", "grading", "policies", "analyzer", "state",
        "prompts", "rollout", "track_b_runner", "controller")]
    files.append(V4.parent / "v5_error_intervention/exact_math.py")
    files.extend(ROOT / (name + ".py") for name in (
        "__init__", "common", "prompts_v6", "analyzer_v6", "arithmetic_evidence", "policies_v6",
        runner, "step2_runner"))
    hashes = {str(p.relative_to(ROOT.parent)): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in files}
    identity = dict(config, sources=hashes)
    if config["policies"] == [VANILLA]:
        identity.update(stop_check="v4_pass1", stop_thinking=False,
                        selector="generic_reranker", drafts=5)
    frozen = encode(identity) + "\n"
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = out / "config.json"
        if path.exists():
            if path.read_text(encoding="utf8") != frozen:
                raise ValueError("Inputs, configuration or sources changed. Use a new directory.")
        else:
            if any(p.name not in (".lock", "call_cache") for p in out.iterdir()) or (
                    (out / "call_cache").exists() and any((out / "call_cache").iterdir())):
                raise ValueError("Refusing to reuse artifacts without configuration")
            atomic_text(path, frozen)
        yield


def rollout(manifest, out, client, **kwargs):
    # Inherit the validated turn0 importer, 10+11 dialogue, checkpoint and
    # transfer protocols. Both the caller and its dialogue loop need dispatch.
    dialogue = _bind(rollout_v6.dialogue, decide=decide)
    run = _bind(rollout_v6.run, dialogue=dialogue, POLICIES=POLICIES, run_lock=run_lock)
    return run(Path(manifest), Path(out), client, **kwargs)


def track_b(manifest, out, client, **kwargs):
    run = _bind(track_b_v6.run, decide=decide, POLICIES=POLICIES, run_lock=run_lock)
    return run(Path(manifest), Path(out), client, **kwargs)


def prompt_examples():
    # A public Eedi validation prefix, with illustrative independent replies.
    # No model calls, private state or labels are used to construct the replies.
    from .sanity_check_4 import public_cases
    cid, view = next((c.case_id, c.view) for c in public_cases() if c.case_id == "eedi:4265:11")
    texts = dict(zip(SLOTS, (
        "One litre is 1000 millilitres. What does that tell you about the amount of water?",
        "The prefix milli means a thousandth. How many millilitres fill a litre?",
        "Let's put the two amounts in the same units. What conversion would you need?",
        "There are 1000 ml in a litre. Which ingredient does the one litre refer to?",
        "Imagine a measuring jug marked in millilitres. What would the one-litre mark read?",
    )))
    seed = seed_for(0, "track_b", view)
    yield "v4 PASS1 · " + cid, prompts.assessment(prompts.PASS1, view)
    yield "v4 PASS1_CONFIRM · conditional", prompts.assessment(prompts.PASS1_CONFIRM, view)
    yield "Native · all five slots", vanilla_messages(view)
    yield "GATE_V6 · example draft", prompts_v6.gate(view, {}, texts[SLOTS[0]])
    yield "Native · conditional rewrite", vanilla_messages(view, {
        "previous_draft": "We can use the fact that",
        "reason": "The draft ends before stating the fact."})
    yield "Generic reranker · five alternatives", rerank_messages(view, texts, seed)[0]


def render_prompts():
    lines = ["# Vanilla_Bo5 prompt review",
             "Each block is the complete message passed to the client before chat templating. "
             "The observed prefix is real. Drafts and rewrite feedback illustrate the wire format. "
             "The independent confirmation is shown even though it runs only on a proposed stop. "
             "Five slots use the same Native messages and distinct seeds."]
    for title, messages in prompt_examples():
        lines.append("## " + title)
        for message in messages:
            lines.extend(["**" + message["role"] + "**", base._block(message["content"])])
    return "\n\n".join(lines) + "\n"


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render-prompts", action="store_true", help="Render without constructing clients")
    sub = p.add_subparsers(dest="command")
    for name in ("rollout", "track_b"):
        q = sub.add_parser(name)
        q.add_argument("--policy", choices=POLICIES, default="V6_1")
        q.add_argument("--out", type=Path, required=True)
        q.add_argument("--manifest", type=Path, required=name == "rollout",
                       default=track_b_v6.MANIFEST if name == "track_b" else None)
        q.add_argument("--seed", type=int, default=0)
        q.add_argument("--workers", type=int, default=24)
        q.add_argument("--family-workers", type=int, default=8)
        q.add_argument("--router-thinking", action=argparse.BooleanOptionalAction, default=True)
        q.add_argument("--limit", type=int, default=0)
        q.add_argument("--seed-cache-from", type=Path)
        q.add_argument("--tutor-thinking-budget", type=int, default=640)
        q.add_argument("--timeout", type=float, default=600)
        q.add_argument("--retries", type=int, default=2)
        if name == "rollout":
            q.add_argument("--init-turn0-from", type=Path)
            q.add_argument("--transfer-draws", type=int, default=4)
            q.add_argument("--dump-transcripts", action="store_true")
        common.add_endpoint_args(q)
    return p


def make_client(args):
    endpoints = endpoints_from_args(args)
    for ep in endpoints.values():
        for url in (ep.base, ep.tokenize):
            if urlsplit(url).port not in (18000, 18001, 18002):
                raise ValueError("Step 2 supports only the three local vLLM ports")
    return Step2Client(endpoints, args.out, args.workers, retries=args.retries, timeout=args.timeout,
                       tutor_thinking_budget=args.tutor_thinking_budget, seed_cache_from=args.seed_cache_from)


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if args.render_prompts:
        if args.command:
            p.error("--render-prompts is an offline mode without a subcommand")
        doc = render_prompts()
        if PROMPT_FILE.exists():
            if PROMPT_FILE.read_text(encoding="utf8") != doc:
                raise ValueError("Refusing to overwrite a different prompt review")
        else:
            atomic_text(output_path(PROMPT_FILE), doc)
        print(PROMPT_FILE)
        return doc
    if not args.command:
        p.error("Choose rollout, track_b or --render-prompts")
    client = make_client(args)
    opts = dict(policy=args.policy, seed=args.seed, limit=args.limit,
                router_thinking=args.router_thinking, family_workers=args.family_workers)
    if args.command == "rollout":
        rows = rollout(args.manifest, args.out, client, **opts, workers=args.workers,
                       transfer_draws=args.transfer_draws, init_turn0_from=args.init_turn0_from,
                       dump_transcripts=args.dump_transcripts)
    else:
        rows = track_b(args.manifest, args.out, client, **opts)
    print(args.command, args.policy, len(rows), "completed,", client.api_calls,
          "network generations,", client.seed_cache_hits, "imported prefix calls")
    return rows


if __name__ == "__main__":
    main()
