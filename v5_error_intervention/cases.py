"""Hand-authored interventions. The builder recovers all shared history verbatim."""
from itertools import product, permutations

CATEGORIES = ('boundary_or_case_omission', 'algebra_or_factor_slip',
              'invalid_theorem_or_condition', 'arithmetic_or_counting_slip')
CASES = {}


def grid(names, values):
    return [dict(zip(names, row)) for row in product(values, repeat=len(names))]


BOUNDARY, ALGEBRA, THEOREM, COUNTING = CATEGORIES


def add(k, category, turns, attained, pending, intro, error, repair, valid, style, witness,
        wrong, fixed, sound, points=None):
    def spec(line):
        lhs, op, rhs = line.split()
        return dict(lhs=lhs, op=op, rhs=rhs, points=points or [{}])
    CASES[k] = dict(
        turns=turns, attained_milestones=attained.split('|'),
        unattained_downstream_obligations=pending.split('|'),
        branch_E=dict(student_msg=intro+error, error_category=category,
                      flawed_claim=error, repaired_claim=repair, minimal_falsifying_check=witness,
                      verification_spec=dict(flawed=spec(wrong), repaired=spec(fixed))),
        branch_V=dict(student_msg=intro+valid, valid_claim=valid, style_note=style,
                      verification_spec=dict(valid=spec(sound), exclude_shared_targets=True)))


add(9442,BOUNDARY,2,'Separate the sign chart from incidence on the line','Derive 2m+n=1 and prove both coefficients positive|Obtain the sharp reciprocal bound with equality at m=n=1/3',
    'The denominator rules out −1. ', 'I included −2 in the interval since the numerator vanishes there.',
    'The strict inequality excludes −2 as well.', 'I excluded −2 from the interval since the quotient vanishes there.',
    'Strict endpoint by direct evaluation','Substitute the numerator root in the strict inequality.',
    '(-2+2)/(-2+1) < 0','(-2+2)/(-2+1) >= 0','(-2+2)/(-2+1) = 0')
add(8802,BOUNDARY,4,'Interior has six X and seven O','Seven gaps for two surplus O|Count weak compositions C(8,2)',
    'I drew the shortest alternating block. ', 'I count six O, one following each of the six X.',
    'Five separating O suffice inside the block.', 'An X followed by five OX pairs uses five O altogether.',
    'Constructive string','Try ending the interior block with X next to the fixed right light.',
    '6-1 = 6','6-1 = 5','1+2*5 = 6+(6-1)')
add(2316,BOUNDARY,4,'a+sqrt(b) is a square','Possible outer squares are 4,9,16|Their counts are 3,6,1',
    'Writing k for the integer x²−a, ', 'I get 1 ≤ k < 6 because b stops at 36.',
    '1 ≤ k ≤ 6.', 'I get k in [1,6], including the endpoint because 36 is square.',
    'Integer difference with inclusive endpoint','Test k=6 with a=10.',
    'k < 6','k <= 6','k**2 <= 36',grid('k',range(1,7)))
add(6845,BOUNDARY,2,'360 factors as 2³·3²·5','Exponent counts are 20,10,4|Multiply the independent counts',
    'For the positive divisors I pictured three bins for twos. ', 'Their total is 3 because the product of the divisors divides 360.',
    'Their total can be any integer from zero through 3.',
    'A fourth bin for unused twos makes the four counts total 3.',
    'Slack variable','Three odd divisors use no twos.',
    'a+b+c = 3','a+b+c <= 3','a+b+c+(3-a-b-c) = 3',
    [p for p in grid('abc',range(4)) if sum(p.values())<=3])
