"""Make two independent public specifications and lower each into the native IR."""
import hashlib
import json
import os
import re
import time

from audit.v3_vceg.v3.gate1_v3.transport_v3 import InvalidModelReply
from wave5_wire import math_wire
from wave11_ir import canonicalize
from wave15_targets import symbolic_remainder_bounds
from wave13_tex import normalize, json_text
from wave11_ir import validate_expressions
from wave12_literals import check as check_literals, DerivedConstant, count_question

GENERAL = "Qwen2.5-7B-Instruct"
MATH = "Qwen2.5-Math-7B-Instruct"
FIELDS = {"reason","mode","variables","constraints","objective","requested"}
MODELS = {"primary":MATH,"independent":MATH}
ROLES = {"primary":"Forward declarative system. Read left to right. Assign ASCII names to public quantities and record their equations in source order. End with TARGET_VARIABLE: <name> for the exact unknown in the final question, never a given quantity.",
         "independent":"Backward functional decomposition. Start with the quantity in the last question. Define goal, then recursively express each needed input from earlier givens using separate descriptive names."}
LITERALS = " NO MENTAL ARITHMETIC. Preserve each public magnitude verbatim. Every calculated quantity must be an unevaluated expression of the givens. No new numeric literals except justified unit conversions or structural constants. A named subtotal must have a symbolic definition. Never request a given or a truth value."
SPEC = (
    "Write a concise mathematical specification in at most four short lines: givens with units; "
    "variables; unevaluated equations or arithmetic; exact requested quantity with its scope and unit. "
    "Read counts, rates, changes of ownership and fractions of a remainder literally. Distinguish each from total. "
    "Use short ASCII variable names. Include only relations justified by the public problem. "
    "Preserve every required operation, do not solve or evaluate the final answer. Use plain math prose. "
    "Final check: reread the last question. Name its target and unit: initial versus remaining, each versus total, pair versus individual, daily versus per meal. Never bind the unknown target to a copied given; express how the givens determine it. "
    "If an essential figure or choice is missing, respond only UNAVAILABLE_DIAGRAM."
)
LOWER = r"""Translate the supplied specification faithfully. Emit one compact JSON object containing exactly reason, mode, variables, constraints, objective, requested. No commentary or Markdown. Never supply a computed answer as a given. Put sourced arithmetic on the right side of an equation for a declared target variable. Direct arithmetic uses mode equations; ALWAYS emit requested as a JSON array of declared numeric variable-name strings, even for one variable: "requested":["var_name"]. NEVER use a bare string. For several asked quantities keep their order. For exact values use objective {"kind":"exact","expr":null}. Declare each variable as {"name":"x","domain":"real","lb":null,"ub":null}; use int, pos_int, nonneg_int or bool only when justified. Constraints are separate ASCII strings: explicit *, **, ==, <=, >=; convert \frac{a}{b} to (a)/(b), and x \equiv r \pmod{n} to Mod(x,n)==r with integer operands. For mode optimize, objective.kind is minimize or maximize. Only when counting satisfying assignments use count_tuples, kind count, expr null and requested ["count"]. A scalar number of objects uses equations with kind exact, never count_tuples. For a single scalar extremum declare a value variable equal to the objective expression, set objective.expr to that variable and request just that variable, never the attaining inputs. For a sum of roots request a variable for the proved complete sum, never a predicate or individual witness. Keep the original feasible set and target. domain MUST be one of int, pos_int, nonneg_int, real, bool. Preserve positivity with an explicit inequality. Emit zero backslashes in the JSON. Use explicit * between every coefficient and variable, and publicly justified integer domains for divisibility. Translate Chinese or English identically."""
LOWER += r" Use zero backslashes even in reason. In ASCII, \cdot and \times mean *, \frac{a}{b} means (a)/(b), and Mod(a,m) requires publicly justified integer operands. Put equations in constraints and numeric quantities in requested. Use count_tuples only when counting satisfying assignments."

