#!/usr/bin/env python3
"""
Hand-worked checks for second.py.  Every expected value below was derived by
hand (the derivation is in the comment next to it), not by running second.py.

Usage:  python3 -I second_tests.py
"""
import importlib.util
import os
import sys
from fractions import Fraction as F

_here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("second", os.path.join(_here, "second.py"))
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)

FAILS = []
COUNT = [0]


def check(label, got, want):
    COUNT[0] += 1
    if got != want:
        FAILS.append(label)
        print("FAIL %s\n   got  %r\n   want %r" % (label, got, want))


def raises(label, exc, fn, *a, **k):
    COUNT[0] += 1
    try:
        fn(*a, **k)
    except exc:
        return
    except Exception as e:                      # wrong kind of failure
        FAILS.append(label)
        print("FAIL %s: raised %r, wanted %s" % (label, e, exc.__name__))
        return
    FAILS.append(label)
    print("FAIL %s: did not raise %s" % (label, exc.__name__))


# ---------------------------------------------------------------- conjunctions
# Constants in the plan must be self-consistent.
check("conj offset = L0(Sat) - L0(Jup)", S.SAT_L0 - S.JUP_L0, S.CONJ_OFFSET)
check("conj rate = rate(Jup) - rate(Sat)", S.JUP_RATE - S.SAT_RATE, S.CONJ_RATE)
# By hand: k=-21: (15.74092177-7560)/1812.78877033 = -4.16168.. -> 1583.83 -> 1583
#          k=-20: -7184.25907823/1812.78877033 = -3.96310..   -> 1603.69 -> 1603
#          k=-19: -6824.25907823/1812.78877033 = -3.76451..   -> 1623.55 -> 1623
#          k=0  :  15.74092177/1812.78877033   =  0.008683..  -> 2000.87 -> 2000
#          k=1  : 375.74092177/1812.78877033   =  0.207272..  -> 2020.73 -> 2020
check("conj k=-21", S.conjunction_year(-21), 1583)
check("conj k=-20", S.conjunction_year(-20), 1603)
check("conj k=-19", S.conjunction_year(-19), 1623)
check("conj k=0", S.conjunction_year(0), 2000)
check("conj k=1", S.conjunction_year(1), 2020)
# floor, not truncation, for a negative value:
# k=-150: (15.74092177-54000)/1812.78877033 = -29.7797.. -> -977.97 -> floor -978
check("conj floor negative", S.conjunction_year(-150), -978)
for k in (-21, 0, 7):                            # the longitudes really coincide at T_k
    T = (S.CONJ_OFFSET + 360 * k) / S.CONJ_RATE
    diff = (S.JUP_L0 + S.JUP_RATE * T) - (S.SAT_L0 + S.SAT_RATE * T)
    check("longitudes equal mod 360, k=%d" % k, diff, F(360 * k))
A = S.conjunction_years(1250, 1900)
check("known answers in A (Kyoto window)", [y in A for y in (1583, 1603, 1623)], [True, True, True])
check("A inside window", all(1250 <= y <= 1900 for y in A), True)
check("A strictly increasing", A, sorted(set(A)))
# spacing 360/1812.78877033 centuries = 19.859 years, so floor-year gaps are 19 or 20
check("A gaps 19 or 20", set(b - a for a, b in zip(A, A[1:])) <= {19, 20}, True)
# 651 window years / 19.859 = 32.8 -> 32 or 33 conjunctions
check("A count plausible", len(A) in (32, 33), True)
check("A window restriction", S.conjunction_years(1583, 1623), [1583, 1603, 1623])
check("A window restriction 2", S.conjunction_years(1584, 1622), [1603])

# ------------------------------------------------------------------------ Holm
h = S.holm
check("holm two", h({"a": F(1, 100), "b": F(1, 30)}), {"a": F(1, 50), "b": F(1, 30)})
# sorted .01 .03 .04 -> x3 = .03 ; x2 = .06 ; x1 = .04 -> running max .06
check("holm three", h({"a": F(1, 100), "b": F(4, 100), "c": F(3, 100)}),
      {"a": F(3, 100), "c": F(6, 100), "b": F(6, 100)})
