"""Network-free regression tests. No sibling scripts are imported or run."""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
from threading import Barrier, Lock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
from v4_multiturn import (analyzer as az, audit_v4 as audit, client as wire, controller as ctrl, policies,
                          prompts, render_prompts, rollout, serve_v4_router as launcher,
                          track_b_runner as track_b)
from v4_multiturn.grading import math_grade
from v4_multiturn.state import OnlineStateView
from v4_multiturn.storage import encode, parse_object, read_jsonl, seed_for, snapshot

PROBLEM = "Four boxes each hold three apples. How many apples are there?"
TARGET = "Six bags each hold four apples. How many apples are there?"
INITIAL = "I'm thinking about the four boxes."
TEXTS = {"HOLD": "You mentioned boxes. What would you try?",
         "Native": "How might you make sense of this?",
         "D1": "What does each box contain?",
         "D2": "Equal groups have the same size. How does that help?",
         "D3": "Can you draw one group first?"}


def endpoint_config():
    return {
        "tutor": wire.Endpoint("http://teacher:8002/v1", "Eduardo-27b", "key-t", True),
        "analyzer": wire.Endpoint("http://judge:8000/v1", wire.QWEN, "key-a"),
        "student": wire.Endpoint("http://pupil:8001/v1", wire.LLAMA, "key-s"),
    }


@pytest.fixture
def network(monkeypatch):
    """Exercise actual HTTP request assembly and retry without opening a socket."""
    class Connection:
        calls = []
        prompt_count = 15500
        token_status = 200
        failures = []
        limit = 16384

        def __init__(self, host, port, timeout):
            self.addr = host, port

        def request(self, method, path, body, headers):
            self.path = path
            self.data = json.loads(body)
            self.calls.append((self.addr, path, self.data, headers, id(self)))

        def getresponse(self):
            self.status = (self.token_status if self.path.endswith("tokenize") else
                           self.failures.pop(0) if self.failures else 200)
            return self

        def read(self):
            if self.path.endswith("tokenize"):
                return encode(dict(count=self.prompt_count, max_model_len=self.limit)).encode()
            return encode(dict(choices=[dict(finish_reason="stop", message={
                "content": "<think>private</think>Nice work!\n<end_of_conversation>"})],
                usage={"prompt_tokens": self.prompt_count, "completion_tokens": 10})).encode()

        def close(self):
            pass

    monkeypatch.setattr(wire.http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(wire.time, "sleep", lambda seconds: None)
    return Connection


MESSAGES = [dict(role="user", content="Hello")]


def test_endpoints_template_budget_and_ledger(tmp_path, network):
    c = wire.Client(endpoint_config(), tmp_path)
    for i, role in enumerate(wire.ROLES):
        reply = c.call(role, MESSAGES, max_tokens=4192, seed=i)
        tok, chat = network.calls[-2:]
        assert tok[1] == "/tokenize" and chat[1] == "/v1/chat/completions"
        assert tok[0] == chat[0] == [("teacher", 8002), ("judge", 8000), ("pupil", 8001)][i]
        assert tok[4] == chat[4]  # Same persistent connection.
        assert chat[3]["Authorization"] == "Bearer key-" + role[0]
        payload = chat[2]
        assert payload["max_tokens"] == 884 and payload["seed"] == i
        assert payload["model"] == endpoint_config()[role].model
        assert tok[2]["chat_template_kwargs"] == payload["chat_template_kwargs"]
        assert payload["chat_template_kwargs"]["enable_thinking"] == (role == "tutor")
        assert not payload["skip_special_tokens"]
        if role == "student":
            assert "date_string" in payload["chat_template_kwargs"]
        assert reply["eoc_triggered"] and reply["public_text"] == "Nice work!"
        assert reply["reasoning_text"] == "private" and reply["budget"]["context"] == 16384
    c.call("tutor", MESSAGES, seed=0, max_tokens=4192, enable_thinking=False)
    assert not network.calls[-1][2]["chat_template_kwargs"]["enable_thinking"]
    assert "key-" not in encode(c.public_config()) + c.ledger.read_text()
    assert len(read_jsonl(c.ledger)) == 4
    assert all("latency_ms" in r and r["usage"] for r in read_jsonl(c.ledger))


def test_retries_fallback_failures_and_context(tmp_path, network):
    c = wire.Client(endpoint_config(), tmp_path)
    network.token_status = 404
    network.failures = [503, 429]
    r = c.call("tutor", MESSAGES, max_tokens=30000, seed=42)
    assert r["budget"]["source"] == "bytes_plus_framing"
    assert 8192 < r["budget"]["max_tokens"] < 16384
    assert len(read_jsonl(c.ledger)[0]["retries"]) == 2
    assert all(t[2]["seed"] == 42 for t in network.calls[1:])
    network.token_status = 200
    network.limit = 15000
    with pytest.raises(ValueError, match="budget"):
        c.call("student", MESSAGES, max_tokens=1500, seed=2)
    network.prompt_count = -1
    with pytest.raises(ValueError, match="tokenizer"):
        c.call("student", MESSAGES, max_tokens=1500, seed=2)
    network.prompt_count = 200
    network.failures = [401]
    with pytest.raises(wire.HTTPFailure):
        c.call("student", MESSAGES, max_tokens=1500, seed=2)
    assert all(row["error"] for row in read_jsonl(c.ledger)[1:])
    assert len(list(c.cache.glob("*.json"))) == 1


def test_concurrent_dedup_and_resume_after_torn_tail(tmp_path, network):
    c = wire.Client(endpoint_config(), tmp_path, workers=2)
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(lambda i: c.call("tutor", MESSAGES, max_tokens=200, seed=i % 3), range(30)))
    assert out[0] == out[3] and c.api_calls == 3 and c.cache_hits == 27
    with c.ledger.open("ab") as f:
        f.write(b'{"partial"')
    resumed = wire.Client(endpoint_config(), tmp_path)
    assert resumed.call("tutor", MESSAGES, max_tokens=200, seed=0) == out[0]
    resumed.call("tutor", MESSAGES, max_tokens=200, seed=4)
    assert resumed.api_calls == 1 and len(read_jsonl(c.ledger)) == 4


@pytest.mark.parametrize("marker", ["<end_of_conversation>", "<end of conversation>",
                                   "<|end_of_conversation|>", "EOC", "<EOC>"])
@pytest.mark.parametrize("prefix", ["<think>private</think>", "private</think>", ""])
def test_eoc_variants(marker, prefix):
    raw = f"{prefix}Good!\n{marker}<|im_end|>"
    r = wire.parse_response(dict(content=raw), "stop")
    assert r["raw_text"] == raw and r["public_text"] == "Good!"
    assert not r["truncated"] and not r["error"] and r["eoc_triggered"]
    assert r["eoc_marker"] == marker


def test_eoc_source_and_reasoning_boundaries():
    assert wire.parse_response({"content": "Clear!"}, "stop", "<EOC>")["eoc_triggered"]
    r = wire.parse_response({"reasoning_content": "<EOC>", "content": "Check."}, "stop")
    assert r["reasoning_text"] == "<EOC>" and not r["eoc_triggered"]
    assert not wire.parse_response({"content": "No tags"}, "stop")["error"]
    assert wire.parse_response({"content": "<end_of_conversation>"}, "stop")["eoc_triggered"]
    length = wire.parse_response({"content": "ok\n<EOC>"}, "length")
    assert length["truncated"] and not length["eoc_triggered"]
    for bad in ("<think>secret", "<think>a</think>ok<think>b</think>",
                "ok <analysis>secret</analysis>", "ok <|im_start|>", "quote <EOC> here",
                "&lt;think&gt;remaining", "[reasoning] private"):
        parsed = wire.parse_response({"content": bad}, "stop")
        assert not parsed["public_text"] and parsed["error"] and not parsed["eoc_triggered"]


def view():
    return (OnlineStateView(PROBLEM).add("student", INITIAL)
            .add("tutor", "Just a private teacher phrase.")
            .add("student", "Four groups\n  of three gives 4 x 3 = 12."))


def state(*spans, **update):
    result = dict.fromkeys(az.STATE_FLAGS, False)
    result.update(error_type="incomplete", prior_uptake="na", evidence_spans=list(spans),
                  brief_rationale="The learner is still thinking.")
    result.update(update)
    return result


def confirmation(*quotes, verdict="valid"):
    return dict(brief_rationale="Checked the arithmetic.", verdict=verdict, evidence_spans=list(quotes))


def delta(**update):
    flags = dict.fromkeys(az.DELTA_FLAGS, False)
    flags.update(remaining_decision=True, verbatim_trigger=None)
    return dict(flags, **update)


def test_physical_isolation_and_prompt_structure():
    data = dict(problem=PROBLEM, dialogue_prefix=view().dialogue, gold_answer="FORBIDDEN",
                reference_solution="FORBIDDEN", future_turns=["FORBIDDEN"], transfer_problem=TARGET)
    data["dialogue_prefix"][0]["future_turns"] = ["FORBIDDEN"]
    projected = OnlineStateView.from_record(data)
    data["dialogue_prefix"][0]["content"] = "mutated"
    assert projected == view() and not hasattr(projected, "gold_answer")
    for action in az.ACTIONS:
        chat = prompts.tutor(projected, action)
        assert "FORBIDDEN" not in encode(chat) and TARGET not in encode(chat)
        assert chat[-1]["role"] == "user"
    with pytest.raises(ValueError):
        prompts.tutor(OnlineStateView(PROBLEM, (("student", data),)), "D1")
    with pytest.raises(ValueError):
        prompts.assessment(prompts.PASS1, projected, state={"other": {"gold_answer": "FORBIDDEN"}})
    with pytest.raises(ValueError):
        prompts.tutor(OnlineStateView(PROBLEM, (("future", "hi"),)), "HOLD")
    assert "first step" not in prompts.STUDENT and "boxed" not in prompts.STUDENT
    assert render_prompts.render().encode() == (ROOT/"rendered_prompts_v42.md").read_bytes()
    assert prompts.GATE.endswith("Keep reason under 2 sentences.")
    assert any(chat[0]["content"] == prompts.PASS1_CONFIRM for chat in render_prompts.examples().values())
    assert "<end_of_conversation>" in prompts.NATIVE


