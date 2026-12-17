"""Optional immutable public-data restoration. HTTPS only, no token or cookies."""
import argparse,hashlib,json,os,tempfile,shutil,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent
dest=HERE.parent/'external/inputs'
def restore(all_files):
    sources=json.loads((HERE/'public_sources.json').read_text())
    dest.mkdir(parents=True,exist_ok=True)
    for key,url in sources['urls'].items():
        if not all_files and key not in ['math500.jsonl','eduardo.parquet']:continue
        if not url.startswith('https://huggingface.co/datasets/') or Path(key).name!=key:raise ValueError(key)
        path=dest/key
        expected=sources['sha256'][key]
        if path.exists():
            if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError(key)
            print('verified',key)
            continue
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            draft=Path(tmp)/'download'
            with urllib.request.urlopen(url,timeout=120) as r,draft.open('xb') as f:
                if not r.geturl().startswith('https://'):raise RuntimeError('unexpected redirect')
                shutil.copyfileobj(r,f)
            if hashlib.sha256(draft.read_bytes()).hexdigest()!=expected:raise ValueError(key)
            os.link(draft,path)
        print('restored',key)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--all',action='store_true',help='Include third-party response files')
    restore(p.parse_args().all)
