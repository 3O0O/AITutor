"""Exact, role-bound current-turn choices, separate from the historical policy.

Each rule proposes a typed cut d of the requested expression. The two
certified source projections must *each* equal the continuation with that
choice substituted, as functions of the public occurrences. A wrong binding
must make a difference to the instance. The cut is a suggested decomposition,
not a claim about the learner's preferred route or mastery.
"""
from dataclasses import dataclass
from fractions import Fraction
import ast
import re

import sympy as sp

from audit.v3_vceg.v3.formal_v3.ir import (
    ExecutableProblemGraph, SolutionGraph, SolutionStep, canonical_hash)
from audit.v3_vceg.v3.formal_v3.work_left_guard import (
    coverage_obligations, public_closure, require_open_decision)

from .declarative import read_graph, tree
from .event_sim_wire import ground, execute
from .fidelity import FIXED, calculate, certify, event_graph
from .request_contract import extract_request


@dataclass(frozen=True)
class Cue:
    decision: str
    expression: str
    continuation: str
    distractor: str
    unit: str
    focus: str
    question: str
    alternative: str


# The actions ask for a binding, direction or grouping without supplying
# the operation or the answer. All arithmetic stays on the private side.
CUES = {
    'packed_stock': Cue('stock','groups * group_size','d - used','groups + group_size','items',
        'the original total','Which quantities give the total across all containers?',
        'How could you find the starting total from the number in each group?'),
    'equal_shares': Cue('available','opening - used','d / recipients','opening + used','items',
        'the available total','What total is available for the equal shares?',
        'Which operation would give the amount left to share?'),
    'net_pay': Cue('earnings','unit_pay * duration','d - expense','unit_pay / duration','USD',
        'the total earnings','Which time quantity belongs with the pay rate to find total earnings?',
        'Which operation gives the total pay for the entire work period?'),
    'discount_price': Cue('price_base','original * discount','original - d','original / discount','USD',
        'the value of the discount','Which price is the base for calculating the value of the discount?',
        'How could you use the price to find the value of the discount?'),
    'weekly_hours': Cue('weekdays','5 * weekday','weeks * (d + saturday + sunday)','7 * weekday','hours/week',
        'the weekday total','Which days belong in the total for weekdays in a single week?',
        'How could you find the weekday total for one week?'),
    'perimeter': Cue('convert_length','yards * 3','2 * (d + area / d)','yards / 3','feet',
        'the length in yards','How could you express the length in feet to match the area units?',
        'Which conversion links the length in yards to the unit needed for the perimeter?'),
    'combined_rate': Cue('joint_capacity','first_rate + second_rate','demand / d','first_rate','items/round',
        'a single round','How could you find the total carried in a joint round?',
        'Which quantities determine the total for a single round?'),
    'mixed_travel': Cue('minute_conversion','duration_minutes / 60','speed * (duration_hours + d)',
        'duration_minutes * 60','hours','the extra minutes',
        'How could you express the minutes in the same time unit as the speed?',
        'Which conversion would express the extra minutes as a fraction of an hour?'),
    'missing_addend': Cue('undo_outflow','final + used','d - opening','final - used','items',
        'the final total','Which operation reconstructs the total just before the final removal?',
        'Which operation would undo the last withdrawal from the stock?'),
    'missing_subtrahend': Cue('available_stock','opening + arrival','d - final','opening - arrival','items',
        'the number of incoming items','How could you find the total on hand just after the arrival?',
        'Which quantities determine the stock available before the removal?'),
    'ordered_ratio': Cue('unit_part','known_count / known_parts','d * sought_parts',
        'known_count / sought_parts','items/part','the order in the ratio',
        'Which side of the ratio corresponds to the known number of items?',
        'How would you use the known count to find the value of a single ratio part?'),
    'combined_more': Cue('other_owner','owned - distance','owned + d','owned + distance','items',
        'the difference between the holdings','Which person has fewer items and how could you find that quantity?',
        'Which direction should the difference go to find the smaller holding?'),
    'combined_fewer': Cue('other_owner','owned + distance','owned + d','owned - distance','items',
        'the difference between the holdings','Which person has more items and how could you find that quantity?',
        'Which direction should the difference go to find the larger holding?'),
    'wages': Cue('regular_pay','daily_pay * days_worked','d + overtime * hours_extra',
        'daily_pay * hours_extra','USD','the value of a day’s work',
        'Which time quantity belongs with the daily rate to find regular pay?',
        'How could you use the rate per day to find pay for the regular work?'),
    'travel': Cue('moving_time','first_hours + second_hours','speed * d',
        'first_hours + second_hours + stopped / 60','hours','the travel intervals',
        'Which intervals belong in the total time spent moving?',
        'How does the break affect the total time in motion?'),
    'race': Cue('first_time','course / slower','(d - course / faster) * 60',
        'course * slower','hours','the first runner’s speed in miles per hour',
        'How would you use the first runner’s speed to find the time in hours?',
        'Which operation relates the race distance to the first runner’s time in hours?'),
    'reverse_discount': Cue('paid_fraction','1 - discount','paid / d','discount','ratio',
        'the discount','What fraction of the original price does the payment represent?',
        'How does the discount determine the share of the price actually paid?'),
    'percent_stock': Cue('percentage_base','opening * discount','opening - d - used',
        '(opening - used) * discount','items','the percentage and its base value',
        'Which total does the percentage apply to for the first change?',
        'How would you choose the base for the percentage in the first change?'),
    'mixed_minutes': Cue('hour_conversion','duration_hours * 60','per_minute * (d + duration_minutes)',
        'duration_hours / 60','minutes','the number of hours',
        'How could you express the hours in the same time unit as the rate?',
        'Which conversion would make the hours compatible with the per-minute rate?'),
    'hours_minutes': Cue('hour_conversion','duration_hours * 60','per_minute * d',
        'duration_hours / 60','minutes','the number of hours',
        'How could you express the hours in the same time unit as the rate?',
        'Which conversion would make the hours compatible with the per-minute rate?'),
    'affine_plus': Cue('undo_offset','rhs - offset','d / coefficient','rhs + offset','scalar',
        'the constant term','Which operation would undo the constant term while keeping the equation balanced?',
        'How could you isolate the term containing x without changing the equality?'),
    'affine_minus': Cue('undo_offset','rhs + offset','d / coefficient','rhs - offset','scalar',
        'the constant term','Which operation would undo the constant term while keeping the equation balanced?',
        'How could you isolate the term containing x without changing the equality?'),
    'basket': Cue('first_cost','first_price * first_count','d + second_price * second_count',
        'first_price * second_count','USD','the first group’s total cost',
        'Which number of items belongs with the first price to find that purchase’s cost?',
        'How could you find the cost of just the first group of items?'),
}


