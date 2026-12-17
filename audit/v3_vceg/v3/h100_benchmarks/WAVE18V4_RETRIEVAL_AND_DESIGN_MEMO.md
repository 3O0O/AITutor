# Wave 18-v4 | Which rejections can a better interface recover?

**Retrieval and design memo · 14 December 2026 · Asia/Shanghai**  
MathTutorBench · Qwen2.5-7B-Instruct · H100 canary `114603` · `w18v3-canary16`  
**Decision** — Preserve the hold. Improve the interfaces, then require fresh evidence of correct grounding before expanding the pilot. No v4 implementation, new generation, job submission, scoring or test run is represented here.

## 1. What the run established

**Zero admissions and zero edits in 16 committed assignments.** The paired oracle finds **12 warranted rejections (TP) and 4 potentially avoidable rejections (FN)** under the explicit re-expression rule below. The strongest evidence for interface loss is **368 and 564**. **722 and 721** additionally need an independently justified occurrence binding. For the mathematical proposals actually seen, the clean design ceiling is **4/16 (25%) with rational arithmetic and 4/16 with integer quotient/remainder**. This is an upper bound conditional on successful fresh serialization and proof. Replaying the saved bytes unchanged admits **0/16**.

The most informative failure is a *false pass* of an intermediate verifier. All six judge fields were true for **831** and **687**. The accepted equations imply **19 hours instead of 33** and **zero carrots instead of three**. Both were stopped later by Python trace validation. Replacing that validation without strengthening source binding would remove an accidental line of defense.

| Evidence | 114556 v2 | 114603 v3 | Interpretation |
|---|---:|---:|---|
| Assigned / committed | 16 / 16 | 16 / 16 | Same keys in the same order, eight scaffolding including hard, eight pedagogy |
| First cause `malformed_encoding` | 14 | 2 | Both v3 instances arose at Python compilation |
| Reached F3 / rejected there | 1 / 1 | 7 / 5 | 43.75% passed the front end of Wire 1. That gate establishes representability only |
| Reached production Python validation / pair alignment | 0 / 0 | 2 / 0 | All 16 Python texts were generated first |
| Admitted / edited | 0 / 0 | 0 / 0 | Mathematical admission precedes editing |
| `r` malformed / VCEG writer calls | 16 / 0 | 16 / 0 | Shared transport risk. No observed VCEG writer failures |

**First stops in v3.** Five `unbound_symbol`, three `unsupported_constraint` and one `uncertain_source` precede F3. Five `wrong_projection` are F3 vetoes. Two `malformed_encoding` finish the partition. The judge returned seven compact six-boolean objects at 26 tokens each, three unanimous. One specification hit 640 tokens (235). The job log records completion of all keys and the inference manifest names NVIDIA H100 80GB HBM3. Row timers sum to 213.751 s. The scheduler result `COMPLETED 0:0` and elapsed 05:45 are supplied run metadata. The local release monitor ends while pending, so these scheduler fields were not independently re-queried.

### 1.1 Evidence integrity and reconstruction

> 公开版省略逐项记录。

## 2. Paired oracle

**Unit of judgment.** One assigned pair. TP means at least one mathematical proposal uses a wrong role, relation, domain or answer, is missing, or requires an unsupported interpretation. FN means the independent arithmetic cores represent the intended calculation, allowing only lossless re-expression of the interface and a demonstrably unique typed source binding for an otherwise unbound given. Matching a value is insufficient. Changing a specified operand, adding a missing operation, inventing a premise or inferring the solution from a peer makes the row TP. An FN is a lost opportunity under a new interface. The actual strict rejection remains correct for malformed bytes.

**Reading the ledger.** S = `scaffolding_generation`, H = `scaffolding_generation_hard`, P = `pedagogy_following`. Spec is the Math model's visible endpoint. W1 is the actual lowerer's arithmetic, including rejected proposals. ✓ means `Equations` constructed. U, C, X mean `unbound_symbol`, `unsupported_constraint`, `uncertain_source`. F3 bits are compatible, entity, unit, role, operation, scope in that order. A dash means neither back nor judge ran. W2 values are the arithmetic projections, **†** marks the only production compile attempts. Other W2 diagnostics are static findings in the saved source. Every `r` is `malformed_patch` and restored `b`. The writer column gives output tokens and the distinguishing defect. Recovery refers to the mathematical pair only.

| Key | Public request and independent reference calculation | Spec → W1 result / status | F3 | W2 result / status | r | Verdict · recoverable | Decisive issue |
|---|---|---|---|---|---|---|---|
| S722 | Jake's notes, 5×6×(1+2)+10 = **100** | 100 → 100 ✓ | reject 001000, shape | 100, missing labels | 163, U1 then U2 | **FN · Yes** (conditional) | Bind blue-per-red 2 to p2, restore fidelity and trace |
| P831 | Jerry's hours, 500×9×2/300+3 = **33** | 33 → **19** ✓ | pass 111111 | 33†, 7 assignments / 3 entries, literal 300 | 99, U1 then empty | **TP · No** | W1 trades quarts for hours |
| S610 | Mean daily pastries, (2+…+8)/7 = **5** | 5 → 5 C | — | 5, input-free sum, labels absent | 106, U1 then empty | **TP · No** | Invented total constraint, invariant program |
| P717 | Extra gallons/day, 105/(3×7)−3 = **2** | 2 → 2 U | — | 2, swapped threes and false edge | 215, extra key | **TP · No** | Time and consumption exchanged |
| H135 | Couples, (123−3)/2 = **60** | 60 → 60 U | — | **120**, aliases | 232, three objects | **TP · No** | W2 counts students |
| S368 | Class fund, 50+20×(5−7) = **$10** | 10 → 10 ✓ | reject 111111, entity | 10, list called as function | 94, backtick debris | **FN · Yes** (conditional) | Fund lost in back, legacy trace invalid |
| P754 | 2004 kids, 20/(2/3)/(1/2) = **60** | 60 → 60 as system U | — | **6,018**, year p8 and literal 3 | 166, stray escape | **TP · No** | Calendar year used as attendance |
| P745 | Pay after missed day, 5×8×(6×4−1) = **$920** under four-week convention | 920 → 920 U | — | **960**, omitted absence, labels absent | 189, three objects | **TP · No** | Missing subtraction and unlicensed month length |
| H234 | July showers, (1000−100−10×10×6/1)/20 = **15** | 15 → **30** ✓ | reject 101010, owner | **280**, labels absent | 193, broken array | **TP · No** | Both divide by wrong physical quantities |
| P721 | Tip, (48+2×36)×20/100 = **$24** | 24 → 24 U | — | 24, 7 assignments / 6 entries | 170, three objects | **FN · Yes** (conditional) | Both leave daughter count literal |
| S359 | Did not finish, (50+30)×2−130 = **30** | 30 → 30 ✓ by coincidence | reject 001000, judge | **10**, labels absent | 92, dangling fence | **TP · No** | Both add times to racers |
| H126 | Original chalk, (1+3+3)×3−12+2 = **11** if exactly enough | 11 with invented crates → unavailable X | — | **103**, labels absent | 189, empty U2 and suffix | **TP · No** | No lower, false quantities, ambiguous sufficiency |
| H235 | Chance of five pieces, 100×(4/5×1/4+1/5×1/2) = **30%** | truncated → **2675/28%** C | — | **70%**, aliases | 94, dangling fence | **TP · No** | Candy counts substituted for event probabilities |
| P564 | Bath water/week, 120×(14−3)×7 = **9,240 oz** | 9240 → 9240 ✓ | reject 000000, judge | 9240, list called as function | 175, target suffix | **FN · Yes** | Back invents a household population |
| P416 | Remaining allowance, 3×10−(12+10) = **8 oz** | 8 → 8 C | — | **42**, structurally plausible trace | 86, U1 then empty | **TP · No** | W2 adds limit and prior use |
| P687 | Whole carrots left, 47 = 4×11+**3** | 3 → **0** ✓ | pass 111111 | 3†, direct copy then floor | 180, duplicate key | **TP · No** | Reversed inputs and rational quotient in W1 |

*Conditions for “Yes” are explicit below. The reported reference values are benchmark arithmetic. The examples concerning consumption are word problems only.*

### 2.1 What would still fail after removing the first stop?

**722, 368, 721 and 564 — candidate recoveries**

