"""Bounded arithmetic interpreter. No eval, string sympification or Python calls from inputs."""
import ast
from itertools import product, chain
from functools import lru_cache
from decimal import Decimal, localcontext
import math
import operator
import re
from fractions import Fraction as F

try:
    import sympy as sp
except ImportError:
    sp = None

OPS = {"=": operator.eq, "==": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}
BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow}


def rational(v):
    s = str(v)
    if len(s) > 80 or not re.fullmatch(r'[+-]?(?:\d+(?:/\d+|\.\d*)?|\.\d+)', s):
        raise ValueError("expected rational")
    return F(s)


def decimal_value(x):
    return x if isinstance(x,Decimal) else Decimal(x.numerator)/Decimal(x.denominator)


def root(x):
    if x<0:
        raise ValueError('negative radical')
    if isinstance(x,F):
        a,b = math.isqrt(x.numerator),math.isqrt(x.denominator)
        if a*a==x.numerator and b*b==x.denominator:
            return F(a,b)
    return decimal_value(x).sqrt()


@lru_cache(maxsize=512)
def _tree(source):
    if not isinstance(source, str) or len(source) > 400 or not source.isascii():
        raise ValueError("expression bounds")
    source = source.replace('^', '**').strip()
    tree = ast.parse(source, mode='eval')
    if sum(1 for _ in ast.walk(tree)) > 100:
        raise ValueError("tree size")

    return source,tree


