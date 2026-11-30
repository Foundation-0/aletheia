"""Unit and domain-valid adversarial must-fail test suite for exact PSD & RAMSEY_DUAL_V1 certification."""
from __future__ import annotations

from fractions import Fraction
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from aletheia import psd_cert as core


def _make_valid_dual_tokens() -> list[str]:
    """Construct a minimal valid RAMSEY_DUAL_V1 certificate token list with 1 DD + 1 LDLT block."""
    return [
        "RAMSEY_DUAL_V1", "TEST_THM", "2", "1", "1", "2",
        "BOUNDS", "0", "1", "1", "1", "0", "1", "2", "1",
        "EQ_ROWS", "5", "1", "1", "1", "1", "0", "1", "1",
        "LE_ROWS", "2", "1", "1", "2", "1", "1", "1", "1",
        "SDP_SUM", "1", "4", "2", "0", "1", "2", "1", "3", "2",
        "BLOCKS",
        "BLOCK", "blk_dd", "2", "1", "1",
        "4", "2", "5",
        "4", "2", "3",
        "BLOCK", "blk_ldlt", "2", "2", "-1",
        "4", "2", "6",
        "2", "1", "5", "2",
        "1", "2",
    ]


class TestPsdCertCore(unittest.TestCase):
    def test_require_int_valid_and_r5_rejects(self) -> None:
        self.assertEqual(core.require_int(42, "ok"), 42)
        for bad in (True, False, 1.5, Fraction(1, 2), "3", None):
            with self.assertRaises(core.CertError) as ctx:
                core.require_int(bad, "x")
            self.assertEqual(ctx.exception.code, "FAIL_NOT_INT")

    def test_parse_canonical_int_nat_and_rational(self) -> None:
        self.assertEqual(core.parse_canonical_int("0"), 0)
        self.assertEqual(core.parse_canonical_int("-17"), -17)
        self.assertEqual(core.parse_canonical_nat("0"), 0)
        self.assertEqual(core.parse_canonical_nat("19"), 19)
        self.assertEqual(core.parse_rational("-3", "7"), Fraction(-3, 7))

        # R5-01..R5-04: malformed int/nat/denom/overflow
        for bad_i in ("01", "-0", "+5", "1.0", "1" * 4097):
            with self.assertRaises(core.CertError) as ctx:
                core.parse_canonical_int(bad_i)
            self.assertEqual(ctx.exception.code, "FAIL_BAD_INT_TOKEN")
        for bad_n in ("-1", "00", "abc", "9" * 4097):
            with self.assertRaises(core.CertError) as ctx:
                core.parse_canonical_nat(bad_n)
            self.assertEqual(ctx.exception.code, "FAIL_BAD_NAT_TOKEN")
        with self.assertRaises(core.CertError) as ctx:
            core.parse_rational("1", "0")
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_DENOM")

    def test_diag_dom_int_pass_and_r5_controls(self) -> None:
        # Exact 3x3 diagonally dominant matrix (margin = 5 - 3 = 2)
        mat = [[5, 1, -2], [1, 5, 1], [-2, 1, 5]]
        self.assertEqual(core.verify_diag_dom_int(3, mat, "m3"), 2)
        # Tight boundary: margin == 0 must pass
        tight = [[3, 1, -2], [1, 2, 1], [-2, 1, 3]]
        self.assertEqual(core.verify_diag_dom_int(3, tight, "tight"), 0)

        # R5-05: dim < 1 / shape mismatch
        with self.assertRaises(core.CertError) as ctx:
            core.verify_diag_dom_int(0, [], "d0")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_diag_dom_int(2, [[1, 0], [0]], "d_row")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
        # R5-06: asymmetric matrix
        with self.assertRaises(core.CertError) as ctx:
            core.verify_diag_dom_int(2, [[4, 1], [2, 4]], "asym")
        self.assertEqual(ctx.exception.code, "FAIL_NOT_SYMMETRIC")
        # R5-07: broken diagonal dominance
        with self.assertRaises(core.CertError) as ctx:
            core.verify_diag_dom_int(2, [[1, 2], [2, 1]], "bad_dd")
        self.assertEqual(ctx.exception.code, "FAIL_DD_ROW_SUM")

    def test_cholesky_dd_block_pass_and_r5_controls(self) -> None:
        # Z = [[4, 2], [2, 5]], D=1, bits=1 -> 4*Z - L*L^T = [[0, 0], [0, 7]] (min margin = 0)
        self.assertEqual(core.verify_cholesky_dd_block(2, 1, 1, [4, 2, 5], [4, 2, 3], "ok"), 0)
        # Larger margin: Z = [[6, 1], [1, 7]], D=1, bits=1 -> R = [[8, -4], [-4, 15]] -> margins [4, 11]
        self.assertEqual(core.verify_cholesky_dd_block(2, 1, 1, [6, 1, 7], [4, 2, 3], "ok2"), 4)

        # R5-08: invalid header (dim=0, denom=0, bits=-1)
        for args in [(0, 1, 0), (2, 0, 0), (2, 1, -1)]:
            with self.assertRaises(core.CertError) as ctx:
                core.verify_cholesky_dd_block(args[0], args[1], args[2], [1], [1], "hdr")
            self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_HDR")
        # R5-09: wrong triangular length
        with self.assertRaises(core.CertError) as ctx:
            core.verify_cholesky_dd_block(2, 1, 1, [4, 2], [4, 2, 3], "len")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_TRI_LEN")
        # R5-10: negative R diagonal
        with self.assertRaises(core.CertError) as ctx:
            core.verify_cholesky_dd_block(2, 1, 1, [3, 2, 5], [4, 2, 3], "neg_diag")
        self.assertEqual(ctx.exception.code, "FAIL_PSD_NEG_DIAG")
        # R5-11: R diagonal >= 0 but off-diagonal DD fails
        with self.assertRaises(core.CertError) as ctx:
            core.verify_cholesky_dd_block(2, 1, 1, [4, 0, 5], [4, 2, 3], "bad_dd")
        self.assertEqual(ctx.exception.code, "FAIL_PSD_DD_ROW")

    def test_ldlt_block_pass_and_r5_controls(self) -> None:
        # Z/2 = [[2, 1], [1, 3]] = L diag([2, 5/2]) L^T with L21 = 1/2
        core.verify_ldlt_block(2, 2, [4, 2, 6], [Fraction(2), Fraction(5, 2)], [Fraction(1, 2)], "ok")
        # Zero pivot D[k] == 0 is valid PSD
        core.verify_ldlt_block(2, 1, [2, 2, 2], [Fraction(2), Fraction(0)], [Fraction(1)], "zero_piv")

        # R5-12: bad header / lengths
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ldlt_block(0, 1, [], [], [], "h0")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_HDR")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ldlt_block(2, 1, [1, 0], [Fraction(1), Fraction(1)], [Fraction(0)], "tlen")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_TRI_LEN")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ldlt_block(2, 1, [1, 0, 1], [Fraction(1)], [Fraction(0)], "llen")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_LDLT_LEN")
        # R5-13: negative LDLT pivot D_k < 0
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ldlt_block(2, 1, [1, 0, -1], [Fraction(1), Fraction(-1)], [Fraction(0)], "neg_d")
        self.assertEqual(ctx.exception.code, "FAIL_LDLT_NEG_PIVOT")
        # R5-14: tampered Z entry mismatch
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ldlt_block(2, 2, [4, 2, 7], [Fraction(2), Fraction(5, 2)], [Fraction(1, 2)], "mis")
        self.assertEqual(ctx.exception.code, "FAIL_LDLT_MISMATCH")

    def test_bareiss_psd_int_and_cross_repo_continuum_transfer(self) -> None:
        # Continuum-style Hilbert-scaled & Catalan-band PSD matrices
        catalan_3 = [[1, 1, 2], [1, 2, 5], [2, 5, 14]]
        self.assertEqual(core.verify_bareiss_psd_int(3, catalan_3, "catalan3"), [1, 1, 1])
        # Singular PSD matrix (rank 1)
        rank1 = [[4, -2], [-2, 1]]
        self.assertEqual(core.verify_bareiss_psd_int(2, rank1, "rank1"), [4, 0])
        self.assertEqual(core.exact_div_int(6, 3, "ok"), 2)
        for bad_num, bad_den in ((5, 2), (6, 0)):
            with self.assertRaises(core.CertError) as ctx:
                core.exact_div_int(bad_num, bad_den, "nonexact")
            self.assertEqual(ctx.exception.code, "FAIL_BAREISS_NONEXACT_DIV")

        # R5-15..R5-18: bad dim, asymmetric, negative pivot, zero pivot w/ nonzero row
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(0, [], "d0")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(2, [[1, 0]], "d1")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(2, [[1, 0], [0]], "d_row")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(2, [[2, 1], [0, 2]], "asym")
        self.assertEqual(ctx.exception.code, "FAIL_NOT_SYMMETRIC")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(2, [[2, 3], [3, 4]], "neg_p")
        self.assertEqual(ctx.exception.code, "FAIL_BAREISS_NEG_PIVOT")
        with self.assertRaises(core.CertError) as ctx:
            core.verify_bareiss_psd_int(2, [[0, 1], [1, 2]], "zp_nz")
        self.assertEqual(ctx.exception.code, "FAIL_BAREISS_ZERO_PIVOT_NONZERO_ROW")

    def test_ramsey_dual_tokens_and_r5_controls(self) -> None:
        toks = _make_valid_dual_tokens()
        res_core = core.verify_ramsey_dual_tokens(toks)
        self.assertEqual(res_core["theorem"], "TEST_THM")
        self.assertEqual(res_core["dd_blocks"], 1)
        self.assertEqual(res_core["ldlt_blocks"], 1)
        self.assertGreater(res_core["gap"], Fraction(0))

        # R5-19: empty / truncated stream, and n_vars == 0
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens([])
        self.assertEqual(ctx.exception.code, "FAIL_EOF")
        bad_nv = list(toks)
        bad_nv[2] = "0"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(bad_nv)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_NVARS")
        # R5-20: bad magic
        bad = list(toks)
        bad[0] = "BAD_MAGIC"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(bad)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_MAGIC")
        # R5-21: missing section tags
        for idx, code in [(6, "FAIL_MISSING_SECTION"), (15, "FAIL_MISSING_SECTION"),
                          (24, "FAIL_MISSING_SECTION"), (33, "FAIL_MISSING_SECTION"),
                          (43, "FAIL_MISSING_SECTION")]:
            b = list(toks)
            b[idx] = "NOPE"
            with self.assertRaises(core.CertError) as ctx:
                core.verify_ramsey_dual_tokens(b)
            self.assertEqual(ctx.exception.code, code)
        # R5-22: inverted bounds lb > ub
        b = list(toks)
        b[7] = "5"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_INVALID_BOUNDS")
        # R5-23: negative y_le multiplier
        b = list(toks)
        b[27] = "-1"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_NEG_LE_MULT")
        # R5-24: out-of-range column index in EQ / LE / SDP
        for col_idx in (21, 30, 37):
            b = list(toks)
            b[col_idx] = "9"
            with self.assertRaises(core.CertError) as ctx:
                core.verify_ramsey_dual_tokens(b)
            self.assertEqual(ctx.exception.code, "FAIL_BAD_COL_INDEX")
        # R5-25: bad BLOCK tag, bad bits (-2), bad block header, trailing tokens
        b = list(toks)
        b[44] = "NOT_BLOCK"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_TAG")

        b = list(toks)
        b[48] = "-2"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_BITS")

        b = list(toks)
        b[46] = "0"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_HDR")

        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(toks + ["EXTRA"])
        self.assertEqual(ctx.exception.code, "FAIL_TRAILING_TOKENS")

        # R5-26: non-positive Farkas gap (gap == 0 and gap < 0)
        b = list(toks)
        b[16] = "19"
        b[17] = "4"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_GAP")

        b = list(toks)
        b[16] = "-10"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_GAP")

        # Boundary pass: lo == hi and y_le == 0
        tight_toks = list(toks)
        tight_toks[7] = "1"  # lo == hi == 1 for col 0
        tight_toks[27] = "0"  # y_le == 0 (rhs=19/4, upper=9/2, gap=1/4>0)
        self.assertGreater(core.verify_ramsey_dual_tokens(tight_toks)["gap"], Fraction(0))

        # Boundary pass: n_vars == 1
        one_var = [
            "RAMSEY_DUAL_V1", "ONE_VAR", "1", "1", "0", "0",
            "BOUNDS", "0", "1", "1", "1",
            "EQ_ROWS", "2", "1", "1", "1", "1", "0", "1", "1",
            "LE_ROWS",
            "SDP_SUM", "0", "1", "0",
            "BLOCKS",
        ]
        res_1 = core.verify_ramsey_dual_tokens(one_var)
        self.assertEqual(res_1["n_vars"], 1)
        self.assertEqual(res_1["gap"], Fraction(1))


if __name__ == "__main__":
    unittest.main()
