#!/usr/bin/env python3
"""Exact pure-Z/Q verification gates for incremental Z-sets, CoC differential
typechecking, -4/3 TB-SDA shared-basis cutoff counterterms, and LDLT/BF16/Freivalds.

Strict invariants:
- Pure Python 3 standard library only (zero third-party or GPU imports).
- Exact integer (`int`) and rational (`fractions.Fraction`) arithmetic only:
  0 AST float constants, 0 AST Div (/), 0 AST Pow (**), 0 bare `assert` statements.
- Deterministic certificate (`zset_coc_tbsda_certificate.json`) and report (`REPORT.md`)
  generation (`--write`) and fail-closed exact parity verification (`--check`).
"""

from __future__ import annotations

import argparse
import ast
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any, Callable


SCHEMA_CERT = "aletheia.certificate.zset_coc_tbsda_audits.v1"
STUDY_ID = "zset_coc_tbsda_audits"
EXECUTION_MODE = "cpu_only_pure_q_stdlib"
ORACLE_CLASS = "exact"
EXPECTED_R5_CONTROLS = 20

CERT_FILENAME = "zset_coc_tbsda_certificate.json"
REPORT_FILENAME = "REPORT.md"

ZERO = Fraction(0, 1)
ONE = Fraction(1, 1)
TWO = Fraction(2, 1)

UNIX_HOME_RE = re.compile(chr(47) + "ho" + "me" + chr(47) + r"[A-Za-z0-9._-]+")
MAC_USERS_RE = re.compile(chr(47) + "Us" + "ers" + chr(47) + r"[A-Za-z0-9._-]+")
INVISIBLE_UNICODE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")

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
    "math",
    "cmath",
    "decimal",
    "statistics",
    "operator",
})


