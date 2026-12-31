"""Record a non-generating health and configuration check of this project's servers."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
from hashlib import sha256
import asyncio
import json
from pathlib import Path
import re
import shutil
from serve_v7 import SERVICES, MODELS, ROOT, identity, request
from telemetry_v7 import metrics,gpu_sample
from eye_v7 import environment,save

HERE=ROOT/'v7_full_eval'
def receipt(role):
    cfg=json.loads((SERVICES/(role+'.json')).read_text())
    assert identity(cfg['pid'])==cfg['birth']
    model,port=MODELS[role]
    rawcmd=Path(f"/proc/{cfg['pid']}/cmdline").read_bytes().decode().strip('\0').split('\0')
    cmd=cfg['cmd']
    assert rawcmd[-len(cmd):]==cmd and cmd[cmd.index('--host')+1] in ('localhost',__import__('socket').gethostbyname('localhost'))
    for flag in ['--enable-prefix-caching','--enable-chunked-prefill','--enable-prompt-tokens-details']:
        assert flag in cmd
    request(port,'health')
    models=json.loads(request(port,'v1/models'))['data']
    assert len(models)==1 and models[0]['id']==model and models[0]['max_model_len']==cfg['context']
    prom=request(port,'metrics')
    stats=metrics(prom)
    assert stats['num_requests_running']==stats['num_requests_waiting']==0
    cache=next(line for line in prom.splitlines() if line.startswith('vllm:cache_config_info{'))
    settings=dict(re.findall(r'(\w+)="([^"]*)"',cache))
    assert settings['enable_prefix_caching']=='True'
    log=Path(cfg['log']).read_text(errors='replace')
    # The 8B server may omit the scheduler banner. Verify the live engine's
    # resolved config on every model rather than relying on CLI defaults.
    engine=next(line for line in log.splitlines() if 'Initializing a V1 LLM engine' in line)
    enable=re.search(r'enable_prefix_caching=True, enable_chunked_prefill=True',engine)
    if not enable:
        raise RuntimeError(f'Engine did not confirm both cache and chunked prefill for {model}')
    enable=enable.group(0)
    directory=ROOT.parent/'models'/model
    check={f:sha256((directory/f).read_bytes()).hexdigest() for f in (
        'config.json','model.safetensors.index.json','tokenizer_config.json','tokenizer.json','chat_template.jinja')
        if (directory/f).is_file()}
    return dict(service=cfg,model=model,health=200,port=port,running=0,waiting=0,chunked_prefill=enable,
                cache=settings,checkpoint_metadata=check,
                requests=stats.get('request_success_total'),preemptions=stats.get('num_preemptions_total'))

def main(host):
    if not __debug__:
        raise RuntimeError('Enable assertions')
    roles=['edu'] if host else ['qwen','llama']
    services=[receipt(role) for role in roles]
    relay=False
    result=dict(host=host,timestamp_utc=datetime.now(timezone.utc).isoformat(),
                services=services,relay_checked=relay,
                vllm=version('vllm'),transformers=version('transformers'),
                gpu=asyncio.run(gpu_sample(0)),environment=environment())
    report=HERE/'private/reports'
    save(report/f'serving_host{host}.json',result)
    shutil.copyfile(SERVICES/'history.jsonl',report/f'history_host{host}.jsonl')
    for kind in ('sweep','replica','restore'):
        path=HERE/'runs/dev'/(kind+'.log')
        if path.exists():
            shutil.copyfile(path,report/f'{kind}_host{host}.log')
    print(result['timestamp_utc'],[(s['model'],s['service']['pid'],s['service']['seqs'],
                                  s['cache']['kv_cache_size_tokens']) for s in services],
          result['gpu']['mem_mib'],relay)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('host',type=int,choices=[0,1])
    main(ap.parse_args().host)
