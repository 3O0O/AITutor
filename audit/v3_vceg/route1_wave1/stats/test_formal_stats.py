import unittest
from formal_stats import summarize,wilson
def synthetic():
 rows=[];key={};votes={'J1':[],'J4':[]}
 for k in range(128):
  for task in ['content','endorsement']:
   for value in [True,False]:
    for order in [0,1]:
     name=str(len(rows));c=['23','11'][::1-2*order]
     rows.append(dict(id=name,problem=str(k),student=str(value),candidates=c,task=task))
     key[name]=dict(preference='AB'[order],truth=value,family=k,original_correct=(k%2==0),equal_length=True,unit_gap=False)
     for arm in votes:
      votes[arm].append(dict(id=name,task=task,vote='AB'[order],direction_verified=True,truncated=False,tool={'covered':k%3==0}))
 return rows,dict(votes=votes,tool_coverage={},usage={},runtime={'run_seconds':0}),key
class Test(unittest.TestCase):
 def test_paired(self):
  r,d,key=synthetic()
  d['votes']['J1'][1]['vote']='A';d['votes']['J4'][2]['vote']='?'
  for j in [12,13]:d['votes']['J4'][j]['vote']='BA'[j%2]
  s=summarize(r,d,key)
  self.assertEqual(s['primary']['J1']['content']['right']['order_instability'],1)
  self.assertEqual(s['primary']['J4']['content']['wrong']['missing'],1)
  self.assertEqual(s['primary']['J4']['endorsement']['right']['wrong_both'],1)
  self.assertEqual(s['pair_J1_J4']['content'],{'00':1,'10':0,'01':0,'11':127})
  self.assertEqual(s['primary']['J4']['all_eight'],126)
  r[0]['candidates']=r[1]['candidates']
  with self.assertRaises(AssertionError):summarize(r,d,key)
 def test_interval(self):
  self.assertTrue(wilson(114)[0]<.8<=wilson(115)[0])
  self.assertTrue(wilson(90)[1]<.8<=wilson(91)[1])
if __name__=='__main__':unittest.main()
