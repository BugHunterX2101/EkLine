"""Clean-room equation solver, step/chain checker, and Break Test selector.

Works 100% with Python 3.13 standard library.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

from app.mathparse import (
    MAX_DEGREE,
    BinOp,
    Expr,
    Num,
    ParseError,
    Pow,
    Sqrt,
    UnaryOp,
    Var,
    detect_var,
    eval_complex,
    eval_const_complex,
    eval_const_fraction,
    eval_fraction,
    has_var_in_denominator,
    parse_expr,
    parse_line,
)

try:  # Optional cross-check only; never required at runtime
    import sympy as _sympy  # type: ignore
except Exception:  # pragma: no cover
    _sympy = None

ROOT_TOL = 1e-9
DENOM_TOL = 1e-7
ROUND_TOL = 0.006

Verdict = Literal["holds", "broke", "carried", "rounded", "unchecked"]
StepVerdict = Literal["holds", "rounded", "broke"]


@dataclass(frozen=True)
class SolutionSet:
    is_all: bool = False
    roots: tuple[complex, ...] = ()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, SolutionSet):
            return NotImplemented
        return same_solset(self, other, tol=ROOT_TOL)


@dataclass(frozen=True)
class ChainResult:
    verdicts: list[Verdict]
    active: int | None
    var: str
    question_branches: list[tuple[Expr, Expr]]
    question_solset: SolutionSet


@dataclass(frozen=True)
class BreakProbe:
    mode: Literal["substitute", "find_another", "compare"]
    value: int | None
    expected: Fraction | float | None
    prev_line: str
    rhs_value: Fraction | float | None = None


# ---------------------------------------------------------------------------
# Polynomials over Fraction: tuple[Fraction, ...], lowest degree first
# ---------------------------------------------------------------------------

Poly = tuple[Fraction, ...]


def _poly_trim(coeffs: list[Fraction] | tuple[Fraction, ...]) -> Poly:
    end = len(coeffs)
    while end > 0 and coeffs[end - 1] == 0:
        end -= 1
    return tuple(coeffs[:end])


def _poly_deg(p: Poly) -> int:
    return len(p) - 1


def _poly_const(c: Fraction) -> Poly:
    return () if c == 0 else (c,)


def _poly_add(a: Poly, b: Poly) -> Poly:
    la, lb = len(a), len(b)
    n = max(la, lb)
    out = [
        (a[i] if i < la else Fraction(0)) + (b[i] if i < lb else Fraction(0))
        for i in range(n)
    ]
    return _poly_trim(out)


def _poly_sub(a: Poly, b: Poly) -> Poly:
    la, lb = len(a), len(b)
    n = max(la, lb)
    out = [
        (a[i] if i < la else Fraction(0)) - (b[i] if i < lb else Fraction(0))
        for i in range(n)
    ]
    return _poly_trim(out)


def _poly_neg(a: Poly) -> Poly:
    return tuple(-c for c in a)


def _poly_mul(a: Poly, b: Poly) -> Poly:
    if not a or not b:
        return ()
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, ca in enumerate(a):
        if ca == 0:
            continue
        for j, cb in enumerate(b):
            if cb != 0:
                out[i + j] += ca * cb
    return _poly_trim(out)


def _poly_pow(a: Poly, exp: int) -> Poly:
    if exp == 0:
        return (Fraction(1),)
    if not a:
        return ()
    res: Poly = (Fraction(1),)
    base = a
    e = exp
    while e > 0:
        if e & 1:
            res = _poly_mul(res, base)
        e >>= 1
        if e:
            base = _poly_mul(base, base)
    return res


def _poly_monic(a: Poly) -> Poly:
    if not a:
        return ()
    lead = a[-1]
    if lead == 1:
        return a
    return tuple(c / lead for c in a)


def _poly_divmod(a: Poly, b: Poly) -> tuple[Poly, Poly]:
    if not b:
        raise ZeroDivisionError("Polynomial division by zero")
    if len(a) < len(b):
        return (), a
    rem = list(a)
    db = len(b) - 1
    lead_b = b[-1]
    quot = [Fraction(0)] * (len(a) - db)
    for k in range(len(a) - 1, db - 1, -1):
        coeff = rem[k]
        if coeff != 0:
            factor = coeff / lead_b
            quot[k - db] = factor
            for j in range(db + 1):
                rem[k - db + j] -= factor * b[j]
    return _poly_trim(quot), _poly_trim(rem)


def _poly_gcd(a: Poly, b: Poly) -> Poly:
    x = _poly_monic(a)
    y = _poly_monic(b)
    while y:
        _, r = _poly_divmod(x, y)
        x, y = y, _poly_monic(r)
    return x


def _poly_deriv(a: Poly) -> Poly:
    if len(a) <= 1:
        return ()
    return _poly_trim([a[i] * i for i in range(1, len(a))])


def _poly_square_free(a: Poly) -> Poly:
    if len(a) <= 1:
        return a
    d = _poly_deriv(a)
    if not d:
        return a
    g = _poly_gcd(a, d)
    if len(g) <= 1:
        return _poly_monic(a)
    q, _ = _poly_divmod(a, g)
    return _poly_monic(q)


def _poly_eval_complex(p: Poly, z: complex) -> complex:
    acc = 0j
    for c in reversed(p):
        acc = acc * z + float(c)
    return acc


def _poly_eval_fraction(p: Poly, q: Fraction) -> Fraction:
    acc = Fraction(0)
    for c in reversed(p):
        acc = acc * q + c
    return acc


# ---------------------------------------------------------------------------
# AST -> Rational (N, D) conversion with uncancelled denominator tracking
# ---------------------------------------------------------------------------


class _IrrationalSurdSignal(Exception):
    """Internal signal that a branch contains an irrational or negative sqrt."""


def _reduce_rat(n: Poly, d: Poly) -> tuple[Poly, Poly]:
    if not d:
        raise ParseError("Division by zero")
    if not n:
        return (), (Fraction(1),)
    g = _poly_gcd(n, d)
    if len(g) > 1:
        n, _ = _poly_divmod(n, g)
        d, _ = _poly_divmod(d, g)
    # Normalize sign/scale so d is monic
    lead_d = d[-1]
    if lead_d != 1:
        n = tuple(c / lead_d for c in n)
        d = tuple(c / lead_d for c in d)
    if _poly_deg(n) > MAX_DEGREE or _poly_deg(d) > MAX_DEGREE:
        raise ParseError(f"Expression degree exceeds maximum of {MAX_DEGREE}")
    return n, d


def _ast_to_rational(node: Expr, denoms: list[Poly]) -> tuple[Poly, Poly]:
    if isinstance(node, Num):
        return _poly_const(node.value), (Fraction(1),)

    if isinstance(node, Var):
        return (Fraction(0), Fraction(1)), (Fraction(1),)

    if isinstance(node, Sqrt):
        exact = eval_const_fraction(node)
        if exact is None:
            raise _IrrationalSurdSignal()
        return _poly_const(exact), (Fraction(1),)

    if isinstance(node, UnaryOp):
        n, d = _ast_to_rational(node.operand, denoms)
        return (n if node.op == "+" else _poly_neg(n)), d

    if isinstance(node, BinOp):
        n1, d1 = _ast_to_rational(node.left, denoms)
        n2, d2 = _ast_to_rational(node.right, denoms)
        if node.op == "+":
            return _reduce_rat(_poly_add(_poly_mul(n1, d2), _poly_mul(n2, d1)), _poly_mul(d1, d2))
        if node.op == "-":
            return _reduce_rat(_poly_sub(_poly_mul(n1, d2), _poly_mul(n2, d1)), _poly_mul(d1, d2))
        if node.op == "*":
            return _reduce_rat(_poly_mul(n1, n2), _poly_mul(d1, d2))
        if node.op == "/":
            if not n2:
                raise ParseError("Division by zero")
            if _poly_deg(n2) >= 1:
                denoms.append(_poly_monic(n2))
            return _reduce_rat(_poly_mul(n1, d2), _poly_mul(d1, n2))

    if isinstance(node, Pow):
        n, d = _ast_to_rational(node.base, denoms)
        if node.exp == 0:
            return (Fraction(1),), (Fraction(1),)
        return _reduce_rat(_poly_pow(n, node.exp), _poly_pow(d, node.exp))

    raise ParseError(f"Unsupported AST node: {type(node).__name__}")


# ---------------------------------------------------------------------------
# Exact rational root deflation + complex polynomial root solving
# ---------------------------------------------------------------------------


def _divisors(n: int) -> list[int]:
    n = abs(n)
    if n == 0:
        return [1]
    small: list[int] = []
    large: list[int] = []
    limit = math.isqrt(n)
    for d in range(1, limit + 1):
        if n % d == 0:
            small.append(d)
            if d * d != n:
                large.append(n // d)
    return small + large[::-1]


def _clear_denominators(p: Poly) -> list[int]:
    lcm_den = 1
    for c in p:
        lcm_den = math.lcm(lcm_den, c.denominator)
    return [int(c * lcm_den) for c in p]


def _deflate_rational_roots(p: Poly) -> tuple[list[complex], Poly]:
    """Find exact rational roots of p via Rational Root Theorem and deflate."""
    roots: list[complex] = []
    cur = _poly_monic(p)

    # Factor out x = 0 first
    while len(cur) > 1 and cur[0] == 0:
        roots.append(0j)
        cur = cur[1:]

    if _poly_deg(cur) <= 2:
        return roots, _poly_monic(cur)

    # Rational root search on integer polynomial
    changed = True
    while changed and _poly_deg(cur) >= 1:
        changed = False
        ints = _clear_denominators(cur)
        a0 = ints[0]
        an = ints[-1]
        # Avoid divisor explosion on huge random integers
        if abs(a0) > 10**9 or abs(an) > 10**9:
            break
        p_divs = _divisors(a0)
        q_divs = _divisors(an)
        if len(p_divs) * len(q_divs) > 512:
            break
        found: Fraction | None = None
        for num in p_divs:
            for den in q_divs:
                if math.gcd(num, den) != 1:
                    continue
                for sign in (1, -1):
                    cand = Fraction(sign * num, den)
                    if _poly_eval_fraction(cur, cand) == 0:
                        found = cand
                        break
                if found is not None:
                    break
            if found is not None:
                break
        if found is not None:
            roots.append(complex(float(found)))
            factor = (-found, Fraction(1))
            cur, _ = _poly_divmod(cur, factor)
            cur = _poly_monic(cur)
            changed = True

    return roots, cur


def _solve_quadratic_complex(a: complex, b: complex, c: complex) -> list[complex]:
    if abs(a) < 1e-15:
        if abs(b) < 1e-15:
            return []
        return [-c / b]
    disc = b * b - 4.0 * a * c
    sd = cmath.sqrt(disc)
    # Choose sign to avoid cancellation in b + sign * sd
    if (b.conjugate() * sd).real >= 0:
        q = -0.5 * (b + sd)
    else:
        q = -0.5 * (b - sd)
    if abs(q) < 1e-15:
        r1 = (-b + sd) / (2.0 * a)
        r2 = (-b - sd) / (2.0 * a)
        return [r1, r2]
    return [q / a, c / q]


def _durand_kerner(p_monic: Poly) -> list[complex]:
    deg = _poly_deg(p_monic)
    if deg <= 0:
        return []
    if deg == 1:
        return [complex(-p_monic[0])]
    if deg == 2:
        return _solve_quadratic_complex(1.0 + 0j, complex(p_monic[1]), complex(p_monic[0]))

    coeffs = [complex(float(c)) for c in p_monic]
    deriv = [coeffs[i] * i for i in range(1, len(coeffs))]

    def eval_p(z: complex) -> complex:
        acc = 0j
        for c in reversed(coeffs):
            acc = acc * z + c
        return acc

    def eval_dp(z: complex) -> complex:
        acc = 0j
        for c in reversed(deriv):
            acc = acc * z + c
        return acc

    # Cauchy bound radius
    r0 = 1.0 + max(abs(c) for c in coeffs[:-1])
    radius = max(1.0, min(r0, 1_000_000.0))
    # Normalize magnitudes near geometric scale around Cauchy circle
    c0_mag = abs(coeffs[0]) ** (1.0 / deg) if abs(coeffs[0]) > 0 else 1.0
    scale = max(0.5, min(radius, c0_mag * 1.3 + 0.5))
    roots = [
        scale * cmath.exp(2j * cmath.pi * (k + 0.13) / deg) * (1.0 + 0.07 * (k % 3))
        for k in range(deg)
    ]

    for _ in range(600):
        max_step = 0.0
        for i in range(deg):
            zi = roots[i]
            denom = 1.0 + 0j
            for j in range(deg):
                if i != j:
                    diff = zi - roots[j]
                    if abs(diff) < 1e-18:
                        diff = 1e-12 + 1e-12j
                    denom *= diff
            delta = eval_p(zi) / denom
            roots[i] = zi - delta
            step = abs(delta)
            if step > max_step:
                max_step = step
        if max_step < 1e-13:
            break

    # Newton-Raphson polishing
    polished: list[complex] = []
    for z in roots:
        for _ in range(25):
            dp = eval_dp(z)
            if abs(dp) < 1e-15:
                break
            step = eval_p(z) / dp
            z -= step
            if abs(step) < 1e-14:
                break
        if abs(z.imag) < 1e-10:
            z = complex(z.real, 0.0)
        polished.append(z)

    return polished


def _solve_rational_poly(n_red: Poly) -> list[complex]:
    sf = _poly_square_free(n_red)
    deg = _poly_deg(sf)
    if deg <= 0:
        return []
    if deg == 1:
        return [complex(float(-sf[0] / sf[1]))]
    if deg == 2:
        # Exact discriminant check for exact rational roots
        a, b, c = sf[2], sf[1], sf[0]
        disc = b * b - 4 * a * c
        if disc == 0:
            return [complex(float(-b / (2 * a)))]
        return _solve_quadratic_complex(complex(float(a)), complex(float(b)), complex(float(c)))

    exact_roots, rem = _deflate_rational_roots(sf)
    rem_deg = _poly_deg(rem)
    if rem_deg == 0:
        return exact_roots
    if rem_deg == 1:
        return exact_roots + [complex(float(-rem[0] / rem[1]))]
    if rem_deg == 2:
        return exact_roots + _solve_quadratic_complex(
            complex(float(rem[2])), complex(float(rem[1])), complex(float(rem[0]))
        )
    return exact_roots + _durand_kerner(rem)


# ---------------------------------------------------------------------------
# Exact SurdSum arithmetic for linear/quadratic surd equations
# ---------------------------------------------------------------------------

SurdSum = dict[int, Fraction]  # square-free int d (d != 0) -> Fraction coeff


def _square_free_decompose(n: int) -> tuple[int, int]:
    """Return (square_root_part, square_free_part) for positive int n."""
    if n <= 0:
        raise ValueError("n must be positive")
    sq = 1
    rem = n
    # Factor out 2s
    while rem % 4 == 0:
        sq *= 2
        rem //= 4
    d = 3
    while d * d <= rem:
        while rem % (d * d) == 0:
            sq *= d
            rem //= d * d
        d += 2
    return sq, rem


def _surd_sqrt_fraction(q: Fraction) -> SurdSum:
    if q == 0:
        return {}
    sign_d = -1 if q < 0 else 1
    num = abs(q.numerator)
    den = q.denominator
    s1, d1 = _square_free_decompose(num)
    s2, d2 = _square_free_decompose(den)
    g = math.gcd(d1, d2)
    sf = (d1 // g) * (d2 // g)
    coeff = Fraction(s1 * g, s2 * d2)
    return {sign_d * sf: coeff}


def _surd_clean(s: SurdSum) -> SurdSum:
    return {d: c for d, c in s.items() if c != 0}


def _surd_add(a: SurdSum, b: SurdSum) -> SurdSum:
    out = dict(a)
    for d, c in b.items():
        out[d] = out.get(d, Fraction(0)) + c
    return _surd_clean(out)


def _surd_sub(a: SurdSum, b: SurdSum) -> SurdSum:
    out = dict(a)
    for d, c in b.items():
        out[d] = out.get(d, Fraction(0)) - c
    return _surd_clean(out)


def _surd_mul(a: SurdSum, b: SurdSum) -> SurdSum:
    out: SurdSum = {}
    for d1, c1 in a.items():
        for d2, c2 in b.items():
            a1, a2 = abs(d1), abs(d2)
            g = math.gcd(a1, a2)
            sf = (a1 // g) * (a2 // g)
            neg_count = (1 if d1 < 0 else 0) + (1 if d2 < 0 else 0)
            coeff = c1 * c2 * g
            if neg_count == 2:
                coeff = -coeff
                new_d = sf
            elif neg_count == 1:
                new_d = -sf
            else:
                new_d = sf
            out[new_d] = out.get(new_d, Fraction(0)) + coeff
    return _surd_clean(out)


def _surd_div(a: SurdSum, b: SurdSum) -> SurdSum | None:
    b = _surd_clean(b)
    if not b:
        raise ParseError("Division by zero")
    if len(b) == 1:
        d, c = next(iter(b.items()))
        if d < 0:
            # 1 / (c * i * sqrt(|d|)) = -i * sqrt(|d|) / (c * |d|) = sqrt(d) / (c * d)
            inv = {d: Fraction(1) / (c * d)}
        else:
            inv = {d: Fraction(1) / (c * d)}
        return _surd_mul(a, inv)
    if len(b) == 2 and all(d > 0 for d in b):
        items = list(b.items())
        (d1, c1), (d2, c2) = items[0], items[1]
        denom = c1 * c1 * d1 - c2 * c2 * d2
        if denom == 0:
            raise ParseError("Division by zero")
        conj = {d1: c1 / denom, d2: -c2 / denom}
        return _surd_mul(a, conj)
    return None


def _surd_to_complex(s: SurdSum) -> complex:
    total = 0j
    for d, c in s.items():
        if d == 1:
            total += float(c)
        elif d > 0:
            total += float(c) * math.sqrt(d)
        else:
            total += float(c) * 1j * math.sqrt(-d)
    return total


def _surd_poly_add(a: list[SurdSum], b: list[SurdSum]) -> list[SurdSum]:
    n = max(len(a), len(b))
    out = [
        _surd_add(a[i] if i < len(a) else {}, b[i] if i < len(b) else {})
        for i in range(n)
    ]
    while out and not out[-1]:
        out.pop()
    return out


def _surd_poly_sub(a: list[SurdSum], b: list[SurdSum]) -> list[SurdSum]:
    n = max(len(a), len(b))
    out = [
        _surd_sub(a[i] if i < len(a) else {}, b[i] if i < len(b) else {})
        for i in range(n)
    ]
    while out and not out[-1]:
        out.pop()
    return out


def _surd_poly_mul(a: list[SurdSum], b: list[SurdSum]) -> list[SurdSum]:
    if not a or not b:
        return []
    out: list[SurdSum] = [{} for _ in range(len(a) + len(b) - 1)]
    for i, ca in enumerate(a):
        if not ca:
            continue
        for j, cb in enumerate(b):
            if cb:
                out[i + j] = _surd_add(out[i + j], _surd_mul(ca, cb))
    while out and not out[-1]:
        out.pop()
    return out


class _SurdComplexFallback(Exception):
    pass


def _ast_to_surd_poly(node: Expr) -> list[SurdSum]:
    if isinstance(node, Num):
        return [] if node.value == 0 else [{1: node.value}]
    if isinstance(node, Var):
        return [{}, {1: Fraction(1)}]
    if isinstance(node, Sqrt):
        inner = eval_const_fraction(node.arg)
        if inner is None:
            raise _SurdComplexFallback()
        s = _surd_sqrt_fraction(inner)
        return [] if not s else [s]
    if isinstance(node, UnaryOp):
        p = _ast_to_surd_poly(node.operand)
        if node.op == "+":
            return p
        return [_surd_sub({}, c) for c in p]
    if isinstance(node, BinOp):
        p1 = _ast_to_surd_poly(node.left)
        p2 = _ast_to_surd_poly(node.right)
        if node.op == "+":
            return _surd_poly_add(p1, p2)
        if node.op == "-":
            return _surd_poly_sub(p1, p2)
        if node.op == "*":
            prod = _surd_poly_mul(p1, p2)
            if len(prod) - 1 > 2:
                raise ParseError("Surds are only supported in linear and quadratic equations")
            return prod
        if node.op == "/":
            if node.right.has_var or len(p2) > 1:
                raise ParseError("Surds cannot be combined with variable denominators")
            if not p2:
                raise ParseError("Division by zero")
            denom_s = p2[0]
            out: list[SurdSum] = []
            for c in p1:
                q = _surd_div(c, denom_s)
                if q is None:
                    raise _SurdComplexFallback()
                out.append(q)
            while out and not out[-1]:
                out.pop()
            return out
    if isinstance(node, Pow):
        p = _ast_to_surd_poly(node.base)
        if node.exp == 0:
            return [{1: Fraction(1)}]
        res: list[SurdSum] = [{1: Fraction(1)}]
        for _ in range(node.exp):
            res = _surd_poly_mul(res, p)
        if len(res) - 1 > 2:
            raise ParseError("Surds are only supported in linear and quadratic equations")
        return res
    raise ParseError(f"Unsupported AST node: {type(node).__name__}")


def _ast_to_complex_poly(node: Expr) -> list[complex]:
    if isinstance(node, Num):
        v = float(node.value)
        return [] if v == 0 else [complex(v)]
    if isinstance(node, Var):
        return [0j, 1.0 + 0j]
    if isinstance(node, Sqrt):
        v = eval_const_complex(node)
        return [] if abs(v) < 1e-15 else [v]
    if isinstance(node, UnaryOp):
        p = _ast_to_complex_poly(node.operand)
        return p if node.op == "+" else [-c for c in p]
    if isinstance(node, BinOp):
        p1 = _ast_to_complex_poly(node.left)
        p2 = _ast_to_complex_poly(node.right)
        if node.op in ("+", "-"):
            n = max(len(p1), len(p2))
            out = [
                (p1[i] if i < len(p1) else 0j)
                + ((p2[i] if i < len(p2) else 0j) * (1 if node.op == "+" else -1))
                for i in range(n)
            ]
            while out and abs(out[-1]) < 1e-13:
                out.pop()
            return out
        if node.op == "*":
            if not p1 or not p2:
                return []
            out = [0j] * (len(p1) + len(p2) - 1)
            for i, c1 in enumerate(p1):
                for j, c2 in enumerate(p2):
                    out[i + j] += c1 * c2
            while out and abs(out[-1]) < 1e-13:
                out.pop()
            if len(out) - 1 > 2:
                raise ParseError("Surds are only supported in linear and quadratic equations")
            return out
        if node.op == "/":
            if node.right.has_var or len(p2) > 1:
                raise ParseError("Surds cannot be combined with variable denominators")
            if not p2 or abs(p2[0]) < 1e-15:
                raise ParseError("Division by zero")
            d0 = p2[0]
            return [c / d0 for c in p1]
    if isinstance(node, Pow):
        p = _ast_to_complex_poly(node.base)
        if node.exp == 0:
            return [1.0 + 0j]
        res = [1.0 + 0j]
        for _ in range(node.exp):
            if not p:
                res = []
                break
            nxt = [0j] * (len(res) + len(p) - 1)
            for i, c1 in enumerate(res):
                for j, c2 in enumerate(p):
                    nxt[i + j] += c1 * c2
            res = nxt
        while res and abs(res[-1]) < 1e-13:
            res.pop()
        if len(res) - 1 > 2:
            raise ParseError("Surds are only supported in linear and quadratic equations")
        return res
    raise ParseError(f"Unsupported AST node: {type(node).__name__}")


def _solve_surd_branch(lhs: Expr, rhs: Expr) -> tuple[bool, list[complex]]:
    if has_var_in_denominator(lhs) or has_var_in_denominator(rhs):
        raise ParseError("Surds cannot be combined with variable denominators")
    if lhs.deg > 2 or rhs.deg > 2:
        raise ParseError("Surds are only supported in linear and quadratic equations")

    try:
        p1 = _ast_to_surd_poly(lhs)
        p2 = _ast_to_surd_poly(rhs)
        diff = _surd_poly_sub(p1, p2)
        if not diff:
            return True, []
        c_list = [_surd_to_complex(c) for c in diff]
    except _SurdComplexFallback:
        cp1 = _ast_to_complex_poly(lhs)
        cp2 = _ast_to_complex_poly(rhs)
        n = max(len(cp1), len(cp2))
        c_list = [
            (cp1[i] if i < len(cp1) else 0j) - (cp2[i] if i < len(cp2) else 0j)
            for i in range(n)
        ]
        while c_list and abs(c_list[-1]) < 1e-12:
            c_list.pop()
        if not c_list:
            return True, []

    deg = len(c_list) - 1
    if deg == 0:
        return False, []
    if deg == 1:
        return False, [-c_list[0] / c_list[1]]
    if deg == 2:
        return False, _solve_quadratic_complex(c_list[2], c_list[1], c_list[0])
    raise ParseError("Surds are only supported in linear and quadratic equations")


# ---------------------------------------------------------------------------
# Root normalization, matching, and public solset API
# ---------------------------------------------------------------------------


def _clean_root(z: complex) -> complex:
    re = 0.0 if abs(z.real) < 1e-12 else float(z.real)
    im = 0.0 if abs(z.imag) < 1e-11 else float(z.imag)
    return complex(re, im)


def _dedup_roots(roots: list[complex], tol: float = ROOT_TOL) -> tuple[complex, ...]:
    unique: list[complex] = []
    for r in roots:
        cr = _clean_root(r)
        if not any(abs(cr - u) < tol for u in unique):
            unique.append(cr)
    unique.sort(key=lambda z: (round(z.real, 7), round(z.imag, 7)))
    return tuple(unique)


def _solve_branch(lhs: Expr, rhs: Expr) -> tuple[bool, list[complex]]:
    denoms: list[Poly] = []
    try:
        n1, d1 = _ast_to_rational(lhs, denoms)
        n2, d2 = _ast_to_rational(rhs, denoms)
    except _IrrationalSurdSignal:
        return _solve_surd_branch(lhs, rhs)

    num, den = _reduce_rat(_poly_sub(_poly_mul(n1, d2), _poly_mul(n2, d1)), _poly_mul(d1, d2))
    if _poly_deg(den) >= 1:
        denoms.append(_poly_monic(den))

    if not num:
        return True, []

    raw_roots = _solve_rational_poly(num)
    filtered: list[complex] = []
    for r in raw_roots:
        excluded = False
        for d_poly in denoms:
            if abs(_poly_eval_complex(d_poly, r)) < DENOM_TOL:
                excluded = True
                break
        if not excluded:
            filtered.append(r)
    return False, filtered


def _coerce_branches(
    branches: list[tuple[Expr, Expr]] | str,
    var: str,
    prev_lhs: Expr | None = None,
) -> list[tuple[Expr, Expr]]:
    if isinstance(branches, str):
        return parse_line(branches, var=var, prev_lhs=prev_lhs)
    return branches


def solset(
    branches: list[tuple[Expr, Expr]] | str,
    var: str = "x",
    prev_lhs: Expr | None = None,
) -> SolutionSet:
    """Compute the complex solution set of parsed equation branches."""
    branch_list = _coerce_branches(branches, var=var, prev_lhs=prev_lhs)
    all_roots: list[complex] = []
    try:
        for lhs, rhs in branch_list:
            is_all, roots = _solve_branch(lhs, rhs)
            if is_all:
                return SolutionSet(is_all=True, roots=())
            all_roots.extend(roots)
    except (OverflowError, ZeroDivisionError) as exc:
        # Float conversion of extreme coefficients; report as unreadable, never a 500
        raise ParseError("Numbers in this line are too large to check") from exc
    return SolutionSet(is_all=False, roots=_dedup_roots(all_roots))


def _match_roots(r1: tuple[complex, ...], r2: tuple[complex, ...], tol: float) -> bool:
    if len(r1) != len(r2):
        return False
    n = len(r1)
    if n == 0:
        return True
    used = [False] * n

    def backtrack(idx: int) -> bool:
        if idx == n:
            return True
        target = r1[idx]
        for j in range(n):
            if not used[j] and abs(target - r2[j]) <= tol:
                used[j] = True
                if backtrack(idx + 1):
                    return True
                used[j] = False
        return False

    return backtrack(0)


def same_solset(a: SolutionSet, b: SolutionSet, tol: float = ROOT_TOL) -> bool:
    """Return True if two SolutionSets are equal within tolerance over C."""
    if a.is_all and b.is_all:
        return True
    if a.is_all != b.is_all:
        return False
    return _match_roots(a.roots, b.roots, tol=tol)


def check_step(
    prev_branches: list[tuple[Expr, Expr]] | str,
    curr_branches: list[tuple[Expr, Expr]] | str,
    var: str = "x",
) -> StepVerdict:
    """Compare consecutive equation steps over C."""
    s1 = solset(prev_branches, var=var)
    s2 = solset(curr_branches, var=var)

    if s1.is_all and s2.is_all:
        return "holds"
    if s1.is_all != s2.is_all:
        return "broke"
    if _match_roots(s1.roots, s2.roots, tol=ROOT_TOL):
        return "holds"
    if _match_roots(s1.roots, s2.roots, tol=ROUND_TOL):
        return "rounded"
    return "broke"


def check_chain(
    question_text: str,
    lines_text: list[str],
    var: str | None = None,
) -> ChainResult:
    """Check a full student working chain line by line against the question."""
    resolved_var = var if var is not None else detect_var(question_text)
    q_branches = parse_line(question_text, var=resolved_var)
    q_sol = solset(q_branches, var=resolved_var)

    verdicts: list[Verdict] = []
    active: int | None = None
    broken_seen = False

    ref_branches = q_branches
    ref_sol = q_sol
    prev_lhs = q_branches[-1][0] if q_branches else None

    for idx, line_text in enumerate(lines_text):
        try:
            curr_branches = parse_line(line_text, var=resolved_var, prev_lhs=prev_lhs)
            curr_sol = solset(curr_branches, var=resolved_var)
        except ParseError:
            verdicts.append("unchecked")
            continue

        if ref_sol.is_all and curr_sol.is_all:
            step_v: StepVerdict = "holds"
        elif ref_sol.is_all != curr_sol.is_all:
            step_v = "broke"
        elif _match_roots(ref_sol.roots, curr_sol.roots, tol=ROOT_TOL):
            step_v = "holds"
        elif _match_roots(ref_sol.roots, curr_sol.roots, tol=ROUND_TOL):
            step_v = "rounded"
        else:
            step_v = "broke"

        if not broken_seen:
            if step_v == "holds":
                verdicts.append("holds")
            else:
                verdicts.append(step_v)
                broken_seen = True
                active = idx
        else:
            if step_v == "holds":
                verdicts.append("carried")
            else:
                verdicts.append(step_v)

        ref_branches = curr_branches
        ref_sol = curr_sol
        if curr_branches:
            prev_lhs = curr_branches[-1][0]

    return ChainResult(
        verdicts=verdicts,
        active=active,
        var=resolved_var,
        question_branches=q_branches,
        question_solset=q_sol,
    )


# ---------------------------------------------------------------------------
# Solved-form check & anti-guess barrier
# ---------------------------------------------------------------------------


def _is_branch_solved(lhs: Expr, rhs: Expr, var: str) -> bool:
    if isinstance(lhs, Var) and lhs.name == var and not rhs.has_var:
        return True
    if isinstance(rhs, Var) and rhs.name == var and not lhs.has_var:
        return True
    return False


def is_solved_form(text: str, var: str = "x", prev_lhs: Expr | None = None) -> bool:
    """Return True iff every branch has the form `x = <constant>` (or `<constant> = x`)."""
    try:
        branches = parse_line(text, var=var, prev_lhs=prev_lhs)
    except ParseError:
        return False
    return bool(branches) and all(_is_branch_solved(lhs, rhs, var) for lhs, rhs in branches)


def _eval_zero_const(node: Expr) -> bool:
    if node.has_var:
        return False
    exact = eval_const_fraction(node)
    if exact is not None:
        return exact == 0
    return abs(eval_const_complex(node)) < 1e-12


def _is_linear_or_const_factor(node: Expr) -> bool:
    if node.deg <= 1 and not has_var_in_denominator(node):
        return True
    if isinstance(node, Pow) and node.base.deg <= 1 and not has_var_in_denominator(node.base):
        return True
    if isinstance(node, UnaryOp):
        return _is_linear_or_const_factor(node.operand)
    if isinstance(node, BinOp) and node.op == "*":
        return _is_linear_or_const_factor(node.left) and _is_linear_or_const_factor(node.right)
    return False


def _is_factorised_branch(lhs: Expr, rhs: Expr) -> bool:
    if _eval_zero_const(rhs):
        expr = lhs
    elif _eval_zero_const(lhs):
        expr = rhs
    else:
        return False

    if isinstance(expr, UnaryOp):
        expr = expr.operand
    if isinstance(expr, BinOp) and expr.op == "*":
        return _is_linear_or_const_factor(expr.left) and _is_linear_or_const_factor(expr.right)
    if isinstance(expr, Pow) and expr.exp >= 2 and expr.base.deg <= 1:
        return not has_var_in_denominator(expr.base)
    return False


def _is_square_equals_const_expr(node: Expr) -> bool:
    if isinstance(node, UnaryOp):
        return _is_square_equals_const_expr(node.operand)
    if isinstance(node, Pow) and node.exp == 2 and node.base.has_var and node.base.deg == 1:
        return not has_var_in_denominator(node.base)
    if isinstance(node, BinOp) and node.op == "*":
        if not node.left.has_var and _is_square_equals_const_expr(node.right):
            return True
        if not node.right.has_var and _is_square_equals_const_expr(node.left):
            return True
    if isinstance(node, BinOp) and node.op == "/":
        if not node.right.has_var and _is_square_equals_const_expr(node.left):
            return True
    return False


def _is_square_equals_const_branch(lhs: Expr, rhs: Expr) -> bool:
    if not rhs.has_var and _is_square_equals_const_expr(lhs):
        return True
    if not lhs.has_var and _is_square_equals_const_expr(rhs):
        return True
    return False


def _is_linear_branch(lhs: Expr, rhs: Expr) -> bool:
    return (
        lhs.deg <= 1
        and rhs.deg <= 1
        and not has_var_in_denominator(lhs)
        and not has_var_in_denominator(rhs)
    )


def _leads_to_solved_form(prev_branches: list[tuple[Expr, Expr]], var: str) -> bool:
    if not prev_branches:
        return False
    for lhs, rhs in prev_branches:
        if (
            _is_branch_solved(lhs, rhs, var)
            or _is_linear_branch(lhs, rhs)
            or _is_factorised_branch(lhs, rhs)
            or _is_square_equals_const_branch(lhs, rhs)
        ):
            continue
        return False
    return True


def is_guess_barrier(
    prev_text: str,
    curr_text: str,
    var: str = "x",
    prev_lhs: Expr | None = None,
) -> bool:
    """Return True if curr_text is a bare `x = c` guess without a leading step."""
    try:
        prev_branches = parse_line(prev_text, var=var, prev_lhs=prev_lhs)
    except ParseError:
        return False
    next_lhs = prev_branches[-1][0] if prev_branches else None
    if not is_solved_form(curr_text, var=var, prev_lhs=next_lhs):
        return False
    return not _leads_to_solved_form(prev_branches, var=var)


# ---------------------------------------------------------------------------
# Break Test selection & probe verification
# ---------------------------------------------------------------------------


def _in_roots(val: complex, roots: tuple[complex, ...], tol: float = 1e-7) -> bool:
    return any(abs(val - r) < tol for r in roots)


def _eval_branch_sides(
    lhs: Expr, rhs: Expr, v: int
) -> tuple[Fraction | float, Fraction | float] | None:
    try:
        q = Fraction(v)
        lv = eval_fraction(lhs, q)
        rv = eval_fraction(rhs, q)
        if lv is not None and rv is not None:
            return lv, rv
        lc = eval_complex(lhs, complex(v))
        rc = eval_complex(rhs, complex(v))
        if abs(lc.imag) > 1e-9 or abs(rc.imag) > 1e-9:
            return None
        return lc.real, rc.real
    except (ZeroDivisionError, OverflowError, ParseError):
        return None


def eval_lhs(
    line_text: str,
    val: int | Fraction,
    var: str = "x",
    prev_lhs: Expr | None = None,
) -> Fraction | float | None:
    """Safely evaluate the left-hand side of a single-equation line at val."""
    branches = parse_line(line_text, var=var, prev_lhs=prev_lhs)
    if len(branches) != 1:
        return None
    if isinstance(val, Fraction):
        try:
            lv = eval_fraction(branches[0][0], val)
            if lv is not None:
                return lv
            lc = eval_complex(branches[0][0], complex(float(val)))
            return lc.real if abs(lc.imag) < 1e-9 else None
        except (ZeroDivisionError, OverflowError, ParseError):
            return None
    sides = _eval_branch_sides(branches[0][0], branches[0][1], int(val))
    return sides[0] if sides is not None else None


def break_test(
    prev_text: str,
    broken_text: str,
    question_text: str,
    var: str = "x",
    used_values: set[int] | None = None,
    allow_find_another: bool = True,
    prev_lhs: Expr | None = None,
) -> BreakProbe | None:
    """Select a safe Break Test probe that never discloses a valid root."""
    used = used_values or set()
    q_branches = parse_line(question_text, var=var)
    resolved_prev_lhs = (
        prev_lhs if prev_lhs is not None else (q_branches[-1][0] if q_branches else None)
    )
    p_branches = parse_line(prev_text, var=var, prev_lhs=resolved_prev_lhs)
    b_branches = parse_line(
        broken_text,
        var=var,
        prev_lhs=p_branches[-1][0] if p_branches else None,
    )

    q_sol = solset(q_branches, var=var)
    p_sol = solset(p_branches, var=var)
    b_sol = solset(b_branches, var=var)

    gained = [r for r in b_sol.roots if not _in_roots(r, p_sol.roots) and not _in_roots(r, q_sol.roots)]
    lost = [r for r in p_sol.roots if not _in_roots(r, b_sol.roots)]

    # 1. substitute: wrong integer root created by broken line, safe from question & prev
    if len(p_branches) == 1 and not q_sol.is_all and not p_sol.is_all:
        int_candidates: list[int] = []
        for r in gained:
            if abs(r.imag) < 1e-9 and abs(r.real - round(r.real)) < 1e-9:
                iv = int(round(r.real))
                if iv not in used and not _in_roots(complex(iv), q_sol.roots) and not _in_roots(complex(iv), p_sol.roots):
                    int_candidates.append(iv)
        int_candidates.sort(key=lambda x: (abs(x), x))
        for iv in int_candidates:
            sides = _eval_branch_sides(p_branches[0][0], p_branches[0][1], iv)
            if sides is not None:
                lv, rv = sides
                if abs(float(lv) - float(rv)) > 1e-7:
                    return BreakProbe(
                        mode="substitute",
                        value=iv,
                        expected=lv,
                        prev_line=prev_text,
                        rhs_value=rv,
                    )

    # 2. find_another: a root of prev was lost (never reveals the lost root)
    if allow_find_another and lost and not p_sol.is_all:
        return BreakProbe(
            mode="find_another",
            value=None,
            expected=None,
            prev_line=prev_text,
            rhs_value=None,
        )

    # 3. compare: small non-root integer evaluated in prev's lhs
    if len(p_branches) == 1:
        candidates = [1, 2, 3, -1, -2, 0, 4, -3, 5, -4, 6, -5, 7, -6, 8, -7, 9, 10, -8, -9, -10]
        for iv in candidates:
            if iv in used:
                continue
            c_iv = complex(iv)
            if (
                (not q_sol.is_all and _in_roots(c_iv, q_sol.roots))
                or (not p_sol.is_all and _in_roots(c_iv, p_sol.roots))
                or (not b_sol.is_all and _in_roots(c_iv, b_sol.roots))
            ):
                continue
            sides = _eval_branch_sides(p_branches[0][0], p_branches[0][1], iv)
            if sides is not None:
                lv, rv = sides
                return BreakProbe(
                    mode="compare",
                    value=iv,
                    expected=lv,
                    prev_line=prev_text,
                    rhs_value=rv,
                )

    return None


def parse_probe_number(text: str) -> Fraction | float:
    """Parse a student's numeric probe answer safely without eval."""
    node = parse_expr(text, var="__no_var__")
    try:
        exact = eval_const_fraction(node)
        if exact is not None:
            return exact
        val = eval_const_complex(node)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ParseError("That number is too large") from exc
    if abs(val.imag) > 1e-9:
        raise ParseError("Expected a real number")
    return val.real


def same_number(user_text: str, expected: Fraction | float | complex, tol: float = 1e-6) -> bool:
    """Return True if user_text parses to a number matching expected."""
    try:
        val = parse_probe_number(user_text)
    except ParseError:
        return False
    if isinstance(val, Fraction) and isinstance(expected, Fraction):
        return val == expected
    try:
        return abs(complex(float(val)) - complex(expected)) <= tol
    except OverflowError:
        return False
