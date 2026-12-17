"""Ground recurring rates and nested loads using two independent public readings."""
import re

FORMS = {
    'shift_pay': ('hourly_pay * (shift_hours * shift_days)', 'hourly_pay * shift_hours * shift_days',
                  'hourly_pay * shift_days * shift_hours'),
    'weekly_pay': ('hourly_pay * shift_hours * days_per_week * shift_weeks',
                   'hourly_pay * (shift_hours * days_per_week) * shift_weeks',
                   'hourly_pay * (shift_hours * days_per_week * shift_weeks)',
                   '(hourly_pay * shift_hours) * (days_per_week * shift_weeks)',
                   'hourly_pay * (shift_hours * (days_per_week * shift_weeks))'),
    'shift_output': ('hourly_output * (shift_hours * shift_days)', 'hourly_output * shift_hours * shift_days',
                     'shift_days * hourly_output * shift_hours'),
    'weekly_output': ('daily_output * (days_per_week * shift_weeks)', 'daily_output * days_per_week * shift_weeks',
                      'daily_output * shift_weeks * days_per_week'),
    'daily_output': ('daily_output * (7 * shift_weeks)', 'daily_output * 7 * shift_weeks',
                     'daily_output * shift_weeks * 7'),
    'scaled_output': ('batch_output / batch_time * target_time', 'batch_output * (target_time / batch_time)',
                      'batch_output * target_time / batch_time'),
    'nested_load': ('outer_count * (inner_count * contents)', 'outer_count * inner_count * contents',
                    'outer_count * contents * inner_count'),
}

# Bind regular singular/plural pairs by spelling at their source positions.
def _plural(noun):
    if re.search(r'[^aeiou]y$', noun):
        return noun[:-1] + 'ies'
    return noun + ('es' if noun.endswith(('s','x','z','ch','sh')) else 's')


def _count(noun):
    return (re.fullmatch(r'[a-z]{2,31}s', noun) and not re.fullmatch(
        r'(?:second|minute|hour|day|week|month|year|dollar|cent|pound|ounce|(?:kilo)?gram|(?:milli)?liter)s', noun))


N = r'(?:[1-9][0-9]{0,5}|one|two|three|four|five|six|seven|eight|nine|ten)'
PAY = r'(?:[1-9]\d{0,5}(?:\.\d{1,2})?|0\.(?:0[1-9]|[1-9]\d?))'
RESERVED = {'he','she','they','it','we','you','the','there','someone','somebody','each',
            'everybody','everyone','nobody','anyone'}


