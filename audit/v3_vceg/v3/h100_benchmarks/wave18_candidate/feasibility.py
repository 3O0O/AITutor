"""Independent relation checks before optimizing or cancelling denominators."""
import ast

from audit.v3_vceg.v3.formal_v3.ir import SymbolSpec
from audit.v3_vceg.v3.formal_v3.sandbox_solver import check_sat
from .slot_schema import FidelityError


def compare_domains(symbols, domain, source, candidate):
    """Non-vacuity and both inclusions, over observable (never guessed) axes."""
    if not domain:
        raise FidelityError('domain','empty parameter domain')
    queries={'legal':source, 'model':candidate,
             'lost':f'({source}) and not ({candidate})',
             'spurious':f'({candidate}) and not ({source})'}
    records={}
    for label,query in queries.items():
        result=check_sat(symbols,[*domain,query],timeout_ms=2000)
        if result.status=='UNKNOWN':
            raise FidelityError('uncertain_source','inconclusive feasibility check')
        records[label]=dict(query=query,status=result.status,witness=result.to_dict()['witness'])
    return records


def division_domains(graph,program,c):
    """Check actual residue-coordinate inequalities, including the extrema's interior.

    Calling convention requires the inverse grammar to have checked the syntax,
    roles and exact objective first. The only elided coordinate in the free
    dividend case has the total constructive lift N = d*q+r.
    """
    if c.family not in ('dividend','divisor'):
        return None
    scope=[SymbolSpec(name,'integer') for name in ('d','r','q','N')]
    domain=['d > 0','r >= 0','q >= 0','N == d*q + r']
    if c.family=='divisor' and 'dividend' in c.facts:
        domain+=['N == '+str(c.facts['dividend']), 'q == '+str(c.facts['quotient'])]
    source='r < d'
    if '0 < r < d' in c.obligations:
        source+=' and r > 0'
    var,=graph.symbols
    role='r' if c.family=='dividend' else 'd'
    constraints=[]
    if var.lower is not None:
        constraints.append(f'{role} >= {var.lower}')
    for clause in graph.constraints:
        # Equality to a fixed public dividend was already checked exactly.
        if '==' in clause.expression:
            continue
        class Bind(ast.NodeTransformer):
            def visit_Name(self,node):
                if node.id!=var.name:
                    raise FidelityError('unbound_symbol','unknown division coordinate')
                return ast.Name(role,ast.Load())
            def visit_Constant(self,node):
                if c.family=='divisor' and node.value==c.facts['remainder']:
                    return ast.Name('r',ast.Load())
                if c.family=='dividend' and node.value==c.facts['divisor']:
                    return ast.Name('d',ast.Load())
                return node
        constraints.append(ast.unparse(Bind().visit(ast.parse(clause.expression,mode='eval'))))
    relation=' and '.join(f'({x})' for x in constraints)
    events='d >= r + 1'
    if program.steps[-1].operation=='largest_positive':
        events+=' and r >= 1'
    results={}
    for side,model in [('declarative',relation),('events',events)]:
        records=compare_domains(tuple(scope),domain,source,model)
        if any(x['status']!=('SAT' if k in ('legal','model') else 'UNSAT') for k,x in records.items()):
            raise FidelityError('domain','lost or spurious legal division assignment')
        results[side]=records
    return dict(axes=['d','r','q','N'],domain=domain,checks=results)


def scalar_variation(source,proposed,expression):
    """Small unary falsifier, x real. Preserve every pole before cancellation."""
    from .wave12_grounding import rational_difference
    parsed=ast.parse(expression,mode='eval')
    if any(not isinstance(n,(ast.Expression,ast.Name,ast.Load,ast.BinOp,ast.Add,ast.Sub,
                            ast.Mult,ast.Div,ast.Constant)) or
           isinstance(n,ast.Name) and n.id!='x' or
           isinstance(n,ast.Constant) and type(n.value) is not int for n in ast.walk(parsed)):
        raise FidelityError('unsupported_constraint','outside the scalar arithmetic fragment')
    excluded=[ast.unparse(n.right) for n in ast.walk(parsed) if isinstance(n,ast.BinOp) and isinstance(n.op,ast.Div)]
    model=' and '.join([f'({proposed})',*(f'({term}) != 0' for term in excluded)])
    # Keep x observable, with an explicitly named comparison universe.
    scope=(SymbolSpec('x','real'),)
    checks=compare_domains(scope,['x >= 0'],source,model)
    both=check_sat(scope,['x >= 0',source,model,rational_difference(['x',expression])],timeout_ms=2000)
    return dict(checks=checks,excluded_denominators=excluded,difference=both.status)
