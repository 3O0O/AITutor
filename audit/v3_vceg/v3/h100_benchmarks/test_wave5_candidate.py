import importlib.util
from pathlib import Path
import pytest

HERE = Path(__file__).parent / "wave5_candidate"

def module(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name+".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

wire, grammar, cohort = map(module, ("wave5_wire","port_grammar","wave5_cohort"))


def test_unique_object_with_prose():
    body = 'My model follows: {"a":"}"} end.'
    assert grammar.read_object(wire.extract_envelope(body))[0] == {"a":"}"}
    for s in ['{} then {}','[{"a":1}]','{"a":1,"a":2}','{"a":"\\q"}']:
        with pytest.raises(ValueError):
            grammar.read_object(wire.extract_envelope(s))


def test_math_without_changing_domains():
    model = dict(variables=[dict(name="x",domain="int")], constraints=["Mod(x,2) = 1"], requested=["x"])
    assert wire.math_wire(model)["constraints"] == ["x % 2 == 1"]
    model["variables"][0]["domain"] = "real"
    with pytest.raises(ValueError,match="integer"):
        wire.math_wire(model)
    with pytest.raises(ValueError,match="pi"):
        wire.math_wire(dict(requested=["pi*r**2"]))
    assert wire.math_wire(dict(constraints=["x<=3","x!=0","x == 2"]))["constraints"] == ["x<=3","x!=0","x == 2"]


def test_explicit_objective_only():
    model = dict(goal="minimize",requested=["$objective_expr := 1/x"])
    assert wire.objective_wire(model)["objective_expr"] == "1/x"
    assert wire.objective_wire(dict(goal="minimize",requested=["$objective"])) == dict(goal="minimize",requested=["$objective"])


def test_cohort_uses_public_text_and_eligible_anchor():
    def make(i):
        return dict(episode_id=str(i),target_question_public={"stem":"text"},pinned_anchor={"stem":"old","qid":str(i)})
    entries = [make(i) for i in range(12)]
    entries[0]["target_question_public"]["options"]={"A":"image_1"}
    entries[1]["pinned_anchor"]["stem"]="下图"
    chosen, manifest=cohort.supplement(entries,{"2"})
    assert not {"0","1","2"} & {r[1] for r in chosen}
    for e in entries: e["private_label"]="unused"
    assert cohort.supplement(reversed(entries),{"2"})[1]==manifest


def test_order_main_tables_before_optional():
    from advance import priority
    cmds=[["eduardo","post","--trajectories","/rollouts/TutorRL-7B/sealed.jsonl"],
          ["controls","mtb","Qwen2.5-7B-Instruct"],["rm","Qwen2.5-7B-Instruct","vceg"],
          ["lt","Qwen2.5-7B-Instruct","B0"],["lt","Qwen2.5-7B-Instruct","strong"],
          ["lt-baselines","Qwen2.5-7B-Instruct"],["controls","lt","Qwen2.5-7B-Instruct"],
          ["rollout","vceg"],["rollout","Eduardo-4b"],["mtb","Omni-Edu-4B","direct"]]
    assert [priority(c) for c in cmds]==sorted({priority(c) for c in cmds})
