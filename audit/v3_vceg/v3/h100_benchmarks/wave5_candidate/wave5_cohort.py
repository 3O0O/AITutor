"""Select disjoint supplemental examples using public records and eligible anchors."""
import hashlib
import json
import re

PIN = "7fc735b47af27451a884cc1cbf20d9dc14b86e3ce633b5b44449c723f4dba11a"
CUE = re.compile(r"图|圖|示意|网格|方格纸|格点|阴影|路线路|地图|看表|下表|如下表|image|diagram|figure|illustrat|pictured|shown|graph|drawing|<img|https?://|\.(?:jpg|jpeg|png|svg|gif)\b", re.I)
RULE = "Exclude pinned keys; require existing eligible pinned anchor; reject visual cues in public target and anchor stem/options; order by SHA256('wave5-text-lt-v1/' + episode_id), take first 8."


def digest(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def public_record(row):
    track, key, ep, history, _, _ = row
    return dict(track=track, key=key, public_problem=ep["target_question_public"]["stem"],
                pinned_anchor=(ep.get("pinned_anchor") or {}).get("stem"), visible_turns=history)


def supplement(episodes, pinned):
    candidates = []
    for ep in episodes:
        anchor = ep.get("pinned_anchor")
        if not anchor or ep["episode_id"] in pinned:
            continue
        public = [{"stem":p["stem"],"options":p.get("options",{})}
                  for p in (ep["target_question_public"], anchor)]
        if CUE.search(json.dumps(public, ensure_ascii=False)):
            continue
        rank = hashlib.sha256(("wave5-text-lt-v1/"+ep["episode_id"]).encode()).hexdigest()
        candidates.append((rank, ep["episode_id"], ep, public))
    selected = sorted(candidates, key=lambda x:x[:2])[:8]
    if len(selected) != 8:
        raise ValueError("insufficient distinct public text-only examples")
    manifest = [dict(key=k, rank=h, target=p[0], anchor=p[1], anchor_qid=e["pinned_anchor"]["qid"])
                for h,k,e,p in selected]
    return [("lt",k,e,[],None,0) for _,k,e,_ in selected], manifest
