"""Hand formalizations for regression tests. Stems come from the public Gate 0 file."""

import json
from functools import lru_cache
from pathlib import Path

from .spec import MathSpec


@lru_cache(maxsize=1)
def _records():
    path = Path(__file__).resolve().parents[2] / "v2_certify/gate0/gate0_public_inputs.jsonl"
    with path.open(encoding="utf-8") as source:
        return {row["episode_id"]: row for row in map(json.loads, source)}


def linear(variables, rows, *, expressions=None, outputs=None, domain="nonnegative_integer"):
    model = {
        "variables": variables,
        "domains": dict.fromkeys(variables, domain),
        "equations": [{"coefficients": dict(zip(variables, coefficients, strict=True)), "rhs": rhs}
                      for coefficients, rhs in rows],
    }
    if expressions:
        model["expressions"] = {name: {"coefficients": coefficients, "constant": constant}
                                for name, (coefficients, constant) in expressions.items()}
    if outputs:
        model["outputs"] = outputs
    return model


def _make(family, entities, name, span, unit, model, known=(), goal="exact_value", **traits):
    quantities = [{"name": role, "value": value, "unit": measure, "stem_span": literal,
                   "is_unknown": False} for role, value, measure, literal in known]
    quantities.append({"name": name, "value": None, "unit": unit,
                       "stem_span": span, "is_unknown": True})
    return dict(family=family, entities=entities, goal_polarity=goal, quantities=quantities,
                requested_quantity=dict(name=name, stem_span=span, unit=unit),
                structural_traits=traits, executable_model=model)


def _array(anchor):
    if anchor:
        return _make("array_geometry", ["老师们", "方阵"], "side", "最外层每边", "人",
                     dict(kind="perimeter", given="count", value=116),
                     [("outer_ring", 116, "人", "116")], geometry_kind="perimeter")
    return _make("array_geometry", ["盆花", "方阵"], "side", "最外层每边", "盆",
                 dict(kind="solid", given="count", value=25),
                 [("flower_count", 25, "盆", "25")], geometry_kind="solid")


def _digits(anchor):
    if anchor:
        return _make("transfer_ratio", ["欢欢", "乐乐", "卡片"], "card_counts",
                     "原来欢欢有张卡片，乐乐有张卡片", "张",
                     linear(["huan", "le"], [([1, -3], 0), ([1, -1], 20)], outputs=["huan", "le"]),
                     [("ratio", 3, "倍", "3"), ("given_cards", 10, "张", "10")],
                     "multi_blank", total_conserved=True)
    return _make("linear_system", ["大壮", "原数", "错数"], "number_blanks",
                 "原数是错数的倍．(2)原来这个数是", "数",
                 linear(["original_number", "shortened_number"],
                        [([1, -10], 0), ([1, -1], 504)],
                        expressions={"place_ratio": ({}, 10)}, outputs=["place_ratio", "original_number"]),
                 [("difference", 504, "数", "504"), ("trailing_digit", 0, "数", "0")], "multi_blank")


def _benches(anchor):
    if anchor:
        return _make("surplus_deficit", ["草莓", "小朋友"], "strawberry_count", "这盘草莓有个", "个",
                     linear(["strawberry_count", "children"], [([1, -2], 12), ([1, -5], -6)]),
                     [("small_share", 2, "个", "2"), ("surplus", 12, "个", "12"),
                      ("large_share", 5, "个", "5"), ("deficit", 6, "个", "6")])
    return _make("surplus_deficit", ["长椅", "学生"], "unseated", "还剩下多少学生无座位", "人",
                 linear(["students", "benches"], [([1, -8], 50), ([1, -12], -10)],
                        expressions={"unseated": ({"students": 1, "benches": -7}, 0)}),
                 [("first_capacity", 8, "人", "8"), ("second_capacity", 12, "人", "12"),
                  ("surplus", 50, "人", "50"), ("vacant", 10, "人", "10"), ("last_capacity", 7, "人", "7")])