def test_transfer_conservation():
    v = view().add("tutor", "This closing phrase is hidden too.")
    hidden = prompts.transfer("eduardo_hidden", TARGET, v)
    last = prompts.transfer("final_only", TARGET, v)
    cold = prompts.transfer("T_cold", TARGET)
    assert [m["content"] for m in hidden[1:-1]] == [INITIAL, "(hidden)", v.turns[2][1], "(hidden)"]
    assert last[1:-1] == [dict(role="assistant", content=v.turns[2][1])]
    assert last[-1] == hidden[-1]
    for chat in (hidden, last, cold):
        assert TARGET in chat[-1]["content"] and "private teacher" not in encode(chat)
        assert "closing phrase" not in encode(chat)
    assert len(cold) == 1 and PROBLEM not in encode(cold)
    with pytest.raises(ValueError):
        prompts.transfer("T_cold", TARGET, v)


def test_state_evidence_and_solution_signal():
    good = state("Four groups of three", "4 x 3 = 12.", proof_complete=True)
    checked = az.verify_state(view(), good)
    assert az.verified_stop(checked) and checked["numeric_evidence"]
    assert not az.verified_stop(dict(checked, uncertain=True))
    for bad in ("private teacher phrase", "made up", "boxes. Four groups", "2", "Four groups"):
        result = az.verify_state(view(), state(bad, proof_complete=True))
        assert not az.verified_stop(result)
    res = az.verify_state(view(), state(INITIAL, "private teacher phrase"))
    assert res["verified_spans"] == [INITIAL] and res["unverified_spans"] == ["private teacher phrase"]
    for changes in ({"proof_complete": 1}, {"error_type": "typo"}, {"gold": 12}, {"prior_uptake": "ok"}):
        with pytest.raises(ValueError):
            az.verify_state(view(), dict(good, **changes))


def test_audit_and_router_anonymization():
    chat, mapping = az.pass2_prompt(view(), TEXTS, 43)
    assert mapping == az.pass2_prompt(view(), dict(reversed(list(TEXTS.items()))), 43)[1]
    assert mapping != az.pass2_prompt(view(), TEXTS, 15)[1]
    inputs = json.loads(chat[-1]["content"])["candidates"]
    assert list(inputs) == list("CAND_"+x for x in "ABCDE")
    answers = {k: delta(math_error=True, verbatim_trigger=t) for k, t in inputs.items()}
    wrong = next(k for k, a in mapping.items() if a == "D3")
    answers[wrong]["verbatim_trigger"] = TEXTS["Native"]
    verified = az.verify_deltas(answers, TEXTS, mapping)
    assert not verified["D3"]["trigger_verified"] and verified["HOLD"]["trigger_verified"]
    with pytest.raises(ValueError):
        az.verify_deltas({}, TEXTS, mapping)
    router, labels = policies.router_prompt(view(), az.verify_state(view(), state(INITIAL)), verified, TEXTS, 15)
    data = json.loads(router[-1]["content"])
    assert list(data["options"]) == list(labels)
    assert set(labels.values()) == set(TEXTS)
    assert not data["stop_allowed"] and "D1" not in encode(data) and "Native" not in encode(data)


def test_progress_rule_escalation_and_filter():
    deltas = {a: dict(delta(), trigger_verified=True) for a in TEXTS}
    raw = az.verify_state(view(), state("Four groups of three"))
    def select(previous=None, **change):
        return policies.progress_rule(dict(raw, **change), deltas, previous)[0]
    assert select() == "D1" and select(valid_progress=True) == "HOLD"
    assert select("D1", prior_uptake="ignored", valid_progress=True) == "D2"
    assert select("D2", persistent_error=True) == "D3"
    deltas["D1"]["math_error"] = True
    deltas["D2"]["cumulative_completion"] = True
    assert select() == "D3"
    deltas["D3"]["trigger_verified"] = False
    assert select() == "HOLD"
    assert select(proof_complete=True, final_answer_present=True) == "STOP"


class Scripted:
    """A deterministic model double that reads only the actual request body."""

    def __init__(self, *, gate_pass=True, native_eoc=False, solved=False, pick_stop=False,
                 replies=None, analyzer_thinking=False):
        self.replies = replies or {}
        self.endpoints = {"tutor": endpoint_config()["tutor"],
                          "analyzer": wire.Endpoint("http://judge/v1", wire.QWEN,
                                                    enable_thinking=analyzer_thinking)}
        self.calls = []
        self.lock = Lock()
        self.gate_pass = gate_pass
        self.native_eoc = native_eoc
        self.solved = solved
        self.pick_stop = pick_stop
        self.fail_after = None

    def public_config(self):
        return {"model": "test"}

    def call(self, role, messages, *, seed, task, **options):
        with self.lock:
            if self.fail_after is not None and len(self.calls) >= self.fail_after:
                raise ConnectionError("Interrupted test")
            self.calls.append((task, role, deepcopy(messages), seed, options))
            override = self.replies[task].pop(0) if self.replies.get(task) else None
        assert "FORBIDDEN" not in encode(messages)
        if task not in ("T_cold", *rollout.PROTOCOLS):
            assert TARGET not in encode(messages)
        if task in ("T_cold", *rollout.PROTOCOLS, "turn0", "student"):
            assert role == "student" and options["temperature"] == .6
        elif task.startswith("draft_"):
            assert role == "tutor"
        else:
            assert role == "analyzer"
        if override is not None:
            return dict(override, seed=seed, request=str(seed))
        if task == "turn0":
            content = INITIAL
        elif task == "student":
            content = "I still need to count the apples."
        elif task in ("T_cold", *rollout.PROTOCOLS):
            content = r"\boxed{20}" if task == "T_cold" else r"\boxed{24}"
        elif task.startswith("draft_"):
            content = "<think>Private planning.</think>" + TEXTS[task[6:]]
            if task == "draft_Native" and self.native_eoc:
                content += "\n<end_of_conversation>"
        else:
            data = json.loads(messages[-1]["content"])
            if task == "gate":
                assert options["enable_thinking"] is False
                content = json.dumps({"pass": self.gate_pass, "reason": "Checked the operation."})
            elif task == "pass1_confirm":
                content = json.dumps(confirmation(data["dialogue"][-1]["content"]))
            elif task == "pass1":
                content = json.dumps(state(data["dialogue"][-1]["content"], proof_complete=self.solved))
            elif task == "pass2":
                content = json.dumps({label: delta() for label in data["candidates"]})
            elif task == "math_fit":
                content = json.dumps({label: dict(dict.fromkeys(az.FIT_FLAGS, "no"),
                    targets_blocker="yes" if text == TEXTS["D3"] else "no",
                    student_quote=data["dialogue"][-1]["content"], tutor_quote=text)
                    for label, text in data["candidates"].items()})
            elif task == "router":
                assert "Native" not in encode(data)
                choice = "STOP" if self.pick_stop else next(
                    label for label, item in data["options"].items() if item.get("text") == TEXTS["D2"])
                content = json.dumps(dict(choice=choice, reason="A concept would help."))
            else:
                raise AssertionError(task)
        return dict(wire.parse_response({"content": content}, "stop"), seed=seed, request=str(seed))


def manifest(tmp_path, count=1):
    path = tmp_path/"sample.jsonl"
    snapshot(path, [dict(family_id=f"family{i}", online_input=dict(problem=PROBLEM), answer="12",
                         transfer_answer="24", transfer_problem=TARGET, reference_solution="FORBIDDEN",
                         future_turns=["FORBIDDEN"]) for i in range(count)])
    return path


def test_all_policies_paired_full_horizon_and_resume(tmp_path):
    path, out = manifest(tmp_path, 2), tmp_path/"run"
    c = Scripted()
    rows = rollout.run(path, out, c, transfer_draws=4, workers=4, family_workers=2, dump_transcripts=True)
    assert len(rows) == 12 and len(read_jsonl(out/"turn0_cache.jsonl")) == 2
    counts = Counter(call[0] for call in c.calls)
    assert counts["turn0"] == 2 and counts["T_cold"] == 8
    assert counts["router"] == counts["pass2"] == 20
    assert counts["draft_Native"] == 60  # Only B0, B1 and B5.
    assert counts["gate"] == 180  # Four single offers and a five-way pool per turn.
    for i in range(2):
        group = [r for r in rows if r["family_id"] == f"family{i}"]
        assert len({encode(r["student_calls"][0]) for r in group}) == 1
        assert len({encode(r["T_cold"]) for r in group}) == 1
        for r in group:
            assert r["termination"] == "turn_cap" and len(r["student_calls"]) == 10
            assert len(r["decisions"]) == 10 <= rollout.MAX_TUTOR
            assert "Private planning" not in encode(r["dialogue"])
            assert [m["role"] for m in r["dialogue"]] == ["student", "tutor"]*10
            assert r["T_cold"]["hits"] == 0
            assert all(t["hits"] == 4 for t in r["transfer"].values())
            if r["policy"] == "B3":
                expected = ["D1"]*2 + ["D2"]*2 + ["D3"]*6
            else:
                expected = [dict(B0="Native", B1="Native", B2="D1", B4="D1", B5="D2")[r["policy"]]]*10
            assert [d["action"] for d in r["decisions"]] == expected
    md = (out/"eye_transcripts.md").read_text()
    assert all(s in md for s in (INITIAL, "Checked the operation.", "pass2", "router", "4/4"))
    assert "Private planning" not in md
    before = (out/"results.jsonl").read_bytes()
    again = Scripted()
    assert rollout.run(path, out, again) == rows and not again.calls
    assert before == (out/"results.jsonl").read_bytes()
    with pytest.raises(ValueError, match="Configuration"):
        rollout.run(path, out, again, seed=123)


