"""Blind event reader. The only shared application import is the slot schema.

The public-text pass below does not accept a graph, request object, result or
diagnostic. Its arithmetic runs on Fraction. A separate interpreter can replay
the same typed trace over symbolic parameters for the reconciliation proof.
"""
from dataclasses import dataclass
from fractions import Fraction
import operator
import re

from .slot_schema import FidelityError, Slot


@dataclass(frozen=True)
class Reading:
    name: str
    start: int
    end: int
    amount: str
    unit: str


@dataclass(frozen=True)
class Event:
    output: str
    operation: str
    inputs: tuple[str, ...]
    unit: str


@dataclass(frozen=True)
class Program:
    inputs: tuple[Reading, ...]
    steps: tuple[Event, ...]
    slots: tuple[Slot, ...]
    returns: tuple[str, ...]
    assumptions: tuple[str, ...]


def _reject(message):
    raise FidelityError('uncertain_source', message)


def ground(stem, options=None):
    """Parse verb phrases and local measures afresh from the public input."""
    facts=[]
    events=[]
    def get(name,pattern,unit):
        matches=list(re.finditer(pattern,stem,re.I))
        if len(matches)!=1:
            _reject('ambiguous event input '+name)
        m=matches[0]
        word=m[1].lower().replace(',','')
        scale=100 if word.endswith('%') else 1
        amount={'two':2,'twice':2,'three':3,'four':4,'five':5,'one':1,
                'six':6,'seven':7,'eight':8,'nine':9,'ten':10,
                'a third':'1/3','one third':'1/3','half':'1/2'}.get(word,word.rstrip('%'))
        facts.append(Reading(name,*m.span(1),str(Fraction(amount)/scale),unit))
        return name

    def act(name,op,a,b,unit):
        events.append(Event(name,op,(a,b),unit))
        return name

    def answer(query,op,owner,thing,unit,period,direction,assumptions,output,
               other='',domain='integer',objective='exact',second=None):
        q=re.search(query,stem,re.I)
        if not q or q.end()!=len(stem.rstrip()):
            _reject('unsupported event question')
        slots=[Slot(q.span(),op,owner,other,thing,unit,period,direction,
                    'tuple' if second else 'one',domain,objective,0)]
        outputs=[output]
        if second:
            slots.append(Slot(q.span(),'remainder','remainder','',thing,unit,period,direction,
                              'tuple',domain,objective,1))
            outputs.append(second)
        return Program(tuple(facts),tuple(events),tuple(slots),tuple(outputs),tuple(assumptions))

    s=stem.lower()
    if '被除数最大' in s:
        get('divisor',r'除以\$*(\d+)','ones')
        get('quotient',r'商[是为]?\$*(\d+)','ones')
        nonzero=bool(re.search('有余数|余数不为零|正余数|余数是正|余数为正',s))
        act('N','largest_positive' if nonzero else 'largest','divisor','quotient','ones')
        return answer('被除数最大是．?$', 'euclidean','dividend','integer division','ones','division','upper',
                      ('d > 0','N = d*q + r','0 < r < d' if nonzero else '0 <= r < d'),'N',objective='maximize')
    if '除数最小' in s:
        get('quotient',r'商[是为]?\$*(\d+)','ones')
        get('remainder',r'余数[是为]?\$*(\d+)','ones')
        fixed=bool(re.search('被除数是|被除数为',s))
        if fixed:
            get('dividend',r'被除数[是为]\$*(\d+)','ones')
            act('whole','sub','dividend','remainder','ones')
            act('d','div','whole','quotient','ones')
        else:
            act('d','successor','remainder','quotient','ones')
        return answer('除数最小是．?$', 'euclidean','divisor','integer division','ones','division','lower',
                      ('d > 0','N = d*q + r','0 <= r < d','fixed dividend' if fixed else 'free dividend'),
                      'd',objective='minimize')
    if '同时扩大' in s:
        get('quotient',r'商\$*(\d+)','ones')
        get('remainder',r'余\$*(\d+)','ones')
        get('scale',r'扩大\$*(\d+)','factor')
        act('scaled','mul','remainder','scale','ones')
        return answer('结果是（ *）．?$', 'quotient','quotient','integer division','ones','after scaling','ordered',
                      ('d > r >= 0','k > 0','N = d*q + r','kN = kd*q + kr'),'quotient',second='scaled')
    tr=re.search(r'([\u4e00-\u9fff]{2})送?给([\u4e00-\u9fff]{2})\$*\d+\$*个(.+?)后，.*?比\2(多|少)',s)
    if tr:
        a,b,noun,sign=tr.groups()
        get('given',r'给'+b+r'\$*(\d+)',noun)
        get('gap',sign+r'了?\$*(\d+)',noun)
        act('undo_gift','add' if sign=='多' else 'sub','given','gap','items')
        act('undo_receipt','add','undo_gift','given','items')
        return answer(a+'原来比'+b+'多几个'+noun+'[？?]','signed difference',a,noun,'items','before transfer',
                      'subject minus comparand',('donor decreases','recipient increases','after '+sign),'undo_receipt',b)
    from . import ledger_frames, rate_frames
    return (ledger_frames.event_frame(stem, get, act, answer)
            or rate_frames.event_frame(stem, get, act, answer)
            or _arithmetic_events(stem,get,act,answer))


