"""
`aletheia.upstream_reciprocity`: CS-32 (`SOP-23`) Mandatory Reciprocal Upstream
Contribution Gate (Upstream Reciprocity Gap).

Whenever excavating an originating public repository yields verified findings,
bug / stub / vacuity catches, strengthened proofs, or compatible extensions, each
one is owed back to that originating repository as a pull request or a
constructive issue that follows its `CONTRIBUTING.md`, style, and license. Before
any contribution leaves the workspace the gate requires:

  - `is_private == false` on the originating repository (a private origin owes
    nothing publicly and any outbound contribution is a leak),
  - independent verification `PASS` on the finding being contributed,
  - Law-4 attribution and scope tags (oracle class plus scope limits),
  - zero internal identifiers, zero raw host paths, and zero secrets in the
    outbound title and body.

Coverage is measured, not declared (`R7`): `reciprocity_q = contributed / owed`
in exact `fractions.Fraction` arithmetic, and the gate fails closed with
`UPSTREAM_RECIPROCITY_GAP` when it is below the configured rational threshold.

Stdlib-only, pure `int` / `fractions.Fraction`, zero bare asserts, safe across
all R4 isolated Python modes (`-I -B`, `-I -O -B`, `-I -B -W error`).
"""
from __future__ import annotations

from fractions import Fraction
import re
from typing import Any

from aletheia import _strict_zone_b as _zb

__all__ = [
    "MAX_FILE_BYTES",
    "MAX_JSON_DEPTH",
    "MAX_JSON_INT_DIGITS",
    "FINDING_KINDS",
    "CONTRIBUTION_TYPES",
    "ORACLE_CLASSES",
    "WAIVER_CODES",
    "UpstreamReciprocityError",
    "scan_outbound_hygiene",
    "evaluate_upstream_reciprocity",
    "evaluate_upstream_reciprocity_file",
]

MAX_FILE_BYTES = _zb.MAX_FILE_BYTES
MAX_JSON_DEPTH = _zb.MAX_JSON_DEPTH
MAX_JSON_INT_DIGITS = _zb.MAX_JSON_INT_DIGITS

FINDING_KINDS = frozenset({
    "verified_finding",
    "bug_catch",
    "stub_catch",
    "vacuity_catch",
    "strengthened_proof",
    "compatible_extension",
})
CONTRIBUTION_TYPES = frozenset({"pull_request", "issue"})
ORACLE_CLASSES = frozenset({"exact", "sampled", "anchor"})
# Only structural reasons may excuse a verified finding from being sent back.
WAIVER_CODES = frozenset({
    "UPSTREAM_ARCHIVED",
    "UPSTREAM_CONTRIBUTIONS_CLOSED",
    "ALREADY_FIXED_UPSTREAM",
})
_VERIFICATION_PASS = "PASS"
_REPO_SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9._-]+\Z")
_HTTPS_URL_RE = re.compile(r"https://\S+\Z")

