# Proposal: Mandatory Reciprocal Upstream Contribution (`CS-32` / `SOP-23`)

## 1. `CS-32` — Upstream Reciprocity Gap (`aletheia/upstream_reciprocity.py`)
- **Anti-pattern:** an excavation of an originating public repository yields verified findings, bug / stub / vacuity catches, strengthened proofs, or compatible extensions, and they stay in the excavating workspace. The originating repository never learns of the defect or the repair, so the same counterexample is rediscovered and the upstream claim keeps its unrepaired form.
- **`SOP-23` rule:** every such finding is contributed back to the originating public repository as a pull request or a constructive issue that follows its `CONTRIBUTING.md`, style, and license.

## 2. Preconditions Before Any Outbound Contribution
- `is_private == false` is checked on the originating repository (`MISSING_PRIVACY_CHECK`). A private origin owes nothing publicly; any outbound contribution from it fails closed (`PRIVATE_ORIGIN_CONTRIBUTION`) and the record reports `NOT_APPLICABLE_PRIVATE_ORIGIN`.
- Independent verification is exactly `PASS` (`UNVERIFIED_CONTRIBUTION`). Findings that are not yet `PASS` are counted as `pending_verification`, not owed.
- The contribution targets the originating repository itself, not a fork (`WRONG_UPSTREAM_TARGET`), and records `follows_contributing`, `license_compatible`, and `law4_attribution` as `true`.
- Law-4 scope: an oracle class (`exact` / `sampled` / `anchor`) and a non-empty `scope_limits` list (`MISSING_LAW4_SCOPE`).
- Outbound title, body, and scope text carry zero raw host paths (`HOST_PATH_LEAK`), zero internal track or experiment identifiers (`INTERNAL_ID_LEAK`), and zero credential-shaped strings (`SECRET_LEAK`); see `scan_outbound_hygiene`.

## 3. Measured Coverage (`R7`)
- A finding is *owed* when its verification is `PASS` and it carries no structural waiver. Waivers are limited to `UPSTREAM_ARCHIVED`, `UPSTREAM_CONTRIBUTIONS_CLOSED`, and `ALREADY_FIXED_UPSTREAM`, each with an `https` evidence URL.
- $\mathrm{reciprocity}_q = \mathrm{contributed} / \mathrm{owed}$ in exact `fractions.Fraction` arithmetic (`1/1` when nothing is owed). The default threshold is `1/1`; below the threshold the gate fails closed with `UPSTREAM_RECIPROCITY_GAP` and lists the uncontributed finding ids.

## 4. Scope and Limits
- The gate checks a declared contribution record. It does not query the hosting service, so `is_private`, the contribution URL, and the upstream norm flags are attested inputs; the hygiene scan is a regex screen, not a complete secret scanner (`aletheia safety-scan` remains the authority).
- Opening the pull request or issue still needs the human sign-off required by the publishing discipline in `AGENTS.md` and `prompts/coordinator.md`.

## 5. Verification Alignment (`R1`–`R7`)
Pure Python stdlib, float-free, zero bare asserts, strict Zone-B file loading through `aletheia/_strict_zone_b.py`; `tests/test_cs32_upstream_reciprocity_r5.py` passes under `-I -B`, `-I -O -B`, and `-I -B -W error`, and `aletheia mutate --max-mutants 0` kills every mutant of `aletheia/upstream_reciprocity.py`.
