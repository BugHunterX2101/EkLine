"""Clean-room tokenizer and recursive-descent parser for Class 10 algebra.

Never calls eval, exec, sympify, or parse_expr.
"""

from __future__ import annotations

import cmath
from dataclasses import dataclass
from fractions import Fraction
from typing import Literal

MAX_LEN = 120
MAX_NESTING = 60
MAX_DIGITS = 7
MAX_EXPONENT = 4
MAX_DEGREE = 6
MAX_PLUS_MINUS = 2
# Upper bound on the decimal digits any constant in a line can reach. It stops
# nested powers such as ((9^4)^4)^4... from building astronomically large
# integers (a CPU/memory DoS) and keeps every value convertible to float.
MAX_MAGNITUDE_DIGITS = 400
_ASCII_DIGITS = frozenset("0123456789")


class ParseError(ValueError):
    """Raised when a math line cannot be parsed or violates safety caps."""


# ---------------------------------------------------------------------------
# AST nodes
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Expr:
    deg: int
    has_var: bool
    has_sqrt: bool
    # Conservative upper bound on the digits of any number this node evaluates to.
    mag: int


def _check_mag(mag: int) -> int:
    if mag > MAX_MAGNITUDE_DIGITS:
        raise ParseError("Numbers in this line are too large")
    return mag


@dataclass(frozen=True)
class Num(Expr):
    value: Fraction

    def __init__(self, value: Fraction) -> None:
        object.__setattr__(self, "deg", 0)
        object.__setattr__(self, "has_var", False)
        object.__setattr__(self, "has_sqrt", False)
        object.__setattr__(
            self,
            "mag",
            len(str(abs(value.numerator))) + len(str(value.denominator)),
        )
        object.__setattr__(self, "value", value)


@dataclass(frozen=True)
class Var(Expr):
    name: str

    def __init__(self, name: str) -> None:
        object.__setattr__(self, "deg", 1)
        object.__setattr__(self, "has_var", True)
        object.__setattr__(self, "has_sqrt", False)
        object.__setattr__(self, "mag", 1)
        object.__setattr__(self, "name", name)


@dataclass(frozen=True)
class Sqrt(Expr):
    arg: Expr

    def __init__(self, arg: Expr) -> None:
        if arg.has_var:
            raise ParseError("Square root of a variable is not supported")
        object.__setattr__(self, "deg", 0)
        object.__setattr__(self, "has_var", False)
        object.__setattr__(self, "has_sqrt", True)
        object.__setattr__(self, "mag", arg.mag)
        object.__setattr__(self, "arg", arg)


@dataclass(frozen=True)
class UnaryOp(Expr):
    op: Literal["+", "-"]
    operand: Expr

    def __init__(self, op: Literal["+", "-"], operand: Expr) -> None:
        object.__setattr__(self, "deg", operand.deg)
        object.__setattr__(self, "has_var", operand.has_var)
        object.__setattr__(self, "has_sqrt", operand.has_sqrt)
        object.__setattr__(self, "mag", operand.mag)
        object.__setattr__(self, "op", op)
        object.__setattr__(self, "operand", operand)


@dataclass(frozen=True)
class BinOp(Expr):
    op: Literal["+", "-", "*", "/"]
    left: Expr
    right: Expr

    def __init__(self, op: Literal["+", "-", "*", "/"], left: Expr, right: Expr) -> None:
        mag = _check_mag(left.mag + right.mag + (1 if op in ("+", "-") else 0))
        if op in ("+", "-"):
            deg = max(left.deg, right.deg)
        elif op == "*":
            deg = left.deg + right.deg
            if deg > MAX_DEGREE:
                raise ParseError(f"Expression degree exceeds maximum of {MAX_DEGREE}")
        elif op == "/":
            if not right.has_var:
                exact_r = eval_const_fraction(right)
                if exact_r is not None:
                    if exact_r == 0:
                        raise ParseError("Division by zero")
                else:
                    try:
                        c_val = eval_const_complex(right)
                    except (OverflowError, ZeroDivisionError) as exc:
                        raise ParseError("Numbers in this line are too large") from exc
                    if abs(c_val) < 1e-15:
                        raise ParseError("Division by zero")
            deg = max(left.deg, right.deg)
        else:
            raise ParseError(f"Unsupported operator {op!r}")

        object.__setattr__(self, "deg", deg)
        object.__setattr__(self, "has_var", left.has_var or right.has_var)
        object.__setattr__(self, "has_sqrt", left.has_sqrt or right.has_sqrt)
        object.__setattr__(self, "mag", mag)
        object.__setattr__(self, "op", op)
        object.__setattr__(self, "left", left)
        object.__setattr__(self, "right", right)


