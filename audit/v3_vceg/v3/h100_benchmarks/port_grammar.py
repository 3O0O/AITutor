"""Constrain the wire format of blind compilers and current-problem edit proposals."""
import json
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


def allowed_tokens(tokenizer, schema):
    from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
    return build_transformers_prefix_allowed_tokens_fn(tokenizer_data(tokenizer),wire_parser(tokenizer, schema))


def unique_keys(pairs):
    output = {}
    for key,value in pairs:
        if key in output:
            raise ValueError("duplicate key")
        output[key]=value
    return output


def reject_number(_):
    raise ValueError("non-finite JSON number")


def without_line_comments(text):
    """Remove JSONC line comments outside quoted strings without changing field values."""
    result=[]
    index=0
    quoted=escaped=False
    while index<len(text):
        char=text[index]
        if not quoted and text.startswith("//",index):
            result.append(" ")
            index+=2
            while index<len(text) and text[index] not in "\r\n":
                index+=1
            continue
        result.append(char)
        if quoted and escaped:
            escaped=False
        elif quoted and char=="\\":
            escaped=True
        elif char=='"':
            quoted=not quoted
        index+=1
    if quoted:
        raise ValueError("unterminated JSON string")
    return "".join(result)


def read_object(wire):
    text=wire.strip()
    style="plain"
    # Accept a single explicitly delimited JSON answer with prose outside it.
    # A second object or code block makes the response ambiguous.
    if "```" in text:
        fenced=re.fullmatch(r"([^{}`]*?)```(?:json)?\s*\n(.*?)\n\s*```([^{}`]*)",text,re.I|re.S)
        if not fenced or "```" in fenced[2]:
            raise ValueError("ambiguous or incomplete fenced JSON")
        text=fenced[2].strip()
        style="fenced"
    try:
        obj=json.loads(text,object_pairs_hook=unique_keys,parse_constant=reject_number)
    except json.JSONDecodeError:
        cleaned=without_line_comments(text)
        if cleaned==text:
            raise
        obj=json.loads(cleaned,object_pairs_hook=unique_keys,parse_constant=reject_number)
        style+="_jsonc"
    if not isinstance(obj,dict):
        raise ValueError("expected a JSON object")
    return obj,style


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
