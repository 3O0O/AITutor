"""Prepare a local, pre-inference request manifest from a reviewed eligible pool.
No external dataset, model, network, or completion data are read by this script.
Pool JSONL lines require unique_id and prompt (the fully rendered model input).
Separate config JSON must document versions, settings, and contamination checks.
"""
import sys, json, hashlib, runpy, argparse
from pathlib import Path
rule=runpy.run_path(str(Path(__file__).resolve().parent/'confirm.py'))
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(d):return json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def seal(pool,config,output):
    blob=pool.read_bytes()
    conf=json.loads(config.read_bytes())
    for k in ['dataset_version','model_version','decoder','grader','prompt_version','engine','overlap_audit']:
        if not conf.get(k):raise ValueError('Missing configuration field: '+k)
    conf['seed_plan']='SHA256(secsa-paired-v1,id,arm,draw) first 63 bits'
    conf['pool_file_sha256']=sha(blob)
    prompts={}
    for line in blob.decode('utf-8-sig').splitlines():
        r=json.loads(line);u=r['unique_id'];prompt=r['prompt']
        if u in prompts or not u or u.strip()!=u or '\n' in u or '\r' in u or not prompt.strip():
            raise ValueError('invalid or duplicate entry')
        prompts[u]=prompt
    sel=sorted(prompts,key=rule['h'])[:192]
    if len(sel)!=192:raise ValueError('Too few eligible IDs')
    ids=('\n'.join(sorted(prompts))+'\n').encode()
    frozen=('\n'.join(sel)+'\n').encode()
    req={};seeds=set()
    for u in sel:
        x=dict(prompt_sha256=sha(prompts[u].encode()))
        for arm in 'AB':
            x[arm]=[int(sha(canon(['secsa-paired-v1',u,arm,k]))[:16],16)>>1 for k in range(16)]
            seeds.update(x[arm])
        req[u]=x
    if len(seeds)!=6144:raise ValueError('seed collision')
    doc=dict(configuration=conf,requests=req,pool_sha256=sha(ids),frozen_sha256=sha(frozen))
    out=canon(doc)+b'\n'
    output.mkdir(exist_ok=False,parents=True)
    for f,b in [('eligible.txt',ids),('frozen.txt',frozen),('manifest.json',out)]:
        with (output/f).open('xb') as file:file.write(b)
        (output/f).chmod(0o444)
    return dict(manifest_sha256=sha(out),configuration_sha256=sha(canon(conf)))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('reviewed_pool','config','new_seal_dir'):parser.add_argument(key,type=Path)
    a=parser.parse_args()
    print(json.dumps(seal(a.reviewed_pool,a.config,a.new_seal_dir),indent=2))