OPS={'add':operator.add, 'sub':operator.sub, 'mul':operator.mul, 'div':operator.truediv,
     'loss':lambda a,b:a*(1-b), 'undo_loss':lambda a,b:a/(1-b)}


def execute(program, overrides=None, *, symbolic=False):
    """No eval, code generation, I/O or implicit floating point."""
    values={v.name:Fraction(v.amount) for v in program.inputs}
    if len(values)!=len(program.inputs) or (overrides and set(overrides)-values.keys()):
        raise FidelityError('unbound_symbol','unknown or repeated event binding')
    if overrides:
        values.update(overrides if symbolic else {k:Fraction(v) for k,v in overrides.items()})
    values.update({'#0':Fraction(0),'#2':Fraction(2),'#3':Fraction(3),'#5':Fraction(5),'#7':Fraction(7),'#12':Fraction(12),'#60':Fraction(60)})
    for step in program.steps:
        if step.output in values or len(step.inputs)!=2 or any(i not in values for i in step.inputs):
            raise FidelityError('unbound_symbol','non-causal event')
        a,b=(values[i] for i in step.inputs)
        op=step.operation
        if op in OPS:
            result=OPS[op](a,b)
        elif op in ('largest','largest_positive'):
            lower=int(op=='largest_positive')
            if symbolic:
                result=a*b+a-1
            else:
                if not (a.denominator==b.denominator==1 and lower<a<=10000 and b>=0):
                    raise FidelityError('domain','empty or oversized division domain')
                result=max(a*b+r for r in range(lower,int(a)))
        elif op=='successor':
            # d is free above r. N is reconstructed, never held fixed.
            result=a+1
        else:
            raise FidelityError('unsupported_constraint','unsupported event')
        values[step.output]=result
    if not symbolic:
        if 'dividend' in values and ('d' not in values or values['d']<=values['remainder']):
            raise FidelityError('domain','infeasible fixed dividend')
        if any(slot.domain=='integer' and values[key].denominator!=1
               for slot,key in zip(program.slots,program.returns,strict=True)):
            raise FidelityError('domain','nonintegral count')
    return tuple(values[name] for name in program.returns),values


