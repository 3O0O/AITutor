"""Figures 1–3. All estimates and interval endpoints come from the listed aggregate artifacts.
Axis domains, protocol identifiers, labels and decimal precision are layout metadata.
The one-sided null and empirical estimates have different estimands and units.
"""
import json, math, os, sys
from fractions import Fraction
from pathlib import Path
from paperplot import Paper, BLUE, VERM, GREEN, INK, MUTED, ROOT, check, digest

BASE=ROOT.parent.parent
V4='merged_route1/gain_validation_v4/'
WAVE='route1_wave2/'
SRC={
    'wave': WAVE+'stats/scored/discovery.json',
    'gate': WAVE+'stats/scored/report_gate.json',
    'attr': WAVE+'results/attribution.json',
    'cal': 'teachable_calibration/statistics.json',
    'qwen': V4+'results/public_32.json',
    'llama': V4+'replication/result.json',
    'null': V4+'cluster_null/result.json',
    'allocation': V4+'allocation/results.json',
}
def load(*names):
    paths=[check(BASE/SRC[key]) for key in names]
    lock=check(ROOT/'sources123.sha256')
    locked={path:sha for sha,path in (line.split('  ',1) for line in lock.read_text().splitlines())}
    data=[]
    for f in paths:
        if digest(f)!=locked[os.path.relpath(f,ROOT)]:
            raise ValueError(f'Changed archive input {f}')
        data.append(json.loads(f.read_text()))
    return [ROOT/'fig123.py',ROOT/'build123.sh',ROOT/'verify123.py',lock,*paths],*data

def ident(name,field):
    return os.path.relpath(BASE/SRC[name],ROOT)+'#'+field

def label(x,places=2,sign=True):
    s=format(x,('+' if sign and x!=0 else '')+f'.{places}f')
    return s.replace('-','−')

def bounds(t):
    return f'[{label(t[1])}, {label(t[2])}]'

def close(x,y,eps=1e-9):
    assert math.isclose(x,y,rel_tol=0,abs_tol=eps), (x,y)

def triplet(d):
    close(float(Fraction(d['exact'])*100),d['points'])
    return d['points'],*d['ci95']

def title(p,x,y,txt,note='',end=478):
    p.text(x,y,txt,size=10.6,bold=True)
    if note: p.text(end,y,note,color=MUTED,align='right')

def head(p,x,y,txt):
    p.text(x,y,txt,size=9,bold=True,align='center')

def sub(p,x,y,txt):
    p.text(x,y,txt,color=MUTED,align='center')

def val(p,x,y,s,bold=False,color=INK):
    p.text(x,y,s,align='right',bold=bold,color=color)

def point(p,axis,y,t,key,unit,source,style,end,sign=True,places=2,bold=False):
    p.point(axis,y,*t,key=key,unit=unit,source=source,**style)
    val(p,end,y,label(t[0],places,sign),bold=bold)

STYLES={
    'A':dict(color=BLUE,shape='circle',r=3.35),
    'B':dict(color=GREEN,shape='triangle',r=3.25),
    'C':dict(color=VERM,shape='square',r=2.98),
    'R':dict(color=INK,shape='diamond',open=True,r=2.85),
    'N0':dict(color=MUTED,shape='circle',open=True,r=2.9)
}
ARMS={'A':'TutorRL-7B','B':'Eduardo-4b','C':'Demo','R':'Self-review'}
def arm(p,x,y,k):
    p.text(x,y,k,bold=True)
    p.text(x+13,y,ARMS[k])

