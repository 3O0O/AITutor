"""Prefix-safe grammar. A word may end here AND have a longer continuation."""
class Grammar:
    def __init__(self,t,schemas,cap):
        self.states=[]
        cache={}
        for schema in schemas:
            tries=[]
            limit=1
            for i,words in enumerate(schema):
                root={}; longest=0
                for word in words:
                    piece=(' ' if i else '')+word
                    if piece not in cache:
                        cache[piece]=t.encode(piece,add_special_tokens=False)
                        assert t.decode(cache[piece])==piece
                    tokens=cache[piece]
                    assert tokens and 151645 not in tokens and 151643 not in tokens
                    longest=max(longest,len(tokens))
                    node=root
                    for tok in tokens:node=node.setdefault(tok,{})
                    node[None]=True
                assert root
                tries.append(root)
                limit+=longest
            assert limit<=cap,(limit,cap)
            tries.append({151645:{}})
            self.states.append([tries,[(0,tries[0])]])
        self.first=True

    def allowed(self,i):
        tries,states=self.states[i]
        return sorted({tok for _,node in states for tok in node if tok is not None}) if states else [151645]

    def advance(self,i,tok):
        tries,states=self.states[i]
        if not states:return
        assert tok in self.allowed(i)
        out={}
        for j,node in states:
            if tok not in node:continue
            child=node[tok]
            if None in child:
                out[j+1,id(tries[j+1])]=(j+1,tries[j+1])
            if len(child)>int(None in child):out[j,id(child)]=(j,child)
        self.states[i][1]=list(out.values())

    def __call__(self,input_ids,scores):
        import torch
        if not self.first:
            for i,x in enumerate(input_ids[:,-1].tolist()):self.advance(i,x)
        self.first=False
        rows=[];cols=[]
        for i in range(len(self.states)):
            legal=self.allowed(i)
            rows.extend([i]*len(legal));cols.extend(legal)
        r=torch.tensor(rows,device=scores.device);c=torch.tensor(cols,device=scores.device)
        out=torch.full_like(scores,-float('inf'))
        out[r,c]=scores[r,c]
        return out

def check_prefix(t):
    checks=0
    for punct in ('','.'):
        for e in ['E1','E10','E11','E12']:
            slots=[['Keep'],[x+punct for x in ['E1','E10','E11','E12']],['X']]
            g=Grammar(t,[slots],32)
            for word in ('Keep',' '+e+punct,' X'):
                for tok in t.encode(word,add_special_tokens=False):
                    assert tok in g.allowed(0)
                    g.advance(0,tok)
            assert g.allowed(0)==[151645]
            g.advance(0,151645)
            checks+=1
    return checks
