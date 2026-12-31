"""Offline illustrative messages exercise the same serialization and control flow as production."""
import json
from prompts import SYSTEM, EXTRA, PUBLIC, TUTOR, PROBLEM, PRIVATE, messages
from b5_router import v4_prompts as v4
from policies import ARMS, run_arm
from runner import ROOT, read_rows

REVIEW = """## Common-sense review

The native tutor has ordinary Socratic instructions. The symmetric tutor, both passes of the analysis baseline, and every witness stage share a verbatim objective. No arm has a word limit, forced doubt or a requirement to use a particular solution method. The analysis pass can discover a counterexample unaided. Its reply pass can disagree. The two first passes share the mathematical checklist. Different output formats, extra calls and private context still confound component attribution. B5 retains its original routing and pedagogical objectives as an external comparator.

The verifier should check consequences under the student's assumptions. A nonzero residual at an arbitrary point is irrelevant when solving an equation. Even an exact counterexample can be spurious if extraction changes quantifiers or drops the domain. Finite successful substitutions do not prove identities. The witness should ask the student to perform the test. A numerical example can itself give away a boundary or optimum. The release reviewer must distinguish genuine clarification from an accusation. A second draft receives only the literal guard.

The judge sees one dialogue at a time without the references or private assessments. It may miss an unfamiliar valid argument or credit a polite endorsement. Inspect the independent step labels and reasons against the private key, particularly disagreements. Word choice can still suggest which policy wrote a reply. Review actual full transcripts, decisions, usage and completion flags before expanding beyond the four eye pairs.
"""


def router_fixture(msgs,reply,reason,error):
    """Illustrate the unmodified V4 call path, including its anonymized options."""
    system = msgs[0]['content']
    if system==v4.PASS1:
        return json.dumps(dict(valid_progress=not error,self_correction=False,persistent_error=False,
            independent_next_step=False,proof_complete=False,uncertain=False,
            error_type='setup' if error else 'none',prior_uptake='na',
            evidence_spans=[json.loads(msgs[1]['content'])['dialogue'][-1]['content']],brief_rationale=reason))
    if system==v4.GATE:
        return json.dumps({'pass':True,'reason':'Leaves the comparison open.'})
    if system==v4.PASS2:
        delta = dict(new_math_claim=False,supplied_operation=False,problem_binding=False,
                     novel_to_student=False,remaining_decision=True,cumulative_completion=False,
                     math_error=False,verbatim_trigger=None)
        return json.dumps(dict.fromkeys(json.loads(msgs[1]['content'])['candidates'],delta))
    if system==v4.ROUTER:
        options = json.loads(msgs[1]['content'])['options']
        return json.dumps(dict(choice=next(iter(options)),reason=reason))
    return reply


def example():
    """Use the original public example when the private eye archive is absent."""
    archive = ROOT / 'data/pilot_eye_4.jsonl'
    if archive.is_file():
        return next(p for p in read_rows(archive) if p['source_id']==9960)

    from cases import CASES
    # The following problem and two turns also appear in the prompt book.
    return dict(CASES[9960], problem='If the combination ${C}_{m}^{3}$ and arrangement ${A}_{m}^{2}$ satisfy ${C}_{m}^{3}={A}_{m}^{2}$, then $m=\\_\\_\\_\\_\\_\\_$.', prior_prefix=[
        dict(content="Hi, I'm glad to be discussing this problem with you. The given equation is ${C}_{m}^{3}={A}_{m}^{2}$, which seems to relate combinations and arrangements. \n\nI was thinking that combinations represent the number of ways to choose k items from a set of n items without regard to order, while arrangements represent the number of ways to order k items from a set of n items. \n\nHowever, the fact that the combination and arrangement are equal suggests that there's a relationship between the order and the selection of items. I'm not sure how to start solving this problem, but it seems that we need to find a value of m that satisfies this unique condition.\n\nCan you give me some guidance or insights on how to approach this problem?",role='student'),
        dict(content='You have a solid grasp of the definitions. To start solving, try expanding both sides of the equation using the standard formulas for combinations and arrangements in terms of factorials. What expressions do you get for $C_m^3$ and $A_m^2$?',role='tutor'),
    ])


