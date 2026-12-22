"""Numerical figures. Inputs are summary tables from the two track runners.
Run in audit/ts_diag_gate with MPLCONFIGDIR=/tmp/mpl_ts_diag.
No raw histories, labels or model reruns are accessed by the renderer.
"""
import argparse
import itertools
import json
import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path
import warnings
import matplotlib as mpl

mpl.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import ticker
from matplotlib.lines import Line2D
from matplotlib.text import Text
import matplotlib.font_manager as fm
import numpy as np
import pandas as pd
from PIL import Image

FONT = ('Times New Roman' if 'Times New Roman' in {f.name for f in fm.fontManager.ttflist}
        else 'DejaVu Serif')
mpl.rcParams.update({
    "font.family": FONT, "font.size": 11.5, "text.color": "#162B3A",
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#ACBCC5", "axes.labelcolor": "#162B3A",
    "axes.labelweight": "bold", "axes.labelsize": 12, "axes.linewidth": .85,
    "xtick.color":"#233B48", "ytick.color":"#233B48",
    "xtick.major.size":0, "ytick.major.size":0, "xtick.major.pad":6,
    "ytick.major.pad":5, "axes.axisbelow":True,
    "svg.fonttype":"path", "svg.hashsalt":"tsdiag20261222",
    "pdf.fonttype":42, "pdf.compression":6, "savefig.dpi":300,
    "legend.frameon":False, "axes.formatter.useoffset": False,
})
NAVY = "#162B3A"
BLUE = "#0072B2"
GREEN = "#009E73"
ORANGE = "#D55E00"
GREY = "#63696F"
PALE = "#F0F5F7"
MUTED = "#455E6A"
GRID = "#D9E3E8"
PINK = "#CC79A7"
OUT = Path('figures')
LOG = Path('logs')
NAMES = ['fig1_lookback_curves', 'fig2_horizon_transfer',
         'fig3_failure_regimes', 'fig4_decisions_ablation']
KEY = dict(Bstar=(BLUE,'s'), M2=(GREEN,'o'), T6=(GREEN,'o'), B3=(GREY,'s'),
           B6=(BLUE,'^'), A2=(ORANGE,'D'), T3=(BLUE,'^'), T2=(GREY,'s'),
           T1=(ORANGE,'D'), B5=(GREY,'^'), obs=(NAVY,'o'), H2=(NAVY,'o'))
CI = "Whiskers show 95% cluster bootstrap intervals (10,000 draws)."
SB = "n = events, N = session IDs."

def getdf(file, t2=False):
    d = pd.read_csv('results/'+file, dtype={'group': str})
    if 'section' in d:
        d=d[d.section=='quant'].copy()
    if t2:
        d = d.rename(columns={'axis':'panel', 'value':'mean'})
        d['metric'] = d.metric.replace({'brier':'bs'})
    for c in ['mean','lo','hi']:
        d[c]=pd.to_numeric(d[c], errors='coerce')
    return d

def get(d, panel, group, model, metric='bs'):
    x = d.loc[(d.panel == panel) & (d.group == str(group)) &
              (d.model == model) & (d.metric == metric)]
    if len(x) > 1:
        raise ValueError(('Ambiguous summary', panel, group, model, metric))
    if x.empty:
        return dict(mean=np.nan, lo=np.nan, hi=np.nan, n=0, N=0)
    r = x.iloc[0].to_dict()
    if np.isfinite(r['lo']) and r['lo'] > r['hi']:
        raise ValueError(('Inverted interval', panel, group, model, metric))
    return r

def new(w,h):
    f=plt.figure(figsize=(w,h),dpi=150,facecolor='white')
    f.wh=(w,h)
    return f

def axes(f,x,y,w,h):
    W,H=f.wh
    return f.add_axes([x/W, 1-(y+h)/H, w/W, h/H])

def text(f,x,y,s,size=11.5,color=NAVY,align='left',weight='normal',**kw):
    w,h=f.wh
    return f.text(x/w,1-y/h,s,fontsize=size,color=color,weight=weight,
                  va='center',ha=align,**kw)

