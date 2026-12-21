#!/usr/bin/env python3
"""Site number check B: integer fixed-point and Fraction arithmetic. Shares no code with decimal_check.py.

Run: python3 -I -B evidence/site-numbers/integer_check.py   (also under -I -O -B and -I -B -W error)
Also reruns the Buffon road: 20,500 drops with a fixed seed, directions drawn without pi, as on the page,
and the Archimedes bounds. Exit 0 when every claim holds, 1 otherwise. No asserts, stdlib only.
"""
import math
import random
import sys
from fractions import Fraction

ONE = 10 ** 110
FAILS = []


def req(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def atan_inv(n):
    """arctan(1/n) in fixed point: sum of (-1)^k / ((2k+1) n^(2k+1))."""
    power, total, k = ONE // n, 0, 0
    while power:
        term = power // (2 * k + 1)
        total += -term if k % 2 else term
        power //= n * n
        k += 1
    return total


def exp_fixed(x):
    """e^x in fixed point, x a fixed-point value: halve six times, Taylor, square six times."""
    y = x >> 6
    total, term, k = ONE, ONE, 1
    while term:
        term = term * y // ONE // k
        total += term
        k += 1
    for _ in range(6):
        total = total * total // ONE
    return total


def digits(v, places):
    s = str(v).rjust(111, "0")
    return s[:-110] + "." + s[-110:][:places]


def main():
    pi = 4 * (4 * atan_inv(5) - atan_inv(239))
    root163 = math.isqrt(163 * ONE * ONE)
    big = exp_fixed(pi * root163 // ONE)
    target = (640320 ** 3 + 744) * ONE
    req(640320 ** 3 + 744 == 262537412640768744, "640320^3 + 744 = 262537412640768744")
    gap = target - big
    req(7_400 * ONE // 10 ** 16 < gap < 7_600 * ONE // 10 ** 16, "gap is about 7.5e-13 (got %s)" % digits(gap, 16))
    req(digits(big, 14).startswith("262537412640768743.99999999999925"), "e^(pi sqrt 163) = ...743.99999999999925...")
    near20 = exp_fixed(pi) - pi
    req(digits(near20, 14).startswith("19.99909997918947"), "e^pi - pi = 19.99909997918947... (got %s)" % digits(near20, 14))
    def is_prime(m):
        return m > 1 and all(m % d for d in range(2, math.isqrt(m) + 1))

    first_break = next(n for n in range(100) if not is_prime(n * n + n + 41))
    req(40 ** 2 + 40 + 41 == 41 * 41, "n = 40 gives 1681 = 41 x 41")
    req(first_break == 40, "n^2 + n + 41 is prime for n = 0..39 and first fails at n = 40")
    req(4 * 41 - 1 == 163, "4*41 - 1 = 163")
    # golden angle: 360 / phi^2, with phi^2 = (3 + sqrt 5) / 2, in fixed point
    phi2 = (3 * ONE + math.isqrt(5 * ONE * ONE)) // 2
    req(digits(360 * ONE * ONE // phi2, 5).startswith("137.50776"), "golden angle 137.50776 degrees")
    # Koch: area ratio after k steps as an exact Fraction; limit 8/5
    ratio = Fraction(1)
    added = Fraction(1, 3)
    for k in range(1, 60):
        ratio += added
        added = added * Fraction(4, 9)
    req(abs(ratio - Fraction(8, 5)) < Fraction(1, 10 ** 20), "Koch land limit 8/5 (exact Fractions)")
    req(Fraction(4, 3) ** 5 * 3 == Fraction(3 * 4 ** 5, 3 ** 5), "Koch shore 3*(4/3)^k at k = 5")
    # Archimedes: double the sides from a hexagon with tan(t/2) = tan t / (1 + sqrt(1 + tan^2 t))
    sides = 6
    t = 1 / math.sqrt(3)  # tan 30 degrees, the hexagon's half-angle; no pi anywhere in the doubling
    while sides < 96:
        t = t / (1 + math.sqrt(1 + t * t))
        sides *= 2
    s = t / math.sqrt(1 + t * t)
    req(sides == 96 and 3.1410 < sides * s < math.pi < sides * t < 3.1428, "96 sides: %.5f < pi < %.5f" % (sides * s, sides * t))
    # Buffon: 20,500 drops, page of 6 gaps, needle = one gap, direction from a point in the unit disc
    rng = random.Random(168)
    drops = hits = 0
    for _ in range(20500):
        while True:
            u, v = rng.uniform(-1, 1), rng.uniform(-1, 1)
            r2 = u * u + v * v
            if 1e-6 <= r2 <= 1:
                break
        r = math.sqrt(r2)
        cy = 0.5 + rng.random() * 5
        dy = v / r / 2
        hits += math.floor(cy - dy) != math.floor(cy + dy)
        drops += 1
    est = 2 * drops / hits
    req(drops == 20500 and abs(est - math.pi) < 0.06, "Buffon, seed 168: %d crossings in %d drops, pi ~ %.5f" % (hits, drops, est))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
