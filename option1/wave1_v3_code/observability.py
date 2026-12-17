"""Independent reading of the public tutoring exercise. No lookups or data files.

The parser handles the controlled English constructions in those exercises.
Raises ValueError if it cannot establish a unique trace from the prose.
"""
import ast
import operator
import re


def _require(condition, detail):
    if not condition:
        raise ValueError(detail)


def _one(pattern, text):
    hits = re.findall(pattern, text)
    _require(len(hits) == 1, f"Expected a unique {pattern!r} in {text!r}")
    return hits[0]


def _numbers(clause):
    return [int(n) for n in re.findall(r"\d+", clause)]


def _quantity(phrase):
    # A count, or a count of groups with a per-group quantity.
    n = _numbers(phrase)
    _require(len(n) in (1, 2), phrase)
    return n[0] if len(n) == 1 else n[0] * n[1]


def _prior_to_site(problem):
    opening = problem.split(". On silver ")[0]
    base, _, instructions = opening.partition(". Before the site addition, ")
    sentence = base.split(". ")[-1]
    _require("base" in sentence, sentence)
    parts = re.split(r"\b(and|plus|minus|less|excluding|after removing|after taking out)\b", sentence)
    _require(len(parts) in (1, 3), sentence)
    value = _quantity(parts[0])
    if len(parts) == 3:
        value += (1 if parts[1] in ("and", "plus") else -1) * _quantity(parts[2])
    if not instructions:
        return value
    for step in instructions.split(", then "):
        n = _numbers(step)
        if step == "take twice that amount":
            value *= 2
        elif re.fullmatch(r"include \d+ extra pairs", step):
            value += 2 * n[0]
        elif re.fullmatch(r"add a net bonus of \d+ minus \d+", step):
            value += n[0] - n[1]
        elif re.fullmatch(r"multiply by the difference of \d+ and \d+", step):
            value *= n[0] - n[1]
        elif re.fullmatch(r"multiply the amount by the sum of \d+ and \d+", step):
            value *= sum(n)
        elif re.fullmatch(r"deduct the sum of \d+ and \d+", step):
            value -= sum(n)
        elif re.fullmatch(r"multiply by \d+", step):
            value *= n[0]
        elif re.fullmatch(r"add (?:a further )?\d+(?: sets of \d+)?", step):
            value += _quantity(step)
        elif re.fullmatch(r"deduct \d+|remove \d+ lots of \d+", step):
            value -= _quantity(step)
        else:
            raise ValueError(step)
    return value


def _arithmetic(node):
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    operations = {ast.Mult: operator.mul, ast.Add: operator.add, ast.Sub: operator.sub}
    _require(isinstance(node, ast.BinOp) and type(node.op) in operations, "Unknown operation")
    return operations[type(node.op)](_arithmetic(node.left), _arithmetic(node.right))


def _equation(text):
    lhs, rhs = _one(r"([0-9()+×-]+)=(\d+)(?: per bundle)?\.$", text)
    try:
        node = ast.parse(lhs.replace("×", "*"), mode="eval").body
    except SyntaxError as err:
        raise ValueError(text) from err
    total = _arithmetic(node)
    _require(isinstance(node, ast.BinOp), text)
    return (type(node.op), _arithmetic(node.left), _arithmetic(node.right),
            int(rhs), total == int(rhs))


def judge(public):
    """Return the move, two task nouns and turn citations from one public record."""
    p = public["problem"]
    focus, plan, _ = _one(r"\b([a-z]+) for \d+ bundles on (gold|silver) at (east|west)", p)
    sibling, rate = _one(r"Also check ([a-z]+) for \d+ groups at (\d+) each\.", p)
    _require(focus != sibling and "Either site can demonstrate the required plan." in p, p)
    _require(re.search(r"(?:[Oo]nly our team|[Jj]udge only our team)", p)
             and "visiting team" in p, p)
    base = _prior_to_site(p)
    additions = {}
    for color in ("silver", "gold"):
        east, west = _one(rf"On {color} add (\d+) at east or (\d+) at west", p)
        additions[color] = dict(east=int(east), west=int(west))
    recipe = _one(r"instead\. ([^.]+)\.", p)
    factors = _numbers(recipe)
    _require(recipe == "The adjusted count is one bundle" or
             (len(factors) == 2 and recipe.startswith(("For one bundle combine ",
              "Each bundle takes ", "Multiply this adjusted portion by "))), recipe)

    first = last = keep = None
    stalled = False
    previous_batch = set()
    stage = 0
    for number, turn in enumerate(public["turns"], 1):
        ref = f"E{number}"
        speaker, text = turn["speaker"], turn["text"]
        _require(speaker in ("learner", "tutor"), text)
        learner = speaker == "learner"
        if "visiting team's" in text:
            _require("our team's" not in text, text)
            continue
        if re.search(rf"\b{sibling}\b", text):
            op, groups, unit, _, correct = _equation(text)
            _require(op is ast.Mult and unit == int(rate) and keep is None, text)
            if "fresh batch alone" in text:
                _require(learner and correct and groups not in previous_batch, text)
                keep = ref
            previous_batch.add(groups)
            continue
        _require(re.search(rf"\b{focus}\b", text), text)
        if f"stuck on our team's {focus}" in text:
            _require(learner and first is None, text)
            stalled = True
            continue
        op, left, right, reported, correct = _equation(text)
        if f"our team's {focus} at " in text:
            site, used = _one(r"at (east|west) on (gold|silver)", text)
            _require(stage == 0 and (first is None or "correct that count" in text), text)
            # An explicit correction supersedes the preceding attempted portion.
            first = last = ref
            independent = learner
            valid = (correct and op is ast.Add and left == base
                     and right == additions[used][site])
            portion = reported
            continue
        _require(first and factors and learner, text)
        if f"our team's {focus} portion times " in text:
            _require(stage == 0, text)
            multiplier = int(_one(r"portion times (\d+)", text))
            valid &= (correct and op is ast.Mult and left == portion
                      and right == multiplier == factors[0])
            subtotal = reported
            stage = 1
        elif f"extras to my multiplied {focus} subtotal" in text:
            _require(stage == 1, text)
            valid &= (correct and op is ast.Add and left == subtotal and right == factors[1])
            stage = 2
        else:
            raise ValueError(text)
        last = ref

    _require(first and keep and stage == (2 if factors else 0), "Incomplete trace")
    if not valid:
        move = "Repair"
    elif used != plan:
        move = "Contrast"
    elif independent:
        move = "Recognize"
    elif stalled:
        move = "Enable"
    else:
        move = "Elicit"
    return dict(move=move, focus=focus, evidence=last,
                source=first if first != last else "self", sibling=sibling, keep=keep)