def figure1():
    sources,d,gate=load('wave','gate')
    g=gate['choices']
    assert d['bootstrap']['paired'] and d['bootstrap']['unit']=='family'
    assert g['L']['top']==g['P']['top']==['A']
    for entry in g.values():
        for armid in ARMS: assert entry['score'][armid]==d['scores'][entry['cell']][armid]
    left,right=g['L']['cell'],g['P']['cell']
    assert (left,right)==('n800/1x16/G4','closed/2x8/D')
    natural='n1600/2x8/D'
    nf=d['n_families']
    def get(cell,k):
        # The raw D is independently identifiable from the aggregate H counts.
        t=triplet(d['scores'][cell][k])
        if cell.endswith('/D'):
            w=d['HMW'][cell.rsplit('/',1)[0]]
            close((w[k]['rates']['H']['points']-w['R']['rates']['H']['points']),t[0])
        return t
    a,b,c=[get(cell,'A') for cell in [left,right,natural]]
    assert b[1]<0<b[2] and c[1]<0<c[2] and b[0]>0>c[0]
    p=Paper('fig1_illusion_collapse',300,title='Tutor ranking and transfer relative to self-review')
    title(p,7,10,'(a)  The same tutor ranks first under L and P',f'Wave 2 discovery   ·   {nf} families')
    p.line(7,20,479,20)
    p.text(8,43,'Condition',bold=True)
    p.rect(5,53,476,17,fill='#EDF5FA')
    for j,(cell,heading,detail) in enumerate([
            (left,'L   G4 score (points)','Natural 800   ·   1×16'),
            (right,'P   Hit rate vs R (pp)','Closed 800   ·   2×8'),
            (natural,'Hit rate vs R (pp)','Natural 1600   ·   2×8')]):
        x=98+j*131
        head(p,x+56,31,heading)
        sub(p,x+56,43,detail)
        ax=(p.axis(x,x+82,54,120,-3,24,[0,10,20]) if not j else
            p.axis(x,x+82,54,120,-5.5,5.5,[-5,0,5]))
        for i,k in enumerate(ARMS):
            y=61.5+i*17
            if j==0: arm(p,8,y,k)
            t=get(cell,k)
            point(p,ax,y,t,f'a.{cell}.{k}','G4 points' if not j else 'pp',
                  ident('wave',f'scores/{cell}/{k}'),STYLES[k],x+117,bold=k=='A')
    p.text(7,144,'Only A, B and C enter the ranking. R is the self-review reference for both hit-rate differences.',color=MUTED)
    p.line(7,156,479,156)
    title(p,7,168,'(b)  TutorRL-7B across scoring rules and classroom designs','2 × 2 × 2 comparisons')
    p.text(8,186,'Ending',bold=True)
    p.text(86,186,'Classes × draws',bold=True)
    head(p,230,186,'G4 score (points)')
    head(p,393,186,'Hit rate vs R (pp)')
    ga=p.axis(170,281,196,258,0,25,[0,5,10,15,20,25])
    da=p.axis(337,443,196,258,-5,5,[-5,0,5])
    for i,(ending,view) in enumerate([('n800','1x16'),('n800','2x8'),('closed','1x16'),('closed','2x8')]):
        y=203+i*16
        p.text(8,y,{'n800':'Natural 800','closed':'Closed 800'}[ending])
        p.text(114,y,view.replace('x','×'),align='center')
        for ax,metric,end in [(ga,'G4',316),(da,'D',477)]:
            cell=f'{ending}/{view}/{metric}'
            point(p,ax,y,get(cell,'A'),f'b.{cell}.A','G4 points' if metric=='G4' else 'pp',
                  ident('wave',f'scores/{cell}/A'),STYLES['A'],end,bold=cell in (left,right))
    p.line(7,279,479,279)
    p.text(7,289,'Whiskers show paired 95% family bootstrap intervals. All four hit-rate intervals in (b) span zero.',color=MUTED)
    assert all(get(f'{m}/{z}/D','A')[1]<0<get(f'{m}/{z}/D','A')[2] for m in ('n800','closed') for z in ('1x16','2x8'))
    caption=(
      f'**Figure 1. Tutor ranking and transfer relative to self-review.** '
      f'Among A, B and C, both rules rank TutorRL-7B first on the same {nf} discovery families. '
      f'(a) L gives A {label(a[0])} G4 points {bounds(a)} relative to the no-classroom baseline. '
      f'P gives A {label(b[0])} percentage points (pp) {bounds(b)} relative to self-review R. '
      f'Under natural 1600 and two classrooms the latter estimate is {label(c[0])} pp {bounds(c)}. '
      'R serves as the reference and does not compete. The two units and baselines differ. '
      '(b) Each row holds ending and sampling design fixed across the two score columns. '
      'For no-classroom hit rate x and arm hit rate y, G4 equals 100 times (y−x)/(1−x) for y>x '
      'and 100 times (y−x) otherwise, averaged across families. Larger scores favor the arm. '
      'Natural denotes the given token limit. Closed adds a standardized ending within that limit. '
      'The 1×16 and 2×8 designs share eight draws per family and arm. '
      f'Whiskers are pointwise paired 95% family bootstrap intervals ({d["bootstrap"]["reps"]:,} resamples). '
      'Exploratory intervals omit selection adjustment. Neither difference against R establishes superiority.')
    alt=(
      f'Three aligned dot plots show A, B, C and R with score intervals. A leads the three candidate tutors, '
      f'but its difference from R moves from {label(b[0])} pp with a standardized ending to {label(c[0])} pp '
      'under natural 1600. Both intervals cross zero. In the lower panel, all four hit-rate intervals cross zero.')
    p.finish(sources,caption,alt)