class AuditVerificationError(ValueError):
    """Fail-closed domain error carrying a structured diagnostic code."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"[{code}] {detail}")


def require_ok(cond: bool, code: str, detail: str) -> None:
    if not cond:
        raise AuditVerificationError(code, detail)


def is_strict_int(val: Any) -> bool:
    return type(val) is int


def strict_eq(a: Any, b: Any) -> bool:
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return False
        return all(strict_eq(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b))
    if isinstance(a, tuple):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b))
    return a == b


def int_pow(base: int, exp: int) -> int:
    require_ok(is_strict_int(base) and is_strict_int(exp), "BAD_INT_TYPE", "int_pow requires strict int")
    require_ok(exp >= 0, "NEG_EXPONENT", f"exponent must be >= 0, got {exp}")
    res = 1
    cur = base
    e = exp
    while e > 0:
        if e & 1:
            res = res * cur
        cur = cur * cur
        e = e >> 1
    return res


def q_new(num: int, den: int = 1) -> Fraction:
    require_ok(is_strict_int(num) and is_strict_int(den), "BAD_Q_INT", "Fraction args must be strict int")
    require_ok(den > 0, "BAD_Q_DEN", "Fraction denominator must be > 0")
    return Fraction(num, den)


def q_div(a: Fraction, b: Fraction) -> Fraction:
    require_ok(isinstance(a, Fraction) and isinstance(b, Fraction), "BAD_Q_TYPE", "q_div requires Fraction")
    require_ok(b != ZERO, "ZERO_DIVISOR", "rational divisor must be nonzero")
    return a * Fraction(b.denominator, b.numerator)


def q_str(val: Fraction) -> str:
    require_ok(isinstance(val, Fraction), "BAD_Q_TYPE", "q_str requires Fraction")
    return f"{val.numerator}/{val.denominator}"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def loads_strict_json(raw: str) -> Any:
    require_ok(type(raw) is str, "BAD_JSON_TYPE", "JSON payload must be str")
    require_ok("\r" not in raw, "CR_FORBIDDEN", "CR character forbidden in JSON")

    def reject_float(tok: str) -> Any:
        raise AuditVerificationError("JSON_FLOAT_FORBIDDEN", f"JSON float token forbidden: {tok!r}")

    def check_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            require_ok(k not in out, "JSON_DUP_KEY", f"duplicate JSON key: {k!r}")
            out[k] = v
        return out

    try:
        return json.loads(
            raw,
            parse_float=reject_float,
            parse_constant=reject_float,
            object_pairs_hook=check_pairs,
        )
    except AuditVerificationError:
        raise
    except (json.JSONDecodeError, ValueError) as exc:
        raise AuditVerificationError("BAD_JSON", f"invalid JSON payload: {exc}") from exc


def scan_python_ast_hygiene(script_path: Path, source_override: str | None = None) -> dict[str, int]:
    src = script_path.read_bytes().decode("utf-8") if source_override is None else source_override
    require_ok("\r" not in src, "CRLF_LINE_ENDING", "CRLF line endings forbidden")
    require_ok(INVISIBLE_UNICODE_RE.search(src) is None, "INVISIBLE_CHAR", "invisible unicode forbidden")
    tree = ast.parse(src, filename=script_path.name)
    float_nodes = 0
    div_nodes = 0
    pow_nodes = 0
    assert_nodes = 0
    banned_imports = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant):
            val = node.value
            if val is not None and val is not Ellipsis and not isinstance(val, (bool, int, str, bytes)):
                float_nodes = float_nodes + 1
        elif isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Div):
            div_nodes = div_nodes + 1
        elif isinstance(node, (ast.BinOp, ast.AugAssign)) and isinstance(node.op, ast.Pow):
            pow_nodes = pow_nodes + 1
        elif isinstance(node, ast.Assert):
            assert_nodes = assert_nodes + 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in BANNED_IMPORTS:
                    banned_imports = banned_imports + 1
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            if node.module.split(".")[0] in BANNED_IMPORTS:
                banned_imports = banned_imports + 1
    host_leaks = len(UNIX_HOME_RE.findall(src)) + len(MAC_USERS_RE.findall(src))
    counts = {
        "float_nodes": float_nodes,
        "div_nodes": div_nodes,
        "pow_nodes": pow_nodes,
        "assert_nodes": assert_nodes,
        "banned_imports": banned_imports,
        "host_path_leaks": host_leaks,
    }
    require_ok(all(v == 0 for v in counts.values()), "AST_HYGIENE_FAIL", f"AST/hygiene violation: {counts}")
    return counts


# ---------------------------------------------------------------------------
# Pillar 1: Incremental Z-Set Algebra, delta_distinct, Lineage & FK Containment
# ---------------------------------------------------------------------------

def zset_canon(mapping: dict[Any, int]) -> dict[Any, int]:
    out: dict[Any, int] = {}
    for k, w in sorted(mapping.items()):
        require_ok(is_strict_int(w), "ZSET_NON_INT_WEIGHT", "Z-set weight must be strict int")
        if w != 0:
            out[k] = w
    return out


def zset_add(a: dict[Any, int], b: dict[Any, int]) -> dict[Any, int]:
    out = dict(a)
    for k, w in b.items():
        require_ok(is_strict_int(w), "ZSET_NON_INT_WEIGHT", "Z-set weight must be strict int")
        nw = out.get(k, 0) + w
        if nw == 0:
            out.pop(k, None)
        else:
            out[k] = nw
    return zset_canon(out)


def zset_neg(a: dict[Any, int]) -> dict[Any, int]:
    return zset_canon({k: -w for k, w in a.items()})


def zset_sub(a: dict[Any, int], b: dict[Any, int]) -> dict[Any, int]:
    return zset_add(a, zset_neg(b))


def zset_filter(a: dict[Any, int], pred: Callable[[Any], bool]) -> dict[Any, int]:
    return zset_canon({k: w for k, w in a.items() if pred(k)})


def zset_project(a: dict[Any, int], key_fn: Callable[[Any], Any]) -> dict[Any, int]:
    out: dict[Any, int] = {}
    for k, w in a.items():
        nk = key_fn(k)
        out[nk] = out.get(nk, 0) + w
    return zset_canon(out)


def zset_equijoin(
    r: dict[Any, int],
    s: dict[Any, int],
    join_key_r: Callable[[Any], Any],
    join_key_s: Callable[[Any], Any],
) -> dict[Any, int]:
    idx_s: dict[Any, list[tuple[Any, int]]] = {}
    for ks, ws in s.items():
        jk = join_key_s(ks)
        bucket = idx_s.get(jk)
        if bucket is None:
            idx_s[jk] = [(ks, ws)]
        else:
            bucket.append((ks, ws))
    out: dict[Any, int] = {}
    for kr, wr in r.items():
        jk = join_key_r(kr)
        for ks, ws in idx_s.get(jk, ()):
            pair = (kr, ks)
            out[pair] = out.get(pair, 0) + wr * ws
    return zset_canon(out)


def zset_distinct(a: dict[Any, int]) -> dict[Any, int]:
    return zset_canon({k: 1 for k, w in a.items() if w > 0})


def delta_distinct(r: dict[Any, int], dr: dict[Any, int]) -> dict[Any, int]:
    return zset_sub(zset_distinct(zset_add(r, dr)), zset_distinct(r))


def naive_distinct_neg_bug(a: dict[Any, int]) -> dict[Any, int]:
    out: dict[Any, int] = {}
    for k, w in a.items():
        require_ok(is_strict_int(w), "ZSET_NON_INT_WEIGHT", "Z-set weight must be strict int")
        if w != 0:
            out[k] = 1
    return zset_canon(out)


def i64_add_wrap(a: int, b: int) -> int:
    s = a + b
    modulus = 18446744073709551616
    half = 9223372036854775808
    return ((s + half) % modulus) - half


def verify_zset_abelian_group(
    a: dict[Any, int],
    b: dict[Any, int],
    c: dict[Any, int],
    add_fn: Callable[[dict[Any, int], dict[Any, int]], dict[Any, int]] = zset_add,
    neg_fn: Callable[[dict[Any, int]], dict[Any, int]] = zset_neg,
) -> None:
    laws = (
        ("ZSET_ADD_COMM", add_fn(a, b), add_fn(b, a)),
        ("ZSET_ADD_ASSOC", add_fn(add_fn(a, b), c), add_fn(a, add_fn(b, c))),
        ("ZSET_ADD_ZERO", add_fn(a, {}), zset_canon(a)),
        ("ZSET_ZERO_ADD", add_fn({}, a), zset_canon(a)),
        ("ZSET_NEG_CANCEL", add_fn(a, neg_fn(a)), {}),
        ("ZSET_RETRACTION", add_fn(add_fn(a, b), neg_fn(b)), zset_canon(a)),
    )
    for code, lhs, rhs in laws:
        require_ok(strict_eq(lhs, rhs), code, f"Abelian group law failed: {code}")


def verify_i64_overflow_vs_unbounded(a: int, b: int, require_separation: bool = True) -> dict[str, int]:
    wrapped = i64_add_wrap(a, b)
    exact = a + b
    if require_separation:
        require_ok(exact != wrapped, "I64_NO_SEPARATION", "expected i64 wrap to differ from exact sum")
        require_ok(wrapped < 0 and exact > 0, "I64_NO_SIGN_FLIP", "expected i64 positive-to-negative wrap")
    else:
        require_ok(exact == wrapped, "I64_OVERFLOW_DETECTED", "signed 64-bit integer overflow detected")
    return {"wrapped_i64": wrapped, "exact_unbounded": exact}


def verify_negative_cycle_vs_stratified_dag(
    adj: list[list[bool]],
    weights: list[list[int]],
    base: list[int],
    steps: int,
    neg_step_fn: Callable[[int], int] | None = None,
) -> dict[str, Any]:
    step_neg = (lambda x: 1 - x) if neg_step_fn is None else neg_step_fn
    s0 = 0
    s1 = step_neg(s0)
    s2 = step_neg(s1)
    require_ok(s0 != s1 and s2 == s0, "NEG_CYCLE_NO_PERIOD2", "negative cycle must oscillate with period 2")
    for probe in range(-5, 6):
        require_ok(step_neg(probe) != probe, "NEG_CYCLE_FIXED_POINT", "unstratified negative cycle has no fixed point")

    n = len(base)
    for u in range(n):
        for v in range(n):
            if adj[u][v]:
                require_ok(u < v, "DAG_CYCLE_FORBIDDEN", "stratified DAG requires strict topological order u < v")

    cur = list(base)
    history = [list(cur)]
    for _ in range(steps):
        nxt = list(base)
        for v in range(n):
            acc = base[v]
            for u in range(n):
                if adj[u][v]:
                    acc = acc + weights[u][v] * cur[u]
            nxt[v] = acc
        cur = nxt
        history.append(list(cur))

    require_ok(steps >= n, "DAG_INSUFFICIENT_STEPS", "steps must be >= node count")
    converged = strict_eq(history[n], history[n - 1])
    require_ok(converged, "DAG_NOT_CONVERGED", "stratified DAG failed to converge by step n")
    return {
        "neg_cycle": [s0, s1, s2],
        "dag_fixed_point": history[n],
        "dag_converged_at_n": converged,
    }


def verify_derivation_lineage(
    base_rels: dict[Any, int],
    edges: list[tuple[str, Any, Any]],
    derived_keys: list[Any],
) -> bool:
    adj_rev: dict[Any, list[Any]] = {}
    for op_id, src_key, dst_key in edges:
        require_ok(isinstance(op_id, str) and len(op_id) > 0, "LINEAGE_EMPTY_OP_ID", "operator id must be non-empty")
        lst = adj_rev.get(dst_key)
        if lst is None:
            adj_rev[dst_key] = [src_key]
        else:
            lst.append(src_key)

    for dk in derived_keys:
        stack: list[tuple[Any, bool]] = [(dk, False)]
        visiting: set[Any] = set()
        visited: set[Any] = set()
        found_base = False
        while stack:
            cur, leaving = stack.pop()
            if leaving:
                visiting.remove(cur)
                visited.add(cur)
                continue
            if cur in visiting:
                raise AuditVerificationError("LINEAGE_CYCLE", f"cyclic derivation lineage at {cur!r}")
            if cur in visited:
                continue
            visiting.add(cur)
            stack.append((cur, True))
            if cur in base_rels and base_rels[cur] > 0:
                found_base = True
            for parent in adj_rev.get(cur, ()):
                stack.append((parent, False))
        require_ok(found_base, "LINEAGE_MISSING_ANCESTOR", f"no positive base ancestor for {dk!r}")
    return True


def fk_containment_q(fk_values: list[int], key_values: list[int], limit: int) -> Fraction | None:
    require_ok(is_strict_int(limit) and limit > 0, "FK_LIMIT_NONPOS", "FK containment limit must be > 0")
    if not fk_values or not key_values:
        return None
    if len(key_values) >= limit:
        ceiling = max(key_values)
        fk_cut = [v for v in fk_values if v <= ceiling]
    else:
        fk_cut = list(fk_values)
    if not fk_cut:
        return None
    present = set(key_values)
    hits = sum(1 for v in fk_cut if v in present)
    return Fraction(hits, len(fk_cut))


def fk_is_ambiguous(col_name: str, fk_values: list[int]) -> bool:
    label_tokens = {"name", "title", "label", "description", "desc", "comment", "note", "notes"}
    if not fk_values:
        return True
    words = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", col_name).lower()
    if set(re.split(r"[^a-z0-9]+", words)) & label_tokens:
        return True
    return all(len(str(v)) < 3 for v in fk_values)


def _batch_onto_pipeline(rels: dict[str, dict[Any, int]]) -> tuple[dict[Any, int], dict[Any, int], dict[Any, int], dict[Any, int]]:
    fk = rels["fk"]
    cols = rels["cols"]
    joined = zset_equijoin(fk, cols, lambda k: k[0], lambda k: k[0])
    filtered = zset_filter(
        joined,
        lambda pair: pair[0][3] > 0 and 10 * pair[0][2] >= 9 * pair[0][3] and pair[0][4] >= 3,
    )
    projected = zset_project(filtered, lambda pair: (pair[1][1], pair[0][1]))
    distinct_edges = zset_distinct(projected)
    return joined, filtered, projected, distinct_edges


def verify_zset_and_fk_pillar(
    tx_count: int = 120,
    delta_distinct_fn: Callable[[dict[Any, int], dict[Any, int]], dict[Any, int]] = delta_distinct,
    fk_fn: Callable[[list[int], list[int], int], Fraction | None] = fk_containment_q,
) -> dict[str, Any]:
    a = {"k1": 2, "k2": -1, "k3": 3}
    b = {"k1": -2, "k2": 4, "k4": 5}
    c = {"k2": -3, "k5": 1}
    verify_zset_abelian_group(a, b, c)

    r0 = {(0, 10): 2, (1, 10): 1}
    dr = {(0, 10): -1, (2, 20): 3}
    s0 = {(10, "pkA"): 1, (20, "pkB"): 2}
    ds = {(10, "pkA"): 1, (20, "pkB"): -2}
    j_batch = zset_equijoin(zset_add(r0, dr), zset_add(s0, ds), lambda x: x[1], lambda y: y[0])
    j_inc = zset_add(
        zset_equijoin(r0, s0, lambda x: x[1], lambda y: y[0]),
        zset_add(
            zset_equijoin(dr, s0, lambda x: x[1], lambda y: y[0]),
            zset_add(
                zset_equijoin(r0, ds, lambda x: x[1], lambda y: y[0]),
                zset_equijoin(dr, ds, lambda x: x[1], lambda y: y[0]),
            ),
        ),
    )
    require_ok(strict_eq(j_batch, j_inc), "ZSET_BILINEAR_JOIN", "incremental join != batch join")

    da = {"t": 1}
    db = {"t": 1}
    require_ok(
        not strict_eq(zset_distinct(zset_add(da, db)), zset_add(zset_distinct(da), zset_distinct(db))),
        "ZSET_DISTINCT_LINEAR",
        "distinct must be nonlinear",
    )
    bug_neg = naive_distinct_neg_bug({"ghost": -1, "zero": 0})
    require_ok(
        bug_neg == {"ghost": 1} and naive_distinct_neg_bug({"zero": 0}) == {} and zset_distinct({"ghost": -1}) == {},
        "ZSET_NEG_BUG_WITNESS",
        "naive distinct negative-weight phantom witness failed",
    )
    require_ok(
        strict_eq(zset_add(zset_distinct(a), delta_distinct_fn(a, b)), zset_distinct(zset_add(a, b))),
        "ZSET_DELTA_DISTINCT",
        "delta_distinct failed incrementality",
    )
    require_ok(
        strict_eq(zset_add(zset_distinct(a), delta_distinct_fn(a, zset_neg(a))), {}),
        "ZSET_DELTA_RETRACTION",
        "delta_distinct failed exact retraction",
    )

    ov_res = verify_i64_overflow_vs_unbounded(9223372036854775807, 1, require_separation=True)
    n_dag = 6
    adj = [[(i + 1 == j or (i == 0 and j == 3)) for j in range(n_dag)] for i in range(n_dag)]
    wts = [[(1 if adj[i][j] else 0) for j in range(n_dag)] for i in range(n_dag)]
    dag_res = verify_negative_cycle_vs_stratified_dag(adj, wts, [1, 0, 2, 0, 1, 0], n_dag + 2)

    rels: dict[str, dict[Any, int]] = {"fk": {}, "cols": {}}
    cur_joined, cur_filtered, cur_projected, cur_distinct = _batch_onto_pipeline(rels)
    seed_cols = [(i, i % 4) for i in range(1, 13)]
    for idx in range(tx_count):
        kind_mod = idx % 5
        d_fk: dict[Any, int] = {}
        d_cols: dict[Any, int] = {}
        if idx < 12:
            d_cols[seed_cols[idx]] = 1
        col_id = (idx % 12) + 1
        pk_id = 100 + (idx % 5)
        hits = 9 + (idx % 3)
        total = 10
        vlen = 3 if (idx % 4 != 0) else 2
        fk_tup = (col_id, pk_id, hits, total, vlen)
        if kind_mod == 0:
            d_fk[fk_tup] = 1
        elif kind_mod == 1:
            d_fk[fk_tup] = 2
        elif kind_mod == 2:
            d_fk[fk_tup] = -1 if rels["fk"].get(fk_tup, 0) > 0 else 1
        elif kind_mod == 3:
            for existing_k, existing_w in list(rels["fk"].items()):
                if existing_k[0] == col_id:
                    d_fk[existing_k] = d_fk.get(existing_k, 0) - existing_w
            if not d_fk:
                d_fk[fk_tup] = 1
        else:
            if rels["fk"].get(fk_tup, 0) > 0:
                d_fk[fk_tup] = -1
            mod_tup = (col_id, pk_id, 10, 10, 4)
            d_fk[mod_tup] = d_fk.get(mod_tup, 0) + 1

        dj = zset_add(
            zset_equijoin(d_fk, rels["cols"], lambda k: k[0], lambda k: k[0]),
            zset_add(
                zset_equijoin(rels["fk"], d_cols, lambda k: k[0], lambda k: k[0]),
                zset_equijoin(d_fk, d_cols, lambda k: k[0], lambda k: k[0]),
            ),
        )
        df = zset_filter(
            dj,
            lambda pair: pair[0][3] > 0 and 10 * pair[0][2] >= 9 * pair[0][3] and pair[0][4] >= 3,
        )
        dp = zset_project(df, lambda pair: (pair[1][1], pair[0][1]))
        dd = delta_distinct_fn(cur_projected, dp)

        rels["fk"] = zset_add(rels["fk"], d_fk)
        rels["cols"] = zset_add(rels["cols"], d_cols)
        cur_joined = zset_add(cur_joined, dj)
        cur_filtered = zset_add(cur_filtered, df)
        cur_projected = zset_add(cur_projected, dp)
        cur_distinct = zset_add(cur_distinct, dd)

        b_j, b_f, b_p, b_d = _batch_onto_pipeline(rels)
        require_ok(strict_eq(cur_joined, b_j), "ZSET_TX_JOIN_DRIFT", f"join drift at tx {idx}")
        require_ok(strict_eq(cur_filtered, b_f), "ZSET_TX_FILTER_DRIFT", f"filter drift at tx {idx}")
        require_ok(strict_eq(cur_projected, b_p), "ZSET_TX_PROJ_DRIFT", f"proj drift at tx {idx}")
        require_ok(strict_eq(cur_distinct, b_d), "ZSET_TX_DISTINCT_DRIFT", f"distinct drift at tx {idx}")

        base_map: dict[Any, int] = {}
        trace_edges: list[tuple[str, Any, Any]] = []
        derived_nodes: list[Any] = []
        for k_f, w_f in rels["fk"].items():
            base_map[("base_fk", k_f)] = w_f
        for k_c, w_c in rels["cols"].items():
            base_map[("base_col", k_c)] = w_c
        for pair, w_p in cur_filtered.items():
            if w_p > 0:
                j_node = ("join_filt", pair)
                trace_edges.append(("equijoin_filter", ("base_fk", pair[0]), j_node))
                trace_edges.append(("equijoin_filter", ("base_col", pair[1]), j_node))
                out_k = (pair[1][1], pair[0][1])
                if out_k in cur_distinct:
                    d_node = ("distinct_edge", out_k)
                    trace_edges.append(("proj_distinct", j_node, d_node))
                    if d_node not in derived_nodes:
                        derived_nodes.append(d_node)
        verify_derivation_lineage(base_map, trace_edges, derived_nodes)

    c_pass = fk_fn([100 + i for i in range(10)], [100 + i for i in range(9)], 20)
    require_ok(c_pass == Fraction(9, 10) and c_pass >= Fraction(9, 10), "FK_PASS_THRESHOLD", "9/10 FK containment failed")
    c_fail = fk_fn([100 + i for i in range(10)], [100 + i for i in range(8)], 20)
    require_ok(c_fail == Fraction(4, 5) and c_fail < Fraction(9, 10), "FK_FAIL_THRESHOLD", "4/5 FK rejection failed")
    dense_c = fk_fn([1, 2, 3], list(range(1, 51)), 100)
    require_ok(dense_c == ONE and fk_is_ambiguous("status_code", [1, 2, 3]), "FK_DENSE_TRAP", "dense surrogate-ID trap failed")

    return {
        "abelian_group_verified": True,
        "bilinear_join_verified": True,
        "distinct_nonlinearity_verified": True,
        "neg_weight_phantom_bug_verified": True,
        "delta_distinct_retraction_safe": True,
        "transactions_verified": tx_count,
        "final_distinct_edge_count": len(cur_distinct),
        "overflow_witness": ov_res,
        "negative_cycle_vs_dag": dag_res,
        "lineage_verified": True,
        "fk_pass_threshold_q": q_str(c_pass),
        "fk_fail_threshold_q": q_str(c_fail),
        "fk_dense_id_trap_caught": True,
    }


# ---------------------------------------------------------------------------
# Pillar 2: 0hq/mean CoC Differential Kernel & Exact Rational/Welford Merge
# ---------------------------------------------------------------------------

def exact_mean_q(xs: list[int]) -> Fraction:
    require_ok(len(xs) > 0, "MEAN_EMPTY_STREAM", "stream must be non-empty")
    return Fraction(sum(xs), len(xs))


def weighted_mean_q(n_a: int, mean_a: Fraction, n_b: int, mean_b: Fraction) -> Fraction:
    require_ok(n_a > 0 and n_b > 0, "WEIGHTED_MEAN_NONPOS_COUNT", "counts must be > 0")
    return q_div(n_a * mean_a + n_b * mean_b, Fraction(n_a + n_b, 1))


def scaled_var_int(xs: list[int]) -> int:
    n = len(xs)
    s = sum(xs)
    ss = sum(x * x for x in xs)
    return n * ss - s * s


def ieee754_bin64_round_int(val: int) -> int:
    if val == 0:
        return 0
    neg = val < 0
    a = -val if neg else val
    bl = a.bit_length()
    if bl <= 53:
        return -a if neg else a
    shift = bl - 53
    sig = a >> shift
    rem = a & ((1 << shift) - 1)
    half = 1 << (shift - 1)
    if rem > half or (rem == half and (sig & 1) == 1):
        sig = sig + 1
    out = sig << shift
    return -out if neg else out


def naive_scaled_var_bin64(xs: list[int]) -> int:
    n = len(xs)
    acc_f64 = 0
    s_f64 = 0
    for xv in xs:
        sq_f64 = ieee754_bin64_round_int(xv * xv)
        acc_f64 = ieee754_bin64_round_int(acc_f64 + sq_f64)
        s_f64 = ieee754_bin64_round_int(s_f64 + xv)
    s_sq_f64 = ieee754_bin64_round_int(s_f64 * s_f64)
    scaled_acc_f64 = ieee754_bin64_round_int(n * acc_f64)
    return ieee754_bin64_round_int(scaled_acc_f64 - s_sq_f64)


def add_checked_i64(a: int, b: int) -> int | None:
    s = a + b
    if s < -9223372036854775808 or s > 9223372036854775807:
        return None
    return s


def euclid_divmod_int(s: int, n: int) -> tuple[int, int]:
    require_ok(n > 0, "EUCLID_NONPOS_DEN", "divisor must be > 0")
    return s // n, s % n


def verify_carry_conservation(
    s1: int,
    n1: int,
    s2: int,
    n2: int,
    divmod_fn: Callable[[int, int], tuple[int, int]] = euclid_divmod_int,
) -> tuple[int, int, int, int]:
    q1, r1 = divmod_fn(s1, n1)
    q2, r2 = divmod_fn(s2, n2)
    require_ok(0 <= r1 < n1 and 0 <= r2 < n2, "CARRY_BAD_REMAINDER", "remainder out of [0, n)")
    require_ok((q1 * n1 + q2 * n2) + (r1 + r2) == s1 + s2, "TRUNC_DIV_CLAIMED_EXACT", "carry conservation failed")
    return q1, r1, q2, r2


class CoCInvalid(ValueError):
    pass


class CoCBudgetError(RuntimeError):
    pass


COC_PROP = ("Prop",)
COC_TYPE = ("Type",)


def coc_var(i: int) -> tuple[str, int]:
    return ("var", i)


def coc_app(f: Any, a: Any) -> tuple[str, Any, Any]:
    return ("app", f, a)


def coc_lam(a: Any, b: Any) -> tuple[str, Any, Any]:
    return ("lam", a, b)


def coc_pi(a: Any, b: Any) -> tuple[str, Any, Any]:
    return ("pi", a, b)


class CoCBudget:
    def __init__(self, steps: int = 2000000, depth: int = 160) -> None:
        self.remaining = steps
        self.depth = depth

    def tick(self, depth: int = 0) -> None:
        self.remaining = self.remaining - 1
        if self.remaining < 0 or depth > self.depth:
            raise CoCBudgetError("coc_budget_exceeded")


def coc_shift(t: Any, amount: int, cutoff: int = 0, budget: CoCBudget | None = None, depth: int = 0) -> Any:
    if budget is not None:
        budget.tick(depth)
    if amount == 0:
        return t
    tag = t[0]
    if tag == "var":
        idx = t[1]
        j = idx + amount if idx >= cutoff else idx
        if j < 0:
            raise CoCInvalid("coc_var_escaped_scope")
        return coc_var(j)
    if tag in ("Prop", "Type"):
        return t
    inc = 1 if tag in ("lam", "pi") else 0
    return (tag, coc_shift(t[1], amount, cutoff, budget, depth + 1), coc_shift(t[2], amount, cutoff + inc, budget, depth + 1))


def coc_subst(t: Any, value: Any, budget: CoCBudget, level: int = 0, depth: int = 0) -> Any:
    budget.tick(depth)
    tag = t[0]
    if tag == "var":
        idx = t[1]
        if idx == level:
            return coc_shift(value, level, 0, budget)
        return coc_var(idx - 1) if idx > level else t
    if tag in ("Prop", "Type"):
        return t
    inc = 1 if tag in ("lam", "pi") else 0
    return (tag, coc_subst(t[1], value, budget, level, depth + 1), coc_subst(t[2], value, budget, level + inc, depth + 1))


class CoCKernel:
    def __init__(self, budget: CoCBudget | None = None) -> None:
        self.budget = budget if budget is not None else CoCBudget()

    def whnf(self, t: Any, depth: int = 0) -> Any:
        while True:
            self.budget.tick(depth)
            if t[0] != "app":
                return t
            f = self.whnf(t[1], depth + 1)
            if f[0] != "lam":
                return coc_app(f, t[2])
            t = coc_subst(f[2], t[2], self.budget)

    def equal(self, a: Any, b: Any, depth: int = 0) -> bool:
        self.budget.tick(depth)
        if a == b:
            return True
        a = self.whnf(a, depth)
        b = self.whnf(b, depth)
        if a[0] != b[0]:
            return False
        if a[0] in ("Prop", "Type", "var"):
            return a == b
        return self.equal(a[1], b[1], depth + 1) and self.equal(a[2], b[2], depth + 1)

    def sort(self, t: Any, ctx: tuple[Any, ...] = (), depth: int = 0) -> Any:
        s = self.whnf(self.infer(t, ctx, depth + 1), depth + 1)
        if s != COC_PROP and s != COC_TYPE:
            raise CoCInvalid("coc_not_a_sort")
        return s

    def validate_context(self, ctx: tuple[Any, ...]) -> None:
        for i in range(len(ctx)):
            self.sort(ctx[i], ctx[:i])

    def infer(self, t: Any, ctx: tuple[Any, ...] = (), depth: int = 0) -> Any:
        self.budget.tick(depth)
        tag = t[0]
        if tag == "Prop":
            return COC_TYPE
        if tag == "Type":
            raise CoCInvalid("coc_type_has_no_type")
        if tag == "var":
            idx = t[1]
            if idx < 0 or idx >= len(ctx):
                raise CoCInvalid("coc_unbound_var")
            return coc_shift(ctx[-1 - idx], idx + 1, 0, self.budget)
        if tag == "pi":
            self.sort(t[1], ctx, depth + 1)
            return self.sort(t[2], ctx + (t[1],), depth + 1)
        if tag == "lam":
            self.sort(t[1], ctx, depth + 1)
            bt = self.infer(t[2], ctx + (t[1],), depth + 1)
            res = coc_pi(t[1], bt)
            self.sort(res, ctx, depth + 1)
            return res
        if tag == "app":
            ft = self.whnf(self.infer(t[1], ctx, depth + 1), depth + 1)
            if ft[0] != "pi":
                raise CoCInvalid("coc_non_function_app")
            at = self.infer(t[2], ctx, depth + 1)
            if not self.equal(at, ft[1], depth + 1):
                raise CoCInvalid("coc_arg_type_mismatch")
            return coc_subst(ft[2], t[2], self.budget)
        raise CoCInvalid("coc_unknown_term")

    def typecheck_claim(self, term: Any, claim: Any, ctx: tuple[Any, ...] = ()) -> Any:
        self.validate_context(ctx)
        if self.sort(claim, ctx) != COC_PROP:
            raise CoCInvalid("coc_claim_not_prop")
        inf = self.infer(term, ctx)
        if not self.equal(inf, claim):
            raise CoCInvalid("coc_proof_mismatch")
        return inf


def coc_build(source: str, initial_context: tuple[Any, ...] = (), max_depth: int = 160) -> dict[str, Any]:
    pairs: dict[int, int] = {}
    openings: list[int] = []
    for idx, ch in enumerate(source):
        if ch == "[":
            openings.append(idx)
        elif ch == "]" and openings:
            pairs[openings.pop()] = idx
    tape = list(initial_context)
    stack: list[Any] = []
    frames: list[tuple[list[Any], Any]] = []
    head = 0
    i = 0
    while i < len(source):
        ch = source[i]
        i = i + 1
        if ch == "+":
            stack.append(COC_PROP)
        elif ch == ">":
            head = head + 1
        elif ch == "<":
            head = head - 1
        elif ch == ".":
            if tape:
                stack.append(coc_var(len(tape) - 1 - (head % len(tape))))
        elif ch == "[":
            if not stack:
                i = pairs.get(i - 1, len(source) - 1) + 1
                continue
            if len(tape) >= max_depth:
                raise CoCBudgetError("coc_scope_depth")
            a = stack.pop()
            frames.append((stack, a))
            tape.append(a)
            stack = []
        elif ch == "]":
            if frames:
                body = stack[-1] if stack else coc_var(0)
                stack, a = frames.pop()
                tape.pop()
                stack.append(coc_lam(a, body))
        elif ch == "-":
            if stack and stack[-1][0] == "lam":
                stack[-1] = coc_pi(stack[-1][1], stack[-1][2])
        elif ch == ",":
            if len(stack) >= 2:
                arg = stack.pop()
                fn = stack.pop()
                stack.append(coc_app(fn, arg))
    return {
        "term": stack[-1] if stack else None,
        "context": tuple(tape),
        "open_scopes": len(frames),
        "head": head,
    }


def coc_verify_pair(claim_src: str, proof_src: str, steps: int = 2000000, depth: int = 160) -> tuple[str, str]:
    try:
        c = coc_build(claim_src, (), depth)
        if c["term"] is None:
            return "not_proved", "claim_empty"
        kernel = CoCKernel(CoCBudget(steps, depth))
        kernel.validate_context(c["context"])
        if kernel.sort(c["term"], c["context"]) != COC_PROP:
            return "not_proved", "claim_not_prop"
        p = coc_build(proof_src, c["context"], depth)
        if p["open_scopes"] != 0:
            return "not_proved", "proof_adds_axioms"
        if p["term"] is None:
            return "not_proved", "proof_empty"
        kernel.typecheck_claim(p["term"], c["term"], c["context"])
        return "proved", "ok"
    except CoCBudgetError as exc:
        return "inconclusive", str(exc)
    except CoCInvalid as exc:
        return "not_proved", str(exc)


def verify_coc_and_welford_pillar(
    min_cases: int = 220,
    verifier_fn: Callable[..., tuple[str, str]] = coc_verify_pair,
    mean_fn: Callable[[list[int]], Fraction] = exact_mean_q,
) -> dict[str, Any]:
    # Part A: Exact rational mean, variance decomposition, Chan parallel Welford, and binary64 cancellation
    streams = [
        ([10, 20], [30, 40, 50], [-5, 15, 25]),
        ([1, 2, 3, 4], [5], [-10, 10, 0]),
        ([100000000, 100000001], [100000002], [100000003, 100000004]),
        ([-7, -3, 11], [4, 8, 12, 16], [1]),
        ([7, 7, 7], [7, 7], [7]),
    ]
    for a, b, c in streams:
        ma = mean_fn(a)
        mb = mean_fn(b)
        mc = mean_fn(c)
        m_ab = weighted_mean_q(len(a), ma, len(b), mb)
        m_bc = weighted_mean_q(len(b), mb, len(c), mc)
        require_ok(m_ab == mean_fn(a + b), "MEAN_SPLIT", "mean split mismatch")
        m_abc_left = weighted_mean_q(len(a) + len(b), m_ab, len(c), mc)
        m_abc_right = weighted_mean_q(len(a), ma, len(b) + len(c), m_bc)
        m_abc_direct = mean_fn(a + b + c)
        require_ok(m_abc_left == m_abc_direct and m_abc_right == m_abc_direct, "MEAN_ASSOC", "mean assoc mismatch")

        xs = a + b + c
        shift_c = xs[0]
        n = len(xs)
        s = sum(xs)
        sv = scaled_var_int(xs)
        require_ok(sv >= 0, "VAR_NEG", "scaled variance must be nonnegative")
        sum_sq_shift = sum((x - shift_c) * (x - shift_c) for x in xs)
        require_ok(n * sum_sq_shift == sv + (s - n * shift_c) * (s - n * shift_c), "VAR_DECOMP", "shift decomp failed")
        require_ok(scaled_var_int([x - shift_c for x in xs]) == sv, "VAR_SHIFT_INV", "shift invariance failed")

        na, nb = len(a), len(b)
        sa, sb = sum(a), sum(b)
        va, vb, vab = scaled_var_int(a), scaled_var_int(b), scaled_var_int(a + b)
        lhs = na * nb * vab
        rhs = nb * (na + nb) * va + na * (na + nb) * vb + (nb * sa - na * sb) * (nb * sa - na * sb)
        require_ok(lhs == rhs, "WELFORD_CHAN", "Chan parallel Welford merge failed")

    base_k = 100000000
    f64_lim = 9007199254740992
    xs_cancel = [base_k, base_k + 1, base_k + 2]
    naive_diff_f64 = naive_scaled_var_bin64(xs_cancel)
    exact_sv = scaled_var_int(xs_cancel)
    require_ok(sum(x * x for x in xs_cancel) > f64_lim, "CANCEL_THRESHOLD", "unshifted sum of squares must exceed 2^53")
    require_ok(exact_sv == 6 and naive_diff_f64 != exact_sv, "CANCEL_F64_SEPARATION", "binary64 cancellation separation failed")
    shifted_sum_sq = sum((x - base_k) * (x - base_k) for x in xs_cancel)
    require_ok(shifted_sum_sq == 5 and shifted_sum_sq < f64_lim, "CANCEL_SHIFTED_SAFE", "shifted sum of squares failed")

    require_ok((3 // 2) + (3 // 2) != ((3 + 3) // 2), "TRUNC_DIV_WITNESS", "truncating div witness failed")
    verify_carry_conservation(3, 2, 3, 2)
    require_ok(add_checked_i64(9223372036854775807, 1) is None and add_checked_i64(100, 23) == 123, "CHECKED_I64", "checked i64 guard failed")

    # Part B: 220-case 0hq/mean CoC differential corpus
    upstream_examples = (
        ("identity", "+[.[.]-]-", "+[.[]]", "proved"),
        (
            "one-plus-one",
            "+[.[.[.[+]-[<.>>.,[>>.<.,]-]-]]]+[.[.]-[.[>.]-]-]-,+[.[>.]-[.[<.]-]-]-[+[.[>.]-[.[>.]-]-]-[+[.[>.]-[.[<.>>.,>.,<<.>.,>.,>.,,]]]]]+[.[>.]-[.[.>.,]]],+[.[>.]-[.[>.>.,]]],,+[.[.]-[.[<..>.,,]]],",
            "+[.[.]-[.[.]-]-]-[+]-[.+[>.[.]-[.[>..>.,,]]],[]]",
            "proved",
        ),
        (
            "two-plus-two",
            "+[.[.[.[+]-[<.>>.,[>>.<.,]-]-]]]+[.[.]-[.[>.]-]-]-,+[.[>.]-[.[<.]-]-]-[+[.[>.]-[.[>.]-]-]-[+[.[>.]-[.[<.>>.,>.,<<.>.,>.,>.,,]]]]]+[.[>.]-[.[..>.,,]]],+[.[>.]-[.[>..>.,,]]],,+[.[.]-[.[<....>.,,,,]]],",
            "+[.[.[+]-[<.<.,[]]]]+[.[.]-[.[<.]-]-]-,+[.[>.]-[.[....>.,,,,]]],",
            "proved",
        ),
        (
            "cantor",
            "+[.[.[+]-]-[+[<.[+[.]-]-]>.[+]-[+[<.[+]-[+[<<.[.>>.,[<<.]-]-[>.]-]-]]<.,.[+[>>.[+]-[<.[+]-[<.[+]-[+]-[>>.<<.,[>.<.,]-]-]]]<.,>.>>.,,<.,],]-,]-]-",
            "+[.[.[+]-]-[.[+]-[+[<.[+]-[+[<<.[.>>.,[<<.]-]-[>.]-]-]]<.,.[+[>>.[+]-[<.[+]-[<.[+]-[+]-[>>.<<.,[>.<.,]-]-]]]<.,>.>>.,,<.,],]-[>.>.[+[<.[+[.]-]-]>>.>>.,.,,],+[.]-,.[+[>.[+]-[.[+]-[.[+]-[+]-[>>>.<<.,[>>.<.,]-]-]]]>>.,>.>>.,,>.[+[<.[+[>>>>.]-]-]>.<<.,.,,],[+[>>>.[+[<<.]-]-]>.>>.,.,,[<.<.>>.[+]-[>>.<<<.,[.>>.,.,]-],.>>.,.,[],>>.,,]<<.>>.,.,[<.>>.[+]-[<<.>>.,.,[<<.<<<.,]-],.>>.,.,[],>>.,.,],]],]]]",
            "proved",
        ),
        ("assumption", "+[.[.", ">.", "proved"),
        ("false-assumption", "+[.]-[+[>.]-", ".", "proved"),
    )
    cases = list(upstream_examples)
    for k in range(2, 27):
        sel = (k * 3) % k
        c_src = "+[" + ".[" * k + "." + "]-" * (k + 1)
        p_src = "+[" + ".[" * k + ">" * (1 + sel) + "." + "]" * (k + 1)
        cases.append((f"valid_proj_k{k}_s{sel}", c_src, p_src, "proved"))
    for k in range(1, 26):
        c_src = "+[" + ".[.]-[" * k + ".[" + "." + "]-" * (k + 2)
        p_src = "+[" + ".[.]-[" * k + ".[" + ">." * (k + 1) + "," * k + "]" * (k + 2)
        cases.append((f"valid_comp_k{k}", c_src, p_src, "proved"))
    for k in range(1, 51):
        d = k + 2
        c_src = "+[" + ".[" * d + "." + "]-" * (d + 1)
        p_src = "+[" + ".[" * d + ">" * (1 + (k % 3)) + "." + "[" * (1 + (k % 3)) + "+" * (1 + (k % 4)) + "."
        cases.append((f"adv_open_scope_{k}", c_src, p_src, "not_proved"))
    for k in range(64):
        m = 1 + (k // 4)
        rem = k % 4
        if rem == 0:
            c_src = "+[" + ".[.]-[" * m + ".[" + "." + "]-" * (m + 2)
            cases.append((f"adv_empty_proof_{k}", c_src, "", "not_proved"))
        elif rem == 1:
            c_src = "+[" + ".[" * m + "+[" + ">" * (m + 1) + "." + "]-" * (m + 2)
            p_src = "+[" + ".[" * m + "+[" + ">." + "]" * (m + 2)
            cases.append((f"adv_proof_mismatch_{k}", c_src, p_src, "not_proved"))
        elif rem == 2:
            c_src = "+[" * m + "+" + "]-" * m
            p_src = "+[" * m + "+" + "]" * m
            cases.append((f"adv_claim_is_type_{k}", c_src, p_src, "not_proved"))
        else:
            c_src = "+[" + ".[.]-[" * m + ".[" + "." + "]-" * (m + 2)
            p_src = "+[" + ".[.]-[" * m + ".[" + ">." + "." + "," + "]" * (m + 2)
            cases.append((f"adv_arg_mismatch_{k}", c_src, p_src, "not_proved"))
    for k in range(1, 51):
        c_src = "+[+[" + ".[" * k + ">.[" + "<." + "]-" * (k + 3)
        p_src = "+[+[" + ".[" * k + ">.[" + ">." + "]" * (k + 3)
        cases.append((f"adv_deep_proof_{k}", c_src, p_src, "proved"))

    require_ok(len(cases) >= min_cases, "COC_CORPUS_TOO_SMALL", "CoC corpus below minimum size")
    proved_cnt = 0
    rejected_cnt = 0
    inconclusive_cnt = 0
    built_ast_pairs: set[Any] = set()
    proved_ast_pairs: set[Any] = set()
    for name, c_src, p_src, exp_status in cases:
        c_built = coc_build(c_src, (), 160)
        p_built = coc_build(p_src, c_built["context"], 160)
        ast_pair = (c_built["term"], p_built["term"])
        built_ast_pairs.add(ast_pair)
        status, reason = verifier_fn(c_src, p_src, steps=2000000, depth=160)
        require_ok(status == exp_status, "COC_STATUS_MISMATCH", f"case {name}: got {status} ({reason}) != {exp_status}")
        if status == "proved":
            proved_cnt = proved_cnt + 1
            proved_ast_pairs.add(ast_pair)
        elif status == "not_proved":
            rejected_cnt = rejected_cnt + 1
        else:
            inconclusive_cnt = inconclusive_cnt + 1

    require_ok(len(built_ast_pairs) >= min_cases, "COC_UNIQUE_ASTS", "insufficient unique AST pairs")
    require_ok(len(proved_ast_pairs) >= len(upstream_examples) + 40, "COC_UNIQUE_PROVED", "insufficient unique proved ASTs")

    kernel = CoCKernel()
    type_in_type_rejected = False
    try:
        kernel.infer(COC_TYPE)
    except CoCInvalid as exc:
        type_in_type_rejected = (str(exc) == "coc_type_has_no_type")
    require_ok(type_in_type_rejected, "COC_TYPE_IN_TYPE", "Type : Type must be rejected")
    sample_t = coc_lam(COC_PROP, coc_app(coc_var(0), coc_var(1)))
    shifted_t = coc_shift(sample_t, 1, 0)
    expected_shifted = coc_lam(COC_PROP, coc_app(coc_var(0), coc_var(2)))
    require_ok(shifted_t == expected_shifted, "COC_SHIFT_UNDER_BINDER", "de Bruijn shift-by-1 under a binder failed")
    require_ok(coc_shift(shifted_t, -1, 0) == sample_t, "COC_SHIFT_ROUNDTRIP", "de Bruijn shift round-trip failed")
    substituted_t = coc_subst(shifted_t, coc_var(0), CoCBudget())
    require_ok(
        substituted_t == coc_lam(COC_PROP, coc_app(coc_var(0), coc_var(1))),
        "COC_SUBST_UNDER_BINDER",
        "de Bruijn substitution under a binder failed",
    )

    return {
        "streams_checked": len(streams),
        "cancellation_naive_bin64": naive_diff_f64,
        "cancellation_exact_scaled_var": exact_sv,
        "cancellation_shifted_sum_sq": shifted_sum_sq,
        "coc_total_cases": len(cases),
        "coc_proved": proved_cnt,
        "coc_not_proved": rejected_cnt,
        "coc_inconclusive": inconclusive_cnt,
        "coc_unique_ast_pairs": len(built_ast_pairs),
        "coc_unique_proved_ast_pairs": len(proved_ast_pairs),
        "type_in_type_rejected": True,
        "debruijn_shift_roundtrip_ok": True,
    }


# ---------------------------------------------------------------------------
# Pillar 3: -4/3 TB-SDA Shared-Basis Cutoff Counterterm Audit
# ---------------------------------------------------------------------------

def verify_tbsda_cutoff_counterterm(counterterm_q: Fraction | None = None, max_j: int = 16) -> dict[str, Any]:
    require_ok(is_strict_int(max_j) and max_j >= 1, "TBSDA_BAD_MAX_J", "max_j must be positive int")
    ct = q_new(-4, 3) if counterterm_q is None else counterterm_q
    require_ok(isinstance(ct, Fraction), "TBSDA_BAD_CT", "counterterm must be Fraction")

    h2 = q_new(30, 1)
    h4 = q_new(-107, 10)
    g2 = q_new(1, 5)
    bare_o4 = h4 + q_new(4, 3) * h2
    renorm_o4 = bare_o4 + ct * h2
    kern_prod = (ONE + q_new(4, 3) * g2) * (ONE + ct * g2)

    s = ZERO
    for j in range(1, max_j + 1):
        s = s + q_new(4, 3 * j * (j + 1))
        require_ok(s == q_new(4 * j, 3 * (j + 1)), "TBSDA_TELESCOPING", f"telescoping failed at j={j}")
        require_ok((s + ct) == q_new(-4, 3 * (j + 1)), "TBSDA_RESIDUAL", f"O(1/J) residual failed at j={j}")
        require_ok(s >= q_new(2, 3), "TBSDA_OMISSION_FLOOR", f"omission floor < 2/3 at j={j}")

    require_ok(renorm_o4 == h4, "TBSDA_ADDITIVE_CANCEL", "additive -4/3 cancellation failed")
    require_ok(kern_prod == ONE - q_new(16, 9) * g2 * g2, "TBSDA_MULT_KERNEL", "multiplicative kernel cancellation failed")

    return {
        "max_j": max_j,
        "counterterm_q": q_str(ct),
        "final_uv_sum_q": q_str(s),
        "final_residual_q": q_str(s + ct),
        "omission_floor_q": "2/3",
        "additive_cancel_verified": True,
        "multiplicative_kernel_verified": True,
    }


# ---------------------------------------------------------------------------
# Pillar 4: Exact LDLT SPD Guard, BF16 Residual Stagnation & GF(2^61-1) Freivalds
# ---------------------------------------------------------------------------

def dot_q(u: list[Fraction], v: list[Fraction]) -> Fraction:
    require_ok(len(u) == len(v), "VEC_LEN", "vector length mismatch")
    acc = ZERO
    for a, b in zip(u, v):
        acc = acc + a * b
    return acc


def norm_sq_q(v: list[Fraction]) -> Fraction:
    return dot_q(v, v)


def vec_add_q(u: list[Fraction], v: list[Fraction]) -> list[Fraction]:
    return [a + b for a, b in zip(u, v)]


def vec_sub_q(u: list[Fraction], v: list[Fraction]) -> list[Fraction]:
    return [a - b for a, b in zip(u, v)]


def vec_scale_q(c: Fraction, v: list[Fraction]) -> list[Fraction]:
    return [c * a for a in v]


def mat_vec_q(a_mat: list[list[Fraction]], x: list[Fraction]) -> list[Fraction]:
    return [dot_q(row, x) for row in a_mat]


def ldlt_spd_guard(a_mat: list[list[Fraction]]) -> bool:
    n = len(a_mat)
    if n == 0:
        return False
    for row in a_mat:
        if len(row) != n:
            return False
    for i in range(n):
        for j in range(n):
            if a_mat[i][j] != a_mat[j][i]:
                return False
    l_mat = [[ONE if i == j else ZERO for j in range(n)] for i in range(n)]
    d_vec = [ZERO] * n
    for j in range(n):
        s = a_mat[j][j]
        for k in range(j):
            if l_mat[j][k] != ZERO:
                s = s - l_mat[j][k] * l_mat[j][k] * d_vec[k]
        if s <= ZERO:
            return False
        d_vec[j] = s
        for i in range(j + 1, n):
            t = a_mat[i][j]
            for k in range(j):
                if l_mat[i][k] != ZERO and l_mat[j][k] != ZERO:
                    t = t - l_mat[i][k] * l_mat[j][k] * d_vec[k]
            l_mat[i][j] = t * Fraction(d_vec[j].denominator, d_vec[j].numerator)
    return True


def bf16_round_q(val: Fraction) -> Fraction:
    if val == ZERO:
        return ZERO
    neg = val < ZERO
    mag = -val if neg else val
    e = 0
    while mag >= TWO:
        mag = mag * Fraction(1, 2)
        e = e + 1
    while mag < ONE and e > -126:
        mag = mag * TWO
        e = e - 1
    scaled = mag * 128
    q_int = scaled.numerator // scaled.denominator
    rem = scaled.numerator - q_int * scaled.denominator
    twice_rem = rem * 2
    if twice_rem > scaled.denominator or (twice_rem == scaled.denominator and (q_int % 2 == 1)):
        q_int = q_int + 1
    if q_int >= 256:
        q_int = 128
        e = e + 1
    res = Fraction(q_int, 128)
    if e >= 0:
        res = res * int_pow(2, e)
    else:
        res = Fraction(res.numerator, res.denominator * int_pow(2, -e))
    return -res if neg else res


def bf16_dot_q(u: list[Fraction], v: list[Fraction]) -> Fraction:
    acc = ZERO
    for a, b in zip(u, v):
        acc = bf16_round_q(acc + bf16_round_q(bf16_round_q(a) * bf16_round_q(b)))
    return acc


def cg_solve_exact(a_mat: list[list[Fraction]], q_vec: list[Fraction], max_steps: int) -> dict[str, Any]:
    require_ok(ldlt_spd_guard(a_mat), "CG_NOT_SPD", "matrix must be symmetric SPD")
    n = len(q_vec)
    x = [ZERO] * n
    r = list(q_vec)
    p = list(r)
    steps = 0
    for _ in range(max_steps):
        rr = norm_sq_q(r)
        if rr == ZERO:
            break
        ap = mat_vec_q(a_mat, p)
        pap = dot_q(p, ap)
        require_ok(pap > ZERO, "CG_NONPOS_CURV", "non-positive A-norm in CG")
        alpha = q_div(rr, pap)
        x = vec_add_q(x, vec_scale_q(alpha, p))
        r_new = vec_sub_q(r, vec_scale_q(alpha, ap))
        steps = steps + 1
        rr_new = norm_sq_q(r_new)
        if rr_new == ZERO:
            r = r_new
            break
        beta = q_div(rr_new, rr)
        p = vec_add_q(r_new, vec_scale_q(beta, p))
        r = r_new
    return {"x": x, "steps": steps, "r_final_sq": norm_sq_q(r)}


def bf16_cg_trace(a_mat: list[list[Fraction]], q_vec: list[Fraction], steps: int) -> dict[str, Any]:
    n = len(q_vec)
    x = [ZERO] * n
    r = [bf16_round_q(v) for v in q_vec]
    p = list(r)
    ab = [[bf16_round_q(v) for v in row] for row in a_mat]
    for _ in range(steps):
        rr = bf16_dot_q(r, r)
        if rr == ZERO:
            break
        ap = [bf16_dot_q(row, p) for row in ab]
        pap = bf16_dot_q(p, ap)
        if pap == ZERO:
            break
        alpha = bf16_round_q(q_div(rr, pap))
        x = [bf16_round_q(xi + bf16_round_q(alpha * pi)) for xi, pi in zip(x, p)]
        r_new = [bf16_round_q(ri - bf16_round_q(alpha * api)) for ri, api in zip(r, ap)]
        rr_new = bf16_dot_q(r_new, r_new)
        beta = bf16_round_q(q_div(rr_new, rr))
        p = [bf16_round_q(rn + bf16_round_q(beta * pi)) for rn, pi in zip(r_new, p)]
        r = r_new
    true_res = vec_sub_q(q_vec, mat_vec_q(a_mat, x))
    return {"x": x, "reported_r_sq": norm_sq_q(r), "true_r_sq": norm_sq_q(true_res)}


def freivalds_detect_mod(row: list[int], v: list[int], p_mod: int) -> bool:
    require_ok(len(row) == len(v) and p_mod > 1, "FREIVALDS_ARGS", "invalid Freivalds inputs")
    s = 0
    for a, b in zip(row, v):
        s = s + a * b
    return (s % p_mod) != 0


def verify_ldlt_bf16_freivalds_pillar(
    ldlt_fn: Callable[[list[list[Fraction]]], bool] = ldlt_spd_guard,
    bf16_fn: Callable[[Fraction], Fraction] = bf16_round_q,
    freivalds_fn: Callable[[list[int], list[int], int], bool] = freivalds_detect_mod,
) -> dict[str, Any]:
    h_exact = [[q_new(1027, 8), q_new(515, 256)], [q_new(515, 256), q_new(65, 2048)]]
    require_ok(ldlt_fn(h_exact), "LDLT_EXACT_SPD", "H_exact must pass LDLT SPD guard")
    det_exact = h_exact[0][0] * h_exact[1][1] - h_exact[0][1] * h_exact[1][0]
    h_bf16 = [[bf16_fn(x) for x in row] for row in h_exact]
    require_ok(not ldlt_fn(h_bf16), "LDLT_BF16_BREAK", "BF16-rounded H must fail LDLT SPD guard")
    det_bf16 = h_bf16[0][0] * h_bf16[1][1] - h_bf16[0][1] * h_bf16[1][0]
    require_ok(det_exact == q_new(1795, 65536) and det_bf16 == q_new(-1, 4096), "LDLT_DET_WITNESS", "BF16 det witness mismatch")

    bf16_swamp = bf16_fn(bf16_fn(q_new(64, 1) + q_new(1, 4)) + q_new(1, 4))
    require_ok(bf16_swamp == q_new(64, 1), "BF16_SWAMP", "BF16 associative swamping witness mismatch")

    h_sing = [[ONE, TWO], [TWO, q_new(4, 1)]]
    require_ok(not ldlt_fn(h_sing), "LDLT_SINGULAR", "singular Gram must fail LDLT")
    h_reg = [[h_sing[i][j] + (q_new(1, 4) if i == j else ZERO) for j in range(2)] for i in range(2)]
    require_ok(ldlt_fn(h_reg), "LDLT_REGULARIZED", "regularized Gram must pass LDLT")

    a2 = [[q_new(257, 4), q_new(48, 1)], [q_new(48, 1), q_new(145, 4)]]
    q2 = [ONE, -ONE]
    cg2_exact = cg_solve_exact(a2, q2, max_steps=2)
    cg2_bf16 = bf16_cg_trace(a2, q2, 10)
    require_ok(cg2_exact["r_final_sq"] == ZERO, "CG2_EXACT", "exact CG on A2 must reach 0 residual in 2 steps")
    require_ok(cg2_bf16["reported_r_sq"] < q_new(1, 100), "BF16_CG_REPORTED", "BF16 reported residual must appear tiny")
    require_ok(cg2_bf16["true_r_sq"] > q_new(3, 1) * norm_sq_q(q2), "BF16_CG_STAGNATION", "BF16 true residual must stagnate > 3x")

    mersenne_p = int_pow(2, 61) - 1
    clean_row = [0, 0, 0, 0]
    corrupted_row = [0, 1, 0, 0]
    probe_v = [3, 5, 7, 11]
    require_ok(not freivalds_fn(clean_row, probe_v, mersenne_p), "FREIVALDS_FALSE_POS", "clean row triggered Freivalds")
    require_ok(freivalds_fn(corrupted_row, probe_v, mersenne_p), "FREIVALDS_MISSED", "corrupted row missed by Freivalds")

    return {
        "h_exact_det_q": q_str(det_exact),
        "h_bf16_det_q": q_str(det_bf16),
        "bf16_swamping_q": q_str(bf16_swamp),
        "singular_rejected_and_reg_spd": True,
        "a2_exact_cg_steps": cg2_exact["steps"],
        "a2_exact_r_final_sq_q": q_str(cg2_exact["r_final_sq"]),
        "a2_bf16_reported_r_sq_q": q_str(cg2_bf16["reported_r_sq"]),
        "a2_bf16_true_r_sq_q": q_str(cg2_bf16["true_r_sq"]),
        "freivalds_gf2p61_clean_and_flip_verified": True,
    }


# ---------------------------------------------------------------------------
# 20 Must-Fail Adversarial R5 Controls
# ---------------------------------------------------------------------------

def verify_r5_control(name: str, expected_code: str, fn: Callable[[], Any]) -> dict[str, Any]:
    try:
        fn()
    except AuditVerificationError as exc:
        require_ok(exc.code == expected_code, "R5_WRONG_CODE", f"R5 {name}: expected {expected_code}, got {exc.code}")
        return {"name": name, "expected_code": expected_code, "killed": True}
    raise AuditVerificationError("R5_SURVIVED", f"R5 control {name} did NOT fail")


def run_r5_must_fail_suite() -> dict[str, Any]:
    a = {"k1": 2, "k2": -1}
    b = {"k1": -2, "k2": 4}
    c = {"k2": -3}
    controls: list[tuple[str, str, Callable[[], Any]]] = [
        ("r5_zset_non_int_weight", "ZSET_NON_INT_WEIGHT", lambda: zset_canon({"k": True})),  # type: ignore[dict-item]
        ("r5_zset_broken_retraction", "ZSET_NEG_CANCEL", lambda: verify_zset_abelian_group(a, b, c, neg_fn=lambda x: dict(x))),
        ("r5_zset_naive_delta_distinct_phantom", "ZSET_DELTA_DISTINCT", lambda: verify_zset_and_fk_pillar(tx_count=5, delta_distinct_fn=lambda r, dr: naive_distinct_neg_bug(dr))),
        ("r5_zset_i64_overflow_ignored", "I64_OVERFLOW_DETECTED", lambda: verify_i64_overflow_vs_unbounded(9223372036854775807, 1, require_separation=False)),
        ("r5_zset_dag_cycle_admitted", "DAG_CYCLE_FORBIDDEN", lambda: verify_negative_cycle_vs_stratified_dag([[False, True], [True, False]], [[0, 1], [1, 0]], [1, 0], 4)),
        ("r5_zset_lineage_cycle", "LINEAGE_CYCLE", lambda: verify_derivation_lineage({"b": 1}, [("op", "x", "y"), ("op", "y", "x")], ["x"])),
        ("r5_zset_lineage_orphan", "LINEAGE_MISSING_ANCESTOR", lambda: verify_derivation_lineage({"b": 0}, [("op", "b", "d")], ["d"])),
        ("r5_fk_nonpos_limit", "FK_LIMIT_NONPOS", lambda: fk_containment_q([100], [100], 0)),
        ("r5_fk_threshold_cheat", "FK_FAIL_THRESHOLD", lambda: verify_zset_and_fk_pillar(tx_count=5, fk_fn=lambda fk, pk, lim: Fraction(9, 10) if len(pk) == 9 else ONE)),
        ("r5_coc_open_scope_axiom_smuggle", "COC_STATUS_MISMATCH", lambda: verify_coc_and_welford_pillar(verifier_fn=lambda c_s, p_s, steps=2000000, depth=160: ("proved", "forced"))),
        ("r5_mean_truncating_div_claimed_exact", "TRUNC_DIV_CLAIMED_EXACT", lambda: verify_carry_conservation(3, 2, 3, 2, divmod_fn=lambda s, n: (s // n, 0))),
        ("r5_mean_empty_stream", "MEAN_EMPTY_STREAM", lambda: exact_mean_q([])),
        ("r5_tbsda_omit_four_thirds_counterterm", "TBSDA_RESIDUAL", lambda: verify_tbsda_cutoff_counterterm(counterterm_q=ZERO)),
        ("r5_tbsda_wrong_counterterm_coeff", "TBSDA_RESIDUAL", lambda: verify_tbsda_cutoff_counterterm(counterterm_q=q_new(-1, 3))),
        ("r5_tbsda_bad_max_j", "TBSDA_BAD_MAX_J", lambda: verify_tbsda_cutoff_counterterm(max_j=0)),
        ("r5_ldlt_admits_bf16_indefinite", "LDLT_BF16_BREAK", lambda: verify_ldlt_bf16_freivalds_pillar(ldlt_fn=lambda _: True)),
        ("r5_cg_rejects_singular", "CG_NOT_SPD", lambda: cg_solve_exact([[ONE, TWO], [TWO, q_new(4, 1)]], [ONE, ONE], 2)),
        ("r5_freivalds_misses_bitflip", "FREIVALDS_MISSED", lambda: verify_ldlt_bf16_freivalds_pillar(freivalds_fn=lambda *_: False)),
        ("r5_json_duplicate_key_rejected", "JSON_DUP_KEY", lambda: loads_strict_json('{"a": 1, "a": 2}')),
        ("r5_ast_float_and_assert_rejected", "AST_HYGIENE_FAIL", lambda: scan_python_ast_hygiene(Path("bad.py"), source_override="x = 1.5\nassert True\n")),
    ]
    results = [verify_r5_control(name, code, fn) for name, code, fn in controls]
    require_ok(len(results) == EXPECTED_R5_CONTROLS, "R5_COUNT", "unexpected R5 control count")
    return {"expected": EXPECTED_R5_CONTROLS, "killed": len(results), "controls": results}


# ---------------------------------------------------------------------------
# Certificate Assembly, Report Rendering & Parity Check
# ---------------------------------------------------------------------------

def build_certificate_payload() -> dict[str, Any]:
    ast_hygiene = scan_python_ast_hygiene(Path(__file__).resolve())
    p1 = verify_zset_and_fk_pillar()
    p2 = verify_coc_and_welford_pillar()
    p3 = verify_tbsda_cutoff_counterterm()
    p4 = verify_ldlt_bf16_freivalds_pillar()
    r5 = run_r5_must_fail_suite()

    gates = {
        "gate1_zset_delta_distinct_lineage_fk": (
            p1["transactions_verified"] == 120
            and p1["delta_distinct_retraction_safe"]
            and p1["fk_dense_id_trap_caught"]
        ),
        "gate2_coc_220_cases_and_welford_merge": (
            p2["coc_total_cases"] == 220
            and p2["coc_proved"] == 106
            and p2["coc_not_proved"] == 114
            and p2["coc_inconclusive"] == 0
            and p2["type_in_type_rejected"]
        ),
        "gate3_tbsda_four_thirds_counterterm": (
            p3["counterterm_q"] == "-4/3"
            and p3["final_residual_q"] == "-4/51"
            and p3["additive_cancel_verified"]
        ),
        "gate4_ldlt_bf16_freivalds_and_r5_hygiene": (
            p4["h_exact_det_q"] == "1795/65536"
            and p4["h_bf16_det_q"] == "-1/4096"
            and p4["freivalds_gf2p61_clean_and_flip_verified"]
            and r5["killed"] == EXPECTED_R5_CONTROLS
            and all(v == 0 for v in ast_hygiene.values())
        ),
    }

    payload_no_hash: dict[str, Any] = {
        "schema": SCHEMA_CERT,
        "study_id": STUDY_ID,
        "execution_mode": EXECUTION_MODE,
        "oracle_class": ORACLE_CLASS,
        "overall_pass": all(gates.values()),
        "gates": gates,
        "ast_hygiene": ast_hygiene,
        "pillar1_zset_and_fk": p1,
        "pillar2_coc_and_welford": p2,
        "pillar3_tbsda_counterterm": p3,
        "pillar4_ldlt_bf16_freivalds": p4,
        "r5_adversarial_suite": r5,
    }
    payload_sha = sha256_bytes(canonical_json(payload_no_hash).encode("utf-8"))
    return {**payload_no_hash, "payload_sha256": payload_sha}


def render_report(cert: dict[str, Any]) -> str:
    p1 = cert["pillar1_zset_and_fk"]
    p2 = cert["pillar2_coc_and_welford"]
    p3 = cert["pillar3_tbsda_counterterm"]
    p4 = cert["pillar4_ldlt_bf16_freivalds"]
    r5 = cert["r5_adversarial_suite"]
    ast_h = cert["ast_hygiene"]
    lines = [
        "# Exact Verification Gates Report: Incremental Z-Sets, CoC Differential Kernel, -4/3 TB-SDA Counterterm & LDLT/BF16/Freivalds",
        "",
        f"- **Study ID:** `{cert['study_id']}`",
        f"- **Oracle Class / Mode:** `{cert['oracle_class']}` (`{cert['execution_mode']}`)",
        f"- **Overall Pass:** `{cert['overall_pass']}` (`R5 killed: {r5['killed']}/{r5['expected']}`)",
        f"- **Payload SHA-256:** `{cert['payload_sha256']}`",
        "",
        "## Gate Scorecard",
        "| Gate | Status |",
        "| :--- | :--- |",
    ]
    for k in sorted(cert["gates"].keys()):
        lines.append(f"| `{k}` | `{cert['gates'][k]}` |")
    lines.extend([
        "",
        "## Pillar 1 — Incremental Z-Set Algebra, Lineage & FK Containment",
        f"- Abelian group, bilinear equijoin, linear filter/projection, `distinct` nonlinearity, naive `-1 -> +1` phantom witness, and exact `delta_distinct` retraction safety verified across `{p1['transactions_verified']}` incremental=batch transactions (`final_distinct_edge_count={p1['final_distinct_edge_count']}`, acyclic lineage verified).",
        f"- Signed `i64` wrap witness `{p1['overflow_witness']['wrapped_i64']}` separated from exact `{p1['overflow_witness']['exact_unbounded']}`; negative-cycle oscillation `{p1['negative_cycle_vs_dag']['neg_cycle']}` separated from stratified DAG convergence `{p1['negative_cycle_vs_dag']['dag_fixed_point']}`.",
        f"- Foreign-key containment gate verified (`>= 9/10` pass `{p1['fk_pass_threshold_q']}` vs reject `{p1['fk_fail_threshold_q']}` + dense `1..N` surrogate-ID ambiguity trap caught).",
        "",
        "## Pillar 2 — `0hq/mean` CoC Differential Kernel & Exact Welford Merge",
        f"- Clean-room 8-op CoC kernel verified `{p2['coc_total_cases']}` distinct AST pairs (`proved={p2['coc_proved']}`, `not_proved={p2['coc_not_proved']}`, `inconclusive={p2['coc_inconclusive']}`, `unique_ast_pairs={p2['coc_unique_ast_pairs']}`, `unique_proved_ast_pairs={p2['coc_unique_proved_ast_pairs']}`), rejecting `Type : Type` and open-scope axiom smuggling.",
        f"- Exact `Q` weighted-mean associativity, shift-invariant variance decomposition, Chan parallel Welford merge, Euclidean carry conservation, and 53-bit IEEE-754 binary64 catastrophic cancellation separation (`exact={p2['cancellation_exact_scaled_var']}`, `shifted_sum_sq={p2['cancellation_shifted_sum_sq']}`, `naive_bin64={p2['cancellation_naive_bin64']}`) verified across `{p2['streams_checked']}` multi-partition streams.",
        "",
        "## Pillar 3 — `-4/3` `TB-SDA` Shared-Basis Cutoff Counterterm Audit",
        f"- Exact additive and multiplicative kernel cancellation for `{p3['counterterm_q']}` verified through `J = {p3['max_j']}` (`uv_sum={p3['final_uv_sum_q']}`, `residual={p3['final_residual_q']}`), contrasting against the universal `>= {p3['omission_floor_q']}` omission obstruction.",
        "",
        "## Pillar 4 — Exact `LDLT` SPD Guard, `BF16` Residual Stagnation & `GF(2^61-1)` Freivalds",
        f"- Exact `LDLT` SPD guard separates `H_exact` (`det={p4['h_exact_det_q']}`) from IEEE-754 RNE `BF16`-rounded indefinite `H_bf16` (`det={p4['h_bf16_det_q']}`), catches `BF16` swamping (`{p4['bf16_swamping_q']}`), and verifies singular-vs-regularized Gram separation.",
        f"- `A_2` exact CG terminates in `{p4['a2_exact_cg_steps']}` steps (`r_final_sq={p4['a2_exact_r_final_sq_q']}`) vs 10-step `BF16` CG silent stagnation (`reported={p4['a2_bf16_reported_r_sq_q']}` vs `true={p4['a2_bf16_true_r_sq_q']}`); `GF(2^61 - 1)` Freivalds verifies clean pass and single-entry bit-flip detection.",
        "",
        "## AST Hygiene",
        f"- `float={ast_h['float_nodes']}`, `div={ast_h['div_nodes']}`, `pow={ast_h['pow_nodes']}`, `assert={ast_h['assert_nodes']}`, `banned_imports={ast_h['banned_imports']}`, `host_path_leaks={ast_h['host_path_leaks']}`.",
    ])
    return "\n".join(lines) + "\n"


def write_outputs(study_dir: Path) -> dict[str, Any]:
    cert = build_certificate_payload()
    study_dir.joinpath(CERT_FILENAME).write_text(canonical_json(cert), encoding="utf-8")
    study_dir.joinpath(REPORT_FILENAME).write_text(render_report(cert), encoding="utf-8")
    return cert


def check_outputs(study_dir: Path) -> dict[str, Any]:
    cert_path = study_dir.joinpath(CERT_FILENAME)
    report_path = study_dir.joinpath(REPORT_FILENAME)
    require_ok(cert_path.is_file(), "MISSING_CERT", f"{CERT_FILENAME} missing")
    require_ok(report_path.is_file(), "MISSING_REPORT", f"{REPORT_FILENAME} missing")
    expected = build_certificate_payload()
    actual = loads_strict_json(cert_path.read_text(encoding="utf-8"))
    require_ok(
        strict_eq(actual, expected) and canonical_json(actual) == canonical_json(expected),
        "CERTIFICATE_PARITY",
        f"{CERT_FILENAME} disagrees with recomputed certificate",
    )
    require_ok(report_path.read_text(encoding="utf-8") == render_report(expected), "REPORT_PARITY", f"{REPORT_FILENAME} mismatch")
    return expected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Exact Z-set, CoC, -4/3 TB-SDA & LDLT/BF16/Freivalds verification gates")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Verify all pillars, R5 controls, and disk artifact parity (default)")
    mode.add_argument("--write", action="store_true", help="Write canonical certificate JSON and REPORT.md")
    parser.add_argument("--json", action="store_true", help="Emit canonical certificate JSON on stdout")
    args = parser.parse_args(argv)

    study_dir = Path(__file__).resolve().parent
    cert = write_outputs(study_dir) if args.write else check_outputs(study_dir)
    if args.json or not args.write:
        sys.stdout.write(canonical_json(cert))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
