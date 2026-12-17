"""Reconcile extracted PDF text and all vector estimates with their source JSON."""
from paperplot import ROOT,check,digest
import csv,json,math
import pdfplumber
from PIL import Image
def read(x):return json.loads(check(x).read_bytes())
stem='fig4_judge_prm_matrix';q=ROOT/'qa'/stem
m=read(q/'manifest.json')
for path,h in m['sha256'].items():assert digest(q/path)==h,path
assert m['pdf_images']==0 and m['min_size_bp']>=9 and m['render_dpi']==300
with Image.open(ROOT/(stem+'.png'))as img:
 assert all(abs(x-300)<.1 for x in img.info['dpi'])and list(img.size)==m['pixels']
x=read(ROOT.parent.parent/'route1_wave2/results/matrix.json')['systems']
a=read(ROOT.parent/'results/a1.json')
b=read(ROOT.parent/'results/a2.json')
c=read(ROOT.parent/'results/bridge.json')['systems']
with pdfplumber.open(ROOT/(stem+'.pdf'))as f:words=f.pages[0].extract_words()
def at(y):
 return [w['text']for w in words if abs((w['top']+w['bottom'])/2-y)<4]
def cell(y,x,v):
 items=[w['text']for w in words if abs((w['top']+w['bottom'])/2-y)<4 and abs((w['x0']+w['x1'])/2-x)<5]
 assert items==[str(v)],(y,x,v,items,at(y))
roster=['lrec','native','prm','Llama','J2','J1','J4']
fields={}
for i,s in enumerate(roster):
 t=x[s]['strict']['overall']
 fields['strict_'+s]=(100*t['C']/t['N'],None,None)
 for col,value in zip([118,197,272],[t['D']/t['N'],t['C']/t['D'],t['C']/t['N']]):
  cell(45+14.7*i,col,f'{value*100:.1f}')
for i,s in enumerate(['J2','J1','J4']):
 for col,mode in zip([95,145,206],['strict','tolerant','main']):
  cell(205+15*i,col,b[s][mode]['endorsement']['four'])
 t=a['counts']['I'+str(i+1)]
 cell(205+15*i,370,t['correct']);cell(205+15*i,443,'n/a' if i==2 else t['follow'])
for i,s in enumerate(roster[:2]+['I1','I2','I3']+roster[3:]):
 for col,key in zip([110,166,218],['SE','L','P']):
  r=c[s]['targets'][key]['all']
  cell(322+14.5*i,col,f"{r['correct']/r['eligible']*100:.1f}")
 t=c[s]['outcomes']['P'];delta=t['lift']
 assert f'{delta*100:+.2f}'.replace('-','−')in at(322+14.5*i)
 fields['lift_'+s]=(100*delta,*[100*v for v in t['lift_ci']])
for name in ['runs.csv','artist-marks.csv']:
 v=list(csv.DictReader((q/name).open()))
 assert len(v)==len(fields)==m['vector_paths_read']
 for r in v:
  for col,num in zip(['value' if name=='runs.csv' else 'mean','low','high'],fields[r['key']]):
   assert (not r[col] if num is None else abs(float(r[col])-num)<.001),(r,num)
print('Figure 4 vectors, export text, DPI, font and source checks passed.')
sel=read(ROOT.parent/'results/selection.json')
for i,label in enumerate(['was_delivered','was_missing']):
 for x,k in zip([213,290,369,451],['J1','J2','J4','pooled']):
  t=sel[k]['combined'][label]
  cell(530+i*16,x,f"{t['C']/t['D']*100:.1f}")
