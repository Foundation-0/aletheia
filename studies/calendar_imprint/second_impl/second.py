#!/usr/bin/env python3
"""second.py -- an independent second implementation of PLAN.md (with Amendment 1).

Run as:   python3 -I -B second.py DATA_DIR OUTPUT_JSON [--alt=NAME ...]

Standard library only.  Whole numbers and exact fractions only: there is no
floating-point value anywhere in a computed result.  No assert statements:
every internal check raises an error.

The optional --alt=NAME switches implement other readings of places where the
plan is ambiguous.  With no --alt switch the program implements the reading
recorded as "chosen" in the report.  The names are listed in ALT_NAMES.
"""

import hashlib
import json
import sys
from fractions import Fraction


class PlanError(Exception):
    """Raised when a file is refused or an internal check fails."""


# ----------------------------------------------------------------------------
# Section 2: inputs
# ----------------------------------------------------------------------------

K_FILE = 'kyoto2010flower.txt'
F_FILE = 'finland2018historical.txt'
K_SHA256 = 'dfb6a8f8ccc06af77fccaf80a07efd3265ac542daaa5e8c1f5c72c7d8f8516ae'
F_SHA256 = '7cfe1dcc8d589c2c30283ee946a34c776c062c1dbdd8173bcc80f6a1ab06c662'

ALT_NAMES = (
    'allyears',      # a half's years are all calendar years of the group's span, with or without records
    'rngpre',        # the generator's output is taken from the state before the step, not after
    'inverse',       # the year at position i receives the bundle of year list[i]
    'dropnosource',  # K rows with an empty source-code field are dropped
    'dropneg',       # F rows with a negative day count are dropped
    'fixed20',       # the first-frozen rule uses 20 March instead of 21 March
    'fixed22',       # the first-frozen rule uses 22 March instead of 21 March
    'holmrun',       # Holm family size counts only the tests that were run
)

DIGITS = '0123456789'


def is_whole(text):
    """True for a non-empty string of ASCII digits."""
    if text == '':
        return False
    for ch in text:
        if ch not in DIGITS:
            return False
    return True


def is_signed_whole(text):
    """True for an optional minus sign followed by ASCII digits."""
    if text.startswith('-'):
        return is_whole(text[1:])
    return is_whole(text)


def read_lines(path, expected_sha256):
    """Read a file as bytes, check its digest, decode as latin-1, split into lines.

    Lines are split on the line-feed byte only; one trailing carriage return is
    removed from each line.
    """
    with open(path, 'rb') as handle:
        raw = handle.read()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise PlanError('digest of %s is %s, the plan says %s' % (path, digest, expected_sha256))
    text = raw.decode('latin-1')
    lines = text.split('\n')
    out = []
    for line in lines:
        if line.endswith('\r'):
            line = line[:-1]
        out.append(line)
    return out, digest


# ----------------------------------------------------------------------------
# Calendar arithmetic (Gregorian, proleptic), whole numbers only
# ----------------------------------------------------------------------------

MONTH_LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def is_leap(year):
    """Gregorian leap-year rule."""
    if year % 400 == 0:
        return True
    if year % 100 == 0:
        return False
    return year % 4 == 0


def day_of_year(year, month, day):
    """Day of year (1 January is 1); refuses an impossible month or day."""
    if month < 1 or month > 12:
        raise PlanError('impossible month %r' % (month,))
    length = MONTH_LENGTHS[month - 1]
    if month == 2 and is_leap(year):
        length = 29
    if day < 1 or day > length:
        raise PlanError('impossible day %r in month %r of %r' % (day, month, year))
    total = 0
    for index in range(month - 1):
        total += MONTH_LENGTHS[index]
    if month > 2 and is_leap(year):
        total += 1
    return total + day


def jdn_day_before_jan1(year):
    """Julian Day Number of 31 December of the year before `year` (Gregorian).

    Whole years before `year`, counted from 1 January of year 1, which is
    Julian Day Number 1721426.
    """
    before = year - 1
    return 1721425 + 365 * before + before // 4 - before // 100 + before // 400


