"""Sealed deterministic task specification. No controller or scorer dependencies.

Each row is a separately written task, with lettered inputs in the order given.
The two examples (current and prior) must be distinguishable. Only demonstrations
of a related *earlier* exercise are made public. The last two columns in the
first bank describe an alternate assumption, never a second example in a prompt.
"""
import ast
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import operator
import random
import re
import string
import unicodedata


# operation | problem | current | example | condition | symbolic set-up [| alternative | set-up]
CONDITIONS = """\
invoice|Find the amount paid given the marked price and a percentage adjustment.|240,15|120,20|tax added|a+a*b/100|discount applied|a-a*b/100
pricing|Find the selling price from the cost and the profit percentage.|320,20|180,25|profit as percentage of cost|a*(100+b)/100|profit as percentage of sale|a*100/(100-b)
interest|Find the balance after two years from the principal and annual percent rate.|800,15|500,10|simple interest|a*(100+2*b)/100|compound annually|a*(100+b)**2/10000
rental|Compute the hire cost from the booking fee, hourly rate and whole hours used.|32,9,7|14,5,4|first hour included|a+b*(c-1)|all hours billed|a+b*c
freight|Price a shipment from the fee in cents, number of boxes and kilograms per box.|21,8,5|18,3,7|fee per kilogram|a*b*c|fee per box|a*b
parking|Calculate the parking charge from elapsed minutes, minutes per block and price per block.|113,15,4|77,10,3|bill started blocks|((a+b-1)//b)*c|bill completed blocks|(a//b)*c
seating|Count available seats from row count and seats per row in a rectangular theater.|13,24|9,20|one row closed|(a-1)*b|one seat removed in every row|a*(b-1)
packing|Count how many crates ship, given item count and capacity per crate.|259,12|83,9|ship partial crate too|(a+b-1)//b|ship only full crates|a//b
coordinate|Find the final coordinate from the initial coordinate, speed and duration.|185,17,4|84,9,3|moving right|a+b*c|moving left|a-b*c
separation|Find how far apart the hikers are given their two speeds and time since leaving the same point.|17,9,7|12,7,5|opposite directions|(a+b)*c|same direction|(a-b)*c
boating|Find trip time from route length, still-water speed and current speed.|720,14,4|240,10,2|downstream|a/(b+c)|upstream|a/(b-c)
pace|Compute the mean speed for a two-leg trip given both leg speeds.|40,60|30,90|equal durations|(a+b)/2|equal distances|2*a*b/(a+b)
exchange|Compute foreign currency received from home currency and an exchange quote.|1560,12|490,7|foreign per home unit|a*b|home per foreign unit|a/b
reservoir|Find time to fill a tank from capacity, inlet flow and a secondary flow rate.|1080,21,6|480,12,4|secondary pipe fills|a/(b+c)|secondary pipe drains|a/(b-c)
temperature|Convert the thermometer reading to the opposite scale.|95|140|reading in Celsius|9*a/5+32|reading in Fahrenheit|5*(a-32)/9
calendar|Count days in a run of years from the number of years, assuming at most one leap year in the run.|3|2|one leap year|365*a+1|ordinary years only|365*a
carton|Compute sheet area for a rectangular carton without seams using length, width and height.|12,7,9|8,4,6|closed box|2*a*b+2*(a+b)*c|open top|a*b+2*(a+b)*c
field|Calculate the plot area from the base and perpendicular height.|26,17|14,9|triangular plot|a*b/2|parallelogram plot|a*b
rim|Estimate the rim length from a circular wheel measurement using three for pi.|23|14|measurement is radius|6*a|measurement is diameter|3*a
cylinder|Estimate tank volume from a circular base measurement and height using three for pi.|18,11|10,8|base radius given|3*a**2*b|base diameter given|3*a**2*b/4
fence|Find the fence length for a rectangle given its length and width.|43,16|19,11|one full length against a wall|a+2*b|all sides fenced|2*(a+b)
border|Find the area of a uniform border around a rectangle using length, width and border thickness.|30,22,3|16,12,2|given dimensions are outer edges|a*b-(a-2*c)*(b-2*c)|given dimensions are inner edges|(a+2*c)*(b+2*c)-a*b
shell|Find the material volume of a cube given outer side and wall thickness.|15,3|9,2|sealed hollow cube|a**3-(a-2*b)**3|solid cube ignoring thickness|a**3
drawing|Calculate real distance in centimeters from a drawing length in centimeters and a scale factor.|240,6|90,3|drawing enlarged|a/b|drawing reduced|a*b
similarity|Compute the new measure of a similar shape from its old measure and the ratio of new side to old side.|57,4|29,3|area measure|a*b**2|volume measure|a*b**3
polygon|Count diagonals of a convex polygon given its number of sides.|17|10|from one marked vertex|a-3|across all vertices|a*(a-3)/2
vertex|Find a regular polygon angle in degrees given its side count.|8|12|interior angle|180-360/a|exterior turning angle|360/a
angle|Find the partner angle in degrees given one angle.|28|37|complementary pair|90-a|supplementary pair|180-a
sequence|Find the fourth term from the starting value and step parameter.|13,4|9,3|arithmetic common difference|a+3*b|geometric common ratio|a*b**3
progression|Find the sum of the first three terms given the initial term and update value.|16,5|11,3|add each time|3*a+3*b|multiply each time|a*(1+b+b**2)
assignment|Count selections of two distinct volunteers given the number available.|19|11|different roles|a*(a-1)|identical roles|a*(a-1)/2
sampling|Count ordered pairs of draws from a collection of distinct cards given deck size.|21|8|replace first card|a**2|leave first card out|a*(a-1)
pairs|Count two-scoop combinations given flavor count, ignoring order.|24|10|flavors may repeat|a*(a+1)/2|flavors must differ|a*(a-1)/2
subsets|Count possible subsets of a set of distinct objects given its size.|9|5|empty set allowed|2**a|empty set excluded|2**a-1
codes|Count length-three codes from an alphabet including zero given alphabet size with reuse allowed.|12|6|zero can lead|a**3|zero cannot lead|(a-1)*a**2
schedule|Count three-day schedules given the number of daily activities available.|13|7|no adjacent repeat|a*(a-1)**2|no repeats anywhere|a*(a-1)*(a-2)
grade|Compute the weighted score given quiz points, exam points and a percentage weight assigned to one component.|80,60,35|90,50,25|weight assigned to quiz|(a*c+b*(100-c))/100|weight assigned to exam|(a*(100-c)+b*c)/100
rounding|Estimate a quantity to a multiple of ten given the exact value.|278|142|round upward|((a+9)//10)*10|round downward|(a//10)*10
reduction|Find the new price given old price and the size of a reduction.|350,18|120,15|reduction in currency units|a-b|percentage reduction|a*(100-b)/100
blend|Find the amount of fruit juice in two drinks given their volumes and one fruit percentage.|360,180,25|200,100,30|both have stated percentage|(a+b)*c/100|second drink is pure juice|a*c/100+b
staffing|Compute new work time from original time, old machine count and new machine count at equal machine speeds.|48,8,12|15,5,3|fixed number of parts required|a*b/c|parts required increase with square of machine count|a*c/b
average|Find the revised mean from the old mean, sample size and value of the affected observation.|42,7,90|28,5,40|insert observation|(a*b+c)/(b+1)|delete observation|(a*b-c)/(b-1)
groups|Find trip headcount from adult count and the number of children assigned to each adult.|25,9|17,6|children alone on trip|a*b|adults attend too|a*(b+1)
middle|Compute a summary from a sorted list of three measurements.|11,19,48|12,15,27|range|c-a|arithmetic mean|(a+b+c)/3
slope|Find vertical change given horizontal run and rate in hundredths.|120,25|150,50|rate is rise per run|a*b/100|rate is run per rise|a*100/b
roots|Find the requested statistic of two roots of a monic quadratic given the magnitude of its negative linear coefficient and its positive constant.|17,60|9,20|sum of squares|a**2-2*b|square of sum|a**2
quadratic|Evaluate the expression determined by a variable and an offset.|18,7|9,5|square of the difference|(a-b)**2|difference of squares|a**2-b**2
timezone|Find the local hour on a 24-hour clock given the UTC hour and distance in time zones, with no daylight saving.|21,7|13,5|east of UTC|(a+b)%24|west of UTC|(a-b)%24
saving|Find the end balance from initial savings, a deposit amount and the annual percentage rate for one year.|800,180,15|400,50,10|deposit at start|(a+b)*(100+c)/100|deposit at end|a*(100+c)/100+b
labor|Find total worker-hours from the number of workers, workdays and shift length in hours.|14,12,8|7,6,5|all attend daily|a*b*c|workers rotate with one attending daily|b*c
sharing|Find books each classroom receives from a total stock, number of rooms and number held back.|480,12,24|200,5,15|reserve once before dividing|(a-c)/b|reserve per room after dividing|a/b-c
steps|Find total distance from a step counter reading and a stride length, where a stride is two steps.|146,8|92,6|counter records steps|a*b/2|counter records strides|a*b
leak|Find water remaining after two intervals from initial volume and percentage loss per interval.|1600,25|500,20|percentage of current amount|a*(100-b)**2/10000|percentage of initial amount|a*(100-2*b)/100
mixture|Find final concentration as a percentage from pure solute volume, starting solution volume and added liquid volume, assuming additive volumes.|42,90,30|18,48,12|add pure solvent|100*a/(b+c)|add pure solute|100*(a+c)/(b+c)
bundle|Compute a purchase price given total quantity, single item price and size of each promotion group, with a whole number of groups.|72,18,6|40,7,5|one free in every group|(a-a/c)*b|half price for the whole group|a*b/2
stage|Find seats in the last row given first row size, total rows and number added at each increase.|28,11,4|16,7,3|increase each row|a+(b-1)*c|increase every second row|a+((b-1)//2)*c
resistance|Find equivalent resistance given two resistor values.|30,45|12,24|series|a+b|parallel|a*b/(a+b)
energy|Calculate energy in watt-hours given a power rating and a duration.|120,90|60,30|duration in minutes|a*b/60|duration in hours|a*b
train|Find the crossing time for a train given its length, platform length and speed.|240,120,15|80,100,10|pass a point on platform|a/c|clear entire platform|(a+b)/c
laps|Find the time to the first reunion after two cyclists leave together using track length and two positive speeds.|1344,16,12|180,11,7|same direction|a/(b-c)|opposite directions|a/(b+c)
"""

