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

        # R5-26: non-positive Farkas gap (gap == 0 exactly, then gap < 0).
        # Exact derivation for the valid stream (all values read off `toks`):
        #   bounds: col0 [0/1, 1/1], col1 [0/1, 2/1]
        #   EQ:  b=5/1 (mutated below), y=1/1, col0 += 1 * 1/1
        #   LE:  b=2/1, y=1/2, col1 -= (1/2) * 1/1
        #   SDP: f0=1/4, col0 += 1/2, col1 += 3/2
        #   a = [1 + 1/2, -1/2 + 3/2] = [3/2, 1]
        #   upper = (3/2)*ub0 + 1*ub1 = 3/2 + 2 = 7/2
        # With b_eq = 19/4: rhs = 19/4 - (1/2)*2 - 1/4 = 7/2, so gap == 0.
        a_exact = [Fraction(1) + Fraction(1, 2), -Fraction(1, 2) + Fraction(3, 2)]
        upper_exact = a_exact[0] * Fraction(1) + a_exact[1] * Fraction(2)
        rhs_exact = Fraction(19, 4) - Fraction(1, 2) * Fraction(2) - Fraction(1, 4)
        self.assertEqual(upper_exact, Fraction(7, 2))
        self.assertEqual(rhs_exact - upper_exact, Fraction(0))
        b = list(toks)
        b[16] = "19"
        b[17] = "4"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_GAP")
        self.assertEqual(ctx.exception.detail, "0/1")

        b = list(toks)
        b[16] = "-10"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(b)
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_GAP")

        # Boundary pass: lo == hi and y_le == 0.
        # Exact: y_le=0/2, so a = [1 + 1/2, 0 + 3/2] = [3/2, 3/2];
        # rhs = 5 - 0*2 - 1/4 = 19/4; upper = (3/2)*1 + (3/2)*2 = 9/2;
        # gap = 19/4 - 9/2 = 1/4 > 0.
        tight_toks = list(toks)
        tight_toks[7] = "1"  # lo == hi == 1 for col 0
        tight_toks[27] = "0"  # y_le == 0
        tight_res = core.verify_ramsey_dual_tokens(tight_toks)
        self.assertEqual(tight_res["rhs"], Fraction(19, 4))
        self.assertEqual(tight_res["upper"], Fraction(9, 2))
        self.assertEqual(tight_res["gap"], Fraction(1, 4))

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


class TestCrossModelReview141(unittest.TestCase):
    def test_r5_oversized_bits_rejected_without_shift(self) -> None:
        for bits in (core.MAX_CHOLESKY_BITS + 1, 10**9, 10**100):
            with self.assertRaises(core.CertError) as ctx:
                core.verify_cholesky_dd_block(1, 1, bits, [1], [0], "bits")
            self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_HDR")
        # Boundary: bits == MAX is accepted by the header check.
        core.verify_cholesky_dd_block(1, 1, core.MAX_CHOLESKY_BITS, [1], [0], "bits_ok")
        # Token-stream path: oversized bits in a DD block is a CertError.
        toks = _make_valid_dual_tokens()
        toks[48] = str(core.MAX_CHOLESKY_BITS + 1)
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(toks)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_BLOCK_HDR")

    def test_r5_ragged_rows_raise_certerror_not_indexerror(self) -> None:
        for mat in ([[1, 0], []], [[1, 0], [0]], [[], [0, 1]], [[1, 0, 0], [0, 1]]):
            with self.assertRaises(core.CertError) as ctx:
                core.verify_diag_dom_int(2, mat, "ragged")
            self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")
            with self.assertRaises(core.CertError) as ctx:
                core.verify_bareiss_psd_int(2, mat, "ragged")
            self.assertEqual(ctx.exception.code, "FAIL_BAD_DIM")

    def test_r5_huge_digit_nonpos_gap_is_certerror_not_valueerror(self) -> None:
        big_neg = "-1" + "0" * 4094  # 4096-char token: -10^4094
        big_pos = "1" + "0" * 4094  # 10^4094; product gap ~ -10^8188
        huge = [
            "RAMSEY_DUAL_V1", "HUGE_GAP", "1", "1", "0", "0",
            "BOUNDS", "0", "1", "1", "1",
            "EQ_ROWS", big_neg, "1", big_pos, "1", "1", "0", "0", "1",
            "LE_ROWS",
            "SDP_SUM", "0", "1", "0",
            "BLOCKS",
        ]
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(huge)
        self.assertEqual(ctx.exception.code, "FAIL_NONPOS_GAP")
        self.assertIn("num_bits=", ctx.exception.detail)


