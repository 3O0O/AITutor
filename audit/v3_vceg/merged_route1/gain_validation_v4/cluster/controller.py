"""Transport over the lab's existing verified SSH master only. No credential handling."""
import argparse,hashlib,io,json,os,re,stat,subprocess,sys,tarfile,time
from pathlib import Path
from shlex import quote
ROOT=Path(__file__).resolve().parents[1]
HOME=Path.home()
SOCKET=HOME/'.ssh/<SSH_SOCKET>'
HOST='<CLUSTER_USER>@<CLUSTER_HOST>'
REMOTE='<CLUSTER_DATA_ROOT>/projects/secsa-gain-validation'
PYTHON='<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/.venv/bin/python'
NAME='secsa-gain-v1-5760c7fb'
FILES=('cluster/job.sbatch','cluster/submit.py','cluster/monitor.py',
       'stage1/generate_h100.py','stage1/assets.sha256','stage1/engine.py','stage1/roster.py','stage1/similarity.py',
       'protocol/confirm.py','protocol/seal.py','protocol/audit_draws.py',
       'external/roster/eligible.txt','external/roster/frozen.txt','external/roster/audit.json',
       'external/inputs/math500.jsonl')
SSH=['/usr/bin/ssh','-F','/dev/null','-T','-S',str(SOCKET),'-p','22','-o','StrictHostKeyChecking=yes',
     '-o','BatchMode=yes','-o','ControlMaster=no','-o','ClearAllForwardings=yes','-o','UpdateHostKeys=no',
     '-o','ForwardAgent=no','-o','ForwardX11=no','-o','ProxyCommand=false','-o','ConnectTimeout=8']
def sha(data):return hashlib.sha256(data).hexdigest()
def check(ok,reason):
    if not ok: raise ValueError(reason)
