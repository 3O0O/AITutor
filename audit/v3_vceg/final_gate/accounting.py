from screen import *
jobs=Path('archive/jobs').read_text().splitlines()
assert len(jobs)==len(set(jobs))
data={t[0]:t for t in (line.split('|') for line in Path('logs/sacct.psv').read_text().splitlines())}
secs=0
for j in jobs:
 a=data[j];assert a[1]=='gate_pair'
 secs+=int(a[5])
 if a[3].startswith('CANCELLED') and a[5]=='0' and j+'.batch' not in data:continue
 assert 'gres/gpu=1' in a[9]
 for k in (j,j+'.batch'):
  assert data[k][3:5]==['COMPLETED','0:0'],(k,data[k][3:5])
print('sacct verified',jobs,secs/3600,'allocation h')
assert secs/3600<7.0928
