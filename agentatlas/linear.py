"""Conservative equivalence keys for a single affine inequality over integers.
Only simple identifiers, integer constants, parentheses, +/- and constant * affine.
No evaluation of Python code or calls. Outside this grammar return None.
"""
import ast, math, re
from .logic import clean

def plus(x,y,w=1):
    out=x.copy()
    for a,v in y.items():out[a]=out.get(a,0)+w*v
    return {a:v for a,v in out.items() if v}

def poly(n):
    if isinstance(n,ast.Name):return {n.id:1}
    if isinstance(n,ast.Constant) and type(n.value)==int:return {'':n.value} if n.value else {}
    if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)):
        return plus({},poly(n.operand),-1 if isinstance(n.op,ast.USub) else 1)
    if isinstance(n,ast.BinOp):
        a,b=poly(n.left),poly(n.right)
        if isinstance(n.op,(ast.Add,ast.Sub)):return plus(a,b,-1 if isinstance(n.op,ast.Sub) else 1)
        if isinstance(n.op,ast.Mult):
            if set(a)-{''}:a,b=b,a
            if not set(a)-{''}:return plus({},b,a.get('',0))
    raise ValueError('outside affine grammar')

def integer_key(expr,scope):
    if not scope or not (scope.get('domain')=='integer' or scope.get('域')=='整数'):return
    x=clean(expr).replace('≥','>=').replace('≤','<=')
    if len(x)>350 or not re.fullmatch(r'[A-Za-z_0-9 +*()<>=-]+',x):return
    try:
        n=ast.parse(x,mode='eval').body
        if not isinstance(n,ast.Compare) or len(n.ops)!=1:return
        op=n.ops[0]
        if not isinstance(op,(ast.Gt,ast.GtE,ast.Lt,ast.LtE)):return
        a,b=poly(n.left),poly(n.comparators[0])
        if isinstance(op,(ast.Lt,ast.LtE)):a,b=b,a
        coeff=plus(a,b,-1)
        bound=int(isinstance(op,(ast.Gt,ast.Lt)))-coeff.pop('',0)
        if not coeff:return
        g=math.gcd(*coeff.values())
        # All variable terms are multiples of g; round the RHS up before division.
        return tuple(sorted((k,v//g) for k,v in coeff.items())),-((-bound)//g)
    except (SyntaxError,ValueError,RecursionError):return
