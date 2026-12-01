"""Independent pure-int / Fraction PSD & RAMSEY_DUAL_V1 certificate verifier.

Zero floating-point arithmetic, zero ast.Div, zero bare asserts.
Every validation failure raises CertError(code, detail) fail-closed.
"""
from __future__ import annotations

from fractions import Fraction
import re

_RE_INT = re.compile(r"0|-?[1-9][0-9]*")
_RE_NAT = re.compile(r"0|[1-9][0-9]*")
_MAX_INT_DIGITS = 4096
MAX_TOKEN_LEN = 4096
MAX_IDENTIFIER_LEN = 256
MAX_CHOLESKY_BITS = 1024
_SAFE_INT_BITS = 3320  # ~1000 decimal digits; safely below the 4300-digit int-to-str limit


def _format_int_safe(val: int) -> str:
    if val.bit_length() > _SAFE_INT_BITS:
        sign = "-" if val < 0 else ""
        return sign + "<int bits=" + str(val.bit_length()) + ">"
    return str(val)


def _format_fraction_safe(val: Fraction) -> str:
    if val.numerator.bit_length() > _SAFE_INT_BITS or val.denominator.bit_length() > _SAFE_INT_BITS:
        return (
            "<frac num_bits=" + str(val.numerator.bit_length())
            + " den_bits=" + str(val.denominator.bit_length())
            + " negative=" + str(val < 0) + ">"
        )
    return str(val.numerator) + "/" + str(val.denominator)


