---
trigger: glob
globs: "**/README.md, **/hf-releases/**"
description: Mandatory apros voice (SOP-24), SOP-13 Hugging Face verification gates, and zero internal IDs or host paths
---

# External Writing & Release Guard (`README.md`, `**/hf-releases/**`)

When authoring or updating any public `README.md`, PR description, or Hugging Face release artifact under `hf-releases/`:

1. **Mandatory `apros` Voice (`SOP-24`):**
   - Load and apply the `apros` skill (`$HOME/.agents/skills/apros/SKILL.md`) before drafting or editing external-facing prose.
   - Zero AI-tell openers, zero em-dash bloat, zero outcome forecasting, zero unverified claims.
2. **Hugging Face Release Gate (`SOP-13`):**
   - Load `aletheia-hf-publish` and run `publish_hf_artifact.sh --dry-run` (all 8 gates PASS) before any live Hub upload under `ahrazzle/...`.
3. **Zero Leaks & Clean Public Identifiers:**
   - Zero internal swarm IDs, board `#seq` numbers, internal SOP codes, or private track labels in public READMEs/model cards unless contextually defined for external readers.
   - Zero unix home-directory path literals, zero `chabi/` secrets/tokens, zero Meta `HOLD_PRIVATE_TOS` raw data, and `WEIGHTS=0` in Git repositories.
