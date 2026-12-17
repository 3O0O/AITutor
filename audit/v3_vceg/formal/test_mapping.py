"""Executable operation-transfer regressions against the public Gate 0 stems."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from ._gate_cases import gate_spec, linear
from .op_map import verify_operation_mapping


def proposal(anchor, target, step, *, changes=(), remaining=(), hint=None, links=None):
    if links is None:
        links = [[anchor.entities[i % len(anchor.entities)], entity]
                 for i, entity in enumerate(target.entities)]
    return dict(anchor_op=step["op"], target_subgoal=step, role_correspondences=links,
                changed_conditions=list(changes), remaining_steps_to_requested=list(remaining),
                candidate_hint_goal=hint or step["output"])


def change(field, before, after, using):
    return {"field": field, "from": before, "to": after, "using": using}


def check(episode, step, **kwargs):
    anchor, target = gate_spec(episode, True), gate_spec(episode)
    return verify_operation_mapping(anchor, target, proposal(anchor, target, step, **kwargs))


def frozen_mapping(episode):
    directory = Path(__file__).resolve().parents[1] / "gate1_stage1/checkpoints/outcome_only"
    row = json.loads((directory / f"G0-{episode}.jsonl").read_text(encoding="utf-8"))
    mapping = row["proposed_mapping"]
    mapping.pop("similarity_score")
    return row["anchor"]["anchor_spec"], row["baseline"]["spec_primary"], mapping


class OperationMappingTests(unittest.TestCase):
    dolls = {"op": "linear_solve", "output": "final_holding", "value": 16}
    conservation = [change("total_conserved", False, True, "linear_solve")]
    delta = {"op": "subtract", "output": "transfer_delta",
             "operands": ["final_holding", "initial_holding"], "value": 1}
    cakes = {"op": "count_parts", "output": "count", "value": 4}
    order = [change("containers_distinguishable", True, False, "count_parts")]
    overlap = {"op": "set_regions", "output": "intersection", "value": 38}
    polarity = [change("goal_polarity", "exact_value", "maximize", "set_regions")]
    factor = {"op": "factor", "output": "value", "factor": 6, "quotients": [14, 26]}
    balance = {"op": "signed_balance", "output": "negative_sum",
               "total": 45, "negative_coefficient": -2, "rhs": 31, "value": 7}
    optimize = {"op": "subset_product", "output": "max_product", "input": "negative_sum", "value": 12}
    product_goal = [change("goal_polarity", "multi_blank", "maximize", "subset_product")]

    def test_040_undeclared_polarity(self):
        r = check("040", self.overlap)
        self.assertEqual((r.status, r.reason), ("FAIL", "NEGATIVE_TRANSFER_POLARITY"))

    def test_040_wrong_direction_in_declaration(self):
        self.assertEqual(check("040", self.overlap, changes=[
            change("goal_polarity", "exact_value", "minimize", "set_regions")
        ]).reason, "NEGATIVE_TRANSFER_POLARITY")

    def test_040_cannot_declare_unexecuted_adaptation(self):
        self.assertEqual(check("040", self.overlap, changes=[
            change("goal_polarity", "exact_value", "maximize", "count_parts")
        ]).reason, "NEGATIVE_TRANSFER_POLARITY")

    def test_040_rejects_32_even_after_declared_adaptation(self):
        r = check("040", dict(self.overlap, value=32), changes=self.polarity)
        self.assertEqual(r.status, "FAIL")
        self.assertEqual(r.witness["evidence"]["regions"], (38, 2, 0, 6))

    def test_040_attained_upper_bound(self):
        r = check("040", self.overlap, changes=self.polarity)
        self.assertEqual(r.classification, "partial_verified_with_changed_conditions")
        self.assertEqual(r.witness["path"], {"intersection": 38})
        self.assertEqual(r.witness["target_bounds"]["upper"], 38)

    def test_023_undeclared_container_distinguishability(self):
        self.assertEqual(check("023", self.cakes).reason, "NEGATIVE_TRANSFER_DISTINGUISHABILITY")

    def test_023_change_cannot_substitute_integers_for_booleans(self):
        self.assertEqual(check("023", self.cakes, changes=[
            change("containers_distinguishable", 1, 0, "count_parts")
        ]).status, "FAIL")

    def test_023_four_part_split_fails_even_with_correct_count(self):
        self.assertEqual(check("023", dict(self.cakes, parts=[1, 1, 2, 3]),
                               changes=self.order).reason, "FALSE_TARGET_OPERATION")

    def test_023_unordered_three_part_witness_passes(self):
        self.assertEqual(check("023", dict(self.cakes, parts=[1, 1, 5]),
                               changes=self.order).status, "PASS")

    def test_009_perimeter_to_solid_requires_adaptation(self):
        self.assertEqual(check("009", {"op": "array_count", "output": "side"}).reason,
                         "NEGATIVE_TRANSFER_ARRAY_GEOMETRY")

    def test_009_adapted_solid_area_count_passes(self):
        r = check("009", {"op": "array_count", "output": "side", "value": 5},
                  changes=[change("array_geometry", "perimeter", "solid", "array_count")])
        self.assertEqual(r.status, "PASS")

    def test_032_external_to_internal_requires_adaptation(self):
        r = check("032", self.dolls, remaining=[self.delta])
        self.assertEqual((r.reason, r.witness["field"]), ("INCOMPLETE_PARTIAL_TRANSFER", "total_conserved"))

    def test_032_unknown_conservation_abstains(self):
        target = replace(gate_spec("032"), structural_traits={"total_conserved": None})
        anchor = gate_spec("032", anchor=True)
        r = verify_operation_mapping(anchor, target, proposal(anchor, target, self.dolls, remaining=[self.delta]))
        self.assertEqual((r.status, r.reason), ("UNKNOWN", "UNRESOLVED_CONSERVATION"))

    def test_032_disallows_stopping_at_holding(self):
        r = check("032", self.dolls, changes=self.conservation)
        self.assertEqual((r.reason, r.witness["reached"]), ("INCOMPLETE_PARTIAL_TRANSFER", "final_holding"))

    def test_032_saved_target_cannot_stop_at_x_its_final_holding(self):
        anchor, target, mapping = frozen_mapping("032")
        mapping.update(anchor_op="linear_solve", target_subgoal={"op": "linear_solve", "output": "x", "value": 16},
                       remaining_steps_to_requested=[], candidate_hint_goal="x")
        r = verify_operation_mapping(anchor, target, mapping)
        self.assertEqual((r.status, r.reason), ("FAIL", "INCOMPLETE_PARTIAL_TRANSFER"))

    def test_032_complete_subtraction_on_saved_models_with_conservation_declared(self):
        anchor, target, mapping = frozen_mapping("032")
        anchor["structural_traits"]["total_conserved"] = False
        target["structural_traits"]["total_conserved"] = True
        mapping.update(anchor_op="linear_solve", changed_conditions=self.conservation,
                       target_subgoal={"op": "linear_solve", "output": "x", "value": 16},
                       remaining_steps_to_requested=[{"op": "subtract", "operands": ["x", 15],
                                                      "output": "小花给小敏个娃娃", "value": 1}],
                       candidate_hint_goal="x")
        r = verify_operation_mapping(anchor, target, mapping)
        self.assertEqual((r.classification, r.witness.get("path")),
                         ("partial_verified_with_changed_conditions", {"x": 16, "t": 1}))

    def test_032_verifies_16_minus_15_equals_one(self):
        r = check("032", self.dolls, changes=self.conservation, remaining=[self.delta])
        self.assertEqual((r.status, r.classification), ("PASS", "partial_verified_with_changed_conditions"))
        self.assertEqual(r.witness["path"], {"final_holding": 16, "transfer_delta": 1})

    def test_032_same_subtraction_with_two_explicit_stock_equations(self):
        anchor = gate_spec("032", anchor=True)
        target = replace(gate_spec("032"), executable_model=linear(
            ["transfer_delta", "final_holding", "other_holding"],
            [([-1, 1, 0], 15), ([1, 0, 1], 9), ([0, 1, -2], 0)]))
        mapping = proposal(anchor, target, self.dolls, changes=self.conservation, remaining=[self.delta])
        result = verify_operation_mapping(anchor, target, mapping)
        self.assertEqual((result.status, result.witness["path"]["transfer_delta"]), ("PASS", 1))

    def test_032_rejects_wrong_subtrahend(self):
        wrong = dict(self.delta, operands=["final_holding", "other_initial"])
        self.assertEqual(check("032", self.dolls, changes=self.conservation,
                               remaining=[wrong]).reason, "FALSE_TARGET_OPERATION")

    def test_032_grounded_initial_value_and_requested_clause(self):
        for initial in (15, "15", "小敏有$$15$$个娃娃"):
            with self.subTest(initial=initial):
                delta = dict(self.delta, operands=["final_holding", initial],
                             output="小花给小敏个娃娃")
                result = check("032", self.dolls, changes=self.conservation, remaining=[delta])
                self.assertEqual(result.status, "PASS", result)

    def test_032_stale_role_cannot_bind_just_because_value_matches(self):
        delta = dict(self.delta, output="甲区现在有观众人", value=1)
        self.assertNotEqual(check("032", self.dolls, changes=self.conservation,
                                  remaining=[delta]).status, "PASS")

    def test_032_rejects_disconnected_true_arithmetic(self):
        wrong = dict(self.delta, operands=["ratio", "ratio"])
        self.assertEqual(check("032", self.dolls, changes=self.conservation,
                               remaining=[wrong]).reason, "INCOMPLETE_PARTIAL_TRANSFER")

    def test_032_anchor_only_quantity_in_remaining_step(self):
        wrong = dict(self.delta, operands=["final_holding", "departed"])
        self.assertEqual(check("032", self.dolls, changes=self.conservation,
                               remaining=[wrong]).reason, "TARGET_QUANTITY_BINDING")

    def test_032_cannot_subtract_a_ratio_from_a_holding(self):
        wrong = dict(self.delta, operands=["final_holding", "ratio"])
        self.assertEqual(check("032", self.dolls, changes=self.conservation,
                               remaining=[wrong]).reason, "TARGET_UNIT_MISMATCH")

    def test_032_rejects_stale_hint_goal_even_with_complete_path(self):
        r = check("032", self.dolls, changes=self.conservation, remaining=[self.delta], hint="original_total")
        self.assertEqual(r.reason, "INCOMPLETE_PARTIAL_TRANSFER")

    def test_011_rejects_old_cards_in_observed_variant(self):
        r = check("011", {"op": "linear_solve", "output": "card_counts"},
                  links=[["欢欢", "欢欢"], ["乐乐", "乐乐"], ["卡片", "卡片"]])
        self.assertEqual(r.reason, "TARGET_ENTITY_BINDING")

    def test_012_rejects_old_strawberry_goal_with_correct_target_entities(self):
        r = check("012", {"op": "linear_solve", "output": "strawberry_count"})
        self.assertEqual(r.reason, "TARGET_QUANTITY_BINDING")

    def test_013_rejects_history_music_and_sports(self):
        r = check("013", {"op": "set_regions", "output": "intersection"},
                  links=[["音乐活动", "音乐活动"], ["体育活动", "体育活动"]])
        self.assertEqual((r.status, r.reason), ("FAIL", "TARGET_ENTITY_BINDING"))

    def test_013_missing_one_target_club(self):
        r = check("013", {"op": "set_regions", "output": "a_only"},
                  links=[["音乐活动", "科技兴趣小组"]])
        self.assertEqual(r.witness["missing"], ["英语兴趣小组"])

    def test_013_cannot_hide_changed_venn_projection_behind_set_solver(self):
        step = {"op": "set_regions", "output": "a_only", "value": 11}
        self.assertEqual(check("013", step).witness["field"], "requested_quantity")
        r = check("013", step, changes=[change("requested_quantity", "intersection", "a_only", "set_regions")])
        self.assertEqual(r.classification, "partial_verified_with_changed_conditions")

    def test_012_cannot_hide_new_seating_condition_in_one_generic_step(self):
        step = {"op": "linear_solve", "output": "unseated", "value": 65}
        self.assertEqual(check("012", step).status, "FAIL")
        r = check("012", step, changes=[change("requested_quantity", "strawberry_count", "unseated", "linear_solve")])
        self.assertEqual(r.classification, "partial_verified_with_changed_conditions")

    def test_changed_projection_can_cite_the_full_source_and_target_requests(self):
        anchor, target = gate_spec("012", True), gate_spec("012")
        step = {"op": "linear_solve", "output": target.requested_quantity.stem_span, "value": 65}
        old = anchor.to_dict()["requested_quantity"]
        new = target.to_dict()["requested_quantity"]
        for before, after in ((old, new), (old["stem_span"], new["stem_span"])):
            mapping = proposal(anchor, target, step, changes=[
                change("requested_quantity", before, after, "linear_solve")])
            self.assertEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")
        for wrong in (dict(new, stem_span=old["stem_span"]), dict(new, unit=old["unit"])):
            mapping = proposal(anchor, target, step, changes=[
                change("requested_quantity", old, wrong, "linear_solve")])
            self.assertNotEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")

    def test_entity_coverage_cannot_justify_foreign_quantity_role_link(self):
        links = [["音乐活动", "科技兴趣小组"], ["体育活动", "英语兴趣小组"], ["universe", "intersection"]]
        r = check("013", {"op": "set_regions", "output": "a_only"}, links=links)
        self.assertEqual(r.reason, "TARGET_ENTITY_BINDING")

    def test_conflicting_roles_for_one_target_entity(self):
        links = [["苹果", "自行车"], ["梨", "三轮车"], ["梨", "自行车"]]
        r = check("021", {"op": "assume_one_type", "baseline": "bicycle", "output": "bike_counts"}, links=links)
        self.assertEqual(r.reason, "TARGET_ENTITY_BINDING")

    def test_033_rejects_old_chocolate_problem(self):
        r = check("033", {"op": "linear_solve", "output": "final_holding"},
                  links=[["小青", "小青"], ["大朋", "大朋"], ["巧克力", "巧克力"]])
        self.assertEqual(r.reason, "TARGET_ENTITY_BINDING")

    def test_021_assume_all_bicycles_passes(self):
        step = {"op": "assume_one_type", "baseline": "bicycle", "output": "bike_counts", "value": [4, 16]}
        self.assertEqual(check("021", step).classification, "direct_verified")

    def test_021_assume_all_tricycles_also_passes(self):
        step = {"op": "assume_one_type", "baseline": "tricycle", "output": "bike_counts"}
        self.assertEqual(check("021", step).status, "PASS")

    def test_021_old_apple_baseline_fails(self):
        step = {"op": "assume_one_type", "baseline": "apple", "output": "bike_counts"}
        self.assertEqual(check("021", step).status, "FAIL")

    def test_021_linear_route_also_solves_both_vehicle_counts(self):
        r = check("021", {"op": "linear_solve", "output": "bike_counts", "value": [4, 16]})
        self.assertEqual(r.classification, "direct_verified")

    def test_021_saved_out_of_order_subgoals_cover_the_ordered_blanks(self):
        anchor, target, mapping = frozen_mapping("021")
        target["entities"].append("轮子")
        self.assertEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")
        # The first requested subgoal solves the tricycle count, which is 16.
        mapping["target_subgoal"]["value"] = 4
        self.assertNotEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")

    def test_021_one_blank_or_an_anchor_only_blank_is_insufficient(self):
        anchor, target, mapping = frozen_mapping("021")
        for last in ([], [{"op": "linear_solve", "output": "梨"}],
                     [{"op": "linear_solve", "output": "苹果", "value": 4}]):
            with self.subTest(last=last):
                mapping["remaining_steps_to_requested"] = last
                self.assertNotEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")

    def test_026_extract_six(self):
        r = check("026", self.factor)
        self.assertEqual(r.classification, "direct_verified")
        self.assertEqual(r.witness["path"]["value"], 8400)
        self.assertEqual(r.witness["steps"][0]["quotients"], [14, 26])

    def test_026_bad_quotients(self):
        self.assertEqual(check("026", dict(self.factor, quotients=[14, 25])).reason,
                         "FALSE_TARGET_OPERATION")

    def test_026_literal_product_links_do_not_certify_an_unrelated_operation(self):
        anchor, target, mapping = frozen_mapping("026")
        self.assertNotEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")
        mapping.update(candidate_hint_goal="value", target_subgoal=self.factor,
                       remaining_steps_to_requested=[])
        self.assertEqual(verify_operation_mapping(anchor, target, mapping).status, "PASS")
        mapping["target_subgoal"] = dict(self.factor, factor=42, quotients=[2, 4])
        self.assertEqual(verify_operation_mapping(anchor, target, mapping).reason, "FALSE_TARGET_OPERATION")

    def test_026_number_fragment_cannot_claim_a_target_operand(self):
        anchor, target, mapping = frozen_mapping("026")
        mapping.update(candidate_hint_goal="value", target_subgoal=self.factor, remaining_steps_to_requested=[])
        mapping["role_correspondences"].append(["12×38", "2"])
        self.assertEqual(verify_operation_mapping(anchor, target, mapping).reason, "TARGET_ENTITY_BINDING")

    def test_019_signed_balance_and_subset_product(self):
        r = check("019", self.balance, remaining=[self.optimize], changes=self.product_goal)
        self.assertEqual((r.status, r.witness["path"]), ("PASS", {"negative_sum": 7, "max_product": 12}))

    def test_019_rejects_wrong_signed_equation(self):
        r = check("019", dict(self.balance, negative_coefficient=-1),
                  remaining=[self.optimize], changes=self.product_goal)
        self.assertEqual(r.reason, "FALSE_TARGET_OPERATION")

    def test_019_negative_sum_not_requested_product(self):
        r = check("019", self.balance, remaining=[], changes=self.product_goal)
        self.assertEqual(r.status, "FAIL")

    def test_019_anchor_choices_do_not_establish_product_optimization(self):
        step = {"op": "subset_product", "output": "max_product", "value": 12}
        self.assertEqual(check("019", step, changes=self.product_goal).reason, "ANCHOR_OPERATION_MISMATCH")

    def test_036_relative_speed_route_in_local_units(self):
        r = check("036", {"op": "linear_solve", "output": "catch_time", "value": 50})
        self.assertEqual(r.classification, "direct_verified")

    def test_035_inclusion_exclusion_subgoal_then_complement(self):
        r = check("035", {"op": "set_regions", "output": "union", "value": 47},
                  remaining=[{"op": "complement", "input": "union", "output": "count", "value": 53}])
        self.assertEqual(r.witness["path"], {"union": 47, "count": 53})

    def test_035_cannot_stop_at_union(self):
        r = check("035", {"op": "set_regions", "output": "union", "value": 47})
        self.assertEqual(r.reason, "INCOMPLETE_PARTIAL_TRANSFER")

    def test_remainder_operation_cannot_claim_complement_count(self):
        s = gate_spec("035")
        p = proposal(s, s, {"op": "remainder", "output": "count", "value": 53})
        self.assertEqual(verify_operation_mapping(s, s, p).reason, "ANCHOR_OPERATION_MISMATCH")

    def test_json_specs_accepted_at_mapping_entry_point(self):
        a, t = gate_spec("026", True), gate_spec("026")
        self.assertEqual(verify_operation_mapping(a.to_dict(), t.to_dict(), proposal(a, t, self.factor)).status,
                         "PASS")

    def test_numeric_claim_cannot_request_unbounded_exponent(self):
        r = check("026", dict(self.factor, value="1e9999999999"))
        self.assertEqual(r.reason, "INVALID_NUMBER")

    def test_unknown_operation_abstains(self):
        r = check("036", {"op": "unrecognized_method", "output": "catch_time"})
        self.assertEqual((r.status, r.classification), ("UNKNOWN", "unknown_unsupported"))

    def test_unsupported_family_abstains(self):
        s = gate_spec("036")
        unsupported = replace(s, family="other_unsupported", executable_model={})
        r = verify_operation_mapping(unsupported, s, {})
        self.assertEqual((r.status, r.classification), ("UNKNOWN", "unknown_unsupported"))

    def test_free_text_may_not_smuggle_uncertified_instruction(self):
        self.assertEqual(check("026", dict(self.factor, instruction="Use last year's answer")).reason,
                         "INVALID_OPERATION")