def jdn(year, month, day):
    """Julian Day Number of a Gregorian calendar date."""
    return jdn_day_before_jan1(year) + day_of_year(year, month, day)


# ----------------------------------------------------------------------------
# Section 3: reference days
# ----------------------------------------------------------------------------

def ref_K(year):
    """K: the day before 1 January."""
    return jdn_day_before_jan1(year)


def ref_F_first_frozen(year):
    """F as first frozen: 21 March every year."""
    return jdn(year, 3, 21)


EQ_C0 = Fraction('2451623.80984')
EQ_C1 = Fraction('365242.37404')
EQ_C2 = Fraction('0.05169')
EQ_C3 = Fraction('0.00411')
EQ_C4 = Fraction('0.00057')
HELSINKI_AHEAD = Fraction(100, 1440)


def equinox_jde(year):
    """Amendment 1, B1: the mean March equinox, an exact fraction of days."""
    big_y = Fraction(year - 2000, 1000)
    return (EQ_C0 + EQ_C1 * big_y + EQ_C2 * big_y ** 2
            - EQ_C3 * big_y ** 3 - EQ_C4 * big_y ** 4)


def floor_fraction(value):
    """Floor of an exact fraction, as a whole number."""
    return value.numerator // value.denominator


def ref_F_amended(year):
    """Amendment 1, B1: floor(JDE + 100/1440 + 1/2)."""
    return floor_fraction(equinox_jde(year) + HELSINKI_AHEAD + Fraction(1, 2))


def march_day(year, day_number):
    """Day of March of a Julian Day Number in a given year (may fall outside 1..31)."""
    return day_number - (jdn(year, 3, 1) - 1)


def minutes_from_local_midnight(year):
    """Exact distance, in minutes, of the mean equinox from the nearer local midnight."""
    shifted = equinox_jde(year) + HELSINKI_AHEAD + Fraction(1, 2)
    part = shifted - floor_fraction(shifted)
    other = 1 - part
    nearer = part if part < other else other
    return nearer * 1440


# ----------------------------------------------------------------------------
# Section 3: readers and groups
# ----------------------------------------------------------------------------

K_OLD_SPAN = (812, 1872)
K_NEW_SPAN = (1873, 2010)
F_SPAN = (1753, 1875)

F_ACT_PHASES = ('sowing', 'planting', 'harvest', 'beginning of hay making')
F_SOW_PHASES = ('sowing',)
F_NAT_PHASES = ('blooming', 'leaf outbreak', 'leafing', 'berry ripening', 'fruit ripening',
                'branch growth', 'grain maturation', 'beginning of grain maturation',
                'outbreak', 'initial growth')
F_LEFT_OUT_PHASES = ('new crop',)
F_ALL_PHASES = F_ACT_PHASES + F_NAT_PHASES + F_LEFT_OUT_PHASES


def read_K(lines, alts):
    """Reader for file K.  Returns (records, notes); a record is (year, day_of_year)."""
    records = []
    notes = {'data_rows': 0, 'rows_dropped_source_11': 0, 'rows_with_empty_source': 0,
             'rows_dropped_empty_source_alt': 0, 'other_lines': 0, 'rows_outside_both_spans': 0}
    for line in lines:
        fields = line.split('\t')
        if not (len(fields) >= 5 and len(fields[0]) in (3, 4) and is_whole(fields[0])
                and is_whole(fields[1])):
            notes['other_lines'] += 1
            continue
        notes['data_rows'] += 1
        year = int(fields[0])
        doy = int(fields[1])
        mdd_text = fields[2]
        if not is_whole(mdd_text):
            raise PlanError('K refused: month-and-day %r is not a whole number in year %d'
                            % (mdd_text, year))
        mdd = int(mdd_text)
        month = mdd // 100
        day = mdd % 100
        if month < 1 or month > 12:
            raise PlanError('K refused: month-and-day %r is not a date in year %d' % (mdd_text, year))
        length = MONTH_LENGTHS[month - 1]
        if month == 2 and is_leap(year):
            length = 29
        if day < 1 or day > length:
            raise PlanError('K refused: month-and-day %r is not a date in year %d' % (mdd_text, year))
        if day_of_year(year, month, day) != doy:
            raise PlanError('K refused: day of year %d disagrees with month-and-day %s in year %d'
                            % (doy, mdd_text, year))
        source = fields[3].strip()
        if source == '':
            notes['rows_with_empty_source'] += 1
            if 'dropnosource' in alts:
                notes['rows_dropped_empty_source_alt'] += 1
                continue
        if is_whole(source) and int(source) == 11:
            notes['rows_dropped_source_11'] += 1
            continue
        if not (K_OLD_SPAN[0] <= year <= K_OLD_SPAN[1] or K_NEW_SPAN[0] <= year <= K_NEW_SPAN[1]):
            notes['rows_outside_both_spans'] += 1
        records.append((year, doy))
    return records, notes


