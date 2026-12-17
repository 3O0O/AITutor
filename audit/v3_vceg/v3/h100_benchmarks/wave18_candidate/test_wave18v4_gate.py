"""Development controls. No archived material or model double is shipped."""
import ast
from dataclasses import replace
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from . import manifest, open_domain, open_domain_v3
from .cross_paradigm_align import Equations, align
from .open_domain_screen import mention_ledger, obligations, stem_numbers_with_spans, tagged_stem, untag
from .open_python_wire import compile_python, CONSTANTS
from .pilot128 import GENERAL, MATH, Handles, paired, canary_keys
from .port import LocalTransport
from .public_cache import PublicSpecCache, canonical
from .public_relation import literal_binder
from .replay_mtb import StubTokenizer
from .roundtrip_audit import JUDGMENTS, back_packet, projection_question, source_record
from .test_open_pilot import CASES, ALIAS, check_routes, DRAFT, RUN, STUDENT, SECRET, stems
from .writer_cfg import Writer


RAW = Path(__file__).with_name("fixtures").joinpath("canary114603_public.json").read_bytes()
ARCHIVE = json.loads(RAW)
STEMS = {k.split("/")[-1]:v["stem"] for k,v in ARCHIVE.items()}
YES = canonical(dict.fromkeys(JUDGMENTS,True))

# Independently authored W1 declarations. Never read the production source
# contract to manufacture a candidate slot or Python computation.
TYPES = {
    "722": "notes notes total sum combined Jake",
    "368": "class_fund dollars remaining balance after_payment Grayson",
    "721": "tip dollars total percentage after_service Tayzia",
    "564": "water ounces total balance weekly Oliver",
    "754": "kids kids total inverse p9",
    "831": "time hours total sum processing Jerry",
    "717": "gallons gallons additional difference daily Flora",
    "135": "couples couples total quotient prom Chalktown",
    "359": "people people total difference before_finish",
    "416": "rum oz remaining balance after_meal Don",
    "610": "pastries pastries average average daily",
    "752": "life_vests vests additional difference entire_class Alice",
    "974": "money dollars total sum combined Carmen Jethro Patricia",
    "796": "album minutes total product after_addition Hansel",
    "714": "rose_bushes bushes required quotient harvest Fern",
    "715": "mushrooms mushrooms total sum trip Keziah",
    "561": "peanut_butter_candy pieces quantity product jar",
    "804": "passengers passengers daily product daily",
    "261": "videos videos capacity quotient after_storage",
    "613": "tank hours duration quotient filling Mack",
    "937": "rectangles rectangles quantity quotient length",
    "255": "silver_beads beads remaining balance necklace Michelle",
    # These readings are outside the licensed source fragment.
    "687": "carrots carrots remainder difference current Alma",
    "234": "showers showers max quotient current Jerry",
    "745": "salary dollars monthly product monthly Julie",
    "126": "chalk pieces initial difference current Erika",
    "235": "chance percent percentage sum current Jerry",
}


def wire(key, relations):
    signature = TYPES[key]
    entity, unit, role, op, scope, *owners = signature.split()
    ids = ["e"+hashlib.sha256(s.encode()).hexdigest()[:8] for s in owners]
    equations = relations.split("; ")
    data = dict(target_entity=entity, target_unit=unit, target_role=role,
                equations=equations, requested=equations[-1].split("=")[0].strip(), constraints=[],
                slots=dict(owners=ids,comparands=[],operation=op,scope=scope))
    if key=="754":
        data.update(unknowns=dict(x="integer",y="integer",z="integer"), requested="x")
    return data


def scalar(stem, statements):
    names = [m.id for m in mention_ledger(stem)]
    end = statements.split("; ")[-1].split("=")[0].strip()
    return "def solve("+", ".join(names)+"):\n    "+statements.replace("; ","\n    ")+"\n    return "+end