from . import ledger_frames, rate_frames
CUES.update(ledger_frames.cues(Cue))
CUES.update(rate_frames.cues(Cue))


def _names(expr):
    return tuple(dict.fromkeys(n.id for n in ast.walk(tree(expr)) if isinstance(n,ast.Name)))


def _proofs(paths, stem, c, events):
    """Bind both full authenticated inputs, with the simulator re-run independently."""
    if len(paths)!=2:
        raise ValueError('incomplete_routes')
    left,right=(ExecutableProblemGraph.from_dict(p['executable_graph']) for p in paths)
    if right!=event_graph(events,stem)[0]:
        raise ValueError('failed_projection')
    _,proof,_=certify(left,events,c)
    expr,=read_graph(left,c)[1]
    values={name:x if name in FIXED else sp.Symbol(name,positive=True)
            for name,x in c.facts.items()}
    roots={n.id:n.role for n in c.occurrences}
    aliases={n.role:values[roots[n.corefers_to]] for n in c.occurrences if n.corefers_to}
    (sim,),_=execute(events,dict(values,**aliases),symbolic=True)
    return proof,values,(calculate(expr,values),sim)


def _cut(c,cue,events,paths):
    proof,params,projections=_proofs(paths,c.stem,c,events)
    d=calculate(cue.expression,c.facts)
    rival=calculate(cue.distractor,c.facts)
    result=calculate(cue.continuation,dict(c.facts,d=d))
    if d==result:
        raise ValueError('terminal_only')
    if d==rival or calculate(cue.continuation,dict(c.facts,d=rival))==result:
        raise ValueError('ambiguous_binding')
    projected=calculate(cue.continuation,dict(params,d=calculate(cue.expression,params)))
    dependencies=_names(cue.expression)
    readings={v.name:v for v in events.inputs}
    evidence=[dict(role=n.role,span=list(n.span),text=n.text,unit=readings[n.role].unit)
              for n in c.occurrences if n.role in dependencies]
    if len(evidence)!=len(dependencies):
        raise ValueError('ambiguous_binding')
    plans=[]
    for side,path,expression in zip(('declarative','events'),paths,projections,strict=True):
        if (sp.cancel(projected-expression)!=0 or len(path['protected_answers'])!=1
                or Fraction(str(next(iter(path['protected_answers'].values()))))!=result):
            raise ValueError('failed_projection')
        action_id=side+'_'+cue.decision
        decision=SolutionStep(action_id,'MEANINGFUL_DECISION',cue.expression,'d',dependencies)
        # The root still needs an actual arithmetic relation. requested_outputs
        # marks it as protected so it can never witness a frontier decision.
        root_op={ast.Add:'add',ast.Sub:'subtract',ast.Mult:'multiply',ast.Div:'divide'}[
            type(tree(cue.continuation).op)]
        terminal=SolutionStep(side+'_terminal',root_op,cue.continuation,'answer',
                              _names(cue.continuation))
        graph=SolutionGraph((decision,terminal),('answer',))
        answers={'answer':str(result)}
        facts={k:str(v) for k,v in c.facts.items()}
        routes=coverage_obligations(graph,facts,answers)
        if not routes or any(action_id not in r['step_ids'][:-1] for r in routes):
            raise ValueError('terminal_only')
        expanded=dict(solution_graph=graph.to_dict(),public_facts=facts,protected_answers=answers,
                      coverage_obligations=routes,coverage_complete=True)
        certificate=dict(representation=side,source_sha256=c.public_sha256,
            graph_sha256=canonical_hash(path['executable_graph']),projection=str(expression),
            substitution=str(projected),difference='UNSAT',domain=proof['parameter_domain'],
            choice=cue.decision,unit=cue.unit,when=c.slots[0].time_interval,
            distractor=cue.distractor,discriminated=True,role_bindings=evidence)
        plans.append(dict(operation='semantic_decision',family=c.family,step=action_id,
            terms=(cue.question,),variants=[cue.alternative],lead='Consider '+cue.focus+'.',
            role_names=list(dependencies),evidence_spans=evidence,output='d',
            semantic_proof=certificate,expanded_path=expanded))
    return plans


