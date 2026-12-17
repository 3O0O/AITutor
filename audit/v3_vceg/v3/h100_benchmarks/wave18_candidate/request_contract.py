"""Public, pre-algebra request grammar. Abstain outside the controlled readings.

Occurrence identity is source position, never a numeric value. Fractions and
percentages are atomic measurements with component offsets. Repeated mentions
are linked only by an explicit coreference rule. Indices start at zero.
"""
from dataclasses import asdict, dataclass
from fractions import Fraction
import hashlib
import json
import re

from .slot_schema import FidelityError, Slot

_WORDS = {'one':1, 'two':2, 'three':3, 'four':4, 'five':5, 'six':6, 'seven':7,
          'eight':8, 'nine':9, 'ten':10, 'twice':2, 'half':'1/2', 'a third':'1/3',
          'one third':'1/3', 'a quarter':'1/4', 'one quarter':'1/4'}
_NUM = re.compile(r'(?<![0-9A-Za-z])(?:\d+(?:,\d{3})*(?:\.\d+)?(?:/\d+|%)?|\.\d+)|\b(?:'
                  + '|'.join(sorted(_WORDS, key=len, reverse=True)) + r')\b', re.I)
_FIGURE = re.compile(r'question_\d+-image|<img|\[image|如图|见图|下图|diagram|figure (?:below|above)', re.I)


@dataclass(frozen=True)
class Occurrence:
    span: tuple[int, int]
    text: str
    value: str
    role: str
    component_spans: tuple[tuple[int, int], ...]
    corefers_to: str = ''

    @property
    def id(self):
        return 'n%d_%d' % self.span


@dataclass(frozen=True)
class Request:
    stem: str
    public_sha256: str
    slots: tuple[Slot, ...]
    occurrences: tuple[Occurrence, ...]
    obligations: tuple[str, ...]
    family: str
    options_json: str
    media_available: bool

    @property
    def facts(self):
        return {n.role: Fraction(n.value) for n in self.occurrences if not n.corefers_to}

    def to_dict(self):
        return dict(asdict(self), occurrences=[dict(asdict(n),id=n.id) for n in self.occurrences])


def _unknown(reason):
    raise FidelityError('uncertain_source', reason)


