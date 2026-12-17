"""Local allow-list, digest verification before writing any synchronized files."""
import json,hashlib,re,os,subprocess,sys,tarfile,io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SSH=ROOT.parent/'scripts/local_connection_adapter.sh'
REMOTE='<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-runs/stage1_wave1'
def remote(cmd):
    return subprocess.check_output([str(SSH),'exec','slurm','--','bash','-c','set -eu; cd '+REMOTE+'; '+cmd])

def sha(x):return hashlib.sha256(x).hexdigest()

def local(name):
    p=Path(name)
    assert not p.is_absolute() and '..' not in p.parts
    assert re.fullmatch(r'summary/[a-zA-Z0-9_]+\.(?:json|csv|psv|sha256)|packets/(?:sealed_keys/)?(?:interface_64pairs|mechanism_32fam)_blind\.(?:md|json)',name)
    return ROOT/('wave1_'+name)

def parse(data):
    items={}
    for line in data.decode().splitlines():
        key,name=line.split('  ',1)
        assert len(key)==64 and name not in items
        items[name]=key
    return items

def verify(data):
    f=parse(data['summary/frozen.sha256'])
    assert sha(data['summary/frozen.sha256'])=='ba993ccd35e2fe15bc758429c7c016d4e46f061ff73f89ca0232ac0cd16cfa29'
    for name,h in list(f.items())+list(parse(data['summary/post.sha256']).items()):
        if name.startswith('option1-code/wave1/'):
            assert sha((ROOT/'wave1_code'/Path(name).name).read_bytes())==h
        if '/summary/' in name:assert sha(data['summary/'+Path(name).name])==h
    for name,count in [('mechanism_32fam',32),('interface_64pairs',64)]:
        p='packets/'+name+'_blind.md'
        key=json.loads(data['packets/sealed_keys/'+name+'_blind.json'])
        assert sha(data[p])==key['packet_sha256'] and len(key['keys'])==count
        assert data[p].count(b'\n## ')==count
    assert json.loads(data['summary/verified.json'])['accounting']['job']=='115061'

def retrieve():
    manifest=remote('cat summary/transfer.sha256')
    expected=parse(manifest)
    for name in expected:local(name)
    body=remote('tar -cf - '+' '.join(sorted(expected)))
    files={}
    with tarfile.open(fileobj=io.BytesIO(body)) as tar:
        for member in tar:
            assert member.isfile() and member.name in expected and member.name not in files
            files[member.name]=tar.extractfile(member).read()
    assert {k:sha(v) for k,v in files.items()}==expected
    verify(files)
    files['summary/transfer.sha256']=manifest
    os.umask(0o077)
    for name,data in files.items():
        dest=local(name)
        dest.parent.mkdir(parents=True,exist_ok=True)
        if dest.exists():assert sha(dest.read_bytes())==sha(data)
        else:dest.write_bytes(data)
        assert sha(dest.read_bytes())==sha(data)
    print('Verified files',len(expected),'manifest',sha(manifest))

if __name__=='__main__':retrieve()
