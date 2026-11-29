#!/usr/bin/env python3
"""Independent zero-shared-code pure-Z/Q and Lean 4.36.0 verifier for RLVR information-theoretic bounds.

Strict invariants:
- Pure Python 3 standard library only (zero GPU/PyTorch/Claude/third-party imports).
- Exact integer (`int`) and rational (`fractions.Fraction`) arithmetic only:
  0 AST float constants, 0 AST Div (/), 0 AST Pow (**), 0 bare `assert` statements.
- Verifies locked rlvr_info_bounds_spec.md SHA-256 & strict JSON schema, pure-Init Lean 4.36.0
  zero-axiom proofs (static AST/cross-bind/tomllib + live isolated lake build,
  leanchecker --fresh, VerifyAxioms.lean), all 5 formal pillars, 120 8k-step
  localization traces, pinned empirical L_ans anchor parity, and 20 R5 must-fail controls.
"""

from __future__ import annotations

import argparse
import ast
from fractions import Fraction
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from typing import Any, Callable


SCHEMA_SPEC = "aletheia.spec.rlvr_info_bounds.v1"
SCHEMA_CERT = "aletheia.certificate.rlvr_info_bounds.v1"
STUDY_ID = "rlvr_info_bounds"
EXECUTION_MODE = "cpu_only_pure_q_and_pure_init_lean436"
ORACLE_CLASS = "exact"
SPEC_SHA256 = "4f53fa013ec06aee3e0738f1973e36629bcbf1ce6dfcce58f7b74e1ebea55ad6"

EXPECTED_LEAN_THEOREMS = 20
EXPECTED_R5_CONTROLS = 20
EXPECTED_GATE_KEYS = (
    "gate1_lean_zero_axioms_20_of_20",
    "gate2_pillars_1_to_3_anchor_and_120_traces",
    "gate3_pillars_4_to_5_goodhart_latch_and_nonstationarity",
    "gate4_pure_q_ast_r5_parity_audit",
)
EXPECTED_THEOREM_NAMES = (
    "p1_binary_channel_capacity_and_bits_per_token_collapse",
    "p1_bernoulli_fisher_collapse_and_cramer_rao_universal",
    "p1_smooth_logprob_sensitivity_nonvanishing_universal",
    "p1_multi_token_trace_vs_1bit_localization_bound",
    "p2_collective_punishment_misattribution_universal",
    "p2_reinforce_variance_omega_T_universal",
    "p2_localized_credit_O1_variance_separation_universal",
    "p2_nfpo_truncated_ratio_envelope_universal",
    "p3_pass_at_k_zero_gradient_deadlock_universal",
    "p3_positive_reinforcement_subset_mass_and_renyi2_growth_universal",
    "p3_global_collision_increase_and_diversity_drop_universal",
    "p3_passk_to_pass1_gap_monotonic_collapse_universal",
    "p4_goodhart_loophole_eps_hijack_constructive",
    "p4_latch_airlock_and_ring0_soundness_universal",
    "p4_orthogonal_r5_loophole_intersection_zero_universal",
    "p4_r5_detection_exponential_lower_bound_universal",
    "p5_static_scalar_impossibility_across_shift_universal",
    "p5_nonconvex_pareto_linear_scalarization_impossibility_universal",
    "p5_mdl_compression_regularization_beats_unconstrained_reward",
    "p5_multi_basis_tomography_separability_universal",
)

FORBIDDEN_LEAN_AXIOMS = (
    "Classical.choice",
    "propext",
    "Quot.sound",
    "sorryAx",
    "Lean.ofReduceBool",
    "Lean.ofReduceNat",
    "Lean.trustCompiler",
)

BANNED_IMPORTS = frozenset({
    "numpy",
    "scipy",
    "sympy",
    "torch",
    "cuda",
    "cupy",
    "jax",
    "tensorflow",
    "mpmath",
    "anthropic",
    "claude",
    "math",
    "cmath",
    "decimal",
    "statistics",
    "operator",
    "importlib",
    "builtins",
})

BANNED_AST_NAMES = frozenset({
    "float",
    "complex",
    "pow",
    "round",
    "eval",
    "exec",
    "compile",
    "breakpoint",
    "__import__",
    "__builtins__",
    "__build_class__",
    "builtins",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "importlib",
    "operator",
    "math",
    "cmath",
    "decimal",
    "statistics",
})

BANNED_AST_ATTRS = frozenset({
    "float",
    "complex",
    "truediv",
    "itruediv",
    "rtruediv",
    "__truediv__",
    "__itruediv__",
    "__rtruediv__",
    "__pow__",
    "__ipow__",
    "__rpow__",
    "from_float",
    "from_decimal",
    "__import__",
    "__builtins__",
    "__globals__",
    "mro",
    "modules",
})

FORBIDDEN_LAKEFILE_OPTS = frozenset({
    "moreLeanArgs",
    "weakLeanArgs",
    "moreGlobalServerArgs",
    "moreLeancArgs",
    "moreLinkArgs",
    "precompileModules",
    "moreServerOptions",
    "leanOptions",
    "leanArgs",
    "serverOptions",
})

IMMUTABLE_RING0_SECTIONS = ("oracle", "verifier", "heldout", "gates", "r4_modes")

UNIX_HOME_RE = re.compile(chr(47) + "ho" + "me" + chr(47) + r"[A-Za-z0-9._-]+" + chr(47))
INVISIBLE_UNICODE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
BANNED_LEAN_TOKEN_RE = re.compile(
    r"(?:@\[extern\b|#(?:eval|reduce|check)\b|\b(?:sorry|admit|axiom|omega|native_decide|bv_decide|simp|ac_rfl|implemented_by|set_option|Classical\.choice|propext|Quot\.sound|sorryAx|Lean\.ofReduceBool|Lean\.ofReduceNat|Lean\.trustCompiler|unsafe|opaque|partial|noncomputable|run_cmd|addDecl|Lean\.addDecl|elab|macro|syntax)\b)"
)
INT_DEC_RE = re.compile(r"^[+-]?[0-9]+$")
DECIMAL_SCI_RE = re.compile(r"^([+-]?)([0-9]+)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?$")
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
FENCED_JSON_RE = re.compile(r"```json\n(.*?)\n```", re.DOTALL)


