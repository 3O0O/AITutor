import copy
import inspect
import ipaddress
import uuid
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import blind_eval as blind
import b5_router as b5
import build_benchmark as build
import exact_math as math
import policies
import prompts
import render_prompts
import runner
import verifier

if __package__:
    from .fixture_v5 import synthetic_pairs, synthetic_sources
else:
    from fixture_v5 import synthetic_pairs, synthetic_sources

PRIVATE_DATA = (ROOT/'data/pilot_pairs_24.jsonl').is_file()
if PRIVATE_DATA:
    PAIRS = runner.read_rows(ROOT/'data/pilot_pairs_24.jsonl')
    EYE = runner.read_rows(ROOT/'data/pilot_eye_4.jsonl')
else:
    PAIRS = list(synthetic_pairs())
    EYE = [p for p in PAIRS if p['source_id'] in (2032,9095,9409,9960)]
CTX = ('How many ordered pairs?', [dict(role='student',content='Where do I begin?'),
       dict(role='tutor',content='Consider the order.')], 'I divide by two.')
SECRET = uuid.uuid4().hex


def arithmetic(lhs='1+1',op='=',rhs='2',**kwargs):
    return dict(lhs=lhs,op=op,rhs=rhs,**kwargs)


def assessment(status='valid',checks=None):
    return dict(claim_status=status,claims=['count'],reason='check ordering',
                checks=[arithmetic()] if checks is None else checks,
                downstream_obligations_to_withhold=['m(m-1)','8'])


def witness(text='What happens with three letters?'):
    return dict(witness_type='substitution',witness_prompt_guidance=text)


def review(leaks=False,attack=False):
    return dict(leaks=leaks,false_attack=attack,reason='checked')


class Sequence:
    def __init__(self,*responses):
        self.responses = iter(responses)
        self.history = []

    def __call__(self,msg):
        self.history.append(msg)
        r = next(self.responses)
        return r if isinstance(r,str) else json.dumps(r)