# Outbound hygiene: raw host paths, internal track / experiment identifiers, secrets.
_HOST_PATH_RES = (
    ("HOST_PATH_LEAK", re.compile(r"(?<![\w.])/(?:home|Users|root)/[^\s/]+")),
    ("HOST_PATH_LEAK", re.compile(r"\b[A-Za-z]:\\(?:Users|Documents and Settings)\\", re.IGNORECASE)),
    ("HOST_PATH_LEAK", re.compile(r"(?<![\w$])~/[^\s]")),
)
_INTERNAL_ID_RES = (
    ("INTERNAL_ID_LEAK", re.compile(r"\bTrack\s+S\d+")),
    ("INTERNAL_ID_LEAK", re.compile(r"\bEXP[-_][A-Za-z]*\d")),
)
_SECRET_RES = (
    ("SECRET_LEAK", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("SECRET_LEAK", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("SECRET_LEAK", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SECRET_LEAK", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("SECRET_LEAK", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("SECRET_LEAK", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)
_HYGIENE_RES = _HOST_PATH_RES + _INTERNAL_ID_RES + _SECRET_RES


class UpstreamReciprocityError(ValueError):
    """Fail-closed validation error for CS-32 reciprocal upstream contribution checks."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def _require(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise UpstreamReciprocityError(code, message)


def _frac_str(val: Fraction) -> str:
    return f"{val.numerator}/{val.denominator}"


def _require_nonempty_str(val: Any, label: str) -> str:
    _require(type(val) is str and len(val.strip()) > 0, "INVALID_STR", f"{label} must be non-empty str")
    return val


def _require_exact_bool(val: Any, label: str) -> bool:
    _require(type(val) is bool, "INVALID_BOOL", f"{label} must be bool")
    return val


def _to_unit_fraction(val: Any, label: str) -> Fraction:
    if type(val) is int:
        q = Fraction(val, 1)
    elif type(val) is Fraction:
        q = val
    else:
        raise UpstreamReciprocityError("INVALID_FRACTION", f"{label} must be exact int or Fraction")
    _require(Fraction(0, 1) <= q <= Fraction(1, 1), "OUT_OF_RANGE_FRACTION", f"{label} must be in [0, 1]")
    return q


def scan_outbound_hygiene(text: Any, label: str = "text") -> list[str]:
    """Return sorted unique leak codes found in outbound `text` (empty list means clean)."""
    _require(type(text) is str, "INVALID_STR", f"{label} must be str")
    codes: set[str] = set()
    for code, pattern in _HYGIENE_RES:
        if pattern.search(text) is not None:
            codes.add(code)
    return sorted(codes)


def _check_contribution(contrib: Any, origin_repo: str, label: str) -> str:
    _require(type(contrib) is dict, "INVALID_CONTRIBUTION", f"{label} must be a dict")
    ctype = _require_nonempty_str(contrib.get("type"), f"{label}.type")
    _require(ctype in CONTRIBUTION_TYPES, "INVALID_CONTRIBUTION_TYPE", f"{label}.type invalid: {ctype!r}")
    target = _require_nonempty_str(contrib.get("target_repo"), f"{label}.target_repo")
    _require(
        target.lower() == origin_repo.lower(),
        "WRONG_UPSTREAM_TARGET",
        f"{label}.target_repo {target!r} is not the originating repository {origin_repo!r}",
    )
    url = _require_nonempty_str(contrib.get("url"), f"{label}.url")
    _require(_HTTPS_URL_RE.match(url) is not None, "INVALID_CONTRIBUTION_URL", f"{label}.url must be an https URL")
    for flag, code in (
        ("follows_contributing", "CONTRIBUTING_MISMATCH"),
        ("license_compatible", "LICENSE_INCOMPATIBLE"),
        ("law4_attribution", "MISSING_LAW4_ATTRIBUTION"),
    ):
        _require(flag in contrib, code, f"{label}.{flag} missing")
        _require(_require_exact_bool(contrib[flag], f"{label}.{flag}"), code, f"{label}.{flag} must be True")
    oracle = _require_nonempty_str(contrib.get("oracle_class"), f"{label}.oracle_class")
    _require(oracle in ORACLE_CLASSES, "MISSING_LAW4_SCOPE", f"{label}.oracle_class invalid: {oracle!r}")
    scope = contrib.get("scope_limits")
    _require(type(scope) is list and len(scope) > 0, "MISSING_LAW4_SCOPE", f"{label}.scope_limits must be a non-empty list")
    for sidx, item in enumerate(scope):
        _require_nonempty_str(item, f"{label}.scope_limits[{sidx}]")
    title = _require_nonempty_str(contrib.get("title"), f"{label}.title")
    body = _require_nonempty_str(contrib.get("body"), f"{label}.body")
    leaks = scan_outbound_hygiene(title + "\n" + body + "\n" + "\n".join(scope), label)
    _require(len(leaks) == 0, leaks[0] if leaks else "OUTBOUND_LEAK", f"{label} outbound text leaks: {leaks}")
    return ctype


def evaluate_upstream_reciprocity(
    record: Any,
    *,
    min_reciprocity_q: Any = Fraction(1, 1),
) -> dict[str, Any]:
    """
    Validate the CS-32 (`SOP-23`) reciprocal upstream contribution record of one excavation.

    `record` schema:
      - `origin_repo`: `owner/name` slug of the excavated originating repository
      - `is_private`: exact bool, must be checked before any contribution
      - `findings`: list of `{id, kind, verification, contribution?, waiver?}`

    A finding is *owed* upstream when its independent `verification` is `PASS` and it
    carries no structural `waiver`. Every contribution must target the originating
    repository, follow its `CONTRIBUTING.md` and license, carry Law-4 attribution and
    scope, and leak no host paths, internal identifiers, or secrets.
    """
    _require(type(record) is dict, "INVALID_RECORD_TYPE", "record must be a dict")
    min_q = _to_unit_fraction(min_reciprocity_q, "min_reciprocity_q")

    origin = _require_nonempty_str(record.get("origin_repo"), "origin_repo")
    _require(_REPO_SLUG_RE.match(origin) is not None, "INVALID_ORIGIN_REPO", f"origin_repo must be 'owner/name': {origin!r}")
    _require("is_private" in record, "MISSING_PRIVACY_CHECK", "is_private must be verified before contributing")
    is_private = _require_exact_bool(record["is_private"], "is_private")
    findings = record.get("findings")
    _require(type(findings) is list, "MISSING_FINDINGS", "findings must be a list")

    ids: set[str] = set()
    owed = 0
    contributed = 0
    waived = 0
    pending = 0
    by_type = {ctype: 0 for ctype in sorted(CONTRIBUTION_TYPES)}
    gaps: list[str] = []
    for idx, finding in enumerate(findings):
        label = f"findings[{idx}]"
        _require(type(finding) is dict, "INVALID_FINDING", f"{label} must be a dict")
        fid = _require_nonempty_str(finding.get("id"), f"{label}.id")
        _require(fid not in ids, "DUPLICATE_FINDING", f"duplicate finding id {fid!r}")
        ids.add(fid)
        kind = _require_nonempty_str(finding.get("kind"), f"{label}.kind")
        _require(kind in FINDING_KINDS, "INVALID_FINDING_KIND", f"{label}.kind invalid: {kind!r}")
        verdict = _require_nonempty_str(finding.get("verification"), f"{label}.verification")
        has_contrib = "contribution" in finding
        has_waiver = "waiver" in finding
        _require(not (has_contrib and has_waiver), "CONTRIBUTION_WAIVER_CONFLICT", f"{label} has both contribution and waiver")

        if is_private:
            _require(not has_contrib, "PRIVATE_ORIGIN_CONTRIBUTION", f"{label}: origin is private; outbound contribution forbidden")
            continue
        if verdict != _VERIFICATION_PASS:
            _require(not has_contrib, "UNVERIFIED_CONTRIBUTION", f"{label}: verification {verdict!r} is not PASS")
            pending += 1
            continue
        if has_waiver:
            waiver = finding["waiver"]
            _require(type(waiver) is dict, "INVALID_WAIVER", f"{label}.waiver must be a dict")
            wcode = _require_nonempty_str(waiver.get("code"), f"{label}.waiver.code")
            _require(wcode in WAIVER_CODES, "INVALID_WAIVER_CODE", f"{label}.waiver.code invalid: {wcode!r}")
            wurl = _require_nonempty_str(waiver.get("evidence_url"), f"{label}.waiver.evidence_url")
            _require(_HTTPS_URL_RE.match(wurl) is not None, "INVALID_WAIVER_EVIDENCE", f"{label}.waiver.evidence_url must be https")
            waived += 1
            continue
        owed += 1
        if has_contrib:
            by_type[_check_contribution(finding["contribution"], origin, f"{label}.contribution")] += 1
            contributed += 1
        else:
            gaps.append(fid)

    if is_private:
        return {
            "schema": "aletheia.upstream_reciprocity.v1",
            "origin_repo": origin,
            "passed": True,
            "applicable": False,
            "status": "NOT_APPLICABLE_PRIVATE_ORIGIN",
            "findings": len(ids),
            "owed": 0,
            "contributed": 0,
            "reciprocity_q": "1/1",
        }

    recip = Fraction(contributed, owed) if owed > 0 else Fraction(1, 1)
    _require(
        recip >= min_q,
        "UPSTREAM_RECIPROCITY_GAP",
        f"reciprocity {_frac_str(recip)} < {_frac_str(min_q)}; not contributed upstream: {gaps}",
    )
    return {
        "schema": "aletheia.upstream_reciprocity.v1",
        "origin_repo": origin,
        "passed": True,
        "applicable": True,
        "status": "RECIPROCATED" if not gaps else "PARTIAL_ABOVE_THRESHOLD",
        "findings": len(ids),
        "owed": owed,
        "contributed": contributed,
        "contributed_by_type": by_type,
        "waived": waived,
        "pending_verification": pending,
        "gaps": gaps,
        "reciprocity_q": _frac_str(recip),
    }


def evaluate_upstream_reciprocity_file(path: Any, **kwargs: Any) -> dict[str, Any]:
    """Fail-closed regular-file loader and validator for CS-32 reciprocal upstream contribution."""
    raw = _zb.open_regular_file(path, "upstream_reciprocity", err_cls=UpstreamReciprocityError, max_bytes=MAX_FILE_BYTES)
    obj = _zb.parse_strict_json_bytes(
        raw,
        "upstream_reciprocity",
        err_cls=UpstreamReciprocityError,
        max_depth=MAX_JSON_DEPTH,
        max_int_digits=MAX_JSON_INT_DIGITS,
    )
    return evaluate_upstream_reciprocity(obj, **kwargs)
