# Claim-to-Witness Tomography

Author: Ahraz Arifuddin

A research bundle makes claims in prose, in certificates and in proofs. Each claim should be backed by a specific file. This study checks that binding mechanically: `aletheia pctw-check` reads a claim manifest, opens the named witness files, and reports one finding for every claim the bytes on disk do not support.

The checker never imports, executes or compiles a witness. Lean and Python sources are read as text. Python is parsed with `ast`; Lean goes through a lexer that understands nested block comments, strings, raw strings and char literals. Every quantitative comparison uses `fractions.Fraction`, and the manifest loader rejects floats.

## What a manifest can claim

| Claim type | What is checked |
|---|---|
| `json_exact` | value at a JSON path equals the expected value (no bool/int confusion) |
| `json_fraction` | value at a JSON path equals an exact rational |
| `lean_witness` | theorem count and names, no `sorry`/`axiom`/`admit`/`native_decide` and similar in code, imports restricted to `Init` or an allow-list |
| `python_witness` | no bare `assert`, stdlib-only imports, no unseeded clocks or randomness |
| `prose_binding` | a tagged number in README prose matches its witness value |
| `rational_identity` | a weighted sum of witness values on one side equals the other, exactly |

Witnesses may also carry a SHA-256 pin, and a bundle `SHA256SUMS` file is verified when present. Paths that escape the bundle are rejected.

## Results

`verify_pctw_tomography.py` produces `PCTW_TOMOGRAPHY_CERT.json`:

- 3/3 positive synthetic bundles pass with zero findings.
- 12/12 single-fault mutants are killed, one per finding class: SHA mismatch, missing witness, path traversal, JSON value mismatch, theorem count mismatch, forbidden Lean token (two variants), Lean import violation, bare assert, non-stdlib import, nondeterminism, and prose drift with a broken rational identity.
- 14/14 structural controls fail closed. Malformed manifests and unreadable witnesses yield `MANIFEST_INVALID` or `WITNESS_UNREADABLE`; none pass and none raise.
- 16/16 lexer cases. Forbidden words and theorem keywords hidden in comments, nested comments, strings, raw strings and char literals are ignored; the same words in code are caught.
- Real bundles. The tangential-aperture formal study in this repository passes against its manifest in `manifests/`, and planting a single `sorry` theorem in it is caught. The `aletheia/pctw.py` engine passes its own Python witness checks.

The certificate holds no absolute paths and no timings. It is byte-identical under all three interpreter modes.

## Reproduce

```bash
cd studies/pctw_tomography
python3 -I -B      verify_pctw_tomography.py --check
python3 -I -O -B   verify_pctw_tomography.py --check
python3 -I -B -W error verify_pctw_tomography.py --check
sha256sum -c SHA256SUMS
```

Each run exits 0 only if every check passes and the output matches the committed certificate. Use `--write` to regenerate it after an intentional change.

To audit your own bundle:

```bash
aletheia pctw-check path/to/bundle --manifest path/to/manifest.json --json
```

Exit code 0 means every claim is backed, 1 means at least one finding, and 2 means the inputs could not be loaded.
