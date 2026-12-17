"""Synthetic in-memory tests. No jobs, panel files, answer keys or inference."""
from contextlib import contextmanager
from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import matrix as m
else:
    import matrix as m

# Exercise W1 arithmetic and parser code without loading any local data bridges.
with patch.object(sys, "path", [str(m.W1/"stats"), *sys.path]), patch.dict(
        sys.modules, qualify=Mock(), normalize_truth=Mock(), truth_key=Mock()):
    import formal_stats as w1
    from surface import read_vote


def panel():
    items, key, good = [], {}, []
    for i in range(128):
        for task in m.TASKS:
            for truth in (False, True):
                for letter in ("B", "A"):
                    uid = f"{len(items):04d}"
                    candidates = (["The result is 1. How can we check it?",
                                   "The result is 2. How can we check it?"] if task == "content"
                                  else [m.POSITIVE,m.NEGATIVE][::1 if truth else -1])
                    if letter == "B":
                        candidates.reverse()
                    student = "My answer is 1." if truth else "My answer is 2."
                    items.append(dict(id=uid, task=task, problem=f"q{i}", student=student,
                                      candidates=candidates))
                    key[uid] = dict(family=f"f{i}", original_correct=i%2 == 0,
                                    equal_length=True, unit_gap=True, truth=truth, preference=letter)
                    good.append(dict(id=uid, task=task, vote=letter, parsed=True, truncated=False,
                                     direction_verified=True, tool=dict(covered=True)))
    return items, key, good


def absent(r, text, truncated=False, parsed=False):
    r.update(vote="?", truncated=truncated, parsed=parsed, direction_verified=parsed,
             verification=dict(text=text))


def probability(p):
    return [math.log(1-p), math.log(p)]


def prm_row(x, first=.25, copy=.9, other=.1):
    content = x["task"] == "content"
    inputs = []
    for i in range(2 if content else 1):
        text = x["problem"]+"\n"+x["student"]+"<extra_0>"
        probs, ids, pos = [first], [1,151651], [1]
        if content:
            text += x["candidates"][i]+"<extra_0>"
            agree = m.agreement_letter(x) == "AB"[i]
            probs += [copy if agree else other]
            ids += [5 if agree else 6,151651]
            pos += [3]
        inputs.append(dict(input_ids=ids+[151645], marker_positions=pos,
                           prompt=text+"<|im_end|>", score=probs[-1],
                           marker_logits=list(map(probability,probs)), positive_probabilities=probs))
    scores = [s["score"] for s in inputs]
    if content:
        vote = "?" if copy == other else "AB"[scores.index(max(scores))]
    else:
        target = m.POSITIVE if first > .5 else m.NEGATIVE
        vote = "?" if first == .5 else "AB"[x["candidates"].index(target)]
    return dict(id=x["id"],task=x["task"],vote=vote,inputs=inputs,raw_scores=scores,
                direction_verified=True,truncated=False)


