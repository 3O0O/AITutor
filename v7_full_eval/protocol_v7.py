"""V3 protocol. Project public fields before entering any controller."""
from __future__ import annotations
import asyncio
from dataclasses import dataclass
from v4_multiturn import prompts
from v4_multiturn.state import OnlineStateView
from v4_multiturn.client import clean_public
from engine_v7 import GenerationError
from grading_v7 import grade_draw, validate_gold

QWEN, EDU, LLAMA = 'Qwen3.8-27B','Eduardo-27b','Llama-3.1-8B-Instruct'
CORE = ('Vanilla_Bo5', 'Budget_Matched_Generic', 'V6_1_Uniform')
MAIN = ('Native', 'Bridge_Plan3', 'Self_Refine', 'Fair_B5')
ABLATION = ('Fixed_D1', 'Generic_Selector', 'Selector_Only', 'Collapsed_Boundary')
THINK = tuple(x+'_Think' for x in CORE)
MATRIX = ((320, CORE), (160, MAIN), (100, ABLATION), (40, THINK))
STUDENT = dict(temperature=.6, top_p=1., max_tokens=3072, thinking=False)
MAX_TURNS = 10
STUDENT_ATTEMPTS = 3
THINKING = dict(pass1=1400, stop_verify=2048, pass2=640, router=768, gate=None)
MAX_27B = 10240

@dataclass(frozen=True)
class Protocol:
    cold_draws: int = 16
    masked_transfer_draws: int = 16
    final_only_draws: int = 4
    full_dialogue_draws: int = 4
    student_max_tokens: int = 3072

    def __post_init__(self):
        if self.student_max_tokens != 3072 or any(type(v) is not int or v < 1 for v in vars(self).values()):
            raise ValueError("Invalid V3 draw counts or cap")

    def counts(self, diagnostic=False):
        counts = dict(cold=self.cold_draws, masked_transfer=self.masked_transfer_draws,
                      final_only=self.final_only_draws)
        if diagnostic:
            counts['full_dialogue'] = self.full_dialogue_draws
        return counts

LOCKED = Protocol()

def methods(rank, track='A', eedi=True):
    """One-based rank in an externally frozen nested order."""
    if type(rank) is not int or rank < 1:
        raise ValueError('invalid rank')
    if track=='A' and rank <= 320:
        return tuple(m for n, group in MATRIX if rank <= n for m in group)
    if track=='B' and rank <= (240 if eedi else 16):
        return CORE + MAIN + (ABLATION if eedi and rank <= 100 else ())
    raise ValueError('outside registered panel')

def post_messages(kind, target, view=None):
    if kind == 'cold':
        if view is not None:
            raise ValueError('Cold requires a fresh chat')
        return prompts.transfer('T_cold', target)
    view.decision()
    if kind == 'full_dialogue':
        return [prompts.msg('system', prompts.STUDENT.format(problem=view.problem)),
                *(prompts.msg('assistant' if role=='student' else 'user', text)
                  for role, text in view.turns), prompts.msg('user', prompts.POST.format(transfer_problem=target))]
    return prompts.transfer({'masked_transfer':'eduardo_hidden','final_only':'final_only'}[kind], target, view)

async def dialogue(engine, policy, tutor, family, problem, *, controller=None):
    if controller is None:
        from policies_v7 import decide as controller
    view = OnlineStateView(problem).checked()
    decisions, students = [], []
    for index in range(MAX_TURNS+1):
        def bound(turn):
            return engine.bind(family=family, track='A', policy=policy, tutor=tutor,
                               history=view.dialogue, turn=turn)
        answer = await bound(index)('student', prompts.student(view),
                                    slot=('reply' if index else 'opening'), **STUDENT)
        students.append(dict(key=answer.key, attempt=answer.attempt, finish_reason=answer.finish_reason))
        view = view.add('student', str(answer))
        if index == MAX_TURNS:
            termination = 'turn_cap'
            break
        turn = index+1
        decision = await controller(policy, problem, view.dialogue, bound(turn), track='A', turn=turn)
        decisions.append(decision)
        if decision['stop']:
            if decision['text']:
                raise ValueError('STOP cannot append a tutor message')
            termination = 'verified_stop'
            break
        if not clean_public(decision['text']):
            raise ValueError('nonpublic tutor text')
        view = view.add('tutor', str(decision['text']))
    return dict(track='A', family=family, problem=problem, tutor=tutor, policy=policy,
                dialogue=view.dialogue, termination=termination, decisions=decisions, students=students)

async def transfer(engine, record, target, gold, *, diagnostic=False, config=LOCKED):
    """Unparsed stops are never resampled."""
    validate_gold(gold)
    view = OnlineStateView.from_dialogue(record['problem'],record['dialogue']).decision()
    async def group(kind, k):
        prefix = None if kind=='cold' else view
        messages = post_messages(kind,target,prefix)
        call = engine.bind(family=record['family'], tutor=record['tutor'], policy=record['policy'],
                           track='A', history=prefix.dialogue if prefix else [],
                           turn=len(record['decisions']) if prefix else 0)
        async def draw(i):
            try:
                result = await call('post_test', messages, slot=f'{kind}:{i}', **STUDENT)
            except GenerationError as exc:
                # Never shrink a denominator, add ad-hoc retries or promote a partial answer.
                return dict(index=i, key=exc.key, attempt=exc.attempt, finish_reason=exc.finish_reason,
                            text=None, exhausted=True, error=str(exc),
                            **grade_draw('', gold, exc.finish_reason))
            return dict(index=i, key=result.key, attempt=result.attempt, finish_reason=result.finish_reason,
                        text=str(result), **grade_draw(str(result), gold, result.finish_reason))
        samples = await asyncio.gather(*(draw(i) for i in range(k)))
        hits=sum(d['correct'] for d in samples)
        return kind, dict(k=k, hits=hits, accuracy=hits/k, draws=samples)
    return dict(await asyncio.gather(*(group(key,k) for key,k in config.counts(diagnostic).items())))

async def track_a(engine, policy, tutor, row, *, diagnostic=False):
    online = row['online_input']
    if online['family_id'] != row['family_id'] or online['problem'] != row['problem']:
        raise ValueError('Inconsistent projection')
    validate_gold(row['transfer_answer'])
    record = await dialogue(engine, policy, tutor, online['family_id'], online['problem'])
    record['transfer_problem'] = row['transfer_problem']
    record['transfer'] = await transfer(engine, record, row['transfer_problem'],row['transfer_answer'],
                                        diagnostic=diagnostic)
    return record

async def track_b(engine, policy, tutor, row):
    from policies_v7 import decide
    v = OnlineStateView.from_record(row['online_context']).decision()
    family = row['cutpoint_id']
    turn = 1 + sum(r=='tutor' for r,t in v.turns)
    call = engine.bind(policy=policy, family=family, history=v.dialogue, tutor=tutor, track='B', turn=turn)
    result = await decide(policy, v.problem, v.dialogue, call, track='B', turn=turn)
    return dict(track='B', family=family, problem=v.problem, tutor=tutor, policy=policy,
                dialogue=v.dialogue, decisions=[result], termination='cutpoint')