def rule(f,x,y,w,color=GRID,lw=1.):
    W,H=f.wh
    f.add_artist(Line2D([x/W,(x+w)/W],[1-y/H,1-y/H],color=color,lw=lw,
                        transform=f.transFigure,zorder=0))

def panel(f,x,y,s,fs=14):
    text(f,x,y,s,size=fs,weight='bold')

def note(f,y,s):
    text(f,.22,y,s,11.5,MUTED)

def style(a,grid='y',nticks=5,size=11.5):
    if grid:
        a.grid(axis=grid,color=GRID,lw=.75)
        target=a.xaxis if grid=='x' else a.yaxis
        lo,hi=sorted(target.get_view_interval())
        ticks=ticker.MaxNLocator(nbins=nticks,min_n_ticks=3).tick_values(lo,hi)
        target.set_major_locator(ticker.FixedLocator([x for x in ticks if lo<=x<=hi]))
    for tick in a.get_xticklabels()+a.get_yticklabels():
        tick.set_fontsize(size)
        tick.set_fontweight('bold')

def legend(f,y,models,cols=None,x=.5,fs=11.5):
    handles=[Line2D([0],[0],marker=KEY[k][1],lw=1.7,ms=6,
                    color=KEY[k][0],mec="white",mew=.55,label=s)
             for k,s in models]
    f.legend(handles=handles,loc='center',ncol=cols or len(models),
             bbox_to_anchor=(x,1-y/f.wh[1]),borderaxespad=0,
             prop={'weight':'bold','size':fs},handlelength=1.7,
             handletextpad=.42,columnspacing=1.6)

def density(r):
    return f"n = {int(r['n']):,}    N = {int(r['N']):,}"

def fmt(v,k=3,sign=False):
    if v is None or not np.isfinite(v): return '—'
    return (f"{v:+.{k}f}" if sign else f"{v:.{k}f}").replace('-','−')

def limits(rows, minimum_span=.01, floor=None, ceiling=None, pad=.1):
    vals=[r[v] for r in rows for v in ['lo','hi','mean'] if np.isfinite(r[v])]
    if not vals: return 0.,1.
    lo=min(vals);hi=max(vals)
    if hi-lo<minimum_span:
        mid=(lo+hi)/2
        lo=mid-minimum_span/2
        hi=mid+minimum_span/2
    dx=(hi-lo)*pad
    return max(lo-dx,floor if floor is not None else -np.inf), min(hi+dx,ceiling if ceiling is not None else np.inf)

def dots(a, xs, rows, model, horizontal=False, connect=False, ms=5.5, lw=1.0, c=None):
    """Render bootstrap percentiles as received, including non-centred intervals."""
    col,marker=KEY[model]; col = c or col
    p,l,u = (np.array([r[k] for r in rows],dtype=float) for k in ['mean','lo','hi'])
    xs=np.array(xs)
    ok=np.isfinite(l+u+p)
    if horizontal:
        a.hlines(xs[ok],l[ok],u[ok],color=col,lw=lw,zorder=2)
        x,y=p,xs
        xx,yy=np.r_[l[ok],u[ok]],np.tile(xs[ok],2)
    else:
        a.vlines(xs[ok],l[ok],u[ok],color=col,lw=lw,zorder=2)
        x,y=xs,p
        xx,yy=np.tile(xs[ok],2),np.r_[l[ok],u[ok]]
    a.plot(xx,yy,marker='|' if horizontal else '_',ls='none',
           ms=4, mew=lw, color=col,zorder=2)
    a.plot(x,y,marker=marker,ms=ms,mec="white",mew=.65,color=col,
           lw=1.65,ls='-' if connect else 'none',zorder=3)