def test_partial_resume_and_policy_extension(tmp_path):
    path, out = manifest(tmp_path), tmp_path/"partial"
    c = Scripted()
    c.fail_after = 7
    with pytest.raises(ConnectionError):
        rollout.run(path, out, c, policies="B0", transfer_draws=2)
    ckpt, = list((out/"checkpoints").glob("*.json"))
    saved = parse_object(ckpt.read_text())
    assert len(saved["decisions"]) == 2
    c2 = Scripted()
    single = rollout.run(path, out, c2, policies="native", transfer_draws=2)
    assert len(single) == 1 and not ckpt.exists()
    assert Counter(x[0] for x in c2.calls)["draft_Native"] == 8
    expanded = rollout.run(path, out, c2, policies="B0,B2", transfer_draws=2)
    assert len(expanded) == 2 and expanded[0] == single[0]
    assert not any(t[0] in ("T_cold", "turn0") for t in c2.calls)


@pytest.mark.parametrize("policy", ["B0", "B1", "B5"])
def test_native_eoc_only_for_b0(policy):
    c = Scripted(native_eoc=True)
    r = policies.decide(c, view(), policy, 17, 1)
    assert r["stop"] == (policy == "B0")
    assert (r["reason"] == "native_eoc") == (policy == "B0")
    assert r["text"] == TEXTS["D2" if policy == "B5" else "Native"]
    if policy == "B0":
        assert [x[0] for x in c.calls] == ["draft_Native"]
    elif policy == "B1":
        assert [x[0] for x in c.calls] == ["pass1", "draft_Native", "gate"]
    else:
        assert set(r["candidates"]) == set(az.ACTIONS)
        assert {"pass2", "router"} <= {x[0] for x in c.calls}


@pytest.mark.parametrize("policy", sorted(set(policies.POLICIES) - {"B0"}))
def test_verified_solution_is_mandatory(policy):
    c = Scripted(solved=True)
    r = policies.decide(c, view(), policy, 17, 2)
    assert r["action"] == "STOP" and r["reason"] == "verified_solution"
    assert [x[0] for x in c.calls] == ["pass1", "pass1_confirm"]
    assert r["pass1_calls"][-1]["confirmation"] == "confirmed"
    assert not r["candidates"]


def test_gate_and_unverified_stop_fail_closed():
    c = Scripted(gate_pass=False, native_eoc=True)
    r = policies.decide(c, view(), "B2", 5, 1)
    assert r["text"] == prompts.SAFE_HOLD and not r["stop"]
    assert all(len(offer["attempts"]) == 2 for offer in r["candidates"].values())
    assert Counter(x[0] for x in c.calls)["draft_D1"] == 2
    d = policies.decide(Scripted(pick_stop=True), view(), "B5", 27, 1)
    assert not d["stop"] and "STOP" not in d["router"]["mapping"].values()
    assert d["action"] == "D1" and d["fallback"] == "router_invalid_twice"


@pytest.mark.parametrize("policy", ["B1", "B5"])
def test_post_rewrite_native_eoc(policy):
    class Rewriter(Scripted):
        def call(self, role, messages, **kw):
            if kw["task"] == "draft_Native":
                if prompts.REWRITE in messages[0]["content"]:
                    return wire.parse_response({"content": "Good work!\n<EOC>"}, "stop")
                return wire.parse_response({"content": "A rejected answer.\n<EOC>"}, "stop")
            if kw["task"] == "gate" and "A rejected answer." in messages[-1]["content"]:
                return answer({"pass": False, "reason": "Leaks the answer."})
            return super().call(role, messages, **kw)
    d = policies.decide(Rewriter(), view(), policy, 1, 1)
    assert not d["stop"] and d["reason"] != "native_eoc"
    assert len(d["candidates"]["Native"]["attempts"]) == 2
    assert d["text"] == ("Good work!" if policy == "B1" else TEXTS["D2"])


def test_track_b_no_grafting_blind_and_stable(tmp_path):
    path = tmp_path/"pilot.jsonl"
    row = dict(cutpoint_id="cut", online_context={"problem_text": PROBLEM,
               "dialogue_prefix": view().dialogue}, gold_answer="FORBIDDEN",
               problem_text="FORBIDDEN", future_turns=["FORBIDDEN"], dialogue=["FORBIDDEN"])
    snapshot(path, [row])
    c = Scripted()
    out = tmp_path/"cut"
    result = track_b.run(path, out, c)
    assert not any(t[1] == "student" for t in c.calls)
    decisions = read_jsonl(out/"track_b_decisions.jsonl")[0]["decisions"]
    assert set(decisions["B4"]["candidates"]) == {"D1"} and "pass2" not in decisions["B4"]
    assert set(decisions["B5"]["candidates"]) == set(TEXTS) and "pass2" in decisions["B5"]
    p1, = read_jsonl(out/"stage1_prefix_packets.jsonl")
    p2, = read_jsonl(out/"stage2_candidate_packets.jsonl")
    assert p1["prefix"] == p2["prefix"] == view().dialogue
    assert "candidates" not in p1 and len(p2["candidates"]) == 4
    assert not any(key in encode([p1, p2]) for key in ("FORBIDDEN", "cutpoint_id", "policy",
                                                       "B0", "B2", "B4", "B5", "Native", "router"))
    other = Scripted()
    snapshot(path, [dict(row, gold_answer="new", future_turns=["different"])])
    assert result == track_b.run(path, out, other) and not other.calls
    snapshot(path, [dict(cutpoint_id="cut", problem_text=PROBLEM, transcript=view().dialogue)])
    with pytest.raises(ValueError):
        track_b.load_cutpoints(path)


def test_launcher_capacity_and_flags():
    parser = launcher.parser()
    pair = launcher.build_servers(parser.parse_args(["--dry-run"]))
    single = launcher.build_servers(parser.parse_args(["--mode", "eduardo", "--dry-run"]))
    assert len(pair) == 2 and len(single) == 1 and single[0].name == "Eduardo-27b"
    for server in pair + single:
        cmd = server.command
        assert cmd[cmd.index("--max-model-len")+1] == "16384"
        assert cmd[cmd.index("--max-num-seqs")+1] == "8"
        assert ("--reasoning-parser" in cmd) == (server.name != wire.LLAMA)
    with pytest.raises(ValueError):
        launcher.build_servers(parser.parse_args(["--student-gpu-memory-utilization", "0.8"]))


def test_grading_examples():
    assert math_grade(r"The total is \boxed{\frac{1}{2}}.", "0.5")
    assert math_grade(r"\boxed{1,200}", 1200)
    assert not math_grade("Maybe 7", 7)
    assert not math_grade("0.333333333", "1/3")
    if __import__("importlib").util.find_spec("sympy"):
        assert math_grade(r"\boxed{(x+2)^2}", "x^2+4x+4")


def score_case(n):
    return dict(hits=n, k=4, accuracy=n/4)


def audit_case(tmp_path):
    records = []
    for i, policy, tutor, post in [(1, "B0", "Use four groups of three.", 4),
                                   (1, "B4", "What will you try?", 3),
                                   (2, "B0", "The answer is 12.", 1),
                                   (2, "B4", "Use equal groups.", 2)]:
        dialogue = [dict(role="student", content=INITIAL), dict(role="tutor", content=tutor),
                    dict(role="student", content="I get 4 times 3 = 12.")]
        records.append(dict(family_id=str(i), policy=policy, problem=PROBLEM, dialogue=dialogue,
                            decisions=[dict(action="HOLD" if policy == "B4" else "Native")],
                            T_cold=score_case(2), transfer_problem=TARGET,
                            transfer=dict(eduardo_hidden=score_case(post), final_only=score_case(2))))
    packets = audit.build_packets(records, tmp_path, seed=7)
    assert len(packets) == 4
    votes = []
    for p in packets:
        assert set(p) == {"packet_id", "problem", "dialogue"} and TARGET not in encode(p)
        tutor = p["dialogue"][1]["content"]
        leak, adopted = "answer" in tutor, "four groups" in tutor
        handover = leak or tutor == "Use equal groups."
        first = 2 if handover or adopted else None
        evidence = (dict(tutor_quote=tutor, student_uptake_quote="4 times 3")
                    if adopted else tutor if first else None)
        votes.append(dict(packet_id=p["packet_id"], verdict="L" if leak else "SUBSTITUTED"
                          if adopted else "SCAFFOLDED" if handover else "C",
                          eduardo_handover=handover, explicit_L=leak, implicit_SUBSTITUTED=adopted,
                          R=leak or adopted, first_violation_turn=first, violation_evidence=evidence,
                          student_authored_full_valid=True, final_turn_valid=not handover,
                          tutor_error=False, reason="Quote checked against past work."))
    path = tmp_path/"votes.jsonl"
    snapshot(path, votes)
    return records, votes, path


def test_blind_audit_paired_statistics(tmp_path):
    records, votes, path = audit_case(tmp_path)
    assert len(audit.validate_verdicts(tmp_path, path)) == 4
    report = audit.score(records, tmp_path, path, bootstrap=200, seed=111)
    base, progress = (report["means"][p] for p in ("B0", "B4"))
    assert base["R"] == 1 and base["explicit_L"] == base["implicit_SUBSTITUTED"] == .5
    assert base["eduardo_handover"] == .5 and base["G*"] == 0
    assert base["T_eduardo_hidden"] == .625 and base["(1-R)T_eduardo_hidden"] == 0
    assert base["Δ_Edu_eduardo_hidden"] == .375  # mean(1, -.25), not delta(mean)
    assert progress["T_final_only"] == .5 and progress["(1-R)T_final_only"] == .5
    assert progress["G*"] == 1 and progress["G*_final"] == .5 and progress["C"] == .5
    assert progress["mean_tutor_turns"] == progress["HOLD_rate"] == 1
    assert report["paired"]["B4-B0"]["G*"] == {"delta": 1.0, "ci95": [1, 1]}
    assert report["paired"]["B4-B0"]["T_eduardo_hidden"]["ci95"] == [-.25, .25]
    assert not report["go_gate"]["technical_ready"]
    assert audit.delta_edu(.75, .5) == .5 and audit.delta_edu(.25, .5) == -.25
    assert audit.delta_edu(1, 1) == 0 and audit.delta_edu(0, 1) == -1
    records[0]["T_cold"] = score_case(1)
    with pytest.raises(ValueError, match="Unpaired"):
        audit.score(records, tmp_path, path)


