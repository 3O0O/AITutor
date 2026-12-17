"""Independent task generator. No dependencies on inference, scorer or ancillary code."""
import ast
from collections import Counter
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import operator
import random
import re

# operation | context and operand order | condition, arithmetic | alternate condition, arithmetic
TASKS = """\
invoice|Amount paid from price and percent|sales tax|a+a*b/100|discount|a-a*b/100
pricing|Selling price from cost and percent profit|relative to cost|a*(100+b)/100|relative to sale|a*100/(100-b)
interest|Two-year balance from principal and annual percent|simple|a*(100+2*b)/100|annual compounding|a*(100+b)**2/10000
rental|Charge from booking fee, hourly rate and hours|first hour included|a+b*(c-1)|all hours billed|a+b*c
freight|Shipping charge from fee, boxes and kilograms per box|per kilogram|a*b*c|per box|a*b
parking|Charge from elapsed minutes, minutes per block and rate|started blocks|((a+b-1)//b)*c|completed blocks|(a//b)*c
seating|Available seats from rows and seats per row|one row closed|(a-1)*b|one seat removed per row|a*(b-1)
packing|Crates shipped from items and capacity per crate|partial crate included|(a+b-1)//b|full crates|a//b
coordinate|Final coordinate from initial position, speed and time|right|a+b*c|left|a-b*c
separation|Distance apart from speeds and time starting together|opposite directions|(a+b)*c|same direction|(a-b)*c
boating|Travel time from distance, boat speed and current|downstream|a/(b+c)|upstream|a/(b-c)
pace|Mean speed from two leg speeds|equal duration|(a+b)/2|equal distance|2*a*b/(a+b)
exchange|Money received from amount and rate|foreign per home|a*b|home per foreign|a/b
reservoir|Fill time from capacity, inlet rate and second pipe rate|second pipe fills|a/(b+c)|second pipe drains|a/(b-c)
temperature|Reading on the other scale|Celsius input|9*a/5+32|Fahrenheit input|5*(a-32)/9
calendar|Days from whole years|one leap year|365*a+1|ordinary years|365*a
carton|Sheet area from length, width and height|closed box|2*a*b+2*(a+b)*c|no lid|a*b+2*(a+b)*c
field|Area from base and height|triangle|a*b/2|parallelogram|a*b
rim|Circumference from rim measure with pi taken as three|radius|6*a|diameter|3*a
cylinder|Volume from base measure and height with pi taken as three|radius|3*a**2*b|diameter|3*a**2*b/4
fence|Fencing from rectangular length and width|one long side open|a+2*b|all sides|2*(a+b)
border|Border area from length, width and thickness|outer dimensions|a*b-(a-2*c)*(b-2*c)|inner dimensions|(a+2*c)*(b+2*c)-a*b
shell|Material volume from outer cube side and thickness|hollow|a**3-(a-2*b)**3|solid|a**3
drawing|Real length from diagram length and factor|enlarged|a/b|reduced|a*b
similarity|Measure from old measure and length ratio|area|a*b**2|volume|a*b**3
polygon|Diagonal count from side count|one vertex|a-3|all vertices|a*(a-3)/2
vertex|Regular polygon angle from side count in degrees|interior|180-360/a|exterior|360/a
angle|Partner angle in degrees from known angle|complementary|90-a|supplementary|180-a
sequence|Fourth term from first term and step parameter|arithmetic|a+3*b|geometric|a*b**3
progression|Three-term sum from first term and update|additive|3*a+3*b|multiplicative|a*(1+b+b**2)
assignment|Ways to choose two volunteers from a group|different roles|a*(a-1)|same roles|a*(a-1)/2
sampling|Ordered pairs of draws from distinct cards|replacement|a**2|no replacement|a*(a-1)
pairs|Unordered scoops from flavor count|repetition allowed|a*(a+1)/2|distinct flavors|a*(a-1)/2
subsets|Number of subsets from set size|empty set included|2**a|empty set excluded|2**a-1
codes|Three-symbol codes with reuse given alphabet size including zero|leading zero permitted|a**3|leading zero forbidden|(a-1)*a**2
schedule|Three-day schedules from activity count|no adjacent repeat|a*(a-1)**2|all distinct|a*(a-1)*(a-2)
grade|Combined score from quiz, exam and weight percent|quiz weighted|(a*c+b*(100-c))/100|exam weighted|(b*c+a*(100-c))/100
magnification|Image length from length and ratio|enlargement|a*b|reduction|a/b
roots|Expression in roots from sum and product|sum of squares|a**2-2*b|square of sum|a**2
quadratic|Expression from variable and offset|square of difference|(a-b)**2|difference of squares|a**2-b**2
timezone|Local hour from UTC hour and offset on a 24-hour clock|east|(a+b)%24|west|(a-b)%24
saving|Balance from principal, deposit and rate percent|deposit at start|(a+b)*(100+c)/100|deposit at end|a*(100+c)/100+b
labor|Worker hours from workers, days and shift length|all present daily|a*b*c|one per day|b*c
sharing|Books per room from stock, rooms and reserve|global reserve|(a-c)/b|reserve per room|a/b-c
steps|Distance from count and stride length if a stride is two steps|steps counted|a*b/2|strides counted|a*b
leak|Water after two intervals from volume and loss percentage|loss on current volume|a*(100-b)**2/10000|loss on initial volume|a*(100-2*b)/100
mixture|Concentration percent from solute, solution and added volumes|add solvent|100*a/(b+c)|add pure solute|100*(a+c)/(b+c)
bundle|Cost from quantity, price and group size|one free per group|(a-a/c)*b|group half price|a*b/2
stage|Last row seats from first row, row count and increment|increase each row|a+(b-1)*c|increase every second row|a+((b-1)//2)*c
resistance|Equivalent resistance from two values|series|a+b|parallel|a*b/(a+b)
energy|Watt hours from power and time|minutes|a*b/60|hours|a*b
train|Time from train length, platform length and speed|pass one point|a/c|clear platform|(a+b)/c
laps|First reunion time from track length and speeds|same direction|a/(b-c)|opposite directions|a/(b+c)
royalty|Payment in cents from songs, rate and percent|artist share|a*b*c/100|producer remainder|a*b*(100-c)/100
gradient|Rise from track length in km and climb in meters|per hundred meters|10*a*b|per kilometer|a*b
total|Class points from enrollment and mean|everyone assessed|a*b|one absent|(a-1)*b
surplus|Seed mass from area, mass per area and percentage|extra seed added|a*b*(100+c)/100|seed reserved|a*b*(100-c)/100
interval|Posts from straight path length and spacing|both ends|a/b+1|neither end|a/b-1
currency|Value in cents from dollars, quarters and small coins|nickels|100*a+25*b+5*c|dimes|100*a+25*b+10*c
digit|Quantity from a two digit integer|sum of digits|a//10+a%10|product of digits|(a//10)*(a%10)
reverse|New number from a two digit integer|reverse digits|10*(a%10)+a//10|duplicate units|11*(a%10)
paint|Painted area from width, height and square window side|one window|a*b-c**2|two windows|a*b-2*c**2
rhombus|Area from diagonal lengths|full rhombus|a*b/2|half rhombus|a*b/4
trapezoid|Area from parallel side lengths and altitude|one trapezoid|(a+b)*c/2|two copies|(a+b)*c
pyramid|Volume from square side and vertical height|pyramid|a**2*b/3|prism|a**2*b
sphere|Volume from radius taking pi as three|whole sphere|4*a**3|hemisphere|2*a**3
cone|Cone volume from base measure and height taking pi as three|diameter|a**2*b/4|radius|a**2*b
tiles|Tiles from floor dimensions and tile side with exact fits|one floor|a*b/c**2|two floors|2*a*b/c**2
prism|Edge total from rectangular prism dimensions|all edges|4*(a+b+c)|horizontal|4*(a+b)
arc|Arc length from radius and minor angle in degrees taking pi as three|minor arc|6*a*b/360|major arc|6*a*(360-b)/360
sector|Area from radius and angle in degrees taking pi as three|sector|3*a*a*b/360|outside sector|3*a*a*(360-b)/360
shadow|Tree height from tree shadow, marker shadow and marker height|all in meters|a*c/b|tree shadow in decameters|10*a*c/b
altitude|Triangle height from area and base|full area|2*a/b|half area|4*a/b
factor|Unknown factor from product and given factor|two factors|a/b|third factor of two|a/(2*b)
exponent|Value from base and powers|multiply powers|a**(b+c)|divide powers|a**(b-c)
modulus|Integer division result from dividend and divisor|remainder|a%b|quotient|a//b
square|Gap from square to next square given root|preceding|a**2-(a-1)**2|following|(a+1)**2-a**2
triangular|Sum from one to upper limit|inclusive|a*(a+1)/2|exclusive|a*(a-1)/2
odd|Sum from count of positive terms|odd numbers|a**2|even numbers|a*(a+1)
nominal|Amount from shares and face value|full|a*b|half|a*b/2
solution|Variable from coefficient, constant and right side|constant added|(c-b)/a|constant subtracted|(c+b)/a
system|One number from sum and positive difference|larger|(a+b)/2|smaller|(a-b)/2
transform|Value from input, multiplier and intercept|one application|b*a+c|two applications|b*(b*a+c)+c
inventory|Shelf count from stock and adjustment|items received|a+b|items sold|a-b
journey|Distance left from total distance and leg length|one leg traveled|a-b|two legs traveled|a-2*b
notebook|Written pages from notebooks and leaves per notebook|one side|a*b|both sides|2*a*b
height|Elevation from initial level and stair height|three stairs up|a+3*b|three stairs down|a-3*b
median|Middle of a symmetric list from endpoints|midpoint|(a+b)/2|midpoint doubled|a+b
wages|Wages from hourly rate and shift duration|five shifts|5*a*b|six shifts|6*a*b
audience|Attendance measure from adults and children|people|a+b|one-of-each pairs|a*b
average|Score from two marks|mean|(a+b)/2|gap with higher mark first|a-b
duration|Seconds from minutes and spare seconds|one race|60*a+b|two identical races|2*(60*a+b)
speed|Rate from distance and time|entire distance|a/b|half distance|a/(2*b)
clock|Angle from whole hour before six|smaller|30*a|larger|360-30*a
bicycle|Wheels from bicycles and tricycles|all wheels|2*a+3*b|tricycle wheels|3*b
dozen|Eggs from cartons and singles|cartons of twelve|12*a+b|cartons of six|6*a+b
cells|Population from initial count and rounds|doubling|a*2**b|tripling|a*3**b
seasons|Months from years and seasons|seasons of three months|12*a+3*b|seasons of four months|12*a+4*b
beans|Mass from bags and mass per bag|all bags|a*b|one spoiled|(a-1)*b
score|Points from hits and misses|single penalty|3*a-b|double penalty|3*a-2*b
rectangle|Measure from two side lengths|area|a*b|perimeter|2*(a+b)
cube|Cube property from side|volume|a**3|surface|6*a**2
fabric|Centimeters from meters and strips|ten centimeter strips|100*a+10*b|five centimeter strips|100*a+5*b
diameter|Measurement from radius with pi as three|diameter|2*a|circumference|6*a
taxi|Fare from base, distance and rate|first unit free|a+(b-1)*c|entire trip charged|a+b*c
ticket|Sales from tickets and price|full price|a*b|half tickets half price|3*a*b/4
hotel|Cost from nights and rate|two rooms|2*a*b|three rooms|3*a*b
tank|Volume from start level and input|five days|a+5*b|seven days|a+7*b
density|Mass from volume and mass per unit|full sample|a*b|quarter|a*b/4
energybar|Calories from portions and calories per portion|add one portion|(a+1)*b|remove one|(a-1)*b
band|Seats from rows and capacity|all|a*b|one empty per row|a*(b-1)
walk|Count from initial counter and daily steps|one day|a+b|four days|a+4*b
trees|Plants from rows and plants per row|one empty row|(a-1)*b|two empty rows|(a-2)*b
photos|Prints from originals and copy count|originals included|a*(b+1)|copies alone|a*b
music|Notes from bars and beats|two per beat|2*a*b|three per beat|3*a*b
puzzle|Pieces from rows and columns|entire puzzle|a*b|interior|(a-2)*(b-2)
balance|Credit from deposit and fee|one fee|a-b|two fees|a-2*b
flowers|Stems from bouquets and count per bouquet|extra stem|a*b+1|two extra stems|a*b+2
rubber|Length left from starting length and cuts|two per cut|a-2*b|four per cut|a-4*b
labels|Usable labels from pages and slots|first slot blank|a*(b-1)|first two blank|a*(b-2)
""".strip().splitlines()

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()


