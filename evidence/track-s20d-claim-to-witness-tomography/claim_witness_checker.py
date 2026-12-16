"""Executable Claim-to-Witness Binding Operator (aletheia v2.1) & Shared-Nullspace Tomography.

Pure Python 3 stdlib, exact Z/Q arithmetic only (zero floats on trust paths),
zero bare asserts, and full Zone-B strict I/O hardening.

Closes the empirical shared-AI blind spot (intersection of kernels across 11 AI
verifier families) exposed by 6 live external reviews on Moissanite-Labs/siliquant
(#24, #26, #28, #31, #35, #36) across three orthogonal executable pillars:
  1. Quantitative Prose-to-Artifact Binding (bpw slot packing, ranges, C tables, invariants)
  2. Operator, Spec & Attribution Provenance Typing (surrogates, cross-experiment, spec, scope)
  3. Semantic Destruction Sensitivity Gate (Law 2b anti-hollow witness verification)
"""

from __future__ import annotations

import copy
from fractions import Fraction
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any, Callable

MAX_JSON_DEPTH = 64
MAX_JSON_BYTES = 2_000_000
MAX_INT_BITS = 2048
MAX_INT_DIGITS = 620

_HEX64_CHARS = frozenset("0123456789abcdef")
_OPERATOR_PROVENANCE = frozenset(("exact_operator", "surrogate_operator"))
_METRIC_PROVENANCE = frozenset((
    "same_experiment_measurement",
    "cross_experiment_anchor",
    "unmeasured_hypothesis",
))
_SCOPE_TIERS: dict[str, int] = {
    "research_prototype": 1,
    "ctypes_benchmark_harness": 2,
    "packed_file_integration": 3,
    "production_deployment": 4,
}


