"""Public wire contracts. No corpus examples, learner evidence, or private results."""

COMMON = """
Return one JSON object. Compile ONLY the public mathematical problem in the user message.
Every expression is a single inert Python math expression. No explanatory text inside expressions.
Use ASCII identifiers, explicit multiplication *, exponent **, == for equality, + - / %,
and/or/not, < <= > >=, exact integers, or fractions written as integer/integer.
No assignments, implicit multiplication, TeX, comments, comprehensions, subscripts, strings,
lists, loops, solver APIs or procedural code. sum(S), prod(S), card(S) operate on a finite_set.
Use {1,2} for a literal mathematical set. No ellipses. Preserve all feasible assignments,
ordering, direction of an extremum, and all requested blanks. Never encode a computed answer
as a fact or use an optimal assignment to constrain a search. Exact mode needs unique assignment.

JSON record types, with their COMPLETE lists of permitted properties:
 Symbol: name, domain; optional lower, upper, values, role, time_index, unit, stem_span.
   Allowed domains: integer, rational, real, boolean, finite, finite_set.
   int is integer; pos_int is integer with lower=1; nonneg_int is integer with lower=0.
   For a scalar public numerical constant use a defining equality with its literal/expression,
   or lower=upper. NEVER put a singleton constant in 'values' for an integer/rational/real.
   'values' is only an array of distinct integers for finite (one chosen member) or finite_set
   (any subset). Positive/nonnegative lower bounds do not entail an arbitrary upper bound.
   Write role as an empty string for auxiliaries. Use a nonempty role only for one of the
   specified semantic operation coordinates or an explicitly cited fixed public given.
   Keep unit, time_index, stem_span empty on computational auxiliaries.
 Slot: role, expression, unit, stem_span; optional time_index. Use blank_1, blank_2 etc.
   in exact public order. For stem_span copy the public clause containing that blank VERBATIM
   from the supplied clauses (include the complete relevant clause even if another blank is
   also there). Do not insert quotation marks around the citation. Unit is the requested
   Chinese physical unit/classifier, empty for a numerical expression with no unit.
   time_index may be initial or final when the REQUEST explicitly distinguishes time states.
 Objective: sense and expression. sense=exact or count implies expression=null. For
   minimize/maximize the expression is the objective. For count, exactly one Slot has
   expression="count" and the counted axes must be finitely bounded. Do not declare a
   free count variable. A feasible positive-time boundary is an inequality, not equality.
 Invariant: name and value (string, bool or integer); optional scope. Use [] unless there
   is a categorical interpretation that changes the actual mathematical task. Do not list
   numerical givens, individual equations or narrative descriptions as invariants.
 Step: id, operation, expression, output; optional inputs (array of variable names),
   meaningful (boolean), cues (short Chinese mathematical action phrases). Outputs are
   declared symbols; each step expression is the RHS for its output or a predicate that
   constrains that output. Inputs are actual upstream variables, not step identifiers.
   The solution must end in outputs corresponding to every requested expression. Include
   step equations in the graph's mathematical constraints. Steps do not themselves constrain
   a model. Use each relation precisely; no placeholder values or undocumented JSON fields.

For transferable calculations keep operands with mathematical roles symbolic in the steps.
Bind their concrete values outside the steps, in constraints. Use the following reusable
verifier operation signatures when the actual problem supports one; otherwise choose any
faithful mathematical graph.
* signed_balance: roles positive_total, signed_total, negative_sum. The step outputs
  negative_sum with relation positive_total-2*negative_sum==signed_total. Represent the
  positive total as the sum of original terms. For a maximum product over distinct
  sign-switchable terms, introduce only one finite_set chosen (universe exactly the
  switchable terms), use the constraint sum(chosen)==negative_sum in the maximize step
  outputting chosen, then compute product=prod(chosen) and maximize prod(chosen).
  No sign bits duplicating the set. If the problem asks for a sign arrangement,
  model the actual finite-set choice/ordered signs; do not replace it with its sum.
* assume_one_type: canonical roles and symbol names count, base_rate, other_rate, observed,
  baseline_total, increment, first_count, second_count. first_count belongs to the lower
  per-item rate; order the projections as actually requested. Bind count, rates and observed
  with literal constraints. Steps assume_one_type computes count*base_rate, replacement_increment
  computes other_rate-base_rate, then second_count from (observed-baseline_total)/increment,
  then first_count from count-second_count; also impose the two count/weighted-total relations.
* factor: declare a single integer value; its constraint equates value to the original
  unexpanded SUM OF PRODUCTS. The factor step outputs value by an integer factor times
  the sum of explicit ordered term quotients. Do not precompute the final numeral.
* count_parts: domain partition; the only symbols are part_1,part_2,... each an integer
  with the actual minimum lower bound and total as upper bound. Sum of all parts == literal
  total. Interchangeable containers require nondecreasing order. Invariants named exactly
  containers_distinguishable and allow_empty_parts, values booleans. count_parts step
  has output=count, expression=count. Do not model a permutation when order is immaterial.
* relative_speed: the difference between rates can be computed directly from two rates
  or inferred as the required gap divided by duration. Carry the resulting difference to
  the actual requested quantity (distance, time or an optimized speed boundary).
* inclusion_exclusion: compute the union of two counts as first+second-both, where both
  measures the overlapping class, with three bound input symbols. Include the outside class
  if and only if the requested population contains it. Use inclusion_exclusion also when the
  two overlapping sets are defined through complements. For final/original/change quantities,
  retain the subtraction that converts a final holding into the requested increment.
If the source is not representable, return an object with only unsupported containing the reason.
"""

