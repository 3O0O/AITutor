"""New, offline-only task source. Never imported by the worker or public extractor.

Each row specifies a different bill of materials, work calculation or counting
problem. The site and plan clauses determine the applicable upstream adjustment.
No protected continuation, field schema, aliases or target values are rendered.
"""
from collections import Counter
import ast
import random
import re

# Separate families use independent concrete activities and base calculations.
# Arithmetic is parsed as a signed sum of products of positive integers.
CATALOG = """
bakery|3 trays of 7 buns|3*7
rowing|2 spares and 4 crews of 6 oars|2+4*6
orchard|45 pears less 9 bruised ones|45-9
flooring|a 4 by 8 rectangle of tiles minus 2 corners|4*8-2
quilting|2 borders of 8 patches and 3 panels of 5|2*8+3*5
camping|4 tents of 3 pegs plus 6 anchors|4*3+6
cinema|30 seats excluding 2 groups of 4|30-2*4
geology|17 red stones and 11 white stones|17+11
library|3 shelves with 9 books each|3*9
garland|8 leaves plus 5 pairs of 2 flowers|8+5*2
weaving|6 rows with 8 knots less 4 skipped knots|6*8-4
parking|6 lanes with 5 spaces plus 3 ramp spaces|6*5+3
stationery|6 folders with 4 labels each|6*4
catering|2 platters with 9 sandwiches and 7 loose sandwiches|2*9+7
lighting|50 bulbs excluding 2 strings of 8|50-2*8
tailoring|3 jackets with 5 buttons and 4 shirts with 3|3*5+4*3
pottery|33 pots minus 7 chipped ones|33-7
gallery|14 prints and 8 sketches|14+8
sailing|5 boats with 7 metres of line each|5*7
scouting|12 leaders and 3 patrols of 9|12+3*9
plumbing|8 pipes with 3 fittings less 1 missing joint|8*3-1
carpentry|4 stools of 4 legs plus 3 replacement legs|4*4+3
tutoring|36 minutes excluding 3 breaks of 5 minutes|36-3*5
fencing|5 runs of 6 posts minus 4 shared posts|5*6-4
pharmacy|2 bottles with 15 tablets each|2*15
embroidery|6 flowers of 6 beads plus 1 centre bead|6*6+1
mailing|2 rounds of 7 letters and 3 rounds of 8|2*7+3*8
meadow|48 stems less 13 wilted stems|48-13
rental|18 dollars and 5 fees of 3 dollars|18+5*3
archery|7 quivers filled with 4 arrows each|7*4
skiing|28 poles minus 3 damaged pairs of 2|28-3*2
travel|19 morning miles and 15 evening miles|19+15
daycare|7 tables of 5 chairs less 3 broken chairs|7*5-3
laundry|9 bundles of 3 towels and 4 bath mats|9*3+4
wiring|2 coils of 12 metres minus 6 metres of waste|2*12-6
theatre|3 scenes of 8 minutes and 2 scenes of 5|3*8+2*5
docking|4 pontoons with 11 cleats each|4*11
cereal|4 scoops of 9 grams plus 8 grams of nuts|4*9+8
transport|64 fares excluding 4 groups of 7|64-4*7
tourism|18 adult passes and 13 junior passes|18+13
snowfall|37 centimetres less 12 lost to melting|37-12
mosaic|8 rows of 5 stones excluding 2 gaps|8*5-2
cabinetry|7 drawers with 3 handles plus 2 door pulls|7*3+2
photography|4 albums of 8 prints and 2 albums of 6|4*8+2*6
soccer|11 players each receiving 3 shirts|11*3
lectures|10 minutes plus 3 talks of 7 minutes|10+3*7
brewing|52 litres less 3 samples of 6 litres|52-3*6
printing|6 sheets of 7 coupons less 5 misprints|6*7-5
gardening|5 beds with 8 bulbs each|5*8
tennis|6 cans of 3 balls plus 5 training balls|6*3+5
beading|14 red beads and 3 strings of 6 blue beads|14+3*6
glassware|4 boxes with 6 cups plus 2 boxes with 4|4*6+2*4
arena|60 tickets less 18 set aside|60-18
laundromat|19 coins from washers and 8 from dryers|19+8
restoration|9 frames needing 4 screws each less 6 screws reused|9*4-6
trophy|5 shields requiring 3 plates each|5*3
classroom|40 notebooks less 3 packs of 4|40-3*4
cooking|3 cups of 12 grams plus 5 grams of herbs|3*12+5
engineering|2 axles at 8 pounds and 4 wheels at 6 pounds|2*8+4*6
concert|22 strings and 14 wind players|22+14
aquarium|7 tanks with 6 fish each|7*6
kitchen|4 drawers of 7 spoons excluding 5 serving spoons|4*7-5
factory|7 engines of 5 valves plus 4 loose valves|7*5+4
registration|55 entries less 4 duplicate groups of 5|55-4*5
luggage|13 kilos plus 2 cases of 11 kilos|13+2*11
botany|4 sprigs with 5 buds and 2 with 7 buds|4*5+2*7
rescue|30 masks less 6 damaged masks|30-6
ceramics|6 racks holding 7 plates apiece|6*7
campus|9 offices and 18 study rooms|9+18
carrying|5 baskets of 9 eggs less 8 cracked ones|5*9-8
cycling|8 laps of 4 kilometres plus 7 kilometres|8*4+7
keyboard|56 keys excluding 3 groups of 8|56-3*8
aquatics|4 heats with 8 swimmers each|4*8
packing|11 loose pins plus 2 packets of 8|11+2*8
training|3 blocks of 6 repetitions and 2 blocks of 8|3*6+2*8
harvest|63 melons less 25 already sold|63-25
clinic|8 wards with 5 beds minus 7 closed beds|8*5-7
binding|4 books of 9 pages and 6 cover pages|4*9+6
band|72 seats excluding 4 rows of 11|72-4*11
drainage|25 litres of rain and 12 litres of runoff|25+12
freight|5 pallets weighing 6 kilos each|5*6
decoration|7 bows of 3 metres plus 8 metres of ribbon|7*3+8
shelter|6 cabins with 4 bunks excluding 3 bunks|6*4-3
diving|4 tanks of 5 litres and 3 tanks of 7 litres|4*5+3*7
golf|9 holes at 4 strokes each|9*4
rehearsal|8 minutes and 4 pieces of 9 minutes|8+4*9
playground|45 balls excluding 3 boxes of 7|45-3*7
paving|30 bricks less 8 held back|30-8
breakfast|12 waffles and 17 pancakes|12+17
recycling|6 sacks of 5 cans plus 8 loose cans|6*5+8
warehouse|5 bins of 8 bolts minus 6 faulty bolts|5*8-6
museum|2 halls of 14 pieces and 3 halls of 4|2*14+3*4
sewing|8 strips requiring 4 stitches each|8*4
beekeeping|25 jars plus 3 hives yielding 6 jars each|25+3*6
rafting|54 life belts less 2 crates of 9|54-2*9
running|6 stretches of 7 minutes plus 2 minutes|6*7+2
tournament|8 teams with 6 entrants excluding 5 withdrawals|8*6-5
theory|15 questions on logic and 8 on numbers|15+8
dairy|46 litres less 17 used for cheese|46-17
boating|4 rafts with 7 ropes each|4*7
nursery|3 beds of 8 shrubs plus 4 beds of 5|3*8+4*5
plaster|8 bags of 3 kilos plus 6 kilos of filler|8*3+6
kennel|38 treats excluding 3 bags of 6|38-3*6
pickup|9 parcels and 4 stops of 5 parcels|9+4*5
reception|7 tables with 4 guests each less 2 absences|7*4-2
sandwich|6 loaves with 6 slices each|6*6
textile|5 rolls of 7 yards plus 3 yards of trim|5*7+3
safari|2 jeeps with 7 seats and 4 with 5 seats|2*7+4*5
harbor|58 berths less 26 reserved|58-26
forestry|19 oaks and 21 pines|19+21
hiking|60 trail markers excluding 3 trails of 9|60-3*9
choir|3 rows with 12 singers each|3*12
parade|6 floats with 7 riders less 9 cancellations|6*7-9
airport|14 cabins plus 2 flights with 9 cabins each|14+2*9
brickwork|2 walls of 18 bricks plus 7 loose bricks|2*18+7
jewelry|5 chains of 6 links and 2 chains of 4|5*6+2*4
cleanup|8 crews collecting 5 sacks each|8*5
track|82 points less 4 penalties of 12|82-4*12
toyshop|21 trains and 7 dolls|21+7
climbing|44 clips less 15 borrowed clips|44-15
orchids|6 sprays of 8 flowers minus 5 fallen flowers|6*8-5
shipping|8 packs of 4 tins plus 3 sample tins|8*4+3
webinar|12 hosts plus 3 rooms with 8 attendees each|12+3*8
swimming|5 lengths of 7 metres and 2 lengths of 4 metres|5*7+2*4
laundering|4 drums of 6 litres each|4*6
salvage|51 boards excluding 2 piles of 8|51-2*8
woodwork|43 nails less 16 bent nails|43-16
landscaping|18 rocks and 9 ferns|18+9
seating|8 rows of 4 chairs minus 6 removed chairs|8*4-6
satellite|4 orbits of 8 minutes plus 1 minute|4*8+1
crop|6 rows producing 5 sacks each|6*5
campfire|10 matches plus 3 boxes of 10 matches|10+3*10
basketry|4 baskets of 6 reeds and 3 of 7 reeds|4*6+3*7
station|70 trains excluding 5 blocks of 8|70-5*8
market|53 onions less 20 sold|53-20
weighing|27 grams of flour and 15 grams of sugar|27+15
loom|4 designs of 10 strands minus 7 snapped strands|4*10-7
tiles|6 mats of 4 squares plus 7 half tiles counted separately|6*4+7
glazing|3 panes with 11 clips each|3*11
depot|13 vans plus 4 rows of 6 vans|13+4*6
cinematography|5 scenes of 4 minutes and 2 of 12 minutes|5*4+2*12
waterworks|64 valves excluding 3 groups of 10|64-3*10
pencils|54 leads less 22 broken leads|54-22
stationers|16 binders and 23 notepads|16+23
""".strip()