def expression(source, env, symbolic=False):
    source,tree = _tree(source)
    def visit(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return rational(ast.get_source_segment(source, n))
        if isinstance(n, ast.Name) and re.fullmatch('[a-zA-Z][a-zA-Z0-9_]*', n.id):
            return sp.Symbol(n.id) if symbolic else rational(env[n.id])
        if isinstance(n, ast.UnaryOp) and type(n.op) in (ast.UAdd, ast.USub):
            v = visit(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and type(n.op) in BIN:
            x, y = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.Pow) and (not isinstance(y, F) or y.denominator != 1 or abs(y)>1024):
                raise ValueError("exponent")
            if symbolic and isinstance(n.op, ast.Mod):
                raise ValueError("non-polynomial")
            if isinstance(n.op, ast.Pow):
                if isinstance(x,F) and max(x.numerator.bit_length(), x.denominator.bit_length())*abs(y)>16384:
                    raise ValueError("large power")
                y = int(y)
            elif isinstance(x,Decimal) or isinstance(y,Decimal):
                if isinstance(n.op,ast.Mod):
                    raise ValueError('inexact modulus')
                x,y = decimal_value(x),decimal_value(y)
            value = BIN[type(n.op)](x, y)
            if isinstance(value,Decimal):
                if not value.is_finite() or abs(value.adjusted())>4096:
                    raise ValueError('large decimal')
                return value
            if not symbolic and max(value.numerator.bit_length(), value.denominator.bit_length())>16384:
                raise ValueError("large value")
            return value
        if not symbolic and isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and not n.keywords:
            args = [visit(a) for a in n.args]
            if n.func.id in ('min', 'max', 'abs'):
                return {'min': min, 'max': max, 'abs': abs}[n.func.id](*args)
            if n.func.id=='sqrt' and len(args)==1:
                return root(args[0])
            if args and all(isinstance(x,F) and x.denominator == 1 and 0 <= x <= 1024 for x in args):
                if n.func.id=='perm':
                    if len(args)!=2 or args[1]>args[0]:
                        raise ValueError('permutation domain')
                    return F(math.perm(*map(int,args)))
                return F({'comb': math.comb, 'fact': math.factorial, 'gcd': math.gcd}[n.func.id](*map(int,args)))
        raise ValueError("unsupported syntax")
    with localcontext() as ctx:
        ctx.prec = 60
        return visit(tree.body)


INVALID = (ArithmeticError, ValueError, KeyError, TypeError, AttributeError, SyntaxError, RecursionError)


def parse_relation(test):
    if not isinstance(test,str):
        return test
    if len(test)>810:
        raise ValueError('relation bounds')
    depth = 0
    op = None
    for token in re.finditer(r'\(|\)|<=|>=|!=|==|=|<|>',test):
        if token[0]=='(':
            depth += 1
        elif token[0]==')':
            depth -= 1
        elif depth==0:
            if op:
                raise ValueError('chained relation')
            op = token
        if depth<0:
            raise ValueError('unbalanced relation')
    if depth or not op:
        raise ValueError('expected one relation')
    return dict(lhs=test[:op.start()].strip(),op=op[0],rhs=test[op.end():].strip())


def free_variables(rules):
    names = set()
    for rule in rules:
        rule = parse_relation(rule)
        for side in ('lhs','rhs'):
            _,tree = _tree(rule[side])
            names.update(n.id for n in ast.walk(tree) if isinstance(n,ast.Name))
    return sorted(names-{'min','max','abs','comb','fact','perm','gcd','sqrt'})


GRID = (-3,-2,-1,1,2,3,4,'1/2','1/3')


def supplemental(names,premises):
    for values in product(GRID,repeat=len(names)):
        yield dict(zip(names,values))
    # Fit a linear or quadratic residual in one coordinate. These are candidate
    # generators only. Every root goes back through all original premises.
    for rule in premises:
        if rule['op'] not in ('=','=='):
            continue
        variables = free_variables([rule])
        for name in variables:
            rest = [n for n in names if n!=name]
            for values in product(GRID,repeat=len(rest)):
                point = dict(zip(rest,values))
                try:
                    def residual(v):
                        env = {**point,name:v}
                        return expression(rule['lhs'],env)-expression(rule['rhs'],env)
                    c,plus,minus = map(residual,(0,1,-1))
                    if not all(isinstance(x,F) for x in (c,plus,minus)):
                        continue
                    a,b = (plus+minus)/2-c,(plus-minus)/2
                    if a:
                        d = root(b*b-4*a*c)
                        if not isinstance(d,F):
                            continue
                        roots = ((-b+d)/(2*a),(-b-d)/(2*a))
                    elif b:
                        roots = (-c/b,)
                    else:
                        continue
                    for x in roots:
                        if len(str(x))<=80:
                            yield {**point,name:int(x) if x.denominator==1 else str(x)}
                except INVALID:
                    continue


def relation(test,point):
    test = parse_relation(test)
    lhs,op,rhs = (test[k] for k in ('lhs','op','rhs'))
    a,b = expression(lhs,point),expression(rhs,point)
    approximate = isinstance(a,Decimal) or isinstance(b,Decimal)
    if approximate:
        with localcontext() as ctx:
            ctx.prec = 60
            a,b = decimal_value(a),decimal_value(b)
            if abs(a-b)<=Decimal('1e-18'):
                return OPS[op](0,0),a,b,True
    return OPS[op](a,b),a,b,approximate


def check(spec, *, augment=True):
    """Only admissible substitutions count. Sample agreement is not a proof."""
    def result(status, detail='', **extra):
        return dict(sympy_status=status, discrepancy=detail, **extra)
    try:
        if isinstance(spec,str):
            spec = dict(assertion=spec)
        test = parse_relation(spec.get('assertion',spec))
        premises = spec.get('premises',[])
        points = spec.get('points',[])
        if type(points)!=list or len(points)>1024 or type(premises)!=list or len(premises)>32:
            raise ValueError('bad check')
        premises = [parse_relation(p) for p in premises]
        names = free_variables([test,*premises])
        required = set(names)
        if not names and not points:
            points = [{}]
        extra = supplemental(names,premises) if augment and 1<=len(names)<=3 else ()
        undefined = approximate = False
        admitted = 0
        for index,point in enumerate(chain(points,extra)):
            if type(point)!=dict:
                raise ValueError('bad point')
            if not required <= point.keys():
                continue
            try:
                if not all(relation(rule,point)[0] for rule in premises):
                    continue
            except INVALID:
                continue
            try:
                ok,a,b,numeric = relation(test,point)
            except INVALID:
                if index<len(points):
                    undefined = True
                continue
            admitted += 1
            approximate |= numeric
            if not ok:
                return result('contradicted',f"At {point}, {a} {test['op']} {b} is false.",
                              counterexample=point,points_checked=admitted)
        if not admitted and not undefined:
            return result('not_applicable','No supplied point satisfied the premises.')
        if undefined:
            return result('not_applicable','Undefined or unsupported at an admissible point.')
        evidence = '60-digit radical comparison' if approximate else 'exact substitution'
        if sp is not None and test['op'] in ('=', '==') and points and points[0] and not approximate:
            try:
                if expression(test['lhs'],{},True)==expression(test['rhs'],{},True):
                    evidence += ' and SymPy canonical equality'
            except Exception:
                pass
        return result('verified', evidence=evidence, points_checked=admitted)
    except INVALID:
        return result('not_applicable','Unsupported expression, relation or substitution.')