def read_F(lines, alts):
    """Reader for file F.  Returns (records, notes); a record is (year, offset, phase)."""
    records = []
    notes = {'data_rows': 0, 'nine_field_lines_not_data': 0, 'other_lines': 0,
             'rows_1750_1752_dropped': 0, 'rows_other_years_dropped': 0,
             'rows_with_negative_day_count': 0, 'rows_dropped_negative_alt': 0}
    for line in lines:
        if line.startswith('#'):
            notes['other_lines'] += 1
            continue
        fields = line.split('\t')
        if len(fields) != 9:
            notes['other_lines'] += 1
            continue
        if not is_whole(fields[0]):
            # nine fields, but the first is not a running number: the column-heading line
            notes['nine_field_lines_not_data'] += 1
            continue
        notes['data_rows'] += 1
        phase = fields[7]
        if phase not in F_ALL_PHASES:
            raise PlanError('F refused: phase %r is outside the fifteen listed (row %s)'
                            % (phase, fields[0]))
        if not is_whole(fields[5]):
            raise PlanError('F refused: year %r is not a whole number (row %s)' % (fields[5], fields[0]))
        if not is_signed_whole(fields[6]):
            raise PlanError('F refused: day count %r is not a whole number (row %s)'
                            % (fields[6], fields[0]))
        year = int(fields[5])
        offset = int(fields[6])
        if 1750 <= year <= 1752:
            notes['rows_1750_1752_dropped'] += 1
            continue
        if not F_SPAN[0] <= year <= F_SPAN[1]:
            notes['rows_other_years_dropped'] += 1
            continue
        if offset < 0:
            notes['rows_with_negative_day_count'] += 1
            if 'dropneg' in alts:
                notes['rows_dropped_negative_alt'] += 1
                continue
        records.append((year, offset, phase))
    return records, notes


def bundle(pairs):
    """Group (year, offset) pairs into a dict: year -> list of offsets, in file order."""
    out = {}
    for year, offset in pairs:
        if year not in out:
            out[year] = []
        out[year].append(offset)
    return out


def build_groups(k_records, f_records):
    """The five groups of section 3, each a dict year -> list of offsets."""
    groups = {}
    groups['K_old'] = bundle([(y, d) for (y, d) in k_records if K_OLD_SPAN[0] <= y <= K_OLD_SPAN[1]])
    groups['K_new'] = bundle([(y, d) for (y, d) in k_records if K_NEW_SPAN[0] <= y <= K_NEW_SPAN[1]])
    groups['F_act'] = bundle([(y, o) for (y, o, p) in f_records if p in F_ACT_PHASES])
    groups['F_sow'] = bundle([(y, o) for (y, o, p) in f_records if p in F_SOW_PHASES])
    groups['F_nat'] = bundle([(y, o) for (y, o, p) in f_records if p in F_NAT_PHASES])
    return groups


GROUP_SPAN = {'K_old': K_OLD_SPAN, 'K_new': K_NEW_SPAN,
              'F_act': F_SPAN, 'F_sow': F_SPAN, 'F_nat': F_SPAN}
