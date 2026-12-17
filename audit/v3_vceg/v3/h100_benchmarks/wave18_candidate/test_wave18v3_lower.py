"""Replay recorded job 114556 outputs through the new prompts and unchanged vetoes.

The engine serves the old responses verbatim. These checks measure transport,
parsing and verification only. They do not predict how a model will respond.
"""
from fractions import Fraction
import json
from pathlib import Path

import pytest

from .cross_paradigm_align import Equations, align
from .model_json import loads
from .open_domain_v3 import LOWER, STAGES, compile_open
from .open_python_wire import v3_compile_python as compile_python
from .pilot128 import canary_keys
from .port import LocalTransport
from .public_cache import PublicSpecCache, canonical
from .test_open_pilot import EngineDouble, GENERAL, MATH


TRACES = json.loads((Path(__file__).parent / "fixtures/canary114556.json").read_bytes())
NONEMPTY = {
    "scaffolding_generation/610": ("unbound_symbol", "missing or precomputed input"),
    "scaffolding_generation/368": ("wrong_projection", "F3: missing owner"),
    "pedagogy_following/754": ("unsupported_constraint", "unbound input, literal or operation"),
    "scaffolding_generation_hard/235": ("unsupported_constraint", "unbound input, literal or operation"),
}


def test_old_cap_hits_and_new_prompt_example():
    assert tuple(TRACES) == tuple(canary_keys())
    assert sum(t["tokens"]["spec"] == 320 for t in TRACES.values()) == 10
    assert STAGES["spec"][2] > 320
    assert "{}" not in LOWER
    example, = [line for line in LOWER.splitlines() if line.startswith("{")]
    wire = Equations(loads(example), ("p0", "p1", "p2"))
    assert wire.dependencies == {"p0", "p1", "p2"}
    assert wire.solve(dict(p0=4, p1=6, p2=6))[wire.output] == 30


class Recorded(EngineDouble):
    def generate(self, prompts, cap, stops, **kwargs):
        assert stops == [] and not kwargs.get("sample")
        system, user = json.loads(prompts[0])["messages"]
        assert (system["role"], user["role"]) == ("system", "user")
        role, = [k for k, (_, instruction, _) in STAGES.items() if instruction == system["content"]]
        assert self.model_id == (MATH if role == "spec" else GENERAL)
        self.prompts.append((role, user["content"]))
        return [dict(text=self.case[role], output_tokens=self.case["tokens"][role])]


@pytest.mark.parametrize("key", TRACES)
def test_real_public_replay_cold_warm(key, tmp_path):
    row = TRACES[key]
    cache = PublicSpecCache(tmp_path / "public.sqlite")
    calls = []

    def replay(hit):
        tr = LocalTransport(Recorded(GENERAL, row, calls))
        tr.math_engine = Recorded(MATH, row, calls)
        tr.public_cache = cache
        result = compile_open(row["stem"], tr)
        assert all(e["cache_hit"] is hit for e in tr.log)
        assert {e["stage"].split("/")[1]: e["out"] for e in tr.log} == row["tokens"]
        return result

    cold = replay(False)
    assert canonical(cold).encode() == canonical(replay(True)).encode()
    assert [r for r, _ in calls] == list(row["tokens"])
    bodies = dict(calls)
    packet = dict(problem=row["stem"], parameters=row["params"])
    assert json.loads(bodies["spec"]) == packet
    assert json.loads(bodies["lower"]) == dict(packet, specification=row["spec"])
    assert row["python"] not in bodies["lower"] and row["spec"] not in bodies["python"]
    assert cold["specification"] == row["spec"]
    assert cold["f3_status"] == ("reject" if "judge" in row else "not_run")
    if key not in NONEMPTY:
        assert row["lower"] == "{}" and row["tokens"]["lower"] == 2
    expected = NONEMPTY.get(key, ("malformed_encoding", "expected structured slots"))
    assert (cold["alignment"]["cause"], cold["alignment"]["diagnostic"]) == expected
    assert "paths" not in cold


def test_368_wrong_occurrence_survives_neither_veto():
    row = TRACES["scaffolding_generation/368"]
    wire = loads(row["lower"])
    values = {p["id"]: Fraction(p["value"]) for p in row["params"]}
    system = Equations(wire, values)
    program = compile_python(row["python"], tuple(values))
    assert system.solve(values)[system.output] == 907
    assert program.run(values)["target"] == 10
    with pytest.raises(ValueError, match="actual targets disagree"):
        align(row["stem"], wire, program)