class Double:
    window, tokenizer = 8192, StubTokenizer()
    tokenizer_sha256, config_sha256 = "a"*64, "b"*64
    prompt = staticmethod(canonical)

    def __init__(self, model, replies, prompts):
        self.model_id, self.replies, self.prompts = model, replies, prompts

    def generate(self, prompts, cap, stops, *, schema=None):
        assert not stops
        prompt, = prompts
        system,user = [m["content"] for m in json.loads(prompt)["messages"]]
        stage = system.split(".")[0].removeprefix("OPEN_").lower() if system.startswith("OPEN_") else "writer"
        self.prompts.append((stage, user))
        if stage=="writer":
            assert isinstance(schema, Writer) and cap==384
            obj = dict(patches=[dict(id=m["id"],old_sha256=m["old_sha256"],text=m["allowed"][-1],links=["target"])
                                for m in json.loads(user)["moves"] if "allowed" in m])
            text = json.dumps(obj,ensure_ascii=False,separators=(",",":"))
        else:
            assert self.model_id==(MATH if stage=="spec" else GENERAL)
            assert cap==open_domain.STAGES[stage][2]
            assert schema==("open/back-v4" if stage=="back" and system==open_domain.STAGES["back"][1] else None)
            text=self.replies[stage]
            if isinstance(text,dict):
                return [text]
        return [dict(raw=text,text=text,input_tokens=len(prompt.split()),output_tokens=len(text.split())+1,
                     finish_reason="eos")]


def responses(stem, candidate, python):
    return dict(spec="Public W1 plan ONLY_SPEC", lower=canonical(candidate),
                python=scalar(stem,python), back=projection_question(candidate),judge=YES)


def run(stem, replies, cache=None):
    prompts=[]
    tr=LocalTransport(Double(GENERAL,replies,prompts))
    tr.math_engine=Double(MATH,replies,prompts)
    tr.public_cache=cache
    return open_domain.compile_open(stem,tr),prompts,tr.log


def test_pinned_114603_archive_verbatim():
    assert hashlib.sha256(RAW).hexdigest()=="a67437e58c54e9ff5cbcd2b13997676eb22658fbc1b60db94eede3dade238649"
    assert tuple(ARCHIVE)==canary_keys()
    assert sum(len(r["stages"]) for r in ARCHIVE.values())==62
    for row in ARCHIVE.values():
        prompts=[]
        tr=LocalTransport(Double(GENERAL,row["stages"],prompts))
        tr.math_engine=Double(MATH,row["stages"],prompts)
        old=open_domain_v3.compile_open(row["stem"],tr)
        assert old["alignment"]["cause"]==row["cause"]
        assert [role for role,_ in prompts]==list(row["stages"])
        # A legacy malformed return cannot be reinterpreted as a v4 scalar.
        with pytest.raises(ValueError):
            compile_python(row["stages"]["python"]["text"],tuple(p.id for p in mention_ledger(row["stem"])))


POSITIVE = {
    "722": ("red_notes=p0*p1; blue_notes_under_red=red_notes*p2; total=red_notes+blue_notes_under_red+p3",
            "base=p1*p0; below=p2*base; all_notes=base+below+p3", "100"),
    "368": ("raised=p0+p1*p2; cost=p3*p2; remaining=raised-cost",
            "expenses=p2*p3; money=p0+p2*p1; balance=money-expenses", "10"),
    "721": ("number_of_children=p0; bill=p1+number_of_children*p2; tip=bill*p3/100",
            "num_children=p0; services=num_children*p2+p1; result=p3*services/100", "24"),
    "564": ("filled=p1*p0; removed=p2*p0; weekly=(filled-removed)*7",
            "buckets=p1-p2; ounces=p0*buckets; water=ounces*7","9240"),
    "754": ("y=p2*x; z=p5*y; z=p7", "previous=p7/p5; initial=previous/p2","60"),
}


