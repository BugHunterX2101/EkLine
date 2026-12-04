"""Seeded twin-question generator verified by checker.solset."""

from __future__ import annotations

import random
import re
from typing import Iterable

from app.checker import SolutionSet, same_solset, solset
from app.mathparse import parse_line


def _coerce_avoid(
    avoid_roots: SolutionSet | Iterable[complex | float | int] | str | None,
    var: str,
) -> SolutionSet | None:
    if avoid_roots is None:
        return None
    if isinstance(avoid_roots, SolutionSet):
        return avoid_roots
    if isinstance(avoid_roots, str):
        return solset(avoid_roots, var=var)
    roots = tuple(complex(r) for r in avoid_roots)
    return SolutionSet(is_all=False, roots=roots)


def _format_quadratic(a: int, b: int, c: int, var: str) -> str:
    """Format a*var^2 + b*var + c = 0 cleanly without 1x or '+ -'."""
    parts: list[str] = []
    if a == 1:
        parts.append(f"{var}^2")
    elif a == -1:
        parts.append(f"-{var}^2")
    else:
        parts.append(f"{a}{var}^2")

    if b == 1:
        parts.append(f"+{var}")
    elif b == -1:
        parts.append(f"-{var}")
    elif b > 0:
        parts.append(f"+{b}{var}")
    elif b < 0:
        parts.append(f"{b}{var}")

    if c > 0:
        parts.append(f"+{c}")
    elif c < 0:
        parts.append(f"{c}")

    return "".join(parts) + "=0"


def _is_clean_format(eq: str, var: str) -> bool:
    if "+ -" in eq or "+-" in eq or "--" in eq or "-+" in eq:
        return False
    # Reject standalone coefficient 1 before var (e.g. 1x, +1x, -1x), while allowing 11x, 21x
    if re.search(rf"(?<!\d)1{re.escape(var)}\b", eq):
        return False
    return True


def _is_whole_number_roots(s: SolutionSet) -> bool:
    if s.is_all or len(s.roots) != 2:
        return False
    for r in s.roots:
        if abs(r.imag) >= 1e-9:
            return False
        if abs(r.real - round(r.real)) >= 1e-9:
            return False
    return True


def _candidate(tag: str, r: random.Random, var: str, widen: int = 0) -> str:
    if tag == "square_over_sum":
        a = r.randint(2, 7 + widen)
        k = r.randint(a + 1, a + 9 + widen)
        return f"({var}+{a})^2={k * k}"

    if tag == "factor_sign":
        p = r.randint(2, 9 + widen)
        q = r.randint(1, p - 1)
        b = -(p - q)
        c = -(p * q)
        return _format_quadratic(1, b, c, var)

    if tag == "divided_by_variable":
        k = r.randint(2, 12 + widen)
        return f"{var}^2={k}{var}"

    if tag == "lost_plus_minus":
        k = r.randint(2, 12 + widen)
        return f"{var}^2={k * k}"

    # General factorisation fallback ("none" or unrecognized tag)
    choices = [v for v in range(-9 - widen, 10 + widen) if v != 0]
    p = r.choice(choices)
    q = r.choice([v for v in choices if v != p and v != -p])
    return _format_quadratic(1, -(p + q), p * q, var)


def make(
    tag: str,
    rng: random.Random | int | None = None,
    avoid_roots: SolutionSet | Iterable[complex | float | int] | str | None = None,
    var: str = "x",
) -> str:
    """Generate a verified twin equation with whole-number roots distinct from avoid_roots."""
    if isinstance(rng, random.Random):
        r = rng
    elif isinstance(rng, int):
        r = random.Random(rng)
    else:
        r = random.Random()

    avoid_sol = _coerce_avoid(avoid_roots, var=var)
    avoid = tuple(avoid_sol.roots) if avoid_sol is not None else ()

    # Pass 1 (strict): no non-zero twin root may equal any avoided root, so a twin
    # never repeats the original answer or the previous twin. Zero is exempt because
    # it is structural for the divided_by_variable family (x^2 = kx).
    # Pass 2 (fallback): only reject an identical solution set.
    for strict in (True, False):
        for attempt in range(300):
            widen = 0 if attempt < 200 else 10
            eq = _candidate(tag, r, var=var, widen=widen)
            if not _is_clean_format(eq, var):
                continue
            branches = parse_line(eq, var=var)
            s = solset(branches, var=var)
            if not _is_whole_number_roots(s):
                continue
            if avoid_sol is not None and same_solset(s, avoid_sol):
                continue
            if strict and any(
                abs(root) > 1e-9 and any(abs(root - a) < 1e-6 for a in avoid)
                for root in s.roots
            ):
                continue
            return eq

    raise RuntimeError(f"Failed to generate verified twin for tag={tag!r}")