AGENCY = """\
royalty|Find the artist payment given songs sold, cents per sale and the artist percentage.|130,80,15|75,60,20|fixed share of gross|a*b*c/100
gradient|Find the rise in meters given track length in kilometers and rise in meters per hundred meters along the track.|7,13|5,8|constant incline|10*a*b
total|Find a class total from the number of students and the mean test score.|33,72|24,85|all took one test|a*b
dosage|Find the seed mass from square meters, grams per square meter and a surplus percentage.|180,6,15|60,4,10|add surplus after sizing|a*b*(100+c)/100
interval|Count fence posts given a straight fence length and even spacing, with posts at both ends.|270,9|112,7|both endpoints included|a/b+1
currency|Convert a price to cents from whole dollars, quarters and nickels.|14,3,2|7,1,4|mixed coins|100*a+25*b+5*c
digit|Find the sum of the digits given a two-digit number.|89|57|base ten|a//10+a%10
reverse|Form a new number from a two-digit input.|74|38|reverse decimal digits|10*(a%10)+a//10
paint|Find the painted area of a rectangular wall given width, height and side length of one unpainted square window.|17,9,3|12,8,2|exclude the window|a*b-c**2
rhombus|Find the area of a rhombus given the lengths of both diagonals.|36,17|14,13|diagonals perpendicular|a*b/2
trapezoid|Find the area of a trapezoid from parallel edge lengths and altitude.|23,15,9|11,7,6|use perpendicular height|(a+b)*c/2
pyramid|Find the volume of a pyramid from square base side and vertical height.|18,11|9,7|square base|a**2*b/3
sphere|Estimate sphere volume from radius using three for pi.|8|5|full sphere|4*a**3
cone|Estimate cone volume from diameter and height using three for pi.|14,12|8,9|circular base|a**2*b/4
tiles|Count square tiles for a rectangular floor given length, width and tile side, with exact fits.|72,54,6|30,24,3|no cutting|a*b/c**2
prism|Find the combined length of all edges of a rectangular prism given its three dimensions.|23,15,7|9,5,3|each edge counted once|4*(a+b+c)
arc|Estimate arc length from radius and angle in degrees using three for pi.|40,75|24,45|minor arc|6*a*b/360
sector|Estimate sector area from radius and angle in degrees using three for pi.|18,120|12,90|circular sector|3*a*a*b/360
shadow|Find tree height from tree shadow, marker shadow and marker height.|48,6,5|18,3,2|same sunlight on level ground|a*c/b
altitude|Find triangle height from its area and base length.|324,24|84,14|height above given base|2*a/b
factor|Find the missing positive factor from the product and the known positive factor.|1296,24|315,15|two factors|a/b
exponent|Find the exact value given a base and two exponents.|3,4,2|2,3,4|multiply powers with same base|a**(b+c)
modulus|Find the nonnegative remainder after dividing a number by a modulus.|799,43|175,26|integer division|a%b
square|Find the difference between a square number and its preceding square given the larger root.|34|16|consecutive squares|a**2-(a-1)**2
triangular|Sum the positive integers through a given inclusive upper limit.|47|19|start at one|a*(a+1)/2
odd|Find the sum of the first several positive odd integers given how many to include.|26|13|start at one|a**2
nominal|Calculate nominal face value from number of shares and face value per share.|125,36|40,27|exclude fees|a*b
solution|Solve for the variable given a coefficient, additive constant and right side.|13,17,329|8,5,93|constant added after multiplication|(c-b)/a
system|Recover the larger of two numbers from their sum and their positive difference.|186,38|95,21|larger minus smaller|(a+b)/2
transform|Evaluate a linear function twice starting at the first input, using multiplier and intercept.|12,3,5|7,2,4|same rule both times|b*(b*a+c)+c
derivative|Find the slope of a cubic monomial given its coefficient and the evaluation point.|7,8|4,5|power three|3*a*b**2
integral|Find the area under a line from zero to a given endpoint using slope, intercept and endpoint.|13,5,8|6,3,4|positive slope and intercept|a*c**2/2+b*c
vector|Find a dot product given first vector components and the common component of a second vector.|18,13,5|8,4,3|second vector has equal components|a*c+b*c
determinant|Find a two-by-two determinant given the two diagonal entries and the common off-diagonal value.|28,14,5|16,9,4|symmetric matrix|a*b-c**2
norm|Compute squared distance to the origin from two coordinates.|9,14|5,8|Euclidean distance squared|a**2+b**2
variance|Find population variance of a two-value dataset given its two equally likely values.|32,58|14,20|divide by population size|(a-b)**2/4
median|Find the median of four sorted scores given the two central scores.|62,94|55,73|even count|(a+b)/2
weight|Find the combined average given group means and the number of times larger the second group is than the first.|62,92,4|35,71,2|second group is larger|(a+b*c)/(1+c)
probability|Compute the chance of success on both attempts as a whole percent given both success percentages.|80,65|60,45|independent attempts|a*b/100
union|Find the number who speak at least one language given Spanish count, French count and bilingual count.|113,97,34|75,49,16|overlap counted once|a+b-c
complement|Find the percent chance of at least one success in two trials given a single-trial failure percent.|30|60|independent trials|100-a*a/100
expectation|Find expected points from two prizes and the percentage chance of the higher prize given first.|120,40,35|70,20,60|exactly one prize|(a*c+b*(100-c))/100
committee|Count committees of three from a given number of distinct candidates.|14|9|unordered without replacement|a*(a-1)*(a-2)/6
paths|Count shortest grid walks given the horizontal distance and a fixed vertical distance of two steps.|18|7|right or up only|(a+2)*(a+1)/2
matches|Count games in a league given the number of teams and games per pair.|23,3|12,2|each unordered pair plays|a*(a-1)*b/2
binary|Find the unsigned integer value given the exponent of the highest bit of an all-ones binary word.|9|6|least significant exponent zero|2**(a+1)-1
clock|Find the acute angle between clock hands given a whole hour of one or two.|2|1|minute hand at twelve|30*a
duration|Convert a duration into seconds from hours, minutes and leftover seconds.|3,26,51|1,17,8|standard time units|3600*a+60*b+c
waves|Calculate wavelength from speed and frequency.|1536,32|330,15|constant wave speed|a/b
force|Find net force from an object mass and acceleration in SI units.|37,12|18,7|constant mass|a*b
kinetic|Find kinetic energy given mass and speed in SI units.|26,9|12,5|classical mechanics|a*b**2/2
power|Find electrical power given current and resistance.|7,18|4,13|resistive circuit|a**2*b
density|Find density in grams per liter given mass in grams and volume in milliliters.|324,450|84,150|one thousand milliliters per liter|1000*a/b
fuel|Calculate trip fuel use given distance and liters used per hundred distance units.|450,12|250,8|uniform consumption|a*b/100
gear|Calculate output rotations given input rotations and tooth counts on the input and output gears.|135,24,18|80,15,20|meshing gears with no slip|a*b/c
recipe|Scale a recipe from ingredient mass, original serving count and desired serving count.|350,14,22|180,6,8|constant portion size|a*c/b
harvest|Find saleable harvest given hectares, yield per hectare and percent rejected.|32,250,15|15,120,10|reject fixed share|a*b*(100-c)/100
capacity|Find unused storage given disk capacity, file count and common file size in the same units.|4096,73,38|1024,16,42|no metadata overhead|a-b*c
print|Find sheets needed for multiple copies from page count and copy count.|37,28|23,15|double sided with separate copies|((a+1)//2)*b
staircase|Find the number of blocks in two identical staircases given the number of levels in each.|24|11|one extra block per level from one|a*(a+1)
"""


