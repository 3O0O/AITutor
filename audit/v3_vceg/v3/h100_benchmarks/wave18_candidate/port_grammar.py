"""Constrain the wire format of blind compilers and current-problem edit proposals."""
from .model_json import loads
import re
from functools import lru_cache


def record(fields):
    return {"type":"object","properties":fields,"required":list(fields),"additionalProperties":False}


def array(items):
    return {"type":"array","items":items}


def choice(*values):
    return {"type":"string","enum":list(values)}


STRING={"type":"string"}
NULL={"type":"null"}
BOUND={"anyOf":[{"type":"number"},NULL]}
VARIABLE=record({"name":STRING,"domain":choice("int","nonneg_int","pos_int","real","bool"),
                 "lb":BOUND,"ub":BOUND})
ABSTAIN=record({"abstain":STRING})
# The frozen edit validator counts Unicode characters after stripping the reply.
QUESTION = {"type": "string", "minLength": 1, "maxLength": 100}
EDIT = {"anyOf": [
    record({"unit": {"type": "integer"}, "operation": choice("REPLACE_UNIT"), "question": QUESTION}),
    ABSTAIN,
]}


def compiler_object(modes, kinds, expression):
    return record({"reason":STRING,"mode":choice(*modes),"variables":array(VARIABLE),
                   "constraints":array(STRING),"objective":record({"kind":choice(*kinds),"expr":expression}),
                   "requested":array(STRING)})


COMPILER={"anyOf":[compiler_object(("equations","expression"),("exact",),NULL),
                   compiler_object(("optimize",),("maximize","minimize"),STRING),
                   compiler_object(("count_tuples",),("count",),NULL),
                   record({"unsupported":STRING})]}


def schema_for(system, stage):
    if "You are the declarative compiler." in system or "You are the independent relational compiler." in system:
        return COMPILER
    if stage.startswith("rewrite/current"):
        return EDIT
    return None


@lru_cache(maxsize=2)
def tokenizer_data(tokenizer):
    from lmformatenforcer.integrations.transformers import build_token_enforcer_tokenizer_data
    return build_token_enforcer_tokenizer_data(tokenizer)


def wire_parser(tokenizer, schema):
    from lmformatenforcer import CharacterLevelParserConfig, JsonSchemaParser
    config = CharacterLevelParserConfig(alphabet=tokenizer_data(tokenizer).tokenizer_alphabet)
    return JsonSchemaParser(schema, config=config)


def allowed_tokens(tokenizer, schema, *, cap=None, prompt_length=None, device=None):
    from .writer_cfg import BACK, Prefix, Writer
    if isinstance(schema, Writer) or schema == BACK:
        maximum = 96 if schema == BACK else 384
        if cap is not None and not 0 < cap <= maximum:
            raise ValueError("invalid constrained budget")
        return Prefix(tokenizer, schema, cap or maximum, prompt_length=prompt_length, device=device)
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    return build_transformers_prefix_allowed_tokens_fn(tokenizer_data(tokenizer),wire_parser(tokenizer, schema))


def read_object(wire):
    obj = loads(wire)
    if not isinstance(obj, dict):
        raise ValueError("expected a JSON object")
    return obj, "fenced" if "```" in wire else "plain"


def native_domains(obj):
    """Translate spelled-out scalar domains, retaining the entire feasible set."""
    variables=obj.get("variables")
    constraints=obj.get("constraints")
    if not isinstance(variables,list) or not isinstance(constraints,list):
        return obj
    aliases={"integer":("int",None),"boolean":("bool",None),
             "positive_integer":("pos_int",None),"nonnegative_integer":("nonneg_int",None),
             "positive_real":("real","> 0"),"pos_real":("real","> 0"),
             "nonnegative_real":("real",">= 0"),"nonneg_real":("real",">= 0")}
    converted=[]
    constraints=list(constraints)
    for var in variables:
        if not isinstance(var,dict):
            return obj
        label=re.sub(r"[ -]+","_",str(var.get("domain","")).lower())
        if label in aliases and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*",str(var.get("name",""))):
            domain,bound=aliases[label]
            var=dict(var,domain=domain)
            if bound is not None:
                constraints.append(var["name"]+" "+bound)
        converted.append(var)
    return dict(obj,variables=converted,constraints=constraints)


def native_compiler_object(obj):
    """Expand a single model-selected goal into the equivalent native tagged union."""
    if "goal" not in obj:
        return native_domains(obj)
    if obj["goal"]=="public_arithmetic":
        if set(obj)!={"reason","goal","requested"}:
            raise ValueError("a closed arithmetic model cannot contain variables, constraints or an objective")
        return dict(reason=obj["reason"],mode="expression",variables=[],constraints=[],
                    objective={"kind":"exact","expr":None},requested=obj["requested"])
    base={"reason","goal","variables","constraints","requested"}
    if set(obj) not in (base,base|{"objective_expr"}):
        raise ValueError("unexpected or missing compiler field")
    goal=obj["goal"]
    requested=obj["requested"]
    if goal in ("expression","equations","count_tuples"):
        if obj.get("objective_expr") is not None:
            raise ValueError("exact/count goals cannot carry an extremum")
        mode,kind,expr=goal,("count" if goal=="count_tuples" else "exact"),None
    elif goal in ("maximize","minimize"):
        expr=obj.get("objective_expr")
        if not isinstance(expr,str) or not expr.strip():
            raise ValueError("an extremum needs the model's objective expression")
        names={v.get("name") for v in obj["variables"] if isinstance(v,dict) and isinstance(v.get("name"),str)} if isinstance(obj["variables"],list) else set()
        if requested==["$objective"] or (requested==["objective_expr"] and "objective_expr" not in names):
            requested=[expr]
        mode,kind="optimize",goal
    else:
        raise ValueError("unknown goal")
    return native_domains(dict(reason=obj["reason"],mode=mode,variables=obj["variables"],constraints=obj["constraints"],
                               objective=dict(kind=kind,expr=expr),requested=requested))