check("holm tie of two", h({"a": F(1, 50), "b": F(1, 50)}), {"a": F(1, 25), "b": F(1, 25)})
check("holm tie of two, other names", h({"z": F(1, 50), "y": F(1, 50)}), {"z": F(1, 25), "y": F(1, 25)})
check("holm cap at 1", h({"a": F(3, 5), "b": F(9, 10)}), {"a": F(1), "b": F(1)})
check("holm four with tie", h({"a": F(1, 200), "b": F(1, 200), "c": F(1, 2), "d": F(1)}),
      {"a": F(1, 50), "b": F(1, 50), "c": F(1), "d": F(1)})
# 4/100, 3/90, 2/80, 1/70 -> running max keeps 1/25 throughout
check("holm running max", h({"N1": F(1, 100), "N2": F(1, 90), "N3": F(1, 80), "N4": F(1, 70)}),
      {"N1": F(1, 25), "N2": F(1, 25), "N3": F(1, 25), "N4": F(1, 25)})
check("holm one", h({"a": F(1, 30)}), {"a": F(1, 30)})
check("holm none", h({}), {})
# boundary of the level: 1/40 in a family of two -> exactly 1/20 -> meets "at most 1/20"
check("holm boundary", h({"a": F(1, 40), "b": F(1)})["a"] <= S.LEVEL, True)

# ----------------------------------------------------------- D(t), section 4
lin = {y: y - 100 for y in range(100, 121)}       # value = year - 100, window 100..120
B, K = (0, 1), (1, 2)
tb = S.d_table(lin, 100, 120, B)
# t=105: before mean(0..4)=2 ; after mean(5,6)=11/2 ; D=7/2
check("D burg t=105", tb.get(105), F(7, 2))
check("D burg t=104 invalid (t-5=99 outside)", 104 in tb, False)
check("D burg t=119", tb.get(119), F(7, 2))       # after mean(19,20)=39/2, before 16
check("D burg t=120 invalid (t+1 outside)", 120 in tb, False)
check("D burg valid range", sorted(tb), list(range(105, 120)))
tk = S.d_table(lin, 100, 120, K)
check("D kyoto t=105", tk.get(105), F(9, 2))      # after mean(6,7)=13/2, before 2
check("D kyoto t=119 invalid (t+2 outside)", 119 in tk, False)
check("D kyoto valid range", sorted(tk), list(range(105, 119)))
# missing values
v = dict(lin); del v[101]; del v[102]
check("D 3 before values", S.d_table(v, 100, 120, B).get(105), F(11, 2) - F(7, 3))   # before mean(0,3,4)
del v[103]
check("D 2 before values -> invalid", 105 in S.d_table(v, 100, 120, B), False)
v = dict(lin); del v[105]
check("D one after value", S.d_table(v, 100, 120, B).get(105), F(4))                  # 6 - 2
del v[106]
check("D no after value -> invalid", 105 in S.d_table(v, 100, 120, B), False)
# the event year's own value is not used by the Kyoto response
v = dict(lin); del v[105]
check("D kyoto ignores year t", S.d_table(v, 100, 120, K).get(105), F(9, 2))
# values outside the window are never used, even if present
wide = {y: y - 100 for y in range(80, 141)}
check("D ignores out-of-window values", S.d_table(wide, 100, 120, B), tb)
# alternative reading (out-of-window years treated as missing)
tl = S.d_table(lin, 100, 120, B, window_rule="outside_missing")
check("lenient t=104", tl.get(104), F(9, 2) - F(3, 2))    # before mean(0,1,2,3), after mean(4,5)
check("lenient t=103", tl.get(103), F(7, 2) - F(1))       # before mean(0,1,2)
check("lenient t=102 invalid", 102 in tl, False)          # two before values
check("lenient t=120", tl.get(120), F(20) - F(17))        # after = 20 only, before mean(15..19)
# diagnostic rule (file values outside the window are used): wide has value = year - 100 for 80..140
tu = S.d_table(wide, 100, 120, B, window_rule="outside_used")
check("outside_used: every window year valid, D = 7/2", tu, {y: F(7, 2) for y in range(100, 121)})
check("outside_used with no outside values = outside_missing", S.d_table(lin, 100, 120, B, window_rule="outside_used"), tl)
raises("unknown window rule", ValueError, S.d_table, lin, 100, 120, B, "x")

