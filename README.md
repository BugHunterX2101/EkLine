<div align="center">

# Ek Line

**A phone-first Class 10 algebra tutor that finds the one broken line in a student's working and coaches them to fix it themselves.**

*Ek Line* (Hindi: "one line") · Python 3.13 · zero-build web UI · deterministic maths core · English + Hinglish

</div>

---

## Why Ek Line exists

Most maths help apps hand over a model solution. A student who gets `x = 5, x = 2` for `x² − 3x − 10 = 0` usually doesn't need a new solution. They need to know **which line of their own working went wrong, and why**. Ek Line is built around that one job.

It works under one rule: **code judges and coaches; the AI model only transcribes the photo.**

| Step | What the student sees | Who decides |
|---|---|---|
| 1. Read | A photo of their working becomes numbered lines | Vision model (transcription only) or the student typing |
| 2. Confirm | They fix any misread symbol (`unsure` symbols are highlighted) | The student |
| 3. Suspect | "Tap the line you trust least" | The student. The app never reveals the verdict first. |
| 4. Break Test | The app tests the line with *their own* arithmetic: substitute a value, find another root, or compare both sides | Deterministic checker |
| 5. Fix | A finite hint ladder (levels 0–5) toward the repaired step | Finite state machine + authored templates |
| 6. Prove | A fresh **twin question** with the same trap, solved unaided | Deterministic checker |
| 7. Card | A **Mistake Card** (PNG) naming the trap they beat or still need to practise | Template, exported in the browser |

No step ever reveals a correct root or a corrected line. A deterministic **leak guard** blocks every outgoing message that would.

---

## Contents