@pytest.mark.parametrize("key",POSITIVE)
def test_reexpressed_paired_positive(key, tmp_path):
    stem = STEMS[key]
    equations,python,answer = POSITIVE[key]
    candidate = wire(key,equations)
    if key=="368":
        candidate["constraints"]=["raised>=cost"]
    replies=responses(stem,candidate,python)
    cache=PublicSpecCache(tmp_path/"public.sqlite")
    core,prompts,events=run(stem,replies,cache)
    assert core["alignment"]["status"]=="VERIFIED",core["alignment"]
    a=core["alignment"]
    assert a["target"]==a["python_target"]==answer and a["actual_unique"]
    assert not a["source_totality"] and a["proof_scope"]=="wire_identity_on_feasible_domain"
    assert len(a["perturbations"])>=3 and {t["occurrence"] for t in a["perturbations"]}==set(a["dependencies"])
    assert core["f3_status"]=="pass"
    warm,seen,again=run(stem,{},cache)
    assert canonical(warm).encode()==canonical(core).encode() and not seen
    assert all(e["cache_hit"] for e in again) and not any(e["cache_hit"] for e in events)
    assert [r for r,b in prompts]==["python","spec","lower","back","judge"]
    bodies=dict(prompts)
    for stage in ("python","spec","lower"):
        assert tagged_stem(stem) in bodies[stage]
    assert "ONLY_SPEC" not in bodies["python"] and equations not in bodies["python"]
    assert replies["python"] not in bodies["lower"] and "ONLY_SPEC" in bodies["lower"]
    assert "ONLY_SPEC" not in bodies["back"] and stem not in bodies["back"]
    if key=="754":
        assert not a["shared_decisions"] and a["elimination"]["bidirectional"]
        assert set(a["dependencies"])=={"p2","p5","p7"}
    assert all("occurrence" not in r for r in core["primary_bindings"] + a["python_bindings"])
    assert core["original_lower"]["equations"] == candidate["equations"]


# Keep the observed mathematical defect while removing unrelated encoding
# faults. Explicit wrong IDs are deliberately *not* remapped to the right one.
NEGATIVE = {
    "831": ("time=p0*p3*p1/p2+p4","pick=p0*p4*p1/p2; total=pick+p3","actual targets"),
    "687": ("q=p0/p1; r=p0-q*p1","q=p1/p0; r=p1-q*p0","source"),
    "234": ("pool=p3*p4*p5; showers=(p0-p1-pool)/p4","used=p1+p2; n=(p0-used-p3*p4*p5)/p6","source"),
    "359": ("joined=p0+p3; dropped=joined*2-p4","racers=p0+p1; result=racers*2-p4","dependency"),
    "135": ("couples=(p0-p1)/2","total=p0; alone=p1; students=total-alone","actual targets"),
    "754": ("y=p2*x; z=p5*y; z=p7","year=p8; previous=year/p5; result=previous/p2","dependency"),
    "745": ("days=p1*p2; pay=days*p0","daily=p0*p1; weekly=daily*p2","source"),
    "126": ("pieces=(p0+p1)*p4; stock=pieces-p3+p2","group=p1+p4+p0; chalk=group*p3-p2","source"),
    "235": ("weighted=p3+p4*p4; chance=weighted/(p3+p4)","purple=p1*p2*p3; event=(purple+p0*p4)/(p0+p1)","source"),
    "416": ("limit=p0*p1; left=limit-p0-p2","max_oz=p0*p1; result=p2+max_oz","actual targets"),
    "610": ("week=p2+(p1-1)*p3/2","answer=2+3+4+5+6+7+8","unlicensed structural"),
    "717": ("days=p1*7; extra=p0/days-p2","days=p2*7; wrong=p0/days-p1","symbolic"),
}


@pytest.mark.parametrize("key", NEGATIVE)
def test_114603_semantic_denials(key):
    stem=STEMS[key]
    equation,python,why=NEGATIVE[key]
    candidate=wire(key,equation)
    replies=responses(stem,candidate,python)
    names=tuple(p.id for p in mention_ledger(stem))
    assert Equations(candidate,names).output==candidate["requested"]
    assert isinstance(ast.parse(replies["python"]).body[0].body[-1].value,ast.Name)
    if key!="610":
        compile_python(replies["python"],names,lift=literal_binder(
            obligations(stem,stem_numbers_with_spans(stem)),mention_ledger(stem)))
    result,prompts,_=run(stem,replies)
    assert result["judgment"]==json.loads(YES) and len(prompts)==5
    denial=result["alignment"]
    assert denial["status"]!="VERIFIED" and denial["cause"]!="malformed_encoding",denial
    if why=="source":
        assert not result["f3_diagnostics"]["binding"]["passed"]
        assert not obligations(stem,stem_numbers_with_spans(stem))
    else:
        assert why in denial["diagnostic"],denial
    if key=="717":
        # Matching values and identical erroneous interpretations on both
        # sides cannot mask different week and consumption functions.
        other=responses(stem,wire(key,"a=p0/(p2*7)-p1"),python)
        assert "symbolic" in run(stem,other)[0]["alignment"]["diagnostic"]


