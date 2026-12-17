"""Read only the public, pinned releases; print aggregates without storing student text.
Python 3.9+, standard library and curl. Each release retains its own license (math_notes.md).
"""
from collections import Counter, defaultdict
import csv
import hashlib
import io
import json
import subprocess

GH = "https://raw.githubusercontent.com/"
HF = "https://huggingface.co/datasets/"

def get(url):
    data = subprocess.check_output(["curl", "-fsSL", "--retry", "2", url])
    print(url, hashlib.sha256(data).hexdigest())
    if url.endswith(".csv"):
        return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))
    if url.endswith(".jsonl"):
        return [json.loads(x) for x in data.splitlines()]
    return json.loads(data)

def mime():
    data = get(GH+"scrosseye/mime_dataset/5679ec0253bd9725de54774851274ef2192a70ad/dataset_minus_700_for_github.csv")
    print("Source", len(data), Counter(i["Source"] for i in data))
    wrong = [i for i in data if i["Source"]=="real" and i["Category"].startswith("False_")]
    print("wrong",len(wrong),Counter(i["Category"] for i in wrong))
    for label in ("all_wrong","only_misconception"):
        rows = [i for i in wrong if label=="all_wrong" or i["Category"]=="False_Misconception"]
        all_cells, train = defaultdict(Counter), defaultdict(Counter)
        def key(i):
            return (i["QuestionId"], i["MC_Answer"])
        for i in rows:
            all_cells[key(i)][i["FinalCode"]] += 1
            if i["split"] == "train":
                train[key(i)][i["FinalCode"]] += 1
        print(label, "rows, cells, in-sample modal hits", len(rows),len(all_cells),sum(max(d.values()) for d in all_cells.values()))
        print("cells with runner-up >=20", sum(1 for d in all_cells.values() if len(d)>1 and d.most_common(2)[1][1]>=20))
        if label=="only_misconception":
            print("31774", [(a,dict(d)) for (q,a),d in all_cells.items() if q=="31774"])
        for split in ("validation","test"):
            test=[i for i in rows if i["split"]==split]
            hits=sum(key(i) in train and train[key(i)].most_common(1)[0][0]==i["FinalCode"] for i in test)
            print("train mode",split,hits,len(test),hits/len(test))
    print("Using all wrong answers as denominator, train mode residual on known positive cases is conditional on true 'Misconception'.")
    
def counts():
    root=GH+"sonkar-lab/malrulelib/8ddedfb637405ae1dc7483b068e3df39b9b7b575/data/"
    r=get(root+"raw_data.csv")
    print("rows, problems, rules, (rule,template), diff flag",len(r),len({i["problem_text"] for i in r}),len({i["malrule_id"] for i in r}),len({(i["malrule_id"],i["template_id"]) for i in r}),Counter(i["answers_differ"] for i in r))
    print(Counter(i["experiment_type"] for i in get(root+"experiment_pairs.csv")))
    for split in ("train","validation","test"):
        print("Bridge",split,len(get(HF+"rose-e-wang/bridge/resolve/8f469883aa7d7a5c1d64e5c961a033ce71d21f5e/"+split+".json")))
        if split=="validation":
            continue
        print("MathDial",split,len(get(GH+"eth-nlped/mathdial/600350952cf11f9d7e745df059b4e5723b34aa6e/data/"+split+".jsonl")))
        r=get(HF+"Eedi/Question-Anchored-Tutoring-Dialogues-2k/resolve/6d4eb56961aa098a901a1043aa98013dba7cf1ed/anchored-dialogues/"+split+".csv")
        print("QATD",split,len(r),len({i["InterventionId"] for i in r}))
    ids = []
    for p in ["MRBench/MRBench_V1.json","MRBench/MRBench_V2.json","BEA_Shared_Task_2025_Datasets/mrbench_v3_devset.json","BEA_Shared_Task_2025_Datasets/mrbench_v3_testset.json"]:
        r=get(GH+"kaushal0494/UnifyingAITutorEvaluation/bbef521ddb875f2cc8a5ee798f4066965a7cfd8a/"+p)
        ids.append({i["conversation_id"] for i in r})
        print(p,"contexts, IDs, replies, sources",len(r),len(ids[-1]),sum(len(i.get("anno_llm_responses",i.get("tutor_responses"))) for i in r),Counter(i.get("Data") for i in r))
    print("V1 and V2 overlap in IDs",len(ids[0]&ids[1]),"BEA dev/test overlap",len(ids[2]&ids[3]))

if __name__ == "__main__":
    mime()
    counts()