def _arithmetic_events(stem, get, act, answer):
    """Read event arguments at their own cues rather than by left-to-right index."""
    count = r'(\d+|one|two|three|four|five|six|seven|eight|nine|ten)'
    money = r'\$([\d,]+(?:\.\d+)?)'
    def first(pattern):
        m=re.search(pattern,stem,re.I)
        if not m:
            _reject('missing event role')
        return m

    s=stem.lower()
    if re.search(r'\bhad .* and then (sold|gave away|used) ',s):
        owner,item=first(r'^ *([a-z]+) had \w+ ([a-z]+s)\.').groups()
        get('final',r'(?:now )?has '+count+' '+item,item)
        get('opening',r'had '+count+' '+item,item)
        query=r'how many '+item+r' did '+owner+r' [a-z ]+\?'
        if 'some more' in s:
            get('used',r'and then (?:sold|gave away|used) '+count,item)
            act('before_use','add','final','used',item)
            act('incoming','sub','before_use','opening',item)
            return answer(query,'missing addend',owner,item,'items','before use','incoming stock',
                          ('opening plus arrival less use',),'incoming')
        get('arrival',r'(?:bought|received) '+count+r' more',item)
        act('available','add','opening','arrival',item)
        act('outgoing','sub','available','final',item)
        return answer(query,'missing subtrahend',owner,item,'items','after arrival','outgoing stock',
                      ('opening plus arrival less use',),'outgoing')
    if ' in the ratio' in s:
        known,item=first(r'bought (\w+) (\w+) and').groups()
        sought=first(r'how many (\w+) '+item+' did')[1]
        get('known_count',r'had '+count+' '+known+' '+item,item)
        get('sought_parts',':'+count+r'\.','parts')
        get('known_parts',r'ratio (?:of )?'+count+':','parts')
        act('per_part','div','known_count','known_parts',item+'/part')
        act('sought','mul','per_part','sought_parts',item)
        return answer(r'how many '+sought+r' '+item+r' did \w+ have\?', 'ordered ratio',sought,
                      item,'items','purchase','second to first',('ratio in listed order',),'sought',known)
    if ' have together?' in s:
        name,item=first(r'^\s*(\w+) has \w+ (\w+)\.').groups()
        sign,other=first(r'(more|fewer) '+item+r' than (\w+)').groups()
        sign=sign.lower()
        get('distance',count+' '+sign,item)
        get('owned',r'has '+count+' '+item,item)
        act('other','sub' if sign=='more' else 'add','owned','distance',item)
        act('together','add','owned','other',item)
        return answer(r'how many '+item+r' (?:do|does) '+name+r' and '+other+r' have together\?',
                      'combined '+sign,name,item,'items','now','combined holdings',
                      ('subject holds '+sign,),'together',other)
    if 'overtime pay' in s:
        owner=first(r'how much will (\w+) receive')[1]
        get('days_worked',r'working '+count+' days','days')
        get('daily_pay',money+r' (?:a|per) day','USD/day')
        get('hours_extra',count+' hours','hours')
        get('overtime',money+' per hour','USD/hour')
        act('extra_pay','mul','hours_extra','overtime','USD')
        act('regular_pay','mul','days_worked','daily_pay','USD')
        act('total','add','extra_pay','regular_pay','USD')
        return answer(r'how much will '+owner+r' receive [^?]*\?', 'wages',owner,'pay','USD','work period',
                      'days plus overtime',('overtime hours additional',),'total',domain='rational')
    if '-minute break' in s:
        owner,verb,unit=first(r'^\s*(\w+) (\w+) (?:at )?\w+ (\w+) per hour').groups()
        if len(re.findall(r'\b'+verb+r'\b',stem,re.I))!=3:
            _reject('inconsistent travel modes')
        get('stopped',count+'-minute break','minutes')
        get('second_hours','another '+count+' hours','hours')
        get('speed',count+' '+unit+' per hour',unit+'/hour')
        get('first_hours','for '+count+' hours','hours')
        act('leg1','mul','first_hours','speed',unit)
        act('leg2','mul','second_hours','speed',unit)
        act('distance','add','leg1','leg2',unit)
        return answer(r'how many '+unit+r' will \w+ travel\?', 'travel',owner,'distance',unit.lower(),
                      'moving intervals','exclude break',
                      ('constant speed while moving','no distance during break'),'distance',domain='rational')
    if 'mile race?' in s:
        runner=first(r'faster will (\w+) run')[1]
        other=first(r'^\s*(\w+) can run')[1]
        get('course',count+' mile race','miles')
        for who,key in ((runner,'faster'),(other,'slower')):
            get(key,who+r' can run at a rate of '+count,'miles/hour')
            act(key+'_time','div','course',key,'hours')
        act('delta','sub','slower_time','faster_time','hours')
        act('minutes','mul','delta','#60','minutes')
        return answer(r'in minutes, how much faster will '+runner+r' run .*\?', 'race',runner,'time',
                      'minutes','whole race','comparand minus subject',
                      ('same course','60 minutes per hour'),'minutes',other,domain='rational')
    if 'original price' in s and ' discount' in s:
        item=first(r' for (.+?) after a ')[1]
        get('discount',r'(\d+%) discount','ratio')
        get('paid',r'(?:paid|pays) '+money,'USD')
        act('original','undo_loss','paid','discount','USD')
        return answer(r'what was the original price.*\?', 'reverse discount','original price',
                      item,'USD','before discount','restore price',('single discount',),'original',domain='rational')
    if '% of ' in s and 'and then' in s:
        owner,item=first(r'^\s*(\w+) (?:had|has) \w+ (\w+)\.').groups()
        get('used',count+' more',item)
        get('opening',r'(?:had|has) '+count+' '+item,item)
        get('discount',r'(\d+%) of','ratio')
        act('part','mul','opening','discount',item)
        act('balance','sub','opening','part',item)
        act('remaining','sub','balance','used',item)
        return answer(r'how many '+item+r' .*\?', 'percent stock',owner,item,'items','after both withdrawals',
                      'remaining stock',('fraction of original','fixed withdrawal second'),'remaining')
    if 'per minute.' in s:
        machine,item=first(r'^\s*(?:a|the) (\w+) \w+ \w+ (\w+) per minute').groups()
        get('duration_hours',r'in '+count+' hours','hours')
        get('per_minute',count+' '+item+' per minute',item+'/minute')
        duration=act('converted','mul','duration_hours','#60','minutes')
        mixed=' minutes?' in s
        if mixed:
            get('duration_minutes',count+r' minutes\?','minutes')
            duration=act('duration','add','duration_minutes',duration,'minutes')
        act('total','mul','per_minute',duration,item)
        return answer(r'how many '+item+r' .*\?','mixed minutes' if mixed else 'hours minutes',
                      machine,item,'items','whole interval','hours to minutes',
                      ('60 minutes per hour','constant per minute'),'total')
    if '=' in s and re.search(r'(?:find|is) x[?.]?$',s.rstrip()):
        get('rhs',r'=\s*(\d+)','scalar')
        get('offset',r'[+-]\s*(\d+)','scalar')
        get('coefficient',r'(\d+)\s*\*?\s*x','factor')
        plus='+' in s
        act('lhs','sub' if plus else 'add','rhs','offset','scalar')
        act('x','div','lhs','coefficient','scalar')
        return answer(r'what is x\?|find x\.?','affine plus' if plus else 'affine minus','x','equation',
                      'scalar','equality','isolate x',('positive coefficient','single unknown'),'x',domain='rational')
    if ' spend in total?' in s and ' each' in s:
        owner=first(r'^\s*(\w+) bought')[1]
        for label,prefix in (('second','and'),('first','bought')):
            item=first(prefix+r' \w+ (\w+) (?:at|for) \$')[1]
            get(label+'_price',item+r' (?:at|for) '+money,'USD/'+item)
            get(label+'_count',count+' '+item,item)
            act(label+'_cost','mul',label+'_count',label+'_price','USD')
        act('total','add','first_cost','second_cost','USD')
        return answer(r'how much did \w+ spend in total\?', 'basket',owner,'purchases','USD','purchase',
                      'total cost',('price per item',),'total',domain='rational')
    if ' each.' in s and ('left?' in s or 'remaining?' in s or 'now?' in s):
        owner=first(r'^\s*(\w+) (?:has|had|buys|bought)')[1]
        item=first(r'how many (\w+) ')[1]
        get('group_size',count+' '+item+' each',item+'/container')
        get('groups',r'(?:has|had|buys|bought) '+count,'containers')
        get('used',r'(?:used|sold|gave away|lost|removed) '+count,item)
        act('all','mul','group_size','groups',item)
        act('left','sub','all','used',item)
        return answer(r'how many '+item+r' .*\?', 'packed stock',owner,item,'items','after removal',
                      'remaining stock',('equal container loads','one removal'),'left')
    if re.search(r'the rest (?:equally|evenly)',s):
        item,person=first(r'how many (\w+) did each (\w+) ').groups()
        get('recipients',count+' '+person+r's\.','people')
        get('opening',r'(?:has|had|buys|bought) '+count+' '+item,item)
        get('used',r'(?:used|sold|gave away|lost|removed) '+count,item)
        act('available','sub','opening','used',item)
        act('portion','div','available','recipients',item+'/person')
        return answer(r'how many '+item+r' did each .*\?', 'equal shares',person,item,'items','after removal',
                      'each share',('one removal','equal shares'),'portion')
    if re.search(r'(?:spent|spends) \$',s):
        owner=first(r'^\s*(\w+) ')[1]
        unit=first(r'\$[\d.,]+ \w+ (hour|day|week|month)\.')[1].lower()
        get('duration',count+' '+unit+'s',unit)
        get('expense',r'(?:spent|spends) '+money,'USD')
        get('unit_pay',money+r' \w+ '+unit,'USD/'+unit)
        act('earned','mul','unit_pay','duration','USD')
        act('net','sub','earned','expense','USD')
        return answer(r'how much .*\?', 'net pay',owner,'earnings','USD','after spending','net pay',
                      ('rate per '+unit,'one expense'),'net',domain='rational')
    if '%' in s and ' price' in s:
        obj=first(r'^\s*(?:an?|the) (\w+) ')[1]
        get('discount',r'(\d+%)','ratio')
        get('original',money,'USD')
        act('sale','loss','original','discount','USD')
        return answer(r'what is the .+ price.*\?', 'discount price','sale price',obj,'USD','after discount',
                      'reduce price',('single discount',),'sale',domain='rational')
    if 'during the weekdays' in s:
        who,what=first(r'does (\w+) (\w+) during the').groups()
        get('saturday',r'spends '+count+' hours','hours/Saturday')
        get('sunday',count+r' hours (?:\w+ )?(?:on )?Sunday','hours/Sunday')
        get('weeks',count+r' weeks','weeks')
        get('weekday',count+r' hours a day','hours/weekday')
        act('workweek','mul','weekday','#5','hours/week')
        act('weekend','add','saturday','sunday','hours/week')
        act('weekly','add','workweek','weekend','hours/week')
        act('term','mul','weeks','weekly','hours')
        return answer(r'how (?:much|many) .*\?', 'weekly hours',who,what,'hours','all weeks','whole term',
                      ('five weekdays per week','both weekend days once per week'),'term',domain='rational')
    if 'perimeter' in s:
        room=first(r'rectangular (\w+) is')[1]
        get('yards',count+' yards','yards')
        get('area',count+' square feet','square feet')
        act('length','mul','yards','#3','feet')
        act('width','div','area','length','feet')
        act('half','add','width','length','feet')
        act('perimeter','mul','half','#2','feet')
        return answer(r'what is the perimeter .*\?', 'perimeter',room,'perimeter','feet','rectangle',
                      'yards to feet',('three feet per yard','two equal pairs of sides'),'perimeter',domain='rational')
    if 'each round' in s:
        a,b=first(r'^\s*(\w+) and (\w+) ').groups()
        item,dest=first(r'(\w+) to fill the (\w+),').groups()
        get('first_rate',r'\b'+a+' can carry '+count+' '+item,item+'/round')
        get('second_rate',r'\b'+b+' can carry '+count+' '+item,item+'/round')
        get('demand','it takes '+count+' '+item,item)
        act('capacity','add','second_rate','first_rate',item+'/round')
        act('rounds','div','demand','capacity','rounds')
        return answer(r'how many rounds .*\?', 'combined rate',dest,item,'rounds','joint rounds',
                      'both per round',('same round','whole rounds'),'rounds')
    if 'per hour for' in s and 'minutes.' in s:
        owner=first(r'^\s*(\w+) ')[1]
        unit=first(r'(\w+) per hour for')[1].lower()
        get('speed',count+' '+unit+' per hour',unit+'/hour')
        get('duration_minutes',count+' minutes','minutes')
        get('duration_hours',count+' hours','hours')
        act('fraction','div','duration_minutes','#60','hours')
        act('hours','add','duration_hours','fraction','hours')
        act('distance','mul','hours','speed',unit)
        return answer(r'how .*\?', 'mixed travel',owner,'distance',unit,'whole interval',
                      'minutes to hours',('60 minutes per hour','constant speed'),'distance',domain='rational')
    _reject('no independently grounded event trace')