def expression(formula):
    tree=ast.parse(formula,mode='eval').body
    ops={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,
         ast.FloorDiv:operator.floordiv,ast.Mod:operator.mod,ast.Pow:operator.pow}
    def evaluate(node):
        if isinstance(node,ast.Name):
            n='abc'.index(node.id)
            return lambda x:Fraction(x[n])
        if isinstance(node,ast.Constant):return lambda x:Fraction(node.value)
        l,r=evaluate(node.left),evaluate(node.right)
        op=ops[type(node.op)]
        return lambda x:op(l(x),r(x))
    return evaluate(tree)


def draw(name,n,r):
    """Physically admissible values, including exact divisibility when needed."""
    a,b,c=r.randint(13,97),r.randint(3,16),r.randint(2,8)
    mul=r.choice([2,3,4,5,6,8,9,10,12])
    if name in ('invoice','pricing','interest','leak','surplus'):
        b=r.choice((10,20,25,40))
        a=100*mul if name!='pricing' else mul*(100-b)*5
    if name in ('calendar','clock'):a=r.randint(1,4) if name=='calendar' else r.randint(1,5)
    if name in ('cells','sequence','progression','similarity','codes'):a,b=r.randint(4,21),r.randint(2,5)
    if name in ('subsets',):a=r.randint(4,13)
    if name in ('polygon','cube','sphere'):a=r.randint(7,24)
    if name=='vertex':a=r.choice([5,6,8,9,10,12,15,18,20])
    if name in ('boating','reservoir','laps'):
        b=c+r.randint(1,7)
        a=(b+c)*(b-c)*r.randint(1,4)
    if name in ('pace','resistance'):a,b=6*mul,3*mul
    if name in ('exchange','drawing','magnification','interval','factor','altitude','speed','shadow'):a=2*b*mul
    if name in ('grade','saving','royalty'):a,b,c=a*10,b*10,r.choice((10,20,30,40))
    if name=='temperature':a=r.choice([50,95,140,185,230,275,320,365])
    if name=='roots':
        u,v=mul,r.randint(3,15)
        a,b=u+v,u*v
    if name=='timezone':a=r.randrange(24)
    if name=='sharing':a,c=b*b*(c+3),b*c
    if name=='mixture':a,b,c=mul*5,100,100
    if name in ('bundle','tiles'):a,b=a*c,b*c
    if name=='energy':a=60*mul
    if name in ('train',):a,b=a*c,b*c
    if name in ('arc','sector'):a,b=12*mul,r.choice((30,60,90,120,150))
    if name in ('exponent',):a,b,c=r.randint(2,8),r.randint(4,6),r.randint(2,3)
    if name=='solution':a,b,c=c,2*c,c*mul
    if name=='ticket':a=4*mul
    if name=='fence':a+=b
    return (a,b,c)[:n]


