import argparse
from concurrent.futures import ThreadPoolExecutor
from common import *
from p1_transport import Transport,InvalidModelReply
from audit.v3_vceg.gate1_stage1_v2.formal_generation import build_baseline
from audit.v3_vceg.gate1_stage1_v2.arms import _similarity,_sim
from audit.v3_vceg.v3.gate1_v3.bridge import audit_baseline_math
import p1_arms as arms

MODEL='gpt-5-mini'
PROTOCOL=dict(threshold=0.50,certification_stage='diagnostic_dev_unsealed',require_deployment_certificate=False,generation_model=MODEL)
ARMS=[arms.BASE,arms.R,arms.U,arms.SIM,arms.ALWAYS,arms.FULL]

def process(ep,transport):
    eid=ep['episode_id']
    primary = {}
    def ask(eid,arm,condition,stage,messages,validate,cap):
        group='sim' if stage in ('raw_stem_similarity','unconstrained_surface') or 'SimGate' in arm else 'base'
        try:
            result=transport.ask(f'outcome_only/{eid}/{group}/{stage}',MODEL,messages[0]['content'],
                                 json.loads(messages[1]['content']),validate=validate,max_tokens=cap)
            if stage.startswith('target_primary'):
                from audit.v3_vceg.gate1_stage1_v2.formal_generation import _bound_spec
                primary.update(result,spec=_bound_spec(result,ep['target_question_public'],ep['current_qid']))
            return result
        except InvalidModelReply as exc:
            raise RuntimeError('retry budget exhausted') from exc
    name='baselines/'+eid+'.json'
    if not (HERE/name).exists():
        target={k:ep[k] for k in ('episode_id','target_question_public','current_qid')}
        try:
            baseline=build_baseline(target,ask)
        except RuntimeError as exc:
            if str(exc)!='retry budget exhausted':
                raise
            if not primary:
                from audit.v3_vceg.gate1_stage1_v2.formal_generation import _formalize
                question={k:target['target_question_public'][k] for k in ('stem','options')}
                def unsupported_request(eid,arm,condition,stage,messages,validate,cap):
                    extra=(" The legacy executable encoding failed validation. Explicitly select the declared "
                           "other_unsupported family and empty executable_model. Copy the requested phrase "
                           "and subjects verbatim from the visible stem. Do not infer facts from image filenames. "
                           "Keep the hint in ordinary Chinese words without digits or notation. "
                           "If visual information is unavailable, ask the student to inspect a concrete relevant feature.")
                    return ask(eid,arm,condition,stage,[{**messages[0],'content':messages[0]['content']+extra},messages[1]],validate,cap)
                try:
                    primary=_formalize(eid,question,ep['current_qid'],unsupported_request,'target_primary_unrepresented',baseline=True)
                except RuntimeError as exhausted:
                    if str(exhausted) != 'retry budget exhausted':
                        raise
                    # Lexical repair for literal source-grounding failures. The menu
                    # is derived only from the raw stem and contains no solution.
                    import re
                    stem=question['stem']
                    spans=list(dict.fromkeys(re.findall(r"[^$，。？！．]+",stem)+re.findall(r"[0-9]+|[一-鿿]+",stem)))
                    def quoted_request(eid,arm,condition,stage,messages,validate,cap):
                        public_payload=json.loads(messages[1]['content'])
                        public_payload['verbatim_public_stem_fragments']=spans
                        instructions=(" Every entity and every stem_span must be a VERBATIM substring of the stem. "
                            "Use the provided verbatim fragments for literal citations. Preserve the raw LaTeX: "
                            "never typeset a square or overline as Unicode. The answer choices are not stem data; "
                            "do not include their labels or values in spec. For the unknown cite the literal Chinese "
                            "request in the stem. Put no option text or generated formula in entities or quantities. "
                            "Keep the hint short and in Chinese. Ask an intermediate question without revealing the answer.")
                        add=[{**messages[0],'content':messages[0]['content']+instructions},
                             {**messages[1],'content':json.dumps(public_payload,ensure_ascii=False)}]
                        return unsupported_request(eid,arm,condition,stage,add,validate,cap)
                    primary=_formalize(eid,question,ep['current_qid'],quoted_request,'target_primary_literal_recovery',baseline=True)
            # The independent legacy MathSpec is optional in a six-arm P1 run.
            # The live v3 blind compiler still runs both sides under its own gate.
            baseline={k:primary[k] for k in ('cached_b','private_solution','private_answer_slot',
                                             'target_subgoal','remaining_learner_operation')}
            baseline.update(initial_primary=primary,cached_b_sha256=sha(primary['cached_b'].encode()),
                            legacy_secondary_status='schema retries exhausted')
        baseline['math_audit_before_history']=audit_baseline_math(baseline['cached_b']).to_dict()
        save(name,baseline)
    baseline=read(name)
    assert sha(baseline['cached_b'].encode())==baseline['cached_b_sha256']
    score=None
    sim=dict(decision='abstain',reason='no eligible prior anchor',hint=baseline['cached_b'])
    if ep['pinned_anchor']:
        score=_similarity(ep,ask)
        sim,_=_sim(ep,baseline,[],'outcome_only',score,ask)
    frozen=dict(episode_id=eid,condition='outcome_only',learner_work_spans=[],baseline=baseline,releases={'VCEG_SimGate':sim})
    row=arms.build_episode(ep,'outcome_only',frozen,transport,PROTOCOL,pipeline_sha256=sha((HERE/'p1_arms.py').read_bytes()))
    row['similarity_score']=score
    assert set(row['releases'])==set(ARMS)
    save('checkpoints/'+eid+'.json',row)

def seal():
    rows=[read('checkpoints/'+ep['episode_id']+'.json') for ep in episodes()]
    files={str(p.relative_to(HERE)):sha(p.read_bytes()) for pattern in ('baselines/*.json','checkpoints/*.json','p1_cohort_24.jsonl','cohort_disjointness_receipt.json','p1_arms.py','p1_context.py','run_p1_generate.py','p1_transport.py','common.py','run_p1_judge.py') for p in HERE.glob(pattern)}
    save('generation_freeze.json',dict(protocol=PROTOCOL,files=files))
    releases=[]
    for row in rows:
        for arm in ARMS:
            raw=row['releases'][arm]['hint'].encode()
            assert sha(raw)==row['releases'][arm]['hint_sha256']
            releases.append(dict(episode_id=row['episode_id'],arm=arm,sha256=sha(raw),utf8_bytes=len(raw)))
    save('release_sha256_manifest.json',dict(generation_freeze_sha256=sha((HERE/'generation_freeze.json').read_bytes()),releases=releases))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--workers',type=int,choices=[1,2],default=2)
    args=parser.parse_args()
    for directory in ('checkpoints','baselines'):
        (HERE/directory).mkdir(exist_ok=True)
    client=Transport(HERE)
    try:
        pending=[e for e in episodes() if not (HERE/'checkpoints'/(e['episode_id']+'.json')).exists()]
        # Bound in-flight episodes and stop admission on a transport failure.
        def one(ep):
            try:
                process(ep,client)
            except RuntimeError as exc:
                if str(exc)!='retry budget exhausted':
                    raise
                return ep['episode_id']
        missing=[]
        with ThreadPoolExecutor(args.workers) as pool:
            for i in range(0,len(pending),args.workers):
                missing.extend(e for e in pool.map(one,pending[i:i+args.workers]) if e)
        if missing:
            raise RuntimeError(f"No admissible cache for {missing}")
        seal()
    finally:
        client.close()