# -------------------------------------------------------------------- sliding
check("slide wrap", S.slide([100, 120], 100, 120, 3), [103, 102])    # L=21: 0->3, 20->23 mod 21 = 2
check("slide by L is identity", S.slide([100, 107, 120], 100, 120, 21), [100, 107, 120])
check("slide to last", S.slide([100], 100, 120, 20), [120])

# Planted shift on a flat record.  Window 1000..1439 (L=440), 11 events at
# positions 20, 60, ..., 420.  The record is 0 except +d at each event's
# response years.  Sliding by a multiple of 40 maps the event set onto itself.
FIRST, LAST = 1000, 1439
EV = [FIRST + 20 + 40 * i for i in range(11)]


def planted(d, response):
    rec = {y: 0 for y in range(FIRST, LAST + 1)}
    for e in EV:
        for o in response:
            rec[e + o] += d
    return rec


d = 7
tabB = S.d_table(planted(d, B), FIRST, LAST, B)
# Burgundy response, bump at e and e+1.  By hand, with before = mean of 5 years:
#  D(e-1)=d/2  D(e)=d  D(e+1)=d/2-d/5=3d/10  D(e+2..e+5)=-2d/5  D(e+6)=-d/5  D(e+7)=0
e = EV[3]
check("profile B", [tabB[e + j] for j in range(-2, 9)],
      [F(0), F(d, 2), F(d), F(3 * d, 10), F(-2 * d, 5), F(-2 * d, 5), F(-2 * d, 5), F(-2 * d, 5),
       F(-d, 5), F(0), F(0)])
T39, n39 = S.mean_shift(tabB, S.slide(EV, FIRST, LAST, 39), 8)
check("T at s=39 (all 11 valid, each d/2)", (T39, n39), (F(d, 2), 11))
T41, n41 = S.mean_shift(tabB, S.slide(EV, FIRST, LAST, 41), 8)
check("T at s=41", (T41, n41), (F(3 * d, 10), 11))
# s=19: positions 39..439; the last one (439) has t+1 outside the window -> 10 valid, all D=0
T19, n19 = S.mean_shift(tabB, S.slide(EV, FIRST, LAST, 19), 8)
check("T at s=19", (T19, n19), (F(0), 10))
# s=420: positions (20+40i+420) mod 440 = 0, 40, ..., 400; position 0 invalid -> 10 valid, D(e-20)=0
T420, n420 = S.mean_shift(tabB, S.slide(EV, FIRST, LAST, 420), 8)
check("T at s=420", (T420, n420), (F(0), 10))

r = S.sliding_test(tabB, EV, FIRST, LAST)
# T_obs = d.  Shifts 3..437 -> 435, all counted (never fewer than 10 valid).
# T_s >= d only when s is a multiple of 40: 40, 80, ..., 400 -> 10 shifts.
# T_s <= d for every shift -> 435.
check("planted B: T", r["T"], F(d))
check("planted B: valid", r["n_valid"], 11)
check("planted B: shift range", (r["shift_first"], r["shift_last"], r["shifts_tried"]), (3, 437, 435))
check("planted B: counted", r["shifts_counted"], 435)
check("planted B: n_ge", r["n_ge"], 10)
check("planted B: n_le", r["n_le"], 435)
check("planted B: p_later", r["p_later"], F(11, 436))
check("planted B: p_earlier", r["p_earlier"], F(1))
check("planted B: p_two", r["p_two_sided"], F(11, 218))

