"""Deterministic error-tag classifier for broken algebra steps."""

from __future__ import annotations

from typing import Literal

from app.checker import _in_roots, same_solset, solset
from app.mathparse import (
    BinOp,
    Expr,
    ParseError,
    Pow,
    UnaryOp,
    detect_var,
    parse_line,
)

ErrorTag = Literal[
    "square_over_sum",
    "divided_by_variable",
    "factor_sign",
    "lost_plus_minus",
    "none",
]


def _flatten_sum_terms(node: Expr) -> list[Expr]:
    if isinstance(node, UnaryOp):
        if node.op == "+":
            return _flatten_sum_terms(node.operand)
        return [UnaryOp("-", t) for t in _flatten_sum_terms(node.operand)]
    if isinstance(node, BinOp):
        if node.op == "+":
            return _flatten_sum_terms(node.left) + _flatten_sum_terms(node.right)
        if node.op == "-":
            return _flatten_sum_terms(node.left) + [
                UnaryOp("-", t) for t in _flatten_sum_terms(node.right)
            ]
    return [node]


def _naive_square_over_sum(node: Expr) -> tuple[Expr, bool]:
    """Replace (a + b)^2 with a^2 + b^2 across the AST; return (new_node, changed)."""
    if isinstance(node, Pow):
        new_base, base_changed = _naive_square_over_sum(node.base)
        if node.exp == 2 and new_base.has_var:
            terms = _flatten_sum_terms(new_base)
            if len(terms) >= 2:
                acc: Expr = Pow(terms[0], 2)
                for t in terms[1:]:
                    acc = BinOp("+", acc, Pow(t, 2))
                return acc, True
        return Pow(new_base, node.exp), base_changed
    if isinstance(node, UnaryOp):
        op_node, changed = _naive_square_over_sum(node.operand)
        return UnaryOp(node.op, op_node), changed
    if isinstance(node, BinOp):
        l_node, l_changed = _naive_square_over_sum(node.left)
        r_node, r_changed = _naive_square_over_sum(node.right)
        return BinOp(node.op, l_node, r_node), (l_changed or r_changed)
    return node, False


def _has_square(branches: list[tuple[Expr, Expr]]) -> bool:
    def walk(node: Expr) -> bool:
        if isinstance(node, Pow) and node.exp >= 2 and node.base.has_var:
            return True
        if isinstance(node, BinOp):
            if node.op == "*" and node.left.has_var and node.right.has_var:
                return True
            return walk(node.left) or walk(node.right)
        if isinstance(node, UnaryOp):
            return walk(node.operand)
        return False

    return any(walk(lhs) or walk(rhs) for lhs, rhs in branches)


def _match_sign_flipped(lost: list[complex], gained: list[complex]) -> bool:
    if not lost or len(lost) != len(gained):
        return False
    if any(abs(r) < 1e-9 for r in lost):
        return False
    used = [False] * len(gained)
    for r in lost:
        target = -r
        matched = False
        for j, g in enumerate(gained):
            if not used[j] and abs(target - g) < 1e-9:
                used[j] = True
                matched = True
                break
        if not matched:
            return False
    return True


def tag(
    prev_text: str,
    curr_text: str,
    var: str | None = None,
    prev_lhs: Expr | None = None,
) -> ErrorTag:
    """Classify the likely error between prev_text and curr_text in fixed rule order."""
    resolved_var = var if var is not None else detect_var(prev_text)
    try:
        prev_branches = parse_line(prev_text, var=resolved_var, prev_lhs=prev_lhs)
        next_lhs = prev_branches[-1][0] if prev_branches else None
        curr_branches = parse_line(curr_text, var=resolved_var, prev_lhs=next_lhs)
        prev_sol = solset(prev_branches, var=resolved_var)
        curr_sol = solset(curr_branches, var=resolved_var)
    except ParseError:
        return "none"

    if prev_sol.is_all or curr_sol.is_all:
        return "none"
    if same_solset(prev_sol, curr_sol):
        return "none"

    # 1. square_over_sum: (a+b)^2 -> a^2 + b^2 reproduces curr_sol
    transformed_branches: list[tuple[Expr, Expr]] = []
    any_changed = False
    for lhs, rhs in prev_branches:
        nl, cl = _naive_square_over_sum(lhs)
        nr, cr = _naive_square_over_sum(rhs)
        transformed_branches.append((nl, nr))
        any_changed = any_changed or cl or cr
    if any_changed:
        try:
            trans_sol = solset(transformed_branches, var=resolved_var)
            if not trans_sol.is_all and same_solset(trans_sol, curr_sol):
                return "square_over_sum"
        except ParseError:
            pass

    lost = [r for r in prev_sol.roots if not _in_roots(r, curr_sol.roots)]
    gained = [r for r in curr_sol.roots if not _in_roots(r, prev_sol.roots)]

    # 2. divided_by_variable: only the root 0 vanished
    if not gained and len(lost) == 1 and abs(lost[0]) < 1e-9:
        return "divided_by_variable"

    # 3. factor_sign: lost roots reappear with opposite sign
    if _match_sign_flipped(lost, gained):
        return "factor_sign"

    # 4. lost_plus_minus: roots lost from a line containing a square
    if lost and not gained and _has_square(prev_branches):
        return "lost_plus_minus"

    return "none"
