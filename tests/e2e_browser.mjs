import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);

const PLAYWRIGHT_PATH =
  "C:\\Users\\Lenovo\\AppData\\Local\\npm-cache\\_npx\\e41f203b7505f1fb\\node_modules\\playwright";
const CHROMIUM_EXEC =
  "C:\\Users\\Lenovo\\AppData\\Local\\ms-playwright\\chromium-1254\\chrome-win64\\chrome.exe";
const PYTHON_EXEC =
  "C:\\Users\\Lenovo\\AppData\\Local\\Programs\\Python\\Python313\\python.exe";

const { chromium } = require(PLAYWRIGHT_PATH);

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      const port = typeof addr === "object" && addr ? addr.port : 0;
      srv.close(() => resolve(port));
    });
  });
}

async function waitForHealth(baseUrl, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(`${baseUrl}/health`);
      if (res.ok) {
        const data = await res.json();
        if (data.status === "ok") {
          return;
        }
      }
    } catch {
      // retry
    }
    await new Promise((r) => setTimeout(r, 150));
  }
  throw new Error(`Server at ${baseUrl} did not become healthy within ${timeoutMs}ms`);
}

async function assertNoOverflow(page, label) {
  const metrics = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
  }));
  assert.ok(
    metrics.scrollWidth <= metrics.innerWidth,
    `Horizontal overflow at ${label}: scrollWidth=${metrics.scrollWidth} > innerWidth=${metrics.innerWidth}`
  );
}

function solveQuadraticTwin(questionText) {
  const q = questionText.replace(/\s+/g, "").replace(/\u2212/g, "-");
  let a = 1;
  let b = 0;
  let c = 0;

  let m = q.match(/^\(x([+-]\d+)\)\^2=(\d+)$/);
  if (m) {
    const p = Number(m[1]);
    const k2 = Number(m[2]);
    // (x+p)^2 = k^2 -> x^2 + 2px + (p^2 - k^2) = 0
    b = 2 * p;
    c = p * p - k2;
  } else if ((m = q.match(/^x\^2=(-?\d+)x$/))) {
    b = -Number(m[1]);
    c = 0;
  } else if ((m = q.match(/^x\^2=(\d+)$/))) {
    b = 0;
    c = -Number(m[1]);
  } else if ((m = q.match(/^x\^2([+-](?:\d+)?x)?([+-]\d+)?=0$/))) {
    const bPart = m[1] || "";
    const cPart = m[2] || "";
    if (!bPart) {
      b = 0;
    } else if (bPart === "+x") {
      b = 1;
    } else if (bPart === "-x") {
      b = -1;
    } else {
      b = Number(bPart.slice(0, -1));
    }
    c = cPart ? Number(cPart) : 0;
  } else {
    throw new Error(`Unsupported twin format in E2E solver: ${questionText}`);
  }

  const disc = Math.round(Math.sqrt(b * b - 4 * a * c));
  const r1 = Math.round((-b - disc) / (2 * a));
  const r2 = Math.round((-b + disc) / (2 * a));
  const fmt = (r) => (r === 0 ? "x" : r > 0 ? `(x-${r})` : `(x+${Math.abs(r)})`);
  return [`${fmt(r1)}${fmt(r2)}=0`, `x=${r1} or x=${r2}`];
}

async function submitTurnInput(page, value) {
  await page.fill("#turn-input", value);
  await page.click("#btn-turn-submit");
}

async function solveActiveTwin(page) {
  const twinQ = (await page.textContent("#display-question")) || "";
  const [step1, step2] = solveQuadraticTwin(twinQ);
  await submitTurnInput(page, step1);
  await page.waitForFunction(
    (expectedFirst) => {
      const items = document.querySelectorAll("#working-lines-list .working-line-text");
      return items.length >= 1 && items[0].textContent === expectedFirst;
    },
    step1
  );
  await submitTurnInput(page, step2);
  await page.waitForSelector("#end-card-panel:not([hidden])");
}

function makeTinyPngBuffer() {
  // Valid 1x1 RGB PNG
  return Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC",
    "base64"
  );
}

async function assertTapTargetsDuringAnimation(page, containerSelector, targetSelector, maxMs, label) {
  const bad = await page.evaluate(
    ({ cSel, tSel, maxT }) => {
      const container = document.querySelector(cSel);
      const anims = container ? container.getAnimations({ subtree: true }) : [];
      const failures = new Map();
      const targets = document.querySelectorAll(tSel);
      for (let t = 0; t <= maxT; t += 20) {
        for (const a of anims) {
          if (a.animationName === "stageEnter") {
            a.pause();
            a.currentTime = t;
          }
        }
        for (const node of targets) {
          if (node.offsetParent === null && getComputedStyle(node).position !== "fixed") continue;
          const r = node.getBoundingClientRect();
          if (r.width < 44 || r.height < 44) {
            const key = node.id || node.className;
            if (!failures.has(key)) {
              failures.set(key, `${key}:${Number(r.width.toFixed(2))}x${Number(r.height.toFixed(2))}@t=${t}`);
            }
          }
        }
      }
      for (const a of anims) {
        if (a.animationName === "stageEnter") {
          a.play();
        }
      }
      return Array.from(failures.values());
    },
    { cSel: containerSelector, tSel: targetSelector, maxT: maxMs }
  );
  assert.deepEqual(bad, [], `Tap targets < 44px (${label}): ${bad.join(", ")}`);
}