GROUP_FILE = {'K_old': 'K', 'K_new': 'K', 'F_act': 'F', 'F_sow': 'F', 'F_nat': 'F'}


# ----------------------------------------------------------------------------
# Section 4: cycles
# ----------------------------------------------------------------------------

CLASSES = {'W': 7, 'S': 10, 'B': 12, 'L': 8, 'X11': 11, 'X13': 13}
LUNAR_M = 29530588861
LUNAR_EPOCH = 2451550097660000


def lunar_age(day_number):
    """Age of the mean moon in billionths of a day, 0 <= age < LUNAR_M."""
    return (day_number * 10 ** 9 - LUNAR_EPOCH) % LUNAR_M


def cycle_class(code, day_number):
    """Class of a Julian Day Number in a cycle."""
    if code == 'W':
        return day_number % 7
    if code == 'S':
        return day_number % 10
    if code == 'B':
        return day_number % 12
    if code == 'L':
        return (8 * lunar_age(day_number)) // LUNAR_M
    if code == 'X11':
        return day_number % 11
    if code == 'X13':
        return day_number % 13
    raise PlanError('unknown cycle %r' % (code,))


# ----------------------------------------------------------------------------
# Section 5: the statistic, the random sequence, the chance model
# ----------------------------------------------------------------------------

def statistic_R(a, b, m):
    """R = sum over classes of (m*a_r - n_A) * (m*b_r - n_B)."""
    if len(a) != m or len(b) != m:
        raise PlanError('profile length does not match the number of classes')
    n_a = sum(a)
    n_b = sum(b)
    total = 0
    for r in range(m):
        total += (m * a[r] - n_a) * (m * b[r] - n_b)
    return total


LCG_MULT = 6364136223846793005
LCG_INC = 1442695040888963407
TWO64 = 2 ** 64
TWO31 = 2 ** 31


class Sequence:
    """The random sequence of section 5."""

    def __init__(self, state, output_before_step=False):
        if state < 0 or state >= TWO64:
            raise PlanError('state is not a 64-bit number')
        self.state = state
        self.output_before_step = output_before_step

    def output(self):
        """One step; the output is the state shifted right by 33 bits."""
        if self.output_before_step:
            value = self.state >> 33
            self.state = (self.state * LCG_MULT + LCG_INC) % TWO64
            return value
        self.state = (self.state * LCG_MULT + LCG_INC) % TWO64
        return self.state >> 33

    def below(self, k):
        """A number below k."""
        if k < 1 or k > TWO31:
            raise PlanError('cannot draw below %r' % (k,))
        limit = (TWO31 // k) * k
        while True:
            value = self.output()
            if value < limit:
                return value % k

    def shuffle(self, items):
        """Shuffle in place: for i from n-1 down to 1, draw j below i+1, swap i and j."""
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]


FIELD_BITS = 48
FIELD_MASK = (1 << FIELD_BITS) - 1


def profile_direct(years, bundles, ref, code):
    """Count records per class, straight from the definition."""
    m = CLASSES[code]
    counts = [0] * m
    for year in years:
        base = ref(year)
        for offset in bundles[year]:
            counts[cycle_class(code, base + offset)] += 1
    return counts


def placement_table(years, bundles, ref, code):
    """table[i][k]: the class counts of the bundle of year i when it is placed in year k.

    The counts of the m classes are held side by side in one whole number,
    FIELD_BITS bits each, so that counts add by whole-number addition.
    """
    refs = [ref(year) for year in years]
    class_shift = {}
    table = []
    for year in years:
        tally = {}
        for offset in bundles[year]:
            tally[offset] = tally.get(offset, 0) + 1
        items = sorted(tally.items())
        row = []
        for base in refs:
            packed = 0
            for offset, count in items:
                day_number = base + offset
                shift = class_shift.get(day_number)
                if shift is None:
                    shift = FIELD_BITS * cycle_class(code, day_number)
                    class_shift[day_number] = shift
                packed += count << shift
            row.append(packed)
        table.append(row)
    return table