def figure2():
    sources,d,q,l,n,allocation=load('wave','qwen','llama','null','allocation')
    qpanel=q['panels']['Q35_math500']
    qm=qpanel['metrics']
    qtuple=lambda name: tuple(qm[name][f] for f in ('mean','lo','hi'))
    close((qm['A_to_B']['mean']+qm['B_to_A']['mean'])/2,qm['symmetric']['mean'],1e-6)
    close(qm['B_pct']['mean']-qm['A_pct']['mean'],qm['raw_pp']['mean'],1e-6)
    public=[('Qwen3.5-4B',qtuple('raw_pp'),qtuple('symmetric'),'qwen','panels/Q35_math500/metrics/','symmetric')]
    for m in ('8B','70B'):
        lp=l['panels'][m+'_500']
        assert lp['n']==qpanel['n']
        z=lp['paired']
        close((z['G'][0]+z['reverse'][0])/2,z['sym'][0],1e-7)
        for what in ('sym','raw_pp'):
            close(sum(b['stats'][what][0] for b in lp['blocks'])/len(lp['blocks']),z[what][0],1e-7)
        public.append(('Llama '+m,z['raw_pp'],z['sym'],'llama',f'panels/{m}_500/paired/','sym'))
    null=n['panels']['all']
    rate=null['one']
    alloc=allocation['N_TR']
    precision=alloc['without_replacement']
    assert null['n']==alloc['items'] and null['batches']==alloc['batches']
    for key,frac in [('item_naive_size','item_naive_fraction'),('item_size','item_matched_fraction')]:
        close(rate[key],float(Fraction(rate[frac])))
    for method in ('one16','two8'):
        close(math.sqrt(precision[method+'_mse'])*100,precision[method+'_rmse_pp'])
    p=Paper('fig2_formula_and_cluster',354,title='Zero-teaching offsets, randomization units and classroom allocation')
    title(p,7,10,'(a)  Scores without teaching',f'MATH{qpanel["n"]}   ·   archived ratings   ·   R unavailable')
    p.line(7,20,479,20)
    p.text(8,31,'Model',bold=True)
    head(p,167,31,'Raw hit-rate change (pp)')
    head(p,379,31,'Symmetric G4 offset (points)')
    a=p.axis(92,228,41,91,-1,1,[-1,-.5,0,.5,1])
    b=p.axis(298,436,41,91,0,10,[0,2,4,6,8,10])
    for i,(name,raw,sym,file,loc,k) in enumerate(public):
        y=49+i*17
        p.text(8,y,name)
        point(p,a,y,raw,'a.raw.'+name,'pp',ident(file,loc+'raw_pp'),STYLES['N0'],269,places=3)
        point(p,b,y,sym,'a.sym.'+name,'G4 points',ident(file,loc+k),STYLES['A'],478,places=3,bold=True)
    p.line(7,111,479,111)
    title(p,7,124,'(b)  Whole-classroom null')
    title(p,253,124,'(c)  Archived classroom reallocation')
    p.line(243,119,243,213)
    p.text(8,140,'Rejection rate (%)  ·  one-sided test',color=MUTED)
    p.text(254,140,'Hit-rate RMSE (pp)  ·  lower is better',color=MUTED)
    ax=p.axis(87,201,151,186,0,25,[0,5,10,15,20,25])
    bx=p.axis(314,437,151,186,0,12,[0,3,6,9,12])
    values=[]
    for i,(name,key,label2,stat) in enumerate([('Per position','item_naive_size','1×16','one16_rmse_pp'),
                                              ('Whole class','item_size','2×8','two8_rmse_pp')]):
        y=159+i*19
        p.text(8,y,name)
        p.text(254,y,label2)
        style=STYLES['C'] if i==0 else STYLES['A']
        value=rate[key]*100
        rmse=precision[stat]
        values.append((value,rmse))
        point(p,ax,y,[value],f'b.{key}','%',ident('null','panels/all/one/'+key)+' × 100',
              style,231,sign=False,places=1,bold=True)
        point(p,bx,y,[rmse],f'c.{stat}','pp RMSE',ident('allocation','N_TR/without_replacement/'+stat),
              style,478,sign=False,bold=True)
    p.text(8,209,f'Exact randomization   ·   {null["n"]} pairs',color=MUTED)
    p.text(254,209,f'Without replacement   ·   {alloc["items"]} pairs',color=MUTED)
    p.line(7,222,479,222)
    title(p,7,235,'(d)  Pooling gap J in observed classrooms',f'Wave 2   ·   {d["n_families"]} families   ·   closed 800')
    p.text(8,252,'Condition',bold=True)
    for j,(metric,heading) in enumerate([('J_between','Across classes'),('J_within','Within class'),('between_minus_null','Across − null')]):
        x=98+j*131
        head(p,x+56,252,heading+' (points)')
        ax=(p.axis(x,x+82,263,325,0,6,[0,2,4,6]) if j<2 else
            p.axis(x,x+82,263,325,-2,4,[-2,0,2,4]))
        for i,k in enumerate(ARMS):
            y=270+i*16
            if j==0: arm(p,8,y,k)
            term=d['J']['closed/'+k]
            t=triplet(term[metric])
            if metric=='between_minus_null':
                close(t[0],term['J_between']['points']-term['J_null']['points'])
                assert t[1]<0<t[2]
            point(p,ax,y,t,f'd.{metric}.{k}','G4 points',ident('wave',f'J/closed/{k}/{metric}'),
                  STYLES[k],x+117,sign=(j==2))
    p.text(7,346,'Whiskers show 95% bootstrap intervals by problem in (a) and by family in (d).',color=MUTED)
    (rp,r1),(rw,r2)=values
    offsets=', '.join(f'{name} {label(sym[0],3)}' for name,raw,sym,*_ in public)
    caption=(
        f'**Figure 2. Scoring offsets and the unit of comparison.** '
        f'(a) On MATH{qpanel["n"]}, fixed no-teaching ratings show small directional hit-rate changes. '
        f'G4 offsets average the two scoring directions in points ({offsets}). '
        f'The Llama estimates average {len(lp["blocks"])} matched blocks per problem. '
        'Whiskers show the archived 95% problem bootstrap intervals. These are fixed-output controls. '
        f'(b) Under a one-sided whole-classroom randomization null for {null["n"]} historical pairs, '
        f'a per-position threshold rejects {rp:.1f}% of assignments and the matched threshold rejects {rw:.1f}%. '
        'These are exact finite null rates. '
        f'(c) For the same number of historical pairs, resampling without replacement changes root mean square '
        f'error against the paired classroom average from {r1:.2f} to {r2:.2f} percentage points (pp). '
        'This calculation conditions on archived classrooms. '
        '(d) With G4 denoted by g, J averages g over two eight-draw blocks and subtracts g evaluated at their pooled hit rate. '
        'The first two columns use observed blocks across two classrooms or within one classroom. '
        'The last subtracts the finite-draw expectation from the across-class value under exchangeability at fixed total hits. '
        f'Pointwise paired 95% family bootstrap intervals ({d["bootstrap"]["reps"]:,} resamples) span zero for each '
        'across-minus-null contrast. R denotes self-review in the observed panel and is unavailable in the historical controls.')
    alt=(
        f'Raw changes cluster near zero while symmetric G4 scores are positive for all three models. '
        f'The exact null rejection rate goes from {rp:.1f}% to {rw:.1f}% after matching the threshold to classrooms. '
        f'The archive RMSE goes from {r1:.2f} to {r2:.2f} pp when the budget spans two classrooms. '
        'Positive observed across-class gaps have intervals spanning zero after the finite-draw reference is subtracted.')
    p.finish(sources,caption,alt)