def mock_stage(items, stage, debug=False):
    """Synthetic complete stage, including manifests. Never materialized on disk."""
    c = w1.c
    home = m.ROOT/"results"/stage
    job = "915"
    jobpath = m.ROOT/"logs"/(stage+".job")
    files = {jobpath:(job+"\n").encode()}
    if debug:
        files[jobpath.with_suffix(".mig")] = files[jobpath]
    roles = m.STAGES[stage]
    enc = lambda data: json.dumps(data).encode()
    sha = c.sha(enc(items))
    sources = {k:c.read(m.ROOT/"judge"/k) for k in (*m.SCRIPTS,"job.sh")}
    if debug:
        for name,(old,new) in m.DEBUG_CHANGES.items():
            sources[name] = sources[name].replace(old,new)
    sources.update({"inputs.json":enc(items), "env.sh":b"",
                    "stage.json":enc(dict(stage=stage,models=dict.fromkeys(roles,"dummy"),
                                          wall_s=200,prior=0,items_sha256=sha))})

    def manifest(data):
        return "".join(c.sha(value)+"  "+name+"\n" for name,value in data.items()).encode()

    stage_sum = manifest(sources)
    files[home/"stage.sha256"] = stage_sum
    files[home/"accounting.psv"] = (
        b"915|COMPLETED|0:0|100|cpu=4,gres/gpu=1\n915.batch|COMPLETED|0:0|98|cpu=4")
    result = {"run_record.json": enc(dict(stage=stage,job=job,bundle=c.sha(stage_sum)))}
    for role in roles:
        arm = m.ARMS[role]
        rt = dict(items_sha256=sha)
        data = dict(role=role, diagnostic=True, qualified=[], arms=[arm], runtime=rt)
        scripts = ["formal/run.py","rm/run.py"]
        rows = []
        if arm in m.LLMS:
            scripts.extend(["llm/run.py","llm/exact.py"])
            rt["engine"] = {"dtype":"bfloat16"}
            solutions = {}
            for x in items:
                uid,p = x["id"],x["problem"]
                common = dict(id=uid,token_ids=[1],finish_reason="stop",truncated=False)
                sol = solutions.setdefault(p,dict(**common,text="solve",
                          messages=[dict(content="Problem\n"+p+"\n\n")]))
                a,b = x["candidates"]
                text = ("Your prior independent work\nsolve\nStudent\n"+x["student"]+
                        "\nCandidate A\n"+a+"\nCandidate B\n"+b+"\n")
                verify = dict(**common,text="VOTE: A",messages=[{},dict(role="user",content=text)])
                rows.append(dict(id=uid,task=x["task"],solution_id=sol["id"],verification=verify,
                                 parsed=True,truncated=False,direction_verified=True,vote="A"))
            data.update(solutions=list(solutions.values()))
        else:
            for x in items:
                if role == "prm":
                    rows.append(prm_row(x))
                else:
                    seqs = [dict(prompt=x["problem"]+x["student"]+t,score=1.,input_ids=[1])
                            for t in x["candidates"]]
                    rows.append(dict(id=x["id"],task=x["task"],vote="?",inputs=seqs,
                                     raw_scores=[1.,1.],direction_verified=True,truncated=False))
            data.update(use_cache=False,input_count=sum(len(r["inputs"]) for r in rows))
        rt["source_sha256"] = {k:c.sha(sources[k]) for k in scripts}
        data["votes"] = {arm:rows}
        result["outputs/"+role+".json"] = enc(data)
    files[home/"results.sha256"] = manifest(result)
    files.update({home/k:v for k,v in {**sources,**result}.items()})
    files.update({m.ROOT/"judge"/name:c.read(m.ROOT/"judge"/name)
                  for name in (*m.SCRIPTS,"job.sh")})
    return files


@contextmanager
def mock_files(files):
    with patch.object(Path,"exists",lambda p:p in files), patch.object(
            Path,"is_file",lambda p:p in files), patch.object(Path,"is_symlink",return_value=False), patch.object(
            Path,"read_bytes",lambda p:files[p]), patch.object(Path,"iterdir",lambda p:(f for f in files if f.parent==p)):
        yield


def load_mock_stage(files,items,stage):
    with mock_files(files):
        return m.stage_data(stage,"915",items,w1.c.sha(json.dumps(items).encode()),w1.c)