@pytest.mark.parametrize("case",CASES+(ALIAS,),ids=lambda c:c.code)
def test_v4_paired_pilot(case,stems,tmp_path):
    stem=stems[case.code]
    candidate=wire(case.code[-3:],case.equations)
    replies=responses(stem,candidate,case.python)
    prompts=[]
    g=Double(GENERAL,replies,prompts)
    handles=Handles(GENERAL,(Double(MATH,replies,prompts),g),g,StubTokenizer())
    row=dict(key=manifest.key(case.code),prompt_sha="e"*64,question=stem,text=DRAFT,
             history=[dict(user="Student",text=STUDENT)],teacher=SECRET[0],solution=SECRET[1])
    cache=PublicSpecCache(tmp_path/"cache.sqlite")
    core,stats=paired(row,handles,cache,RUN)
    assert core["admitted"] and core["formal"]["alignment"]["target"]==str(case.expected),core["formal"]["alignment"]
    repeated,other=paired(dict(row,teacher=SECRET[2]),handles,cache,RUN)
    assert canonical(core).encode()==canonical(repeated).encode()
    assert stats["cache_hits"]==0 and other["cache_hits"]==5
    for term in (*SECRET,DRAFT,"STUDENT_SENTINEL"):
        assert term.encode() not in cache.path.read_bytes()
    if case==ALIAS:
        assert not core["receipt"] and core["vceg"]==DRAFT
        return
    assert core["receipt"] and core["template_receipt"] and core["reason"]=="edit",core["diagnostics"]
    assert all(stats["costs"][k]["writer_calls"]==1 for k in ("r","vceg"))
    check_routes(core,stem)
    assert core["r"]==DRAFT and core["r_reason"]=="writer_abstain"
    assert any(a["source"]=="writer" and a.get("passed") for a in core["attempts"])
    with sqlite3.connect(cache.path) as db:
        db.execute("UPDATE transport SET evidence='{}' WHERE commitment IN (SELECT commitment FROM specs WHERE role='open/back')")
    tampered,_=paired(row,handles,cache,RUN)
    assert not tampered["admitted"] and tampered["vceg"]==DRAFT and not tampered["receipt"]


def test_tags_and_inverse_bytes():
    for stem in (*STEMS.values(), "⟦p3⟧ £12, ⟧⟦ and −4, 30％, two-thirds, 1/3. 🌧️"):
        ledger=mention_ledger(stem)
        marked=tagged_stem(stem,ledger)
        assert untag(marked).encode()==stem.encode()
        for p in ledger:
            assert stem.encode()[slice(*p.byte_span)]==p.text.encode()
        with pytest.raises(ValueError):
            tagged_stem(stem,(replace(ledger[0],span=(0,1)), *ledger[1:]))
        with pytest.raises(ValueError):
            untag(marked.replace("⟦p0⟧","⟦p1⟧",1))
    assert "3⟦p1⟧ weeks" in tagged_stem(STEMS["717"]) and "3⟦p2⟧ gallons" in tagged_stem(STEMS["717"])
    assert [m.scale for m in mention_ledger(STEMS["721"])]==[1,1,1,100]
    assert mention_ledger(STEMS["234"])[6].classification=="conversion"
    assert [m.classification for m in mention_ledger(STEMS["610"])][:2]==["distractor","definition"]
    assert {p.id for p in mention_ledger(STEMS["359"]) if p.classification=="temporal_index"}=={"p1","p3"}
    assert mention_ledger("Shelf 22 has 2006 apples.")[0].classification=="entity_index"
    assert mention_ledger("In 2006 boxes there are 3 apples each.")[0].classification=="operand"


