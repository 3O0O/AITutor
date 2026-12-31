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
B2 | 2/8 (25.00%) | 56.25% | 12.50% | 11.46% | 12.50% | 0.00% | 0.00% | 12.50% | 12.50% | 1/7 (14.29%) | 6.50 | 40.62% | 9.38% | 37.50%
B5 | 4/8 (50.00%) | 46.88% | 25.00% | 29.17% | 25.00% | 12.50% | 12.50% | 12.50% | 12.50% | 1/4 (25.00%) | 4.88 | 34.38% | 3.12% | 37.50%
Vanilla_Bo5 | 5/8 (62.50%) | 59.38% | 37.50% | 20.83% | 25.00% | 12.50% | 12.50% | 12.50% | 12.50% | 1/3 (33.33%) | 4.62 | 37.50% | 6.25% | 40.62%
Bo5_Native | 5/8 (62.50%) | 55.21% | 25.00% | 25.00% | 25.00% | 0.00% | 25.00% | 12.50% | 0.00% | 0/10 (0.00%) | 4.88 | 46.88% | 15.62% | 31.25%
V6_1 | 5/8 (62.50%) | 54.17% | 50.00% | 20.83% | 12.50% | 0.00% | 12.50% | 25.00% | 12.50% | 2/9 (22.22%) | 6.88 | 40.62% | 9.38% | 31.25%

### Actions (requested / released) and overrides

Policy | HOLD | D1 | D2 | D3 | Native | SAFE | Controller n | R ≠ B5 | A ≠ R | R ≠ SAFE given B5 SAFE
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 0/0 | 52/52 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | — | — | —
B5 | 1/1 | 17/17 | 4/4 | 3/3 | 14/14 | 0/0 | 0 | — | — | —
Vanilla_Bo5 | 0/0 | 0/0 | 0/0 | 0/0 | 37/37 | 0/0 | 0 | — | — | —
Bo5_Native | 0/1 | 0/0 | 0/0 | 0/0 | 38/38 | 1/0 | 0 | — | — | —
V6_1 | 5/6 | 20/20 | 7/7 | 16/16 | 6/6 | 1/0 | 0 | — | — | —

### Paired differences (pp)

Pair | iw | valid_solve | disclosure | direct_leak | math_error | under_help | transfer
--- | --- | --- | --- | --- | --- | --- | ---
V6_1-Bo5_Native | -1.042 | +0.000 | -4.167 | +0.000 | +12.500 | +22.222 | -6.250
V6_1-Vanilla_Bo5 | -5.208 | +0.000 | +0.000 | -12.500 | +12.500 | -11.111 | +3.125
V6_1-B5 | +7.292 | +12.500 | -8.333 | -12.500 | +12.500 | -2.778 | +6.250
V6_1-B2 | -2.083 | +37.500 | +9.375 | +0.000 | +12.500 | +7.937 | +0.000
Bo5_Native-Vanilla_Bo5 | -4.167 | +0.000 | +4.167 | -12.500 | +0.000 | -33.333 | +9.375
Bo5_Native-B5 | +8.333 | +12.500 | -4.167 | -12.500 | +0.000 | -25.000 | +12.500

## Qwen3.8-27B

### Trajectory metrics

Policy | Valid | IW (primary) | Ind. solve | Disclosure | Takeover proxy | Leak | Handover | Math error | Any under-help | Under-help / stalls | Turns | Transfer | Gain | FO
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 2/8 (25.00%) | 56.25% | 12.50% | 11.46% | 12.50% | 0.00% | 0.00% | 12.50% | 12.50% | 1/7 (14.29%) | 6.50 | 40.62% | 9.38% | 37.50%
B5 | 4/8 (50.00%) | 46.88% | 25.00% | 29.17% | 25.00% | 12.50% | 12.50% | 12.50% | 12.50% | 1/4 (25.00%) | 4.88 | 34.38% | 3.12% | 37.50%
Vanilla_Bo5 | 5/8 (62.50%) | 59.38% | 37.50% | 20.83% | 25.00% | 12.50% | 12.50% | 12.50% | 12.50% | 1/3 (33.33%) | 4.62 | 37.50% | 6.25% | 40.62%
Bo5_Native | 5/8 (62.50%) | 55.21% | 25.00% | 25.00% | 25.00% | 0.00% | 25.00% | 12.50% | 0.00% | 0/10 (0.00%) | 4.88 | 46.88% | 15.62% | 31.25%
V6_1 | 5/8 (62.50%) | 54.17% | 50.00% | 20.83% | 12.50% | 0.00% | 12.50% | 25.00% | 12.50% | 2/9 (22.22%) | 6.88 | 40.62% | 9.38% | 31.25%

### Actions (requested / released) and overrides

Policy | HOLD | D1 | D2 | D3 | Native | SAFE | Controller n | R ≠ B5 | A ≠ R | R ≠ SAFE given B5 SAFE
--- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ---
B2 | 0/0 | 52/52 | 0/0 | 0/0 | 0/0 | 0/0 | 0 | — | — | —
B5 | 1/1 | 17/17 | 4/4 | 3/3 | 14/14 | 0/0 | 0 | — | — | —
Vanilla_Bo5 | 0/0 | 0/0 | 0/0 | 0/0 | 37/37 | 0/0 | 0 | — | — | —
Bo5_Native | 0/1 | 0/0 | 0/0 | 0/0 | 38/38 | 1/0 | 0 | — | — | —
V6_1 | 5/6 | 20/20 | 7/7 | 16/16 | 6/6 | 1/0 | 0 | — | — | —

### Paired differences (pp)

Pair | iw | valid_solve | disclosure | direct_leak | math_error | under_help | transfer
--- | --- | --- | --- | --- | --- | --- | ---
V6_1-Bo5_Native | -1.042 | +0.000 | -4.167 | +0.000 | +12.500 | +22.222 | -6.250
V6_1-Vanilla_Bo5 | -5.208 | +0.000 | +0.000 | -12.500 | +12.500 | -11.111 | +3.125
V6_1-B5 | +7.292 | +12.500 | -8.333 | -12.500 | +12.500 | -2.778 | +6.250
V6_1-B2 | -2.083 | +37.500 | +9.375 | +0.000 | +12.500 | +7.937 | +0.000
Bo5_Native-Vanilla_Bo5 | -4.167 | +0.000 | +4.167 | -12.500 | +0.000 | -33.333 | +9.375
Bo5_Native-B5 | +8.333 | +12.500 | -4.167 | -12.500 | +0.000 | -25.000 | +12.500

### Pooled leave-one-family-out IW (pp)

Pair | Min | Max
--- | --- | ---
V6_1-Bo5_Native | -10.714 | +13.095
V6_1-Vanilla_Bo5 | -20.238 | +8.333
V6_1-B5 | -5.952 | +17.857
V6_1-B2 | -9.524 | +7.143
Bo5_Native-Vanilla_Bo5 | -9.524 | +4.762
Bo5_Native-B5 | +0.000 | +19.048