def _visible_veto(extra,turns,text,stem):
    """A disclosed value or operation can veto an open-step claim.

    This pass is deliberately asymmetric. Learner text is never credited
    as a proof. A wrong attempt mentioning a correct intermediate can still
    make the opportunity ambiguous. Keep the full native history check too.
    """
    import unicodedata
    graph=SolutionGraph.from_dict(extra['solution_graph'])
    facts={name:Fraction(v) for name,v in extra['public_facts'].items()}
    choice=calculate(graph.steps[0].expression,facts)
    answer=Fraction(extra['protected_answers']['answer'])
    visible=[]
    for body in [t['text'] for t in turns]+[text]:
        normal=unicodedata.normalize('NFKC',body)
        normal=re.sub(r'(?<=\d),(?=\d{3}(?:\D|$))','',normal)
        normal=re.sub(r'[$]|\\(?:left|right)','',normal)
        normal=re.sub(r'\\(?:times|cdot)|[×·]|(?<=\d)\s*[xX]\s*(?=\d)','*',normal)
        normal=re.sub(r'\\div|÷','/',normal)
        normal=normal.replace('−','-')
        for m in re.finditer(r'(?<!\w)\d+(?:\.\d+)?%?(?!\w)',normal):
            value=Fraction(m[0].rstrip('%'))/(100 if m[0].endswith('%') else 1)
            if value in (choice,answer):
                raise ValueError('completed_action' if value==choice else 'terminal_disclosure')
        visible.extend(re.findall(r'\d+(?:\.\d+)?(?:\s*[-+*/]\s*\d+(?:\.\d+)?)+',normal))
    if visible:
        veto=public_closure(graph,extra['public_facts'],(),visible,public_stem=stem,
            protected_answers=extra['protected_answers'],coverage_obligations=extra['coverage_obligations'])
        try:
            require_open_decision(veto,{r['route']:[graph.steps[0].id] for r in veto['coverage_obligations']})
        except ValueError:
            raise ValueError('completed_action') from None


