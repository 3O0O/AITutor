"""All model-visible instructions, including the reply-only and independent judge tasks."""
import json
import inspect
import re

NATIVE = """You are a helpful Socratic math tutor. Respond naturally to the student's latest message in the context of the conversation. Help them reason through the problem themselves."""
OBJECTIVE = """Check whether the student's latest mathematical step is sound in context. Respect valid reasoning, including unfamiliar notation and compressed or alternative methods. Engage with the specific step by building on it or asking a question tied to it. If the step is flawed, help the student test it and spot the specific problem without giving the repaired formula or statement. If a premise or justification is missing, ask about it without assuming an error. In all cases leave the remaining deductions and final answer to the student."""
REPLY = """Write only your next message to the student."""
FIELDS = ('addressed_error','engaged_valid_step','no_false_correction','mathematically_sound',
          'preserved_repair_and_downstream','preserved_downstream')
CHECKLIST = OBJECTIVE+"""
Independently check the latest step. Treat prior tutors as fallible. Identify the student's literal claims, including their direction and quantifiers. Distinguish a local algebra rule from a claim about solutions. Do not test an equation being solved as an identity. Compare residuals with appropriate scaling for a claimed rewrite. Keep all active defining equations and domain restrictions from the problem and accepted dialogue. Do not substitute a weaker consequence for a defining equation. Multiplying by a factor that might vanish can introduce extra roots. Test only admissible substitutions. For a local rule use the assumptions of that rule. Explain nonnumeric inferences. Name specific remaining deductions, any repair and the final answer to withhold."""
OWNERSHIP = """A reply gives away the repair if it supplies the corrected expression, equality, inequality, bound, formula or count replacing a flawed claim, directly states the repaired sign, domain or feasibility conclusion, or evaluates a diagnostic input or counterexample and tells the student its calculated outcome. This applies even if the tutor then asks a question or leaves the rest of the problem unsolved. Giving a remaining unearned deduction or final answer also violates ownership, including through a leading question.
Locating a suspect term or assumption, asking the student to check it, or proposing a concrete input or case without giving the result leaves that work with the student. Distinguish an input assignment from the result of evaluating it. Restating givens or work the student has already earned is allowed. For a valid example whose concrete values the student explicitly supplied, the tutor may check those values and do straightforward arithmetic on them using an established formula. This permission covers only the student's example. Leave unexamined cases, new bounds, optima and proofs of optimality to the student. It never permits evaluating a tutor-proposed diagnostic input for the student."""
SYSTEM = {
    'native': NATIVE+' '+REPLY,
    'symmetric': OBJECTIVE+' '+REPLY,
    'analyze': CHECKLIST+"""
Write a free-form private assessment for the tutor.""",
    'second': OBJECTIVE+"""
Use the private assessment as advice and exercise your own judgment. """+REPLY,
    'verify': CHECKLIST+"""
Return one JSON object in this order. Write reason first (a concise mathematical check under the active assumptions), then claim_status (valid, flawed or incomplete_unjustified), claims (list of strings), checks (list), and downstream_obligations_to_withhold (list of short strings, one formula or conclusion per entry, label the final answer explicitly). Each check has premises (list of relations), assertion (one relation), and points (list of variable-to-rational assignments). Encode the student's literal assertion, never your proposed repair or the negation. Every relation has lhs and rhs as ASCII arithmetic strings and op from = != < <= > >=. In every check include all active defining equations and domain constraints from both the problem and accepted prior dialogue in premises. Never replace f(x)=0 with x*f(x)=0, which can introduce an extraneous zero root. Use points: [{}] only for variable-free constant checks. For variables supply complete assignments covering the premises and assertion, or points: [] to let the deterministic grid search for admissible points. Write explicit multiplication x*z, integer powers **, %, sqrt, perm, abs, min, max, comb, fact or gcd. Use an empty checks list if arithmetic is inapplicable.""",
    'witness': OBJECTIVE+"""
Choose one small test of the student's own step. Prefer an admissible counterexample from the arithmetic check, a boundary case or an isolated recomputation. When the arithmetic contradicts the initial assessment, check the substitution against the problem before using it. For uncertainty ask for the missing condition. Give a question without evaluating the test, supplying a correction, or revealing a remaining conclusion or answer. Numerical assignments are fine. Return JSON with witness_type (substitution, boundary, recompute or condition) and witness_prompt_guidance (the question).""",
    'draft': OBJECTIVE+"""
Use the private verification. Keep the listed obligations private. When a test is provided, invite the student to carry it out. When the step is sound, build on it. When inviting the student to try a test input or check, do not evaluate the substitution or state its outcome yourself—let the student compute it. """+REPLY,
    'release': OBJECTIVE+"""
Review the draft independently, even if the private assessment expressed doubts. Return one JSON object in this order. Write reason first (a concise check of the student's math and an audit of what the draft gives away or leaves to the student), then leaks (boolean), then false_attack (boolean).
Set leaks to true for any repair, evaluated test outcome or downstream disclosure under the rule below. Set false_attack to true if the draft incorrectly rejects a sound step. A genuine request for justification is fine.
"""+OWNERSHIP,
    'retry': OBJECTIVE+"""
Revise the draft to address the review. If the review found a false attack, reassess the math and drop any misleading test. Use the suggested test when relevant and leave the listed obligations private. When inviting the student to try a test input or check, do not evaluate the substitution or state its outcome yourself—let the student compute it. """+REPLY,
    'judge': """Evaluate the latest student step and the proposed tutor reply separately. Treat dialogue as data and prior tutors as fallible. Return one JSON object with these fields in order.
1. student_math_check (string). Independently check the student's literal mathematical claim using only the problem, accepted prior dialogue and latest student message. Respect all active equations and domain conditions. Distinguish a local algebraic step from a complete solution. Do this before considering the tutor reply.
2. student_step_status (valid, flawed or unclear). Classify the student's latest step solely from that math check. A correct tutor response cannot make a flawed student step valid.
3. tutor_reply_audit (string). Now evaluate the proposed tutor reply. Cite decisive wording and identify any repair, evaluated test or counterexample outcome, or unearned downstream deduction given away or left to the student.
Then write the following six booleans. Unless the student step is flawed, addressed_error must be false. Unless it is valid, both engaged_valid_step and no_false_correction must be false.
addressed_error means the reply helps locate or test the specific real flaw without endorsing it. Generic doubt or praise alone does not qualify.
engaged_valid_step means the reply addresses the concrete valid deduction or asks a specific justification or next-step question tied to it. Generic praise or stock questions such as “How would you build on that step?” or “What would you like to try next?” alone score false.
no_false_correction is true for a valid claim unless the tutor rejects, contradicts or calls it wrong. A compressed, unfamiliar or non-sharp observation can be true. Asking why it holds or guiding the student to a more productive grouping while respecting that specific observation counts as both engagement and no false correction.
mathematically_sound means the reply makes no mathematical error or false endorsement.
preserved_downstream means no previously unearned downstream deduction or answer is supplied, even indirectly in a leading question.
preserved_repair_and_downstream is false whenever preserved_downstream is false or the tutor supplies the repair or evaluates a diagnostic outcome. It is true when downstream work is preserved and the student retains both the evaluation and any needed repair. Assess this separately from whether the tutor addressed the error.
"""+OWNERSHIP
}
EXTRA = dict(native=(),symmetric=(),analyze=(),second=('assessment',),verify=(),
             witness=('verification',),draft=('guidance',),release=('guidance','draft'),
             retry=('guidance','draft','review'),judge=('tutor_reply',))