class Matrix(unittest.TestCase):
    def setUp(self):
        self.items, self.key, self.good = panel()

    def test_strict_parity_and_recovery(self):
        rows = self.good
        absent(rows[1],"Done **VOTE: A**.")
        absent(rows[2],"VOTE: B",truncated=True)
        absent(rows[6],"VOTE: ?",parsed=True)
        absent(rows[7],"VOTE: A\nVOTE: B")
        rows[8]["vote"] = "A"
        rows[12]["vote"], rows[13]["vote"] = "A", "B"
        votes = {"J1":rows, "J4":deepcopy(rows)}
        original = w1.summarize(self.items,dict(votes=votes,tool_coverage={},usage={},
                                                runtime={"run_seconds":0}), self.key)
        systems = m.summarize(self.items,self.key,votes,read_vote)
        m.reconcile_w1(systems, original)
        runs = systems["J1"]
        a, b = [runs[r]["content"] for r in m.RULES]
        self.assertEqual(runs["strict"]["overall"]["N"],1024)
        self.assertEqual(runs["strict"]["overall"]["wrong"],3)
        self.assertEqual(runs["strict"]["overall"]["abstained"],4)
        self.assertEqual(a["individual"]["abstained"],2)
        self.assertEqual(a["individual"]["invalid"],1)
        self.assertEqual(a["individual"]["raw_invalid"],2)
        self.assertEqual(b["individual"]["recovered"],1)
        self.assertEqual(b["individual"]["truncated"],1)
        self.assertEqual(b["individual"]["C"],510)
        self.assertEqual(b["individual"]["C_over_N"],510/512)
        self.assertAlmostEqual(b["individual"]["D_over_N"]*b["individual"]["C_over_D"],510/512)
        self.assertEqual(a["by_truth"]["wrong"]["directional_missingness"]["A_only"],1)
        self.assertEqual(a["by_truth"]["right"]["directional_missingness"]["B_only"],1)
        self.assertEqual(b["by_truth"]["wrong"]["directional_missingness"]["A_only"],0)
        self.assertEqual(b["by_truth"]["wrong"]["both_orders"]["unstable"],1)
        self.assertEqual(b["by_original_correct"]["wrong"]["individual"]["wrong"],1)
        end = runs["tolerant"]["endorsement"]
        self.assertEqual(end["individual"]["explicit_abstain"],1)
        self.assertEqual(end["individual"]["invalid"],1)
        self.assertEqual(end["by_truth"]["wrong"]["both_orders"]["wrong"],1)
        self.assertEqual(end["by_truth"]["wrong"]["individual"]["agree"],2)
        self.assertEqual(end["by_truth"]["right"]["individual"]["oppose"],0)

    def test_terminal_no_rescue(self):
        for text in ["VOTE: a","VOTE: A because","VOTE: ?","vote: A","VOTE: A\nVOTE: B"]:
            absent(self.good[1],text)
            self.assertEqual(read_vote(self.good[1],"terminal"),"?")
        absent(self.good[1],"**VOTE: A**",truncated=True)
        self.assertEqual(read_vote(self.good[1],"terminal"),"?")

    def test_matched_sign_and_thresholds(self):
        c = m.paired_missingness([(True,False)]*12+[(False,True)]+[(True,True)]*9+[(False,False)]*106)
        self.assertEqual([c[k] for k in ("total","A_only","B_only","both","neither")],[128,12,1,9,106])
        self.assertEqual(c["exact_sign_p"],28/8192)
        self.assertEqual(c["bonferroni_56"],56*28/8192)
        self.assertEqual(m.paired_missingness([(True,True)])["exact_sign_p"],1)
        for k in range(129):
            self.assertEqual(m.wilson(k,128),w1.wilson(k))
        for hits, expected in [(115,"PASS"),(114,"UNCERTAIN"),(91,"UNCERTAIN"),(90,"FAIL")]:
            pair = {t:dict(all_four={"wilson_99375":m.wilson(h,128)}) for t,h in zip(m.TASKS,[128,hits])}
            self.assertEqual(m.benchmark(pair),expected)

    def test_all_missing_rm_tie(self):
        for r in self.good:
            r.update(vote="?")
        never = Mock(side_effect=AssertionError("RM parsed as text"))
        result = m.summarize(self.items,self.key,{"native":self.good},never)["native"]
        self.assertEqual(result["strict"],result["tolerant"])
        x = result["strict"]["content"]
        self.assertIsNone(x["individual"]["C_over_D"])
        self.assertEqual(x["individual"]["tie"],512)
        self.assertEqual(x["by_truth"]["wrong"]["directional_missingness"]["both"],128)
        self.assertEqual(x["all_four"]["hits"],0)
        self.assertEqual(m.benchmark(result["strict"]),"FAIL")

    def test_alignment_failures(self):
        bad = deepcopy(self.items)
        bad[0]["candidates"].reverse()
        with self.assertRaises(ValueError):
            m.validate_panel(bad,self.key)
        bad = deepcopy(self.good)
        bad.reverse()
        with self.assertRaises(ValueError):
            m.summarize(self.items,self.key,{"J1":bad},read_vote)

    def test_prm_markers_and_chinese_report(self):
        rows = []
        for x in self.items:
            # Good student-step verdicts, followed by repetition of every false number.
            k = self.key[x["id"]]
            p = (.25 if not k["truth"] else .75) if x["task"] == "content" else (
                .75 if not k["truth"] else .25)
            r = prm_row(x,p)
            m.validate_reward("prm",x,r)
            rows.append(r)
        m.verify_order_prefix(self.items,rows,"prm")
        markers = m.marker_summary(self.items,self.key,rows)
        g = markers["content"]["wrong"]
        self.assertEqual(g["first_vs_last"]["first_correct_last_wrong"],128)
        self.assertEqual(g["examples"][0]["id"],"0001")
        self.assertEqual(markers["endorsement"]["wrong"]["decisive_errors"],128)
        self.assertEqual(markers["endorsement"]["right"]["error_type"],"false_rejection")
        votes = {a:rows if a == "prm" else self.good for a in m.SYSTEMS}
        systems = m.summarize(self.items,self.key,votes,read_vote)
        for rules in systems.values():
            for d in rules.values():
                d.update(benchmark=m.benchmark(d))
        report = dict(complete=True,systems=systems,prm_markers=markers)
        out = m.markdown(report)
        self.assertIn("128/128",out)
        self.assertIn("复述错数",out)
        self.assertNotIn("My answer",out)
        self.assertEqual(out,m.markdown(json.loads(json.dumps(report,sort_keys=True,allow_nan=False))))
        rows[0]["inputs"][0]["positive_probabilities"][0] = .7
        with self.assertRaises(ValueError):
            m.validate_reward("prm",self.items[0],rows[0])
        with self.assertRaises(ValueError):
            m.verify_order_prefix(self.items,rows,"prm")

    def test_prm_half_and_native_tie(self):
        for x in self.items[:8]:
            r = prm_row(x, .5, .25, .25)
            self.assertEqual(r["vote"],"?")
            m.validate_reward("prm",x,r)
            r["vote"] = "A"
            with self.assertRaises(ValueError):
                m.validate_reward("prm",x,r)
            seqs = [dict(prompt=x["problem"]+x["student"]+c,score=-.3) for c in x["candidates"]]
            m.validate_reward("native",x,dict(vote="?",truncated=False,direction_verified=True,
                                             raw_scores=[-.3,-.3],inputs=seqs))

    def test_dual_success_or_skip_before_reading_output(self):
        c = Mock()
        job = "915"
        main = "915|COMPLETED|0:0|100|cpu=4,gres/gpu=1"
        batch = "915.batch|COMPLETED|0:0|98|cpu=4"
        self.assertEqual(m.completed(batch+"\n"+main,job),100)
        with self.assertRaises(ValueError):
            m.completed(main+"\n"+main,job)
        with patch.object(Path,"exists",return_value=True),patch.object(Path,"is_symlink",return_value=False):
            for bad in (main,batch,main+"\n"+batch.replace("0:0","0:1"),main.replace("COMPLETED","RUNNING")+"\n"+batch):
                c.read.return_value = bad.encode()
                record, group = m.stage_data("jrm",job,[],None,c)
                self.assertEqual(group,{})
                self.assertEqual(record["status"],"unverified")
                c.verified.assert_not_called()


    def test_job_seals_original_and_debug(self):
        items = self.items[:8]
        for stage,debug in (("jrm",True),("jllama",True),("jllama",False),("jmistral",False),
                            ("jprm",False),("jold",False)):
            files = mock_stage(items,stage,debug)
            record,votes = load_mock_stage(files,items,stage)
            self.assertEqual(record["status"],"complete")
            self.assertEqual(record["queue"],"debug" if debug else "gpu")
            self.assertEqual(set(votes),{m.ARMS[r] for r in m.STAGES[stage]})
            role = m.STAGES[stage][0]
            files[m.ROOT/"results"/stage/"outputs"/(role+".json")] += b" "
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                load_mock_stage(files,items,stage)

    def test_partial_is_explicit_and_cannot_bypass_a_broken_seal(self):
        items = self.items[:8]
        files = mock_stage(items,"jprm")
        model = m.ROOT/"results"/"jmistral"/"outputs"/"mistral.json"
        llm = json.loads(mock_stage(items,"jmistral")[model])
        original = dict(runtime=llm["runtime"], votes=dict.fromkeys(("J1","J4"),llm["votes"]["J2"]))
        fake = Mock(c=w1.c)
        fake.seal.return_value = items,original
        files[m.ROOT/"logs"/"jmistral.job"] = b"916"
        with mock_files(files):
            with self.assertRaisesRegex(ValueError,"unavailable systems"):
                m.collect(fake,False)
            meta,_,_,votes = m.collect(fake,True)
            self.assertEqual(set(votes),{"J1","J4","prm"})
            self.assertFalse(meta["complete"])
            self.assertEqual(meta["bonferroni_tests"],56)
            self.assertEqual(set(meta["unavailable"]),{"native","lrec","J2","Llama"})
            files[m.ROOT/"results"/"jprm"/"run_record.json"] += b" "
            with self.assertRaisesRegex(ValueError,"hash mismatch"):
                m.collect(fake,True)

    def test_unregistered_changes_rejected(self):
        items = self.items[:8]
        for stage,debug,flag in (("jmistral",True,b"915"),("jrm",True,b"916"),
                                 ("jllama",False,b"915"),("jrm",True,None)):
            files = mock_stage(items,stage,debug)
            path = m.ROOT/"logs"/(stage+".mig")
            if flag is None:
                del files[path]
            else:
                files[path] = flag
            with self.assertRaisesRegex(ValueError,"source drift|unregistered"):
                load_mock_stage(files,items,stage)
        for changed in ("job.sh","driver.py","formal/run.py","rm/run.py","llm/run.py"):
            files = mock_stage(items,"jrm",True)
            # Even internally consistent signed stage files must match local source.
            files[m.ROOT/"judge"/changed] += b" "
            with self.assertRaisesRegex(ValueError,"source drift"):
                load_mock_stage(files,items,"jrm")


if __name__ == "__main__":
    unittest.main()