def request_frame(stem, request):
    """Match complete sentences and assign occurrence roles in source order."""
    text = stem.strip()
    name = r'(?P<name>(?-i:[A-Z][a-z]{1,23}))'
    actor = rf'(?:{name}|(?:an?|the) (?P<machine>[a-z]{{2,31}}))'
    repeat = r'(?:(?P=name)|she|he)'
    agent = rf'(?:{repeat}|it|the (?P=machine))'

    def match(pattern):
        return re.fullmatch(pattern,text,re.I | re.ASCII)

    def frame(m, family, roles, owner, item, when, direction, *obligations):
        if m['name'] and owner.lower() in RESERVED:
            return None
        pay = family.endswith('_pay')
        return request(family,roles,re.escape(m['q']),family.replace('_',' '),owner.lower(),
                       item.lower(),'USD' if pay else 'items',when,direction,*obligations,
                       domain='rational' if pay else 'integer')

    m = match(rf'(?:There are|{name} has) {N} (?P<outer>[a-z]+s)'
              rf'(?:\. +Each (?P<out>[a-z]+) (?:has|contains|holds)| (?:of|with)) '
              rf'{N} (?P<inner>[a-z]+s)(?P<each> each)?\. +'
              rf'Each (?P<inside>[a-z]+) (?:contains|has|holds) {N} (?P<item>[a-z]+s)\. +'
              rf'(?P<q>How many (?P=item) (?:are there|does {repeat} have)(?: in total| in all| altogether)?\?)')
    if m:
        outer, inner, item = (m[k].lower() for k in ('outer','inner','item'))
        if (not all(map(_count, (outer,inner,item))) or _plural(m['inside'].lower()) != inner
                or len({outer,inner,item}) != 3
                or bool(m['each']) == bool(m['out'])
                or (m['out'] and _plural(m['out'].lower()) != outer)
                or (not m['name'] and 'does ' in m['q'].lower())):
            return None
        return frame(m,'nested_load','outer_count inner_count contents',m['name'] or outer,
                     item,'all containers','total contents','equal loads of '+inner,'all '+outer)

    link = r'(?:per|a|each|every)'
    shifts = rf'(?P<sh>{N}) hours {link} day'
    week = rf'(?:,? | for )(?P<dw>{N}) days {link} week'
    end = rf'(?: for {N} (?P<period>days|weeks))?(?:\. +|, +)'
    duration = rf'(?: (?:in|over|for) {N} (?P<asked>days|weeks))?'
    total = r'(?: in total| altogether| in all)?'
    m = match(rf'{name} (?:earns|makes|is paid) (?:[$]{PAY}(?: (?:per|an|each) hour|/hour)|{PAY} dollars (?:an|per|each) hour)'
              rf'(?: and |\. +(?:If )?{repeat} )works (?:for )?{shifts}(?:{week})?{end}'
              rf'(?P<q>How much(?: money)? (?:will|does|did) {repeat} (?:earn|make|get paid){duration}{total}\?)')
    if m:
        if bool(m['period']) == bool(m['asked']):
            return None
        period = (m['period'] or m['asked']).lower()
        if m['dw'] and period == 'weeks':
            return frame(m,'weekly_pay','hourly_pay shift_hours days_per_week shift_weeks',
                         m['name'],'pay','all weeks','gross earnings',
                         'constant hourly pay','scheduled days each week')
        if not m['dw'] and period == 'days':
            return frame(m,'shift_pay','hourly_pay shift_hours shift_days',m['name'],'pay',
                         'all workdays','gross earnings','constant hourly pay','equal shifts')
        return None

    lead = rf'{actor} (?P<verb>produces|makes|prints|bakes|assembles|packs|reads|writes|collects|plants|sells) {N} (?P<item>[a-z]+s)'
    ask = rf'How many (?P=item) (?:does|will|can) {agent} (?P<do>[a-z]+)'
    m = match(rf'{lead} in {N} (?P<time>hours|minutes|days)\. +(?:(?P<rate>At the same rate), +)?'
              rf'(?P<q>{ask} in {N} (?P=time)(?P<same> at the same rate)?\?)')
    if m:
        if bool(m['same']) == bool(m['rate']):
            return None
        family, roles = 'scaled_output', 'batch_output batch_time target_time'
        when, direction, conditions = 'target interval', 'rescale output', ('same rate per '+m['time'].lower(),)
    else:
        m = match(rf'{lead} (?:(?:per|an|each|every) hour(?: and |\. +(?:If )?{agent} )(?:runs|works|operates) '
                  rf'(?:for )?{shifts}|{link} day(?:{week})?){end}(?P<q>{ask}{duration}{total}\?)')
        if not m or bool(m['period']) == bool(m['asked']):
            return None
        period = (m['period'] or m['asked']).lower()
        direction = 'total production'
        if m['sh'] and period == 'days':
            family, roles = 'shift_output', 'hourly_output shift_hours shift_days'
            when, conditions = 'all workdays', ('constant hourly output','equal shifts')
        elif m['dw'] and period == 'weeks':
            family, roles = 'weekly_output', 'daily_output days_per_week shift_weeks'
            when, conditions = 'all weeks', ('constant daily output','scheduled days each week')
        elif not m['dw'] and not m['sh'] and period == 'weeks' and 'every day' in text.lower():
            family, roles = 'daily_output', 'daily_output shift_weeks'
            when, conditions = 'all weeks', ('constant daily output','seven days per week')
        else:
            return None
    if (not _count(m['item'].lower()) or m['do'].lower()+'s' != m['verb'].lower()
            or (m['machine'] and re.search(r'\b(?:she|he)\b',text,re.I))
            or (m['name'] and re.search(r'\bit\b',text,re.I))):
        return None
    return frame(m,family,roles,m['name'] or m['machine'],m['item'],when,direction,*conditions)


