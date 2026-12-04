"""Evaluation runner over saved sample readings and optional photo directory."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from app import checker, engine, images, tagger
from app.models import ConfirmIn, ReadResult
from app.reader import FakeReader, ReaderError, from_env


def evaluate_samples() -> list[dict[str, Any]]:
    """Run deterministic checks against the three built-in sample readings."""
    expectations = [
        {
            "sample": "aarav",
            "expected_verdicts": ["holds", "holds", "broke", "carried"],
            "expected_active": 2,
            "expected_tag": "factor_sign",
            "expected_phase": "suspect",
        },
        {
            "sample": "meena",
            "expected_verdicts": ["broke", "carried", "broke"],
            "expected_active": 0,
            "expected_tag": "square_over_sum",
            "expected_phase": "suspect",
        },
        {
            "sample": "correct",
            "expected_verdicts": ["holds", "holds", "holds", "holds"],
            "expected_active": None,
            "expected_tag": "none",
            "expected_phase": "prove",
        },
    ]

    results: list[dict[str, Any]] = []
    engine.clear_sessions()

    for spec in expectations:
        sample = spec["sample"]
        read_res: ReadResult = FakeReader(sample=sample).read([])
        line_texts = [ln.text for ln in read_res.lines]

        chain = checker.check_chain(read_res.question, line_texts)
        detected_tag = "none"
        if chain.active is not None:
            prev_line = (
                line_texts[chain.active - 1]
                if chain.active > 0
                else read_res.question
            )
            detected_tag = tagger.tag(prev_line, line_texts[chain.active], var=chain.var)

        v_start = engine.create_session(read_res, language="en")
        v_confirm = engine.confirm(
            v_start.session_id,
            ConfirmIn(question=read_res.question, lines=line_texts),
        )

        passed = (
            chain.verdicts == spec["expected_verdicts"]
            and chain.active == spec["expected_active"]
            and detected_tag == spec["expected_tag"]
            and v_confirm.phase == spec["expected_phase"]
        )
        results.append(
            {
                "sample": sample,
                "verdicts": chain.verdicts,
                "active": chain.active,
                "tag": detected_tag,
                "phase": v_confirm.phase,
                "passed": passed,
            }
        )

    engine.clear_sessions()
    return results


def evaluate_photos(photos_dir: Path) -> list[dict[str, Any]]:
    """Optional evaluation over local handwritten photos using configured READER."""
    if not photos_dir.is_dir():
        raise FileNotFoundError(f"Photo directory not found: {photos_dir}")

    expected_path = photos_dir / "expected.json"
    expected_map: dict[str, Any] = {}
    if expected_path.is_file():
        expected_map = json.loads(expected_path.read_text(encoding="utf-8"))

    active_reader = from_env()
    out: list[dict[str, Any]] = []

    for photo in sorted(photos_dir.iterdir()):
        if photo.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        raw = photo.read_bytes()
        clean = images.prepare(raw)
        try:
            res = active_reader.read([clean])
        except ReaderError as exc:
            out.append({"file": photo.name, "error": exc.message, "passed": False})
            continue

        chain = checker.check_chain(res.question, [ln.text for ln in res.lines])
        exp = expected_map.get(photo.name, {})
        ok = True
        if "active" in exp:
            ok = ok and (chain.active == exp["active"])
        if "readable" in exp:
            ok = ok and (res.readable == exp["readable"])
        out.append(
            {
                "file": photo.name,
                "readable": res.readable,
                "question": res.question,
                "verdicts": chain.verdicts,
                "active": chain.active,
                "passed": ok,
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Ek Line evaluation suite.")
    parser.add_argument(
        "--photos-dir",
        type=Path,
        default=None,
        help="Optional directory of local handwritten photos + expected.json.",
    )
    args = parser.parse_args(argv)

    sample_results = evaluate_samples()
    all_passed = all(item["passed"] for item in sample_results)

    print("Sample evaluation:")
    for item in sample_results:
        status = "PASS" if item["passed"] else "FAIL"
        print(
            f"  [{status}] {item['sample']}: phase={item['phase']} "
            f"active={item['active']} tag={item['tag']} verdicts={item['verdicts']}"
        )

    if args.photos_dir is not None:
        photo_results = evaluate_photos(args.photos_dir)
        all_passed = all_passed and all(item["passed"] for item in photo_results)
        print("Photo evaluation:")
        for item in photo_results:
            status = "PASS" if item["passed"] else "FAIL"
            print(f"  [{status}] {item['file']}: {item}")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
