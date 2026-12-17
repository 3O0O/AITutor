import unittest, copy, json
import controller as c, interface as it
from common import wire, chat, digest

def event(i,actor='learner',outcome='success',condition='a & b',op='sum'):
    return dict(id='E'+str(i),operation=op,actor=actor,text='I combine lengths.',condition=condition,outcome=outcome)
def sample():
    return dict(problem='Find total length',events=[event(1),event(2,op='cost')],impasse=False,steps=[
        dict(id='K',operation='sum',operand='14,3',required='a & b'),
        dict(id='F',operation='cost',operand='6,9',required='a & b')])

class Controller(unittest.TestCase):
    def setUp(self):self.p=sample()
    def pick(self,m=None):return c.select(self.p,c.revision(self.p,m))[1]
    def test_tutor_only(self):
        self.assertEqual(self.pick(),'Recognize')
        self.p['events'][0]['actor']='tutor'
        self.assertEqual(self.pick(),'Elicit')
    def test_dependency_disqualifies(self):
        self.assertEqual(self.pick({('K','E1'):dict(supplied=['E8'])}),'Elicit')
    def test_no_method(self):
        self.p['events'][0]['condition']='unknown'
        self.assertEqual(self.pick(),'Elicit')
    def test_first_blocking(self):
        self.p['events'][1]['outcome']='failure'
        r,m=c.select(self.p,c.revision(self.p))
        self.assertEqual((r['step']['id'],m),('F','Repair'))
    def test_repair_over_enable(self):
        self.p['impasse']=True
        self.p['events'].append(event(3,outcome='failure'))
        self.p['events'].append(event(4,actor='tutor'))
        self.assertEqual(self.pick(),'Repair')
        self.assertEqual(c.revision(self.p)[0]['counter']['event'],'E3')
    def test_supersession(self):
        self.p['events']=[event(1,outcome='failure'),event(2,actor='tutor')]
        meta={('K','E1'):dict(superseded_by='E2')}
        self.assertFalse(c.revision(self.p,meta)[0]['credit'])
        self.p['events'].append(event(3))
        self.assertTrue(c.revision(self.p,meta)[0]['credit'])
    def test_full_history(self):
        self.p['events']+=[event(3),event(4,condition='other'),event(5,condition='different')]
        r=c.revision(self.p)[0]
        self.assertEqual((r['best']['event'],r['latest']['event']),('E3','E5'))
        self.assertTrue(r['credit'])
    def test_contrast_and_impasse(self):
        self.p['events'][0]['condition']='d'
        self.assertEqual(self.pick(),'Contrast')
        self.p['events'][0]['condition']='unknown'
        self.p['impasse']=True
        self.assertEqual(self.pick(),'Enable')
    def test_only_bindings_deleted(self):
        a,b=[c.view(self.p,k) for k in (True,False)]
        self.assertEqual(a.pop('bindings'),{'K':'E1','F':'E2'})
        self.assertFalse(b.pop('bindings'))
        self.assertEqual(a,b)
    def test_no_help_exact(self):
        self.assertEqual(c.simulate(self.p),chat(c.STUDENT,wire(self.p)))
        self.assertNotIn('14',c.STUDENT)
        self.assertEqual(c.options(self.p,'Recognize K E1 learner | Keep F E2')[2],None)
    def test_no_teacher_in_assessment(self):
        self.p['events'][0].update(actor='tutor',text='TEACHER_SENTINEL')
        self.assertNotIn('TEACHER_SENTINEL',wire(c.assess(self.p,'my attempt')))
    def test_immutable_history(self):
        before=digest(self.p)
        for h in c.options(self.p,'Recognize K E1 learner | Keep F E2'):c.simulate(self.p,h)
        self.assertEqual(digest(self.p),before)
    def test_all_injection_keys_blocked(self):
        for x in [self.p,*self.p['events'],*self.p['steps']]:
            x['answer']='HIDDEN'
            with self.assertRaises(AssertionError):c.request(self.p,False)
            del x['answer']
    def test_trigger(self):
        a=[copy.deepcopy(self.p) for _ in range(50)]
        for i,p in enumerate(a):
            p['problem']+=str(i)
            if i<45:p['events'][0]['actor']='tutor'
        self.assertEqual(len(c.mask(a)[0]),30)
        self.assertEqual(c.mask(a[-10:])[0].__len__(),5)
        self.assertEqual(c.mask(a),c.mask(a))

class Interface(unittest.TestCase):
    def setUp(self):
        self.p=dict(problem='Add seven more.',turns=[dict(role='student',content='I need help.')],
                    messages=chat('Tutor','I need help.'),visibility='sufficient',stop=[])
        self.l=it.freeze(self.p,'STEP|A|Add seven|counting|seven\nPROBE|How could you add seven?')
        self.b=dict(text='  Keep me!\n',capped=False)
    def test_keep(self):
        r,s=it.deliver(self.l,self.b,'A')
        self.assertEqual(r['text'].encode(),b'  Keep me!\n')
        self.assertEqual(s,'keep')
    def test_retry(self):
        self.assertEqual(it.deliver(self.l,self.b,'B',self.b,'A')[1],'accepted')
        self.assertEqual(it.deliver(self.l,self.b,'B',self.b,'C')[1],'question')
        self.l['probe']=None
        self.assertEqual(it.deliver(self.l,self.b,'E',self.b,'F')[1],'failed')
    def test_no_self_credit(self):
        r=it.describe(self.p,self.l,self.b,self.b,self.b,'failed')
        self.assertIsNone(r['independently_verified_active'])
        self.assertFalse(r['II_candidate'])
    def test_plan_immutability(self):
        self.assertEqual(it.tutor(self.p),self.p['messages'])
        self.assertNotIn('Keep me',wire(it.tutor(self.p,self.l,'C')))
        self.l['plan']['constraint']='bad'
        with self.assertRaises(AssertionError):it.tutor(self.p,self.l)
    def test_missing_context(self):
        self.p['visibility']='missing'
        self.assertEqual(it.freeze(self.p,'')['plan']['move'],'Elicit')
    def test_hidden_injection(self):
        self.p['reference_solution']='HIDDEN'
        with self.assertRaises(AssertionError):it.extract(self.p)
    def test_no_cross_attempt(self):
        self.assertNotIn('Keep me',wire(it.tutor(self.p,self.l,'C')))
        self.assertIn('Keep me',wire(it.audit(self.p,self.l,self.b['text'])))
        self.assertEqual(self.p['messages'],it.tutor(self.p))

