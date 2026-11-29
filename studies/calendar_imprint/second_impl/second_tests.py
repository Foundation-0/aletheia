#!/usr/bin/env python3
"""second_tests.py -- checks of second.py.

Run as:   python3 -I -B second_tests.py [DATA_DIR [OUTPUT_JSON [--full[=NUMBERS]]]]

Part 1 (always): checks whose expected answer was worked out by hand, with a
calculator (bc) that is not second.py, or taken from independent facts
(calendar dates, weekdays, eclipses, equinoxes).  No expected answer in part 1
was obtained by running a function of second.py.

Part 2 (with DATA_DIR): cross-checks of second.py against a small, separately
written re-dating routine in this file, on the real records, for the first few
rounds of each test.  These are agreement checks, not hand-worked answers.

Part 3 (with OUTPUT_JSON): the output file is re-derived line by line from its
own profiles and counts by separately written code.

Part 4 (with a fourth argument --full or --full=1,5,9): the count over all
20,000 rounds of each named test, under each rule, is made again by the
separately written routine and compared with the count in the output file.

Nothing about the real records is printed when the checks pass.
No assert statements are used: a failed check is counted and the exit code is 1.
"""

import importlib.util
import json
import math
import os
import sys
from fractions import Fraction

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location('second', os.path.join(HERE, 'second.py'))
second = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(second)

COUNTS = {'hand': 0, 'cross': 0, 'file': 0, 'full': 0, 'failed': 0}
FAILED = []


def check(kind, name, got, expected):
    COUNTS[kind] += 1
    if got != expected or type(got) is not type(expected):
        COUNTS['failed'] += 1
        FAILED.append(name)
        sys.stdout.write('FAIL %s\n' % (name,))


def check_true(kind, name, condition):
    check(kind, name, bool(condition), True)


def check_raises(kind, name, function):
    COUNTS[kind] += 1
    try:
        function()
    except second.PlanError:
        return
    COUNTS['failed'] += 1
    FAILED.append(name)
    sys.stdout.write('FAIL %s (no refusal)\n' % (name,))


# ============================================================================
# Part 1: hand-worked answers and independent facts
# ============================================================================

def part1_julian_day_numbers():
    # Dates whose Julian Day Number is a matter of record.
    facts = [
        ((2000, 1, 1), 2451545),    # J2000 epoch day
        ((1970, 1, 1), 2440588),    # Unix epoch day
        ((1858, 11, 17), 2400001),  # Modified Julian Date 0 is JD 2400000.5
        ((1582, 10, 15), 2299161),  # first day of the Gregorian calendar
        ((1900, 1, 1), 2415021),
        ((1, 1, 1), 1721426),       # Rata Die 1
        ((2000, 3, 1), 2451605),    # 2451545 + 31 + 29
        ((2000, 3, 20), 2451624),   # 2451605 + 19
        ((1600, 1, 1), 2305448),    # 2299161 + 78 days to 1583-01-01, + 17*365 + 4
        ((812, 1, 1), 2017637),     # 1721426 + 811*365 + (202 - 8 + 2); also Julian 2017641 less 4
        ((1873, 1, 1), 2405160),    # 2415021 - (27*365 + 6)
        ((2026, 11, 29), 2461374),  # 2451545 + 26*365 + 7 + 332
        ((2000, 12, 31), 2451910),  # 2451545 + 365
        ((1899, 12, 31), 2415020),
    ]
    for (y, m, d), expected in facts:
        check('hand', 'JDN %04d-%02d-%02d' % (y, m, d), second.jdn(y, m, d), expected)
    # reference day of K: the day before 1 January
    check('hand', 'ref_K(2001) is 2000-12-31', second.ref_K(2001), 2451910)
    check('hand', 'ref_K(2000)+60 is 2000-02-29', second.ref_K(2000) + 60, 2451604)
    check('hand', 'ref_K(1900)+60 is 1900-03-01', second.ref_K(1900) + 60, 2415021 + 59)
    check('hand', 'ref_K(1)+1 is 0001-01-01', second.ref_K(1) + 1, 1721426)
    # first-frozen reference day of F: 21 March
    check('hand', 'ref_F_first_frozen(2000)', second.ref_F_first_frozen(2000), 2451625)
    check('hand', 'ref_F_first_frozen(1900)', second.ref_F_first_frozen(1900), 2415021 + 59 + 20)


def part1_leap_and_day_of_year():
    for year, expected in [(1000, False), (1500, False), (1700, False), (1800, False),
                           (1900, False), (1600, True), (2000, True), (800, True),
                           (812, True), (815, False), (2010, False), (2008, True)]:
        check('hand', 'leap %d' % (year,), second.is_leap(year), expected)
    facts = [((2000, 12, 31), 366), ((1900, 12, 31), 365), ((1900, 3, 1), 60),
             ((2000, 3, 1), 61), ((812, 4, 1), 92), ((815, 4, 15), 105),
             ((1000, 4, 15), 105), ((2000, 4, 15), 106), ((2001, 1, 1), 1),
             ((1999, 7, 4), 185)]
    for (y, m, d), expected in facts:
        check('hand', 'day of year %d-%d-%d' % (y, m, d), second.day_of_year(y, m, d), expected)
    check_raises('hand', 'no 29 February 1900', lambda: second.day_of_year(1900, 2, 29))
    check_raises('hand', 'no month 13', lambda: second.day_of_year(1900, 13, 1))
    check_raises('hand', 'no 31 April', lambda: second.day_of_year(2001, 4, 31))


def part1_weekdays():
    # class of the week cycle: 0 is Monday
    facts = [
        ((2000, 1, 1), 5),    # Saturday
        ((1969, 7, 20), 6),   # Sunday, first Moon landing
        ((2001, 9, 11), 1),   # Tuesday
        ((1873, 1, 1), 2),    # Wednesday, Japan's first Gregorian day
        ((1900, 1, 1), 0),    # Monday
        ((1815, 6, 18), 6),   # Sunday, Waterloo
        ((2026, 11, 29), 6),  # Sunday, the day the plan was written
        ((1753, 3, 1), 3),    # Thursday, Sweden's first New Style day
        ((1945, 5, 8), 1),    # Tuesday
        ((1989, 11, 9), 3),   # Thursday
        ((1963, 11, 22), 4),  # Friday
        ((1776, 7, 4), 3),    # Thursday
        ((1582, 10, 15), 4),  # Friday
    ]
    for (y, m, d), expected in facts:
        check('hand', 'weekday %04d-%02d-%02d' % (y, m, d),
              second.cycle_class('W', second.jdn(y, m, d)), expected)


def part1_plain_cycles():
    # 2451545 = 245154*10 + 5 = 204295*12 + 5 = 222867*11 + 8 = 188580*13 + 5
    check('hand', 'S of 2451545', second.cycle_class('S', 2451545), 5)
    check('hand', 'B of 2451545', second.cycle_class('B', 2451545), 5)
    check('hand', 'X11 of 2451545', second.cycle_class('X11', 2451545), 8)
    check('hand', 'X13 of 2451545', second.cycle_class('X13', 2451545), 5)
    check_true('hand', 'literal divisions for the four lines above',
               245154 * 10 + 5 == 2451545 and 204295 * 12 + 5 == 2451545
               and 222867 * 11 + 8 == 2451545 and 188580 * 13 + 5 == 2451545)
    check('hand', 'class counts', dict(second.CLASSES),
          {'W': 7, 'S': 10, 'B': 12, 'L': 8, 'X11': 11, 'X13': 13})
    check_raises('hand', 'unknown cycle refused', lambda: second.cycle_class('Z', 1))


