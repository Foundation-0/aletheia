# Proposal: Mandatory Reciprocal Upstream Contribution (`CS-32` / `SOP-23`)

## 1. `CS-32` — Upstream Reciprocity Gap (`aletheia/upstream_reciprocity.py`)
- **Anti-pattern:** an excavation of an originating public repository yields verified findings, bug / stub / vacuity catches, strengthened proofs, or compatible extensions, and they stay in the excavating workspace. The originating repository never learns of the defect or the repair, so the same counterexample is rediscovered and the upstream claim keeps its unrepaired form.
- **`SOP-23` rule:** every such finding is contributed back to the originating public repository as a pull request or a constructive issue that follows its `CONTRIBUTING.md`, style, and license.

## 2. Preconditions Before Any Outbound Contribution
- `is_private == false` is checked on the originating repository (`MISSING_PRIVACY_CHECK`). A private origin owes nothing publicly; any outbound contribution from it fails closed (`PRIVATE_ORIGIN_CONTRIBUTION`) and the record reports `NOT_APPLICABLE_PRIVATE_ORIGIN`.
- Independent verification is exactly `PASS` (`UNVERIFIED_CONTRIBUTION`). Findings that are not yet `PASS` are counted as `pending_verification`, not owed.
- The contribution targets the originating repository itself, not a fork (`WRONG_UPSTREAM_TARGET`). Its URL is bound to that repository: exactly `https://github.com/<owner>/<repo>/{pull|issues}/<n>` (optional `#anchor`), owner/repo matching `origin_repo` case-insensitively and the path kind matching `type` (`CONTRIBUTION_URL_REPO_MISMATCH`, `CONTRIBUTION_URL_TYPE_MISMATCH`); non-https, other hosts, userinfo, ports, queries, percent-escapes, and dot segments fail with `INVALID_CONTRIBUTION_URL`. It records `follows_contributing`, `license_compatible`, and `law4_attribution` as `true`.
- Law-4 scope: an oracle class (`exact` / `sampled` / `anchor`) and a non-empty `scope_limits` list (`MISSING_LAW4_SCOPE`).
- Unknown fields on the record, a finding, a contribution, or a waiver fail closed (`UNKNOWN_FIELD`).
- Outbound hygiene (`scan_outbound_hygiene`) runs on the title, body, scope limits, and URL of every contribution and on the URL and reason of every waiver. Text is NFKC-normalised and hidden format/control code points are stripped before matching (their presence alone is `HIDDEN_UNICODE_LEAK`); identifier patterns are case-insensitive and accept space, `_`, `-`, `.`, `:` separators. Blocked classes:
  - `HOST_PATH_LEAK`: raw unix home/root, macOS temp, WSL, Windows drive-profile and UNC paths, `~/`, `file://` URIs.
  - `INTERNAL_ID_LEAK`: private tracking identifiers of the excavating workspace (`Track S*`, `EXP-*`, `KG-*`, `AUDIT-*`, `#45xx` board refs, with case/separator variants).
  - `METHODOLOGY_ID_LEAK`: published framework codes (`CS-nn`, `SOP-nn`).
  - `SECRET_LEAK`: GitHub (`ghp_`/`gho_`/`github_pat_`), AWS, `sk-`, `hf_`, `AIza`, Slack, JWT, PEM private keys, bearer tokens, and `api_key=`/`token=`/`password=` assignments.
- **Scope of framework identifiers.** `CS-01`…`CS-32` and `SOP-1`…`SOP-23` are public identifiers defined in this repository; this spec, `aletheia/upstream_reciprocity.py`, and `AGENTS.md` name the gate by them exactly as `spec/proposals/CS27_CS29_PORTAL_INTERPOSE_AND_LEAN_AUDIT.md` names `CS-27`…`CS-29`. A third-party upstream payload is a different surface: there they are methodology jargon that means nothing to the receiving maintainers, so `evaluate_upstream_reciprocity` always blocks them. `scan_outbound_hygiene(..., allow_framework_ids=True)` exists only for text addressed to this repository itself; private tracking identifiers, host paths, hidden Unicode, and secrets stay blocked either way.

## 3. Measured Coverage (`R7`)
- A finding is *owed* when its verification is `PASS` and it carries no structural waiver. Waivers are `{code, evidence_url, reason}`, with `code` limited to `UPSTREAM_ARCHIVED`, `UPSTREAM_CONTRIBUTIONS_CLOSED`, and `ALREADY_FIXED_UPSTREAM`, an evidence URL under `https://github.com/<owner>/<repo>` of the originating repository (`WAIVER_EVIDENCE_REPO_MISMATCH`, `INVALID_WAIVER_EVIDENCE`), and a non-empty clean reason. A supplied waiver is validated on every finding, including private-origin and non-`PASS` findings, before any branch skips it.
- $\mathrm{reciprocity}_q = \mathrm{contributed} / \mathrm{owed}$ in exact `fractions.Fraction` arithmetic (`1/1` when nothing is owed). The default threshold is `1/1`; below the threshold the gate fails closed with `UPSTREAM_RECIPROCITY_GAP` and lists the uncontributed finding ids.

## 4. Scope and Limits
- The gate checks a declared contribution record. It does not query the hosting service, so `is_private`, the contribution URL, and the upstream norm flags are attested inputs; URL binding assumes the origin is hosted on github.com; the hygiene scan is a regex screen, not a complete secret scanner, and its identifier patterns are deliberately fail-closed (prose such as `exp 2` or `audit 3` is rejected and must be reworded) (`aletheia safety-scan` remains the authority).
- Opening the pull request or issue still needs the human sign-off required by the publishing discipline in `AGENTS.md` and `prompts/coordinator.md`.

## 5. Verification Alignment (`R1`–`R7`)
Pure Python stdlib, float-free, zero bare asserts, strict Zone-B file loading through `aletheia/_strict_zone_b.py`; `tests/test_cs32_upstream_reciprocity_r5.py` passes under `-I -B`, `-I -O -B`, and `-I -B -W error`, and `aletheia mutate --max-mutants 0` kills every mutant of `aletheia/upstream_reciprocity.py`.