def fig1(s,t):
    f=new(14.4,5.5)
    legend(f,.69,[('B3','Fixed window'),('B6','EWMA'),
                   ('A2','Pooled / all past'),('M2','Dual timescale')])
    references=pd.concat([getdf('t2_'+name+'.csv',True) for name in ('XES3G5M','MOOCRadar')])
    for i,(name,d,models) in enumerate([
            ('(a)  StudentBench Quant',s,['B3','B6','A2','M2']),
            ('(b)  XES3G5M',t[t.dataset=='XES3G5M'],['T2','T3','T1','T6']),
            ('(c)  MOOCRadar',t[t.dataset=='MOOCRadar'],['T2','T3','T1','T6'])]):
        left=.22+i*4.78
        windows=['1','3','5','15','50','ALL'] if i else ['1','2','3','5','10','ALL']
        pts={m:[get(d,'window',g,m) for g in windows] for m in models}
        base=pts[models[0]][-1]
        panel(f,left,.27,name)
        text(f,left+4.37,.27,density(base),10.5,MUTED,align='right')
        a=axes(f,left+.58,1.02,3.86,2.29)
        if i:
            ref=references[(references['mode']=='primary')&(references.dataset==d.dataset.iloc[0])]
            chosen=get(ref,'all','all','T2')
        else: chosen=get(s,'window','ALL','fixedBest')
        if not np.isfinite(chosen['mean']):
            raise ValueError('Missing validation-selected window baseline '+name)
        a.axhline(chosen['mean'],color=NAVY,ls=(0,(4,3)),lw=1.2,zorder=1)
        space=np.arange(len(windows))
        if not any(np.isfinite(r['mean']) for r in pts[models[0]]):
            raise ValueError('Missing fixed-window series '+name)
        for k,m in enumerate(models):
            x=space+(k-1.5)*.14
            rr=pts[m]
            if not all(np.isfinite(r['mean']) and r['n']==base['n'] and r['N']==base['N'] for r in rr):
                raise ValueError('Window sample or fit missing '+name+' '+m)
            if i>0 and k>0:
                assert all(np.isclose(r['mean'],rr[-1]['mean']) for r in rr), m
                a.plot([-.24,x[-1]],[rr[-1]['mean']]*2,color=KEY[m][0],lw=1.7,zorder=2)
                dots(a,x[-1:],rr[-1:],m,ms=5.4,lw=.98)
            else:
                dots(a,x,rr,m,connect=True,ms=5.1,lw=.98)
        a.set_xlim(-.52,5.52)
        a.set_xticks(space,windows[:-1]+['All'])
        a.set_ylim(*limits(sum(pts.values(),[]),.006,floor=0))
        a.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.3f'))
        style(a,nticks=4)
        rule(f,left,3.72,4.42)
        for j,key in enumerate(('n','N','mean')):
            text(f,left+.02,3.88+.205*j,['n ≥ L','N ≥ L','Avg.'][j],10.7,MUTED,weight='bold')
        for j,g in enumerate(windows):
            r=get(d,'window',g,'obs','support')
            x=left+.58+3.86*((j+.52)/6.04)
            for k,key in enumerate(('n','N','mean')):
                value=fmt(r[key],1) if k==2 else f"{int(r[key]):,}"
                text(f,x,3.88+.205*k,value,10.25,MUTED,'center')
    rule(f,.22,4.52,13.96)
    note(f,4.72,"Brier score (lower is better) by maximum history L. The full cohort is scored at each L. Counts below show support for L. Avg. gives the mean effective length.")
    note(f,4.98,"n = events, N = session IDs in (a) and students in (b–c). One block is a submission in (a) or a timestamp in (b–c). All uses the complete available prefix.")
    note(f,5.24,"Dashed lines mark validation-selected windows. In (b–c), only the fixed-window model varies with L. "+CI)
    return f