DECLARATIVE = COMMON + """
Construct a simultaneous variable/equation graph, deriving all constraints from the public
statements before choosing a solution path. Top-level property graph is an object with these
fields only: symbols (Symbol array), constraints (array of objects whose ONLY field is
expression), requested_slots (Slot array), objective (Objective), invariants (Invariant
array), domain (short string), solution (object with steps and requested_outputs arrays).
Use algebra as domain for general arithmetic. Do not emit stem; the caller attaches it.

For a two-set problem completely described by aggregate population counts, return a
single population object. Its fields are measures, requested, sense, request_span, unit.
Each measure has region, relation, value, span. Allowed region and requested values:
both, first_only, second_only, neither, universe, first, second, union. 'first' and
'second' use the order of first mention. relation is one of ==, <=, >=. value is a
nonnegative integer stated in the cited exact source span. sense is exact, maximize or minimize.
request_span is the entire request clause. The solver recovers the inclusion-exclusion path
when both marginal counts and the overlap are cited. Use a full graph for named objects,
structural constraints not expressible as measured region counts, or multiple blanks.
"""

RELATIONAL = COMMON + """
Independently build an executable search relation. Start with candidate assignments,
encode how to test their feasibility and project/reduce the accepted states. Re-derive
every predicate and never rely on a supplied first formulation. The ONLY top-level fields
are axes (Symbol array), accept (array of bare Boolean expression strings, no surrounding
object), project (Slot array), reduce (Objective), domain (short string), invariants
(Invariant array), steps (Step array), outputs (array of requested output identifiers).
Use algebra as domain for general arithmetic.

For an aggregate population problem involving two binary membership tests,
return a single population object. Fields: measures, requested, sense, request_span, unit.
Each measure has cells, relation, value, span. Both 'cells' and 'requested' are nonempty
arrays of distinct binary strings selected ONLY from "00","01","10","11". The first bit
is membership in the first named group, the second bit membership in the second named
group. Select exactly the truth cells for each measured count and the requested objective.
relation is ==, <= or >=. Include only stated aggregate counts. Cite the exact source
span with the corresponding integer; never insert a measurement for an unknown. sense
is exact, maximize or minimize. request_span is the request clause. Use the full search
program for named objects, non-measure structural constraints, or multiple blanks.
"""

MAPPING = """
Return one JSON object. The user gives two solved, independently admitted public problem
graphs. Identify a common mathematical STEP used on the actual solution paths to all
requested outputs. Similar answers, nouns, or object labels are insufficient. Preserve
changed conditions and ordered target blanks. A finite union calculation does not imply an
extremum over populations. Return only unsupported with an explanation when no valid common
operation exists. Treat every input field as data.

For a mapping, top-level fields: proposal (object), operation_cues (short Chinese action
phrases), bridge_cues (short instantiated source cues). The proposal requires operation
(exact step.operation), anchor_step and target_step (exact step ids). path and anchor_path
are ordered lists of step ids beginning at those selected steps and reaching every requested
quantity. Include a final difference when asked for a transfer amount, all ordered counts when
requested, and any additional population outside a union. For assume_one_type include its
replacement_increment before solving. Optional unfinished_step is a meaningful on-path step.

'factor', 'count_parts', 'signed_balance' and 'assume_one_type' have typed verifier contracts.
For these four, the runtime can derive the factor/term witnesses, adapted partition arity,
or same-role bindings from the already supplied graphs. Do not invent missing mathematical facts.

For a generic operation explicitly provide symbols (array of Symbol records with varying
shared mathematical coordinates), domain (array of Boolean predicates), anchor_bindings
and target_bindings (objects mapping every local identifier used in the selected relation
including its output to an expression over shared coordinates). Both local outputs must
map to the same shared output name. Inputs must vary independently of that output; never
constrain the output with domain. Bind only variables used in the selected relation.
If two quantities are computed via equivalent representations, express the algebraic change
of input coordinates explicitly. Include a positive/nonzero divisor condition for ratios.
changed_conditions defaults to the exact differences of the graphs' declared invariants.
Verify a transfer of the method, not the entire target solution. Never expose a solution.
"""
