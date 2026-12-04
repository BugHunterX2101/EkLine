# Ek Line

**Ek Line** (*"one line"*) is a phone-first Class 10 algebra tutor built around one rule: **code judges and coaches; the AI model only transcribes the photo.**

Instead of printing a model solution, Ek Line reads a student's handwritten working into numbered lines, lets the student confirm or fix the transcription, asks them to tap the line they trust least, walks them through a deterministic **Break Test** using their own arithmetic, guides them through a finite hint ladder to repair the broken step, and verifies understanding on a fresh twin question before issuing a **Mistake Card**.

---

## Architecture Overview

- **Zero-eval Maths Core (`app/mathparse.py`, `app/checker.py`, `app/tagger.py`, `app/twins.py`)**:
  - Custom tokenizer and recursive-descent parser (no `eval`, `sympify`, or `parse_expr`), supporting school notation (`²`, `√`, `±`, implicit multiplication, decimals as exact `Fraction`s) with strict length, digit, exponent, degree (≤ 6), and nesting limits.
  - Compares solution sets over **ℂ** (with uncancelled denominator exclusion, surd support for linear/quadratic equations, and a separate `rounded` verdict within `0.006`).
  - Deterministic Break Test (`substitute`, `find_another`, `compare`) that never reveals a valid missing root.
  - Classifies common traps (`square_over_sum`, `divided_by_variable`, `factor_sign`, `lost_plus_minus`, or `none`) and generates verified twin problems.
- **Coaching State Machine & Guards (`app/coach.py`, `app/messages.py`, `app/guard.py`, `app/engine.py`)**:
  - Finite state machine (`confirm` → `suspect` → `fix` → `prove` → `understood` / `not_yet`) with level 0–5 scaffolding, turn cap (`24`), and request cap (`60`).
  - Authored bilingual templates (`en` and `hinglish`) + deterministic leak guard blocking roots and corrected lines.
  - Pre-parse distress/self-harm indicator detection pausing tutoring and displaying India's free 24×7 **Tele-MANAS (`14416`)** helpline.
  - In-memory sessions with `secrets.token_urlsafe(16)` IDs, per-session `threading.Lock`, 30-minute idle TTL, and a 200-session cap.
- **RAM-Only Image Hygiene & Vision Adapters (`app/images.py`, `app/reader.py`)**:
  - Magic-byte checks (JPG, PNG, WebP allowed; HEIC/SVG/GIF rejected with `415`), 8 MB per-file and 20 MP header pixel limits (`413`), and in-memory EXIF/metadata stripping (using Pillow EXIF transpose + resize ≤ 1600 px + JPEG q=85 when installed, or pure-Python metadata chunk stripping in zero-dependency mode). Uploaded bytes are never written to disk.
  - `Reader` adapters for `FakeReader` (`READER=fake`), `OpenAIReader` (`READER=openai`), and `AnthropicReader` (`READER=anthropic`) using stdlib `urllib.request`. No Gemini adapter is included due to under-18 policy terms.
- **Dual-Mode HTTP Server (`app/server.py`, `app/main.py`)**:
  - Runs out of the box on **Python 3.13 standard library alone** (`python -m app.server`) with a streaming RAM-only multipart parser capped at **17 MB**, max 2 photos, path-traversal protection for `/static/`, bounded per-IP sliding-window rate limiting, and strict security headers (`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`).
  - Also exposes `create_app()` in `app/main.py` for **FastAPI + Uvicorn** (`uvicorn --factory app.main:create_app --env-file .env`), bypassing Starlette's disk-spooling `UploadFile` so photos remain strictly in RAM.
- **Phone-First Static UI (`static/index.html`, `static/style.css`, `static/app.js`)**:
  - Zero-build static SPA using `textContent` only (XSS-safe), client-side `<canvas>` resizing before upload, `unsure` symbol highlighting, inline SVG area-tile diagrams, mid-session English/Hinglish switching, and client-side PNG Mistake Card export.

---

## Quick Start

### Option A: Zero-Dependency Mode (Python 3.13 Stdlib Only)

No virtual environment or third-party install required:

```powershell
python -m app.server
```

