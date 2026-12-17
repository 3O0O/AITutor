"""Local integrity, math, transport and rejection tests. No SSH or inference."""
import csv,json,sys,hashlib,io,runpy,unittest,tarfile
from pathlib import Path
from fractions import Fraction as F
from math import comb
from itertools import product
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'stage1'),str(root/'cluster')]
import controller,monitor,submit,screen,public_analysis as pub
class Check(unittest.TestCase):
    def test_gain_and_null(self):
        # Independent dyadic calculation for all 289 observed count combinations.
        for a,b in product(range(17),repeat=2):
            u,v=sorted((a,b))
            sym=0 if u==v else 100*(v-u)*u/32/(16-u)
            self.assertAlmostEqual(100*pub.row_values(a,b)[3],sym)
        for s in range(33):
            val=sum(comb(s,a)*comb(32-s,16-a)*pub.gain(a,s-a) for a in range(max(s-16,0),min(16,s)+1))/comb(32,16)
            self.assertAlmostEqual(float(val),pub.expectation(s))
            self.assertGreaterEqual(val,0)
        self.assertEqual(pub.expectation(31),.46875)
    def test_gate(self):
        for s in range(33):
            w,d,g,h,r=screen.item(s)
            self.assertEqual(w,sum(F(comb(s,i)*comb(32-s,16-i),comb(32,16)) for i in range(13)))
            self.assertGreaterEqual(d,0)
            self.assertGreaterEqual(h,0)
            if s<=12:
                self.assertEqual(d,0)
                self.assertEqual(h,r)
            if s>28:self.assertEqual(w,0)
    def test_data(self):
        with (root/'external/public_labels.csv').open() as stream:
            records=list(csv.DictReader(stream))
        self.assertEqual(len(records),683)
        sel=set((root/'external/roster/frozen.txt').read_text().splitlines())
        r=[x['correct'] for x in records if x['panel']=='Q35_math500' and x['uid'] in sel]
        self.assertEqual(len(r),192)
        self.assertEqual(sum(t[:16].count('1') for t in r),2977)
        self.assertEqual(sum(t[16:].count('1') for t in r),2967)
        self.assertEqual(sorted(t.index('0')//16 for t in r if t.count('1')==31),[0]*7+[1]*7)
        self.assertEqual(len({int(hashlib.sha256(json.dumps(['secsa-paired-v1',u,k,i],separators=(',',':')).encode()).hexdigest()[:16],16)>>1
                      for u in sel for k in 'AB' for i in range(16)}),6144)
    def test_archive(self):
        digest,buf=controller.bundle()
        with tarfile.open(fileobj=io.BytesIO(buf)) as t:
            self.assertEqual(set(t.getnames()),set(controller.FILES)|{'deployment.sha256'})
            pins=t.extractfile('deployment.sha256').read()
            self.assertEqual(controller.sha(pins),digest)
            for row in pins.decode().splitlines():
                h,rel=row.split('  ')
                self.assertEqual(controller.sha(t.extractfile(rel).read()),h)
            self.assertTrue(all(x.isfile() and '..' not in x.name and not x.name.startswith('/') for x in t.getmembers()))
            self.assertNotIn('external/public_labels.csv',t.getnames())
    def test_capacity(self):
        r=dict(qos='gpu_queue',name='other',current_working_directory='/other',tres_req_str='cpu=4,gres/gpu=1',tres_alloc_str='',tres_per_node='gres/gpu:h100:1',node_count={'number':1})
        def test(x):return submit.budget(dict(jobs=x,errors=[],warnings=[]))
        self.assertEqual(test([r,r])['before_gpu'],2)
        for x in ([r,r,r],[dict(r,name=submit.name)],[dict(r,tres_req_str='gres/gpu=4')],[dict(r,array_task_string='1-3')]):
            with self.assertRaises(RuntimeError):test(x)
        with self.assertRaises(RuntimeError):monitor.guard(3500,24575,99)
        with self.assertRaises(RuntimeError):monitor.guard(3601,25000,50)
        with self.assertRaises(TimeoutError):monitor.guard(5340,25000,65)
        monitor.guard(3600,24576,51)
if __name__=='__main__':unittest.main()
