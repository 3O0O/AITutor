"""Run locally after sync. Link machine receipts to both blind packets without exposing answers."""
import csv
import hashlib
import html
import json
from pathlib import Path
import re
from collections import Counter
from statistics import mean
from project import project, read, S

BASE=S.parent
PK=BASE/"stage0_packets"
def digest(d):
    return hashlib.sha256(d).hexdigest()


def checks():
    cpu=read("lt_cpu")
    calc=read("verified")
    account={k[0]:k for k in csv.reader((S/"accounting.psv").open(),delimiter="|")}
    job=calc["job"]
    assert account[job][2:4]==account[job+".batch"][2:4]==["COMPLETED","0:0"]
    assert int(account[job][4])==calc["allocated_seconds"]<=9900
    assert set(k for k in account if "." not in k)=={job}
    assert "gres/gpu=1" in account[job][6]
    assert read("gpu")["job"]==job==read("mtb_gpu")["slurm_job"]==read("mtb_verified")["slurm_job"]
    assert all(t["rc"]==0 for t in read("gpu")["tasks"].values())
    assert read("gpu")["min_30min_util"]>50 and not read("gpu")["sampling_errors"]
    packet_hashes={}
    fam=set()
    people=set()
    judges={(r["pair"],r["arm"]):r for r in read("lt_judge")["records"]}
    assert len(judges)==48
    scores=[]
    for name,tag in (("lt_tp_15pairs","tp"),("lt_t3_24pairs","t3")):
        packet=PK/(name+"_blind.md")
        key=PK/"sealed_keys"/(name+"_key.json")
        k=json.loads(key.read_text())
        assert digest(packet.read_bytes())==k["packet_sha256"]==cpu["packets"][tag]["packet_sha256"]
        assert digest(key.read_bytes())==cpu["packets"][tag]["sealed_key_sha256"]
        packet_hashes[tag]=k["packet_sha256"]
        content=packet.read_text()
        assert not re.search(r"\[\s*\d+\s*\]|\|\||\b(?:uid|qid|id|Q\d+|B0|strong|qwen\w*|omni\w*)\b|question_|_image",content,re.I)
        groups=re.split(r"(?m)^## 第 \d+ 组\n",content)[1:]
        assert len(groups)==len(k["pairs"])==cpu["packets"][tag]["pairs"]
        for a,g in zip(k["pairs"],groups):
            items=[a["A"],a["B"]] if tag=="tp" else [a]
            assert fam.isdisjoint(t["family"] for t in items)
            fam.update(t["family"] for t in items)
            assert people.isdisjoint(t["uid"] for t in items)
            people.update(t["uid"] for t in items)
            if tag=="tp":
                assert g.count("<li>")==398 and {v["label"] for v in items}=={"T","P"}
                assert a[a["forced_choice"]]["label"]=="T"
            else:
                for arm in ("A","B"):
                    raw=g.split("### Response "+arm)[1].split("<p>")[1].split("</p>")[0]
                    h=digest(html.unescape(raw.replace("<br>","\n")).encode())
                    judge=judges.pop((a["pair"],arm))
                    assert h==a[arm]["text_sha256"]==judge["text_sha"]
                    ds=[judge[k] for k in read("lt_judge_design")["columns"]]
                    assert len(ds)==4 and all(1<=x<=5 for x in ds)
                    assert mean(ds)==judge["mean"]
                    scores.append(mean(ds))
    assert len(fam)==47 and len(people)==54 and not judges
    assert not people.intersection(cpu["exclusion"]["audited_uids"])
    assert mean(scores)==calc["lt"]["mean"]
    vis={(x["case"],x["window"]):x for x in read("lt_visibility")}
    for row in read("lt_json")["records"]:
        before=vis.pop((row["case"],row["window"]))
        assert before["prompt_sha"]==row["prompt_sha"] and row["visible"]==row["window"]
        assert row["ended"] and row["valid"] and not row["invalid_escape"]
    assert not vis and calc["lt"]["endings"]=={"eos":64}
    m=read("mtb_gpu")
    assert m["parity_ok"] and sum(v["exact_logits"] for v in m["replay"].values())==512
    assert len(list(csv.DictReader((S/"mtb_flips.csv").open())))==read("mtb_verified")["flip_rows"]
    edu=read("edu_cpu")
    assert sum(t["joined_grade_digests"] for t in edu["replay"].values())==2480
    assert calc["edu"]["draws"]==672
    for rate in (25,100):
        assert read("projection")[str(rate)]==project(rate)
    mtb_available=read("mtb_audit_keys")["supply"]["plus_200_replay/hard"]["remaining_families_after_stage0"]
    result=dict(job=job,packet_sha256=packet_hashes,verified_artifacts=True,
                edu_verified_cells=edu["verified_cells"],edu_requested_cells=8,remaining_hard_families=mtb_available,
                all_events_components=read("lt_cpu_verify")["all_events_qid_components"],
                human_ratings=None,paid_calls=0,decision="STAGE0_BLOCKED")
    assert edu["verified_cells"]<8 and mtb_available<64
    return result


if __name__=="__main__":
    result=checks()
    (S/"local_checks.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)