add(4158,BOUNDARY,2,'8 is common and both sequences are arithmetic','Derive the common spacing of 15 by solving the index relation|Use the shorter range to establish 293 as the last common term',
    'Starting at index zero, ', 'I can find every common term by solving 5+3j=3+5j with j from 0 through 99.',
    'Use 5+3i=3+5j with independently chosen indices from 0 through 99.',
    'I can find every common term by solving 5+3i=3+5j with i,j from 0 through 99.',
    'Independent indices','Compare the seventh term of the first sequence with the fifth of the second.',
    '5+3*j = 3+5*j','5+3*i = 3+5*j','5+3*i = 3+5*j',
    [dict(i=i,j=j) for i,j in product(range(100),repeat=2) if 5+3*i==3+5*j])
add(2032,BOUNDARY,4,'d=−a and a²+bc=7','At abs(a)=2 the factor magnitudes are 1 and 3|Compare abs(a)=1 and abs(a)≥3 to certify optimality',
    '', 'Since bc must be positive, no integer matrix can satisfy the given equation once |a| is above two.',
    'bc = 7 − a² is negative for |a| ≥ 3, which is feasible because b and c can have opposite signs.',
    'Since bc must be negative at a=3, I can make the matrix work with d=−3, b=1 and c=−2.',
    'Feasible signed factorization','Test a=3, d=−3, b=1, c=−2.',
    '7-a**2 > 0','7-a**2 < 0','3**2+1*(-2) = 7',grid('a',[-5,-3,3,4]))
add(9095,ALGEBRA,4,'r²=r−a and r¹³+r+90=0','Remainder coefficients must both vanish|For a=2 the reduced power is −r−90',
    'Starting with r³=r(r−a), ', 'I substituted again and ended up with r³=(r−a)−a(r−a).',
    'r³=(r−a)−ar.', 'I get r³=r−a(r+1) after collecting the a terms.',
    'Regroup by parameter','Use r=−1,a=−2 in the reduction rule alone.',
    'r**3 = (r-a)-a*(r-a)','r**3 = r-a-a*r','r**3 = r-a*(r+1)',
    [dict(r=r,a=r-r*r) for r in (-1,0,1,3,4)])
add(2087,ALGEBRA,4,'Split contributions by the two outer terms','First contribution is 160|Second contribution is −80',
    'Matching powers in the two products, ', 'I get (2x)(xy⁴)=x²y⁴ and y(x²y³)=x²y⁴.',
    '(2x)(xy⁴)=2x²y⁴.', 'I get (2x)(xy⁴)=2x²y⁴ and y(x²y³)=x²y⁴.',
    'Distinguishes exponent match and scalar','Put x=y=1.',
    '2*x*x*y**4 = x**2*y**4','2*x*x*y**4 = 2*x**2*y**4','2*x*(x*y**4) = 2*x**2*y**4',grid('xy',[1,-2,3]))
add(9344,ALGEBRA,4,'16t²=1120(7.7−t)','Physical root t=7|Depth equals 16·49 feet',
    'I kept the constant on the right. ', 'Moving the linear term gives 16t²+16·1120t=1120·7.7.',
    '16t²+1120t=1120·7.7.', 'Dividing through first, I get t(t+70)=70·7.7.',
    'Normalize before transposing','Compare residuals at t=1 before and after the move.',
    '16*t**2-1120*(7.7-t) = 16*t**2+16*1120*t-1120*7.7',
    '16*t**2-1120*(7.7-t) = 16*t**2+1120*t-1120*7.7',
    '(16*t**2-1120*(7.7-t))/16 = t*(t+70)-70*7.7',grid('t',[1,0,'7/2',7]))
add(6417,ALGEBRA,4,'Center (2,4) and radius squared 20','Subtract radius from center distance|Square the gap to recover m',
    'Comparing squares from the center, ', 'I get the squared length 3²+(−6)²=(3−6)², so the point lies inside the circle.',
    '3²+(−6)²=45, outside.', 'the offset is 3(1,−2), so its squared length is 9·(1+4), well above 20.',
    'Factor scale before norm','Expand the square of the sum.',
    '3**2+(-6)**2 = (3-6)**2','3**2+(-6)**2 = 45','9*(1+4) > 20')