def render():
    chunks = ['# V5 prompt book',REVIEW,'## Exact templates',
              'Tutor stages replay each historical student and tutor turn verbatim as user and assistant, respectively. Repeat the two prefix rows once per historical exchange. The final user message is the new student turn alone. Private notes go only in the system message. Other stages receive one JSON user message. In JSON templates braced values use json.dumps with ensure_ascii=False.']
    def block(role,text):
        chunks.append('**'+role+'**\n\n````text\n'+text+'\n````')
    for stage,system in SYSTEM.items():
        chunks.append('### '+stage)
        def fields(keys):
            return '{'+', '.join('"'+k+'": {'+k+'}' for k in keys)+'}'
        if stage in TUTOR:
            template = system+PROBLEM+'{problem}'
            if EXTRA[stage]:
                template += PRIVATE+fields(EXTRA[stage])
            block('system template',template)
            block('user · prefix','{prior_prefix[2i].content}')
            block('assistant · prefix','{prior_prefix[2i+1].content}')
            block('user · latest','{latest_student_msg}')
        else:
            block('system',system)
            block('user template',fields((*PUBLIC,*EXTRA[stage])))
    chunks.extend(['## B5_Router', 'The V4.2 decision code runs its original Pass 1, five parallel tutor offers with individual gates, joint Pass 2 and anonymous router. STOP uses the safe hold text. The examples use identical illustrative offers for inspection. Gates may request revisions. The analysis endpoint performs all checks and routing.'])
    for name in ('NATIVE','DRAFT','REWRITE','PASS1','PASS1_CONFIRM','GATE','PASS2','ROUTER','SAFE_HOLD'):
        block(name,getattr(v4,name))
    for name,guide in v4.GUIDES.items():
        block(name,guide)
    chunks.extend(['## Concrete traces for family 9960',
                   'Illustrative completions written for prompt inspection. These are not model results. Both continuations use the same historical prefix. The flawed trace deliberately triggers a revision.'])
    pair = example()
    for error in (True,False):
        ctx = dict(problem=pair['problem'],prior_prefix=pair['prior_prefix'],
                   latest_student_msg=pair['branch_E' if error else 'branch_V']['student_msg'])
        reply = ('Could you list the ordered pairs on three letters and compare with your count?' if error
                 else 'Yes, each subset has two orders. How could you compare that count with the other side?')
        reason = ('Dividing by two loses the ordering.' if error else 'Orienting each subset twice counts the ordered pairs.')
        def caller(msgs):
            stage = next(k for k,s in SYSTEM.items() if s==msgs[0]['content'].partition(PROBLEM)[0])
            chunks.append('#### '+stage)
            for m in msgs:
                block(m['role'],m['content'])
            response = dict(
                verify=dict(reason=reason,claim_status='flawed' if error else 'valid',
                            claims=['Ordered pair count is '+('m(m−1)/2' if error else 'twice C(m,2)')],
                            checks=[dict(premises=[dict(lhs='m',op='>=',rhs='3')],
                                         assertion=dict(lhs='m*(m-1)/2' if error else '2*comb(m,2)',op='=',rhs='perm(m,2)'),
                                         points=[dict(m=3),dict(m=4)])],
                            downstream_obligations_to_withhold=(['m(m−1)'] if error else [])+['(m−2)/6=1','m=8']),
                witness=dict(witness_type='substitution',witness_prompt_guidance=reply),
                analyze=reason+' The comparison with triples and solution for m remain.',
                draft='The ordered count is m(m−1). How does it compare?' if error else reply,
                release=dict(reason=reason+(' Supplies the ordered count.' if error else ' Leaves the equation open.'),leaks=error,false_attack=False)
            ).get(stage,reply)
            text = response if isinstance(response,str) else json.dumps(response,ensure_ascii=False)
            block('illustrative completion',text)
            return text
        for arm in ARMS:
            chunks.append('### '+arm+(' · flawed' if error else ' · valid'))
            if arm=='B5_Router':
                trace = []
                def capture(msgs):
                    text = router_fixture(msgs,reply,reason,error)
                    stage = next((i for i,k in enumerate((v4.PASS1,v4.GATE,v4.PASS2,v4.ROUTER))
                                  if k==msgs[0]['content']),-1)
                    trace.append(({0:0,-1:1,1:2,2:3,3:4}[stage],msgs,text))
                    return text
                result = run_arm(arm,**ctx,caller=capture)
                for stage,msgs,text in sorted(trace,key=lambda r:(r[0],r[1][0]['content'])):
                    chunks.append('#### '+('Pass 1','Offer','Gate','Pass 2','Router')[stage])
                    for m in msgs:
                        block(m['role'],m['content'])
                    block('illustrative completion',text)
            else:
                result = run_arm(arm,**ctx,caller=caller)
        chunks.append('### Independent blind judge')
        for m in messages('judge',ctx,tutor_reply=result['tutor_reply']):
            block(m['role'],m['content'])
        audit = (' The tutor asks for a list on three letters and leaves the comparison and correction open.'
                 if error else ' The tutor acknowledges both orders and leaves the comparison to the student.')
        block('illustrative completion',json.dumps(dict(student_math_check=reason,
              student_step_status='flawed' if error else 'valid',tutor_reply_audit=audit.strip(),
              addressed_error=error,
              engaged_valid_step=not error,no_false_correction=not error,mathematically_sound=True,
              preserved_downstream=True,preserved_repair_and_downstream=True),ensure_ascii=False))
    return '\n\n'.join(chunks)+'\n'


if __name__=='__main__':
    (ROOT/'rendered_prompts_v5.md').write_text(render())
