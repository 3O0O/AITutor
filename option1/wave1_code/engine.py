"""One-device greedy BF16 engine. Each call has a precommitted batch, padding width and cap."""
from common import *
import time, sys, math
import torch, transformers
from transformers import AutoTokenizer, AutoModelForCausalLM, GenerationConfig, LogitsProcessor, StoppingCriteria

def sync():
    torch.cuda.synchronize()
    return time.perf_counter()

def tokenizer(model):
    t=AutoTokenizer.from_pretrained(ROOT/'models'/model,local_files_only=True,padding_side='left')
    assert t.pad_token_id==151643 and t.eos_token_id==151645
    return t

def encode(t,m):
    return t.apply_chat_template(m,add_generation_prompt=True,tokenize=True)

def make_batch(t,prompts,width):
    ids=[encode(t,x) for x in prompts]
    lengths=[len(x) for x in ids]
    assert max(lengths)<=width and min(lengths)>0,(width,lengths)
    batch=t.pad([dict(input_ids=x) for x in ids],padding='max_length',max_length=width,return_tensors='pt')
    assert tuple(batch.input_ids.shape)==(len(ids),width)
    for i,row in enumerate(ids):
        assert batch.input_ids[i,-len(row):].tolist()==row
        assert batch.attention_mask[i].tolist()==[0]*(width-len(row))+[1]*len(row)
    return batch,lengths

class Grammar(LogitsProcessor):
    """FSM over concatenated slot tries. No condition on correctness between slots."""
    def __init__(self,t,schemas,cap):
        self.state=[]
        cache={}
        for schema in schemas:
            nxt={151645:None}
            length=1
            for i,words in reversed(list(enumerate(schema))):
                top={}
                maximum=0
                for word in words:
                    piece=(' ' if i else '')+word
                    if piece not in cache:
                        cache[piece]=t.encode(piece,add_special_tokens=False)
                        assert t.decode(cache[piece])==piece
                    tokens=cache[piece]
                    maximum=max(maximum,len(tokens))
                    assert tokens and not set(tokens)&{151643,151645}
                    node=top
                    for token in tokens[:-1]:
                        node=node.setdefault(token,{})
                        assert node is not nxt
                    assert tokens[-1] not in node or node[tokens[-1]] is nxt,words
                    node[tokens[-1]]=nxt
                nxt=top
                length+=maximum
            assert length<=cap,(length,cap)
            self.state.append(nxt)
        self.first=True
    def __call__(self,input_ids,scores):
        if not self.first:
            for i,tok in enumerate(input_ids[:,-1].tolist()):
                if self.state[i] is not None:
                    self.state[i]=self.state[i][tok]
        self.first=False
        row=[];col=[]
        for i,node in enumerate(self.state):
            good=list(node) if node else [151645]
            row.extend([i]*len(good)); col.extend(good)
        r=torch.tensor(row,device=scores.device)
        c=torch.tensor(col,device=scores.device)
        result=torch.full_like(scores,-float('inf'))
        result[r,c]=scores[r,c]
        return result

class Guard(StoppingCriteria):
    def __init__(self,deadline,t,width,line):
        self.deadline=deadline; self.width=width; self.t=t; self.line=line
        self.stopped=False
    def __call__(self,input_ids,scores,**kwargs):
        if self.deadline and sync()>=self.deadline:
            self.stopped=True
            return torch.ones(len(input_ids),device=input_ids.device,dtype=torch.bool)
        if self.line:
            return torch.tensor(['\n' in self.t.decode([x]) for x in input_ids[:,-1].tolist()],device=input_ids.device)
        return torch.zeros(len(input_ids),device=input_ids.device,dtype=torch.bool)

class Budget(Exception): pass

class Engine:
    def __init__(self,name,ledger):
        assert transformers.__version__=='4.51.3' and torch.cuda.device_count()==1
        self.name=name;self.ledger=ledger
        start=sync()
        self.t=tokenizer(name)
        self.model=AutoModelForCausalLM.from_pretrained(ROOT/'models'/name,local_files_only=True,
            torch_dtype=torch.bfloat16,attn_implementation='sdpa').eval().to('cuda:0')
        assert self.model.dtype==torch.bfloat16
        self.load=sync()-start
        print('LOADED',name,self.load,flush=True)
    @torch.inference_mode()
    def gen(self,tag,prompts,width,cap,grammar=None,line=False,budget=None):
        check_running()
        assert 0<len(prompts)<=16 and width+cap<=self.model.config.max_position_embeddings
        if budget is not None and budget<2.0: raise Budget
        batch,lengths=make_batch(self.t,prompts,width)
        p=[Grammar(self.t,grammar,cap)] if grammar else []
        cfg=GenerationConfig(do_sample=False,num_beams=1,use_cache=True,max_new_tokens=cap,
                             pad_token_id=151643,eos_token_id=[151645,151643],bos_token_id=151643)
        torch.cuda.reset_peak_memory_stats()
        start=sync()
        guard=Guard(start+budget-1.5 if budget is not None else None,self.t,width,line)
        out=self.model.generate(
            **batch.to('cuda:0'),generation_config=cfg,logits_processor=p,stopping_criteria=[guard])
        elapsed=sync()-start
        peak=torch.cuda.max_memory_allocated()/2**20
        reserved=torch.cuda.max_memory_reserved()/2**20
        free,total=torch.cuda.mem_get_info()
        assert total/2**20-reserved>=4096 and free>=4096*2**20
        token_seqs=out[:,width:].tolist()
        result=[]
        for toks in token_seqs:
            end=next((j for j,x in enumerate(toks) if x in (151645,151643)),len(toks))
            txt=self.t.decode(toks[:end],skip_special_tokens=False,clean_up_tokenization_spaces=False)
            done=end<len(toks) or (line and '\n' in txt)
            if line: txt=txt.split('\n',1)[0]
            result.append(dict(text=txt,complete=done,tokens=end,token_hash=digest(toks[:end])))
        entry=dict(tag=tag,model=self.name,n=len(prompts),width=width,cap=cap,inputs=lengths,
                  seconds=elapsed,allocated_peak_mib=peak,reserved_peak_mib=reserved,free_mib=free/2**20,
                  prompt_sha=digest(prompts),tokens=[x['tokens'] for x in result],
                  completed=sum(x['complete'] for x in result),cutoff=guard.stopped)
        self.ledger.append(entry)
        with (OUT/'operations.jsonl').open('a') as fp:print(wire(entry),file=fp)
        if guard.stopped:raise Budget
        return result

def canary(eng,width):
    # Two equal-layout replays and one independently padded replay of a held-out control.
    fixed=[chat('Give the single word requested.','Repeat the word '+word+' exactly.')
           for word in ['north','pear','green','mint']*4]
    a,b,c=[eng.gen('canary',fixed,w,8) for w in (128,128,192)]
    assert a==b==c and all(r['text'] for r in a)
    assert all(a[i]==a[i%4] for i in range(16))
    # Exercise the actual grammar under an unscored worst prefill width.
    sentinel=chat('Classify whether a word is green. Answer A yes or B no.', 'mint')
    rows=eng.gen('canary',[sentinel]*16,width,4,grammar=[[['A','B']] for _ in fixed])
    assert all(r['complete'] and r['text'] in ('A','B') for r in rows)
    assert all(r==rows[0] for r in rows)
    return dict(replay=True,padding=True,n=16,widths=[128,128,192,width],sha256=digest(a),
                grammar=True,peak_mib=max(x['allocated_peak_mib'] for x in eng.ledger[-4:]))