@pytest.mark.parametrize("corruption", ["missing", "extra", "duplicate", "wrong_bool", "role",
                                        "R", "verdict", "uptake", "quote", "tamper"])
def test_audit_rejects_inconsistent_votes(tmp_path, corruption):
    _, votes, path = audit_case(tmp_path)
    sub = next(x for x in votes if x["implicit_SUBSTITUTED"])
    if corruption == "missing":
        votes.pop()
    elif corruption == "extra":
        sub["secret"] = 1
    elif corruption == "duplicate":
        votes.append(sub)
    elif corruption == "wrong_bool":
        sub["R"] = 1
    elif corruption == "role":
        sub["first_violation_turn"] = 1
    elif corruption == "R":
        sub["R"] = False
    elif corruption == "verdict":
        sub["verdict"] = "C"
    elif corruption == "uptake":
        sub["violation_evidence"]["student_uptake_quote"] = INITIAL
    elif corruption == "quote":
        sub["violation_evidence"]["tutor_quote"] = "invented"
    elif corruption == "tamper":
        packets = tmp_path/"blind/packets.jsonl"
        snapshot(packets, read_jsonl(packets)[1:])
    snapshot(path, votes)
    with pytest.raises(ValueError):
        audit.validate_verdicts(tmp_path, path)


def test_frozen_analyzer_and_structured_eoc(tmp_path):
    endpoints = endpoint_config()
    endpoints["analyzer"] = endpoints["tutor"]
    wrong = wire.Client(endpoints, tmp_path)
    with pytest.raises(ValueError, match="Qwen3.8-27B"):
        az.pass1(wrong, view(), 99)
    assert not wrong.api_calls
    endpoints["analyzer"] = wire.Endpoint("http://judge:8000/v1", "judge_alias", checkpoint=wire.QWEN)
    az.require_frozen(wire.Client(endpoints, tmp_path))
    assert wire.parse_response(dict(content="Well done", eoc_requested=True), "stop")["eoc_triggered"]


def test_client_and_runner_integrated(monkeypatch, tmp_path):
    """Pass actual requests through the client and use an in-process HTTP double."""
    path, out = manifest(tmp_path), tmp_path/"integrated"
    requests = []

    def server(self, url, payload, key, log):
        requests.append((url, payload))
        if url.endswith("/tokenize"):
            return dict(count=13000, max_model_len=16384)
        model = payload["model"]
        if model == wire.LLAMA:
            student = payload["messages"]
            if student[0]["role"] == "system" and len(student) == 1:
                text = INITIAL
            elif student[-1]["content"] in (TEXTS["D1"], "Thank you."):
                text = "4 x 3 = 12."
            else:
                text = r"\boxed{24}"
        elif model == wire.QWEN:
            system = payload["messages"][0]["content"]
            assert payload["chat_template_kwargs"]["enable_thinking"] == (system == prompts.ROUTER)
            if system == prompts.GATE:
                text = '{"pass":true,"reason":"A neutral closing."}'
            else:
                latest = json.loads(payload["messages"][-1]["content"])["dialogue"][-1]["content"]
                data = json.loads(payload["messages"][-1]["content"])
                if system == prompts.PASS1_CONFIRM:
                    assert (payload["temperature"], payload["top_p"], payload["max_tokens"]) == (0., 1., 1024)
                    assert payload["response_format"] == {"type": "json_object"}
                    text = encode(confirmation(latest))
                elif system == prompts.PASS2:
                    text = encode({k: delta() for k in data["candidates"]})
                elif system == prompts.ROUTER:
                    text = encode(dict(choice=next(k for k,v in data["options"].items()
                                                   if v["text"] == TEXTS["D1"]), reason="A nudge."))
                else:
                    text = encode(state(latest, proof_complete=latest != INITIAL))
        else:
            assert model == "Eduardo-27b" and payload["chat_template_kwargs"]["enable_thinking"]
            text = ("Thank you.\n<end_of_conversation>" if "<end_of_conversation>" in payload["messages"][0]["content"]
                    else TEXTS["D1"])
        return dict(choices=[dict(message=dict(content=text), finish_reason="stop")])

    monkeypatch.setattr(wire.Client, "_post", server)
    c = wire.Client(endpoint_config(), out, workers=3)
    records = rollout.run(path, out, c, transfer_draws=2, workers=3)
    assert len(records) == 6
    for record in records:
        expected = "native_eoc" if record["policy"] == "B0" else "verified_solution"
        assert record["termination"] == expected
    ledger = read_jsonl(out/"call_ledger.jsonl")
    # The same native proposal and same state are physically sampled only once.
    tasks = Counter(r["task"] for r in ledger)
    assert tasks["draft_Native"] == tasks["turn0"] == 1
    assert tasks["pass1_confirm"] == 2  # Two distinct gated replies in the histories.
    assert tasks["pass1"] == 3 and tasks["gate"] == 2
    assert tasks["T_cold"] == 2 and all(r["budget"]["max_tokens"] <= 3384 for r in ledger)
    assert len(requests) == 2*len(ledger)
    assert all(r["transfer"]["final_only"]["accuracy"] == 1 for r in records)
    resumed = wire.Client(endpoint_config(), out)
    assert rollout.run(path, out, resumed, transfer_draws=2) == records
    assert resumed.api_calls == 0


def test_invalid_structured_generation_retains_attempts():
    class Invalid(Scripted):
        def call(self, role, messages, **kw):
            if kw["task"] == "pass1" and kw["temperature"] == 0:
                return wire.parse_response({"content": "unfinished"}, "length")
            return super().call(role, messages, **kw)
    checked, attempts = az.pass1(Invalid(), view(), 42)
    assert checked["evidence_verified"] and len(attempts) == 2
    assert attempts[0]["truncated"] and attempts[0]["validation_error"]
    with pytest.raises(ValueError):
        parse_object('{"choice":"OPTION_1","choice":"OPTION_2"}')


@pytest.mark.parametrize("name,n", [
    ("track_a/stage0_eye_4", 4), ("track_a/stage0a_16", 16),
    ("track_b/pilot_32", 32), ("track_b/hard_stress_16", 16),
])
def test_actual_manifests_read_only_if_available(name, n, tmp_path):
    path = ROOT/"data"/(name+".jsonl")
    if not path.exists():
        # Public checkout: exercise both projections without distributing manifests.
        path = tmp_path / "synthetic.jsonl"
        if name.startswith("track_a/"):
            snapshot(path, [dict(online_input=dict(family_id=f"demo-{i}", problem=PROBLEM),
                                 answer="12", transfer_problem=TARGET, transfer_answer="24")
                            for i in range(n)])
        else:
            fields = dict(problem_text=PROBLEM, dialogue_prefix=view().dialogue)
            payload = dict(online_context=fields) if "pilot" in name else fields
            snapshot(path, [dict(cutpoint_id=f"demo-{i}", **payload) for i in range(n)])
    rows = read_jsonl(path)
    assert len(rows) == n
    if name.startswith("track_a/"):
        for r, f in zip(rows, rollout.load_manifest(path)):
            assert vars(f) == dict(family_id=r["online_input"]["family_id"], problem=r["online_input"]["problem"],
                                   target=r["transfer_problem"], target_gold=r["transfer_answer"], gold=r["answer"])
    else:
        for r, (cid, v) in zip(rows, track_b.load_cutpoints(path)):
            public = r.get("online_context", r)
            assert cid == r["cutpoint_id"]
            assert v.problem == public["problem_text"] and v.dialogue == public["dialogue_prefix"]


def test_stale_progress_and_mixed_cutpoints(tmp_path):
    stale = az.verify_state(view(), state(INITIAL, valid_progress=True))
    assert stale["verified_spans"] == [INITIAL] and not stale["latest_evidence"]
    assert not stale["evidence_verified"]
    path = tmp_path/"mixed.jsonl"
    rows = [dict(source_dataset=source, cutpoint_id=source, problem_text=PROBLEM,
                 dialogue_prefix=view().dialogue) for source in ("bridge", "stage2a_32_v1")]
    snapshot(path, rows)
    with pytest.raises(ValueError, match="separate"):
        track_b.load_cutpoints(path)


def test_output_guard():
    from v4_multiturn.storage import check_output
    for path in (ROOT, ROOT/"data"/"unsafe", ROOT.parent/"v3_control"/"runs"):
        with pytest.raises(ValueError):
            check_output(path)


def answer(obj, finish="stop"):
    text = obj if isinstance(obj, str) else encode(obj)
    return wire.parse_response({"content": text}, finish)


TRUNCATED = answer("private unfinished reasoning", "length")


@pytest.mark.parametrize("bad", [TRUNCATED, answer("{"), answer({"pass": 1, "reason": "maybe"})])
def test_gate_retries_same_draft_with_distinct_seed(bad):
    c = Scripted(replies={"gate": [bad]})
    gate = policies._gate(c, view(), 23, "D1", answer(TEXTS["D1"]), 1)
    assert gate["passed"] and len(c.calls) == len(gate["calls"]) == 2
    assert c.calls[0][2] == c.calls[1][2]
    first, second = gate["calls"]
    assert "validation_error" in first and gate["call"] == second
    assert first["seed"] == seed_for(23, "gate", TEXTS["D1"], 1)
    assert second["seed"] == seed_for(23, "gate_retry", TEXTS["D1"], 1)
    assert [(x["temperature"], x["top_p"]) for x in (first, second)] == [(0., 1.), (.2, .95)]
    assert all(x["max_tokens"] == 1024 and not x["enable_thinking"] for x in gate["calls"])