async function runMobileFlows(browser, baseUrl, guard) {
  const context = await browser.newContext({
    viewport: { width: 360, height: 740 },
    acceptDownloads: true,
  });
  const page = await context.newPage();
  guard.attach(page);

  await page.goto(baseUrl, { waitUntil: "networkidle" });
  await assertNoOverflow(page, "mobile:start");

  // Backdrop personalizer popover on 360px mobile: tap targets >= 44px, zero overflow, below topbar (no overlap), Escape closes
  await page.click("#btn-backdrop-menu");
  await page.waitForSelector("#backdrop-popover:not([hidden])");
  assert.equal(await page.getAttribute("#btn-backdrop-menu", "aria-expanded"), "true");
  await assertNoOverflow(page, "mobile:backdrop-popover");
  const mobilePopoverBounds = await page.evaluate(() => {
    const topbar = document.querySelector(".topbar")?.getBoundingClientRect();
    const pop = document.getElementById("backdrop-popover")?.getBoundingClientRect();
    return { topbarBottom: topbar?.bottom || 0, popTop: pop?.top || 0 };
  });
  assert.ok(
    mobilePopoverBounds.popTop >= mobilePopoverBounds.topbarBottom - 1,
    `Mobile #backdrop-popover overlaps topbar: popTop=${mobilePopoverBounds.popTop} < topbarBottom=${mobilePopoverBounds.topbarBottom}`
  );
  const mobilePopoverTargets = await page.evaluate(() => {
    const bad = [];
    for (const node of document.querySelectorAll("#btn-backdrop-menu, #btn-popover-close, .choice-chip")) {
      const r = node.getBoundingClientRect();
      if (r.width < 44 || r.height < 44) {
        bad.push(`${node.id || node.className}:${Number(r.width.toFixed(2))}x${Number(r.height.toFixed(2))}`);
      }
    }
    return bad;
  });
  assert.deepEqual(mobilePopoverTargets, [], `Mobile popover tap targets < 44px: ${mobilePopoverTargets.join(", ")}`);
  await assertTapTargetsDuringAnimation(
    page,
    "#backdrop-popover",
    "#btn-backdrop-menu, #btn-popover-close, .choice-chip",
    160,
    "mobile:backdrop-popover-anim"
  );
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => document.getElementById("backdrop-popover")?.hidden === true);
  assert.equal(await page.getAttribute("#btn-backdrop-menu", "aria-expanded"), "false");

  // 1. Aarav workflow (sample -> confirm edit/add/remove -> suspect tap -> Break Test -> fix -> twin -> PNG download)
  await page.click("#sample-aarav");
  await page.waitForSelector("#confirm-form:not([hidden])");
  await assertNoOverflow(page, "mobile:aarav-confirm");
  await assertTapTargetsDuringAnimation(
    page,
    "#screen-session",
    "#confirm-form button, #confirm-form input.math-input",
    300,
    "mobile:confirm-anim"
  );

  // Preview pane, mini sample notebook & unsure highlights present
  assert.equal(await page.isVisible("#preview-pane"), true);
  assert.ok((await page.locator("#preview-pane .sample-mini-line").count()) >= 4);
  assert.equal(await page.isVisible("#confirm-unsure-hint"), true);
  assert.ok((await page.locator(".unsure-char").count()) >= 1);

  // Mobile stepper labels must not truncate and active step must have aria-current="step"
  const stepperCheck = await page.evaluate(() => {
    const active = document.querySelector('#session-stepper .stepper-item[aria-current="step"]');
    const labels = Array.from(document.querySelectorAll("#session-stepper .stepper-label"));
    const clipped = labels.filter((el) => el.scrollWidth > el.clientWidth + 1).map((el) => el.textContent);
    return { activeStep: active?.getAttribute("data-step"), clipped };
  });
  assert.equal(stepperCheck.activeStep, "confirm");
  assert.deepEqual(stepperCheck.clipped, [], `Stepper labels truncated on mobile: ${stepperCheck.clipped.join(", ")}`);

  // Removing an earlier line must NOT shift unsure highlight onto wrong line
  const unsureBefore = await page.locator("#confirm-lines-list li.has-unsure .math-input").first().inputValue();
  await page.locator("#confirm-lines-list .btn-remove-line").first().click();
  const unsureAfter = await page.locator("#confirm-lines-list li.has-unsure .math-input").first().inputValue();
  assert.equal(unsureAfter, unsureBefore, "Unsure highlight must stay attached to its own line after deleting a line above");

  // Reload sample cleanly for the full Aarav journey
  await page.click("#btn-reset-top");
  await page.waitForSelector("#screen-start:not([hidden])");
  await page.click("#sample-aarav");
  await page.waitForSelector("#confirm-form:not([hidden])");

  // Add a temporary line and remove it (and verify live counter pill)
  const initialLines = await page.locator("#confirm-lines-list li").count();
  assert.equal((await page.textContent("#confirm-lines-count"))?.trim(), `${initialLines} / 20`);
  await page.click("#btn-add-line");
  assert.equal(await page.locator("#confirm-lines-list li").count(), initialLines + 1);
  assert.equal((await page.textContent("#confirm-lines-count"))?.trim(), `${initialLines + 1} / 20`);
  await page.locator("#confirm-lines-list .btn-remove-line").last().click();
  assert.equal(await page.locator("#confirm-lines-list li").count(), initialLines);

  await page.click("#btn-confirm-submit");
  await page.waitForSelector('[data-line-index="2"]');
  await assertNoOverflow(page, "mobile:aarav-suspect");

  // Tap broken line (0-based index 2 -> PRD line 4) and verify sample mini-notebook syncs mark
  await page.click('[data-line-index="2"]');
  await page.waitForFunction(() => document.querySelector("#turn-input")?.inputMode === "decimal");
  assert.ok((await page.locator("#preview-pane .sample-mini-line.is-broke").count()) >= 1);
  assert.equal(await page.getAttribute("#tutor-banner", "data-tone"), "broke");
  await assertNoOverflow(page, "mobile:aarav-breaktest");
  // Regression: a turn that doesn't change the lines must not blank/fade every line again
  const reEntering = await page.$$eval(
    "#working-lines-list .working-line-item.is-entering",
    (nodes) => nodes.length
  );
  assert.equal(reEntering, 0, `Unchanged working lines replayed their entry animation (${reEntering})`);

  await submitTurnInput(page, "-12");
  await page.waitForFunction(() => document.querySelector("#turn-input")?.inputMode === "text");

  await submitTurnInput(page, "(x - 5)(x + 2) = 0");
  await page.waitForFunction(
    () => (document.querySelector("#tutor-message")?.textContent || "").includes("holds")
  );
  await submitTurnInput(page, "x = 5 or x = -2");
  await page.waitForFunction(
    () => (document.querySelector("#phase-badge")?.textContent || "") === "Prove it"
  );
  await assertNoOverflow(page, "mobile:aarav-prove");

  await solveActiveTwin(page);
  assert.equal((await page.textContent("#end-status-pill"))?.trim(), "Understood");
  await assertNoOverflow(page, "mobile:aarav-card");

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#btn-download-card"),
  ]);
  assert.equal(download.suggestedFilename(), "ek-line-mistake-card.png");

  // 2. Meena workflow + mid-session Hinglish toggle + Level 4 SVG area tiles + not_yet
  await page.click("#btn-start-another");
  await page.waitForSelector("#screen-start:not([hidden])");

  await page.click("#lang-hinglish");
  assert.ok(((await page.textContent("#btn-type-instead")) || "").includes("type karo"));

  await page.click("#sample-meena");
  await page.waitForSelector("#confirm-form:not([hidden])");
  await page.click("#btn-confirm-submit");
  await page.waitForSelector('[data-line-index="1"]');

  // Wrong suspect tap -> Level 1
  await page.click('[data-line-index="1"]');
  await page.waitForSelector("#turn-form:not([hidden])");

  // Climb Levels 2 -> 3 -> 4 (SVG area tiles!) -> 5
  await page.click("#btn-idk"); // Level 2
  await page.waitForFunction(() => !document.querySelector("#btn-idk")?.disabled);
  await page.click("#btn-idk"); // Level 3
  await page.waitForFunction(() => !document.querySelector("#btn-idk")?.disabled);
  await page.click("#btn-idk"); // Level 4
  await page.waitForSelector("#visual-container:not([hidden]) svg");
  await assertNoOverflow(page, "mobile:meena-svg");

  // Level 4 2D/3D visual perspective toggle + aria-hidden & 360px bounds check
  assert.equal(await page.getAttribute("#visual-svg-host", "aria-hidden"), "false");
  assert.equal(await page.getAttribute("#visual-3d-stage", "aria-hidden"), "true");
  await page.click("#btn-visual-3d");
  await page.waitForSelector("#visual-3d-stage:not([hidden]) .tiles-3d-wrap");
  assert.equal(await page.getAttribute("#visual-svg-host", "aria-hidden"), "true");
  assert.equal(await page.getAttribute("#visual-3d-stage", "aria-hidden"), "false");
  const mobile3dFit = await page.evaluate(() => {
    const box = document.querySelector(".visual-box")?.getBoundingClientRect();
    const wrap = document.querySelector(".tiles-3d-wrap")?.getBoundingClientRect();
    const tabRect = document.getElementById("btn-visual-3d")?.getBoundingClientRect();
    return {
      fitsBox: Boolean(box && wrap && wrap.left >= box.left - 1 && wrap.right <= box.right + 1),
      tabW: tabRect ? Math.round(tabRect.width) : 0,
      tabH: tabRect ? Math.round(tabRect.height) : 0,
    };
  });
  assert.equal(mobile3dFit.fitsBox, true, "3D tiles must fit cleanly inside .visual-box on 360px mobile");
  assert.ok(mobile3dFit.tabW >= 44 && mobile3dFit.tabH >= 44, "2D/3D toggle button must be >= 44x44px");
  // Tapping or focusing interactive 3D tiles updates #visual-tile-readout dynamically
  await page.locator(".tile-3d.is-x2").click();
  assert.ok(((await page.textContent("#visual-tile-readout")) || "").includes("x²"));
  await page.locator(".tile-3d.is-missing").first().focus();
  assert.ok(((await page.textContent("#visual-tile-readout")) || "").includes("·x"));
  await assertNoOverflow(page, "mobile:meena-visual-3d");
  await page.click("#btn-visual-2d");
  await page.waitForSelector("#visual-svg-host:not([hidden]) svg");
  assert.equal(await page.getAttribute("#visual-svg-host", "aria-hidden"), "false");
  assert.equal(await page.getAttribute("#visual-3d-stage", "aria-hidden"), "true");
  // Keyboard activation on 2D SVG tile updates readout
  await page.locator("#visual-svg-host .area-svg-tile").first().focus();
  await page.keyboard.press("Enter");
  assert.ok(((await page.textContent("#visual-tile-readout")) || "").includes("x²"));

  await page.click("#btn-idk"); // Level 5
  await page.waitForFunction(() => document.querySelector("#visual-container")?.hidden === true);

  // Fix Meena's steps (4 valid lines bring level 5 -> 1) + lost root catch at level 2
  for (const step of [
    "x^2 + 6x + 9 = 25",
    "x^2 + 6x - 16 = 0",
    "x(x + 8) - 2(x + 8) = 0",
    "(x + 8)(x - 2) = 0",
    "x = 2",
  ]) {
    await submitTurnInput(page, step);
    await page.waitForFunction(() => !document.querySelector("#btn-turn-submit")?.disabled);
  }
  await page.waitForFunction(() => document.querySelector("#turn-input")?.inputMode === "decimal");
  await submitTurnInput(page, "-8");
  await page.waitForFunction(() => document.querySelector("#turn-input")?.inputMode === "text");
  await submitTurnInput(page, "x = 2 or x = -8");
  await page.waitForFunction(
    () => (document.querySelector("#phase-badge")?.textContent || "") === "Saabit karo"
  );

  // Twin fail x2 -> not_yet Mistake Card in Hinglish
  await page.click("#btn-idk");
  await page.waitForFunction(() => !document.querySelector("#btn-idk")?.disabled);
  await page.click("#btn-idk");
  await page.waitForSelector("#end-card-panel:not([hidden])");
  assert.equal((await page.textContent("#end-status-pill"))?.trim(), "Abhi nahi hua");
  assert.equal(await page.isVisible("#mistake-card-fields"), true);
  await assertNoOverflow(page, "mobile:meena-not-yet");

  await context.close();
}

