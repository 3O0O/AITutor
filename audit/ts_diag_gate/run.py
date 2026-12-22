"""Rebuild from the pinned cache, or run --validate on the saved results."""
from pathlib import Path
import argparse,csv,hashlib,os,subprocess,sys
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ.update(MPLCONFIGDIR='/tmp/mpl_ts_diag',PYTHONDONTWRITEBYTECODE='1',
    VECLIB_MAXIMUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',
    OMP_NUM_THREADS='1',PYTHONHASHSEED='0')
sys.dont_write_bytecode=True
from src.common import frozen,save,CFG,inroot

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def checkfiles():
    files=sorted(p for p in ROOT.rglob('*') if p.is_file() and p.name!='checksums.sha256' and '__pycache__' not in p.parts)
    assert not any(p.is_symlink() for p in files)
    text=''.join(f'{digest(p)}  {p.relative_to(ROOT).as_posix()}\n' for p in files)
    inroot('checksums.sha256').write_text(text)
    subprocess.run(['shasum','-a','256','-c','checksums.sha256'],stdout=subprocess.DEVNULL,check=True)
    print('SHA-256 verified',len(files),'files.')
def job(module,log=None,args=()):
    print('Running',module,flush=True)
    with inroot('logs/'+(log or module)+'.log').open('w') as f:
        subprocess.run([sys.executable,'-m',module if module=='unittest' else 'src.'+module,*args],
                       stdout=f,stderr=subprocess.STDOUT,check=True)
def tests():
    job('unittest','tests',('discover','-s','tests','-v'))
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--validate',action='store_true',help='Verify completed runs and rebuild summary and checksums only')
    o=ap.parse_args()
    frozen()
    if not __debug__:raise RuntimeError('Assertions required')
    # Refuse to overwrite nonblank reviewer input.
    template=inroot('audit/gate0_annotation_template.csv')
    if template.exists() and any(any(v for k,v in r.items() if k not in {'blind_id','reviewer'}) for r in csv.DictReader(template.open())):
        raise RuntimeError('Preserve completed human reviews in separate copies before rerunning')
    if not o.validate:
        repo=Path(CFG['git_dir'])
        if not repo.exists():subprocess.run(['git','clone','--bare','--depth','1','https://huggingface.co/datasets/handshake-ai-research/studentbench',str(repo)],check=True)
        git=['git','-C',str(repo)]
        if subprocess.run(git+['cat-file','-e',CFG['revision']+'^{commit}']).returncode:
            subprocess.run(git+['fetch','--depth','1','origin',CFG['revision']],check=True)
        job('studentbench','sb_run')
        job('studentbench_time','sb_time')
        inroot('audit/model_input.sha256').write_text(digest(inroot('audit/sb_rows.jsonl'))+'  audit/sb_rows.jsonl\n')
        tests()
        job('models')
        job('inference')
        job('track2','t2_run')
        if not inroot('results/llm_control_status.json').exists():job('health')
        job('figures')
    tests()
    job('verify')
    job('track2_verify','t2_verify')
    job('sensitivity')
    job('report')
    checkfiles()
if __name__=='__main__':
    try:main()
    except (subprocess.CalledProcessError,AssertionError) as exc:
        save(dict(status='INVALID',reason=str(exc)), 'results/verdict.json')
        raise
