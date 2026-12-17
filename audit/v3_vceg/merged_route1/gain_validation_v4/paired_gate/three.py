"""Intersect complete-block permutations with the selection event."""
from pathlib import Path
from collections import Counter
from itertools import permutations
from math import exp,fsum
import sys, json, csv
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/'replication')]
from replay import data
import gain as g
import joint


def convolve(tallies):
    base=0
    w=[1]
    for c in tallies:
        g.require(c and all(type(x) is int and type(m) is int and m>0 for x,m in c.items()),'bad weights')
        lo=min(c)
        base+=lo
        v=[0]*(len(w)+max(c)-lo)
        for x,m in c.items():
            for i,k in enumerate(w):
                v[i+x-lo]+=k*m
        w=v
    return base,w


def blocks(records,cap,stat):
    tallies=[]
    for r in records:
        tallies.append(Counter(stat(a,b) for s,a,b in permutations(r) if s<=cap))
    return convolve(tallies)


def high(law,c):
    base,w=law
    return sum(w[max(0,c-base):])/sum(w)


def critical(law):
    lo,w=law
    return lo+joint.cutoff(w)


def simple(rows):
    v=g.audit(rows,cap=16)
    return dict(items=len(rows),informative=v['informative'],
                split=v['tests']['answer']['false_rejection'],
                whole=v['tests']['pair']['false_rejection'])


def triple(rows,n=16,cap=12):
    chosen=[(uid,s,a,b) for uid,s,a,b in rows if s<=cap]
    g.require(chosen and len({r[0] for r in rows})==len(rows) and
              all(type(t) is int and 0<=t<=n for row in rows for t in row[1:]),'invalid rows')
    selected=[row[1:] for row in chosen]
    position=(0,joint.convolve([sum(r) for r in selected],n,cap))
    B=blocks(selected,cap,lambda a,b:b)
    D=blocks(selected,cap,lambda a,b:b-a)
    base,w=D
    g.require(w==w[::-1] and len(w)-1==-2*base,'B-A not symmetric')
    p=[]
    for theta in (0.,.025,.05,.1):
        m=sum(w)
        wt=[(k/m)*exp(theta*(i+base)) for i,k in enumerate(w)]
        p.append(dict(theta=theta,excess_pp=100*fsum(c*(i+base) for i,c in enumerate(wt))/fsum(wt)/n/len(selected),
                      power=fsum(wt[critical(D)-base:])/fsum(wt)))
    return dict(accepted=len(selected),B_split=high(B,critical(position)),B_whole=high(B,critical(B)),
                split_threshold=critical(position),whole_threshold=critical(B),
                D_whole=high(D,critical(D)),D_threshold=critical(D),positive_control=p,
                fixed_S=simple([(uid,a,b) for uid,s,a,b in chosen]) if n==16 else None)


def run():
    panels=data()
    with (HERE.parent/'archive/input/counts.csv').open() as stream:
        r={rec['id']:rec for rec in csv.DictReader(stream)}
    sets={'N_TR_C':[(u,x,int(r[u]['TR_transfer']),y) for u,x,y in panels['N_C']],
          'N_F_G':[(u,x,int(r[u]['316_F']),int(r[u]['316_G'])) for u,x,_ in panels['316']]}
    out={}
    for k,items in sets.items():
        out[k]={}
        for j,s in enumerate(k.split('_')):
            ordered=[(u,*v[j:],*v[:j]) for u,*v in items]
            out[k][s]=triple(ordered)
    out['cold']={k:simple([(u,x,y) for u,x,y in panels[k] if int(r[u]['cold_transfer'])<=12])
                 for k in ('N_TR','N_C')}
    return out


if __name__=='__main__':
    result=run()
    path=HERE/'three.json'
    if sys.argv[1:]==['--record']:
        with path.open('x') as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write('\n')
    else:
        g.require(result==json.loads(path.read_text()),'three-block mismatch')
    for panel,rows in result.items():
        for k,v in rows.items():
            print(panel,k,{a:b for a,b in v.items() if a!='positive_control'})
