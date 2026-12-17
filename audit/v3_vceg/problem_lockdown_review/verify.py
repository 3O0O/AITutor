from history import *
from pathlib import Path
import re
for row in Path("notes.sha").read_text().splitlines()[1:]:
 hh,ff=row.split('  ',1);assert sha(ff)==hh
report=Path('REVIEW.md').read_text()
for name in re.findall(r'\]\(([^)]+)\)',report):assert Path(name).exists(),name
s=read('stress.json');u=read('decision.json');j=read('answers.json')
assert set(j['T']['ids'])==set(j['F']['ids'])==set(j['U']['ids'])==set(jj)
for z in 'TUF':
 v=j[z]['all']
 assert sum(v.get('secondary_'+t,0) for t in 'VGWI')==124
for z,b in [('F',[13,7,6,10,2]),('U',[9,4,3,4,3])]:
 v=j[z]['repair']
 assert [v['secondary_V'],v['secondary_G'],v['secondary_W'],v['sec_I_length'],v['sec_I_stop']]==b
z=u['full']['all']['policy']['original']
assert [z[t] for t in ('select_A','select_B','ties')]==[27,19,194]
assert [round(t,2) for t in [z['vs_A'][0],z['vs_A_tie_A'][0],z['discordant'][0]]]==[.16,1.22,20.11]
assert [s[k]['n'] for k in ('correct','absent','unknown','different')]==[135,53,6,46]
assert [round(s[v]['paired_vs_C'][0],2) for v in ('all','unresolved','correct','absent')]==[3.52,2.79,3.03,2.45]
for k,arm,expected in [('800','vs_A',[.10,.60,-.20,.91,-2.02]),('1600','vs_B',[.30,.50,-.10,.91,-1.61])]:
 assert [round(u['local'][k]['policy'][name][arm][0],2) for name in ('repair','numeric','rigorous','primary','short')]==expected
for s0 in ('F','U','T'):
 assert all(len(v)==4 and v[1] in ('V','G','I','W') for v in j[s0]['ids'].values())
assert sum(1 for f in Path('.').glob('*.tsv') for line in f.read_text().splitlines() if line)==744
if Path('review_manifest.json').exists():
 files=read('review_manifest.json')
 for fn,digest in files.items():assert sha(fn)==digest,fn
 print('review checks passed',len(files),'hashes')
else:print('review numeric checks passed')