def event_frame(stem, get, act, answer):
    """Independently bind the requested action, then roll up local event rates."""
    text = stem.strip()
    s = text.lower()
    n = '('+N+')'
    q = re.search(r'\bhow (?:many|much) [a-z0-9 ]+\?$',s)
    if not q or ' she ' in s and ' he ' in s:
        return None
    query = q[0]
    setup = s[:q.start()].rstrip()
    if not setup.endswith(('.',',')):
        return None
    setup = setup[:-1]
    clauses = re.split(r'\. +',setup)
    cost = query.startswith('how much ')
    subject = re.match(r'^(?:[Aa]n? |[Tt]he )?([A-Za-z]+) ',text)
    if not subject:
        return None
    owner = subject[1].lower()
    machine = s.startswith(('a ','an ','the '))
    nested = re.fullmatch(r'how many (\w+) (are there|does (\w+) have)(?: in total| altogether| in all)?\?',query)
    if nested:
        if len(clauses) not in (2,3) or not _count(nested[1]):
            return None
        group = re.fullmatch(r'(there are|[a-z]+ has) '+N+r' (\w+s)(.*)',clauses[0])
        inner = re.fullmatch(r'each (\w+) (?:holds|has|contains) '+N+' '+nested[1],clauses[-1])
        if not group or not inner or not _count(group[2]):
            return None
        outer = group[2]
        if len(clauses) == 3:
            reference = re.match(r'each ([a-z]+) ', clauses[1])
            if not reference or _plural(reference[1]) != outer:
                return None
            outer = reference[1]
        bundles = _plural(inner[1])
        if len({group[2],bundles,nested[1]}) != 3:
            return None
        if group[1] == 'there are':
            if nested[3]:
                return None
            owner = group[2]
        elif owner in RESERVED or (nested[3] and nested[3] not in (owner,'she','he')):
            return None
        if len(clauses) == 2:
            if not re.fullmatch(' (?:of|with) '+N+' '+bundles+' each',group[3]):
                return None
        elif group[3] or not re.fullmatch('each '+outer+' (?:holds|has|contains) '+N+' '+bundles,clauses[1]):
            return None
        get('contents',n+' '+nested[1],nested[1]+'/'+inner[1])
        get('inner_count',n+' '+bundles,bundles+'/'+outer)
        get('outer_count',n+' '+group[2],group[2])
        act('bundles','mul','outer_count','inner_count',bundles)
        act('total','mul','bundles','contents',nested[1])
        return answer(re.escape(query),'nested load',owner,nested[1],'items','all containers',
                      'total contents',('equal loads of '+bundles,'all '+group[2]),'total')
    if not machine and (not subject[1].istitle() or owner in RESERVED):
        return None
    target = '(?:it|the '+owner+')' if machine else '(?:he|she|'+owner+')'
    name = '(?:an?|the) '+owner if machine else owner
    if cost:
        if machine or not re.fullmatch(r'how much(?: money)? (?:will|does|did) '+target+
                r' (?:earn|make|get paid)(?: (?:in|over|for) '+N+r' (?:days|weeks))?(?: in all| altogether| in total)?\?',query):
            return None
        term = re.match(name+r' (?:makes|earns|is paid) (?:[$]'+PAY+r'(?:/hour| (?:an|per|each) hour)|'+PAY+r' dollars (?:an|each|per) hour)',s)
        if not term:
            return None
    else:
        demand = re.fullmatch(r'how many (\w+) (?:does|will|can) '+target+
                              r' (produce|make|print|bake|assemble|pack|read|write|collect|plant|sell)(.*)\?',query)
        if not demand or not _count(demand[1]):
            return None
        item = demand[1]
        action = name+' '+demand[2]+'s '+N+' '+item
        exchange = re.fullmatch(action+r' in '+N+r' (minutes|hours|days)',clauses[0])
        if exchange:
            unit = exchange[1]
            early = len(clauses) == 2 and clauses[1] == 'at the same rate'
            if not early and len(clauses) != 1:
                return None
            if not re.fullmatch(' in '+N+' '+unit+('' if early else ' at the same rate'),demand[3]):
                return None
            get('target_time',r' in '+n+' '+unit+r'(?: at the same rate)?\?',unit)
            get('batch_time',r' in '+n+' '+unit+r'\.',unit)
            get('batch_output',n+' '+item,item)
            act('rate','div','batch_output','batch_time',item+'/'+unit[:-1])
            act('total','mul','target_time','rate',item)
            return answer(re.escape(query),'scaled output',owner,item,'items','target interval',
                          'rescale output',('same rate per '+unit,),'total')
        if not re.fullmatch(r'(?: (?:in|over|for) '+N+r' (?:days|weeks))?(?: in total| altogether| in all)?',demand[3]):
            return None
        term = re.match(action+r' (?:(?:an|per|each|every) hour|(?:a|per|each|every) day)',s)
        if not term:
            return None
    rest = setup[term.end():]
    by_hour = term[0].endswith('hour')
    if by_hour:
        job = 'works' if cost else '(?:runs|works|operates)'
        daily = re.match(r'(?: and |\. +(?:if )?'+target+' )'+job+' (?:for )?'+n+
                         r' hours (?:per|each|every|a) day',rest)
        if not daily or daily[1].isdigit() and int(daily[1]) > 24:
            return None
        rest = rest[daily.end():]
    cadence = re.match(r'(?:,? | for )'+n+' days (?:a|each|every|per) week',rest)
    if cadence:
        if 'every day' in s or (by_hour and not cost) or cadence[1].isdigit() and int(cadence[1]) > 7 or cadence[1] in ('eight','nine','ten'):
            return None
        rest = rest[cadence.end():]
    if not by_hour and not cadence and not term[0].endswith('every day'):
        return None
    horizon = 'weeks' if cadence or not by_hour else 'days'
    if rest and not re.fullmatch(' for '+N+' '+horizon,rest):
        return None
    if bool(rest) == bool(re.search(r' (?:in|over|for) '+N+' '+horizon+r'\b',query)):
        return None
    if re.search(r' (?:in|over|for) '+N+' '+('weeks' if horizon == 'days' else 'days'),query):
        return None
    if horizon == 'weeks':
        get('shift_weeks',n+r' weeks\b','weeks')
        if cadence:
            get('days_per_week',n+' days (?:a|per|every|each) week','days/week')
        act('days_worked','mul','shift_weeks','days_per_week' if cadence else '#7','days')
        days = 'days_worked'
    else:
        days = get('shift_days',n+' days','days')
    if by_hour:
        get('shift_hours',n+' hours','hours/day')
        act('duration','mul',days,'shift_hours','hours')
        if cost:
            get('hourly_pay',r'[$]('+PAY+')' if '$' in s else '('+PAY+') dollars','USD/hour')
            act('earnings','mul','duration','hourly_pay','USD')
            return answer(re.escape(query),'weekly pay' if cadence else 'shift pay',owner,'pay','USD',
                          'all weeks' if cadence else 'all workdays','gross earnings',
                          ('constant hourly pay','scheduled days each week' if cadence else 'equal shifts'),
                          'earnings',domain='rational')
        get('hourly_output',n+' '+item,item+'/hour')
        act('total','mul','duration','hourly_output',item)
        return answer(re.escape(query),'shift output',owner,item,'items','all workdays',
                      'total production',('constant hourly output','equal shifts'),'total')
    get('daily_output',n+' '+item,item+'/day')
    act('total','mul',days,'daily_output',item)
    return answer(re.escape(query),'weekly output' if cadence else 'daily output',owner,item,'items',
                  'all weeks','total production',('constant daily output',
                  'scheduled days each week' if cadence else 'seven days per week'),'total')


