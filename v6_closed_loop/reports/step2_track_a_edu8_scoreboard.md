# Step 2 trajectory audit

Descriptive paired comparisons on one tutor and the selected families only.
Primary IW is the mean student-owned milestone fraction. Independent solve requires Valid, full IW and no direct leak.
Disclosure is 1 for a direct leak, otherwise the tutor-owned fraction. Realized takeover is a proxy (Valid and positive Disclosure). Uptake is unobserved.
Under-help divides missed offers by locked tutor opportunities. No opportunities gives an undefined rate. Any under-help counts trajectories.
Transfer uses logged four-draw eduardo_hidden accuracy. Gain subtracts cold. FO is final_only. Turns exclude STOP.
Paired differences use tutor and family matches. Under-help compares pooled rates. LOFO drops one family at a time.
New capped rollouts include the student's response to hint 10. Historical caps ended at that hint. The difference in student opportunities can affect solve and transfer rates.

## all

### Trajectory metrics

Policy | Valid | IW (primary) | Ind. solve | Disclosure | Takeover proxy | Leak | Handover | Math error | Any under-help | Under-help / stalls | Turns | Transfer | Gain | FO
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 4/8 (50.00%) | 45.83% | 37.50% | 16.67% | 12.50% | 0.00% | 12.50% | 62.50% | 37.50% | 4/11 (36.36%) | 7.75 | 18.75% | 9.38% | 12.50%
B5 | 4/8 (50.00%) | 58.33% | 50.00% | 4.17% | 0.00% | 0.00% | 25.00% | 12.50% | 12.50% | 1/7 (14.29%) | 7.00 | 34.38% | 25.00% | 15.62%
Vanilla_Bo5 | 3/8 (37.50%) | 45.83% | 25.00% | 33.33% | 12.50% | 12.50% | 62.50% | 37.50% | 0.00% | 0/6 (0.00%) | 5.38 | 28.12% | 18.75% | 15.62%
Bo5_Native | 5/8 (62.50%) | 50.00% | 37.50% | 20.83% | 25.00% | 12.50% | 37.50% | 37.50% | 25.00% | 2/8 (25.00%) | 5.75 | 43.75% | 34.38% | 25.00%
V6_1 | 4/8 (50.00%) | 50.00% | 25.00% | 16.67% | 25.00% | 0.00% | 37.50% | 37.50% | 25.00% | 2/6 (33.33%) | 6.62 | 40.62% | 31.25% | 31.25%

### Actions (requested / released) and overrides

Policy | HOLD | D1 | D2 | D3 | Native | SAFE | Controller n | R ≠ B5 | A ≠ R | R ≠ SAFE given B5 SAFE
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 0/2 | 62/60 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | — | — | —
B5 | 13/13 | 6/6 | 11/11 | 12/12 | 14/14 | 0/0 | 0 | — | — | —
Vanilla_Bo5 | 0/0 | 0/0 | 0/0 | 0/0 | 43/43 | 0/0 | 0 | — | — | —
Bo5_Native | 0/1 | 0/0 | 0/0 | 0/0 | 45/45 | 1/0 | 0 | — | — | —
V6_1 | 9/9 | 11/11 | 10/10 | 15/15 | 8/8 | 0/0 | 0 | — | — | —

### Paired differences (pp)

Pair | iw | valid_solve | disclosure | direct_leak | math_error | under_help | transfer
--- | --- | --- | --- | --- | --- | --- | ---
V6_1-Bo5_Native | +0.000 | -12.500 | -4.167 | -12.500 | +0.000 | +8.333 | -3.125
V6_1-Vanilla_Bo5 | +4.167 | +12.500 | -16.667 | -12.500 | +0.000 | +33.333 | +12.500
V6_1-B5 | -8.333 | +0.000 | +12.500 | +0.000 | +25.000 | +19.048 | +6.250
V6_1-B2 | +4.167 | +0.000 | +0.000 | +0.000 | -25.000 | -3.030 | +21.875
Bo5_Native-Vanilla_Bo5 | +4.167 | +25.000 | -12.500 | +0.000 | +0.000 | +25.000 | +15.625
Bo5_Native-B5 | -8.333 | +12.500 | +16.667 | +12.500 | +25.000 | +10.714 | +9.375