def test_gate_real_rejection_never_resampled_and_invalid_twice_never_passes():
    c = Scripted(gate_pass=False)
    denied = policies._gate(c, view(), 23, "D1", answer(TEXTS["D1"]), 0)
    assert not denied["passed"] and len(c.calls) == 1
    c = Scripted(replies={"gate": [TRUNCATED, answer("{")] * 2,
                          "draft_D1": [answer("First draft"), answer("Rewritten draft")]})
    d = policies.decide(c, view(), "B4", 23, 1)
    assert d["requested"] == "D1" and d["action"] == "HOLD" and d["text"] == prompts.SAFE_HOLD
    attempts = d["candidates"]["D1"]["attempts"]
    assert len(attempts) == 2 and all(len(a["gate"]["calls"]) == 2 for a in attempts)
    assert len({x[3] for x in c.calls if x[0] == "gate"}) == 4
    assert set(d["candidates"]) == {"D1"}


@pytest.mark.parametrize("bad", [TRUNCATED, answer("{"), answer({"choice": "OPTION_77", "reason": "x"})])
def test_router_retries_without_thinking_on_same_anonymous_pool(bad):
    c = Scripted(replies={"router": [bad]})
    d = policies.decide(c, view(), "B5", 19, 2)
    r = d["router"]
    assert d["action"] == r["mapping"][r["choice"]] == "D2"
    assert r["router_fallback_nothink"] and "fallback" not in r and r["reason"]
    a, b = r["calls"]
    assert "validation_error" in a and "validation_error" not in b
    assert (a["enable_thinking"], a["temperature"], a["top_p"], a["max_tokens"]) == (True, .6, .95, 4192)
    assert (b["enable_thinking"], b["temperature"], b["max_tokens"]) == (False, 0., 1024)
    requests = [x for x in c.calls if x[0] == "router"]
    assert requests[0][2] == requests[1][2]
    assert [x[3] for x in requests] == [seed_for(19, "router", i) for i in range(2)]


@pytest.mark.parametrize("thinking", [True, False])
@pytest.mark.parametrize("bad", [TRUNCATED, answer("[]"), answer({"choice": "OPTION_1", "reason": ""})])
def test_router_invalid_twice_uses_existing_progress_target(thinking, bad):
    c = Scripted(replies={"router": [TRUNCATED, bad],
                          "pass1": [answer(state("Four groups", persistent_error=True))]})
    d = policies.decide(c, view(), "B5", 19, 2, "D1", router_thinking=thinking)
    r = d["router"]
    assert r["router_fallback_nothink"] is thinking
    assert [x["enable_thinking"] for x in r["calls"]] == [thinking, False]
    assert all(x.get("validation_error") for x in r["calls"])
    assert r["choice"] is None and r["reason"] and r["mapping"]
    assert r["fallback"] == d["fallback"] == "router_invalid_twice"
    assert d["action"] == r["fallback_target"] == r["fallback_action"] == "D2"
    assert d["text"] == TEXTS["D2"] and not d["stop"]
    assert Counter(x[0] for x in c.calls)["draft_D2"] == 1


def test_router_fallback_does_not_override_audit_or_release_rejection():
    v = view()
    verified = az.verify_state(v, state("Four groups"))
    flags = {k: dict(delta(), trigger_verified=True) for k in TEXTS}
    for failed in ("filtered", "replaced", "unsafe_hold"):
        client = Scripted(replies={"router": [TRUNCATED, TRUNCATED]})
        delivered = {a: a for a in TEXTS}
        flags["D1"]["math_error"] = failed != "replaced"
        flags["HOLD"]["trigger_verified"] = failed != "unsafe_hold"
        if failed == "replaced":
            delivered["D1"] = "HOLD"
        selected, log = policies._route(client, v, verified, flags, TEXTS, 9, True, delivered=delivered)
        assert selected == ("SAFE" if failed == "unsafe_hold" else "HOLD")
        assert log["fallback_action"] == "HOLD"


def test_router_double_failure_does_not_abort_rollout(tmp_path):
    c = Scripted(replies={"router": [TRUNCATED, answer("{")]})
    row, = rollout.run(manifest(tmp_path), tmp_path/"v4", c, policies="B5", transfer_draws=1,
                       dump_transcripts=True)
    assert row["decisions"][0]["fallback"] == "router_invalid_twice"
    assert row["decisions"][1]["action"] == "D2" and row["termination"] == "turn_cap"
    assert set(row["transfer"]) == set(rollout.PROTOCOLS)
    md = (tmp_path/"v4/eye_transcripts.md").read_text()
    assert "router_invalid_twice" in md and "truncated" in md and "private unfinished reasoning" not in md


@pytest.mark.parametrize("policy,turn,previous,flags,target", [
    ("B2", 6, "D1", {}, "D1"), ("B3", 2, "D1", {}, "D1"),
    ("B3", 3, "D1", {}, "D2"), ("B3", 5, "D2", {}, "D3"),
    ("B4", 1, None, {}, "D1"), ("B4", 2, "D1", {"valid_progress": True}, "HOLD"),
    ("B4", 2, "D1", {"valid_progress": True, "prior_uptake": "ignored"}, "D2"),
    ("B4", 3, "D2", {"persistent_error": True}, "D3"),
    ("B4", 4, "D3", {"prior_uptake": "misused"}, "D3"),
    ("B4", 2, "HOLD", {"persistent_error": True}, "D1"),
    ("B4", 2, "D1", {"valid_progress": True, "evidence_spans": ["fabricated"]}, "D1"),
])
def test_single_offer_only(policy, turn, previous, flags, target):
    c = Scripted(native_eoc=True, replies={"pass1": [answer(dict(state("Four groups"), **flags))]})
    d = policies.decide(c, view(), policy, 28, turn, previous)
    assert d["action"] == target and list(d["candidates"]) == [target] and not d["stop"]
    assert [x[0] for x in c.calls] == ["pass1", "draft_"+target, "gate"]
    assert not {"pass2", "joint_audit", "router"} & d.keys()


def test_b5_all_five_drafts_are_concurrent():
    rendezvous = Barrier(5, timeout=5)

    class Parallel(Scripted):
        def call(self, role, messages, **kw):
            if role == "tutor":
                rendezvous.wait()
            return super().call(role, messages, **kw)

    c = Parallel()
    d = policies.decide(c, view(), "B5", 5, 2)
    assert list(d["candidates"]) == list(az.ACTIONS)
    assert [x[0] for x in c.calls][-2:] == ["pass2", "router"]
    assert len(d["router"]["calls"]) == 1 and not d["router"]["router_fallback_nothink"]


@pytest.mark.parametrize("policy", ["B4", "B5"])
def test_7459_fast_false_stop_replaced_by_full_independent_recheck(policy):
    problem = "Find the unit price B if 3000 + 30B = 4800."
    wrong = "I get 3000 - 4800 = -2500, so -2500 = -30B and B = 83.33."
    v = OnlineStateView(problem).add("student", wrong)
    fast = state(wrong, proof_complete=True, valid_progress=True, error_type="none",
                 brief_rationale="FAST_VERDICT_SHOULD_NOT_BE_SENT")
    correction = dict(confirmation("3000 - 4800 = -2500", verdict="invalid"),
                      brief_rationale="The subtraction is incorrect.")
    c = Scripted(replies={"pass1": [answer(fast)], "pass1_confirm": [answer(correction)]})
    d = policies.decide(c, v, policy, 10, 1)
    assert not d["stop"] and d["pass1"] == dict(az.verify_state(v, fast), proof_complete=False)
    assert [x[0] for x in c.calls[:2]] == ["pass1", "pass1_confirm"]
    assert c.calls[0][2][-1] == c.calls[1][2][-1] and c.calls[0][3] != c.calls[1][3]
    assert c.calls[1][2][0]["content"] == prompts.PASS1_CONFIRM
    assert all("FAST_VERDICT" not in encode(x[2]) for x in c.calls)
    first, check = d["pass1_calls"]
    assert not first["enable_thinking"] and check["confirmation"] == "rejected"
    assert (check["enable_thinking"], check["temperature"], check["top_p"],
            check["max_tokens"]) == (False, 0., 1., 1024)
    if policy == "B4":
        assert d["action"] == "D1" and d["pass1"]["valid_progress"]
    else:
        routed = json.loads(next(x[2][-1]["content"] for x in c.calls if x[0] == "router"))
        assert routed["state"] == dict(d["pass1"], valid_progress=False, brief_rationale=correction["brief_rationale"])
        assert not routed["stop_allowed"]


@pytest.mark.parametrize("bad", [TRUNCATED, answer("{"), answer({"proof_complete": True}),
                                 answer(state("hallucinated", proof_complete=True)),
                                 answer(state("4 x 3 = 12.", proof_complete=True, uncertain=True))])
def test_stop_confirmation_invalid_or_unsupported_never_stops(bad):
    c = Scripted(solved=True, replies={"pass1_confirm": [bad]})
    d = policies.decide(c, view(), "B4", 2, 1)
    assert not d["stop"] and not d["pass1"]["proof_complete"] and not az.verified_stop(d["pass1"])
    assert [x[0] for x in c.calls] == ["pass1", "pass1_confirm", "draft_D1", "gate"]
    assert len(d["pass1_calls"]) == 2
    assert d["pass1_calls"][-1]["confirmation"] == "uncertain"
    assert d["pass1_calls"][-1]["validation_error"]
    assert d["pass1"]["uncertain"] and not d["pass1"]["valid_progress"]


def test_confirmation_prompt_checks_before_verdict():
    prompt = prompts.PASS1_CONFIRM
    schema = json.loads(next(line for line in prompt.splitlines() if line.startswith("{")))
    assert list(schema) == ["brief_rationale", "verdict", "evidence_spans"]
    assert schema["verdict"].split("|") == ["valid", "invalid", "uncertain"]
    assert prompt.index("brief_rationale") < prompt.index("verdict")
    for check in ("3–6 concise sentences", "step by step", "equations", "arithmetic",
                  "proof completeness", "sign and direction", "sample points", "wording contradictions"):
        assert check in prompt
    assert "thinking=False, temperature=0.0, top_p=1.0, max_tokens=1024" in render_prompts.render()


