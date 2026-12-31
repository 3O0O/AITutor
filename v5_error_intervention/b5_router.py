"""Use V4's decision code unchanged. No V4 client, model initialization or writes."""
import sys
from pathlib import Path
from types import SimpleNamespace

_parent = str(Path(__file__).resolve().parents[1])
_bytecode = sys.dont_write_bytecode
sys.path.insert(0,_parent)
try:
    sys.dont_write_bytecode = True
    from v4_multiturn import policies as v4_policies, prompts as v4_prompts
    from v4_multiturn.state import OnlineStateView
    from v4_multiturn.client import parse_response
    from v4_multiturn.storage import digest, seed_for, parse_object
finally:
    sys.dont_write_bytecode = _bytecode
    sys.path.pop(0)


def cache_root(directory):
    if directory is None:
        return None
    # Inspect path components before following anything. Never enumerate a cache.
    path = Path(directory).absolute()
    for part in path.parts:
        if part=='..' or part.casefold().startswith(('val32_', 'track_b_', 'sealed')) or part.endswith('_stage4b_reserved.jsonl'):
            raise ValueError('Excluded cache path')
    if any(p.is_symlink() for p in (*reversed(path.parents),path)):
        raise ValueError('Use a direct cache path')
    return path


class Adapter:
    def __init__(self,tutor,analyzer,cache_dir=None,call_ids=None):
        self.clients = dict(tutor=tutor,analyzer=analyzer)
        self.endpoints = {
            role:SimpleNamespace(model=getattr(c,'model',role),checkpoint=None,
                                 enable_thinking=bool(getattr(c,'effective_thinking',False)),
                                 max_model_len=getattr(c,'max_model_len',None) or 16384)
            for role,c in self.clients.items()}
        self.cache = cache_root(cache_dir)
        self.call_ids = call_ids if call_ids is not None else []

    def call(self,role,messages,*,seed,max_tokens,temperature=0.0,top_p=1.0,
             enable_thinking=None,task='',top_k=None,json_mode=False):
        ep = self.endpoints[role]
        thinking = ep.enable_thinking if enable_thinking is None else enable_thinking
        payload = dict(model=ep.model,messages=messages,seed=seed,max_tokens=max_tokens,
                       temperature=temperature,top_p=top_p,chat_template_kwargs=dict(enable_thinking=thinking),
                       skip_special_tokens=False)
        if top_k is not None:
            payload['top_k'] = top_k
        if json_mode:
            payload['response_format'] = dict(type='json_object')
        key = digest(['v4.2',ep.max_model_len,payload])
        if self.cache:
            file = self.cache/(key+'.json')
            if not file.is_symlink() and file.is_file():
                record = parse_object(file.read_text())
                if record.get('request')!=key:
                    raise ValueError('V4 cache digest mismatch')
                self.call_ids.append('v4:'+key)
                return record
        client = self.clients[role]
        if hasattr(client,'v4_call'):
            return client.v4_call(payload,thinking,self.call_ids)
        # Offline prompt inspection and simple callable transports.
        return parse_response(dict(content=client(messages)),'stop')


def decide(adapter,ctx):
    dialogue = ctx['prior_prefix']+[dict(role='student',content=ctx['latest_student_msg'])]
    view = OnlineStateView.from_dialogue(ctx['problem'],dialogue).decision()
    turn = (len(view.turns)+1)//2
    decision = v4_policies.decide(adapter,view,'B5',seed=seed_for(0,'v5_b5',view.problem,turn),
                                  turn=turn,router_thinking=adapter.endpoints['analyzer'].enable_thinking)
    reply = decision['text']
    if decision['action']=='STOP' and not reply:
        reply = v4_prompts.SAFE_HOLD
    return dict(tutor_reply=reply,b5_action=decision['action'],b5_reason=decision['reason'],
                b5_requested=decision.get('requested'),b5_fallback=decision.get('fallback'))