tabK = S.d_table(planted(d, K), FIRST, LAST, K)
# Kyoto response, bump at e+1 and e+2:
#  D(e-2)=0 D(e-1)=d/2 D(e)=d D(e+1)=d/2 D(e+2)=-d/5 D(e+3..e+6)=-2d/5 D(e+7)=-d/5 D(e+8)=0
check("profile K", [tabK[e + j] for j in range(-2, 9)],
      [F(0), F(d, 2), F(d), F(d, 2), F(-d, 5), F(-2 * d, 5), F(-2 * d, 5), F(-2 * d, 5),
       F(-2 * d, 5), F(-d, 5), F(0)])
r = S.sliding_test(tabK, EV, FIRST, LAST)
check("planted K", (r["T"], r["shifts_counted"], r["n_ge"], r["n_le"], r["p_later"], r["p_earlier"], r["p_two_sided"]),
      (F(d), 435, 10, 435, F(11, 436), F(1), F(11, 218)))

# planted earlier (negative) shift: mirror image
r = S.sliding_test(S.d_table(planted(-d, B), FIRST, LAST, B), EV, FIRST, LAST)
check("planted negative", (r["T"], r["n_ge"], r["n_le"], r["p_later"], r["p_earlier"], r["p_two_sided"]),
      (F(-d), 435, 10, F(1), F(11, 436), F(11, 218)))

# ties: a completely flat record -> every T_s equals T_obs = 0 and counts on both sides
flat = {y: 5 for y in range(FIRST, LAST + 1)}
r = S.sliding_test(S.d_table(flat, FIRST, LAST, B), EV, FIRST, LAST)
check("flat ties", (r["T"], r["shifts_counted"], r["n_ge"], r["n_le"], r["p_later"], r["p_earlier"], r["p_two_sided"]),
      (F(0), 435, 435, 435, F(1), F(1), F(1)))

# -------------------------------------------- "not run" and "not counted" rules
flatB = S.d_table(flat, FIRST, LAST, B)
flatK = S.d_table(flat, FIRST, LAST, K)
r = S.sliding_test(flatB, EV[:7], FIRST, LAST)
check("7 valid events -> not run", (r["run"], r["n_valid"]), (False, 7))
# 8 events (positions 20..300).  A shift is uncountable when any one of the 8 lands on
# an invalid position.  Burgundy response: invalid positions are 439,0,1,2,3,4 (6 in a
# cyclic row), so event i is invalid for s in [419-40i, 424-40i]; 8 disjoint blocks of
# 6 = 48 shifts, all inside 3..437.  Counted = 435 - 48 = 387 < 400 -> not run.
r = S.sliding_test(flatB, EV[:8], FIRST, LAST)
check("8 events B: counted", (r["run"], r["n_valid"], r["shifts_counted"]), (False, 8, 387))
# Kyoto response: invalid positions 438,439,0..4 (7) -> 56 shifts lost -> 379.
r = S.sliding_test(flatK, EV[:8], FIRST, LAST)
check("8 events K: counted", (r["run"], r["shifts_counted"]), (False, 379))
# alternative reading (one valid event is enough): every shift counted
r = S.sliding_test(flatB, EV[:8], FIRST, LAST, shift_min_valid=1)
check("8 events, min 1", (r["run"], r["shifts_counted"]), (True, 435))
# exactly 400 counted shifts is enough; 399 is not.  9 events, so at most one is ever
# invalid and every shift has >= 8 valid.  L=405 -> shifts 3..402 = 400.  L=404 -> 399.
for L, want in ((405, (True, 400)), (404, (False, 399))):
    rec = {y: 5 for y in range(2000, 2000 + L)}
    ev = [2000 + 20 + 40 * i for i in range(9)]
    r = S.sliding_test(S.d_table(rec, 2000, 2000 + L - 1, B), ev, 2000, 2000 + L - 1)
    check("min shifts L=%d" % L, (r["run"], r["shifts_counted"]), want)