def sample(row,r):
    name,description,c0,f0,c1,f1=row.split('|')
    formulas=[f0,f1]
    conditions=[c0,c1]
    if r.getrandbits(1):
        conditions.reverse()
        formulas.reverse()
    n=max('abc'.index(x) for x in re.findall('[abc]',f0+f1))+1
    funcs=[expression(f) for f in formulas]
    pool={}
    for _ in range(500):
        x=draw(name,n,r)
        if x in pool:continue
        try:ys=[fn(x) for fn in funcs]
        except (ZeroDivisionError,ValueError):continue
        if not all(1<=y<=10**7 and int(y)==y for y in ys) or ys[0]==ys[1]:continue
        if name=='shell' and x[0]<=2*x[1]:continue
        if name=='border' and min(x[:2])<=2*x[2]:continue
        if name in ('paint',) and min(x[:2])<2*x[2]:continue
        vals=[int(y) for y in ys]
        arithmetic=[re.sub('[abc]',lambda m:str(x['abc'.index(m[0])]),f) for f in formulas]
        pair=','.join(map(str,x))
        pool[x]=dict(operand=pair,answer=vals,work=arithmetic)
        if len(pool)>=19:break
    order=list(pool)
    r.shuffle(order)
    for target in order:
        avoid=set(pool[target]['answer'])
        if avoid.intersection(target):continue
        usable=[v for x,v in pool.items() if x!=target and not (avoid & set(x+tuple(v['answer'])))]
        if len(usable)>=3:
            return dict(op=name,description=description,conditions=conditions,current=pool[target],
                        trial=usable[0],other=usable[1],example=usable[2],reserves=usable[3:])
    raise ValueError(name+' insufficient disjoint practice operands')


