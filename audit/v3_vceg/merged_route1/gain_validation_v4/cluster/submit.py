"""One single-job admission. Called on <CLUSTER_HOST> only after deployment has been verified."""
import hashlib, json, os, re, subprocess, socket
from pathlib import Path
from datetime import datetime,timedelta
root=Path('<CLUSTER_DATA_ROOT>/projects/secsa-gain-validation')
old=root.parent/'acl-main-vceg'
user='<CLUSTER_USER>'
name='secsa-gain-v1-5760c7fb'
def require(ok,reason):
    if not ok: raise RuntimeError(reason)
def call(*cmd): return subprocess.check_output(cmd,text=True,timeout=35).strip()
def gpu_count(tres):
    generic=typed=0
    for t in (tres or '').split(','):
        t=t.strip()
        if not re.match(r'^(?:gres/)?gpu(?:[:=]|$)',t):continue
        m=re.fullmatch(r'(?:gres/)?gpu(?::([\w.-]+))?[:=](\d+)',t)
        require(m,'unexpected GPU syntax')
        if m[1]:typed+=int(m[2])
        else:generic+=int(m[2])
    return max(typed,generic)
def budget(snapshot):
    warnings=snapshot['warnings']
    require(not snapshot['errors'] and (not warnings or (not snapshot['jobs'] and
        warnings==[dict(description='Zero jobs to dump',source='')])),'squeue incomplete')
    count=ngpu=0
    for r in snapshot['jobs']:
        require(r['name']!=name and r['current_working_directory']!=str(root),'duplicate')
        require(not r.get('array_task_string') and r['qos'],'unexpanded job')
        if r['qos']!='gpu_queue':continue
        cnt=max(gpu_count(r['tres_req_str']),gpu_count(r['tres_alloc_str']),
                gpu_count(r['tres_per_node'])*r['node_count']['number'])
        require(cnt>0,'unknown GPU request')
        count+=1;ngpu+=cnt
    require(count<3 and ngpu<4,'GPU allowance exhausted')
    return dict(before_jobs=count,before_gpu=ngpu)
def main():
    os.umask(0o077)
    require(socket.gethostname().split('.')[0]=='<CLUSTER_HOST>' and call('id','-un')==user and
            Path.cwd()==root and not os. environ.get('SLURM_JOB_ID'),'host, account or cwd')
    for p in ('started','submission','external/run'):
        require(not os.path.lexists(p),'existing submission')
    require(not call('sacct','-nP','-S','2026-12-16','-u',user,'--name='+name,'--format=JobIDRaw'),'duplicate name')
    for line in Path('stage1/assets.sha256').read_text().splitlines():
        digest,rel=line.split('  ')
        p=old/rel
        require(p.is_file() and re.fullmatch('[0-9a-f]{64}',digest),'shared asset unavailable')
        if not rel.endswith('.safetensors'):
            require(hashlib.sha256(p.read_bytes()).hexdigest()==digest,'shared file drift '+rel)
    require(call('sacctmgr','-nP','show','qos','gpu_queue','format=Name,MaxJobsPU,MaxTRESPU')
            =='gpu_queue|3|gres/gpu=4','changed QOS')
    args=['squeue','-h','-r','-u',user]
    snap=json.loads(call(*args,'--json'))
    require(sorted(str(j['job_id']) for j in snap['jobs'])==sorted(call(*args,'-o','%i').split()),'queue changed')
    before=budget(snap)
    receipt=Path('submission')
    receipt.mkdir()
    (receipt/'before.json').write_text(json.dumps(before))
    (receipt/'deployment.sha256').write_text(call('sha256sum','deployment.sha256')+'\n')
    deadline=(datetime.now()+timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S')
    with (receipt/'sbatch.txt').open('x') as out:
        subprocess.run(['sbatch','--parsable','--deadline='+deadline,'cluster/job.sbatch'],stdout=out,check=True)
    job=(receipt/'sbatch.txt').read_text().strip().split(';')[0]
    require(re.fullmatch('[1-9][0-9]*',job),'invalid receipt')
    print(job,flush=True)
    control=call('/usr/local/bin/scontrol','show','job','-o',job)
    (receipt/'job.control').write_text(control+'\n')
    require('JobId='+job+' JobName='+name+' ' in control and 'TimeLimit=01:30:00' in control,'job verification')
if __name__=='__main__':main()
