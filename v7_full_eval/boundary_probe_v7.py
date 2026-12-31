"""Paired diagnostic of a real public-channel failure. Never inject the probes into a trajectory."""
import asyncio
import json
from engine_v7 import Engine
from eye_v7 import ROOT,QWEN,ENDPOINTS,save
from inspect_eye_v7 import read

async def main():
    physical,_,_=read()
    r=next(x for x in physical.values() if x['policy']=='Native' and x['turn']==2 and
           x['role']=='draft')
    x=r['payload']
    assert x['model']==QWEN and x['max_tokens']==10240 and x.get('thinking_token_budget') in (None,640)
    path=ROOT/'runs/dev/diagnostic'
    async with Engine(path,{QWEN:ENDPOINTS[QWEN]},return_token_ids=True) as eng:
        async def check(budget):
            # Same seed function, role and sampling slot. Distinct accounting IDs.
            call=eng.bind(policy='diagnostic-'+str(budget),family=r['family'],history=[],
                          turn=r['turn'],track=r['track'],tutor=QWEN)
            try:
                ans=await call('draft',x['messages'],slot=r['slot'],temperature=x['temperature'],
                               top_k=x['top_k'],top_p=x['top_p'],thinking=True,budget=budget)
                assert ans.seed==x['seed']
                return dict(key=ans.key,chars=len(ans),budget=budget)
            except RuntimeError as exc:
                return dict(error=str(exc),budget=budget)
        out=await asyncio.gather(check(640),check(None))
        save(path/'summary.json',dict(source=r['key'],out=out,accounting=eng.summary()))
    print(out)

if __name__=='__main__':
    asyncio.run(main())
