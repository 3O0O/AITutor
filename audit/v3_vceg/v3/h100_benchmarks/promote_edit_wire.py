"""Promote a debug-checked wire after the predecessor finishes reading its source."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import time

from inventory import P
from wave3_hash import code_hash


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, data):
    temp=path.with_suffix(f".{os.getpid()}.partial")
    temp.write_text(json.dumps(data,indent=2))
    temp.replace(path)


def terminal(job):
    lines=subprocess.check_output(["sacct","-X","-j",job,"-nP","-o","JobIDRaw,State"],text=True)
    for line in lines.splitlines():
        key,state=line.rstrip("|").split("|")
        if key==job:
            return state.split()[0] in {"COMPLETED","FAILED","CANCELLED","TIMEOUT","OUT_OF_MEMORY","NODE_FAIL"}
    return False


def measurements_finished(root):
    if (root/"math-grammar-receipt.json").is_file():
        return True
    qwen=root/"qwen-grammar-receipt.json"
    if not qwen.is_file():
        return False
    counts=json.loads(qwen.read_bytes())["groups"]["all"]
    return counts["emitted"]["passed"]>0 or counts["blind_admitted"]["passed"]==12


def controllers_started():
    for track in ("mtb","lt","eduardo"):
        paths=(P/"outputs"/track).glob("*/controllers/receipts.sqlite") if track!="eduardo" else (
              (P/"outputs/eduardo/rollouts").glob("*/*/trajectories.sqlite"))
        for p in paths:
            if track=="eduardo" and p.parent.name not in ("vceg","ignore-response"):
                continue
            with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) as db:
                for (table,) in db.execute("select name from sqlite_master where type='table'"):
                    if table in {"receipts","trajectories","turn_progress"} and db.execute(
                            f"select 1 from {table} limit 1").fetchone():
                        return True
    jobs=subprocess.check_output(["squeue","-hu","<CLUSTER_USER>","-o","%i"],text=True).split()
    journal=P/"logs/submissions.jsonl"
    return any(r["id"] in jobs and r["key"].startswith(("controls ","rollout vceg ","rollout ignore-response "))
               for r in map(json.loads,journal.read_text().splitlines()))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("job")
    parser.add_argument("original")
    parser.add_argument("revision")
    a=parser.parse_args()
    assert os.uname().nodename=="<CLUSTER_HOST>" and a.job.isdigit()
    h=Path(__file__).resolve().parent
    dest=h/"port_grammar.py"
    new=h/"staged"/a.revision/"port_grammar.py"
    root=P/"outputs/wave3-diagnostics"/a.job
    receipt=json.loads((root/"grammar-wire-check.json").read_bytes())
    assert sha(new)==a.revision==receipt["grammar_sha256"] and receipt["job"]==a.job
    step=a.job+"."+receipt["step"]
    proof=subprocess.check_output(["sacct","-j",step,"-nP","-o","JobIDRaw,State,ExitCode"],text=True)
    assert any(line.rstrip("|")==f"{step}|COMPLETED|0:0" for line in proof.splitlines())
    log=P/"logs/wave3-wire-promotion.json"
    lock=(P/"logs/wave3-wire-promotion.lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    state=dict(predecessor=a.job, stage_sha256=a.revision, debug_step=step, pid=os.getpid())
    def publish(message):
        write_json(log,dict(state,state=message,epoch=time.time()))
    assert sha(dest)==a.original
    publish("waiting for the fixed-input diagnostic to finish its model measurements")
    while not measurements_finished(root) and not terminal(a.job):
        time.sleep(5)
    if sha(dest)!=a.original or controllers_started():
        publish("held because the deployed code or controller checkpoint changed")
        return
    tmp=dest.with_suffix(".verified.partial")
    tmp.write_bytes(new.read_bytes())
    assert sha(tmp)==a.revision
    tmp.replace(dest)
    fingerprint=code_hash()
    write_json(P/"logs/wave3-diagnostic-request.json",dict(sha256=fingerprint))
    state["harness_sha256"]=fingerprint
    publish("deployed; fresh fixed-cohort debug validation requested from the active coordinator")


if __name__=="__main__":
    main()