def unpack(packed, m):
    """Class counts out of one packed whole number."""
    return [(packed >> (FIELD_BITS * r)) & FIELD_MASK for r in range(m)]


def split_years(bundles, span=None):
    """Odd years (half A) and even years (half B), ascending.

    With span None the years are those that hold at least one record of the
    group.  With a span every calendar year of the span is included.
    """
    if span is None:
        years = sorted(bundles)
    else:
        years = list(range(span[0], span[1] + 1))
        for year in bundles:
            if year < span[0] or year > span[1]:
                raise PlanError('record outside the span of its group')
    half_a = [year for year in years if year % 2 == 1]
    half_b = [year for year in years if year % 2 == 0]
    return half_a, half_b


MIN_YEARS = 12
MIN_RECORDS = 40


def permutation_test(bundles, ref, code, rounds, seed, span=None, inverse=False,
                     output_before_step=False, enforce_minimum=True, trace=None):
    """One test of section 5.  Returns a dict of whole numbers.

    bundles: dict year -> list of offsets.  ref: function year -> Julian Day Number.
    trace, if a list, receives R of every round in order.
    """
    m = CLASSES[code]
    years_a, years_b = split_years(bundles, span)
    full = {}
    for year in years_a + years_b:
        full[year] = bundles.get(year, [])
    n_years_a = len(years_a)
    n_years_b = len(years_b)
    records_a = sum(len(full[year]) for year in years_a)
    records_b = sum(len(full[year]) for year in years_b)
    result = {'years_A': n_years_a, 'years_B': n_years_b,
              'records_A': records_a, 'records_B': records_b, 'run': True}
    if enforce_minimum and (n_years_a < MIN_YEARS or n_years_b < MIN_YEARS
                            or records_a < MIN_RECORDS or records_b < MIN_RECORDS):
        result['run'] = False
        return result
    if records_a + records_b > FIELD_MASK:
        raise PlanError('too many records for the packed counts')

    profile_a = profile_direct(years_a, full, ref, code)
    profile_b = profile_direct(years_b, full, ref, code)
    observed = statistic_R(profile_a, profile_b, m)

    table_a = placement_table(years_a, full, ref, code)
    table_b = placement_table(years_b, full, ref, code)
    # the table with every bundle in its own year must give the observed profiles back
    own_a = unpack(sum(table_a[i][i] for i in range(n_years_a)), m)
    own_b = unpack(sum(table_b[i][i] for i in range(n_years_b)), m)
    if own_a != profile_a or own_b != profile_b:
        raise PlanError('internal check failed: placement table disagrees with the direct count')

    sequence = Sequence(seed, output_before_step)
    list_a = list(range(n_years_a))
    list_b = list(range(n_years_b))
    range_a = range(n_years_a)
    range_b = range(n_years_b)
    at_least = 0
    for _ in range(rounds):
        sequence.shuffle(list_a)
        sequence.shuffle(list_b)
        packed_a = 0
        packed_b = 0
        if inverse:
            for i in range_a:
                packed_a += table_a[list_a[i]][i]
            for i in range_b:
                packed_b += table_b[list_b[i]][i]
        else:
            for i in range_a:
                packed_a += table_a[i][list_a[i]]
            for i in range_b:
                packed_b += table_b[i][list_b[i]]
        value = statistic_R(unpack(packed_a, m), unpack(packed_b, m), m)
        if trace is not None:
            trace.append(value)
        if value >= observed:
            at_least += 1
    result['profile_A'] = profile_a
    result['profile_B'] = profile_b
    result['R'] = observed
    result['count_at_least'] = at_least
    result['rounds'] = rounds
    result['p'] = Fraction(1 + at_least, rounds + 1)
    result['p_numerator'] = 1 + at_least
    result['p_denominator'] = rounds + 1
    return result


# ----------------------------------------------------------------------------
# Section 6: tests, families, outcome
# ----------------------------------------------------------------------------

