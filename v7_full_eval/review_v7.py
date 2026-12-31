"""Prepare private IW card worksheets and verify two independent attestations."""
from __future__ import annotations
import argparse
import json
import os
from campaign_v7 import (PRIVATE, REGISTRY, atomic, custody, digest, load_panels,
                         require, sha, uid, validate_structure)
from offline_judge_v7 import Judge, MODELS


def worksheet(panels):
    """No transfer items or generated dialogue enter an IW review."""
    return [dict(code=uid(r),problem=r["problem"],reference=str(r["answer"]),
                 milestones=[],equivalent_paths_note="") for s,rows in panels.items()
            if s.startswith("S") for r in rows]


def criteria_for(panels,cards):
    source={x["code"]:x for x in worksheet(panels)}
    require(len(cards)==len(source) and {r["code"] for r in cards}==set(source),"Incomplete cards")
    criteria={}
    judge=Judge(MODELS[0])
    for row in cards:
        ref=source[row["code"]]
        require(row["problem"]==ref["problem"] and row["reference"]==ref["reference"],"Source drift")
        item=dict(verified_answer=row["reference"],milestones=row["milestones"],
                  equivalent_paths_note=row["equivalent_paths_note"])
        judge.prefix("Validation",[dict(role="student",content="Check")],item)
        criteria[row["code"]]=item
    return criteria


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("worksheet","check","accept"))
    parser.add_argument("--reviews",nargs=2,metavar=("REVIEW_ONE","REVIEW_TWO"))
    args=parser.parse_args()
    os.umask(0o077)
    reg=json.loads(REGISTRY.read_bytes())
    if reg["verified"]:
        panels=load_panels(reg,PRIVATE)
    else:
        require(args.action=="worksheet","Full exclusion proof required before acceptance")
        panels=validate_structure(reg,PRIVATE/"preliminary")
    folder=PRIVATE/"review_inputs"/sha(REGISTRY)
    if args.action=="worksheet":
        dest=folder/"worksheet.json"
        atomic(dest,worksheet(panels),frozen=True)
        print("Prepared private worksheet",dest.relative_to(PRIVATE),len(worksheet(panels)))
        return
    criteria=criteria_for(panels,json.loads((folder/"cards.json").read_bytes()))
    print("Card digest",digest(criteria))
    if args.action=="check":
        return
    require(args.reviews,"Two reviews are required")
    files=[(folder/name).resolve() for name in args.reviews]
    require(all(f.parent==folder.resolve() and f.is_file() for f in files)
            and not files[0].samefile(files[1]),"Use distinct private review files")
    votes=[json.loads(f.read_bytes()) for f in files]
    for vote in votes:
        require(set(vote)=={"reviewer","confirmed","criteria_digest"},"Unexpected attestation fields")
    receipt=folder/("joint-"+digest(votes)+".json")
    atomic(receipt,dict(registry_sha256=sha(REGISTRY),reviews=votes,criteria=criteria),frozen=True)
    custody(receipt,panels,sha(REGISTRY))
    atomic(PRIVATE/"review.json",json.loads(receipt.read_bytes()),frozen=True)
    print("Registered two independent attestations for",len(criteria),"cards")


if __name__=="__main__":
    main()