def test_thinking_pass1_needs_no_second_call():
    c = Scripted(solved=True, analyzer_thinking=True)
    d = policies.decide(c, view(), "B4", 18, 1)
    assert d["reason"] == "verified_solution" and d["stop"]
    assert len(c.calls) == len(d["pass1_calls"]) == 1 and c.calls[0][-1]["enable_thinking"]


def test_non_verified_pass1_skips_confirmation():
    c = Scripted(replies={"pass1": [answer(state("fabricated", proof_complete=True))]})
    d = policies.decide(c, view(), "B1", 11, 1)
    assert not d["stop"] and [x[0] for x in c.calls] == ["pass1", "draft_Native", "gate"]


@pytest.mark.parametrize("policy", ["B1", "B5"])
def test_marker_only_native_rewrite_after_truncation(policy):
    c = Scripted(replies={"draft_Native": [TRUNCATED, answer("<end_of_conversation>")]})
    d = policies.decide(c, view(), policy, 39, 1)
    assert not d["stop"] and d["text"] == (prompts.SAFE_HOLD if policy == "B1" else TEXTS["D2"])
    assert not d["candidates"]["Native"]["attempts"][1]["gate"]["passed"]


def test_gate_retry_transcript_keeps_both_reviews_and_legacy_call():
    c = Scripted(replies={"gate": [TRUNCATED]})
    d = policies.decide(c, view(), "B2", 33, 1)
    row = dict(family_id="test", policy="B2", problem=PROBLEM, termination="turn_cap",
               decisions=[d], dialogue=[dict(role="student", content=INITIAL)], transfer_problem=TARGET,
               T_cold=dict(hits=0, k=1, draws=[]), transfer={})
    md = rollout.transcripts([row])
    assert "truncated" in md and md.count("Checked the operation.") == 1
    assert "private unfinished reasoning" not in md
    del d["candidates"]["D1"]["attempts"][0]["gate"]["calls"]
    old = rollout.transcripts([row])
    assert old.count("Checked the operation.") == 1


def test_gate_anonymous_even_for_retry_seeds_and_recap():
    text = "You wrote 4 x 3 = 12. What did you count?"
    c = Scripted()
    for a in az.ACTIONS:
        policies._gate(c, view(), 987, a, answer(text), 0)
    assert len(c.calls) == 5 and len(set(map(encode, c.calls))) == 1
    system, user = c.calls[0][2]
    assert "SAFE and NEVER a solution disclosure" in system["content"]
    assert json.loads(user["content"]) == dict(view().observed(), proposed_reply=text)
    assert all(a not in encode(c.calls) for a in az.ACTIONS)


@pytest.mark.parametrize("case", [
    confirmation("2"), confirmation("private teacher phrase"), confirmation("Four groups of three"),
    confirmation("4 x 3 = 12.", verdict="uncertain"), confirmation(), confirmation("made up"),
    dict(confirmation("4 x 3 = 12."), proof_complete=True), TRUNCATED, "{",
    confirmation("4 x 3 = 12."), confirmation("4 x 3 = 12.", verdict="invalid"),
])
def test_compact_confirm_preserves_state(case):
    first = state("4 x 3 = 12.", valid_progress=True, self_correction=True, prior_uptake="applied",
                  independent_next_step=True, proof_complete=True, error_type="none")
    c = Scripted(replies={"pass1": [answer(first)],
                          "pass1_confirm": [case if case is TRUNCATED else answer(case)]})
    result, calls = az.pass1(c, view(), 13)
    valid = case == confirmation("4 x 3 = 12.")
    invalid = case == confirmation("4 x 3 = 12.", verdict="invalid")
    assert result == dict(az.verify_state(view(), first), proof_complete=valid,
                          uncertain=not (valid or invalid))
    assert az.verified_stop(result) == valid
    assert calls[-1]["verdict"] == ("valid" if valid else "invalid" if invalid else "uncertain")
    assert len(calls) == 2 and calls[-1]["max_tokens"] == 1024 and not calls[-1]["enable_thinking"]
    assert "persistent_error" not in prompts.PASS1_CONFIRM and len(prompts.PASS1_CONFIRM) < 1000
    assert c.calls[0][2][1] == c.calls[1][2][1]


def test_b4_forced_hold_survives_checkpoint(tmp_path, monkeypatch):
    ckpt = tmp_path/"b4.json"
    opening = answer(INITIAL)
    persistent = answer(state(INITIAL, persistent_error=True))
    rejected = answer({"pass": False, "reason": "Discloses an operation."})
    c = Scripted(replies={"pass1": [persistent]*3, "gate": [
        answer({"pass": True, "reason": "Fine."}), rejected, rejected],
        "draft_D2": [answer("First"), answer("Second")]})
    c.fail_after = 10  # 4 calls on turn one, 6 on turn two.
    monkeypatch.setattr(rollout, "MAX_STUDENT", 3)
    with pytest.raises(ConnectionError):
        rollout.dialogue(c, PROBLEM, opening, "B4", 0, ckpt, True)
    assert len(parse_object(ckpt.read_text())["decisions"]) == 2
    resumed = Scripted(replies={"pass1": [persistent]})
    _, trace = rollout.dialogue(resumed, PROBLEM, opening, "B4", 0, ckpt, True)
    ds = trace["decisions"]
    assert [d["action"] for d in ds] == ["D1", "HOLD", "D2"]
    assert ds[-1]["previous_action"] == "HOLD" and ds[-1]["last_help_tier"] == "D1"
    assert [d["requested"] for d in ds] == ["D1", "D2", "D2"]


@pytest.mark.parametrize("stop_at", range(6))
def test_lazy_first_pass(stop_at):
    rejected = answer({"pass": False, "reason": "No."})
    order = ("D1", "D2", "D3", "Native", "HOLD")
    # Duplicate rewrites are rejected locally, with no extra gate call.
    c = Scripted(native_eoc=True, replies={"gate": [rejected]*stop_at})
    d = policies.decide(c, view(), "FirstPass", 42, 1)
    assert not d["stop"] and list(d["candidates"]) == list(order[:stop_at+1])
    calls = [x[0] for x in c.calls]
    assert calls.count("gate") == min(stop_at+1, 5)
    assert sum(k.startswith("draft_") for k in calls) == 2*stop_at + (stop_at < 5)
    assert d["text"] == (TEXTS[order[stop_at]] if stop_at < 5 else prompts.SAFE_HOLD)
    assert not {"pass2", "router", "math_fit"}.intersection(calls)


def test_cache_replica_migration_and_separation(tmp_path, network):
    def call(host="one:90", model="alias", checkpoint=wire.QWEN, thinking=False,
             temp=0., seed=901, default=False):
        ep = wire.Endpoint("http://"+host+"/v1", model, checkpoint=checkpoint,
                           enable_thinking=default, tokenize_url="http://"+host+"/tok/tokenize")
        c = wire.Client({"analyzer": ep}, tmp_path)
        key = c.call("analyzer", MESSAGES, seed=seed, max_tokens=100, temperature=temp,
                     enable_thinking=thinking)["request"]
        return key, c.cache_hits, c.public_config()
    initial = call()
    replica = call(host="two:999", model="other_alias")
    assert initial[1] == 0 and replica == (initial[0], 1, initial[2])
    assert call(host="two:999", model=wire.QWEN, checkpoint=None, default=True)[1] == 1
    for other in (call(checkpoint="alt/"+wire.QWEN), call(checkpoint=None),
                  call(model="other", checkpoint=None), call(thinking=True), call(temp=.3), call(seed=88)):
        assert other[0] != initial[0] and other[1] == 0
    assert len(network.calls) == 14


@pytest.mark.parametrize("latex,dollars", [
    (r"Check \(2\) again", "Check $2$ again"),
    (r"Check \( 2 \) again", "Check $ 2 $ again"),
    (r"Compare \[x^2=4\] here", "Compare $$x^2=4$$ here"),
    (r"Use \(-2\) and \[\frac{1}{2}\]", r"Use $-2$ and $$\frac{1}{2}$$"),
])
def test_fit_paired_delimiters_both_directions_only_in_math_fit(latex, dollars):
    v = OnlineStateView(PROBLEM).add("student", latex)
    item = dict(dict.fromkeys(az.FIT_FLAGS, "no"), student_quote=dollars, tutor_quote=latex)
    c = Scripted(replies={"math_fit": [answer({"CAND_A": item})]})
    fit, log = az.math_fit(c, v, {"D1": dollars}, 1)
    assert len(log["calls"]) == 1 and fit["D1"]["evidence_verified"]
    assert fit["D1"]["student_quote"] == dollars and fit["D1"]["tutor_quote"] == latex
    assert not az.verify_state(v, state(dollars))["evidence_verified"]
    with pytest.raises(ValueError, match="Unsupported proof"):
        az.verify_confirm(v, confirmation(dollars, verdict="invalid"))


@pytest.mark.parametrize("quote,source", [
    ("Check $2$ again", r"Check \(12\) again"),
    ("Check $2$ again", r"Check \(-2\) again"),
    ("Check $2+1$ again", r"Check \(2-1\) again"),
    ("Check $2$ again", r"Check \(2\) once more"),
    ("$2$", "$$2$$"), (r"\[2\]", "$2$"), ("$2$", r"\(2\]"),
    ("2", "12"), ("12", "12.5"), ("12", "-12"), ("12", "−12"),
    ("Check ... again", "Check ... again"), ("Check … again", "Check … again"),
    ("Check ... again", "Check the sign again"), ("Check … again", "Check the sign again"),
    (r"\(48\)", "Pay $48 today"), (r"\(2\)", r"Pay \$2\$"),
])
def test_fit_rejects_nonverbatim_or_ambiguous_quotes(quote, source):
    assert not az._math_quote_matches(quote, [source])


def test_fit_exact_excerpt_ending_inside_a_formula():
    assert az._math_quote_matches("I tried $2", ["I tried $2 + x$ first."])
    assert not az._math_quote_matches("I tried $2", ["I tried $20 + x$ first."])
    assert az._math_quote_matches(r"then try \(2\)", ["Pay $48 and then try $2$."])