@dataclass(frozen=True)
class Pow(Expr):
    base: Expr
    exp: int

    def __init__(self, base: Expr, exp: int) -> None:
        if exp < 0 or exp > MAX_EXPONENT:
            raise ParseError(f"Exponent must be between 0 and {MAX_EXPONENT}")
        deg = base.deg * exp
        if deg > MAX_DEGREE:
            raise ParseError(f"Expression degree exceeds maximum of {MAX_DEGREE}")
        mag = _check_mag(max(1, base.mag * exp))
        object.__setattr__(self, "deg", deg)
        object.__setattr__(self, "mag", mag)
        object.__setattr__(self, "has_var", base.has_var)
        object.__setattr__(self, "has_sqrt", base.has_sqrt)
        object.__setattr__(self, "base", base)
        object.__setattr__(self, "exp", exp)


# ---------------------------------------------------------------------------
# AST evaluation & inspection helpers
# ---------------------------------------------------------------------------


def eval_const_fraction(node: Expr) -> Fraction | None:
    """Evaluate a variable-free AST to an exact Fraction if possible, else None."""
    if node.has_var:
        return None
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Sqrt):
        inner = eval_const_fraction(node.arg)
        if inner is None or inner < 0:
            return None
        num_sq = _isqrt_exact(inner.numerator)
        den_sq = _isqrt_exact(inner.denominator)
        if num_sq is not None and den_sq is not None:
            return Fraction(num_sq, den_sq)
        return None
    if isinstance(node, UnaryOp):
        v = eval_const_fraction(node.operand)
        if v is None:
            return None
        return v if node.op == "+" else -v
    if isinstance(node, BinOp):
        lv = eval_const_fraction(node.left)
        rv = eval_const_fraction(node.right)
        if lv is None or rv is None:
            return None
        if node.op == "+":
            return lv + rv
        if node.op == "-":
            return lv - rv
        if node.op == "*":
            return lv * rv
        if node.op == "/":
            if rv == 0:
                raise ParseError("Division by zero")
            return lv / rv
    if isinstance(node, Pow):
        bv = eval_const_fraction(node.base)
        if bv is None:
            return None
        return bv ** node.exp
    return None


def eval_const_complex(node: Expr) -> complex:
    """Evaluate a variable-free AST to complex."""
    return eval_complex(node, 0j)


def eval_complex(node: Expr, var_val: complex) -> complex:
    """Evaluate an AST at var = var_val over complex numbers."""
    if isinstance(node, Num):
        return complex(float(node.value))
    if isinstance(node, Var):
        return complex(var_val)
    if isinstance(node, Sqrt):
        inner = eval_complex(node.arg, var_val)
        return cmath.sqrt(inner)
    if isinstance(node, UnaryOp):
        v = eval_complex(node.operand, var_val)
        return v if node.op == "+" else -v
    if isinstance(node, BinOp):
        lv = eval_complex(node.left, var_val)
        rv = eval_complex(node.right, var_val)
        if node.op == "+":
            return lv + rv
        if node.op == "-":
            return lv - rv
        if node.op == "*":
            return lv * rv
        if node.op == "/":
            if abs(rv) < 1e-15:
                raise ZeroDivisionError("Division by zero during evaluation")
            return lv / rv
    if isinstance(node, Pow):
        bv = eval_complex(node.base, var_val)
        return bv ** node.exp
    raise ParseError(f"Unsupported AST node: {type(node).__name__}")


def eval_fraction(node: Expr, var_val: Fraction) -> Fraction | None:
    """Evaluate an AST at var = var_val as exact Fraction if no irrational surd."""
    if isinstance(node, Num):
        return node.value
    if isinstance(node, Var):
        return var_val
    if isinstance(node, Sqrt):
        return eval_const_fraction(node)
    if isinstance(node, UnaryOp):
        v = eval_fraction(node.operand, var_val)
        if v is None:
            return None
        return v if node.op == "+" else -v
    if isinstance(node, BinOp):
        lv = eval_fraction(node.left, var_val)
        rv = eval_fraction(node.right, var_val)
        if lv is None or rv is None:
            return None
        if node.op == "+":
            return lv + rv
        if node.op == "-":
            return lv - rv
        if node.op == "*":
            return lv * rv
        if node.op == "/":
            if rv == 0:
                raise ZeroDivisionError("Division by zero during evaluation")
            return lv / rv
    if isinstance(node, Pow):
        bv = eval_fraction(node.base, var_val)
        if bv is None:
            return None
        return bv ** node.exp
    return None