def repair_message(error):
    lower=error.lower()
    if r"invalid \escape" in lower:
        return r"JSON failed Invalid \escape: rewrite using pure ASCII math with ZERO backslashes"
    if ("mod" in lower and "integer" in lower):
        return "Variables inside Mod(...) must have domain 'int'; do not narrow a public real domain. If unjustified, abstain."
    if "undeclared symbol" in lower:
        return error+" Declare this symbol with its publicly stated domain and keep its equation, or consistently substitute its existing definition. Do not assume integrality."
    if "underconstrained" in lower:
        return "UNDERCONSTRAINED: express the requested aggregate using the stated equations; eliminate free nuisance quantities. Do not guess values."
    if "expected expression array" in lower:
        return 'Emit requested as a JSON array, for example ["x"] for one declared variable. Constraints must also be an array of strings.'
    if "count_tuples" in lower:
        return 'count_tuples counts full assignments and requires requested ["count"]. For a scalar number of objects use mode equations, objective {"kind":"exact","expr":null} and requested ["asked_variable"]. For an extremum preserve optimize and request only its value.'
    return error

LOWER += LITERALS + " Return a short plain ASCII reason such as model relation. Write scalar counts with exact; count_tuples is only for ways or solutions. Preserve operand structure in both constraints and projection."
PREFIX='{"reason":'
FIGURE=re.compile(r"question_\d+-image_\d+|<img\b",re.I)

def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()

