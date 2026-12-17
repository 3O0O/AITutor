"""Fetch only v3b receipts, metrics and blind materials after CPU finalization."""
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

from common import HERE, ROOT, digest
from review import HEADERS, require, verify_packet

SUMMARY=HERE.parent/'wave1_v3b_summary'
PACKETS=HERE.parent/'wave1_v3b_packets'
SSH=HERE.parent.parent/'scripts/local_connection_adapter.sh'
REMOTE=ROOT/'option1-runs/stage1_wave1_v3b'
CODE_PREFIX='option1-code/wave1_v3b/'
SUMMARY_PREFIX='option1-runs/stage1_wave1_v3b/summary/'
BLINDS={'packets/'+x+'.md' for x in HEADERS}
KEYS={'packets/sealed_keys/'+x+'.json' for x in HEADERS}
BASIC={'summary/'+x for x in ('job.id','verified.json','accounting.psv','frozen.sha256','post.sha256')}
HEX=re.compile(r'[0-9a-f]{64}')
SAFE=re.compile(r'summary/(?:[A-Za-z0-9_-]+\.(?:json|csv|psv|sha256)|job\.id)')


def local(name):
    if name in BLINDS|KEYS:
        return PACKETS/name.split('/',1)[1]
    require(SAFE.fullmatch(name) and name not in ('summary/submission.json','summary/local_preflight.json',
            'summary/transfer.sha256'),'Unexpected artifact')
    return SUMMARY/name.split('/',1)[1]


def receipt():
    row=json.loads((SUMMARY/'submission.json').read_bytes())
    require(re.fullmatch(r'[1-9][0-9]*',row['job']),'Bad allocation pin')
    for k in ('frozen_sha256','post_sha256'):
        require(HEX.fullmatch(row[k]),'Invalid manifest pin')
    return row


def parse(data):
    table={}
    for line in data.decode('utf-8').splitlines():
        signature,separator,path=line.partition('  ')
        require(separator and HEX.fullmatch(signature) and path and path not in table,'Bad SHA-256 manifest')
        table[path]=signature
    require(table,'Empty manifest')
    return table


def validate_transfer(data):
    table=parse(data)
    require(BASIC<=table.keys(),'Incomplete transfer')
    for name in table:local(name)
    return table


def unpack(body,expected):
    files={}
    with tarfile.open(fileobj=io.BytesIO(body),mode='r:') as contents:
        for item in contents:
            require(item.isfile() and item.name in expected and item.name not in files,
                    'Unexpected, duplicate or nonregular archive member')
            files[item.name]=contents.extractfile(item).read()
    require({k:digest(v) for k,v in files.items()}==expected,'Transfer digest mismatch')
    return files


def verify(files,sub):
    job=files['summary/job.id'].decode().strip()
    require(job==sub['job'],'Wrong job')
    record=json.loads(files['summary/verified.json'])
    status=record['status']
    require(record['job']==job and status in ('complete','rejected'),'Unverified outcome')
    rows=[x.split('|') for x in files['summary/accounting.psv'].decode().splitlines()]
    for role in (job,job+'.batch'):
        require([r[2:4] for r in rows if r[0]==role]==[['COMPLETED','0:0']],'Unclean accounting')
    for stem in ('frozen','post'):
        manifest=files['summary/'+stem+'.sha256']
        require(digest(manifest)==sub[stem+'_sha256'],'Manifest changed after submission')
        for name,pin in parse(manifest).items():
            if name.startswith(CODE_PREFIX):
                filename=name[len(CODE_PREFIX):]
                require(re.fullmatch(r'[A-Za-z0-9_]+\.(?:py|sh|sbatch|json|sha256|txt)',filename),
                        'Unexpected code pin')
                path=HERE/filename
                require(path.is_file() and not path.is_symlink() and digest(path.read_bytes())==pin,
                        'Code differs from submission')
            elif name.startswith(SUMMARY_PREFIX):
                key='summary/'+name[len(SUMMARY_PREFIX):]
                require(key in files and digest(files[key])==pin,'Frozen summary changed')
    actual={k for k in files if k.startswith('packets/')}
    require(actual==(BLINDS|KEYS if status=='complete' else set()),'Packet set does not match admission')
    if status=='complete':
        for name in HEADERS:
            key=json.loads(files['packets/sealed_keys/'+name+'.json'])
            verify_packet(name,files['packets/'+name+'.md'],key,job)
    return status


def remote(command,job):
    request=('set -euo pipefail; cd '+str(REMOTE)+'; test "$(cat job.id)" = '+job+
             '; test "$(cat complete)" = '+job+'; test ! -e STOP; '+command)
    return subprocess.check_output([str(SSH),'exec','slurm','--','bash','-c',request])


def verify_local():
    sub=receipt()
    body=(SUMMARY/'transfer.sha256').read_bytes()
    expected=validate_transfer(body)
    files={}
    for name,pin in expected.items():
        dest=local(name)
        require(not dest.is_symlink() and not dest.parent.is_symlink(),'Unsafe receipt path')
        files[name]=dest.read_bytes()
        require(digest(files[name])==pin,'Local artifact changed')
    return verify(files,sub)


def retrieve():
    sub=receipt()
    job=sub['job']
    manifest=remote('cat summary/transfer.sha256',job)
    expected=validate_transfer(manifest)
    files=unpack(remote('tar -cf - -- '+' '.join(sorted(expected)),job),expected)
    status=verify(files,sub)
    os.umask(0o077)
    targets={local(k):v for k,v in files.items()}
    targets[SUMMARY/'transfer.sha256']=manifest
    require(not SUMMARY.is_symlink() and not PACKETS.is_symlink(),'Unsafe receipt folder')
    for path,body in targets.items():
        require(not path.is_symlink() and not path.parent.is_symlink(),'Unsafe target')
        require(not path.exists() or path.read_bytes()==body,'Refusing to replace a different receipt')
    for path,body in targets.items():
        path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
    require(verify_local()==status,'Local verification failed')
    print('Verified',len(expected),'artifacts for',job,status,'SHA-256',digest(manifest))


if __name__=='__main__':
    retrieve()