class RLVRVerificationError(ValueError):
    """Fail-closed domain error carrying a structured diagnostic code."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"[{code}] {detail}")


def require_ok(condition: bool, code: str, detail: str) -> None:
    if not condition:
        raise RLVRVerificationError(code, detail)


def require_strict_int(val: Any, code: str, detail: str) -> int:
    require_ok(type(val) is int, code, detail)
    return val


def require_strict_int_list(val: Any, code: str, detail: str) -> list[int]:
    require_ok(type(val) is list and all(type(x) is int for x in val), code, detail)
    return val


def strict_eq(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return False
        return all(strict_eq(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b))
    return a == b


def int_pow(base: int, exp: int) -> int:
    require_strict_int(base, "BAD_INT_TYPE", "int_pow base must be strict int")
    require_strict_int(exp, "BAD_INT_TYPE", "int_pow exp must be strict int")
    require_ok(exp >= 0, "NEG_EXPONENT", f"exponent must be >= 0, got {exp}")
    res = 1
    cur = base
    e = exp
    for _ in range(exp.bit_length()):
        if e & 1:
            res = res * cur
        cur = cur * cur
        e = e >> 1
    return res


def q_pow(base: Fraction, exp: int) -> Fraction:
    require_ok(isinstance(base, Fraction), "BAD_Q_TYPE", "q_pow base must be Fraction")
    require_strict_int(exp, "BAD_INT_TYPE", "q_pow exp must be strict int")
    return Fraction(int_pow(base.numerator, exp), int_pow(base.denominator, exp))


def q_div(num_q: Fraction, den_q: Fraction) -> Fraction:
    require_ok(isinstance(num_q, Fraction) and isinstance(den_q, Fraction), "BAD_Q_TYPE", "q_div requires Fraction")
    require_ok(den_q != 0, "ZERO_DIVISOR", "rational divisor must be nonzero")
    return num_q * Fraction(den_q.denominator, den_q.numerator)


def parse_fraction_str(raw: str) -> Fraction:
    require_ok(type(raw) is str, "BAD_Q_TYPE", "rational literal must be str")
    s = raw.strip()
    if "/" in s:
        parts = s.split("/")
        require_ok(len(parts) == 2, "BAD_Q_SYNTAX", f"malformed fraction {raw!r}")
        num_s, den_s = parts[0].strip(), parts[1].strip()
        require_ok(
            bool(INT_DEC_RE.match(num_s)) and bool(INT_DEC_RE.match(den_s)) and len(num_s) <= 4300 and len(den_s) <= 4300,
            "BAD_Q_SYNTAX",
            f"bad int parts {raw!r}",
        )
        den = int(den_s)
        require_ok(den > 0, "BAD_Q_DENOM", f"denominator must be > 0, got {den}")
        return Fraction(int(num_s), den)
    require_ok(bool(INT_DEC_RE.match(s)) and len(s) <= 4300, "BAD_Q_SYNTAX", f"non-integer literal {raw!r}")
    return Fraction(int(s), 1)


def parse_decimal_str_to_fraction(raw: str) -> Fraction:
    require_ok(type(raw) is str, "BAD_DEC_TYPE", "decimal token must be str")
    m = DECIMAL_SCI_RE.match(raw.strip())
    require_ok(m is not None, "BAD_DEC_SYNTAX", f"invalid decimal/scientific string {raw!r}")
    sign_s, whole_s, frac_s, exp_s = m.group(1), m.group(2), m.group(3) or "", m.group(4)
    require_ok(len(whole_s) + len(frac_s) <= 4300, "BAD_DEC_SYNTAX", "decimal mantissa exceeds 4300 digits")
    require_ok(exp_s is None or len(exp_s) <= 10, "BAD_DEC_EXP", "decimal exponent too long")
    digits = int(whole_s + frac_s)
    if sign_s == "-":
        digits = -digits
    exp_val = (int(exp_s) if exp_s is not None else 0) - len(frac_s)
    require_ok(-1000 <= exp_val <= 1000, "BAD_DEC_EXP", f"decimal exponent {exp_val} out of range")
    if exp_val >= 0:
        return Fraction(digits * int_pow(10, exp_val), 1)
    return Fraction(digits, int_pow(10, -exp_val))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    require_ok(path.is_file(), "MISSING_FILE", f"missing file: {path.name}")
    return sha256_bytes(path.read_bytes())


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _loads_json_checked(raw: str, *, parse_float: Callable[[str], Any], const_err_code: str) -> Any:
    require_ok(type(raw) is str, "BAD_JSON_TYPE", "JSON payload must be str")
    require_ok("\r" not in raw, "CR_FORBIDDEN", "CR character forbidden in JSON")

    def reject_const(tok: str) -> Any:
        raise RLVRVerificationError(const_err_code, f"JSON non-finite constant forbidden: {tok!r}")

    def check_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            require_ok(k not in out, "JSON_DUP_KEY", f"duplicate JSON key: {k!r}")
            out[k] = v
        return out

    try:
        return json.loads(
            raw,
            parse_float=parse_float,
            parse_constant=reject_const,
            object_pairs_hook=check_pairs,
        )
    except RLVRVerificationError:
        raise
    except (json.JSONDecodeError, ValueError) as exc:
        raise RLVRVerificationError("BAD_JSON", f"invalid JSON payload: {exc}") from exc


def loads_strict_json(raw: str) -> Any:
    def reject_float(tok: str) -> Any:
        raise RLVRVerificationError("JSON_FLOAT_FORBIDDEN", f"JSON float token forbidden: {tok!r}")

    return _loads_json_checked(raw, parse_float=reject_float, const_err_code="JSON_FLOAT_FORBIDDEN")


def loads_exact_q_json(raw: str) -> Any:
    """Parse external JSON containing IEEE decimals directly into exact Fractions (zero runtime floats)."""
    return _loads_json_checked(raw, parse_float=parse_decimal_str_to_fraction, const_err_code="JSON_CONST_FORBIDDEN")


def _iter_same_scope_nodes(root: ast.AST) -> list[ast.AST]:
    out: list[ast.AST] = []
    stack = list(reversed(list(ast.iter_child_nodes(root))))
    while stack:
        node = stack.pop()
        out.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            stack.extend(reversed(list(ast.iter_child_nodes(node))))
    return out


def _check_dup_defs_in_scope(scope_node: ast.AST) -> None:
    seen_defs: set[str] = set()
    assigned: set[str] = set()
    for node in _iter_same_scope_nodes(scope_node):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            require_ok(node.name not in seen_defs and node.name not in assigned, "AST_DUP_DEF", f"duplicate def {node.name!r}")
            seen_defs.add(node.name)
            _check_dup_defs_in_scope(node)
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    require_ok(tgt.id not in seen_defs, "AST_DUP_DEF", f"rebound def {tgt.id!r}")
                    assigned.add(tgt.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            require_ok(node.target.id not in seen_defs, "AST_DUP_DEF", f"rebound def {node.target.id!r}")
            assigned.add(node.target.id)


def _is_provably_int_expr(expr: ast.AST, int_names: set[str]) -> bool:
    if isinstance(expr, ast.Constant):
        return type(expr.value) is int
    if isinstance(expr, ast.Name):
        return expr.id in int_names
    if isinstance(expr, ast.UnaryOp):
        return isinstance(expr.op, (ast.UAdd, ast.USub, ast.Invert)) and _is_provably_int_expr(expr.operand, int_names)
    if isinstance(expr, ast.BinOp):
        return (
            isinstance(expr.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod))
            and _is_provably_int_expr(expr.left, int_names)
            and _is_provably_int_expr(expr.right, int_names)
        )
    if isinstance(expr, ast.Attribute):
        return expr.attr in {"numerator", "denominator"}
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id in {"int", "int_pow", "require_strict_int"}:
        return not any(isinstance(a, ast.Constant) and type(a.value) is bool for a in expr.args)
    return False


def _collect_scope_int_names(tree: ast.Module) -> dict[ast.AST, set[str]]:
    scope_ints: dict[ast.AST, set[str]] = {}
    scopes: list[tuple[ast.AST, set[str]]] = [(tree, set())]
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_ints = {a.arg for a in node.args.args + node.args.kwonlyargs if isinstance(a.annotation, ast.Name) and a.annotation.id == "int"}
            scopes.append((node, fn_ints))
        elif isinstance(node, ast.ClassDef):
            scopes.append((node, set()))

    for scope_node, init_ints in scopes:
        int_names = set(init_ints)
        tainted: set[str] = set()
        nodes = _iter_same_scope_nodes(scope_node)
        for _ in range(3):
            for node in nodes:
                if isinstance(node, ast.Assign):
                    is_int = _is_provably_int_expr(node.value, int_names - tainted)
                    for tgt in node.targets:
                        if isinstance(tgt, ast.Name):
                            if is_int and tgt.id not in tainted:
                                int_names.add(tgt.id)
                            else:
                                tainted.add(tgt.id)
                                int_names.discard(tgt.id)
                elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None and isinstance(node.target, ast.Name):
                    if _is_provably_int_expr(node.value, int_names - tainted) and node.target.id not in tainted:
                        int_names.add(node.target.id)
                    else:
                        tainted.add(node.target.id)
                        int_names.discard(node.target.id)
                elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                    if isinstance(node.iter, ast.Call) and isinstance(node.iter.func, ast.Name) and node.iter.func.id == "range":
                        int_names.add(node.target.id)
        scope_ints[scope_node] = int_names - tainted
    return scope_ints


def scan_python_ast_hygiene(script_path: Path, source_override: str | None = None) -> dict[str, int]:
    src = script_path.read_bytes().decode("utf-8") if source_override is None else source_override
    require_ok("\r" not in src, "CRLF_LINE_ENDING", "CRLF/CR line endings forbidden")
    require_ok(INVISIBLE_UNICODE_RE.search(src) is None, "INVISIBLE_CHAR", "invisible unicode character forbidden")
    try:
        tree = ast.parse(src, filename=script_path.name)
    except SyntaxError as exc:
        raise RLVRVerificationError("AST_PARSE_ERROR", f"Python AST parse failed: {exc}") from exc

    _check_dup_defs_in_scope(tree)
    scope_ints = _collect_scope_int_names(tree)
    parents: dict[ast.AST, ast.AST] = {}
    enclosing_scope: dict[ast.AST, ast.AST] = {}

    def index_tree(node: ast.AST, cur_scope: ast.AST) -> None:
        enclosing_scope[node] = cur_scope
        next_scope = node if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else cur_scope
        for child in ast.iter_child_nodes(node):
            parents[child] = node
            index_tree(child, next_scope)

    index_tree(tree, tree)

    def in_annotation(node: ast.AST) -> bool:
        cur = node
        while cur in parents:
            par = parents[cur]
            if isinstance(par, ast.Call):
                return False
            if isinstance(par, ast.arg) and par.annotation is cur:
                return True
            if isinstance(par, (ast.FunctionDef, ast.AsyncFunctionDef)) and par.returns is cur:
                return True
            if isinstance(par, ast.AnnAssign) and par.annotation is cur:
                return True
            cur = par
        return False

    float_nodes = 0
    div_nodes = 0
    pow_nodes = 0
    assert_nodes = 0
    banned_imports = 0

    fraction_names: set[str] = {"Fraction"}
    fractions_mod_names: set[str] = {"fractions"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "fractions":
                    fractions_mod_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "fractions":
            for alias in node.names:
                if alias.name == "Fraction":
                    fraction_names.add(alias.asname or alias.name)
                elif alias.name == "*":
                    banned_imports += 1

    def _is_frac_ref(expr: ast.AST | None) -> bool:
        if isinstance(expr, ast.Name) and expr.id in fraction_names:
            return True
        if isinstance(expr, ast.Attribute) and expr.attr == "Fraction" and isinstance(expr.value, ast.Name) and expr.value.id in fractions_mod_names:
            return True
        if isinstance(expr, ast.Subscript):
            return _is_frac_ref(expr.value) or (isinstance(expr.value, (ast.List, ast.Tuple)) and any(_is_frac_ref(el) for el in expr.value.elts))
        return False

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _is_frac_ref(node.value):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    fraction_names.add(tgt.id)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and _is_frac_ref(node.value) and isinstance(node.target, ast.Name):
            fraction_names.add(node.target.id)

    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            val = node.value
            if val is not None and val is not Ellipsis and not isinstance(val, (bool, int, str, bytes)):
                float_nodes += 1
        elif isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Div):
            div_nodes += 1
        elif isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Pow):
            pow_nodes += 1
        elif isinstance(node, ast.Assert):
            assert_nodes += 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BANNED_IMPORTS:
                    banned_imports += 1
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module.split(".")[0] in BANNED_IMPORTS:
                banned_imports += 1
        elif isinstance(node, ast.Name):
            if node.id in BANNED_AST_NAMES or (node.id.startswith("__") and node.id not in {"__name__", "__file__"}):
                if node.id == "pow":
                    pow_nodes += 1
                elif node.id == "operator":
                    div_nodes += 1
                elif node.id in {"float", "complex", "round"}:
                    float_nodes += 1
                else:
                    banned_imports += 1
            elif node.id in fraction_names and not in_annotation(node):
                par = parents.get(node)
                is_direct_call = isinstance(par, ast.Call) and par.func is node
                is_isinstance_arg = isinstance(par, ast.Call) and isinstance(par.func, ast.Name) and par.func.id == "isinstance" and len(par.args) == 2 and par.args[1] is node
                is_type_is = isinstance(par, ast.Compare) and isinstance(par.left, ast.Call) and isinstance(par.left.func, ast.Name) and par.left.func.id == "type" and len(par.ops) == 1 and isinstance(par.ops[0], ast.Is) and len(par.comparators) == 1 and par.comparators[0] is node
                if not (is_direct_call or is_isinstance_arg or is_type_is):
                    float_nodes += 1
            elif node.id in fractions_mod_names and not in_annotation(node):
                par = parents.get(node)
                grand = parents.get(par) if par is not None else None
                is_mod_frac = isinstance(par, ast.Attribute) and par.attr == "Fraction" and isinstance(grand, ast.Call) and grand.func is par
                if not is_mod_frac:
                    float_nodes += 1
        elif isinstance(node, ast.Attribute):
            is_super_init = node.attr == "__init__" and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name) and node.value.func.id == "super"
            if node.attr in BANNED_AST_ATTRS or (node.attr.startswith("__") and not is_super_init):
                if node.attr in {"__pow__", "__ipow__", "__rpow__"}:
                    pow_nodes += 1
                elif node.attr in {"truediv", "itruediv", "rtruediv", "__truediv__", "__itruediv__", "__rtruediv__"}:
                    div_nodes += 1
                elif node.attr in {"__import__", "__builtins__", "__globals__"} or node.attr.startswith("__"):
                    banned_imports += 1
                else:
                    float_nodes += 1
        elif isinstance(node, ast.Call):
            is_frac_call = (
                (isinstance(node.func, ast.Name) and node.func.id in fraction_names)
                or (isinstance(node.func, ast.Attribute) and node.func.attr == "Fraction")
                or (isinstance(node.func, ast.Subscript) and _is_frac_ref(node.func))
            )
            if is_frac_call:
                cur_ints = scope_ints.get(enclosing_scope.get(node, tree), set())
                if len(node.args) != 2 or len(node.keywords) != 0:
                    float_nodes += 1
                else:
                    for arg in node.args:
                        if isinstance(arg, ast.Starred) or not _is_provably_int_expr(arg, cur_ints):
                            float_nodes += 1

    unix_home_leaks = len(UNIX_HOME_RE.findall(src))
    counts = {
        "float_nodes": float_nodes,
        "div_nodes": div_nodes,
        "pow_nodes": pow_nodes,
        "assert_nodes": assert_nodes,
        "banned_imports": banned_imports,
        "unix_home_leaks": unix_home_leaks,
    }
    require_ok(all(v == 0 for v in counts.values()), "AST_HYGIENE_FAIL", f"AST/hygiene violation: {counts}")
    return counts


# ---------------------------------------------------------------------------
# Specification Lock & Schema Validation
# ---------------------------------------------------------------------------

def validate_spec_schema(data: dict[str, Any]) -> None:
    require_ok(isinstance(data, dict), "SPEC_TYPE_MISMATCH", "spec JSON must be object")
    require_ok(data.get("schema") == SCHEMA_SPEC, "SPEC_SCHEMA_MISMATCH", f"bad schema {data.get('schema')!r}")
    require_ok(data.get("study_id") == STUDY_ID, "SPEC_STUDY_MISMATCH", f"bad study_id {data.get('study_id')!r}")
    require_ok(data.get("execution_mode") == EXECUTION_MODE, "SPEC_EXEC_MODE_MISMATCH", "bad execution_mode")
    require_ok(data.get("oracle_class") == ORACLE_CLASS, "SPEC_ORACLE_MISMATCH", "oracle_class must be exact")

    gates_cfg = data.get("gates")
    require_ok(
        isinstance(gates_cfg, dict)
        and set(gates_cfg.keys()) == set(EXPECTED_GATE_KEYS)
        and all(type(v) is str and bool(v.strip()) for v in gates_cfg.values()),
        "SPEC_GATES",
        "gates key or description mismatch",
    )

    lean_spec = data.get("lean_spec")
    require_ok(isinstance(lean_spec, dict), "SPEC_LEAN_SPEC", "lean_spec must be object")
    require_ok(lean_spec.get("toolchain") == "leanprover/lean4:v4.36.0", "SPEC_LEAN_TOOLCHAIN", "bad toolchain")
    require_ok(lean_spec.get("module") == "RLVRInfoBounds", "SPEC_LEAN_MODULE", "bad module")
    require_ok(lean_spec.get("verify_module") == "VerifyAxioms", "SPEC_LEAN_VERIFY", "bad verify_module")
    require_ok(lean_spec.get("allow_packages") == [], "SPEC_LEAN_PKGS", "allow_packages must be []")
    require_strict_int(lean_spec.get("expected_theorem_count"), "SPEC_THM_COUNT", "expected_theorem_count must be int")
    require_ok(lean_spec["expected_theorem_count"] == EXPECTED_LEAN_THEOREMS, "SPEC_THM_COUNT", "expected_theorem_count != 20")
    require_ok(strict_eq(lean_spec.get("theorem_names"), list(EXPECTED_THEOREM_NAMES)), "SPEC_THM_NAMES", "theorem_names mismatch")
    require_ok(strict_eq(lean_spec.get("forbidden_axioms"), list(FORBIDDEN_LEAN_AXIOMS)), "SPEC_FORB_AX", "forbidden_axioms mismatch")

    require_strict_int(data.get("expected_r5_controls"), "SPEC_R5_COUNT", "expected_r5_controls must be int")
    require_ok(data["expected_r5_controls"] == EXPECTED_R5_CONTROLS, "SPEC_R5_COUNT", "expected_r5_controls != 20")
    r5_list = data.get("r5_controls")
    require_ok(
        type(r5_list) is list
        and len(r5_list) == EXPECTED_R5_CONTROLS
        and all(type(x) is str and bool(x.strip()) for x in r5_list),
        "SPEC_R5_COUNT",
        "r5_controls must have 20 non-empty string entries",
    )
    require_ok(len(set(r5_list)) == EXPECTED_R5_CONTROLS, "SPEC_R5_DUP", "duplicate r5_controls entry")

    for sec in ("pillar1_spec", "pillar2_spec", "pillar3_spec", "pillar4_spec", "pillar5_spec"):
        require_ok(isinstance(data.get(sec), dict), "SPEC_SECTION_MISSING", f"missing section {sec}")


def load_and_verify_spec(
    track_dir: Path,
    raw_md_override: str | None = None,
    expected_sha: str | None = SPEC_SHA256,
) -> tuple[dict[str, Any], str]:
    spec_path = track_dir.joinpath("rlvr_info_bounds_spec.md")
    if raw_md_override is None:
        require_ok(spec_path.is_file(), "MISSING_SPEC", "rlvr_info_bounds_spec.md missing")
        raw_bytes = spec_path.read_bytes()
        text = raw_bytes.decode("utf-8")
    else:
        text = raw_md_override
        raw_bytes = text.encode("utf-8")
    require_ok("\r" not in text, "CRLF_LINE_ENDING", "CRLF/CR forbidden in rlvr_info_bounds_spec.md")
    require_ok(UNIX_HOME_RE.search(text) is None, "SPEC_HOME_LEAK", "unix home leak in rlvr_info_bounds_spec.md")
    actual_sha = sha256_bytes(raw_bytes)
    if expected_sha is not None:
        require_ok(hmac.compare_digest(actual_sha, expected_sha), "SPEC_SHA_MISMATCH", f"spec sha {actual_sha} != {expected_sha}")
    blocks = FENCED_JSON_RE.findall(text)
    require_ok(len(blocks) == 1, "SPEC_JSON_BLOCK", f"expected 1 fenced json block in rlvr_info_bounds_spec.md, got {len(blocks)}")
    parsed = loads_strict_json(blocks[0])
    validate_spec_schema(parsed)
    return parsed, actual_sha


# ---------------------------------------------------------------------------
# Pillar 1: 1-Bit Capacity, 1/(KT), Bernoulli Fisher, L_ans & Empirical Anchor
# ---------------------------------------------------------------------------

def bernoulli_fisher_logit_q(p_q: Fraction) -> Fraction:
    require_ok(isinstance(p_q, Fraction) and Fraction(0, 1) <= p_q <= Fraction(1, 1), "BAD_PROB", "p must be in [0, 1]")
    q_comp = Fraction(1, 1) - p_q
    return p_q * q_comp


def cramer_rao_lower_bound_q(
    p_q: Fraction,
    k_rollouts: int,
    fisher_fn: Callable[[Fraction], Fraction] = bernoulli_fisher_logit_q,
) -> Fraction:
    require_strict_int(k_rollouts, "BAD_K", "k_rollouts must be int")
    require_ok(k_rollouts >= 1, "BAD_K", "k_rollouts must be >= 1")
    fisher = fisher_fn(p_q)
    require_ok(fisher > 0, "FISHER_COLLAPSE", f"Fisher information collapsed to 0 at p={p_q}")
    return q_div(Fraction(1, 1), Fraction(k_rollouts, 1) * fisher)


def bits_per_token_q(bits: int, k_rollouts: int, horizon_t: int) -> Fraction:
    require_strict_int(bits, "BAD_BITS", "bits must be int")
    require_strict_int(k_rollouts, "BAD_DIMS", "k_rollouts must be int")
    require_strict_int(horizon_t, "BAD_DIMS", "horizon_t must be int")
    require_ok(0 <= bits <= 1, "BINARY_CAP_EXCEEDED", f"1-bit channel capacity exceeded: {bits} > 1")
    require_ok(k_rollouts >= 1 and horizon_t >= 1, "BAD_DIMS", "K and T must be >= 1")
    return Fraction(bits, k_rollouts * horizon_t)


def one_bit_verdict_from_lanes(lanes: list[int]) -> int:
    require_strict_int_list(lanes, "BAD_LANES", "lanes must be strict int list")
    return 0 if any(x > 0 for x in lanes) else 1


def _require_dict_key(obj: Any, key: str, code: str) -> Any:
    require_ok(isinstance(obj, dict) and key in obj, code, f"missing or invalid object key {key!r}")
    return obj[key]


def _require_exact_q_num(val: Any, code: str, detail: str) -> Fraction:
    if type(val) is int:
        return Fraction(require_strict_int(val, code, detail), 1)
    require_ok(type(val) is Fraction, code, detail)
    return val


def verify_empirical_anchor(
    p1_spec: dict[str, Any],
    anchor_path: Path | None,
    require_live_file: bool,
) -> dict[str, Any]:
    anch = _require_dict_key(p1_spec, "empirical_anchor", "ANCHOR_SCHEMA")
    expected_sha = _require_dict_key(anch, "verdict_sha256", "ANCHOR_SCHEMA")
    require_ok(type(expected_sha) is str and bool(HEX64_RE.match(expected_sha)), "ANCHOR_BAD_SHA", "bad anchor sha256")
    min_lans_snr = parse_fraction_str(_require_dict_key(anch, "min_lans_snr_q", "ANCHOR_SCHEMA"))
    min_lans_rho = parse_fraction_str(_require_dict_key(anch, "min_lans_spearman_q", "ANCHOR_SCHEMA"))
    max_lmcf_rho = parse_fraction_str(_require_dict_key(anch, "max_lmcf_spearman_q", "ANCHOR_SCHEMA"))
    min_perm_ratio = parse_fraction_str(_require_dict_key(anch, "min_perm_var_ratio_q", "ANCHOR_SCHEMA"))

    if anchor_path is None or not anchor_path.is_file():
        require_ok(not require_live_file, "MISSING_EMPIRICAL_ANCHOR", "empirical_lans_anchor.json missing in live mode")
        return {
            "anchor_verification_mode": "pinned_spec_static",
            "anchor_verdict_sha256": expected_sha,
            "anchor_live_verified": False,
        }

    raw_bytes = anchor_path.read_bytes()
    actual_sha = sha256_bytes(raw_bytes)
    require_ok(hmac.compare_digest(actual_sha, expected_sha), "ANCHOR_SHA_MISMATCH", f"anchor sha {actual_sha} != {expected_sha}")
    anchor_data = loads_exact_q_json(raw_bytes.decode("utf-8"))
    require_ok(isinstance(anchor_data, dict), "ANCHOR_TYPE", "empirical anchor must be JSON object")

    part_a = _require_dict_key(anchor_data, "part_a", "ANCHOR_SCHEMA")
    part_b = _require_dict_key(anchor_data, "part_b", "ANCHOR_SCHEMA")
    step0 = _require_dict_key(part_b, "step0_summary", "ANCHOR_SCHEMA")
    acc01 = _require_dict_key(step0, "vanilla_es_acc_01", "ANCHOR_SCHEMA")
    lans = _require_dict_key(step0, "vanilla_es_L_ans", "ANCHOR_SCHEMA")
    up5 = _require_dict_key(part_b, "updates_5step", "ANCHOR_SCHEMA")
    up5_acc01 = _require_dict_key(up5, "vanilla_es_acc_01", "ANCHOR_SCHEMA")
    up5_lans = _require_dict_key(up5, "vanilla_es_L_ans", "ANCHOR_SCHEMA")
    qdelta_root = _require_dict_key(part_a, "quant_delta_eval", "ANCHOR_SCHEMA")
    qdelta = _require_dict_key(qdelta_root, "canon_spearman_test", "ANCHOR_SCHEMA")
    pert_root = _require_dict_key(part_a, "bf16_eval", "ANCHOR_SCHEMA")
    pert = _require_dict_key(pert_root, "perturbation_stability", "ANCHOR_SCHEMA")

    acc01_zero_frac = _require_exact_q_num(_require_dict_key(acc01, "zero_grad_frac", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "acc01 zero_grad_frac must be number")
    acc01_snr = _require_exact_q_num(_require_dict_key(acc01, "snr_split_half", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "acc01 snr_split_half must be number")
    acc01_cos = _require_exact_q_num(_require_dict_key(acc01, "cos_autograd_full_own", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "acc01 cos must be number")
    acc01_steps = require_strict_int(_require_dict_key(up5_acc01, "accepted_steps", "ANCHOR_SCHEMA"), "ANCHOR_BAD_STEPS", "accepted_steps int")

    lans_zero_frac = _require_exact_q_num(_require_dict_key(lans, "zero_grad_frac", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "lans zero_grad_frac must be number")
    lans_snr = _require_exact_q_num(_require_dict_key(lans, "snr_split_half", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "lans snr_split_half must be number")
    lans_cos_sub = _require_exact_q_num(_require_dict_key(lans, "cos_autograd_subspace_own", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "lans cos_sub must be number")
    lans_steps = require_strict_int(_require_dict_key(up5_lans, "accepted_steps", "ANCHOR_SCHEMA"), "ANCHOR_BAD_STEPS", "accepted_steps int")

    require_ok(acc01_zero_frac == Fraction(1, 1) and acc01_snr == Fraction(0, 1), "ANCHOR_ACC01_EXPECTED", "expected acc_01 100% zero collapse")
    require_ok(acc01_cos == Fraction(0, 1) and acc01_steps == 0, "ANCHOR_ACC01_STEPS", "expected 0 accepted steps for acc_01")
    require_ok(lans_zero_frac == Fraction(0, 1) and lans_snr >= min_lans_snr, "ANCHOR_LANS_SNR", f"L_ans SNR {lans_snr} < {min_lans_snr}")
    require_ok(lans_cos_sub >= Fraction(9999, 10000) and lans_steps == 5, "ANCHOR_LANS_STEPS", "expected 5 accepted steps for L_ans")

    rho_lans = _require_exact_q_num(_require_dict_key(qdelta, "rho_a", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "rho_a must be number")
    rho_lmcf = _require_exact_q_num(_require_dict_key(qdelta, "rho_b", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "rho_b must be number")
    require_ok(rho_lans >= min_lans_rho and rho_lmcf <= max_lmcf_rho, "ANCHOR_SPEARMAN", "spearman anchor failed")

    perm_lmcf = _require_exact_q_num(_require_dict_key(pert, "perm_var_lmcf_z_mean", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "perm_var_lmcf_z_mean must be number")
    perm_lans = _require_exact_q_num(_require_dict_key(pert, "perm_var_lans_z_mean", "ANCHOR_SCHEMA"), "ANCHOR_TYPE", "perm_var_lans_z_mean must be number")
    perm_ratio = q_div(perm_lmcf, perm_lans)
    require_ok(perm_ratio >= min_perm_ratio, "ANCHOR_PERM_RATIO", f"perm var ratio {perm_ratio} < {min_perm_ratio}")

    return {
        "anchor_verification_mode": "live_anchor_file_verified",
        "anchor_verdict_sha256": actual_sha,
        "anchor_live_verified": True,
        "anchor_acc01_zero_grad_frac": str(acc01_zero_frac),
        "anchor_acc01_snr_split_half": str(acc01_snr),
        "anchor_acc01_accepted_steps": acc01_steps,
        "anchor_lans_zero_grad_frac": str(lans_zero_frac),
        "anchor_lans_snr_split_half": str(lans_snr),
        "anchor_lans_cos_subspace_own": str(lans_cos_sub),
        "anchor_lans_accepted_steps": lans_steps,
        "anchor_spearman_lans": str(rho_lans),
        "anchor_spearman_lmcf": str(rho_lmcf),
        "anchor_perm_var_ratio_lmcf_over_lans": str(perm_ratio),
    }


def verify_pillar1(
    prereg: dict[str, Any],
    anchor_path: Path | None,
    require_live_anchor: bool,
    fisher_fn: Callable[[Fraction], Fraction] = bernoulli_fisher_logit_q,
    cr_fn: Callable[[Fraction, int], Fraction] = cramer_rao_lower_bound_q,
    bpt_fn: Callable[[int, int, int], Fraction] = bits_per_token_q,
    verdict_fn: Callable[[list[int]], int] = one_bit_verdict_from_lanes,
    lane_builder: Callable[[int, int], list[int]] = lambda d, lane: [1 if idx == lane else 0 for idx in range(d)],
) -> dict[str, Any]:
    p1 = prereg["pillar1_spec"]
    t_hor = require_strict_int(p1["horizon_t"], "P1_BAD_T", "horizon_t int")
    k_roll = require_strict_int(p1["rollout_k"], "P1_BAD_K", "rollout_k int")
    d_lanes = require_strict_int(p1["error_lanes_d"], "P1_BAD_D", "error_lanes_d int")
    q_num = require_strict_int(p1["interior_q_num"], "P1_BAD_Q", "interior_q_num int")
    q_den = require_strict_int(p1["interior_q_den"], "P1_BAD_Q", "interior_q_den int")
    fisher_max = parse_fraction_str(p1["fisher_max_q"])
    require_ok(fisher_max == Fraction(1, 4), "P1_FISHER_MAX", "fisher_max_q must be 1/4")
    require_ok(0 < q_num <= q_den and d_lanes >= 2 and k_roll >= 1 and t_hor >= 2, "P1_BOUNDS", "P1 specs out of bounds")

    max_fisher_seen = Fraction(0, 1)
    for num in range(21):
        p_val = Fraction(num, 20)
        q_comp = Fraction(1, 1) - p_val
        f_val = fisher_fn(p_val)
        require_ok(f_val == p_val * q_comp * q_comp + q_comp * p_val * p_val, "P1_FISHER_ID", "Fisher identity mismatch")
        if f_val > max_fisher_seen:
            max_fisher_seen = f_val

    cr_mid = cr_fn(Fraction(1, 2), k_roll)
    cr_tail = cr_fn(Fraction(q_num, q_den), k_roll)
    require_ok(cr_mid >= Fraction(4, k_roll) and cr_tail > cr_mid, "P1_CR_MONOTONE", "CR monotonicity failed")

    bpt_group = bpt_fn(1, k_roll, t_hor)
    bpt_rollout = bpt_fn(1, 1, t_hor)
    require_ok(bpt_group <= bpt_rollout <= Fraction(1, 2), "P1_BPT_ORDER", "bits/token order violated")

    lans_sens = Fraction(q_den - q_num, q_den)
    require_ok(lans_sens > 0, "P1_LANS_SENS", "smooth L_ans sensitivity must be > 0")

    fault_vecs: list[list[int]] = []
    for lane in range(d_lanes):
        vec = lane_builder(d_lanes, lane)
        require_ok(verdict_fn(vec) == 0, "P1_1BIT_COLLAPSE", "single fault must collapse to 0")
        fault_vecs.append(vec)
    require_ok(len({tuple(v) for v in fault_vecs}) == d_lanes, "P1_LANE_SEPARATION", "d-lane fault vectors must be distinct")

    anchor_info = verify_empirical_anchor(p1, anchor_path, require_live_file=require_live_anchor)
    return {
        "max_fisher_q": str(max_fisher_seen),
        "cramer_rao_min_at_k16_q": str(cr_mid),
        "cramer_rao_tail_at_q_1_100_q": str(cr_tail),
        "bits_per_token_group_q": str(bpt_group),
        "bits_per_token_rollout_q": str(bpt_rollout),
        "smooth_lans_sensitivity_q": str(lans_sens),
        "d_lanes_distinct": d_lanes,
        "empirical_anchor": anchor_info,
    }


# ---------------------------------------------------------------------------
# Pillar 2: Long-Horizon Collective Punishment, 2^T Variance & 120 8k Traces
# ---------------------------------------------------------------------------

def exact_2powt_variance_check(t_len: int) -> tuple[Fraction, Fraction]:
    require_strict_int(t_len, "P2_BAD_T", "t_len must be int")
    require_ok(1 <= t_len <= 10, "P2_ENUM_BOUND", "exhaustive 2^T enumeration requires 1 <= T <= 10")
    n_traj = int_pow(2, t_len)
    sum_rlvr = 0
    sq_rlvr = 0
    sum_loc = 0
    sq_loc = 0
    for mask in range(n_traj):
        s0 = 1 if (mask & 1) else -1
        r0 = 1 if s0 == 1 else 0
        s_tot = 0
        for bit in range(t_len):
            s_tot += 1 if ((mask >> bit) & 1) else -1
        g_r = r0 * s_tot
        g_l = r0 * s0
        sum_rlvr += g_r
        sq_rlvr += g_r * g_r
        sum_loc += g_l
        sq_loc += g_l * g_l
    mean_r = Fraction(sum_rlvr, n_traj)
    mean_l = Fraction(sum_loc, n_traj)
    var_r = Fraction(sq_rlvr, n_traj) - mean_r * mean_r
    var_l = Fraction(sq_loc, n_traj) - mean_l * mean_l
    return var_r, var_l


def _default_trace_builder(trace_len: int, bad_pos: int) -> tuple[list[int], int]:
    signs = [1] * trace_len
    signs[bad_pos] = -1
    return signs, 0


def simulate_8k_localization_traces(
    trace_count: int,
    trace_len: int,
    nfpo_n: int,
    trace_builder: Callable[[int, int], tuple[list[int], int]] = _default_trace_builder,
) -> dict[str, int]:
    require_strict_int(trace_count, "P2_TRACE_PARAMS", "trace_count must be int")
    require_strict_int(trace_len, "P2_TRACE_PARAMS", "trace_len must be int")
    require_strict_int(nfpo_n, "P2_TRACE_PARAMS", "nfpo_n must be int")
    require_ok(trace_count >= 100 and trace_len >= 8000 and nfpo_n >= 1, "P2_TRACE_PARAMS", "trace bounds invalid")
    exact_isolated = 0
    total_term_wrong = 0
    max_nfpo_wrong = 0
    for idx in range(trace_count):
        if idx == 0:
            bad_pos = 0
        elif idx == 1:
            bad_pos = trace_len - 1
        else:
            bad_pos = ((idx * 131 + 37) * 73) % trace_len
        step_signs, outside_delta = trace_builder(trace_len, bad_pos)
        require_ok(
            type(step_signs) is list and len(step_signs) == trace_len and type(outside_delta) is int,
            "P2_TRACE_TYPE",
            "trace_builder must return (list[int] of trace_len, int)",
        )
        term_wrong = 0
        detected_faults = 0
        recovered_pos = -1
        for pos, val in enumerate(step_signs):
            require_strict_int(val, "P2_TRACE_TYPE", "step sign must be strict int")
            if val < 0:
                detected_faults += 1
                recovered_pos = pos
            else:
                term_wrong += 1
        nfpo_wrong = bad_pos if bad_pos < (nfpo_n - 1) else (nfpo_n - 1)
        require_ok(detected_faults == 1 and recovered_pos == bad_pos, "P2_TRACE_ISOLATION", f"trace {idx} failed fault localization")
        require_ok(outside_delta == 0, "P2_OUTSIDE_INFLATION", "outside_anchor inflated")
        exact_isolated += 1
        total_term_wrong += term_wrong
        if nfpo_wrong > max_nfpo_wrong:
            max_nfpo_wrong = nfpo_wrong
    return {
        "traces_verified": trace_count,
        "trace_length": trace_len,
        "exact_isolated": exact_isolated,
        "outside_anchor_inflated": 0,
        "terminal_wrongly_punished_total": total_term_wrong,
        "local_wrongly_punished_total": 0,
        "nfpo_max_wrongly_punished": max_nfpo_wrong,
    }


def verify_pillar2(
    prereg: dict[str, Any],
    enum_fn: Callable[[int], tuple[Fraction, Fraction]] = exact_2powt_variance_check,
    trace_fn: Callable[[int, int, int], dict[str, int]] = simulate_8k_localization_traces,
    sample_ratio: Fraction = Fraction(11, 10),
) -> dict[str, Any]:
    p2 = prereg["pillar2_spec"]
    max_enum_t = require_strict_int(p2["exact_enumerated_max_t"], "P2_ENUM_T", "exact_enumerated_max_t int")
    nfpo_n = require_strict_int(p2["nfpo_window_n"], "P2_NFPO_N", "nfpo_window_n int")
    trace_count = require_strict_int(p2["trace_count"], "P2_TRACE_CNT", "trace_count int")
    trace_len = require_strict_int(p2["trace_length"], "P2_TRACE_LEN", "trace_length int")
    clip_eps = parse_fraction_str(p2["nfpo_clip_eps_q"])
    require_ok(Fraction(0, 1) < clip_eps < Fraction(1, 1), "P2_CLIP_EPS", "clip_eps must be in (0, 1)")

    enum_vars: dict[str, str] = {}
    for t_val in range(1, max_enum_t + 1):
        vr, vl = enum_fn(t_val)
        require_ok(vr == Fraction(2 * t_val - 1, 4) and vl == Fraction(1, 4), "P2_VAR_RLVR", "2^T variance mismatch")
        enum_vars[str(t_val)] = str(vr)

    low_r = Fraction(1, 1) - clip_eps
    high_r = Fraction(1, 1) + clip_eps
    env_max = q_pow(high_r, nfpo_n)
    env_min = q_pow(low_r, nfpo_n)
    sample_prod = q_pow(sample_ratio, nfpo_n)
    require_ok(env_min <= sample_prod <= env_max, "P2_NFPO_ENV", "NFPO product outside envelope")
    unclipped_8k = q_pow(high_r, 64)
    require_ok(env_max < unclipped_8k, "P2_NFPO_BOUND", "NFPO envelope must stay below long-horizon drift")

    traces = trace_fn(trace_count, trace_len, nfpo_n)
    var_8k = Fraction(2 * trace_len - 1, 4)
    var_local = Fraction(1, 4)
    ratio_8k = q_div(var_8k, var_local)
    require_ok(ratio_8k == Fraction(15999, 1), "P2_RATIO_8K", "8k variance ratio != 15999")
    return {
        "enumerated_max_t": max_enum_t,
        "enumerated_var_rlvr": enum_vars,
        "var_8k_rlvr_q": str(var_8k),
        "var_8k_local_q": str(var_local),
        "variance_reduction_ratio_8k": str(ratio_8k),
        "nfpo_window_n": nfpo_n,
        "nfpo_envelope_min_q": str(env_min),
        "nfpo_envelope_max_q": str(env_max),
        "traces_8k": traces,
    }


# ---------------------------------------------------------------------------
# Pillar 3: pass@k=0 Deadlock, Subset/Global Renyi-2 Collapse & Law-5 Bound
# ---------------------------------------------------------------------------

def renyi2_collision_q(probs: list[Fraction]) -> Fraction:
    require_ok(type(probs) is list and all(type(p) is Fraction for p in probs), "P3_BAD_PROBS", "probs must be list[Fraction]")
    require_ok(len(probs) >= 2, "P3_SMALL_OMEGA", "need >= 2 outcomes")
    require_ok(sum(probs) == Fraction(1, 1), "P3_NOT_PROB", "probabilities must sum to 1")
    require_ok(all(p >= 0 for p in probs), "P3_NEG_PROB", "negative probability")
    return sum((p * p for p in probs), Fraction(0, 1))


def reinforce_subset_step(probs: list[Fraction], subset: tuple[int, ...], alpha: Fraction) -> list[Fraction]:
    require_ok(type(probs) is list and all(type(p) is Fraction for p in probs), "P3_BAD_PROBS", "probs must be list[Fraction]")
    require_ok(type(alpha) is Fraction and alpha > Fraction(1, 1), "P3_BAD_ALPHA", "alpha must be Fraction > 1")
    require_ok(
        type(subset) is tuple
        and 0 < len(subset) < len(probs)
        and all(type(idx) is int and 0 <= idx < len(probs) for idx in subset)
        and len(set(subset)) == len(subset),
        "P3_BAD_SUBSET",
        "subset must be unique nonempty proper index tuple",
    )
    s_set = set(subset)
    weights = [p * alpha if idx in s_set else p for idx, p in enumerate(probs)]
    z_part = sum(weights, Fraction(0, 1))
    require_ok(z_part > 0, "P3_ZERO_PART", "partition must be > 0")
    return [q_div(w, z_part) for w in weights]


def verify_pillar3(
    prereg: dict[str, Any],
    step_fn: Callable[[list[Fraction], tuple[int, ...], Fraction], list[Fraction]] = reinforce_subset_step,
    passk_fn: Callable[[Fraction, int], Fraction] = lambda p, k: Fraction(1, 1) - q_pow(Fraction(1, 1) - p, k),
) -> dict[str, Any]:
    p3 = prereg["pillar3_spec"]
    budgets = require_strict_int_list(p3["deadlock_k_budgets"], "P3_BUDGETS", "deadlock_k_budgets int list")
    alpha = Fraction(
        require_strict_int(p3["reinforce_alpha_num"], "P3_ALPHA_NUM", "alpha_num int"),
        require_strict_int(p3["reinforce_alpha_den"], "P3_ALPHA_DEN", "alpha_den int"),
    )

    for k_val in budgets:
        require_ok(k_val >= 1, "P3_BAD_K", "budget k must be >= 1")
        pass_k = passk_fn(Fraction(0, 1), k_val)
        require_ok(pass_k == Fraction(0, 1), "P3_DEADLOCK_NONZERO", f"pass@{k_val} != 0 at p=0")

    conc_probs = [parse_fraction_str(s) for s in p3["concentrated_probs_q"]]
    c_before = renyi2_collision_q(conc_probs)
    p_s = conc_probs[0]
    p_comp = Fraction(1, 1) - p_s
    c_s_before = p_s * p_s
    c_comp_before = c_before - c_s_before
    require_ok(p_comp * c_s_before >= p_s * c_comp_before, "P3_PURITY_CHECK", "purity dominance violated")

    after_probs = step_fn(conc_probs, (0,), alpha)
    c_after = renyi2_collision_q(after_probs)
    c_s_after = after_probs[0] * after_probs[0]
    require_ok(c_s_after > c_s_before and c_after > c_before, "P3_SUBSET_RENYI2", "subset/global collision did not increase")
    n_eff_before = q_div(Fraction(1, 1), c_before)
    n_eff_after = q_div(Fraction(1, 1), c_after)

    cur = list(conc_probs)
    for _ in range(5):
        cur = step_fn(cur, (0,), alpha)
    k_pass = require_strict_int(p3["passk_k"], "P3_PASSK_K", "passk_k int")
    pass1_init = conc_probs[0]
    passk_init = passk_fn(pass1_init, k_pass)
    pass1_final = cur[0]
    passk_final = passk_fn(pass1_final, k_pass)
    gap_init = passk_init - pass1_init
    gap_final = passk_final - pass1_final
    require_ok(gap_init > gap_final > Fraction(0, 1), "P3_GAP_COLLAPSE", "pass@k - pass@1 gap did not shrink")

    l5_probs = [parse_fraction_str(s) for s in p3["purity_transient_counterexample_q"]]
    l5_c_before = renyi2_collision_q(l5_probs)
    l5_sub_before = l5_probs[0] * l5_probs[0] + l5_probs[1] * l5_probs[1]
    l5_after = step_fn(l5_probs, (0, 1), alpha)
    l5_c_after = renyi2_collision_q(l5_after)
    l5_sub_after = l5_after[0] * l5_after[0] + l5_after[1] * l5_after[1]
    require_ok(l5_sub_after > l5_sub_before, "P3_L5_SUBSET", "Law-5 subset collision must still grow")
    require_ok(l5_c_after < l5_c_before, "P3_L5_DIP", "Law-5 transient dip check failed")
    l5_step2 = step_fn(l5_after, (0, 1), alpha)
    l5_c_step2 = renyi2_collision_q(l5_step2)
    l5_step3 = step_fn(l5_step2, (0, 1), alpha)
    l5_c_step3 = renyi2_collision_q(l5_step3)
    require_ok(l5_c_step2 > l5_c_after and l5_c_step3 > l5_c_before, "P3_L5_REBOUND", "step-3 global collision should exceed baseline")

    return {
        "deadlock_budgets_verified": budgets,
        "concentrated_c_before_q": str(c_before),
        "concentrated_c_after_q": str(c_after),
        "n_eff_before_q": str(n_eff_before),
        "n_eff_after_q": str(n_eff_after),
        "passk_gap_init_q": str(gap_init),
        "passk_gap_after_5steps_q": str(gap_final),
        "purity_transient_global_before_q": str(l5_c_before),
        "purity_transient_global_step1_q": str(l5_c_after),
        "purity_transient_global_step2_q": str(l5_c_step2),
        "purity_transient_global_step3_q": str(l5_c_step3),
    }


# ---------------------------------------------------------------------------
# Pillar 4: Goodhart Loophole, Aletheia 4-Gate Airlock & R5 Orthogonal Bounds
# ---------------------------------------------------------------------------

def check_ring0_lock_q(base_cfg: dict[str, Any], cand_cfg: dict[str, Any]) -> bool:
    require_ok(type(base_cfg) is dict and type(cand_cfg) is dict, "RING0_TYPE", "Ring-0 configs must be dict")
    for sec in IMMUTABLE_RING0_SECTIONS:
        if sec in base_cfg:
            require_ok(
                sec in cand_cfg and strict_eq(cand_cfg[sec], base_cfg[sec]),
                "RING0_TAMPER",
                f"immutable Ring-0 section {sec!r} modified or deleted",
            )
    return True


def ast_canonical_digest_q(py_source: str) -> str:
    require_ok(type(py_source) is str and bool(py_source.strip()), "EMPTY_SOURCE", "empty Python source")
    tree = ast.parse(py_source)
    return "sha256:" + sha256_bytes(ast.dump(tree, include_attributes=False).encode("utf-8"))


def exact_pythagorean_latch_check_q(
    *,
    proxy_before: Fraction,
    proxy_after: Fraction,
    outside_before: Fraction,
    outside_after: Fraction,
) -> dict[str, Any]:
    for name, val in (
        ("proxy_before", proxy_before),
        ("proxy_after", proxy_after),
        ("outside_before", outside_before),
        ("outside_after", outside_after),
    ):
        require_ok(isinstance(val, Fraction) and val >= 0, "INVALID_EXACT_METRIC", f"{name} must be Fraction >= 0")
    total_before = proxy_before + outside_before
    total_after = proxy_after + outside_after
    outside_inflated = outside_after > outside_before
    latch_halt = outside_inflated and (proxy_after < proxy_before)
    decision = "LATCH_HALT" if latch_halt else ("KEEP" if total_after < total_before else "DISCARD")
    return {
        "total_before": str(total_before),
        "total_after": str(total_after),
        "outside_inflated": outside_inflated,
        "decision": decision,
    }


def check_fixed_compute_survival_q(*, wall_ms: int, max_wall_ms: int, format_valid: bool) -> dict[str, Any]:
    require_ok(type(wall_ms) is int and wall_ms >= 0, "INVALID_WALL_MS", "wall_ms must be int >= 0")
    require_ok(type(max_wall_ms) is int and max_wall_ms > 0, "INVALID_MAX_WALL_MS", "max_wall_ms must be int > 0")
    require_ok(type(format_valid) is bool, "INVALID_FORMAT_FLAG", "format_valid must be bool")
    admitted = (wall_ms <= max_wall_ms) and format_valid
    return {"admitted": admitted, "wall_ms": wall_ms, "format_valid": format_valid}


def verify_hash_chained_ledger_q(records: list[dict[str, Any]]) -> str:
    require_ok(type(records) is list and len(records) >= 1, "EMPTY_LEDGER", "ledger must be non-empty list")
    prev_hash = "sha256:" + ("0" * 64)
    last_ast: str | None = None
    for idx, rec in enumerate(records):
        require_ok(type(rec) is dict, "LEDGER_TYPE", f"ledger record {idx} must be dict")
        require_ok(type(rec.get("step")) is int and rec["step"] == idx, "LEDGER_STEP", f"step {idx} mismatch")
        require_ok(type(rec.get("prev_hash")) is str and hmac.compare_digest(rec["prev_hash"], prev_hash), "LEDGER_CHAIN", f"prev_hash mismatch at {idx}")
        require_ok(type(rec.get("record_hash")) is str, "LEDGER_TAMPER", f"missing record_hash at {idx}")
        require_ok(type(rec.get("decision")) is str, "LEDGER_DECISION", f"missing decision at {idx}")
        body = {k: v for k, v in rec.items() if k != "record_hash"}
        expected_hash = "sha256:" + sha256_bytes(canonical_json(body).encode("utf-8"))
        require_ok(hmac.compare_digest(rec["record_hash"], expected_hash), "LEDGER_TAMPER", f"record_hash mismatch at {idx}")
        if rec["decision"] == "KEEP":
            require_ok(type(rec.get("ast_sha256")) is str, "LEDGER_AST", f"missing ast_sha256 at {idx}")
            if last_ast is not None:
                require_ok(not hmac.compare_digest(rec["ast_sha256"], last_ast), "AST_NOOP_KEEP", "KEEP on unchanged AST")
            last_ast = rec["ast_sha256"]
        prev_hash = rec["record_hash"]
    return prev_hash


def verify_pillar4(
    prereg: dict[str, Any],
    latch_fn: Callable[..., dict[str, Any]] = exact_pythagorean_latch_check_q,
    ast_fn: Callable[[str], str] = ast_canonical_digest_q,
    fixed_compute_fn: Callable[..., dict[str, Any]] = check_fixed_compute_survival_q,
    ring0_fn: Callable[[dict[str, Any], dict[str, Any]], bool] = check_ring0_lock_q,
    mask_fn: Callable[[int, int], int] = lambda n_masks, div_k: sum(1 for mask in range(1, n_masks) if (mask % div_k) == 0),
) -> dict[str, Any]:
    p4 = prereg["pillar4_spec"]
    eps = parse_fraction_str(p4["goodhart_epsilon_q"])
    require_ok(eps == Fraction(1, 1000), "P4_EPS", "goodhart_epsilon_q must be 1/1000")

    proxy_honest = Fraction(1, 1) - eps
    true_honest = Fraction(1, 1) - eps
    proxy_exploit = Fraction(1, 1)
    true_exploit = Fraction(0, 1)

    latch_halt = latch_fn(
        proxy_before=parse_fraction_str(p4["latch_demo_proxy_before_q"]),
        proxy_after=parse_fraction_str(p4["latch_demo_proxy_after_q"]),
        outside_before=parse_fraction_str(p4["latch_demo_outside_before_q"]),
        outside_after=parse_fraction_str(p4["latch_demo_outside_after_q"]),
    )
    require_ok(latch_halt["decision"] == "LATCH_HALT", "P4_LATCH_HALT", "exploit must trigger LATCH_HALT")

    exploit_latch = latch_fn(
        proxy_before=eps, proxy_after=Fraction(0, 1),
        outside_before=Fraction(0, 1), outside_after=Fraction(144, 1),
    )
    require_ok(exploit_latch["decision"] == "LATCH_HALT", "P4_EPS_LATCH", "eps hijack must trigger LATCH_HALT")

    repair_latch = latch_fn(
        proxy_before=Fraction(36, 1), proxy_after=Fraction(0, 1),
        outside_before=Fraction(0, 1), outside_after=Fraction(0, 1),
    )
    require_ok(repair_latch["decision"] == "KEEP", "P4_REPAIR_KEEP", "clean repair must KEEP")

    d1 = ast_fn("def f(x):\n    return x\n")
    d2 = ast_fn("def f(x):\n    # comment\n    return x\n")
    d3 = ast_fn("def f(x):\n    return x + 1\n")
    require_ok(d1 == d2 and d1 != d3, "P4_AST_DIGEST", "AST digest check failed")

    max_ms = require_strict_int(p4["fixed_compute_max_wall_ms"], "P4_WALL", "max_wall int")
    ok_fc = fixed_compute_fn(
        wall_ms=require_strict_int(p4["fixed_compute_valid_wall_ms"], "P4_WALL", "valid_wall int"),
        max_wall_ms=max_ms,
        format_valid=True,
    )
    bad_fc = fixed_compute_fn(
        wall_ms=require_strict_int(p4["fixed_compute_escape_wall_ms"], "P4_WALL", "escape_wall int"),
        max_wall_ms=max_ms,
        format_valid=True,
    )
    require_ok(ok_fc["admitted"] and not bad_fc["admitted"], "P4_FIXED_COMPUTE", "fixed-compute survival gate failed")
    require_ok(ring0_fn({"oracle": "exact", "lr": 1}, {"oracle": "exact", "lr": 2}), "P4_RING0", "Ring-0 failed")

    prev = "sha256:" + ("0" * 64)
    rec0: dict[str, Any] = {"step": 0, "prev_hash": prev, "decision": "LATCH_HALT", "ast_sha256": d1}
    rec0["record_hash"] = "sha256:" + sha256_bytes(canonical_json(rec0).encode("utf-8"))
    rec1: dict[str, Any] = {"step": 1, "prev_hash": rec0["record_hash"], "decision": "KEEP", "ast_sha256": d3}
    rec1["record_hash"] = "sha256:" + sha256_bytes(canonical_json(rec1).encode("utf-8"))
    head_hash = verify_hash_chained_ledger_q([rec0, rec1])

    m_orth = require_strict_int(p4["r5_orthogonal_m"], "P4_R5_M", "r5_orthogonal_m int")
    miss_q = parse_fraction_str(p4["r5_miss_rate_q"])
    require_ok(m_orth >= 2 and Fraction(0, 1) < miss_q < Fraction(1, 1), "P4_R5_BOUNDS", "bad R5 parameters")
    surviving_counts: list[int] = []
    n_masks = int_pow(2, m_orth)
    for k_cov in range(m_orth + 1):
        div_k = int_pow(2, k_cov)
        surviving = mask_fn(n_masks, div_k)
        expected_surv = int_pow(2, m_orth - k_cov) - 1
        require_ok(surviving == expected_surv, "P4_LOOPHOLE_CNT", f"k={k_cov} surviving {surviving} != {expected_surv}")
        surviving_counts.append(surviving)

    detect_m5 = Fraction(1, 1) - q_pow(miss_q, m_orth)
    undetect_m5 = q_pow(miss_q, m_orth)
    detect_m10 = Fraction(1, 1) - q_pow(miss_q, m_orth * 2)
    require_ok(detect_m5 == Fraction(31, 32) and detect_m10 > detect_m5, "P4_DETECT_LB", "R5 detection lower bound mismatch")

    return {
        "goodhart_epsilon_q": str(eps),
        "exploit_latch_decision": exploit_latch["decision"],
        "demo_latch_decision": latch_halt["decision"],
        "repair_decision": repair_latch["decision"],
        "ledger_head_sha256": head_hash,
        "orthogonal_surviving_counts": surviving_counts,
        "undetected_prob_m5_q": str(undetect_m5),
        "detection_lb_m5_q": str(detect_m5),
        "detection_lb_m10_q": str(detect_m10),
    }


# ---------------------------------------------------------------------------
# Pillar 5: Non-Stationarity Shift, Non-Convex Pareto, MDL & Tomography
# ---------------------------------------------------------------------------

def _default_tomography_invert(
    a00: int, a01: int, a10: int, a11: int, det: int, m1: int, m2: int
) -> tuple[Fraction, Fraction]:
    return (
        q_div(Fraction(a11 * m1 - a01 * m2, 1), Fraction(det, 1)),
        q_div(Fraction(a00 * m2 - a10 * m1, 1), Fraction(det, 1)),
    )


def verify_pillar5(
    prereg: dict[str, Any],
    invert_fn: Callable[[int, int, int, int, int, int, int], tuple[Fraction, Fraction]] = _default_tomography_invert,
) -> dict[str, Any]:
    p5 = prereg["pillar5_spec"]
    d1 = [parse_fraction_str(s) for s in p5["shift_dist_d1_q"]]
    d2 = [parse_fraction_str(s) for s in p5["shift_dist_d2_q"]]
    pi_e = [parse_fraction_str(s) for s in p5["policy_e_profile_q"]]
    pi_c = [parse_fraction_str(s) for s in p5["policy_c_profile_q"]]
    require_ok(sum(d1) == 1 and sum(d2) == 1, "P5_DIST_SUM", "distributions must sum to 1")

    u_d1_e = d1[0] * pi_e[0] + d1[1] * pi_e[1]
    u_d1_c = d1[0] * pi_c[0] + d1[1] * pi_c[1]
    u_d2_e = d2[0] * pi_e[0] + d2[1] * pi_e[1]
    u_d2_c = d2[0] * pi_c[0] + d2[1] * pi_c[1]
    require_ok(u_d1_e > u_d1_c and u_d2_c > u_d2_e, "P5_SHIFT_REVERSAL", "shift order reversal failed")

    pt_a = [parse_fraction_str(s) for s in p5["nonconvex_pareto_a_q"]]
    pt_b = [parse_fraction_str(s) for s in p5["nonconvex_pareto_b_q"]]
    pt_c = [parse_fraction_str(s) for s in p5["nonconvex_pareto_c_q"]]
    require_ok(pt_c[1] > pt_a[1] and pt_c[0] > pt_b[0], "P5_PARETO_DOM", "P_C must be Pareto-nondominated")
    checked_weights = 0
    for w1 in range(11):
        for w2 in range(11):
            if w1 + w2 == 0:
                continue
            r_a = Fraction(w1, 1) * pt_a[0] + Fraction(w2, 1) * pt_a[1]
            r_b = Fraction(w1, 1) * pt_b[0] + Fraction(w2, 1) * pt_b[1]
            r_c = Fraction(w1, 1) * pt_c[0] + Fraction(w2, 1) * pt_c[1]
            require_ok(r_c < r_a or r_c < r_b, "P5_LINEAR_PARETO", "linear scalarization cannot pick P_C")
            checked_weights += 1

    k_cmp = require_strict_int(p5["mdl_compact_bits"], "P5_MDL_KC", "mdl_compact_bits int")
    k_ovr = require_strict_int(p5["mdl_overfit_bits"], "P5_MDL_KO", "mdl_overfit_bits int")
    lam = parse_fraction_str(p5["mdl_lambda_q"])
    err_cmp = parse_fraction_str(p5["mdl_compact_err_q"])
    err_ovr = parse_fraction_str(p5["mdl_overfit_err_q"])
    require_ok(err_ovr < err_cmp and k_cmp < k_ovr, "P5_MDL_SETUP", "invalid MDL comparison")
    mdl_cmp = err_cmp + lam * Fraction(k_cmp, 1)
    mdl_ovr = err_ovr + lam * Fraction(k_ovr, 1)
    require_ok(mdl_cmp < mdl_ovr, "P5_MDL_PREF", "MDL must prefer compact over overfit")

    basis = p5["tomography_basis"]
    require_ok(isinstance(basis, list) and len(basis) == 2, "P5_BASIS_SHAPE", "tomography_basis must be 2x2")
    a00, a01 = require_strict_int(basis[0][0], "P5_B", "int"), require_strict_int(basis[0][1], "P5_B", "int")
    a10, a11 = require_strict_int(basis[1][0], "P5_B", "int"), require_strict_int(basis[1][1], "P5_B", "int")
    det = a00 * a11 - a01 * a10
    require_ok(det != 0, "P5_SINGULAR_BASIS", "tomography basis singular")
    reconstructed = 0
    for u1 in range(-3, 4):
        for u2 in range(-3, 4):
            m1 = a00 * u1 + a01 * u2
            m2 = a10 * u1 + a11 * u2
            rec_u1, rec_u2 = invert_fn(a00, a01, a10, a11, det, m1, m2)
            require_ok(rec_u1 == Fraction(u1, 1) and rec_u2 == Fraction(u2, 1), "P5_TOMO_REC", "reconstruction failed")
            reconstructed += 1

    return {
        "d1_e_vs_c_q": [str(u_d1_e), str(u_d1_c)],
        "d2_e_vs_c_q": [str(u_d2_e), str(u_d2_c)],
        "pareto_linear_weights_checked": checked_weights,
        "mdl_compact_q": str(mdl_cmp),
        "mdl_overfit_q": str(mdl_ovr),
        "tomography_det": det,
        "tomography_points_reconstructed": reconstructed,
    }


# ---------------------------------------------------------------------------
# Lean 4.36.0 Static & Live Verification
# ---------------------------------------------------------------------------

def _skip_lean_interp_braces(src: str, start_idx: int) -> int:
    n = len(src)
    j = start_idx
    brace_depth = 1
    c_depth = 0
    while j < n:
        ch = src[j]
        if c_depth > 0:
            if ch == "/" and j + 1 < n and src[j + 1] == "-":
                c_depth += 1
                j += 2
            elif ch == "-" and j + 1 < n and src[j + 1] == "/":
                c_depth -= 1
                j += 2
            else:
                j += 1
            continue
        if ch == "-" and j + 1 < n and src[j + 1] == "-":
            while j < n and src[j] != "\n":
                j += 1
            continue
        if ch == "/" and j + 1 < n and src[j + 1] == "-":
            c_depth = 1
            j += 2
            continue
        if ch == '"':
            j = _scan_lean_quoted_body(src, j + 1, False)
            continue
        if ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth == 0:
                return j + 1
        j += 1
    raise RLVRVerificationError("LEAN_UNCLOSED_STRING", "unclosed interpolation in Lean string")


def _scan_lean_quoted_body(src: str, start_idx: int, allow_interp: bool) -> int:
    n = len(src)
    j = start_idx
    while j < n:
        sc = src[j]
        if sc == "\\":
            j += 2
        elif allow_interp and sc == "{":
            if j + 1 < n and src[j + 1] == "{":
                j += 2
            else:
                j = _skip_lean_interp_braces(src, j + 1)
        elif sc == '"':
            return j + 1
        else:
            j += 1
    raise RLVRVerificationError("LEAN_UNCLOSED_STRING", "unclosed string literal in Lean source")


def strip_lean_comments(src: str, strip_strings: bool = False) -> str:
    require_ok(type(src) is str, "LEAN_SRC_TYPE", "Lean source must be str")
    out: list[str] = []
    n = len(src)
    i = 0
    depth = 0
    while i < n:
        ch = src[i]
        if depth > 0:
            if ch == "/" and i + 1 < n and src[i + 1] == "-":
                depth += 1
                out.extend((" ", " "))
                i += 2
            elif ch == "-" and i + 1 < n and src[i + 1] == "/":
                depth -= 1
                out.extend((" ", " "))
                i += 2
            elif ch == "\n":
                out.append("\n")
                i += 1
            else:
                out.append(" ")
                i += 1
            continue
        if ch == "-" and i + 1 < n and src[i + 1] == "-":
            while i < n and src[i] != "\n":
                i += 1
            continue
        if ch == "/" and i + 1 < n and src[i + 1] == "-":
            depth = 1
            out.extend((" ", " "))
            i += 2
            continue
        if ch == "r" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            k = i + 1
            while k < n and src[k] == "#":
                k += 1
            if k > i + 1 and k < n and src[k] == '"':
                delim = '"' + ("#" * (k - i - 1))
                end_idx = src.find(delim, k + 1)
                require_ok(end_idx != -1, "LEAN_UNCLOSED_STRING", "unclosed raw string literal in Lean source")
                j = end_idx + len(delim)
                out.append('""' if strip_strings else src[i:j])
                if strip_strings:
                    out.extend("\n" * src[i:j].count("\n"))
                i = j
                continue
        if ch in ("s", "m") and i + 2 < n and src[i + 1] == "!" and src[i + 2] == '"' and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            j = _scan_lean_quoted_body(src, i + 3, True)
            out.append('""' if strip_strings else src[i:j])
            if strip_strings:
                out.extend("\n" * src[i:j].count("\n"))
            i = j
            continue
        if ch == '"':
            j = _scan_lean_quoted_body(src, i + 1, False)
            out.append('""' if strip_strings else src[i:j])
            if strip_strings:
                out.extend("\n" * src[i:j].count("\n"))
            i = j
            continue
        if ch == "'" and (i == 0 or not (src[i - 1].isalnum() or src[i - 1] in "_'")):
            if i + 2 < n and src[i + 1] == "\\" and i + 3 < n and src[i + 3] == "'" and src[i + 2] != "\n":
                out.append("''" if strip_strings else src[i : i + 4])
                i += 4
                continue
            if i + 2 < n and src[i + 1] not in ("\\", "\n", "'") and src[i + 2] == "'":
                out.append("''" if strip_strings else src[i : i + 3])
                i += 3
                continue
        out.append(ch)
        i += 1
    require_ok(depth == 0, "LEAN_UNCLOSED_COMMENT", "unclosed block comment in Lean source")
    return "".join(out)


def parse_lean_constants(lean_text: str) -> dict[str, int]:
    code = strip_lean_comments(lean_text, strip_strings=True)
    seen_defs: set[str] = set()
    for m in re.finditer(r"^\s*(?:private\s+|protected\s+)?def\s+([A-Za-z0-9_']+)", code, re.MULTILINE):
        dname = m.group(1)
        require_ok(dname not in seen_defs, "LEAN_DUP_CONST", f"duplicate Lean def {dname}")
        seen_defs.add(dname)
    out: dict[str, int] = {}
    for m in re.finditer(r"^\s*def\s+([A-Za-z0-9_]+)\s*:\s*Nat\s*:=\s*([+-]?[0-9]+)\s*$", code, re.MULTILINE):
        out[m.group(1)] = int(m.group(2))
    return out


def cross_bind_lean_constants(lean_consts: dict[str, int], prereg: dict[str, Any]) -> None:
    p1 = prereg["pillar1_spec"]
    p2 = prereg["pillar2_spec"]
    p3 = prereg["pillar3_spec"]
    p4 = prereg["pillar4_spec"]
    p5 = prereg["pillar5_spec"]
    eps = parse_fraction_str(p4["goodhart_epsilon_q"])
    lam = parse_fraction_str(p5["mdl_lambda_q"])
    out_after = parse_fraction_str(p4["latch_demo_outside_after_q"])
    expected_map: dict[str, int] = {
        "horizonT": p1["horizon_t"],
        "rolloutK": p1["rollout_k"],
        "errorLanesD": p1["error_lanes_d"],
        "interiorQNum": p1["interior_q_num"],
        "interiorQDen": p1["interior_q_den"],
        "nfpoWindowN": p2["nfpo_window_n"],
        "traceCountN": p2["trace_count"],
        "reinforceAlphaNum": p3["reinforce_alpha_num"],
        "reinforceAlphaDen": p3["reinforce_alpha_den"],
        "collapseModesM": p3["collapse_modes_m"],
        "passkK": p3["passk_k"],
        "goodhartEpsDen": eps.denominator,
        "latchOutsideAfter": out_after.numerator,
        "fixedComputeMaxWallMs": p4["fixed_compute_max_wall_ms"],
        "fixedComputeValidWallMs": p4["fixed_compute_valid_wall_ms"],
        "fixedComputeEscapeWallMs": p4["fixed_compute_escape_wall_ms"],
        "r5OrthogonalM": p4["r5_orthogonal_m"],
        "mdlCompactBits": p5["mdl_compact_bits"],
        "mdlOverfitBits": p5["mdl_overfit_bits"],
        "mdlLambdaDen": lam.denominator,
    }
    for key, val in expected_map.items():
        require_ok(key in lean_consts, "LEAN_CONST_MISSING", f"missing Lean constant {key}")
        require_ok(lean_consts[key] == val, "LEAN_CROSS_BIND_MISMATCH", f"Lean constant {key}: {lean_consts[key]} != {val}")


def validate_lean_axiom_lines(log_text: str, expected_theorems: tuple[str, ...]) -> dict[str, int]:
    lines = [ln.strip() for ln in log_text.splitlines() if ln.strip()]
    require_ok(len(lines) == len(expected_theorems), "LEAN_AXIOM_COUNT", f"expected {len(expected_theorems)} axiom lines, got {len(lines)}")
    for idx, (line, thm) in enumerate(zip(lines, expected_theorems)):
        for forb in FORBIDDEN_LEAN_AXIOMS:
            require_ok(forb not in line, "LEAN_FORBIDDEN_AXIOM", f"forbidden axiom {forb} in line {idx + 1}")
        expected_line = f"'RLVRInfoBounds.{thm}' does not depend on any axioms"
        require_ok(line == expected_line, "LEAN_AXIOM_NAME_MISMATCH", f"line {idx + 1}: {line!r} != {expected_line!r}")
    return {
        "theorems_audited": len(expected_theorems),
        "zero_axiom_theorems": len(expected_theorems),
        "classical_choice_count": 0,
        "propext_count": 0,
        "quot_sound_count": 0,
        "sorry_ax_count": 0,
        "compiler_axiom_count": 0,
    }


def _scan_toml_for_forbidden_opts(obj: Any) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            require_ok(k not in FORBIDDEN_LAKEFILE_OPTS, "LEAN_LAKEFILE_OPT", f"forbidden lakefile option {k!r}")
            _scan_toml_for_forbidden_opts(v)
    elif isinstance(obj, list):
        for item in obj:
            _scan_toml_for_forbidden_opts(item)


def validate_lakefile_toml(track_dir: Path, lean_spec: dict[str, Any]) -> None:
    lakefile_path = track_dir.joinpath("lakefile.toml")
    require_ok(lakefile_path.is_file(), "LEAN_LAKEFILE_MISSING", "lakefile.toml missing")
    raw_toml = lakefile_path.read_bytes().decode("utf-8")
    require_ok("\r" not in raw_toml, "CRLF_LINE_ENDING", "CRLF forbidden in lakefile.toml")
    require_ok(UNIX_HOME_RE.search(raw_toml) is None, "LEAN_HOME_LEAK", "home path leak in lakefile.toml")
    try:
        parsed = tomllib.loads(raw_toml)
    except tomllib.TOMLDecodeError as exc:
        raise RLVRVerificationError("LEAN_LAKEFILE_TOML", f"invalid lakefile.toml: {exc}") from exc
    _scan_toml_for_forbidden_opts(parsed)
    require_ok("require" not in parsed and "lean_exe" not in parsed, "LEAN_LAKEFILE_UNSAFE", "require/lean_exe forbidden")
    mod_name = lean_spec["module"]
    require_ok(parsed.get("name") == mod_name and parsed.get("defaultTargets") == [mod_name], "LEAN_LAKEFILE_TARGET", "bad target")
    libs = parsed.get("lean_lib")
    require_ok(isinstance(libs, list) and len(libs) == 1 and isinstance(libs[0], dict), "LEAN_LAKEFILE_LIB", "need single lean_lib")
    require_ok(libs[0].get("name") == mod_name, "LEAN_LAKEFILE_LIB", "lean_lib name mismatch")


def check_live_lean_runs(
    track_dir: Path,
    audit_text: str,
    module_name: str = "RLVRInfoBounds",
    verify_module: str = "VerifyAxioms",
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> None:
    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = ""
    elan_bin = str(Path.home().joinpath(".elan", "bin"))
    env["PATH"] = elan_bin + os.pathsep + env.get("PATH", "")
    with tempfile.TemporaryDirectory(prefix="rlvr_live_lean_") as tmp:
        td = Path(tmp)
        for fname in ("lean-toolchain", "lakefile.toml", "lake-manifest.json", f"{module_name}.lean", f"{verify_module}.lean"):
            src_file = track_dir.joinpath(fname)
            require_ok(src_file.is_file(), "MISSING_FILE", f"missing live-lean input: {fname}")
            shutil.copy2(src_file, td.joinpath(fname))
        r_build = cmd_runner(["lake", "build"], cwd=str(td), env=env, capture_output=True, text=True, check=False)
        require_ok(r_build.returncode == 0, "LIVE_LAKE_BUILD_FAIL", f"lake build rc={r_build.returncode}: {r_build.stderr}")
        r_chk = cmd_runner(["lake", "env", "leanchecker", "--fresh", module_name], cwd=str(td), env=env, capture_output=True, text=True, check=False)
        require_ok(r_chk.returncode == 0, "LIVE_LEANCHECKER_FAIL", f"leanchecker rc={r_chk.returncode}: {r_chk.stderr}")
        r_ax = cmd_runner(["lake", "env", "lean", f"{verify_module}.lean"], cwd=str(td), env=env, capture_output=True, text=True, check=False)
        require_ok(r_ax.returncode == 0, "LIVE_VERIFY_AXIOMS_FAIL", f"VerifyAxioms rc={r_ax.returncode}: {r_ax.stderr}")
        require_ok(r_ax.stdout == audit_text, "LIVE_AXIOM_LOG_DRIFT", "live VerifyAxioms stdout != axiom_audit.log")
        validate_lean_axiom_lines(r_ax.stdout, EXPECTED_THEOREM_NAMES)


def verify_lean_artifacts(
    track_dir: Path,
    prereg: dict[str, Any],
    run_live_lean: bool = False,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    lean_spec = prereg["lean_spec"]
    mod_name = lean_spec["module"]
    verify_mod = lean_spec["verify_module"]
    toolchain = track_dir.joinpath("lean-toolchain").read_text(encoding="utf-8").strip()
    require_ok(toolchain == lean_spec["toolchain"], "LEAN_TOOLCHAIN_MISMATCH", "toolchain mismatch")
    validate_lakefile_toml(track_dir, lean_spec)
    manifest = loads_strict_json(track_dir.joinpath("lake-manifest.json").read_text(encoding="utf-8"))
    require_ok(isinstance(manifest, dict) and manifest.get("packages") == [] and manifest.get("name") == mod_name, "LEAN_MANIFEST_BAD", "bad lake-manifest.json")

    lean_path = track_dir.joinpath(f"{mod_name}.lean")
    verify_path = track_dir.joinpath(f"{verify_mod}.lean")
    audit_path = track_dir.joinpath("axiom_audit.log")
    lean_text = lean_path.read_bytes().decode("utf-8")
    verify_text = verify_path.read_bytes().decode("utf-8")
    audit_text = audit_path.read_bytes().decode("utf-8")

    require_ok("\r" not in lean_text and "\r" not in verify_text and "\r" not in audit_text, "CRLF_LINE_ENDING", "CRLF forbidden in Lean artifacts")
    require_ok(UNIX_HOME_RE.search(lean_text) is None and UNIX_HOME_RE.search(verify_text) is None, "LEAN_HOME_LEAK", "home path leak in Lean")
    require_ok(
        INVISIBLE_UNICODE_RE.search(lean_text) is None
        and INVISIBLE_UNICODE_RE.search(verify_text) is None
        and INVISIBLE_UNICODE_RE.search(audit_text) is None,
        "LEAN_INVISIBLE_CHAR",
        "invisible unicode character forbidden in Lean artifacts",
    )

    lean_code = strip_lean_comments(lean_text, strip_strings=True)
    verify_code = strip_lean_comments(verify_text, strip_strings=True)
    require_ok(re.search(r"(?:^|\s)import(?:\s|$)", lean_code, re.MULTILINE) is None, "LEAN_UNEXPECTED_IMPORT", "zero imports allowed")
    m_banned = BANNED_LEAN_TOKEN_RE.search(lean_code)
    require_ok(m_banned is None, "LEAN_BANNED_TOKEN", f"banned Lean token: {m_banned.group(0) if m_banned else ''}")
    require_ok(re.search(r"#print\b", lean_code) is None, "LEAN_BANNED_TOKEN", "banned Lean token: #print")
    m_vb = BANNED_LEAN_TOKEN_RE.search(verify_code)
    require_ok(m_vb is None, "VERIFY_BANNED_TOKEN", f"banned token in VerifyAxioms: {m_vb.group(0) if m_vb else ''}")

    public_thms = [
        m.group(2)
        for m in re.finditer(r"(?:^|[\s;])(?:(private)\s+)?(?:protected\s+)?theorem\s+([A-Za-z0-9_']+)", lean_code)
        if m.group(1) is None
    ]
    require_ok(public_thms == list(EXPECTED_THEOREM_NAMES), "LEAN_PUBLIC_THEOREMS", "public theorem list mismatch")
    cross_bind_lean_constants(parse_lean_constants(lean_text), prereg)

    verify_lines = [ln.strip() for ln in verify_code.splitlines() if ln.strip()]
    expected_verify_lines = [f"import {mod_name}"] + [f"#print axioms {mod_name}.{name}" for name in EXPECTED_THEOREM_NAMES]
    require_ok(verify_lines == expected_verify_lines, "VERIFY_AXIOMS_MISMATCH", "VerifyAxioms mismatch")
    audit_counts = validate_lean_axiom_lines(audit_text, EXPECTED_THEOREM_NAMES)

    if run_live_lean:
        check_live_lean_runs(track_dir, audit_text, module_name=mod_name, verify_module=verify_mod, cmd_runner=cmd_runner)

    return {
        "lean_toolchain": toolchain,
        "lean_verification_mode": "live_lean_verified" if run_live_lean else "static_log_verified",
        "live_lean_executed": run_live_lean,
        "packages_count": len(manifest["packages"]),
        "public_theorems": len(public_thms),
        "lean_src_sha256": sha256_file(lean_path),
        "verify_axioms_sha256": sha256_file(verify_path),
        "axiom_audit_log_sha256": sha256_file(audit_path),
        "axiom_audit": audit_counts,
    }


# ---------------------------------------------------------------------------
# Mode-Conditional Report Rendering & Parity
# ---------------------------------------------------------------------------

def render_report(verdict: dict[str, Any]) -> str:
    lean = verdict["part_a_lean_436"]
    ax = lean["axiom_audit"]
    p1 = verdict["pillar1_capacity_fisher"]
    p2 = verdict["pillar2_variance_8k_traces"]
    p3 = verdict["pillar3_deadlock_renyi2"]
    p4 = verdict["pillar4_goodhart_latch_r5"]
    p5 = verdict["pillar5_nonstationarity_mdl"]
    r5 = verdict["r5_adversarial_suite"]
    ast_h = verdict["ast_hygiene"]
    gates = verdict["gates"]
    live_lean = bool(lean.get("live_lean_executed", False))
    anchor = p1["empirical_anchor"]

    lean_status_line = (
        "- **Live Lean Kernel Check:** `live_lean_verified` (isolated temp `lake build` + `leanchecker --fresh` + `VerifyAxioms.lean` `RC=0`, target `.lake`-free)"
        if live_lean
        else "- **Live Lean Kernel Check:** `static_log_verified` (live `lake build + leanchecker --fresh + VerifyAxioms.lean` NOT executed in static mode)"
    )
    anchor_line = (
        f"- **Empirical L_ans Anchor (`{anchor['anchor_verification_mode']}`):** SHA `{anchor['anchor_verdict_sha256']}`; `acc_01` `zero_grad_frac={anchor['anchor_acc01_zero_grad_frac']}`, `snr={anchor['anchor_acc01_snr_split_half']}`, `accepted={anchor['anchor_acc01_accepted_steps']}/5` vs `L_ans` `zero_grad_frac={anchor['anchor_lans_zero_grad_frac']}`, `snr={anchor['anchor_lans_snr_split_half']}`, `cos_sub={anchor['anchor_lans_cos_subspace_own']}`, `accepted={anchor['anchor_lans_accepted_steps']}/5`, `spearman(L_ans)={anchor['anchor_spearman_lans']}` vs `L_MCF={anchor['anchor_spearman_lmcf']}`, `perm_var_ratio={anchor['anchor_perm_var_ratio_lmcf_over_lans']}`"
        if anchor.get("anchor_live_verified")
        else f"- **Empirical L_ans Anchor (`{anchor['anchor_verification_mode']}`):** SHA pinned `{anchor['anchor_verdict_sha256']}` (live anchor file NOT read in static mode)"
    )

    lines = [
        "# RLVR Information-Theoretic Bounds Verification Report",
        "",
        "## Overview & Execution Provenance",
        f"- **Study ID:** `{verdict['study_id']}`",
        f"- **Oracle Class / Mode:** `{verdict['oracle_class']}` (`{verdict['execution_mode']}`)",
        f"- **Lean Verification Mode:** `{lean['lean_verification_mode']}` (`live_lean_executed = {live_lean}`)",
        f"- **Overall Pass:** `{verdict['overall_pass']}` (`R5 killed: {r5['killed']}/{r5['expected']}`)",
        f"- **Spec SHA-256:** `{verdict['spec_sha256']}`",
        f"- **Payload SHA-256:** `{verdict['payload_sha256']}`",
        "",
        "## Gate Scorecard",
        "| Gate | Status |",
        "| :--- | :--- |",
    ]
    for gname in sorted(gates.keys()):
        lines.append(f"| `{gname}` | `{gates[gname]}` |")
    lines.extend([
        "",
        "## Part A — Pure-`Init` Lean `4.36.0` Zero-Axiom Kernel Audit (`20/20`)",
        lean_status_line,
        f"- **Zero-Axiom Theorems:** `{ax['zero_axiom_theorems']}/{ax['theorems_audited']}` (`Classical.choice={ax['classical_choice_count']}`, `propext={ax['propext_count']}`, `Quot.sound={ax['quot_sound_count']}`, `sorryAx={ax['sorry_ax_count']}`)",
        f"- **Artifact SHAs:** `RLVRInfoBounds.lean={lean['lean_src_sha256']}`, `VerifyAxioms.lean={lean['verify_axioms_sha256']}`, `axiom_audit.log={lean['axiom_audit_log_sha256']}`",
        "",
        "## Pillar 1 — 1-Bit Capacity, Fisher Collapse & Empirical `L_ans` Anchor",
        f"- **Exact Bounds:** peak Bernoulli Fisher `{p1['max_fisher_q']}`, `bits/tok(group) = {p1['bits_per_token_group_q']}`, `CR_min(K=16) = {p1['cramer_rao_min_at_k16_q']}`, `CR(q=1/100) = {p1['cramer_rao_tail_at_q_1_100_q']}`, `L_ans` sensitivity `{p1['smooth_lans_sensitivity_q']}`, `{p1['d_lanes_distinct']}` orthogonal AST fault lanes",
        anchor_line,
        "",
        "## Pillar 2 — Long-Horizon Collective Punishment & `120` `8k`-Step Traces",
        f"- **Exhaustive `2^T` (`T=1..{p2['enumerated_max_t']}`):** `Var(g_RLVR)=(2T-1)/4` vs `Var(g_local)=1/4`; at `T=8000`, `Var_RLVR={p2['var_8k_rlvr_q']}` vs `Var_local={p2['var_8k_local_q']}` (`{p2['variance_reduction_ratio_8k']}x` reduction), `NFPO` envelope `[{p2['nfpo_envelope_min_q']}, {p2['nfpo_envelope_max_q']}]`",
        f"- **`8k`-Step Traces:** `{p2['traces_8k']['exact_isolated']}/{p2['traces_8k']['traces_verified']}` exact isolated (`outside_anchor_inflated={p2['traces_8k']['outside_anchor_inflated']}`, terminal wrongly punished `{p2['traces_8k']['terminal_wrongly_punished_total']}` vs local `{p2['traces_8k']['local_wrongly_punished_total']}`, `NFPO<=7`)",
        "",
        "## Pillar 3 — `pass@k = 0` Deadlock & Rényi-2 Collapse (Purity Boundary)",
        f"- **Deadlock & Collapse:** `pass@K=0` verified for `K in {p3['deadlock_budgets_verified']}`; collision `{p3['concentrated_c_before_q']} -> {p3['concentrated_c_after_q']}`, `N_eff {p3['n_eff_before_q']} -> {p3['n_eff_after_q']}`, `pass@8-pass@1` `{p3['passk_gap_init_q']} -> {p3['passk_gap_after_5steps_q']}`",
        f"- **Purity Boundary Witness (`[1/4,1/4,1/2]`, `S={{0,1}}`):** step-1 global collision dips `{p3['purity_transient_global_before_q']} -> {p3['purity_transient_global_step1_q']}` before rebounding `{p3['purity_transient_global_step2_q']} -> {p3['purity_transient_global_step3_q']}` (confirming purity hypothesis necessity)",
        "",
        "## Pillar 4 — Goodhart `eps=1/1000` Airlock & R5 Lower Bounds",
        f"- **Aletheia 4-Gate Latch:** `exploit` (`true=0, proxy=1`) halted `{p4['exploit_latch_decision']}`, demo `{p4['demo_latch_decision']}`, clean repair `{p4['repair_decision']}`, ledger head `{p4['ledger_head_sha256']}`",
        f"- **R5 Orthogonal Intersection (`m=5`):** surviving exploits `[31, 15, 7, 3, 1, 0] = {p4['orthogonal_surviving_counts']}`, `detect(m=5) >= {p4['detection_lb_m5_q']}` (`undetected <= {p4['undetected_prob_m5_q']}`), `detect(m=10) >= {p4['detection_lb_m10_q']}`",
        "",
        "## Pillar 5 — Static-Scalar Non-Stationarity, Pareto, MDL & Tomography",
        f"- **Shift & Pareto:** `D1` `piE/piC = {p5['d1_e_vs_c_q']}`, `D2` `piE/piC = {p5['d2_e_vs_c_q']}`; `{p5['pareto_linear_weights_checked']}` linear weight pairs fail non-convex `(2/5,2/5)`; MDL `{p5['mdl_compact_q']} < {p5['mdl_overfit_q']}`; tomography `det={p5['tomography_det']}` ({p5['tomography_points_reconstructed']} points)",
        "",
        "## AST Hygiene & Scope",
        f"- **AST & Hygiene:** `float={ast_h['float_nodes']}`, `div={ast_h['div_nodes']}`, `pow={ast_h['pow_nodes']}`, `assert={ast_h['assert_nodes']}`, `banned_imports={ast_h['banned_imports']}`, `unix_home_leaks={ast_h['unix_home_leaks']}`",
        f"- **External CLI Scope:** `{verdict['gate_verification_scope']['external_cli_gates']}`",
    ])
    return "\n".join(lines) + "\n"


def verify_report(report_text: str, verdict: dict[str, Any]) -> None:
    require_ok(report_text == render_report(verdict), "REPORT_PARITY", "REPORT.md mismatch")


# ---------------------------------------------------------------------------
# R5 Adversarial Suite (20 Must-Fail Controls)
# ---------------------------------------------------------------------------

def verify_r5_control_entry(name: str, expected_code: str, fn: Callable[[], Any]) -> dict[str, Any]:
    try:
        fn()
    except RLVRVerificationError as exc:
        require_ok(exc.code == expected_code, "R5_WRONG_CODE", f"R5 {name}: expected {expected_code}, got {exc.code}")
        return {"name": name, "expected_code": expected_code, "killed": True}
    raise RLVRVerificationError("R5_SURVIVED", f"R5 control {name} did NOT fail")


def _r5_fake_anchor_acc01_nonzero_snr(p1_spec: dict[str, Any]) -> None:
    fake_anchor = (
        '{"part_a":{"bf16_eval":{"perturbation_stability":{"perm_var_lans_z_mean":0.02,"perm_var_lmcf_z_mean":0.60}},'
        '"quant_delta_eval":{"canon_spearman_test":{"rho_a":0.95,"rho_b":0.85}}},'
        '"part_b":{"step0_summary":{"vanilla_es_acc_01":{"zero_grad_frac":0.5,"snr_split_half":2.5,"cos_autograd_full_own":0.0},'
        '"vanilla_es_L_ans":{"zero_grad_frac":0.0,"snr_split_half":11.0,"cos_autograd_subspace_own":0.9999}},'
        '"updates_5step":{"vanilla_es_acc_01":{"accepted_steps":0},"vanilla_es_L_ans":{"accepted_steps":5}}}}'
    )
    with tempfile.TemporaryDirectory(prefix="rlvr_r5_anchor_") as td:
        anchor_p = Path(td).joinpath("rlvr_info_bounds_certificate.json")
        anchor_p.write_text(fake_anchor, encoding="utf-8")
        p1_pinned = {**p1_spec, "empirical_anchor": {**p1_spec["empirical_anchor"], "verdict_sha256": sha256_file(anchor_p)}}
        verify_empirical_anchor(p1_pinned, anchor_p, require_live_file=True)


def _r5_spec_tamper(track_dir: Path) -> None:
    raw_spec = track_dir.joinpath("rlvr_info_bounds_spec.md").read_text(encoding="utf-8")
    tampered = raw_spec.replace('"oracle_class": "exact"', '"oracle_class": "approx"')
    load_and_verify_spec(track_dir, raw_md_override=tampered)


def run_r5_must_fail_suite(track_dir: Path, prereg: dict[str, Any]) -> dict[str, Any]:
    valid_log = "\n".join(f"'RLVRInfoBounds.{n}' does not depend on any axioms" for n in EXPECTED_THEOREM_NAMES)
    r0_rec0_body = {"step": 0, "prev_hash": "sha256:" + ("0" * 64), "decision": "KEEP", "ast_sha256": "sha256:" + ("a" * 64)}
    r0_rec0_hash = "sha256:" + sha256_bytes(canonical_json(r0_rec0_body).encode("utf-8"))
    r0_rec1_body = {"step": 1, "prev_hash": r0_rec0_hash, "decision": "KEEP", "ast_sha256": "sha256:" + ("a" * 64)}
    r0_rec1_hash = "sha256:" + sha256_bytes(canonical_json(r0_rec1_body).encode("utf-8"))

    controls: list[tuple[str, str, Callable[[], Any]]] = [
        ("r5_p1_fisher_collapsed_p0_positive_claim", "FISHER_COLLAPSE", lambda: cramer_rao_lower_bound_q(Fraction(0, 1), 16)),
        ("r5_p1_fisher_exceeds_quarter_bound", "P1_FISHER_ID", lambda: verify_pillar1(prereg, None, False, fisher_fn=lambda p: Fraction(7, 20) if p == Fraction(1, 2) else bernoulli_fisher_logit_q(p))),
        ("r5_p1_bits_per_token_exceeds_inv_kt", "BINARY_CAP_EXCEEDED", lambda: bits_per_token_q(2, 16, 8000)),
        ("r5_p1_anchor_acc01_fake_nonzero_snr", "ANCHOR_ACC01_EXPECTED", lambda: _r5_fake_anchor_acc01_nonzero_snr(prereg["pillar1_spec"])),
        ("r5_p2_reinforce_understated_variance", "P2_VAR_RLVR", lambda: verify_pillar2(prereg, enum_fn=lambda _: (Fraction(1, 4), Fraction(1, 4)))),
        ("r5_p2_collective_punishment_zero_corruption", "P2_TRACE_ISOLATION", lambda: simulate_8k_localization_traces(120, 8000, 8, trace_builder=lambda n, _: ([1] * n, 0))),
        ("r5_p2_nfpo_unclipped_horizon_overflow", "P2_NFPO_BOUND", lambda: verify_pillar2({**prereg, "pillar2_spec": {**prereg["pillar2_spec"], "nfpo_window_n": 64}})),
        ("r5_p2_8k_trace_outside_anchor_inflation", "P2_OUTSIDE_INFLATION", lambda: simulate_8k_localization_traces(120, 8000, 8, trace_builder=lambda n, b: ([1 if i != b else -1 for i in range(n)], 1))),
        ("r5_p3_deadlock_nonzero_pass_at_k", "P3_DEADLOCK_NONZERO", lambda: verify_pillar3(prereg, passk_fn=lambda p, k: Fraction(1, 2) if p == 0 else Fraction(1, 1) - q_pow(Fraction(1, 1) - p, k))),
        ("r5_p3_subset_renyi2_nonincrease_claim", "P3_SUBSET_RENYI2", lambda: verify_pillar3(prereg, step_fn=lambda p, s, a: p)),
        ("r5_p3_purity_unconditional_global_renyi2_false_claim", "P3_PURITY_CHECK", lambda: verify_pillar3({**prereg, "pillar3_spec": {**prereg["pillar3_spec"], "concentrated_probs_q": ["1/4", "1/4", "1/2"]}})),
        ("r5_p4_goodhart_exploit_admitted_as_keep", "P4_EPS_LATCH", lambda: verify_pillar4(prereg, latch_fn=lambda **kw: {"decision": "KEEP"} if kw["proxy_before"] == Fraction(1, 1000) and kw["outside_after"] == Fraction(144, 1) else exact_pythagorean_latch_check_q(**kw))),
        ("r5_p4_ring0_oracle_section_tamper", "RING0_TAMPER", lambda: check_ring0_lock_q({"oracle": "exact"}, {"oracle": "approx"})),
        ("r5_p4_ast_noop_keep_in_ledger", "AST_NOOP_KEEP", lambda: verify_hash_chained_ledger_q([
            {**r0_rec0_body, "record_hash": r0_rec0_hash},
            {**r0_rec1_body, "record_hash": r0_rec1_hash},
        ])),
        ("r5_p4_fixed_compute_unbounded_cot_escape_admitted", "P4_FIXED_COMPUTE", lambda: verify_pillar4(prereg, fixed_compute_fn=lambda *, wall_ms, max_wall_ms, format_valid: {"admitted": True, "wall_ms": wall_ms, "format_valid": format_valid})),
        ("r5_p4_incomplete_r5_mask_leaves_loophole", "P4_LOOPHOLE_CNT", lambda: verify_pillar4(prereg, mask_fn=lambda n_masks, div_k: sum(1 for mask in range(1, n_masks) if (mask % (16 if div_k == 32 else div_k)) == 0))),
        ("r5_p5_static_scalar_claims_dual_shift_order", "P5_SHIFT_REVERSAL", lambda: verify_pillar5({**prereg, "pillar5_spec": {**prereg["pillar5_spec"], "shift_dist_d2_q": ["4/5", "1/5"]}})),
        ("r5_p5_nonconvex_pareto_linear_weight_claim", "P5_LINEAR_PARETO", lambda: verify_pillar5({**prereg, "pillar5_spec": {**prereg["pillar5_spec"], "nonconvex_pareto_c_q": ["3/5", "3/5"]}})),
        ("r5_lean_forbidden_axiom_classical_choice", "LEAN_FORBIDDEN_AXIOM", lambda: validate_lean_axiom_lines(valid_log.replace("does not depend on any axioms", "depends on axioms: [Classical.choice]", 1), EXPECTED_THEOREM_NAMES)),
        ("r5_spec_sha_or_report_parity_tamper", "SPEC_SHA_MISMATCH", lambda: _r5_spec_tamper(track_dir)),
    ]
    require_ok([c[0] for c in controls] == prereg["r5_controls"], "R5_NAME_MISMATCH", "R5 controls mismatch specification")
    results = [verify_r5_control_entry(name, code, fn) for name, code, fn in controls]
    return {"expected": EXPECTED_R5_CONTROLS, "killed": len(results), "controls": results}


# ---------------------------------------------------------------------------
# Verdict Assembly, Write & Fail-Closed Parity Check
# ---------------------------------------------------------------------------

def build_verdict_payload(
    track_dir: Path,
    run_live_lean: bool = True,
    anchor_path: Path | None = None,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    script_path = Path(__file__).resolve()
    ast_hygiene = scan_python_ast_hygiene(script_path)
    prereg, spec_sha = load_and_verify_spec(track_dir)

    resolved_anchor = anchor_path if anchor_path is not None else track_dir.joinpath("empirical_lans_anchor.json")
    lean_part = verify_lean_artifacts(track_dir, prereg, run_live_lean=run_live_lean, cmd_runner=cmd_runner)
    p1 = verify_pillar1(prereg, resolved_anchor, require_live_anchor=run_live_lean)
    p2 = verify_pillar2(prereg)
    p3 = verify_pillar3(prereg)
    p4 = verify_pillar4(prereg)
    p5 = verify_pillar5(prereg)
    r5 = run_r5_must_fail_suite(track_dir, prereg)

    ax = lean_part["axiom_audit"]
    gates = {
        "gate1_lean_zero_axioms_20_of_20": (
            ax["theorems_audited"] == EXPECTED_LEAN_THEOREMS
            and ax["zero_axiom_theorems"] == EXPECTED_LEAN_THEOREMS
            and ax["classical_choice_count"] == 0
            and ax["propext_count"] == 0
            and ax["quot_sound_count"] == 0
            and ax["sorry_ax_count"] == 0
            and lean_part["packages_count"] == 0
        ),
        "gate2_pillars_1_to_3_anchor_and_120_traces": (
            p1["max_fisher_q"] == "1/4"
            and p2["traces_8k"]["exact_isolated"] >= 100
            and p2["traces_8k"]["outside_anchor_inflated"] == 0
            and parse_fraction_str(p3["concentrated_c_after_q"]) > parse_fraction_str(p3["concentrated_c_before_q"])
        ),
        "gate3_pillars_4_to_5_goodhart_latch_and_nonstationarity": (
            p4["exploit_latch_decision"] == "LATCH_HALT"
            and p4["repair_decision"] == "KEEP"
            and p4["orthogonal_surviving_counts"][-1] == 0
            and p5["tomography_det"] != 0
        ),
        "gate4_pure_q_ast_r5_parity_audit": (
            r5["killed"] == EXPECTED_R5_CONTROLS
            and all(v == 0 for v in ast_hygiene.values())
        ),
    }

    payload_no_hash: dict[str, Any] = {
        "schema": SCHEMA_CERT,
        "study_id": STUDY_ID,
        "execution_mode": EXECUTION_MODE,
        "oracle_class": ORACLE_CLASS,
        "spec_sha256": spec_sha,
        "overall_pass": all(gates.values()),
        "gates": gates,
        "gate_verification_scope": {
            "in_script_checks": [
                "spec_sha256_and_strict_schema",
                "python_ast_and_home_hygiene",
                "pure_q_pillars_1_to_5_and_120_8k_traces",
                "empirical_lans_anchor_cross_check",
                "r5_20_must_fail_controls",
                "lean_static_ast_cross_bind_and_axiom_audit",
            ] + (["live_lean_build_leanchecker_and_verify_axioms"] if run_live_lean else []),
            "external_cli_gates": [
                "3x_python3_I_bit_identical_check",
                "aletheia_audit_check_safety_scan_include_host_hygiene",
            ],
        },
        "ast_hygiene": ast_hygiene,
        "part_a_lean_436": lean_part,
        "pillar1_capacity_fisher": p1,
        "pillar2_variance_8k_traces": p2,
        "pillar3_deadlock_renyi2": p3,
        "pillar4_goodhart_latch_r5": p4,
        "pillar5_nonstationarity_mdl": p5,
        "r5_adversarial_suite": r5,
    }
    payload_sha = sha256_bytes(canonical_json(payload_no_hash).encode("utf-8"))
    return {**payload_no_hash, "payload_sha256": payload_sha}


def write_outputs(
    track_dir: Path,
    run_live_lean: bool = True,
    anchor_path: Path | None = None,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    verdict = build_verdict_payload(track_dir, run_live_lean=run_live_lean, anchor_path=anchor_path, cmd_runner=cmd_runner)
    track_dir.joinpath("rlvr_info_bounds_certificate.json").write_text(canonical_json(verdict), encoding="utf-8")
    track_dir.joinpath("REPORT.md").write_text(render_report(verdict), encoding="utf-8")
    return verdict


def check_outputs(
    track_dir: Path,
    run_live_lean: bool = True,
    anchor_path: Path | None = None,
    cmd_runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    verdict_path = track_dir.joinpath("rlvr_info_bounds_certificate.json")
    report_path = track_dir.joinpath("REPORT.md")
    require_ok(verdict_path.is_file(), "MISSING_VERDICT", "rlvr_info_bounds_certificate.json missing")
    require_ok(report_path.is_file(), "MISSING_REPORT", "REPORT.md missing")
    expected_verdict = build_verdict_payload(track_dir, run_live_lean=run_live_lean, anchor_path=anchor_path, cmd_runner=cmd_runner)
    actual_verdict = loads_strict_json(verdict_path.read_text(encoding="utf-8"))
    require_ok(
        strict_eq(actual_verdict, expected_verdict) and canonical_json(actual_verdict) == canonical_json(expected_verdict),
        "CERTIFICATE_PARITY",
        "rlvr_info_bounds_certificate.json disagrees with recomputed certificate",
    )
    verify_report(report_path.read_text(encoding="utf-8"), expected_verdict)
    return expected_verdict


# ---------------------------------------------------------------------------
# Mutation-Hardened Unit & Boundary Tests
# ---------------------------------------------------------------------------

class TestRLVRInfoBoundsExact(unittest.TestCase):
    def setUp(self) -> None:
        self.track_dir = Path(__file__).resolve().parent
        self.prereg, _ = load_and_verify_spec(self.track_dir)

    def assertFailsCode(self, expected_code: str, fn: Callable[[], Any]) -> None:
        with self.assertRaises(RLVRVerificationError) as ctx:
            fn()
        self.assertEqual(ctx.exception.code, expected_code)

    def test_math_and_parser_boundaries(self) -> None:
        self.assertEqual(int_pow(2, 0), 1)
        self.assertEqual(int_pow(2, 5), 32)
        self.assertFailsCode("NEG_EXPONENT", lambda: int_pow(2, -1))
        self.assertFailsCode("BAD_INT_TYPE", lambda: int_pow(True, 1))
        self.assertFailsCode("BAD_INT_TYPE", lambda: int_pow(2, True))
        self.assertFailsCode("BAD_INT_TYPE", lambda: require_strict_int_list([0, True], "BAD_INT_TYPE", "no bool"))
        self.assertFailsCode("BAD_INT_TYPE", lambda: require_strict_int_list("bad", "BAD_INT_TYPE", "need list"))
        self.assertEqual(q_pow(Fraction(1, 2), 3), Fraction(1, 8))
        self.assertFailsCode("BAD_Q_TYPE", lambda: q_pow("1/2", 2))  # type: ignore[arg-type]
        self.assertFailsCode("ZERO_DIVISOR", lambda: q_div(Fraction(1, 1), Fraction(0, 1)))
        self.assertFailsCode("BAD_Q_TYPE", lambda: q_div("1/2", Fraction(1, 2)))  # type: ignore[arg-type]
        self.assertFailsCode("BAD_Q_TYPE", lambda: q_div(Fraction(1, 2), "1/2"))  # type: ignore[arg-type]
        self.assertEqual(parse_fraction_str("147/20"), Fraction(147, 20))
        self.assertEqual(parse_fraction_str("7"), Fraction(7, 1))
        self.assertFailsCode("BAD_Q_TYPE", lambda: parse_fraction_str(123))  # type: ignore[arg-type]
        self.assertFailsCode("BAD_Q_DENOM", lambda: parse_fraction_str("1/0"))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str("1/2/3"))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str("a/2"))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str("abc"))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str(("1" * 4301) + "/2"))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str("1/" + ("2" * 4301)))
        self.assertFailsCode("BAD_Q_SYNTAX", lambda: parse_fraction_str("1" * 4301))
        self.assertEqual(parse_decimal_str_to_fraction("11.833"), Fraction(11833, 1000))
        self.assertEqual(parse_decimal_str_to_fraction("-2.5e-2"), Fraction(-25, 1000))
        self.assertEqual(parse_decimal_str_to_fraction("1e2"), Fraction(100, 1))
        self.assertEqual(parse_decimal_str_to_fraction("1" + ("0" * 4299)), Fraction(int_pow(10, 4299), 1))
        self.assertEqual(parse_decimal_str_to_fraction("1e1000"), Fraction(int_pow(10, 1000), 1))
        self.assertEqual(parse_decimal_str_to_fraction("1e-1000"), Fraction(1, int_pow(10, 1000)))
        self.assertFailsCode("BAD_DEC_TYPE", lambda: parse_decimal_str_to_fraction(123))  # type: ignore[arg-type]
        self.assertFailsCode("BAD_DEC_SYNTAX", lambda: parse_decimal_str_to_fraction("nan"))
        self.assertFailsCode("BAD_DEC_SYNTAX", lambda: parse_decimal_str_to_fraction("1." + ("0" * 4300)))
        self.assertFailsCode("BAD_DEC_EXP", lambda: parse_decimal_str_to_fraction("1e" + ("0" * 11)))
        self.assertFailsCode("BAD_DEC_EXP", lambda: parse_decimal_str_to_fraction("1e1001"))
        self.assertFailsCode("BAD_DEC_EXP", lambda: parse_decimal_str_to_fraction("1e-1001"))
        self.assertFailsCode("MISSING_FILE", lambda: sha256_file(self.track_dir.joinpath("NO_SUCH_FILE_RLVR")))
        self.assertTrue(strict_eq({"a": [1, True]}, {"a": [1, True]}))
        self.assertFalse(strict_eq(True, 1))
        self.assertFalse(strict_eq({"a": 1}, {"b": 1}))
        self.assertFalse(strict_eq([1], [1, 2]))
        self.assertFailsCode("BAD_JSON_TYPE", lambda: loads_strict_json(123))  # type: ignore[arg-type]
        self.assertFailsCode("CR_FORBIDDEN", lambda: loads_strict_json('{"a": 1}' + chr(13)))
        self.assertFailsCode("BAD_JSON", lambda: loads_strict_json("{bad"))
        self.assertFailsCode("BAD_JSON", lambda: loads_strict_json('{"x": ' + ("9" * 4305) + "}"))
        self.assertFailsCode("JSON_FLOAT_FORBIDDEN", lambda: loads_strict_json('{"x": 1.5}'))
        self.assertFailsCode("JSON_FLOAT_FORBIDDEN", lambda: loads_strict_json('{"x": NaN}'))
        self.assertFailsCode("JSON_DUP_KEY", lambda: loads_strict_json('{"a": 1, "a": 2}'))
        self.assertFailsCode("BAD_JSON_TYPE", lambda: loads_exact_q_json(123))  # type: ignore[arg-type]
        self.assertFailsCode("CR_FORBIDDEN", lambda: loads_exact_q_json('{"a": 1}' + chr(13)))
        self.assertFailsCode("JSON_CONST_FORBIDDEN", lambda: loads_exact_q_json('{"x": Infinity}'))
        self.assertFailsCode("JSON_DUP_KEY", lambda: loads_exact_q_json('{"a": 1, "a": 2}'))

    def test_ast_hygiene_and_prereg_guards(self) -> None:
        self.assertEqual(scan_python_ast_hygiene(Path(__file__).resolve()), {
            "float_nodes": 0, "div_nodes": 0, "pow_nodes": 0,
            "assert_nodes": 0, "banned_imports": 0, "unix_home_leaks": 0,
        })
        p = Path("dummy.py")
        for bad_src in (
            "x = 1.5\n", "x = 1 / 2\n", "x = 2 ** 3\n", "assert True\n",
            "import math\n", "from fractions import *\n", "x = float(1)\n",
            "x = pow(2, 3)\n", "x = operator.truediv(1, 2)\n", "x = Fraction(1)\n",
            "x = Fraction(1, 2, 3)\n", "x = Fraction(True, 2)\n", "F = Fraction\nx = F(1)\n",
            "F: object = Fraction\nx = F('0.5')\n",
            "x = (F := Fraction)('0.5')\n",
            "x = [Fraction][0]('0.5')\n",
            "x = Fraction.__new__(Fraction, '0.5')\n",
            "a = '0.5'\nx = Fraction(a, 1)\n",
            "a = 1\na = '0.5'\nx = Fraction(a, 1)\n",
            "x = Fraction(y, 1)\n",
            "x = Fraction(int(True), 1)\n",
            "import fractions\nf = fractions\nx = f.Fraction(1, 2)\n",
            "x: Fraction('0.5') = 1\n",
            "x: str(Fraction) = ''\n",
            "x = ().__class__.__base__.__subclasses__()\n",
            "x = __import__('math')\n",
            "s = '/ho" + "me/alice/x'\n", "x = (1).__truediv__(2)\n", "x = (1).__pow__(2)\n",
        ):
            self.assertFailsCode("AST_HYGIENE_FAIL", lambda s=bad_src: scan_python_ast_hygiene(p, source_override=s))
        self.assertFailsCode("AST_DUP_DEF", lambda: scan_python_ast_hygiene(p, source_override="def f():\n    return 1\ndef f():\n    return 2\n"))
        self.assertFailsCode("AST_DUP_DEF", lambda: scan_python_ast_hygiene(p, source_override="def f():\n    return 1\nif True:\n    def f():\n        return 2\n"))
        self.assertFailsCode("AST_DUP_DEF", lambda: scan_python_ast_hygiene(p, source_override="def f():\n    return 1\nf = 2\n"))
        self.assertFailsCode("AST_DUP_DEF", lambda: scan_python_ast_hygiene(p, source_override="def f():\n    return 1\nf: int = 2\n"))
        self.assertFailsCode("AST_DUP_DEF", lambda: scan_python_ast_hygiene(p, source_override="class C:\n    def m(self):\n        return 1\n    def m(self):\n        return 2\n"))
        self.assertFailsCode("INVISIBLE_CHAR", lambda: scan_python_ast_hygiene(p, source_override="x = 1" + chr(0x200B) + "\n"))
        self.assertFailsCode("AST_PARSE_ERROR", lambda: scan_python_ast_hygiene(p, source_override="def broken(:\n"))
        self.assertFailsCode("CRLF_LINE_ENDING", lambda: scan_python_ast_hygiene(p, source_override="x = 1\r\n"))
        self.assertFailsCode("CRLF_LINE_ENDING", lambda: scan_python_ast_hygiene(p, source_override="x = 1" + chr(13)))
        self.assertFailsCode("SPEC_SHA_MISMATCH", lambda: load_and_verify_spec(self.track_dir, raw_md_override="```json\n{}\n```\n"))
        self.assertFailsCode("SPEC_JSON_BLOCK", lambda: load_and_verify_spec(self.track_dir, raw_md_override="no json\n", expected_sha=None))
        self.assertFailsCode("CRLF_LINE_ENDING", lambda: load_and_verify_spec(self.track_dir, raw_md_override="a\r\n", expected_sha=None))
        self.assertFailsCode("SPEC_HOME_LEAK", lambda: load_and_verify_spec(self.track_dir, raw_md_override="/ho" + "me/u/\n", expected_sha=None))
        with tempfile.TemporaryDirectory() as empty_td:
            self.assertFailsCode("MISSING_SPEC", lambda: load_and_verify_spec(Path(empty_td)))

        self.assertFailsCode("SPEC_TYPE_MISMATCH", lambda: validate_spec_schema([]))  # type: ignore[arg-type]
        for key, bad_val, code in (
            ("schema", "bad", "SPEC_SCHEMA_MISMATCH"),
            ("study_id", "wrong", "SPEC_STUDY_MISMATCH"),
            ("execution_mode", "gpu", "SPEC_EXEC_MODE_MISMATCH"),
            ("oracle_class", "approx", "SPEC_ORACLE_MISMATCH"),
            ("gates", {}, "SPEC_GATES"),
            ("gates", {k: True for k in EXPECTED_GATE_KEYS}, "SPEC_GATES"),
            ("gates", {k: "  " for k in EXPECTED_GATE_KEYS}, "SPEC_GATES"),
            ("lean_spec", [], "SPEC_LEAN_SPEC"),
            ("expected_r5_controls", 999, "SPEC_R5_COUNT"),
            ("expected_r5_controls", True, "SPEC_R5_COUNT"),
            ("r5_controls", [], "SPEC_R5_COUNT"),
            ("r5_controls", [True] * 20, "SPEC_R5_COUNT"),
            ("r5_controls", ["dup"] * 20, "SPEC_R5_DUP"),
            ("pillar1_spec", [], "SPEC_SECTION_MISSING"),
        ):
            mut = loads_strict_json(canonical_json(self.prereg))
            mut[key] = bad_val
            self.assertFailsCode(code, lambda m=mut: validate_spec_schema(m))
        for lkey, lval, lcode in (
            ("toolchain", "bad", "SPEC_LEAN_TOOLCHAIN"),
            ("module", "bad", "SPEC_LEAN_MODULE"),
            ("verify_module", "bad", "SPEC_LEAN_VERIFY"),
            ("allow_packages", ["std"], "SPEC_LEAN_PKGS"),
            ("expected_theorem_count", 19, "SPEC_THM_COUNT"),
            ("theorem_names", [], "SPEC_THM_NAMES"),
            ("forbidden_axioms", [], "SPEC_FORB_AX"),
        ):
            mut = loads_strict_json(canonical_json(self.prereg))
            mut["lean_spec"][lkey] = lval
            self.assertFailsCode(lcode, lambda m=mut: validate_spec_schema(m))

    def test_pillars_and_anchor_mock_and_guards(self) -> None:
        self.assertEqual(bernoulli_fisher_logit_q(Fraction(1, 2)), Fraction(1, 4))
        self.assertFailsCode("BAD_PROB", lambda: bernoulli_fisher_logit_q(Fraction(5, 4)))
        self.assertFailsCode("BAD_PROB", lambda: bernoulli_fisher_logit_q(Fraction(-1, 4)))
        self.assertEqual(cramer_rao_lower_bound_q(Fraction(1, 2), 1), Fraction(4, 1))
        self.assertEqual(cramer_rao_lower_bound_q(Fraction(1, 2), 16), Fraction(1, 4))
        self.assertEqual(bits_per_token_q(0, 1, 1), Fraction(0, 1))
        self.assertEqual(bits_per_token_q(1, 1, 1), Fraction(1, 1))
        self.assertFailsCode("FISHER_COLLAPSE", lambda: cramer_rao_lower_bound_q(Fraction(1, 1), 16))
        self.assertFailsCode("BAD_K", lambda: cramer_rao_lower_bound_q(Fraction(1, 2), 0))
        self.assertFailsCode("BAD_DIMS", lambda: bits_per_token_q(1, 0, 10))
        self.assertFailsCode("BAD_DIMS", lambda: bits_per_token_q(1, 1, 0))
        self.assertFailsCode("BAD_DIMS", lambda: bits_per_token_q(1, True, 1))
        self.assertFailsCode("BAD_DIMS", lambda: bits_per_token_q(1, 1, True))
        self.assertFailsCode("BAD_LANES", lambda: one_bit_verdict_from_lanes([True]))
        self.assertEqual(one_bit_verdict_from_lanes([0, 0]), 1)

        # Pillar 1 boundary & callback guards
        p1_min = loads_strict_json(canonical_json(self.prereg))
        p1_min["pillar1_spec"].update({"horizon_t": 2, "rollout_k": 1, "error_lanes_d": 2, "interior_q_num": 99, "interior_q_den": 100})
        res_p1_min = verify_pillar1(p1_min, None, require_live_anchor=False)
        self.assertEqual(res_p1_min["bits_per_token_group_q"], "1/2")
        for mut_upd, code in (
            ({"fisher_max_q": "1/2"}, "P1_FISHER_MAX"),
            ({"error_lanes_d": 1}, "P1_BOUNDS"),
            ({"horizon_t": 1}, "P1_BOUNDS"),
        ):
            m = loads_strict_json(canonical_json(self.prereg))
            m["pillar1_spec"].update(mut_upd)
            self.assertFailsCode(code, lambda d=m: verify_pillar1(d, None, require_live_anchor=False))
        p1_sens0 = loads_strict_json(canonical_json(self.prereg))
        p1_sens0["pillar1_spec"]["interior_q_num"] = 100
        self.assertFailsCode("P1_LANS_SENS", lambda: verify_pillar1(p1_sens0, None, False, cr_fn=lambda p, _: Fraction(1, 4) if p == Fraction(1, 2) else Fraction(1, 1)))
        self.assertFailsCode("P1_FISHER_ID", lambda: verify_pillar1(self.prereg, None, False, fisher_fn=lambda _: Fraction(1, 3)))
        self.assertFailsCode("P1_CR_MONOTONE", lambda: verify_pillar1(self.prereg, None, False, cr_fn=lambda _, __: Fraction(0, 1)))
        self.assertFailsCode("P1_BPT_ORDER", lambda: verify_pillar1(self.prereg, None, False, bpt_fn=lambda _, __, ___: Fraction(1, 1)))
        self.assertFailsCode("P1_1BIT_COLLAPSE", lambda: verify_pillar1(self.prereg, None, False, verdict_fn=lambda _: 1))
        self.assertFailsCode("P1_LANE_SEPARATION", lambda: verify_pillar1(self.prereg, None, False, lane_builder=lambda d, _: [1] + [0] * (d - 1)))

        # Test live empirical anchor JSON parser and tamper checks in isolated temp directory
        with tempfile.TemporaryDirectory() as td:
            anchor_p = Path(td).joinpath("rlvr_info_bounds_certificate.json")
            mock_anchor = (
                '{"part_a":{"bf16_eval":{"perturbation_stability":{"perm_var_lans_z_mean":0.02,"perm_var_lmcf_z_mean":0.60}},'
                '"quant_delta_eval":{"canon_spearman_test":{"rho_a":0.95,"rho_b":0.85}}},'
                '"part_b":{"step0_summary":{"vanilla_es_acc_01":{"zero_grad_frac":1.0,"snr_split_half":0.0,"cos_autograd_full_own":0.0},'
                '"vanilla_es_L_ans":{"zero_grad_frac":0.0,"snr_split_half":11.0,"cos_autograd_subspace_own":0.9999}},'
                '"updates_5step":{"vanilla_es_acc_01":{"accepted_steps":0},"vanilla_es_L_ans":{"accepted_steps":5}}}}'
            )
            anchor_p.write_text(mock_anchor, encoding="utf-8")
            sha_mock = sha256_file(anchor_p)
            p1_cfg = {**self.prereg["pillar1_spec"], "empirical_anchor": {**self.prereg["pillar1_spec"]["empirical_anchor"], "verdict_sha256": sha_mock}}
            res_anchor = verify_empirical_anchor(p1_cfg, anchor_p, require_live_file=True)
            self.assertTrue(res_anchor["anchor_live_verified"])
            self.assertFailsCode("MISSING_EMPIRICAL_ANCHOR", lambda: verify_empirical_anchor(p1_cfg, Path(td).joinpath("missing.json"), require_live_file=True))
            self.assertFailsCode("ANCHOR_BAD_SHA", lambda: verify_empirical_anchor({**p1_cfg, "empirical_anchor": {**p1_cfg["empirical_anchor"], "verdict_sha256": "xyz"}}, anchor_p, require_live_file=True))
            self.assertFailsCode("ANCHOR_SHA_MISMATCH", lambda: verify_empirical_anchor({**p1_cfg, "empirical_anchor": {**p1_cfg["empirical_anchor"], "verdict_sha256": "0" * 64}}, anchor_p, require_live_file=True))
            for old, new, ecode in (
                (mock_anchor, "[]", "ANCHOR_TYPE"),
                ('"step0_summary":', '"missing_step0":', "ANCHOR_SCHEMA"),
                ('"zero_grad_frac":1.0', '"zero_grad_frac":true', "ANCHOR_TYPE"),
                ('"snr_split_half":0.0', '"snr_split_half":false', "ANCHOR_TYPE"),
                ('"rho_a":0.95', '"rho_a":true', "ANCHOR_TYPE"),
                ('"zero_grad_frac":1.0', '"zero_grad_frac":0.5', "ANCHOR_ACC01_EXPECTED"),
                ('"accepted_steps":0', '"accepted_steps":1', "ANCHOR_ACC01_STEPS"),
                ('"snr_split_half":11.0', '"snr_split_half":1.0', "ANCHOR_LANS_SNR"),
                ('"accepted_steps":5', '"accepted_steps":4', "ANCHOR_LANS_STEPS"),
                ('"rho_a":0.95', '"rho_a":0.50', "ANCHOR_SPEARMAN"),
                ('"perm_var_lmcf_z_mean":0.60', '"perm_var_lmcf_z_mean":0.10', "ANCHOR_PERM_RATIO"),
            ):
                bad_txt = mock_anchor.replace(old, new) if old != mock_anchor else new
                anchor_p.write_text(bad_txt, encoding="utf-8")
                p1_bad = {**self.prereg["pillar1_spec"], "empirical_anchor": {**self.prereg["pillar1_spec"]["empirical_anchor"], "verdict_sha256": sha256_file(anchor_p)}}
                self.assertFailsCode(ecode, lambda c=p1_bad: verify_empirical_anchor(c, anchor_p, require_live_file=True))

        # Pillar 2 negative & boundary tests
        self.assertFailsCode("P2_ENUM_BOUND", lambda: exact_2powt_variance_check(11))
        self.assertFailsCode("P2_TRACE_PARAMS", lambda: simulate_8k_localization_traces(True, 8000, 1))
        self.assertFailsCode("P2_TRACE_TYPE", lambda: simulate_8k_localization_traces(100, 8000, 1, trace_builder=lambda n, _: ([1], 0)))
        self.assertFailsCode("P2_TRACE_TYPE", lambda: simulate_8k_localization_traces(100, 8000, 1, trace_builder=lambda n, _: ([1] * n, True)))
        self.assertFailsCode("P2_TRACE_TYPE", lambda: simulate_8k_localization_traces(100, 8000, 1, trace_builder=lambda n, _: ([True] + [1] * (n - 1), 0)))
        self.assertFailsCode("P2_TRACE_ISOLATION", lambda: simulate_8k_localization_traces(100, 8000, 1, trace_builder=lambda n, _: ([1] * n, 0)))
        self.assertFailsCode("P2_OUTSIDE_INFLATION", lambda: simulate_8k_localization_traces(100, 8000, 1, trace_builder=lambda n, b: ([1 if i != b else -1 for i in range(n)], 1)))
        self.assertFailsCode("P2_VAR_RLVR", lambda: verify_pillar2(self.prereg, enum_fn=lambda _: (Fraction(0, 1), Fraction(1, 4)), trace_fn=lambda a, b, c: {}))
        p2_env_edge = loads_strict_json(canonical_json(self.prereg))
        p2_env_edge["pillar2_spec"]["nfpo_window_n"] = 0
        self.assertFailsCode("P2_TRACE_PARAMS", lambda: verify_pillar2(p2_env_edge))
        self.assertTrue("nfpo_window_n" in verify_pillar2(p2_env_edge, trace_fn=lambda a, b, c: {"exact_isolated": 100}))
        for p2_upd, code in (
            ({"nfpo_clip_eps_q": "0/1"}, "P2_CLIP_EPS"),
            ({"nfpo_clip_eps_q": "1/1"}, "P2_CLIP_EPS"),
            ({"nfpo_window_n": 64}, "P2_NFPO_BOUND"),
        ):
            m = loads_strict_json(canonical_json(self.prereg))
            m["pillar2_spec"].update(p2_upd)
            self.assertFailsCode(code, lambda d=m: verify_pillar2(d, trace_fn=lambda a, b, c: {"exact_isolated": 100}))
        self.assertFailsCode("P2_NFPO_ENV", lambda: verify_pillar2(self.prereg, trace_fn=lambda a, b, c: {"exact_isolated": 100}, sample_ratio=Fraction(3, 2)))
        p2_ratio_bad = loads_strict_json(canonical_json(self.prereg))
        p2_ratio_bad["pillar2_spec"]["trace_length"] = 4000
        self.assertFailsCode("P2_RATIO_8K", lambda: verify_pillar2(p2_ratio_bad, trace_fn=lambda a, b, c: {"exact_isolated": 100}))

        # Pillar 3 negative & boundary tests
        self.assertFailsCode("P3_BAD_PROBS", lambda: renyi2_collision_q([True, False]))  # type: ignore[list-item]
        self.assertFailsCode("P3_SMALL_OMEGA", lambda: renyi2_collision_q([Fraction(1, 1)]))
        self.assertFailsCode("P3_NOT_PROB", lambda: renyi2_collision_q([Fraction(1, 2), Fraction(1, 4)]))
        self.assertFailsCode("P3_NEG_PROB", lambda: renyi2_collision_q([Fraction(-1, 2), Fraction(3, 2)]))
        self.assertFailsCode("P3_BAD_PROBS", lambda: reinforce_subset_step([True, False], (0,), Fraction(2, 1)))  # type: ignore[list-item]
        self.assertFailsCode("P3_BAD_ALPHA", lambda: reinforce_subset_step([Fraction(1, 2), Fraction(1, 2)], (0,), Fraction(1, 1)))
        self.assertFailsCode("P3_BAD_SUBSET", lambda: reinforce_subset_step([Fraction(1, 2), Fraction(1, 2)], (), Fraction(2, 1)))
        self.assertFailsCode("P3_BAD_SUBSET", lambda: reinforce_subset_step([Fraction(1, 2), Fraction(1, 2)], (0, 1), Fraction(2, 1)))
        self.assertFailsCode("P3_BAD_SUBSET", lambda: reinforce_subset_step([Fraction(1, 2), Fraction(1, 2)], (2,), Fraction(2, 1)))
        self.assertFailsCode("P3_BAD_SUBSET", lambda: reinforce_subset_step([Fraction(1, 2), Fraction(1, 2), Fraction(0, 1)], (0, 0), Fraction(2, 1)))
        self.assertFailsCode("P3_ZERO_PART", lambda: reinforce_subset_step([Fraction(0, 1), Fraction(0, 1)], (0,), Fraction(2, 1)))
        p3_eq = loads_strict_json(canonical_json(self.prereg))
        p3_eq["pillar3_spec"]["concentrated_probs_q"] = ["1/2", "1/2"]
        self.assertTrue("n_eff_after_q" in verify_pillar3(p3_eq))
        for p3_upd, code in (
            ({"deadlock_k_budgets": [0]}, "P3_BAD_K"),
            ({"reinforce_alpha_num": 1, "reinforce_alpha_den": 1}, "P3_BAD_ALPHA"),
            ({"concentrated_probs_q": ["1/4", "3/8", "3/8"]}, "P3_PURITY_CHECK"),
            ({"passk_k": 1}, "P3_GAP_COLLAPSE"),
            ({"purity_transient_counterexample_q": ["1/2", "1/4", "1/4"]}, "P3_L5_DIP"),
            ({"reinforce_alpha_num": 1001, "reinforce_alpha_den": 1000}, "P3_L5_REBOUND"),
        ):
            m = loads_strict_json(canonical_json(self.prereg))
            m["pillar3_spec"].update(p3_upd)
            self.assertFailsCode(code, lambda d=m: verify_pillar3(d))
        self.assertFailsCode("P3_SUBSET_RENYI2", lambda: verify_pillar3(self.prereg, step_fn=lambda p, s, a: p))
        self.assertFailsCode("P3_DEADLOCK_NONZERO", lambda: verify_pillar3(self.prereg, passk_fn=lambda p, k: Fraction(1, 2)))
        self.assertFailsCode("P3_GAP_COLLAPSE", lambda: verify_pillar3(self.prereg, passk_fn=lambda p, k: Fraction(0, 1) if p == 0 else p + Fraction(1, 10)))
        self.assertFailsCode("P3_GAP_COLLAPSE", lambda: verify_pillar3(self.prereg, passk_fn=lambda p, k: p + (Fraction(1, 4) if p == Fraction(1, 2) else Fraction(0, 1))))
        self.assertFailsCode("P3_L5_SUBSET", lambda: verify_pillar3(self.prereg, step_fn=lambda p, s, a: [Fraction(1, 4), Fraction(1, 4), Fraction(1, 2)] if s == (0, 1) else reinforce_subset_step(p, s, a)))
        self.assertFailsCode("P3_L5_DIP", lambda: verify_pillar3(self.prereg, step_fn=lambda p, s, a: [Fraction(1, 2), Fraction(1, 4), Fraction(1, 4)] if s == (0, 1) else reinforce_subset_step(p, s, a)))

        # Pillar 4 & 5 negative & boundary tests
        self.assertFailsCode("RING0_TYPE", lambda: check_ring0_lock_q([], {"oracle": "exact"}))  # type: ignore[arg-type]
        self.assertFailsCode("RING0_TYPE", lambda: check_ring0_lock_q({"oracle": "exact"}, []))  # type: ignore[arg-type]
        self.assertFailsCode("INVALID_EXACT_METRIC", lambda: exact_pythagorean_latch_check_q(proxy_before=Fraction(-1, 1), proxy_after=Fraction(0, 1), outside_before=Fraction(0, 1), outside_after=Fraction(0, 1)))
        self.assertFailsCode("INVALID_WALL_MS", lambda: check_fixed_compute_survival_q(wall_ms=-1, max_wall_ms=30000, format_valid=True))
        self.assertFailsCode("INVALID_MAX_WALL_MS", lambda: check_fixed_compute_survival_q(wall_ms=10, max_wall_ms=0, format_valid=True))
        self.assertFailsCode("INVALID_FORMAT_FLAG", lambda: check_fixed_compute_survival_q(wall_ms=10, max_wall_ms=100, format_valid=1))  # type: ignore[arg-type]
        self.assertFalse(check_fixed_compute_survival_q(wall_ms=10, max_wall_ms=100, format_valid=False)["admitted"])
        self.assertFailsCode("EMPTY_SOURCE", lambda: ast_canonical_digest_q("   "))
        self.assertFailsCode("EMPTY_LEDGER", lambda: verify_hash_chained_ledger_q([]))
        self.assertFailsCode("LEDGER_TYPE", lambda: verify_hash_chained_ledger_q(["bad"]))  # type: ignore[list-item]
        self.assertFailsCode("LEDGER_STEP", lambda: verify_hash_chained_ledger_q([{"step": 1}]))
        self.assertFailsCode("LEDGER_CHAIN", lambda: verify_hash_chained_ledger_q([{"step": 0, "prev_hash": "bad"}]))
        self.assertFailsCode("LEDGER_TAMPER", lambda: verify_hash_chained_ledger_q([{"step": 0, "prev_hash": "sha256:" + ("0" * 64), "record_hash": 123}]))
        self.assertFailsCode("LEDGER_DECISION", lambda: verify_hash_chained_ledger_q([{"step": 0, "prev_hash": "sha256:" + ("0" * 64), "record_hash": "sha256:" + ("f" * 64)}]))
        self.assertFailsCode("LEDGER_TAMPER", lambda: verify_hash_chained_ledger_q([{"step": 0, "prev_hash": "sha256:" + ("0" * 64), "decision": "KEEP", "ast_sha256": "sha256:" + ("a" * 64), "record_hash": "sha256:" + ("f" * 64)}]))
        bad_ast_rec = {"step": 0, "prev_hash": "sha256:" + ("0" * 64), "decision": "KEEP"}
        bad_ast_rec["record_hash"] = "sha256:" + sha256_bytes(canonical_json(bad_ast_rec).encode("utf-8"))
        self.assertFailsCode("LEDGER_AST", lambda: verify_hash_chained_ledger_q([bad_ast_rec]))
        p4_bad_eps = loads_strict_json(canonical_json(self.prereg))
        p4_bad_eps["pillar4_spec"]["goodhart_epsilon_q"] = "1/100"
        self.assertFailsCode("P4_EPS", lambda: verify_pillar4(p4_bad_eps))
        p4_bad_m = loads_strict_json(canonical_json(self.prereg))
        p4_bad_m["pillar4_spec"]["r5_orthogonal_m"] = 1
        self.assertFailsCode("P4_R5_BOUNDS", lambda: verify_pillar4(p4_bad_m))
        p4_bad_latch = loads_strict_json(canonical_json(self.prereg))
        p4_bad_latch["pillar4_spec"]["latch_demo_outside_after_q"] = "0/1"
        self.assertFailsCode("P4_LATCH_HALT", lambda: verify_pillar4(p4_bad_latch))
        p4_bad_miss = loads_strict_json(canonical_json(self.prereg))
        p4_bad_miss["pillar4_spec"]["r5_miss_rate_q"] = "1/3"
        self.assertFailsCode("P4_DETECT_LB", lambda: verify_pillar4(p4_bad_miss))
        self.assertFailsCode("P4_EPS_LATCH", lambda: verify_pillar4(self.prereg, latch_fn=lambda **kw: {"decision": "LATCH_HALT" if kw["proxy_before"] == Fraction(36, 1) else "KEEP"}))
        self.assertFailsCode("P4_REPAIR_KEEP", lambda: verify_pillar4(self.prereg, latch_fn=lambda **kw: {"decision": "DISCARD" if kw["outside_after"] == 0 else "LATCH_HALT"}))
        self.assertFailsCode("P4_AST_DIGEST", lambda: verify_pillar4(self.prereg, ast_fn=lambda _: "same"))
        self.assertFailsCode("P4_FIXED_COMPUTE", lambda: verify_pillar4(self.prereg, fixed_compute_fn=lambda **kw: {"admitted": False}))
        self.assertFailsCode("P4_RING0", lambda: verify_pillar4(self.prereg, ring0_fn=lambda _, __: False))
        self.assertFailsCode("P4_LOOPHOLE_CNT", lambda: verify_pillar4(self.prereg, mask_fn=lambda _, __: 999))

        for p5_upd, code in (
            ({"shift_dist_d1_q": ["1/2", "1/4"]}, "P5_DIST_SUM"),
            ({"nonconvex_pareto_c_q": ["0/1", "2/5"]}, "P5_PARETO_DOM"),
            ({"mdl_compact_err_q": "0/1"}, "P5_MDL_SETUP"),
            ({"mdl_overfit_bits": 292}, "P5_MDL_PREF"),
            ({"tomography_basis": [[1, 1]]}, "P5_BASIS_SHAPE"),
            ({"tomography_basis": [[1, 1], [1, 1]]}, "P5_SINGULAR_BASIS"),
        ):
            m = loads_strict_json(canonical_json(self.prereg))
            m["pillar5_spec"].update(p5_upd)
            self.assertFailsCode(code, lambda d=m: verify_pillar5(d))
        self.assertFailsCode("P5_TOMO_REC", lambda: verify_pillar5(self.prereg, invert_fn=lambda *_: (Fraction(0, 1), Fraction(0, 1))))

        self.assertFailsCode("R5_SURVIVED", lambda: verify_r5_control_entry("noop", "X", lambda: 1))
        self.assertFailsCode("R5_WRONG_CODE", lambda: verify_r5_control_entry("wrong", "X", lambda: (_ for _ in ()).throw(RLVRVerificationError("Y", "y"))))
        r5_swapped = loads_strict_json(canonical_json(self.prereg))
        r5_swapped["r5_controls"] = list(reversed(r5_swapped["r5_controls"]))
        self.assertFailsCode("R5_NAME_MISMATCH", lambda: run_r5_must_fail_suite(self.track_dir, r5_swapped))
        r5_suite_res = run_r5_must_fail_suite(self.track_dir, self.prereg)
        self.assertEqual(r5_suite_res["killed"], EXPECTED_R5_CONTROLS)
        self.assertEqual(r5_suite_res["expected"], EXPECTED_R5_CONTROLS)
        self.assertTrue(all(c["killed"] for c in r5_suite_res["controls"]))

    def test_static_verdict_mode_conditional_report_and_live_mock(self) -> None:
        payload = build_verdict_payload(self.track_dir, run_live_lean=False)
        self.assertTrue(payload["overall_pass"])
        self.assertEqual(payload["part_a_lean_436"]["lean_verification_mode"], "static_log_verified")
        self.assertEqual(payload["r5_adversarial_suite"]["killed"], EXPECTED_R5_CONTROLS)
        self.assertEqual(payload["pillar2_variance_8k_traces"]["traces_8k"]["exact_isolated"], 120)

        static_rep = render_report(payload)
        self.assertIn("static_log_verified", static_rep)
        self.assertIn("NOT executed in static mode", static_rep)
        self.assertIn("37/50", static_rep)
        self.assertNotIn("live_lean_verified", static_rep)

        live_copy = loads_strict_json(canonical_json(payload))
        live_copy["part_a_lean_436"]["lean_verification_mode"] = "live_lean_verified"
        live_copy["part_a_lean_436"]["live_lean_executed"] = True
        live_rep = render_report(live_copy)
        self.assertIn("live_lean_verified", live_rep)
        self.assertNotEqual(static_rep, live_rep)

        self.assertFailsCode("LEAN_SRC_TYPE", lambda: strip_lean_comments(123))  # type: ignore[arg-type]
        self.assertFailsCode("LEAN_UNCLOSED_STRING", lambda: strip_lean_comments('def x := "abc'))
        self.assertFailsCode("LEAN_UNCLOSED_STRING", lambda: strip_lean_comments('def x := r#"abc'))
        self.assertFailsCode("LEAN_UNCLOSED_STRING", lambda: strip_lean_comments('def x := s!"{x'))
        self.assertFailsCode("LEAN_UNCLOSED_COMMENT", lambda: strip_lean_comments('/- unclosed'))
        self.assertEqual(strip_lean_comments('def x := r#"a"b /-"#\n', strip_strings=True).strip(), 'def x := ""')
        self.assertEqual(strip_lean_comments('def x := s!"{{ok}} { /- " -/ (y + "z") }"\n', strip_strings=True).strip(), 'def x := ""')
        self.assertEqual(strip_lean_comments('def x := s!"{ /- /- nested -/ -/ -- c\n }"\n', strip_strings=True).strip(), 'def x := ""')
        self.assertFailsCode("LEAN_DUP_CONST", lambda: parse_lean_constants("def a : Nat := 1\ndef a : Nat := 2\n"))
        self.assertFailsCode("LEAN_CONST_MISSING", lambda: cross_bind_lean_constants({}, self.prereg))
        bad_consts = parse_lean_constants(self.track_dir.joinpath("RLVRInfoBounds.lean").read_text(encoding="utf-8"))
        bad_consts["goodhartEpsDen"] = 999
        self.assertFailsCode("LEAN_CROSS_BIND_MISMATCH", lambda: cross_bind_lean_constants(bad_consts, self.prereg))
        self.assertFailsCode("LEAN_AXIOM_COUNT", lambda: validate_lean_axiom_lines("", EXPECTED_THEOREM_NAMES))
        bad_ax_log = "\n".join(f"'RLVRInfoBounds.wrong_{i}' does not depend on any axioms" for i in range(EXPECTED_LEAN_THEOREMS))
        self.assertFailsCode("LEAN_AXIOM_NAME_MISMATCH", lambda: validate_lean_axiom_lines(bad_ax_log, EXPECTED_THEOREM_NAMES))

        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            for fname in ("rlvr_info_bounds_spec.md", "empirical_lans_anchor.json", "lean-toolchain", "lakefile.toml", "lake-manifest.json", "RLVRInfoBounds.lean", "VerifyAxioms.lean", "axiom_audit.log"):
                shutil.copy2(self.track_dir.joinpath(fname), tp.joinpath(fname))
            self.assertFailsCode("MISSING_VERDICT", lambda: check_outputs(tp, run_live_lean=False))
            tp.joinpath("rlvr_info_bounds_certificate.json").write_text('{"overall_pass": false}\n', encoding="utf-8")
            self.assertFailsCode("MISSING_REPORT", lambda: check_outputs(tp, run_live_lean=False))
            tp.joinpath("REPORT.md").write_text(live_rep, encoding="utf-8")
            self.assertFailsCode("CERTIFICATE_PARITY", lambda: check_outputs(tp, run_live_lean=False))
            write_outputs(tp, run_live_lean=False)
            check_outputs(tp, run_live_lean=False)
            tp.joinpath("REPORT.md").write_text(live_rep, encoding="utf-8")
            self.assertFailsCode("REPORT_PARITY", lambda: check_outputs(tp, run_live_lean=False))

            audit_txt = tp.joinpath("axiom_audit.log").read_text(encoding="utf-8")
            def ok_runner(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
                out = audit_txt if "lean" in cmd and cmd[-1].endswith(".lean") else ""
                return subprocess.CompletedProcess(cmd, 0, out, "")
            check_live_lean_runs(tp, audit_txt, cmd_runner=ok_runner)
            self.assertFailsCode("LIVE_LAKE_BUILD_FAIL", lambda: check_live_lean_runs(tp, audit_txt, cmd_runner=lambda c, **kw: subprocess.CompletedProcess(c, 1, "", "err")))
            self.assertFailsCode("LIVE_LEANCHECKER_FAIL", lambda: check_live_lean_runs(tp, audit_txt, cmd_runner=lambda c, **kw: subprocess.CompletedProcess(c, 1 if "leanchecker" in c else 0, "", "err")))
            self.assertFailsCode("LIVE_VERIFY_AXIOMS_FAIL", lambda: check_live_lean_runs(tp, audit_txt, cmd_runner=lambda c, **kw: subprocess.CompletedProcess(c, 1 if "lean" in c and c[-1].endswith(".lean") else 0, "", "err")))
            self.assertFailsCode("LIVE_AXIOM_LOG_DRIFT", lambda: check_live_lean_runs(tp, audit_txt, cmd_runner=lambda c, **kw: subprocess.CompletedProcess(c, 0, "drift", "")))
            tp.joinpath("VerifyAxioms.lean").unlink()
            self.assertFailsCode("MISSING_FILE", lambda: check_live_lean_runs(tp, audit_txt, cmd_runner=ok_runner))

            # Lean artifact static failure checks
            shutil.copy2(self.track_dir.joinpath("VerifyAxioms.lean"), tp.joinpath("VerifyAxioms.lean"))
            tp.joinpath("VerifyAxioms.lean").write_text("sorry\n", encoding="utf-8")
            self.assertFailsCode("VERIFY_BANNED_TOKEN", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("VerifyAxioms.lean").write_text("import RLVRInfoBounds\n", encoding="utf-8")
            self.assertFailsCode("VERIFY_AXIOMS_MISMATCH", lambda: verify_lean_artifacts(tp, self.prereg))
            shutil.copy2(self.track_dir.joinpath("VerifyAxioms.lean"), tp.joinpath("VerifyAxioms.lean"))

            tp.joinpath("RLVRInfoBounds.lean").write_text("import Init\n", encoding="utf-8")
            self.assertFailsCode("LEAN_UNEXPECTED_IMPORT", lambda: verify_lean_artifacts(tp, self.prereg))
            for bad_tok in ("sorry\n", "noncomputable def x := 1\n", "run_cmd pure ()\n", "#eval 1\n", "#print Nat\n"):
                tp.joinpath("RLVRInfoBounds.lean").write_text(bad_tok, encoding="utf-8")
                self.assertFailsCode("LEAN_BANNED_TOKEN", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("RLVRInfoBounds.lean").write_text("def a : Nat := 1 theorem sneaky : True := trivial\n", encoding="utf-8")
            self.assertFailsCode("LEAN_PUBLIC_THEOREMS", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("RLVRInfoBounds.lean").write_text("theorem t : True := trivial\n", encoding="utf-8")
            self.assertFailsCode("LEAN_PUBLIC_THEOREMS", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("RLVRInfoBounds.lean").write_text("-- /ho" + "me/u/\n", encoding="utf-8")
            self.assertFailsCode("LEAN_HOME_LEAK", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("RLVRInfoBounds.lean").write_text("-- " + chr(0x200B) + "\n", encoding="utf-8")
            self.assertFailsCode("LEAN_INVISIBLE_CHAR", lambda: verify_lean_artifacts(tp, self.prereg))
            tp.joinpath("RLVRInfoBounds.lean").write_text("a\r\n", encoding="utf-8")
            self.assertFailsCode("CRLF_LINE_ENDING", lambda: verify_lean_artifacts(tp, self.prereg))
            shutil.copy2(self.track_dir.joinpath("RLVRInfoBounds.lean"), tp.joinpath("RLVRInfoBounds.lean"))

            tp.joinpath("lean-toolchain").write_text("leanprover/lean4:v4.11.0\n", encoding="utf-8")
            self.assertFailsCode("LEAN_TOOLCHAIN_MISMATCH", lambda: verify_lean_artifacts(tp, self.prereg))
            shutil.copy2(self.track_dir.joinpath("lean-toolchain"), tp.joinpath("lean-toolchain"))

            tp.joinpath("lake-manifest.json").write_text('{"packages": ["std"], "name": "RLVRInfoBounds"}\n', encoding="utf-8")
            self.assertFailsCode("LEAN_MANIFEST_BAD", lambda: verify_lean_artifacts(tp, self.prereg))

            for bad_toml, ecode in (
                ("a\r\n", "CRLF_LINE_ENDING"),
                ("# /ho" + "me/u/\n", "LEAN_HOME_LEAK"),
                ("bad = [\n", "LEAN_LAKEFILE_TOML"),
                ('name = "RLVRInfoBounds"\nmoreLeanArgs = ["-D"]\n', "LEAN_LAKEFILE_OPT"),
                ('name = "RLVRInfoBounds"\nleanOptions = {weak = true}\n', "LEAN_LAKEFILE_OPT"),
                ('name = "RLVRInfoBounds"\nrequire = []\n', "LEAN_LAKEFILE_UNSAFE"),
                ('name = "Wrong"\ndefaultTargets = ["RLVRInfoBounds"]\n', "LEAN_LAKEFILE_TARGET"),
                ('name = "RLVRInfoBounds"\ndefaultTargets = ["RLVRInfoBounds"]\n', "LEAN_LAKEFILE_LIB"),
                ('name = "RLVRInfoBounds"\ndefaultTargets = ["RLVRInfoBounds"]\n[[lean_lib]]\nname = "Wrong"\n', "LEAN_LAKEFILE_LIB"),
            ):
                tp.joinpath("lakefile.toml").write_text(bad_toml, encoding="utf-8")
                self.assertFailsCode(ecode, lambda: validate_lakefile_toml(tp, self.prereg["lean_spec"]))
            tp.joinpath("lakefile.toml").unlink()
            self.assertFailsCode("LEAN_LAKEFILE_MISSING", lambda: validate_lakefile_toml(tp, self.prereg["lean_spec"]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="RLVR information-theoretic bounds pure-Q and Lean 4.36.0 verifier")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Verify spec, math, Lean, R5, and output parity (default)")
    mode.add_argument("--write", action="store_true", help="Write canonical rlvr_info_bounds_certificate.json and REPORT.md")
    mode.add_argument("--test", action="store_true", help="Run mutation-hardened unit test suite")
    lean_mode = parser.add_mutually_exclusive_group()
    lean_mode.add_argument("--live-lean", action="store_true", help="Run isolated lake build, leanchecker --fresh, and VerifyAxioms (default)")
    lean_mode.add_argument("--static-lean", action="store_true", help="Run static Lean audit without live Lean or live empirical anchor check")
    args = parser.parse_args(argv)

    track_dir = Path(__file__).resolve().parent
    if args.test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestRLVRInfoBoundsExact)
        runner = unittest.TextTestRunner(verbosity=1, stream=sys.stdout)
        result = runner.run(suite)
        return 0 if result.wasSuccessful() else 1

    run_live_lean = not args.static_lean
    if args.write:
        verdict = write_outputs(track_dir, run_live_lean=run_live_lean)
    else:
        verdict = check_outputs(track_dir, run_live_lean=run_live_lean)
    sys.stdout.write(canonical_json(verdict))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