def distinct(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError("duplicate JSON field")
        result[key]=value
    return result

def ascii_expression(expr):
    if not isinstance(expr,str):raise ValueError("expected expression string")
    expr=normalize(expr)
    expr=re.sub(r"\\(?:cdot|times)(?![A-Za-z])","*",expr)
    expr=re.sub(r"\\(?:leq?|leqslant)(?![A-Za-z])", "<=",expr)
    expr=re.sub(r"\\(?:geq?|geqslant)(?![A-Za-z])", ">=",expr)
    expr=re.sub(r"\\(?:left|right)(?=[()])","",expr)
    fraction=re.compile(r"\\(?:dfrac|tfrac|frac)\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
    while fraction.search(expr):
        expr=fraction.sub(r"((\1)/(\2))",expr)
    if r"\equiv" in expr:
        match=re.fullmatch(r"\s*(.+?)\s*\\equiv\s*(.+?)\s*\\pmod\s*\{([^{}]+)\}\s*",expr)
        if not match:raise ValueError("unsupported congruence syntax")
        # A congruence is true iff the difference is divisible, even for noncanonical residues.
        left,right,modulus=match.groups()
        expr=f"Mod(({left})-({right}),({modulus})) == 0"
    if not expr.isascii() or "\\" in expr:raise ValueError("unsupported mathematical typesetting")
    return expr

def parse_wire(text,spec="",stem=None):
    raw=json.loads(text,object_pairs_hook=distinct,parse_constant=lambda v: (_ for _ in ()).throw(ValueError(v)))
    if not isinstance(raw,dict) or set(raw)!=FIELDS:raise ValueError("expected exactly six flat IR fields")
    projection=raw["requested"]
    if isinstance(projection,str) and projection.strip():
        raw["requested"]=[projection]
    if stem is not None and (raw["mode"]=="count_tuples" or
            isinstance(raw["objective"],dict) and raw["objective"].get("kind")=="count") and not count_question(stem):
        from wave15_targets import is_scalar_question
        req=raw["requested"]
        declarations=raw["variables"]
        numeric={v["name"] for v in declarations if isinstance(v,dict) and isinstance(v.get("name"),str)
                 and v.get("domain") in ("int","real","pos_int","nonneg_int")} if isinstance(declarations,list) else set()
        # Only correct a redundant mode label when the complete wire already
        # names one declared scalar and carries no optimizing/counting expression.
        plain_scalar=(is_scalar_question(stem)
                      and not re.search(r"ways?|solutions?|tuples?|combinations?|arrangements?|permutations?|paths?|assignments?|pairs? of integers|maximum|minimum|largest|smallest|greatest|least|最[大小少多]|方案|排列|组合|几种|多少种",stem,re.I)
                      and isinstance(req,list) and len(req)==1 and isinstance(req[0],str)
                      and req[0]!="count" and req[0] in numeric
                      and raw["objective"] in ({"kind":"exact","expr":None},{"kind":"count","expr":None}))
        if not plain_scalar:
            raise ValueError("count_tuples cannot project this target; preserve the original objective and request its declared value")
        raw["mode"]="equations"
        raw["objective"]={"kind":"exact","expr":None}
    raw=canonicalize(raw,spec)
    for field in ("constraints","requested"):
        if not isinstance(raw[field],list):raise ValueError("expected expression array")
        raw[field]=[ascii_expression(expr) for expr in raw[field]]
    if not isinstance(raw["variables"],list) or any(not isinstance(v,dict) for v in raw["variables"]):
        raise ValueError("invalid variable declarations")
    obj=raw["objective"]
    if not isinstance(obj,dict) or set(obj)!={"kind","expr"}:raise ValueError("invalid objective")
    if obj["expr"] is not None:obj["expr"]=ascii_expression(obj["expr"])
    if stem:
        final=re.split(r"[。！？；]",stem.rstrip("。！？；．"))[-1]
        directions=set(re.findall(r"最[小少大多]",final))
        senses={"minimize" if word in ("最少","最小") else "maximize" for word in directions}
        if len(senses)==1 and raw["objective"]["kind"]!=next(iter(senses)):
            raise ValueError("The public question explicitly asks to "+next(iter(senses))+"; use optimize with that objective and project its scalar value.")
    wire=math_wire(raw)
    if stem is not None:
        from wave15_targets import check_projection
        from wave12_literals import magnitudes
        check_projection(wire,stem,magnitudes(stem)[0])
        from wave17_grounding import expand_pair_subtotals,check_mod_domains
        check_mod_domains(wire,stem)
        wire=expand_pair_subtotals(wire,stem)
    return wire

class BlindCompiler:
    def __init__(self,transport):
        self.transport=transport
        self.sides={}

    def generate(self,engine,key,instruction,body,prefix,limit):
        messages=[{"role":"system","content":instruction},{"role":"user","content":body}]
        prompt=engine.prompt({"messages":messages})+prefix
        n=len(engine.tokenizer.encode(prompt,add_special_tokens=False))
        log=self.transport.log
        cap=min(384,limit,engine.window-n,self.transport.cap-sum(r["out"] for r in log))
        if cap<=0 or len(log)>=24 or n+sum(r["in"] for r in log)>self.transport.input_cap:
            raise InvalidModelReply("public compilation budget exhausted")
        trace=os.getenv("WAVE4_DIAGNOSTIC")=="1"
        if trace:print(f"call_start {key} model={engine.model_id} input={n} cap={cap} window={engine.window}",flush=True)
        start=time.monotonic()
        result=engine.generate([prompt],cap,[],max_time=12.0)[0]
        row=dict(stage=key,model=engine.model_id,cap=cap,window=engine.window,seconds=time.monotonic()-start,
                 prompt_sha256=sha(prompt),**{"in":result["input_tokens"],"out":result["output_tokens"]})
        if trace:print(f"call_end {key} tokens={row['out']} seconds={row['seconds']:.3f}",flush=True)
        log.append(row)
        return result["text"].strip(),row

    def ask(self,key,payload,limit):
        match=re.search(r"(?:^|/)(primary|independent)(?:/repair_(\d+))?$",key)
        if not match:raise InvalidModelReply("unknown blind role")
        side=match[1]
        stem=payload["stem"]
        choices=payload.get("options") or {}
        public=json.dumps({"problem":stem,"choices":choices},ensure_ascii=False,sort_keys=True)
        identity=(key.split("/repair_")[0],sha(public))
        first=identity not in self.sides
        state=self.sides.setdefault(identity,{"lowerings":0})
        if first:
            if FIGURE.search(public):
                state["unavailable"]=True
                self.transport.log.append(dict(stage=key,adapter_abstention="UNAVAILABLE_DIAGRAM",**{"in":0,"out":0}))
            else:
                engine=self.transport.engine
                if engine.model_id!=GENERAL:raise InvalidModelReply("unexpected general compiler")
                if not hasattr(engine,"blind_compiler"):
                    from run import Engine
                    engine.blind_compiler=Engine(MATH)
                engine=engine.blind_compiler
                if engine.model_id!=MODELS[side]:raise InvalidModelReply("unexpected reasoning model")
                spec,row=self.generate(engine,key+"/spec",ROLES[side]+" "+SPEC+LITERALS,public,"",limit)
                row.update(phase="spec",wire=side,spec_sha256=sha(spec))
                state.update(spec=spec,unavailable=(not spec or "UNAVAILABLE_DIAGRAM" in spec))
        if state.get("unavailable") or "spec" not in state:
            raise InvalidModelReply("specification unavailable")
        if state["lowerings"]>=2 and "original" in state:
            self.transport.log.append(dict(stage=key,soft_repair_fallback="native solver rejected replacement",**{"in":0,"out":0}))
            return state.pop("original")
        if state["lowerings"]>=2:raise InvalidModelReply("lowering retry limit")
        state["lowerings"]+=1
        plain_spec=normalize(state["spec"])
        body=public+"\nIndependent mathematical specification:\n"+plain_spec
        instruction=LOWER
        if state["lowerings"]==2:
            feedback=state.get("error") or payload.get("compiler_feedback")
            if not isinstance(feedback,str) or not feedback:raise InvalidModelReply("no native diagnostic available")
            body="Independent mathematical specification:\n"+plain_spec+"\nNative validator error:\n"+repair_message(feedback)
            instruction+=" Correct the reported error while preserving the specification. Return the complete six-field object."
        text,row=self.generate(self.transport.engine,key+"/lower",instruction,body,PREFIX,limit)
        row.update(phase="lower",wire=side,spec_sha256=sha(state["spec"]),json_parsed=False,flat_ir=False)
        try:
            raw=json_text(PREFIX+text)
            row["json_escape_sanitized"]=raw!=PREFIX+text
            proposal=json.loads(raw,object_pairs_hook=distinct)
            if isinstance(proposal,dict):
                row["requested_json_type"]=type(proposal.get("requested")).__name__
                row["original_mode"]=proposal.get("mode") if isinstance(proposal.get("mode"),str) else None
            row["json_parsed"]=True
            wire=parse_wire(raw,state["spec"],stem)
            row["flat_ir"]=True
            row["validator_started"]=True
            start=time.perf_counter()
            try:
                literal_start=time.perf_counter()
                validate_expressions(wire)
                try:check_literals(wire,stem,retry=state["lowerings"]>1)
                finally:row["literal_check_ms"]=(time.perf_counter()-literal_start)*1000
            finally:
                row["validation_ms"]=(time.perf_counter()-start)*1000
            from wave12_literals import magnitudes
            wire,row["symbolic_bound_repairs"]=symbolic_remainder_bounds(wire,stem,magnitudes(stem)[0])
            row["native_validated"]=True
            state.pop("error",None)
            return wire
        except (TypeError,KeyError,ValueError,SyntaxError,RecursionError) as exc:
            if isinstance(exc,DerivedConstant):
                # Candidate passed structural and numeric validators. Native _side
                # still solves and source-checks it whenever it is restored.
                from wave12_literals import magnitudes
                state["original"],row["fallback_bound_repairs"]=symbolic_remainder_bounds(wire,stem,magnitudes(stem)[0])
            elif "original" in state and state["lowerings"]==2:
                row["wire_error"]=str(exc)[:640]
                row["soft_repair_fallback"]="invalid replacement"
                return state.pop("original")
            row["derived_hint"]=isinstance(exc,DerivedConstant)
            state["error"]=str(exc)
            row["wire_error"]=str(exc)[:640]
            raise InvalidModelReply("invalid flat IR") from exc
