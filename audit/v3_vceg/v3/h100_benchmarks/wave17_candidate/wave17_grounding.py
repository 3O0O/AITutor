"""Source-bound arithmetic decompositions and proofs for fully defined shortfalls."""
import ast
from collections import Counter
from dataclasses import replace
import re

SHORTFALL = re.compile(r"\bhow many (?:more|additional)\b",re.I)
EXTREMUM = re.compile(r"\b(?:minimum|maximum|least|most|smallest|largest|fewest|greatest)\b",re.I)
ENOUGH = re.compile(r"\benough\b|\bone (?:for|per) (?:each|every)",re.I)

def total_integer_output(graph):
    """Every symbol has an unbounded, sort-preserving defining equality."""
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _remove_defined
    if len(graph.requested_slots)!=1 or any(v.domain!="integer" or v.lower is not None or v.upper is not None or v.values for v in graph.symbols):
        return False
    projected,_=_remove_defined(graph,set())
    if projected.symbols or projected.constraints:return False
    tree=ast.parse(projected.requested_slots[0].expression,mode="eval")
    return all(isinstance(n,(ast.Expression,ast.BinOp,ast.UnaryOp,ast.Constant,ast.Add,ast.Sub,ast.Mult,ast.USub,ast.UAdd))
               and (not isinstance(n,ast.Constant) or type(n.value) is int) for n in ast.walk(tree))

def exact_view(graph):
    """Optimization of a total single-valued integer polynomial is vacuous at every input."""
    if (graph.objective.sense!="minimize" or len(graph.requested_slots)!=1
        or graph.requested_slots[0].expression!=graph.objective.expression
        or not SHORTFALL.search(graph.stem) or not ENOUGH.search(graph.stem) or EXTREMUM.search(graph.stem)
        or not total_integer_output(graph)):
        return graph
    return replace(graph,objective=replace(graph.objective,sense="exact",expression=None))

def shortfall_alignment(left,right,original):
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _align,_remove_defined
    from wave12_grounding import varied_alignment
    from wave11_alignment import same_slots
    if {left.objective.sense,right.objective.sense}!={"exact","minimize"}:
        return None
    views=[exact_view(g) for g in (left,right)]
    if any(g.objective.sense!="exact" or not total_integer_output(g) for g in views):return None
    proof=_align(*views,left.stem)
    if proof["status"]!="VERIFIED":return None
    for side in ("primary_result","independent_result"):
        if original.get(side,{}).get("status")!="VERIFIED" or not same_slots(proof[side]["answers"],original[side]["answers"]):
            return None
    common={v.name for v in views[0].symbols}&{v.name for v in views[1].symbols}
    reduced=[_remove_defined(g,common) for g in views]
    varied=varied_alignment(*(r[0] for r in reduced),left.stem)
    if varied["status"]!="UNSAT":return None
    return dict(original,status="VERIFIED",conflicts=[],wave12_perturbation=varied,
                unique_shortfall=dict(source=[left.sha256,right.sha256],exact_views=[g.sha256 for g in views],
                                  substitutions=[r[1] for r in reduced],native_proof=proof))

PAIR=re.compile(r"\b(first|second|third|fourth|fifth|sixth)\s+(?:(pair)(?: of ([a-z]+))?\s+)?(?:is|are)\s+(\d+)\s+(lb|kg|pound|kilogram)s?\s+(weights?|pounds?|kilograms?)\b",re.I)
def expand_pair_subtotals(wire,stem):
    """Decompose an entire addition of uniquely matched, enumerated pair weights."""
    entries=list(PAIR.finditer(stem))
    ordinals="first second third fourth fifth sixth".split()
    if (re.search(r"\b(?:except|instead|extra|missing|without|not|additional)\b",stem,re.I) or len(entries)<2 or [m[1].lower() for m in entries]!=ordinals[:len(entries)]
        or not entries[0][3] or any(m[3] and m[3]!=entries[0][3] for m in entries)
        or not re.search(r"\b(?:total|entire|altogether|combined)\b",stem,re.I)
        or not re.search(r"\bweigh(?:t)?\b",stem,re.I)
        or any(m[5].lower()!=entries[0][5].lower() for m in entries)):
        return wire
    weights=[int(m[4]) for m in entries]
    if len(set(weights))!=len(weights) or Counter(re.findall(r"\d+",stem))!=Counter(m[4] for m in entries):return wire
    def leaves(n):
        if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Add):return leaves(n.left)+leaves(n.right)
        return [n.value] if isinstance(n,ast.Constant) and type(n.value) is int else [None]
    if len(wire["constraints"])!=1 or len(wire["requested"])!=1:return wire
    eq=ast.parse(wire["constraints"][0],mode="eval").body
    if not isinstance(eq,ast.Compare) or len(eq.ops)!=1 or not isinstance(eq.ops[0],ast.Eq):return wire
    for name,expr in ((eq.left,eq.comparators[0]),(eq.comparators[0],eq.left)):
        if isinstance(name,ast.Name) and name.id==wire["requested"][0] and Counter(leaves(expr))==Counter(2*w for w in weights):
            return dict(wire,constraints=[name.id+" == "+" + ".join(f"(2 * {w})" for w in weights)])
    return wire