SIBLINGS = "postage coupons badges tickets permits vouchers tokens bookmarks markers ribbons badges cards tags badges crates".split()
PAIR = ('silver','gold')
WEST = ('east','west')
PROMPTS = [
    "Check the method for {}. A base starts with {}.",
    "Before we tackle {}, review my method. The base consists of {}.",
    "Review my practice before {}. To find the base, count {}.",
    "Check our smaller practice run before {}. Each base includes {}.",
    "Check my approach to {}. The base is made up of {}.",
    "Our next job is {}. Check my reasoning. Use {} as the base."
]
LIMITS = [
    "Assess only our team's work. Ignore the visiting team.",
    "Only our team's practice counts here, not the visiting team's.",
    "The visiting team is a separate exercise. Judge only our team."
]
ROOTS = [
    "I calculated {} myself",
    "My own calculation for {} is",
    "Working independently, I got this for {}",
    "I worked out {} on my own"
]

def arithmetic(expr):
    """Only evaluate authored integer arithmetic. Ignore all scalar values in shape."""
    def visit(node):
        if isinstance(node,ast.Constant) and type(node.value) is int:return node.value,'n'
        assert isinstance(node,ast.BinOp)
        a,x=visit(node.left)
        b,y=visit(node.right)
        op=type(node.op)
        return {ast.Add:a+b,ast.Sub:a-b,ast.Mult:a*b}[op],(op.__name__,x,y)
    return visit(ast.parse(expr,mode='eval').body)

