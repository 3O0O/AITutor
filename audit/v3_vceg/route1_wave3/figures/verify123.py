"""Read-only secondary QA for frozen aggregate plots 1–3, including the exported PDF text.
No raw trajectories are needed or opened. This verifies consistency, not bootstrap refits.
"""
import csv, json, math, os
from collections import Counter
from fractions import Fraction
from pathlib import Path
from PIL import Image
from pypdf import PdfReader
from paperplot import ROOT, check, digest

STEMS=('fig1_illusion_collapse','fig2_formula_and_cluster','fig3_format_and_selfreview')
G='merged_route1/gain_validation_v4/'
W='route1_wave2/stats/scored/'
FILES=(W+'discovery.json',W+'report_gate.json','route1_wave2/results/attribution.json',
       'teachable_calibration/statistics.json',G+'results/public_32.json',G+'replication/result.json',
       G+'cluster_null/result.json',G+'allocation/results.json')
INPUTS=tuple(check(ROOT/'../..'/name) for name in FILES)
def table(name):
    with check(name).open() as f: return list(csv.DictReader(f))

def verify(no):
    if not __debug__: raise RuntimeError('QA requires enabled assertions')
    stem=STEMS[no-1]
    qa=check(ROOT/'qa'/stem)
    pdf=check(ROOT/(stem+'.pdf'))
    m=json.loads(check(qa/'manifest.json').read_text())
    sources=set()
    allowed=set(INPUTS)|{check(ROOT/name) for name in [stem+'.pdf',stem+'.png','build123.sh','paperplot.py',
                                                      'verify123.py','fig123.py','sources123.sha256']}
    allowed.update(check(qa/name) for name in ['runs.csv','artist-marks.csv','caption.md','gray.png','protan.png','deutan.png'])
    for rel,sha in m['sha256'].items():
        p=check(qa/rel)
        assert p in allowed,rel
        assert sha==digest(p),p
        if p in INPUTS: sources.add(p)
    expected={INPUTS[i] for i in [(0,1),(0,4,5,6,7),(0,2,3)][no-1]}
    assert sources==expected
    def data(i):
        assert INPUTS[i] in expected
        return json.loads(INPUTS[i].read_text())
    assert len(PdfReader(pdf).pages)==1
    page=PdfReader(pdf).pages[0]
    text=page.extract_text()
    labels=Counter(line.strip() for line in text.splitlines())
    for path in [ROOT/(stem+'.png'),*(qa/(m+'.png') for m in ('gray','protan','deutan'))]:
        with Image.open(check(path)) as im:
            assert all(abs(v-300)<.01 for v in im.info['dpi'])
            assert abs(im.width-float(page.cropbox.width)*300/72)<=1
            assert abs(im.height-float(page.cropbox.height)*300/72)<=1
            im.verify()
    refs={}
    def expect(key,estimate,lo=None,hi=None,signed=True,places=2):
        assert key not in refs
        refs[key]=(estimate,lo,hi)
        fmt=('+' if signed and estimate else '')+f'.{places}f'
        value=format(estimate,fmt).replace('-','−')
        labels[value]-=1
        assert labels[value]>=0,(stem,key,value)
    d=data(0)
    if no==1:
        gate=data(1)
        for cell in ['n800/1x16/G4','closed/2x8/D','n1600/2x8/D']:
            for k in 'ABCR':
                entry=(gate['choices']['L']['score'][k] if cell.endswith('G4') else
                       gate['choices']['P']['score'][k] if cell.startswith('closed') else d['scores'][cell][k])
                expect('a.'+cell+'.'+k,float(Fraction(entry['exact'])*100),*entry['ci95'])
        for mode in ('closed','n800'):
            for design in ('1x16','2x8'):
                view=mode+'/'+design
                for metric in ('G4','D'):
                    record=(d['scores'][view+'/G4']['A'] if metric=='G4' else d['HMW_differences']['A-R'][view]['H'])
                    expect(f'b.{view}/{metric}.A',float(Fraction(record['exact'])*100),*record['ci95'])
    if no==2:
        q=data(4)['panels']['Q35_math500']['metrics']
        l=data(5)['panels']
        for what,field in [('raw','raw_pp'),('sym','symmetric')]:
            v=q[field]
            expect(f'a.{what}.Qwen3.5-4B',v['mean'],v['lo'],v['hi'],places=3)
            for size in ['8B','70B']:
                z=l[size+'_500']['paired']['sym' if what=='sym' else field]
                expect(f'a.{what}.Llama '+size,*z,places=3)
        rate=data(6)['panels']['all']['one']
        for key,frac in [('item_size','item_matched_fraction'),('item_naive_size','item_naive_fraction')]:
            expect('b.'+key,100*float(Fraction(rate[frac])),signed=False,places=1)
        for key in ['one16','two8']:
            expect('c.'+key+'_rmse_pp',100*math.sqrt(data(7)['N_TR']['without_replacement'][key+'_mse']),signed=False)
        for k in 'ABCR':
            for key in ['J_between','J_within','between_minus_null']:
                v=d['J']['closed/'+k][key]
                expect('d.'+key+'.'+k,float(Fraction(v['exact'])*100),*v['ci95'],signed=key=='between_minus_null')
    if no==3:
        attr=data(2)
        c=data(3)
        for group in ['E1','E3','H7','Wave2']:
            wave=(group=='Wave2')
            if wave:
                z=d['HMW']['closed/2x8']
                hits={k:v['counts']['H'] for k,v in z.items()}
                den=z['R']['n']
            else:
                z=c[group]['modes']['closed']
                hits={k:v['H'] for k,v in z['outcomes'].items()}
                den=c[group]['denominator']
            for k in ('X','A','B','C','R') if wave else ('N0','G','W','R'):
                expect('a.rate.'+group+'.'+k,hits[k]*100/den,signed=False)
                if k=='R': endpoints=[]
                elif wave: endpoints=d['HMW_differences']['R-X' if k=='X' else k+'-R']['closed/2x8']['H']['ci95']
                else: endpoints=z['contrast']['R_N0' if k=='N0' else k+'_R']['ci95']
                if k in ('N0','X'): endpoints=[-v for v in reversed(endpoints)]
                expect('a.diff.'+group+'.'+k,(hits[k]-hits['R'])*100/den,*endpoints)
        e=c['E1']['modes']['closed']
        q=e['transitions']['G_N0']['before_after']
        net=e['outcomes']['G']['H']-e['outcomes']['N0']['H']
        via=q['MH']-q.get('HM',0)
        assert f'{via}/{net} net hits' in text and f'{net-via} net hits' in text
        tr=attr['closure_transitions']
        mw=sum(tr[k]['MW'] for k in 'ABCR')
        allm=sum(d['HMW']['n800/2x8'][k]['counts']['M'] for k in 'ABCR')
        mm=sum(tr[k]['MM'] for k in 'ABCR')
        box=allm-mm
        assert f'{100*mw/box:.1f}%' in text and f'({mw:,}/{box:,})' in text
        assert f'Of {allm:,} initially unboxed, {mm} stayed unboxed.' in text
    for filename,col,tol in [('runs.csv','value',1e-8),('artist-marks.csv','mean',.0001)]:
        rows=table(qa/filename)
        assert len(rows)==len(refs)==m['vector_paths_read']
        assert set(refs)=={r['key'] for r in rows}
        for r in rows:
            for key,value in zip((col,'low','high'),refs[r['key']]):
                assert (r[key]=='' if value is None else abs(float(r[key])-value)<tol),(r['key'],key,r[key],value)
    print(f'{stem}: source hashes, all {len(refs)} labels, asymmetric intervals, image sizes and DPI verified')

if __name__=='__main__':
    for idx in range(1,len(STEMS)+1): verify(idx)