def _clubs(anchor):
    if anchor:
        return _make("set_overlap", ["音乐活动", "体育活动"], "intersection", "两项都参加", "人",
                     dict(a=21, b=16, universe=42, outside_both=6),
                     [("universe", 42, "人", "42"), ("a", 21, "人", "21"),
                      ("b", 16, "人", "16"), ("outside_both", 6, "人", "6")])
    return _make("set_overlap", ["科技兴趣小组", "英语兴趣小组"], "a_only",
                 "[fixture omitted]", "人", dict(a=20, b=17, intersection=9),
                 [("a", 20, "人", "20"), ("b", 17, "人", "17"), ("intersection", 9, "人", "9")])


def _signs(anchor):
    terms = [11, 9, 7, 5, 3, 1] if anchor else list(range(9, 0, -1))
    rhs = 0 if anchor else 31
    return _make("partition_counting", ["算式"] if anchor else ["减数"],
                 "signs" if anchor else "max_product", "使算式成立" if anchor else "乘积最大",
                 "符号" if anchor else "数", dict(mode="signed_subset_product", terms=terms, signed_total=rhs),
                 [(f"term_{i}", n, "数", str(n)) for i, n in enumerate(terms)] +
                 [("signed_total", rhs, "数", str(rhs))],
                 "multi_blank" if anchor else "maximize", allow_duplicate_elements=False,
                 allow_singleton=True, extremum_direction=None if anchor else "max")


def _wheels(anchor):
    if anchor:
        return _make("chicken_rabbit", ["苹果", "梨"], "fruit_counts", "个苹果，个梨", "个",
                     linear(["apple", "pear"], [([1, 1], 12), ([3, 2], 29)], outputs=["apple", "pear"]),
                     [("heads", 12, "个", "12"), ("weighted_total", 29, "元", "29"),
                      ("apple_price", 3, "元", "3"), ("pear_price", 2, "元", "2")], "multi_blank")
    return _make("chicken_rabbit", ["自行车", "三轮车"], "bike_counts", "自行车有辆，三轮车有辆", "辆",
                 linear(["bicycle", "tricycle"], [([1, 1], 20), ([2, 3], 56)], outputs=["bicycle", "tricycle"]),
                 [("heads", 20, "辆", "20"), ("weighted_total", 56, "个", "56")], "multi_blank")


def _cakes(anchor):
    return _make("partition_counting", ["练习本", "个人"] if anchor else ["蛋糕", "盘子"],
                 "count", "不同的方法" if anchor else "不同的放法", "种",
                 dict(mode="parts", total=6 if anchor else 7, parts=2 if anchor else 3),
                 [("total", 6 if anchor else 7, "本" if anchor else "块", "6" if anchor else "7"),
                  ("parts", 2 if anchor else 3, "个", "2" if anchor else "3")],
                 containers_distinguishable=anchor, allow_empty_parts=False, allow_duplicate_elements=True)


def _factors(anchor):
    pairs = [[12, 38], [12, 34], [24, 14]] if anchor else [[22, 84], [42, 156]]
    spans = ["38", "34", "14"] if anchor else ["84", "156"]
    return _make("arithmetic_factoring", spans, "value", "=", "数",
                 dict(terms=pairs), [(f"operand_{n}", n, "数", str(n)) for n in dict.fromkeys(
                     n for pair in pairs for n in pair)])


def _dolls(anchor):
    if anchor:
        return _make("transfer_ratio", ["甲区", "乙区"], "final_holding", "甲区现在有观众人", "人",
                     linear(["final_holding", "other_holding"], [([1, 1], 531), ([1, -2], 0)]),
                     [("original_total", 561, "人", "561"), ("departed", 40, "人", "40"),
                      ("arrived", 10, "人", "10"), ("ratio", 2, "倍", "2")], total_conserved=False)
    initial, other_initial, ratio = 15, 9, 2
    # initial + x = ratio * (other_initial - x).
    model = linear(["transfer_delta"], [([1 + ratio], ratio * other_initial - initial)],
                   expressions={"final_holding": ({"transfer_delta": 1}, initial),
                                "other_holding": ({"transfer_delta": -1}, other_initial)})
    model["domains"].update(final_holding="nonnegative_integer", other_holding="nonnegative_integer")
    return _make("transfer_ratio", ["小敏", "小花"], "transfer_delta", "小花给小敏个娃娃", "个", model,
                 [("initial_holding", initial, "个", "15"), ("other_initial", other_initial, "个", "9"),
                  ("ratio", ratio, "倍", "2")], total_conserved=True)


