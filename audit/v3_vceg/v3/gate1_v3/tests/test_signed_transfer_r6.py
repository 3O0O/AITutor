from dataclasses import replace

from audit.v3_vceg.v3.formal_v3 import SymbolSpec
from audit.v3_vceg.v3.gate1_v3.pedagogy_r3 import _selector_levels
from audit.v3_vceg.v3.gate1_v3.tests.test_pedagogy_r3 import graph, pair, transfer


def test_signed_coefficients_preserve_place_order_and_transfer_to_binary_product():
    stem = "9 3 5 7 = 8"
    names = ["s3", "s5", "s7"]
    signs = [SymbolSpec(k,"integer",-1,1) for k in names]
    source = graph(signs, ["9+3*s3+5*s5+7*s7==8", *(k+"**2==1" for k in names)],
                   ["s7","s3","s5"], stem=stem)
    bits = [SymbolSpec(k,"integer",0,1) for k in names]
    product = "(1+2*s3)*(1+4*s5)*(1+6*s7)"
    target = graph(bits, ["9+3*(1-2*s3)+5*(1-2*s5)+7*(1-2*s7)==8"],[product],"maximize",product,stem)
    a,b = pair(source),pair(target)
    assert a["pedagogy"]["primary"]["solver_result"]["answers"] == [1,-1,-1]
    assert transfer(a,b)[0].operation == "signed_balance"
    assert _selector_levels(replace(source,constraints=())) is None