ROUNDS = 20000
SEED_BASE = 20261130000
LEVEL = Fraction(1, 20)

TESTS = (
    (1, 'P1', 'F_act', 'W', 'main'),
    (2, 'Q1', 'F_nat', 'W', 'main'),
    (3, 'Q2', 'F_sow', 'L', 'main'),
    (4, 'Q3', 'F_nat', 'L', 'main'),
    (5, 'Q4', 'K_old', 'W', 'main'),
    (6, 'Q5', 'K_old', 'S', 'main'),
    (7, 'Q6', 'K_old', 'B', 'main'),
    (8, 'Q7', 'K_old', 'L', 'main'),
    (9, 'Q8', 'K_new', 'W', 'main'),
    (10, 'C1', 'F_act', 'S', 'control'),
    (11, 'C2', 'F_act', 'B', 'control'),
    (12, 'C3', 'F_act', 'X11', 'control'),
    (13, 'C4', 'F_act', 'X13', 'control'),
    (14, 'C5', 'F_nat', 'S', 'control'),
    (15, 'C6', 'F_nat', 'B', 'control'),
    (16, 'C7', 'F_nat', 'X11', 'control'),
    (17, 'C8', 'F_nat', 'X13', 'control'),
    (18, 'C9', 'K_old', 'X11', 'control'),
    (19, 'C10', 'K_old', 'X13', 'control'),
    (20, 'C11', 'K_new', 'X11', 'control'),
    (21, 'C12', 'K_new', 'X13', 'control'),
)


def holm(p_values):
    """Holm's step-down adjustment.  Takes and returns exact fractions, in the same order.

    The i-th smallest of n values is multiplied by n - i + 1, capped at 1, and
    made no smaller than the adjusted value before it.
    """
    n = len(p_values)
    order = sorted(range(n), key=lambda index: (p_values[index], index))
    adjusted = [None] * n
    running = Fraction(0)
    for rank, index in enumerate(order):
        value = p_values[index] * (n - rank)
        if value > 1:
            value = Fraction(1)
        if value > running:
            running = value
        adjusted[index] = running
    return adjusted


def adjust_families(results, family_counts_only_run):
    """Add 'holm' and 'fires' to each result, family by family."""
    for family in ('main', 'control'):
        members = [res for res in results if res['family'] == family]
        ran = [res for res in members if res['run']]
        if family_counts_only_run:
            adjusted = holm([res['p'] for res in ran])
            for res, value in zip(ran, adjusted):
                res['holm'] = value
        else:
            # a test that was not run keeps its place in the family with p = 1
            adjusted = holm([res['p'] if res['run'] else Fraction(1) for res in members])
            for res, value in zip(members, adjusted):
                if res['run']:
                    res['holm'] = value
        for res in members:
            res['fires'] = bool(res['run'] and res['holm'] <= LEVEL)


def outcome(results):
    """The outcome of the run, read in the order of section 6."""
    by_name = {}
    for res in results:
        by_name[res['name']] = res
    controls = [res for res in results if res['family'] == 'control']
    opens = [res for res in results if res['family'] == 'main' and res['name'] != 'P1']
    out = {}
    if any(res['fires'] for res in controls):
        out['outcome'] = 'CONTROL_FIRED'
        out['line'] = 'CONTROL_FIRED'
        return out
    if not by_name['P1']['fires']:
        out['outcome'] = 'POSITIVE_CONTROL_MISSED'
        out['line'] = 'POSITIVE_CONTROL_MISSED'
        return out
    out['outcome'] = 'PROCEDURE_VALID'
    verdicts = {}
    parts = ['PROCEDURE_VALID']
    for res in opens:
        verdict = 'DETECTED' if res['fires'] else 'NOT_DETECTED'
        verdicts[res['name']] = verdict
        parts.append('%s=%s' % (res['name'], verdict))
    out['open_tests'] = verdicts
    out['line'] = ' '.join(parts)
    return out


def fraction_text(value):
    """An exact fraction as "numerator/denominator" in lowest terms."""
    return '%d/%d' % (value.numerator, value.denominator)


