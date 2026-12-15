---
trigger: glob
globs: "**/*modal*.py"
description: Zero-tolerance Modal profile ahraz-arifuddin lock, idle app list gate, NVML telemetry, and hard spend caps
---

# Modal GPU Execution Guard (`*modal*.py`)

When creating, editing, or running any Modal script (`*modal*.py`):

1. **Profile Lock (Zero-Tolerance):**
   - Use **`--profile ahraz-arifuddin` ONLY**.
   - **NEVER** pass `--profile mlabs`, `--profile=mlabs`, or `MODAL_PROFILE=mlabs` under any circumstance (enforced deterministically by `PreToolUse` deny hook and `aletheia-mcp`).
2. **Preflight & Idle Verification:**
   - Confirm `modal --profile ahraz-arifuddin app list` is clean (`[]` / zero zombie apps) before launching paid GPU compute.
   - Always run a `$0.00` CPU `--dry-run` / `--selftest` first, verify exact wall-clock timeout and dollar ceiling against `cartography/COMPUTE_CREDITS.md`, and obtain explicit authorization before paid GPU execution.
3. **NVML Telemetry & Hard Caps:**
   - Pin explicit `timeout` on every `@app.function(...)`, log live NVML VRAM/utilization/wall-clock telemetry in the JSON receipt, and terminate cleanly on finish so zero idle GPU billing leaks.