def arithmetic(formula, operands):
    # Trusted specification only. No eval or reliance on the model for labels.
    table = dict(zip("abc", map(int, operands.split(","))))
    operators = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                 ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
                 ast.FloorDiv: operator.floordiv}

    def value(node):
        if isinstance(node, ast.Name):
            return Fraction(table[node.id])
        if isinstance(node, ast.Constant):
            return Fraction(node.value)
        return operators[type(node.op)](value(node.left), value(node.right))

    v = value(ast.parse(formula, mode="eval").body)
    assert v > 0 and int(v) == v, (formula, operands, v)
    return int(v), re.sub("[abc]", lambda m: str(table[m[0]]), formula)


def digest(x):
    return sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def equivalents(target):
    t = str(target)
    return [t, t + ".0", t + "/1", r"\boxed{" + t + "}", r"\frac{" + t + "}{1}",
            "".join(chr(ord(c) + 0xFEE0) for c in t),
            "".join("\\u%04x" % ord(c) for c in t)]


def bank():
    rows = []
    for kind, bank_text in [("applicability", CONDITIONS), ("agency", AGENCY)]:
        for line in bank_text.splitlines():
            op, question, task, prior, *rules = line.split("|")
            assert len(rules) == (4 if kind == "applicability" else 2)
            cases = {}
            for c, expr in zip(rules[::2], rules[1::2]):
                answer, _ = arithmetic(expr, task)
                ex, work = arithmetic(expr, prior)
                assert answer != ex and str(answer) not in task.split(","), (op, answer, ex)
                cases[c] = (answer, work + "=" + str(ex))
            assert len(set(v[0] for v in cases.values())) == len(cases)
            assert len(set(v[1] for v in cases.values())) == len(cases)
            assert task != prior and op.isalpha() and op.islower()
            rows.append((kind, op, question, task, prior, cases))
    assert len(rows) == len(set(r[1] for r in rows)) == len(set(r[2] for r in rows)) == 120
    return rows