def public_result(res):
    """The JSON form of one test result: whole numbers, strings and booleans only."""
    out = {
        'number': res['number'],
        'name': res['name'],
        'group': res['group'],
        'cycle': res['cycle'],
        'family': res['family'],
        'seed': res['seed'],
        'run': res['run'],
        'years_per_half': {'odd': res['years_A'], 'even': res['years_B']},
        'records_per_half': {'odd': res['records_A'], 'even': res['records_B']},
        'fires': res['fires'],
    }
    if res['run']:
        out['profile_odd_years'] = list(res['profile_A'])
        out['profile_even_years'] = list(res['profile_B'])
        out['R'] = res['R']
        out['count_at_least_observed'] = res['count_at_least']
        out['p'] = '%d/%d' % (res['p_numerator'], res['p_denominator'])
        out['p_lowest_terms'] = fraction_text(res['p'])
        out['holm'] = fraction_text(res['holm'])
        scaled = res['holm'] * res['p_denominator']
        if scaled.denominator != 1:
            raise PlanError('internal check failed: adjusted p is not a multiple of 1/denominator')
        out['holm_same_denominator'] = '%d/%d' % (scaled.numerator, res['p_denominator'])
    return out


def refuse_floats(node, where):
    """Raise if a floating-point value is anywhere in the output."""
    if isinstance(node, float):
        raise PlanError('a float reached the output at %s' % (where,))
    if isinstance(node, dict):
        for key, value in node.items():
            if not isinstance(key, str):
                raise PlanError('a non-string key reached the output at %s' % (where,))
            refuse_floats(value, where + '/' + key)
    elif isinstance(node, (list, tuple)):
        for index, value in enumerate(node):
            refuse_floats(value, '%s/%d' % (where, index))
    elif not (node is None or isinstance(node, (bool, int, str))):
        raise PlanError('an unexpected type reached the output at %s' % (where,))


def run_rule(groups, ref_f, alts, only_file=None, reuse=None, log=None):
    """Run the tests of section 6 under one reference-day rule for F.

    only_file 'F' recomputes only the Finnish tests and copies the others from
    `reuse` (a list of results from an earlier call).
    """
    results = []
    for number, name, group, code, family in TESTS:
        file_code = GROUP_FILE[group]
        if only_file is not None and file_code != only_file:
            earlier = [res for res in reuse if res['number'] == number]
            if len(earlier) != 1:
                raise PlanError('internal check failed: nothing to reuse for test %d' % (number,))
            res = dict(earlier[0])
            res.pop('holm', None)
            res.pop('fires', None)
            res['recomputed_under_this_rule'] = False
            results.append(res)
            continue
        ref = ref_K if file_code == 'K' else ref_f
        span = GROUP_SPAN[group] if 'allyears' in alts else None
        seed = SEED_BASE + number
        res = permutation_test(groups[group], ref, code, ROUNDS, seed, span=span,
                               inverse=('inverse' in alts),
                               output_before_step=('rngpre' in alts))
        res['number'] = number
        res['name'] = name
        res['group'] = group
        res['cycle'] = code
        res['family'] = family
        res['seed'] = seed
        res['recomputed_under_this_rule'] = True
        results.append(res)
        if log is not None:
            log('  test %2d %-3s %-5s %-3s done' % (number, name, group, code))
    adjust_families(results, 'holmrun' in alts)
    return results


