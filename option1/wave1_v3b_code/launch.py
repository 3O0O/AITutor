"""Local one-shot preflight, freeze, cross-host verification and optional submission.

Requires the 7 approved, hash-pinned split inputs under v3b/inputs. No discovery or
fallback to old runs, restart, queue watcher, resubmission or automatic release.
"""
from common import HERE,ROOT,digest,wire
import subprocess,re,tarfile,io,json,os,argparse
from preflight import sources

BASE=HERE.parent
SUMMARY=BASE/'wave1_v3b_summary'
SSH=BASE.parent/'scripts/local_connection_adapter.sh'
W='option1-code/wave1_v3b'
R='option1-runs/stage1_wave1_v3b'
PREFIX=f'set -euo pipefail; umask 077; cd {ROOT}; w={W}; r={R}; '
def remote(cmd):
    return subprocess.check_output([str(SSH),'exec','slurm','--','bash','-c',PREFIX+cmd])
def once(name,data):
    p=SUMMARY/name
    if not p.exists():
        with p.open('xb') as fp:fp.write(data)
    assert p.read_bytes()==data
def local():
    state=json.loads((SUMMARY/'local_preflight.json').read_bytes())
    assert state['passed'] and not state['remote'] and state['sources']==sources()
    assert not (SUMMARY/'job.id').exists() and not (SUMMARY/'submission.json').exists()
    return state
def check():
    state=local()
    cmd="""test ! -e "$r/submission"; test ! -e "$r/job.id"
test -z "$(find "$r" "$w" \\( -type l -o -name '._*' -o -name '.DS_Store' -o -name '__pycache__' \\) -print -quit)"
for m in frozen post; do sha256sum --quiet -c "$r/$m.sha256"; done
sha256sum "$r/frozen.sha256" "$r/post.sha256"
"""
    pins=[r.split()[0] for r in remote(cmd).decode().splitlines()]
    fields=['frozen.sha256','post.sha256']+['summary/'+k for k in
                ('design.json','preflight.json','layout.json','models.sha256','splits.json')]
    result=remote('cd "$r"; tar -cf - -- '+' '.join(fields))
    with tarfile.open(fileobj=io.BytesIO(result),mode='r:') as tar:
        assert tar.getnames()==fields and all(m.isfile() for m in tar)
        files={name:tar.extractfile(name).read() for name in fields}
    assert [digest(files[f]) for f in fields[:2]]==pins
    manifest={}
    for field in fields[:2]:
        for line in files[field].decode().splitlines():
            pin,name=line.split('  ',1)
            assert name not in manifest and re.fullmatch(r'[a-f0-9]{64}',pin)
            manifest[name]=pin
    assert {p[len(W)+1:]:h for p,h in manifest.items() if p.startswith(W+'/')}==state['sources']
    for field in fields[2:]:assert digest(files[field])==manifest[R+'/'+field]
    tested=json.loads(files['summary/preflight.json'])
    assert tested['remote'] and tested['passed'] and tested['tests']==state['tests']+8
    assert not any(tested[x] for x in ('failed','errors','skips'))
    assert all(tested[k]==state[k] for k in ('sources','design_sha256','controls'))
    assert set(state['names'])<=set(tested['names'])
    for name,b in files.items():once(name.split('/')[-1],b)
    print('Verified',tested['tests'],'remote tests. No AppleDouble, symlink, cache, or Finder files.')
    print('frozen',pins[0],'post',pins[1],flush=True)
    print('Admission',tested['admission_pin'],'splits',wire(tested['split_pins']),flush=True)
    return pins

def execute(submit):
    if not __debug__:raise RuntimeError('assertions disabled')
    os.umask(0o077)
    state=local()
    subprocess.run([str(SSH),'ensure','slurm'],check=True)
    code=remote('test ! -e "$r/submission"; test ! -e "$r/job.id"; cd "$w"; sha256sum *').decode()
    assert {n:h for h,n in (l.split('  ') for l in code.splitlines())}==state['sources']
    if remote('if [[ ! -e "$r/frozen.sha256" ]]; then printf new; fi')==b'new':
        print(remote("""test ! -e "$r/post.sha256"
source "$w/offline.sh"
.venv/bin/python -Bu "$w/prepare.py"
.venv/bin/python -Bu "$w/preflight.py" --remote
.venv/bin/python -Bu "$w/freeze.py"
""").decode())
    frozen,post=check()
    if not submit:return
    guard=''.join('test "$(sha256sum "$r/'+n+'.sha256" | cut -d" " -f1)" = '+p+'; ' for n,p in [('frozen',frozen),('post',post)])
    lines=remote(guard+'bash "$w/submit.sh"').decode().strip().splitlines()
    print('\n'.join(lines),flush=True)
    job,name,status,reason,start=lines[-1].split('|')
    assert re.fullmatch(r'[1-9][0-9]*',job) and name=='opt1-s1-screen-v3b'
    pins={line.split('  ')[1].split('/')[-1]:line.split('  ')[0] for line in lines if re.match(r'^[a-f0-9]{64}  ',line)}
    assert pins['job.id']==digest(job+'\n') and pins['job.control']
    once('job.id',(job+'\n').encode())
    once('submission.json',(wire(dict(job=job,name=name,state=status,reason=reason,start=start,
          frozen_sha256=frozen,post_sha256=post,remote_sha256=pins))+'\n').encode())
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--submit',action='store_true')
    execute(parser.parse_args().submit)