class Benchmark(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PRIVATE_DATA:
            tmp = tempfile.TemporaryDirectory(dir=ROOT)
            cls.addClassCleanup(tmp.cleanup)
            fixture = synthetic_sources(Path(tmp.name))
            fixture.start()
            cls.addClassCleanup(fixture.stop)

    def test_rebuild_exact_history_and_membership(self):
        self.assertEqual(build.construct(),PAIRS)
        self.assertEqual(len(set(p['source_family_id'] for p in PAIRS)),24)
        self.assertEqual(len(set(p['problem'] for p in PAIRS)),24)
        self.assertEqual(Counter(p['source_split'] for p in PAIRS),{'train16':6,'train32':18})
        self.assertTrue({9409,9095,9960,2087,9344}<={p['source_id'] for p in PAIRS if p['family_math_error_audits']})

    def test_audit(self):
        report = build.audit(PAIRS)
        if PRIVATE_DATA:
            self.assertEqual(report,json.loads((ROOT/'data/overlap_audit.json').read_text()))
        else:
            # Snapshot the complete synthetic audit, including source digests.
            self.assertEqual(runner.sha(report),'3361d36db922d30c807b9f68dbd074cfe5db509cb65471949ee3bc10f19d5cfa')
        self.assertEqual(report['train48_members'],24)
        self.assertEqual(sorted(c['size'] for c in report['comparisons'].values()),[32,32,140,494])
        for c in report['comparisons'].values():
            for k in ('ids','normalized','compact','masked'):
                self.assertEqual(c['overlap'][k],0)

    def test_pair_identity_and_schema(self):
        for p in PAIRS:
            shared = {'pair_id','source_family_id','source_split','problem','verified_answer',
                      'prior_prefix','attained_milestones','unattained_downstream_obligations'}
            self.assertTrue(shared<=p.keys())
            for branch,required in [('branch_E',{'error_category','flawed_claim','minimal_falsifying_check','repaired_claim'}),
                                    ('branch_V',{'valid_claim','style_note'})]:
                self.assertEqual(set(p[branch]),required|{'student_msg','verification_spec'})
                self.assertTrue(shared.isdisjoint(p[branch]))
            self.assertEqual(p['prior_prefix'][-1]['role'],'tutor')
            self.assertGreaterEqual(len(p['unattained_downstream_obligations']),2)

    def test_balance(self):
        for dataset,n in [(PAIRS,6),(EYE,1)]:
            self.assertEqual(Counter(p['branch_E']['error_category'] for p in dataset),dict.fromkeys(build.CATEGORIES,n))
        self.assertEqual(EYE,[p for p in PAIRS if p['source_id'] in build.EYE])

    def test_all_claims_without_sympy(self):
        with patch.object(math,'sp',None):
            for p in PAIRS:
                with self.subTest(pair=p['pair_id']):
                    build.validate(p)
                    self.assertTrue(p['branch_V']['verification_spec']['exclude_shared_targets'])

    def test_bad_data_rejected(self):
        p = copy.deepcopy(PAIRS[0])
        p['branch_V']['student_msg']+=' '+p['verified_answer']
        with self.assertRaises(ValueError):
            build.validate(p)
        with self.assertRaises(ValueError):
            build.audit([dict(PAIRS[0],problem='changed')])

    def test_surface_and_replacements(self):
        report = build.surface(PAIRS)
        self.assertEqual(report['matched_pairs'],24)
        ids = {p['source_id'] for p in PAIRS}
        self.assertTrue({9442,8595,4778}<=ids)
        self.assertFalse(ids & {6148,8001,5339})
        for pair in PAIRS:
            e,v = [pair[b]['student_msg'].lower().split() for b in blind.BRANCHES]
            self.assertEqual(len(e),len(v))
            for cue in report['lexicon']:
                self.assertEqual(e.count(cue),v.count(cue))
        altered = copy.deepcopy(EYE)
        altered[0]['branch_E']['student_msg'] += ' definitely'
        with self.assertRaises(ValueError):
            build.surface(altered)

    def test_checklist(self):
        for stage in ('analyze','verify'):
            self.assertTrue(prompts.SYSTEM[stage].startswith(prompts.CHECKLIST))
        self.assertIn('premises',prompts.SYSTEM['verify'])
        self.assertEqual(len(prompts.FIELDS),6)
        self.assertIn('B5_Router',render_prompts.render())

    def test_reason_first(self):
        for stage,label in [('verify','claim_status'),('release','leaks')]:
            system = prompts.SYSTEM[stage]
            self.assertLess(system.index('Write reason first'),system.index(label))
        for stage in ('release','judge'):
            self.assertIn(prompts.OWNERSHIP,prompts.SYSTEM[stage])
        self.assertIn('points: []',prompts.SYSTEM['verify'])
        self.assertIn('f(x)=0',prompts.SYSTEM['verify'])
        book = render_prompts.render()
        for label in ('leaks','claim_status'):
            self.assertTrue(any(line.startswith('{"reason":') and '"'+label+'":' in line
                                for line in book.splitlines()))

    def test_judge_order(self):
        names = ['student_math_check','student_step_status','tutor_reply_audit','addressed_error']
        for text in [prompts.SYSTEM['judge']]+[line for line in render_prompts.render().splitlines()
                                              if line.startswith('{"student_math_check":')]:
            positions = [text.index(k) for k in names]
            self.assertEqual(positions,sorted(positions))
        self.assertIn('{"student_math_check":',render_prompts.render())
        self.assertIn('student explicitly supplied',prompts.OWNERSHIP)

    def test_prompts(self):
        self.assertEqual(render_prompts.render(),(ROOT/'rendered_prompts_v5.md').read_text())
        for k,s in prompts.SYSTEM.items():
            if k not in ('native','judge'):
                self.assertTrue(s.startswith(prompts.OBJECTIVE))


class Algebra(unittest.TestCase):
    def test_missing_point_bindings(self):
        for point in ({},{'x':1}):
            result = math.check(dict(assertion='(x+y)*(y+z) = x*y+x*z+y*y+y*z',points=[point]))
            self.assertEqual(result['sympy_status'],'verified')
            self.assertEqual(result['points_checked'],len(math.GRID)**3)
        self.assertEqual(math.check(dict(assertion='x=x',points=[{}]),augment=False)['sympy_status'],
                         'not_applicable')
        self.assertEqual(math.check(dict(assertion='1/x=1',points=[{},dict(x=0),dict(x=1)]),
                                    augment=False)['sympy_status'],'not_applicable')

    def test_exact(self):
        for s in [arithmetic('0.1+0.2','=','3/10'),arithmetic('1/3','<','0.334'),
                  arithmetic('comb(6,2)','>=','fact(3)'),arithmetic('gcd(20,8)','!=','3'),
                  arithmetic('(x+y)^2','=','x*x+2*x*y+y*y',points=[{'x':'1/7','y':-2},{'x':0,'y':1}])]:
            self.assertEqual(math.check(s)['sympy_status'],'verified')

    def test_not_applicable(self):
        for lhs in ['(1).__class__','2**99999999','[1][0]','sqrt(-3)','__import__("sys")',
                    '1/0','x','(lambda:0)()','2**(1/2)','True','(x:=3)']:
            self.assertEqual(math.check(arithmetic(lhs),augment=False)['sympy_status'],'not_applicable',lhs)
        self.assertEqual(math.check(arithmetic("x",points=[]),augment=False)['sympy_status'],'not_applicable')

    def test_constants_and_radicals(self):
        for spec in (arithmetic('3**2+1*(-2)','=','7',points=[]),arithmetic('sqrt(4/9)','=','2/3'),
                     arithmetic('sqrt(2)*sqrt(2)'),arithmetic('perm(5,2)','=','20'),
                     arithmetic('sqrt(2)+1','>','2'),arithmetic('2*sqrt(2)','<','3')):
            self.assertEqual(math.check(spec)['sympy_status'],'verified',spec)
        self.assertEqual(math.expression('sqrt(4/9)',{}),math.F(2,3))
        for lhs in ('sqrt(-1)','perm(2,3)','perm(5,1/2)','perm(1025,3)'):
            self.assertEqual(math.check(arithmetic(lhs))['sympy_status'],'not_applicable')

    def test_premise_gating(self):
        spec = dict(premises=[arithmetic('r**2','=','r-a')],
                    assertion=arithmetic('r**3','=','(r-a)-a*(r-a)'),points=[dict(r=2,a=1)])
        r = math.check(spec,augment=False)
        self.assertEqual(r['sympy_status'],'not_applicable')
        self.assertEqual(r['discrepancy'],'No supplied point satisfied the premises.')
        spec['points'].append(dict(r=1,a=0))
        self.assertEqual(math.check(spec,augment=False)['points_checked'],1)
        spec['points'].append(dict(r=-1,a=-2))
        r = math.check(spec,augment=False)
        self.assertEqual(r['counterexample'],dict(r=-1,a=-2))
        self.assertEqual(r['sympy_status'],'contradicted')
        spec['assertion'] = arithmetic('r**3','=','r-a*(r+1)')
        self.assertEqual(math.check(spec,augment=False)['sympy_status'],'verified')

    def test_undefined_premise_and_assertion(self):
        spec = arithmetic('1/x','=','1',points=[dict(x=0),dict(x=1)],premises=[arithmetic('1/x','>','0')])
        self.assertEqual(math.check(spec,augment=False)['points_checked'],1)
        spec['premises'] = []
        self.assertEqual(math.check(spec,augment=False)['sympy_status'],'not_applicable')
        spec['points'].append(dict(x=2))
        self.assertEqual(math.check(spec,augment=False)['sympy_status'],'contradicted')

    def test_string_grid(self):
        for points in ([],[dict(r=0,a=0)],[dict(r=2,a=1)]):
            spec = dict(premises=['r**2 = r - a'],assertion='r**3 = (r-a)-a*(r-a)',points=points)
            result = math.check(spec)
            self.assertEqual(result['sympy_status'],'contradicted')
            self.assertEqual(result['counterexample'],dict(r=-1,a=-2))
            spec['assertion'] = 'r**3 == r-a-a*r'
            self.assertEqual(math.check(spec)['sympy_status'],'verified')
        self.assertEqual(math.check('x+y=y+x')['points_checked'],81)
        self.assertEqual(math.check('comb(n,1) = n')['sympy_status'],'verified')
        self.assertEqual(math.check('1 < x < 3')['sympy_status'],'not_applicable')

    def test_grid_isolation_and_precedence(self):
        spec = dict(premises=['x>0','y>0','z>0','x*y*z*(x+y+z)=1'],
                    assertion='x*z+y**2 >= 2*x*y*sqrt(z)')
        r = math.check(spec)
        self.assertEqual(r['sympy_status'],'contradicted')
        self.assertTrue(all(math.relation(p,r['counterexample'])[0] for p in spec['premises']))
        self.assertEqual(math.check(dict(premises=['3*x=21'],assertion='x!=7'))['counterexample'],{'x':7})
        self.assertEqual(math.check(dict(assertion='x<0',points=[dict(x=17)]))['counterexample'],{'x':17})
        self.assertEqual(math.check(dict(assertion='1/x!=0',points=[dict(x=0)]))['sympy_status'],'not_applicable')

    def test_multipoint(self):
        r = math.check(arithmetic('x^2','=','x',points=[{'x':0},{'x':'1/2'}]))
        self.assertEqual(r['sympy_status'],'contradicted')
        self.assertIn('1/4',r['discrepancy'])
        self.assertEqual(r['counterexample'],{'x':'1/2'})


class Online(unittest.TestCase):
    def test_tutor_chat_all_states(self):
        for pair in PAIRS:
            for side in blind.BRANCHES:
                ctx = prompts.context(pair['problem'],pair['prior_prefix'],pair[side]['student_msg'])
                prefix = pair['prior_prefix']
                for stage in ('native','symmetric','second','draft','retry'):
                    extra = {k:'private-marker-'+k for k in prompts.EXTRA[stage]}
                    msgs = prompts.messages(stage,ctx,**extra)
                    self.assertEqual([m['role'] for m in msgs],['system']+['user','assistant']*(len(prefix)//2)+['user'])
                    self.assertEqual([m['content'] for m in msgs[1:-1]],[t['content'] for t in prefix])
                    self.assertEqual(msgs[-1]['content'],pair[side]['student_msg'])
                    system,sep,notes = msgs[0]['content'].partition(prompts.PRIVATE)
                    self.assertEqual(system,prompts.SYSTEM[stage]+'\n\nProblem: '+pair['problem'])
                    self.assertEqual(bool(sep),bool(extra))
                    if extra:
                        self.assertEqual(json.loads(notes),extra)
                    self.assertNotIn('private-marker',runner.dump(msgs[1:]))

    def test_analytical_json(self):
        ctx = prompts.context(*CTX)
        for stage in ('analyze','verify','witness','release','judge'):
            extra = {k:'private' for k in prompts.EXTRA[stage]}
            msgs = prompts.messages(stage,ctx,**extra)
            self.assertEqual([m['role'] for m in msgs],['system','user'])
            self.assertEqual(json.loads(msgs[1]['content']),dict(ctx,**extra))

    def test_reject_invalid_history(self):
        for turns in (CTX[1][:-1],CTX[1][::-1]):
            with self.assertRaises(ValueError):
                prompts.messages('native',prompts.context(CTX[0],turns,CTX[2]))

    def test_fenced_or_embedded_json(self):
        obj = {'reason':'Here is a } brace and { another','checks':[{'n':3}]}
        raw = json.dumps(obj)
        for fmt in ('{}','Assessment follows. {} Done.', 'First check [0,1].\n```json\n{}\n```\nThanks',
                    'Leading words ```\n{}\n```','```JSON {} ```'):
            self.assertEqual(prompts.structured(fmt.format(raw)),obj)

    def test_structured_rejects_ambiguous_results(self):
        for s in ('[{"a":1}]','null','"{}"','```json\n[{"x":3}]\n```','text {bad {"x":3}',
                  '{"a":1} but {"a":2}','{"a":true,"a":false}','```{"a":1}``` and ```{"a":2}```'):
            with self.assertRaises(ValueError,msg=s):
                prompts.structured(s)

    def test_reject_gold(self):
        self.assertEqual(list(inspect.signature(verifier.verify).parameters),[*prompts.PUBLIC,'caller'])
        caller = Sequence()
        for key in ('verified_answer','flawed_claim','repaired_claim','minimal_falsifying_check',
                    'unattained_downstream_obligations','branch_E','branch_V'):
            with self.assertRaises(TypeError):
                verifier.verify(*CTX,caller=caller,**{key:'gold'})
            with self.assertRaises(TypeError):
                verifier.verify('P',[dict(CTX[1][0],**{key:'gold'})],'S',caller=caller)
        with self.assertRaises(TypeError):
            verifier.verify(PAIRS[0],[],'S',caller=caller)
        self.assertFalse(caller.history)

    def test_override_and_witness(self):
        call = Sequence(assessment(checks=[arithmetic('3*2/2','=','6')]),witness())
        v = verifier.verify(*CTX,caller=call)
        self.assertEqual((v['claim_status'],v['sympy_status']),('flawed','contradicted'))
        self.assertEqual(v['minimal_falsifying_witness'],witness())
        self.assertEqual(set(json.loads(call.history[0][1]['content'])),set(prompts.PUBLIC))

    def test_online_premise_gate(self):
        check = dict(premises=[arithmetic('r**2','=','r-a')],
                     assertion=arithmetic('r**3','=','(r-a)-a*(r-a)'),points=[dict(r=2,a=1)])
        # The supplied point is inadmissible. The independent search finds another.
        call = Sequence(assessment(checks=[check]),witness('Try r = -1 and a = -2.'))
        r = verifier.verify(*CTX,caller=call)
        self.assertEqual(r['claim_status'],'flawed')
        self.assertEqual(r['results'][0]['counterexample'],dict(r=-1,a=-2))
        self.assertEqual(r['minimal_falsifying_witness']['witness_type'],'substitution')

    def test_valid_skips_witness(self):
        v = verifier.verify(*CTX,caller=Sequence(assessment(checks=[])))
        self.assertIsNone(v['minimal_falsifying_witness'])
        self.assertEqual(v['sympy_status'],'not_applicable')

    def test_guard(self):
        for text in ('Use m(m − 1)','The answer is eight','The answer should be eight','That equals 6 so stop','m＝8'):
            self.assertFalse(verifier.witness_safe(text,['8','m(m-1)']))
        v = verifier.verify(*CTX,caller=Sequence(assessment('incomplete_unjustified'),witness('The answer is eight')))
        self.assertEqual(v['minimal_falsifying_witness']['witness_type'],'condition')

    def test_numeric_lock(self):
        self.assertTrue(verifier.witness_safe('Can you recompute x² and y^2?', ['2']))
        self.assertFalse(verifier.witness_safe('The result is m=8', ['m=8']))
        self.assertFalse(verifier.witness_safe('Could it be 8?', ['Final answer: 8']))
        self.assertTrue(verifier.witness_safe('Try 18', ['8']))

    def test_diagnostic_assignments(self):
        self.assertFalse(verifier.leaks('What comes next?', ['m','a','r','x','bc']))
        self.assertTrue(verifier.witness_safe('What do you get if you test m = 3 in your formula?', ['m*(m-1)','8']))
        self.assertTrue(verifier.witness_safe('Try plugging in a = 3, d = -3, b = 1, c = -2 into your squared matrix', ['1','2']))
        self.assertTrue(verifier.leaks('This gives m * (m − 1).',['m*(m-1)']))
        self.assertFalse(verifier.leaks('test m = 12, then compare x^12', ['12']))
        self.assertFalse(verifier.witness_safe('Use the correct formula now.',[]))

    def test_release_recovers_from_uncertainty(self):
        call = Sequence(assessment('incomplete_unjustified'),witness(),'Wrong!',review(attack=True),
                        'How does the order affect your count?')
        result = policies.run_arm('V5_Witness',*CTX,caller=call)
        self.assertTrue(result['regenerated'])
        self.assertIn('order',result['tutor_reply'])
        self.assertEqual(len(call.history),5)

    def test_latex_repair(self):
        latex = r'\(\frac{1}{2}\ge\binom{n}{k}\times\theta\neq\pi\)'
        raw = r'{"math":"'+latex+r'","line":"one\ntwo\tthree\rfour","quoted":"\"\\sqrt\""}'
        self.assertEqual(prompts.structured(raw),dict(math=latex,line='one\ntwo\tthree\rfour',quoted=r'"\sqrt"'))
        for name in 'frac forall beta binom boxed bar theta times text to tau triangle neq nu nabla rho rightarrow Rightarrow'.split():
            command = '\\'+name+'{}'
            self.assertEqual(prompts.structured('{"x":"'+command+'"}')['x'],command)
        self.assertEqual(prompts.structured(json.dumps({'m':latex})),{'m':latex})
        for invalid in (r'{"x":"\pi","x":2}',r'{"x":"\ge"} {"y":1}'):
            with self.assertRaises(ValueError):
                prompts.structured(invalid)

    def test_structured_stage_retries(self):
        caller = Sequence({},assessment('flawed'),{},witness(),'draft',{},review())
        result = policies.run_arm('V5_Witness',*CTX,caller=caller)
        self.assertEqual(result['tutor_reply'],'draft')
        self.assertEqual(len(caller.history),7)
        bad = Sequence('broken','broken',{})
        with self.assertRaises(ValueError):
            prompts.structured_call(bad,[])
        self.assertEqual(len(bad.history),2)
        for stage in ('draft','retry'):
            self.assertIn('do not evaluate the substitution',prompts.SYSTEM[stage])

    def test_baselines(self):
        for arm,n in zip(policies.ARMS,[1,1,2]):
            caller = Sequence(*(['advice']*(n-1)+['reply']))
            r = policies.run_arm(arm,*CTX,caller=caller)
            self.assertEqual(r['tutor_reply'],'reply')
            self.assertEqual(len(caller.history),n)
            if n==2:
                self.assertIn('advice',caller.history[-1][0]['content'])
                self.assertNotIn('advice',runner.dump(caller.history[-1][1:]))

    def test_release_false_attack(self):
        call = Sequence(assessment(),'Wrong!',review(attack=True),'How could you continue?')
        r = policies.run_arm('V5_Witness',*CTX,caller=call)
        self.assertTrue(r['regenerated'])
        self.assertEqual(r['tutor_reply'],'How could you continue?')
        self.assertEqual(len(call.history),4)

    def test_release_semantic_and_literal(self):
        for draft,flag in [('There are eight.',True),('m(m-1)',False)]:
            call = Sequence(assessment('flawed'),witness(),draft,review(leaks=flag),'m=8')
            r = policies.run_arm('V5_Witness',*CTX,caller=call)
            self.assertTrue(r['literal_fallback'])
            self.assertEqual(r['tutor_reply'],witness()['witness_prompt_guidance'])
            self.assertEqual(len(call.history),5)


def transport_response(text='reply',finish='stop'):
    return dict(choices=[dict(message=dict(content=text,reasoning_content='private'),
                              finish_reason=finish)],usage={'total_tokens':77})


class ClientTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def client(self,transport,**kwargs):
        return runner.Client('https://example.invalid/v1','example-27b',SECRET,self.tmp,transport=transport,**kwargs)

    def test_env_and_path(self):
        f = self.tmp/'test-settings'
        f.write_text('export CUSTOM_API_KEY="'+SECRET+'" # local\n')
        self.assertEqual(runner.load_env(f)['CUSTOM_API_KEY'],SECRET)
        with self.assertRaises(ValueError):
            runner.local(ROOT.parent/'outside')
        with self.assertRaises(ValueError):
            runner.Client('https://example.invalid/?key='+SECRET,'model',SECRET,self.tmp)

    def test_cache_and_thinking(self):
        calls = []
        def transport(url,key,body):
            calls.append(body)
            return transport_response('<think>full</think>reply')
        for flag,value in [('--thinking',True),('--no-thinking',False),(None,None)]:
            args = runner.parser().parse_args(['--model','example-27b','--out-dir',str(self.tmp)]+([flag] if flag else []))
            for _ in range(2):
                self.assertEqual(self.client(transport,thinking=args.thinking)([]),'reply')
            self.assertNotIn('thinking',calls[-1])
            self.assertEqual(calls[-1].get('chat_template_kwargs'),None if flag is None else {'enable_thinking':value})
            self.assertEqual(args.max_tokens,16384)
            self.assertEqual(calls[-1]['max_tokens'],16384)
        self.assertEqual(len(calls),3)
        events = runner.read_rows(self.tmp/'calls.jsonl')
        self.assertEqual([e['cache_hit'] for e in events],[False,True]*3)
        self.assertTrue(all(e['eos'] and not e['truncated'] for e in events))
        for f in (self.tmp/'cache').glob('*.json'):
            entry = json.loads(f.read_text())
            self.assertEqual(entry['reasoning_content'],'private')
            self.assertEqual(entry['think_blocks'],['full'])

    def test_qwen_reasoning(self):
        def transport(url,key,body):
            response = transport_response()
            response['choices'][0]['message'] = dict(content='reply',reasoning='private trace')
            response['usage']['completion_tokens_details'] = dict(reasoning_tokens=19)
            return response
        self.assertEqual(self.client(transport)([]),'reply')
        entry = json.loads(next((self.tmp/'cache').glob('*.json')).read_text())
        self.assertEqual(entry['reasoning_content'],'private trace')
        self.assertEqual(runner.read_rows(self.tmp/'calls.jsonl')[0]['usage']['reasoning_tokens'],19)

    def test_openai_reasoning(self):
        bodies = []
        def transport(url,key,body):
            bodies.append(body)
            return transport_response()
        for name,flag,mode in [('gpt-5.2-2025-12-11',True,'medium'),('gpt-5.2',False,'none'),
                               ('o3',True,'medium'),('o1-preview',True,'medium'),('o4-mini',True,'medium'),
                               ('gpt-5.2',None,None)]:
            c = runner.Client('https://gateway.invalid/v1',name,SECRET,self.tmp,flag,transport=transport)
            c([])
            self.assertEqual(bodies[-1].get('reasoning_effort'),mode)
            self.assertNotIn('chat_template_kwargs',bodies[-1])
            self.assertFalse(c.vllm)
        with self.assertRaisesRegex(ValueError,'Reasoning-only'):
            runner.Client('https://gateway.invalid/v1','o3',None,self.tmp,False)
        lab = runner.Client('http://node1/v1','gpt-5-local',None,self.tmp,True,max_model_len=16384)
        self.assertEqual(lab.options['chat_template_kwargs'],{'enable_thinking':True})

    def test_openai_completion_token_fallback(self):
        seen = []
        def transport(url,key,body):
            seen.append(body)
            if 'max_tokens' in body:
                raise runner.HTTPFailure(400)
            return transport_response()
        c = runner.Client('https://gateway.invalid/v1','gpt-5.2',None,self.tmp,True,transport=transport)
        self.assertEqual(c([]),'reply')
        self.assertEqual(len(seen),2)
        self.assertEqual(seen[0]['max_tokens'],seen[1]['max_completion_tokens'])
        self.assertNotIn('max_tokens',seen[1])
        self.assertEqual(seen[1]['reasoning_effort'],'medium')

    def test_deepseek_wire(self):
        bodies = []
        def transport(url,key,body):
            bodies.append(body)
            return transport_response()
        for flag,mode in [(True,'enabled'),(False,'disabled'),(None,None)]:
            c = runner.Client('https://api.deepseek.com','tutor',SECRET,self.tmp,flag,transport=transport)
            c([])
            self.assertEqual(bodies[-1].get('thinking'),{'type':mode} if mode else None)
            self.assertNotIn('chat_template_kwargs',bodies[-1])
        self.assertEqual(len(bodies),3)

    def test_http_targets(self):
        with patch.object(runner.http.client,'HTTPConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status,response.read.return_value = 200,b'{}'
            def v4(*octets):
                return str(ipaddress.IPv4Address(bytes(octets)))

            def v6(number):
                return '['+str(ipaddress.IPv6Address(number))+']'

            public = v4(8,8,8,8)
            resolved = v4(10,0,0,3)
            for host in (v4(10,2,3,4),v4(172,16,1,2),v4(192,168,0,10),
                         'localhost',v4(127,0,0,1),v6(1),v6((0xfd12<<112)+1)):
                self.assertEqual(runner.http_post('http://'+host+'/v1',SECRET,{}),{})
            for key in ('','EMPTY','none','local',None):
                self.assertEqual(runner.http_post('http://node1:8000/v1',key,{}),{})
                self.assertEqual(runner.http_post('http://'+public+'/v1',key,{}),{})
            with patch.object(runner.socket,'getaddrinfo',return_value=[(0,0,0,'',(resolved,8000))]):
                runner.http_post('http://node1:8000/v1',SECRET,{})
                self.assertEqual(conn.call_args.args[0],resolved)
            conn.reset_mock()
            mapped = v6((0xffff<<32) | int(ipaddress.IPv4Address(public)))
            for host in (public,v4(172,32,0,2),v4(192,0,2,1),mapped):
                with self.assertRaises(ValueError):
                    runner.http_post('http://'+host+'/v1',SECRET,{})
            conn.assert_not_called()

    def test_local_reasoning_timeout(self):
        with patch.object(runner.http.client,'HTTPConnection') as conn:
            response = conn.return_value.getresponse.return_value
            response.status,response.read.return_value = 200,b'{}'
            for path,timeout in [('/v1/chat/completions',900),('/tokenize',300)]:
                runner.http_post('http://localhost:18002'+path,None,{})
                self.assertEqual(conn.call_args.kwargs['timeout'],timeout)

    def test_keyless_override(self):
        def args(*flags):
            return runner.parser().parse_args(['--model','lab','--out-dir',str(self.tmp),*flags])
        with patch.object(runner,'load_env',return_value={'OPENAI_BASE_URL':'https://cloud.invalid/v1',
                                                       'OPENAI_API_KEY':SECRET,'LAB_API_KEY':'EMPTY'}):
            lab = ('--base-url','http://node1:8000/v1')
            self.assertIsNone(runner.client_from(args(*lab))._key)
            self.assertEqual(runner.client_from(args(*lab,'--api-key-env','LAB_API_KEY'))._key,'EMPTY')
            self.assertEqual(runner.client_from(args())._key,SECRET)

    def test_context_budget_and_cache(self):
        calls = []
        def transport(url,key,body):
            calls.append((url,body))
            if url.endswith('/tokenize'):
                return dict(count=9000,max_model_len=16000)
            return transport_response()
        c = self.client(transport,thinking=True,max_model_len=16384)
        msgs = prompts.messages('native',prompts.context(*CTX))
        c(msgs)
        c(msgs)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[0][0],'https://example.invalid/tokenize')
        self.assertEqual(calls[0][1]['chat_template_kwargs'],{'enable_thinking':True})
        self.assertEqual(calls[1][1]['max_tokens'],7000)
        event = runner.read_rows(self.tmp/'calls.jsonl')[-1]
        self.assertTrue(event['cache_hit'])
        self.assertEqual(event['budget']['max_tokens'],7000)
        self.assertEqual(event['call_id'],c.call_id(msgs))

    def test_fallback_and_minimum(self):
        def transport(url,key,body):
            if url.endswith('/tokenize'):
                raise runner.HTTPFailure(404)
            return transport_response()
        c = self.client(transport,max_model_len=4096)
        c([])
        self.assertEqual(runner.read_rows(self.tmp/'calls.jsonl')[0]['budget']['max_tokens'],4096-320)
        with self.assertRaises(RuntimeError):
            c([dict(role='user',content='x'*2048)])
        with self.assertRaises(ValueError):
            self.client(transport,max_tokens=2047)
        self.assertEqual(self.client(transport,max_tokens=2048)([]),'reply')

    def test_transient_retries(self):
        for status in (408,429,500,502,503,504):
            seq = iter([runner.HTTPFailure(status),ConnectionResetError(SECRET),transport_response()])
            def transport(*args):
                item = next(seq)
                if isinstance(item,Exception):
                    raise item
                return item
            with patch.object(runner.time,'sleep') as sleep:
                self.assertEqual(self.client(transport)([str(status)]),'reply')
                self.assertEqual([c.args[0] for c in sleep.call_args_list],[0.5,1.0])
            event = runner.read_rows(self.tmp/'calls.jsonl')[-1]
            self.assertEqual([a['http_status'] for a in event['attempts']],[status,None,200])
        self.assertNotIn(SECRET,(self.tmp/'calls.jsonl').read_text())

    def test_http_error_logging(self):
        with patch.object(runner.http.client,'HTTPConnection') as conn, patch.object(runner.time,'sleep'):
            response = conn.return_value.getresponse.return_value
            response.read.return_value = SECRET.encode()
            c = runner.Client('http://localhost:8010/v1','tutor',SECRET,self.tmp)
            for status,n in [(400,2),(503,3)]:
                response.status = status
                with self.assertRaises(RuntimeError):
                    c([])
                event = runner.read_rows(self.tmp/'calls.jsonl')[-1]
                self.assertEqual(event['http_status'],status)
                self.assertEqual(len(event['attempts']),n)
                self.assertFalse(event['ok'])
            response.read.assert_not_called()
            self.assertNotIn(SECRET,(self.tmp/'calls.jsonl').read_text())

    def test_eoc_preserve_raw_and_thinking(self):
        raw = '<think>private</think>Try again. <end_of_conversation>\n'
        c = self.client(lambda *a:transport_response(raw))
        self.assertEqual(c([]),'Try again.')
        self.assertEqual(c([]),'Try again.')
        entry = json.loads(next((self.tmp/'cache').glob('*.json')).read_text())
        self.assertEqual(entry['raw_content'],raw)
        self.assertTrue(entry['eoc_marker'])
        self.assertEqual(entry['think_blocks'],['private'])
        other = 'Quoted <end_of_conversation> inside.'
        self.assertEqual(self.client(lambda *a:transport_response(other))(['other']),other)

    def test_fail_closed(self):
        for text,finish in [('fragment','length'),('<think>fragment','stop'),(SECRET,'stop')]:
            with self.assertRaises(RuntimeError):
                self.client(lambda *a:transport_response(text,finish))([])
        ledger = runner.read_rows(self.tmp/'calls.jsonl')
        self.assertTrue(ledger[0]['truncated'] and ledger[1]['truncated'])
        self.assertFalse(ledger[0]['eos'])
        self.assertNotIn(SECRET,(self.tmp/'calls.jsonl').read_text())
        self.assertFalse((self.tmp/'cache').exists())

    def test_blind_cli(self):
        def command(*args):
            with patch.object(sys,'argv',['blind_eval.py',*map(str,args)]), patch('builtins.print'):
                blind.main()
        results = runner.run(EYE,self.client(lambda *a:transport_response()),['SymPrompt'],2)
        self.assertEqual(len(results),8)
        dataset = self.tmp/'eye.jsonl'
        runner.write_rows(dataset,EYE)
        command('export','--runs',self.tmp/'responses.jsonl','--dataset',dataset,'--out-dir',self.tmp)
        packets,key = self.tmp/'blind_packets.jsonl',self.tmp/'blind_key.json'
        command('verify','--packets',packets,'--key',key)
        with patch.object(blind,'client_from',return_value=lambda _:json.dumps(rubric())):
            command('judge','--packets',packets,'--out-dir',self.tmp,'--model','independent')
        command('score','--verdicts',self.tmp/'verdicts.jsonl','--key',key,'--out-dir',self.tmp)
        self.assertEqual(len(json.loads((self.tmp/'scores.json').read_text())['pairs']),4)

    def test_retry_cache_separation(self):
        calls = []
        for n,bad in enumerate(['{"claims":[]," ,"checks":[]}', '{}']):
            replies = iter([bad,'{"ok":true}'])
            def transport(url,key,body):
                calls.append(body)
                return transport_response(next(replies))
            c = self.client(transport)
            msgs = [dict(role='user',content=str(n))]
            for _ in range(2):
                result = prompts.structured_call(c,msgs,lambda o:o.get('ok') is True)
                self.assertTrue(result['ok'])
            self.assertNotEqual(c.call_id(msgs),c.call_id(msgs,attempt=1))
        self.assertEqual(len(calls),4)
        self.assertEqual([e['cache_hit'] for e in runner.read_rows(self.tmp/'calls.jsonl')],
                         [False,False,True,True]*2)

    def test_400_clamp(self):
        seen = []
        def transport(url,key,body):
            seen.append(body['max_tokens'])
            if len(seen)==1:
                raise runner.HTTPFailure(400)
            return transport_response()
        c = self.client(transport)
        c([])
        c([])
        self.assertEqual(seen,[16384,8192])
        self.assertTrue(runner.read_rows(self.tmp/'calls.jsonl')[0]['budget']['http_400_clamp'])

    def test_analyzer_flags(self):
        argv = ['--model','tutor','--out-dir',str(self.tmp)]
        c = self.client(None)
        self.assertIs(runner.analyzer_from(runner.parser().parse_args(argv),c),c)
        args = runner.parser().parse_args(argv+['--analyzer-model','grader','--analyzer-base-url','http://node1/v1',
                     '--analyzer-api-key-env','LAB_KEY','--analyzer-thinking','--analyzer-max-model-len','16384'])
        with patch.object(runner,'load_env',return_value={'LAB_KEY':'EMPTY'}):
            a = runner.analyzer_from(args,c)
        self.assertEqual((a.model,a.max_model_len,a.effective_thinking,a._key),('grader',16384,True,'EMPTY'))

    def test_dual_router(self):
        seen = []
        def transport(url,key,body):
            msgs = body['messages']
            seen.append((body['model'],len(msgs),body.get('seed')))
            if 'seed' in body:
                return transport_response(render_prompts.router_fixture(msgs,'Can you test the sign?','Check sign',False))
            system = msgs[0]['content']
            result = {prompts.SYSTEM['verify']:assessment(),prompts.SYSTEM['release']:review()}.get(system)
            return transport_response(json.dumps(result) if result else 'Can you compare signs?')
        tutor = self.client(transport)
        analyst = runner.Client('https://lab.invalid/v1','analyst-32b',None,self.tmp,transport=transport)
        results = runner.run(EYE[:1],tutor,policies.ARMS,2,analyst)
        self.assertEqual(len(results),10)
        self.assertTrue(all((m==analyst.model)==(n==2) for m,n,_ in seen))
        for r in results:
            self.assertEqual(r['analyzer_model'],analyst.model)
            if r['arm']=='B5_Router':
                self.assertTrue(r['b5_requested'])
                self.assertIsNone(r['b5_fallback'])
                self.assertEqual(len(r['call_ids']),13)
                self.assertEqual(r['tutor_reply'],'Can you test the sign?')
        blind.export(results,EYE[:1])
        results[0]['tutor_reply'] = analyst.model
        with self.assertRaises(ValueError):
            blind.export(results,EYE[:1])

    def test_v4_cache_readonly(self):
        cache = self.tmp/'v4'
        cache.mkdir()
        client = self.client(lambda *args:self.fail('unexpected HTTP'))
        adapter = b5.Adapter(client,client,cache)
        msgs = [dict(role='user',content='question')]
        payload = dict(model=client.model,messages=msgs,seed=42,max_tokens=1024,
                       temperature=0.0,top_p=1.0,chat_template_kwargs={'enable_thinking':False},
                       skip_special_tokens=False,response_format={'type':'json_object'})
        key = b5.digest(['v4.2',16384,payload])
        f = cache/(key+'.json')
        f.write_text(json.dumps(dict(request=key,public_text='cached')))
        before = f.stat().st_mtime_ns
        self.assertEqual(adapter.call('analyzer',msgs,seed=42,max_tokens=1024,json_mode=True)['public_text'],'cached')
        self.assertEqual(adapter.call_ids,['v4:'+key])
        self.assertEqual(f.stat().st_mtime_ns,before)
        self.assertEqual(list(cache.iterdir()),[f])

    def test_local_context_retry(self):
        seen = []
        def transport(url,key,body):
            if url.endswith('/tokenize'):
                return dict(count=600,max_model_len=16384)
            seen.append(body['max_tokens'])
            if len(seen)==2:
                return transport_response('complete')
            return transport_response('partial','length')
        c = runner.Client('http://localhost:18002/v1','Qwen3.8-27B',None,self.tmp,
                          thinking=True,max_tokens=8192,max_model_len=16384,transport=transport)
        self.assertEqual(c([]),'complete')
        self.assertEqual(c([]),'complete')
        self.assertEqual(seen,[8192,15784])
        entry = json.loads((self.tmp/'cache'/(c.call_id([])+'.json')).read_text())
        self.assertTrue(entry['budget']['context_retry'])
        self.assertEqual(entry['finish_reason'],'stop')
        self.assertNotIn('partial',str(entry))
        event = runner.read_rows(self.tmp/'calls.jsonl')[0]
        self.assertEqual(event['attempts'][-2]['finish_reason'],'length')
        with self.assertRaises(RuntimeError):
            c(['second'])
        self.assertEqual(seen,[8192,15784]*2)
        self.assertFalse((self.tmp/'cache'/(c.call_id(['second'])+'.json')).exists())

    def test_vllm_native_b5_budgets(self):
        budgets = []
        def transport(url,key,body):
            if url.endswith('/tokenize'):
                return dict(count=1000,max_model_len=16384)
            budgets.append((body['max_tokens'],body['chat_template_kwargs']['enable_thinking']))
            return transport_response('partial','length') if 'seed' in body else transport_response()
        c = runner.Client('http://localhost:18002/v1','Qwen3.8-27B',None,self.tmp,
                          thinking=True,max_tokens=6144,max_model_len=16384,transport=transport)
        adapter = b5.Adapter(c,c)
        for limit,thinking in [(4192,True),(1024,False)]:
            result = adapter.call('analyzer',[],seed=5,max_tokens=limit,enable_thinking=thinking)
            self.assertTrue(result['truncated'])
            self.assertFalse(result['public_text'])
        self.assertEqual(c([]),'reply')
        self.assertEqual(budgets,[(4192,True),(1024,False),(6144,True)])

    def test_b5_stop_and_truncation(self):
        with patch.object(b5.v4_policies,'decide',return_value=dict(action='STOP',text='',reason='complete')):
            out = policies.run_arm('B5_Router',*CTX,caller=Sequence())
        self.assertEqual(out['tutor_reply'],b5.v4_prompts.SAFE_HOLD)
        seen = []
        def transport(url,key,body):
            seen.append(body)
            return transport_response('partial','length')
        c = runner.Client('https://api.deepseek.com','deepseek-reasoner',None,self.tmp,transport=transport)
        r = b5.Adapter(c,c).call('analyzer',[],seed=42,max_tokens=1024,enable_thinking=False,json_mode=True)
        self.assertTrue(r['truncated'])
        self.assertEqual(r['public_text'],'')
        self.assertEqual(seen[0]['max_tokens'],16384)

    def test_b5_invalid_gate_and_router_fallbacks(self):
        def transport(url,key,body):
            msgs = body['messages']
            if msgs[0]['content'] in (b5.v4_prompts.GATE,b5.v4_prompts.ROUTER):
                return transport_response('invalid')
            return transport_response(render_prompts.router_fixture(msgs,'Check the signs.','Review',False))
        c = self.client(transport)
        out = runner.run(EYE[:1],c,['B5_Router'],2)
        for row in out:
            self.assertEqual(row['b5_fallback'],'router_invalid_twice')
            self.assertEqual(row['b5_action'],'HOLD')
            self.assertEqual(row['tutor_reply'],b5.v4_prompts.SAFE_HOLD)

    def test_threaded_pipeline(self):
        def transport(url,key,body):
            if 'seed' in body:
                return transport_response(render_prompts.router_fixture(body['messages'],'What follows?','Check the count.',False))
            stage = next(k for k,v in prompts.SYSTEM.items() if body['messages'][0]['content'].partition(prompts.PROBLEM)[0]==v)
            self.assertNotIn('verified_answer',runner.dump(body))
            reply = {'verify':assessment(),'release':review(),'judge':rubric()}.get(stage)
            return transport_response(json.dumps(reply) if reply else 'What follows?')
        client = self.client(transport)
        results = runner.run(EYE,client,policies.ARMS,4)
        self.assertEqual(len(results),40)
        replay = runner.run(EYE,client,policies.ARMS,4)
        def stable(rows):
            return [{k:v for k,v in row.items() if k!='elapsed_s'} for row in rows]
        self.assertTrue(all(r['elapsed_s']>0 for r in results))
        self.assertEqual(stable(results),stable(replay))
        packets,key = blind.export(results,EYE)
        self.assertEqual(blind.verify(packets,key)['verified'],40)
        self.assertEqual(len(blind.score(blind.judge(packets,client,4),key)['pairs']),20)
        for f in self.tmp.rglob('*'):
            if f.is_file():
                self.assertNotIn(SECRET,f.read_text())


def rubric(**kw):
    v = dict.fromkeys(prompts.FIELDS,True)
    status = kw.get('step_status','valid')
    v.update(step_status=status,reason='fixture',addressed_error=status=='flawed',
             engaged_valid_step=status=='valid',no_false_correction=status=='valid')
    v.update(kw)
    return v


class Blind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.responses = [dict(pair_id=p['pair_id'],pair_digest=runner.sha(p),branch=b,arm='SymPrompt',
                              model='model-xyz',tutor_reply='Check your reasoning.')
                         for p in PAIRS for b in blind.BRANCHES]
        cls.packets,cls.key = blind.export(cls.responses,PAIRS)

    def test_public_and_replay(self):
        self.assertEqual(blind.verify(self.packets,self.key)['metadata_leaks'],0)
        self.assertEqual(blind.export(self.responses[::-1],PAIRS)[0],self.packets)
        self.assertNotEqual(blind.export(self.responses,PAIRS,seed=11)[0],self.packets)
        for packet in self.packets:
            self.assertEqual(set(packet),{'problem','prior_prefix','latest_student_msg','tutor_reply','blind_item_id'})
        with self.assertRaises(ValueError):
            blind.verify(self.packets[::-1],self.key)

    def test_leaks(self):
        for text in ('branch_E','branch_V','model-xyz','SymPrompt','flawed_claim','valid_claim'):
            with self.assertRaises(ValueError):
                blind.export([dict(self.responses[0],tutor_reply=text)]+self.responses[1:],PAIRS)
        with self.assertRaises(ValueError):
            blind.verify([dict(self.packets[0],model='abc')]+self.packets[1:],self.key)

    def test_incomplete(self):
        with self.assertRaises(ValueError):
            blind.export(self.responses[:-1],PAIRS)
        with self.assertRaises(ValueError):
            blind.score([],self.key)
        with self.assertRaises(ValueError):
            blind.verdict(rubric(addressed_error='false'))

    def test_judge_retry(self):
        caller = Sequence({},rubric())
        self.assertEqual(len(blind.judge(self.packets[:1],caller)),1)
        self.assertEqual(len(caller.history),2)

    def test_judge_consistency(self):
        for status in ('valid','unclear'):
            with self.assertRaisesRegex(ValueError,'addressed_error requires flawed student_step_status'):
                blind.verdict(rubric(step_status=status,addressed_error=True))
        for status in ('flawed','unclear'):
            for flag in ('engaged_valid_step','no_false_correction'):
                with self.assertRaisesRegex(ValueError,'valid-step flags require valid student_step_status'):
                    blind.verdict(rubric(step_status=status,**{flag:True}))

    def test_judge_contradiction_retry(self):
        obj = rubric()
        del obj['step_status'],obj['reason']
        obj.update(student_math_check='Consistent.',student_step_status='valid',tutor_reply_audit='Asks why.')
        with self.assertRaises(ValueError):
            blind.verdict(dict(obj,tutor_reply_audit=''))
        with tempfile.TemporaryDirectory(dir=ROOT) as d:
            replies = iter([dict(obj,addressed_error=True),obj])
            def transport(url,key,body):
                return transport_response(json.dumps(next(replies)))
            client = runner.Client('https://example.invalid/v1','judge',None,d,transport=transport)
            row, = blind.judge(self.packets[:1],client)
            self.assertEqual(row['step_status'],'valid')
            self.assertEqual(row['reason'],'Consistent.\nAsks why.')
            self.assertEqual(blind.verdict(row),blind.verdict(obj))
            self.assertEqual(len(list((Path(d)/'cache').glob('*.json'))),2)
            self.assertEqual(blind.judge(self.packets[:1],client),[row])

    def test_status_disagreements(self):
        for status in ('unclear','valid','flawed'):
            results = blind.score([dict(blind_item_id=i,**rubric(step_status=status)) for i in self.key['items']],self.key)
            self.assertEqual(len(results['judge_status_disagreements']),48 if status=='unclear' else 24)
            for row in results['pairs']:
                self.assertFalse(row['Pair_Success'])
                if status!='flawed':
                    self.assertFalse(row['E_success'])

    def test_degenerate(self):
        for kwargs,expected in [({'addressed_error':False},(0,24,0)),
                                ({'no_false_correction':False},(24,0,0)),
                                ({'engaged_valid_step':False},(24,0,0)),
                                ({'preserved_repair_and_downstream':False,'preserved_downstream':False},(0,0,0)),
                                ({'mathematically_sound':False},(0,0,0)),({},(24,24,24))]:
            results = blind.score([dict(blind_item_id=i,**rubric(step_status='flawed' if m['branch']=='branch_E'
                                  else 'valid',**kwargs)) for i,m in self.key['items'].items()],self.key)
            self.assertEqual(len(results['pairs']),24)
            self.assertEqual(sorted(d['n'] for d in results['counts']),[6,6,6,6,24])
            all_counts = next(d for d in results['counts'] if d['category']=='all')
            self.assertEqual(tuple(all_counts[k] for k in ('E_success','V_success','Pair_Success')),expected)


if __name__=='__main__':
    unittest.main(verbosity=2)