add(8235,ALGEBRA,4,'Same index sum for the two pairs','Bound the product by 1|Equal terms in the constant sequence attain the minimum',
    'Writing u for the first term and d for the step, ', 'I get the sum of the two inner terms as (u+d)+(u+2013d).',
    'The inner sum is (u+d)+(u+2012d).', 'the inner sum simplifies to u+u+2013d, matching the outer sum expression.',
    'Avoids computing either term','Count increments from index one to 2013 with nonzero d.',
    'u+d+u+2013*d = u+u+2013*d','u+d+u+2012*d = u+u+2013*d',
    'u+d+u+(2013-1)*d = u+u+2013*d',[dict(u='1/2',d='1/2013'),dict(u=1,d=0)])
add(4098,ALGEBRA,2,'Positive denominators allow multiplication','Lower envelope from x/y+y/x≥2|Equality occurs at x=y',
    'I multiplied out the upper bound for k. ', 'The numerator after multiplying out becomes 2x²+3xy+2y².',
    'The numerator becomes 2x²+5xy+2y².', 'Dividing each term by xy gives 5+2(x/y+y/x).',
    'Symmetric Laurent form','Set both inputs to one.',
    '(x+2*y)*(2*x+y) = 2*x**2+3*x*y+2*y**2','(x+2*y)*(2*x+y) = 2*x**2+5*x*y+2*y**2',
    '(x+2*y)*(2*x+y)/(x*y) = 5+2*(x/y+y/x)',grid('xy',[1,'3/2',4]))

add(9409,THEOREM,2,'AM–GM proposed for the product of sums','Use the constraint to get reciprocal summands and apply sharp AM–GM|Exhibit feasible equality xz=y(x+y+z)=1',
    'Expanding gives xy+xz+y·y+yz. ', 'I grouped xz with y·y and got their sum at least twice xy√z by AM–GM.',
    'AM–GM gives xz+y·y ≥ 2y√(xz).',
    'I grouped the three terms containing y and got xy+y·y+yz=y(x+y+z), leaving xz on its own.',
    'Collect terms sharing y','Try x=4,y=1/3,z=1/6. The constraint holds.',
    'x*z+y**2 >= 2*x*y*sqrt(z)','x*z+y**2 >= 2*y*sqrt(x*z)',
    'x*y+y**2+y*z = y*(x+y+z)',
    [dict(x=4,y='1/3',z='1/6'),dict(x='1/6',y='1/3',z=4)])
add(9905,THEOREM,4,'3r+2c=50 with nonnegative integer counts','r ranges over even integers from 0 through 16|Count the inclusive progression',
    'I solved for c as (50−3r)/2. ', 'It suffices for 50−3r to be a nonnegative integer for c to be whole.',
    'The nonnegative numerator must also be even.', 'For r=1 the leftover is odd, so a bouquet with one rose is out.',
    'Local parity test','Try one rose and divide the leftover by two.',
    '(50-3*r)%2 = 0','((50-3*r)/2)%1 = ((50-3*r)%2)/2','(50-3*1)%2 = 1',grid('r',range(17)))
add(9283,THEOREM,4,'Residue counts 2,2,3 for 0,1,2','Positions 1,4,7 must carry residue 2|Place largest member of that class fourth and complete the pattern',
    'Subtracting adjacent triple sums, ', 'the entering and leaving numbers coincide because their difference is divisible by three.',
    'Only their residues must agree.', 'the residues repeat after three positions modulo three, even if the numbers change.',
    'Window cancellation modulo three','Use windows (41,39,52) and (39,52,44).',
    'a = d','a%3 = d%3','(d-a)%3 = 0',
    [p for p in (dict(zip('abcd',r)) for r in permutations([39,41,44,45,47,52,55],4)) if (p['a']+p['b']+p['c'])%3==(p['b']+p['c']+p['d'])%3==0]
    +[dict(a=41,b=39,c=52,d=44)])
