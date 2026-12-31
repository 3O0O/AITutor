"""One measured setting at a time. Only touch the v7 PID records after eye signoff."""
import argparse
import json
from gate3_benchmark import sweep, SIZES, REPORT, WORK, validate
from serve_v7 import SERVICES, identity, stop

def live(role):
    path=SERVICES/(role+'.json')
    if not path.is_file():
        return False
    info=json.loads(path.read_text())
    return identity(info['pid'])==info['birth']

def unfinished(role):
    return any(not (REPORT/f'{role}_{n}'/'summary.json').exists() for n in SIZES[role])

def host_sweep(host):
    roles=['edu'] if host else ['qwen','llama']
    for role in roles:
        validate(json.loads((WORK/f'replay_{role}.json').read_text()),role)
    for role in roles:
        if not unfinished(role):
            continue
        for other in roles:
            if role!=other and live(other):
                stop(other)
        sweep(role)
    print('SWEEP COMPLETE',host,flush=True)

def replica():
    """Same frozen Qwen burst on the second GPU. Keep all point receipts separate."""
    if unfinished('edu'):
        raise RuntimeError('Complete the Eduardo measurements first')
    validate(json.loads((WORK/'replay_qwen.json').read_text()),'qwen')
    if live('edu'):
        stop('edu')
    sweep('qwen',output=REPORT/'replica')
    print('REPLICA COMPLETE',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('host',type=int,choices=[0,1])
    parser.add_argument('--replica',action='store_true')
    args=parser.parse_args()
    if args.replica:
        if args.host!=1:
            parser.error('The Qwen replica is on host 1 only')
        replica()
    else:
        host_sweep(args.host)