def has_var_in_denominator(node: Expr) -> bool:
    """Return True if any division sub-expression has a variable in its denominator."""
    if isinstance(node, BinOp):
        if node.op == "/" and node.right.has_var:
            return True
        return has_var_in_denominator(node.left) or has_var_in_denominator(node.right)
    if isinstance(node, UnaryOp):
        return has_var_in_denominator(node.operand)
    if isinstance(node, Pow):
        return has_var_in_denominator(node.base)
    if isinstance(node, Sqrt):
        return has_var_in_denominator(node.arg)
    return False


def _isqrt_exact(n: int) -> int | None:
    if n < 0:
        return None
    r = int(n ** 0.5)
    # Adjust for large integers where float sqrt might be off by 1
    while (r + 1) * (r + 1) <= n:
        r += 1
    while r * r > n:
        r -= 1
    return r if r * r == n else None


# ---------------------------------------------------------------------------
# Normalization & tokenization
# ---------------------------------------------------------------------------

_REPLACEMENTS = (
    ("\u2212", "-"),  # minus sign −
    ("\u2013", "-"),  # en dash –
    ("\u2014", "-"),  # em dash —
    ("\u00d7", "*"),  # multiplication ×
    ("\u00b7", "*"),  # middle dot ·
    ("\u00f7", "/"),  # division ÷
    ("\u00b2", "^2"), # superscript 2 ²
    ("\u00b3", "^3"), # superscript 3 ³
    ("\u2074", "^4"), # superscript 4 ⁴
    # Remaining superscript digits (exponents above 4 are rejected later with a clear message)
    ("\u2070", "^0"),
    ("\u00b9", "^1"),
    ("\u2075", "^5"),
    ("\u2076", "^6"),
    ("\u2077", "^7"),
    ("\u2078", "^8"),
    ("\u2079", "^9"),
    ("**", "^"),
    ("\u221a", " sqrt "),  # square root √
)


@dataclass(frozen=True)
class Token:
    kind: Literal["NUM", "VAR", "SQRT", "OP", "PM", "SEP", "LPAREN", "RPAREN"]
    value: str
    raw: str = ""


def _normalize(text: str) -> str:
    out = text
    for old, new in _REPLACEMENTS:
        out = out.replace(old, new)
    return out


def detect_var(text: str, default: str = "x") -> str:
    """Detect a single-letter variable in question text, ignoring 'or' and 'sqrt'."""
    if not isinstance(text, str):
        return default
    norm = _normalize(text)
    letters: list[str] = []
    i = 0
    n = len(norm)
    while i < n:
        ch = norm[i]
        if ch.isalpha():
            j = i + 1
            while j < n and norm[j].isalpha():
                j += 1
            word = norm[i:j]
            if word.lower() not in ("or", "sqrt"):
                if word not in letters:
                    letters.append(word)
            i = j
        else:
            i += 1
    if len(letters) == 1 and len(letters[0]) == 1:
        return letters[0]
    return default


def _tokenize(text: str, var: str) -> list[Token]:
    if not isinstance(text, str):
        raise ParseError("Input must be text")
    if len(text) > MAX_LEN:
        raise ParseError(f"Line is too long (max {MAX_LEN} characters)")
    stripped = text.strip()
    if not stripped:
        raise ParseError("Line is empty")

    norm = _normalize(stripped)
    tokens: list[Token] = []
    i = 0
    n = len(norm)

    while i < n:
        ch = norm[i]
        if ch.isspace():
            i += 1
            continue

        if ch in _ASCII_DIGITS or ch == ".":
            j = i
            dot_count = 0
            digits = 0
            while j < n and (norm[j] in _ASCII_DIGITS or norm[j] == "."):
                if norm[j] == ".":
                    dot_count += 1
                    if dot_count > 1:
                        raise ParseError("Invalid decimal number")
                else:
                    digits += 1
                j += 1
            raw_num = norm[i:j]
            if raw_num == "." or raw_num.endswith("."):
                raise ParseError("Invalid decimal number")
            if digits > MAX_DIGITS:
                raise ParseError(f"Number has too many digits (max {MAX_DIGITS})")
            tokens.append(Token("NUM", raw_num, raw_num))
            i = j
            continue

        if ch.isalpha():
            j = i + 1
            while j < n and norm[j].isalpha():
                j += 1
            word = norm[i:j]
            word_lower = word.lower()
            if word_lower == "or":
                tokens.append(Token("SEP", "or", word))
            elif word_lower == "sqrt":
                tokens.append(Token("SQRT", "sqrt", word))
            elif word == var:
                tokens.append(Token("VAR", var, word))
            else:
                raise ParseError(f"Unknown symbol '{word}'")
            i = j
            continue

        if ch in "+-*/^=":
            tokens.append(Token("OP", ch, ch))
            i += 1
            continue

        if ch == "\u00b1":  # ±
            tokens.append(Token("PM", "+/-", ch))
            i += 1
            continue

        if ch in ",;":
            tokens.append(Token("SEP", ch, ch))
            i += 1
            continue

        if ch == "(":
            tokens.append(Token("LPAREN", "(", ch))
            i += 1
            continue

        if ch == ")":
            tokens.append(Token("RPAREN", ")", ch))
            i += 1
            continue

        raise ParseError(f"Unexpected symbol '{ch}'")

    if not tokens:
        raise ParseError("Line is empty")
    return tokens