def fig2(s):
    f=new(14.3,6.17)
    panel(f,.24,.25,"(a)  Observed failure")
    panel(f,5.1,.25,"(b)  Mastery calls at p ≥ 0.80")
    panel(f,10.17,.25,"(c)  Updating after a new attempt")
    stages=['H0','H1a','H1b','H2']
    x=np.array([0,1.38,2.38,3.38])
    rr=[get(s,'horizon',k,'obs','failure') for k in stages]
    a=axes(f,.84,.97,3.83,2.96)
    text(f,.24,.62,'Failure rate averaged across session IDs',11.5,MUTED)
    a.axvline(.69,ls='--',lw=.9,color='#99AFB9')
    dots(a,x,rr,'obs',ms=7.7,lw=1.35)
    a.set_xticks(x,stages)
    a.set_xlim(-.53,3.94)
    a.yaxis.set_major_formatter(ticker.PercentFormatter(1,decimals=0))
    a.set_ylim(*limits(rr,.1,floor=0,ceiling=1,pad=.21))
    style(a,nticks=5)
    for j,r in enumerate(rr):
        xx=.84+3.83*(x[j]+.53)/4.47
        for k,name in enumerate(['n','N']):text(f,xx,4.39+.207*k,f"{r[name]:,.0f}",11.2,MUTED,'center')
        if np.isfinite(r['mean']):
            a.annotate(f"{r['mean']:.1%}",xy=(x[j],r['hi'] if np.isfinite(r['hi']) else r['mean']),
                       ha='center',va='bottom',xytext=(0,5),textcoords='offset points',
                       fontsize=11.3,weight='bold',color=NAVY,bbox=dict(facecolor='white',lw=0,pad=.3))
    text(f,.59,4.39,'n',11.5,MUTED,weight='bold')
    text(f,.59,4.597,'N',11.5,MUTED,weight='bold')
    legend(f,.62,[('Bstar','Selected baseline'),('M2','M2')],x=7.45/14.3)
    for k,(metric,title) in enumerate([('coverage','Share called mastered'),('fmr','Failure among mastery calls')]):
        yy=1.15+1.94*k
        text(f,5.12,yy-.19,title,11.5,weight='bold')
        a=axes(f,5.72,yy,3.91,1.23)
        vals=[]
        for j,m in enumerate(['Bstar','M2']):
            rows=[get(s,'horizon',g,m,metric) for g in stages]
            dots(a,x+(j-.5)*.2,rows,m,ms=6)
            vals+=rows
        a.set_xlim(-.53,3.94)
        a.axvline(.69,ls='--',lw=.9,color='#99AFB9')
        a.set_ylim(*limits(vals,.2,floor=0,ceiling=1,pad=.19))
        a.set_xticks(x,stages)
        a.yaxis.set_major_formatter(ticker.PercentFormatter(1,decimals=0))
        style(a,nticks=3)
    for j,m in enumerate(('Bstar','M2')):
        y=4.645+.195*j
        text(f,5.15,y,'n / N',10.4,KEY[m][0],weight='bold')
        for k,g in enumerate(stages):
            row=get(s,'horizon',g,m,'fmr')
            xx=5.72+3.91*(x[k]+.53)/4.47
            text(f,xx,y,f"{int(row['n'])} / {int(row['N'])}",10.5,KEY[m][0],'center','bold')
    rows=[get(s,'update',g,'M2') for g in ['R','V']]
    delta=get(s,'update','R-V','M2','gain')
    if not rows[0]['n']==rows[1]['n'] or not rows[0]['N']==rows[1]['N']:
        raise ValueError('R and V summaries have incompatible support')
    text(f,10.17,.62,'Paired H2 Brier scores   ·   '+density(rows[0]),11.5,MUTED)
    a=axes(f,10.83,.97,3.1,2.49)
    dots(a,[0,1],rows,'M2',ms=8,lw=1.4,connect=True)
    a.set_xticks([0,1],['At recovery','After H1b'])
    a.set_xlim(-.47,1.47)
    a.set_ylim(*limits(rows,.02,floor=0,ceiling=1,pad=.22))
    a.yaxis.set_major_formatter(ticker.FormatStrFormatter('%.3f'))
    style(a,nticks=4)
    for i,r in enumerate(rows):
        if np.isfinite(r['mean']):
            a.annotate(fmt(r['mean'],4),(i,r['hi'] if np.isfinite(r['hi']) else r['mean']),xytext=(0,6),
                       va='bottom',ha='center',textcoords='offset points',weight='bold',fontsize=11.5)
    rule(f,10.17,3.98,3.86)
    text(f,10.17,4.2,'Paired gain   '+fmt(delta['mean'],4,True),12.5,weight='bold')
    text(f,10.17,4.52,'95% CI   ['+fmt(delta['lo'],4,True)+', '+fmt(delta['hi'],4,True)+']',12,MUTED)
    rule(f,.22,5.04,13.84)
    note(f,5.26,"StudentBench Quant. H0 is the next same-item retry, predicted at the first error. H1a is the next new item after recovery. H1b restricts H1a to no observed aid.")
    note(f,5.56,"H2 is the paired posttest, with skips scored as failures. Cohorts differ between horizons. In (c), positive gain means lower Brier loss after observing H1b.")
    note(f,5.85,SB+"  "+CI+"  (b) uses the subset called mastered. N < 30 is descriptive.")
    return f