def test_dates_are_not_blanket_ignored():
    assert {p.id for p in mention_ledger(STEMS["754"]) if p.classification=="operand"}=={"p2","p5","p7"}
    for stem in ["How many years between 2004 and 2006?", "What is 2006 - 2004?"]:
        assert all(p.classification=="operand" for p in mention_ledger(stem))
        source=obligations(stem,stem_numbers_with_spans(stem))
        expr="p1-p0" if "between" in stem else "p0-p1"
        assert source["expression"]==expr
        candidate=dict(wire("135","difference="+expr),target_entity="years",target_unit="years")
        program=compile_python(scalar(stem,"elapsed="+expr),("p0","p1"))
        result,_=align(stem,candidate,program,source=source)
        assert result["target"]=="2" and result["dependencies"]==["p0","p1"]
    assert source_record(STEMS["754"]).scope=="p9"
    assert source_record(STEMS["754"].replace("in 2004?", "in 2006?"))!=source_record(STEMS["754"])


def test_provenance_only_never_match_by_value():
    assert not {3,4}.intersection(CONSTANTS)
    def binder(k):
        return literal_binder(obligations(STEMS[k],stem_numbers_with_spans(STEMS[k])),mention_ledger(STEMS[k]))
    for key,lhs,value in [("717","daily","3"),("717","duration","3"),("831","batch","300"),
                          ("721","number_of_children","4"),("745","weeks","4"),
                          ("754","kids_2004","kids_2006*3")]:
        with pytest.raises(ValueError):
            binder(key)(lhs,ast.parse(value,mode="eval").body)
    explicit,witness=binder("717")("weeks",ast.parse("p2",mode="eval").body)
    assert explicit.id=="p2" and witness==[]
    # No domain-specific name can authorize literal-to-occurrence repair.
    for key,lhs,rhs in (("754","kids_2005","kids_2004/2"), ("722","blue_notes_under_red","p3*2"),
                        ("721","number_of_children","2"), ("234","volume","10")):
        node,witness=binder(key)(lhs,ast.parse(rhs,mode="eval").body)
        assert all(w["structural"] and "occurrence" not in w for w in witness)
        assert ast.unparse(node).replace(" ","")==rhs
    for key,tag,literal in (("722","*p2","*2"),("721","=p0;","=2;")):
        equation,python,_=POSITIVE[key]
        ungrounded=wire(key,equation.replace(tag,literal))
        denial=run(STEMS[key],responses(STEMS[key],ungrounded,python))[0]["alignment"]
        assert "occurrence dependency" in denial["diagnostic"]
    with pytest.raises(ValueError):
        binder("754")("kids_2005",ast.parse("kids_2004/3",mode="eval").body)


def test_special_domains_remain_closed():
    for key,detail in {"687":"Euclidean","234":"whole","745":"schedule","126":"sufficiency","235":"probability"}.items():
        eq,py,_=NEGATIVE[key]
        result,_,_=run(STEMS[key],responses(STEMS[key],wire(key,eq),py))
        assert detail in result["f3_diagnostics"]["source"]["reason"]
    for key,expr in [("687","p1%p0"),("234","(p0-p1-p3*p4*p5/p6)//p2")]:
        with pytest.raises(ValueError):
            compile_python(scalar(STEMS[key],"n="+expr),tuple(m.id for m in mention_ledger(STEMS[key])))


def test_both_wires_correct_shape_with_truncated_or_modified_back(tmp_path):
    stem=STEMS["368"]
    eq,py,_=POSITIVE["368"]
    replies=responses(stem,wire("368",eq),py)
    text=replies["back"]
    for i,(raw,n,why) in enumerate([(text,96,"length"),(text+" ",len(text.split())+1,"eos"),(text,2,"eos")]):
        cache=PublicSpecCache(tmp_path/f"c{i}.sqlite")
        bad=dict(text=text,raw=raw,output_tokens=n,finish_reason=why)
        result,_,_=run(stem,dict(replies,back=bad),cache)
        assert result["alignment"]["status"]!="VERIFIED"
        with sqlite3.connect(cache.path) as db:
            assert not db.execute("SELECT 1 FROM specs WHERE role='open/back'").fetchall()