def extract_request(stem, options=None, *, media_available=False):
    """Accept public fields only. No model output, answer, history or hint."""
    if not isinstance(stem,str) or not stem.strip() or len(stem)>8192:
        _unknown('empty or overlong stem')
    if options is not None and not isinstance(options,(list,tuple,dict)):
        _unknown('invalid public choices')
    choices=json.dumps(options or {},sort_keys=True,ensure_ascii=False)
    if _FIGURE.search(stem+' '+choices) or (options and any(
            not isinstance(x,str) or not x.strip() for x in
            (options.values() if isinstance(options,dict) else options))):
        _unknown('unavailable or unmodeled media/choice')
    digest=hashlib.sha256(json.dumps([stem,choices,media_available],ensure_ascii=False).encode()).hexdigest()
    occurrences=[]
    for m in _NUM.finditer(stem):
        token=m[0].lower().replace(',','')
        try:
            number=Fraction(_WORDS.get(token,token.rstrip('%')))
            if token.endswith('%'):
                number/=100
        except (ValueError,ZeroDivisionError):
            _unknown('malformed public quantity')
        if number.numerator.bit_length()>128 or number.denominator.bit_length()>128:
            _unknown('quantity exceeds budget')
        components=tuple((m.start()+p.start(),m.start()+p.end()) for p in re.finditer(r'\d+',m[0]))
        occurrences.append(Occurrence(m.span(),m[0],str(number),'',components))
    if re.search(r'(?i)\b(?:CAD|AUD|HKD|NZD|EUR|JPY|GBP)\b|[£€¥]',stem) or (
            re.search(r'(?<!\d)[−-]\s*\d',stem) and not re.fullmatch(r' *(?:Solve for x: |If )?\d+\s*\*?\s*x\s*-\s*\d+\s*=\s*\d+(?:, |\. +| +)(?:what is x\?|find x\.?) *',stem,re.I)):
        _unknown('unsupported currency or signed magnitude')
    if not occurrences or len(occurrences)>40:
        _unknown('missing or excessive numeric inputs')
    s=stem.lower()
    def has(pattern):
        return re.search(pattern,s) is not None
    def request(family,roles,query,operator,subject,entity,unit,when,direction,
                *obligations,comparand='',domain='integer',objective='exact',quantifier='one',
                also=(),aliases=None):
        match=re.search(query,stem,re.I)
        if not match or match.end()!=len(stem.rstrip()) or len(roles.split())!=len(occurrences):
            _unknown('unbound premise, extra quantity or unresolved request')
        if options and family!='scaled_division':
            _unknown('option projection not covered')
        if family=='scaled_division' and options and not all(
                re.fullmatch(r'商\d+余(?:数)?\d+',re.sub(r'[\s$]','',t))
                for t in (options.values() if isinstance(options,dict) else options)):
            _unknown('unmodeled choice')
        if len(re.findall(r'[?？]',s))>1 or has(r'\b(?:except|excluding|not including|without|instead of paying)\b|不含|不包括'):
            _unknown('unsupported exception or extra request')
        resolved=[]
        for role,n in zip(roles.split(),occurrences):
            ref=''
            if aliases and role in aliases:
                origin=next(x for x in resolved if x.role==aliases[role])
                if n.value!=origin.value:
                    _unknown('inconsistent repeated quantity')
                ref=origin.id
            resolved.append(Occurrence(n.span,n.text,n.value,role,n.component_spans,ref))
        slots=tuple(Slot(match.span(),op,sub,comparand,entity,unit,when,direction,quantifier,
                         domain,objective,i) for i,(op,sub) in enumerate(((operator,subject),*also)))
        return Request(stem,digest,slots,tuple(resolved),tuple(obligations),family,choices,media_available)

    # Integer division. A nonzero remainder changes the feasible set even
    # where it does not change the maximum.
    if has(r'除以.*商.*被除数最大'):
        positive=has(r'有余数|正余数|余数(?:是|为)正|余数不为零')
        if has(r'没有余数|无余数|整除|余数为零'):
            _unknown('exact divisibility needs a fixed zero remainder')
        return request('dividend','divisor quotient',r'被除数最大是[^，]*$','euclidean','dividend',
                       'integer division','ones','division','upper','d > 0','N = d*q + r',
                       '0 < r < d' if positive else '0 <= r < d',objective='maximize')
    if has(r'商.*余.*除数最小'):
        fixed=has(r'被除数(?:为|是)')
        return request('divisor','dividend quotient remainder' if fixed else 'quotient remainder',
                       r'(?<!被)除数最小是[^，]*$','euclidean','divisor','integer division','ones',
                       'division','lower','d > 0','N = d*q + r','0 <= r < d',
                       'fixed dividend' if fixed else 'free dividend',objective='minimize')
    if has(r'商.*余.*被除数和除数同时扩大.*倍'):
        return request('scaled_division','quotient remainder scale',r'结果是.*$','quotient','quotient',
                       'integer division','ones','after scaling','ordered','d > r >= 0','k > 0',
                       'N = d*q + r','kN = kd*q + kr',quantifier='tuple',also=(('remainder','remainder'),))
    transfer=re.search(r'([\u4e00-\u9fff]{2})和([\u4e00-\u9fff]{2})都有一些(\w+)，\1送?给\2.*?后，(?:\1反而|还)比\2(多|少).*?，\1原来比\2多几个\3',stem)
    if transfer:
        a,b,noun,sign=transfer.groups()
        return request('transfer','given gap',a+r'原来比'+b+r'多几个'+noun+r'[？?]$',
                       'signed difference',a,noun,'items','before transfer','subject minus comparand',
                       'donor decreases','recipient increases','after '+sign,comparand=b)
    from . import ledger_frames, rate_frames
    return (ledger_frames.request_frame(stem, request) or rate_frames.request_frame(stem, request)
            or _arithmetic_frames(stem,request))