FRAC=r"(?:(?:a |one )?(third|quarter|half)|one (fourth))"
SALE=re.compile(r"\b(?:sold|gave away) "+FRAC+r" of (?:her|his|their|the) ([a-z]+(?: [a-z]+)?) (?:at|to) [^,.!?]+,\s*(\d+) more (?:at|to) [^,.!?]+,\s*and "+FRAC+r" of what was left\b",re.I)
def complement_plan(path,stem,history,tainted):
    from audit.v3_vceg.v3.formal_v3.ir import ExecutableProblemGraph,SymbolSpec
    from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat
    from audit.v3_vceg.v3.gate1_v3.flat_math_v3 import _graph
    from audit.v3_vceg.v3.formal_v3.dag_solution_graph import synthesize_dag
    from audit.v3_vceg.v3.formal_v3.work_left_guard import check_work_left
    if not tainted or not path.get("executable_graph") or not re.search(r"how many did (?:he|she|they) start with\b",stem,re.I):return {}
    sales=list(SALE.finditer(stem))
    if len(sales)!=1:return {}
    sale=sales[0];noun=sale[3]
    last=re.search(r"\bhas (\d+) "+re.escape(noun)+r" left\b",stem[sale.end():],re.I)
    g=ExecutableProblemGraph.from_dict(path["executable_graph"])
    if not last or g.objective.sense!="exact" or len(g.symbols)!=1 or len(g.constraints)!=1 or len(g.requested_slots)!=1:return {}
    x=g.requested_slots[0].expression
    if x!=g.symbols[0].name:return {}
    eq=ast.parse(g.constraints[0].expression,mode="eval").body
    if not isinstance(eq,ast.Compare) or len(eq.ops)!=1 or not isinstance(eq.ops[0],ast.Eq):return {}
    den={"third":3,"quarter":4,"fourth":4,"half":2}
    a,b=(den[(sale[1] or sale[2]).lower()],den[(sale[5] or sale[6]).lower()])
    for value,formula in ((eq.left,eq.comparators[0]),(eq.comparators[0],eq.left)):
        if not isinstance(value,ast.Constant) or value.value!=int(last[1]):continue
        # For every starting inventory, the complete sequence of source-bound
        # transactions must reproduce this wire's remaining-inventory expression.
        expr=f"(({x} * (1 - 1/{a}) - {int(sale[4])}) * (1 - 1/{b}))"
        proof=check_sat((SymbolSpec(x,"real"),),[f"({ast.unparse(formula)}) != {expr}"],timeout_ms=1500)
        if proof.status!="UNSAT":continue
        term=f"1 - 1/{a}"
        w=dict(reason="fraction of initial stock retained",mode="expression",variables=[],constraints=[],
               requested=[term],objective=dict(kind="exact",expr=None))
        dag=synthesize_dag(_graph(w,stem,False))
        guard=check_work_left(dag.solution,dag.public_facts,history,"",protected_answers=dag.protected_answers,
                              coverage_complete=True,public_stem=stem)
        if guard.status!="MEANINGFUL_WORK_PRESERVED":continue
        question=f"What fraction of the starting {noun} remained just after the first sale?"
        return {("certified_calculation","retained fraction",noun,a):dict(operation="certified_calculation",
            terms=(question,),lead=f"Consider the first transfer of {noun}.",source_span=sale.span(),
            subgoal_receipt=guard.to_dict(),calculation_guard=(dag.solution,dag.protected_answers),calculation_facts=dag.public_facts,
            arithmetic_expression=term,whole_inventory_identity=proof.to_dict(),expanded_inventory=expr,original=g.sha256)}
    return {}

def check_mod_domains(wire,stem):
    """A proposed integer annotation alone cannot justify modular arithmetic over a public real."""
    for expr in (*wire["constraints"],*wire["requested"],wire["objective"].get("expr") or ""):
        if "%" not in expr:continue
        for op in ast.walk(ast.parse(expr,mode="eval")):
            if not isinstance(op,ast.BinOp) or not isinstance(op.op,ast.Mod):continue
            for ref in ast.walk(op):
                if not isinstance(ref,ast.Name):continue
                var=r"\b"+re.escape(ref.id)+r"\b"
                declared=(r"(?:integers?|divisors?|dividends?|remainders?)\s+\$?"+var+
                          r"|"+var+r"\$?\s+(?:(?:is|be|as)\s+)(?:an? |the )?(?:positive |nonnegative )?(?:integer|divisor|dividend|remainder)\b"+
                          r"|(?:整数|正整数|除数|被除数|余数)\s*\$?"+var+r"|"+var+r"\$?\s*(?:是|为)(?:正整数|整数|除数|被除数|余数)"+
                          r"|"+var+r"\s+(?:is divisible by|modulo|mod)\b")
                if not re.search(declared,stem,re.I):
                    raise ValueError(f"Mod operand {ref.id} lacks an explicit public integer or divisibility binding; do not narrow its domain.")