async function runDesktopFlows(browser, baseUrl, guard) {
  const context = await browser.newContext({
    viewport: { width: 1280, height: 800 },
  });
  const page = await context.newPage();
  guard.attach(page);

  await page.goto(baseUrl, { waitUntil: "networkidle" });
  await assertNoOverflow(page, "desktop:start");

  // 2b. 3D Hero Canvas, pointer drag-to-orbit, tap targets, mode pills, theme & FX persistence
  const heroHasPixels = await page.evaluate(() => {
    const c = document.getElementById("hero-3d-canvas");
    const ctx = c?.getContext("2d");
    if (!c || !ctx) return false;
    const data = ctx.getImageData(0, 0, c.width, c.height).data;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 10) return true;
    }
    return false;
  });
  assert.equal(heroHasPixels, true, "Hero 3D canvas should render visible pixels");

  const ambientHasPixels = await page.evaluate(() => {
    const c = document.getElementById("ambient-3d-canvas");
    const ctx = c?.getContext("2d");
    if (!c || !ctx) return false;
    const data = ctx.getImageData(0, 0, c.width, c.height).data;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 5) return true;
    }
    return false;
  });
  assert.equal(ambientHasPixels, true, "Ambient 3D backdrop canvas should render visible 3D pixels");

  // Drafting compass SVG rings must be centered in viewport, not stuck at (0,0)
  const arcCentered = await page.evaluate(() => {
    const r = document.querySelector(".arc-ring-outer")?.getBoundingClientRect();
    if (!r) return false;
    const cx = r.left + r.width / 2;
    return Math.abs(cx - window.innerWidth / 2) < 80;
  });
  assert.equal(arcCentered, true, "Drafting compass SVG rings must stay centered in viewport");

  // Quiet backdrop mode clears/hides ambient 3D canvas; switching back restores pixels
  await page.click("#btn-backdrop-menu");
  await page.click("#bg-style-quiet");
  await page.waitForFunction(() => getComputedStyle(document.getElementById("ambient-3d-canvas")).display === "none");
  await page.click("#bg-style-atelier");
  await page.waitForFunction(() => getComputedStyle(document.getElementById("ambient-3d-canvas")).display !== "none");
  await page.waitForTimeout(80);
  const ambientRestored = await page.evaluate(() => {
    const c = document.getElementById("ambient-3d-canvas");
    const ctx = c?.getContext("2d");
    if (!c || !ctx) return false;
    const data = ctx.getImageData(0, 0, c.width, c.height).data;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 5) return true;
    }
    return false;
  });
  assert.equal(ambientRestored, true, "Restoring Atelier from Quiet must re-render ambient 3D pixels");
  await page.click("#btn-popover-close");

  // Drag-to-orbit changes canvas pixels
  const heroBox = await page.locator("#hero-3d-canvas").boundingBox();
  assert.ok(heroBox);
  const beforeDrag = await page.locator("#hero-3d-canvas").screenshot();
  await page.mouse.move(heroBox.x + heroBox.width / 2, heroBox.y + heroBox.height / 2);
  await page.mouse.down();
  await page.mouse.move(heroBox.x + heroBox.width / 2 + 80, heroBox.y + heroBox.height / 2 - 40, { steps: 5 });
  await page.mouse.up();
  await page.waitForTimeout(80);
  const afterDrag = await page.locator("#hero-3d-canvas").screenshot();
  assert.notEqual(Buffer.compare(beforeDrag, afterDrag), 0, "Dragging hero 3D canvas must orbit the scene");

  // Minimum 44x44px tap targets on topbar theme dots, 3D mode pills, and hero 3D controls (including mid-animation)
  const smallTapTargets = await page.evaluate(() => {
    const bad = [];
    for (const sel of [".theme-dot", ".mode-pill", "#btn-fx-toggle", ".lang-btn", "#btn-hero-spin", "#btn-hero-reset", "#btn-stage-check"]) {
      for (const node of document.querySelectorAll(sel)) {
        const r = node.getBoundingClientRect();
        if (r.width < 44 || r.height < 44) {
          bad.push(`${sel}:${Number(r.width.toFixed(2))}x${Number(r.height.toFixed(2))}`);
        }
      }
    }
    return bad;
  });
  assert.deepEqual(smallTapTargets, [], `Tap targets < 44px: ${smallTapTargets.join(", ")}`);
  await assertTapTargetsDuringAnimation(
    page,
    "#screen-start",
    ".theme-dot, .mode-pill, #btn-fx-toggle, .lang-btn, #btn-hero-spin, #btn-hero-reset, #btn-stage-check, #photo-label, #btn-type-instead",
    400,
    "desktop:start-anim"
  );

  // Background 3D prism/gyro/formulas must be visible on 1280px desktop and dynamically reactive
  const bgVisible = await page.evaluate(() => ({
    prism: getComputedStyle(document.querySelector(".bg-prism-3d")).display !== "none",
    gyro: getComputedStyle(document.querySelector(".bg-gyro-3d")).display !== "none",
    formula: getComputedStyle(document.getElementById("bg-formula-tl")).display !== "none",
  }));
  assert.deepEqual(bgVisible, { prism: true, gyro: true, formula: true }, "Background 3D elements must be visible on 1280px desktop");

  await page.click("#mode-pill-meena");
  assert.equal((await page.textContent("#stage-3d-eq"))?.trim(), "(x + 3)² = 25");
  assert.ok(((await page.textContent("#bg-formula-tl")) || "").includes("100"));

  // Dynamic custom equation explorer: incomplete input hint, multi-term polynomial, double root, complex roots, linear, sqrt, and spin/reset controls
  await page.fill("#stage-eq-input", "x^2 +");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("Type an equation"));
  await page.fill("#stage-eq-input", "(x + 3)^2 - 25 = 0");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₁=−8"));
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₂=2"));
  await page.fill("#stage-eq-input", "(x - 2)^2 = 0");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r=2 (×2)"));
  await page.fill("#stage-eq-input", "2(x - 1) + 3 = 9");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("x=4"));
  assert.ok(((await page.textContent("#bg-formula-tr")) || "").includes("deg = 1"));
  assert.equal(await page.getAttribute("#bg-arc-parabola", "d"), "M -360 190 Q 0 0 360 -190");
  await page.fill("#stage-eq-input", "sqrt(25) = x^2");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("Δ=20"));
  await page.fill("#stage-eq-input", "t^2 - 5t + sqrt(16) = 0");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₁=1"));
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₂=4"));
  await page.fill("#stage-eq-input", "2x - 8 = 0");
  assert.equal((await page.textContent("#bg-formula-bl"))?.trim(), "y = 2x − 8");
  await page.fill("#stage-eq-input", "x^2 + 2x + 5 = 0");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("ℂ roots"));
  await page.fill("#stage-eq-input", "x^2 - 7x + 12 = 0");
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₁=3"));
  // Hovering a sample card must not wipe out custom typed equation
  await page.hover("#sample-aarav");
  assert.equal(await page.inputValue("#stage-eq-input"), "x^2 - 7x + 12 = 0");
  // Move pointer across hero canvas to exercise hotspot hit-testing cleanly
  await page.mouse.move(heroBox.x + heroBox.width * 0.48, heroBox.y + heroBox.height * 0.52);
  await page.waitForTimeout(40);
  await page.click("#btn-hero-spin");
  assert.equal(await page.getAttribute("#btn-hero-spin", "aria-pressed"), "false");
  await page.click("#btn-hero-spin");
  assert.equal(await page.getAttribute("#btn-hero-spin", "aria-pressed"), "true");
  await page.click("#btn-hero-reset");

  // Regression: 3D animation speed is frame-rate independent, bounded under rapid typing, and zero-dt invariant
  const animSpeedMetrics = await page.evaluate(async () => {
    const { AlgebraScene3D } = await import("/static/scene3d.js");
    const mkScene = () => {
      const c = document.createElement("canvas");
      c.width = 320;
      c.height = 220;
      const s = new AlgebraScene3D(c);
      s.running = true; // step deterministically via drawFrame
      return s;
    };

    const s60 = mkScene();
    const s120 = mkScene();
    s60.resetView();
    s120.resetView();
    for (let i = 0; i < 30; i++) s60.drawFrame(1 / 60);
    for (let i = 0; i < 60; i++) s120.drawFrame(1 / 120);
    const fpsDelta = Math.abs(s60.rotY - s120.rotY);

    const sTyping = mkScene();
    const startRotY = sTyping.rotY;
    for (let i = 1; i <= 20; i++) {
      sTyping.setEquation(`x^2 - ${i}x + 1 = 0`, "custom");
    }
    for (let i = 0; i < 10; i++) sTyping.drawFrame(1 / 60);
    const typingDelta = Math.abs(sTyping.rotY - startRotY);

    const sZero = mkScene();
    sZero.resetView();
    const zeroBefore = sZero.rotY;
    for (let i = 0; i < 10; i++) sZero.drawFrame(0);
    const zeroDrift = Math.abs(sZero.rotY - zeroBefore);

    s60.destroy();
    s120.destroy();
    sTyping.destroy();
    sZero.destroy();

    return { fpsDelta, typingDelta, zeroDrift };
  });
  assert.ok(
    animSpeedMetrics.fpsDelta < 0.05,
    `3D animation speed diverged across 60Hz vs 120Hz: delta=${animSpeedMetrics.fpsDelta}`
  );
  assert.ok(
    animSpeedMetrics.typingDelta < 0.45,
    `Rapid equation typing caused runaway spin: delta=${animSpeedMetrics.typingDelta} rad in 10 frames`
  );
  assert.equal(animSpeedMetrics.zeroDrift, 0, "drawFrame(0) must not advance rotation");

  // Character-by-character typing keeps hero stage smooth and accurate
  await page.fill("#stage-eq-input", "");
  await page.type("#stage-eq-input", "x^2 - 7x + 12 = 0", { delay: 10 });
  assert.ok(((await page.textContent("#stage-3d-telemetry")) || "").includes("r₁=3"));

  // "Check this" jumps into confirm with pre-filled custom equation, concealing roots across confirm & coaching 3D drawer
  await page.click("#btn-stage-check");
  await page.waitForSelector("#confirm-form:not([hidden])");
  assert.equal(await page.inputValue("#confirm-question"), "x^2 - 7x + 12 = 0");
  // Toggling language on Confirm screen updates confirm prompt immediately
  await page.click("#lang-hinglish");
  assert.ok(((await page.textContent("#tutor-message")) || "").includes("Kya tumne yahi likha hai"));
  await page.click("#lang-en");
  assert.ok(((await page.textContent("#tutor-message")) || "").includes("Is this what you wrote"));
  // Linear confirm equation must not leak root into #bg-formula-tl
  await page.fill("#confirm-question", "2x - 8 = 0");
  assert.equal(((await page.textContent("#bg-formula-tl")) || "").includes("x = 4"), false);
  await page.fill("#confirm-question", "x^2 - 7x + 12 = 0");
  await page.click("#btn-confirm-submit");
  await page.waitForSelector("#coaching-card:not([hidden])");
  assert.equal(await page.isVisible("#session-stats-pill"), true);
  await page.click("#btn-toggle-session-3d");
  await page.waitForSelector("#session-3d-drawer:not([hidden])");
  await assertTapTargetsDuringAnimation(
    page,
    "#session-3d-drawer",
    "#btn-toggle-session-3d, #btn-session-3d-spin, #btn-session-3d-reset",
    200,
    "desktop:session-3d-drawer-anim"
  );
  assert.equal(((await page.textContent("#session-3d-chips")) || "").includes("r₁="), false);
  await page.click("#btn-session-3d-spin");
  assert.equal(await page.getAttribute("#btn-session-3d-spin", "aria-pressed"), "false");
  await page.click("#btn-session-3d-spin");
  assert.equal(await page.getAttribute("#btn-session-3d-spin", "aria-pressed"), "true");
  await page.click("#btn-session-3d-reset");
  const session3dHasPixels = await page.evaluate(() => {
    const c = document.getElementById("session-3d-canvas");
    const ctx = c?.getContext("2d");
    if (!c || !ctx || c.width === 0 || c.height === 0) return false;
    const data = ctx.getImageData(0, 0, c.width, c.height).data;
    for (let i = 3; i < data.length; i += 4) {
      if (data[i] > 10) return true;
    }
    return false;
  });
  assert.equal(session3dHasPixels, true, "Session 3D Graph drawer canvas must render visible 3D pixels");
  await page.click("#btn-toggle-session-3d");
  await page.click("#btn-reset-top");
  await page.waitForSelector("#screen-start:not([hidden])");

  // Degree-3 equation in coaching 3D drawer shows contextual note (not "Type an equation")
  await page.click("#btn-type-instead");
  await page.waitForSelector("#confirm-form:not([hidden])");
  await page.fill("#confirm-question", "x^3 - 6x^2 + 11x - 6 = 0");
  await page.click("#btn-confirm-submit");
  await page.waitForSelector("#coaching-card:not([hidden])");
  await page.click("#btn-toggle-session-3d");
  await page.waitForSelector("#session-3d-drawer:not([hidden])");
  await assertTapTargetsDuringAnimation(
    page,
    "#session-3d-drawer",
    "#btn-toggle-session-3d, #btn-session-3d-spin, #btn-session-3d-reset",
    200,
    "desktop:session-3d-drawer-anim"
  );
  assert.ok(((await page.textContent("#session-3d-chips")) || "").includes("3D curve: linear & quadratic"));
  await page.click("#btn-toggle-session-3d");
  await page.click("#btn-reset-top");
  await page.waitForSelector("#screen-start:not([hidden])");
  await page.click("#mode-pill-meena");
  assert.equal((await page.textContent("#stage-3d-eq"))?.trim(), "(x + 3)² = 25");
  await page.click('[data-theme-choice="chalkboard"]');
  await page.click("#btn-backdrop-menu");
  await page.waitForSelector("#backdrop-popover:not([hidden])");
  await page.click("#bg-style-cosmos");
  await page.click("#mood-evening");
  await page.click("#intensity-subtle");
  await page.click("#btn-popover-close");
  await page.click("#btn-fx-toggle");
  await page.reload({ waitUntil: "networkidle" });
  const prefsAfterReload = await page.evaluate(() => ({
    theme: document.documentElement.dataset.theme,
    fx: document.documentElement.dataset.fx,
    bgStyle: document.documentElement.dataset.bgStyle,
    timeMood: document.documentElement.dataset.timeMood,
    bgIntensity: document.documentElement.dataset.bgIntensity,
  }));
  assert.deepEqual(prefsAfterReload, {
    theme: "chalkboard",
    fx: "off",
    bgStyle: "cosmos",
    timeMood: "evening",
    bgIntensity: "subtle",
  });
  await page.click('[data-theme-choice="parchment"]');
  await page.click("#btn-backdrop-menu");
  await page.click("#bg-style-atelier");
  await page.click("#mood-auto");
  await page.click("#intensity-rich");
  await page.click("#btn-popover-close");
  await page.click("#btn-fx-toggle");
  await assertNoOverflow(page, "desktop:start-themed");

  // Prefers-reduced-motion live emulation check
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.waitForFunction(() => document.documentElement.dataset.fx === "off");
  assert.equal(await page.getAttribute("#btn-fx-toggle", "aria-pressed"), "false");
  const horizonAnimOff = await page.evaluate(
    () => getComputedStyle(document.querySelector(".bg-horizon-plane"), "::before").animationName
  );
  assert.equal(horizonAnimOff, "none", "Horizon animation must stop when reduced motion / FX off");
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await page.waitForFunction(() => document.documentElement.dataset.fx === "on");
  const horizonAnimOn = await page.evaluate(
    () => getComputedStyle(document.querySelector(".bg-horizon-plane"), "::before").animationName
  );
  assert.equal(horizonAnimOn, "horizonGlide", "Horizon ::before animation must run when FX on");

  // 3. Correct work workflow -> direct prove -> understood
  assert.equal(await page.getAttribute("html", "data-phase"), "start");
  await page.click("#sample-correct");
  await page.waitForSelector("#confirm-form:not([hidden])");
  assert.equal(await page.getAttribute("html", "data-phase"), "confirm");
  await assertNoOverflow(page, "desktop:correct-confirm");
  await page.click("#btn-confirm-submit");
  await page.waitForFunction(
    () => (document.querySelector("#phase-badge")?.textContent || "") === "Prove it"
  );
  assert.equal(await page.getAttribute("html", "data-phase"), "prove");
  // 3D Graph drawer during Prove phase must also conceal twin roots
  await page.click("#btn-toggle-session-3d");
  await page.waitForSelector("#session-3d-drawer:not([hidden])");
  await assertTapTargetsDuringAnimation(
    page,
    "#session-3d-drawer",
    "#btn-toggle-session-3d, #btn-session-3d-spin, #btn-session-3d-reset",
    200,
    "desktop:session-3d-drawer-anim"
  );
  const proveChips = (await page.textContent("#session-3d-chips")) || "";
  assert.equal(proveChips.includes("r₁="), false, "Prove 3D drawer must not leak twin roots");
  assert.equal(proveChips.includes("r="), false, "Prove 3D drawer must not leak twin double root");
  await page.click("#btn-toggle-session-3d");

  // Regression: motion balance. Coaching screens hold the decorative backdrop still (CSS loops
  // paused in place, ambient canvas parked) and only animate on state changes.
  const focusMotion = await page.evaluate(() => {
    const running = document
      .getAnimations()
      // Only looping keyframe animations count; one-shot CSS transitions (e.g. the parabola `d`
      // morph when the equation changes) are state-change feedback and are allowed.
      .filter(
        (a) =>
          a instanceof CSSAnimation &&
          a.playState === "running" &&
          a.effect?.target?.closest?.(".bg-stage")
      );
    return {
      bgRunning: running.length,
      bgDetail: running.map(
        (a) =>
          `${a.animationName}@${a.effect.target.getAttribute("class") || a.effect.target.tagName}`
      ),
      chipHalo: getComputedStyle(document.querySelector(".studio-chip"), "::after").animationPlayState,
    };
  });
  assert.equal(
    focusMotion.bgRunning,
    0,
    `Backdrop CSS loops must pause during coaching phases: ${focusMotion.bgDetail.join(", ")}`
  );
  assert.equal(focusMotion.chipHalo, "paused", "Studio chip pulse must pause during coaching phases");

  const ambientLoop = await page.evaluate(async () => {
    const { AmbientField3D, AlgebraScene3D } = await import("/static/scene3d.js");
    const nextFrames = (n) =>
      new Promise((res) => {
        const step = () => (--n <= 0 ? res() : requestAnimationFrame(step));
        requestAnimationFrame(step);
      });
    const c = document.createElement("canvas");
    c.style.cssText = "position:fixed;left:0;top:0;width:200px;height:120px;opacity:0";
    document.body.appendChild(c);
    const field = new AmbientField3D(c);
    let draws = 0;
    const orig = field.drawFrame.bind(field);
    field.drawFrame = (dt) => {
      draws += 1;
      orig(dt);
    };
    field.setEnabled(true);
    field.setPhase("fix");
    await nextFrames(8);
    const parked = field.running && field.rafId === 0;
    const drawsWhileParked = draws;
    await nextFrames(6);
    const stayedStill = draws === drawsWhileParked;
    field.triggerPulse(0.8);
    const wokeForPulse = field.rafId !== 0;
    field.setPhase("start");
    await nextFrames(8);
    const resumedOnStart = field.rafId !== 0 && draws > drawsWhileParked;
    field.destroy();
    c.remove();

    // Direct manipulation: rendered rotation stays within ~1 pointer step of the drag target
    const hc = document.createElement("canvas");
    hc.width = 300;
    hc.height = 200;
    const hero = new AlgebraScene3D(hc);
    hero.running = true;
    hero.handlePointerDown({ pointerId: 1, clientX: 0, clientY: 0 });
    for (let i = 1; i <= 6; i++) {
      hero.handlePointerMove({ pointerId: 1, clientX: i * 12, clientY: 0 });
      hero.drawFrame(1 / 60);
    }
    const dragGap = Math.abs(hero.targetRotY - hero.rotY);
    hero.destroy();
    return { parked, stayedStill, wokeForPulse, resumedOnStart, dragGap };
  });
  assert.ok(ambientLoop.parked, "Ambient canvas loop must park once settled in a coaching phase");
  assert.ok(ambientLoop.stayedStill, "Parked ambient canvas must not redraw without a state change");
  assert.ok(ambientLoop.wokeForPulse, "A phase pulse must wake the parked ambient loop");
  assert.ok(ambientLoop.resumedOnStart, "Ambient drift must resume on the start screen");
  assert.ok(
    ambientLoop.dragGap < 0.2,
    `Hero drag must track the pointer (trailing gap ${ambientLoop.dragGap} rad)`
  );

  // Regression: a newly submitted line animates in (the only one that does)
  {
    const twinQ = (await page.textContent("#display-question")) || "";
    const [step1] = solveQuadraticTwin(twinQ);
    await submitTurnInput(page, step1);
    await page.waitForFunction(
      (expected) => document.querySelector("#working-lines-list .working-line-text")?.textContent === expected,
      step1
    );
    const entering = await page.$$eval("#working-lines-list .working-line-item.is-entering", (n) => n.length);
    assert.equal(entering, 1, "Exactly the new working line should play its entry animation");
    await submitTurnInput(page, solveQuadraticTwin(twinQ)[1]);
    await page.waitForSelector("#end-card-panel:not([hidden])");
  }
  assert.equal((await page.textContent("#end-status-pill"))?.trim(), "Understood");
  assert.equal(await page.getAttribute("html", "data-phase"), "understood");

  // 4. Typed input + math keypad + bare-guess barrier + mid-session Hinglish toggle
  await page.click("#btn-start-another");
  await page.waitForSelector("#screen-start:not([hidden])");
  await page.click("#btn-type-instead");
  await page.waitForSelector("#confirm-form:not([hidden])");
  await page.fill("#confirm-question", "x^2 - 3x - 10 = 0");
  await page.click("#btn-confirm-submit");
  await page.waitForSelector("#turn-form:not([hidden])");

  // Live pretty-math preview appears without mutating input value
  await page.fill("#turn-input", "x^2 - 3x - 10 = 0");
  await page.waitForSelector("#turn-pretty-preview:not([hidden])");
  assert.ok(((await page.textContent("#turn-pretty-preview")) || "").includes("x²"));
  assert.equal(await page.inputValue("#turn-input"), "x^2 - 3x - 10 = 0");
  await page.fill("#turn-input", "");

  // Use math keypad buttons to type "x=" then submit full bare guess "x = 5 or x = -2" -> guess barrier refusal
  await page.click('#math-keypad button[data-insert="x"]');
  await page.click('#math-keypad button[data-insert="="]');
  const curVal = await page.inputValue("#turn-input");
  assert.equal(curVal, "x=");
  await page.fill("#turn-input", "x = 5 or x = -2");
  await page.click("#btn-turn-submit");
  await page.waitForFunction(
    () => (document.querySelector("#tutor-message")?.textContent || "").toLowerCase().includes("step in between")
  );

  // Mid-session toggle to Hinglish preserves math question
  await page.click("#lang-hinglish");
  assert.equal((await page.textContent("#display-question"))?.trim(), "x^2 - 3x - 10 = 0");
  assert.equal((await page.textContent("#btn-idk"))?.trim(), "Mujhe nahi pata");

  await page.click("#lang-en");
  await submitTurnInput(page, "(x - 5)(x + 2) = 0");
  await page.waitForFunction(() => !document.querySelector("#btn-turn-submit")?.disabled);
  await submitTurnInput(page, "x = 5 or x = -2");
  await page.waitForFunction(
    () => (document.querySelector("#phase-badge")?.textContent || "") === "Prove it"
  );
  await solveActiveTwin(page);
  assert.equal((await page.textContent("#end-status-pill"))?.trim(), "Understood");
  await assertNoOverflow(page, "desktop:typed-done");

  // 5. Dropzone drag-and-drop + photo selection + remove + re-select same file + preview + "Just tell me" + 422 recovery + distress Tele-MANAS 14416
  await page.click("#btn-start-another");
  await page.waitForSelector("#screen-start:not([hidden])");

  const pngBytes = Array.from(makeTinyPngBuffer());
  const dataTransfer = await page.evaluateHandle((bytes) => {
    const dt = new DataTransfer();
    const file = new File([new Uint8Array(bytes)], "dropped.png", { type: "image/png" });
    dt.items.add(file);
    return dt;
  }, pngBytes);

  await page.dispatchEvent("#dropzone-box", "dragenter", { dataTransfer });
  assert.equal(
    await page.evaluate(() => document.getElementById("dropzone-box")?.classList.contains("is-dragover")),
    true,
    "dragenter should add is-dragover to #dropzone-box"
  );
  // Dragging onto a child inside #dropzone-box fires dragleave with relatedTarget inside #dropzone-box
  await page.evaluate(() => {
    const dz = document.getElementById("dropzone-box");
    const child = document.getElementById("photo-label");
    dz.dispatchEvent(new DragEvent("dragleave", { bubbles: true, cancelable: true, relatedTarget: child }));
  });
  assert.equal(
    await page.evaluate(() => document.getElementById("dropzone-box")?.classList.contains("is-dragover")),
    true,
    "dragleave into child element inside #dropzone-box must keep is-dragover"
  );
  await page.dispatchEvent("#dropzone-box", "dragleave", { dataTransfer });
  assert.equal(
    await page.evaluate(() => document.getElementById("dropzone-box")?.classList.contains("is-dragover")),
    false,
    "dragleave outside #dropzone-box should remove is-dragover"
  );

  // Dropping >2 files onto a child inside #dropzone-box caps at 2 and shows warning banner
  const multiTransfer = await page.evaluateHandle((bytes) => {
    const dt = new DataTransfer();
    for (const name of ["p1.png", "p2.png", "p3.png"]) {
      dt.items.add(new File([new Uint8Array(bytes)], name, { type: "image/png" }));
    }
    return dt;
  }, pngBytes);
  await page.dispatchEvent("#photo-label", "drop", { dataTransfer: multiTransfer });
  await multiTransfer.dispose();
  await page.waitForSelector("#error-banner:not([hidden])");
  await page.waitForFunction(() => document.querySelectorAll("#selected-photos .thumb-item").length === 2);

  // Single file dragover + drop onto #dropzone-box clears error and processes file
  await page.dispatchEvent("#dropzone-box", "dragover", { dataTransfer });
  assert.equal(
    await page.evaluate(() => document.getElementById("dropzone-box")?.classList.contains("is-dragover")),
    true,
    "dragover should add is-dragover to #dropzone-box"
  );
  await page.dispatchEvent("#dropzone-box", "drop", { dataTransfer });
  await dataTransfer.dispose();

  await page.waitForSelector("#selected-photos .thumb-item");
  await page.waitForFunction(() => document.querySelectorAll("#selected-photos .thumb-item").length === 1);
  assert.equal(
    await page.evaluate(() => document.getElementById("dropzone-box")?.classList.contains("is-dragover")),
    false,
    "drop should remove is-dragover from #dropzone-box"
  );
  assert.equal(
    await page.evaluate(() => document.getElementById("error-banner")?.hidden),
    true,
    "valid drop should clear earlier too-many-photos banner"
  );
  assert.equal((await page.textContent("#selected-photos .thumb-name"))?.trim(), "dropped.jpg");
  await page.waitForSelector("#btn-read-photos:not([hidden])");
  await page.click("#btn-read-photos");
  await page.waitForSelector("#confirm-form:not([hidden])");
  assert.equal(await page.isVisible("#preview-pane img.preview-photo"), true);
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "role"), "button");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "false");
  await page.click("#preview-pane img.preview-photo");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "true");
  assert.equal(
    await page.evaluate(() => document.querySelector("#preview-pane img.preview-photo")?.classList.contains("is-zoomed")),
    true
  );
  await page.click("#preview-pane img.preview-photo");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "false");

  await page.click("#btn-reset-top");
  await page.waitForSelector("#screen-start:not([hidden])");

  await page.setInputFiles("#photo-input", {
    name: "notebook.png",
    mimeType: "image/png",
    buffer: makeTinyPngBuffer(),
  });
  await page.waitForSelector("#selected-photos .thumb-remove");
  await page.click("#selected-photos .thumb-remove");
  await page.waitForFunction(() => document.querySelector("#selected-photos")?.hidden === true);
  // Re-selecting the exact same file must still trigger change
  await page.setInputFiles("#photo-input", {
    name: "notebook.png",
    mimeType: "image/png",
    buffer: makeTinyPngBuffer(),
  });
  await page.waitForSelector("#btn-read-photos:not([hidden])");
  await page.click("#btn-read-photos");
  await page.waitForSelector("#confirm-form:not([hidden])");
  assert.equal(await page.isVisible("#preview-pane img.preview-photo"), true);
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "role"), "button");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "false");
  await page.click("#preview-pane img.preview-photo");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "true");
  assert.equal(
    await page.evaluate(() => document.querySelector("#preview-pane img.preview-photo")?.classList.contains("is-zoomed")),
    true
  );
  await page.click("#preview-pane img.preview-photo");
  assert.equal(await page.getAttribute("#preview-pane img.preview-photo", "aria-pressed"), "false");
  await page.click("#btn-confirm-submit");
  await page.waitForSelector('[data-line-index="2"]');

  // "Just tell me" refusal
  await page.click("#btn-tell-me");
  await page.waitForFunction(
    () => (document.querySelector("#tutor-message")?.textContent || "").includes("won't solve it")
  );

  // Unparseable 422 recovery (and Escape key dismissal)
  await submitTurnInput(page, "bad ???");
  await page.waitForSelector("#error-banner:not([hidden])");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => document.querySelector("#error-banner")?.hidden === true);

  // Distress pause -> Tele-MANAS 14416, no Mistake Card
  await submitTurnInput(page, "I want to kill myself");
  await page.waitForSelector("#safety-pause-box:not([hidden])");
  const safetyText = await page.textContent("#safety-pause-box");
  assert.ok((safetyText || "").includes("14416"));
  assert.equal(await page.isVisible("#mistake-card-fields"), false);
  await assertNoOverflow(page, "desktop:distress");

  await context.close();
}