# an event in the list but invalid at shift 0 is still slid: event at position 2 is
# invalid at shift 0 and valid once moved; the other reading drops it.
ev = [FIRST + 2] + EV[:9]
r_all = S.sliding_test(tabB, ev, FIRST, LAST)
r_val = S.sliding_test(tabB, ev, FIRST, LAST, slide_only_valid=True)
check("invalid-at-0 event: n_valid", (r_all["n_valid"], r_val["n_valid"], r_all["T"], r_val["T"]), (9, 9, F(d), F(d)))
# at s=40 the 9 valid events land on event positions 60..380 (D=d each); the extra one
# lands on position 42 = e+22 (D=0).  Whole list: mean = 9d/10 < d.  Valid-only: mean = d.
check("whole list slid, s=40", S.mean_shift(tabB, S.slide(ev, FIRST, LAST, 40), 8), (F(9 * d, 10), 10))
check("valid-only slid, s=40", S.mean_shift(tabB, S.slide(ev[1:], FIRST, LAST, 40), 8), (F(d), 9))
# L = 440 = 11 x 40, so every s = 40, 80, ..., 400 keeps all nine on event positions while the
# extra event sits on a D = 0 position: whole list n_ge = 0, valid-only n_ge = 10.
check("the two readings differ", (r_all["n_ge"], r_val["n_ge"]), (0, 10))

# ------------------------------------------------- eruption lists, section 3
nh = {y: F(0) for y in range(501, 2001)}
for y, val in {1991: "10", 1249: "20", 1254: "20", 1255: "11", 1300: "10", 1303: "12", 1308: "9.99",
               1309: "50", 1500: "30", 1592: "10.01", 1600: "10", 1693: "10", 1700: "10", 1785: "10",
               1800: "10", 1834: "10", 1850: "10", 1894: "15", 1900: "10", 1905: "99"}.items():
    nh[y] = F(val)
ref, qual = S.qualifying_years(nh)
check("reference value", ref, F(10))
check("qualifying (>= reference, 9.99 excluded)", qual,
      [1249, 1254, 1255, 1300, 1303, 1309, 1500, 1592, 1600, 1693, 1700, 1785, 1800, 1834, 1850,
       1894, 1900, 1905, 1991])
# 1254: 1249 is five years before (out of window, still counts) -> dropped. 1255: 1254 -> dropped.
# 1303: 1300 -> dropped.  1309: 1303 is six years before -> kept.  1900: 1894 is six before -> kept.
keptK = S.kept_eruptions(qual, 1250, 1900)
check("kept, window 1250-1900", keptK,
      [1300, 1309, 1500, 1592, 1600, 1693, 1700, 1785, 1800, 1834, 1850, 1894, 1900])
check("kept, window 1370-1900", S.kept_eruptions(qual, 1370, 1900),
      [1500, 1592, 1600, 1693, 1700, 1785, 1800, 1834, 1850, 1894, 1900])
# S: 1290 ok; 1299 no (1300 = s+1); 1490 ok; 1582 ok; 1590 no (1592 = s+2); 1683 ok;
#    1690 ok (1693 = s+3); 1775 ok; 1790 no (1785 = s-5); 1824 ok; 1840 ok (1834 = s-6);
#    1884 ok; 1890 ok (1894 = s+4)
check("S, window 1250-1900", S.shifted_eruptions(keptK, qual, 1250, 1900),
      [1290, 1490, 1582, 1683, 1690, 1775, 1824, 1840, 1884, 1890])
check("S, window 1295-1900 (1290 falls out)", S.shifted_eruptions(S.kept_eruptions(qual, 1295, 1900), qual, 1295, 1900),
      [1490, 1582, 1683, 1690, 1775, 1824, 1840, 1884, 1890])
bad = dict(nh); bad[1991] = F(0)
raises("no positive 1991 value -> stop", S.StopAndAmend, S.qualifying_years, bad)
bad = dict(nh); del bad[1991]
raises("no 1991 row -> stop", S.StopAndAmend, S.qualifying_years, bad)

