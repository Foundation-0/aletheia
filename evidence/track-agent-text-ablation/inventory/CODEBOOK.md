# Claim classification codebook (agent-facing text audit, Foundation-0/aletheia)

Repo: the Aletheia checkout at the base commit (read-only). It is a zero-dependency Python CLI (`python3 -m aletheia ...`)
that ships a research methodology ("The Aletheia Method") as installable agent adapters, role prompts, a spec,
and domain packs. Two audiences read its text:
- `this_repo`: an agent or contributor changing THIS repository (code in aletheia/, tests/, CI).
- `downstream`: a research agent in ANOTHER repo where the method was installed (`aletheia install`), running
  research expeditions (cartography/frontier_portals.md, verification/AUDIT_LOG.md, etc. exist only there).

Classify every unit (one bullet / paragraph / table row / code block / heading / section) into exactly ONE class:

- STRUCTURE: heading, front matter, table header, pure navigation/link list. No claim.
- RESTATES: the claim restates something already encoded elsewhere, so deleting it loses nothing:
    restates=code  -> behaviour/flags/defaults already in code or `--help` (see enforcement catalog CLI list)
    restates=ci    -> rule already mechanically enforced by CI, tests, or `audit-check` (name the mechanism)
    restates=doc   -> near-verbatim duplicate of another doc (dup_share/dup_with fields help; name the canonical file)
- ENFORCEABLE: a rule a machine could check (lint, test, typed API, CI step, schema) but nothing enforces it today.
  Name the concrete check in `proposed_check` (e.g. "test: every `aletheia <sub> --flag` in docs exists in argparse").
- JUDGMENT: an irreducible judgment call no automated check can decide (e.g. "steelman before falsifying",
  "disclose AI authorship in PRs"). Set `concise` true/false (could it be said in <= 1 short sentence?).
- FACT: a factual/descriptive claim about the product or evidence (counts, provenance, history, rationale),
  not an instruction. Note whether a test already binds it (`bound_by`).

Also set `audience` (this_repo | downstream | both).

Rules of evidence: decide RESTATES/ENFORCEABLE only after checking the code/CI (grep aletheia/, tests/, .github/).
Do not guess: if unsure between RESTATES and ENFORCEABLE, open the code. Keep `note` <= 25 words.

Output: ONE JSON object written to the path you are given, mapping unit id -> record:
{"<id>": {"sha256": "<copied from input>", "class": "...", "audience": "...", "restates": "code|ci|doc|",
  "enforced_by": "<mechanism or canonical file, else empty>", "proposed_check": "<if ENFORCEABLE>",
  "concise": true|false|null, "note": "..."}}
Every input unit must appear exactly once; copy sha256 verbatim.