def riskrows(df, panel, groups, target='M2'):
    ans=[]
    for g,label in groups:
        b=get(df,panel,g,'Bstar')
        m=get(df,panel,g,target)
        d=get(df,panel,g,target,'gain')
        if b['n'] and m['n']:
            assert (b['n'],b['N']) == (m['n'],m['N']), (panel,g)
            if np.isfinite(d['mean']) and not np.isclose(b['mean']-m['mean'],d['mean'],atol=.00001):
                raise ValueError(f'Contradictory paired gain {panel} {g}')
        ans.append((label,b,m,d))
    return ans

def riskpanel(f,left,top,title,rows,model,span=None):
    """Forest plots align intervals to the corresponding denominator and two Brier scores."""
    panel(f,left,top,title,13.5)
    width = 6.90
    step = .258
    start = top+.62
    rightplot=3.9
    for tx,xx,align in [('Group',0,'left'),('n / N',2.24,'right'),('Base',2.76,'right'),
                        (model,3.34,'right'),('Brier gain vs baseline',5.38,'center')]:
        text(f,left+xx,top+.315,tx,11.1,MUTED,align,'bold')
    rule(f,left,top+.462,width)
    h = step*len(rows)
    a=axes(f,left+rightplot,start-step/2,width-rightplot,h)
    a.set_ylim(len(rows)-.5,-.5)
    a.set_yticks([])
    a.axvline(0,color='#8A97AA',lw=1.2,zorder=1)
    for i,(label,b,m,r) in enumerate(rows):
        y=start+step*i
        text(f,left,y,label,11.6,weight='bold' if label.startswith('G2') else 'normal')
        count=f"{int(m['n']):,} / {int(m['N']):,}"
        text(f,left+2.24,y,count,10.7,MUTED,'right')
        text(f,left+2.76,y,fmt(b['mean']),11.1,BLUE,'right','bold')
        text(f,left+3.34,y,fmt(m['mean']),11.1,'#007D5A','right','bold')
        if not np.isfinite(r['mean']):
            text(f,left+3.64,y,'—',11,MUTED,'center')
        elif 0<r['N']<30:
            text(f,left+3.63,y,'*',11,MUTED,'center')
        if i%2==0:
            a.axhspan(i-.48,i+.48,lw=0,color=PALE,zorder=0)
    if model=='T6':
        for boundary in (6,10):
            rule(f,left,start+(boundary-.5)*step,3.68,color=GRID,lw=.8)
            a.axhline(boundary-.5,color=GRID,lw=.8,zorder=1)
    dd = [r[-1] for r in rows]
    dots(a,np.arange(len(rows)),dd,model,horizontal=True,ms=5.7,lw=1.2)
    if span is None:
        span=limits(dd+[dict(lo=0,hi=0,mean=0)],.0015)
    a.set_xlim(*span)
    dec = max(2,min(5,2-int(np.ceil(np.log10(span[1]-span[0])))))
    a.xaxis.set_major_formatter(ticker.FormatStrFormatter('%.'+str(dec)+'f'))
    style(a,'x',nticks=4,size=10.8)
    return start+h+.27