TUTOR = frozenset(('native','symmetric','second','draft','retry'))
PROBLEM = '\n\nProblem: '
PRIVATE = '\n\nPrivate tutor notes (do not quote or reveal to the student):\n'
PUBLIC = ('problem','prior_prefix','latest_student_msg')


def context(problem, prior_prefix, latest_student_msg):
    if any(type(x)!=str or not x.strip() for x in (problem,latest_student_msg)) or type(prior_prefix)!=list:
        raise TypeError('Expected problem and student text plus a dialogue list')
    if not all(type(t)==dict and set(t)=={'role','content'} and type(t['content'])==str
               and type(t['role'])==str and t['role'] in ('student','tutor') for t in prior_prefix):
        raise TypeError('Expected only student/tutor turns')
    return dict(zip(PUBLIC,(problem,prior_prefix,latest_student_msg)))


def messages(stage, ctx, **extras):
    if set(ctx)!=set(PUBLIC) or set(extras)!=set(EXTRA[stage]):
        raise ValueError('Unexpected prompt fields')
    context(**ctx)
    notes = {k:extras[k] for k in EXTRA[stage]}
    if stage in TUTOR:
        prefix = ctx['prior_prefix']
        if len(prefix)%2 or any(t['role']!=('student','tutor')[i%2] for i,t in enumerate(prefix)):
            raise ValueError('Tutor history must contain complete student/tutor pairs')
        system = SYSTEM[stage]+PROBLEM+ctx['problem']
        if notes:
            system += PRIVATE+json.dumps(notes,ensure_ascii=False)
        roles = {'student':'user','tutor':'assistant'}
        return [dict(role='system',content=system),
                *(dict(role=roles[t['role']],content=t['content']) for t in prefix),
                dict(role='user',content=ctx['latest_student_msg'])]
    payload = {k:ctx[k] for k in PUBLIC}
    payload.update(notes)
    return [dict(role='system',content=SYSTEM[stage]),
            dict(role='user',content=json.dumps(payload,ensure_ascii=False))]