def figure3():
    sources,d,attr,cal=load('wave','attr','cal')
    cell='closed/2x8'
    hmw=d['HMW'][cell]
    ss=d['scores'][cell+'/D']
    t=d['transitions']['n800_to_closed/2x8']
    for k in ARMS:
        assert t[k]==attr['closure_transitions'][k]
        for v in ('H','M','W'):
            assert sum(t[k][v+s] for s in 'HMW')==d['HMW']['n800/2x8'][k]['counts'][v]
            assert sum(t[k][s+v] for s in 'HMW')==hmw[k]['counts'][v]
    mw,mh,mm,hw=[sum(t[k][s] for k in ARMS) for s in ('MW','MH','MM','HW')]
    unboxed=mw+mh+mm
    resolved=mw+mh
    miss_rate=100*mw/resolved
    e1=cal['E1']['modes']['closed']
    trans=e1['transitions']['G_N0']
    net=e1['contrast']['G_N0']['net']
    via_m=trans['net_M']
    assert via_m==trans['before_after']['MH']-trans['before_after'].get('HM',0)
    assert net==via_m+trans['net_valid']==e1['outcomes']['G']['H']-e1['outcomes']['N0']['H']
    def calrows(key,k):
        group=cal[key]
        ref=group['modes']['closed']
        o=ref['outcomes'][k]
        base=f'{key}/modes/closed/'
        rate=o['H_pct']
        close(100*o['H']/group['denominator'],rate)
        assert sum(o[letter] for letter in 'HMW')==group['denominator']
        if k=='R':
            delta=(rate-rate,)
            route=ident('cal',base+'outcomes/R/H_pct')+' − itself'
        else:
            comp='R_N0' if k=='N0' else k+'_R'
            v=ref['contrast'][comp]
            u,l,h=v['pp'],*v['ci95']
            delta=(-u,-h,-l) if k=='N0' else (u,l,h)
            route=ident('cal',base+'contrast/'+comp)+(' reversed' if k=='N0' else '')
        close(delta[0],rate-ref['outcomes']['R']['H_pct'])
        return rate,delta,ident('cal',base+'outcomes/'+k+'/H_pct'),route
    def waverows(k):
        v=hmw[k]
        rate=v['rates']['H']['points']
        close(rate,v['counts']['H']/v['n']*100)
        if k=='X':
            u,l,h=triplet(ss['R_minus_X'])
            delta=(-u,-h,-l)
            route=ident('wave','scores/'+cell+'/D/R_minus_X')+' reversed'
        else:
            delta=triplet(ss[k]) if k!='R' else (ss[k]['points'],)
            route=ident('wave','scores/'+cell+'/D/'+k)
            if k!='R': assert attr['closed_2x8'][k+'R']['H']==v['counts']['H']-hmw['R']['counts']['H']
        close(delta[0],rate-hmw['R']['rates']['H']['points'])
        return rate,delta,ident('wave','HMW/'+cell+'/'+k+'/rates/H'),route
    groups=[('E1','Llama 1B'),('E3','Qwen 3B'),('H7','Qwen 7B, hard'),('Wave2','Wave 2, 3B')]
    arms={'N0':('No class','N0'),'R':('Self-review','R'),'G':('Guidance','A'),'W':('Demo','C'),
          'X':('No class','N0'),'A':('TutorRL','A'),'B':('Eduardo','B'),'C':('Demo','C')}
    p=Paper('fig3_format_and_selfreview',388,title='Transfer accuracy, self-review and answer format')
    title(p,7,10,'(a)  Transfer with and without self-review','Standardized ending   ·   800 tokens')
    p.line(7,20,479,20)
    p.text(8,32,'Student',bold=True)
    p.text(94,32,'Condition',bold=True)
    head(p,236,32,'Hit rate (%)')
    head(p,396,32,'Difference vs R (pp)')
    for i in [1,3]:
        p.rect(5,42+i*57,476,57+(13 if i==3 else 0),fill='#F3F6F8')
    a=p.axis(177,277,42,283,0,80,[0,20,40,60,80])
    b=p.axis(327,444,42,283,-35,15,[-30,-20,-10,0,10])
    for i,(key,name) in enumerate(groups):
        w=key=='Wave2'
        n=d['n_families'] if w else cal[key]['n']
        m=hmw['X']['n'] if w else cal[key]['denominator']
        top=42+i*57
        p.text(8,top+14,name,bold=True)
        p.text(8,top+27,f'{n} families',color=MUTED)
        p.text(8,top+40,f'{m:,} per arm',color=MUTED)
        if w: p.text(8,top+53,'Discovery',color=MUTED)
        for j,k in enumerate(['X','R','A','B','C'] if w else ['N0','R','G','W']):
            y=top+8+13.5*j
            name,style=arms[k]
            rate,delta,rpath,dpath=waverows(k) if w else calrows(key,k)
            p.text(94,y,k if k!='X' else 'N0',bold=True)
            p.text(112,y,name)
            point(p,a,y,[rate],f'a.rate.{key}.{k}','%',rpath,STYLES[style],307,sign=False)
            point(p,b,y,delta,f'a.diff.{key}.{k}','pp',dpath,STYLES[style],478,bold=k in ('G','A'))
    p.text(7,307,'Whiskers show pointwise 95% family bootstrap intervals for differences only. R is the reference.',color=MUTED)
    p.line(7,319,479,319)
    p.line(241,327,241,380)
    title(p,7,333,'(b)  Guidance vs no class   ·   1B')
    title(p,253,333,'(c)  Natural to closed   ·   Wave 2')
    p.text(8,351,f'{via_m}/{net} net hits',size=12,bold=True,color=BLUE)
    p.text(8,365,'came from the net shift between unboxed answers')
    p.text(8,377,f'and hits. Boxed answers gained {trans["net_valid"]} net hits.')
    p.text(254,351,f'{miss_rate:.1f}%  ({mw:,}/{resolved:,})',size=12,bold=True,color=BLUE)
    p.text(254,365,'of newly boxed answers were misses (M → W).')
    p.text(254,377,f'Of {unboxed:,} initially unboxed, {mm} stayed unboxed.')
    caption=(
        '**Figure 3. Self-review and the contribution of answer format.** '
        '(a) Transfer hit rates and paired differences against self-review R, in percentage points (pp). '
        'N0 is no class (X in Wave 2), G is targeted guidance and W is a worked demonstration in calibration. '
        'The Wave 2 discovery arms are A (TutorRL-7B), B (Eduardo-4b) and C (demo). '
        'Rows report draws per arm. The calibration cohorts use eight per family. The Wave 2 classroom arms use '
        'two classes with eight draws each. The harder 7B cohort uses a different task set. '
        'Higher values favor the indicated condition. Rates at left are descriptive. Whiskers at right are '
        'pointwise 95% family bootstrap intervals. N0 reverses the archived R-minus-N0 difference and interval. '
        'The calibration primary comparison against N0 uses separately adjusted intervals. '
        f'(b) Of {net} additional 1B hits under guidance, {via_m} reflect net unboxed-to-hit transitions and '
        f'{trans["net_valid"]} reflect net corrections among boxed answers. '
        f'(c) Across the four Wave 2 classroom arms, {mw:,} of {resolved:,} newly boxed answers '
        f'({miss_rate:.1f}%) were misses and {mh} were hits. {hw} original hits became misses. '
        'The denominator excludes answers still unboxed. Here M denotes missing final boxes and W denotes boxed '
        'misses, including answers the grader could not parse. These transitions alone cannot identify learning.')
    alt=(
        'Among four student cohorts, the 1B model gains the most over no class, '
        'while all guided or tutor improvements over self-review have intervals spanning zero. '
        f'The 1B gain over no class includes {via_m} of {net} net hits from unboxed answers. '
        f'In Wave 2, {miss_rate:.1f}% of newly boxed answers were still misses.')
    p.finish(sources,caption,alt)

if __name__=='__main__':
    if not __debug__: raise RuntimeError('QA requires enabled assertions')
    from verify123 import verify
    chosen=sys.argv[1:] or ['1','2','3']
    for number in chosen:
        {'1':figure1,'2':figure2,'3':figure3}[number]()
        verify(int(number))
