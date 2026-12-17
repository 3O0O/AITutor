"""Token-prefix NFA. Terminal states may coexist with longer continuations."""
from functools import lru_cache
@lru_cache(maxsize=30000)
def piece(tok,text):
    a=tok.encode(text,add_special_tokens=False)
    if not a or any(i in (151645,151643) for i in a) or tok.decode(a)!=text:raise ValueError('grammar codec')
    return a

class Grammar:
    def __init__(self,t,schemas,cap):
        self.states=[]
        self.first=True
        self.maximum=0
        for schema in schemas:
            root={151645:{}}
            limit=1
            for i in reversed(range(len(schema))):
                nextroot=root
                root={}
                longest=0
                for word in schema[i]:
                    seq=piece(t,(' ' if i else '')+word)
                    longest=max(longest,len(seq))
                    node=root
                    for tok in seq:node=node.setdefault(tok,{})
                    node[None]=nextroot
                if not root:raise ValueError('empty domain')
                limit+=longest
            if limit>cap:raise ValueError(('grammar limit',limit,cap))
            self.maximum=max(self.maximum,limit)
            self.states.append([root])

    def allowed(self,i):
        return sorted({x for node in self.states[i] for x in node if x is not None}) or [151645]
    def advance(self,i,x):
        if not self.states[i]:return
        branches={}
        if x not in self.allowed(i):raise ValueError('invalid continuation')
        for node in self.states[i]:
            if x in node:
                child=node[x]
                if None in child:branches[id(child[None])]=child[None]
                if len(child)>int(None in child):branches[id(child)]=child
        self.states[i]=list(branches.values())

    def __call__(self,input_ids,scores):
        import torch
        if not self.first:
            for i,x in enumerate(input_ids[:,-1].tolist()):self.advance(i,x)
        self.first=False
        pairs=[(i,x) for i in range(len(self.states)) for x in self.allowed(i)]
        a,b=torch.tensor(pairs,device=scores.device).T
        out=torch.full_like(scores,-float('inf'))
        out[a,b]=scores[a,b]
        return out
def prefixes(tok):
    for suffix in ('','.'):
        opts=['E'+x+suffix for x in ('1','10','11','12')]
        for value in opts:
            g=Grammar(tok,[[['Keep'],opts,['next']]],64)
            for part in ['Keep',' '+value,' next']:
                for token in piece(tok,part):g.advance(0,token)
            assert g.allowed(0)==[151645]
            g.advance(0,151645)
    return 8