def ensure():
    if not os.path.lexists(SOCKET):
        subprocess.run([HOME/'Desktop/local_lab/server-workflow/connect-key-cluster-slurm.command',
                       '--session-seconds','21600'],check=True,timeout=40)
    s=SOCKET.lstat()
    check(stat.S_ISSOCK(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077,'unsafe control socket')
    r=subprocess.run(SSH+['-O','check',HOST],capture_output=True,text=True,timeout=8)
    if r.returncode:
        if 'permitted' in r.stderr.lower() or 'denied' in r.stderr.lower():raise PermissionError('control_socket_access_denied')
        raise ConnectionError('existing master is unavailable, socket preserved')
    check(re.fullmatch(r'Master running \(pid=\d+\)',r.stderr.strip()),'unexpected master')
def remote(code,data=b''):
    guard='set -euo pipefail; umask 077; [[ "$(hostname -s)" == <CLUSTER_HOST> && "$(id -un)" == <CLUSTER_USER> && -z "$'+'{SLURM_JOB_ID:-}" ]]; '
    return subprocess.run(SSH+[HOST,'/bin/bash -c '+quote(guard+code)],input=data,stdout=subprocess.PIPE,
                          timeout=150,check=True).stdout
def bundle():
    entries={}
    for rel in FILES:
        p=ROOT/rel
        check(p.resolve()==p and p.is_file() and p.stat().st_size<1000000,'unexpected local input')
        entries[rel]=p.read_bytes()
    check(sha(entries['external/inputs/math500.jsonl'])=='35dc41080a3680858b27fa7e0533d2d547825316fc5dafe5d316f4ccc5a06132','MATH checksum')
    check(sha(entries['external/roster/frozen.txt'])=='5760c7fbdf4c614241e07ce27ee535df5134933e621ffc90825302acdebf7fc9','frozen roster')
    pins=''.join(sha(data)+'  '+rel+'\n' for rel,data in entries.items()).encode()
    entries['deployment.sha256']=pins
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:') as t:
        for rel,blob in entries.items():
            info=tarfile.TarInfo(rel);info.size=len(blob);info.mode=0o400
            t.addfile(info,io.BytesIO(blob))
    return sha(pins),buf.getvalue()
def inspect():
    # A queue check never writes files or submits work.
    return remote(f"""if [[ -e {REMOTE} || -L {REMOTE} ]]; then
      cd {REMOTE}; [[ "$(pwd -P)" == {REMOTE} ]]; echo EXISTS
      if [[ -s submission/sbatch.txt ]]; then head -1 submission/sbatch.txt; fi
    else echo NEW; fi
    squeue -h -u "$(id -un)" --name={NAME} -o '%i|%j|%T'
    sacct -S 2026-12-16 -nP -u "$(id -un)" --name={NAME} --format=JobIDRaw,State,ExitCode""").decode().strip().splitlines()
def submit():
    digest,data=bundle()
    state=inspect()
    if state not in (['NEW'],['EXISTS']):
        print('No submission. Existing remote project or job:',state,flush=True)
        return
    if state==['NEW']:
        prepare=f'mkdir {REMOTE}; cd {REMOTE}; [[ "$(pwd -P)" == {REMOTE} ]]; mkdir logs; tar -xkf -'
    else:
        data=b''
        prepare=f'cd {REMOTE}; [[ "$(pwd -P)" == {REMOTE} && -O . && ! -L . && -d logs && ! -L logs && ! -e started && ! -e submission && ! -e external/run ]]'
    cmd=f"""{prepare}
    echo '{digest}  deployment.sha256' | sha256sum -c --quiet
    sha256sum -c --quiet deployment.sha256
    {PYTHON} -I -B cluster/submit.py"""
    response=remote(cmd,data).decode().strip()
    check(re.fullmatch(r'[1-9]\d*',response),'uncertain response, reconcile before continuing')
    print('Submitted',response,flush=True)
def collect():
    state=inspect()
    check(len(state)>1 and state[0]=='EXISTS','missing remote record')
    job=state[1].split(';')[0]
    check(re.fullmatch(r'[1-9]\d*',job),'job receipt missing, reconcile by name')
    rows=remote('sacct -nP -j '+job+' --format=JobIDRaw,JobName,State,ExitCode,ElapsedRaw,AllocTRES').decode()
    parsed={r[0]:r for r in (l.split('|') for l in rows.splitlines() if l.strip())}
    if not (job in parsed and job+'.batch' in parsed and parsed[job][1]==NAME and
            all(parsed[k][2:4]==['COMPLETED','0:0'] for k in (job,job+'.batch'))):
        print('No verified result.',rows)
        return
    out=ROOT/'external'/'run'/job
    out.mkdir(exist_ok=True,parents=True)
    contents={}
    for key in ['summary','analysis','receipt']:
        contents[key]=remote('cd '+REMOTE+'; cat external/run/'+key+'.json')
    summary=json.loads(contents['summary'])
    check(summary['job_id']==job and summary['draws']==6144 and summary['items']==192,'invalid amount')
    check(sha(contents['analysis'])==summary['analysis_sha256'] and
          summary['manifest_sha256']==json.loads(contents['receipt'])['manifest_sha256'],'invalid receipt')
    receipt=json.loads(contents['receipt'])
    check(summary['configuration_sha256']==receipt['configuration_sha256'],'configuration receipt')
    expected=[bundle()[0],summary['manifest_sha256'],summary['draws_sha256'],summary['raw_sha256']]
    sums=remote('cd '+REMOTE+'; sha256sum -c --quiet deployment.sha256; sha256sum deployment.sha256 external/run/seal/manifest.json external/run/draws.jsonl external/run/raw.jsonl')
    check([line.split()[0] for line in sums.decode().splitlines()]==expected,'remote file or deployment drift')
    for key,blob in contents.items():
        p=out/(key+'.json')
        if p.exists():check(blob==p.read_bytes(),'result changed')
        else:
            with p.open('xb') as f:f.write(blob)
    (out/'sacct.psv').write_text(rows)
    print('Verified job and batch',job,'Review before any next phase.')
    return job
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['pack-check','probe','submit','collect'])
    arg=parser.parse_args().action
    if arg=='pack-check':
        d,b=bundle()
        print(d,len(b));return
    ensure()
    if arg=='probe':print(inspect())
    elif arg=='submit':submit()
    else:collect()
if __name__=='__main__':
    try:main()
    except (PermissionError,ConnectionError,ValueError,subprocess.SubprocessError) as err:
        print(type(err).__name__,str(err) if isinstance(err,(PermissionError,ConnectionError,ValueError))
            else 'unable to verify, check receipt before retry',file=sys.stderr)
        sys.exit(2)