Or via `app.main`:

```powershell
python -m app.main
```

Open `http://127.0.0.1:8000` in your browser and try the **Aarav**, **Meena**, or **Correct work** sample buttons (no API key needed), or click **Type the lines instead**.

### Option B: Virtual Environment with FastAPI, Uvicorn & Pillow

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env             # Keep READER=fake, or configure openai/anthropic
uvicorn --factory app.main:create_app --env-file .env
```

> **Single-process note:** Sessions live in process RAM, so run a single worker process (`workers=1`).

---

## Configuration (`.env`)

| Variable | Values | Default | Notes |
|---|---|---|---|
| `READER` | `fake`, `openai`, `anthropic` | `fake` | `fake` uses saved sample JSON without network calls |
| `FAKE_READ` | Path to JSON reading | `eval/fake_read.json` | Used when `READER=fake` and no UI sample button is chosen |
| `MODEL` | Vision model ID | Provider default | e.g., `gpt-4o-mini` or `claude-sonnet-4-20250514` |
| `OPENAI_API_KEY` | API key | Empty | Used only when `READER=openai` |
| `ANTHROPIC_API_KEY` | API key | Empty | Used only when `READER=anthropic` |
| `HOST` / `PORT` | Bind host & port | `127.0.0.1` / `8000` (`0.0.0.0` on Render) | Server bind address |
| `SESSION_RATE_LIMIT_PER_MIN` | Integer (`0` disables) | `0` local (`60` on Render) | Per-IP `POST /session` cap per minute |
| `PHOTO_RATE_LIMIT` | Integer (`0` disables) | `15` (live reader) | Per-IP live vision photo reads per 10 minutes |

---

## Deploying to Render

A Blueprint configuration is included in [`render.yaml`](render.yaml):

- **Build command**: `pip install -r requirements.txt`
- **Start command**: `uvicorn --factory app.main:create_app --host 0.0.0.0 --port $PORT --workers 1`
- **Health check path**: `/health`
- Set `READER=fake` for the zero-key demo, or configure `READER=openai` / `READER=anthropic` with `MODEL` and the corresponding API key in Render environment variables. Keep `--workers 1` because sessions live in process RAM.

---

## Sample Readings & Evaluation

Built-in offline readings under `eval/`:

- `eval/fake_read.json` — **Aarav**: `x^2-3x-10=0` with a sign slip at line 3 (`(x-5)(x-2)=0`, `factor_sign`).
- `eval/meena_read.json` — **Meena**: `(x+3)^2=25` with `x^2+9=25` (`square_over_sum`) and `x=4` (`lost_plus_minus`).
- `eval/correct_read.json` — **Correct work**: `x^2-5x+6=0` solved cleanly with zero false alarms.

Run the deterministic evaluation runner:

```bash
python -m eval.run_eval
```

---

## Verification Commands

```bash
python -m compileall -q app eval tests
python -m eval.run_eval
python -m unittest discover -s tests -v
python -m tests.walk
python -m tests.fuzz_engine 600 1
node tests/e2e_browser.mjs
```

*(With dev dependencies installed: `python -m pytest -q`.)*

---

## Privacy, Safety & Current Scope

- **First-release scope**: Equations in one unknown (polynomials up to degree 6 and rational equations; surds in linear/quadratic forms). Geometry proofs, word problems, multi-variable systems, and identities like `0=0` are declined honestly (`422`) rather than guessed.
- **Privacy**: No accounts, logins, or database; photos are kept in RAM only and stripped of EXIF/metadata before leaving the server. Do not commit `.env`, real student photos, or confidential assignment briefs.
- **Honest status**: With `READER=fake`, sample buttons return saved JSON readings rather than running OCR on uploaded photos. Live handwriting transcription accuracy should be measured with your own test photos before deployment, and any release to minors requires appropriate consent and legal review.

---

## Credits & Tooling Disclosure

- Built cleanly in Python 3.13 with optional support for FastAPI, Uvicorn, Pydantic, Pillow, python-dotenv, SymPy, Pytest, and HTTPX.
- Implemented with AI coding assistance under human-reviewed architecture, clean-room algebra checking, and deterministic testing.