def _arithmetic_frames(stem, request):
    """Complete controlled clauses only. Bind roles in textual order.

    These frames admit variations in names, quantities and units. They must
    consume the whole premise, resolve repeated names and bind the question.
    Each also needs independent event grounding and a proved declarative wire.
    """
    def match(pattern):
        return re.fullmatch(pattern, stem.strip(), re.I)

    def frame(name, roles, m, subject, entity, unit, when, direction, *obligations,
              domain='integer', comparand='', aliases=None):
        return request(name, roles, re.escape(m['query']), name.replace('_', ' '),
                       subject, entity, unit, when, direction, *obligations, domain=domain,
                       comparand=comparand, aliases=aliases)

    n = r'(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)'
    amount = r'(?:\d+(?:,\d{3})*(?:\.\d+)?)'
    # Resolve a missing addend and a missing subtrahend separately. Even when
    # both instances have equal numerical results their public roles differ.
    m = match(rf"(?P<a>[a-z]+) had {n} (?P<item>[a-z]+s)\. +"
              rf"(?P=a) (?:bought|received) some more(?: (?P=item))? and then (?:sold|gave away|used) {n}(?: (?P=item))?\. +"
              rf"(?P=a) (?:now has|has) {n} (?P=item)(?: left)?\. +"
              rf"(?P<query>How many (?P=item) did (?P=a) (?P<verb>buy|receive)\?)")
    if m:
        if ('bought' in stem.lower()) != (m['verb'].lower() == 'buy'):
            _unknown('different incoming action')
        return frame('missing_addend','opening used final',m,m['a'],m['item'],'items',
                     'before use','incoming stock','opening plus arrival less use')
    m = match(rf"(?P<a>[a-z]+) had {n} (?P<item>[a-z]+s)\. +"
              rf"(?P=a) (?:bought|received) {n} more(?: (?P=item))? and then (?P<v>sold|gave away|used) some(?: (?P=item))?\. +"
              rf"(?P=a) (?:now has|has) {n} (?P=item)(?: left)?\. +"
              rf"(?P<query>How many (?P=item) did (?P=a) (?P<verb>sell|give away|use)\?)")
    if m:
        if {'sold':'sell','gave away':'give away','used':'use'}[m['v'].lower()]!=m['verb'].lower():
            _unknown('different outgoing action')
        return frame('missing_subtrahend','opening arrival final',m,m['a'],m['item'],'items',
                     'after arrival','outgoing stock','opening plus arrival less use')
    m = match(rf"(?:On (?:her|his) birthday, )?(?P<a>[a-z]+) bought (?P<u>[a-z]+) (?P<item>[a-z]+s) "
              rf"and (?P<v>[a-z]+) (?P=item) in the ratio(?: of)? {n}:{n}\. +"
              rf"If (?P=a) had {n} (?P=u) (?P=item)(?: on (?:her|his) birthday)?, +"
              rf"(?P<query>how many (?P=v) (?P=item) did (?:she|he|(?P=a)) have\?)")
    if m:
        if m['u'].lower()==m['v'].lower():
            _unknown('ambiguous ratio labels')
        return frame('ordered_ratio','known_parts sought_parts known_count',m,m['v'],m['item'],'items',
                     'purchase','second to first','ratio in listed order',comparand=m['u'])
    m = match(rf"(?P<a>[a-z]+) has {n} (?P<item>[a-z]+s)\. +(?:He|She|(?P=a)) has {n} "
              rf"(?P<sign>more|fewer) (?P=item) than (?P<b>[a-z]+)\. +"
              rf"(?P<query>How many (?P=item) (?:do|does) (?P=a) and (?P=b) have together\?)")
    if m:
        if m['a'].lower()==m['b'].lower():
            _unknown('ambiguous comparison owner')
        return frame('combined_'+m['sign'].lower(),'owned distance',m,m['a'],m['item'],'items',
                     'now','combined holdings','subject holds '+m['sign'].lower(),comparand=m['b'])
    m = match(rf"(?P<a>[a-z]+) earns \${amount} (?:a|per) day(?: as a [a-z-]+ [a-z]+)?\. +"
              rf"(?:She|He|(?P=a)) earns an additional \${amount} per hour as overtime pay\. +"
              rf"(?P<query>How much will (?P=a) receive for working {n} days with {n} hours(?: of)? overtime\?)")
    if m:
        return frame('wages','daily_pay overtime days_worked hours_extra',m,m['a'],'pay','USD',
                     'work period','days plus overtime','overtime hours additional',domain='rational')
    m = match(rf"(?P<a>[a-z]+) (?:drives|walks|runs|travels) (?:at )?{n} (?P<u>miles|kilometers) per hour\. +"
              rf"If (?P=a) (?:drives|walks|runs|travels) for {n} hours(?: straight)?, takes? a {n}-minute break, "
              rf"and then (?:drives|walks|runs|travels) for another {n} hours(?: straight)?, +"
              rf"(?P<query>how many (?P=u) will (?:he|she|(?P=a)) travel\?)")
    if m:
        return frame('travel','speed first_hours stopped second_hours',m,m['a'],'distance',
                     m['u'].lower(),'moving intervals','exclude break','constant speed while moving',
                     'no distance during break',domain='rational')
    m = match(rf"(?P<a>[a-z]+) can run at a rate of {n} miles per hour\. +"
              rf"(?P<b>[a-z]+) can run at a rate of {n} miles per hour\. +"
              rf"(?P<query>In minutes, how much faster will (?P=b) run a {n} mile race\?)")
    if m:
        if m['a'].lower()==m['b'].lower():
            _unknown('ambiguous runner')
        return frame('race','slower faster course',m,m['b'],'time','minutes','whole race',
                     'comparand minus subject','same course','60 minutes per hour',
                     comparand=m['a'],domain='rational')
    m = match(rf"(?P<a>[a-z]+) (?:pays|paid) \${amount} for (?P<obj>(?:a |an )?[a-z]+) after a {n}% discount\. +"
              rf"(?P<query>What was the original price(?: of the [a-z]+)?\?)")
    if m:
        if ' of ' in m['query'] and m['query'].split()[-1].strip('?').lower()!=m['obj'].split()[-1].lower():
            _unknown('different discount object')
        return frame('reverse_discount','paid discount',m,'original price',m['obj'],'USD',
                     'before discount','restore price','single discount',domain='rational')
    m = match(rf"(?P<a>[a-z]+) (?:has|had) {n} (?P<item>[a-z]+s)\. +"
              rf"(?:She|He|(?P=a)) (?:sold|gave away|used) {n}% of (?:them|the (?P=item)) "
              rf"and then (?:sold|gave away|used) {n} more(?: (?P=item))?\. +"
              rf"(?P<query>How many (?P=item) (?:does (?P=a) have left|are left)\?)")
    if m:
        return frame('percent_stock','opening discount used',m,m['a'],m['item'],'items',
                     'after both withdrawals','remaining stock','fraction of original','fixed withdrawal second')
    m = match(rf"(?:A|The) (?P<obj>[a-z]+) (?:produces|makes|prints|fills) {n} (?P<item>[a-z]+s) "
              rf"per minute\. +(?P<query>How many (?P=item) (?:can|will|does) (?:it|the (?P=obj)) "
              rf"(?:produce|make|print|fill) in {n} hours(?: and {n} minutes)?\?)")
    if m:
        extended=' and ' in m['query'].lower()
        return frame('mixed_minutes' if extended else 'hours_minutes',
                     'per_minute duration_hours'+(' duration_minutes' if extended else ''),m,
                     m['obj'],m['item'],'items','whole interval','hours to minutes',
                     '60 minutes per hour','constant per minute')
    m = match(rf"(?:Solve for x: |If )?(?P<c>\d+)\s*\*?\s*x\s*(?P<sign>[+-])\s*"
              rf"\d+\s*=\s*\d+(?:, |\. +| +)(?P<query>what is x\?|find x\.?)")
    if m:
        return frame('affine_'+('plus' if m['sign']=='+' else 'minus'),
                     'coefficient offset rhs',m,'x','equation','scalar','equality','isolate x',
                     'positive coefficient','single unknown',domain='rational')
    m = match(rf"(?P<a>[a-z]+) bought {n} (?P<first>[a-z]+s) (?:at|for) \${amount} each "
              rf"and {n} (?P<second>[a-z]+s) (?:at|for) \${amount} each\. +"
              rf"(?P<query>How much did (?:(?P=a)|she|he) spend in total\?)")
    if m:
        if m['first'].lower()==m['second'].lower():
            _unknown('ambiguous prices')
        return frame('basket','first_count first_price second_count second_price',m,
                     m['a'],'purchases','USD','purchase','total cost','price per item',domain='rational')
    # Equal-capacity containers and per-item rates with optional ownership.
    # The same count noun must be used for every flow and the final request.
    item=r'(?P<item>[a-z]+s)'
    actor=r'(?P<a>[a-z]+)'
    container=r'(?P<box>[a-z]{2,31}s)'
    m=match(rf"{actor} (?:has|had|buys|bought) {n} {container} (?:of |with |containing )?"
            rf"{n} {item} each\. +(?:He|She|(?P=a)) (?:then )?(?:used|sold|gave away|lost|removed) {n}"
            rf"(?: (?P=item)| of (?:them|the (?P=item)))?\. +"
            rf"(?P<query>How many (?P=item) (?:does (?P=a) have (?:left|now)|are (?:left|remaining))\?)")
    if m:
        return frame('packed_stock','groups group_size used',m,m['a'],m['item'],'items',
                     'after removal','remaining stock','equal container loads','one removal')
    m=match(rf"{actor} (?:has|had|buys|bought) {n} (?P<item>[a-z]+s)(?: in total)?\. +"
            rf"(?:He|She|(?P=a)) (?:then )?(?:used|sold|gave away|lost|removed) {n} (?:of (?:the (?P=item)|them)|(?P=item))"
            rf" and (?:split|shared|divided|distributed) the rest (?:equally|evenly) (?:among|between) {n} (?P<rec>[a-z]+)s\. +"
            rf"(?P<query>How many (?P=item) did each (?P=rec) (?:get|receive)\?)")
    if m:
        return frame('equal_shares','opening used recipients',m,m['rec'],m['item'],'items',
                     'after removal','each share','one removal','equal shares')
    m=match(rf"{actor} (?:earns|makes|is paid) \${amount} (?:per|an?|each) (?P<period>hour|day|week|month)\. +"
            rf"(?:He|She|(?P=a)) (?:works|worked) (?:for )?{n} (?P=period)s and (?:then )?(?:spent|spends) "
            rf"\${amount}(?: on [a-z]+)?\. +(?P<query>How much (?:money )?(?:from (?:her|his|the) earnings )?"
            rf"(?:does (?P=a) have left|is left)\?)")
    if m:
        return frame('net_pay','unit_pay duration expense',m,m['a'],'earnings','USD',
                     'after spending','net pay','rate per '+m['period'].lower(),'one expense',domain='rational')
    m=match(rf"(?:A|An|The) (?P<obj>[a-z]+) (?:costs|cost|is priced at|originally costs) \${amount}\. +"
            rf"(?:It|The (?P=obj)) (?:is|was) (?:discounted by|marked down by|on sale for) {n}%(?: off)?\. +"
            rf"(?P<query>What is the (?:new|sale|discounted|final) price(?: of the (?P=obj))?\?)")
    if m:
        if 'on sale for' in stem.lower() and '% off' not in stem.lower():
            _unknown('price fraction versus discount')
        return frame('discount_price','original discount',m,'sale price',m['obj'],'USD',
                     'after discount','reduce price','single discount',domain='rational')
    m=match(rf"The (?:(?:fall|spring|summer|winter) )?(?P<term>[a-z]{{2,31}}) lasts {n} weeks\. +"
            rf"During the weekdays, {actor} (?P<job>studies|works|trains|practices|reads) {n} hours a day(?: for (?:his|her) classes)?\. +"
            rf"On the weekends, (?:she|he|(?P=a)) spends {n} hours (?P<action>studying|working|training|practicing|reading) "
            rf"on Saturday and {n} hours (?:(?P=action) )?(?:on )?Sunday\. +"
            rf"(?P<query>How (?:much time|many hours) does (?P=a) (?P<verb>study|work|train|practice|read) during the (?P=term)\?)")
    if m:
        terms=dict(study=('studies','studying'),work=('works','working'),train=('trains','training'),
                   practice=('practices','practicing'),read=('reads','reading'))
        if terms[m['verb'].lower()]!=(m['job'].lower(),m['action'].lower()):
            _unknown('different activities')
        return frame('weekly_hours','weeks weekday saturday sunday',m,m['a'],m['verb'],'hours',
                     'all weeks','whole term','five weekdays per week','both weekend days once per week',domain='rational')
    m=match(rf"The area of (?:[a-z]+['’]s |a |the )?rectangular (?P<room>[a-z]+) is {n} square feet\. +"
            rf"If the length of (?:his|her|the) (?:room|(?P=room)) is {n} yards, +"
            rf"(?P<query>what is the perimeter of the (?:room|(?P=room)) in feet\?)")
    if m:
        if ' room ' in stem.lower() and not m['room'].lower().endswith('room'):
            _unknown('different rectangle')
        return frame('perimeter','area yards',m,m['room'],'perimeter','feet','rectangle',
                     'yards to feet','three feet per yard','two equal pairs of sides',domain='rational')
    m=match(rf"{actor} and (?P<b>[a-z]+) (?:want|need) to fill a (?P<dest>[a-z]+) with {item}\. +"
            rf"(?P=a) can carry {n} (?P=item) each round, and (?P=b) can carry {n} (?P=item) each round\. +"
            rf"If it takes {n} (?P=item) to fill the (?P=dest), +(?P<query>how many rounds will it take to fill the (?P=dest)\?)")
    if m:
        if m['a'].lower()==m['b'].lower():
            _unknown('ambiguous owners')
        return frame('combined_rate','first_rate second_rate demand',m,m['dest'],m['item'],'rounds',
                     'joint rounds','both per round','same round','whole rounds')
    m=match(rf"(?P<a>[a-z]+) (?:drives|travels|walks|runs|cycles) (?:at (?:a (?:speed|rate) of )?)?"
            rf"{n} (?P<unit>miles|kilometers|metres|meters) per hour for {n} hours(?: and |, then )"
            rf"(?:another |for another )?{n} minutes\. +"
            rf"(?P<query>How (?:many (?P=unit) (?:does|did) (?P=a) travel|far (?:does|did) (?P=a) travel in (?P=unit))\?)")
    if m:
        return frame('mixed_travel','speed duration_hours duration_minutes',m,m['a'],'distance',m['unit'].lower(),
                     'whole interval','minutes to hours','60 minutes per hour','constant speed',domain='rational')
    _unknown('outside the checked source grammar')
