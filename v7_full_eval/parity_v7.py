"""Compare legacy HTTP tokenization against the in-process template on both hosts."""
import asyncio, json, sys
from engine_v7 import Engine
from render_prompts_v7 import ROOT, cases
from protocol_v7 import QWEN, EDU, LLAMA

async def parity(host):
    from serve_v7 import MODELS
    paths = {v[0]:v[1] for k,v in MODELS.items() if (k=='edu')==bool(host)}
    endpoints={m:f'http://localhost:{port}' for m,port in paths.items()}
    path=ROOT/'private/reports'/f'token_ids_{host}.jsonl'
    checked=set()
    async with Engine(ROOT/'runs/dev/parity',endpoints) as e:
        with path.open('w') as out:
            for c in cases(True):
                for model in paths:
                    if (model==LLAMA)!=(c['role'] in ('student','post_test')) or (model==EDU and c['role']!='draft'):
                        continue
                    key=(model,json.dumps(c['messages']),c['thinking'])
                    if key in checked:
                        continue
                    checked.add(key)
                    r=await e.parity(model,c['messages'],c['thinking'])
                    print(json.dumps(dict(role=c['role'],variant=c['variant'],**r)),file=out)
                    if not r['equal'] or len(r['local_ids'])+c['max_tokens']>r['max_model_len']:
                        raise ValueError((model,c['role'],str(r)[:500]))
    print('Exact template ID matches',len(checked))

if __name__=='__main__':
    asyncio.run(parity(int(sys.argv[1])))