def fig3(s,t):
    f=new(14.7,10.45)
    groups=[('G0','G0   No tutor'),('G1','G1   Tutor'),
            ('G2','G2   ≥3 tries'),('G3','G3   Cue'),('GX','GX   Unclear')]
    va=[('stable','Stable'),('moderate','Moderate'),('volatile','Volatile'),('short','<3 blocks')]
    lcol=.22; rcol=7.57
    riskpanel(f,lcol,.26,'(a)  Quant posttest by assistance',riskrows(s,'regime',groups),'M2')
    riskpanel(f,rcol,.26,'(b)  Quant posttest by help variation',riskrows(s,'volatility',va),'M2')
    rule(f,lcol,2.49,14.25,GRID,1.2)
    gg=[('D0','<10 min'),('D1','10–60 min'),('D2','1–6 h'),('D3','6–24 h'),('D4','1–7 days'),('D5','≥7 days')]
    vv=[('low','Low flips'),('medium','Mid flips'),('high','High flips'),('short','<5 blocks')]
    ss=[('success','≥3 correct'),('failure','≥3 wrong'),('break','After break'),('other','Other streak')]
    for i,(left,name) in enumerate([(lcol,'XES3G5M'),(rcol,'MOOCRadar')]):
        d=t[t.dataset==name]
        rows=riskrows(d,'gap',gg,'T6')+riskrows(d,'volatility',vv,'T6')+riskrows(d,'streak',ss,'T6')
        riskpanel(f,left,2.76,['(c)  ','(d)  '][i]+name+' by gap, flips and streaks',rows,'T6')
    rule(f,lcol,7.33,14.25,GRID,1.2)
    panel(f,lcol,7.61,'(e)  XES Gold terminal errors only',13.5)
    text(f,lcol,7.95,'Share assigned ≥80% chance of success',11.5,MUTED)
    text(f,lcol,8.22,'by T6, conditional on a known error.',11.5,MUTED)
    ds=t[(t.dataset=='XES3G5M') & (t.panel=='diagnosis')]
    for k,(g,label) in enumerate([('RF','Recall'),('CG','Concept'),('PE','Procedure'),('TD','Transfer')]):
        r=get(ds,'diagnosis',g,'T6','high_p')
        left=3.85+2.68*k
        text(f,left+1.11,7.61,g+'   '+label,11.7,NAVY,'center','bold')
        text(f,left+1.11,7.87,density(r),10.8,MUTED,'center')
        a=axes(f,left+.1,8.07,2.07,.27)
        a.set_ylim(-.6,.6)
        a.set_yticks([])
        a.set_xlim(0,1)
        a.set_xticks([0,.5,1],['0%','50%','100%'])
        dots(a,[0],[r],'T6',horizontal=True,ms=6,lw=1.5)
        style(a,None,size=10.5)
    rule(f,.22,8.76,14.25)
    note(f,9.01,'Base is the validation-selected comparator. Positive gain means lower Brier loss for M2 or T6. Axes differ by panel. '+CI)
    note(f,9.31,'n = events, N = session IDs in (a–b) and students in (c–e). * N < 30 is descriptive only. G0 and G1 require exactly two attempts with no detected answer cue.')
    note(f,9.61,'G2 excludes explicit cues. G3 indicates a direct cue. Help variation is the mean absolute change in the assistance proxy. Stable = 0, moderate ≤0.5 and volatile >0.5.')
    note(f,9.91,'In (c–d), elapsed time refers to the preceding timestamp. Flip rates use up to ten blocks. Low ≤0.2, mid ≤0.5 and high >0.5. A break follows at least three consecutive successes.')
    note(f,10.21,'The gap, flip and streak summaries overlap. Each family is a separate breakdown of the same test cohort. A dash means an unavailable estimate.')
    return f

MODELS={
    'B0':'Prevalence','B1':'Ability + difficulty','B2':'Attempts','B3':'Static history',
    'B4':'Boosted trees','B5':'Ledger','B6':'EWMA','B7':'BKT','Bstar':'Selected best',
    'Bstatic':'Selected static','M0':'No aid state','M1':'One timescale','A1':'Shuffled','A2':'Pooled'
}

