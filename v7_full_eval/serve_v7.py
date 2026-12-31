"""Remote-only, loopback vLLM service lifecycle. Only stop a recorded process after validating PID and birth time."""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import time
import urllib.request

ROOT = Path(os.environ.get('V7_CLUSTER_ROOT', Path(__file__).resolve().parent))
SERVICES = ROOT / 'runs' / 'services'
VLLM = ROOT.parent / 'vllm-venv/bin/vllm'
MODELS = {'qwen': ('Qwen3.8-27B', int(os.getenv('V7_Q_PORT','9100'))), 'edu': ('Eduardo-27b', int(os.getenv('V7_E_PORT','9102'))), 'llama': ('Llama-3.1-8B-Instruct', int(os.getenv('V7_L_PORT','9101')))}

def request(port, route):
    with urllib.request.urlopen(f'http://localhost:{port}/{route}', timeout=5) as r:
        return r.read().decode()

def identity(pid):
    proc = Path(f'/proc/{pid}')
    if proc.exists():
        fields = (proc/'stat').read_text().split()
        if fields[2] != 'Z':
            return fields[21]

def stop(role):
    path = SERVICES / (role+'.json')
    info = json.loads(path.read_text())
    pid = info['pid']
    if not identity(pid):
        return
    cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    if (identity(pid) != info['birth'] or str(VLLM).encode() not in cmd
        or str(ROOT.parent/'models'/MODELS[role][0]).encode() not in cmd):
        raise RuntimeError('PID or command mismatch')
    metrics = request(int(cmd[cmd.index(b'--port')+1]), 'metrics')
    values = re.findall(r'^vllm:num_requests_(?:running|waiting)\{.*?\} (\S+)', metrics, re.M)
    if len(values) < 2 or any(map(float, values)):
        raise RuntimeError('service busy or counters missing')
    os.kill(pid, signal.SIGTERM)
    for _ in range(120):
        time.sleep(1)
        try:
            os.waitpid(pid,os.WNOHANG)
        except ChildProcessError:
            pass
        if not identity(pid):
            time.sleep(3)
            return
    raise RuntimeError('service still running')

def start(role, seqs, memory, batch, context=None):
    SERVICES.mkdir(parents=True, exist_ok=True)
    (ROOT/'runs/tmp').mkdir(exist_ok=True)
    name, port = MODELS[role]
    context = context or (16384 if role=='llama' else 24576)
    path = SERVICES / (role+'.json')
    if path.exists() and identity(json.loads(path.read_text())['pid']):
        raise RuntimeError(f'{role} already running')
    cmd = [str(VLLM), 'serve', str(ROOT.parent/'models'/name), '--served-model-name', name,
           '--host',socket.gethostbyname('localhost'),'--port',str(port),'--dtype','bfloat16',
           '--max-model-len',str(context),'--max-num-seqs',str(seqs),
           '--gpu-memory-utilization',str(memory),'--kv-cache-dtype','auto',
           '--generation-config','vllm','--enable-prefix-caching','--enable-chunked-prefill',
           '--enable-prompt-tokens-details','--max-num-batched-tokens',str(batch)]
    if role != 'llama':
        cmd += ['--language-model-only','--reasoning-parser','qwen3']
    env = dict(os.environ, PATH=str(VLLM.parent)+':'+os.environ['PATH'], PYTHONDONTWRITEBYTECODE='1',
               VLLM_CACHE_ROOT=str(ROOT/'cache'), TMPDIR=str(ROOT/'runs/tmp'),
               XDG_CACHE_HOME=str(ROOT/'cache'), HF_HUB_OFFLINE='1', VLLM_NO_USAGE_STATS='1')
    t = time.time()
    log = SERVICES/f'{role}-{seqs}-{int(t)}.log'
    with log.open('xb') as f:
        p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                             start_new_session=True, env=env)
    info = dict(cmd=cmd, pid=p.pid, birth=identity(p.pid), log=str(log), started=t, seqs=seqs,
                role=role, batch=batch, memory=memory, context=context)
    path.write_text(json.dumps(info))
    for _ in range(600):
        if p.poll() is not None:
            raise RuntimeError(log.read_text()[-3000:])
        try:
            m = json.loads(request(port, 'v1/models'))['data'][0]
            if m['id'] == name and m['max_model_len'] == context:
                info['load_seconds'] = time.time()-t
                path.write_text(json.dumps(info))
                with (SERVICES/'history.jsonl').open('a') as h:
                    print(json.dumps(info),file=h)
                print(info, flush=True)
                return info
        except OSError:
            pass
        time.sleep(1)
    raise TimeoutError(log)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action', choices=['stop','start'])
    parser.add_argument('role', choices=MODELS)
    parser.add_argument('seqs', type=int, nargs='?')
    parser.add_argument('memory', type=float, nargs='?')
    parser.add_argument('batch', type=int, nargs='?')
    args=parser.parse_args()
    if args.action=='stop':
        stop(args.role)
    else:
        start(args.role,args.seqs,args.memory,args.batch)
