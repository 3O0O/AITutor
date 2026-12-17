"""Grounding, solver certificates and dual-alignment regressions on public Gate 0 stems."""

import ast
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import sys
import unittest

from ._gate_cases import gate_spec, linear
from .dual_align import verify_dual_formalization
from .solver_exec import solve_and_verify
from .spec import MathSpec


def changed(spec, **updates):
    data = spec.to_dict()
    data.update(updates)
    return MathSpec.from_dict(data)


def synthetic(family, model, role, *, goal="exact_value", traits=None):
    """A grounded problem envelope for small exhaustive and invalid-model tests."""
    return MathSpec.from_dict(dict(
        problem_id="small", stem="Object Q. Find the requested value.",
        family=family, entities=["Object Q"], quantities=[], goal_polarity=goal,
        requested_quantity=dict(name=role, stem_span="requested value", unit="units"),
        structural_traits=traits or {}, executable_model=model))


class SpecificationTests(unittest.TestCase):
    def test_json_round_trip_on_every_public_record(self):
        for episode in ("009", "011", "012", "013", "019", "021", "023", "026",
                        "032", "033", "035", "036", "040"):
            for anchor in (False, True):
                with self.subTest(episode=episode, anchor=anchor):
                    spec = gate_spec(episode, anchor)
                    self.assertEqual(spec, MathSpec.from_dict(json.loads(json.dumps(spec.to_dict()))))

    def test_anchor_only_entity_has_no_target_span(self):
        with self.assertRaises(ValueError):
            changed(gate_spec("033"), entities=["小青", "大朋"])

    def test_quantity_span_must_occur_in_stem(self):
        data = gate_spec("013").to_dict()
        data["quantities"][0]["stem_span"] = "音乐活动"
        with self.assertRaises(ValueError):
            MathSpec.from_dict(data)

    def test_request_span_must_occur_in_stem(self):
        data = gate_spec("032").to_dict()
        data["requested_quantity"]["stem_span"] = "甲区现在"
        with self.assertRaises(ValueError):
            MathSpec.from_dict(data)

    def test_literal_whitespace_normalization(self):
        spec = gate_spec("033")
        data = spec.to_dict()
        data["quantities"][0]["stem_span"] = "$$103$$块糖"
        MathSpec.from_dict(data)

    def test_nonexistent_family_rejected(self):
        with self.assertRaises(ValueError):
            changed(gate_spec("026"), family="python_program")

    def test_unknown_structural_field_rejected(self):
        with self.assertRaises(ValueError):
            changed(gate_spec("023"), structural_traits={"containers_distinguishible": True})

    def test_false_is_not_the_string_false(self):
        spec = gate_spec("023")
        with self.assertRaises(ValueError):
            changed(spec, structural_traits={**spec.structural_traits, "allow_empty_parts": "false"})

    def test_goal_and_extremum_must_agree(self):
        with self.assertRaises(ValueError):
            changed(gate_spec("040"), structural_traits={"extremum_direction": "min"})

    def test_unrecognized_model_parameter_fails_closed(self):
        spec = gate_spec("040")
        with self.assertRaises(ValueError):
            changed(spec, executable_model={**spec.executable_model, "neiter_max": 3})

    def test_duplicate_quantity_names_rejected(self):
        spec = gate_spec("040").to_dict()
        spec["quantities"].append(dict(spec["quantities"][0]))
        with self.assertRaises(ValueError):
            MathSpec.from_dict(spec)

    def test_unknown_quantity_cannot_have_value(self):
        data = gate_spec("026").to_dict()
        data["quantities"][-1]["value"] = 8400
        with self.assertRaises(ValueError):
            MathSpec.from_dict(data)

    def test_code_string_is_not_a_rational_number(self):
        model = linear(["x"], [([1], "abs(-3)")])
        with self.assertRaises(ValueError):
            synthetic("linear_system", model, "x")

    def test_boolean_is_not_an_integer_parameter(self):
        with self.assertRaises(ValueError):
            synthetic("set_overlap", dict(universe=2, a=True, b=1), "intersection")

    def test_schema_is_closed_and_discriminates_all_families(self):
        schema = json.loads(json.dumps(MathSpec.json_schema()))
        self.assertIs(schema["additionalProperties"], False)
        shapes = {rule["if"]["properties"]["family"]["const"]: rule["then"]["properties"]["executable_model"]
                  for rule in schema["allOf"]}
        self.assertEqual(set(shapes), set(schema["properties"]["family"]["enum"]))
        self.assertEqual(set(shapes["set_overlap"]["required"]), {"a", "b"})
        self.assertIs(shapes["set_overlap"]["additionalProperties"], False)

    def test_numeric_citation_must_cite_declared_value(self):
        data = gate_spec("040").to_dict()
        data["quantities"][0]["stem_span"] = "40"
        with self.assertRaises(ValueError):
            MathSpec.from_dict(data)

    def test_relabeling_quantities_cannot_swap_their_literal_values(self):
        data = gate_spec("021").to_dict()
        vehicles, wheels = data["quantities"][:2]
        vehicles.update(name="vehicles", stem_span="共$$20$$辆", value=56)
        wheels.update(name="wheels", stem_span="总共有$$56$$个轮子", value=20)
        self.assertFalse(verify_dual_formalization(data, data).aligned)

    def test_known_number_cannot_be_grounded_only_inside_a_larger_numeral(self):
        data = gate_spec("021").to_dict()
        data["quantities"][0].update(stem_span="2", name="spurious", value=2)
        self.assertFalse(verify_dual_formalization(data, data).aligned)

    def test_known_set_size_must_agree_with_model(self):
        spec = gate_spec("040")
        with self.assertRaises(ValueError):
            changed(spec, executable_model=dict(spec.executable_model, universe=47))

    def test_invalid_interval_never_certifies_a_negative_count(self):
        data = gate_spec("035").to_dict()
        data["executable_model"].update(lower=20, upper=4)
        data["quantities"] = []
        self.assertEqual(solve_and_verify(data).status, "INVALID")

    def test_package_has_no_dynamic_python_execution(self):
        violations = []
        for path in Path(__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", None))
                    if name in {"eval", "exec"}:
                        violations.append((path.name, node.lineno, name))
        self.assertEqual(violations, [])

    def test_package_imports_only_stdlib_and_local_verifier(self):
        for path in Path(__file__).parent.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [item.name for item in node.names]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    names = [node.module]
                else:
                    continue
                for name in names:
                    with self.subTest(file=path.name, module=name):
                        self.assertTrue(name.split(".")[0] in sys.stdlib_module_names
                                        or name == "audit.v3_vceg.formal"
                                        or name.startswith("audit.v3_vceg.formal."))


class SetCertificateTests(unittest.TestCase):
    def test_040_attained_max_and_upper_bound(self):
        result = solve_and_verify(gate_spec("040"))
        self.assertEqual((result.status, result.answer), ("VERIFIED", 38))
        self.assertEqual(result.witness["regions"], (38, 2, 0, 6))
        self.assertEqual((result.bounds["min_inter"], result.bounds["max_inter"]), (32, 38))

    def test_040_wrong_max_has_strict_counterexample(self):
        result = solve_and_verify(gate_spec("040"), 32)
        self.assertEqual(result.status, "FALSIFIED")
        both, a_only, b_only, neither = result.witness["regions"]
        self.assertGreater(both, 32)
        self.assertEqual((both + a_only, both + b_only, both + a_only + b_only + neither), (40, 38, 46))

    def test_040_minimum_reverses_endpoint(self):
        spec = changed(gate_spec("040"), goal_polarity="minimize", structural_traits={"extremum_direction":"min"})
        result = solve_and_verify(spec)
        self.assertEqual(result.answer, 32)
        self.assertEqual(result.witness["regions"], (32, 8, 6, 0))

    def test_013_fixed_neither_pinned_anchor(self):
        result = solve_and_verify(gate_spec("013", anchor=True))
        self.assertEqual((result.answer, result.witness["regions"]), (1, (1, 20, 15, 6)))

    def test_013_science_only_without_inventing_a_class_size(self):
        self.assertEqual(solve_and_verify(gate_spec("013")).answer, 11)

    def test_fixed_union_colors(self):
        self.assertEqual(solve_and_verify(gate_spec("040", anchor=True)).answer, 3)

    def test_unpinned_exact_intersection_abstains(self):
        spec = changed(gate_spec("040"), goal_polarity="exact_value", structural_traits={})
        self.assertEqual(solve_and_verify(spec).status, "UNKNOWN")

    def test_empty_universe(self):
        result = solve_and_verify(synthetic("set_overlap", dict(universe=0, a=0, b=0), "intersection"))
        self.assertEqual((result.answer, result.witness["regions"]), (0, (0, 0, 0, 0)))

    def test_universe_from_fixed_regions(self):
        for regions in ((2, 3, 1, 4), (0, 0, 0, 0), (0, 2, 3, 0)):
            both, only_a, only_b, outside = regions
            model = dict(a=only_a + both, b=only_b + both, intersection=both, outside_both=outside)
            for role in ("universe", "total"):
                with self.subTest(regions=regions, role=role):
                    result = solve_and_verify(synthetic("set_overlap", model, role))
                    self.assertEqual((result.status, result.answer), ("VERIFIED", sum(regions)))
                    self.assertEqual(result.witness["regions"], regions)
                    self.assertEqual((result.bounds["lower"], result.bounds["upper"]), (sum(regions),) * 2)

    def test_universe_requires_feasible_regions(self):
        model = dict(a=3, b=4, intersection=2, outside_both=1)
        for conflict in ({"a": 1}, {"b": 1}, {"neither_min": 2}, {"universe": 5}):
            with self.subTest(conflict=conflict):
                result = solve_and_verify(synthetic("set_overlap", {**model, **conflict}, "universe"))
                self.assertEqual(result.status, "INFEASIBLE")

    def test_universe_does_not_assume_missing_region_sizes(self):
        for missing in ("intersection", "outside_both"):
            model = dict(a=3, b=4, intersection=2, outside_both=1)
            del model[missing]
            with self.subTest(missing=missing):
                self.assertEqual(solve_and_verify(synthetic("set_overlap", model, "universe")).status, "UNKNOWN")

    def test_impossible_neither(self):
        spec = synthetic("set_overlap", dict(universe=6, a=5, b=3, outside_both=4), "intersection")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_small_venn_models_against_independent_four_region_enumeration(self):
        # Enumerate region assignments first, and compare exact projected endpoints
        # even when an additional outside-both constraint rules out all assignments.
        for u in range(5):
            feasible = {}
            for both, only_a, only_b, neither in product(range(u + 1), repeat=4):
                if both + only_a + only_b + neither == u:
                    feasible.setdefault((both + only_a, both + only_b), []).append((both, neither))
            for (a, b), all_pairs in feasible.items():
                for lo, hi in ((0, u), (u // 2, u), (0, u // 2)):
                    model = dict(universe=u, a=a, b=b, neither_min=lo, neither_max=hi)
                    valid = [both for both, n in all_pairs if lo <= n <= hi]
                    result = solve_and_verify(synthetic("set_overlap", model, "intersection",
                                                        goal="maximize", traits={"extremum_direction":"max"}))
                    with self.subTest(model=model):
                        if not valid:
                            self.assertEqual(result.status, "INFEASIBLE")
                            continue
                        self.assertEqual((result.bounds["min_inter"], result.bounds["max_inter"]),
                                         (min(valid), max(valid)))
                        for endpoint in ("min_regions", "max_regions"):
                            both, ao, bo, n = result.witness[endpoint]
                            self.assertTrue(lo <= n <= hi)
                            self.assertGreaterEqual(min(both, ao, bo, n), 0)
                            self.assertEqual((both + ao, both + bo, both + ao + bo + n), (a, b, u))


class LinearCertificateTests(unittest.TestCase):
    def test_032_transfer_amount_vs_final_holding(self):
        spec = gate_spec("032")
        result = solve_and_verify(spec)
        self.assertEqual((result.answer, result.witness["values"]["final_holding"]), (1, 16))
        self.assertEqual(solve_and_verify(spec, {"kind":"quantity", "role":"final_holding"}).status, "FALSIFIED")

    def test_032_connect_final_holding_to_transfer(self):
        claim = {"kind":"expression", "role":"transfer_delta", "coefficients":{"final_holding":1}, "constant":-15}
        self.assertEqual(solve_and_verify(gate_spec("032"), claim).status, "VERIFIED")

    def test_032_wrong_final_subtraction(self):
        claim = {"kind":"expression", "role":"transfer_delta", "coefficients":{"final_holding":1}, "constant":-9}
        self.assertEqual(solve_and_verify(gate_spec("032"), claim).status, "FALSIFIED")

    def test_009_and_036_exact_target_answers(self):
        self.assertEqual(solve_and_verify(gate_spec("009")).answer, 5)
        self.assertEqual(solve_and_verify(gate_spec("036")).answer, 50)

    def test_011_original_number_and_factor(self):
        self.assertEqual(solve_and_verify(gate_spec("011")).answer, (10, 560))

    def test_012_seven_students_per_bench(self):
        self.assertEqual(solve_and_verify(gate_spec("012")).answer, 65)

    def test_021_assume_all_bicycles(self):
        result = solve_and_verify(gate_spec("021"), {"kind":"assume_one_type", "baseline":"bicycle"})
        self.assertEqual((result.status, result.answer), ("VERIFIED", (4, 16)))

    def test_033_restore_original_holding(self):
        self.assertEqual(solve_and_verify(gate_spec("033")).answer, 87)

    def test_exact_rational_three_variable_row_swap(self):
        spec = synthetic("linear_system", linear(["x", "y", "z"],
                         [([0, 1, 0], "1/3"), ([0, 1, 1], "5/6"), ([2, 0, -1], 1)],
                         domain="rational"), "x")
        result = solve_and_verify(spec)
        self.assertEqual((result.status, result.answer), ("VERIFIED", Fraction(3, 4)))
        self.assertEqual(result.witness["values"]["z"], Fraction(1, 2))

    def test_nonintegral_solution_is_infeasible_for_integer_domain(self):
        spec = synthetic("chicken_rabbit", linear(["x"], [([2], 1)]), "x")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_default_count_domain_rejects_half_a_bicycle(self):
        model = linear(["bicycle"], [([2], 1)])
        del model["domains"]
        spec = synthetic("chicken_rabbit", model, "bicycle")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_default_distance_domain_rejects_negative_catch_time(self):
        model = linear(["catch_time"], [([-2], 100)])
        del model["domains"]
        spec = synthetic("speed_distance", model, "catch_time")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_negative_solution_is_infeasible_for_count(self):
        spec = synthetic("surplus_deficit", linear(["x"], [([1], -3)]), "x")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_incompatible_equations(self):
        spec = synthetic("linear_system", linear(["x"], [([1], 1), ([2], 3)]), "x")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_dependent_equations_abstain(self):
        spec = synthetic("linear_system", linear(["x", "y"], [([1, 2], 3), ([2, 4], 6)]), "x")
        self.assertEqual(solve_and_verify(spec).status, "UNKNOWN")

    def test_consistent_redundant_equation(self):
        spec = synthetic("linear_system", linear(["x"], [([1], 1), ([2], 2)]), "x")
        self.assertEqual(solve_and_verify(spec).answer, 1)

    def test_observable_respects_nonnegative_domain(self):
        model = linear(["transfer"], [([1], 20)], expressions={"remaining": ({"transfer": -1}, 9)})
        model["domains"]["remaining"] = "nonnegative_integer"
        result = solve_and_verify(synthetic("transfer_ratio", model, "transfer"))
        self.assertEqual(result.status, "INFEASIBLE")

    def test_known_observable_constrains_solution(self):
        data = gate_spec("032").to_dict()
        data["quantities"].append(dict(name="final_holding", value=9, unit="个",
                                       stem_span="9", is_unknown=False))
        self.assertEqual(solve_and_verify(data).status, "INFEASIBLE")


class CountingAndArithmeticTests(unittest.TestCase):
    def test_023_exact_set_of_ways(self):
        result = solve_and_verify(gate_spec("023"))
        self.assertEqual((result.status, result.answer), ("VERIFIED", 4))
        self.assertEqual(set(result.witness["solutions"]), {(1,1,5), (1,2,4), (1,3,3), (2,2,3)})

    def test_023_four_part_split_falsified(self):
        result = solve_and_verify(gate_spec("023"), {"kind":"partition", "parts":[1, 1, 2, 3]})
        self.assertEqual(result.status, "FALSIFIED")

    def test_023_allow_order_changes_answer(self):
        spec = gate_spec("023")
        ordered = changed(spec, structural_traits=dict(spec.structural_traits, containers_distinguishable=True))
        self.assertEqual(solve_and_verify(ordered).answer, 15)

    def test_empty_plates_allowed(self):
        spec = synthetic("partition_counting", dict(mode="parts", parts=3, total=2), "count",
                         traits=dict(containers_distinguishable=False, allow_empty_parts=True))
        self.assertEqual(set(solve_and_verify(spec).witness["solutions"]), {(0,0,2), (0,1,1)})

    def test_repeated_parts_excluded(self):
        spec = gate_spec("023")
        distinct = changed(spec, structural_traits=dict(spec.structural_traits, allow_duplicate_elements=False))
        self.assertEqual(set(solve_and_verify(distinct).witness["solutions"]), {(1,2,4)})

    def test_019_balance_equation_is_valid(self):
        result = solve_and_verify(gate_spec("019"),
                                  {"kind":"signed_balance", "total":45, "negative_coefficient":-2, "rhs":31})
        self.assertEqual((result.status, result.answer), ("VERIFIED", 12))
        self.assertIn((7,), result.witness["solutions"])
        self.assertEqual(set(result.witness["optimal"]), {3,4})

    def test_019_wrong_coefficient_is_falsified(self):
        result = solve_and_verify(gate_spec("019"),
                                  {"kind":"signed_balance", "total":45, "negative_coefficient":-1, "rhs":31})
        self.assertEqual(result.status, "FALSIFIED")

    def test_019_anchor_assignment_satisfies_original_sum(self):
        answer = solve_and_verify(gate_spec("019", anchor=True)).answer
        self.assertEqual(len(answer), 5)
        self.assertTrue(all(i in {-1, 1} for i in answer))
        self.assertEqual(11 + sum(s*n for s,n in zip(answer, [9,7,5,3,1], strict=True)), 0)

    def test_subset_no_singletons(self):
        spec = synthetic("partition_counting", dict(mode="subset_product", elements=[2,3,5], target_sum=5),
                         "max_product", goal="maximize", traits=dict(allow_singleton=False,
                         allow_duplicate_elements=False, extremum_direction="max"))
        result = solve_and_verify(spec)
        self.assertEqual((result.answer, len(result.witness["solutions"])), (6, 1))

    def test_subset_duplicate_values_change_feasible_set(self):
        model = dict(mode="subset_product", elements=[2, 2, 4], target_sum=4)
        for allow, expected in ((False, {(4,)}), (True, {(4,), (2, 2)})):
            with self.subTest(allow=allow):
                spec = synthetic("partition_counting", model, "max_product", goal="maximize",
                                 traits=dict(extremum_direction="max", allow_duplicate_elements=allow))
                self.assertEqual(set(solve_and_verify(spec).witness["solutions"]), expected)

    def test_signed_equation_respects_empty_subset_constraint(self):
        model = dict(mode="signed_subset_product", terms=[9, 1, 2], signed_total=12)
        for allow, count in ((False, 0), (True, 1)):
            with self.subTest(allow=allow):
                spec = synthetic("partition_counting", model, "count", traits=dict(allow_empty_parts=allow))
                self.assertEqual(solve_and_verify(spec).answer, count)

    def test_immutable_leading_term_may_not_be_negated(self):
        model = dict(mode="signed_subset_product", terms=[10, 3, 1], signed_total=-6)
        spec = synthetic("partition_counting", model, "count")
        self.assertEqual(solve_and_verify(spec).answer, 0)

    def test_partition_budget_does_not_release_partial_count(self):
        spec = synthetic("partition_counting", dict(mode="parts", total=10**9, parts=2), "count",
                         traits=dict(containers_distinguishable=True, allow_empty_parts=False))
        result = solve_and_verify(spec)
        self.assertEqual((result.status, result.answer), ("UNKNOWN", None))

    def test_large_subset_model_abstains_without_enumeration(self):
        spec = synthetic("partition_counting", dict(mode="subset_product", elements=list(range(80)),
                                                    target_sum=20), "max_product", goal="maximize",
                         traits=dict(extremum_direction="max"))
        self.assertEqual(solve_and_verify(spec).status, "UNKNOWN")

    def test_026_alternate_common_factor(self):
        result = solve_and_verify(gate_spec("026"), {"kind":"factor", "factor":6, "quotients":[14,26]})
        self.assertEqual((result.status, result.answer), ("VERIFIED", 8400))

    def test_026_spurious_multiple_rejected(self):
        result = solve_and_verify(gate_spec("026"), {"kind":"factor", "factor":42, "quotients":[2,4]})
        self.assertEqual(result.status, "FALSIFIED")

    def test_remainder(self):
        spec = synthetic("divisibility_remainder", dict(mode="remainder", dividend=125, divisor=7), "remainder")
        self.assertEqual(solve_and_verify(spec).answer, 6)

    def test_congruences_in_bounded_interval(self):
        spec = synthetic("divisibility_remainder", dict(mode="congruence", lower=8, upper=29, divisor=7,
                                                        remainder=1), "count")
        self.assertEqual(solve_and_verify(spec).answer, 4)

    def test_035_neither_multiple_inclusive(self):
        self.assertEqual(solve_and_verify(gate_spec("035")).answer, 53)

    def test_009_perimeter_anchor(self):
        self.assertEqual(solve_and_verify(gate_spec("009", anchor=True)).answer, 30)

    def test_perimeter_single_cell(self):
        spec = synthetic("array_geometry", dict(kind="perimeter", given="side", value=1), "count")
        self.assertEqual(solve_and_verify(spec).answer, 1)

    def test_nonsquare_solid_array(self):
        spec = synthetic("array_geometry", dict(kind="solid", given="count", value=24), "side")
        self.assertEqual(solve_and_verify(spec).status, "INFEASIBLE")

    def test_unsupported_is_unknown(self):
        spec = synthetic("other_unsupported", {}, "unknown")
        result = solve_and_verify(spec, 1)
        self.assertEqual((result.status, result.answer), ("UNKNOWN", None))


class DualAlignmentTests(unittest.TestCase):
    def test_independent_transfer_model_uses_two_balances_and_final_ratio(self):
        p = gate_spec("032")
        # Separate formalization: delta, recipient's final stock, donor's final stock.
        model = linear(["transfer_delta", "final_holding", "other_holding"],
                       [([-1, 1, 0], 15), ([1, 0, 1], 9), ([0, 1, -2], 0)])
        result = verify_dual_formalization(p, changed(p, executable_model=model), stem=p.stem)
        self.assertEqual(result.conflict_witnesses, ())
        self.assertEqual(result.independent_result.answer, 1)

    def test_independently_encoded_equivalent_linear_equations(self):
        first = gate_spec("032")
        model = dict(first.executable_model, equations=[dict(coefficients={"transfer_delta": 9}, rhs=9)])
        second = changed(first, executable_model=model)
        self.assertTrue(verify_dual_formalization(first, second, stem=first.stem).aligned)

    def test_exact_specs_align_for_all_families(self):
        for episode in ("009", "011", "012", "013", "019", "021", "023", "026", "032", "033", "035", "036", "040"):
            with self.subTest(episode=episode):
                result = verify_dual_formalization(gate_spec(episode), gate_spec(episode).to_dict())
                self.assertEqual(result.conflict_witnesses, ())

    def test_040_opposite_extremum(self):
        p = gate_spec("040")
        i = changed(p, goal_polarity="minimize", structural_traits={"extremum_direction":"min"})
        result = verify_dual_formalization(p, i)
        self.assertFalse(result.aligned)
        fields = {w["field"] for w in result.conflict_witnesses}
        self.assertTrue({"goal_polarity", "structural_traits.extremum_direction", "solver.answer"} <= fields)

    def test_023_distinguishability(self):
        p = gate_spec("023")
        i = changed(p, structural_traits=dict(p.structural_traits, containers_distinguishable=True))
        result = verify_dual_formalization(p, i)
        self.assertIn("structural_traits.containers_distinguishable", {w["field"] for w in result.conflict_witnesses})

    def test_032_disagree_on_conservation_with_identical_arithmetic(self):
        p = gate_spec("032")
        i = changed(p, structural_traits={"total_conserved":False})
        self.assertTrue(verify_dual_formalization(p, i).fallback_to_cached_b)

    def test_agreeing_unknown_conservation_cannot_certify_a_transfer(self):
        spec = changed(gate_spec("032"), structural_traits={"total_conserved": None})
        result = verify_dual_formalization(spec, spec)
        self.assertTrue(result.fallback_to_cached_b)
        self.assertEqual(result.conflict_witnesses[0]["field"], "structural_traits.total_conserved")

    def test_013_and_033_wrong_entities(self):
        for episode in ["013", "033"]:
            with self.subTest(episode=episode):
                target = gate_spec(episode)
                wrong = target.to_dict()
                wrong["entities"] = gate_spec(episode, anchor=True).entities
                result = verify_dual_formalization(target, wrong)
                self.assertFalse(result.aligned)
                self.assertEqual(result.conflict_witnesses[0]["side"], "independent")

    def test_additional_grounded_subject_preserves_the_vehicle_problem(self):
        p = gate_spec("021")
        i = changed(p, entities=[*p.entities, "轮子"])
        self.assertTrue(verify_dual_formalization(p, i).aligned)

    def test_same_answer_different_regions(self):
        p = synthetic("set_overlap", dict(a=3,b=2,universe=4), "intersection",
                      goal="maximize", traits={"extremum_direction":"max"})
        i = changed(p, executable_model=dict(a=4,b=2,universe=5))
        result = verify_dual_formalization(p,i)
        self.assertEqual(result.primary_result.answer, result.independent_result.answer)
        self.assertIn("solver.witness", {w["field"] for w in result.conflict_witnesses})

    def test_requested_unit(self):
        p = synthetic("linear_system", linear(["x"], [([1], 1)]), "x")
        data = p.to_dict()
        data["requested_quantity"]["unit"] = "minutes"
        result = verify_dual_formalization(p, data)
        self.assertIn("requested_quantity.unit", {w["field"] for w in result.conflict_witnesses})

    def test_affine_alias_of_same_requested_output(self):
        p = synthetic("linear_system", linear(["x"], [([1], 2)], expressions={"y":({"x":1},0)}), "x")
        i = changed(p, requested_quantity=dict(name="y", stem_span="requested value", unit="units"))
        self.assertTrue(verify_dual_formalization(p, i).aligned)

    def test_cross_family_and_variable_renaming_preserve_ordered_answers(self):
        p = gate_spec("021").to_dict()
        p["quantities"][0]["name"] = "vehicles"
        i = changed(MathSpec.from_dict(p), family="linear_system",
                    executable_model=linear(["a", "b"], [([3, 3], 60), ([2, 3], 56)],
                                            outputs=["a", "b"])).to_dict()
        i["quantities"][0]["name"] = "total_count"
        i["requested_quantity"]["name"] = "two_counts"
        i["entities"].append("轮子")
        self.assertTrue(verify_dual_formalization(p, i).aligned)
        i["executable_model"]["outputs"].reverse()
        self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_extremum_nicknames_verify_the_same_set_projection(self):
        p, i = (gate_spec("040").to_dict() for _ in range(2))
        p["requested_quantity"]["name"] = "max_both"
        i["requested_quantity"]["name"] = "max_intersection"
        result = verify_dual_formalization(p, i)
        self.assertEqual(result.conflict_witnesses, ())
        self.assertEqual((result.primary_result.status, result.independent_result.status),
                         ("VERIFIED", "VERIFIED"))
        self.assertEqual(result.independent_result.answer, 38)
        i["requested_quantity"]["name"] = "min_intersection"
        self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_unit_synonyms_apply_to_known_values_and_the_request(self):
        for unit, alias in (("人", "名"), ("分钟", "分"), ("小时", "时"), ("米", "m"),
                            ("千米", "km"), ("度", "°"), ("无", ""), ("数", "无"),
                            ("米/分钟", "m/分"), ("元", "块")):
            with self.subTest(unit=unit, alias=alias):
                p = synthetic("linear_system", linear(["x"], [([1], 3)]), "x").to_dict()
                p["stem"] = f"Object Q has a measurement of 3{unit}. Find the requested value."
                p["quantities"] = [dict(name="given", unit=unit, stem_span="3", value=3,
                                        is_unknown=False)]
                p["requested_quantity"]["unit"] = unit
                i = MathSpec.from_dict(p).to_dict()
                i["requested_quantity"]["unit"] = i["quantities"][0]["unit"] = alias
                i["quantities"][0]["value"] = "6/2"
                self.assertTrue(verify_dual_formalization(p, i).aligned)

    def test_incompatible_unit_dimensions_and_scales(self):
        p = synthetic("linear_system", linear(["x"], [([1], 3)]), "x").to_dict()
        for unit, other in (("台", "辆"), ("个", "块"), ("小时", "分钟"), ("米", "千米")):
            with self.subTest(unit=unit, other=other):
                p["requested_quantity"]["unit"] = unit
                i = changed(MathSpec.from_dict(p), requested_quantity=dict(
                    p["requested_quantity"], unit=other))
                self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_piece_count_with_price_in_same_stem_is_not_currency(self):
        p = synthetic("linear_system", linear(["x"], [([1], 3)]), "x").to_dict()
        p.update(stem="买3块木头付20元。木头有多少块？", entities=["木头"],
                 requested_quantity=dict(name="x", stem_span="木头有多少块", unit="块"))
        i = changed(MathSpec.from_dict(p), requested_quantity=dict(p["requested_quantity"], unit="元"))
        self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_multiset_keeps_duplicate_givens_and_rejects_anchor_values(self):
        p = gate_spec("021").to_dict()
        i = MathSpec.from_dict(p).to_dict()
        i["quantities"].append(dict(i["quantities"][0], name="redundant_count"))
        self.assertFalse(verify_dual_formalization(p, i).aligned)
        for episode in ("013", "033"):
            with self.subTest(episode=episode):
                p = gate_spec(episode)
                i = p.to_dict()
                i["quantities"] = gate_spec(episode, anchor=True).to_dict()["quantities"]
                self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_both_requests_must_point_to_the_question(self):
        p = gate_spec("032").to_dict()
        p["requested_quantity"]["stem_span"] = "小敏有$$15$$个娃娃"
        self.assertFalse(verify_dual_formalization(p, p).aligned)

    def test_complementary_words_in_one_requested_clause(self):
        p = gate_spec("040").to_dict()
        p["requested_quantity"]["stem_span"] = "最多有多少人"
        i = changed(MathSpec.from_dict(p), requested_quantity=dict(
            p["requested_quantity"], stem_span="两种运动都会"))
        self.assertTrue(verify_dual_formalization(p, i).aligned)

    def test_equal_answers_to_distinct_question_clauses_do_not_align(self):
        p = synthetic("linear_system", linear(["x", "y"], [([1, 0], 2), ([0, 1], 2)]), "x").to_dict()
        p.update(stem="甲乙各有2个苹果。甲有多少个？乙有多少个？", entities=["甲", "乙"],
                 requested_quantity=dict(name="x", stem_span="甲有多少个", unit="个"))
        i = changed(MathSpec.from_dict(p), requested_quantity=dict(name="y", stem_span="乙有多少个", unit="个"))
        result = verify_dual_formalization(p, i)
        self.assertEqual((result.primary_result.answer, result.independent_result.answer), (2, 2))
        self.assertFalse(result.aligned)

    def test_identical_partial_citations_cannot_establish_both_vehicle_blanks(self):
        p = gate_spec("021").to_dict()
        p["requested_quantity"]["stem_span"] = "自行车有辆"
        self.assertFalse(verify_dual_formalization(p, p).aligned)

    def test_different_solved_quantities_in_transfer(self):
        p = gate_spec("032")
        i = changed(p, requested_quantity=dict(p.to_dict()["requested_quantity"], name="final_holding"))
        result = verify_dual_formalization(p, i)
        self.assertEqual((result.primary_result.answer, result.independent_result.answer), (1, 16))
        self.assertFalse(result.aligned)

    def test_cross_family_transfer_needs_conservation_on_both_sides(self):
        p = gate_spec("032")
        self.assertTrue(verify_dual_formalization(p, changed(p, family="linear_system")).aligned)
        for traits in ({}, {"total_conserved": False}):
            with self.subTest(traits=traits):
                i = changed(p, family="linear_system", structural_traits=traits)
                self.assertFalse(verify_dual_formalization(p, i).aligned)

    def test_generic_linear_transfer_request_still_needs_conservation(self):
        p = changed(gate_spec("032"), family="linear_system", structural_traits={}).to_dict()
        p["requested_quantity"]["stem_span"] = "给小敏"
        result = verify_dual_formalization(p, p)
        self.assertEqual((result.primary_result.status, result.independent_result.status),
                         ("VERIFIED", "VERIFIED"))
        self.assertIn("structural_traits.total_conserved", {w["field"] for w in result.conflict_witnesses})

    def test_surplus_deficit_linear_alias(self):
        p = gate_spec("012")
        self.assertTrue(verify_dual_formalization(p, changed(p, family="linear_system")).aligned)

    def test_partition_solution_sets_matter_even_when_counts_match(self):
        p = synthetic("partition_counting", dict(mode="subset_product", elements=[2, 3], target_sum=2),
                      "count")
        i = changed(p, executable_model=dict(mode="subset_product", elements=[2, 3], target_sum=3))
        result = verify_dual_formalization(p, i)
        self.assertEqual((result.primary_result.answer, result.independent_result.answer), (1, 1))
        self.assertIn("solver.witness", {w["field"] for w in result.conflict_witnesses})

    def test_every_explicit_structural_contradiction_fails(self):
        p = synthetic("linear_system", linear(["x"], [([1], 1)]), "x")
        for field, before, after in (("allow_singleton", True, False),
                                     ("allow_empty_parts", False, True),
                                     ("allow_duplicate_elements", False, True),
                                     ("geometry_kind", "perimeter", "solid"),
                                     ("unit_system", "metric", "imperial")):
            with self.subTest(field=field):
                self.assertFalse(verify_dual_formalization(
                    changed(p, structural_traits={field: before}),
                    changed(p, structural_traits={field: after})).aligned)

    def test_check_both_specs_against_original_source(self):
        p = gate_spec("032", anchor=True)
        self.assertFalse(verify_dual_formalization(p, p, stem=gate_spec("032").stem).aligned)

    def test_same_role_cannot_move_to_different_stem_fact(self):
        p = gate_spec("032")
        data = p.to_dict()
        data["requested_quantity"]["stem_span"] = "小敏有$$15$$个娃娃"
        result = verify_dual_formalization(p, data)
        self.assertIn("requested_quantity.stem_span", {w["field"] for w in result.conflict_witnesses})

    def test_shorter_literal_citation_of_same_fact_aligns(self):
        p = gate_spec("032")
        data = p.to_dict()
        data["requested_quantity"]["stem_span"] = "给小敏"
        self.assertTrue(verify_dual_formalization(p, data).aligned)

    def test_equal_optima_with_different_feasible_neither_intervals(self):
        p = synthetic("set_overlap", dict(a=4, b=3, neither_max=8), "intersection",
                      goal="maximize", traits={"extremum_direction": "max"})
        i = changed(p, executable_model=dict(a=4, b=3, neither_max=7))
        result = verify_dual_formalization(p, i)
        self.assertIn("solver.bounds", {w["field"] for w in result.conflict_witnesses})

    def test_two_unknowns_never_align(self):
        p = synthetic("other_unsupported", {}, "unknown")
        self.assertFalse(verify_dual_formalization(p, p).aligned)

    def test_two_infeasible_specs_never_align(self):
        p = synthetic("linear_system", linear(["x"], [([2], 1)]), "x")
        self.assertFalse(verify_dual_formalization(p, p).aligned)


if __name__ == "__main__":
    unittest.main()