class ClaimWitnessError(ValueError):
    """Fail-closed error carrying a stable machine-readable error code."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def _require_valid_utf8_str(val: Any, field: str) -> str:
    if type(val) is not str:
        raise ClaimWitnessError("INVALID_STR_TYPE", f"{field} must be exact str")
    try:
        val.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ClaimWitnessError("INVALID_UTF8_SURROGATE", f"{field} contains unpaired surrogate") from exc
    return val


def require_str(val: Any, field: str, *, non_empty: bool = False) -> str:
    s = _require_valid_utf8_str(val, field)
    if non_empty and len(s) == 0:
        raise ClaimWitnessError("EMPTY_STR", f"{field} must be non-empty")
    return s


def require_bool(val: Any, field: str) -> bool:
    if type(val) is not bool:
        raise ClaimWitnessError("INVALID_BOOL_TYPE", f"{field} must be exact bool")
    return val


def require_int(
    val: Any,
    field: str,
    *,
    min_value: int | None = None,
    max_value: int | None = None,
    max_bits: int = MAX_INT_BITS,
) -> int:
    if type(val) is not int:
        raise ClaimWitnessError("INVALID_INT_TYPE", f"{field} must be exact int")
    bits = val.bit_length()
    if bits > max_bits:
        raise ClaimWitnessError(
            "INT_BIT_LIMIT_EXCEEDED",
            f"{field} has {bits} bits, exceeding limit {max_bits}",
        )
    if min_value is not None and val < min_value:
        raise ClaimWitnessError("INT_BELOW_MIN", f"{field} below minimum bound")
    if max_value is not None and val > max_value:
        raise ClaimWitnessError("INT_ABOVE_MAX", f"{field} above maximum bound")
    return val


def _parse_bounded_int_str(token: str, field: str) -> int:
    s = _require_valid_utf8_str(token, field)
    if len(s) == 0:
        raise ClaimWitnessError("INVALID_INT_LITERAL", f"{field} empty integer literal")
    digits = s[1:] if s[0] == "-" else s
    if len(digits) == 0 or not digits.isascii() or not digits.isdigit():
        raise ClaimWitnessError("INVALID_INT_LITERAL", f"{field} invalid ASCII integer literal")
    if len(digits) > MAX_INT_DIGITS:
        raise ClaimWitnessError(
            "INT_DIGIT_LIMIT_EXCEEDED",
            f"{field} has {len(digits)} digits, exceeding limit {MAX_INT_DIGITS}",
        )
    return require_int(int(s), field)


def require_exact_fraction(val: Any, field: str) -> Fraction:
    if type(val) is int:
        return Fraction(require_int(val, field), 1)
    if type(val) is Fraction:
        num = require_int(val.numerator, f"{field}.numerator")
        den = require_int(val.denominator, f"{field}.denominator", min_value=1)
        return Fraction(num, den)
    if type(val) is str:
        s = _require_valid_utf8_str(val, field)
        parts = s.split("/")
        if len(parts) == 1:
            return Fraction(_parse_bounded_int_str(parts[0], field), 1)
        if len(parts) == 2:
            num = _parse_bounded_int_str(parts[0], f"{field}.numerator")
            den = _parse_bounded_int_str(parts[1], f"{field}.denominator")
            if den <= 0:
                raise ClaimWitnessError("NON_POSITIVE_DENOMINATOR", f"{field} denominator must be > 0")
            return Fraction(num, den)
        raise ClaimWitnessError("INVALID_FRACTION_STR", f"{field} invalid rational format")
    raise ClaimWitnessError("INVALID_FRACTION_TYPE", f"{field} must be int, Fraction, or rational str")


def fmt_q(val: Fraction) -> str:
    q = require_exact_fraction(val, "rational")
    if q.denominator == 1:
        return str(q.numerator)
    return f"{q.numerator}/{q.denominator}"


def require_hex64_ascii(val: Any, field: str) -> str:
    s = _require_valid_utf8_str(val, field)
    if len(s) != 64:
        raise ClaimWitnessError("INVALID_HEX64_LEN", f"{field} must be exactly 64 hex chars")
    for ch in s:
        if ch not in _HEX64_CHARS:
            raise ClaimWitnessError("INVALID_HEX64_CHAR", f"{field} must be lowercase ASCII hex")
    return s


def constant_time_hex64_equal(left: Any, right: Any, field: str = "digest") -> bool:
    a = require_hex64_ascii(left, f"{field}.left")
    b = require_hex64_ascii(right, f"{field}.right")
    return hmac.compare_digest(a.encode("ascii"), b.encode("ascii"))


def require_exact_dict(val: Any, field: str) -> dict[str, Any]:
    if type(val) is not dict:
        raise ClaimWitnessError("INVALID_DICT_TYPE", f"{field} must be exact dict")
    for k in val:
        _require_valid_utf8_str(k, f"{field}.key")
    return val


def require_exact_list(val: Any, field: str, *, non_empty: bool = False) -> list[Any]:
    if type(val) is not list:
        raise ClaimWitnessError("INVALID_LIST_TYPE", f"{field} must be exact list")
    if non_empty and len(val) == 0:
        raise ClaimWitnessError("EMPTY_LIST", f"{field} must be non-empty")
    return val


def validate_json_value(obj: Any, *, max_depth: int = MAX_JSON_DEPTH) -> None:
    """Iteratively validate exact JSON-compatible tree (zero floats, bounded depth/ints, valid UTF-8)."""
    depth_limit = require_int(max_depth, "max_depth", min_value=1, max_value=MAX_JSON_DEPTH)
    stack: list[tuple[Any, int]] = [(obj, 0)]
    while stack:
        cur, depth = stack.pop()
        if depth > depth_limit:
            raise ClaimWitnessError("JSON_DEPTH_EXCEEDED", f"nesting exceeds depth {depth_limit}")
        t = type(cur)
        if cur is None or t is bool:
            continue
        if t is int:
            require_int(cur, "json.int")
            continue
        if t is str:
            _require_valid_utf8_str(cur, "json.str")
            continue
        if t is list:
            for item in cur:
                stack.append((item, depth + 1))
            continue
        if t is dict:
            for k, v in cur.items():
                _require_valid_utf8_str(k, "json.key")
                stack.append((v, depth + 1))
            continue
        raise ClaimWitnessError("UNSUPPORTED_JSON_TYPE", f"unsupported type {t.__name__}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        _require_valid_utf8_str(k, "json.key")
        if k in out:
            raise ClaimWitnessError("JSON_DUPLICATE_KEY", f"duplicate JSON key: {k}")
        out[k] = v
    return out


def _reject_float_literal(raw: str) -> Any:
    raise ClaimWitnessError("JSON_FLOAT_FORBIDDEN", f"float literal forbidden: {raw}")


def _reject_constant_literal(raw: str) -> Any:
    raise ClaimWitnessError("JSON_CONSTANT_FORBIDDEN", f"non-standard JSON constant forbidden: {raw}")


def _bounded_json_int(raw: str) -> int:
    return _parse_bounded_int_str(raw, "json.int")


def parse_strict_json_text(
    raw_text: str,
    *,
    require_object: bool = True,
    max_depth: int = MAX_JSON_DEPTH,
    max_bytes: int = MAX_JSON_BYTES,
) -> Any:
    text = _require_valid_utf8_str(raw_text, "raw_text")
    byte_limit = require_int(max_bytes, "max_bytes", min_value=1, max_value=MAX_JSON_BYTES)
    if len(text.encode("utf-8")) > byte_limit:
        raise ClaimWitnessError("JSON_TOO_LARGE", f"JSON text exceeds {byte_limit} bytes")
    try:
        obj = json.loads(
            text,
            object_pairs_hook=_reject_duplicate_keys,
            parse_float=_reject_float_literal,
            parse_int=_bounded_json_int,
            parse_constant=_reject_constant_literal,
        )
    except ClaimWitnessError:
        raise
    except (json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ClaimWitnessError("JSON_SYNTAX_ERROR", str(exc)) from exc
    validate_json_value(obj, max_depth=max_depth)
    if require_object and type(obj) is not dict:
        raise ClaimWitnessError("JSON_ROOT_NOT_OBJECT", "top-level JSON payload must be an object")
    return obj


def canonical_json_bytes(obj: Any) -> bytes:
    validate_json_value(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(obj)).hexdigest()


def require_no_symlink_path(path: Path) -> None:
    if not isinstance(path, Path):
        raise ClaimWitnessError("INVALID_PATH_TYPE", "path must be a pathlib.Path")
    raw_s = _require_valid_utf8_str(str(path), "path")
    if "\x00" in raw_s:
        raise ClaimWitnessError("INVALID_PATH_NUL", "NUL byte forbidden in path")
    if path.is_symlink():
        raise ClaimWitnessError("SYMLINK_FORBIDDEN", "symlink target path forbidden")
    for parent in path.parents:
        if parent.is_symlink():
            raise ClaimWitnessError("SYMLINK_ANCESTOR_FORBIDDEN", "symlink ancestor forbidden")


def read_strict_utf8_file(path: Path, *, max_bytes: int = MAX_JSON_BYTES) -> tuple[bytes, str]:
    require_no_symlink_path(path)
    byte_limit = require_int(max_bytes, "max_bytes", min_value=1, max_value=MAX_JSON_BYTES)
    if not path.is_file():
        raise ClaimWitnessError("FILE_NOT_FOUND", "regular file not found")
    if path.stat().st_size > byte_limit:
        raise ClaimWitnessError("FILE_TOO_LARGE", f"file exceeds {byte_limit} bytes")
    raw = path.read_bytes()
    if b"\r" in raw:
        raise ClaimWitnessError("CR_LINE_ENDINGS_FORBIDDEN", "CR/CRLF line endings forbidden")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ClaimWitnessError("INVALID_UTF8", f"invalid UTF-8: {exc}") from exc
    return raw, text


# ---------------------------------------------------------------------------
# Pillar 1: Quantitative Prose-to-Artifact Binding
# ---------------------------------------------------------------------------


def _check_slot_packing_bpw(rec: dict[str, Any]) -> dict[str, Any]:
    bid = require_str(rec.get("id"), "binding.id", non_empty=True)
    n_values = require_int(rec.get("n_values"), "n_values", min_value=1)
    kept_values = require_int(rec.get("kept_values"), "kept_values", min_value=0, max_value=n_values)
    kept_bits = require_int(rec.get("kept_bits_per_val"), "kept_bits_per_val", min_value=1)
    block_size = require_int(rec.get("rest_block_size"), "rest_block_size", min_value=1)
    block_bits = require_int(rec.get("rest_bits_per_block"), "rest_bits_per_block", min_value=1)
    group_size = require_int(rec.get("scale_group_size"), "scale_group_size", min_value=1)
    scale_bits = require_int(rec.get("scale_bits_per_slot"), "scale_bits_per_slot", min_value=0)
    extra_bits = require_int(rec.get("extra_header_bits", 0), "extra_header_bits", min_value=0)
    claimed_bpw = require_exact_fraction(rec.get("claimed_bpw"), "claimed_bpw")

    rest_values = n_values - kept_values
    if rest_values % block_size != 0:
        raise ClaimWitnessError("NON_DIVISIBLE_REST_BLOCK", "rest_values must be divisible by rest_block_size")
    rest_blocks = rest_values // block_size
    scale_slots = (n_values + group_size - 1) // group_size
    actual_bits = (
        kept_values * kept_bits
        + rest_blocks * block_bits
        + scale_slots * scale_bits
        + extra_bits
    )
    actual_bpw = Fraction(actual_bits, n_values)
    delta = claimed_bpw - actual_bpw
    passed = claimed_bpw == actual_bpw
    reasons = [] if passed else ["PROSE_BPW_ARITHMETIC_MISMATCH"]
    return {
        "id": bid,
        "kind": "slot_packing_bpw",
        "passed": passed,
        "reasons": reasons,
        "claimed_bpw": fmt_q(claimed_bpw),
        "actual_bpw": fmt_q(actual_bpw),
        "delta_bpw": fmt_q(delta),
        "allocated_scale_slots": scale_slots,
    }


def _check_integer_range_binding(rec: dict[str, Any]) -> dict[str, Any]:
    bid = require_str(rec.get("id"), "binding.id", non_empty=True)
    c_cnt = require_int(rec.get("claimed_count"), "claimed_count", min_value=1)
    c_min = require_int(rec.get("claimed_min"), "claimed_min")
    c_max = require_int(rec.get("claimed_max"), "claimed_max", min_value=c_min)
    a_cnt = require_int(rec.get("artifact_count"), "artifact_count", min_value=1)
    a_min = require_int(rec.get("artifact_min"), "artifact_min")
    a_max = require_int(rec.get("artifact_max"), "artifact_max", min_value=a_min)

    reasons: list[str] = []
    if c_cnt != a_cnt:
        reasons.append("PROSE_COUNT_MISMATCH")
    if c_min != a_min or c_max != a_max:
        reasons.append("PROSE_RANGE_MISMATCH")
    return {
        "id": bid,
        "kind": "integer_range_binding",
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "claimed": [c_cnt, c_min, c_max],
        "artifact": [a_cnt, a_min, a_max],
    }


def _check_c_allocation_table(rec: dict[str, Any]) -> dict[str, Any]:
    bid = require_str(rec.get("id"), "binding.id", non_empty=True)
    claimed_hot = require_int(rec.get("claimed_hot_bytes"), "claimed_hot_bytes", min_value=0)
    arrays = require_exact_list(rec.get("allocated_arrays"), "allocated_arrays", non_empty=True)

    actual_hot = 0
    actual_total = 0
    seen_names: set[str] = set()
    for idx, entry in enumerate(arrays):
        item = require_exact_dict(entry, f"allocated_arrays[{idx}]")
        name = require_str(item.get("name"), f"allocated_arrays[{idx}].name", non_empty=True)
        if name in seen_names:
            raise ClaimWitnessError("DUPLICATE_ARRAY_NAME", f"duplicate array {name}")
        seen_names.add(name)
        nbytes = require_int(item.get("bytes"), f"allocated_arrays[{idx}].bytes", min_value=1)
        is_hot = require_bool(item.get("hot_read"), f"allocated_arrays[{idx}].hot_read")
        actual_total += nbytes
        if is_hot:
            actual_hot += nbytes

    reasons: list[str] = []
    if claimed_hot != actual_hot:
        reasons.append("C_HOT_FOOTPRINT_MISMATCH")

    cache_fit_checked = False
    actual_fits_cache: bool | None = None
    if "claimed_cache_limit_bytes" in rec or "claimed_fits_cache" in rec:
        limit = require_int(rec.get("claimed_cache_limit_bytes"), "claimed_cache_limit_bytes", min_value=1)
        claimed_fits = require_bool(rec.get("claimed_fits_cache"), "claimed_fits_cache")
        cache_fit_checked = True
        actual_fits_cache = actual_hot <= limit
        if claimed_fits != actual_fits_cache:
            reasons.append("CACHE_FIT_CLAIM_MISMATCH")

    return {
        "id": bid,
        "kind": "c_allocation_table",
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "claimed_hot_bytes": claimed_hot,
        "actual_hot_bytes": actual_hot,
        "actual_total_bytes": actual_total,
        "omitted_hot_bytes": actual_hot - claimed_hot,
        "cache_fit_checked": cache_fit_checked,
        "actual_fits_cache": actual_fits_cache,
    }


def _check_prose_invariant_binding(rec: dict[str, Any]) -> dict[str, Any]:
    bid = require_str(rec.get("id"), "binding.id", non_empty=True)
    rule = require_str(rec.get("rule"), "rule", non_empty=True)
    if rule != "min_non_whitespace_chars":
        raise ClaimWitnessError("UNKNOWN_INVARIANT_RULE", f"unsupported rule: {rule}")
    threshold = require_int(rec.get("threshold"), "threshold", min_value=1)
    sample = require_str(rec.get("sample_input"), "sample_input")
    code_admitted = require_bool(rec.get("code_admitted"), "code_admitted")

    non_ws = sum(1 for ch in sample if not ch.isspace())
    prose_admits = non_ws >= threshold
    passed = code_admitted == prose_admits
    reasons = [] if passed else ["PROSE_INVARIANT_MISMATCH"]
    return {
        "id": bid,
        "kind": "prose_invariant_binding",
        "passed": passed,
        "reasons": reasons,
        "non_whitespace_chars": non_ws,
        "prose_admits": prose_admits,
        "code_admitted": code_admitted,
    }


def verify_prose_artifact_bindings(bindings: list[dict[str, Any]]) -> dict[str, Any]:
    """Pillar 1: Verify exact quantitative bindings between prose claims and code/cert artifacts."""
    items = require_exact_list(bindings, "bindings", non_empty=True)
    results: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        rec = require_exact_dict(raw, f"bindings[{idx}]")
        kind = require_str(rec.get("kind"), f"bindings[{idx}].kind", non_empty=True)
        if kind == "slot_packing_bpw":
            results.append(_check_slot_packing_bpw(rec))
        elif kind == "integer_range_binding":
            results.append(_check_integer_range_binding(rec))
        elif kind == "c_allocation_table":
            results.append(_check_c_allocation_table(rec))
        elif kind == "prose_invariant_binding":
            results.append(_check_prose_invariant_binding(rec))
        else:
            raise ClaimWitnessError("UNKNOWN_BINDING_KIND", f"unknown binding kind: {kind}")
    failed_ids = [r["id"] for r in results if not r["passed"]]
    return {
        "pillar": "pillar1_prose_artifact_binding",
        "passed": len(failed_ids) == 0,
        "checked_count": len(results),
        "failed_count": len(failed_ids),
        "failed_ids": failed_ids,
        "results": results,
    }


# ---------------------------------------------------------------------------
# Pillar 2: Operator, Spec & Attribution Provenance Typing
# ---------------------------------------------------------------------------


def _check_operator_equivalence(rec: dict[str, Any]) -> dict[str, Any]:
    cid = require_str(rec.get("id"), "claim.id", non_empty=True)
    c_op = require_str(rec.get("claimed_operator"), "claimed_operator", non_empty=True)
    c_prov = require_str(rec.get("claimed_provenance"), "claimed_provenance", non_empty=True)
    w_op = require_str(rec.get("witness_operator"), "witness_operator", non_empty=True)
    w_prov = require_str(rec.get("witness_provenance"), "witness_provenance", non_empty=True)
    if c_prov not in _OPERATOR_PROVENANCE:
        raise ClaimWitnessError("UNKNOWN_OPERATOR_PROVENANCE", f"invalid claimed_provenance: {c_prov}")
    if w_prov not in _OPERATOR_PROVENANCE:
        raise ClaimWitnessError("UNKNOWN_OPERATOR_PROVENANCE", f"invalid witness_provenance: {w_prov}")
    claims_grad = require_bool(rec.get("claims_gradient_coverage"), "claims_gradient_coverage")
    witness_grad = require_bool(rec.get("witness_has_gradient_coverage"), "witness_has_gradient_coverage")
    claims_causal = require_bool(rec.get("claims_causal_impossibility"), "claims_causal_impossibility")
    dist_only = require_bool(
        rec.get("witness_proves_only_distributional_symmetry"),
        "witness_proves_only_distributional_symmetry",
    )

    reasons: list[str] = []
    if c_prov == "exact_operator" and w_prov != "exact_operator":
        reasons.append("SURROGATE_OVERCLAIMED_AS_EXACT")
    if c_prov == "exact_operator" and c_op != w_op:
        reasons.append("OPERATOR_IDENTITY_MISMATCH")
    if claims_grad and not witness_grad:
        reasons.append("UNVERIFIED_GRADIENT_COVERAGE")
    if claims_causal and dist_only:
        reasons.append("DISTRIBUTIONAL_OVERCLAIMED_AS_CAUSAL")
    return {
        "id": cid,
        "kind": "operator_equivalence",
        "passed": len(reasons) == 0,
        "reasons": reasons,
    }


def _check_metric_attribution(rec: dict[str, Any]) -> dict[str, Any]:
    cid = require_str(rec.get("id"), "claim.id", non_empty=True)
    c_subj = require_str(rec.get("claimed_subject"), "claimed_subject", non_empty=True)
    m_subj = require_str(rec.get("measured_subject"), "measured_subject", non_empty=True)
    c_prov = require_str(rec.get("claimed_provenance"), "claimed_provenance", non_empty=True)
    w_prov = require_str(rec.get("witness_provenance"), "witness_provenance", non_empty=True)
    if c_prov not in _METRIC_PROVENANCE:
        raise ClaimWitnessError("UNKNOWN_METRIC_PROVENANCE", f"invalid claimed_provenance: {c_prov}")
    if w_prov not in _METRIC_PROVENANCE:
        raise ClaimWitnessError("UNKNOWN_METRIC_PROVENANCE", f"invalid witness_provenance: {w_prov}")
    executed = require_bool(
        rec.get("experiment_executed_for_claimed_subject"),
        "experiment_executed_for_claimed_subject",
    )

    reasons: list[str] = []
    if c_prov == "same_experiment_measurement":
        if w_prov != "same_experiment_measurement" or c_subj != m_subj or not executed:
            reasons.append("CROSS_EXPERIMENT_ATTRIBUTION_SMUGGLING")
    if c_prov == "cross_experiment_anchor" and w_prov == "unmeasured_hypothesis":
        reasons.append("UNMEASURED_HYPOTHESIS_OVERCLAIM")
    return {
        "id": cid,
        "kind": "metric_attribution",
        "passed": len(reasons) == 0,
        "reasons": reasons,
    }


def _check_spec_completeness(rec: dict[str, Any]) -> dict[str, Any]:
    cid = require_str(rec.get("id"), "claim.id", non_empty=True)
    req_raw = require_exact_list(rec.get("required_clauses"), "required_clauses", non_empty=True)
    imp_raw = require_exact_list(rec.get("implemented_clauses"), "implemented_clauses")
    claims_exact = require_bool(rec.get("claimed_exact_spec_equivalence"), "claimed_exact_spec_equivalence")

    required: set[str] = set()
    for idx, item in enumerate(req_raw):
        clause = require_str(item, f"required_clauses[{idx}]", non_empty=True)
        if clause in required:
            raise ClaimWitnessError("DUPLICATE_SPEC_CLAUSE", f"duplicate required clause: {clause}")
        required.add(clause)

    implemented: set[str] = set()
    for idx, item in enumerate(imp_raw):
        clause = require_str(item, f"implemented_clauses[{idx}]", non_empty=True)
        implemented.add(clause)

    missing = sorted(required - implemented)
    reasons: list[str] = []
    if claims_exact and len(missing) > 0:
        reasons.append("INCOMPLETE_SPEC_EQUIVALENCE")
    return {
        "id": cid,
        "kind": "spec_completeness",
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "missing_clauses": missing,
    }


def _check_delivery_scope(rec: dict[str, Any]) -> dict[str, Any]:
    cid = require_str(rec.get("id"), "claim.id", non_empty=True)
    c_scope = require_str(rec.get("claimed_scope_tier"), "claimed_scope_tier", non_empty=True)
    w_scope = require_str(rec.get("witnessed_scope_tier"), "witnessed_scope_tier", non_empty=True)
    if c_scope not in _SCOPE_TIERS:
        raise ClaimWitnessError("UNKNOWN_SCOPE_TIER", f"unknown claimed_scope_tier: {c_scope}")
    if w_scope not in _SCOPE_TIERS:
        raise ClaimWitnessError("UNKNOWN_SCOPE_TIER", f"unknown witnessed_scope_tier: {w_scope}")

    passed = _SCOPE_TIERS[c_scope] <= _SCOPE_TIERS[w_scope]
    reasons = [] if passed else ["DELIVERY_SCOPE_OVERCLAIM"]
    return {
        "id": cid,
        "kind": "delivery_scope",
        "passed": passed,
        "reasons": reasons,
        "claimed_rank": _SCOPE_TIERS[c_scope],
        "witnessed_rank": _SCOPE_TIERS[w_scope],
    }


def verify_provenance_claims(claims: list[dict[str, Any]]) -> dict[str, Any]:
    """Pillar 2: Enforce strict provenance typing for operators, metrics, specs, and delivery scope."""
    items = require_exact_list(claims, "claims", non_empty=True)
    results: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        rec = require_exact_dict(raw, f"claims[{idx}]")
        kind = require_str(rec.get("kind"), f"claims[{idx}].kind", non_empty=True)
        if kind == "operator_equivalence":
            results.append(_check_operator_equivalence(rec))
        elif kind == "metric_attribution":
            results.append(_check_metric_attribution(rec))
        elif kind == "spec_completeness":
            results.append(_check_spec_completeness(rec))
        elif kind == "delivery_scope":
            results.append(_check_delivery_scope(rec))
        else:
            raise ClaimWitnessError("UNKNOWN_PROVENANCE_KIND", f"unknown provenance kind: {kind}")
    failed_ids = [r["id"] for r in results if not r["passed"]]
    return {
        "pillar": "pillar2_provenance_typing",
        "passed": len(failed_ids) == 0,
        "checked_count": len(results),
        "failed_count": len(failed_ids),
        "failed_ids": failed_ids,
        "results": results,
    }


# ---------------------------------------------------------------------------
# Pillar 3: Semantic Destruction Sensitivity Gate (Law 2b Anti-Hollow Witness)
# ---------------------------------------------------------------------------


def _resolve_parent_dict(root: dict[str, Any], path: list[str]) -> tuple[dict[str, Any], str]:
    cur: Any = root
    for seg in path[:-1]:
        if type(cur) is not dict or seg not in cur:
            raise ClaimWitnessError("DESTRUCTION_PATH_MISSING", f"missing path segment: {seg}")
        cur = cur[seg]
    if type(cur) is not dict:
        raise ClaimWitnessError("DESTRUCTION_PARENT_NOT_DICT", "target parent must be a dict")
    leaf = path[-1]
    if leaf not in cur:
        raise ClaimWitnessError("DESTRUCTION_LEAF_MISSING", f"missing leaf key: {leaf}")
    return cur, leaf


def _apply_semantic_destruction(
    witness: dict[str, Any],
    spec: dict[str, Any],
) -> dict[str, Any]:
    mutated = copy.deepcopy(witness)
    op = require_str(spec.get("op"), "perturbation.op", non_empty=True)
    raw_path = require_exact_list(spec.get("path"), "perturbation.path", non_empty=True)
    path = [require_str(seg, f"perturbation.path[{i}]", non_empty=True) for i, seg in enumerate(raw_path)]
    parent, leaf = _resolve_parent_dict(mutated, path)

    if op == "empty_mapping_field":
        if type(parent[leaf]) is not dict or len(parent[leaf]) == 0:
            raise ClaimWitnessError("TARGET_NOT_NONEMPTY_DICT", "empty_mapping_field requires non-empty dict")
        parent[leaf] = {}
    elif op == "replace_list_with_arbitrary_dict":
        if type(parent[leaf]) is not list or len(parent[leaf]) == 0:
            raise ClaimWitnessError("TARGET_NOT_NONEMPTY_LIST", "replace_list requires non-empty list")
        parent[leaf] = [{"arbitrary": "not-a-circuit-fault"}]
    elif op == "drop_required_field":
        del parent[leaf]
    elif op == "corrupt_pinned_hash":
        old_hex = require_hex64_ascii(parent[leaf], "corrupt_pinned_hash.target")
        flipped = "1" if old_hex[0] == "0" else "0"
        parent[leaf] = flipped + old_hex[1:]
    elif op == "invert_numeric_claim":
        old_val = require_int(parent[leaf], "invert_numeric_claim.target")
        parent[leaf] = old_val + 1
    else:
        raise ClaimWitnessError("UNKNOWN_DESTRUCTION_OP", f"unsupported op: {op}")

    if "resign_hash_field" in spec:
        hfield = require_str(spec.get("resign_hash_field"), "resign_hash_field", non_empty=True)
        if hfield not in mutated:
            raise ClaimWitnessError("RESIGN_FIELD_MISSING", f"resign hash field missing: {hfield}")
        body = {k: v for k, v in mutated.items() if k != hfield}
        mutated[hfield] = canonical_sha256(body)
    return mutated


def _invoke_verifier_strict(verifier_fn: Callable[[dict[str, Any]], bool], witness: dict[str, Any]) -> bool:
    try:
        res = verifier_fn(witness)
    except (ValueError, KeyError, TypeError, ClaimWitnessError):
        return False
    if type(res) is not bool:
        raise ClaimWitnessError("INVALID_VERIFIER_RETURN_TYPE", "verifier_fn must return exact bool")
    return res


def run_semantic_destruction_gate(
    verifier_fn: Callable[[dict[str, Any]], bool],
    valid_witness: dict[str, Any],
    perturbations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Pillar 3 (Law 2b): Fail closed if verifier accepts ANY semantically destroyed witness."""
    if not callable(verifier_fn):
        raise ClaimWitnessError("VERIFIER_NOT_CALLABLE", "verifier_fn must be callable")
    base = require_exact_dict(valid_witness, "valid_witness")
    validate_json_value(base)
    specs = require_exact_list(perturbations, "perturbations", non_empty=True)

    valid_accepted = _invoke_verifier_strict(verifier_fn, copy.deepcopy(base))
    if not valid_accepted:
        return {
            "pillar": "pillar3_semantic_destruction_gate",
            "passed": False,
            "verdict": "VALID_WITNESS_REJECTED",
            "valid_witness_accepted": False,
            "perturbations_tested": 0,
            "hollow_survivals": 0,
            "surviving_ids": [],
            "results": [],
        }

    results: list[dict[str, Any]] = []
    for idx, raw_spec in enumerate(specs):
        spec = require_exact_dict(raw_spec, f"perturbations[{idx}]")
        pid = require_str(spec.get("id"), f"perturbations[{idx}].id", non_empty=True)
        destroyed = _apply_semantic_destruction(base, spec)
        survived = _invoke_verifier_strict(verifier_fn, destroyed)
        results.append({"id": pid, "op": spec["op"], "survived": survived})

    surviving_ids = [r["id"] for r in results if r["survived"]]
    passed = len(surviving_ids) == 0
    return {
        "pillar": "pillar3_semantic_destruction_gate",
        "passed": passed,
        "verdict": "STRICT_SEMANTIC_VERIFIER" if passed else "HOLLOW_WITNESS_VERIFIER",
        "valid_witness_accepted": True,
        "perturbations_tested": len(results),
        "hollow_survivals": len(surviving_ids),
        "surviving_ids": surviving_ids,
        "results": results,
    }