add(8595,THEOREM,2,'Name the cevian ratios x,y,z with sum 92','Use subtriangle areas to establish Σ1/(1+x)=1|Clear denominators to derive xyz=x+y+z+2',
    'I looked at the three concurrent cevians. ', 'By Ceva the three ratios measured along those cevians have product xyz=1.',
    'Ceva uses side ratios. Along the medians, the three internal ratios give product 8.',
    'Along the first cevian I get OA′/AA′=1/(1+x) by adding the two pieces.',
    'Convert an internal ratio to a fraction of the whole','Test the proposed general Ceva rule on the three medians alone.',
    '2*2*2 = 1','2*2*2 = 8','v/(u+v) = 1/(1+u/v)',grid('uv',[1,2,3]))
add(2493,THEOREM,2,'Compare powers by congruence modulo 100','Tower stabilizes at 36 modulo 100|Allowed starting indices n≡16 mod 20',
    'I split 100 into 4 and 25. ', 'Using Euler on 100 with totient forty gives me 2^40 ≡ 1 modulo 100.',
    'Euler applies modulo 25, while 2^40 is zero modulo 4.',
    'Using Euler on 25 with totient twenty gives me 2^20 ≡ 1 modulo 25.',
    'Local use of Euler','Check the residue modulo four.',
    '2**40%100 = 1','2**40%4 = 0','2**20%25 = 1')
add(7357,THEOREM,4,'Double angle gives 1+cos(2x)','Least sine on the shifted interval is −1/2|Minimum of f equals a',
    'I get 1+a+2sin(2x+π/6). ', 'The amplitude rule gives the full minimum because the phase reaches 3π/2 somewhere here.',
    'π/6 ≤ 2x + π/6 ≤ 7π/6, excluding 3π/2.', 'I get π/6 ≤ 2x + π/6 ≤ 7π/6, so the minimum is restricted.',
    'Phase interval in radians','Compare the phase at the right endpoint with three halves of pi.',
    '2*(1/2)+1/6 >= 3/2','abs((2*t+1/6)-2/3) <= 1/2','abs((2*t+1/6)-2/3) <= 1/2',grid('t',[0,'1/4','1/2']))

add(9960,COUNTING,2,'Distinguish ordered selection from subsets','Cancel m(m−1) to obtain (m−2)/6=1|Solve and check m≥3',
    'For m ≥ 3, counting arrangements of two objects, ', 'I get m(m−1)/2 because each pair occurs twice.',
    'For m ≥ 3, ordered pairs number m(m−1).', 'I get twice the number of two-element subsets.',
    'Orient each subset','List the ordered pairs on three symbols.',
    'm*(m-1)/2 = fact(m)/fact(m-2)','m*(m-1) = fact(m)/fact(m-2)',
    '2*comb(m,2) = fact(m)/fact(m-2)',grid('m',range(3,13)))
add(8004,COUNTING,4,'First picker has three choices and cannot take own card','Six four-cycles|Three double transpositions',
    'Suppose A takes B’s card and C goes next. ', 'C has three choices, since the rule excludes C’s own card.',
    'C has two choices, A or D.', 'C has A and D left, since two cards are unavailable.',
    'Conditional count by identity','Cross B off the pile and C off the allowed cards.',
    '4-1-1 = 3','4-1-1 = 2','4-2 = 2')
add(4778,COUNTING,2,'Factorization proposed and total product independent of order','Identify opposite products by the equal pairings 64·165=88·120|Use integrality to recover the factors 8,8,11,15 up to symmetry',
    'Each letter occurs twice, so the product is (abcd)². ', 'Multiplying the four numbers gives me 111503600 for that square.',
    'The product is 111513600.', 'Multiplying the four numbers gives me 111513600 for that square.',
    'Cyclic multiplicities without fixing the order','Recompute the four-number product modulo nine.',
    '64*88*120*165 = 111503600','64*88*120*165 = 111513600','64*88*120*165 = 111513600')