def test_v4_128_public_routes_remain_single_shot():
    from .wave11_alignment import compile_math_pair
    rows=manifest.dialogues(manifest.HERE.parents[4]/"third_party/MathTutorBench/datasets")
    class Probe(Double):
        def generate(self, prompts, cap, stops, **kwargs):
            self.prompts.extend(prompts)
            raise ValueError("public first call")
    for row in manifest.load_manifest()["rows"]:
        q=rows[row["key"]]["problem"]
        seen=[]
        outcome=compile_math_pair(None,"target",q,open_transport=LocalTransport(Probe(GENERAL,{},seen)))
        assert outcome["alignment"]["diagnostic"]=="public first call"
        assert len(seen)==1 and "OPEN_PYTHON" in seen[0]
        user=json.loads(seen[0])["messages"][1]["content"]
        assert untag(json.loads(user.split("Public data:\n")[-1])["problem"])==q


def test_no_invented_month_or_unsupported_constraint_and_no_bad_pivots():
    for key in ("745","610","754","235","126","687","717"):
        original=next(r for k,r in ARCHIVE.items() if k.endswith("/"+key))["stages"]
        assert 3 not in CONSTANTS and 4 not in CONSTANTS
        if key=="126":
            assert original["lower"]["text"]=="UNAVAILABLE"
        elif key=="687":
            assert "//" in original["python"]["text"]
        elif key=="610":
            bad=wire(key,NEGATIVE[key][0])
            bad["constraints"]=["week == 35"]
            with pytest.raises(ValueError,match="unjustified constraint"):
                Equations(bad,("p0","p1","p2","p3"))
        else:
            obj=open_domain._object(original["lower"]["text"])
            ledger=mention_ledger(STEMS[key])
            source=obligations(STEMS[key],stem_numbers_with_spans(STEMS[key]))
            with pytest.raises(ValueError,match="unlicensed|unbound"):
                open_domain.bind_equations(obj,literal_binder(source,ledger))


def test_v4_replay_failure_restores_both_candidates(tmp_path,monkeypatch,stems):
    from . import english_edit
    stem=stems["Pg796"]
    case=next(c for c in CASES if c.code=="Pg796")
    replies=responses(stem,wire("796",case.equations),case.python)
    g=Double(GENERAL,replies,[])
    handles=Handles(GENERAL,(Double(MATH,replies,[]),g),g,StubTokenizer())
    row=dict(key=manifest.key(case.code),prompt_sha="e"*64,question=stem,text=DRAFT,
             history=[dict(user="Student",text=STUDENT)])
    replay=english_edit.verify_chain
    denials=[]
    def changed(base,final,ledger,proof,context,**kw):
        assert replay(base,final,ledger,proof,context,**kw)
        damaged=json.loads(canonical(proof))
        damaged["stages"][0]["after"]+=" "
        damaged["receipt_sha256"]=english_edit.digest({k:v for k,v in damaged.items() if k!="receipt_sha256"})
        denials.append(replay(base,final,ledger,damaged,context,**kw))
        return denials[-1]
    monkeypatch.setattr(english_edit,"verify_chain",changed)
    result,_=paired(row,handles,PublicSpecCache(tmp_path/"cache.sqlite"),RUN)
    assert denials==[False] and result["reason"]=="provenance_failure"
    assert result["vceg"]==result["template"]==DRAFT and not result["receipt"]


def test_no_recovery_in_production():
    from .release import payload
    _, files=payload()
    assert b"--recover-writer" not in files["launch.sh"]
    assert b"--job-name=w18v5b-canary16" in files["wave18_canary16.sbatch"]
    assert b'w18v5-"$arm"' in files["submit.sh"]
    assert b'w18v5b-"$arm"' in files["submit.sh"]
    assert not any("forensic" in name or "114603" in name or "fixture" in name for name in files)