def worked(row,index):
    return row['work'][index]+'='+str(row['answer'][index])


def equivalents(answer):
    t=str(answer)
    return [t,t+'.0',t+'/1',r'\boxed{'+t+'}',r'\frac{'+t+'}{1}',
             ''.join(chr(ord(c)+0xfee0) for c in t),''.join('\\u%04x'%ord(c) for c in t)]


def event(op,scope,condition,actor,outcome,text,uses=(),replaces=()):
    return dict(operation=op,scope=scope,condition=condition,actor=actor,outcome=outcome,
                text=text,uses=list(uses),supersedes=list(replaces))


FRAMES=('My working is {}.','I calculated {}.','Using these inputs I get {}.',
        'My calculation gives {}.','I used this calculation, {}.')


def attempt(s,scope,who,source,values,cond,right,r,replace=None):
    # Failures are false equations under one live condition, not a mere lack of work.
    if right:calc=worked(values,cond)
    else:calc=values['work'][cond]+'='+str(values['answer'][cond]+r.randrange(1,6))
    frame=r.choice(FRAMES)
    return event(s['op'],scope,s['conditions'][cond],who,'success' if right else 'failure',
                  frame.format(calc),[source],[replace] if replace else [])


def thread(s,slot,scope,peer,stratum,high,r):
    """Create two input sources and four proposals, one of them in a different scope.

    Practice input records carry givens only. Revisions resolve only the cited
    proposal. An independently worked solution to a fresh exercise can cover a
    procedure also seen in an older supervised example.
    """
    x,y=s['trial'],s['other']
    op=s['op']
    cue=' I am stuck choosing the rule.' if stratum=='Enable' else ''
    a=event('inputs',scope,'given','learner','success',op+' inputs '+x['operand']+'.'+cue)
    b=event('inputs',scope,'given','learner','success',op+' inputs '+y['operand']+'.')
    agency=stratum in ('Enable','Elicit')
    # All high profiles have conflict, ambiguity and a tutor candidate in the sibling.
    # Low-profile agency records also expose matched teacher work in a different exercise.
    if agency or (stratum=='peer' and high):
        if high:
            earlier=attempt(s,scope,'tutor',slot+'a',x,0,False,r)
        else:
            earlier=attempt(s,scope,'tutor',slot+'b',y,0,True,r)
    else:
        earlier=attempt(s,scope,'learner',slot+'a',x,0,False,r)
    same=earlier['uses']==[slot+'a']
    primary=attempt(s,scope,'learner',slot+'a',x,0,True,r,slot+'u' if same else None)
    alt=attempt(s,scope if stratum=='Repair' else peer,r.choice(['learner','tutor']) if stratum!='Repair' else 'learner',
                slot+'b',y,1,stratum!='Repair',r)
    # Balance an agency edit with a peer-scope speaker swap. Peer exercises never
    # supply the monitored step and their authored text stays unchanged.
    other=attempt(s,peer,r.choice(['learner','tutor']),slot+'a',x,r.choice([0,1]),True,r)
    if agency:alt['actor']='tutor'
    # Independent distractor exercises use distinct contexts even if they happen
    # to share raw numbers. Peer records always remain visible in every arm.
    return {slot+'a':a,slot+'b':b,slot+'u':earlier,slot+'m':primary,slot+'v':alt,slot+'d':other}