# ---------------------------------------------------------------------------
# Recursive-descent parser
# ---------------------------------------------------------------------------


class _ExprParser:
    def __init__(self, tokens: list[Token], var: str) -> None:
        self.tokens = tokens
        self.var = var
        self.pos = 0
        self.n = len(tokens)

    def peek(self) -> Token | None:
        if self.pos < self.n:
            return self.tokens[self.pos]
        return None

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> Expr:
        if self.n == 0:
            raise ParseError("Missing expression")
        node = self._parse_expr(1)
        if self.pos < self.n:
            tok = self.tokens[self.pos]
            raise ParseError(f"Unexpected '{tok.raw or tok.value}'")
        return node

    def _check_depth(self, depth: int) -> None:
        if depth > MAX_NESTING:
            raise ParseError(f"Expression is nested too deeply (max {MAX_NESTING})")

    def _parse_expr(self, depth: int) -> Expr:
        self._check_depth(depth)
        left = self._parse_term(depth)
        while True:
            tok = self.peek()
            if tok is not None and tok.kind == "OP" and tok.value in ("+", "-"):
                self.advance()
                right = self._parse_term(depth)
                left = BinOp(tok.value, left, right)  # type: ignore[arg-type]
            else:
                break
        return left

    def _can_start_implicit_power(self, tok: Token | None) -> bool:
        if tok is None:
            return False
        return tok.kind in ("NUM", "VAR", "SQRT", "LPAREN")

    def _parse_term(self, depth: int) -> Expr:
        self._check_depth(depth)
        left = self._parse_unary(depth)
        while True:
            tok = self.peek()
            if tok is not None and tok.kind == "OP" and tok.value in ("*", "/"):
                self.advance()
                right = self._parse_unary(depth)
                left = BinOp(tok.value, left, right)  # type: ignore[arg-type]
            elif self._can_start_implicit_power(tok):
                right = self._parse_power(depth)
                left = BinOp("*", left, right)
            else:
                break
        return left

    def _parse_unary(self, depth: int) -> Expr:
        self._check_depth(depth)
        tok = self.peek()
        if tok is not None and tok.kind == "OP" and tok.value in ("+", "-"):
            self.advance()
            operand = self._parse_unary(depth + 1)
            return UnaryOp(tok.value, operand)  # type: ignore[arg-type]
        return self._parse_power(depth)

    def _parse_power(self, depth: int) -> Expr:
        self._check_depth(depth)
        base = self._parse_atom(depth)
        tok = self.peek()
        if tok is not None and tok.kind == "OP" and tok.value == "^":
            self.advance()
            exp_tok = self.peek()
            if exp_tok is None or exp_tok.kind != "NUM" or "." in exp_tok.value:
                raise ParseError(
                    f"Exponent must be a non-negative integer up to {MAX_EXPONENT}"
                )
            self.advance()
            exp_val = int(exp_tok.value)
            if exp_val > MAX_EXPONENT:
                raise ParseError(f"Exponent exceeds maximum of {MAX_EXPONENT}")
            base = Pow(base, exp_val)
            # Reject chained ^ like 2^2^2
            nxt = self.peek()
            if nxt is not None and nxt.kind == "OP" and nxt.value == "^":
                raise ParseError("Chained exponents are not supported")
        return base

    def _parse_atom(self, depth: int) -> Expr:
        self._check_depth(depth)
        tok = self.peek()
        if tok is None:
            raise ParseError("Unexpected end of expression")

        if tok.kind == "NUM":
            self.advance()
            return Num(Fraction(tok.value))

        if tok.kind == "VAR":
            self.advance()
            return Var(tok.value)

        if tok.kind == "SQRT":
            self.advance()
            arg = self._parse_atom(depth + 1)
            return Sqrt(arg)

        if tok.kind == "LPAREN":
            self.advance()
            inner = self._parse_expr(depth + 1)
            close = self.peek()
            if close is None or close.kind != "RPAREN":
                raise ParseError("Missing closing ')'")
            self.advance()
            return inner

        raise ParseError(f"Unexpected '{tok.raw or tok.value}'")