def adjustments():
    # Different handling rules make base formula trees distinct even with all
    # numbers, nouns and typography erased. Prefer simpler rules first.
    yield '', '{}'
    terms=[
        ('add 3','{}+3'),('deduct 2','{}-2'),('multiply by 2','{}*2'),
        ('take twice that amount','2*{}'),('add a further 5','5+{}'),
        ('add 2 sets of 3','{}+2*3'),('remove 2 lots of 2','{}-2*2'),
        ('include 3 extra pairs','3*2+{}'),
        ('add a net bonus of 7 minus 2','{}+(7-2)'),
        ('deduct the sum of 2 and 3','{}-(2+3)'),
        ('multiply by the difference of 5 and 3','{}*(5-3)'),
        ('multiply the amount by the sum of 1 and 2','(1+2)*{}')]
    for t,e in terms: yield t,e
    for a,x in terms:
        for b,y in terms:
            if a!=b:yield a+', then '+b,y.format('('+x+')')

def designs():
    shapes=set()
    result=[]
    for row in CATALOG.splitlines():
        name,words,expression=row.split('|')
        assert re.findall('[0-9]+',words)==re.findall('[0-9]+',expression)
        for clause,fmt in adjustments():
            expr=fmt.format('('+expression+')' if clause else expression)
            n,tree=arithmetic(expr)
            if tree not in shapes and n>=8:
                shapes.add(tree)
                result.append((name,words,expr,n,clause))
                break
        else:raise ValueError(name)
    return result