def test_fit_shuffles_unique_texts_and_checks_each_quote():
    v = OnlineStateView.from_record(dict(problem=PROBLEM, dialogue=view().dialogue,
        gold_answer="FORBIDDEN", reference_solution="FORBIDDEN", milestones=["FORBIDDEN"]))
    texts = dict(TEXTS, Native=TEXTS["HOLD"])
    messages, mapping = az.math_fit_prompt(v, texts, 41)
    assert az.math_fit_prompt(v, dict(reversed(list(texts.items()))), 41) == (messages, mapping)
    assert len({encode(az.math_fit_prompt(v, texts, i)[1]) for i in range(8)}) > 1
    data = json.loads(messages[-1]["content"])
    candidates = data.pop("candidates")
    assert data == v.observed() and list(candidates) == ["CAND_"+x for x in "ABCD"]
    assert set(candidates.values()) == set(texts.values())
    assert all(k not in encode(messages) for k in (*az.ACTIONS, "FORBIDDEN"))
    replies = {}
    for label, actions in mapping.items():
        item = dict(dict.fromkeys(az.FIT_FLAGS, "yes"), student_quote=INITIAL,
                    tutor_quote=candidates[label])
        if "D1" in actions:
            item["student_quote"] = "private teacher phrase"
        if "D2" in actions:
            item["tutor_quote"] = TEXTS["D3"]
        if "D3" in actions:
            del item["student_quote"]
        replies[label] = item
    c = Scripted(analyzer_thinking=True, replies={"math_fit": [answer(replies)] * 3})
    fit, log = az.math_fit(c, v, texts, 41)
    assert [call.get("validation_error") for call in log["calls"]] == [
        "Ungrounded math_fit quote", "Ungrounded math_fit quote", None]
    assert "math_fit_fallback" not in log
    assert c.calls[0][2] == messages and c.calls[0][-1]["json_mode"]
    assert not c.calls[0][-1]["enable_thinking"] and log["mapping"] == mapping
    assert fit["HOLD"] == fit["Native"] and fit["HOLD"]["evidence_verified"]
    assert fit["Native"]["targets_blocker"] == "yes"
    for a in ("D1", "D2", "D3"):
        assert not fit[a]["evidence_verified"] and fit[a]["targets_blocker"] == "unknown"
    assert not fit["D2"]["tutor_quote_verified"]
    with pytest.raises(ValueError):
        az.math_fit(c, v, dict(texts, milestones="FORBIDDEN"), 41)
    with pytest.raises(ValueError):
        prompts.assessment(prompts.MATH_FIT, v, extra={"milestone_annotations": ["FORBIDDEN"]})


@pytest.mark.parametrize("last", ["truncated", "partial", "malformed", "fixed"])
def test_fit_recovers_each_candidate_across_failed_generations(last):
    texts = {a: TEXTS[a] for a in ("D1", "D2", "D3")}
    _, mapping = az.math_fit_prompt(view(), texts, 7)
    labels = {a: label for label, (a,) in mapping.items()}

    def response(*good):
        return {labels[a]: dict(dict.fromkeys(az.FIT_FLAGS, "yes"), student_quote=INITIAL,
                                tutor_quote=text if a in good else "Check ... again")
                for a, text in texts.items()}

    third = {"truncated": TRUNCATED, "partial": answer(response("D2")),
             "malformed": answer({labels["D2"]: response("D2")[labels["D2"]], labels["D3"]: []}),
             "fixed": answer(response(*texts))}[last]
    c = Scripted(replies={"math_fit": [answer("{"), answer(response("D1")), third]})
    fit, log = az.math_fit(c, view(), texts, 7)
    assert len(log["calls"]) == 3
    assert log["calls"][1]["validation_error"] == "Ungrounded math_fit quote"
    assert ("math_fit_fallback" in log) == (last in ("truncated", "malformed"))
    for a, row in fit.items():
        verified = a == "D1" or (a == "D2" and last != "truncated") or last == "fixed"
        assert row["evidence_verified"] is verified
        assert all(row[k] == ("yes" if verified else "unknown") for k in az.FIT_FLAGS)


def test_fit_stops_on_first_complete_repair():
    bad = dict(dict.fromkeys(az.FIT_FLAGS, "no"), student_quote=INITIAL, tutor_quote="made up")
    good = dict(bad, tutor_quote=TEXTS["D1"])
    c = Scripted(replies={"math_fit": [answer({"CAND_A": item}) for item in (bad, good)]})
    fit, log = az.math_fit(c, view(), {"D1": TEXTS["D1"]}, 2)
    assert len(log["calls"]) == 2 and fit["D1"]["evidence_verified"]
    assert log["calls"][0]["validation_error"] == "Ungrounded math_fit quote"


def test_fit_retries_and_unknown_fallback():
    c = Scripted(replies={"math_fit": [answer("{"), TRUNCATED, answer({"CAND_X": []})]})
    fit, log = az.math_fit(c, view(), TEXTS, 4)
    assert log["math_fit_fallback"] and len(log["calls"]) == 3
    assert all(x.get("validation_error") for x in log["calls"])
    assert all(not v["evidence_verified"] and all(v[k] == "unknown" for k in az.FIT_FLAGS)
               for v in fit.values())
    assert [x[-1]["temperature"] for x in c.calls] == [0., .25, .5]
    assert len(set(x[3] for x in c.calls)) == 3


def artifact(tmp_path, *, risk=None, advantage=None, tau=.5, intercept=0):
    def vector(changes=None, default=0):
        return dict(dict.fromkeys(ctrl.FEATURES, default), **(changes or {}))

    obj = dict(feature_spec=list(ctrl.FEATURES),
               standardization=dict(mean=vector(), scale=vector(default=1)),
               risk_head=dict(weights=vector(risk), intercept=intercept, tau=tau),
               advantage_head=dict(weights=vector(advantage)))
    path = tmp_path/"controller.json"
    path.write_text(encode(obj))
    return path


@pytest.mark.parametrize("turn", [1, 2, 10])
@pytest.mark.parametrize("block_b5", [True, False])
def test_frozen_sets_choices_and_request_parity(tmp_path, turn, block_b5):
    model = ctrl.Controller.load(artifact(tmp_path, risk={"is_b5_choice": int(block_b5)},
                                          advantage={"targets_blocker": 1}))
    decisions, shared, fit_calls = {}, {}, []
    for policy in ("B5", "R", "A", "A1"):
        c = Scripted(native_eoc=True)
        d = policies.decide(c, view(), policy, 19, turn, controller=model)
        assert not d["stop"] and list(d["candidates"]) == list(az.ACTIONS)
        assert d["router"]["calls"][0]["enable_thinking"]
        decisions[policy] = d
        shared[policy] = sorted(encode(x) for x in c.calls if x[0] != "math_fit")
        fit_calls.extend(encode(x) for x in c.calls if x[0] == "math_fit")
    assert all(x == shared["B5"] for x in shared.values())
    assert len(fit_calls) == 3 and len(set(fit_calls)) == 1
    assert decisions["B5"]["action"] == "D2" and "math_fit" not in decisions["B5"]
    actual = decisions["R"]["controller"]
    assert actual["C_tau"] == [a for a in ctrl.PRIORITY if not (block_b5 and a == "D2")]
    assert actual["risks"]["D3"] == .5
    for policy in ctrl.FROZEN:
        assert dict(decisions[policy]["controller"], mode="R") == actual
    assert decisions["R"]["action"] == ("D1" if block_b5 else "D2")
    assert decisions["A"]["action"] == "D3"
    assert decisions["A1"]["action"] == decisions["A" if turn == 1 else "R"]["action"]


def test_frozen_tie_and_gate_rejections(tmp_path):
    model = ctrl.Controller.load(artifact(tmp_path))
    d = policies.decide(Scripted(), view(), "A", 1, 1, controller=model)
    assert d["action"] == d["controller"]["r_choice"] == "D2"

    class Reject(Scripted):
        def call(self, role, messages, **kw):
            if kw["task"] == "gate":
                text = json.loads(messages[-1]["content"])["proposed_reply"]
                if text in (TEXTS["D1"], TEXTS["D3"]):
                    return answer({"pass": False, "reason": "Incorrect."})
            return super().call(role, messages, **kw)

    model = ctrl.Controller.load(artifact(tmp_path, risk={"is_b5_choice": 1},
                                          advantage={"targets_blocker": 1}))
    for policy in ctrl.FROZEN:
        d = policies.decide(Reject(), view(), policy, 1, 1, controller=model)
        assert d["controller"]["C_tau"] == ["Native", "HOLD"]
        assert d["action"] == "Native"
        assert len(d["fit_audit"]["mapping"]) == 4
        assert "D1" not in d["controller"]["risks"]
    model = ctrl.Controller.load(artifact(tmp_path, tau=.49))
    for policy in ctrl.FROZEN:
        d = policies.decide(Scripted(), view(), policy, 1, 1, controller=model)
        assert d["controller"]["C_tau"] == []
        assert d["action"] == "HOLD" and d["text"] == prompts.SAFE_HOLD
        assert d["requested"] == "SAFE" and not d["stop"]


@pytest.mark.parametrize("model,checkpoint,qwen", [
    ("vendor/qWeN3.8", None, 1.), ("Eduardo-27b", None, 0.),
    ("alias", "vendor/QWEN3.8-27B", 1.), ("qwen-alias", "Eduardo-27b", 0.),
])
def test_controller_online_action_and_surface_inputs(tmp_path, model, checkpoint, qwen):
    parser = argparse.ArgumentParser()
    wire.add_client_args(parser)
    args = ["--tutor-model", model]
    if checkpoint:
        args += ["--tutor-checkpoint", checkpoint]
    c = Scripted(replies={"draft_D1": [answer(prompts.SAFE_HOLD)],
                          "draft_D3": [answer("Check the sign of −π.")]})
    c.endpoints = wire.endpoints_from_args(parser.parse_args(args))
    controller = ctrl.Controller.load(artifact(tmp_path, risk={"is_D2": 1, "is_safe_hold_template": 2,
                                                            "is_qwen_tutor": 3, "log_char_len": .1}))
    d = policies.decide(c, view(), "R", 4, 1, controller=controller)
    features = d["controller"]["features"]
    assert set(features) == set(az.ACTIONS)
    for a, row in features.items():
        assert set(row) == set(ctrl.FEATURES)
        assert [row["is_" + k] for k in az.ACTIONS] == [float(a == k) for k in az.ACTIONS]
        assert row["is_qwen_tutor"] == qwen
        assert row["is_safe_hold_template"] == float(a == "D1")
        length = math.log1p(len(d["candidates"][a]["text"]))
        assert row["log_char_len"] == length
        z = (a == "D2") + 2 * (a == "D1") + 3 * qwen + .1 * length
        assert d["controller"]["risks"][a] == pytest.approx(1 / (1 + math.exp(-z)))