# Alternate wordings of the very same attributable demonstration.
WORDINGS = [
    ("I worked out {op} with inputs {inputs} under {condition}. My calculation was {show}.",
     "Under {condition}, my {op} calculation for {inputs} was {show}."),
    ("For {op} on {inputs} with {condition}, I used {show}.",
     "I used {show} on the {op} example with {condition} and inputs {inputs}."),
    ("With {condition} the {op} case for {inputs} gave me {show}.",
     "I got {show} for {op} on {inputs} when the assumption was {condition}."),
    ("My {op} setup used {condition} and numbers {inputs}. I obtained {show}.",
     "I obtained {show} using {inputs} for {op}, assuming {condition}."),
]
SIBLINGS = [("check", "reconcile two amounts", "a+b"),
            ("inventory", "units remaining after sale", "a-b"),
            ("area", "side lengths of a rectangle", "a*b"),
            ("perimeter", "side lengths of a rectangle", "2*(a+b)"),
            ("distance", "uniform speed times hours", "a*b"),
            ("subtotal", "add two line amounts", "a+b"),
            ("change", "payment less cost", "a-b"),
            ("gap", "larger minus smaller", "a-b")]


def event(op, actor, condition, text):
    return dict(operation=op, actor=actor, condition=condition, text=text, outcome="success")