class TestR5Review141R2(unittest.TestCase):
    def test_r5_ldlt_float_bool_str_entries_rejected(self) -> None:
        for bad_d, bad_l in (
            ([0.5, Fraction(1)], [Fraction(0)]),
            ([Fraction(1), True], [Fraction(0)]),
            ([Fraction(1), Fraction(1)], [0.25]),
            ([Fraction(1), Fraction(1)], ["1/2"]),
            (["2", Fraction(1)], [Fraction(0)]),
        ):
            with self.assertRaises(core.CertError) as ctx:
                core.verify_ldlt_block(2, 1, [1, 0, 1], bad_d, bad_l, "bad_type")
            self.assertEqual(ctx.exception.code, "FAIL_NOT_FRACTION")
        # Exact ints are accepted as exact rationals.
        core.verify_ldlt_block(2, 1, [1, 0, 1], [1, 1], [0], "int_ok")
        self.assertEqual(core.require_fraction(3, "x"), Fraction(3))
        with self.assertRaises(core.CertError) as ctx:
            core.require_fraction(1.0, "x")
        self.assertEqual(ctx.exception.code, "FAIL_NOT_FRACTION")
        with self.assertRaises(core.CertError) as ctx:
            core.require_fraction(False, "x")
        self.assertEqual(ctx.exception.code, "FAIL_NOT_FRACTION")

    def test_r5_scope_discloses_block_sdp_gap_only_and_block_weights_binding(self) -> None:
        toks = _make_valid_dual_tokens()
        res = core.verify_ramsey_dual_tokens(toks)
        self.assertEqual(res["scope"], "psd_blocks_and_farkas_gap_only")
        self.assertEqual(res["block_sdp_sum_binding_verified"], False)
        self.assertEqual(res["block_weighted_trace"], None)
        # blk_dd: Z=[[4,2],[2,5]]/1 trace 9; blk_ldlt: Z=[[4,2],[2,6]]/2 trace 5
        self.assertEqual(res["block_traces"], {"blk_dd": Fraction(9), "blk_ldlt": Fraction(5)})
        weighted = toks + [
            "BLOCK_WEIGHTS", "2",
            "blk_dd", "1", "2", "9", "2",
            "blk_ldlt", "2", "1", "10", "1",
        ]
        wres = core.verify_ramsey_dual_tokens(weighted)
        self.assertEqual(wres["block_sdp_sum_binding_verified"], True)
        self.assertEqual(wres["block_weighted_trace"], Fraction(29, 2))
        # Tampered claimed inner product fails closed.
        bad = list(weighted)
        bad[-2] = "11"
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(bad)
        self.assertEqual(ctx.exception.code, "FAIL_BLOCK_WEIGHT_BINDING")
        # Weight for an unknown block / incomplete coverage fails closed.
        unknown = toks + ["BLOCK_WEIGHTS", "1", "nope", "1", "1", "0", "1"]
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(unknown)
        self.assertEqual(ctx.exception.code, "FAIL_BLOCK_WEIGHT_BINDING")
        partial = toks + ["BLOCK_WEIGHTS", "1", "blk_dd", "1", "1", "9", "1"]
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens(partial)
        self.assertEqual(ctx.exception.code, "FAIL_BLOCK_WEIGHT_BINDING")

    def test_r5_nonstring_and_oversized_tokens_rejected(self) -> None:
        toks = _make_valid_dual_tokens()
        for pos, bad_tok, code in (
            (1, 123, "FAIL_BAD_TOKEN"),          # thm_id non-str (upfront scan)
            (1, "x" * 257, "FAIL_BAD_IDENTIFIER"),
            (1, "x" * 4097, "FAIL_BAD_TOKEN"),
            (45, None, "FAIL_BAD_TOKEN"),        # bname non-str
            (45, "b" * 257, "FAIL_BAD_IDENTIFIER"),
            (2, 2, "FAIL_BAD_TOKEN"),            # numeric token non-str
            (2, "1" * 4097, "FAIL_BAD_TOKEN"),   # numeric token oversized
        ):
            bad = list(toks)
            bad[pos] = bad_tok
            with self.assertRaises(core.CertError) as ctx:
                core.verify_ramsey_dual_tokens(bad)
            self.assertEqual(ctx.exception.code, code)
            self.assertLessEqual(len(ctx.exception.detail), 128)
        with self.assertRaises(core.CertError) as ctx:
            core.verify_ramsey_dual_tokens("RAMSEY_DUAL_V1")
        self.assertEqual(ctx.exception.code, "FAIL_BAD_TOKEN")
        with self.assertRaises(core.CertError) as ctx:
            core.parse_canonical_int(7)
        self.assertEqual(ctx.exception.code, "FAIL_BAD_TOKEN")


if __name__ == "__main__":
    unittest.main()