def _split_parts(tokens: list[Token]) -> list[list[Token]]:
    parts: list[list[Token]] = []
    cur: list[Token] = []
    for tok in tokens:
        if tok.kind == "SEP":
            if not cur:
                raise ParseError("Empty part in line")
            parts.append(cur)
            cur = []
        else:
            cur.append(tok)
    if not cur:
        raise ParseError("Empty part in line")
    parts.append(cur)
    return parts


def _expand_plus_minus(part_tokens: list[Token]) -> list[list[Token]]:
    pm_indices = [idx for idx, t in enumerate(part_tokens) if t.kind == "PM"]
    if len(pm_indices) > MAX_PLUS_MINUS:
        raise ParseError(f"Too many ± symbols in one part (max {MAX_PLUS_MINUS})")
    if not pm_indices:
        return [part_tokens]

    variants: list[list[Token]] = [[]]
    for tok in part_tokens:
        if tok.kind == "PM":
            plus_tok = Token("OP", "+", "+")
            minus_tok = Token("OP", "-", "-")
            variants = [v + [plus_tok] for v in variants] + [
                v + [minus_tok] for v in variants
            ]
        else:
            variants = [v + [tok] for v in variants]
    return variants


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_expr(text: str, var: str = "x") -> Expr:
    """Parse a single algebraic expression (no '=' or separators)."""
    tokens = _tokenize(text, var)
    for tok in tokens:
        if tok.kind in ("SEP", "PM"):
            raise ParseError(f"Unexpected '{tok.raw or tok.value}' in expression")
        if tok.kind == "OP" and tok.value == "=":
            raise ParseError("Unexpected '=' in expression")
    return _ExprParser(tokens, var).parse()


def expr(text: str, var: str = "x") -> Expr:
    """Alias for parse_expr."""
    return parse_expr(text, var=var)


def parse_line(
    text: str, var: str = "x", prev_lhs: Expr | None = None
) -> list[tuple[Expr, Expr]]:
    """Parse a line of one or more equations joined by 'or', ',', or ';'.

    Expands '±' (up to 2 per part) into branches and allows bare rhs expressions
    to reuse the previous left-hand side when prev_lhs is available.
    """
    tokens = _tokenize(text, var)
    parts = _split_parts(tokens)
    branches: list[tuple[Expr, Expr]] = []
    last_lhs = prev_lhs

    for part in parts:
        expanded = _expand_plus_minus(part)
        next_lhs = last_lhs
        for variant in expanded:
            eq_indices = [
                idx
                for idx, tok in enumerate(variant)
                if tok.kind == "OP" and tok.value == "="
            ]
            if len(eq_indices) > 1:
                raise ParseError("Need exactly one = in each part")
            if len(eq_indices) == 0:
                if last_lhs is None:
                    raise ParseError("Need exactly one = in each part")
                rhs = _ExprParser(variant, var).parse()
                branches.append((last_lhs, rhs))
            else:
                eq_idx = eq_indices[0]
                lhs_tokens = variant[:eq_idx]
                rhs_tokens = variant[eq_idx + 1 :]
                if not lhs_tokens or not rhs_tokens:
                    raise ParseError("Missing expression around =")
                lhs = _ExprParser(lhs_tokens, var).parse()
                rhs = _ExprParser(rhs_tokens, var).parse()
                branches.append((lhs, rhs))
                next_lhs = lhs
        last_lhs = next_lhs

    return branches


def line(
    text: str, var: str = "x", prev_lhs: Expr | None = None
) -> list[tuple[Expr, Expr]]:
    """Alias for parse_line."""
    return parse_line(text, var=var, prev_lhs=prev_lhs)