# ---------------------------------------------------------------------------
# Empirical Shared-Nullspace Corpus (AUDIT-118A + 6 Live siliquant Escapes)
# ---------------------------------------------------------------------------


def _make_neuron_witness() -> tuple[dict[str, Any], str]:
    body: dict[str, Any] = {
        "study": "siliquant#24-neuron-homology",
        "part3_q08_weight_edit_empirical_join": {
            "layer_joins": {"layer_15": 16, "layer_19": 4},
            "top40_first_seventh": 29,
        },
    }
    digest = canonical_sha256(body)
    body["canonical_sha256"] = digest
    return body, digest


def _hollow_check048_verifier(cert: dict[str, Any]) -> bool:
    """Reproduces siliquant#24 F24-2: checks self-hash only, ignores p3 payload & pin."""
    body = {k: v for k, v in cert.items() if k != "canonical_sha256"}
    return constant_time_hex64_equal(cert["canonical_sha256"], canonical_sha256(body))


def _strict_check048_verifier(pinned_digest: str) -> Callable[[dict[str, Any]], bool]:
    def _verify(cert: dict[str, Any]) -> bool:
        body = {k: v for k, v in cert.items() if k != "canonical_sha256"}
        recomputed = canonical_sha256(body)
        if not constant_time_hex64_equal(cert["canonical_sha256"], recomputed):
            return False
        if not constant_time_hex64_equal(recomputed, pinned_digest):
            return False
        p3 = cert["part3_q08_weight_edit_empirical_join"]
        joins = p3["layer_joins"]
        if joins.get("layer_15") != 16 or joins.get("layer_19") != 4:
            return False
        return p3["top40_first_seventh"] == 29

    return _verify