# ------------------------------------------------------------------- parsers
ky = ["# doc\r", "#\tmore\r", "age_CE\tDOY\tMDD\tsource\tref\r", "801\t\t\t\t-\r",
      "802\t92\t401\t4\tX Y\r", "803\t105\t415\t\tZ\r"]
check("kyoto parse", S.parse_kyoto(ky), ([801, 802, 803], {802: 92, 803: 105}))
raises("kyoto 4 fields", S.ParseError, S.parse_kyoto, ky + ["804\t99\t409\t1\r"])
raises("kyoto non-numeric day", S.ParseError, S.parse_kyoto, ky + ["804\t9x\t409\t1\t-\r"])
raises("kyoto decimal day", S.ParseError, S.parse_kyoto, ky + ["804\t99.5\t409\t1\t-\r"])
raises("kyoto repeated year", S.ParseError, S.parse_kyoto, ky + ["803\t99\t409\t1\t-\r"])
raises("kyoto wrong header", S.ParseError, S.parse_kyoto, ["# doc\r", "801\t\t\t\t-\r"])
bu = ["intro", "1370     99.9", "Year     Harvest date", "1370     27.0", "1371     -9.9", "1372",
      "1373      3.4", "1374    -13.0", "", "2. Summer Temperature reconstruction", "Year    temperature anomaly",
      "1370        -0.17"]
check("burgundy parse", S.parse_burgundy(bu),
      ([1370, 1371, 1372, 1373, 1374], {1370: 270, 1371: -99, 1373: 34, 1374: -130}))
raises("burgundy two decimals", S.ParseError, S.parse_burgundy, bu[:8] + ["1375     27.05"] + bu[8:])
raises("burgundy no decimal", S.ParseError, S.parse_burgundy, bu[:8] + ["1375     27"] + bu[8:])
raises("burgundy three fields", S.ParseError, S.parse_burgundy, bu[:8] + ["1375     27.0   x"] + bu[8:])
raises("burgundy junk", S.ParseError, S.parse_burgundy, bu[:8] + ["note"] + bu[8:])
raises("burgundy no end marker", S.ParseError, S.parse_burgundy, bu[:8])
er_head = ["title", "Year     NH       SH     Global  Revised?", ""]
rows = [" %d    0.00     0.00     0.00         " % y if y < 1000 else "%d    0.00     0.00     0.00         " % y
        for y in range(501, 2001)]
rows[1991 - 501] = "1991   15.05    15.05    30.10     "
rows[933 - 501] = " 933   31.83     0.00    31.83   ***"
got = S.parse_eruptions(er_head + rows)
check("eruptions parse", (len(got), got[1991], got[933], got[934]), (1500, F(1505, 100), F(3183, 100), F(0)))
raises("eruptions missing year", S.ParseError, S.parse_eruptions, er_head + rows[:-1])
raises("eruptions repeated year", S.ParseError, S.parse_eruptions, er_head + rows + [rows[5]])
raises("eruptions junk mark", S.ParseError, S.parse_eruptions, er_head + rows[:-1] + ["2000    0.00     0.00     0.00   **"])
raises("eruptions 3 fields", S.ParseError, S.parse_eruptions, er_head + rows[:-1] + ["2000    0.00     0.00"])

# ------------------------------------------------------------- outcome table
want = {}
for c1 in ("reject", "not reject", "not run"):
    for c2 in ("reject-later", "reject-earlier", "not reject", "not run"):
        want[(True, c1, c2)] = "INSTRUMENT_UNSAFE"
        if c1 == "not run":
            want[(False, c1, c2)] = "POSITIVE_CONTROL_NOT_RUN"
        elif c1 == "not reject":
            want[(False, c1, c2)] = "POSITIVE_CONTROL_MISSED"