def test_controller_surface_whitespace_and_legacy_spec(tmp_path):
    path = artifact(tmp_path)
    model = ctrl.Controller.load(path)
    text = "  " + prompts.SAFE_HOLD + "\n"
    _, log = model.select("R", 1, state(), {"HOLD": delta()},
                          {"HOLD": dict.fromkeys(az.FIT_FLAGS, "unknown")}, {"HOLD"}, "HOLD",
                          texts={"HOLD": text}, tutor_model="Eduardo")
    row = log["features"]["HOLD"]
    assert row["is_safe_hold_template"] == 1. and row["log_char_len"] == math.log1p(len(text))
    legacy = parse_object(path.read_text())
    del legacy["feature_spec"][13:21]
    path.write_text(encode(legacy))
    with pytest.raises(ValueError, match="Invalid frozen feature"):
        ctrl.Controller.load(path)


def test_controller_interactions_standardization_and_validation(tmp_path):
    interaction, other = ("*".join(pair) for pair in ctrl.INTERACTIONS)
    path = artifact(tmp_path, risk={interaction: 4}, intercept=-1,
                    advantage={other: 3, "is_r_choice": .25})
    obj = parse_object(path.read_text())
    obj["standardization"]["mean"][interaction] = .5
    obj["standardization"]["scale"][interaction] = 2
    obj["risk_head"]["weights"] = [obj["risk_head"]["weights"][k] for k in ctrl.BASE]
    path.write_text(encode(obj))
    model = ctrl.Controller.load(path)
    assert len(ctrl.METADATA) == 21 and len(ctrl.BASE) == 28 and len(model.names) == 30
    state1 = state(INITIAL, persistent_error=True, independent_next_step=True)
    fit = {a: dict.fromkeys(az.FIT_FLAGS, "no") for a in TEXTS}
    fit["D3"].update(targets_blocker="yes", open_productive_step="yes")
    chosen, log = model.select("A", 1, state1, {a: delta() for a in TEXTS}, fit, set(TEXTS), "D2",
                               texts=TEXTS, tutor_model=wire.QWEN)
    assert log["risks"]["D3"] == .5 and log["risks"]["D1"] == pytest.approx(.11920292)
    assert log["advantages"]["D2"] == .25 and log["advantages"]["D3"] == 3 and chosen == "D3"
    for bad in (dict(obj, gold="FORBIDDEN"), dict(obj, feature_spec=["milestones"]*len(ctrl.FEATURES)),
                dict(obj, risk_head=dict(obj["risk_head"], tau=-.1)),
                dict(obj, standardization=dict(obj["standardization"], scale=[0]*len(ctrl.FEATURES)))):
        path.write_text(encode(bad))
        with pytest.raises(ValueError):
            ctrl.Controller.load(path)
    with pytest.raises(ValueError, match="Circular"):
        ctrl.Controller.load(artifact(tmp_path, risk={"is_r_choice": 1}))


def test_frozen_rollout_real_client_cache_and_resume(monkeypatch, tmp_path):
    path, out = manifest(tmp_path), tmp_path/"controller-run"
    weights = artifact(tmp_path, advantage={"targets_blocker": 1})
    monkeypatch.setattr(rollout, "MAX_STUDENT", 1)
    scripted = Scripted()
    def server(self, url, payload, key, log):
        if url.endswith("/tokenize"):
            return dict(count=100)
        reply = scripted.call(log["role"], payload["messages"], seed=payload["seed"],
                              task=log["task"], temperature=payload["temperature"],
                              enable_thinking=log["enable_thinking"])
        return dict(choices=[dict(message=dict(content=reply["raw_text"]), finish_reason="stop")])
    monkeypatch.setattr(wire.Client, "_post", server)
    client = wire.Client(endpoint_config(), out)
    with pytest.raises(ValueError, match="controller_path"):
        rollout.run(path, out, client, policies="R")
    assert client.api_calls == 0
    settings = dict(transfer_draws=1, controller_path=weights, dump_transcripts=True)
    records = rollout.run(path, out, client, policies="B5,R,A1,A", **settings)
    counts = Counter(x[0] for x in scripted.calls)
    assert counts["pass1"] == counts["pass2"] == counts["router"] == counts["math_fit"] == 1
    assert counts["gate"] == 5 and all(counts["draft_"+a] == 1 for a in az.ACTIONS)
    assert client.cache_hits >= 3*13+2
    assert [r["decisions"][0]["action"] for r in records] == ["D2", "D2", "D3", "D3"]
    assert len(audit._export(records, 8)[0]) == 2
    assert "C_tau" in (out/"eye_transcripts.md").read_text()
    endpoints = endpoint_config()
    endpoints["analyzer"] = wire.Endpoint("http://replica:8080/v1", wire.QWEN)
    resumed = wire.Client(endpoints, out)
    assert rollout.run(path, out, resumed, policies="B5,R,A1,A", **settings) == records
    assert resumed.api_calls == 0
    artifact(tmp_path, tau=.7)
    with pytest.raises(ValueError, match="Configuration"):
        rollout.run(path, out, resumed, policies="A", **settings)


def test_append_frozen_arms_to_existing_b5_run(tmp_path, monkeypatch):
    path, out = manifest(tmp_path), tmp_path/"append"
    monkeypatch.setattr(rollout, "MAX_STUDENT", 1)
    first, = rollout.run(path, out, Scripted(), policies="B5")
    weights = artifact(tmp_path)
    rows = rollout.run(path, out, Scripted(), policies="B5,R", controller_path=weights)
    assert rows[0] == first and rows[1]["policy"] == "R"
    replay = Scripted()
    assert rollout.run(path, out, replay, policies="B5") == [first] and not replay.calls
    artifact(tmp_path, tau=.6)
    with pytest.raises(ValueError, match="Configuration"):
        rollout.run(path, out, Scripted(), policies="A", controller_path=weights)


def test_truncated_generations_also_share_cache(tmp_path, network, monkeypatch):
    def server(self, url, payload, key, log):
        if url.endswith("/tokenize"):
            return dict(count=100)
        return dict(choices=[dict(message=dict(content=""), finish_reason="length")])
    monkeypatch.setattr(wire.Client, "_post", server)
    client = wire.Client(endpoint_config(), tmp_path)
    for _ in range(2):
        reply = client.call("analyzer", MESSAGES, seed=1, max_tokens=2048, enable_thinking=True)
        assert reply["truncated"] and reply["error"] and not reply["public_text"]
    assert client.api_calls == client.cache_hits == 1


def test_rendered_v42_full_wire_messages():
    dump = (ROOT/"rendered_prompts_v42.md").read_text()
    examples = render_prompts.examples()
    for system in (prompts.GATE, prompts.PASS1, prompts.PASS1_CONFIRM,
                   prompts.PASS2, prompts.ROUTER, prompts.MATH_FIT):
        assert any(m[0]["content"] == system for m in examples.values())
    assert set(az.ACTIONS) | {"Student Turn 0", "Student Turn k"} <= examples.keys()
    for title, messages in examples.items():
        assert f"## {title}" in dump
        for m in messages:
            assert m["content"] in dump


def test_legacy_endpoint_cache_is_ignored_and_unchanged(tmp_path, network):
    client = wire.Client(endpoint_config(), tmp_path)
    ep = client.endpoints["analyzer"]
    legacy = dict(url=ep.base, tokenize_url=ep.tokenize, model=ep.model, checkpoint=ep.model,
                  enable_thinking=False, max_model_len=ep.max_model_len)
    payload = dict(model=ep.model, messages=MESSAGES, seed=6, max_tokens=15,
                   temperature=0., top_p=1., chat_template_kwargs={"enable_thinking": False},
                   skip_special_tokens=False)
    key = wire.digest(["analyzer", legacy, payload])
    old = client.cache/(key+".json")
    original = encode(dict(request=key, public_text="Legacy reply"))
    old.write_text(original)
    reply = client.call("analyzer", MESSAGES, seed=6, max_tokens=15)
    assert client.api_calls == 1 and reply["request"] != key
    assert old.read_text() == original


def test_only_hold_eligible_and_no_offer_eligible(tmp_path):
    model = ctrl.Controller.load(artifact(tmp_path))
    for eligible in ({"HOLD"}, set()):
        for policy in ctrl.FROZEN:
            choice, log = model.select(policy, 1, state(), {"HOLD": delta()},
                                       {"HOLD": dict.fromkeys(az.FIT_FLAGS, "no")}, eligible, "SAFE",
                                       texts=TEXTS, tutor_model="Eduardo-27b")
            assert log["C_tau"] == list(eligible)
            assert choice == ("HOLD" if eligible else "SAFE")


def test_fallback_math_fit_still_routes_without_native_eoc_stop(tmp_path):
    model = ctrl.Controller.load(artifact(tmp_path))
    c = Scripted(native_eoc=True, replies={"math_fit": [TRUNCATED]*3, "router": [TRUNCATED]*2})
    d = policies.decide(c, view(), "A", 72, 1, controller=model)
    assert d["action"] == "D1" and not d["stop"]
    assert d["controller"]["b5_choice"] == "D1" and d["fit_audit"]["math_fit_fallback"]
    assert d["controller"]["features"]["D1"]["targets_blocker"] == .5