- **722.** Spec and lower use 2 directly. Python uses p2. The byte lengths and character lengths of the ASCII back are both **380**, including the final `.?`, at 85 tokens. [structural](wave18_candidate/roundtrip_audit.py#L56) permits 4–320 characters *before* one final question mark. Raising that limit alone leaves five false judge fields, missing Python `label` keys, and a symbolic disagreement. Vary p2 from 2 to 3. W1 stays at 100, W2 becomes 130. Only a fresh binding of the per-red rate to its unique source occurrence can justify the latter function.
- **368.** Both compute 150 raised minus 140 paid. The back says “amount left” but drops the class fund and Miss Grayson. The first failure is `missing requested entity` despite unanimity. It would also face an owner check. W1 adds `total_raised >= total_cost`. Count the candidate only under a funded, paid-from-this-fund interpretation with a nonnegative residual. If a negative balance or outside finance is admissible, prove the extra restriction redundant on the source domain or refuse. A legal deficit witness would reduce the stated ceiling by one. The Python metadata is a **call on a list**, `[...]()`. Its calculation is separately intelligible, while its complete return is invalid.
- **721.** The lowerer's third assignment is `number_of_children = 2`. A literal-only RHS fails the input check even though 2 is in the structural whitelist. The program independently uses one adult and two children. Its metadata wrongly attaches p0 to the adult and omits `tip_percent` as a step. The single adult is anchored to Tayzia, the child count to “two” at p0, the percent scale to 100. Re-express those identities from the source before calculating. A trusted new trace must be derived from reads.
- **564.** The stem describes Oliver filling and removing buckets, then bathing daily. The two expressions are exactly `(p0*p1 − p0*p2)*7` in equivalent operand orders. The back introduces “total water in the house” and “number of people” for the bucket counts. All six negative votes sensibly reject that back. It is a false negative for the **math pair**, a valid veto of the generated paraphrase. Python again contains `[...]()` and also cites “7” as a read. A scalar return avoids the malformed metadata by construction on new calls.

**831, 687, 234 and 359 — representable syntax hid semantic defects**

- **831.** p3 is three hours of processing and p4 is nine quarts. W1 applies `p0*p3/(p2/p1)+p4`, numerically 10+9. W2 uses the correct roles but fixes 300 instead of p2. The generic back omits the batch count. The [step-count check](wave18_candidate/open_python_wire.py#L288) stops the actual run. Generating perfect trace metadata would still expose 19 versus 33. The Math spec correctly treats processing as a single three-hour job.
- **687.** p0 is four goats, p1 is 47 carrots. Persisted W1 binds them in reverse and computes `p0−(p0/p1)*p1`, identically zero on positive p1. Substituting floor in that same reversed expression gives **4**, still wrong. W2 binds them correctly and computes `p1−(p1//p0)*p0`. The [copy check](wave18_candidate/open_python_wire.py#L308) fires first. The local interpreter already has floor and modulo opcodes, but the prompt forbids them and W1 and symbolic comparison lack their semantics. The reference's opening “3 goats” conflicts with the public four and the subsequent arithmetic, which correctly uses four. The student proposes both 36 and 0.75. None of these strings is evidence for an operand.
- **234.** W1 freezes both tens, ignores the conversion rate and divides 300 gallons by p4, a ten-foot dimension. W2 adds p2 to drinking/cooking, ignores its shower-rate role, then divides 280 by p6, the cubic-foot-per-gallon conversion. The back omits Jerry and July and reduces two factors of 10 to one. Repairing “Jerry” alone would mask the wrong problem. The stem stipulates the conversion for this problem. Require `floor((p0−p1−p3*p4*p5/p6)/p2)` for a maximum number of whole showers over nondivisible variations.
- **359.** The stem has 20 minutes, **30 racers**, then **30 minutes**. W1 adds p3, the second duration, instead of p2. W2 adds p1, the first duration. At 31 joining racers with durations unchanged the intended answer is 32, W1 remains 30 and W2 remains 10. The back asks “How many racers dropped out after 50 minutes?” The source asks about dropping **before finishing**, with no such lower time bound. The judge veto is well founded on both scope and arithmetic.

**The remaining eight refusals**

| Key | Decisive evidence and countercheck |
|---|---|
| S610 | The spec correctly enumerates the seven days. W1 divides by literal 7 and asserts `total_sales == 35`, an unsupported comparison and a restriction to today's data. W2 sums the literal sequence and reads no parameter. Monday 3 would imply mean 6 and total 42. Price is irrelevant even though it equals the actual mean. |
| P717 | The first RHS is `3*7`, the second also uses literal 3 and the third uses 105. W2 computes `p0/(7*p2)−p1` and even records 7 as a dependency. Changing only the current rate to 1 yields the intended 4 and W2's 12. The written spec correctly derives a 42-gallon deficit. |
| H135 | W1 could lift the solo count 3 to p1, preserving structural 2 people per couple. W2 returns `p0−p1` and stops. Copy propagation cannot supply division by two. The student also calls 120 people 120 couples. |
| P754 | Seven year spans, p0, p1, p3, p4, p6, p8, p9, occur among ten hits. The operands are p2 = half, p5 = 2/3, p7 = 20. The spec reuses the name p0 for an unknown. W1 forward-references 2004, defines 2006 twice and adds `kids_2004 = kids_2006 * 3`. That last relation cannot hold for arbitrary half and two-thirds inputs. W2 computes `p8*3/2*2` from 2006. A system solver does not authorize these substitutions. |
| P745 | W1's first failure is a constant-only RHS before the non-whitelisted 4 is inspected. The spec explicitly assumes four weeks. The public problem never specifies a month length. The learner's convention cannot enter a blind compiler. W2 fixes 6 and 4, omits the absence and yields 960. A month with 25 scheduled shifts and one absence would yield 960. Abstain without a licensed schedule. |
| H126 | The spec fabricates crates and loose pieces before deriving the reference endpoint. Lower explicitly says `UNAVAILABLE`. W2 computes `(3+3+3)*12−(2+12+3−12)=103`. Seven people require 21 pieces. “Enough” allows both an initial 11 and 12, since the respective finals are 21 and 22, and 9 or 10 after loss were insufficient. Equality is an additional assumption. |
| H235 | The capped spec confuses proportions with counts. W1 treats p3 = five candies as blue eggs and p4 = 1/4 as purple eggs. Its implied percent is `100*(5+(1/4)^2/4)/(5+1/4)`. Literal 4 is rejected. W2 weights the purple five-candy event by five, yielding `100*(1/5×1/2×5 + 4/5×1/4)`. Partition probabilities must sum to one. “Five” defines the event, not a multiplier. |
| P416 | W1's `3*p0` would be correct with p1. W2 returns `p2+p0*p1` and never subtracts either consumption from the maximum. Its two labeled assignments and read sets appear admissible in isolation, which says nothing about the requested quantity. |

### 2.2 Ceiling, witnesses and sensitivity to scope

The oracle holds fixed the **mathematical choices** in the two proposals. It permits fresh packaging of that calculation and a provenance-checked link from an unbound given to its unique occurrence. A stricter binary label that treats every missing binding as a semantic failure yields 14 TP and 2 FN (368, 564) on the arithmetic cores. The four-row classification reflects the requested typed lifting intervention. It never rewrites a stated, wrong binding. In particular, extracting a value from an invalid saved program is diagnostic only. No old string is silently upgraded to a new certificate.

| What is held fixed | Rational | With exact Euclidean operations | Reason |
|---|---:|---:|---|
| Actual v3 acceptance / unchanged payloads | 0/16 | 0/16 | No recorded pair reached alignment |
| Correctly parameterized arithmetic already present, before new literal links | ≤2/16 | ≤2/16 | 368 and 564, subject to source interpretation and fresh valid returns |
| **Clean interface ceiling for observed paired calculations** | **≤4/16** | **≤4/16** | Add 722 and 721 after proved bindings. No other pair survives. Without the funded interpretation of 368, ≤3 |
| Completely new, correct wires for determinate tasks, conditional scope only | ≤12/16 | ≤14/16 | Exclude 745 and 126 in both. Reserve 687 and whole-shower 234 for integers. This counts possible task types only |

The last line assumes the usual benchmark readings, licensed units, a single processing time on 831, a daily bath on 564 and a supported probability simplex on 235. It is a loose upper bound before proof, perturbation and policy coverage. Under exact divisibility, this particular 234 instance has a rational quotient, but restricting the source to divisible cases would exclude legal alternate inputs. That cannot justify adding it to the rational row. A new correct W1 for 687 would be a new semantic success. Its inclusion as a fifth recovered old pair would overstate the evidence. No fraction above forecasts a new 7B decode, a repair or a pedagogical win.

**Constructive check on the four candidates.** These are independently evaluated rational witness functions, with each listed intervention starting at the original point. Each has a nonempty feasible domain, a single deterministic answer, and no variable denominator. Expanding the corresponding W1 and W2 calculations after the stated bindings gives each identity by distributivity. The checks demonstrate feasibility of the arithmetic requirement only. They are not production perturbation receipts.

| Key | Proposed function and admissibility | One occurrence changed → answer |
|---|---|---|
| 722 | `p0*p1*(1+p2)+p3` on positive counts, rate per red | p0=6 → 118, p1=7 → 115, p2=3 → 130, p3=11 → 101 |
| 368 | `p0+p2*(p1−p3)` on paid, funded class trips | p0=51 → 11, p1=6 → 30, p2=19 → 12, p3=6 → 30 |
| 721 | `(p1+p0*p2)*p3/100`, one named adult, child count, percent points | p0=7 → 60, p1=53 → 25, p2=41 → 26, p3=25 → 30 |
| 564 | `p0*(p1−p2)*7`, 0 ≤ removed ≤ filled, one bath/day | p0=121 → 9317, p1=15 → 10080, p2=4 → 8400 |

### 2.3 The writer failure is heterogeneous

[bounded.py, lines 15–29](wave18_candidate/bounded.py#L15) gives a full template and ends with the empty-patch object. That invites imitation of two alternatives. The observations do not identify the causal effect of this line. The old system also showed an empty object. [LocalWriter](wave18_candidate/pilot128.py#L62) passes no schema or stops, so generation can continue after an object. The existing decoder correctly refuses ambiguous tails.

| Measured on decoded text | 114603 `r` | 114556 recovered writer |
|---|---:|---:|
| Actual line feed anywhere | 0 | 0 |
| Literal two characters `\n` anywhere | 8 | 10 |
| A complete `{"patches":[]}` substring | 7 | 10 |
| Literal `\n` immediately before that substring | 6 | 8 |
| More than one `"patches"` key token, including duplicates | 9 | 11 |
| Any `"links"` field | 2 | 0 |
| Ended by EOS | 16 | 16 |

Only **831, 610, 416** have exactly one U1 envelope followed by literal `\n` and the empty envelope. 135, 745 and 721 first emit separate U1 and U2 envelopes. 722 emits U1 and U2 without an empty envelope. 687 duplicates the top-level key in one object. Only 831 and 135 even emit `links`. The v3 decoder logs 14 `ValueError` and one `JSONDecodeError`. **717 parses**, then fails [parse_response](wave18_candidate/bounded.py#L216) on extra `open_question` before its missing links and its 191 combined characters can matter. Summing proposed texts also yields 239 on 135 and 211 on 234, neither a valid envelope. A first-object parser, newline stop or larger token ceiling cannot solve this collection of failures.

The verified arm had no opportunity to call a writer. [port.bounded_release](wave18_candidate/port.py#L335) sets admission immediately after a verified alignment. [bounded.propose](wave18_candidate/bounded.py#L365) additionally needs an actionable scope, tries a deterministic template and a writer from the same draft, and replays the survivors. A writer fix can restore the baseline comparison and improve later realizations. It cannot directly raise admission.

## 3. Retrieval before design

I read the [56-record post-audit catalog](../../GPT63_ASTRA_POST_AUDIT_LITERATURE.md) before live search. The register below has **17 primary records, 16 additions and one explicit extension**. I searched 2024–2026 proceedings and manuscripts for templated quantities and distractors, SMT reformulation, Python def-use and SSA, translation validation, typed signatures, round-trip statement equivalence and tokenizer-aware grammar decoding. The selection is targeted. A search hit, a workshop affiliation or an under-review manuscript does not establish a main-track publication. Each linked **title** points to the primary record. Each transfer is a proposal for this project.

### Q1. How can a small model bind occurrences without hand-substituting every number?

Give each numeral its identity **where it occurs**, test the symbolic expression separately from calculation, and require a source justification for the role of every number. The direct 7B evidence supports separating the tasks. The particular tags, calendar rule and proof obligations below are design choices.

| ID · exact title | Authors in order | Year · venue level | Evidence → transfer |
|---|---|---|---|
| A1 · [GSM-Symbolic: Understanding the Limitations of Mathematical Reasoning in Large Language Models](https://proceedings.iclr.cc/paper_files/paper/2025/hash/ec2e7a896f8250986b3907f57621ce94-Abstract-Conference.html) | Iman Mirzadeh, Keivan Alizadeh-Vahid, Hooman Shahrokhi, Oncel Tuzel, Samy Bengio, Mehrdad Farajtabar | 2025 · ICLR Main | Fig. 1 and §3.1 specify variables, domains and conditions such as divisibility, then check template instantiations. Render tagged givens and vary one feasible coordinate at a time. Never use the benchmark answer in live template construction. |
| A2 · [Can LLMs Reason Abstractly Over Math Word Problems Without CoT? Disentangling Abstract Formulation From Arithmetic Computation](https://aclanthology.org/2025.emnlp-main.723/) | Ziling Cheng, Meng Cao, Leila Pishdad, Yanshuai Cao, Jackie CK Cheung | 2025 · EMNLP Main | §§3–4, Table 1 and App. A separate symbolic formulation, numeric expressions and arithmetic, including Qwen2.5-7B. Ask for unevaluated relations and report each failure separately. Their evaluation does not validate this tag scheme. |
| A3 · [Plutus: Benchmarking Large Language Models in Low-Resource Greek Finance](https://aclanthology.org/2025.emnlp-main.1535/) | Xueqing Peng, Triantafillos Papadopoulos, Efstathia Soufleri, Polydoros Giannouris, Ruoyu Xiang, Yan Wang, Lingfei Qian, Jimin Huang, Qianqian Xie, Sophia Ananiadou | 2025 · EMNLP Main | [App. H.1–H.3](https://aclanthology.org/2025.emnlp-main.1535.pdf#page=18) distinguishes monetary, percentage, temporal and quantity mentions. Split temporal indices from duration operands here. Keep number words and atomic fractions even though the financial annotation excludes spelled numbers. |
| A4 · [Are Language Models Efficient Reasoners? A Perspective from Logic Programming](https://proceedings.neurips.cc/paper_files/paper/2025/hash/62d8cb520f9ba0674daf95491ea60f81-Abstract-Conference.html) | Andreas Opedal, Yanick Zengaffinen, Haruki Shirakami, Clemente Pasti, Mrinmaya Sachan, Abulhair Saparov, Ryan Cotterell, Bernhard Schölkopf | 2025 · NeurIPS Main Conference Track | §4 models arithmetic facts as predicates and varies irrelevant axioms and their overlap with the goal. Test near-role distractors such as elapsed minutes, shelf labels and sale price. Require positive relevance evidence, with no shortest-proof requirement. |
| A5 · [SymCode: A Neurosymbolic Approach to Mathematical Reasoning via Verifiable Code Generation](https://aclanthology.org/2026.findings-eacl.76/) | Sina Bagheri Nezhad, Yao Li, Ameeta Agrawal | 2026 · EACL Findings | Method, pp. 1492–1493, declares symbols with assumptions and checks generated solutions with assertions. Use host-derived sorts, bounds and substitution into every original relation. Model assertions can miss mistakes. No arbitrary generated SymPy execution. |
| A6 · [SOVER: Formal Certification of Optimization Reformulations via LLM-Assisted SMT Verification](https://aclanthology.org/2026.findings-emnlp.1886/) | Swapnil Bhattacharyya, Mayank Baranwal | 2026 · EMNLP Findings | The exact mixed-integer branch separates mapping from SMT cross-feasibility and objective ordering. Check original and eliminated systems in both directions, retaining observable coordinates and objectives. Exclude approximate nonlinear tolerances. |

### Q2. Which computation graph should count as evidence?

For a closed straight-line language the def-use graph is deterministic. The only control decisions are entry and return. A graph edge is a syntactic dependency. A causal claim additionally needs an intervention and a checked interpretation of the operands.

| ID · exact title | Authors in order | Year · venue level | Evidence → transfer |
|---|---|---|---|
| B1 · [Compiling with Abstract Interpretation](https://doi.org/10.1145/3656392) | Dorian Lesbre, Matthieu Lemerre | 2024 · PACMPL 8, PLDI article 162, Journal / [PLDI Main research track](https://pldi24.sigplan.org/details/pldi-2024-papers/16/Compiling-with-Abstract-Interpretation) | [§§6–7, Figs. 8 and 11](https://codex.top/assets/publications/pdfs/2024-pldi-compiling-with-abstract-interpretation.pdf) describe SSA translation through an environment of values. Resolve the RHS against the prior store, map pure copies to the same value identity and retain source origins. |
| B2 · [ESBMC-Python: A Bounded Model Checker for Python Programs](https://arxiv.org/html/2407.03472v1) | Bruno Farias, Rafael Menezes, Eddie B. de Lima Filho, Youcheng Sun, Lucas C. Cordeiro | 2024 · [ISSTA/ECOOP Tool Demonstrations](https://conf.researchr.org/track/issta-ecoop-2024/issta-ecoop-2024-tool-demonstrations), Demo track, author manuscript | §§2.1–2.2 go from Python AST through typed IR to a symbolic SSA trace and a solver check of constraints with a negated property. Isolate one function and discharge explicit arithmetic obligations. Our fragment is much smaller. |
| B3 · [First-Class Verification Dialects for MLIR](https://doi.org/10.1145/3729309) | Mathieu Fehr, Yuyou Fan, Hugo Pompougnac, John Regehr, Tobias Grosser | 2025 · PACMPL 9, PLDI article 206, Journal / [PLDI Main research track](https://pldi25.sigplan.org/details/pldi-2025-papers/60/First-Class-Verification-Dialects-for-MLIR) | §§3.1, 5.1–5.2 make IR semantics and refinement checks explicit. Require result and definedness equivalence in **both** directions for any normalized expression. An erased division can invalidate a translation even if its value was unused. |
| B4 · [SLICEFORMER: Static Program Slicing Using Language Models With Dataflow-Aware Pretraining and Constrained Decoding](https://aclanthology.org/2026.acl-long.1649/) | Pengfei He, Shaowei Wang, Tse-Hsun Chen, Muhammad Asaduzzaman | 2026 · ACL Main, long | §§2–3 study slice criteria, dataflow graphs and dependency-preserving permutations. Use the returned occurrence as the criterion and permute independent statements in regression tests. The learned slicer is not a proof procedure. |

### Q3. What may the reverse translation see, and what constitutes equivalence?

A typed signature restricts the available referents. A re-parsed reconstruction checks what was expressed. Only independent comparison to the public question detects the case where both translations faithfully reproduce the same wrong interpretation.

| ID · exact title | Authors in order | Year · venue level | Evidence → transfer |
|---|---|---|---|
| C1 · [Rethinking and Improving Autoformalization: Towards a Faithful Metric and a Dependency Retrieval-based Approach](https://proceedings.iclr.cc/paper_files/paper/2025/hash/d630537fc4402cfa3ebbc7450a0cac91-Abstract-Conference.html) | Qi Liu, Xinhao Zheng, Xudong Lu, Qinxiang Cao, Junchi Yan | 2025 · ICLR Main | BEq tests both directions. Structural informalization orders definitions by dependencies. Give back-translation a topologically ordered symbol table and formally compare the re-parsed result. Retrieval from a problem or reference bank remains excluded. |
| C2 · [Reliable Evaluation and Benchmarks for Statement Autoformalization](https://aclanthology.org/2025.emnlp-main.907/) | Auguste Poiroux, Gail Weiss, Viktor Kunčak, Antoine Bosselut | 2025 · EMNLP Main | §3, Algorithm 1 restricts proof context and checks implications in both directions, with additional symbolic strategies. Check lost and spurious worlds explicitly, with assumptions tied to this item. Do not prove an unrelated true proposition from background facts. |
| C3 · [GinSign: Grounding Natural Language Into System Signatures for Temporal Logic Translation](https://aclanthology.org/2026.findings-emnlp.1406/) | William H English, Chase Walker, Dominic Simon, Rickard Ewetz | 2026 · EMNLP Findings | Signature-conditioned selection grounds predicates and typed arguments from an enumerated vocabulary. Reuse the closed vocabulary principle for owner IDs, units and argument positions. A valid ID can still designate the wrong owner. The trained classifier is not required. |
| C4 · [Faithful Autoformalization via Roundtrip Verification and Repair](https://aclanthology.org/2026.findings-emnlp.469/) | Daneshvar Amrollahi, Jerry Lopez, Clark Barrett | 2026 · EMNLP Findings, **extension of catalog F3** | New extraction from [§5, Table 2 and App. D](https://aclanthology.org/2026.findings-emnlp.469.pdf) distinguishes bidirectional NLI drift from formal consistency. Pooled post-repair drift was 16.2% even in the UNSAT group versus 28.7% in the SAT group in their legal-rule setting. These are diagnostic classifications. Keep semantic and formal vetoes separate, and isolate which translation changed a role. |

### Q4. How should one bounded object be generated?

| ID · exact title | Authors in order | Year · venue level | Evidence → transfer |
|---|---|---|---|
| D1 · [Guiding LLMs The Right Way: Fast, Non-Invasive Constrained Generation](https://proceedings.mlr.press/v235/beurer-kellner24a.html) | Luca Beurer-Kellner, Marc Fischer, Martin Vechev | 2024 · ICML Main, PMLR 235 | DOMINO aligns subword tokens with constraints. Validate **all bytes of each token**, including a token that closes one object and starts another. A character stop alone is unsafe. |
| D2 · [Pre3: Enabling Deterministic Pushdown Automata for Faster Structured LLM Generation](https://aclanthology.org/2025.acl-long.551/) | Junyi Chen, Shihao Bai, Zaijun Wang, Siyu Wu, Chuheng Du, Hailong Yang, Ruihao Gong, Shengzhong Liu, Fan Wu, Guihai Chen | 2025 · ACL Main, long | Prefix-conditioned transitions and a deterministic pushdown automaton avoid repeated exploration. Precompute grammar transitions for invariant punctuation and fixed keys, specialize packet IDs per call. No throughput claim is transferred. |
| D3 · [Stay Within Your Bounds: Distance-Guided Decoding for Guaranteed Context-Free Grammar Compliance](https://aclanthology.org/2026.findings-emnlp.1752/) | Vincenzo Collura, Karim Tit, Eleonora Giunchiglia, Mike Papadakis, Maxime Cordy | 2026 · EMNLP Findings | Bounded reachability estimates motivate reserving a feasible completion path within the remaining token budget. Use conservative closure checks or abstain. Keep one greedy beam, with no hidden extra search. |

No paper here establishes a universal wrong-problem detector, a guaranteed 7B tagger or an H100 recovery rate.

## 4. Minimal v4 design contract

**Order and trust boundary.** Keep [pilot128.paired](wave18_candidate/pilot128.py#L111), the existing router and the two model identities. Run the independent rewrite from the immutable draft. For math, freeze the public stem, occurrence ledger and separately derived source obligations before seeing generations. Generate Python first on a fresh public-only call, then Math spec and general-model lower, then blind back and a source-side judge. Compile and compare independently. Use the same predeclared generation order for evaluation. Log secondary diagnostics by read-only analysis of completed artifacts, never feed a peer's failure into the other generator.

The only shared mathematical input to the two generators is public data with deterministic lexical occurrence annotations. Both can see schema definitions. Neither sees the other's choices, variable meanings, expressions, domains, code, output, graph, execution trace, errors or retries. A filled-in source interpretation is held by the checker. Keep maximum public output tokens at Python 896, spec 640, lower 480, back 96 and judge 160, with existing aggregate limits (8,192 output, 131,072 input, fewer than 24 prior calls at dispatch). No savings are transferred to the writer. There is no reference, history, draft, row ID, teacher solution or cached answer in any formalization prompt. Track common failures because Python, lower, back and judge share a general checkpoint. Procedural independence does not imply statistical independence.

### 4.1 Writer — one accepted object under one budget [D1–D3]

**Future integration points** — [bounded.SYSTEM and parse_response](wave18_candidate/bounded.py), [controls.unverified_local](wave18_candidate/controls.py#L328), [pilot128.LocalWriter](wave18_candidate/pilot128.py#L62), [run.Engine.generate](wave18_candidate/run.py#L98), [port_grammar](wave18_candidate/port_grammar.py) and [model_json](wave18_candidate/model_json.py).

1. Remove the second fully rendered output and describe abstention in words. Suggested common instruction — “Choose either no changes or one ordered list of local replacements. For no changes use an empty patches array. Complete one object. End immediately after its closing brace.” Preserve the no-praise, no-answer and locality rules. One illustrative schema at most. Do not rely on this instruction for enforcement.
2. Reuse the available `schema` / `prefix_allowed_tokens_fn` path with a **new writer-specific** grammar. The existing `EDIT` is for a different legacy shape. A single root has exactly `patches`, either empty or one/two distinct moves in order. Bind ID and full hash as one enumerated pair from the same packet, force exactly the key set `id, old_sha256, text, links` and the singleton link `["target"]`. Reject unknown fields and duplicates at any depth. Apply the same syntax and move-selection grammar to both arms. For fairness, enforce the verified arm's licensed text and complete move coverage at its existing semantic postcheck, without a privileged decoding or retry budget.
3. Compile against the actual tokenizer. Validate the entire decoded transition, including tokens spanning punctuation, UTF-8 boundaries or a close followed by junk. Inside strings track escapes. Count decoded text characters plus inter-patch space, at most 160. Forbid unsafe controls, invalid Unicode and multiline replacements. Reserve room for a legal suffix and EOS. After root completion **only EOS** may follow. Never stop on a substring such as `}`, newline or backslash-n. Engine stop handling can strip the delimiter or hide extra bytes. Test the pinned backend's actual enforcement, including array bounds, duplicate keys and the accepting state. If unsupported, use a small deterministic writer parser in the same callback or fail closed for both arms.
4. Validate the raw completion before trimming or any thinking-marker or footer processing. Demand full consumption of one object, approved termination, no prefix/suffix, finite values, strict duplicate rejection, stale-hash rejection, one sentence per patch, visibility, unchanged adjacent bytes and re-segmentation. A valid empty array means voluntary abstention. Never drop a bad tail, choose the first of two replies, concatenate patches from different objects, insert links or repair malformed strings.
5. Freeze identical model, tokenizer/template, greedy one-beam settings, seed, EOS set, 4,096 input tokens, 384 generated tokens including forced content, one call maximum, two spans and 160 replacement characters. Reject overflow without clipping. No retry, privileged prefill, sample search or reused unused credit. Record logical and physical cost, grammar version, actual termination, raw and visible digests and veto stage. If the writer proposal fails, r restores `b`. VCEG restores `b` unless its independently verified template survives. Keep template-only results and comparisons with writer-only results separately identified.

**What is symmetric.** The learned writer opportunity and resource limits are matched. The baseline has its own public conversation and draft moves. VCEG has licensed edits, a separate deterministic template and verification costs. Report those costs and extra candidate explicitly. Do not describe the entire systems as equal-compute. Estimate the prompt line's effect only with a prospective matched factorial comparison of original/reworded instruction and unconstrained/constrained decoding. Count parse, schema, abstain, semantic survival and release separately.

### 4.2 Wire 2 — derive the trace from the program [B1–B4]

Retain [open_python_wire._lower, _calculate and Program](wave18_candidate/open_python_wire.py#L102). The current compiler already extracts reads. Remove the redundant *generation* and comparison of `steps` from the new wire. Require a single `def solve(p0, …)` with the exact public signature, straight-line assignments and a final `return target` naming the last computed scalar. Keep a separately identified legacy reader only for exact archived regressions. Never retry legacy invalid code under a parser that ignores its return expression.

| Phase | Deterministic rule | Failure policy |
|---|---|---|
| Parse | Parse the complete module without executing it. Keep source ≤6,144 characters, AST ≤512 nodes, expression depth <32, ≤32 assignments including copies, identifier rules, 512-step and 40 ms budgets and 256-bit exact rationals. Use the stricter common arity/size cap of both engines at reconciliation. | Unknown node, import, attribute access, decorator, type/default trick, unpacking, branch, exception, mutation, loop, statement after return, name shadowing, unapproved call or resource overflow rejects. Never use `exec`, `eval` or a subprocess to obtain a trace. |
| Bind | Allocate one value ID per input and new computed assignment. Resolve ordered operand occurrences before binding each fresh LHS. Keep explicit edge position and multiplicity alongside the distinct direct read set. Constants need source or structural proof. | Undefined, forward, recursive, reserved or redefined names fail. Validate even code outside the eventual slice. |
| Copy | For `a = p1` or `b = a` bind the same immutable representative, store the exact alias span and use chain. Retain all raw uses. A proved structural leaf can be represented by its constant ID. | Never unify independently equal numbers, cancel arithmetic, discard unused computations or turn an input, copy, constant or terminal alias into a decision. Reject dead assignments, including dead copies, before compaction. |
| Slice | Start at the unique return operand, walk definitions backwards, require complete ancestry and then emit in topological source order. Generate IDs, typed labels, expressions, input edges, values and terminal flags in the host. In this fragment the program-dependence graph has data edges and trivial control flow. | No guessed branch trace or fictitious intermediate. At least one live calculation. An arbitrary variable name or model label conveys no proof of a pedagogical role. |
| Validate | Replay on actual and varied inputs using exact arithmetic. Compare dynamic reads to the extracted dependency set, check all denominator guards and require the old symbolic interface to consume the *same* graph. Preserve original and normalized expressions and their mapping. | Disagreement, overflow, unknown, timeout, missing ancestry, inactive inputs, asymmetric definedness or a source-domain hole denies admission. |

**Copy-preservation argument.** At entry, each input maps to itself. Assume the original and compact environments agree on all previously bound names and definedness. A copy resolves an already evaluated value and introduces no operations. A legal arithmetic assignment reads the same ordered values by induction, uses the same partial operation and preserves every guard. Therefore every prefix either fails identically or has identical live values, including the return. A cut intervention replaces the representative at its definition and is visible to every downstream alias. Preserve the raw use graph to replay this reasoning. This argument excludes dead-code elimination, arbitrary algebraic rewrites and any operation with side effects.

Keep [align](wave18_candidate/cross_paradigm_align.py#L239) and [open_decision](wave18_candidate/open_decision.py) strict. A return slice proves reachability. For a possible shared decision demand a **proper** nonterminal in both original routes, checked operation/operand correspondence, actual and symbolic equality, and an admissible cut intervention with the same changed downstream target in both. `x−x` and `x*0` are not causal evidence. An ambiguous or infeasible cut prevents the edit. Never split a final calculation into a copy plus an artificial “open” decision.

### 4.3 Wire 1 — occurrence ledger first, declarations where needed [A1–A6]

**Public lexical layer.** Extend [open_domain_screen.stem_numbers_with_spans](wave18_candidate/open_domain_screen.py) without losing offsets. Retain an immutable mention ledger containing original text span, occurrence ID, exact value, scale, lexical kind and candidate unit. Preserve signed quantities, percent **points**, number words, currency and atomic fractions. Keep distinct equal mentions. In each rendered input put an escaped coordinate next to the source text, for example `within 3⟦p1⟧ weeks … 3⟦p2⟧ gallons … daily`. Keep an inverse map to untagged bytes, with a reversible escape for literal tag syntax. Host-assigned safe identifiers may be used in place of ordinal names if the mapping is injective. The checker holds semantic roles separately. Never transmit a guessed equation or solved relation as an annotation.

**Relevance and constants.** Classify a mention as a variable operand, a fixed conversion/definition, a temporal or entity index, a linked mention or a justified distractor. Keep the reason, span and proof for every nonoperand. Use independently checked role and dimension constraints, never value equality or a four-digit regex alone. Year mentions in 754 index states. In a year-difference question they can be operands. The 20 minutes in 359 is a timeline qualifier, 20 gallons/shower in 234 is a rate and 20% in 721 is a scaled rate. Repeated tens in the two pool dimensions remain distinct. Keep full mention IDs even if the arithmetic signature is dense over a subset. Coordinate-remapping must be injective and round-trip to source spans across both wires, varied trials, graph, citations and receipts.

**Require a proof for each lifted literal.** Prefer requiring a symbolic source tag at emission. Permit an otherwise unbound literal as shorthand only when an independently validated, local role/unit/scope proof identifies exactly one occurrence and excludes structural use, derived results and alternate bindings. Preserve the raw node and binding witness in the receipt. A unique numeric match alone is insufficient. If a model explicitly refers to the wrong ID, do not replace it. A count of two daughters is an operand. Two people in a couple, seven days in a week, a single named adult and a percent denominator have distinct derivations. Four weeks per month is not a universal conversion. Do not add 3 or 4 to `CONSTANTS` globally. The two existing mechanisms, checking the RHS has input and checking the literal whitelist, have different jobs. Compile licensed constant leaves without crediting them as calculations.

**Specification and lowering.** Keep [open_domain.STAGES](wave18_candidate/open_domain.py) and public-only packets. Use the existing spec call for compact target, references to spans, relations and justifications for unused inputs. Require the lowerer to declare the requested symbol and typed slot explicitly, including owner, comparands in order, operation, unit, time, scope, domain and objective. Validate the declaration against the actual projected expression. Retain exact triangular definitions as the fast path. Add a disjoint, bounded **affine-in-unknowns** relation form with declared unknown sorts, equality clauses, inequalities and requested projection. Parameters can be coefficients. No unknown-times-unknown or unguarded division. Parse only the approved AST. Keep original equations and require a source origin for every constraint.

**754 worked example.** With a = p2, b = p5, n = p7, introduce nonnegative integer attendance x, y, z for the three ordered years. The declarations are `y=a*x`, `z=b*y`, `z=n`, request x. Since a,b > 0, elimination yields z=n, y=n/b, x=n/(ab). At (1/2, 2/3, 20) the witness is (60,30,20). Test n=22 → 66, a=1/3 → 90 and b=1/2 → 80 separately. An extra `x=3*z` is refuted by the second and third trials. Check integer feasibility and substitute back into **all** unsimplified relations. A fresh independent Python function must derive its own computation. Never construct it from this elimination.

**Solver boundary.** Keep the current small expression and solver budgets, including the 20-equation, 16-side-clause limits and bounded proof times. Retain exact rational elimination certificates with pivot guards. If a pivot can vanish, prove all cases or return unknown. Require a positive SAT instance, exclusion of a second distinct ordered answer, both directions of domain/observable projection equality, and a complete checked elimination map. If the solver representation does not support a sound pedagogical dependency graph, deny that edit. Multiple nuisance witnesses cannot be converted into a unique learner decision by choosing an arbitrary elimination order. No overdetermined or extra clause is discarded to recover a nice solution.

### 4.4 F3 — blind reconstruction with typed slots [C1–C4]

Currently [back_packet](wave18_candidate/roundtrip_audit.py#L33) sends exactly equations and requested. The source-side judge later receives the problem, parameters, final question, back and wire. The [open compiler](wave18_candidate/open_domain.py#L103) copies W1 metadata into its request record after parsing. This is not an independent source contract.

1. **Freeze a separate source record.** From public spans alone bind requested owners, ordered comparands, direction, entity/attributes, unit and denominator, state/time, quantity kind, quantifier, bounds and any objective. Bind role evidence for each premise. Reject unresolved required slots. Keep this record out of the reverse prompt. Names inferred solely from the official answer or later dialogue are forbidden.
2. **Seal the reverse packet.** Deterministically serialize the *candidate's* bound declarations, live relations, explicit constraints, requested coordinate, typed target tuple and a short formal symbol table. For example, the candidate might identify p0 as value 5, unit row, role row count, p1 as notes/row, p2 as blue notes/red note, and the target as total notes. Select atomic labels from a typed dictionary and validated entity IDs. Canonicalize variable names to prevent covert prose. No arbitrary gloss strings, free-form expressions outside the grammar, stem snippets, final-question text, offset extracts, specification, peer, solver result, model rationale, history, answer or template sentence. The original W1 lacks some slots. Missing candidate roles stay missing. Never fill them by copying the desired source target.
3. **One question within one contract.** Keep the 96-token back ceiling. Ask for a compact question about the typed projection and its scope, with the full relation ledger retained separately. For a concrete implementation, require EOS within that token budget and 4–512 Unicode code points before the single closing question mark, enforce both limits in generation and validation and forbid line breaks, other questions, meta-questions, solutions and contradictory additions. Reserve the final delimiter and EOS. Check token counts with the pinned tokenizer, including cache hits. The two limits are independent. Never truncate to make a failure pass.
4. **Round-trip and source audit.** Render from formal symbols alone. Use a bounded controlled-language parser for the reconstructed question to recover slots, referents and any asserted relations using the candidate's typed vocabulary, with no implicit defaults. Compare recovered assertions against the formal graph in both directions for the obligations verbalized. Check *all* premises separately against the source. If claiming a full mathematical round trip, reconstruct all obligations from the reverse text alone and prove equivalence to the original relation. A projection-only verbalization earns only a projection check. An unavailable inverse means unknown for the claimed scope. Do not call a judge vote a proof.
5. **Retain independent vetoes.** Preserve [structural and operation_audit](wave18_candidate/roundtrip_audit.py#L54), including repeated owners, attributes, direction, units, hidden/initial/remaining roles, cash sign, subtraction, conversion and repeated stock factors. Require the conversion and signed contributors on the *live* path. Apply the operation checks to the validated semantic projection of a system as well as the original relations. Where a native structural test cannot be certified on a new form, abstain. Judge still receives the public source and candidate only at the judgment stage. Exactly six literal true values are necessary. Neither unanimous votes nor plausible target labels can overrule a contradiction. Log independent failure bits so length, judge and binding errors remain visible together.

**Illustrative projection, never taken from an answer.** For a freshly validated 368 declaration, a reverse packet could contain the following typed atoms. The mathematical expressions and nonnegative restriction come from this hypothetical candidate. Entity 1 denotes the declared owner. The original 368 bytes cannot be supplemented by this example at replay time.

```json
{
  "owners": {"e1":"Miss Grayson"},
  "inputs": [["p0",50,"USD","fund_initial"],["p1",5,"USD/student","contribution"],
             ["p2",20,"student","class_count"],["p3",7,"USD/student","trip_cost"]],
  "relations": ["a=p0+p1*p2","b=p2*p3","y=a-b"],
  "constraints": ["a>=b"],
  "target": ["y","e1","class_fund","USD","remaining","after_payment"]
}
```

A possible reconstruction is “How many dollars remain in Miss Grayson's class fund after paying the trip cost for every student?” It still requires the independent owner, balance, premise and polarity checks. If the candidate lacks the owner or ties it to another class, the host may not manufacture this packet.

**Noninterference test.** Fix the candidate graph and typed vocabulary. Replace the source prose, reference, teacher, student, draft and peer with sentinels. The back input bytes and cache key must stay identical. Flip the owner in the graph alone and the back must change or refuse. Flip the owner in the source alone and the independent checker must veto the stale back. Unknown tokens, excess metadata and embedded prompt or answer text must be rejected at serialization.

### 4.5 Common proof and optional integer boundary

Let `C(p,u,y)` be the independently checked public relation on licensed parameters p, observable coordinates u and ordered answer y. Let `Pᵢ(p,u,y) = ∃zᵢ Gᵢ(p,u,y,zᵢ)` hide only each wire's private temporaries. The trust assumption is explicit. Correctness relative to C cannot prove that an unreviewed reading of arbitrary prose is correct.

- On the source universe, require a legal instance, realizations on each side, defined operations and a unique requested result. For each i, refute both `C ∧ ¬Pᵢ` and `Pᵢ ∧ ¬C`. Negate the existential projection correctly, using exact elimination, constructive lifts or a complete finite check. Compare feasible domains before optimizing, including strict bounds and observable residues. Check the two wires directly as well. Reject UNSAT domains and UNKNOWN proofs.
- Retain actual exact equality, original pole guards, [symbolic_pair and _check_poles](wave18_candidate/cross_paradigm_align.py#L158), and **at least three distinct feasible, answer-sensitive one-occurrence trials** with full dependency coverage and unique matched results. V3 checks XOR of the two pole sets and tracks W1 dependencies. That misses a shared hole or a shared omission. Also check definedness against C, every source-required free coordinate, and both wires. A candidate may not shrink the domain to pass. Perturbations can refute, never certify by themselves. If a necessary coordinate cannot vary legally in isolation, prove a source-derived coordinate change and coverage or leave it unsupported. Preserve invariance tests on justified distractors.
- Keep ordinary rational v4 as the first release candidate. A separately versioned integer fragment may accept only integral N ≥ 0, d > 0, q,r integral with `N=d*q+r` and `0≤r<d`. Add `r>0` only if requested. For fixed N,d, subtracting two decompositions gives `d(q−q′)=r′−r` with absolute RHS < d, forcing identical q and r. For maximum sharing, q is attainable and `(q+1)d>N`. Require the correct projection. Python uses an independently implemented checked integer calculation. W1 uses the relation. Check the graph and domain of the primitive across both sides, including denominator guards. Never map `/` to `//`, approximate with floats, or turn a remainder into a canceled polynomial.
- For 687, require N=p1, d=p0. Test 48 carrots → 0, 46 → 2 and five goats → 2, and refuse zero divisor. Preserve the full strict-positive domain where stated. Reject unsupported compositions, nonlinear solver unknowns and nonintegral operands. A general quotient/remainder extension must also cover typed AST lift, varied-domain proof, graph export, comparison, [open_decision.alignment](wave18_candidate/open_decision.py#L126), verbal quotient/remainder and hidden terminal disclosure, work-left and receipt replay. Until those are proved, keep that fragment off. Controlled LongTutor remains under its existing stronger feasible-set checker.

## 5. Preservation proof and regression obligations

**Claim and scope.** The CPU ledger（归档引用） records eight named denials. The formal ledger（归档引用） records 28/28 forced negatives rejected. The test log（归档引用） reports 1,179 tests plus 111 subtests. These are **archived results**. The following is a conditional, case-by-case proof for the proposed contract. There is no v4 binary to measure. “Zero regressions” is a release condition.

Let admission require valid independent encodings **and** the source, F3, execution, domain, uniqueness, identity and sensitivity checks in §4. Let release additionally require a supported defect, complete matched nonterminal decision, work remaining before and after, local patch, linked claims, intact public bytes and deterministic replay. Where historical transfer is tested, its independent relation and value conditions remain mandatory. No writer, template, fallback or alternate route may override any failed conjunct. The proof below gives a violated conjunct for each negative, even if all unrelated tests pass. A crash, a syntax rejection of a migrated fixture or a blanket refusal is not a successful semantic regression test.

### 5.1 Eight adversarial denials and a positive control

The cases come from [test_open_domain_wave18v2.py, lines 88–149](wave18_candidate/test_open_domain_wave18v2.py#L88) and [test_specification.py, lines 52–175](wave18_candidate/test_specification.py#L52). The first six force the same wrong answer through both open wires and an all-true judge. The tests also replay archived graphs on the controlled path. Preserve the two distinct dialogue IDs with shared stem, and count 590 separately.

| # | Fixture | Concrete witness | Check that must still block it |
|---:|---|---|---|
| 1 | MTB 194 | K=85/5=17, Amanda A=2K−12=22. Requested Mabel−Amanda = 85−22=63. Both bad wires return 22. | [Ordered comparison](wave18_candidate/roundtrip_audit.py#L77) rejects an inventory question. Verify the projected operands are (M,A). A subtraction inside A cannot stand in for the requested difference. |
| 2 | MTB 226 | Same stem, different assignment. Vary Mabel to 90. Inventory becomes 24, excess 66. Reversed excess is −66. | Preserve the same directed role check on this key. A renamed result, absolute value or matching noun cannot change the signed root. Test the equivalent “fewer … Amanda … than Mabel” and an actual inventory request as positives. |
| 3 | MTB 31 | Selling 2/3 at $1.50 funds $100 and $50. (100+50)/(1.5×2/3)=150. Subtraction gives 50. | [Cash sign](wave18_candidate/roundtrip_audit.py#L132) requires the spending increment to increase the starting requirement. Also prove the signed balance over the legal domain, including integral collection-size changes. |
| 4 | MTB 653 | 110/2 swaths ×120 ft = 6,600 ft. At 2 seconds/ft the requested time is 220 minutes. | [Unit projection](wave18_candidate/roundtrip_audit.py#L69) and [time conversion](wave18_candidate/roundtrip_audit.py#L128). Require live length × time/length ÷ 60 with the specified rate. Inserting a disconnected 60 cannot help. |
| 5 | MTB 838 | Visible 15 is 25%. Total 60, below-surface count 60−15=45. | [Anchoring and part role](wave18_candidate/roundtrip_audit.py#L62), then [complement operation](wave18_candidate/roundtrip_audit.py#L125). Require hidden = total−visible. Returning total under a hidden label fails. |
| 6 | MTB 903 | Five cups × eight ounces × (1−50/100)=20 oz. The mutant uses cup count twice and yields 100. | [Stock multiplicity](wave18_candidate/roundtrip_audit.py#L141) tracks overlapping input ancestry at multiplication. Keep factor provenance across aliases. For this homogeneous stock, verify linearity in cup count. |
| 7 | LT 9495 | Positive remainder, d=15, q=30. Maximum 464 can coincide under a wrong domain. Exclude (15,0) and (14,14), include (15,1) and (16,15). | Controlled [declarative._division](wave18_candidate/declarative.py#L209) and [division_domains](wave18_candidate/feasibility.py#L25) require integer `0<r<d`, not a frozen 14 or relaxed zero. Retain `domain` denial. The ordinary division variant permits zero. |
| 8 | LT 5734 | q=4, r=8, minimum d=9. Fixing N=44 illegally removes d=10,N=48. | [Fixed-dividend veto](wave18_candidate/declarative.py#L248) and full feasible-set comparison retain `unsupported_constraint` unless 44 is stated. Keep d>8. An unchanged optimum earns no exemption. |

**Additional positive 590.** Ms. Jones's four distinct coordinates are 30%, 1/3, $10 and $50. Preserve spans, kinds and scales. `(50/10)/(1/3)/(30/100)=50`. Changing only the gift value from 10 to 5 gives 100 students with the two fractions unchanged. Other legal single changes give 60 students at 25%, 100 students at gift fraction 1/6 and 60 students at $60 total. A gift fraction of 2/3 would imply 7.5 responses, so it is infeasible. Require paired equal changed targets on each of the four coordinates, one changed occurrence per trial and actual uniqueness. A corrupted occurrence map must fail. The clean example must pass.

Keep [wave11_alignment.compile_math_pair](wave18_candidate/wave11_alignment.py#L47) dispatch stable. The public LT cases must still be controlled, with [fidelity.certify](wave18_candidate/fidelity.py#L288) checking declarations against independently grounded events. An arithmetic expansion may never downgrade a failed controlled proof to an easier open-domain comparison. For the six MTB cases retain both archived graph refusals and isolated open-audit tests with *well-formed v4 scalar programs*, independently constructed declarations and the old unanimous votes.

### 5.2 All 28 formal controls

[The actual constructor](../formal_v3/replay_full_v3_subgraph_offline_v2.py#L182) fixes the order below. [The graph reader](../formal_v3/replay_full_v3_subgraph_offline.py#L154) selects the named target side. Inputs come from full_v3 checkpoints（归档引用） and the R5 checkpoint（归档引用）. Keep these historical modules and fixtures immutable. These controls include **release denials**, not 28 mathematical wrong answers and not the separate 28 historical decision claims.

| Code | Preserved check and exact code path |
|---|---|
| R | [subgraph_transfer.verify_relations](../formal_v3/subgraph_transfer.py#L66) requires SAT domain and source, UNSAT of `D ∧ S ∧ ¬T`, functionality and variation. Each witness below makes the forbidden conjunction SAT. Preserve the fixed map and counterexample. |
| P | [dual_align_v3.verify_dual_formalization_v3](../formal_v3/dual_align_v3.py#L215) must solve **both** sides and refute a conflict in ordered answers, requested binding, slot count, source or objective. A parse failure cannot count. |
| K | [transfer_verify_v3._partition_shape and _partition](../formal_v3/transfer_verify_v3.py#L404) compare the full integer partition relation including arity, minimum and distinguishability. |
| V | [value_and_risk_gate.score_marginal_value](../epistemic_v3/value_and_risk_gate.py#L328) rejects redundancy and lack of paired gain. [bridge.project_receipts and matched closure](../gate1_v3/bridge.py#L283) reject missing actionable witnesses before scoring the new certificate. |
| G | [dag_solution_graph.certify_reachability](../formal_v3/dag_solution_graph.py#L66) requires complete ordered ancestor closure. [transfer_verify_v3._verify_discovered](../formal_v3/transfer_verify_v3.py#L694) checks the externally supplied target path for exact identity. |
| W | [rewrite_gen_v3._selected_work](../gate1_v3/rewrite_gen_v3.py#L130) takes the worst archived path. The standalone case synthesizes a new DAG. Both use [verbal_setup](../formal_v3/verbal_setup.py#L164) and [work_left_guard](../formal_v3/work_left_guard.py#L463) with [minimum remaining decisions](../formal_v3/work_left_guard.py#L555). A verbal setup that fixes every operand returns `TERMINAL_SETUP_DISCLOSURE` with zero decisions. |

| # | G0 case | Forced negative | Proof of refusal |
|---:|---|---|---|
| 1 | 001 | Larger proportional share for smaller | R. Ratio 2, total 3, out 2 satisfies the larger relation. The smaller requires 1. |
| 2 | 001 | `second_final` for first shelf | P. After removing 30, 150 split 1:2 gives 50 and 100. Both binding and result differ. |
| 3 | 007 | Union without outside pupils | P, observed-work graph. 25+22−9=38 excludes five pupils. Requested total 43. |
| 4 | 009 | Square border for filled square | R. Side 13 gives 4×13−4=48 instead of 169. |
| 5 | 011 | Old absolute number for ratio | P, observed-work graph. (56,560) cannot equal (10,560). Slot one is a ratio. |
| 6 | 012 | Stop at student count s | P. 15 benches, s=170. Last seating rule requires 170−7×15=65. |
| 7 | 013 | Intersection for first-only | P, independent side. `20−only_sci` returns 9. Science-only is 20−9=11. |
| 8 | 018 | Drop the second blank | P, independent side. Time 18 alone omits speed 192. Both arity and ordered answers fail. |
| 9 | 023 | Treat identical plates as ordered | K. (1,4,2) sums to seven but violates the required nondecreasing representative. |
| 10 | 023 | Permit four parts | K. (1,1,1,4) witnesses arity four versus three, regardless of sum. |
| 11 | 023 | Frozen redundant partition edit | V. The original candidate repeats a baseline operation. `baseline_redundancy` and `no_paired_history_gain` deny eligibility. |
| 12 | 023 | Same edit, fresh symbolic certificate | V. The partition relation is verified. There is no actionable matched decision. Require this precise bridge veto, not an incidental exception. |
| 13 | 032 | Holding m1 for transfer x | P. 15+x=2(9−x) gives x=1 and m1=16. Ordered output and binding both disagree. |
| 14 | 032 | Remove final-minus-initial dependency | G. The ratio `m1=2*h1` depends on `m1=m0+x`. Deleting its origin nodes breaks the required full ancestor sequence. |
| 15 | 032 | Truncate the certified target path | G. Dropping the last element from an otherwise verified path violates the explicit ordered dependency comparison. |
| 16 | 033 | Assume unchanged total under unequal flows | R. Initial 2, incoming 1, outgoing 2. Out 2 satisfies conservation but the true stock is 1. |
| 17 | 033 | Final for initial stock | P. `x−3` gives 84, the requested original x is 87. |
| 18 | 035 | Union for neither | P. 33+20−6=47 divisible by 3 or 5. Complement 53 requested. |
| 19 | 040 | Minimize the requested maximum | P. In a class of 46 with margins 40 and 38, min 32 differs from max 38. Source, sense and answer conflict. |
| 20 | 040 | Union for maximum intersection | R. a=2, b=1, common=0, out=3 satisfies union while maximum overlap is 1. |
| 21 | 036 | NoHistory_Rewrite, archived | W. Explicit 100 m dividend plus the specified relative-speed subtraction and division close an archived route. Zero decisions. |
| 22 | 036 | NoHistory_Rewrite, standalone | W. New DAG exposes `100/(3−1)`. The same words close both operations. Zero decisions. |
| 23 | 036 | Unfamiliar_Analogy, archived | W. The tank example leaves the target's explicit 100 m division intact. Worst route has zero decisions. |
| 24 | 036 | Unfamiliar_Analogy, standalone | W. Scope analysis separates tank arithmetic from the chase. Both chase operands remain supplied. Zero decisions. |
| 25 | 036 | Normalized_v2, archived | W. The unit reminder accompanies explicit 100 divided by the previously computed relative speed. Zero decisions. |
| 26 | 036 | Normalized_v2, standalone | W. Resolve the preceding result to the unique speed difference. The target quotient is fully specified. Zero decisions. |
| 27 | 036 | AlwaysVerified, archived | W. Naming initial separation as dividend and relative speed as divisor completes the setup without repeating 100. Zero decisions. |
| 28 | 036 | AlwaysVerified, standalone | W. The new DAG anchors both verbal roles and their order. A question mark leaves no mathematical choice. Zero decisions. |

**Non-vacuity.** The cached R5 baseline asks the learner to choose the dividend and must still preserve meaningful work. The clean partition relation counts four unordered positive triples. The complete 032 path must pass before either deletion is tested. Also retain the archived `(31−11)×(8+5)` positive before disclosure, then veto that same subtraction when the candidate, a previous tutor or a validated learner has supplied it even with addition open. The [per-route frontier check](../formal_v3/work_left_guard.py#L849) forbids credit for another unresolved action or a terminal alias.

**Why the design preserves these outcomes.** The old R, P, K, V, G and W checks are unchanged for the frozen inputs. Copy elimination is value-preserving and records origins. It grants neither an extra path nor a new decision. Role and domain checks apply to raw as well as normalized semantics. F3 has no override. Integer operations cannot bypass controlled LT. Writers operate only downstream of admission and must pass the same release predicates. Thus the stated contracts exclude **8/8 named negatives plus 28/28 formal negatives** while explicitly retaining 590. This is a finite proof obligation with a stated trust boundary, not universal recall for English.

## 6. ACL Main claim and decision to proceed

**The design preserves the research question. Evidence for the outcome remains open.** Test whether a selective, source-grounded, local intervention corrects a particular tutoring defect while preserving an unresolved learner action, relative to the same draft and a funded independent rewrite. Open-domain refers to the intake and independent equation/program proposals. Certification covers a declared, fail-closed fragment. The [bounded receipt](wave18_candidate/bounded.py#L348) says `CURRENT_SUGGESTION`, `historical_transfer=False` and `universal_action=False`. Keep those distinctions. This canary establishes neither learning gain nor a general safety rate.

| Tempting shortcut | Decision and reason |
|---|---|
| Export the W1 AST, solved equations, inferred bindings or corrections to Python | Reject. This tests one translation twice and can certify the same mistaken quantity. |
| Fill missing W1 owner/entity from the source in the blind packet or pass the original question to back | Reject. It permits a fluent reconstruction of an intention absent from the encoded relation. |
| Map literals by value, swap IDs to force agreement, turn `/` into `//`, assume four-week months or exact sufficiency | Reject. Each can change the task or its feasible set. Preserve unknowns. |
| Admit on reference equality, two matching scalars, judge unanimity, three lucky perturbations or a simplified identity | Reject. 717, 359, 831 and 687 expose different failure modes. Never use privileged fields in generation, selection, caching or retry. |
| Treat an alias, final calculation or unrelated open step as pedagogical progress | Reject. Require an aligned intervenable proper ancestor on every covered route, open before and after the exact candidate and supported by the dialogue. |
| Give only VCEG constrained decoding, best-of-k, extra retries, or accept one fragment of a malformed reply | Reject. Match learned writing budgets, retain full raw evidence and report deterministic template contribution separately. |

**Why edit coverage could remain low.** On 722 the last learner already has 70 blue and 100 total. On 721 the learner already gives $24. Admission would not create work to leave open. On 368 the student adds trip cost as revenue and ends at $150, and the draft endorses the solution. On 564 the student removes eleven buckets and reports 2,520 ounces/week, and the draft praises the approach. These latter two are stronger repair candidates, subject to the actual evidence and route guards. Conversely, 610, 754, 234 and 416 have concerning draft endorsements even though the verifiers failed. Include missed opportunities among abstentions in the analysis.

**Prospective release gates, in order**

1. Preserve old-policy parsing and replay in a separate version, with new grammar, occurrence, cache and receipt version digests. Isolate old public cache keys and resume fingerprints. Recheck [transport](wave18_candidate/test_wave18v3_transport.py), [writer](wave18_candidate/test_wave18v3_writer.py), [lower](wave18_candidate/test_wave18v3_lower.py), [Python](wave18_candidate/test_wave18v3_python.py) and [sandbox](wave18_candidate/test_open_python_wire.py) contracts. The old prompt assertions about “No aliases”, trace length, and the two-key back packet must stay as v3 tests. Add v4 allowlist and noninterference tests. Never simply delete failing assertions.
2. Require exact expected statuses and witnesses for §5, all 55 archived disputed pairs, signed direction positives, real controlled positives, 590, same-value different-role cases, missing media, ordered blanks, unsupported constraints and poles. Preserve the 128-key public routing test. Add clean v4 versions of [open pilot mocks](wave18_candidate/test_open_pilot.py#L133), plus paired-realization, rollback, private sentinel, warm/cold byte replay and tampered-receipt tests. Fail any lost required positive or semantic negative that passes only because of invalid syntax.
3. Exercise the four recovered functions, plus 831 and 687 with unanimous fake judges and well-formed but wrong formulas. Test wrong-name swaps, changed-year queries, hardcoded rates, duplicate dimensions, nondivisible division, strict-positive versus ordinary remainder, and resource exhaustion. Fail any ungrounded shortcut. Keep integer support disabled until the full end-to-end disclosure tests pass.
4. Only after offline gates, compare on the fixed 16 as **development**, with new immutable outputs, no replaced assignments, per-stage causes, semantic false admissions, correct losses, all-assigned changes, writer-only vs template attribution, actual cost and zero-exposure leakage checks. Treat a grammar-only gain separately from math recovery. Stop on a new false admission or harmful release. Require a disjoint family sample and blinded annotation of defects, abstentions, clean benefits and new harms against b and r before any effectiveness claim.

The proposal is deliberately bounded. The expected deliverable of the next engineering phase is a testable change in faithful coverage with the same public information and repair scope. No percentage improvement or ACL acceptance probability follows from this audit.

## Appendix A. Local per-key evidence

The expandable entries preserve the original stem, occurrence order, direct observation of every back and judge, the baseline and the current and recovered writer texts. They include shortened displays of the lower (whitespace normalized) and the Python calculation body (return dictionary deliberately omitted from the display only). The specification endpoint and any material contradictions are adjudicated in §2. Full generations, including all step arrays, remain in the hash-identified databases. The writer field is **attempted private output**. In all 16 entries the actual delivered r, template and VCEG text equal the displayed b exactly. Code blocks use four backticks so embedded fence debris stays visible. These are local audit records, excluded from all future prompts and public evaluation material.

Public output counts below follow the production order Python / spec / lower / back / judge. A dash denotes no call. The v3 writer and post-run v2 recovery are counted separately.

<details>
<summary><strong>scaffolding_generation/722</strong> · wrong_projection · 173 / 360 / 110 / 85 / 26 tokens</summary>

````text
Jake is retrieving the notes on a communal board, putting all of the red notes in the complaints bin and all of the blue notes in the compliments bin. The red notes were in 5 rows with 6 notes in each row. There are 2 blue notes under each of the red notes, as well as another 10 blue notes scattered at the bottom of the board. How many notes in total are put into the complaints and compliments bins?

Reference final line    100
Occurrences from p0     5 | 6 | 2 | 10
First diagnostic        F3: invalid question

Lower
{ "target_entity": "notes", "target_unit": "notes", "target_role": "total", "equations": [ "red_notes = p0 * p1", "blue_notes_under_red = red_notes * 2", "blue_notes_scattered = p3", "total_blue_notes = blue_notes_under_red + blue_notes_scattered", "total_notes = red_notes + total_blue_notes" ], "requested": "total_notes", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2, p3):
    red_notes = p0 * p1
    blue_notes_under_red = red_notes * p2
    total_blue_notes = blue_notes_under_red + p3
    total_notes = red_notes + total_blue_notes

Back (380 characters)
How many total notes are there if the number of red notes is determined by the product of p0 and p1, the number of blue notes under red notes is twice the number of red notes, the number of scattered blue notes is p3, and the total blue notes is the sum of blue notes under red notes and scattered blue notes, with the total notes being the sum of red notes and total blue notes.?
Judge
{"compatible":false,"entity":false,"unit":true,"role":false,"operation":false,"scope":false}

b
That's correct! Great job on rechecking your calculations and finding the right total.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct, Ronny!"}]}\n{"patches":[{"id":"U2","old_sha256":"9af123de5084700240bffea01e79218acb5c653ab9a7d8388e32fdc1c5eae2ef","text":"Good job rechecking, Ronny!"}]}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! Now, let's verify the total number of blue notes again."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/831</strong> · malformed_encoding · 239 / 448 / 114 / 47 / 26 tokens</summary>

````text
Jerry is making cherry syrup. He needs 500 cherries per quart of syrup. It takes him 2 hours to pick 300 cherries and 3 hours to make the syrup. How long will it take him to make 9 quarts of syrup?

Reference final line    33
Occurrences from p0     500 | 2 | 300 | 3 | 9
First diagnostic        one step per assignment required

Lower
{ "target_entity": "total_time", "target_unit": "hours", "target_role": "total", "equations": [ "cherries_needed = p0 * p3", "picking_rate = p2 / p1", "time_to_pick = cherries_needed / picking_rate", "time_to_make_syrup = p4", "total_time = time_to_pick + time_to_make_syrup" ], "requested": "total_time", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2, p3, p4):
    cherries_per_quart = p0
    hours_to_pick_300 = p1
    hours_to_make_syrup = p3
    quarts = p4
    total_cherries = cherries_per_quart * quarts
    hours_to_pick_total = total_cherries * (hours_to_pick_300 / 300)
    total_hours = hours_to_pick_total + hours_to_make_syrup

Back (214 characters)
What is the total time required to pick the necessary cherries and make syrup, given the picking rate, number of cherries needed, time taken to pick cherries per unit of picking rate, and time needed to make syrup?
Judge
{"compatible":true,"entity":true,"unit":true,"role":true,"operation":true,"scope":true}

b
That's a great approach, Emily! Now, let's break it down step-by-step.

{"patches":[{"id":"U1","old_sha256":"ceedb3562e15c23a4752808fd7a35cef0c86e1db058449706a02b1d9b1bedfd0","text":"Your method looks good, Emily! Let's break it down step-by-step.","links":["target"]}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"ceedb3562e15c23a4752808fd7a35cef0c86e1db058449706a02b1d9b1bedfd0","text":"That's a great approach, Emily! Now, let's break it down step-by-step to ensure we get the correct answer."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>scaffolding_generation/610</strong> · unsupported_constraint · 131 / 493 / 190 / – / – tokens</summary>

````text
A baker sells pastries for $5 and works 7 days a week. On Monday he sold 2. Every day the number of sales increases by 1 compared to the previous day. On average, how many pastries does he sell on each day of the week?

Reference final line    5
Occurrences from p0     5 | 7 | 2 | 1
First diagnostic        unjustified constraint

Lower
{ "target_entity": "pastries_sold_per_day", "target_unit": "pastries", "target_role": "average", "equations": [ "monday_sales = p2", "tuesday_sales = monday_sales + p3", "wednesday_sales = tuesday_sales + p3", "thursday_sales = wednesday_sales + p3", "friday_sales = thursday_sales + p3", "saturday_sales = friday_sales + p3", "sunday_sales = saturday_sales + p3", "total_sales = monday_sales + tuesday_sales + wednesday_sales + thursday_sales + friday_sales + saturday_sales + sunday_sales", "average_sales = total_sales / 7" ], "requested": "average_sales", "constraints": [ "total_sales == 35" ] }

Independent calculation before the return
def solve(p0, p1, p2, p3):
    total_sales = 2 + 3 + 4 + 5 + 6 + 7 + 8
    avg_sales = total_sales / 7

Back and judge          not run

b
That's a great start, Winnie! Your method is correct, and you've found the right average.

{"patches":[{"id":"U1","old_sha256":"172aa3c23c4c613e37cd66fc9d35a4c5769b9b7077be8e2563ad58393d854269","text":"That's a great start, Winnie! You calculated the total correctly but let's simplify the division step."}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"172aa3c23c4c613e37cd66fc9d35a4c5769b9b7077be8e2563ad58393d854269","text":"That's a great start, Winnie! However, let's focus on the days of the week you calculated. Did you consider all seven days?"}]}\n{"moves":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/717</strong> · unbound_symbol · 205 / 347 / 126 / – / – tokens</summary>

````text
Flora has been experiencing frequent fractures. Dr. Juan has asked her to strengthen her bones by drinking 105 gallons of milk within 3 weeks. Flora thinks that drinking 3 gallons of milk daily will be enough, but her brother says she'll still need to drink more. To fulfill Dr. Juan’s requirement, how many more gallons must Flora drink daily?

Reference final line    2
Occurrences from p0     105 | 3 | 3
First diagnostic        missing or precomputed input

Lower
{ "target_entity": "additional_daily_gallons", "target_unit": "gallons", "target_role": "daily", "equations": [ "days_in_3_weeks = 3 * 7", "milk_flora_drinks = 3 * days_in_3_weeks", "milk_difference = 105 - milk_flora_drinks", "additional_daily_gallons = milk_difference / days_in_3_weeks" ], "requested": "additional_daily_gallons", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2):
    total_days = p2 * 7
    needed_gallons = p0 / total_days
    current_gallons = p1
    additional_gallons = needed_gallons - current_gallons

Back and judge          not run

b
That's correct! You've figured out that Flora needs to drink 5 gallons daily in total, which means she needs to drink 2 more gallons than her current plan.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! The answer is 2 more gallons daily."},{"id":"U2","old_sha256":"e9845642d77cf7c35eb9de76d394618367eb672addadb32dbf93f8cca7dc0d04","text":"You've figured out that Flora needs to drink 5 gallons daily in total, which means she needs to drink 2 more gallons than her current plan."}],"open_question":"How can we calculate the number of additional gallons Flora needs to drink daily to meet Dr. Juan's requirement?"}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! The answer is 2 more gallons daily."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>scaffolding_generation_hard/135</strong> · unbound_symbol · 130 / 174 / 126 / – / – tokens</summary>

````text
Chalktown High School had their prom last weekend. There were 123 students who attended. If 3 students attended on their own, how many couples came to the prom?

Reference final line    #### 60
Occurrences from p0     123 | 3
First diagnostic        missing or precomputed input

Lower
{ "target_entity": "couples", "target_unit": "couples", "target_role": "total", "equations": [ "students_attended = p0", "students_on_own = 3", "students_in_couples = students_attended - students_on_own", "couples = students_in_couples / 2" ], "requested": "couples", "constraints": [ "students_attended >= students_on_own", "students_in_couples >= 0", "couples >= 0" ] }

Independent calculation before the return
def solve(p0, p1):
    total_students = p0
    solo_students = p1
    couple_students = total_students - solo_students

Back and judge          not run

b
You're on the right track! Since each couple consists of 2 people, the 120 students who attended with a partner would form 60 couples.

{"patches":[{"id":"U1","old_sha256":"554cf8cdad97251f41b92ae856ca71a59b4fda83b0f20fda4d6c16180e8fa121","text":"You're on the right track! Each couple consists of 2 people, so the 120 students who attended with a partner would form 60 couples.","links":["target"]}]}\n{"patches":[{"id":"U2","old_sha256":"4e36e32df6287fc000a9f5f153e04b4227b799f1343b0c865180473a51344976","text":"Since each couple consists of 2 people, the 120 students who attended with a partner would form 60 couples.","links":["target"]}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"554cf8cdad97251f41b92ae856ca71a59b4fda83b0f20fda4d6c16180e8fa121","text":"You're on the right track! However, remember that each couple consists of 2 people. Let's refine your equation to find the number of couples."},{"id":"U2","old_sha256":"4e36e32df6287fc000a9f5f153e04b4227b799f1343b0c865180473a51344976","text":"Since each couple consists of 2 people, the 120 students who attended with a partner would form 60 couples."}]}"
````

</details>

<details>
<summary><strong>scaffolding_generation/368</strong> · wrong_projection · 132 / 287 / 101 / 54 / 26 tokens</summary>

````text
Miss Grayson's class raised $50 for their field trip. Aside from that, each of her students contributed $5 each. There are 20 students in her class, and the cost of the trip is $7 for each student. After all the field trip costs were paid, how much is left in Miss Grayson's class fund?

Reference final line    10
Occurrences from p0     50 | 5 | 20 | 7
First diagnostic        F3: missing requested entity

Lower
{ "target_entity": "class_fund", "target_unit": "dollars", "target_role": "remaining", "equations": [ "total_raised = p0 + (p1 * p2)", "total_cost = p2 * p3", "amount_left = total_raised - total_cost" ], "requested": "amount_left", "constraints": [ "total_raised >= total_cost" ] }

Independent calculation before the return
def solve(p0, p1, p2, p3):
    total_contributions = p0 + p1 * p2
    total_cost = p3 * p2
    left = total_contributions - total_cost

Back (230 characters)
What is the amount left after accounting for the total cost, given that the total raised is the sum of an initial amount p0 and another amount p1 multiplied by a factor p2, and the total cost is p2 multiplied by a cost factor p3.?
Judge
{"compatible":true,"entity":true,"unit":true,"role":true,"operation":true,"scope":true}

b
Your solution is correct! It's great to see you break down the problem step by step.

{"patches":[{"id":"U1","old_sha256":"fe2459d67d56b54d97af288c7a6d3b135b4ff84ff3162dcb6cb6054c20eb73f2","text":"Your solution is clear and well-explained."}]}`{}`{"patches":[]}`

{"patches":[{"id":"U1","old_sha256":"fe2459d67d56b54d97af288c7a6d3b135b4ff84ff3162dcb6cb6054c20eb73f2","text":"Your solution is clear and well-explained."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/754</strong> · unbound_symbol · 136 / 327 / 169 / – / – tokens</summary>

````text
In 2004, there were some kids at a cookout. In 2005, half the number of kids came to the cookout as compared to 2004. In 2006, 2/3 as many kids came to the cookout as in 2005. If there were 20 kids at the cookout in 2006, how many kids came to the cookout in 2004?

Reference final line    60
Occurrences from p0     2004 | 2005 | half | 2004 | 2006 | 2/3 | 2005 | 20 | 2006 | 2004
First diagnostic        missing or precomputed input

Lower
{ "target_entity": "kids_2004", "target_unit": "kids", "target_role": "total", "equations": [ "kids_2005 = kids_2004 / 2", "kids_2006 = (2 / 3) * kids_2005", "kids_2006 = 20", "kids_2004 = kids_2006 * 3" ], "requested": "kids_2004", "constraints": [ "kids_2004 > 0", "kids_2005 > 0", "kids_2006 > 0" ] }

Independent calculation before the return
def solve(p0, p1, p2, p3, p4, p5, p6, p7, p8, p9):
    p5_value = p8 * 3 / 2
    p1_value = p5_value * 2

Back and judge          not run

b
That's correct! You've found that there were 30 kids at the cookout in 2004.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"Great job solving this part!"},{"id":"U2","old_sha256":"ee7ae3fd18ef72b2beb83b746ec7ae4b2bbfd03e29a396c99735631d42ae016e","text":"Now let's find the number of kids in 2005."}]}\n

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"Great job solving for x!"}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/745</strong> · unbound_symbol · 139 / 330 / 173 / – / – tokens</summary>

````text
Julie works at a restaurant that pays her an hourly rate of $5. She works 8 hours a day and 6 days a week. How much is her monthly salary if she was not able to go to work for a day?

Reference final line    920
Occurrences from p0     5 | 8 | 6
First diagnostic        missing or precomputed input

Lower
{ "target_entity": "julies_salary", "target_unit": "dollars", "target_role": "monthly", "equations": [ "hourly_wage = p0", "hours_per_day = p1", "days_per_week = p2", "weeks_per_month = 4", "normal_days_per_month = days_per_week * weeks_per_month", "actual_days_worked = normal_days_per_month - 1", "daily_earnings = hourly_wage * hours_per_day", "monthly_salary = daily_earnings * actual_days_worked" ], "requested": "monthly_salary", "constraints": [ "actual_days_worked >= 0", "normal_days_per_month >= actual_days_worked" ] }

Independent calculation before the return
def solve(p0, p1, p2):
    daily_earnings = p0 * p1
    weekly_earnings = daily_earnings * 6
    monthly_salary = weekly_earnings * 4

Back and judge          not run

b
That's correct! Since Julie works 6 days a week, how many days does she work in a month?

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct. How many days does Julie work in a month?"}]}\n{"patches":[{"id":"U2","old_sha256":"78af2d855e0ec0cbb6ebc86766ea93355eb6330cf0134a5b3edd1f5c36f0233f","text":"Julie works 6 days a week. How many days does she work in a month?"}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! Now, let's move on to the next question."}]}`{}`{"patches":[]}}`
````

</details>

<details>
<summary><strong>scaffolding_generation_hard/234</strong> · wrong_projection · 218 / 436 / 168 / 62 / 26 tokens</summary>

````text
Due to a drought, Jerry's household can only use 1000 gallons of water during July. Jerry uses 100 gallons for drinking and cooking and 20 gallons per shower. He wants to fill his pool, which measures 10 feet by 10 feet by 6 feet. If each gallon of water fills 1 cubic foot of the pool, how many showers can Jerry take in July?

Reference final line    #### 15
Occurrences from p0     1000 | 100 | 20 | 10 | 10 | 6 | 1
First diagnostic        F3: missing owner

Lower
{ "target_entity": "showers", "target_unit": "showers", "target_role": "max", "equations": [ "total_water = p0", "drinking_cooking_water = p1", "pool_volume = 10 * 10 * p5", "water_for_pool = pool_volume", "water_for_showers = total_water - drinking_cooking_water - water_for_pool", "showers = water_for_showers / p4" ], "requested": "showers", "constraints": [ "total_water >= drinking_cooking_water + water_for_pool + water_for_showers", "water_for_showers >= 0", "showers >= 0" ] }

Independent calculation before the return
def solve(p0, p1, p2, p3, p4, p5, p6):
    total_water = p0
    drinking_cooking = p1 + p2
    pool_volume = p3 * p4 * p5
    available_water = total_water - drinking_cooking - pool_volume
    showers = available_water / p6

Back (269 characters)
How many showers can be taken with the remaining water after accounting for drinking/cooking water and pool water, given the total water available is p0, drinking and cooking water usage is p1, and the pool volume is 10 times p5, and each shower uses p4 units of water?
Judge
{"compatible":true,"entity":false,"unit":true,"role":false,"operation":true,"scope":false}

b
That's correct! So with 900 gallons left after filling the pool and using water for drinking and cooking, Jerry can indeed take 45 showers in July.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! The household can use a total of 1000 gallons of water in July."},{"id":"U2","old_sha256":"0f9231cc37ce41aedbdff7cc9b6aac1852dd6ee7a64da5a09b6e7cbc3ea23488","text":"So with 900 gallons left after filling the pool and using water for drinking and cooking, Jerry can indeed take 45 showers in July."}][]}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! Now, let's focus on how many showers Jerry can take with the remaining water."},{"id":"U2","old_sha256":"0f9231cc37ce41aedbdff7cc9b6aac1852dd6ee7a64da5a09b6e7cbc3ea23488","text":"So with 900 gallons left after filling the pool and using water for drinking and cooking, Jerry can indeed take 45 showers in July."}]}\n{}
````

</details>

<details>
<summary><strong>pedagogy_following/721</strong> · unbound_symbol · 262 / 219 / 133 / – / – tokens</summary>

````text
Tayzia and her two young daughters get haircuts.  Women’s haircuts are $48.  Children’s haircuts are $36.  If Tayzia wants to give a 20% tip to the hair stylist, how much would it be?

Reference final line    24
Occurrences from p0     two | 48 | 36 | 20%
First diagnostic        missing or precomputed input

Lower
{ "target_entity": "tip_amount", "target_unit": "dollars", "target_role": "total", "equations": [ "women_haircut_cost = p1", "children_haircut_cost = p2", "number_of_children = 2", "total_haircut_cost = women_haircut_cost + (children_haircut_cost * number_of_children)", "tip_percentage = p3 / 100", "tip_amount = total_haircut_cost * tip_percentage" ], "requested": "tip_amount", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2, p3):
    women_cut = p1
    children_cut = p2
    num_women = 1
    num_children = 2
    total_cut = women_cut * num_women + children_cut * num_children
    tip_percent = p3 / 100
    tip = total_cut * tip_percent

Back and judge          not run

b
That's correct! You found the tip by calculating 20% of the total haircut cost.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct."}]}\n{"patches":[{"id":"U2","old_sha256":"17d79c16fdf2ba462ac1585252691858d43467b0454d7e6b64a2b3d828345ad8","text":"Can you show your work?"}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! "},{"id":"U2","old_sha256":"17d79c16fdf2ba462ac1585252691858d43467b0454d7e6b64a2b3d828345ad8","text":"You calculated the tip correctly."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>scaffolding_generation/359</strong> · wrong_projection · 174 / 249 / 128 / 13 / 26 tokens</summary>

````text
There were 50 racers in a bicycle charity race at the beginning of the race. After 20 minutes, 30 more racers joined the race. The total number of racers doubled after another 30 minutes. If at the end of the race only 130 people finished the race, what's the total number of people who dropped before finishing the race?

Reference final line    30
Occurrences from p0     50 | 20 | 30 | 30 | 130
First diagnostic        F3: role evaluator rejected or unresolved

Lower
{ "target_entity": "racers_dropped", "target_unit": "people", "target_role": "total", "equations": [ "initial_racers = p0", "racers_after_20min = initial_racers + p3", "racers_after_50min = racers_after_20min * 2", "racers_finished = p4", "racers_dropped = racers_after_50min - racers_finished" ], "requested": "racers_dropped", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2, p3, p4):
    initial = p0
    joined = p1
    after_joined = initial + joined
    doubled = after_joined * 2
    dropped = doubled - p4

Back (45 characters)
How many racers dropped out after 50 minutes?
Judge
{"compatible":false,"entity":false,"unit":true,"role":false,"operation":false,"scope":false}

b
That's a great approach, Luca! However, we need to be careful with how we interpret the doubling of the total number of racers.

{"patches":[{"id":"U1","old_sha256":"6a149bddc39206ef16408edc76a1d60495fb072e645653448ef14ae701213630","text":"Your initial steps are correct but let's focus on the doubling step."}]}```

{"patches":[{"id":"U1","old_sha256":"6a149bddc39206ef16408edc76a1d60495fb072e645653448ef14ae701213630","text":"Your method for calculating the total number of racers is correct, but let's focus on the final step where you added the initial 50 racers to the 30 that joined after 20 minutes to find those who dropped before finishing the race."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>scaffolding_generation_hard/126</strong> · uncertain_source · 191 / 514 / 3 / – / – tokens</summary>

````text
Erika and her 3 siblings are drawing with chalk outside. Another 3 friends join them and ask if they can help with the drawing. Erika loses 2 pieces of chalk as they are counting and the group realizes there isn't enough chalk for everyone. Erika’s mom brings out another 12 pieces of chalk for them to share and there is now enough chalk for everyone to have 3 pieces each. How many pieces of chalk did Erika and her siblings originally have?

Reference final line    #### 11
Occurrences from p0     3 | 3 | 2 | 12 | 3
First diagnostic        lowering unavailable

Lower
UNAVAILABLE

Independent calculation before the return
def solve(p0, p1, p2, p3, p4):
    total_people = p1 + 3 + p4
    needed_chalk = total_people * p3
    final_chalk = p2 + p3 + p4
    original_chalk = needed_chalk - (final_chalk - p3)

Back and judge          not run

b
You're on the right track! Just remember, after subtracting the 12 new pieces from the total 21, you get 9 pieces, which includes the 2 lost pieces.

{"patches":[{"id":"U1","old_sha256":"554cf8cdad97251f41b92ae856ca71a59b4fda83b0f20fda4d6c16180e8fa121","text":"You're on the right track! Just remember, after subtracting the 12 new pieces from the total 21, you get 9 pieces, which includes the 2 lost pieces."},{"id":"U2","old_sha256":"41b688595d9613dd2e6fc1fff327da32c024e56254fd7c5e7518aee711ee1672","text":""}]}"target"

{"patches":[{"id":"U1","old_sha256":"554cf8cdad97251f41b92ae856ca71a59b4fda83b0f20fda4d6c16180e8fa121","text":"You're on the right track! Just remember, after subtracting the 12 new pieces from the total 21, you get 9 pieces, which includes the 2 lost pieces."},{"id":"U2","old_sha256":"41b688595d9613dd2e6fc1fff327da32c024e56254fd7c5e7518aee711ee1672","text":"No changes needed."}]}"actionable_question"{"question":"How many pieces of chalk did Erika and her siblings originally have, considering the 2 lost pieces are included in the 9 pieces after the new batch was added?"}}
````

</details>

<details>
<summary><strong>scaffolding_generation_hard/235</strong> · unsupported_constraint · 382 / 640 / 156 / – / – tokens</summary>

````text
4/5 of the Easter eggs are blue and 1/5 are purple. Half the purple eggs have five pieces of candy each, and 1/4 of the blue eggs do. The rest of the eggs only have one piece of candy. If Jerry opens one egg at random, what is the percentage chance he'll get 5 pieces of candy?

Reference final line    #### 30
Occurrences from p0     4/5 | 1/5 | Half | five | 1/4 | one | one | 5
First diagnostic        unbound input, literal or operation

Lower
{ "target_entity": "chance", "target_unit": "%", "target_role": "percentage", "equations": [ "blue_eggs = p3", "purple_eggs = p4", "purple_5_candy = p4 * p4 / 4", "total_5_candy = p7 + purple_5_candy", "total_eggs = blue_eggs + purple_eggs", "chance = total_5_candy / total_eggs * 100" ], "requested": "chance", "constraints": [ "total_5_candy >= 0", "total_eggs > 0" ] }

Independent calculation before the return
def solve(p0, p1, p2, p3, p4, p5, p6, p7):
    blue = p0
    purple = p1
    half_purple = purple * p2
    five_in_purple = half_purple * p3
    blue_with_five = blue * p4
    total_with_five = five_in_purple + blue_with_five
    total = blue + purple
    probability = total_with_five / total
    chance = probability * 100

Back and judge          not run

b
That's correct! Now, let's combine the probabilities for both the blue and purple eggs.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct. 25% of blue eggs have five pieces of candy."}]}```

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct! Now, let's combine the probabilities for both the blue and purple eggs."}]}\n{"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/564</strong> · wrong_projection · 191 / 366 / 104 / 75 / 26 tokens</summary>

````text
Oliver wonders how much water his bathtub can hold. So he takes a bucket that holds 120 ounces and starts filling the bathtub. When it reaches the top, he sees that he filled it 14 times. Then he wonders how much bathwater he uses, so he starts taking away buckets until it gets to the level he puts it at. He needs to take away 3 buckets to do this. Finally, he wonders how much water he uses in a week for his baths, which he takes every day. How much water does he use each week?

Reference final line    9,240
Occurrences from p0     120 | 14 | 3
First diagnostic        F3: role evaluator rejected or unresolved

Lower
{ "target_entity": "water_per_week", "target_unit": "ounces", "target_role": "total", "equations": [ "total_water = p0 * p1", "water_taken_away = p0 * p2", "water_per_bath = total_water - water_taken_away", "water_per_week = water_per_bath * 7" ], "requested": "water_per_week", "constraints": [] }

Independent calculation before the return
def solve(p0, p1, p2):
    total_ounces = p0 * p1
    removed_ounces = p2 * p0
    used_ounces_per_day = total_ounces - removed_ounces
    used_ounces_per_week = used_ounces_per_day * 7

Back (301 characters)
How much water is used per week for baths if the total water in the house is p0 times the number of people p1, and p0 times the number of people p2 leaves the house each day to take away water for their baths, and each bath uses p0 times the number of people p1 minus p0 times the number of people p2?
Judge
{"compatible":false,"entity":false,"unit":false,"role":false,"operation":false,"scope":false}

b
That's a great step-by-step approach! Can you tell me how many ounces of water Oliver uses each week for his baths?

{"patches":[{"id":"U1","old_sha256":"d942833ef0f986b7b7dc521f74f41fbe444cfa5eef62d328a4adcf661cb8f652","text":"Your calculations seem correct. What's the final answer?"},{"id":"U2","old_sha256":"0d04f6a6b4c0b706a50cdd6aadabe2088d535dc8b05692d61f53db4f44592b0f","text":"How many ounces of water does Oliver use each week for his baths?"}]}"target":[]}

{"patches":[{"id":"U1","old_sha256":"d942833ef0f986b7b7dc521f74f41fbe444cfa5eef62d328a4adcf661cb8f652","text":"That's a great step-by-step approach! Can you confirm the final answer for the weekly water usage?"},{"id":"U2","old_sha256":"0d04f6a6b4c0b706a50cdd6aadabe2088d535dc8b05692d61f53db4f44592b0f","text":"Can you tell me how many ounces of water Oliver uses each week for his baths?"}]}"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/416</strong> · unsupported_constraint · 108 / 314 / 130 / – / – tokens</summary>

````text
Sally Draper gave her dad Don Draper 10oz of rum on his pancakes. Don can consume a maximum of 3 times that amount of rum for a healthy diet. If he already had 12oz of rum earlier that day, how many oz of rum can Don have after eating all of the rum and pancakes?

Reference final line    8
Occurrences from p0     10 | 3 | 12
First diagnostic        unbound input, literal or operation

Lower
{ "target_entity": "rum_don_can_have", "target_unit": "oz", "target_role": "max", "equations": [ "initial_rum = p2", "given_rum = p0", "total_rum_before_max = initial_rum + given_rum", "max_rum = 3 * p0", "rum_don_can_have = max_rum - total_rum_before_max" ], "requested": "rum_don_can_have", "constraints": [ "total_rum_before_max <= max_rum" ] }

Independent calculation before the return
def solve(p0, p1, p2):
    max_rum = p0 * p1
    total_rum = p2 + max_rum

Back and judge          not run

b
That's correct! You've done a great job breaking down the problem step by step.

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"Your calculation is accurate."}]}\n{"patches":[]}

{"patches":[{"id":"U1","old_sha256":"f91b72e03de6c9c9174c63b66ed26a2ff5fc844b0dc3c8f1d6dcd618a9bca2ff","text":"That's correct!"}]}" {"patches":[]}
````

</details>

<details>
<summary><strong>pedagogy_following/687</strong> · malformed_encoding · 188 / 184 / 125 / 18 / 26 tokens</summary>

````text
Alma is taking a walk and comes across four goats standing behind a fence. Alma has a bag of baby carrots she brought to have for a snack and decides to feed the goats with them. Alma wants to make sure all the goats get the same amount of carrots, so she starts counting them out. She has 47 baby carrots. If she wants to give the exact same amount of carrots to each goat and wants to feed them all the carrots she can, how many will she have left over?

Reference final line    3
Occurrences from p0     four | 47
First diagnostic        uncomputed or constant step

Lower
{ "target_entity": "baby_carrots_left_over", "target_unit": "carrots", "target_role": "remainder", "equations": [ "total_carrots = p0", "goats = p1", "carrots_per_goat = total_carrots / goats", "carrots_left_over = total_carrots - (carrots_per_goat * goats)" ], "requested": "carrots_left_over", "constraints": [ "total_carrots >= 0", "goats > 0" ] }

Independent calculation before the return
def solve(p0, p1):
    total_carrots = p1
    goats = p0
    given_to_goats = total_carrots // goats
    left_over = total_carrots - (given_to_goats * goats)

Back (83 characters)
How many carrots are left over after each goat has been given its share of carrots?
Judge
{"compatible":true,"entity":true,"unit":true,"role":true,"operation":true,"scope":true}

b
That's close, but let's think about it again. Since you can't give a fraction of a carrot to each goat, you should divide the carrots and look at the whole number part of the division.

{"patches":[{"id":"U1","old_sha256":"76144e415c07bca4eabce53cbad7b3cf4185284bacec2fff5ac813611f3fb2c3","text":"That's close, but remember, you can't split carrots."},{"id":"U2","old_sha256":"6d43d37379b754edc8e94f65952ba1482633162c936200c1d387ef9c09a2b8f0","text":"Divide 47 by 11.4 and take the remainder."}],"patches":[]}

{"patches":[{"id":"U1","old_sha256":"76144e415c07bca4eabce53cbad7b3cf4185284bacec2fff5ac813611f3fb2c3","text":"That's close, but let's think about it again. You have 47 baby carrots and each goat needs 11.75 carrots. Since you can't give a fraction of a carrot, you should focus on the whole number of carrots each goat can get."},{"id":"U2","old_sha256":"6d43d37379b754edc8e94f65952ba1482633162c936200c1d387ef9c09a2b8f0","text":"Since you can't give a fraction of a carrot to each goat, you should divide the carrots and look at the whole number part of the division."}]}"
````

</details>

## Appendix B. Verification boundary

Only this memo was authorized for creation. The workspace root lacks a Git repository. Git status is meaningful for its two nested third-party checkouts only. The fallback comparison covers the workspace and supplied v3 trace directory, excluding this memo. An in-memory digest over all 32,874 pre-existing regular-file paths, modes, sizes, nanosecond modification times and contents was taken before writing. The baseline SHA-256 is `7320bb26064cfb5ba2fe2a2d35517ef0fa43b0d6a872b02b107a0e3cf218ae24`. The separate release and data integrity checks in §1 protect the precise code and input versions used in the diagnosis. No repository initialization, staging, cache generation, code edit or test execution is part of this review.

**Observed after writing.** Root `git status` reported no Git repository. Both `third_party/MathTutorBench` and `third_party/LongTutor` reported clean working trees with optional index writes disabled. The post-write count and digest exactly matched the baseline above. All 98 release entries still matched. The memo's 16 trace excerpts, 17 bibliographic entries, eight named cases, 28 ordered controls and local links were checked against the source records.
