"""Blind declarative compilation and a separately grounded event interpreter."""
from fractions import Fraction
import json

from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph
from audit.v3_vceg.v3.gate1_v3 import flat_math_v3 as native
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import attach_pedagogy
from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply

from .event_sim_wire import ground
from .fidelity import certify, event_graph, failure
from .request_contract import extract_request
from .slot_schema import FidelityError

ERRORS=(ValueError,TypeError,SyntaxError,KeyError,ArithmeticError,RecursionError,InvalidModelReply)


def same_slots(left,right):
    try:
        return len(left)==len(right) and all(
            (type(a) is type(b) and a==b if type(a) is bool or type(b) is bool
             else Fraction(str(a))==Fraction(str(b))) for a,b in zip(left,right))
    except (ValueError,ArithmeticError):
        return False


def _denied(exc):
    f=failure(exc)
    return dict(status='REFUTED' if f['status']=='REFUTED' else 'UNKNOWN',cause=f['cause'],
                reason=f['cause'],conflicts=[dict(field=f['cause'],reason=f['reason'])],
                primary_result=None,independent_result=None)


def compare(left,right,stem,original=None):
    """Compatibility path for two archived SMT graphs. Neither counts as an event wire."""
    try:
        c=extract_request(stem)
        program=ground(stem)
        checks=[certify(g,program,c) for g in (left,right)]
        return dict(status='VERIFIED',conflicts=[],primary_result=checks[0][2],
                    independent_result=checks[1][2],wave12_perturbation=checks[0][1],
                    second_source_check=checks[1][1])
    except ERRORS as exc:
        return _denied(exc)


def compile_math_pair(ask,stage,stem,options=None,*,open_transport=None):
    """At most one targeted retry of the declarative wire, no peer diagnostics.

    The deterministic simulator has no repair mechanism. The independent
    graph is an export for native DAG and pedagogy consumers, never the source
    of the event sequence or of its numerical result.
    """
    attempts={'primary':[],'independent':[]}
    pair=dict(primary=None,independent=None,compilation_attempts=attempts)
    if open_transport is not None:
        from .open_domain_screen import route
        from .open_domain import compile_open
        decision=route(stem,options)
        if decision["route"]=="reject":
            pair["alignment"]=_denied(FidelityError("uncertain_source",decision["reason"]))
            return pair
        if decision["route"]=="open_domain":
            if options:
                pair["alignment"]=_denied(FidelityError("uncertain_source","unsupported choice projection"))
                return pair
            return compile_open(stem,open_transport)
    try:
        request=extract_request(stem,options)
        pair['request_contract']=request.to_dict()
        program=ground(stem,options)
        right,rr=event_graph(program,stem)
        attempts['independent'].append(dict(stage=stage+'/events',admitted=True,
            engine='Python Fraction events v1',graph_sha256=right.sha256))
    except ERRORS as exc:
        pair['alignment']=_denied(exc)
        attempts['independent'].append(dict(stage=stage+'/events',admitted=False,**failure(exc)))
        return pair

    feedback=None
    for trial in range(2):
        key=stage+'/primary'+('/repair_1' if trial else '')
        try:
            # A fresh public packet, even if a previous callback mutated its input.
            raw=ask(key,native.DECLARATIVE,native.compiler_packet(stem,json.loads(request.options_json),feedback))
            if isinstance(raw,ExecutableProblemGraph):  # captured-wire CPU transport
                g=raw
            else:
                from .wave11_ir import validated_graph
                g=validated_graph(raw,stem,options)
            left,proof,lr=certify(g,program,request)
            if not same_slots(lr['answers'],rr['answers']):
                raise FidelityError('wrong_projection','ordered answer mismatch')
        except ERRORS as exc:
            f=failure(exc)
            attempts['primary'].append(dict(stage=key,admitted=False,diagnostic=f['reason'],cause=f['cause']))
            pair['alignment']=_denied(exc)
            # Only a source or local wire diagnostic may enter a retry.
            feedback=f['cause']+' — recheck the public source and your own declarations, bounds and ordered outputs.'
            if isinstance(exc,InvalidModelReply) and 'budget' in str(exc):
                pair['alignment']['reason']='budget_exhaustion'
                break
        else:
            attempts['primary'].append(dict(stage=key,admitted=True,graph_sha256=left.sha256))
            pair.update(primary=left.to_dict(),independent=right.to_dict(),
                        alignment=dict(status='VERIFIED',conflicts=[],primary_result=lr,
                            independent_result=rr,wave12_perturbation=proof,
                            engines=['declarative native SMT','independent Fraction event simulator']))
            return attach_pedagogy(None,stage,pair)
    return pair