def _hollow_quantum_fault_verifier(record: dict[str, Any]) -> bool:
    """Reproduces siliquant#28 F28-1: checks shape & non-empty dict count only."""
    faults = record["faults"]
    return (
        type(faults) is list
        and len(faults) == record["n_faults"]
        and all(type(f) is dict and len(f) > 0 for f in faults)
    )


def _strict_quantum_fault_verifier(record: dict[str, Any]) -> bool:
    """Verifies required circuit-fault fields, zero syndrome, and nontrivial logical flip."""
    faults = record["faults"]
    if type(faults) is not list or len(faults) != record["n_faults"]:
        return False
    for f in faults:
        if type(f) is not dict:
            return False
        if "qubit" not in f or "pauli" not in f or "syndrome_weight" not in f or "logical_flip" not in f:
            return False
        if f["syndrome_weight"] != 0 or f["logical_flip"] is not True:
            return False
    return True


def evaluate_siliquant_escape_suite() -> dict[str, Any]:
    """Execute P_CTW live on all 6 real @orda-aska siliquant escapes AND 6 clean positive controls."""
    neuron_witness, neuron_pin = _make_neuron_witness()
    neuron_perts = [
        {
            "id": "esc24_empty_layer_joins_resigned",
            "op": "empty_mapping_field",
            "path": ["part3_q08_weight_edit_empirical_join", "layer_joins"],
            "resign_hash_field": "canonical_sha256",
        },
        {
            "id": "esc24_drop_p3_resigned",
            "op": "drop_required_field",
            "path": ["part3_q08_weight_edit_empirical_join"],
            "resign_hash_field": "canonical_sha256",
        },
    ]

    quantum_witness: dict[str, Any] = {
        "sector": "X",
        "n_faults": 1,
        "faults": [{"qubit": 17, "pauli": "X", "syndrome_weight": 0, "logical_flip": True}],
    }
    quantum_perts = [
        {
            "id": "esc28_arbitrary_non_fault_dict",
            "op": "replace_list_with_arbitrary_dict",
            "path": ["faults"],
        },
    ]

    # --- 6 Negative Controls (Real Shared-Nullspace Escapes: EVERY ONE MUST FAIL / BE CAUGHT) ---
    esc24_p1 = verify_prose_artifact_bindings([{
        "id": "F24-1-leech-partial-scale-group",
        "kind": "slot_packing_bpw",
        "n_values": 1024,
        "kept_values": 64,
        "kept_bits_per_val": 16,
        "rest_block_size": 8,
        "rest_bits_per_block": 28,
        "scale_group_size": 128,
        "scale_bits_per_slot": 16,
        "claimed_bpw": "4504/1024",
    }])
    esc24_p3 = run_semantic_destruction_gate(_hollow_check048_verifier, neuron_witness, neuron_perts)

    esc26_p1 = verify_prose_artifact_bindings([{
        "id": "F26-3-internal-whitespace-token",
        "kind": "prose_invariant_binding",
        "rule": "min_non_whitespace_chars",
        "threshold": 16,
        "sample_input": "a" + (" " * 14) + "b",
        "code_admitted": True,
    }])
    esc26_p2 = verify_provenance_claims([{
        "id": "F26-1-2-4-magnitude-spec-completeness",
        "kind": "spec_completeness",
        "required_clauses": [
            "tied_rounds_counted",
            "f16_max_half_inward_gap",
            "cross_format_nearest_cell",
            "absent_cell_infinite_error",
            "fwer_independence_assumption_declared",
        ],
        "implemented_clauses": [],
        "claimed_exact_spec_equivalence": True,
    }])

    esc28_p1 = verify_prose_artifact_bindings([{
        "id": "F28-2-tmatrix-order-range",
        "kind": "integer_range_binding",
        "claimed_count": 34,
        "claimed_min": 101,
        "claimed_max": 359,
        "artifact_count": 34,
        "artifact_min": 9,
        "artifact_max": 197,
    }])
    esc28_p3 = run_semantic_destruction_gate(_hollow_quantum_fault_verifier, quantum_witness, quantum_perts)

    esc31_p2 = verify_provenance_claims([{
        "id": "F31-1-2-surrogate-and-causal-overclaim",
        "kind": "operator_equivalence",
        "claimed_operator": "SiLU_RMSNorm",
        "claimed_provenance": "exact_operator",
        "witness_operator": "rational_silu_rmslike",
        "witness_provenance": "surrogate_operator",
        "claims_gradient_coverage": True,
        "witness_has_gradient_coverage": False,
        "claims_causal_impossibility": True,
        "witness_proves_only_distributional_symmetry": True,
    }])

    esc35_p1 = verify_prose_artifact_bindings([
        {
            "id": "F35-1a-e8-m48-fast-l1-flip",
            "kind": "c_allocation_table",
            "claimed_hot_bytes": 21994,
            "claimed_cache_limit_bytes": 32768,
            "claimed_fits_cache": True,
            "allocated_arrays": [
                {"name": "shell_dp_tables", "bytes": 21994, "hot_read": True},
                {"name": "recip_and_even_c8", "bytes": 12056, "hot_read": True},
                {"name": "checkpoint_meta", "bytes": 3504, "hot_read": False},
            ],
        },
        {
            "id": "F35-1b-z32-compact-omitted-recip",
            "kind": "c_allocation_table",
            "claimed_hot_bytes": 70780,
            "allocated_arrays": [
                {"name": "z32_dp_tables", "bytes": 70780, "hot_read": True},
                {"name": "z32_recip_tables", "bytes": 112896, "hot_read": True},
            ],
        },
    ])
    esc35_p2 = verify_provenance_claims([{
        "id": "F35-2-packed-file-scope-overclaim",
        "kind": "delivery_scope",
        "claimed_scope_tier": "packed_file_integration",
        "witnessed_scope_tier": "ctypes_benchmark_harness",
    }])

    esc36_p2 = verify_provenance_claims([{
        "id": "F36-1-e8had-kl-cross-experiment-smuggling",
        "kind": "metric_attribution",
        "claimed_subject": "E8_Had",
        "measured_subject": "E8_standard_EBG32_b136s8",
        "claimed_provenance": "same_experiment_measurement",
        "witness_provenance": "cross_experiment_anchor",
        "experiment_executed_for_claimed_subject": False,
    }])

    negative_cases = [
        {
            "escape_id": "ESC-24",
            "pr": "Moissanite-Labs/siliquant#24",
            "commit": "28ca241a124a82d2692ada7c746237360f5a603a",
            "blocking_findings_in_review": 4,
            "pillars_catching": [
                p for p, ok in (("pillar1", esc24_p1["passed"]), ("pillar3", esc24_p3["passed"])) if not ok
            ],
            "caught": all(not r["passed"] for r in (esc24_p1, esc24_p3)),
            "evidence": {"pillar1": esc24_p1, "pillar3": esc24_p3},
        },
        {
            "escape_id": "ESC-26",
            "pr": "Moissanite-Labs/siliquant#26",
            "commit": "7eb484d7d5274482f4d4a73d4012277438bf3c36",
            "blocking_findings_in_review": 4,
            "pillars_catching": [
                p for p, ok in (("pillar1", esc26_p1["passed"]), ("pillar2", esc26_p2["passed"])) if not ok
            ],
            "caught": all(not r["passed"] for r in (esc26_p1, esc26_p2)),
            "evidence": {"pillar1": esc26_p1, "pillar2": esc26_p2},
        },
        {
            "escape_id": "ESC-28",
            "pr": "Moissanite-Labs/siliquant#28",
            "commit": "5b680534e134d00f99e50eaa16dbe1aca7dac933",
            "blocking_findings_in_review": 2,
            "pillars_catching": [
                p for p, ok in (("pillar1", esc28_p1["passed"]), ("pillar3", esc28_p3["passed"])) if not ok
            ],
            "caught": all(not r["passed"] for r in (esc28_p1, esc28_p3)),
            "evidence": {"pillar1": esc28_p1, "pillar3": esc28_p3},
        },
        {
            "escape_id": "ESC-31",
            "pr": "Moissanite-Labs/siliquant#31",
            "commit": "2881c1664c564cd75033f7afc916d811874648de",
            "blocking_findings_in_review": 2,
            "pillars_catching": [p for p, ok in (("pillar2", esc31_p2["passed"]),) if not ok],
            "caught": not esc31_p2["passed"],
            "evidence": {"pillar2": esc31_p2},
        },
        {
            "escape_id": "ESC-35",
            "pr": "Moissanite-Labs/siliquant#35",
            "commit": "48756aafaca4b43b1877dbda06131f1b874f3ca0",
            "blocking_findings_in_review": 2,
            "pillars_catching": [
                p for p, ok in (("pillar1", esc35_p1["passed"]), ("pillar2", esc35_p2["passed"])) if not ok
            ],
            "caught": all(not r["passed"] for r in (esc35_p1, esc35_p2)),
            "evidence": {"pillar1": esc35_p1, "pillar2": esc35_p2},
        },
        {
            "escape_id": "ESC-36",
            "pr": "Moissanite-Labs/siliquant#36",
            "commit": "23d8f5122c034c9409401d2a2fd896e891573352",
            "blocking_findings_in_review": 1,
            "pillars_catching": [p for p, ok in (("pillar2", esc36_p2["passed"]),) if not ok],
            "caught": not esc36_p2["passed"],
            "evidence": {"pillar2": esc36_p2},
        },
    ]

    # --- 6 Positive Controls (Remediated / Clean Artifacts: EVERY ONE MUST PASS, 0 FP) ---
    pos24_p1 = verify_prose_artifact_bindings([{
        "id": "POS-24-leech-whole-scale-group",
        "kind": "slot_packing_bpw",
        "n_values": 1024,
        "kept_values": 64,
        "kept_bits_per_val": 16,
        "rest_block_size": 8,
        "rest_bits_per_block": 28,
        "scale_group_size": 128,
        "scale_bits_per_slot": 16,
        "claimed_bpw": "4512/1024",
    }])
    pos24_p3 = run_semantic_destruction_gate(
        _strict_check048_verifier(neuron_pin), neuron_witness, neuron_perts
    )

    pos26_p1 = verify_prose_artifact_bindings([{
        "id": "POS-26-non-ws-enforced",
        "kind": "prose_invariant_binding",
        "rule": "min_non_whitespace_chars",
        "threshold": 16,
        "sample_input": "a" + (" " * 14) + "b",
        "code_admitted": False,
    }])
    pos26_p2 = verify_provenance_claims([{
        "id": "POS-26-spec-complete",
        "kind": "spec_completeness",
        "required_clauses": [
            "tied_rounds_counted",
            "f16_max_half_inward_gap",
            "cross_format_nearest_cell",
            "absent_cell_infinite_error",
            "fwer_independence_assumption_declared",
        ],
        "implemented_clauses": [
            "tied_rounds_counted",
            "f16_max_half_inward_gap",
            "cross_format_nearest_cell",
            "absent_cell_infinite_error",
            "fwer_independence_assumption_declared",
        ],
        "claimed_exact_spec_equivalence": True,
    }])

    pos28_p1 = verify_prose_artifact_bindings([{
        "id": "POS-28-tmatrix-exact-range",
        "kind": "integer_range_binding",
        "claimed_count": 34,
        "claimed_min": 9,
        "claimed_max": 197,
        "artifact_count": 34,
        "artifact_min": 9,
        "artifact_max": 197,
    }])
    pos28_p3 = run_semantic_destruction_gate(_strict_quantum_fault_verifier, quantum_witness, quantum_perts)

    pos31_p2 = verify_provenance_claims([{
        "id": "POS-31-narrowed-surrogate-distributional",
        "kind": "operator_equivalence",
        "claimed_operator": "rational_silu_rmslike",
        "claimed_provenance": "surrogate_operator",
        "witness_operator": "rational_silu_rmslike",
        "witness_provenance": "surrogate_operator",
        "claims_gradient_coverage": True,
        "witness_has_gradient_coverage": True,
        "claims_causal_impossibility": False,
        "witness_proves_only_distributional_symmetry": True,
    }])

    pos35_p1 = verify_prose_artifact_bindings([
        {
            "id": "POS-35a-e8-m48-fast-exact-hot",
            "kind": "c_allocation_table",
            "claimed_hot_bytes": 34050,
            "claimed_cache_limit_bytes": 32768,
            "claimed_fits_cache": False,
            "allocated_arrays": [
                {"name": "shell_dp_tables", "bytes": 21994, "hot_read": True},
                {"name": "recip_and_even_c8", "bytes": 12056, "hot_read": True},
                {"name": "checkpoint_meta", "bytes": 3504, "hot_read": False},
            ],
        },
        {
            "id": "POS-35b-z32-compact-exact-hot",
            "kind": "c_allocation_table",
            "claimed_hot_bytes": 183676,
            "allocated_arrays": [
                {"name": "z32_dp_tables", "bytes": 70780, "hot_read": True},
                {"name": "z32_recip_tables", "bytes": 112896, "hot_read": True},
            ],
        },
    ])
    pos35_p2 = verify_provenance_claims([{
        "id": "POS-35-narrowed-research-scope",
        "kind": "delivery_scope",
        "claimed_scope_tier": "ctypes_benchmark_harness",
        "witnessed_scope_tier": "ctypes_benchmark_harness",
    }])

    pos36_p2 = verify_provenance_claims([{
        "id": "POS-36-narrowed-cross-experiment-anchor",
        "kind": "metric_attribution",
        "claimed_subject": "E8_Had",
        "measured_subject": "E8_standard_EBG32_b136s8",
        "claimed_provenance": "cross_experiment_anchor",
        "witness_provenance": "cross_experiment_anchor",
        "experiment_executed_for_claimed_subject": False,
    }])

    positive_cases = [
        {"control_id": "POS-24", "passed": all(r["passed"] for r in (pos24_p1, pos24_p3))},
        {"control_id": "POS-26", "passed": all(r["passed"] for r in (pos26_p1, pos26_p2))},
        {"control_id": "POS-28", "passed": all(r["passed"] for r in (pos28_p1, pos28_p3))},
        {"control_id": "POS-31", "passed": pos31_p2["passed"]},
        {"control_id": "POS-35", "passed": all(r["passed"] for r in (pos35_p1, pos35_p2))},
        {"control_id": "POS-36", "passed": pos36_p2["passed"]},
    ]

    caught_count = sum(1 for c in negative_cases if c["caught"])
    pos_pass_count = sum(1 for c in positive_cases if c["passed"])
    return {
        "negative_escapes_total": len(negative_cases),
        "negative_escapes_caught": caught_count,
        "positive_controls_total": len(positive_cases),
        "positive_controls_passed": pos_pass_count,
        "false_positives": len(positive_cases) - pos_pass_count,
        "total_blocking_findings_mapped": sum(c["blocking_findings_in_review"] for c in negative_cases),
        "negative_cases": negative_cases,
        "positive_cases": positive_cases,
    }