def _candy(anchor):
    if anchor:
        return _make("transfer_ratio", ["小青", "大朋", "巧克力"], "final_holding", "小青现在有块巧克力", "块",
                     linear(["final_holding", "other_holding"], [([1, 1], 32), ([-3, 1], 0)]),
                     [("original_total", 32, "块", "32"), ("given", 4, "块", "4"), ("ratio", 3, "倍", "3")],
                     total_conserved=True)
    return _make("transfer_ratio", ["小明", "小红", "糖"], "original_holding", "小明原来有块糖", "块",
                 linear(["final_holding", "other_holding"], [([1, 1], 105), ([1, -4], 0)],
                        expressions={"original_holding": ({"final_holding": 1}, 3)}),
                 [("original_total", 103, "块", "103"), ("eaten", 3, "块", "3"),
                  ("bought", 5, "块", "5"), ("ratio", 4, "倍", "4")], total_conserved=False)


def _colors():
    return _make("set_overlap", ["红色", "黑色", "蓝色"], "union", "共有种不同颜色", "种",
                 dict(a=2, b=2, intersection=1),
                 [("a", 2, "种", "红色和黑色"), ("b", 2, "种", "黑色和蓝色"),
                  ("intersection", 1, "种", "黑色")])


def _multiples(anchor):
    if anchor:
        return _colors()
    return _make("divisibility_remainder", ["3", "5"], "count", "倍数的数有个", "个",
                 dict(mode="neither_multiple", lower=1, upper=100, divisors=[3, 5]),
                 [("lower", 1, "数", "1"), ("upper", 100, "数", "100"),
                  ("first_divisor", 3, "数", "3"), ("second_divisor", 5, "数", "5")])


def _catch(anchor):
    unit = "分钟" if anchor else "秒"
    gap, fast, slow = (1650, 60, 50) if anchor else (100, 3, 1)
    return _make("speed_distance", ["艾迪", "薇儿"] if anchor else ["小米", "小花"],
                 "catch_time", "分钟后艾迪追上薇儿" if anchor else "秒后小米第一次追上小花", unit,
                 linear(["catch_time"], [([fast - slow], gap)], domain="nonnegative_rational"),
                 [("gap", gap, "米", str(gap)), ("fast_speed", fast, f"米/{unit}", str(fast)),
                  ("slow_speed", slow, f"米/{unit}", str(slow))], unit_system=f"米/{unit}")


def _sports(anchor):
    if anchor:
        return _colors()
    return _make("set_overlap", ["乒乓球", "游泳"], "intersection", "最多有多少人两种运动都会", "人",
                 dict(universe=46, a=40, b=38),
                 [("universe", 46, "人", "46"), ("a", 40, "人", "40"), ("b", 38, "人", "38")],
                 "maximize", extremum_direction="max")


_BUILDERS = {"009": _array, "011": _digits, "012": _benches, "013": _clubs, "019": _signs,
             "021": _wheels, "023": _cakes, "026": _factors, "032": _dolls, "033": _candy,
             "035": _multiples, "036": _catch, "040": _sports}


def gate_spec(episode, anchor=False):
    """Build a fresh target or pinned-anchor spec using the literal public stem."""
    suffix = episode.removeprefix("G0-")
    record = _records()["G0-" + suffix]
    source = record["pinned_anchor" if anchor else "target_question_public"]
    data = _BUILDERS[suffix](anchor)
    data.update(stem=source["stem"], problem_id=record["pinned_anchor"]["qid"] if anchor else record["current_qid"])
    return MathSpec.from_dict(data)