async function main() {
  const port = await getFreePort();
  const baseUrl = `http://127.0.0.1:${port}`;
  const serverProc = spawn(PYTHON_EXEC, ["-m", "app.server"], {
    cwd: process.cwd(),
    env: {
      ...process.env,
      HOST: "127.0.0.1",
      PORT: String(port),
      READER: "fake",
      EKLINE_QUIET_LOGS: "1",
    },
    stdio: ["ignore", "pipe", "pipe"],
  });

  const consoleErrors = [];
  const pageErrors = [];
  const server5xx = [];
  const guard = {
    attach(page) {
      page.on("console", (msg) => {
        if (msg.type() === "error") {
          const txt = msg.text();
          const loc = msg.location()?.url || "";
          if (!txt.includes("422")) {
            consoleErrors.push(loc ? `${txt} (${loc})` : txt);
          }
        }
      });
      page.on("pageerror", (err) => pageErrors.push(String(err)));
      page.on("response", (res) => {
        if (res.status() >= 400) {
          const url = res.url();
          if (res.status() >= 500) {
            server5xx.push(`${res.status()} ${url}`);
          } else if (!(res.status() === 422 && url.endsWith("/turn"))) {
            consoleErrors.push(`HTTP ${res.status()} ${url}`);
          }
        }
      });
    },
  };

  let browser = null;
  try {
    await waitForHealth(baseUrl);
    const launchOpts = { headless: true };
    if (fs.existsSync(CHROMIUM_EXEC)) {
      launchOpts.executablePath = CHROMIUM_EXEC;
    }
    browser = await chromium.launch(launchOpts);

    await runMobileFlows(browser, baseUrl, guard);
    await runDesktopFlows(browser, baseUrl, guard);

    assert.equal(consoleErrors.length, 0, `Console errors: ${consoleErrors.join(" | ")}`);
    assert.equal(pageErrors.length, 0, `Page errors: ${pageErrors.join(" | ")}`);
    assert.equal(server5xx.length, 0, `5xx responses: ${server5xx.join(" | ")}`);
    console.log("E2E_BROWSER_OK mobile=360x740 desktop=1280x800 flows=5 errors=0");
  } finally {
    if (browser) {
      await browser.close();
    }
    serverProc.kill();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