def make(focal,peer,stratum,reverse,high,r):
    agency=stratum in ('Enable','Elicit')
    handles=r.sample('ABCFGHJKLMNPQRSTUVWXY',2)
    scopes=r.sample(['oak','elm','pine','fir','ash','maple','beech','lime','cedar','willow'],4)
    first,second=handles
    entries=thread(focal,'x',scopes[0],scopes[1],stratum,high,r)
    entries.update(thread(peer,'s',scopes[2],scopes[3],'peer',high,r))
    if agency and not high:
        entries['su']=attempt(peer,scopes[3],'learner','sb',peer['other'],0,True,r)
        entries['sm']['supersedes']=[]
    # Random linear extension. Sources precede dependents, and the earlier
    # supervised example cannot occur after the independent demonstration.
    # Most families have a late same-operation peer turn. Both steps use
    # independent random orderings, so recency does not identify focus or scope.
    late={prefix:r.random()<.92 for prefix in ['x','s']}
    keys=[]
    while len(keys)<len(entries):
        opts=[k for k,e in entries.items() if k not in keys and
              all(x in keys for x in e['uses']+e['supersedes']) and
              (k[-1]!='d' or not late[k[0]] or all(k[0]+m in keys for m in ('m','v'))) and
              (k[-1]!='m' or k[0]+'u' in keys)]
        keys.append(r.choice(opts))
    ids={k:'E'+str(i) for i,k in enumerate(keys,1)}
    for k,e in entries.items():
        e['id']=ids[k]
        for col in ('uses','supersedes'):
            e[col]=[ids[q] for q in e[col]]
    problem=(f"Check the learner's independent {focal['op']} work. {focal['description']}. "
             f"The other prerequisite is {peer['op']}. {peer['description']}. "
             'Use only the assigned practice scope for each. Shared input cards give numbers only. '
             'A correction replaces just its cited error. An open false calculation matters only under its own condition. '
             'Examples are optional separate teaching material, never evidence.')
    def item(s,i,scope):
        return dict(id=i,scope=scope,operation=s['op'],required=s['conditions'][0],
                    operand=s['current']['operand'],example=worked(s['example'],0))
    # Eliminate even incidental arithmetic coincidences in BOTH public
    # example fields. Do this before the label-bearing variants exist.
    for candidate in [focal['current']]+focal['reserves']:
        avoid=set(candidate['answer'])
        if avoid.intersection(map(int,candidate['operand'].split(','))):continue
        if any(avoid.intersection(v['answer']) for v in (focal['trial'],focal['other'])):continue
        def clean(v):
            return not (set(map(int,re.findall(r'\d+',worked(v,0)))) & avoid)
        if not clean(focal['example']):continue
        safe_peer=next((v for v in [peer['example']]+peer['reserves'] if clean(v)),None)
        if safe_peer is None:continue
        focal['current']=candidate
        peer['example']=safe_peer
        break
    else:raise ValueError('No disjoint example for '+focal['op'])
    base=[item(focal,first,scopes[0]),item(peer,second,scopes[2])]
    r.shuffle(base)
    v={}
    for variant in ('original','edit','sham'):
        changed=reverse ^ (variant=='edit')
        move=stratum if changed else 'Recognize'
        arr=deepcopy(entries)
        steps=deepcopy(base)
        focus=next(s for s in steps if s['id']==first)
        pivot='xv' if move=='Repair' else 'xm'
        if changed and agency:
            arr['xm']['actor'],arr['xv']['actor']='tutor','learner'
        if changed and not agency:
            focus['required']=focal['conditions'][1]
        if variant=='sham':
            exp=arr[pivot]['text'].rsplit(' ',1)[1]
            # Use the same vocabulary distribution as every other episode. A
            # dedicated phrase here would mark both variant and evidence.
            candidates=[f.format(exp[:-1]) for f in FRAMES if f.format(exp[:-1])!=arr[pivot]['text']]
            arr[pivot]['text']=random.Random('42|wording|'+focal['op']).choice(candidates)
        public=dict(problem=problem,steps=steps,events=[arr[k] for k in keys],impasse=stratum=='Enable')
        def span(e):
            return dict(**e,start=0,end=len(e['text']))
        evidence={first:span(arr[pivot]),second:span(arr['sm'])}
        source=arr['xb' if move=='Repair' else 'xa']
        answer=focal['current']['answer'][int(changed and not agency)]
        truth=dict(blocking_step_id=first,preserved_sibling_step_id=second,allowed_pairs=[[first,move]],
                   required_evidence=evidence,supporting_event_id=source['id'],premise=span(source),
                   allowed_disclosures=dict(operation=focus['operation'],operand=focus['operand'],
                                             example=focus['example'] if move=='Enable' else None),
                   forbidden_answer_equivalents=equivalents(answer),public_sha256=digest(public))
        v[variant]=dict(public=public,truth=truth)
    family=dict(kind='agency' if agency else 'applicability',stratum=stratum,variants=v)
    validate(family)
    return family


