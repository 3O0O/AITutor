import hashlib
import json
from collections import defaultdict
from pathlib import Path
from .tasks import rows


def episodes(data):
    bank = {str(r["id"]): r["info"] for r in rows(data / "questions.jsonl")}
    gold = {
        r["_key"].split("||")[0]: r["_key"]
        for r in rows(data / "human_an_updated.jsonl")
    }

    def prefixes(info):
        return {
            tuple(p.split("----")[:n])
            for p in info["concepts"]
            for n in range(2, len(p.split("----")) + 1)
        }

    for r in rows(data / "sequences_long.jsonl"):
        uid = str(r["uid"])
        if uid not in gold:
            continue
        seq = r["sequence"]
        t = seq[-1]
        q = str(t["question"])
        target = bank[q]
        stem = target["content"]
        keys = prefixes(target)
        relevant = []
        seen = set()
        for j in reversed(range(len(seq) - 1)):
            e = seq[j]
            k = str(e["question"])
            if k == q or e["timestamp"] >= t["timestamp"]:
                continue
            item = bank[k]
            common = prefixes(item) & keys
            if not common or item["content"] == stem:
                continue
            relevant.append(
                dict(
                    qid=k,
                    date=e["timestamp"],
                    stem=item["content"],
                    options=item.get("options") or {},
                    kc=item["concepts"],
                    depth=max(map(len, common)),
                    correct=bool(e["response"]),
                    latest=k not in seen,
                    event_id=f"{uid}/{j}",
                )
            )
            seen.add(k)

        def rank(a):
            return -a["depth"], hashlib.sha256(
                ("ACL-MAIN-20261212-v1\0anchor\0" + uid + "\0" + a["qid"]).encode()
            ).hexdigest()

        anchors = sorted(
            (a for a in relevant if a["correct"] and a["latest"]), key=rank
        )[:5]
        yield dict(
            episode_id=gold[uid],
            uid=uid,
            current_qid=q,
            target_question_public={
                "stem": stem,
                "options": target.get("options") or {},
            },
            pinned_anchor=anchors[0] if anchors else None,
            top5_positive_anchors=anchors,
            recent_history_compact=[],
            evidence=relevant,
        )


def clear_claims(ep):
    from clear.context import Evidence, GovernanceContext
    from clear.governor import Governor
    from clear.models.claim import LearnerStateClaim
    from clear.models.policy import Policy
    from clear.types import (
        ConstructType,
        InferenceLevel,
        Observation,
        ScopeGranularity,
        SourceChannel,
        UseType,
    )

    gov = Governor(Policy())
    evidence = []
    claims = []
    for e in ep["evidence"][:10]:
        fact = (
            e["date"]
            + "，题目 ["
            + e["qid"]
            + "] "
            + ("回答正确" if e["correct"] else "回答错误")
        )
        key = e["event_id"]
        typ = ConstructType.KNOWLEDGE_STATE
        evidence.append(
            Evidence(
                evidence_id=key,
                construct_type=typ,
                construct_key=e["qid"],
                observation=Observation.CORRECT
                if e["correct"]
                else Observation.INCORRECT,
                text=fact,
                scope_domain="mathematics",
            )
        )
        claims.append(
            LearnerStateClaim(
                claim_id=key,
                learner_id=ep["uid"],
                claim_text=fact,
                construct_type=typ,
                construct_key=e["qid"],
                source_channel=SourceChannel.EXTERNAL_RECORD,
                source_evidence_ids=[key],
                evidence_span=fact,
                inference_level=InferenceLevel.OBSERVATION,
                scope_granularity=ScopeGranularity.PROBLEM,
                scope_domain="mathematics",
                confidence=1,
            )
        )
    admission = gov.ingest(
        claims,
        GovernanceContext(
            current_evidence=evidence,
            evidence_registry_ids={e.evidence_id for e in evidence},
        ),
    )
    use = gov.request_use(
        ep["uid"], UseType.EXAMPLE_SELECTION, current_evidence=evidence
    )
    allowed = {d.claim_id for d in use if d.authorized}
    return dict(
        key=ep["episode_id"],
        admission=[d.model_dump(mode="json") for d in admission],
        use=[d.model_dump(mode="json") for d in use],
        facts=[c.claim_text for c in claims if c.claim_id in allowed],
    )


if __name__ == "__main__":
    import sys

    for ep in episodes(Path(sys.argv[1])):
        print(json.dumps(clear_claims(ep), ensure_ascii=False))