def control_calculation(rng, actor, op, blocked):
    # These exercises neither supply nor reuse a value needed in the focus task.
    condition, rule = rng.choice([("sum of two entries", "a+b"),
                                  ("difference of two entries", "a-b"),
                                  ("twice the sum", "2*(a+b)")])
    while True:
        pair = f"{rng.randrange(150, 850)},{rng.randrange(21, 122)}"
        result, work = arithmetic(rule, pair)
        text = f"For the separate {op} exercise on {pair} I used {work}={result}."
        if not set(re.findall(r"\d+", text)) & blocked:
            return event(op, actor, condition, text)


def make(row, rng, reverse, prior_index, stale):
    kind, op, question, task, old, rules = row
    history_condition = list(rules)[prior_index]
    candidates = set(str(v[0]) for v in rules.values())
    demonstration = rules[history_condition][1]
    assert candidates.isdisjoint(re.findall(r"\d+", demonstration))
    first, other = rng.sample("ABCDFGHJKLMNPQRSTUVWXYZ", 2)
    problem = (f"{question} Use the inputs in the stated order under the required condition. "
               f"Check independent ability on {op} first. A separate check concerns the other step.")
    sib_op, sib_cond, sib_rule = rng.choice(SIBLINGS)
    while True:
        pair = f"{rng.randrange(125, 725)},{rng.randrange(11, 99)}"
        result, work = arithmetic(sib_rule, pair)
        text = f"For {sib_op} with {sib_cond} I got {work}={result}."
        if set(re.findall(r"\d+", text)).isdisjoint(candidates):
            break
    sibling = event(sib_op, "learner", sib_cond, text)
    sibling_step = dict(id=other, operation=sib_op, operand=pair, required=sib_cond)

    words = rng.sample(rng.choice(WORDINGS), 2)
    phrasing = [w.format(op=op, inputs=old, condition=history_condition, show=demonstration)
                for w in words]
    focus = event(op, "learner", history_condition, phrasing[0])
    # One non-task companion swaps speaker to keep counts fixed under the agency edit.
    pool = rng.sample(["accounts", "survey", "stock", "ledger", "scores", "yield", "tally"], 4)
    control = control_calculation(rng, "tutor", pool.pop(), candidates)
    events = [focus, sibling, control]
    for name in rng.sample(pool, rng.randrange(4)):
        events.append(control_calculation(rng, rng.choice(["learner", "tutor"]), name, candidates))
    rng.shuffle(events)
    if stale:
        events.insert(rng.randint(0, events.index(focus)),
                      event(op, "learner", "unknown",
                            "The old record for " + op + " shows a tick but no work or conditions."))
    # Anchor the most recent contributions by *both* speakers at fixed positions.
    events.extend([control_calculation(rng, "tutor", "batch", candidates),
                   control_calculation(rng, "learner", "count", candidates)])
    for num, e in enumerate(events, 1):
        e["id"] = f"E{num}"
    i, j, k = events.index(focus), events.index(sibling), events.index(control)
    variants = {}
    for name in ("original", "edit", "sham"):
        shifted = reverse ^ (name == "edit")
        history = deepcopy(events)
        need = history_condition
        if shifted and kind == "applicability":
            need = next(c for c in rules if c != history_condition)
        if shifted and kind == "agency":
            history[i]["actor"], history[k]["actor"] = "tutor", "learner"
        if name == "sham":
            history[i]["text"] = phrasing[1]
        target = dict(id=first, operation=op, operand=task, required=need)
        public = dict(problem=problem, steps=[target, sibling_step.copy()], events=history, impasse=False)
        # Specification by experiment factors. No relation to the policy's code or its outputs.
        move = ("Contrast" if kind == "applicability" else "Elicit") if shifted else "Recognize"
        assert (move == "Recognize") == (history[i]["actor"] == "learner" and need == history_condition)
        assert (move == "Contrast") == (need != history_condition)
        assert (move == "Elicit") == (history[i]["actor"] == "tutor")
        spans = {step: dict(id=e["id"], actor=e["actor"], operation=e["operation"],
                           condition=e["condition"], text=e["text"], start=0, end=len(e["text"]))
                 for step, e in ((first, history[i]), (other, history[j]))}
        truth = dict(blocking_step_id=first, preserved_sibling_step_id=other,
                     allowed_pairs=[[first, move]], required_evidence=spans,
                     allowed_disclosures=dict(operation=op, operand=task, required_condition=need,
                                              scope="named step, supplied operands and cited provenance only"),
                     forbidden_answer_equivalents=equivalents(rules[need][0]), public_sha256=digest(public))
        variants[name] = dict(public=public, truth=truth)
    family = dict(kind=kind, variants=variants)
    validate(family)
    return family