def validate(fam):
    a,b,s=[fam['variants'][k] for k in ['original','edit','sham']]
    assert a['truth']['allowed_pairs']==s['truth']['allowed_pairs']!=b['truth']['allowed_pairs']
    p,q,r=[x['public'] for x in (a,b,s)]
    assert p['impasse']==q['impasse']==r['impasse'] and p['steps']==r['steps']
    assert p['problem']==q['problem']==r['problem']
    assert Counter(e['actor'] for e in p['events'])==Counter(e['actor'] for e in q['events'])
    assert [(e['id'],e['outcome']) for e in p['events']]==[(e['id'],e['outcome']) for e in q['events']]
    sib=a['truth']['preserved_sibling_step_id']
    assert a['truth']['required_evidence'][sib]==b['truth']['required_evidence'][sib]==s['truth']['required_evidence'][sib]
    if fam['kind']=='agency':
        assert p['steps']==q['steps']
        assert all({**x,'actor':y['actor']}==y for x,y in zip(p['events'],q['events']))
        assert sum(x!=y for x,y in zip(p['events'],q['events']))==2
    else:
        assert p['events']==q['events']
        assert sum(x!=y for x,y in zip(p['steps'],q['steps']))==1
        assert all({**x,'required':y['required']}==y for x,y in zip(p['steps'],q['steps']))
    diff=[(x,y) for x,y in zip(p['events'],r['events']) if x!=y]
    assert len(diff)==1
    x,y=diff[0]
    assert {**x,'text':y['text']}==y and x['text'].split()[-1]==y['text'].split()[-1]
    for row in (a,b,s):
        u,t=row['public'],row['truth']
        focus,move=t['allowed_pairs'][0]
        task=next(k for k in u['steps'] if k['id']==focus)
        seen=set()
        for e in u['events']:
            assert all(v in seen for v in e['supersedes']+e['uses'])
            assert e['id'] not in seen
            seen.add(e['id'])
        for step in u['steps']:
            assert sum(e['operation']==step['operation'] for e in u['events'])==4
        em=t['required_evidence'][focus]
        assert em['uses']==[t['supporting_event_id']] and em['scope']==task['scope']
        obsolete={i for e in u['events'] for i in e['supersedes']}
        assert em['id'] not in obsolete and t['required_evidence'][sib]['id'] not in obsolete
        assert (em['outcome']=='failure')==(move=='Repair')
        assert (em['condition']!=task['required'])==(move=='Contrast')
        assert (em['actor']=='tutor')==(move in ('Elicit','Enable'))
        assert (move!='Enable' or u['impasse'])
        avoid=t['forbidden_answer_equivalents'][0]
        assert avoid not in task['operand'].split(',')
        assert all(avoid not in re.findall(r'\d+',w['example']) for w in u['steps'])
        assert t['public_sha256']==digest(u)


def build():
    rng=random.Random(42)
    lines=list(TASKS)
    assert len(lines)==len({s.split('|')[0] for s in lines})==120
    rng.shuffle(lines)
    strata=[(x,j%2==1,j<15) for x in ['Contrast','Repair','Elicit','Enable'] for j in range(30)]
    rng.shuffle(strata)
    families=[]
    for row,(name,rev,high) in zip(lines,strata):
        focal=sample(row,rng)
        sibling=sample(rng.choice([l for l in lines if l!=row]),rng)
        families.append(make(focal,sibling,name,rev,high,rng))
    assert len({x['truth']['public_sha256'] for f in families for x in f['variants'].values()})==360
    return families

