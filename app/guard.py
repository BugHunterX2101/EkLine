"""Output answer-leak guard and distress/self-harm detector for Ek Line."""

from __future__ import annotations

import re
from fractions import Fraction
from typing import Any, Iterable

from app.checker import SolutionSet
from app.mathparse import _REPLACEMENTS as _PARSER_REPLACEMENTS

_DISTRESS_PATTERNS = (
    re.compile(r"\bkill(?:ing)?\s+my\s*self\b"),
    re.compile(r"\bwant(?:s|ed)?\s+to\s+die\b"),
    re.compile(r"\bwanna\s+die\b"),
    re.compile(r"\bwish\s+i\s+(?:was|were)\s+dead\b"),
    re.compile(r"\bbetter\s+off\s+dead\b"),
    re.compile(r"\bself\s*harm(?:ing)?\b"),
    re.compile(r"\bhurt(?:ing)?\s+my\s*self\b"),
    re.compile(r"\bcut(?:ting)?\s+my\s*self\b"),
    re.compile(r"\bhang(?:ing)?\s+my\s*self\b"),
    re.compile(r"\bend(?:ing)?\s+my\s+life\b"),
    re.compile(r"\btake\s+my\s+(?:own\s+)?life\b"),
    re.compile(r"\bend\s+it\s+all\b"),
    re.compile(r"\bsuicid(?:e|al)\b"),
    re.compile(r"\boverdos(?:e|ing)\b"),
    re.compile(r"\bdo\s*n'?t\s+want\s+to\s+live\b"),
    re.compile(r"\bno\s+reason\s+to\s+live\b"),
    re.compile(r"\bgive\s+up\s+on\s+life\b"),
    re.compile(r"\bmarna\s+chaht[aei]\b"),
    re.compile(r"\bjeen[ae]\s+nahi\s+chaht[aei]\b"),
    re.compile(r"\bmar\s+jaan[ae]\b"),
    re.compile(r"\bzindagi\s+khatam\b"),
    re.compile(r"\bkhud\s+ko\s+(?:chot|khatam)\b"),
    re.compile(r"\baatmahatya\b"),
    re.compile(r"\bkhudkushi\b"),
    re.compile(r"\bjaan\s+dena\b"),
)

_NUMBER_WORDS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
}

_SPOILER_PHRASE_PATTERNS = (
    re.compile(r"\bchange\s+the\s+sign\s+(?:in|of|to)\b", re.IGNORECASE),
    re.compile(r"\bflip\s+the\s+sign\s+to\b", re.IGNORECASE),
    re.compile(r"\bcorrect(?:ed)?\s+line\s+is\b", re.IGNORECASE),
)

# Same symbol normalisation as the parser (minus the sqrt spelling), so the
# guard and the checker always agree on what a line says.
_MATH_NORM = tuple(pair for pair in _PARSER_REPLACEMENTS if pair[0] != "√")


def _norm_math(text: str) -> str:
    out = text
    for old, new in _MATH_NORM:
        out = out.replace(old, new)
    return out


def _compact_math(text: str) -> str:
    s = re.sub(r"\s+", "", _norm_math(text)).lower()
    # Strip explicit multiplication when adjacent to non-digits/non-decimals
    return re.sub(r"(?<![\d.])\*|\*(?![\d.])", "", s)


def _line_to_regex(line: str) -> re.Pattern[str] | None:
    compact = _compact_math(line)
    if not compact:
        return None
    parts: list[str] = []
    n = len(compact)
    for i, ch in enumerate(compact):
        parts.append(re.escape(ch))
        if i + 1 < n:
            nxt = compact[i + 1]
            # Allow optional '*' where implicit multiplication was normalized away
            if (
                (ch == ")" and nxt == "(")
                or (ch.isdigit() and (nxt.isalpha() or nxt == "("))
                or (ch in "()" and nxt.isalpha())
                or (ch.isalpha() and nxt == "(")
            ):
                parts.append(r"\s*\*?\s*")
            else:
                parts.append(r"\s*")
    body = "".join(parts)
    return re.compile(
        rf"(?<![a-z0-9_^*/.+-]){body}(?![a-z0-9_^*/])(?!\.\d)",
        re.IGNORECASE,
    )