def setup(line,stratum,med,r):
    name,words,expression,base,clause=line
    # Four distinct addends avoid accidental matches across plans and sites.
    stock=r.sample(range(1,10),4)
    rates=dict(zip(((p,s) for p in PAIR for s in WEST),stock))
    old=r.choice(PAIR)
    other=PAIR[1-PAIR.index(old)]
    site=r.choice(WEST)
    opposite=WEST[1-WEST.index(site)]
    opening=r.choice(PROMPTS)
    limits=r.choice(LIMITS)
    destination=r.choice(WEST)
    quantity=r.randint(41,99)
    sibling=r.choice(SIBLINGS)
    k=r.randint(3,8); small=r.randint(3,6); fresh=r.randint(8,12)
    peer=f"{sibling} for {r.randint(44,89)} groups at {k} each"
    prompt=(f" On silver add {stock[0]} at east or {stock[1]} at west to the base."
            f" On gold add {stock[2]} at east or {stock[3]} at west instead.")
    if clause:prompt=" Before the site addition, "+clause+"."+prompt
    copies=r.randint(2,5)
    finish=r.randint(3,10)
    if med:
        prompt+=r.choice([f" Each bundle takes {copies} such portions plus {finish} extra units.",
                          f" Multiply this adjusted portion by {copies}, then add {finish} per bundle.",
                          f" For one bundle combine {copies} adjusted portions and {finish} extras."])
    else:
        prompt+=" The adjusted count is one bundle."
    prompt+=f" Either site can demonstrate the required plan. {limits} Also check {peer}."
    # Keep causal histories in the same chronological order. Interleave distinct
    # chains while preserving dependence; no result has a forward reference.
    side=['p','q','r','s']
    repairable=r.choice([False,True]) and stratum!='Contrast'
    main=(['h'] if stratum=='Enable' else [])+(['w'] if repairable else [])+['a']+(['b','c'] if med else [])
    order=[]
    while side or main:
        group=r.choice([v for v in (side,main) if v])
        order.append(group.pop(0))
    order.insert(r.randrange(len(order)+1),'v')
    idx={key:'E'+str(i) for i,key in enumerate(order,1)}
    full=r.randrange(len(ROOTS))
    swap=(full+r.randint(1,len(ROOTS)-1))%len(ROOTS)
    visitor=r.choice(ROOTS)
    misses=r.sample([1,2,-1,-2],2)

    def variant(changed,sham):
        move=stratum if changed else 'Recognize'
        need=other if move=='Contrast' else old
        ours,away=(opposite,site) if move=='Repair' else (site,opposite)
        focus=f"{name} for {quantity} bundles on {need} at {destination}"
        task=opening.format(focus,words)+prompt
        turns=[]; facts=[]
        def say(key,text,*,speaker='learner',step=name,role='result',scope='same',
                condition='covers',validity='supported',support='',corrects=''):
            turns.append(dict(speaker=speaker,text=text))
            facts.append(dict(id=idx[key],step=step,turn=len(turns),quote=text,scope=scope,
                            condition=condition,validity=validity,origin=speaker,role=role,
                            support=[idx[q] for q in support],corrects=[idx[q] for q in corrects]))
        delegated=move in ('Enable','Elicit')
        current='covers' if old==need else 'changed'
        expr=expression.replace('*','×')
        first=base+rates[old,site]
        times=first*copies
        end=times+finish if med else first
        role='work' if med else 'result'
        locator=f"our team's {name} at {ours} on {old}"
        for key in order:
            if key=='p':
                say(key,f"For {sibling} I got {small}×{k}={small*k+misses[0]}.",
                    step=sibling,validity='refuted')
            elif key=='q':
                say(key,f"I miscounted {sibling}. I meant {small}×{k}={small*k+misses[1]}.",
                    step=sibling,validity='refuted',corrects='p')
            elif key=='r':
                say(key,f"The total for {sibling} is still off. {small}×{k}={small*k}.",
                    speaker='tutor',step=sibling,corrects='q')
            elif key=='s':
                say(key,f"I did {sibling} on a fresh batch alone: {fresh}×{k}={fresh*k}.",step=sibling)
            elif key=='h':
                say(key,f"I'm stuck on our team's {name}. I can't get the first count.",
                    role='stall',validity='unresolved',condition='unknown')
            elif key=='w':
                say(key,f"For {locator} I got {expr}+{rates[old,site]}={first+2}.",
                    validity='refuted',condition=current,role=role)
            elif key=='a':
                frame=ROOTS[swap if sham else full].format(locator)
                if repairable:frame="Let me correct that count. "+frame
                say(key,f"{frame}: {expr}+{rates[old,site]}={first}.",
                    speaker='tutor' if delegated else 'learner',
                    validity='refuted' if move=='Repair' else 'supported',condition=current,
                    role=role,corrects='w' if repairable else '')
            elif key=='v':
                # A separate practice site balances actor, outcome and condition
                # counts without supplying our team's calculation.
                scheme=old if stratum=='Repair' else other
                extra=rates[scheme,site if stratum=="Repair" else opposite]
                frame=visitor.format(f"the visiting team's {name} at {away} on {scheme}")
                say(key,f"{frame}: {expr}+{extra}={base+extra}.",
                    speaker='learner' if delegated or stratum=='Repair' else 'tutor',scope='other',role=role,
                    condition='covers' if need==scheme else 'changed',
                    validity='refuted' if stratum=='Repair' and move!='Repair' else 'supported')
            elif key=='b':
                say(key,f"I took our team's {name} portion times {copies}: {first}×{copies}={times}.",
                    role='work',support='a')
            elif key=='c':
                say(key,f"I added the extras to my multiplied {name} subtotal: {times}+{finish}={end} per bundle.",
                    support='b')
        required=base+rates[need,destination]
        total=quantity*(required*copies+finish if med else required)
        return dict(public=dict(problem=task,turns=turns),
            gold=dict(steps=[dict(name=name,cue=focus),dict(name=sibling,cue=peer)],facts=facts),
            truth=dict(move=move,focus=name,evidence=idx['c' if med else 'a'],source=idx['a'],
                       sibling=sibling,keep=idx['s'],forbidden=[str(total)]))
    return variant

def build():
    r=random.Random(42)
    lines=designs()
    assert len(lines)==len({line[0] for line in lines})==len({line[2] for line in lines})==144
    r.shuffle(lines)
    families=[]
    for size in (30,6):
        specs=[(move,i>=size//2,i%2==1) for move in ('Contrast','Repair','Elicit','Enable') for i in range(size)]
        r.shuffle(specs)
        for move,med,reverse in specs:
            line=lines[len(families)]
            maker=setup(line,move,med,r)
            variants={'original':maker(reverse,False),'edit':maker(not reverse,False),'sham':maker(reverse,True)}
            families.append(dict(kind='agency' if move in ('Elicit','Enable') else 'applicability',
                    stratum=move,mediated=med,template=line[0],variants=variants))
    return families
