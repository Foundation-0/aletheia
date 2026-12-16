# Antigravity (AGY) Adapter

The Aletheia plugin bundle lives at [`aletheia-research/`](aletheia-research/plugin.json). Antigravity discovers it once it is installed into a workspace's `.agents/plugins/` or the global plugins folder, providing:

- **Always-active global/workspace rule:** `rules/AGENTS.md` (The 5 Operational Laws)
- **Discoverable research skill:** `skills/aletheia-research/SKILL.md` (Swarm architecture, 4-phase single-agent loop, CLI commands, anti-pattern guards)
- **Compact reference sheet:** `skills/aletheia-research/references/QUICK_REFERENCE.md`
- **Breakthrough auto-peel hook:** `hooks.json` (`aletheia-breakthrough-autopeel`) + `scripts/breakthrough_autopeel_check.py`, which prompts a `SOP-27` Why-Peel once for each new `N1`/`N2`/`B2+` receipt
- **PDF layout gate:** `scripts/pdf_layout_audit.py`, which checks edge bleed, column span, overfull boxes and LaTeX source hygiene before a preprint upload (see `references/BREAKTHROUGH_AUTOPEEL_AND_PDF_GATE.md`)

## Option 1 — Automated CLI Install (Recommended)

```bash
# Preview first
python3 -m aletheia install --target antigravity --dry-run

# Install into ./.agents/plugins/aletheia-research/ (pass --dest <dir> for ~/.gemini/config/plugins/aletheia-research/)
python3 -m aletheia install --target antigravity
```

## Option 2 — Workspace-Scoped Install (Per Repository)

Copy the `adapters/antigravity/aletheia-research/` folder into any target repository's `.agents/plugins/` so every contributor or remote machine cloning that repo inherits Aletheia automatically:

```bash
mkdir -p /path/to/target-repo/.agents/plugins
cp -r adapters/antigravity/aletheia-research /path/to/target-repo/.agents/plugins/
```

## Option 3 — Global Manual Install (All Projects on This Machine)

```bash
mkdir -p ~/.gemini/config/plugins
cp -r adapters/antigravity/aletheia-research ~/.gemini/config/plugins/aletheia-research
```

To enable globally, ensure `"aletheia-research"` is listed as enabled in `~/.gemini/config/settings.json` (if your Antigravity profile uses an explicit plugin allowlist).

## Swarm Role Templates for Antigravity

When spawning an Antigravity swarm (`swarm{action:"add", ...}`), pair this plugin with the modular briefs in [`../../prompts/`](../../prompts/coordinator.md):
- `portal-keeper` ([`../../prompts/portal-keeper.md`](../../prompts/portal-keeper.md)) — stays active across all rounds
- `<domain>-probe` ([`../../prompts/domain-probe.md`](../../prompts/domain-probe.md)) — real upstream tests, zero proxy substitution
- `synthesizer` ([`../../prompts/synthesizer.md`](../../prompts/synthesizer.md)) — exact cross-domain operator bridges
- `verifier` ([`../../prompts/verifier-tomography.md`](../../prompts/verifier-tomography.md)) — zero-shared-code adversarial tomography
- `peer-weaver` ([`../../prompts/peer-weaver.md`](../../prompts/peer-weaver.md)) — live peer PR mapping & Wave 2+ handoff