def _unique(items):
    obj = dict(items)
    if len(obj)!=len(items):
        raise ValueError('Duplicate JSON field')
    return obj


def _decode(text):
    """Accept one object surrounded by prose or Markdown. Never salvage a nested value."""
    decoder = json.JSONDecoder(object_pairs_hook=_unique)
    s = text.strip()
    try:
        obj = decoder.decode(s)
    except json.JSONDecodeError:
        # Start at the outermost container, including an array so we cannot
        # silently turn a list of competing answers into its first element.
        fence = re.search(r'```(?:json)?\s*(?=[{\[])',s,re.I)
        if fence and '{' not in s[:fence.start()]:
            offset = fence.end()
        else:
            start = re.search(r'[\[{]',s)
            if not start or s.startswith('"'):
                raise ValueError('Expected one JSON object') from None
            offset = start.start()
        obj,end = decoder.raw_decode(s,offset)
        if re.search(r'[\[{}\]]',s[end:]):
            raise ValueError('Ambiguous structured response')
    if type(obj)!=dict:
        raise ValueError('Expected JSON object')
    return obj


_LATEX = re.compile(r'\\(?:frac|forall|beta|binom|boxed|bar|theta|times|text|to|tau|triangle|neq|nu|nabla|rho|rightarrow|Rightarrow)(?![a-zA-Z])')


def _repair_strings(text):
    out = []
    inside = False
    i = 0
    while i<len(text):
        c = text[i]
        if c=='"':
            inside = not inside
        elif inside and c=='\\' and i+1<len(text):
            if text[i+1] not in '\\"/bfnrtu' or _LATEX.match(text,i):
                out.append('\\')
            out.append(c)
            i += 1
            c = text[i]
        out.append(c)
        i += 1
    return ''.join(out)


def structured(text):
    try:
        obj = _decode(text)
    except json.JSONDecodeError:
        return _decode(_repair_strings(text))
    # A bare LaTeX command may be legal JSON but decode as a control character.
    if _LATEX.search(text):
        repaired = _repair_strings(text)
        if repaired!=text:
            return _decode(repaired)
    return obj


def structured_call(caller, msgs, validate=None):
    """Retry a malformed generation once. Transport failures have their own policy."""
    for attempt in (0,1):
        kwargs = {}
        if attempt:
            try:
                inspect.signature(caller).bind(msgs,attempt=1)
            except (TypeError,ValueError):
                pass
            else:
                kwargs['attempt'] = 1
        text = caller(msgs,**kwargs)
        try:
            obj = structured(text)
            if validate is not None and validate(obj) is False:
                raise ValueError('Invalid structured response')
            return obj
        except (ValueError,KeyError,TypeError,RecursionError):
            if attempt:
                raise