- [Architecture](#architecture)
- [Request lifecycle](#request-lifecycle)
- [Coaching state machine](#coaching-state-machine)
- [The maths core](#the-maths-core)
- [Front end and motion design](#front-end-and-motion-design)
- [File structure](#file-structure)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Testing and verification](#testing-and-verification)
- [Security, privacy and safety](#security-privacy-and-safety)
- [Deploying to Render](#deploying-to-render)
- [Scope and honest limitations](#scope-and-honest-limitations)
- [Further reading](#further-reading)

---

## Architecture

A static browser client talks to a single Python process with three server-side layers: HTTP, ingest and the deterministic core. Requests reach one shared set of handlers through **either** a standard-library HTTP server **or** a FastAPI app, so the product runs with no third-party packages at all.

```mermaid
flowchart TB
    subgraph Client["Browser (phone-first, zero build)"]
        UI["index.html + app.js<br/>state, rendering, canvas resize,<br/>Mistake Card PNG export"]
        FX["scene3d.js<br/>Canvas 2D 3D renderers:<br/>hero scene, ambient backdrop, tilt"]
        CSS["style.css<br/>design tokens, glass panels,<br/>motion policy, reduced motion"]
    end

    subgraph Transport["HTTP layer (pick one)"]
        STD["app/server.py<br/>stdlib ThreadingHTTPServer<br/>RAM-only multipart parser"]
        FAST["app/main.py<br/>FastAPI factory create_app()<br/>bypasses disk-spooling UploadFile"]
    end

    subgraph Ingest["Ingest (RAM only)"]
        IMG["app/images.py<br/>magic bytes, size and pixel caps,<br/>EXIF/metadata strip, resize"]
        RD["app/reader.py<br/>FakeReader / OpenAIReader /<br/>AnthropicReader (stdlib urllib)"]
    end

    subgraph Core["Deterministic core (no eval, no LLM)"]
        ENG["app/engine.py<br/>sessions, locks, TTL,<br/>turn orchestration, view projection"]
        COACH["app/coach.py<br/>pure finite state machine"]
        CHK["app/checker.py<br/>solution sets, chain verdicts,<br/>Break Test, anti-guess barrier"]
        MP["app/mathparse.py<br/>tokenizer + recursive-descent parser"]
        TAG["app/tagger.py<br/>trap classifier"]
        TWIN["app/twins.py<br/>verified twin generator"]
        MSG["app/messages.py<br/>EN / Hinglish templates"]
        GRD["app/guard.py<br/>leak guard + distress detector"]
        MOD["app/models.py<br/>typed DTOs + validation"]
    end

    UI -- "fetch JSON / multipart" --> STD
    UI -- "fetch JSON / multipart" --> FAST
    FAST -- "reuses handlers" --> STD
    STD --> IMG
    IMG -- "clean JPEGs" --> RD
    RD -- "ReadResult (question, lines, unsure)" --> ENG
    STD --> ENG
    ENG --> COACH
    ENG --> CHK
    ENG --> TAG
    ENG --> TWIN
    ENG --> MSG
    ENG --> GRD
    CHK --> MP
    TAG --> MP
    TWIN --> CHK
    ENG --> MOD
    RD -. "vision API (optional)" .-> EXT[("OpenAI / Anthropic")]
```

**Design principles behind the layering**

1. **The model never grades.** Vision output is parsed into a typed `ReadResult` and then confirmed by the student. Every verdict after that comes from exact rational arithmetic in `checker.py`.
2. **Pure core, thin shell.** `coach.py` has no algebra, templates or I/O. `checker.py` and `mathparse.py` have no I/O. `engine.py` is the only module that composes them, so each part can be tested on its own.
3. **One handler set, two transports.** `server.py` exposes `handle_session_start`, `handle_confirm`, `handle_turn` and `handle_card`. `main.py` (FastAPI) calls the same functions, so behaviour can't drift between the two modes.
4. **RAM only, everywhere.** Photos are never written to disk. Both transports parse multipart bodies in memory under hard caps.

---

## Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor S as Student
    participant UI as Browser (app.js)
    participant H as HTTP layer
    participant I as images.py
    participant R as reader.py
    participant E as engine.py
    participant C as checker.py / coach.py
    participant G as guard.py

    S->>UI: Snap photo / pick sample / type lines
    UI->>UI: Canvas resize before upload
    UI->>H: POST /session (multipart: photos, language, sample)
    H->>H: Rate limit, 17 MB body cap, max 2 photos
    H->>I: prepare(bytes)
    I-->>H: Clean JPEG (metadata stripped, max 1600 px)
    H->>R: read(jpegs)
    R-->>H: ReadResult {question, lines, unsure, readable}
    H->>E: create_session()
    E-->>UI: View {phase: "confirm", lines, unsure}

    S->>UI: Fix misreads, confirm
    UI->>H: POST /session/{id}/confirm
    H->>E: confirm()
    E->>C: check_chain(question, lines)
    C-->>E: verdicts + first broken index
    E->>G: sanitize_message()
    E-->>UI: View {phase: suspect | fix | prove}

    loop Until understood / not_yet (max 24 turns)
        S->>UI: Tap a line / type a number / write a line
        UI->>H: POST /session/{id}/turn {kind, value}
        H->>E: turn()
        E->>G: has_distress(value)?
        E->>C: break_test / check_step / coach.step(event)
        E->>G: sanitize_message(message, forbidden roots and lines)
        E-->>UI: View {phase, message, marks, visual, input}
    end

    UI->>H: GET /session/{id}/card
    H-->>UI: Mistake Card data
    UI->>UI: Render card to PNG in the browser
```

---

## Coaching state machine

The tutor is a **pure finite state machine** ([app/coach.py](app/coach.py)) driven by typed events. Hard caps make every session end, and every ending is honest: a student who doesn't get there receives a `not_yet` card rather than a false "well done".

```mermaid
stateDiagram-v2
    [*] --> confirm: POST /session
    confirm --> suspect: multi-line work with a broken line
    confirm --> fix: single broken line / unfinished work
    confirm --> prove: every line holds and ends solved

    suspect --> fix: pick_right (level 0)
    suspect --> fix: pick_wrong (starts at level 1)

    fix --> fix: idk (level +1) / bad (level +1 once allowance used)
    fix --> fix: ok_line (valid line, level -1)
    fix --> prove: ok_done (repaired line reaches the answer)
    fix --> not_yet: level above 5 or 24 turns

    prove --> understood: twin_ok / ok_done on twin
    prove --> prove: twin_fail (fresh twin, max 2)
    prove --> not_yet: 2 twins failed or 24 turns

    understood --> [*]: Mistake Card - understood
    not_yet --> [*]: Mistake Card - practise this
```

| Constant | Value | Where | Purpose |
|---|---|---|---|
| `MAX_LEVEL` | 5 | `coach.py` | Hint ladder depth before an honest stop |
| `MAX_TURNS` | 24 | `coach.py` | Bounded session length |
| `MAX_TWINS` | 2 | `coach.py` | Fresh-problem retries in Prove |
| `allowance(level)` | 1 wrong reply (levels 0–3), 2 (levels 4–5) | `coach.py` | Patience grows as hints get more concrete |
| `MAX_REQUESTS` | 60 | `engine.py` | Per-session request cap |
| `SESSION_TTL_SECONDS` | 1800 | `engine.py` | 30-minute idle expiry |
| `MAX_SESSIONS` | 200 | `engine.py` | Process-wide memory bound |

---

## The maths core

### Parser: [app/mathparse.py](app/mathparse.py)

A custom tokenizer and recursive-descent parser. It **never** calls `eval`, `sympify` or `parse_expr`.

- School notation: `²`, `³`, `√`, `±`, `×`, `·`, `÷`, Unicode minus and dashes, implicit multiplication (`2x`, `(x+1)(x-2)`), and decimals turned into exact `Fraction`s.
- Input limits block pathological input before any maths runs:

| Limit | Value |
|---|---|
| Line length | 120 chars |
| Nesting depth | 60 |
| Digits per number | 7 |
| Exponent | 4 |
| Polynomial degree | 6 |
| `±` per line | 2 |

### Checker: [app/checker.py](app/checker.py)

- **Solution sets over ℂ.** Exact rational polynomial arithmetic with square-free decomposition, rational-root deflation, the closed-form quadratic, and Durand–Kerner iteration for higher-degree residues.
- **Domain restrictions.** Roots that zero an uncancelled denominator are excluded.
- **Surds.** Linear and quadratic equations with `√` are handled exactly.
- **Chain verdicts.** Each line gets one of:

| Verdict | Meaning |
|---|---|
| `holds` | Same solution set as the previous line |
| `broke` | Solution set changed: this is the line to coach |
| `rounded` | Matches only within `0.006`, a rounding slip rather than a concept error |
| `carried` | Correct relative to the line above, but downstream of an earlier break |
| `unchecked` | Couldn't be parsed. The student is told honestly instead of being guessed at. |

- **Break Test.** `break_test()` chooses a probe that **never discloses a valid root**:
  - `substitute`: a wrong integer root the broken line created.
  - `find_another`: ask the student to find the root the broken line lost, without naming it.
  - `compare`: evaluate both sides of the previous line at a small integer that isn't a root of any line involved.
- **Anti-guess barrier.** `is_guess_barrier()` won't accept a bare `x = 5` as a "fixed line" unless it follows from real working.

### Trap tagger and twins: [app/tagger.py](app/tagger.py) and [app/twins.py](app/twins.py)

| Tag | Typical slip | Example |
|---|---|---|
| `square_over_sum` | Squaring term by term | `(x+3)² = x² + 9` |
| `divided_by_variable` | Dividing both sides by `x` (losing `x = 0`) | `x² = 5x → x = 5` |
| `factor_sign` | Sign error inside factors | `(x−5)(x−2)` for `x² − 3x − 10` |
| `lost_plus_minus` | Dropping the negative square root | `x² = 16 → x = 4` |
| `none` | No classic trap detected | — |

`twins.make()` builds a fresh equation with the **same trap**, whole-number roots and clean formatting. It's checked by the solver before use and avoids the original's roots.

### Guard: [app/guard.py](app/guard.py)

- **Leak guard.** Every outgoing message is normalised and scanned for any forbidden root (as an integer, fraction or decimal) and any corrected line (via a compiled regex per line). Unsafe text falls back to a safe template.
- **Distress detector.** Self-harm and distress phrases are caught *before parsing*. Tutoring pauses and India's free 24×7 **Tele-MANAS helpline (14416)** is shown.

---

## Front end and motion design

The UI is a **zero-build static SPA** ([static/](static/)). It has no framework and no bundler, and it builds the DOM with `textContent` only (XSS-safe). Its 3D visuals are hand-written **Canvas 2D** renderers in [static/scene3d.js](static/scene3d.js), so there's no WebGL dependency.

```mermaid
flowchart LR
    subgraph Start["Start screen: invite"]
        A1["Ambient 3D field<br/>30 fps cap"]
        A2["Hero algebra scene<br/>drag to rotate"]
        A3["CSS backdrop loops<br/>horizon, prisms, chip pulse"]
    end
    subgraph Coach["Coaching screens: focus"]
        B1["Ambient canvas PARKED<br/>redraws only on state change"]
        B2["CSS loops PAUSED in place<br/>animation-play-state: paused"]
        B3["Feedback motion kept<br/>new line, tutor pulse x2,<br/>parabola morph, mastery burst"]
    end
    Start -- "data-phase is not start" --> Coach
    Coach -- "back to start" --> Start
```

### Motion policy: what moves, what stays still, and why

| Element | Behaviour | Evidence |
|---|---|---|
| Start-screen backdrop | Animated, capped at **30 fps** (full rate only while a ripple plays) | Ambient decoration doesn't need 60 fps. Together with cheaper drawing, this cuts the backdrop's main-thread time 3.5–5.3× (see the table below). |
| Coaching-screen backdrop | **Frozen in place**. The canvas loop parks and CSS loops pause. | Motion onset captures attention involuntarily (Abrams & Christ, 2003; Bartram, Ware & Calvert, 2003). Decorative "seductive details" hurt learning (Harp & Mayer, 1998). WCAG 2.2 SC 2.2.2 says looping motion should stop. |
| Tutor orb | Pulses **twice per new message**, then rests | Motion that signals a change is useful; constant motion becomes noise. |
| Working lines | Only **new or changed** lines animate in | Re-animating unchanged lines suggests changes that didn't happen. |
| Durations | 0.22–0.55 s for entrances and state feedback; the tutor-orb halo uses two 1.2 s beats | NN/g and Material guidance (roughly 100–500 ms for UI feedback). The halo is a slow attention cue, not a transition. |
| `prefers-reduced-motion` | All animation and transitions off | WCAG 2.2 SC 2.3.3 |

### Performance engineering

These numbers come from measurements in headless Chromium with CDP and an interleaved A/B run against the previous renderer:

| Metric | Before | After |
|---|---|---|
| Ambient backdrop draw (per frame) | ~4.4 ms | 1.5–2.4 ms |
| Ambient main-thread time per second | baseline | **3.5–5.3× less**; ~0 on coaching screens |
| Main thread busy on coaching screens | ~25% | **13.5%** |
| Running CSS animations on coaching screens | several infinite loops | **0** |
| Hero drag trailing gap | ~0.92 rad | **~0.14 rad** |
| `POST /session` server time | 2–5 ms | 2–5 ms (the server was never the bottleneck) |

What made the difference:

- Frame-rate-independent easing (`1 − e^(−k·dt)`).
- Batched canvas paths and `globalAlpha` instead of per-item `rgba()` parsing.
- Cached palette RGB values, font strings and `matchMedia`.
- Animating only compositor-friendly `transform`/`opacity` (instead of `box-shadow`, `left` or `width`).
- Lighter `backdrop-filter` radii.
- No CSS `transform` transition fighting the JS-driven tilt.

---

## File structure

```text
Ek Line/
├── app/                               Python package: server + deterministic core
│   ├── __init__.py
│   ├── server.py                      stdlib HTTP server, RAM-only multipart, rate limits, security headers
│   ├── main.py                        FastAPI factory create_app() reusing server.py handlers
│   ├── engine.py                      session store, per-session locks, TTL, turn orchestration, View projection
│   ├── coach.py                       pure finite state machine (phases, levels, caps)
│   ├── checker.py                     solution sets over C, chain verdicts, Break Test, anti-guess barrier
│   ├── mathparse.py                   tokenizer + recursive-descent parser (no eval), input limits
│   ├── tagger.py                      trap classifier (square_over_sum, factor_sign, ...)
│   ├── twins.py                       verified twin-question generator
│   ├── messages.py                    authored English / Hinglish templates + Mistake Card text
│   ├── guard.py                       root/line leak guard + distress detector (Tele-MANAS 14416)
│   ├── images.py                      magic-byte checks, size/pixel caps, EXIF/metadata stripping
│   ├── reader.py                      FakeReader, OpenAIReader, AnthropicReader (stdlib urllib)
│   └── models.py                      typed DTOs: ReadResult, ConfirmIn, TurnIn, View, CardOut
├── static/                            zero-build front end
│   ├── index.html                     single-page shell: start studio, session, drawers
│   ├── app.js                         UI state, API calls, rendering, canvas resize, PNG card export
│   ├── scene3d.js                     Canvas 2D 3D: AlgebraScene3D, AmbientField3D, tilt, parallax
│   └── style.css                      design tokens, layout, glass panels, motion policy, reduced motion
├── eval/                              offline sample readings + deterministic evaluation
│   ├── fake_read.json                 Aarav: x²−3x−10=0, factor_sign slip
│   ├── meena_read.json                Meena: (x+3)²=25, square_over_sum + lost_plus_minus
│   ├── correct_read.json              correct working: x²−5x+6=0, zero false alarms
│   └── run_eval.py                    evaluation runner
├── tests/
│   ├── test_mathparse.py              parser + limits
│   ├── test_checker.py                solution sets, verdicts, Break Test
│   ├── test_coach.py                  state machine transitions + caps
│   ├── test_guard.py                  leak guard + distress detection
│   ├── test_images.py                 format sniffing, caps, metadata stripping
│   ├── test_reader.py                 reader adapters with fake transports
│   ├── test_api.py                    HTTP contract for both transports
│   ├── test_audit_regressions.py      regressions from the full-stack audit
│   ├── test_challenger_regressions.py adversarial regressions
│   ├── fuzz_engine.py                 randomised engine fuzzing
│   ├── walk.py                        scripted end-to-end walkthroughs
│   └── e2e_browser.mjs                Playwright browser E2E (mobile 360×740 + desktop 1280×800)
├── Design document Ek Line.md         product and interaction design
├── Technical document Ek Line.md      technical design and decisions
├── render.yaml                        Render Blueprint (single worker)
├── requirements.txt                   optional runtime deps (FastAPI, Uvicorn, Pillow, ...)
├── requirements-dev.txt               + pytest, httpx
├── .env.example                       configuration template (never commit .env)
└── README.md
```

**Python module dependency graph** (arrows point from importer to imported):

```mermaid
flowchart LR
    main --> server
    main --> engine
    main --> reader
    main --> images
    main --> models
    server --> engine
    server --> images
    server --> reader
    server --> models
    engine --> coach
    engine --> checker
    engine --> tagger
    engine --> twins
    engine --> messages
    engine --> guard
    engine --> mathparse
    engine --> models
    checker --> mathparse
    tagger --> checker
    tagger --> mathparse
    twins --> checker
    twins --> mathparse
    guard --> checker
    messages --> models
    reader --> models
```

`coach`, `mathparse`, `images` and `models` import nothing from the app. They're the leaves of the graph and the easiest parts to test on their own.

---

## Quick start

### Option A: zero dependencies (Python 3.13 standard library only)

```bash
python -m app.server
```

Open <http://127.0.0.1:8000> and try the **Aarav**, **Meena** or **Correct work** samples (no API key needed), or choose **Type the lines instead**.

### Option B: FastAPI + Uvicorn + Pillow

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env               # keep READER=fake, or configure openai / anthropic
uvicorn --factory app.main:create_app --env-file .env
```

> **Single process only.** Sessions live in process memory, so always run one worker (`--workers 1`).

---

## Configuration

| Variable | Values | Default | Notes |
|---|---|---|---|
| `READER` | `fake`, `openai`, `anthropic` | `fake` | `fake` serves saved sample JSON with no network calls |
| `FAKE_READ` | path to a JSON reading | `eval/fake_read.json` | Used when `READER=fake` and no sample is chosen |
| `MODEL` | vision model ID | `gpt-4o-mini` (OpenAI) / `claude-sonnet-4-20250514` (Anthropic) | Optional; overrides the reader's default model |
| `OPENAI_API_KEY` | key | empty | Only for `READER=openai` |
| `ANTHROPIC_API_KEY` | key | empty | Only for `READER=anthropic` |
| `HOST` / `PORT` | bind address | `127.0.0.1` / `8000` | On Render, the start command binds `0.0.0.0:$PORT` |
| `SESSION_RATE_LIMIT_PER_MIN` | integer (`0` = off) | `0` locally, `60` on Render | Per-IP `POST /session` limit |
| `PHOTO_RATE_LIMIT` | integer (`0` = off) | `15` with a live reader | Per-IP live photo reads per 10 minutes |

There is deliberately no Gemini adapter, because of under-18 usage terms.

---

## API reference

`/` and `/static/*` serve the web app. Every other endpoint returns JSON, and errors come back as `{"detail": "..."}` with a meaningful status code.

| Method | Path | Body | Returns |
|---|---|---|---|
| `GET` | `/` | — | The SPA |
| `GET` | `/static/{file}` | — | Static assets (path-traversal protected) |
| `GET` | `/health` | — | `{"status": "ok", "reader": "<name>"}` |
| `POST` | `/session` | multipart: `photos` (≤2), `language` (`en`/`hinglish`), `sample` | `View` in phase `confirm` |
| `POST` | `/session/{id}/confirm` | JSON `ConfirmIn` `{question, lines, language}` | `View` in `suspect`, `fix` or `prove` |
| `POST` | `/session/{id}/turn` | JSON `TurnIn` `{kind: tap \| number \| line \| idk \| tell_me, value}` | Updated `View` |
| `GET` | `/session/{id}/card` | — | Mistake Card data |

| Status | When |
|---|---|
| `400` | Malformed request body (bad multipart boundary, Content-Length or chunking) |
| `404` | Unknown or expired session (30-minute idle TTL), or an unknown page |
| `409` | Action out of order, e.g. a turn before confirming, or the card before the session ends |
| `413` | Request body or image too large |
| `415` | Unsupported or corrupt image (HEIC, SVG and GIF are rejected), or more than 2 photos |
| `422` | Invalid input or out-of-scope maths |
| `429` | Rate limit, per-session request cap or active-session cap reached |
| `502` | The vision provider failed or returned an unreadable result |

---

## Testing and verification

```bash
python -m compileall -q app eval tests     # syntax check
python -m unittest discover -s tests -v    # 94 unit, contract and regression tests
python -m eval.run_eval                    # deterministic sample evaluation
python -m tests.walk                       # scripted walkthroughs
python -m tests.fuzz_engine 600 1          # randomised engine fuzzing
node tests/e2e_browser.mjs                 # Playwright browser E2E
```

The browser suite covers 5 flows on a 360×740 phone and a 1280×800 desktop. Besides functional checks it asserts:

- **Motion regressions.** Zero looping CSS animations on coaching screens. The ambient canvas parks, wakes for a pulse and resumes on the start screen. The hero-drag trailing gap stays below 0.2 rad. Unchanged working lines don't re-animate.
- **No leaks.** The 3D drawer never shows twin roots during Prove.
- **Zero console errors** across all flows.

---

## Security, privacy and safety

| Area | Control |
|---|---|
| Uploads | Magic-byte format checks; 8 MB per file; 20 MP pixel cap read from headers before decoding; 17 MB request cap; max 2 photos |
| Photo privacy | RAM only; EXIF and metadata stripped (Pillow transpose + resize ≤ 1600 px + JPEG q85, or pure-Python chunk stripping); never written to disk |
| Parsing | No `eval`; bounded tokenizer and parser; 1 MB JSON cap |
| Sessions | `secrets.token_urlsafe(16)` IDs, per-session `threading.Lock`, 30-minute TTL, 200-session cap, 60 requests per session |
| HTTP | `Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` (camera on this site only), per-IP sliding-window rate limits |
| Front end | `textContent` only (no `innerHTML` with user data) |
| Learners | Leak guard on every message; distress detection with the Tele-MANAS (14416) helpline; no accounts, no database, no tracking |

---

## Deploying to Render

[render.yaml](render.yaml) is a ready Blueprint:

- **Build:** `pip install -r requirements.txt`
- **Start:** `uvicorn --factory app.main:create_app --host 0.0.0.0 --port $PORT --workers 1`
- **Health check:** `/health`
- **Defaults:** `READER=fake`, 60 sessions/min and 15 photo reads per 10 min per IP

For a live reader, set `READER` and the matching API key (plus `MODEL` to override the default) in Render's environment settings. Keep `--workers 1`.

> **Recommended next step:** static assets are currently served with `Cache-Control: no-store`. Versioned filenames (for example `app.<hash>.js`) with long-lived immutable caching would make repeat visits noticeably faster on mobile networks.

---

## Scope and honest limitations

- **In scope:** equations in one unknown, meaning polynomials up to degree 6 and rational equations, with surds in linear and quadratic forms.
- **Declined with `422` rather than guessed at:** geometry proofs, word problems, systems of equations, and identities such as `0 = 0`.
- **Sample mode is not OCR.** With `READER=fake`, sample buttons return saved readings. Measure live handwriting accuracy on your own photos before deploying.
- **Minors.** Any release to under-18s needs appropriate consent and legal review.

---

## Further reading

- [Design document](Design%20document%20Ek%20Line.md): product, interaction and visual design
- [Technical document](Technical%20document%20Ek%20Line.md): architecture decisions and algorithms

**Motion-design references**

- Abrams, R. A., & Christ, S. E. (2003). Motion onset captures attention. *Psychological Science, 14*(5), 427–432.
- Bartram, L., Ware, C., & Calvert, T. (2003). Moticons: detection, distraction and task. *International Journal of Human-Computer Studies, 58*(5), 515–545.
- Harp, S. F., & Mayer, R. E. (1998). How seductive details do their damage. *Journal of Educational Psychology, 90*(3), 414–434.
- W3C. *WCAG 2.2*: SC 2.2.2 Pause, Stop, Hide; SC 2.3.3 Animation from Interactions.

---

<div align="center">

Built in Python 3.13 with optional FastAPI, Uvicorn, Pydantic, Pillow, python-dotenv and SymPy (an optional cross-check only; the checker never needs it), and tested with unittest, pytest, HTTPX and Playwright.<br/>
Developed with AI coding assistance under human-reviewed architecture, clean-room algebra checking and deterministic testing.

</div>