def part1_random_sequence():
    # Hand arithmetic (long multiplication done with bc, not with second.py).
    # Seed 0: s1 = the increment; s2 = (s1*a + c) mod 2^64.
    a = 6364136223846793005
    c = 1442695040888963407
    check_true('hand', 'hand working, seed 0, first output',
               167951807 * 2 ** 33 <= c < 167951808 * 2 ** 33)
    check_true('hand', 'hand working, seed 0, second state',
               c * a + c == 497730533529282336 * 2 ** 64 + 1876011003808476466
               and 1876011003808476466 < 2 ** 64)
    check_true('hand', 'hand working, seed 0, second output',
               218396424 * 2 ** 33 <= 1876011003808476466 < 218396425 * 2 ** 33)
    seq = second.Sequence(0)
    check('hand', 'seed 0 output 1', seq.output(), 167951807)
    check('hand', 'seed 0 state 1', seq.state, 1442695040888963407)
    check('hand', 'seed 0 output 2', seq.output(), 218396424)
    check('hand', 'seed 0 state 2', seq.state, 1876011003808476466)
    check('hand', 'seed 0 output 3', seq.output(), 1299921937)
    # Seed 1: s1 = a + c = 7806831264735756412 (no wrap);
    # s2 = (s1*a + c) = 2693360814615201578 * 2^64 + 9396908728118811419.
    check_true('hand', 'hand working, seed 1',
               a + c == 7806831264735756412
               and 7806831264735756412 * a + c
               == 2693360814615201578 * 2 ** 64 + 9396908728118811419
               and 908834774 * 2 ** 33 <= 7806831264735756412 < 908834775 * 2 ** 33
               and 1093944153 * 2 ** 33 <= 9396908728118811419 < 1093944154 * 2 ** 33)
    seq = second.Sequence(1)
    check('hand', 'seed 1 output 1', seq.output(), 908834774)
    check('hand', 'seed 1 output 2', seq.output(), 1093944153)
    # the other reading (output before the step) is a switch, off by default
    seq = second.Sequence(0, output_before_step=True)
    check('hand', 'alt reading: seed 0 gives 0 first', seq.output(), 0)
    check('hand', 'alt reading: then 167951807', seq.output(), 167951807)

    # Drawing below k.  A state built so the first output is 2^31 - 1, which is
    # not below limit for k = 5 (limit 2147483645) or k = 6 (limit 2147483646).
    # s0 = (2^64 - 1 - c) * a^-1 mod 2^64, with a^-1 = 13877824140714322085.
    s0 = 15635871386175874928
    check_true('hand', 'hand working, built state gives all ones',
               (a * 13877824140714322085) % 2 ** 64 == 1
               and (s0 * a + c) % 2 ** 64 == 2 ** 64 - 1)
    # the state after all ones is (c - a) mod 2^64 = 13525302890751722018, output 1574552488
    check_true('hand', 'hand working, state after all ones',
               c - a + 2 ** 64 == 13525302890751722018
               and 1574552488 * 2 ** 33 <= 13525302890751722018 < 1574552489 * 2 ** 33
               and 1574552488 == 5 * 314910497 + 3 and 1574552488 == 6 * 262425414 + 4)
    seq = second.Sequence(s0)
    check('hand', 'below 5 rejects 2147483647 (would give 2), returns 3', seq.below(5), 3)
    check('hand', 'two outputs were used', seq.state, 13525302890751722018)
    seq = second.Sequence(s0)
    check('hand', 'below 6 rejects 2147483647 (would give 1), returns 4', seq.below(6), 4)
    # First output exactly equal to limit for k = 3 (2147483646): rejected.
    # s0 = (2147483646 * 2^33 - c) * a^-1 mod 2^64; the next output is 1893187429 = 3*631062476 + 1.
    s0 = 14924105777484615701
    check_true('hand', 'hand working, output equal to limit',
               (s0 * a + c) % 2 ** 64 == 2147483646 * 2 ** 33
               and (2147483646 * 2 ** 33 * a + c) % 2 ** 64 == 16262356189657399631
               and 1893187429 * 2 ** 33 <= 16262356189657399631 < 1893187430 * 2 ** 33
               and 1893187429 == 3 * 631062476 + 1 and (2 ** 31 // 3) * 3 == 2147483646)
    seq = second.Sequence(s0)
    check('hand', 'below 3 rejects an output equal to limit (would give 0), returns 1',
          seq.below(3), 1)
    # First output equal to limit - 1 for k = 3: accepted, 2147483645 = 3*715827881 + 2.
    s0 = 14456115480482106578
    check_true('hand', 'hand working, output one below limit',
               (s0 * a + c) % 2 ** 64 == 2147483645 * 2 ** 33 + 12345
               and 2147483645 == 3 * 715827881 + 2)
    seq = second.Sequence(s0)
    check('hand', 'below 3 accepts limit - 1, returns 2', seq.below(3), 2)
    check('hand', 'one output was used', seq.state, 2147483645 * 2 ** 33 + 12345)
    # k = 1 always gives 0; k = 2^31 gives the output itself
    seq = second.Sequence(0)
    check('hand', 'below 1', seq.below(1), 0)
    seq = second.Sequence(0)
    check('hand', 'below 2^31', seq.below(2 ** 31), 167951807)

    # Shuffles traced by hand.  Seed 2 outputs: 1649717740, 1969491882, 1484760456, 782780504
    # (mod 3, mod 2, mod 3, mod 2) = (1, 0, 0, 0).
    check_true('hand', 'hand working, seed 2 residues',
               1649717740 == 3 * 549905913 + 1 and 1969491882 % 2 == 0
               and 1484760456 == 3 * 494920152 and 782780504 % 2 == 0)
    seq = second.Sequence(2)
    first = [0, 1, 2]
    seq.shuffle(first)      # i=2: j=1 -> [0,2,1]; i=1: j=0 -> [2,0,1]
    check('hand', 'seed 2, first shuffle of three', first, [2, 0, 1])
    other = [0, 1, 2]
    seq.shuffle(other)      # i=2: j=0 -> [2,1,0]; i=1: j=0 -> [1,2,0]
    check('hand', 'seed 2, second shuffle of three', other, [1, 2, 0])
    check('hand', 'seed 2, four outputs used', seq.state, 6724033332004656598)
    # Seed 7 outputs mod 2: 0, 1, 1, 1 ...
    seq = second.Sequence(7)
    pair = ['x', 'y']
    seq.shuffle(pair)       # j = 0: swap
    check('hand', 'seed 7, shuffle of two, first', pair, ['y', 'x'])
    seq.shuffle(pair)       # j = 1: no swap
    check('hand', 'seed 7, shuffle of two, second', pair, ['y', 'x'])
    # lists of length 0 and 1 use no output
    seq = second.Sequence(5)
    one = [9]
    seq.shuffle(one)
    none = []
    seq.shuffle(none)
    check('hand', 'no output for short lists', (seq.state, one, none), (5, [9], []))
    check_raises('hand', 'state must be 64-bit', lambda: second.Sequence(2 ** 64))


def part1_statistic():
    check('hand', 'R m=2', second.statistic_R([3, 1], [2, 0], 2), 8)
    check('hand', 'R m=3 opposite', second.statistic_R([2, 1, 0], [0, 1, 2], 3), -18)
    check('hand', 'R m=7 shared hole',
          second.statistic_R([1, 1, 1, 1, 1, 1, 0], [2, 2, 2, 2, 2, 2, 0], 7), 84)
    check('hand', 'R even half A', second.statistic_R([5, 5, 5, 5], [9, 0, 1, 2], 4), 0)
    check('hand', 'R m=7 small', second.statistic_R([1, 2, 1, 0, 0, 0, 0], [0, 0, 3, 1, 1, 0, 0], 7), 7)
    check('hand', 'R m=7 small moved',
          second.statistic_R([1, 0, 0, 0, 0, 3, 0], [0, 0, 0, 0, 0, 4, 1], 7), 448)
    check('hand', 'R empty half', second.statistic_R([0, 0], [4, 1], 2), 0)
    check_raises('hand', 'R wrong length refused', lambda: second.statistic_R([1, 2], [1, 2, 3], 3))


def part1_tiny_permutation_tests():
    # Reference days by hand: 31 December of 2000 .. 2005.
    # 2451545 is Saturday 2000-01-01, so 2000-12-31 is 2451910, a Sunday (class 6).
    ref = {2001: 2451910, 2002: 2452275, 2003: 2452640, 2004: 2453005,
           2005: 2453371, 2006: 2453736}
    check('hand', 'hand reference days, weekdays',
          [ref[y] % 7 for y in (2001, 2002, 2003, 2004, 2005, 2006)], [6, 0, 1, 2, 4, 5])

    # --- Two years in each half, seed 7.
    # Half A: 2001 holds [1], 2003 holds [1, 2].   Half B: 2002 holds [3, 3], 2004 holds [6].
    # Own years:   a = [1,0,1,1,0,0,0]   b = [0,1,0,2,0,0,0]   R = 49*2 - 7*3*3 = 35
    # A swapped:   a = [1,1,1,0,0,0,0]                          R with b      = -14
    # B swapped:                         b = [0,0,0,0,0,2,1]   R with either = -63
    # Draws below 2 from seed 7: 0,1,1,1,1,1,0,0,1,0 ; 0 swaps the pair, 1 leaves it.
    # Round 1: A swaps, B stays      -> -14
    # Round 2: A stays swapped, B id -> -14
    # Round 3: the same              -> -14
    # Round 4: A swaps back, B swaps -> -63
    # Round 5: A stays, B swaps back ->  35
    bundles = {2001: [1], 2003: [1, 2], 2002: [3, 3], 2004: [6]}
    trace = []
    res = second.permutation_test(bundles, lambda y: ref[y], 'W', 5, 7,
                                  enforce_minimum=False, trace=trace)
    check('hand', 'tiny 2+2: profile A', res['profile_A'], [1, 0, 1, 1, 0, 0, 0])
    check('hand', 'tiny 2+2: profile B', res['profile_B'], [0, 1, 0, 2, 0, 0, 0])
    check('hand', 'tiny 2+2: R', res['R'], 35)
    check('hand', 'tiny 2+2: R of each round', trace, [-14, -14, -14, -63, 35])
    check('hand', 'tiny 2+2: count over 5 rounds', res['count_at_least'], 1)
    check('hand', 'tiny 2+2: p over 5 rounds', res['p'], Fraction(2, 6))
    check('hand', 'tiny 2+2: sizes',
          (res['years_A'], res['years_B'], res['records_A'], res['records_B']), (2, 2, 3, 3))
    res = second.permutation_test(bundles, lambda y: ref[y], 'W', 4, 7, enforce_minimum=False)
    check('hand', 'tiny 2+2: count over 4 rounds', res['count_at_least'], 0)
    check('hand', 'tiny 2+2: p over 4 rounds', res['p'], Fraction(1, 5))

    # --- Three years in each half, seed 2, one round: tells "bundle i goes to year list[i]"
    # from "year i receives bundle list[i]".
    # Half A: 2001 [1], 2003 [1], 2005 [4, 4];  half B: 2002 [3], 2004 [0, 0, 0], 2006 [6].
    # Own years: a = [1,2,1,0,0,0,0], b = [0,0,3,1,1,0,0], R = 49*3 - 7*4*5 = 7.
    # Seed 2 shuffles: A list [2,0,1], B list [1,2,0].
    # Plan's reading: A bundles go 2001->2005, 2003->2001, 2005->2003: a = [1,0,0,0,0,3,0]
    #                 B bundles go 2002->2004, 2004->2006, 2006->2002: b = [0,0,0,0,0,4,1]
    #                 R = 49*12 - 140 = 448, at least 7, so the count is 1 and p = 2/2.
    # Other reading:  a = [0,0,1,2,0,1,0], b = [3,2,0,0,0,0,0], R = -140, count 0, p = 1/2.
    bundles = {2001: [1], 2003: [1], 2005: [4, 4], 2002: [3], 2004: [0, 0, 0], 2006: [6]}
    trace = []
    res = second.permutation_test(bundles, lambda y: ref[y], 'W', 1, 2,
                                  enforce_minimum=False, trace=trace)
    check('hand', 'tiny 3+3: profiles',
          (res['profile_A'], res['profile_B']), ([1, 2, 1, 0, 0, 0, 0], [0, 0, 3, 1, 1, 0, 0]))
    check('hand', 'tiny 3+3: R', res['R'], 7)
    check('hand', 'tiny 3+3: R of the round', trace, [448])
    check('hand', 'tiny 3+3: count and p', (res['count_at_least'], res['p']), (1, Fraction(1)))
    trace = []
    res = second.permutation_test(bundles, lambda y: ref[y], 'W', 1, 2,
                                  enforce_minimum=False, trace=trace, inverse=True)
    check('hand', 'tiny 3+3, other reading (switch): R of the round', trace, [-140])
    check('hand', 'tiny 3+3, other reading (switch): p', res['p'], Fraction(1, 2))

    # --- Every year of a half holds the same bundle: a permutation changes nothing, so
    # every round gives exactly the observed R and the count is the number of rounds.
    for code in ('W', 'S', 'B', 'L', 'X11', 'X13'):
        bundles = {}
        for year in range(1801, 1827, 2):          # 13 odd years, 4 records each
            bundles[year] = [10, 20, 30, 45]
        for year in range(1802, 1826, 2):          # 12 even years, 4 records each
            bundles[year] = [5, 6, 7, 100]
        res = second.permutation_test(bundles, second.ref_K, code, 300, 12345)
        check('hand', 'identical bundles, cycle %s: count is all rounds' % (code,),
              (res['run'], res['count_at_least'], res['p'], res['years_A'], res['years_B'],
               res['records_A'], res['records_B']),
              (True, 300, Fraction(1), 13, 12, 52, 48))

    # --- The rule for running a test: 12 years and 40 records in each half.
    def sized(n_odd, per_odd, n_even, per_even):
        made = {}
        for index in range(n_odd):
            made[1801 + 2 * index] = list(range(per_odd))
        for index in range(n_even):
            made[1802 + 2 * index] = list(range(per_even))
        return second.permutation_test(made, second.ref_K, 'W', 3, 1)['run']
    check('hand', 'run with 12 years and 48 records each', sized(12, 4, 12, 4), True)
    check('hand', 'not run with 11 odd years', sized(11, 4, 12, 4), False)
    check('hand', 'not run with 11 even years', sized(12, 4, 11, 4), False)
    check('hand', 'not run with 39 odd records', sized(13, 3, 12, 4), False)
    check('hand', 'run with 40 records in each half', sized(20, 2, 20, 2), True)
    check('hand', 'not run with 38 even records', sized(20, 2, 19, 2), False)

    # --- A year with records in one group only is not a year of another group.
    a_half, b_half = second.split_years({1801: [1], 1804: [2], 1803: [3]})
    check('hand', 'halves by parity, ascending', (a_half, b_half), ([1801, 1803], [1804]))
    a_half, b_half = second.split_years({1801: [1], 1804: [2]}, span=(1800, 1805))
    check('hand', 'halves, other reading (switch): every calendar year',
          (a_half, b_half), ([1801, 1803, 1805], [1800, 1802, 1804]))


def part1_holm():
    f = Fraction
    check('hand', 'Holm three values',
          second.holm([f(1, 100), f(1, 25), f(3, 100)]), [f(3, 100), f(3, 50), f(3, 50)])
    check('hand', 'Holm ties at the edge',
          second.holm([f(1, 60), f(1, 60), f(1)]), [f(1, 20), f(1, 20), f(1)])
    check('hand', 'Holm capped at one',
          second.holm([f(1, 2), f(9, 10), f(1, 2)]), [f(1), f(1), f(1)])
    check('hand', 'Holm single value', second.holm([f(1, 30)]), [f(1, 30)])
    check('hand', 'Holm nine values',
          second.holm([f(1)] * 4 + [f(2, 20001)] + [f(1)] * 4)[4], f(18, 20001))
    check('hand', 'Holm keeps order', second.holm([f(1, 5), f(1, 1000), f(1, 50)]),
          [f(1, 5), f(3, 1000), f(1, 25)])
    # firing: adjusted p at most 1/20
    made = [{'family': 'main', 'run': True, 'p': f(1, 60)},
            {'family': 'main', 'run': True, 'p': f(1, 60)},
            {'family': 'main', 'run': True, 'p': f(1)},
            {'family': 'control', 'run': True, 'p': f(1, 39)},
            {'family': 'control', 'run': True, 'p': f(1, 2)}]
    second.adjust_families(made, False)
    check('hand', 'fires at exactly 1/20, not at 2/39',
          [res['fires'] for res in made], [True, True, False, False, False])


def part1_outcome():
    def made(fires):
        out = []
        for number, name, group, code, family in second.TESTS:
            out.append({'name': name, 'family': family, 'fires': name in fires})
        return out
    check('hand', 'outcome: a control fires', second.outcome(made({'P1', 'C7'}))['line'], 'CONTROL_FIRED')
    check('hand', 'outcome: control fires, P1 does not',
          second.outcome(made({'C12'}))['outcome'], 'CONTROL_FIRED')
    check('hand', 'outcome: P1 missed', second.outcome(made({'Q5'}))['line'], 'POSITIVE_CONTROL_MISSED')
    check('hand', 'outcome: nothing fires', second.outcome(made(set()))['line'], 'POSITIVE_CONTROL_MISSED')
    got = second.outcome(made({'P1', 'Q1', 'Q7'}))
    check('hand', 'outcome: valid', got['outcome'], 'PROCEDURE_VALID')
    check('hand', 'outcome: open tests', got['open_tests'],
          {'Q1': 'DETECTED', 'Q2': 'NOT_DETECTED', 'Q3': 'NOT_DETECTED', 'Q4': 'NOT_DETECTED',
           'Q5': 'NOT_DETECTED', 'Q6': 'NOT_DETECTED', 'Q7': 'DETECTED', 'Q8': 'NOT_DETECTED'})
    # the table of tests, copied by hand from section 6
    table = [(n, name, group, code) for (n, name, group, code, family) in second.TESTS]
    check('hand', 'table of tests', table, [
        (1, 'P1', 'F_act', 'W'), (2, 'Q1', 'F_nat', 'W'), (3, 'Q2', 'F_sow', 'L'),
        (4, 'Q3', 'F_nat', 'L'), (5, 'Q4', 'K_old', 'W'), (6, 'Q5', 'K_old', 'S'),
        (7, 'Q6', 'K_old', 'B'), (8, 'Q7', 'K_old', 'L'), (9, 'Q8', 'K_new', 'W'),
        (10, 'C1', 'F_act', 'S'), (11, 'C2', 'F_act', 'B'), (12, 'C3', 'F_act', 'X11'),
        (13, 'C4', 'F_act', 'X13'), (14, 'C5', 'F_nat', 'S'), (15, 'C6', 'F_nat', 'B'),
        (16, 'C7', 'F_nat', 'X11'), (17, 'C8', 'F_nat', 'X13'), (18, 'C9', 'K_old', 'X11'),
        (19, 'C10', 'K_old', 'X13'), (20, 'C11', 'K_new', 'X11'), (21, 'C12', 'K_new', 'X13')])
    check('hand', 'families', [family for (n, name, g, c, family) in second.TESTS],
          ['main'] * 9 + ['control'] * 12)
    check('hand', 'rounds, seed base, level',
          (second.ROUNDS, second.SEED_BASE, second.LEVEL), (20000, 20261130000, Fraction(1, 20)))


def part1_equinox():
    f = Fraction
    # exact values of the polynomial worked by hand
    check('hand', 'JDE 2000', second.equinox_jde(2000), f(245162380984, 100000))
    check('hand', 'JDE 3000', second.equinox_jde(3000), f('2816866.23089'))
    check('hand', 'JDE 1000', second.equinox_jde(1000), f('2086381.49103'))
    check('hand', 'JDE 1500', second.equinox_jde(1500), f('2269002.636220625'))
    check('hand', 'floor of 7/2', second.floor_fraction(f(7, 2)), 3)
    check('hand', 'floor of -1/2', second.floor_fraction(f(-1, 2)), -1)
    check('hand', 'floor of 5', second.floor_fraction(f(5)), 5)
    # March equinoxes of record (Universal Time), then 1 h 40 min ahead for the civil day:
    # 1999 Mar 21 01:46   2000 Mar 20 07:35   2003 Mar 21 01:00   2007 Mar 21 00:07
    # 2010 Mar 20 17:32   2020 Mar 20 03:50   2024 Mar 20 03:06
    facts = [(1999, 21, 1, 46), (2000, 20, 7, 35), (2003, 21, 1, 0), (2007, 21, 0, 7),
             (2010, 20, 17, 32), (2020, 20, 3, 50), (2024, 20, 3, 6)]
    for year, day, hour, minute in facts:
        check('hand', 'equinox day %d' % (year,), second.ref_F_amended(year), second.jdn(year, 3, day))
        check('hand', 'equinox day of March %d' % (year,),
              second.march_day(year, second.ref_F_amended(year)), day)
        true_jd = f(second.jdn(year, 3, day)) - f(1, 2) + f(hour * 60 + minute, 1440)
        gap = second.equinox_jde(year) - true_jd
        if gap < 0:
            gap = -gap
        check_true('hand', 'mean equinox within 20 minutes of the true one, %d' % (year,),
                   gap < f(20, 1440))
    # What the plan itself says the rule gives (Amendment 1, B1), for 1750 to 1875.
    days = {}
    for year in range(1750, 1876):
        days.setdefault(second.march_day(year, second.ref_F_amended(year)), []).append(year)
    check('hand', 'plan: 19 March in 1788, 1792, 1796', days.get(19), [1788, 1792, 1796])
    check('hand', 'plan: 21 March in 39 years', len(days.get(21, [])), 39)
    check('hand', 'plan: 20 March in the rest', len(days.get(20, [])), 126 - 39 - 3)
    check('hand', 'plan: no other day', sorted(days), [19, 20, 21])
    near = [year for year in range(1753, 1876) if second.minutes_from_local_midnight(year) < 40]
    check('hand', 'plan: six years within 40 minutes of local midnight',
          near, [1755, 1788, 1817, 1821, 1850, 1854])
    # 2000: 0.30984 day after midnight UT is 446.1696 min; plus 100 min; from local midnight
    check('hand', 'minutes from local midnight, 2000',
          second.minutes_from_local_midnight(2000), f('0.30984') * 1440 + 100)


def part1_lunar():
    m = second.LUNAR_M
    check('hand', 'lunar constants', (m, second.LUNAR_EPOCH), (29530588861, 2451550097660000))
    # by hand: day 2451550 is 0.09766 day before the mean new moon
    check('hand', 'age on 2451550', second.lunar_age(2451550), 29530588861 - 97660000)
    check('hand', 'bin on 2451550', second.cycle_class('L', 2451550), 7)
    check('hand', 'age on 2451551', second.lunar_age(2451551), 902340000)
    check('hand', 'bin on 2451551', second.cycle_class('L', 2451551), 0)
    check('hand', 'bin on 2451553 (age 2.90 d)', second.cycle_class('L', 2451553), 0)
    check('hand', 'bin on 2451554 (age 3.90 d)', second.cycle_class('L', 2451554), 1)
    check('hand', 'bin on 2451565 (age 14.90 d)', second.cycle_class('L', 2451565), 4)
    # 2017-08-21 is day 2457987: 6436902340000 = 217*M + 28764557163
    check_true('hand', 'hand working, 2017-08-21',
               2457987 * 10 ** 9 - 2451550097660000 == 6436902340000
               and 217 * 29530588861 + 28764557163 == 6436902340000)
    check('hand', 'age on 2017-08-21', second.lunar_age(second.jdn(2017, 8, 21)), 28764557163)
    # Solar eclipses happen at new moon: the day's mean age is within 1.2 days of 0
    # (0.6 day mean-to-true, 0.5 day noon-to-instant), so the bin is 7 or 0.
    solar = [(1999, 8, 11), (2017, 8, 21), (2024, 4, 8), (1919, 5, 29), (2009, 7, 22),
             (1991, 7, 11), (2006, 3, 29), (1851, 7, 28), (1869, 8, 7), (1806, 6, 16),
             (1878, 7, 29)]
    for y, mo, d in solar:
        day_number = second.jdn(y, mo, d)
        age = second.lunar_age(day_number)
        signed = age if 2 * age < m else age - m
        if signed < 0:
            signed = -signed
        check_true('hand', 'solar eclipse %04d-%02d-%02d near age 0' % (y, mo, d),
                   signed <= 1200000000)
        check_true('hand', 'solar eclipse %04d-%02d-%02d in bin 7 or 0' % (y, mo, d),
                   second.cycle_class('L', day_number) in (7, 0))
    # Lunar eclipses happen at full moon: within 1.2 days of half a month, bin 3 or 4.
    lunar = [(2018, 7, 27), (2019, 1, 21), (2015, 9, 28), (2022, 11, 8), (2000, 1, 21),
             (2025, 3, 14), (2021, 5, 26), (2010, 12, 21), (2014, 4, 15)]
    for y, mo, d in lunar:
        day_number = second.jdn(y, mo, d)
        gap = 2 * second.lunar_age(day_number) - m
        if gap < 0:
            gap = -gap
        check_true('hand', 'lunar eclipse %04d-%02d-%02d near half month' % (y, mo, d),
                   gap <= 2 * 1200000000)
        check_true('hand', 'lunar eclipse %04d-%02d-%02d in bin 3 or 4' % (y, mo, d),
                   second.cycle_class('L', day_number) in (3, 4))
    # every bin is reached and no other value, over two months
    seen = sorted(set(second.cycle_class('L', 2451545 + index) for index in range(60)))
    check('hand', 'eight bins', seen, [0, 1, 2, 3, 4, 5, 6, 7])


def part1_readers():
    # --- K
    k_lines = [
        '# comment',
        'age_CE\tDOY\tMDD\tsource\tref',
        '801\t\t\t\t-',
        '812\t92\t401\t1\tA',          # leap year: 31+29+31+1
        '815\t105\t415\t1\tB',
        '902\t102\t412\t11\tEST',      # dropped: source 11
        '1872\t100\t409\t3\tC',        # leap year
        '1873\t100\t410\t3\tD',
        '2009\t95\t405\t\tNEWS',       # empty source code: kept
        '1900\t60\t301\t4\tE\textra',  # six fields
        '',
    ]
    records, notes = second.read_K(k_lines, set())
    check('hand', 'K reader: records', records,
          [(812, 92), (815, 105), (1872, 100), (1873, 100), (2009, 95), (1900, 60)])
    check('hand', 'K reader: counts',
          (notes['data_rows'], notes['rows_dropped_source_11'], notes['rows_with_empty_source']),
          (7, 1, 1))
    records, notes = second.read_K(k_lines, {'dropnosource'})
    check('hand', 'K reader, switch dropnosource', len(records), 5)
    check_raises('hand', 'K refuses 1900 day 61 as 1 March',
                 lambda: second.read_K(['1900\t61\t301\t1\tX'], set()))
    check_raises('hand', 'K refuses 29 February 1900',
                 lambda: second.read_K(['1900\t60\t229\t1\tX'], set()))
    check_raises('hand', 'K refuses 2000 day 60 as 1 March',
                 lambda: second.read_K(['2000\t60\t301\t1\tX'], set()))
    check_raises('hand', 'K refuses a disagreeing row even with source 11',
                 lambda: second.read_K(['1000\t106\t415\t11\tX'], set()))
    check_raises('hand', 'K refuses a missing month-and-day',
                 lambda: second.read_K(['1000\t105\t\t1\tX'], set()))
    check('hand', 'K accepts 2000 day 61 as 1 March',
          second.read_K(['2000\t61\t301\t1\tX'], set())[0], [(2000, 61)])
    check('hand', 'K: four fields is not a data row',
          second.read_K(['2000\t61\t301\t1'], set())[0], [])
    check('hand', 'K: five-digit year is not a data row',
          second.read_K(['20000\t61\t301\t1\tX'], set())[0], [])
    check('hand', 'K: two-digit year is not a data row',
          second.read_K(['99\t61\t301\t1\tX'], set())[0], [])
    # --- F
    head = 'Count\tBook\tSite Name\tLatitude\tLongitude\tYear\tDay_eq\tPhase\tSpecies'

    def row(number, year, day, phase):
        return '%d\tM1857\tTurku\t60.45\t22.28\t%d\t%s\t%s\tSecale' % (number, year, day, phase)
    f_lines = ['# comment', head,
               row(1, 1750, '50', 'sowing'),       # dropped year
               row(2, 1752, '60', 'blooming'),     # dropped year
               row(3, 1753, '61', 'sowing'),
               row(4, 1753, '62', 'planting'),
               row(5, 1754, '63', 'harvest'),
               row(6, 1754, '64', 'beginning of hay making'),
               row(7, 1875, '-3', 'blooming'),
               row(8, 1875, '70', 'new crop'),
               row(9, 1800, '71', 'leaf outbreak'),
               row(10, 1800, '72', 'initial growth'),
               row(11, 1753, '61', 'sowing'),
               '']
    records, notes = second.read_F(f_lines, set())
    check('hand', 'F reader: counts',
          (notes['data_rows'], notes['rows_1750_1752_dropped'], notes['nine_field_lines_not_data'],
           notes['rows_with_negative_day_count'], len(records)), (11, 2, 1, 1, 9))
    groups = second.build_groups([(812, 92), (1872, 100), (1873, 100), (2010, 95)], records)
    check('hand', 'groups: F_act', groups['F_act'], {1753: [61, 62, 61], 1754: [63, 64]})
    check('hand', 'groups: F_sow', groups['F_sow'], {1753: [61, 61]})
    check('hand', 'groups: F_nat', groups['F_nat'], {1875: [-3], 1800: [71, 72]})
    check('hand', 'groups: K_old', groups['K_old'], {812: [92], 1872: [100]})
    check('hand', 'groups: K_new', groups['K_new'], {1873: [100], 2010: [95]})
    records, notes = second.read_F(f_lines, {'dropneg'})
    check('hand', 'F reader, switch dropneg', len(records), 8)
    check_raises('hand', 'F refuses an unknown phase',
                 lambda: second.read_F([row(1, 1800, '5', 'flowering')], set()))
    check_raises('hand', 'F refuses an unknown phase in a dropped year',
                 lambda: second.read_F([row(1, 1751, '5', 'Blooming')], set()))
    check_raises('hand', 'F refuses a day count that is not whole',
                 lambda: second.read_F([row(1, 1800, '5.5', 'blooming')], set()))
    check('hand', 'F: eight fields is not a data row',
          second.read_F(['1\tM\tT\t60\t22\t1800\t5\tblooming'], set())[0], [])
    check('hand', 'F: ten fields is not a data row',
          second.read_F([row(1, 1800, '5', 'blooming') + '\tx'], set())[0], [])
    # the fifteen phases, copied by hand from section 3
    check('hand', 'fifteen phases', sorted(second.F_ALL_PHASES), sorted([
        'sowing', 'planting', 'harvest', 'beginning of hay making', 'blooming', 'leaf outbreak',
        'leafing', 'berry ripening', 'fruit ripening', 'branch growth', 'grain maturation',
        'beginning of grain maturation', 'outbreak', 'initial growth', 'new crop']))
    check('hand', 'phase lists do not overlap',
          len(set(second.F_ALL_PHASES)), 15)
    check('hand', 'F_sow inside F_act', set(second.F_SOW_PHASES) <= set(second.F_ACT_PHASES), True)
    check('hand', 'digests copied from the plan', (second.K_SHA256, second.F_SHA256),
          ('dfb6a8f8ccc06af77fccaf80a07efd3265ac542daaa5e8c1f5c72c7d8f8516ae',
           '7cfe1dcc8d589c2c30283ee946a34c776c062c1dbdd8173bcc80f6a1ab06c662'))
    check('hand', 'whole-number test', [second.is_whole(t) for t in ('12', '', '-3', '1.5', ' 7', '²')],
          [True, False, False, False, False, False])
    check('hand', 'packing round trip',
          second.unpack((5 << (second.FIELD_BITS * 2)) + 3, 4), [3, 0, 5, 0])


# ============================================================================
# Part 2: a separately written re-dating routine, compared round by round
# ============================================================================

def other_jdn(year, month, day):
    """The textbook closed formula, not the year-count used in second.py."""
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    return day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def other_ref_k(year):
    return other_jdn(year, 1, 1) - 1


def other_ref_first(year):
    return other_jdn(year, 3, 21)


def other_ref_amended(year):
    """Whole numbers only: everything times 72 * 10^17."""
    t = year - 2000
    n = (245162380984 * 10 ** 12 + 36524237404 * 10 ** 9 * t + 5169 * 10 ** 6 * t ** 2
         - 411 * 10 ** 3 * t ** 3 - 57 * t ** 4)
    return (72 * n + 41 * 10 ** 17) // (72 * 10 ** 17)


def other_class(code, j):
    if code == 'L':
        month = Fraction(29530588861, 10 ** 9)
        turns = (Fraction(j) - Fraction('2451550.09766')) / month
        part = turns - math.floor(turns)
        return math.floor(part * 8)
    return j % {'W': 7, 'S': 10, 'B': 12, 'X11': 11, 'X13': 13}[code]


def other_trace(bundles, ref, code, rounds, seed):
    """Observed profiles, observed R and R of each round, by plain re-dating."""
    m = {'W': 7, 'S': 10, 'B': 12, 'L': 8, 'X11': 11, 'X13': 13}[code]
    odd = sorted(y for y in bundles if y & 1)
    even = sorted(y for y in bundles if not y & 1)
    state = [seed]

    def draw(k):
        limit = 2147483648 - (2147483648 % k)
        while True:
            state[0] = (state[0] * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
            value = state[0] >> 33
            if value < limit:
                return value % k

    def mix(order):
        i = len(order) - 1
        while i >= 1:
            j = draw(i + 1)
            order[i], order[j] = order[j], order[i]
            i -= 1

    def tally(years, order):
        counts = [0] * m
        for position, year in enumerate(years):
            target = years[order[position]]
            base = ref(target)
            for offset in bundles[year]:
                counts[other_class(code, base + offset)] += 1
        return counts

    def stat(a, b):
        # the same statistic, expanded: m^2 * sum(a*b) - m * nA * nB
        return m * m * sum(x * y for x, y in zip(a, b)) - m * sum(a) * sum(b)

    order_a = list(range(len(odd)))
    order_b = list(range(len(even)))
    prof_a = tally(odd, order_a)
    prof_b = tally(even, order_b)
    observed = stat(prof_a, prof_b)
    values = []
    for _ in range(rounds):
        mix(order_a)
        mix(order_b)
        values.append(stat(tally(odd, order_a), tally(even, order_b)))
    return prof_a, prof_b, observed, values


def part2_cross_checks(data_dir):
    # the other calendar routines agree with second.py over the whole span of the records
    same = True
    for year in range(800, 2012):
        if other_ref_k(year) != second.ref_K(year):
            same = False
        if other_jdn(year, 3, 21) != second.jdn(year, 3, 21):
            same = False
    check('cross', 'two calendar routines agree, 800 to 2011', same, True)
    same = True
    for year in range(1000, 3001):
        if other_ref_amended(year) != second.ref_F_amended(year):
            same = False
    check('cross', 'two equinox routines agree, 1000 to 3000', same, True)
    same = True
    for j in range(2017000, 2017000 + 5000):
        for code in ('L', 'W', 'S', 'B', 'X11', 'X13'):
            if other_class(code, j) != second.cycle_class(code, j):
                same = False
    for j in range(2361000, 2361000 + 3000):
        if other_class('L', j) != second.cycle_class('L', j):
            same = False
    check('cross', 'two class routines agree', same, True)

    k_lines, k_digest = second.read_lines(os.path.join(data_dir, second.K_FILE), second.K_SHA256)
    f_lines, f_digest = second.read_lines(os.path.join(data_dir, second.F_FILE), second.F_SHA256)
    k_records, k_notes = second.read_K(k_lines, set())
    f_records, f_notes = second.read_F(f_lines, set())
    groups = second.build_groups(k_records, f_records)
    # what the plan says about the files
    check('cross', 'plan: 785 rows of K carry a date', k_notes['data_rows'], 785)
    check('cross', 'plan: 44,487 observations in F', f_notes['data_rows'], 44487)
    check('cross', 'F: one nine-field line is not data (the column headings)',
          f_notes['nine_field_lines_not_data'], 1)
    check('cross', 'K: records split into the two groups',
          sum(len(v) for v in groups['K_old'].values()) + sum(len(v) for v in groups['K_new'].values()),
          785 - k_notes['rows_dropped_source_11'])
    check('cross', 'K: no record outside both spans', k_notes['rows_outside_both_spans'], 0)
    check('cross', 'F: F_sow is part of F_act',
          all(len(groups['F_sow'].get(y, [])) <= len(groups['F_act'][y]) for y in groups['F_act'])
          and set(groups['F_sow']) <= set(groups['F_act']), True)

    for rule_name, ref_f, other_ref_f in (('amended', second.ref_F_amended, other_ref_amended),
                                          ('first frozen', second.ref_F_first_frozen, other_ref_first)):
        for number, name, group, code, family in second.TESTS:
            is_k = second.GROUP_FILE[group] == 'K'
            if is_k and rule_name != 'amended':
                continue
            ref = second.ref_K if is_k else ref_f
            other_ref = other_ref_k if is_k else other_ref_f
            size = sum(len(v) for v in groups[group].values())
            rounds = 6 if size > 20000 else 25
            seed = second.SEED_BASE + number
            trace = []
            res = second.permutation_test(groups[group], ref, code, rounds, seed, trace=trace)
            prof_a, prof_b, observed, values = other_trace(groups[group], other_ref, code, rounds, seed)
            check('cross', 'test %d %s (%s): profiles, R and %d rounds agree with plain re-dating'
                  % (number, name, rule_name, rounds),
                  (res['profile_A'], res['profile_B'], res['R'], trace),
                  (prof_a, prof_b, observed, values))


# ============================================================================
# Part 3: the output file re-derived from its own contents
# ============================================================================

def refuse_float(text):
    raise second.PlanError('a float is in the output file: %r' % (text,))


def parse_fraction(text):
    top, bottom = text.split('/')
    return Fraction(int(top), int(bottom))


def simple_holm(values):
    """Holm written out the long way: rank, multiply, running maximum, cap."""
    n = len(values)
    ranked = sorted((value, index) for index, value in enumerate(values))
    out = [None] * n
    highest = Fraction(0)
    multiplier = n
    for value, index in ranked:
        highest = max(highest, min(Fraction(1), value * multiplier))
        out[index] = highest
        multiplier -= 1
    return out


def part3_output_file(path, data_dir):
    with open(path, 'rb') as handle:
        raw = handle.read()
    data = json.loads(raw.decode('ascii'), parse_float=refuse_float)
    check('file', 'file is the canonical dump of itself',
          (json.dumps(data, sort_keys=True, indent=1, ensure_ascii=True) + '\n').encode('ascii') == raw, True)
    sizes = {'W': 7, 'S': 10, 'B': 12, 'L': 8, 'X11': 11, 'X13': 13}
    for rule in ('amended', 'first_frozen'):
        tests = data['rules'][rule]['tests']
        check('file', '%s: 21 tests in order' % (rule,),
              [(t['number'], t['name'], t['group'], t['cycle']) for t in tests],
              [(n, name, g, c) for (n, name, g, c, fam) in second.TESTS])
        for t in tests:
            label = '%s %s' % (rule, t['name'])
            m = sizes[t['cycle']]
            a = t['profile_odd_years']
            b = t['profile_even_years']
            check('file', label + ': profile lengths', (len(a), len(b)), (m, m))
            check('file', label + ': profile totals',
                  (sum(a), sum(b)), (t['records_per_half']['odd'], t['records_per_half']['even']))
            check('file', label + ': R from the profiles',
                  m * m * sum(x * y for x, y in zip(a, b)) - m * sum(a) * sum(b), t['R'])
            check('file', label + ': p from the count',
                  t['p'], '%d/20001' % (1 + t['count_at_least_observed'],))
            check('file', label + ': count in range',
                  0 <= t['count_at_least_observed'] <= 20000, True)
            check('file', label + ': p in lowest terms is the same number',
                  parse_fraction(t['p_lowest_terms']), parse_fraction(t['p']))
            check('file', label + ': seed', t['seed'], 20261130000 + t['number'])
            check('file', label + ': enough years and records',
                  min(t['years_per_half'].values()) >= 12 and min(t['records_per_half'].values()) >= 40
                  and t['run'], True)
        for names in (['P1'] + ['Q%d' % i for i in range(1, 9)], ['C%d' % i for i in range(1, 13)]):
            family = [t for t in tests if t['name'] in names]
            adjusted = simple_holm([parse_fraction(t['p']) for t in family])
            check('file', '%s: Holm of the family starting %s' % (rule, names[0]),
                  [parse_fraction(t['holm']) for t in family], adjusted)
            check('file', '%s: Holm on the common denominator, family starting %s' % (rule, names[0]),
                  [parse_fraction(t['holm_same_denominator']) for t in family], adjusted)
            check('file', '%s: fires, family starting %s' % (rule, names[0]),
                  [t['fires'] for t in family], [value <= Fraction(1, 20) for value in adjusted])
        fires = dict((t['name'], t['fires']) for t in tests)
        if any(fires['C%d' % i] for i in range(1, 13)):
            expected = 'CONTROL_FIRED'
        elif not fires['P1']:
            expected = 'POSITIVE_CONTROL_MISSED'
        else:
            expected = 'PROCEDURE_VALID'
        check('file', '%s: outcome' % (rule,), data['rules'][rule]['outcome']['outcome'], expected)
        if expected == 'PROCEDURE_VALID':
            check('file', '%s: open tests' % (rule,), data['rules'][rule]['outcome']['open_tests'],
                  dict(('Q%d' % i, 'DETECTED' if fires['Q%d' % i] else 'NOT_DETECTED')
                       for i in range(1, 9)))
    check('file', 'outcome line is the amended rule\'s',
          data['outcome_line'], data['rules']['amended']['outcome']['line'])
    amended = dict((t['name'], t) for t in data['rules']['amended']['tests'])
    first = dict((t['name'], t) for t in data['rules']['first_frozen']['tests'])
    kyoto_same = True
    for name in amended:
        if amended[name]['group'].startswith('K'):
            for key in ('R', 'count_at_least_observed', 'p', 'profile_odd_years', 'profile_even_years'):
                if amended[name][key] != first[name][key]:
                    kyoto_same = False
            if first[name]['recomputed_under_this_rule']:
                kyoto_same = False
        elif not first[name]['recomputed_under_this_rule']:
            kyoto_same = False
    check('file', 'Kyoto tests are the same under both rules, Finnish ones recomputed', kyoto_same, True)
    check('file', 'twelve Finnish tests',
          sum(1 for t in first.values() if t['recomputed_under_this_rule']), 12)
    differing = sorted(name for name in amended if amended[name]['fires'] != first[name]['fires'])
    check('file', 'agreement of the two rules', (data['rules_agree_on_which_tests_fire'],
          data['tests_firing_under_one_rule_only']), (len(differing) == 0, differing))
    eq = data['equinox_rule_amendment_1']
    check('file', 'equinox list covers 1753 to 1875',
          sorted(eq['day_of_march_by_year']), [str(y) for y in range(1753, 1876)])
    check('file', 'equinox list agrees with the whole-number routine',
          [eq['day_of_march_by_year'][str(y)] for y in range(1753, 1876)],
          [other_ref_amended(y) - other_jdn(y, 3, 1) + 1 for y in range(1753, 1876)])
    regroup = {}
    for year in range(1753, 1876):
        regroup.setdefault(str(eq['day_of_march_by_year'][str(year)]), []).append(year)
    check('file', 'years by day of March', eq['years_by_day_of_march'], regroup)
    # plan, Amendment 1 B1: 19 March in three years, 21 March in 39 years of 1750-1875,
    # none of them 1750-1752 unless the rule says so
    early = [y for y in (1750, 1751, 1752) if other_ref_amended(y) - other_jdn(y, 3, 1) + 1 == 21]
    check('file', 'plan: 39 years on 21 March in 1750 to 1875',
          len(eq['years_by_day_of_march'].get('21', [])) + len(early), 39)
    check('file', 'plan: 19 March years', eq['years_by_day_of_march'].get('19'), [1788, 1792, 1796])

    if data_dir is not None:
        # observed profiles of every test, from the records, by the separately written routine
        k_lines, kd = second.read_lines(os.path.join(data_dir, second.K_FILE), second.K_SHA256)
        f_lines, fd = second.read_lines(os.path.join(data_dir, second.F_FILE), second.F_SHA256)
        check('file', 'digests in the file', (data['inputs']['K']['sha256'], data['inputs']['F']['sha256']),
              (kd, fd))
        if data['alternative_readings_switched_on'] == []:
            groups = second.build_groups(second.read_K(k_lines, set())[0], second.read_F(f_lines, set())[0])
            for rule, other_ref_f in (('amended', other_ref_amended), ('first_frozen', other_ref_first)):
                for t in data['rules'][rule]['tests']:
                    other_ref = other_ref_k if t['group'].startswith('K') else other_ref_f
                    prof_a, prof_b, observed, values = other_trace(
                        groups[t['group']], other_ref, t['cycle'], 0, 0)
                    check('file', '%s %s: observed profiles and R from the records' % (rule, t['name']),
                          (t['profile_odd_years'], t['profile_even_years'], t['R']),
                          (prof_a, prof_b, observed))
                    odd = [y for y in groups[t['group']] if y % 2 == 1]
                    even = [y for y in groups[t['group']] if y % 2 == 0]
                    check('file', '%s %s: years per half' % (rule, t['name']),
                          (t['years_per_half']['odd'], t['years_per_half']['even']), (len(odd), len(even)))


# ============================================================================
# Part 4: all 20,000 rounds counted again by the separately written routine
# ============================================================================

def other_count(bundles, ref, code, rounds, seed):
    """Observed R and the number of rounds with R at least as large, by re-dating.

    Records of one year with the same offset are re-dated together; nothing is
    packed and no placement table is used.
    """
    m = {'W': 7, 'S': 10, 'B': 12, 'L': 8, 'X11': 11, 'X13': 13}[code]
    odd = sorted(y for y in bundles if y & 1)
    even = sorted(y for y in bundles if not y & 1)
    state = seed
    known = {}
    base_of = dict((y, ref(y)) for y in bundles)
    piles = {}
    for year in bundles:
        pile = {}
        for offset in bundles[year]:
            pile[offset] = pile.get(offset, 0) + 1
        piles[year] = sorted(pile.items())
        for target in (odd if year & 1 else even):
            for offset in pile:
                j = base_of[target] + offset
                if j not in known:
                    known[j] = other_class(code, j)

    def tally(years, order):
        counts = [0] * m
        for position, year in enumerate(years):
            base = base_of[years[order[position]]]
            for offset, number in piles[year]:
                counts[known[base + offset]] += number
        return counts

    def stat(a, b):
        return m * m * sum(x * y for x, y in zip(a, b)) - m * sum(a) * sum(b)

    order_a = list(range(len(odd)))
    order_b = list(range(len(even)))
    observed = stat(tally(odd, order_a), tally(even, order_b))
    count = 0
    for _ in range(rounds):
        for order in (order_a, order_b):
            i = len(order) - 1
            while i >= 1:
                k = i + 1
                limit = 2147483648 - (2147483648 % k)
                while True:
                    state = (state * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
                    value = state >> 33
                    if value < limit:
                        break
                j = value % k
                order[i], order[j] = order[j], order[i]
                i -= 1
        if stat(tally(odd, order_a), tally(even, order_b)) >= observed:
            count += 1
    return observed, count


def part4_full_recount(data_dir, path, which):
    with open(path, 'rb') as handle:
        data = json.loads(handle.read().decode('ascii'), parse_float=refuse_float)
    if data['alternative_readings_switched_on'] != []:
        raise second.PlanError('the full recount is for the plain run only')
    k_lines, kd = second.read_lines(os.path.join(data_dir, second.K_FILE), second.K_SHA256)
    f_lines, fd = second.read_lines(os.path.join(data_dir, second.F_FILE), second.F_SHA256)
    groups = second.build_groups(second.read_K(k_lines, set())[0], second.read_F(f_lines, set())[0])
    for rule, other_ref_f in (('amended', other_ref_amended), ('first_frozen', other_ref_first)):
        for t in data['rules'][rule]['tests']:
            if which is not None and t['number'] not in which:
                continue
            is_k = t['group'].startswith('K')
            if is_k and rule != 'amended':
                continue
            other_ref = other_ref_k if is_k else other_ref_f
            observed, count = other_count(groups[t['group']], other_ref, t['cycle'],
                                          data['rounds'], 20261130000 + t['number'])
            check('full', '%s %s: R and the count over all rounds, made again' % (rule, t['name']),
                  (observed, count), (t['R'], t['count_at_least_observed']))


def main(argv):
    full = [arg for arg in argv[1:] if arg.startswith('--full')]
    argv = [arg for arg in argv if not arg.startswith('--full')]
    data_dir = argv[1] if len(argv) > 1 else None
    output_json = argv[2] if len(argv) > 2 else None
    part1_julian_day_numbers()
    part1_leap_and_day_of_year()
    part1_weekdays()
    part1_plain_cycles()
    part1_random_sequence()
    part1_statistic()
    part1_tiny_permutation_tests()
    part1_holm()
    part1_outcome()
    part1_equinox()
    part1_lunar()
    part1_readers()
    if data_dir is not None:
        part2_cross_checks(data_dir)
    if output_json is not None:
        part3_output_file(output_json, data_dir)
    if full:
        if data_dir is None or output_json is None:
            raise second.PlanError('--full needs DATA_DIR and OUTPUT_JSON')
        which = None
        if '=' in full[0]:
            which = set(int(part) for part in full[0].split('=')[1].split(','))
        part4_full_recount(data_dir, output_json, which)
    sys.stdout.write('hand-worked or independent-fact checks: %d\n' % (COUNTS['hand'],))
    sys.stdout.write('cross-checks against plain re-dating:   %d\n' % (COUNTS['cross'],))
    sys.stdout.write('output-file checks:                     %d\n' % (COUNTS['file'],))
    sys.stdout.write('full recounts of 20,000 rounds:         %d\n' % (COUNTS['full'],))
    sys.stdout.write('failed:                                 %d\n' % (COUNTS['failed'],))
    if COUNTS['failed']:
        sys.stdout.write('FAILED\n')
        return 1
    sys.stdout.write('ALL PASS\n')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
