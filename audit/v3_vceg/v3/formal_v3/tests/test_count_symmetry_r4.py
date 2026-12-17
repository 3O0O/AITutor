from dataclasses import replace

from audit.v3_vceg.v3.formal_v3 import (
    ConstraintNode, ExecutableProblemGraph, ObjectiveSpec, RequestedSlot, SymbolSpec,
    verify_dual_formalization_v3,
)


def parts(arity, predicates, stem="Count unordered decompositions."):
    return ExecutableProblemGraph(
        symbols=tuple(SymbolSpec(chr(97+i), "integer", 1, 7) for i in range(arity)),
        constraints=tuple(map(ConstraintNode, predicates)),
        requested_slots=(RequestedSlot("number", "count", stem_span=stem),),
        objective=ObjectiveSpec("count"), stem=stem)


def test_same_unordered_partition_with_different_representatives():
    stem = "把相同的小球分到三个一样的袋子里，有多少种分法？"
    a = parts(3, ["a+b+c==7", "a<=b", "b<=c"], stem)
    b = parts(3, ["a+b+c==7", "c<=a", "a<=b"], stem)
    result = verify_dual_formalization_v3(a, b)
    assert result.aligned
    assert result.primary_result["answers"] == result.independent_result["answers"] == [4]
    assert result.primary_result["certificate"]["unordered_tuples"] == result.independent_result["certificate"]["unordered_tuples"]


def test_cardinality_cannot_hide_another_bag_another_arity_or_duplicates():
    a = parts(2, ["a==1", "b<=2"])
    for b in (parts(2, ["a==1", "2<=b", "b<=3"]),
              parts(3, ["a==1", "c==1", "b<=2"]),
              parts(2, ["a+b==3"])):
        result = verify_dual_formalization_v3(a, b)
        assert result.primary_result["answers"] == result.independent_result["answers"] == [2]
        assert result.status == "REFUTED"


def test_labelled_recipients_and_ordered_vs_unordered_do_not_align():
    labelled = "把相同的物品分给三个人，有多少种方法？"
    a = parts(3, ["a+b+c==7", "a<=b", "b<=c"], labelled)
    b = parts(3, ["a+b+c==7", "a>=b", "b>=c"], labelled)
    assert verify_dual_formalization_v3(a, b).status == "REFUTED"
    a = parts(3, ["a+b+c==7", "a<=b", "b<=c"])
    r = verify_dual_formalization_v3(a, replace(a, constraints=a.constraints[:1]))
    assert (r.primary_result["answers"], r.independent_result["answers"], r.status) == ([4], [15], "REFUTED")
