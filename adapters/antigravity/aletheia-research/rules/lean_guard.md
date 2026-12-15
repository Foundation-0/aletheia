---
trigger: glob
globs: "**/*.lean"
description: Pure-Init Lean 4.36.0 proof invariants, zero sorry/axioms, leanchecker --fresh RC=0, and poolboy serialization
---

# Lean 4 Verification Guard (`*.lean`)

When creating or editing any `.lean` file:

1. **Pure-`Init` Lean `4.36.0` Discipline:**
   - Prefer zero-dependency `Init`-only modules (`packages = []` in `lakefile.toml`) whenever the theorem does not strictly require Mathlib.
   - Zero `sorry`, zero `admit`, zero custom `axiom` declarations (`#print axioms <thm>` must show literal `[]` or standard `[propext, Classical.choice, Quot.sound]` only when classical choice is explicitly disclosed).
   - Zero `@[implemented_by]`, `@[extern]`, `@[init]`/`@[builtin_init]`, `unsafe`, `dbg_trace`, or `panic!` shortcuts in proof modules.
2. **Poolboy Serialization (`K-06`):**
   - Always gate `lake build` and `leanchecker --fresh` through `host_resource_guard.py --pool lean --wait-seconds 15 --exec -- ...` (max `2` concurrent Lean builds host-wide) or call the `lean_verify` tool on `aletheia-mcp`.
3. **Fresh Kernel Check Before Claiming `[done]`:**
   - Run `$HOME/.local/bin/leanchecker --fresh` (`RC=0`) on the compiled `.olean` environment and record exact theorem counts, axiom prints, and SHA-256 receipts.