def fig4(s):
    f=new(14.7,6.37)
    panel(f,.22,.27,'(a)  Paired Brier gain for M2')
    panel(f,5.48,.27,'(b)  Policy transitions')
    panel(f,10.12,.27,'(c)  Failure under matched coverage')
    d=s[s.panel=='ablation']
    rows=[(m,get(s,'ablation',m,'M2','gain')) for m in MODELS if m in set(d.group)]
    if not rows:
        raise ValueError('Missing paired Brier differences')
    text(f,.22,.62,density(rows[0][1]),11.5,MUTED)
    a=axes(f,2.04,.98,3.04,3.58)
    a.set_ylim(len(rows)-.5,-.5)
    a.set_yticks(np.arange(len(rows)),[m+'   '+MODELS[m] if m not in ('Bstar','Bstatic') else MODELS[m]
                                      for m,r in rows])
    for j,(m,r) in enumerate(rows):
        color=(GREEN if m in ('M0','M1') else ORANGE if m in ('A1','A2') else BLUE)
        if j%2==0: a.axhspan(j-.49,j+.49,color=PALE,lw=0,zorder=0)
        dots(a,[j],[r],'M2',horizontal=True,ms=6.4,lw=1.4,c=color)
    a.axvline(0,c='#8192A0',lw=1.2,zorder=1)
    a.axvline(.01,c='#536879',lw=1.1,ls=(0,(3,3)),zorder=1)
    a.set_xlim(*limits([r for m,r in rows]+[dict(lo=0,hi=.01,mean=0)],.01))
    a.set_xlabel('Comparator minus M2')
    a.xaxis.set_major_formatter(ticker.FormatStrFormatter('%.3f'))
    style(a,'x',nticks=4,size=10.9)
    mat={(i,j):get(s,'matrix',f'{i}-{j}','M2','freq') for i in range(3) for j in range(3)}
    if not any(np.isfinite(r['mean']) for r in mat.values()):
        mr=s[s.panel=='matrix']
        if not mr.empty:
            mat={(i,j):get(s,'matrix',f'{i}-{j}',mr.iloc[0].model,'freq') for i in range(3) for j in range(3)}
    shares=np.array([r['mean'] for r in mat.values()]).reshape(3,3)
    assert np.isclose(shares.sum(),1,atol=.00002), shares
    text(f,5.48,.62,'Selected baseline to M2   ·   '+density(mat[0,0]),11.5,MUTED)
    a=axes(f,6.47,.98,3.17,3.58)
    colors=mpl.colors.LinearSegmentedColormap.from_list("matrix",["#F2F6F8","#C4E1ED",BLUE,"#004970"])
    a.imshow(shares,aspect='auto',vmin=0,vmax=shares.max(),cmap=colors)
    for (i,j),r in mat.items():
        val=r['mean']
        tone='white' if val/shares.max()>.62 else NAVY
        a.text(j,i-.19,f"{int(round(val*r['n'])):,}",ha='center',va='center',size=14,color=tone,weight='bold')
        a.text(j,i+.025,f'{val:.1%}',ha='center',va='center',size=11.6,color=tone,weight='bold')
        if np.isfinite(r['lo']):
            a.text(j,i+.22,f"[{r['lo']*100:.1f}, {r['hi']*100:.1f}]",ha='center',va='center',size=10.4,color=tone)
    for v in [.5,1.5]:
        a.axhline(v,lw=2,color='white')
        a.axvline(v,lw=2,color='white')
    labels=['Escalate','Probe','Fade']
    a.set_xticks(range(3),labels)
    a.set_yticks(range(3),labels)
    a.set_xlabel('M2 action')
    style(a,None,size=11)
    legend(f,.75,[('Bstar','Selected best'),('B5','Ledger'),('A2','Pooled'),('M2','M2')],2,x=12.22/14.7,fs=10.9)
    a=axes(f,10.78,1.15,3.58,3.41)
    dd=s[s.panel=='fade'].copy()
    vals=[]
    for j,m in enumerate(['Bstar','B5','A2','M2']):
        gg=sorted(dd[dd.model==m].group.unique(),key=float)
        x=np.array(list(map(float,gg)))
        rr=[get(s,'fade',g,m,'risk') for g in gg]
        vals+=rr
        dots(a,x+(j-1.5)*.015,rr,m,connect=True,ms=5.1,lw=.83)
    if not vals: raise ValueError('Missing risk–coverage estimates')
    a.set_xlim(.05,1.05)
    a.set_ylim(*limits(vals,.1,floor=0,ceiling=1))
    a.set_xticks([.2,.4,.6,.8,1.])
    a.set_xlabel('Share receiving less help')
    a.xaxis.set_major_formatter(ticker.PercentFormatter(1,decimals=0))
    a.yaxis.set_major_formatter(ticker.PercentFormatter(1,decimals=0))
    style(a,nticks=5,size=10.9)
    rule(f,.22,5.28,14.24)
    note(f,5.52,"StudentBench Quant posttest. "+SB+"  "+CI+"  In (a), the dashed line marks the 0.010 target vs the selected best model.")
    note(f,5.82,"In (b), rows give the baseline action. Cells show event counts, shares of all events and 95% intervals in percent. Escalate below 0.50, probe below 0.80 and fade otherwise.")
    note(f,6.12,"In (c), failure is measured among the highest-ranked predictions at each coverage level. Points are offset for readability. These are policy simulations on logged outcomes.")
    return f

