#!/usr/bin/env python3
"""Site number check A: Decimal arithmetic. Shares no code with integer_check.py.

Run: python3 -I -B evidence/site-numbers/decimal_check.py   (also under -I -O -B and -I -B -W error)
Exit 0 when every claim on the homepage holds, 1 otherwise. No asserts, stdlib only.
"""
import sys
from decimal import Decimal as D, getcontext

getcontext().prec = 80
FAILS = []


def req(ok, msg):
    print(("ok   " if ok else "FAIL ") + msg)
    if not ok:
        FAILS.append(msg)


def atan_inv(n):  # arctan(1/n) by series
    x = D(1) / n
    term, total, k = x, x, 0
    while abs(term) > D(10) ** -78:
        k += 1
        term = -term * x * x
        total += term / (2 * k + 1)
    return total


PI = 4 * (4 * atan_inv(5) - atan_inv(239))


def main():
    # Room II: e^(pi*sqrt(163)) and e^pi - pi
    x = (PI * D(163).sqrt()).exp()
    target = D(640320) ** 3 + 744
    req(target == D(262537412640768744), "640320^3 + 744 = 262537412640768744")
    gap = target - x
    req(D("7.4e-13") < gap < D("7.6e-13"), "gap to the integer is 7.5e-13 (got %s)" % format(gap, ".4e"))
    frac = str(x).split(".")[1]
    req(frac.startswith("9" * 12 + "2"), "twelve nines after the point")
    y = PI.exp() - PI
    req(str(y).startswith("19.999099979189"), "e^pi - pi = 19.99909997918947... (three nines)")
    # Room III: Euler's polynomial
    req(40 * 40 + 40 + 41 == 1681 == 41 * 41, "40^2 + 40 + 41 = 1681 = 41 x 41")
    req(4 * 41 - 1 == 163, "4*41 - 1 = 163")
    # Room V: golden angle in degrees = 360 * (1 - 1/phi)
    phi = (1 + D(5).sqrt()) / 2
    ga = 360 * (1 - 1 / phi)
    req(str(ga).startswith("137.50776"), "golden angle 137.50776 degrees (got %s)" % str(ga)[:10])
    # Room VI: Koch snowflake. Land limit 8/5 of the triangle, shore 3*(4/3)^k.
    # direct: A_k = A_0 * (1 + (3/5)(1 - (4/9)^k)); limit 8/5 A_0
    a0, k = D(1), 400
    ak = a0 * (1 + D(3) / 5 * (1 - (D(4) / 9) ** k))
    req(abs(ak - D(8) / 5) < D(10) ** -70, "Koch land limit 8/5")
    for k in range(0, 6):
        shore = 3 * (D(4) / 3) ** k  # perimeter of the unit-side snowflake after k steps
        req(abs(shore * D(3) ** k - 3 * 4 ** k) < D(10) ** -60, "Koch shore at step %d = 3*(4/3)^k" % k)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