def main(argv):
    positional = [arg for arg in argv[1:] if not arg.startswith('--')]
    switches = [arg for arg in argv[1:] if arg.startswith('--')]
    alts = set()
    for switch in switches:
        if not switch.startswith('--alt='):
            raise PlanError('unknown switch %r' % (switch,))
        name = switch[len('--alt='):]
        if name not in ALT_NAMES:
            raise PlanError('unknown alternative reading %r' % (name,))
        alts.add(name)
    if len(positional) != 2:
        raise PlanError('usage: python3 -I -B second.py DATA_DIR OUTPUT_JSON [--alt=NAME ...]')
    if 'fixed20' in alts and 'fixed22' in alts:
        raise PlanError('fixed20 and fixed22 cannot be combined')
    data_dir, output_path = positional

    def log(message):
        sys.stderr.write(message + '\n')
        sys.stderr.flush()

    k_lines, k_digest = read_lines(data_dir.rstrip('/') + '/' + K_FILE, K_SHA256)
    f_lines, f_digest = read_lines(data_dir.rstrip('/') + '/' + F_FILE, F_SHA256)
    k_records, k_notes = read_K(k_lines, alts)
    f_records, f_notes = read_F(f_lines, alts)
    groups = build_groups(k_records, f_records)

    if 'fixed20' in alts:
        def ref_first(year):
            return jdn(year, 3, 20)
        first_day = 20
    elif 'fixed22' in alts:
        def ref_first(year):
            return jdn(year, 3, 22)
        first_day = 22
    else:
        ref_first = ref_F_first_frozen
        first_day = 21

    log('amended rule')
    amended = run_rule(groups, ref_F_amended, alts, log=log)
    log('first-frozen rule (Finnish tests only)')
    first = run_rule(groups, ref_first, alts, only_file='F', reuse=amended, log=log)

    fires_amended = {}
    fires_first = {}
    for res in amended:
        fires_amended[res['name']] = res['fires']
    for res in first:
        fires_first[res['name']] = res['fires']
    differing = sorted(name for name in fires_amended if fires_amended[name] != fires_first[name])

    day_by_year = {}
    years_by_day = {}
    for year in range(F_SPAN[0], F_SPAN[1] + 1):
        day = march_day(year, ref_F_amended(year))
        day_by_year[str(year)] = day
        key = str(day)
        if key not in years_by_day:
            years_by_day[key] = []
        years_by_day[key].append(year)
    near_midnight = [year for year in range(F_SPAN[0], F_SPAN[1] + 1)
                     if minutes_from_local_midnight(year) < 40]

    group_summary = {}
    for name in sorted(groups):
        years = sorted(groups[name])
        group_summary[name] = {
            'years_with_records': len(years),
            'records': sum(len(groups[name][year]) for year in years),
            'first_year': years[0] if years else None,
            'last_year': years[-1] if years else None,
        }

    output = {
        'program': 'second.py',
        'alternative_readings_switched_on': sorted(alts),
        'inputs': {
            'K': {'file': K_FILE, 'sha256': k_digest, 'reader_notes': k_notes},
            'F': {'file': F_FILE, 'sha256': f_digest, 'reader_notes': f_notes},
        },
        'groups': group_summary,
        'rounds': ROUNDS,
        'level': fraction_text(LEVEL),
        'equinox_rule_amendment_1': {
            'day_of_march_by_year': day_by_year,
            'years_by_day_of_march': years_by_day,
            'years_within_40_minutes_of_local_midnight': near_midnight,
        },
        'rules': {
            'amended': {
                'reference_day_for_F': 'Amendment 1, B1: floor(JDE + 100/1440 + 1/2)',
                'tests': [public_result(res) for res in amended],
                'outcome': outcome(amended),
            },
            'first_frozen': {
                'reference_day_for_F': '%d March every year' % (first_day,),
                'note': 'Finnish tests recomputed with the same seeds; Kyoto tests copied; '
                        'Holm recomputed within each family after the substitution',
                'tests': [dict(public_result(res),
                               recomputed_under_this_rule=res['recomputed_under_this_rule'])
                          for res in first],
                'outcome': outcome(first),
            },
        },
        'outcome_line': outcome(amended)['line'],
        'rules_agree_on_which_tests_fire': len(differing) == 0,
        'tests_firing_under_one_rule_only': differing,
    }
    refuse_floats(output, '')
    text = json.dumps(output, sort_keys=True, indent=1, ensure_ascii=True) + '\n'
    with open(output_path, 'wb') as handle:
        handle.write(text.encode('ascii'))
    log('wrote ' + output_path)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
