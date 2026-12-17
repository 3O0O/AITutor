"""Ingest only the pinned public releases. The default never uses the network."""
from pathlib import Path
from collections import Counter
import io, csv, json, hashlib, sys, argparse, tempfile, urllib.request, shutil, os
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INPUT = ROOT/'external/inputs'
SRC = json.loads((HERE/'sources.json').read_text())
PREF = "Problem: "
SUFF = "\n\nPlease solve this step by step, then output your answer on a new line as 'The answer is: X'"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def check(ok, reason):
    if not ok:
        raise ValueError(reason)

def pin(name, download=False):
    url, digest = SRC[name]
    target = INPUT/name
    check(Path(name).name == name and url.startswith('https://huggingface.co/datasets/'), name)
    if not target.exists() and download:
        INPUT.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=INPUT) as tmp:
            part = Path(tmp)/'temp'
            with urllib.request.urlopen(url,timeout=120) as stream,part.open('xb') as out:
                check(stream.geturl().startswith('https://'),'non-HTTPS redirect')
                shutil.copyfileobj(stream,out)
            check(sha(part.read_bytes()) == digest, 'wrong download')
            os.link(part,target)
    check(not target.is_symlink() and sha(target.read_bytes()) == digest, name)
    return target

def record(path, buf):
    if path.exists():
        check(path.read_bytes()==buf,'artifact drift: '+path.name)
    else:
        with path.open('xb') as stream:
            stream.write(buf)

def ingest():
    import pyarrow.parquet as pq
    raw=(INPUT/'math500.jsonl').read_bytes()
    check(sha(raw)=='35dc41080a3680858b27fa7e0533d2d547825316fc5dafe5d316f4ccc5a06132','bank')
    bank={PREF+r['problem']+SUFF:r for r in map(json.loads,raw.splitlines())}
    check(len(bank)==500,'duplicate stem')
    out=io.StringIO()
    w=csv.writer(out,lineterminator='\n')
    w.writerow(['size','uid','prompt_sha256','marks','duplicates','null_extractions'])
    for label in ['8','70']:
        pf=pq.ParquetFile(pin('hazy'+label+'.parquet'))
        cols=['instruction','answer','level','answer_correct','samples','extracted_answers']
        if label=='70':
            cols+=['unique_id','problem']
        rows=pf.read(columns=cols,use_threads=False).to_pylist()
        check(len(rows)==500 and {r['instruction'] for r in rows}==set(bank),label+' prompts')
        for r in sorted(rows,key=lambda d:bank[d['instruction']]['unique_id']):
            q=bank[r['instruction']]
            uid=q['unique_id']
            check(r['answer']==q['solution'] and r['level']==q['level'],uid+' solution')
            if label=='70':
                check(r['unique_id']==uid and r['problem']==r['instruction'],uid+' ID')
            lab,samples,ext=r['answer_correct'],r['samples'],r['extracted_answers']
            check(len(lab)==len(samples)==len(ext)==100,uid+' sizes')
            check(all(type(x) is bool for x in lab) and all(x.strip() for x in samples),uid+' labels')
            check(len(set(zip(lab,samples)))==len(set(samples)),'inconsistent identical output')
            w.writerow([label,uid,sha(r['instruction'].encode()),''.join(str(int(x)) for x in lab),
                        100-len(set(samples)),sum(not x or not x.strip() for x in ext)])
    buf=out.getvalue().encode()
    record(HERE/'marks.csv',buf)
    print('marks.csv',sha(buf))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--download',action='store_true')
    if p.parse_args().download:
        for key in SRC:
            pin(key,True)
    ingest()