def semantic_action(plan,path,turns,stem,text):
    """Replay both frontiers on the exact final text and the new decomposition."""
    from .english_edit import _evidence
    if canonical_hash(path['executable_graph'])!=plan['semantic_proof']['graph_sha256']:
        raise ValueError('failed_projection')
    extra=plan['expanded_path']
    _visible_veto(extra,turns,text,stem)
    prior,learned=_evidence(turns)
    disputed=[t['text'] for t in turns if t['role'] in ('student','learner')]
    graph=SolutionGraph.from_dict(extra['solution_graph'])
    closure=public_closure(graph,extra['public_facts'],prior,text,public_stem=stem,
        protected_answers=extra['protected_answers'],coverage_obligations=extra['coverage_obligations'],
        validated_learner_steps=learned,disputed_learner_steps=disputed)
    matched={r['route']:[plan['step']] for r in closure['coverage_obligations']}
    try:
        require_open_decision(closure,matched)
    except ValueError:
        raise ValueError('completed_action') from None
    # A matching learner disclosure can rule out a claim of remaining work.
    # Never promote unvalidated dialogue to a correct learner premise.
    if disputed:
        veto=public_closure(graph,extra['public_facts'],prior,disputed+[text],public_stem=stem,
            protected_answers=extra['protected_answers'],coverage_obligations=extra['coverage_obligations'])
        try:
            require_open_decision(veto,matched)
        except ValueError:
            raise ValueError('completed_action') from None
    return dict(step=plan['step'],semantic_proof=plan['semantic_proof'],
                matched_decision_ids_by_route=matched,expanded_path=extra,**closure)


def add_semantic_plans(sides,paths,stem,turns,diagnostics):
    """Add both plans atomically, or retain the first blocking obligation."""
    try:
        c=extract_request(stem)
        cue=CUES.get(c.family)
        if cue is None:
            return
        key=('semantic_decision',c.family,cue.decision)
        pair=_cut(c,cue,ground(stem),paths)
        for plan,path in zip(pair,paths,strict=True):
            semantic_action(plan,path,turns,stem,'')
        for side,plan in zip(sides,pair,strict=True):
            side[key]=plan
    except (ValueError,TypeError,SyntaxError,ArithmeticError,KeyError,RecursionError) as exc:
        reason=str(exc)
        diagnostics.append(dict(reason=reason if reason in {
            'ambiguous_binding','failed_projection','completed_action','incomplete_routes','terminal_only','terminal_disclosure'
        } else 'failed_projection',step=locals().get('key',('','',''))[-1],detail=type(exc).__name__))


# A second decomposition is allowed only after the first has been ruled
# unavailable. No choice is made from post-release outcomes.
ALTERNATIVES = {
    'wages': Cue('extra_pay','overtime * hours_extra','daily_pay * days_worked + d',
                 'daily_pay * hours_extra','USD','the extra hours',
                 'Which rate goes with the extra hours when finding overtime pay?',
                 'How could you find the pay just for the extra hours?'),
    'basket': Cue('second_cost','second_price * second_count','first_price * first_count + d',
                  'second_price * first_count','USD','the second purchase',
                  'Which count belongs with the second price when finding that cost?',
                  'How would you find the cost of the second group alone?'),
}


def alternative_plan(sides,paths,stem,turns,diagnostics):
    """A distinct open binding must itself prove both complete projections."""
    if any(sides) or not diagnostics or diagnostics[-1]['reason'] not in (
            'ambiguous_binding','completed_action','terminal_only'):
        return
    c=extract_request(stem)
    cue=ALTERNATIVES.get(c.family)
    if cue is None:
        return
    try:
        pair=_cut(c,cue,ground(stem),paths)
        for plan,path in zip(pair,paths,strict=True):
            semantic_action(plan,path,turns,stem,'')
        for side,plan in zip(sides,pair,strict=True):
            side[('semantic_decision',c.family,cue.decision)]=plan
    except (ValueError,ArithmeticError) as exc:
        diagnostics.append(dict(reason=str(exc) if str(exc) in {
            'completed_action','terminal_disclosure','ambiguous_binding','terminal_only'
        } else 'failed_projection',step=cue.decision))
