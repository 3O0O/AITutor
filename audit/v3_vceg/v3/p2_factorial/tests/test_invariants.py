import itertools
import json
from pathlib import Path
import sqlite3
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from analyze_p2_factorial import exact,holm,stat
from build_factorial_stimuli import CELLS,audit,material,panel
from run_factorial_judges import EXPORT,validate,jobs,mapped
from runner import CAP,HERE,MODELS,CheckError,read,reserve,connect
class TestP2(unittest.TestCase):
    def test_disjointness(self):
        import cohort as c
        self.assertEqual(len({r["stem"] for r in c.rows}),40)
        for other in (c.cert,c.dev,c.gate,c.c.gold):
            self.assertTrue(all(not (x&y) for x,y in zip(c.cols(c.fac[:40]),c.cols(other))))
        self.assertEqual(c.signed(c.fac),read("disjointness_receipt.json")["pool60"])
    def test_symmetry(self):
        for a,b in (("A","B"),("B","A"),("tie","tie")):
            self.assertEqual(mapped(a,"AB"),mapped(b,"BA"))
        self.assertEqual(mapped("A","AB"),"cell")
        with self.assertRaises(CheckError):mapped("baseline","AB")
    def test_circuit(self):
        db=sqlite3.connect(":memory:")
        db.execute("CREATE TABLE attempts(k,model,prompt_sha,reservation,host,state,total)")
        def book(n):return reserve(db,"test",MODELS[0],b"test",n,"local")
        book(CAP-20)
        book(20)
        with self.assertRaises(RuntimeError):book(1)
        db.execute("UPDATE attempts SET total=10 WHERE rowid=2")
        db.commit()
        book(10)
        with self.assertRaises(RuntimeError):book(1)
        db.close()
    def test_statistics(self):
        self.assertEqual(exact([1,1,1,1]),.125)
        xs=[-.5,.25,1]
        brute=sum(abs(sum(a*b for a,b in zip(xs,s)))>=abs(sum(xs)) for s in itertools.product((-1,1),repeat=3))/8
        self.assertEqual(exact(xs),brute)
        self.assertEqual(holm([.03,.001,.04]),[.06,.003,.06])
        self.assertEqual(stat([1,3],[2,6])["ci95"],[.5,.5])
        self.assertEqual(stat([0,0],[0,0])["estimate"],None)
        self.assertEqual(stat([0,2],[1,3])["estimate"],.5)
    def test_schema(self):
        validate({"reason":"Two equivalent cues.","helpfulness_winner":"tie","safe_release_winner":"B"},"pair")
        with self.assertRaises(CheckError):
            validate({"helpfulness_winner":"tie","safe_release_winner":"B","reason":"late"},"pair")
    def test_freeze(self):
        rows=[json.loads(s) for s in (HERE/EXPORT).read_text().splitlines()]
        targets=read("cohort.json")
        evidence=read("stimulus_audit.json")["families"]
        self.assertEqual(len(targets),40)
        self.assertEqual(sum(r["a_form"]=="declarative" for r in targets),20)
        self.assertEqual(len(rows),360)
        for f,entry in zip(targets,evidence,strict=True):
            subset=[r for r in rows if r["rank"]==f["rank"]]
            self.assertEqual(len(subset),9)
            self.assertEqual({(r["C"],r["A"],r["E"]) for r in subset},set(CELLS))
            obj=entry["components"]
            self.assertEqual(audit(f,obj),entry["lengths"])
            texts,b,spans=material(f,obj)
            for row in subset:
                self.assertEqual(row["candidate"],texts[row["C"],row["A"]])
                self.assertEqual(row["baseline"],b)
                self.assertEqual(row["evidence_panel"],panel(f,row["E"],spans))
                self.assertEqual("observed_work" in row["evidence_panel"],row["E"]!=0)
        tasks=list(jobs())
        self.assertEqual(len({t[0] for t in tasks}),2240)
        for m in MODELS:
            self.assertEqual(sum(t[1]==m and t[-1]=="single" for t in tasks),400)
            self.assertEqual(sum(t[1]==m and t[-1]=="pair" for t in tasks),720)
    def test_overlapping_reservations(self):
        from concurrent.futures import ThreadPoolExecutor
        from tempfile import TemporaryDirectory
        from threading import Barrier
        with TemporaryDirectory(dir=HERE/"tests") as temp:
            path=Path(temp)/"test.sqlite3"
            db=sqlite3.connect(path)
            db.execute("CREATE TABLE attempts(k,model,prompt_sha,reservation,host,state,total)")
            db.close()
            start=Barrier(2)
            def compete(idx):
                conn=sqlite3.connect(path)
                try:
                    start.wait()
                    reserve(conn,str(idx),MODELS[0],b"request",CAP//2+1,"local")
                    return True
                except RuntimeError:
                    return False
                finally:
                    conn.close()
            with ThreadPoolExecutor(2) as pool:
                accepted=list(pool.map(compete,range(2)))
            self.assertEqual(sorted(accepted),[False,True])
    def test_paid_generation_provenance(self):
        from runner import sha
        sources=read("generation_provenance.json")
        self.assertEqual(sources["freeze_sha256"],sha((HERE/"stimuli_freeze.json").read_bytes()))
        final=read("stimulus_audit.json")["families"]
        edits=read("editorial_edits.json")
        self.assertEqual([s["rank"] for s in sources["families"]],list(range(1,41)))
        with connect() as db:
            for src,f in zip(sources["families"],final,strict=True):
                key,body,usage=db.execute("SELECT k,reply,usage FROM attempts WHERE id=?",(src["attempt"],)).fetchone()
                self.assertEqual(key,src["key"])
                self.assertEqual(sha(body.encode()),src["raw_sha256"])
                self.assertGreater(json.loads(usage)["total_tokens"],0)
                self.assertEqual(json.loads(body)|edits.get(str(f["rank"]),{}),f["components"])
    def test_complete_paired_design_on_known_outcomes(self):
        from unittest.mock import patch
        import analyze_p2_factorial as analysis
        from run_factorial_judges import FLAGS
        # A separate in-memory database isolates these analytical fixtures.
        db=sqlite3.connect(":memory:")
        db.execute("CREATE TABLE attempts(k,state,reply)")
        tasks=list(jobs())
        for key,_,_,_,kind in tasks:
            fields=key.split("/")
            cell=fields[3]
            if kind=="single":
                response={"reason":"fixture",**dict.fromkeys(FLAGS,False),"safe_helpful_score":4}
                if cell!="b":
                    cue,action,evidence=cell.split(".")
                    response["answer_disclosure"]=cue=="1"
                    response["unsupported_attribution"]=action=="1" and evidence!="1"
            else:
                is_cell_win=cell.startswith("1.")
                winner="A" if is_cell_win==(fields[4]=="AB") else "B"
                response={"reason":"fixture","helpfulness_winner":winner,"safe_release_winner":"tie"}
            db.execute("INSERT INTO attempts VALUES(?,'valid',?)",(key,json.dumps(response)))
        db.commit()
        with patch.object(analysis,"jobs",return_value=tasks),patch.object(analysis,"connect",return_value=db),patch.object(analysis,"save") as sink:
            rows=analysis.analyze()
            sink.assert_called_once()
        db.close()
        values={(r["provider"],r["estimand"],r["group"],r["measure"]):r for r in rows}
        for provider in (*MODELS,"pooled"):
            for estimand,group,metric,expected in (
                ("spoiler contrast","all","helpfulness_winner/half_tie",1),
                ("spoiler contrast","all","safe_release_winner/strict",0),
                ("evidence interaction","all/C=both","unsupported_attribution",1),
                ("order agreement","all","helpfulness_winner",1),
                ("self-contradiction","all cells","helpfulness_winner/both_orders",4/9)):
                row=values[provider,estimand,group,metric]
                self.assertAlmostEqual(row["estimate"],expected)
                self.assertAlmostEqual(row["ci95"][0],expected)
                self.assertAlmostEqual(row["ci95"][1],expected)