def check(f):
    """Measure visible text in the final 300 dpi coordinate system."""
    f.set_dpi(300)
    f.canvas.draw()
    renderer=f.canvas.get_renderer()
    labels=[]
    for t in f.findobj(match=Text):
        if not t.get_visible() or not t.get_text().strip(): continue
        b=t.get_window_extent(renderer=renderer)
        if b.width<1 or b.height<1: continue
        labels.append((t.get_text(),b))
    out,overlaps=[],[]
    for lab,b in labels:
        if not f.bbox.contains(*b.min) or not f.bbox.contains(*b.max):
            out.append(lab)
    for ((la,b1),(lb,b2)) in itertools.combinations(labels,2):
        dx=min(b1.x1,b2.x1)-max(b1.x0,b2.x0)
        dy=min(b1.y1,b2.y1)-max(b1.y0,b2.y0)
        if dx>.01 and dy>.01:
            overlaps.append([la,lb,round(dx,2),round(dy,2)])
    return dict(text_count=len(labels),overlaps=overlaps,clipped=out)

def render(i,s,t):
    fname=OUT/NAMES[i-1]
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        f={1:fig1,2:fig2,3:fig3,4:fig4}[i](*([s,t] if i in (1,3) else [s]))
        qa=check(f)
        for ext,md in [('png',{}),('svg',{'Date':None}),('pdf',{'CreationDate':None,'ModDate':None})]:
            f.savefig(fname.with_suffix('.'+ext),dpi=300,facecolor='white',metadata=md)
        plt.close(f)
        with Image.open(fname.with_suffix('.png')) as png:
            qa.update(dimensions_px=png.size,dpi=png.info['dpi'],font=FONT)
            assert abs(png.info['dpi'][0]-300)<.1
        assert ET.parse(fname.with_suffix('.svg')).getroot().tag.endswith('svg')
        pdf=fname.with_suffix('.pdf').read_bytes()
        assert pdf.startswith(b'%PDF-') and pdf.rstrip().endswith(b'%%EOF')
        data_sources=['plot1.csv']
        if i in (1,3):
            data_sources.append('t2_figure.csv')
        if i==1:
            data_sources.extend(('t2_XES3G5M.csv','t2_MOOCRadar.csv'))
        qa['input_sha256']={file:hashlib.sha256((Path('results')/file).read_bytes()).hexdigest()
                            for file in data_sources}
        qa['warnings']=list(dict.fromkeys(str(w.message) for w in seen))
    (LOG/(fname.name.replace('fig','figures',1)+'_qa.json')).write_text(json.dumps(qa,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print(fname, qa, flush=True)
    return not (qa['overlaps'] or qa['clipped'] or qa['warnings'])

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--which',nargs='+',type=int,choices=range(1,5),default=[1,2,3,4])
    args=parser.parse_args()
    s=getdf('plot1.csv')
    t=getdf('t2_figure.csv',True) if any(i in (1,3) for i in args.which) else None
    ok=[render(i,s,t) for i in args.which]
    if not all(ok):
        raise SystemExit('Figure validation failed. Inspect logs/figures*_qa.json.')

if __name__ == '__main__':
    main()
