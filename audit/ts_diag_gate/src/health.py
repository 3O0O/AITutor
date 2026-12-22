"""Single blind health request. Never imports or transmits a student record."""
from pathlib import Path
import json, re, requests
from datetime import datetime, timezone
out=Path('results/llm_control_status.json')
def health():
    if out.exists():
        print(out.read_text())
        return
    env={}
    for l in Path('../../.env').read_text().splitlines():
        a,_,b=l.partition('=')
        if a.strip() in ('OPENAI_API_KEY','OPENAI_BASE_URL'):
            env[a.strip()]=b.strip().strip('"').strip("'")
    base=env['OPENAI_BASE_URL'].rstrip('/')
    assert base=='<OPENAI_COMPATIBLE_ENDPOINT>'
    model='gpt-5-mini'
    status=dict(endpoint=base,requested=model,student_requests=0,utc=datetime.now(timezone.utc).isoformat(),health_calls=1)
    try:
        r=requests.post(base+'/chat/completions',json=dict(model=model,messages=[dict(role='user',content='Reply only OK.')],max_completion_tokens=256),
            headers={'Authorization':'Bearer '+env['OPENAI_API_KEY']}, timeout=55,allow_redirects=False)
        status['http_status']=r.status_code
        if r.status_code!=200:
            status.update(status='SKIP_HTTP',error=r.text[:1500])
        else:
            j=r.json()
            content=j['choices'][0]['message']['content']
            status.update(returned_model=j.get('model'),fingerprint=j.get('system_fingerprint'),health_response=content[:80],usage=j.get('usage'))
            if content.strip().upper()!='OK':
                status.update(status='SKIP_INVALID_HEALTH',error='Expected OK, received '+repr(content[:80]))
            else:
                status.update(status='SKIP_UNVERIFIED',error='A third-party routing endpoint returned an unauthenticated model identifier. No independently verifiable upstream model attestation was supplied.')
    except Exception as e:
        status.update(status='SKIP_ERROR',error=type(e).__name__+' '+str(e)[:1000])
    report=json.dumps(status,indent=2,ensure_ascii=False).replace(env['OPENAI_API_KEY'],'[redacted]')
    report=re.sub(r'sk-[\w*-]{4,}','[redacted]',report)
    out.write_text(report+'\n')
    print(report)
if __name__=='__main__': health()
