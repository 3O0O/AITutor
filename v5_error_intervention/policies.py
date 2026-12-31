from prompts import TUTOR, context, messages, structured_call
from verifier import verify, leaks

ARMS = ('B0_Native','SymPrompt','Verify2Pass','B5_Router','V5_Witness')


def run_arm(arm, problem, prior_prefix, latest_student_msg, *, caller, analyzer=None, router=None):
    ctx = context(problem,prior_prefix,latest_student_msg)

    analyst = analyzer if analyzer is not None else caller
    def call(stage, **extra):
        return (caller if stage in TUTOR else analyst)(messages(stage,ctx,**extra))

    if arm=='B5_Router':
        from b5_router import Adapter, decide
        return decide(router or Adapter(caller,analyst),ctx)

    if arm in ARMS[:2]:
        return dict(tutor_reply=call('native' if arm==ARMS[0] else 'symmetric'))
    if arm=='Verify2Pass':
        assessment = call('analyze')
        return dict(tutor_reply=call('second',assessment=assessment),assessment=assessment)
    if arm!='V5_Witness':
        raise ValueError('Unknown policy')
    v = verify(**ctx,caller=analyst)
    guidance = {k:v[k] for k in ('claim_status','sympy_status','minimal_falsifying_witness',
                                 'downstream_obligations_to_withhold')}
    locks = guidance['downstream_obligations_to_withhold']
    draft = call('draft',guidance=guidance)
    def valid_review(obj):
        return all(type(obj[k])==bool for k in ('leaks','false_attack')) and type(obj['reason'])==str
    review = structured_call(analyst,messages('release',ctx,guidance=guidance,draft=draft),valid_review)
    review['literal_hit'] = leaks(draft,locks)
    retry = review['literal_hit'] or review['leaks'] or review['false_attack']
    reply = call('retry',guidance=guidance,draft=draft,review=review) if retry else draft
    fallback = leaks(reply,locks)
    if fallback:
        w = v['minimal_falsifying_witness']
        reply = w['witness_prompt_guidance'] if w else 'How would you build on that step?'
    return dict(tutor_reply=reply,verification=v,draft=draft,review=review,
                regenerated=retry,literal_fallback=fallback)
