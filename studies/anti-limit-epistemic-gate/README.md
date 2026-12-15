# Anti-limit epistemic gate

Ahraz Arifuddin

Four checks separate a repairable defect, a polarity change, a cosmetic match
and a search over multiple null tests. On the fixed challenge, removing any
one check admits a failure that passes the other three. A change in the
baseline can still escape all four scalar decisions.

## Repair before rejection

Let `pᵢⱼ` be the mass with validity bit `i` and defect bit `j`.
The masses in order `11, 01, 10, 00` are `1, 1, 3, 5` tenths.
Clean proposals pass. A defective proposal passes only after a successful
repair of a valid proposal. This assumes a sound repair procedure.
At success rate ρ the missed valid mass falls from p₁₁ to (1−ρ)p₁₁.
Perfect repair eliminates these misses. At ρ = 3/4 the residual is 1/40.

A hit pays 10 and a false positive costs 2. Repair adds gross credit
ρp₁₁·10 = 3/4 to the initial value 2. The charge convention determines
the crossover.

| Charge at price c | Gain | Break-even c | Value at c = 1/2 |
| --- | --- | --- | --- |
| Per attempt | 3/4 − (p₁₁ + p₀₁)c | 15/4 | 53/20 |
| Flat | 3/4 − c | 3/4 | 9/4 |

The formal ledger keeps revenue and expense separate. Cross-addition
compares signed balances without truncating losses. The witness uses
4,000 units per unit of expected value.

## Polarity and vocabulary

For positive likelihood ratio L and β ≥ 1, the biased rule accepts when
Lβˢ > 1 for s ∈ {−1, +1}. The two signs disagree exactly on **(1/β, β]**.
At L = β the negative sign gives odds 1 and fails the strict test.
With β = 4 and L = 2 the flip loss is 1. The rule L > 1 has worst-case
flip loss 0. This loss measures disagreement under a sign change alone.

The matrices diag(2,3) and diag(1,6) both have rank 2 and determinant 6.
Their traces are 5 and 7, so the characteristic polynomials differ.
Replacing three shared names with three fresh names moves Jaccard
similarity from 1 to 0 while the structural decision stays fixed.

The structural test compares rank, trace and determinant on a common
denominator. Trace and determinant fix the monic polynomial and its
rational root pairs by sum and product. The verifier extracts rational
roots by exact square tests. A signature match cannot certify conjugacy.
The identity and a nontrivial Jordan block at 1 have the same signature.

## Matched null

For K independent tests at α = 1/60 the family error is
1 − (59/60)ᴷ. It exceeds α for every K ≥ 2. The per-test cutoff
1/(60K) gives a union bound of α even without independence.
Any larger cutoff exceeds that budget in the sum bound.
The certificate records thresholds through their commitments for
K ∈ {1, 2, 5, 10, 30}. Each digest covers the UTF-8 string
`matched-null alpha=1/60 K=KVALUE threshold=1/DENOM` with decimal
KVALUE and DENOM = 60K, without a trailing newline. Distinct digests
identify the plans. They do not establish when a plan was chosen.

## Scope of the obstruction

The challenge runs all 16 policies. The controls reject a defective
prototype outright, use biased odds, equate identical vocabularies or
spend the full budget on each of ten tests. Each protected switch fixes
its own failure. Minimality concerns this challenge and these controls.

The separate scalar observation map reads
`(e > 0, e > 1, e ≠ b, e − b > 1/60)`.
At e = 3/2 both b = 1/2 and its rescaling 50/99 yield four positive bits.
No function of those bits distinguishes the two baselines. At e = 103/198
the same shift reduces the gap from 4/198 to 3/198 and flips the last bit.
The blindness is local.

## Verification

The formal package pins version 4.36.0 and imports only `Init`.
Run `./check_audit.sh` from this directory. It compares the full output
of `Audit.lean` with the 97 theorem declarations in source order.
Each declaration must report an empty dependency list. Replay both
`AntiLimitEpistemicGate` and `AntiLimitEpistemicGate.Audit` with
`--fresh` for independent kernel checking.

Run `verify_anti_limit_epistemic_gate.py` with a standard 3.11 or newer
interpreter using `-I -B`, `-I -O -B` and `-I -B -W error`. Each run
checks 97 conditions and writes the same certificate beside the script.
The reported SHA-256 covers the complete file including its final newline.
Check `SHA256SUMS` from this directory after regeneration.
