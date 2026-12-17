from metrics import *
check()
cc=read('census.json')
ss=read('semantic.json')
q=read('quant.json')
dp=read('deeper.json')
labels=read('all_labels.json')
assert len(labels)==2390 and len({v['token'] for v in labels.values()})==2192
for j,v in cells.items():
 assert cc['cells'][j]['n']==len(v)
 assert cc['cells'][j]['scored']==sum('transfer'in data[k] for k in v)
 assert q['cells'][j]['all']['M']==q['quality']['cap'][j]['Mcap']
 for var,z0 in cc['cells'][j]['codes'].items():
  assert sum(x['n'] for x in z0.values())==len(v)
  for nm in ('H','M','W'):assert sum(x[nm] for x in z0.values())==q['cells'][j]['all'][nm]
assert cc['cells']['all']['n']==2390 and cc['cells']['unique']['n']==2188
assert cc['cells']['nonDISC']['n']==2164 
assert len(set(group.values()))==456
assert sum(k[1]!='Cold' and 'transfer'in data[k] for k in data)==2152
assert all(len(set(data[k]['idx'] for k in [un(x['key']) for x in read('sealed/'+f+'_key.json').values() if x['primary']==i]))==len(read('blind/v%d.json'%i)) for f,lo,hi in [('extra',6,15),('replication',15,21),('finish',21,51)] for i in range(lo,hi))
assert ss['prevalence']['TRNC']['flags']['accepted_given_error']['overall']['yes']==158
assert dp['deltas']['all']['no_correct_result']['sumH']==-148
assert sum(z['equal_draws'] for z in dp['identical_input'].values())==38
assert len(list(Path('blind').glob('*.tsv')))==54
from reconcile import reconcile
reconcile()
report=Path('../ROOT_CAUSE_MINING_REPORT.md')
assert report.is_file()
from assemble import content
assert report.read_text()==content()
import re
for ref in re.findall(r'\]\((root_cause_mining/[^)]+)\)',content()):
 dest=report.parent/ref
 assert dest.name=='manifest.json' or dest.is_file(),ref
def index():
 return {str(p):sha(p) for p in sorted(Path('.').glob('**/*')) if p.is_file() and p.name!='manifest.json' and not p.name.startswith('.')}
for f in ('freeze.json','expand_freeze.json','replication_freeze.json','finish_freeze.json'):
 for p,h in read(f).items():assert sha(p)==h,p
fp=index()
manifest=Path('manifest.json')
if manifest.exists() and '--record' not in sys.argv:
 old_manifest=read(manifest)
 mismatch=[k for k,v in old_manifest['files'].items() if fp.get(k)!=v]
 assert not mismatch,mismatch
 assert sha(report)==old_manifest['report']
else:
 save(manifest,dict(files=fp,report=sha(report)))
print('OK',len(fp),'files',len(labels),'rows',len(allowed),'indices',len(set(group.values())),'families',len(excluded),'reserved')
