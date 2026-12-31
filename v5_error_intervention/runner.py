"""Threaded, resumable OpenAI-compatible runner. Only public turns enter a policy."""
import argparse
import concurrent.futures as futures
import hashlib
import http.client
import ipaddress
import json
import os
from os import environ
import re
import socket
import ssl
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from policies import ARMS, run_arm

ROOT = Path(__file__).resolve().parent


def local(name):
    p = Path(name).resolve()
    if ROOT not in p.parents and p!=ROOT:
        raise ValueError('V5 inputs and outputs must stay in V5')
    return p


def read_rows(path):
    return [json.loads(s) for s in local(path).read_text().splitlines() if s.strip()]


def dump(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False)


def sha(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def write(path, text):
    path = local(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_name('.'+uuid.uuid4().hex)
    with tmp.open('x') as f:
        os.chmod(tmp,0o600)
        f.write(text)
    tmp.replace(path)


def write_rows(path, rows):
    write(path,''.join(dump(r)+'\n' for r in rows))


def load_env(path=None):
    env = {}
    if path is not None and path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r'^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*)$',line)
            if m:
                key,value = m.groups()
                value = re.split(r'\s+#',value,1)[0].strip()
                env[key] = value[1:-1] if value[:1] in ('"',"'") and value[-1:]==value[:1] else value
    return {**env,**environ}


DEFAULT_TOKENS = 16384
MIN_TOKENS = 2048
RETRYABLE = {408,429,500,502,503,504}
# Admit exactly RFC 1918 and RFC 4193 prefixes in addition to loopback.
LAN = (
    ipaddress.IPv4Network((10 << 24, 8)),
    ipaddress.IPv4Network(((172 << 24) | (16 << 16), 12)),
    ipaddress.IPv4Network(((192 << 24) | (168 << 16), 16)),
    ipaddress.IPv6Network((0xfc << 120, 7)),
)
EOC = '<end_of_conversation>'


def has_secret(key):
    return bool(key) and key not in ('EMPTY','none','local')


def private_target(host, port):
    """Pin the validated address so connecting cannot resolve a different peer."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        addresses = socket.getaddrinfo(host,port or 80,type=socket.SOCK_STREAM)
        ip = ipaddress.ip_address(addresses[0][4][0])
    ip = getattr(ip,'ipv4_mapped',None) or ip
    if not (ip.is_loopback or any(ip in network for network in LAN)):
        raise ValueError('Public endpoints require HTTPS for credentials')
    return str(ip)


class HTTPFailure(RuntimeError):
    def __init__(self,status):
        self.status = status
        super().__init__('HTTP '+str(status))


def http_post(url, key, body):
    u = urlsplit(url)
    headers = {'Content-Type':'application/json'}
    if u.scheme=='https':
        conn = http.client.HTTPSConnection(u.hostname,u.port,timeout=900,context=ssl.create_default_context())
    elif u.scheme=='http':
        host = u.hostname
        if has_secret(key):
            host = private_target(host,u.port)
            headers['Host'] = u.netloc
        # A 16k local reasoning completion at 25 tokens/s can exceed ten minutes.
        timeout = 900 if u.path.endswith('/chat/completions') else 300
        conn = http.client.HTTPConnection(host,u.port,timeout=timeout)
    else:
        raise ValueError('Expected HTTP or HTTPS')
    if key:
        headers['Authorization'] = 'Bearer '+key
    try:
        conn.request('POST',u.path,dump(body).encode(),headers)
        res = conn.getresponse()
        if res.status!=200:
            raise HTTPFailure(res.status)
        return json.loads(res.read())
    finally:
        conn.close()


class Client:
    def __init__(self, base_url, model, key, out_dir, thinking=None, max_tokens=DEFAULT_TOKENS,
                 transport=http_post, max_model_len=None):
        u = urlsplit(base_url)
        if (u.scheme not in ('http','https') or not u.hostname or u.username is not None
                or u.query or u.fragment or (has_secret(key) and key in base_url)):
            raise ValueError('Expected a credential-free API base URL')
        if max_tokens<MIN_TOKENS or (max_model_len is not None and max_model_len<=MIN_TOKENS):
            raise ValueError('Allow at least 2048 generation tokens plus the prompt')
        base = base_url.rstrip('/')
        self.url = base+'/chat/completions'
        self.tokenize_url = base.removesuffix('/v1')+'/tokenize'
        self.max_model_len = max_model_len
        self.model,self._key,self.transport = model,key,transport
        self.options = dict(model=model,max_tokens=max_tokens)
        host = u.hostname.rstrip('.')
        self.deepseek = host=='deepseek.com' or host.endswith('.deepseek.com')
        cloud = not self.deepseek and u.scheme=='https' and max_model_len is None
        name = model.casefold().rsplit('/',1)[-1]
        self.openai_reasoning = cloud and name.startswith(('gpt-5','o1','o3','o4'))
        self.vllm = not (self.deepseek or self.openai_reasoning) and (
            max_model_len is not None or thinking is not None or u.scheme=='http')
        self.reasoning_only = 'reasoner' in name or (self.openai_reasoning and name.startswith('o'))
        self.effective_thinking = self.reasoning_only or (thinking if thinking is not None else
                                  self.deepseek and model!='deepseek-chat')
        if thinking is not None and (self.openai_reasoning or not self.reasoning_only):
            self.options.update(self.thinking_wire(thinking))
        self.out = local(out_dir)
        self.out.mkdir(parents=True,exist_ok=True)
        self.mutex = threading.Lock()
        self.locks = {}

    def thinking_wire(self,enabled):
        if self.deepseek:
            return {'thinking':{'type':'enabled' if enabled else 'disabled'}}
        if self.openai_reasoning:
            if self.reasoning_only and not enabled:
                raise ValueError('Reasoning-only o-series models do not support --no-thinking')
            return {'reasoning_effort':'medium' if enabled else 'none'}
        return {'chat_template_kwargs':{'enable_thinking':enabled}}

    def call_id(self,messages,attempt=0):
        key = [self.url,self.max_model_len,dict(self.options,messages=messages)]
        return sha(key+[attempt] if attempt else key)

    def v4_call(self,payload,thinking,ids):
        from b5_router import parse_response
        body = dict(payload)
        if not self.vllm:
            for k in ('chat_template_kwargs','skip_special_tokens','top_k'):
                body.pop(k,None)
        if self.openai_reasoning:
            body.update(self.thinking_wire(thinking or self.reasoning_only))
        if self.deepseek and not self.reasoning_only:
            body.update(self.thinking_wire(thinking))
        if not self.vllm and (self.reasoning_only or thinking or self.effective_thinking):
            body['max_tokens'] = max(body['max_tokens'],self.options['max_tokens'])
        name = sha(['B5',self.url,self.max_model_len,body])
        ids.append(name)
        record = self._complete(body,name,legacy=True)
        return parse_response(record['message'],record['finish_reason'],record.get('stop_reason'))

    def _post(self,url,body,event):
        route = 'chat' if url==self.url else 'tokenize'
        transient = 0
        attempt = 0
        while True:
            attempt += 1
            limit_field = 'max_completion_tokens' if 'max_completion_tokens' in body else 'max_tokens'
            info = dict(route=route,attempt=attempt,http_status=None,max_tokens=body.get(limit_field),
                        limit_field=limit_field)
            event['attempts'].append(info)
            event['http_status'] = None
            try:
                result = self.transport(url,self._key,dict(body))
            except HTTPFailure as exc:
                info['http_status'] = event['http_status'] = exc.status
                if exc.status==400 and self.openai_reasoning and 'max_tokens' in body:
                    body['max_completion_tokens'] = body.pop('max_tokens')
                    event['budget']['completion_token_fallback'] = True
                    continue
                if exc.status==400 and body.get(limit_field,0)>8192:
                    body[limit_field] = 8192
                    event['budget'].update(max_tokens=8192,http_400_clamp=True)
                    continue
                if exc.status not in RETRYABLE or transient==2:
                    raise
            except (ConnectionResetError,ConnectionAbortedError,BrokenPipeError,
                    http.client.IncompleteRead,socket.timeout) as exc:
                info['error_type'] = type(exc).__name__
                if transient==2:
                    raise
            else:
                info['http_status'] = event['http_status'] = 200
                return result
            time.sleep(0.5 * 2**transient)
            transient += 1

    def _budget(self,body,event):
        limit = self.max_model_len
        requested = body['max_tokens']
        if limit is None:
            return dict(requested=requested,max_tokens=requested,source='configured')
        prompt = {k:body[k] for k in ('model','messages','chat_template_kwargs') if k in body}
        prompt['add_generation_prompt'] = True
        try:
            result = self._post(self.tokenize_url,prompt,event)
        except HTTPFailure as exc:
            if exc.status not in (404,405,501):
                raise
            count = 320+sum(32+len(m['content'].encode()) for m in body['messages'])
            source = 'bytes_plus_framing'
        else:
            count = result.get('count')
            if count is None and isinstance(result.get('tokens'),list):
                count = len(result['tokens'])
            reported = result.get('max_model_len',limit)
            if any(type(n)!=int or n<=0 for n in (count,reported)):
                raise ValueError('Bad tokenizer count or context')
            limit = min(limit,reported)
            source = 'tokenize'
        return dict(requested=requested,max_tokens=min(requested,limit-count),
                    prompt_tokens=count,context=limit,source=source)

    def __call__(self,messages,attempt=0):
        body = dict(self.options,messages=messages)
        return self._complete(body,self.call_id(messages,attempt))['content']

    def _complete(self,body,name,legacy=False):
        cache = local(self.out/'cache'/(name+'.json'))
        with self.mutex:
            lock = self.locks.setdefault(name,threading.Lock())
        with lock:
            started = time.monotonic()
            event = dict(call_id=name,http_status=None,attempts=[],cache_hit=cache.exists(),finish_reason=None,eos=False,
                         truncated=None,time=time.time(),ok=False)
            try:
                if event['cache_hit']:
                    saved = json.loads(cache.read_text())
                else:
                    budget = event['budget'] = self._budget(body,event)
                    if budget['max_tokens']<min(MIN_TOKENS,budget['requested']):
                        raise ValueError('Insufficient context for generation')
                    body['max_tokens'] = budget['max_tokens']
                    result = self._post(self.url,body,event)
                    choice = result['choices'][0]
                    # A full local context retry is private to the original request.
                    # B5 handles its own per-stage truncation and fallback policy.
                    if (not legacy and self.vllm and self.max_model_len and
                            body.get('chat_template_kwargs',{}).get('enable_thinking') and
                            budget['requested']==8192 and choice.get('finish_reason')=='length'):
                        remaining = budget['context']-budget['prompt_tokens']
                        if remaining>8192:
                            usage = result.get('usage') or {}
                            counts = {k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')
                                      if type(usage.get(k))==int}
                            details = usage.get('completion_tokens_details') or {}
                            if type(details.get('reasoning_tokens'))==int:
                                counts['reasoning_tokens'] = details['reasoning_tokens']
                            event['attempts'][-1].update(finish_reason='length',usage=counts)
                            budget.update(max_tokens=remaining,context_retry=True)
                            body['max_tokens'] = remaining
                            result = self._post(self.url,body,event)
                            choice = result['choices'][0]
                    m = dict(choice['message'])
                    for field in ('eoc_requested','eoc_triggered','eoc_marker'):
                        if field in choice or field in result:
                            m[field] = choice.get(field,result.get(field))
                    raw = m.get('content') or ''
                    blocks = re.findall(r'<think>(.*?)</think>',raw,re.S)
                    content = re.sub(r'<think>.*?</think>','',raw,flags=re.S).strip()
                    eoc = content.endswith(EOC)
                    content = content.removesuffix(EOC).rstrip()
                    saved = dict(request=body,message=m,stop_reason=choice.get('stop_reason',result.get('stop_reason')),
                                 budget=budget,eoc_marker=eoc,content=content,raw_content=raw,
                                 reasoning_content=m.get('reasoning_content') or m.get('reasoning'),think_blocks=blocks,
                                 finish_reason=choice.get('finish_reason'),usage=result.get('usage'))
                reason = saved['finish_reason']
                if has_secret(self._key) and self._key in dump(saved):
                    raise ValueError('Credential in response')
                incomplete = '<think>' in saved['content']
                # Log token counts only. Providers may include arbitrary metadata in usage.
                usage = saved['usage'] or {}
                counts = {k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')
                          if isinstance(usage,dict) and type(usage.get(k))==int}
                details = usage.get('completion_tokens_details') if isinstance(usage,dict) else None
                if isinstance(details,dict) and type(details.get('reasoning_tokens'))==int:
                    counts['reasoning_tokens'] = details['reasoning_tokens']
                event.update(budget=saved['budget'],eoc_marker=saved['eoc_marker'],
                             finish_reason=reason,eos=reason=='stop',
                             truncated=reason in ('length','max_tokens') or incomplete,
                             usage=counts)
                if not legacy and (not event['eos'] or event['truncated'] or not saved['content']):
                    raise ValueError('Incomplete response')
                if not event['cache_hit']:
                    write(cache,dump(saved))
                event['ok'] = True
                return saved
            except Exception as exc:
                event['error_type'] = type(exc).__name__
                raise RuntimeError('Call failed, see ledger '+name) from None
            finally:
                event['elapsed_s'] = time.monotonic()-started
                with self.mutex, local(self.out/'calls.jsonl').open('a') as f:
                    f.write(dump(event)+'\n')


def client_flags(p):
    p.add_argument('--base-url')
    p.add_argument('--model',required=True)
    p.add_argument('--api-key-env',help='Key variable for the selected endpoint. Defaults to OPENAI_API_KEY for the configured OpenAI URL.')
    p.add_argument('--max-workers',type=int,default=4)
    p.add_argument('--max-tokens',type=int,default=DEFAULT_TOKENS)
    p.add_argument('--max-model-len',type=int,help='Use vLLM /tokenize and clamp generation to this context')
    p.add_argument('--thinking',action=argparse.BooleanOptionalAction,default=None)


def client_from(args):
    env = load_env()
    variable = args.api_key_env or 'OPENAI_API_KEY'
    configured = env.get(variable.removesuffix('_API_KEY')+'_BASE_URL')
    url = args.base_url or configured
    if not url:
        raise ValueError('Set a base URL')
    # An unrelated CLI endpoint must never inherit the default cloud credential.
    key = env.get(variable) if args.api_key_env or url.rstrip('/')==(configured or '').rstrip('/') else None
    return Client(url,args.model,key,args.out_dir,args.thinking,args.max_tokens,
                  max_model_len=args.max_model_len)


def analyzer_from(args,tutor):
    if not args.analyzer_model:
        return tutor
    env = load_env()
    variable = args.analyzer_api_key_env
    configured = env.get(variable.removesuffix('_API_KEY')+'_BASE_URL') if variable else None
    base = args.analyzer_base_url or configured or tutor.url.removesuffix('/chat/completions')
    same = base.rstrip('/')==tutor.url.removesuffix('/chat/completions')
    key = env.get(variable) if variable else (tutor._key if same else None)
    limit = args.analyzer_max_model_len or (tutor.max_model_len if same else None)
    return Client(base,args.analyzer_model,key,args.out_dir,args.analyzer_thinking,
                  args.max_tokens,max_model_len=limit)


def run(pairs, client, arms, workers, analyzer_client=None, v4_cache_dir=None):
    from b5_router import Adapter
    analyzer = analyzer_client if analyzer_client is not None else client
    # Bound nested candidate generation as well as the outer task pool.
    slots = threading.BoundedSemaphore(workers)
    class Endpoint:
        def __init__(self,c,ids):
            self.c,self.ids = c,ids
            self.model,self.max_model_len = c.model,c.max_model_len
            self.effective_thinking = c.effective_thinking

        def __call__(self,messages,attempt=0):
            self.ids.append(self.c.call_id(messages,attempt))
            with slots:
                return self.c(messages,attempt=attempt)

        def v4_call(self,*args):
            with slots:
                return self.c.v4_call(*args)

    tasks = [(p,b,a) for p in pairs for b in ('branch_E','branch_V') for a in arms]

    def respond(task):
        started = time.monotonic()
        p,b,a = task
        ids = []
        tutor,analyst = Endpoint(client,ids),Endpoint(analyzer,ids)
        router = Adapter(tutor,analyst,v4_cache_dir,ids) if a=='B5_Router' else None
        output = run_arm(a,p['problem'],p['prior_prefix'],p[b]['student_msg'],
                         caller=tutor,analyzer=analyst,router=router)
        return dict(pair_id=p['pair_id'],branch=b,arm=a,model=client.model,analyzer_model=analyzer.model,
                    elapsed_s=time.monotonic()-started,pair_digest=sha(p),
                    call_ids=sorted(ids) if a=="B5_Router" else ids,**output)
    with futures.ThreadPoolExecutor(max_workers=workers) as pool:
        # Finish independent states even if one response is truncated. A restart
        # then needs only incomplete calls and their dependent stages.
        pending = [pool.submit(respond,task) for task in tasks]
        futures.wait(pending)
        results = [job.result() for job in pending]
    write_rows(client.out/'responses.jsonl',results)
    return results


def parser():
    p = argparse.ArgumentParser()
    client_flags(p)
    p.add_argument('--analyzer-model')
    p.add_argument('--analyzer-base-url')
    p.add_argument('--analyzer-api-key-env')
    p.add_argument('--analyzer-thinking',action=argparse.BooleanOptionalAction,default=None)
    p.add_argument('--analyzer-max-model-len',type=int)
    p.add_argument('--v4-cache-dir',help='Read-only V4.2 cache for B5')
    p.add_argument('--dataset',default=ROOT/'data/pilot_eye_4.jsonl')
    p.add_argument('--arms',nargs='+',default=ARMS)
    p.add_argument('--out-dir',required=True)
    p.add_argument('--eye-reviewed',action='store_true',help='Real eye transcripts and verdicts have been reviewed')
    return p


def main():
    args = parser().parse_args()
    arms = [a for item in args.arms for a in item.split(',')]
    if not set(arms)<=set(ARMS) or len(set(arms))!=len(arms):
        raise ValueError('Choose distinct known arms')
    pairs = read_rows(args.dataset)
    if len(pairs)>4 and not args.eye_reviewed:
        raise ValueError('Review real 2–4 pair traces before expanding')
    tutor = client_from(args)
    run(pairs,tutor,arms,args.max_workers,analyzer_from(args,tutor),args.v4_cache_dir)


if __name__=='__main__':
    main()