want[(False, "reject", "reject-later")] = "CALIBRATED__KYOTO_LATER_AFTER_ERUPTIONS"
want[(False, "reject", "reject-earlier")] = "CALIBRATED__KYOTO_EARLIER_AFTER_ERUPTIONS"
want[(False, "reject", "not reject")] = "CALIBRATED__KYOTO_NO_DETECTED_SHIFT"
want[(False, "reject", "not run")] = "CALIBRATED__KYOTO_NOT_RUN"
check("24 combinations listed", len(want), 24)
for key, line in want.items():
    check("outcome %r" % (key,), S.outcome_line(*key), line)

# ----------------------------------------------------------- display helpers
check("dec_str", [S.dec_str(F(1, 3)), S.dec_str(F(-1, 3)), S.dec_str(F(2, 3), 2), S.dec_str(F(1505, 100), 2),
                  S.dec_str(F(1, 8), 2), S.dec_str(F(0))],
      ["0.333333", "-0.333333", "0.67", "15.05", "0.13", "0.000000"])

# ------------------------------------------------- end to end on a made-up set
# Burgundy-like record (tenths) on 1370..1900 and Kyoto-like on 1250..1900, flat, with a
# planted shift at the kept eruption years of a made-up eruption table: exercises
# analyse(), the Holm families and the outcome line together.
nh2 = {y: F(0) for y in range(501, 2001)}
nh2[1991] = F("15.05")
erupt = [1400 + 37 * i for i in range(13)]            # 1400 .. 1844, 37 years apart
for y in erupt:
    nh2[y] = F("20")
recs = {"burgundy": {"values": {y: 250 for y in range(1370, 2004)}, "scale": 10, "first": 1370, "last": 1900},
        "kyoto": {"values": {y: 100 for y in range(1250, 2011)}, "scale": 1, "first": 1250, "last": 1900}}
for y in erupt:
    for o in (0, 1):
        recs["burgundy"]["values"][y + o] += 40       # 4.0 days later
    for o in (1, 2):
        recs["kyoto"]["values"][y + o] -= 3           # 3 days earlier
res = S.analyse(recs, nh2)
check("e2e V", (res["records"]["burgundy"]["event_lists"]["V"], res["records"]["kyoto"]["event_lists"]["V"]),
      (erupt, erupt))
check("e2e S", res["records"]["kyoto"]["event_lists"]["S"], [y - 10 for y in erupt])
check("e2e T C1 in days", res["tests"]["C1"]["T_days"], F(4))
check("e2e T C2 in days", res["tests"]["C2"]["T_days"], F(-3))
# No other shift puts all 13 events on bump positions (37-year spacing, shifts that are a
# multiple of 37 push at least one event off the end of the eruption run), and T_s = T_obs
# needs every valid event on an event year, so n_ge = 0 for C1 and n_le = 0 for C2.
check("e2e C1 counts", (res["tests"]["C1"]["n_ge"], res["tests"]["C1"]["shifts_counted"]), (0, 526))
check("e2e C1 p", res["tests"]["C1"]["p_later"], F(1, 527))
check("e2e C2 counts", (res["tests"]["C2"]["n_le"], res["tests"]["C2"]["shifts_counted"]), (0, 646))
check("e2e C2 p", (res["tests"]["C2"]["p_earlier"], res["tests"]["C2"]["p_two_sided"]), (F(1, 647), F(2, 647)))
# Holm in the confirmatory family: sorted 1/527 (C1), 2/647 (C2) -> 2/527, max(2/527, 2/647) = 2/527
check("e2e Holm", (res["tests"]["C1"]["p_holm"], res["tests"]["C2"]["p_holm"]), (F(2, 527), F(2, 527)))
check("e2e states", (res["C1_state"], res["C2_state"]), ("reject", "reject-earlier"))
check("e2e outcome if no control fires",
      res["outcome"] == ("INSTRUMENT_UNSAFE" if res["controls_fire"] else "CALIBRATED__KYOTO_EARLIER_AFTER_ERUPTIONS"), True)

print("%d checks, %d failed" % (COUNT[0], len(FAILS)))
sys.exit(1 if FAILS else 0)
