"""Foreground, single-stage recovery. Default is a local checksum only.
Requires the established CLUSTER master. No configuration changes or background tasks.
"""
from pathlib import Path
import argparse,json,re,sys,time
sys.path.insert(0,str(Path(__file__).resolve().parent))
import controller as api

PIN='5e45d8d92381e9d9e26814ffada67b2fe029ff59915aebf567636d2eb439bfa5'


def status(lines):
    if lines in (['NEW'],['EXISTS']):
        return 'EMPTY',None
    if len(lines)<2 or lines[0]!='EXISTS' or not re.fullmatch(r'[1-9]\d*(;[a-zA-Z0-9_.-]+)?',lines[1]):
        raise ValueError('Inconsistent scheduler and receipt. No retry.')
    job=lines[1].split(';')[0]
    done=False
    alive=False
    for line in lines[2:]:
        fields=line.split('|')
        if len(fields)!=3 or fields[0] not in (job,job+'.batch',job+'.extern'):
            raise ValueError('Different or unknown job. No retry.')
        jobstep,stage,code=fields
        stage=stage.split()[0].rstrip('+')
        if stage in ('RUNNING','PENDING','CONFIGURING','COMPLETING','SUSPENDED','RESIZING'):
            alive=True
        elif stage=='COMPLETED' and code=='0:0':
            done|=jobstep==job
        else:
            raise ValueError('Abnormal or unrecognized state. No retry: '+stage)
    if done and not alive:
        return 'COMPLETE',job
    return ('ACTIVE' if alive else 'AWAITING_ACCOUNTING'),job


def validate_output(folder,job):
    def read(name):
        return (folder/(name+'.json')).read_bytes()
    summary=json.loads(read('summary'))
    analysis=json.loads(read('analysis'))
    receipt=json.loads(read('receipt'))
    api.check(summary['job_id']==job and summary['draws']==6144 and summary['items']==192 and
              set(summary['arms'])=={'A','B'} and
              all(summary['arms'][arm]['draws']==3072 for arm in 'AB'),'volume mismatch')
    api.check(api.sha(read('analysis'))==summary['analysis_sha256'] and
              all(receipt[k]==summary[k] for k in ('configuration_sha256','manifest_sha256')) and
              summary['audit_flags']==analysis['flags'] and
              summary['audit_decision']==analysis['decision'],'receipt mismatch')
    return analysis


def resume(action='pack',timeout=0,clock=time.monotonic,pause=time.sleep):
    api.check(api.bundle()[0]==PIN,'deployment changed')
    if action=='pack':
        return {'state':'LOCAL_READY','deployment_manifest_sha256':PIN}
    api.check(action in ('status','resume') and 0<=timeout<=86400,'invalid mode or timeout')
    api.check(api.SOCKET.is_socket(),'Existing master unavailable. No connection change attempted.')
    api.ensure()
    first=True
    seen=None
    end=clock()+timeout
    while True:
        state,job=status(api.inspect())
        print('Stage 1:',state,job or '',flush=True)
        if action=='status':
            return dict(state=state,job=job)
        if state=='EMPTY':
            api.check(first,'No receipt after attempted submission. Reconcile before retry.')
            first=False
            api.submit()
            continue
        api.check(seen in (None,job),'job changed')
        seen=job
        first=False
        if state=='COMPLETE':
            api.check(api.collect()==job,'Job receipt not verified in this collection.')
            return dict(state='VERIFIED',job=job,analysis=validate_output(api.ROOT/'external/run'/job,job))
        if clock()>=end:
            return dict(state=state,job=job)
        pause(min(60,max(0,end-clock())))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['pack','status','resume'],default='pack',nargs='?')
    p.add_argument('--wait-seconds',type=int,default=0)
    args=p.parse_args()
    print(json.dumps(resume(args.action,args.wait_seconds),indent=2))