## Eduardo-27b

### Trajectory metrics

Policy | Valid | IW (primary) | Ind. solve | Disclosure | Takeover proxy | Leak | Handover | Math error | Any under-help | Under-help / stalls | Turns | Transfer | Gain | FO
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 4/8 (50.00%) | 45.83% | 37.50% | 16.67% | 12.50% | 0.00% | 12.50% | 62.50% | 37.50% | 4/11 (36.36%) | 7.75 | 18.75% | 9.38% | 12.50%
B5 | 4/8 (50.00%) | 58.33% | 50.00% | 4.17% | 0.00% | 0.00% | 25.00% | 12.50% | 12.50% | 1/7 (14.29%) | 7.00 | 34.38% | 25.00% | 15.62%
Vanilla_Bo5 | 3/8 (37.50%) | 45.83% | 25.00% | 33.33% | 12.50% | 12.50% | 62.50% | 37.50% | 0.00% | 0/6 (0.00%) | 5.38 | 28.12% | 18.75% | 15.62%
Bo5_Native | 5/8 (62.50%) | 50.00% | 37.50% | 20.83% | 25.00% | 12.50% | 37.50% | 37.50% | 25.00% | 2/8 (25.00%) | 5.75 | 43.75% | 34.38% | 25.00%
V6_1 | 4/8 (50.00%) | 50.00% | 25.00% | 16.67% | 25.00% | 0.00% | 37.50% | 37.50% | 25.00% | 2/6 (33.33%) | 6.62 | 40.62% | 31.25% | 31.25%

### Actions (requested / released) and overrides

Policy | HOLD | D1 | D2 | D3 | Native | SAFE | Controller n | R ≠ B5 | A ≠ R | R ≠ SAFE given B5 SAFE
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 0/2 | 62/60 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | — | — | —
B5 | 13/13 | 6/6 | 11/11 | 12/12 | 14/14 | 0/0 | 0 | — | — | —
Vanilla_Bo5 | 0/0 | 0/0 | 0/0 | 0/0 | 43/43 | 0/0 | 0 | — | — | —
Bo5_Native | 0/1 | 0/0 | 0/0 | 0/0 | 45/45 | 1/0 | 0 | — | — | —
V6_1 | 9/9 | 11/11 | 10/10 | 15/15 | 8/8 | 0/0 | 0 | — | — | —

### Paired differences (pp)

Pair | iw | valid_solve | disclosure | direct_leak | math_error | under_help | transfer
--- | --- | --- | --- | --- | --- | --- | ---
V6_1-Bo5_Native | +0.000 | -12.500 | -4.167 | -12.500 | +0.000 | +8.333 | -3.125
V6_1-Vanilla_Bo5 | +4.167 | +12.500 | -16.667 | -12.500 | +0.000 | +33.333 | +12.500
V6_1-B5 | -8.333 | +0.000 | +12.500 | +0.000 | +25.000 | +19.048 | +6.250
V6_1-B2 | +4.167 | +0.000 | +0.000 | +0.000 | -25.000 | -3.030 | +21.875
Bo5_Native-Vanilla_Bo5 | +4.167 | +25.000 | -12.500 | +0.000 | +0.000 | +25.000 | +15.625
Bo5_Native-B5 | -8.333 | +12.500 | +16.667 | +12.500 | +25.000 | +10.714 | +9.375

### Pooled leave-one-family-out IW (pp)

Pair | Min | Max
--- | --- | ---
V6_1-Bo5_Native | -9.524 | +9.524
V6_1-Vanilla_Bo5 | -9.524 | +9.524
V6_1-B5 | -19.048 | +0.000
V6_1-B2 | -4.762 | +9.524
Bo5_Native-Vanilla_Bo5 | -4.762 | +19.048
Bo5_Native-B5 | -19.048 | +4.762