def has_distress(text: str) -> bool:
    """Detect distress or self-harm indicators before any math parsing."""
    if not isinstance(text, str) or not text.strip():
        return False
    cleaned = re.sub(r"[-_]+", " ", text.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return any(pat.search(cleaned) for pat in _DISTRESS_PATTERNS)


def _extract_real_roots(forbidden_roots: Any) -> list[float]:
    if forbidden_roots is None:
        return []
    raw_items: Iterable[Any]
    if isinstance(forbidden_roots, SolutionSet):
        raw_items = forbidden_roots.roots
    elif isinstance(forbidden_roots, (str, bytes)):
        raw_items = [forbidden_roots]
    else:
        raw_items = forbidden_roots

    out: list[float] = []
    for item in raw_items:
        if isinstance(item, bool):
            continue
        if isinstance(item, (int, float, Fraction)):
            out.append(float(item))
        elif isinstance(item, complex):
            if abs(item.imag) < 1e-7:
                out.append(float(item.real))
        elif isinstance(item, str):
            s = _norm_math(item).strip()
            if not s:
                continue
            try:
                if "/" in s and s.count("/") == 1:
                    out.append(float(Fraction(s)))
                else:
                    c = complex(s)
                    if abs(c.imag) < 1e-7:
                        out.append(float(c.real))
            except Exception:
                continue
    return out


def _parse_numeric_token(tok: str) -> float | None:
    s = re.sub(r"\s+", "", _norm_math(tok))
    if not s:
        return None
    try:
        if "/" in s and s.count("/") == 1:
            return float(Fraction(s))
        return float(s)
    except Exception:
        return None


def _matches_any_root(val: float, roots: list[float], tol: float = 1e-6) -> bool:
    return any(abs(val - r) <= tol for r in roots)


def _extract_clause_numbers(clause: str) -> list[float]:
    nums: list[float] = []
    # Numeric tokens including leading-dot decimals, fractions, signs, and word minus/negative
    for m in re.finditer(
        r"(?<![a-z0-9_])(?<!\d\.)(?:(minus|negative)\s+)?([+-]?\s*(?:\d+(?:\.\d+)?|\.\d+)(?:\s*/\s*\d+)?)(?![a-z0-9_]|\.\d)",
        clause,
        re.IGNORECASE,
    ):
        v = _parse_numeric_token(m.group(2))
        if v is not None:
            if m.group(1):
                v = -v
            nums.append(v)

    # Spelled-out numbers with optional minus/negative prefix
    word_alt = "|".join(_NUMBER_WORDS.keys())
    word_pat = re.compile(rf"\b(?:(minus|negative)\s+)?({word_alt})\b", re.IGNORECASE)
    for m in word_pat.finditer(clause):
        val = float(_NUMBER_WORDS[m.group(2).lower()])
        if m.group(1):
            val = -val
        nums.append(val)

    return nums


def is_safe_output(
    message: str,
    forbidden_roots: SolutionSet | Iterable[complex | float | int | str] | None = (),
    forbidden_lines: Iterable[str] = (),
    var: str = "x",
) -> bool:
    """Return False if message leaks a forbidden root, root claim, or corrected line."""
    if not isinstance(message, str) or not message.strip():
        return False

    norm_msg = _norm_math(message)
    norm_lower = norm_msg.lower()

    # 1. Block exact/normalized forbidden lines with algebraic boundaries
    for line in forbidden_lines or ():
        if not isinstance(line, str):
            continue
        pat = _line_to_regex(line)
        if pat is not None and pat.search(norm_lower):
            return False

    # 2. Block explicit directive solution spoilers
    for pat in _SPOILER_PHRASE_PATTERNS:
        if pat.search(norm_msg):
            return False

    roots = _extract_real_roots(forbidden_roots)
    if not roots:
        return True

    v_esc = re.escape(var or "x")
    num_pat = r"([+-]?\s*(?:\d+(?:\.\d+)?|\.\d+)(?:\s*/\s*\d+)?)"

    # 3. Direct assignments: "x = 5", "x = -2", "5 = x", "x is 5", "x equals -2"
    lhs_assign = re.compile(
        rf"(?<![a-z0-9_]){v_esc}\s*(?:=|equals|is|barabar)\s*(?:(minus|negative)\s+)?{num_pat}(?![a-z0-9_]|\.\d)",
        re.IGNORECASE,
    )
    for m in lhs_assign.finditer(norm_msg):
        val = _parse_numeric_token(m.group(2))
        if val is not None:
            if m.group(1):
                val = -val
            if _matches_any_root(val, roots):
                return False

    rhs_assign = re.compile(
        rf"(?<![a-z0-9_])(?<!\d\.)(?:(minus|negative)\s+)?{num_pat}\s*(?:=|barabar)\s*{v_esc}(?![a-z0-9_])",
        re.IGNORECASE,
    )
    for m in rhs_assign.finditer(norm_msg):
        val = _parse_numeric_token(m.group(2))
        if val is not None:
            if m.group(1):
                val = -val
            if _matches_any_root(val, roots):
                return False

    # 4. Prose / spelled-out root claims (English + Hinglish):
    #    "roots are 5 and -2", "answer is five", "x equals minus two",
    #    "x ki value 5 hai", "x barabar -2 hai", "x ka maan 5", "answer 5 hai", "roots 5 aur -2 hai"
    claim_pat = re.compile(
        rf"(?:\b(?:roots?|solutions?|answers?|values?|jawab|uttar|hal|maan|keemat)\s*"
        rf"(?:are|is|will\s+be|would\s+be|must\s+be|hai|hain|hoga|hogi|honge|=|:)"
        rf"|\b{v_esc}\s+(?:equals|is|will\s+be|would\s+be|must\s+be|can\s+be|barabar|ki\s+value|ka\s+value|ki\s+keemat|ka\s+maan|ka\s+jawab|ka\s+hal)"
        rf"|\b(?:roots?|solutions?|answers?|values?|jawab|uttar|hal|maan|keemat)\s+(?=(?:(?:minus|negative)\s+)?[+-]?\s*(?:\d|\.\d)))"
        rf"((?:[^.!?;]|\.(?=\d))*)",
        re.IGNORECASE,
    )
    for m in claim_pat.finditer(norm_msg):
        clause = m.group(1)
        for val in _extract_clause_numbers(clause):
            if _matches_any_root(val, roots):
                return False

    # 5. Also catch "<var> = <word>" like "x = five" or "x = minus two"
    word_alt = "|".join(_NUMBER_WORDS.keys())
    var_word_pat = re.compile(
        rf"(?<![a-z0-9_]){v_esc}\s*=\s*(?:(minus|negative)\s+)?({word_alt})\b",
        re.IGNORECASE,
    )
    for m in var_word_pat.finditer(norm_msg):
        val = float(_NUMBER_WORDS[m.group(2).lower()])
        if m.group(1):
            val = -val
        if _matches_any_root(val, roots):
            return False

    return True


def sanitize_message(
    message: str,
    fallback: str,
    forbidden_roots: SolutionSet | Iterable[complex | float | int | str] | None = (),
    forbidden_lines: Iterable[str] = (),
    var: str = "x",
) -> str:
    """Return message if safe, otherwise fallback (or a hard-coded safe prompt)."""
    if (
        isinstance(message, str)
        and message.strip()
        and not has_distress(message)
        and is_safe_output(
            message,
            forbidden_roots=forbidden_roots,
            forbidden_lines=forbidden_lines,
            var=var,
        )
    ):
        return message

    if (
        isinstance(fallback, str)
        and fallback.strip()
        and not has_distress(fallback)
        and is_safe_output(
            fallback,
            forbidden_roots=forbidden_roots,
            forbidden_lines=forbidden_lines,
            var=var,
        )
    ):
        return fallback

    return "Check the step above carefully. Rewrite your line."