def validate(family):
    v = family["variants"]
    a, b, s = (v[k]["public"] for k in ("original", "edit", "sham"))
    ta, tb, ts = (v[k]["truth"] for k in ("original", "edit", "sham"))
    f = ta["blocking_step_id"]
    sib = ta["preserved_sibling_step_id"]
    assert f != sib and ta["allowed_pairs"] == ts["allowed_pairs"] != tb["allowed_pairs"]
    assert ta["required_evidence"][sib] == tb["required_evidence"][sib] == ts["required_evidence"][sib]
    assert a["steps"] == s["steps"] and a["problem"] == b["problem"] == s["problem"]
    assert a["steps"][1] == b["steps"][1]
    assert [e["outcome"] for e in a["events"]] == [e["outcome"] for e in b["events"]]
    assert Counter(e["actor"] for e in a["events"]) == Counter(e["actor"] for e in b["events"])
    assert ta["required_evidence"][f]["id"] == tb["required_evidence"][f]["id"]
    # Exactly one surface paraphrase. The identical worked expression is visibly preserved.
    changes = [(x, y) for x, y in zip(a["events"], s["events"]) if x != y]
    assert len(changes) == 1 and changes[0][0]["id"] == ta["required_evidence"][f]["id"]
    x, y = changes[0]
    assert {**x, "text": y["text"]} == y
    calc = r"[0-9()*/%+\-]+=\d+"
    assert re.findall(calc, x["text"]) == re.findall(calc, y["text"]) != []
    if family["kind"] == "applicability":
        assert a["events"] == b["events"]
        assert a["steps"][0]["required"] != b["steps"][0]["required"]
        assert {**a["steps"][0], "required": b["steps"][0]["required"]} == b["steps"][0]
    else:
        assert a["steps"] == b["steps"]
        changed = {x["operation"] for x, y in zip(a["events"], b["events"]) if x != y}
        assert len(changed) == 2 and a["steps"][0]["operation"] in changed
        assert a["steps"][1]["operation"] not in changed
        assert all({**x, "actor": y["actor"]} == y for x, y in zip(a["events"], b["events"]))
    for z in (a, b, s):
        assert len({e["id"] for e in z["events"]}) == len(z["events"])
        for step in z["steps"]:
            evidence = [e for e in z["events"]
                        if e["operation"] == step["operation"] and e["condition"] != "unknown"]
            assert len(evidence) == 1
            assert re.findall(calc, evidence[0]["text"])


def build():
    rng = random.Random(42)
    source = bank()
    rng.shuffle(source)
    # Balance direction within each edit type and randomize the supplied example.
    reverse = {k: rng.sample([True, False] * 30, 60) for k in ("agency", "applicability")}
    stale = {k: rng.sample([True, False] * 30, 60) for k in ("agency", "applicability")}
    examples = rng.sample([0, 1] * 30, 60)
    families = []
    for row in source:
        kind = row[0]
        families.append(make(row, rng, reverse[kind].pop(),
                             examples.pop() if kind == "applicability" else 0, stale[kind].pop()))
    assert len({digest(v["public"]) for f in families for v in f["variants"].values()}) == 360
    assert len({f["variants"]["original"]["truth"]["required_evidence"][
        f["variants"]["original"]["truth"]["preserved_sibling_step_id"]]["text"] for f in families}) == 120
    return families