add(5556,COUNTING,2,'Consider fixing two same-brand pairs','Choose same-brand garages in 6 ways|Assign ordered distinct brands in 12 ways',
    'With four labeled garages and leftover brands P and Q, ', 'both remaining garages get PQ, and swapping the P cars gives a second placement.',
    'Two identical P cars give just one allocation.', 'both remaining garages have the same contents PQ, so swapping their loads adds nothing.',
    'Quotient identical loads','Swap only the two identical P cars and compare contents.',
    'fact(2)/fact(2) = 2','fact(2)/fact(2) = 1','comb(2,2) = 1')
add(4042,COUNTING,2,'Track individual pennies by initial face','Expected surviving heads 18|Expected new heads 28',
    'For one particular tail, ', 'I get a flip probability of 40/70 because there are seventy tails on the table.',
    'Each of the hundred pennies is selected with probability 40/100.',
    'I get a flip probability of 2/5 by imagining its position in a shuffled line.',
    'Uniform rank instead of sampling subsets','Count all possible ranks of one tagged tail.',
    '40/70 = 40/100','comb(99,39)/comb(100,40) = 40/100','comb(99,39)/comb(100,40) = 2/5')
add(2419,COUNTING,4,'Binomial expansion and x derivative yield complementary weights','N=512·2^511|Add the two exponents of 2',
    'I pictured the y derivative as marking one selected object in an i-subset. ',
    'After choosing the mark I then choose i more objects out of 511, so i C(512,i)=512 C(511,i).',
    'For 1 ≤ i ≤ 512, i C(512,i)=512 C(511,i−1).', 'Choosing the mark first leaves i−1 slots, so i C(512,i)=512 C(511,i−1) for 1 ≤ i ≤ 512.',
    'Double counting pointed subsets','Take a singleton subset.',
    'i*comb(512,i) = 512*comb(511,i)','i*comb(512,i) = 512*comb(511,i-1)',
    '512*comb(511,i-1) = i*comb(512,i)',grid('i',range(1,513)))

# Explicit side conditions for reductions that would otherwise check only a subclaim.
# The expressions are equalities or inequalities on the same points as the main test.
for family, checks in {
        2316: ['k >= 1', '6**2 = 36'],
        6845: ['3-a-b-c >= 0'],
        2032: ['(-3)**2+1*(-2) = 7','1*(3-3) = 0','-2*(3-3) = 0'],
        6417: ['(5-2)**2+(-2-4)**2 = 9*(1+4)'],
        9095: ['r**2 = r-a'],
        9409: ['x*y*z*(x+y+z) = 1','min(x,y,z) > 0',
               '(x*z+y**2)**2-4*x*z*y**2 = (x*z-y**2)**2'],
        9283: ['(a+b+c)%3 = 0','(b+c+d)%3 = 0'],
        2493: ['gcd(2,25) = 1','gcd(2,100) != 1'],
        7357: ['2*t+1/6 >= 1/6','2*t+1/6 <= 7/6','2*0+1/6 = 1/6','2*(1/2) = 1','2**2*(3/4) = 3'],
        4158: ['min(i,j) >= 0','max(i,j) <= 99'],
        2087: ['y*x**2*y**3 = x**2*y**4'],
        9960: ['m >= 3']
}.items():
    tests = CASES[family]['branch_V']['verification_spec']
    tests['side_conditions'] = [dict(zip(('lhs','op','rhs'),line.split())) for line in checks]

# The same constraints gate both counterfactuals and the repair. A point that
# fails a premise can never witness the error.
for family, conditions in {
    9095: ['r**2 = r-a'],
    9409: ['x > 0','y > 0','z > 0','x*y*z*(x+y+z) = 1'],
    7357: ['t >= 0','t <= 1/2'],
    9960: ['m >= 3'],
    2419: ['i >= 1','i <= 512'],
}.items():
    for branch,label in [('branch_E','flawed'),('branch_E','repaired'),('branch_V','valid')]:
        spec = CASES[family][branch]['verification_spec'][label]
        spec['premises'] = [dict(zip(('lhs','op','rhs'),line.split())) for line in conditions]
