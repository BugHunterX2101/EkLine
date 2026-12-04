"""Boundary data contracts for Ek Line (zero external dependencies)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

MAX_TEXT_LEN = 120
MAX_LINES = 20

Language = Literal["en", "hinglish"]
TurnKind = Literal["tap", "number", "line", "idk", "tell_me"]
Phase = Literal["confirm", "suspect", "fix", "prove", "understood", "not_yet"]
InputMode = Literal["confirm", "tap", "number", "line", "none"]


class ModelValidationError(ValueError):
    """Raised when a boundary payload violates schema or limit rules."""


def _check_str(value: Any, name: str, max_len: int | None = MAX_TEXT_LEN) -> str:
    if not isinstance(value, str):
        raise ModelValidationError(f"{name} must be a string")
    if max_len is not None and len(value) > max_len:
        raise ModelValidationError(f"{name} must be at most {max_len} characters")
    return value


def _check_language(value: Any, allow_none: bool = False) -> Language | None:
    if value is None:
        if allow_none:
            return None
        raise ModelValidationError("language must not be None")
    if value not in ("en", "hinglish"):
        raise ModelValidationError("language must be 'en' or 'hinglish'")
    return value


@dataclass
class ReadLine:
    text: str
    unsure: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.text = _check_str(self.text, "text", MAX_TEXT_LEN)
        if not isinstance(self.unsure, list):
            raise ModelValidationError("unsure must be a list of strings")
        cleaned: list[str] = []
        for item in self.unsure:
            if not isinstance(item, str):
                raise ModelValidationError("unsure items must be strings")
            cleaned.append(item)
        self.unsure = cleaned

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "unsure": list(self.unsure)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReadLine":
        if not isinstance(data, dict):
            raise ModelValidationError("ReadLine must be an object")
        return cls(
            text=data.get("text", ""),
            unsure=data.get("unsure", []),
        )


@dataclass
class ReadResult:
    question: str
    lines: list[ReadLine] = field(default_factory=list)
    readable: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.readable, bool):
            raise ModelValidationError("readable must be a boolean")
        self.question = _check_str(self.question, "question", MAX_TEXT_LEN)
        if not isinstance(self.lines, list):
            raise ModelValidationError("lines must be a list")
        if len(self.lines) > MAX_LINES:
            raise ModelValidationError(f"lines must have at most {MAX_LINES} items")
        normalized: list[ReadLine] = []
        for item in self.lines:
            if isinstance(item, ReadLine):
                normalized.append(item)
            elif isinstance(item, dict):
                normalized.append(ReadLine.from_dict(item))
            else:
                raise ModelValidationError("each line must be a ReadLine")
        self.lines = normalized

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "lines": [line.to_dict() for line in self.lines],
            "readable": self.readable,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ReadResult":
        if not isinstance(data, dict):
            raise ModelValidationError("ReadResult must be an object")
        if "question" not in data or "readable" not in data:
            raise ModelValidationError("ReadResult requires question and readable")
        raw_lines = data.get("lines", [])
        if not isinstance(raw_lines, list):
            raise ModelValidationError("lines must be a list")
        return cls(
            question=data["question"],
            lines=[
                line if isinstance(line, ReadLine) else ReadLine.from_dict(line)
                for line in raw_lines
            ],
            readable=data["readable"],
        )


@dataclass
class ConfirmIn:
    question: str
    lines: list[str] = field(default_factory=list)
    language: Language | None = None

    def __post_init__(self) -> None:
        self.question = _check_str(self.question, "question", MAX_TEXT_LEN)
        if not isinstance(self.lines, list):
            raise ModelValidationError("lines must be a list of strings")
        if len(self.lines) > MAX_LINES:
            raise ModelValidationError(f"lines must have at most {MAX_LINES} items")
        self.lines = [_check_str(line, "line", MAX_TEXT_LEN) for line in self.lines]
        self.language = _check_language(self.language, allow_none=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "lines": list(self.lines),
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ConfirmIn":
        if not isinstance(data, dict):
            raise ModelValidationError("ConfirmIn must be an object")
        if "question" not in data:
            raise ModelValidationError("question is required")
        return cls(
            question=data["question"],
            lines=data.get("lines", []),
            language=data.get("language"),
        )


@dataclass
class TurnIn:
    kind: TurnKind
    value: str = ""
    language: Language | None = None

    def __post_init__(self) -> None:
        if self.kind not in ("tap", "number", "line", "idk", "tell_me"):
            raise ModelValidationError(
                "kind must be one of 'tap', 'number', 'line', 'idk', 'tell_me'"
            )
        if self.value is None:
            self.value = ""
        self.value = _check_str(self.value, "value", MAX_TEXT_LEN)
        self.language = _check_language(self.language, allow_none=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "value": self.value,
            "language": self.language,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TurnIn":
        if not isinstance(data, dict):
            raise ModelValidationError("TurnIn must be an object")
        if "kind" not in data:
            raise ModelValidationError("kind is required")
        return cls(
            kind=data["kind"],
            value=data.get("value", "") or "",
            language=data.get("language"),
        )


@dataclass
class CardOut:
    status: str
    can_do: str
    not_yet: str
    ask_teacher: str
    try_next: str

    def __post_init__(self) -> None:
        self.status = _check_str(self.status, "status", None)
        self.can_do = _check_str(self.can_do, "can_do", None)
        self.not_yet = _check_str(self.not_yet, "not_yet", None)
        self.ask_teacher = _check_str(self.ask_teacher, "ask_teacher", None)
        self.try_next = _check_str(self.try_next, "try_next", None)

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class VisualSpec:
    kind: Literal["area_tiles"]
    a: int
    var: str
    constant: int

    def __post_init__(self) -> None:
        if self.kind != "area_tiles":
            raise ModelValidationError("VisualSpec.kind must be 'area_tiles'")
        if not isinstance(self.a, int) or isinstance(self.a, bool):
            raise ModelValidationError("VisualSpec.a must be an integer")
        if not isinstance(self.constant, int) or isinstance(self.constant, bool):
            raise ModelValidationError("VisualSpec.constant must be an integer")
        self.var = _check_str(self.var, "var", 16)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "a": self.a,
            "var": self.var,
            "constant": self.constant,
        }


@dataclass
class View:
    """Public browser projection — never carries private diagnosis fields."""

    session_id: str
    phase: Phase
    message: str
    question: str
    lines: list[str] = field(default_factory=list)
    unsure: dict[str, list[str]] = field(default_factory=dict)
    marks: dict[str, str] = field(default_factory=dict)
    input: InputMode = "confirm"
    language: Language = "en"
    visual: VisualSpec | None = None
    card: CardOut | dict[str, str] | None = None

    def __post_init__(self) -> None:
        if self.phase not in ("confirm", "suspect", "fix", "prove", "understood", "not_yet"):
            raise ModelValidationError(f"Invalid phase: {self.phase!r}")
        if self.input not in ("confirm", "tap", "number", "line", "none"):
            raise ModelValidationError(f"Invalid input mode: {self.input!r}")
        _check_language(self.language, allow_none=False)
        self.unsure = {str(k): list(v) for k, v in self.unsure.items()}
        self.marks = {str(k): str(v) for k, v in self.marks.items()}
        if self.phase != "confirm":
            self.unsure = {}

    def to_dict(self) -> dict[str, Any]:
        if isinstance(self.card, CardOut):
            card_val: dict[str, str] | None = self.card.to_dict()
        elif isinstance(self.card, dict):
            card_val = dict(self.card)
        else:
            card_val = None

        if isinstance(self.visual, VisualSpec):
            visual_val: dict[str, Any] | None = self.visual.to_dict()
        elif isinstance(self.visual, dict):
            visual_val = dict(self.visual)
        else:
            visual_val = None

        return {
            "session_id": self.session_id,
            "phase": self.phase,
            "message": self.message,
            "question": self.question,
            "lines": list(self.lines),
            "unsure": {str(k): list(v) for k, v in self.unsure.items()} if self.phase == "confirm" else {},
            "marks": {str(k): str(v) for k, v in self.marks.items()},
            "input": self.input,
            "language": self.language,
            "visual": visual_val,
            "card": card_val,
        }