class CertError(Exception):
    """Fail-closed certificate verification error with stable semantic code."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(code + ": " + detail)
        self.code = code
        self.detail = detail


def require_int(val: object, label: str) -> int:
    """Require an exact Python int (rejecting bool, float, Fraction, str)."""
    if type(val) is not int:
        raise CertError("FAIL_NOT_INT", label)
    return val


def require_fraction(val: object, label: str) -> Fraction:
    """Require an exact Fraction or exact int (rejecting bool, float, str fail-closed)."""
    if isinstance(val, Fraction):
        return val
    if type(val) is int:
        return Fraction(val)
    raise CertError("FAIL_NOT_FRACTION", label)


def _require_token_str(tok: object, label: str) -> str:
    """Require a bounded `str` token; never echo unbounded/non-str input into errors."""
    if not isinstance(tok, str):
        raise CertError("FAIL_BAD_TOKEN", label + ":not_str")
    if len(tok) > MAX_TOKEN_LEN:
        raise CertError("FAIL_BAD_TOKEN", label + ":too_long")
    return tok


def _require_identifier(tok: object, label: str) -> str:
    """Require a bounded identifier token (`str`, non-empty, <= 256 chars)."""
    if not isinstance(tok, str):
        raise CertError("FAIL_BAD_IDENTIFIER", label + ":not_str")
    if not tok or len(tok) > MAX_IDENTIFIER_LEN:
        raise CertError("FAIL_BAD_IDENTIFIER", label + ":bad_length")
    return tok


def parse_canonical_int(tok: str) -> int:
    """Parse canonical integer token with digit-length bound."""
    if not isinstance(tok, str):
        raise CertError("FAIL_BAD_TOKEN", "int_token:not_str")
    if len(tok) > _MAX_INT_DIGITS or _RE_INT.fullmatch(tok) is None:
        raise CertError("FAIL_BAD_INT_TOKEN", tok[:64])
    return int(tok)


def parse_canonical_nat(tok: str) -> int:
    """Parse canonical non-negative integer token with digit-length bound."""
    if not isinstance(tok, str):
        raise CertError("FAIL_BAD_TOKEN", "nat_token:not_str")
    if len(tok) > _MAX_INT_DIGITS or _RE_NAT.fullmatch(tok) is None:
        raise CertError("FAIL_BAD_NAT_TOKEN", tok[:64])
    return int(tok)


def parse_rational(num_tok: str, den_tok: str) -> Fraction:
    """Parse exact rational n/d with d > 0."""
    n = parse_canonical_int(num_tok)
    d = parse_canonical_nat(den_tok)
    if d <= 0:
        raise CertError("FAIL_NONPOS_DENOM", den_tok[:64])
    return Fraction(n, d)


def verify_diag_dom_int(dim: int, mat: list[list[int]], name: str = "dd") -> int:
    """Verify symmetric integer matrix is diagonally dominant; return min margin."""
    require_int(dim, "dim")
    if dim < 1 or len(mat) != dim:
        raise CertError("FAIL_BAD_DIM", name)
    # Validate every row length BEFORE any mat[j][i] indexing (ragged rows
    # must raise CertError, never IndexError).
    for row in mat:
        if not isinstance(row, list) or len(row) != dim:
            raise CertError("FAIL_BAD_DIM", name)
    min_margin = -1
    for i in range(dim):
        row = mat[i]
        diag = require_int(row[i], "diag")
        off_abs = 0
        for j in range(dim):
            v_ij = require_int(row[j], "entry")
            v_ji = require_int(mat[j][i], "entry")
            if v_ij != v_ji:
                raise CertError("FAIL_NOT_SYMMETRIC", f"{name}[{i},{j}]")
            if j != i:
                off_abs += -v_ij if v_ij < 0 else v_ij
        margin = diag - off_abs
        if margin < 0:
            raise CertError("FAIL_DD_ROW_SUM", f"{name}[{i}]")
        if min_margin < 0 or margin < min_margin:
            min_margin = margin
    return min_margin


def verify_cholesky_dd_block(
    dim: int,
    denom_int: int,
    bits: int,
    z_upper: list[int],
    l_lower: list[int],
    name: str,
) -> int:
    """Certify Z_int / denom_int >= 0 via R = 2^(2*bits)*Z_int - denom_int*L*L^T DD."""
    require_int(dim, "dim")
    require_int(denom_int, "denom_int")
    require_int(bits, "bits")
    if dim < 1 or denom_int <= 0 or bits < 0 or bits > MAX_CHOLESKY_BITS:
        raise CertError("FAIL_BAD_BLOCK_HDR", name)
    tri_len = dim * (dim + 1) // 2
    if len(z_upper) != tri_len or len(l_lower) != tri_len:
        raise CertError("FAIL_BAD_TRI_LEN", name)

    shift2 = 2 * bits
    rows: list[list[int]] = []
    pos = 0
    for i in range(dim):
        row_l = [require_int(x, "l_lower") for x in l_lower[pos : pos + i + 1]]
        rows.append(row_l)
        pos += i + 1

    r_diag = [0] * dim
    off_abs = [0] * dim
    up = 0
    for i in range(dim):
        li = rows[i]
        zi = require_int(z_upper[up], "z_upper")
        dot_ii = sum(a * b for a, b in zip(li, li))
        r_ii = (zi << shift2) - denom_int * dot_ii
        if r_ii < 0:
            raise CertError("FAIL_PSD_NEG_DIAG", f"{name}[{i}]")
        r_diag[i] = r_ii
        up += 1
        for j in range(i + 1, dim):
            zij = require_int(z_upper[up], "z_upper")
            lj = rows[j]
            dot_ij = sum(li[k] * lj[k] for k in range(i + 1))
            r_ij = (zij << shift2) - denom_int * dot_ij
            ar = -r_ij if r_ij < 0 else r_ij
            off_abs[i] += ar
            off_abs[j] += ar
            up += 1

    min_margin = r_diag[0] - off_abs[0]
    for i in range(dim):
        margin = r_diag[i] - off_abs[i]
        if margin < 0:
            raise CertError("FAIL_PSD_DD_ROW", f"{name}[{i}]")
        if margin < min_margin:
            min_margin = margin
    return min_margin


def verify_ldlt_block(
    dim: int,
    denom_int: int,
    z_upper: list[int],
    d_vec: list[Fraction],
    l_strict: list[Fraction],
    name: str,
) -> None:
    """Certify Z_int / denom_int == L diag(D) L^T with D >= 0 over exact Q."""
    require_int(dim, "dim")
    require_int(denom_int, "denom_int")
    if dim < 1 or denom_int <= 0:
        raise CertError("FAIL_BAD_BLOCK_HDR", name)
    if len(z_upper) != dim * (dim + 1) // 2:
        raise CertError("FAIL_BAD_TRI_LEN", name)
    if len(d_vec) != dim or len(l_strict) != dim * (dim - 1) // 2:
        raise CertError("FAIL_BAD_LDLT_LEN", name)

    d_exact = [require_fraction(dk, f"d_vec[{k}]") for k, dk in enumerate(d_vec)]
    l_exact = [require_fraction(lk, f"l_strict[{k}]") for k, lk in enumerate(l_strict)]
    for k, dk in enumerate(d_exact):
        if dk < 0:
            raise CertError("FAIL_LDLT_NEG_PIVOT", f"{name}[{k}]")

    l_mat = [[Fraction(1) if i == j else Fraction(0) for j in range(dim)] for i in range(dim)]
    pos = 0
    for i in range(1, dim):
        for j in range(i):
            l_mat[i][j] = l_exact[pos]
            pos += 1

    up = 0
    for i in range(dim):
        for j in range(i, dim):
            zij = require_int(z_upper[up], "z_upper")
            got = sum(l_mat[i][k] * d_exact[k] * l_mat[j][k] for k in range(i + 1))
            if got != Fraction(zij, denom_int):
                raise CertError("FAIL_LDLT_MISMATCH", f"{name}[{i},{j}]")
            up += 1


def exact_div_int(num: int, den: int, label: str) -> int:
    """Exact integer division; fail-closed if divisor is zero or remainder is non-zero."""
    if den == 0 or num % den != 0:
        raise CertError("FAIL_BAREISS_NONEXACT_DIV", label)
    return num // den


def verify_bareiss_psd_int(dim: int, mat: list[list[int]], name: str = "bareiss") -> list[int]:
    """Fraction-free Bareiss PSD check for symmetric integer matrices."""
    require_int(dim, "dim")
    if dim < 1 or len(mat) != dim:
        raise CertError("FAIL_BAD_DIM", name)
    # Validate every row length BEFORE any mat[j][i] indexing (ragged rows
    # must raise CertError, never IndexError).
    for row in mat:
        if not isinstance(row, list) or len(row) != dim:
            raise CertError("FAIL_BAD_DIM", name)
    work: list[list[int]] = []
    for i in range(dim):
        row: list[int] = []
        for j in range(dim):
            v = require_int(mat[i][j], "entry")
            if v != require_int(mat[j][i], "entry"):
                raise CertError("FAIL_NOT_SYMMETRIC", f"{name}[{i},{j}]")
            row.append(v)
        work.append(row)

    pivots: list[int] = []
    prev_piv = 1
    for k in range(dim):
        piv = work[k][k]
        if piv < 0:
            raise CertError("FAIL_BAREISS_NEG_PIVOT", f"{name}[{k}]")
        pivots.append(piv)
        if piv == 0:
            for j in range(k + 1, dim):
                if work[k][j] != 0:
                    raise CertError("FAIL_BAREISS_ZERO_PIVOT_NONZERO_ROW", f"{name}[{k},{j}]")
            continue
        for i in range(k + 1, dim):
            for j in range(k + 1, dim):
                num = work[i][j] * piv - work[i][k] * work[k][j]
                work[i][j] = exact_div_int(num, prev_piv, f"{name}[{k},{i},{j}]")
        prev_piv = piv
    return pivots


def verify_ramsey_dual_tokens(tokens: list[str]) -> dict[str, object]:
    """Independent pure-int / Fraction verifier for RAMSEY_DUAL_V1 token stream.

    Scope (zero overclaim): this verifies exactly (a) every `BLOCK` matrix is
    PSD by its exact DD/LDL^T witness, and (b) the Farkas gap `rhs - upper`
    computed solely from the `EQ_ROWS`/`LE_ROWS`/`SDP_SUM` linear data and
    `BOUNDS` is positive. RAMSEY_DUAL_V1 encodes no mapping from block
    entries to `SDP_SUM` coefficients/`f0`, so block-to-`SDP_SUM` linkage is
    NOT verified unless the optional trailing `BLOCK_WEIGHTS` section is
    present (`BLOCK_WEIGHTS <count> (<bname> <w_num> <w_den> <ip_num>
    <ip_den>)*`), in which case each claimed inner product must equal the
    exact `weight * trace(Z_block) / denom` of a verified PSD block. The
    returned `scope`/`block_sdp_sum_binding_verified` fields state which.
    """
    if isinstance(tokens, (str, bytes)) or not hasattr(tokens, "__len__") or not hasattr(tokens, "__getitem__"):
        raise CertError("FAIL_BAD_TOKEN", "tokens:not_sequence")
    idx = 0
    n_tok = len(tokens)
    for t_i in range(n_tok):
        _require_token_str(tokens[t_i], "tokens[" + str(t_i) + "]")

    def nxt() -> str:
        nonlocal idx
        if idx >= n_tok:
            raise CertError("FAIL_EOF", "unexpected end of dual stream")
        tok = tokens[idx]
        idx += 1
        return tok

    def read_rat() -> Fraction:
        return parse_rational(nxt(), nxt())

    if nxt() != "RAMSEY_DUAL_V1":
        raise CertError("FAIL_BAD_MAGIC", "expected RAMSEY_DUAL_V1")
    thm_id = _require_identifier(nxt(), "thm_id")
    n_vars = parse_canonical_nat(nxt())
    if n_vars < 1:
        raise CertError("FAIL_BAD_NVARS", str(n_vars))
    n_eq = parse_canonical_nat(nxt())
    n_le = parse_canonical_nat(nxt())
    n_blocks = parse_canonical_nat(nxt())

    if nxt() != "BOUNDS":
        raise CertError("FAIL_MISSING_SECTION", "BOUNDS")
    lb: list[Fraction] = []
    ub: list[Fraction] = []
    for j in range(n_vars):
        lo = read_rat()
        hi = read_rat()
        if lo > hi:
            raise CertError("FAIL_INVALID_BOUNDS", str(j))
        lb.append(lo)
        ub.append(hi)

    a = [Fraction(0)] * n_vars
    rhs = Fraction(0)

    if nxt() != "EQ_ROWS":
        raise CertError("FAIL_MISSING_SECTION", "EQ_ROWS")
    for _ in range(n_eq):
        b_val = read_rat()
        y_val = read_rat()
        nnz = parse_canonical_nat(nxt())
        rhs += y_val * b_val
        prev_col = -1
        for _ in range(nnz):
            col = parse_canonical_nat(nxt())
            val = read_rat()
            if col <= prev_col or col >= n_vars:
                raise CertError("FAIL_BAD_COL_INDEX", f"EQ:{col}")
            prev_col = col
            a[col] += y_val * val

    if nxt() != "LE_ROWS":
        raise CertError("FAIL_MISSING_SECTION", "LE_ROWS")
    for r_i in range(n_le):
        b_val = read_rat()
        y_val = read_rat()
        nnz = parse_canonical_nat(nxt())
        if y_val < 0:
            raise CertError("FAIL_NEG_LE_MULT", str(r_i))
        rhs -= y_val * b_val
        prev_col = -1
        for _ in range(nnz):
            col = parse_canonical_nat(nxt())
            val = read_rat()
            if col <= prev_col or col >= n_vars:
                raise CertError("FAIL_BAD_COL_INDEX", f"LE:{col}")
            prev_col = col
            a[col] -= y_val * val

    if nxt() != "SDP_SUM":
        raise CertError("FAIL_MISSING_SECTION", "SDP_SUM")
    f0 = read_rat()
    rhs -= f0
    sdp_nnz = parse_canonical_nat(nxt())
    prev_col = -1
    for _ in range(sdp_nnz):
        col = parse_canonical_nat(nxt())
        val = read_rat()
        if col <= prev_col or col >= n_vars:
            raise CertError("FAIL_BAD_COL_INDEX", f"SDP:{col}")
        prev_col = col
        a[col] += val

    if nxt() != "BLOCKS":
        raise CertError("FAIL_MISSING_SECTION", "BLOCKS")
    dd_blocks = 0
    ldlt_blocks = 0
    block_traces: dict[str, Fraction] = {}
    for _ in range(n_blocks):
        if nxt() != "BLOCK":
            raise CertError("FAIL_BAD_BLOCK_TAG", "expected BLOCK")
        bname = _require_identifier(nxt(), "bname")
        if bname in block_traces:
            raise CertError("FAIL_DUPLICATE_BLOCK", bname[:64])
        dim = parse_canonical_nat(nxt())
        denom_int = parse_canonical_nat(nxt())
        bits = parse_canonical_int(nxt())
        tri_len = dim * (dim + 1) // 2
        z_upper = [parse_canonical_int(nxt()) for _ in range(tri_len)]
        if denom_int > 0:
            diag_sum = sum(z_upper[i * dim - i * (i - 1) // 2] for i in range(dim))
            block_traces[bname] = Fraction(diag_sum, denom_int)
        else:
            block_traces[bname] = Fraction(0)
        if bits >= 0:
            l_lower = [parse_canonical_int(nxt()) for _ in range(tri_len)]
            verify_cholesky_dd_block(dim, denom_int, bits, z_upper, l_lower, bname)
            dd_blocks += 1
        elif bits == -1:
            d_vec = [read_rat() for _ in range(dim)]
            l_strict = [read_rat() for _ in range(dim * (dim - 1) // 2)]
            verify_ldlt_block(dim, denom_int, z_upper, d_vec, l_strict, bname)
            ldlt_blocks += 1
        else:
            raise CertError("FAIL_BAD_BITS", bname + ":" + _format_int_safe(bits))

    block_binding_verified = False
    block_weighted_trace = Fraction(0)
    if idx < n_tok and tokens[idx] == "BLOCK_WEIGHTS":
        idx += 1
        n_weights = parse_canonical_nat(nxt())
        seen_weights: set[str] = set()
        for _ in range(n_weights):
            wname = _require_identifier(nxt(), "block_weight_bname")
            weight = read_rat()
            claimed_ip = read_rat()
            if wname not in block_traces or wname in seen_weights:
                raise CertError("FAIL_BLOCK_WEIGHT_BINDING", wname[:64])
            seen_weights.add(wname)
            if weight < 0:
                raise CertError("FAIL_BLOCK_WEIGHT_BINDING", wname[:64] + ":neg_weight")
            exact_ip = weight * block_traces[wname]
            if claimed_ip != exact_ip:
                raise CertError("FAIL_BLOCK_WEIGHT_BINDING", wname[:64] + ":inner_product_mismatch")
            block_weighted_trace += exact_ip
        if seen_weights != set(block_traces):
            raise CertError("FAIL_BLOCK_WEIGHT_BINDING", "weights_do_not_cover_all_blocks")
        block_binding_verified = True

    if idx != n_tok:
        raise CertError("FAIL_TRAILING_TOKENS", str(n_tok - idx))

    u_bound = Fraction(0)
    for j in range(n_vars):
        aj = a[j]
        if aj > 0:
            u_bound += aj * ub[j]
        elif aj < 0:
            u_bound += aj * lb[j]

    gap = rhs - u_bound
    if gap <= 0:
        raise CertError("FAIL_NONPOS_GAP", _format_fraction_safe(gap))

    return {
        "theorem": thm_id,
        "n_vars": n_vars,
        "n_eq": n_eq,
        "n_le": n_le,
        "n_blocks": n_blocks,
        "dd_blocks": dd_blocks,
        "ldlt_blocks": ldlt_blocks,
        "rhs": rhs,
        "upper": u_bound,
        "gap": gap,
        "scope": "psd_blocks_and_farkas_gap_only",
        "block_sdp_sum_binding_verified": block_binding_verified,
        "block_traces": dict(block_traces),
        "block_weighted_trace": block_weighted_trace if block_binding_verified else None,
    }
