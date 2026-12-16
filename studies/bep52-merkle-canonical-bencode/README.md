# BEP 52 Merkle trees and BEP 3 canonical bencode

Ahraz Arifuddin

Take a file with five blocks. Its tree has eight leaves. The sixth leaf is 32 zero bytes, and the sibling of the fifth and sixth leaves taken together is the hash of 64 zero bytes. Substituting 32 zero bytes again at that height changes the root.

[BEP 52](https://www.bittorrent.org/beps/bep_0052.html) specifies the missing leaves. In [Merkle.lean](Bep52/Merkle.lean), `collapse` derives the value of any wholly missing subtree from that one convention. For every positive block count, `padding` bounds the complete width between the count and twice the count, exclusive at the upper end. The number of missing leaves is therefore strictly smaller than the number of real leaves.

A path has one sibling per level. Lean stores the outer sibling first and folds on return from the recursive call. Python walks from the leaf up. `complete` needs no hypothesis on the combiner. `sound` fixes the extracted path and index and proves that any leaf producing the same root equals the original leaf. Both `sound` and `rootInjective` assume injectivity on ordered pairs. No fixed-width digest can satisfy that hypothesis over all pairs of digests. The SHA-256 checks below are finite.

## Where the parser stops

[BEP 3](https://www.bittorrent.org/beps/bep_0003.html) gives integers a unique decimal spelling and orders keys by their raw bytes. [Codec.lean](Bep52/Codec.lean) represents integers by their values, checks octet bounds and requires each key to precede the next strictly. The parser reads a candidate using the input length as fuel and checks its spelling against the consumed bytes. In particular, zero has only one spelling.

`roundTrip` quantifies over the rest of the stream. If two canonical encodings followed by arbitrary suffixes give the same bytes, `prefixFree` proves equality of both values and both suffixes. Conversely, `canonicalPrefix` recovers canonicality and the exact byte decomposition from any successful parse. The Python file decoder additionally requires an empty suffix.

## What counts as one level

Start the outer value at depth zero and reject a value on entry if its depth exceeds D. Closing an empty list enters no further value. At D = 32 the parser can therefore open 33 lists and close all 33, but it can only open 32 lists around an integer. The limit is a codec policy chosen for this study.

`cdepth` counts containers. `sdepth` measures the deepest value entry, including an empty container. Dictionary keys belong to the dictionary framing. `separation` handles every empty tower, and `reject` applies to any scalar path through lists and dictionaries. A shallow scalar in one branch says nothing about whether a deeper branch ends in an empty list. `scalarExact` gives equality when a scalar lies under as many containers as the maximum container depth.

## Reproduction

Run in this directory with Lean 4.36.0 and Python 3.11 or newer.

```sh
lake build
lake env leanchecker --fresh Bep52
lake env lean VerifyAxioms.lean | diff -u axiom_audit.log -
python3 -I -B verify_bep52_canonical_bencode.py --check
python3 -I -O -B verify_bep52_canonical_bencode.py --check
python3 -I -B -W error verify_bep52_canonical_bencode.py --check
sha256sum -c SHA256SUMS
```

All 48 named theorems use only Init and report no axioms. The certificate records 37,178 checks. For each file size from 1 through 65 blocks, the verifier hashes 16 KiB blocks with a short final block and compares explicit padding against carrying a missing sibling at each height. It checks every position including padding, flips a bit in each leaf and each sibling separately, and tests path length and index bounds. Codec cases include binary keys and values, malformed numbers, duplicate and descending keys, trailing data and depth limits from 0 through 65. Use `--write` to regenerate the certificate.