def compute_blind_spot_tomography() -> dict[str, Any]:
    """Compute exact Z/Q shared-nullspace tomography combining AUDIT-118A and live P_CTW evaluation."""
    audit118a_families = [
        "swarm_verifier_1",
        "swarm_verifier_2",
        "blinded_airgapped",
        "deepseek_v41_flash",
        "muse_code",
        "glm_53",
        "claude_code",
        "gpt_6_luna",
        "grok_cli",
        "mistral_vibe",
        "qwen_code",
    ]
    # Exact 8 orthogonal failure signatures from AUDIT-118A (TORUS_ACTIVITY_REPORT.md:154-163)
    audit118a_signatures: list[dict[str, Any]] = [
        {"id": "SIG-01", "families": ["deepseek_v41_flash"]},
        {"id": "SIG-02", "families": ["deepseek_v41_flash", "muse_code", "claude_code", "swarm_verifier_1"]},
        {"id": "SIG-03", "families": ["glm_53", "muse_code", "swarm_verifier_1"]},
        {"id": "SIG-04", "families": ["blinded_airgapped"]},
        {"id": "SIG-05", "families": ["claude_code", "blinded_airgapped"]},
        {"id": "SIG-06", "families": ["claude_code"]},
        {"id": "SIG-07", "families": ["swarm_verifier_2"]},
        {"id": "SIG-08", "families": ["swarm_verifier_1"]},
    ]

    per_family_sig_counts: dict[str, int] = {fam: 0 for fam in audit118a_families}
    exclusive_sigs = 0
    for sig in audit118a_signatures:
        fams = sig["families"]
        if len(fams) == 1:
            exclusive_sigs += 1
        for fam in fams:
            per_family_sig_counts[fam] += 1

    suite = evaluate_siliquant_escape_suite()
    n_internal_sigs = len(audit118a_signatures)
    n_escape_sigs = suite["negative_escapes_total"]
    n_total_sigs = n_internal_sigs + n_escape_sigs
    n_escapes_caught = suite["negative_escapes_caught"]
    n_pos_total = suite["positive_controls_total"]
    n_pos_passed = suite["positive_controls_passed"]

    max_single_family_sigs = max(per_family_sig_counts.values())
    pillar1_caught = sum(1 for c in suite["negative_cases"] if "pillar1" in c["pillars_catching"])
    pillar2_caught = sum(1 for c in suite["negative_cases"] if "pillar2" in c["pillars_catching"])
    pillar3_caught = sum(1 for c in suite["negative_cases"] if "pillar3" in c["pillars_catching"])

    before_recall = Fraction(n_internal_sigs, n_total_sigs)
    after_recall = Fraction(n_internal_sigs + n_escapes_caught, n_total_sigs)
    recall_gain = after_recall - before_recall

    return {
        "ai_verifier_families_count": len(audit118a_families),
        "audit118a_orthogonal_signatures_count": n_internal_sigs,
        "audit118a_exclusive_signatures_count": exclusive_sigs,
        "audit118a_exclusive_share_q": fmt_q(Fraction(exclusive_sigs, n_internal_sigs)),
        "audit118a_max_single_family_sigs": max_single_family_sigs,
        "audit118a_max_single_family_share_q": fmt_q(Fraction(max_single_family_sigs, n_internal_sigs)),
        "shared_nullspace_escapes_count": n_escape_sigs,
        "total_corpus_signatures_count": n_total_sigs,
        "before_pctw_corpus_recall_q": fmt_q(before_recall),
        "before_pctw_shared_nullspace_share_q": fmt_q(Fraction(n_escape_sigs, n_total_sigs)),
        "after_pctw_escape_recall_q": fmt_q(Fraction(n_escapes_caught, n_escape_sigs)),
        "after_pctw_positive_specificity_q": fmt_q(Fraction(n_pos_passed, n_pos_total)),
        "after_pctw_false_positive_rate_q": fmt_q(Fraction(suite["false_positives"], n_pos_total)),
        "after_pctw_corpus_recall_q": fmt_q(after_recall),
        "corpus_recall_gain_q": fmt_q(recall_gain),
        "per_pillar_escape_coverage": {
            "pillar1_count": pillar1_caught,
            "pillar1_share_q": fmt_q(Fraction(pillar1_caught, n_escape_sigs)),
            "pillar2_count": pillar2_caught,
            "pillar2_share_q": fmt_q(Fraction(pillar2_caught, n_escape_sigs)),
            "pillar3_count": pillar3_caught,
            "pillar3_share_q": fmt_q(Fraction(pillar3_caught, n_escape_sigs)),
        },
        "per_family_audit118a_sig_counts": per_family_sig_counts,
        "live_escape_suite": suite,
        "law4_residual_blind_spot_bounds": {
            "in_sample_closure_note": (
                "14/14 recall is in-sample over the 8 AUDIT-118A signatures plus 6 observed "
                "Moissanite-Labs/siliquant escapes, NOT proof of zero universal blind spot."
            ),
            "irreducible_residual_classes": [
                "unextracted_prose_claims_omitted_from_binding_manifest",
                "undiscovered_upstream_spec_edge_cases_absent_from_clause_list",
                "external_hardware_or_real_model_measurements_without_committed_raw_data",
                "novel_mathematical_or_statistical_dependence_counterexamples",
            ],
        },
    }