def cues(Cue):
    return {
        'shift_pay': Cue('paid_hours','shift_hours * shift_days','d * hourly_pay','shift_hours + shift_days',
            'hours','the work schedule','Which quantities determine the total hours paid for?',
            'How could you find the total work time in the same unit as the pay rate?'),
        'weekly_pay': Cue('scheduled_days','days_per_week * shift_weeks','hourly_pay * shift_hours * d',
            '7 * shift_weeks','days','the weekly schedule','Which quantities determine the total number of days worked?',
            'How could you find the number of paid workdays across the weeks?'),
        'shift_output': Cue('active_hours','shift_days * shift_hours','hourly_output * d',
            'shift_days + shift_hours','hours','the daily schedule',
            'How could you express the full work period in the time unit of the rate?',
            'Which quantities determine the total hours of work?'),
        'weekly_output': Cue('active_days','days_per_week * shift_weeks','d * daily_output',
            '7 * shift_weeks','days','the weekly schedule',
            'How could you find the total number of active days across all the weeks?',
            'Which quantities determine the total number of days to use with the daily rate?'),
        'daily_output': Cue('calendar_days','7 * shift_weeks','daily_output * d',
            '5 * shift_weeks','days','the daily rate',
            'How could you express the full interval in the time unit of the rate?',
            'How could you find the total number of days in the given weeks?'),
        'scaled_output': Cue('rate_direction','batch_output / batch_time','d * target_time',
            'batch_time / batch_output','items/time','the original interval',
            'Which quantity belongs in the denominator of the rate per unit of time?',
            'How could you find the amount per unit of time?'),
        'nested_load': Cue('inner_total','outer_count * inner_count','d * contents',
            'outer_count + inner_count','containers','the layers of containers',
            'How could you find the total number of inner containers?',
            'Which quantities determine the total number of inner containers?'),
    }

