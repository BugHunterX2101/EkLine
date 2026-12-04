/* Ek Line — Custom 3D Mathematical Projection Engine & Interactive Depth Effects
 * Zero external dependencies, strict CSP-safe, reduced-motion aware, GPU-polite.
 */

const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";

// One live MediaQueryList, created lazily. `.matches` tracks OS changes automatically,
// so per-frame checks no longer allocate and evaluate a fresh query each call.
let reducedMotionMql = null;

export function prefersReducedMotion() {
  if (reducedMotionMql === null) {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    reducedMotionMql = window.matchMedia(REDUCED_MOTION_QUERY);
  }
  return reducedMotionMql.matches;
}

// Ambient backdrop is slow-moving decoration: cap its redraws so it stops competing
// with input handling and glass-panel compositing. Short-lived pulses still get full rate.
const AMBIENT_FRAME_INTERVAL_MS = 1000 / 30;

function readThemePalette() {
  const styles = getComputedStyle(document.documentElement);
  const pick = (name, fallback) => {
    const val = styles.getPropertyValue(name).trim();
    return val || fallback;
  };
  return {
    bg: pick("--background", "#F5F2EB"),
    fg: pick("--foreground", "#171614"),
    primary: pick("--primary", "#1B4D3E"),
    primarySoft: pick("--primary-soft", "rgba(27, 77, 62, 0.16)"),
    accent: pick("--accent-ink", "#B84A27"),
    warning: pick("--warning", "#B45309"),
    success: pick("--success", "#166534"),
    border: pick("--border", "#DAD3C4"),
    muted: pick("--muted-foreground", "#5A554B"),
    isDark: document.documentElement.dataset.theme === "chalkboard",
  };
}

function hexToRgb(color) {
  const c = color.trim();
  if (c.startsWith("#")) {
    const hex = c.slice(1);
    const full =
      hex.length === 3
        ? hex
            .split("")
            .map((ch) => ch + ch)
            .join("")
        : hex;
    if (full.length === 6) {
      const n = parseInt(full, 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
    }
  }
  const m = c.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/i);
  if (m) {
    return [Number(m[1]), Number(m[2]), Number(m[3])];
  }
  return [27, 77, 62];
}

function drawRoundedRect(ctx, x, y, w, h, r) {
  const radius = Math.min(r, w * 0.5, h * 0.5);
  ctx.beginPath();
  if (typeof ctx.roundRect === "function") {
    ctx.roundRect(x, y, w, h, radius);
    return;
  }
  ctx.moveTo(x + radius, y);
  ctx.arcTo(x + w, y, x + w, y + h, radius);
  ctx.arcTo(x + w, y + h, x, y + h, radius);
  ctx.arcTo(x, y + h, x, y, radius);
  ctx.arcTo(x, y, x + w, y, radius);
  ctx.closePath();
}

function shadeRgb(rgb, factor, alpha = 1) {
  const r = Math.max(0, Math.min(255, Math.round(rgb[0] * factor)));
  const g = Math.max(0, Math.min(255, Math.round(rgb[1] * factor)));
  const b = Math.max(0, Math.min(255, Math.round(rgb[2] * factor)));
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function rotatePoint(p, rx, ry, rz = 0) {
  let { x, y, z } = p;
  const cx = Math.cos(rx);
  const sx = Math.sin(rx);
  const y1 = y * cx - z * sx;
  const z1 = y * sx + z * cx;
  y = y1;
  z = z1;

  const cy = Math.cos(ry);
  const sy = Math.sin(ry);
  const x2 = x * cy + z * sy;
  const z2 = -x * sy + z * cy;
  x = x2;
  z = z2;

  if (rz !== 0) {
    const cz = Math.cos(rz);
    const sz = Math.sin(rz);
    const x3 = x * cz - y * sz;
    const y3 = x * sz + y * cz;
    x = x3;
    y = y3;
  }

  return { x, y, z };
}

function projectPoint(p, width, height, fov = 440, cameraDist = 5.4) {
  const zOffset = cameraDist - p.z;
  const safeZ = Math.max(0.6, zOffset);
  const scale = fov / safeZ;
  return {
    x: width * 0.5 + p.x * scale,
    y: height * 0.54 - p.y * scale,
    z: p.z,
    scale,
  };
}

function createBoxFaces(cx, cy, cz, sx, sy, sz, baseRgb, alpha = 0.92, dashed = false) {
  const hx = sx * 0.5;
  const hy = sy * 0.5;
  const hz = sz * 0.5;
  const v = [
    { x: cx - hx, y: cy - hy, z: cz - hz }, // 0: -x, -y, -z
    { x: cx + hx, y: cy - hy, z: cz - hz }, // 1: +x, -y, -z
    { x: cx + hx, y: cy + hy, z: cz - hz }, // 2: +x, +y, -z
    { x: cx - hx, y: cy + hy, z: cz - hz }, // 3: -x, +y, -z
    { x: cx - hx, y: cy - hy, z: cz + hz }, // 4: -x, -y, +z
    { x: cx + hx, y: cy - hy, z: cz + hz }, // 5: +x, -y, +z
    { x: cx + hx, y: cy + hy, z: cz + hz }, // 6: +x, +y, +z
    { x: cx - hx, y: cy + hy, z: cz + hz }, // 7: -x, +y, +z
  ];

  // Consistent outward CCW winding in right-handed space (x right, y up, z toward viewer)
  const quads = [
    { idx: [4, 5, 6, 7], shade: 1.06 }, // front +z
    { idx: [1, 0, 3, 2], shade: 0.72 }, // back -z
    { idx: [7, 6, 2, 3], shade: 1.18 }, // top +y
    { idx: [0, 1, 5, 4], shade: 0.62 }, // bottom -y
    { idx: [5, 1, 2, 6], shade: 0.92 }, // right +x
    { idx: [0, 4, 7, 3], shade: 0.80 }, // left -x
  ];

  return quads.map((q) => ({
    pts: q.idx.map((i) => v[i]),
    rgb: baseRgb,
    shade: q.shade,
    alpha,
    dashed,
  }));
}

function isFrontFacing(rPts, cameraDist = 5.4) {
  const a = rPts[0];
  const b = rPts[1];
  const c = rPts[2];
  const ux = b.x - a.x;
  const uy = b.y - a.y;
  const uz = b.z - a.z;
  const vx = c.x - a.x;
  const vy = c.y - a.y;
  const vz = c.z - a.z;
  // Outward normal n = u x v
  const nx = uy * vz - uz * vy;
  const ny = uz * vx - ux * vz;
  const nz = ux * vy - uy * vx;
  // Vector from face center toward camera (0, 0, cameraDist)
  const cx = (rPts[0].x + rPts[2].x) * 0.5;
  const cy = (rPts[0].y + rPts[2].y) * 0.5;
  const cz = (rPts[0].z + rPts[2].z) * 0.5;
  const toCamX = -cx;
  const toCamY = -cy;
  const toCamZ = cameraDist - cz;
  return nx * toCamX + ny * toCamY + nz * toCamZ > 0;
}

function detectSingleVariable(eqText) {
  const cleaned = String(eqText || "")
    .replace(/sqrt/gi, "")
    .replace(/\bor\b/gi, "")
    .replace(/\s+/g, "");
  const vars = cleaned.match(/[a-zA-Z]/g);
  if (!vars) return "x";
  for (const ch of vars) {
    if (/[a-zA-Z]/.test(ch)) return ch.toLowerCase();
  }
  return "x";
}

function tokenizePoly(src, varName = "x") {
  const targetVar = String(varName || "x").toLowerCase();
  const tokens = [];
  let i = 0;
  while (i < src.length) {
    const ch = src[i];
    if (ch === "+" || ch === "-" || ch === "*" || ch === "/" || ch === "^" || ch === "(" || ch === ")") {
      tokens.push({ type: ch, val: ch });
      i += 1;
      continue;
    }
    if (src.startsWith("sqrt", i)) {
      tokens.push({ type: "sqrt", val: "sqrt" });
      i += 4;
      continue;
    }
    if (ch === targetVar) {
      tokens.push({ type: "var", val: "x" });
      i += 1;
      continue;
    }
    if ((ch >= "0" && ch <= "9") || ch === ".") {
      let j = i;
      let dots = 0;
      while (j < src.length && ((src[j] >= "0" && src[j] <= "9") || src[j] === ".")) {
        if (src[j] === ".") dots += 1;
        if (dots > 1) return null;
        j += 1;
      }
      const numStr = src.slice(i, j);
      if (numStr === ".") return null;
      const num = Number(numStr);
      if (!Number.isFinite(num)) return null;
      tokens.push({ type: "num", val: num });
      i = j;
      continue;
    }
    return null;
  }
  return tokens;
}

function addPoly(p, q, sign = 1) {
  return { a: p.a + sign * q.a, b: p.b + sign * q.b, c: p.c + sign * q.c };
}

function mulPoly(p, q) {
  if (
    (Math.abs(p.a) > 1e-9 && (Math.abs(q.a) > 1e-9 || Math.abs(q.b) > 1e-9)) ||
    (Math.abs(q.a) > 1e-9 && Math.abs(p.b) > 1e-9)
  ) {
    return null; // Degree > 2
  }
  return {
    a: p.a * q.c + p.b * q.b + p.c * q.a,
    b: p.b * q.c + p.c * q.b,
    c: p.c * q.c,
  };
}

function parseSinglePolynomial(sideStr, varName = "x") {
  let s = String(sideStr || "")
    .replace(/[\u2212\u2013\u2014]/g, "-")
    .replace(/²/g, "^2")
    .replace(/³/g, "^3")
    .replace(/⁴/g, "^4")
    .replace(/√/g, "sqrt")
    .replace(/[\u00b7×]/g, "*")
    .replace(/\s+/g, "")
    .toLowerCase();
  if (!s) return null;

  const tokens = tokenizePoly(s, varName);
  if (!tokens || tokens.length === 0) return null;

  let pos = 0;
  let depth = 0;
  const peek = () => tokens[pos] || null;
  const consume = () => tokens[pos++];

  const parseExpr = () => {
    let left = parseTerm();
    if (!left) return null;
    while (peek() && (peek().type === "+" || peek().type === "-")) {
      const op = consume().type;
      const right = parseTerm();
      if (!right) return null;
      left = addPoly(left, right, op === "-" ? -1 : 1);
    }
    return left;
  };

  const canStartImplicitMul = (tok) =>
    tok && (tok.type === "(" || tok.type === "var" || tok.type === "sqrt" || tok.type === "num");

  const parseTerm = () => {
    let left = parseUnary();
    if (!left) return null;
    while (peek()) {
      const tok = peek();
      if (tok.type === "*" || tok.type === "/") {
        const op = consume().type;
        const right = parseUnary();
        if (!right) return null;
        if (op === "*") {
          left = mulPoly(left, right);
          if (!left) return null;
        } else {
          if (Math.abs(right.a) > 1e-9 || Math.abs(right.b) > 1e-9 || Math.abs(right.c) < 1e-9) {
            return null;
          }
          left = { a: left.a / right.c, b: left.b / right.c, c: left.c / right.c };
        }
      } else if (canStartImplicitMul(tok)) {
        const right = parseUnary();
        if (!right) return null;
        left = mulPoly(left, right);
        if (!left) return null;
      } else {
        break;
      }
    }
    return left;
  };

  const parseUnary = () => {
    if (peek() && (peek().type === "+" || peek().type === "-")) {
      const op = consume().type;
      const inner = parseUnary();
      if (!inner) return null;
      return op === "-" ? { a: -inner.a, b: -inner.b, c: -inner.c } : inner;
    }
    return parsePower();
  };

  const parsePower = () => {
    let base = parsePrimary();
    if (!base) return null;
    if (peek() && peek().type === "^") {
      consume();
      let sign = 1;
      if (peek() && (peek().type === "+" || peek().type === "-")) {
        sign = consume().type === "-" ? -1 : 1;
      }
      const expTok = peek();
      if (!expTok || expTok.type !== "num") return null;
      consume();
      const exp = sign * expTok.val;
      if (!Number.isInteger(exp) || exp < 0 || exp > 6) return null;
      const isConst = Math.abs(base.a) < 1e-9 && Math.abs(base.b) < 1e-9;
      if (isConst) {
        return { a: 0, b: 0, c: Math.pow(base.c, exp) };
      }
      if (exp === 0) return { a: 0, b: 0, c: 1 };
      if (exp === 1) return base;
      if (exp === 2) return mulPoly(base, base);
      return null; // Degree > 2
    }
    return base;
  };

  const parsePrimary = () => {
    const tok = peek();
    if (!tok) return null;
    if (tok.type === "num") {
      consume();
      return { a: 0, b: 0, c: tok.val };
    }
    if (tok.type === "var") {
      consume();
      return { a: 0, b: 1, c: 0 };
    }
    if (tok.type === "sqrt") {
      consume();
      if (!peek() || peek().type !== "(") return null;
      consume();
      depth += 1;
      if (depth > 24) return null;
      const inner = parseExpr();
      depth -= 1;
      if (!inner || !peek() || peek().type !== ")") return null;
      consume();
      if (Math.abs(inner.a) > 1e-9 || Math.abs(inner.b) > 1e-9 || inner.c < 0) return null;
      return { a: 0, b: 0, c: Math.sqrt(inner.c) };
    }
    if (tok.type === "(") {
      consume();
      depth += 1;
      if (depth > 24) return null;
      const inner = parseExpr();
      depth -= 1;
      if (!inner || !peek() || peek().type !== ")") return null;
      consume();
      return inner;
    }
    return null;
  };

  const result = parseExpr();
  if (!result || pos !== tokens.length) return null;
  return result;
}

export function parseEquationMeta(eqText) {
  const fallback = {
    valid: false,
    unsupported: false,
    variable: "x",
    degree: 2,
    a: 1,
    b: -3,
    c: -10,
    disc: 49,
    roots: [-2, 5],
    vertexX: 1.5,
    vertexY: -12.25,
    chips: ["r₁=−2", "r₂=5", "Δ=49"],
    safeChips: ["deg 2", "Δ=49", "2 real roots"],
    isComplex: false,
  };
  const raw = String(eqText || "").trim();
  if (!raw) return fallback;
  const v = detectSingleVariable(raw);
  const parts = raw.split("=");
  if (parts.length !== 2) return fallback;
  const lhs = parseSinglePolynomial(parts[0], v);
  const rhs = parseSinglePolynomial(parts[1], v);
  if (!lhs || !rhs) return fallback;

  const a = lhs.a - rhs.a;
  const b = lhs.b - rhs.b;
  const c = lhs.c - rhs.c;
  if (Math.abs(a) < 1e-6 && Math.abs(b) < 1e-6) return fallback;

  const fmtNum = (n) => {
    const clean = Math.abs(n) < 1e-6 ? 0 : n;
    const rounded = Math.round(clean * 100) / 100;
    return rounded < 0 ? `−${Math.abs(rounded)}` : String(rounded);
  };

  if (Math.abs(a) < 1e-6) {
    const root = -c / b;
    return {
      valid: true,
      unsupported: false,
      variable: v,
      degree: 1,
      a: 0,
      b,
      c,
      disc: 0,
      roots: [root],
      vertexX: root,
      vertexY: 0,
      chips: [`${v}=${fmtNum(root)}`, "Linear", "deg 1"],
      safeChips: ["Linear", `slope=${fmtNum(b)}`, "deg 1"],
      isComplex: false,
    };
  }

  const disc = b * b - 4 * a * c;
  const vertexX = -b / (2 * a);
  const vertexY = a * vertexX * vertexX + b * vertexX + c;
  if (Math.abs(disc) < 1e-6) {
    const r = -b / (2 * a);
    return {
      valid: true,
      unsupported: false,
      variable: v,
      degree: 2,
      a,
      b,
      c,
      disc: 0,
      roots: [r],
      vertexX,
      vertexY: 0,
      chips: [`r=${fmtNum(r)} (×2)`, "Δ=0"],
      safeChips: ["deg 2", "Δ=0", "1 double root"],
      isComplex: false,
    };
  }
  if (disc > 0) {
    const sq = Math.sqrt(disc);
    const r1 = (-b - sq) / (2 * a);
    const r2 = (-b + sq) / (2 * a);
    const roots = [r1, r2].sort((x, y) => x - y);
    return {
      valid: true,
      unsupported: false,
      variable: v,
      degree: 2,
      a,
      b,
      c,
      disc,
      roots,
      vertexX,
      vertexY,
      chips: [`r₁=${fmtNum(roots[0])}`, `r₂=${fmtNum(roots[1])}`, `Δ=${fmtNum(disc)}`],
      safeChips: ["deg 2", `Δ=${fmtNum(disc)}`, "2 real roots"],
      isComplex: false,
    };
  }

  return {
    valid: true,
    unsupported: false,
    variable: v,
    degree: 2,
    a,
    b,
    c,
    disc,
    roots: [],
    vertexX,
    vertexY,
    chips: [`vx=${fmtNum(vertexX)}`, `Δ=${fmtNum(disc)}`, "ℂ roots"],
    safeChips: ["deg 2", `Δ=${fmtNum(disc)}`, "ℂ roots"],
    isComplex: true,
  };
}

const MODE_EQUATIONS = {
  aarav: "x^2 - 3x - 10 = 0",
  meena: "(x + 3)^2 = 25",
  correct: "x^2 - 5x + 6 = 0",
};

/**
 * Interactive 3D Algebra Sculpture for the Hero & Session Stages:
 * Unified depth-sorted renderer for 3D coordinate lattice, extruded algebraic prisms,
 * live-parsed parabolic/linear curve ribbon, vertex & root nodes, click ripples, and orbital math satellites.
 */
export class AlgebraScene3D {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas ? canvas.getContext("2d") : null;
    this.rafId = 0;
    this.running = false;
    this.enabled = true;
    this.autoSpin = true;
    this.revealRoots = true;
    this.zoom = 1.0;
    this.targetZoom = 1.0;
    this.equationMode = "aarav"; // aarav | meena | correct | custom
    this.customEquation = MODE_EQUATIONS.aarav;
    this.eqMeta = parseEquationMeta(MODE_EQUATIONS.aarav);
    this.animMeta = {
      a: this.eqMeta.a,
      b: this.eqMeta.b,
      c: this.eqMeta.c,
      vertexX: this.eqMeta.vertexX,
      vertexY: this.eqMeta.vertexY,
    };
    this.ripples = [];
    this.pointerLocal = null;
    this.hotspots = [];
    this.rotX = 0.44;
    this.rotY = -0.58;
    this.targetRotX = 0.44;
    this.targetRotY = -0.58;
    this.hoverOffsetX = 0;
    this.hoverOffsetY = 0;
    this.velX = 0;
    this.velY = 0;
    this.dragging = false;
    this.dragDist = 0;
    this.activePointerId = null;
    this.lastPointer = { x: 0, y: 0 };
    this.lastMoveTime = 0;
    this.lastRippleEmitTime = 0;
    this.time = 0;
    this.width = 400;
    this.height = 340;
    this.dpr = 1;
    this.palette = readThemePalette();
    this.rgbs = this._buildRgbs(this.palette);
    this._cursor = "";

    this._onResize = () => this.resize();
    this._onPointerDown = (e) => this.handlePointerDown(e);
    this._onPointerMove = (e) => this.handlePointerMove(e);
    this._onPointerUp = (e) => this.handlePointerUp(e);
    this._onPointerLeave = () => {
      this.pointerLocal = null;
      this.hoverOffsetX = 0;
      this.hoverOffsetY = 0;
      this._setCursor("");
    };
    this._onWheel = (e) => this.handleWheel(e);
    this._onDblClick = () => this.resetView();
    this._onVisibility = () => {
      if (document.hidden) {
        this.pause();
      } else if (this.enabled) {
        this.start();
      }
    };

    if (this.canvas && this.ctx) {
      this.bindEvents();
      this.resize();
      this.drawFrame(0);
    }
  }

  _buildRgbs(p) {
    return {
      primary: hexToRgb(p.primary),
      accent: hexToRgb(p.accent),
      warning: hexToRgb(p.warning),
      success: hexToRgb(p.success),
      fg: hexToRgb(p.fg),
    };
  }

  // Writing style.cursor every frame invalidates style; only touch it on change.
  _setCursor(value) {
    if (!this.canvas || this._cursor === value) return;
    this._cursor = value;
    this.canvas.style.cursor = value;
  }

  bindEvents() {
    window.addEventListener("resize", this._onResize, { passive: true });
    document.addEventListener("visibilitychange", this._onVisibility);
    this.canvas.addEventListener("pointerdown", this._onPointerDown);
    this.canvas.addEventListener("pointerleave", this._onPointerLeave);
    this.canvas.addEventListener("wheel", this._onWheel, { passive: false });
    this.canvas.addEventListener("dblclick", this._onDblClick);
    window.addEventListener("pointermove", this._onPointerMove, { passive: true });
    window.addEventListener("pointerup", this._onPointerUp, { passive: true });
    window.addEventListener("pointercancel", this._onPointerUp, { passive: true });
  }

  destroy() {
    this.pause();
    window.removeEventListener("resize", this._onResize);
    document.removeEventListener("visibilitychange", this._onVisibility);
    if (this.canvas) {
      this.canvas.removeEventListener("pointerdown", this._onPointerDown);
      this.canvas.removeEventListener("pointerleave", this._onPointerLeave);
      this.canvas.removeEventListener("wheel", this._onWheel);
      this.canvas.removeEventListener("dblclick", this._onDblClick);
    }
    window.removeEventListener("pointermove", this._onPointerMove);
    window.removeEventListener("pointerup", this._onPointerUp);
    window.removeEventListener("pointercancel", this._onPointerUp);
  }

  handleWheel(e) {
    if (!this.canvas) return;
    e.preventDefault();
    const delta = e.deltaY > 0 ? -0.08 : 0.08;
    this.targetZoom = Math.max(0.7, Math.min(1.55, this.targetZoom + delta));
    if (!this.running) {
      this.zoom = this.targetZoom;
      this.drawFrame(0);
    }
  }

  emitRipple(clientX = null, clientY = null) {
    if (!this.canvas || !this.enabled || prefersReducedMotion() || !this.running) return;
    let rx = this.width * 0.5;
    let ry = this.height * 0.5;
    if (clientX !== null && clientY !== null) {
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width > 0 && rect.height > 0) {
        rx = clientX - rect.left;
        ry = clientY - rect.top;
      }
    }
    this.lastRippleEmitTime = performance.now();
    this.ripples.push({ x: rx, y: ry, life: 0, maxLife: 0.85 });
    if (this.ripples.length > 5) {
      this.ripples.shift();
    }
  }

  handlePointerDown(e) {
    this.dragging = true;
    this.dragDist = 0;
    this.activePointerId = e.pointerId;
    this.lastPointer = { x: e.clientX, y: e.clientY };
    this.lastMoveTime = performance.now();
    this.velX = 0;
    this.velY = 0;
    this.canvas.classList.add("is-dragging");
    if (typeof this.canvas.setPointerCapture === "function") {
      try {
        this.canvas.setPointerCapture(e.pointerId);
      } catch {
        // Ignore synthetic pointer events without active pointerId
      }
    }
  }

  handlePointerMove(e) {
    if (!this.canvas) return;
    if (this.dragging && (this.activePointerId === null || e.pointerId === this.activePointerId)) {
      const now = performance.now();
      const moveDt = Math.max(0.004, Math.min(0.06, (now - (this.lastMoveTime || now)) / 1000));
      this.lastMoveTime = now;
      const dx = e.clientX - this.lastPointer.x;
      const dy = e.clientY - this.lastPointer.y;
      this.dragDist += Math.hypot(dx, dy);
      this.lastPointer = { x: e.clientX, y: e.clientY };
      this.targetRotY += dx * 0.011;
      this.targetRotX = Math.max(-0.95, Math.min(1.12, this.targetRotX + dy * 0.008));
      const instVelY = Math.max(-3.0, Math.min(3.0, (dx * 0.0022) / moveDt));
      const instVelX = Math.max(-2.0, Math.min(2.0, (dy * 0.0014) / moveDt));
      this.velY = this.velY * 0.35 + instVelY * 0.65;
      this.velX = this.velX * 0.35 + instVelX * 0.65;
      if (!this.running) {
        this.rotX = this.targetRotX;
        this.rotY = this.targetRotY;
        this.drawFrame(0);
      }
      return;
    }

    // Hover parallax/hotspots only render while animating; skip the layout read otherwise
    // (this listener is on window, so it fires for every move anywhere on the page).
    if (!this.running || !this.enabled || prefersReducedMotion() || e.pointerType === "touch") return;
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0) {
      const lx = e.clientX - rect.left;
      const ly = e.clientY - rect.top;
      const nx = lx / rect.width - 0.5;
      const ny = ly / rect.height - 0.5;
      if (lx >= 0 && lx <= rect.width && ly >= 0 && ly <= rect.height) {
        this.pointerLocal = { x: lx, y: ly };
      } else {
        this.pointerLocal = null;
      }
      if (Math.abs(nx) <= 0.65 && Math.abs(ny) <= 0.65) {
        this.hoverOffsetX = ny * 0.14;
        this.hoverOffsetY = nx * 0.14;
      } else {
        this.hoverOffsetX = 0;
        this.hoverOffsetY = 0;
      }
    }
  }

  handlePointerUp(e) {
    if (!this.dragging) return;
    if (this.activePointerId !== null && e && typeof e.pointerId === "number" && e.pointerId !== this.activePointerId) {
      return;
    }
    if (typeof this.canvas.releasePointerCapture === "function" && this.activePointerId !== null) {
      try {
        if (this.canvas.hasPointerCapture?.(this.activePointerId)) {
          this.canvas.releasePointerCapture(this.activePointerId);
        }
      } catch {
        // Ignore
      }
    }
    const wasTap = this.dragDist < 6;
    // Held still before releasing: no fling from stale velocity of an earlier flick.
    if (performance.now() - this.lastMoveTime > 80) {
      this.velX = 0;
      this.velY = 0;
    }
    this.dragging = false;
    this.activePointerId = null;
    this.canvas.classList.remove("is-dragging");
    if (wasTap && e) {
      this.emitRipple(e.clientX, e.clientY);
      if (this.running && this.enabled && !prefersReducedMotion()) {
        this.velY = Math.max(-2.2, Math.min(2.2, this.velY + 1.1));
      } else {
        this.drawFrame(0);
      }
    }
  }

  setMode(mode) {
    if (mode === "aarav" || mode === "meena" || mode === "correct") {
      this.setEquation(MODE_EQUATIONS[mode], mode);
    }
  }

  setEquation(eqText, mode = "custom") {
    const nextEq = String(eqText || "").trim();
    const eqChanged = nextEq !== this.customEquation || mode !== this.equationMode;
    this.equationMode = mode;
    this.customEquation = nextEq;
    const parsed = parseEquationMeta(this.customEquation || MODE_EQUATIONS.aarav);
    this.eqMeta = parsed;
    if (eqChanged && this.running && this.enabled && !prefersReducedMotion()) {
      this.velY = Math.max(-1.6, Math.min(1.35, Math.max(this.velY, 0.9)));
      if ((parsed.valid || mode !== "custom") && performance.now() - this.lastRippleEmitTime >= 250) {
        this.emitRipple();
      }
    }
    if (!this.running || prefersReducedMotion()) {
      this.velX = 0;
      this.velY = 0;
      this.animMeta = {
        a: parsed.a,
        b: parsed.b,
        c: parsed.c,
        vertexX: parsed.vertexX,
        vertexY: parsed.vertexY,
      };
      this.drawFrame(0);
    }
    return parsed;
  }

  setUnsupported(eqText = "") {
    this.equationMode = "unsupported";
    this.customEquation = String(eqText || "").trim();
    this.eqMeta = {
      valid: false,
      unsupported: true,
      variable: detectSingleVariable(this.customEquation),
      degree: 3,
      a: 1,
      b: 0,
      c: 0,
      disc: 0,
      roots: [],
      vertexX: 0,
      vertexY: 0,
      chips: ["3D: deg 1–2"],
      safeChips: ["3D: deg 1–2"],
      isComplex: false,
    };
    this.hotspots = [];
    if (!this.running || prefersReducedMotion()) {
      this.drawFrame(0);
    }
  }

  setAutoSpin(spin) {
    this.autoSpin = Boolean(spin);
  }

  setRevealRoots(reveal) {
    this.revealRoots = Boolean(reveal);
    if (!this.running) {
      this.drawFrame(0);
    }
  }

  resetView() {
    this.targetRotX = 0.44;
    this.targetRotY = -0.58;
    this.targetZoom = 1.0;
    this.velX = 0;
    this.velY = this.running && this.enabled && !prefersReducedMotion() ? 1.1 : 0;
    this.emitRipple();
    if (!this.running) {
      this.rotX = this.targetRotX;
      this.rotY = this.targetRotY;
      this.zoom = this.targetZoom;
      this.drawFrame(0);
    }
  }

  zoomBy(delta) {
    this.targetZoom = Math.max(0.7, Math.min(1.55, this.targetZoom + delta));
    if (!this.running) {
      this.zoom = this.targetZoom;
      this.drawFrame(0);
    }
  }

  refreshTheme() {
    this.palette = readThemePalette();
    this.rgbs = this._buildRgbs(this.palette);
    if (!this.running) {
      this.drawFrame(0);
    }
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
    if (!this.enabled || prefersReducedMotion()) {
      this.hoverOffsetX = 0;
      this.hoverOffsetY = 0;
      this.pause();
      this.drawFrame(0);
    } else {
      this.start();
    }
  }

  resize() {
    if (!this.canvas) return;
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.width = rect.width;
    this.height = rect.height;
    this.canvas.width = Math.round(rect.width * this.dpr);
    this.canvas.height = Math.round(rect.height * this.dpr);
    if (!this.running) {
      this.drawFrame(0);
    }
  }

  start() {
    if (this.running || !this.ctx || !this.enabled || prefersReducedMotion()) {
      return;
    }
    this.running = true;
    let last = performance.now();
    const tick = (now) => {
      if (!this.running) return;
      const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
      last = now;
      this.drawFrame(dt);
      this.rafId = requestAnimationFrame(tick);
    };
    this.rafId = requestAnimationFrame(tick);
  }

  pause() {
    this.running = false;
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = 0;
    }
  }

  drawFrame(dt) {
    const ctx = this.ctx;
    if (!ctx) return;
    const safeDt = Math.max(0, dt);
    this.time += safeDt;

    if (safeDt > 0 && !this.dragging && this.enabled && !prefersReducedMotion()) {
      const spinSpeed = this.autoSpin ? 0.26 : 0;
      this.targetRotY += safeDt * (spinSpeed + this.velY);
      this.targetRotX = Math.max(-0.95, Math.min(1.12, this.targetRotX + safeDt * this.velX));
      const decay = Math.exp(-5.0 * safeDt);
      this.velX *= decay;
      this.velY *= decay;
      if (Math.abs(this.velX) < 1e-4) this.velX = 0;
      if (Math.abs(this.velY) < 1e-4) this.velY = 0;
    }

    // Direct manipulation must track the finger/cursor (~25ms time constant); the gentler
    // 8/s easing (~125ms trail) is kept for auto-spin, flings, hover tilt and resets.
    const lerpRate = safeDt > 0 ? 1 - Math.exp(-8 * safeDt) : 1;
    const rotLerp = this.dragging && safeDt > 0 ? 1 - Math.exp(-40 * safeDt) : lerpRate;
    const effTargetX = Math.max(-0.95, Math.min(1.12, this.targetRotX + this.hoverOffsetX));
    const effTargetY = this.targetRotY + this.hoverOffsetY;
    this.rotX += (effTargetX - this.rotX) * rotLerp;
    this.rotY += (effTargetY - this.rotY) * rotLerp;
    this.zoom += (this.targetZoom - this.zoom) * lerpRate;

    // Smoothly morph equation coefficients
    const meta = this.eqMeta || parseEquationMeta(MODE_EQUATIONS.aarav);
    const morphRate = safeDt > 0 && this.enabled && !prefersReducedMotion() ? 1 - Math.exp(-6.5 * safeDt) : 1;
    this.animMeta.a += (meta.a - this.animMeta.a) * morphRate;
    this.animMeta.b += (meta.b - this.animMeta.b) * morphRate;
    this.animMeta.c += (meta.c - this.animMeta.c) * morphRate;
    this.animMeta.vertexX += (meta.vertexX - this.animMeta.vertexX) * morphRate;
    this.animMeta.vertexY += (meta.vertexY - this.animMeta.vertexY) * morphRate;

    // Advance click ripples
    if (safeDt > 0) {
      for (let i = this.ripples.length - 1; i >= 0; i--) {
        this.ripples[i].life += safeDt;
        if (this.ripples[i].life >= this.ripples[i].maxLife) {
          this.ripples.splice(i, 1);
        }
      }
    } else if (!this.running) {
      this.ripples.length = 0;
    }

    const w = this.width;
    const h = this.height;
    const fov = Math.min(w, h) * 1.15 * this.zoom;
    const cameraDist = 5.4;
    const p = this.palette;

    ctx.save();
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const {
      primary: primaryRgb,
      accent: accentRgb,
      warning: warningRgb,
      success: successRgb,
      fg: fgRgb,
    } = this.rgbs;

    // Subtle radial ambient depth glow
    const grad = ctx.createRadialGradient(w * 0.5, h * 0.48, 10, w * 0.5, h * 0.5, w * 0.56);
    grad.addColorStop(0, shadeRgb(primaryRgb, 1.0, p.isDark ? 0.18 : 0.10));
    grad.addColorStop(0.65, shadeRgb(warningRgb, 1.0, p.isDark ? 0.06 : 0.04));
    grad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    // 1. 3D Isometric Floor Coordinate Grid
    ctx.lineWidth = 1;
    const gridExtent = 1.65;
    const gridSteps = 6;
    const gridY = -0.82;
    for (let i = -gridSteps; i <= gridSteps; i += 2) {
      const t = (i / gridSteps) * gridExtent;
      const a1 = projectPoint(rotatePoint({ x: t, y: gridY, z: -gridExtent }, this.rotX, this.rotY), w, h, fov, cameraDist);
      const a2 = projectPoint(rotatePoint({ x: t, y: gridY, z: gridExtent }, this.rotX, this.rotY), w, h, fov, cameraDist);
      const b1 = projectPoint(rotatePoint({ x: -gridExtent, y: gridY, z: t }, this.rotX, this.rotY), w, h, fov, cameraDist);
      const b2 = projectPoint(rotatePoint({ x: gridExtent, y: gridY, z: t }, this.rotX, this.rotY), w, h, fov, cameraDist);

      ctx.strokeStyle = i === 0 ? shadeRgb(primaryRgb, 1, 0.34) : shadeRgb(fgRgb, 1, p.isDark ? 0.11 : 0.08);
      ctx.beginPath();
      ctx.moveTo(a1.x, a1.y);
      ctx.lineTo(a2.x, a2.y);
      ctx.moveTo(b1.x, b1.y);
      ctx.lineTo(b2.x, b2.y);
      ctx.stroke();
    }

    // Zero-root axis line at y = 0.02
    const axisL = projectPoint(rotatePoint({ x: -1.45, y: 0.02, z: 0 }, this.rotX, this.rotY), w, h, fov, cameraDist);
    const axisR = projectPoint(rotatePoint({ x: 1.45, y: 0.02, z: 0 }, this.rotX, this.rotY), w, h, fov, cameraDist);
    ctx.save();
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 1.1;
    ctx.strokeStyle = shadeRgb(primaryRgb, 1, 0.36);
    ctx.beginPath();
    ctx.moveTo(axisL.x, axisL.y);
    ctx.lineTo(axisR.x, axisR.y);
    ctx.stroke();
    ctx.restore();

    // Unified z-sorted render queue (faces, curve segments, root spheres, satellites)
    const renderQueue = [];
    const breathe = this.enabled && !prefersReducedMotion() ? Math.sin(this.time * 1.7) * 0.035 : 0;

    let boxes = [];
    if (this.equationMode === "meena") {
      const gap = 0.11 + Math.abs(breathe);
      boxes = [
        ...createBoxFaces(-0.42, -0.34 + breathe, -0.34, 0.88, 0.34, 0.88, successRgb, 0.92),
        ...createBoxFaces(0.42 + gap, -0.24 - breathe, -0.34, 0.56, 0.28, 0.88, warningRgb, 0.88, true),
        ...createBoxFaces(-0.42, -0.24 - breathe, 0.42 + gap, 0.88, 0.28, 0.56, warningRgb, 0.88, true),
        ...createBoxFaces(0.42 + gap, -0.34 + breathe, 0.42 + gap, 0.56, 0.24, 0.56, primaryRgb, 0.90),
      ];
    } else if (this.equationMode === "correct") {
      boxes = [
        ...createBoxFaces(-0.56, -0.34 + breathe, 0, 0.68, 0.48, 0.68, successRgb, 0.92),
        ...createBoxFaces(0.56, -0.34 - breathe, 0, 0.68, 0.48, 0.68, primaryRgb, 0.92),
        ...createBoxFaces(0, 0.22 + breathe * 0.8, 0, 0.38, 0.38, 0.38, warningRgb, 0.90),
      ];
    } else if (meta.degree === 1) {
      // Linear balance: slope block (bx) + constant block (c)
      const bH = Math.max(0.28, Math.min(0.72, 0.32 + Math.min(8, Math.abs(this.animMeta.b)) * 0.05));
      const cH = Math.max(0.24, Math.min(0.62, 0.26 + Math.min(12, Math.abs(this.animMeta.c)) * 0.028));
      boxes = [
        ...createBoxFaces(-0.48, -0.32 + breathe, -0.06, 0.72, bH, 0.68, primaryRgb, 0.92),
        ...createBoxFaces(0.48, -0.28 - breathe, 0.08, 0.54, cH, 0.54, successRgb, 0.90),
      ];
    } else {
      // Scale term blocks dynamically from equation coefficients a, b, c
      const aH = Math.max(0.28, Math.min(0.68, 0.34 + Math.min(3, Math.abs(this.animMeta.a)) * 0.10));
      const bH = Math.max(0.26, Math.min(0.72, 0.30 + Math.min(8, Math.abs(this.animMeta.b)) * 0.05));
      const cH = Math.max(0.22, Math.min(0.60, 0.24 + Math.min(12, Math.abs(this.animMeta.c)) * 0.028));
      const bTone = meta.isComplex ? warningRgb : accentRgb;
      boxes = [
        ...createBoxFaces(-0.44, -0.34 + breathe, -0.18, 0.78, aH, 0.78, primaryRgb, 0.92),
        ...createBoxFaces(0.48, -0.24 + breathe * 0.7, 0.22, 0.52, bH, 0.52, bTone, 0.90, this.equationMode === "aarav"),
        ...createBoxFaces(-0.22, 0.26 - breathe, 0.40, 0.36, cH, 0.36, successRgb, 0.88),
      ];
    }

    for (const face of boxes) {
      const rPts = face.pts.map((pt) => rotatePoint(pt, this.rotX, this.rotY));
      if (!isFrontFacing(rPts, cameraDist)) continue;
      const pPts = rPts.map((pt) => projectPoint(pt, w, h, fov, cameraDist));
      const avgZ = (rPts[0].z + rPts[1].z + rPts[2].z + rPts[3].z) * 0.25;
      renderQueue.push({
        z: avgZ,
        draw: () => {
          ctx.beginPath();
          ctx.moveTo(pPts[0].x, pPts[0].y);
          for (let i = 1; i < pPts.length; i++) {
            ctx.lineTo(pPts[i].x, pPts[i].y);
          }
          ctx.closePath();
          ctx.fillStyle = shadeRgb(face.rgb, face.shade, face.alpha);
          ctx.fill();

          ctx.save();
          if (face.dashed) {
            ctx.setLineDash([4, 3]);
          }
          ctx.lineWidth = 1.25;
          ctx.strokeStyle = shadeRgb(face.rgb, p.isDark ? 1.35 : 0.6, 0.78);
          ctx.stroke();
          ctx.restore();
        },
      });
    }

    // Live-parsed parabolic / linear curve mapped accurately around vertex & roots
    const samples = 44;
    const curveColor =
      this.equationMode === "correct"
        ? p.success
        : meta.isComplex
          ? p.warning
          : meta.degree === 1
            ? p.primary
            : p.accent;

    const aa = this.animMeta.a;
    const bb = this.animMeta.b;
    const cc = this.animMeta.c;
    const vx = this.animMeta.vertexX;
    const vy = this.animMeta.vertexY;
    const halfSpanX =
      meta.roots.length === 2
        ? Math.max(1.6, (meta.roots[1] - meta.roots[0]) * 0.85)
        : 3.2;
    const edgeMathX = vx + halfSpanX;
    const edgeMathY = aa * edgeMathX * edgeMathX + bb * edgeMathX + cc;
    const yScaleDenom = Math.max(2.2, Math.abs(edgeMathY - vy), Math.abs(vy) * 1.15);

    const mapPointToWorldY = (mathY) => {
      const rawY = 0.02 + (mathY / yScaleDenom) * 0.86;
      return Math.max(-0.78, Math.min(1.08, rawY));
    };

    const nextHotspots = [];
    if (!meta.unsupported) {
      const curveWorld = [];
      for (let i = 0; i <= samples; i++) {
        const u = (i / samples) * 2.5 - 1.25;
        const mathX = vx + (u / 1.25) * halfSpanX;
        const mathY = aa * mathX * mathX + bb * mathX + cc;
        const yVal = mapPointToWorldY(mathY);
        const zVal = Math.sin(u * 1.35 + this.time * 0.5) * 0.16;
        const rot = rotatePoint({ x: u, y: yVal, z: zVal }, this.rotX, this.rotY);
        curveWorld.push({ rot, proj: projectPoint(rot, w, h, fov, cameraDist) });
      }

      for (let i = 0; i < samples; i++) {
        const a = curveWorld[i];
        const b = curveWorld[i + 1];
        const segZ = (a.rot.z + b.rot.z) * 0.5;
        renderQueue.push({
          z: segZ,
          draw: () => {
            ctx.lineWidth = 3.2;
            ctx.lineCap = "round";
            ctx.strokeStyle = curveColor;
            ctx.beginPath();
            ctx.moveTo(a.proj.x, a.proj.y);
            ctx.lineTo(b.proj.x, b.proj.y);
            ctx.stroke();
          },
        });
      }

      const fmtCoord = (n) => {
        const clean = Math.abs(n) < 1e-6 ? 0 : n;
        const rounded = Math.round(clean * 100) / 100;
        return rounded < 0 ? `−${Math.abs(rounded)}` : String(rounded);
      };

      // Vertex / Symmetry marker for quadratics
      if (Math.abs(aa) > 1e-4) {
        const vWorldY = mapPointToWorldY(vy);
        const vZ = Math.sin(this.time * 0.5) * 0.16;
        const vTop = rotatePoint({ x: 0, y: 0.02, z: vZ }, this.rotX, this.rotY);
        const vBot = rotatePoint({ x: 0, y: vWorldY, z: vZ }, this.rotX, this.rotY);
        const pvTop = projectPoint(vTop, w, h, fov, cameraDist);
        const pvBot = projectPoint(vBot, w, h, fov, cameraDist);
        nextHotspots.push({
          x: pvBot.x,
          y: pvBot.y,
          label: this.revealRoots ? `V(${fmtCoord(meta.vertexX)}, ${fmtCoord(meta.vertexY)})` : "Vertex",
          tone: warningRgb,
        });
        renderQueue.push({
          z: vBot.z + 0.03,
          draw: () => {
            ctx.save();
            ctx.setLineDash([3, 3]);
            ctx.lineWidth = 1.1;
            ctx.strokeStyle = shadeRgb(warningRgb, 1, 0.55);
            ctx.beginPath();
            ctx.moveTo(pvTop.x, pvTop.y);
            ctx.lineTo(pvBot.x, pvBot.y);
            ctx.stroke();
            ctx.restore();

            ctx.beginPath();
            ctx.arc(pvBot.x, pvBot.y, meta.isComplex ? 8.5 : 4.2, 0, Math.PI * 2);
            ctx.fillStyle = shadeRgb(warningRgb, 1, meta.isComplex ? 0.35 : 0.72);
            ctx.fill();
            if (meta.isComplex) {
              const haloR = 13 + (this.enabled && !prefersReducedMotion() ? Math.sin(this.time * 2.4) * 2.5 : 0);
              ctx.beginPath();
              ctx.arc(pvBot.x, pvBot.y, haloR, 0, Math.PI * 2);
              ctx.lineWidth = 1.25;
              ctx.strokeStyle = shadeRgb(warningRgb, 1.1, 0.45);
              ctx.stroke();
              ctx.beginPath();
              ctx.arc(pvBot.x, pvBot.y, 4.4, 0, Math.PI * 2);
              ctx.fillStyle = p.warning;
              ctx.fill();
            }
          },
        });
      }

      // Glowing solution root nodes placed at actual normalized root positions
      meta.roots.forEach((r, idx) => {
        const u = Math.max(-1.2, Math.min(1.2, ((r - vx) / halfSpanX) * 1.25));
        const yVal = 0.02;
        const zVal = Math.sin(u * 1.35 + this.time * 0.5) * 0.16;
        const rp = rotatePoint({ x: u, y: yVal, z: zVal }, this.rotX, this.rotY);
        const pp = projectPoint(rp, w, h, fov, cameraDist);
        const pulseGlow = 10 + (this.enabled && !prefersReducedMotion() ? Math.sin(this.time * 2.6 + r) * 2.5 : 0);
        const rootLabel = this.revealRoots
          ? meta.degree === 1
            ? `${meta.variable} = ${fmtCoord(r)}`
            : meta.roots.length === 1
              ? `r = ${fmtCoord(r)}`
              : `r${idx === 0 ? "₁" : "₂"} = ${fmtCoord(r)}`
          : "root locus";
        nextHotspots.push({
          x: pp.x,
          y: pp.y,
          label: rootLabel,
          tone: successRgb,
        });
        renderQueue.push({
          z: rp.z + 0.05,
          draw: () => {
            ctx.beginPath();
            ctx.arc(pp.x, pp.y, pulseGlow, 0, Math.PI * 2);
            ctx.fillStyle = shadeRgb(successRgb, 1, 0.24);
            ctx.fill();

            ctx.beginPath();
            ctx.arc(pp.x, pp.y, 5.2, 0, Math.PI * 2);
            ctx.fillStyle = p.success;
            ctx.fill();
            ctx.lineWidth = 1.6;
            ctx.strokeStyle = "#FFFFFF";
            ctx.stroke();
          },
        });
      });
    }

    this.hotspots = nextHotspots;

    // Floating mathematical satellites driven dynamically by parsed equation chips
    const rawGlyphs = this.revealRoots ? meta.chips : meta.safeChips;
    const glyphs = Array.isArray(rawGlyphs) && rawGlyphs.length > 0 ? rawGlyphs : ["x²", "−3x", "Δ=49"];

    glyphs.forEach((glyph, idx) => {
      const angle = this.time * 0.48 + (idx * Math.PI * 2) / glyphs.length;
      const radius = 1.54;
      const pos = rotatePoint(
        {
          x: Math.cos(angle) * radius,
          y: 0.92 + Math.sin(angle * 1.5) * 0.14,
          z: Math.sin(angle) * radius,
        },
        this.rotX * 0.4,
        this.rotY * 0.4
      );
      const proj = projectPoint(pos, w, h, fov, cameraDist);
      const alpha = Math.max(0.55, Math.min(0.96, 0.78 + pos.z * 0.14));

      renderQueue.push({
        z: pos.z,
        draw: () => {
          ctx.font = '700 11.5px ui-monospace, "Cascadia Mono", Consolas, monospace';
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          const pillW = Math.max(38, glyph.length * 7.5 + 16);
          const pillH = 22;

          ctx.fillStyle = p.isDark ? `rgba(22, 29, 36, ${alpha})` : `rgba(255, 255, 255, ${alpha})`;
          ctx.strokeStyle = shadeRgb(primaryRgb, 1, alpha * 0.55);
          ctx.lineWidth = 1.1;
          drawRoundedRect(ctx, proj.x - pillW / 2, proj.y - pillH / 2, pillW, pillH, 999);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = p.fg;
          ctx.fillText(glyph, proj.x, proj.y + 0.5);
        },
      });
    });

    renderQueue.sort((a, b) => a.z - b.z);
    for (const item of renderQueue) {
      item.draw();
    }

    // Interactive hotspot inspection pill when hovering near a root or vertex node
    let activeSpot = null;
    if (this.pointerLocal && this.hotspots.length > 0 && !this.dragging) {
      let bestDist = 24;
      for (const spot of this.hotspots) {
        const dist = Math.hypot(this.pointerLocal.x - spot.x, this.pointerLocal.y - spot.y);
        if (dist < bestDist) {
          bestDist = dist;
          activeSpot = spot;
        }
      }
      if (activeSpot) {
        ctx.save();
        ctx.beginPath();
        ctx.arc(activeSpot.x, activeSpot.y, 13, 0, Math.PI * 2);
        ctx.lineWidth = 2;
        ctx.strokeStyle = shadeRgb(activeSpot.tone, 1.1, 0.85);
        ctx.stroke();

        ctx.font = '700 11px ui-monospace, "Cascadia Mono", Consolas, monospace';
        const tipW = Math.max(54, activeSpot.label.length * 7.2 + 16);
        const tipH = 22;
        const tipX = Math.max(tipW * 0.5 + 6, Math.min(w - tipW * 0.5 - 6, activeSpot.x));
        const tipY = Math.max(tipH * 0.5 + 6, activeSpot.y - 24);
        ctx.fillStyle = p.isDark ? "rgba(18, 25, 32, 0.94)" : "rgba(255, 255, 255, 0.96)";
        ctx.strokeStyle = shadeRgb(activeSpot.tone, 1, 0.78);
        ctx.lineWidth = 1.3;
        drawRoundedRect(ctx, tipX - tipW * 0.5, tipY - tipH * 0.5, tipW, tipH, 7);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = p.fg;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(activeSpot.label, tipX, tipY + 0.5);
        ctx.restore();
      }
    }
    if (!this.dragging) {
      this._setCursor(activeSpot ? "pointer" : "");
    }

    // Interactive click/tap ripples on hero canvas
    for (const rip of this.ripples) {
      const prog = rip.life / rip.maxLife;
      const radius = 12 + (1 - Math.pow(1 - prog, 3)) * 84;
      ctx.save();
      ctx.beginPath();
      ctx.arc(rip.x, rip.y, radius, 0, Math.PI * 2);
      ctx.lineWidth = 2 * (1 - prog) + 0.5;
      ctx.strokeStyle = shadeRgb(primaryRgb, 1.1, (1 - prog) * 0.45);
      ctx.stroke();
      ctx.restore();
    }

    ctx.restore();
  }
}

/**
 * Ambient 3D Mathematical Observatory & Particle Field in page backdrop.
 * Combines 3D perspective coordinate lattice, sweeping parabolic ribbon with
 * pulsing root loci, shaded/wireframe-hybrid polyhedra (icosahedra, octahedra,
 * algebraic area prisms), orbital gyroscope rings, depth-sorted math glyphs,
 * pointer/scroll parallax, and interactive phase/theme pulse ripples.
 */
function buildIcosahedronGeometry() {
  const t = (1 + Math.sqrt(5)) / 2;
  const norm = Math.hypot(1, t);
  const a = 1 / norm;
  const b = t / norm;
  const verts = [
    { x: -a, y: b, z: 0 },
    { x: a, y: b, z: 0 },
    { x: -a, y: -b, z: 0 },
    { x: a, y: -b, z: 0 },
    { x: 0, y: -a, z: b },
    { x: 0, y: a, z: b },
    { x: 0, y: -a, z: -b },
    { x: 0, y: a, z: -b },
    { x: b, y: 0, z: -a },
    { x: b, y: 0, z: a },
    { x: -b, y: 0, z: -a },
    { x: -b, y: 0, z: a },
  ];
  const faces = [
    [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
    [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
    [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
    [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1],
  ];
  // Ensure consistent outward CCW winding from origin
  for (const f of faces) {
    const v0 = verts[f[0]];
    const v1 = verts[f[1]];
    const v2 = verts[f[2]];
    const ux = v1.x - v0.x;
    const uy = v1.y - v0.y;
    const uz = v1.z - v0.z;
    const vx = v2.x - v0.x;
    const vy = v2.y - v0.y;
    const vz = v2.z - v0.z;
    const nx = uy * vz - uz * vy;
    const ny = uz * vx - ux * vz;
    const nz = ux * vy - uy * vx;
    const cx = (v0.x + v1.x + v2.x) / 3;
    const cy = (v0.y + v1.y + v2.y) / 3;
    const cz = (v0.z + v1.z + v2.z) / 3;
    if (nx * cx + ny * cy + nz * cz < 0) {
      const tmp = f[1];
      f[1] = f[2];
      f[2] = tmp;
    }
  }
  return { verts, faces };
}

function buildOctahedronGeometry() {
  const verts = [
    { x: 0, y: 1, z: 0 },
    { x: 1, y: 0, z: 0 },
    { x: 0, y: 0, z: 1 },
    { x: -1, y: 0, z: 0 },
    { x: 0, y: 0, z: -1 },
    { x: 0, y: -1, z: 0 },
  ];
  const faces = [
    [0, 2, 1],
    [0, 1, 4],
    [0, 4, 3],
    [0, 3, 2],
    [5, 1, 2],
    [5, 4, 1],
    [5, 3, 4],
    [5, 2, 3],
  ];
  return { verts, faces };
}

const ICO_GEO = buildIcosahedronGeometry();
const OCTA_GEO = buildOctahedronGeometry();

const GLYPH_POOL = ["x²", "Δ", "±", "√", "α", "β", "=", "+", "−", "(x)"];
// Pre-built canvas font strings for ambient glyph sizes 10..16px.
const GLYPH_FONTS = Array.from(
  { length: 17 },
  (_, size) => `700 ${size}px ui-monospace, "Cascadia Mono", Consolas, monospace`
);

export class AmbientField3D {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas ? canvas.getContext("2d") : null;
    this.rafId = 0;
    this.running = false;
    this.enabled = true;
    this.time = 0;
    this.width = 0;
    this.height = 0;
    this.dpr = 1;
    this.palette = readThemePalette();
    this.paletteRgbs = this._buildPaletteRgbs(this.palette);

    // Personalization & live context states
    this.bgStyle = "atelier"; // atelier | cosmos | drafting | quiet
    this.timeMood = "afternoon"; // morning | afternoon | evening
    this.intensity = "rich"; // rich | subtle
    this.sceneMode = "aarav"; // aarav | meena | correct | custom
    this.phase = "start"; // start | confirm | suspect | fix | prove | understood | not_yet
    this.focusMode = false; // true during coaching phases: hold still between state changes
    this._dirty = true;
    this.eqMeta = parseEquationMeta(MODE_EQUATIONS.aarav);
    this.dynamicChips = [...this.eqMeta.chips];

    // Pointer & scroll parallax state
    this.targetParallaxX = 0;
    this.targetParallaxY = 0;
    this.parallaxX = 0;
    this.parallaxY = 0;
    this.scrollRatio = 0;

    // Interactive pulse shockwaves
    this.pulses = [];

    // 3D Polyhedra & Algebraic Solids positioned around the workspace periphery
    this.solids = [
      { kind: "ico", x: -2.55, y: 1.32, z: -1.35, size: 0.44, speed: 0.22, phase: 0.2, tone: "primary" },
      { kind: "octa", x: 2.62, y: 1.18, z: -1.65, size: 0.46, speed: -0.19, phase: 1.5, tone: "accent" },
      { kind: "prism", x: -2.42, y: -1.16, z: -1.25, size: 0.42, speed: 0.17, phase: 2.8, tone: "success" },
      { kind: "ico", x: 2.48, y: -1.12, z: -1.15, size: 0.40, speed: -0.24, phase: 4.1, tone: "warning" },
      { kind: "octa", x: 0.12, y: 1.82, z: -2.65, size: 0.36, speed: 0.15, phase: 5.2, tone: "primary" },
      { kind: "prism", x: -1.45, y: 0.08, z: -2.45, size: 0.30, speed: -0.21, phase: 0.9, tone: "warning" },
      { kind: "octa", x: 1.62, y: -0.06, z: -2.35, size: 0.32, speed: 0.23, phase: 3.4, tone: "success" },
    ];

    // 3D Depth Particles & Mathematical Glyphs
    this.particles = Array.from({ length: 42 }, (_, i) => {
      const golden = i * 2.3999632;
      const radial = 1.2 + ((i * 37) % 100) / 38;
      return {
        baseX: Math.cos(golden) * radial * 1.45,
        baseY: Math.sin(golden * 1.3) * 1.65,
        baseZ: -3.6 + ((i * 53) % 100) / 23,
        driftSpeed: 0.14 + ((i * 19) % 10) * 0.025,
        phase: i * 0.71,
        isGlyph: i % 3 === 0,
        glyphIndex: i,
        glyph: GLYPH_POOL[i % GLYPH_POOL.length],
        size: 1.6 + ((i * 13) % 5) * 0.55,
        tone: i % 4 === 0 ? "accent" : i % 4 === 1 ? "success" : i % 4 === 2 ? "warning" : "primary",
      };
    });

    this._onResize = () => this.resize();
    this._onPointerMove = (e) => {
      if (!this.enabled || prefersReducedMotion() || e.pointerType === "touch") return;
      const w = this.width || window.innerWidth || 1;
      const h = this.height || window.innerHeight || 1;
      this.targetParallaxX = ((e.clientX / w) - 0.5) * 2;
      this.targetParallaxY = ((e.clientY / h) - 0.5) * 2;
    };
    this._onPointerDown = (e) => {
      if (!this.enabled || prefersReducedMotion() || this.bgStyle === "quiet") return;
      // Coaching screens: the pressed control gives its own feedback; a page-wide ripple
      // per click would pull the eye away from the working and redraw the full backdrop.
      if (this.focusMode) return;
      if (typeof e.button === "number" && e.button !== 0) return;
      this.triggerPulse(0.55, e.clientX, e.clientY);
    };
    this._onScroll = () => {
      const docH = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
      this.scrollRatio = Math.max(0, Math.min(1, window.scrollY / docH));
    };
    this._onVisibility = () => {
      if (document.hidden) this.pause();
      else if (this.enabled) this.start();
    };

    if (this.canvas && this.ctx) {
      window.addEventListener("resize", this._onResize, { passive: true });
      window.addEventListener("pointermove", this._onPointerMove, { passive: true });
      window.addEventListener("pointerdown", this._onPointerDown, { passive: true });
      window.addEventListener("scroll", this._onScroll, { passive: true });
      document.addEventListener("visibilitychange", this._onVisibility);
      this.resize();
    }
  }

  destroy() {
    this.pause();
    window.removeEventListener("resize", this._onResize);
    window.removeEventListener("pointermove", this._onPointerMove);
    window.removeEventListener("pointerdown", this._onPointerDown);
    window.removeEventListener("scroll", this._onScroll);
    document.removeEventListener("visibilitychange", this._onVisibility);
  }

  _buildPaletteRgbs(p) {
    return {
      primary: hexToRgb(p.primary),
      accent: hexToRgb(p.accent),
      success: hexToRgb(p.success),
      warning: hexToRgb(p.warning),
      fg: hexToRgb(p.fg),
    };
  }

  refreshTheme() {
    this.palette = readThemePalette();
    this.paletteRgbs = this._buildPaletteRgbs(this.palette);
    this._invalidate();
  }

  setBgStyle(style) {
    if (style === "atelier" || style === "cosmos" || style === "drafting" || style === "quiet") {
      this.bgStyle = style;
      if (style === "quiet") {
        this.pause();
        if (this.ctx) {
          this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
        }
        return;
      }
      if (this.enabled && !prefersReducedMotion()) {
        if (!this.running) {
          this.start();
        } else {
          this._invalidate();
        }
      } else if (this.enabled) {
        this.drawFrame(0);
      }
    }
  }

  setTimeMood(mood) {
    if (mood === "morning" || mood === "afternoon" || mood === "evening") {
      this.timeMood = mood;
      this._invalidate();
    }
  }

  setIntensity(intensity) {
    this.intensity = intensity === "subtle" ? "subtle" : "rich";
    this._invalidate();
  }

  setSceneMode(mode) {
    if (mode === "aarav" || mode === "meena" || mode === "correct") {
      this.sceneMode = mode;
      this.setEquation(MODE_EQUATIONS[mode]);
    }
  }

  setEquation(eqText, { revealRoots = true } = {}) {
    const meta = parseEquationMeta(eqText);
    this.eqMeta = meta;
    const pool = revealRoots ? meta.chips : meta.safeChips;
    this.dynamicChips =
      meta.valid && Array.isArray(pool) && pool.length > 0 ? pool : ["x²", "Δ", "±"];
    this._invalidate();
  }

  setPhase(phase) {
    this.phase = phase || "start";
    const wasFocus = this.focusMode;
    this.focusMode = this.phase !== "start";
    this._invalidate();
    if (wasFocus && !this.focusMode) {
      this._scheduleLoop(); // back on the start screen: resume continuous drift
    }
  }

  triggerPulse(strength = 1, x = null, y = null) {
    if (!this.enabled || prefersReducedMotion() || this.bgStyle === "quiet" || !this.running) return;
    this.pulses.push({ life: 0, maxLife: 1.45, strength, x, y });
    if (this.pulses.length > 5) {
      this.pulses.shift();
    }
    this._scheduleLoop(); // wake a parked (focus-mode) loop for the ripple's lifetime
  }

  setEnabled(enabled) {
    this.enabled = Boolean(enabled);
    if (!this.enabled || prefersReducedMotion() || this.bgStyle === "quiet") {
      this.pause();
      if (this.ctx) {
        this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height);
      }
    } else {
      this.start();
    }
  }

  resize() {
    if (!this.canvas) return;
    this.dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    this.width = window.innerWidth;
    this.height = window.innerHeight;
    this.canvas.width = Math.round(this.width * this.dpr);
    this.canvas.height = Math.round(this.height * this.dpr);
    if (this.bgStyle !== "quiet") {
      this.drawFrame(0);
    }
  }

  start() {
    if (this.running || !this.ctx || !this.enabled || prefersReducedMotion() || this.bgStyle === "quiet") return;
    this.running = true;
    this._scheduleLoop();
  }

  // Focus mode (coaching phases): the backdrop holds still and only animates to signal a change
  // (phase pulse, new equation, theme), then parks its rAF loop. Peripheral motion captures
  // attention involuntarily, so continuous drift is reserved for the exploratory start screen.
  _scheduleLoop() {
    if (!this.running || this.rafId) return;
    let last = performance.now();
    let lastDraw = 0;
    this._dirty = true;
    const loop = (now) => {
      if (!this.running) return;
      if (this.focusMode && !this._dirty && this.pulses.length === 0) {
        this.rafId = 0; // settled: park until something changes
        return;
      }
      this.rafId = requestAnimationFrame(loop);
      // ~30fps when idle (4ms slack so a 60Hz display lands on every 2nd vsync, not 3rd);
      // full display rate while a pulse ripple is expanding so it stays fluid.
      if (this.pulses.length === 0 && lastDraw > 0 && now - lastDraw < AMBIENT_FRAME_INTERVAL_MS - 4) {
        return;
      }
      // Skipped frames' time is carried into this draw, so motion speed is unchanged.
      const dt = Math.max(0, Math.min(0.1, (now - last) / 1000));
      last = now;
      lastDraw = now;
      this._dirty = false;
      this.drawFrame(dt);
    };
    this.rafId = requestAnimationFrame(loop);
  }

  // Request a redraw after a state change: wakes a parked loop, or draws once when not animating.
  _invalidate() {
    if (!this.enabled || this.bgStyle === "quiet") return;
    if (this.running) {
      this._dirty = true;
      this._scheduleLoop();
    } else {
      this.drawFrame(0);
    }
  }

  pause() {
    this.running = false;
    this.pulses.length = 0;
    if (this.rafId) {
      cancelAnimationFrame(this.rafId);
      this.rafId = 0;
    }
  }

  _pickToneRgb(tone, paletteRgbs) {
    if (tone === "accent") return paletteRgbs.accent;
    if (tone === "success") return paletteRgbs.success;
    if (tone === "warning") return paletteRgbs.warning;
    return paletteRgbs.primary;
  }

  drawFrame(dt) {
    const ctx = this.ctx;
    if (!ctx || !this.enabled || prefersReducedMotion()) return;

    const safeDt = Math.max(0, dt);
    const tempo = this.timeMood === "evening" ? 0.78 : this.timeMood === "morning" ? 1.05 : 0.92;
    this.time += safeDt * tempo;

    const damp = safeDt > 0 ? 1 - Math.exp(-4.5 * safeDt) : 1;
    this.parallaxX += (this.targetParallaxX - this.parallaxX) * damp;
    this.parallaxY += (this.targetParallaxY - this.parallaxY) * damp;

    // Advance shockwave pulses
    if (safeDt > 0) {
      for (let i = this.pulses.length - 1; i >= 0; i--) {
        this.pulses[i].life += safeDt;
        if (this.pulses[i].life >= this.pulses[i].maxLife) {
          this.pulses.splice(i, 1);
        }
      }
    }

    ctx.save();
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.clearRect(0, 0, this.width, this.height);

    if (this.bgStyle === "quiet") {
      ctx.restore();
      return;
    }

    const w = this.width;
    const h = this.height;
    const isMobile = w < 640;
    const fov = Math.max(w, h) * 0.72;
    const cameraDist = 6.1;
    const camRx = this.parallaxY * 0.11 + (this.scrollRatio - 0.5) * 0.08;
    const camRy = this.parallaxX * 0.15;

    const p = this.palette;
    const rgbs = this.paletteRgbs || this._buildPaletteRgbs(p);

    const intensityScale = (this.intensity === "subtle" ? 0.56 : 1.08) * (p.isDark ? 1.32 : 1.05);
    const renderQueue = [];

    // 0. 3D Undulating Hyperbolic Paraboloid Surface Mesh (Atelier & Drafting)
    if (!isMobile && (this.bgStyle === "atelier" || this.bgStyle === "drafting")) {
      const cols = 10;
      const rows = 6;
      const spanX = 3.8;
      const spanZ = 2.4;
      const meshPts = [];
      for (let r = 0; r <= rows; r++) {
        const rowArr = [];
        const vz = (r / rows) * 2 - 1;
        for (let c = 0; c <= cols; c++) {
          const vx = (c / cols) * 2 - 1;
          const wy = -1.42 + (vx * vx - vz * vz * 0.65) * 0.34 + Math.sin(this.time * 0.45 + vx * 2.2 + vz) * 0.05;
          const camPt = rotatePoint({ x: vx * spanX, y: wy, z: vz * spanZ - 2.15 }, camRx * 0.45, camRy * 0.45);
          rowArr.push({ cam: camPt, proj: projectPoint(camPt, w, h, fov, cameraDist) });
        }
        meshPts.push(rowArr);
      }
      const meshAlpha = (this.bgStyle === "drafting" ? 0.22 : 0.14) * intensityScale;
      const meshStroke = shadeRgb(rgbs.primary, p.isDark ? 1.25 : 0.95, Math.min(0.32, meshAlpha));
      // Faint floor lattice sits behind everything: one batched path instead of 60 strokes.
      renderQueue.push({
        z: -Infinity,
        draw: () => {
          ctx.lineWidth = 0.9;
          ctx.strokeStyle = meshStroke;
          ctx.beginPath();
          for (let r = 0; r < rows; r++) {
            for (let c = 0; c < cols; c++) {
              const p0 = meshPts[r][c].proj;
              const p1 = meshPts[r][c + 1].proj;
              const p2 = meshPts[r + 1][c].proj;
              ctx.moveTo(p0.x, p0.y);
              ctx.lineTo(p1.x, p1.y);
              ctx.moveTo(p0.x, p0.y);
              ctx.lineTo(p2.x, p2.y);
            }
          }
          ctx.stroke();
        },
      });
    }

    // 1. 3D Gyroscope Coordinate Rings + Orbiting Nodes (visible in atelier, cosmos, drafting)
    const showRings = this.bgStyle === "atelier" || this.bgStyle === "cosmos" || this.bgStyle === "drafting";
    if (showRings) {
      const ringSpecs = [
        { rx: 0.62, ry: this.time * 0.14, rz: 0.28, radius: 2.45, tone: "primary", alpha: 0.24 },
        { rx: -0.48, ry: -this.time * 0.11 + 1.1, rz: -0.35, radius: 1.92, tone: "warning", alpha: 0.20 },
      ];
      const RUN = 4; // segments per depth-sorted stroke (keeps interleave with solids, 4x fewer strokes)
      for (const ring of ringSpecs) {
        const segs = 36;
        const ringRgb = this._pickToneRgb(ring.tone, rgbs);
        const segStroke = shadeRgb(ringRgb, p.isDark ? 1.25 : 0.95, Math.min(0.50, ring.alpha * intensityScale));
        const nodeFill = shadeRgb(ringRgb, p.isDark ? 1.35 : 1.0, Math.min(0.65, ring.alpha * 1.9 * intensityScale));
        const pts = [];
        for (let i = 0; i <= segs; i++) {
          const theta = (i / segs) * Math.PI * 2;
          const local = {
            x: Math.cos(theta) * ring.radius,
            y: Math.sin(theta) * ring.radius * 0.56,
            z: Math.sin(theta * 2) * 0.18,
          };
          const spun = rotatePoint(local, ring.rx, ring.ry, ring.rz);
          const world = { x: spun.x, y: spun.y + 0.08, z: spun.z - 1.55 };
          const camPt = rotatePoint(world, camRx * 0.5, camRy * 0.5);
          pts.push({ camPt, proj: projectPoint(camPt, w, h, fov, cameraDist) });
        }
        for (let s = 0; s < segs; s += RUN) {
          const end = Math.min(segs, s + RUN);
          let zSum = 0;
          for (let k = s; k <= end; k++) zSum += pts[k].camPt.z;
          renderQueue.push({
            z: zSum / (end - s + 1),
            draw: () => {
              ctx.lineWidth = 1.25;
              ctx.strokeStyle = segStroke;
              ctx.beginPath();
              ctx.moveTo(pts[s].proj.x, pts[s].proj.y);
              for (let k = s + 1; k <= end; k++) ctx.lineTo(pts[k].proj.x, pts[k].proj.y);
              ctx.stroke();
            },
          });
        }
        for (let i = 0; i < segs; i += 12) {
          const node = pts[i];
          renderQueue.push({
            z: node.camPt.z + 0.02,
            draw: () => {
              ctx.beginPath();
              ctx.arc(node.proj.x, node.proj.y, 2.8, 0, Math.PI * 2);
              ctx.fillStyle = nodeFill;
              ctx.fill();
            },
          });
        }
      }
    }

    // 2. 3D Sweeping Parabolic Ribbon & Solution Root Beacons (atelier & drafting & cosmos)
    const curveAlpha = this.bgStyle === "cosmos" ? 0.36 : 0.30;
    const ribbonSamples = 34;
    const curveSpan = isMobile ? 2.5 : 3.6;
    const phaseAccent =
      this.phase === "suspect"
        ? rgbs.accent
        : this.phase === "understood" || this.phase === "prove"
          ? rgbs.success
          : this.phase === "fix"
            ? rgbs.warning
            : rgbs.primary;

    const meta = this.eqMeta || parseEquationMeta(MODE_EQUATIONS.aarav);
    const signA = meta.a < 0 ? -1 : 1;
    const aCoeff = meta.degree === 1 ? 0.08 : Math.max(0.18, Math.min(0.45, 0.24 + Math.abs(meta.a) * 0.08)) * signA;
    const shiftX = Math.max(-0.9, Math.min(0.9, (meta.vertexX || 0) * 0.14));
    const railA = [];
    const railB = [];
    for (let i = 0; i <= ribbonSamples; i++) {
      const u = (i / ribbonSamples) * 2 - 1; // -1..1
      const wx = u * curveSpan + shiftX * 0.4;
      const wy =
        meta.degree === 1
          ? u * 0.72 + Math.sin(this.time * 0.55 + u * 2) * 0.04
          : u * u * aCoeff * 3.1 - (signA > 0 ? 0.92 : -0.55) + Math.sin(this.time * 0.55 + u * 2) * 0.06;
      const wz = -1.35 + Math.cos(u * 1.9 + this.time * 0.35) * 0.45;
      const cA = rotatePoint({ x: wx, y: wy, z: wz }, camRx * 0.7, camRy * 0.7);
      const cB = rotatePoint({ x: wx, y: wy - 0.16, z: wz - 0.26 }, camRx * 0.7, camRy * 0.7);
      railA.push({ cam: cA, proj: projectPoint(cA, w, h, fov, cameraDist) });
      railB.push({ cam: cB, proj: projectPoint(cB, w, h, fov, cameraDist) });
    }

    const ribbonFill = shadeRgb(phaseAccent, 1, Math.min(0.28, 0.12 * intensityScale));
    const ribbonEdge = shadeRgb(phaseAccent, p.isDark ? 1.25 : 1.0, Math.min(0.56, curveAlpha * intensityScale));
    const ribbonRung = shadeRgb(phaseAccent, 1, Math.min(0.38, 0.18 * intensityScale));
    for (let i = 0; i < ribbonSamples; i++) {
      const a0 = railA[i];
      const a1 = railA[i + 1];
      const b0 = railB[i];
      const b1 = railB[i + 1];
      const zAvg = (a0.cam.z + a1.cam.z + b0.cam.z + b1.cam.z) * 0.25;
      renderQueue.push({
        z: zAvg,
        draw: () => {
          ctx.beginPath();
          ctx.moveTo(a0.proj.x, a0.proj.y);
          ctx.lineTo(a1.proj.x, a1.proj.y);
          ctx.lineTo(b1.proj.x, b1.proj.y);
          ctx.lineTo(b0.proj.x, b0.proj.y);
          ctx.closePath();
          ctx.fillStyle = ribbonFill;
          ctx.fill();

          ctx.lineWidth = 1.9;
          ctx.strokeStyle = ribbonEdge;
          ctx.beginPath();
          ctx.moveTo(a0.proj.x, a0.proj.y);
          ctx.lineTo(a1.proj.x, a1.proj.y);
          ctx.stroke();

          if (i % 3 === 0) {
            ctx.lineWidth = 0.95;
            ctx.strokeStyle = ribbonRung;
            ctx.beginPath();
            ctx.moveTo(a0.proj.x, a0.proj.y);
            ctx.lineTo(b0.proj.x, b0.proj.y);
            ctx.stroke();
          }
        },
      });
    }

    // Pulsing 3D root markers along the parabola (or vertex beacon when complex)
    const rootMarkerUs = meta.isComplex ? [0] : meta.degree === 1 ? [0] : [-0.66, 0.66];
    const beaconRgb = meta.isComplex ? rgbs.warning : rgbs.success;
    for (const rootU of rootMarkerUs) {
      const wx = rootU * curveSpan + shiftX * 0.4;
      const wy =
        meta.degree === 1
          ? rootU * 0.72 + Math.sin(this.time * 0.55 + rootU * 2) * 0.04
          : rootU * rootU * aCoeff * 3.1 - (signA > 0 ? 0.92 : -0.55) + Math.sin(this.time * 0.55 + rootU * 2) * 0.06;
      const wz = -1.35 + Math.cos(rootU * 1.9 + this.time * 0.35) * 0.45;
      const cam = rotatePoint({ x: wx, y: wy, z: wz }, camRx * 0.7, camRy * 0.7);
      const proj = projectPoint(cam, w, h, fov, cameraDist);
      const pulseR = 10 + Math.sin(this.time * 2.2 + rootU * 4) * 3.2;
      renderQueue.push({
        z: cam.z + 0.08,
        draw: () => {
          ctx.beginPath();
          ctx.arc(proj.x, proj.y, pulseR, 0, Math.PI * 2);
          ctx.fillStyle = shadeRgb(beaconRgb, 1, Math.min(0.38, 0.18 * intensityScale));
          ctx.fill();
          ctx.beginPath();
          ctx.arc(proj.x, proj.y, 4.2, 0, Math.PI * 2);
          ctx.fillStyle = shadeRgb(beaconRgb, 1.1, Math.min(0.85, 0.64 * intensityScale));
          ctx.fill();
        },
      });
    }

    // 3. 3D Polyhedra (Icosahedra, Octahedra, Extruded Area-Tile Prisms)
    const solidSubset = isMobile ? this.solids.slice(0, 4) : this.solids;
    const isWireOnly = this.bgStyle === "drafting";
    for (const solid of solidSubset) {
      const spin = this.time * solid.speed + solid.phase;
      const floatY = Math.sin(this.time * 0.65 + solid.phase) * 0.11;
      const toneRgb = this._pickToneRgb(solid.tone, rgbs);
      const scaleSize = solid.size * (isMobile ? 0.78 : 1.0);
      const xPos = solid.x * (isMobile ? 0.68 : 1.0);
      const prismEdge = shadeRgb(toneRgb, p.isDark ? 1.35 : 0.85, Math.min(0.56, 0.31 * intensityScale));
      const polyEdge = shadeRgb(toneRgb, p.isDark ? 1.35 : 0.9, Math.min(0.52, 0.28 * intensityScale));

      if (solid.kind === "prism") {
        const faces = createBoxFaces(0, 0, 0, scaleSize * 1.25, scaleSize * 0.58, scaleSize * 1.25, toneRgb, 0.28);
        for (const f of faces) {
          const rPts = f.pts.map((pt) => {
            const spun = rotatePoint(pt, spin * 0.6, spin, spin * 0.35);
            const world = { x: spun.x + xPos, y: spun.y + solid.y + floatY, z: spun.z + solid.z };
            return rotatePoint(world, camRx, camRy);
          });
          if (!isWireOnly && !isFrontFacing(rPts, cameraDist)) continue;
          const pPts = rPts.map((pt) => projectPoint(pt, w, h, fov, cameraDist));
          const avgZ = (rPts[0].z + rPts[1].z + rPts[2].z + rPts[3].z) * 0.25;
          renderQueue.push({
            z: avgZ,
            draw: () => {
              ctx.beginPath();
              ctx.moveTo(pPts[0].x, pPts[0].y);
              for (let k = 1; k < pPts.length; k++) ctx.lineTo(pPts[k].x, pPts[k].y);
              ctx.closePath();
              if (!isWireOnly) {
                ctx.fillStyle = shadeRgb(toneRgb, f.shade, Math.min(0.36, 0.19 * intensityScale));
                ctx.fill();
              }
              ctx.lineWidth = 1.3;
              ctx.strokeStyle = prismEdge;
              ctx.stroke();
            },
          });
        }
        continue;
      }

      const geo = solid.kind === "ico" ? ICO_GEO : OCTA_GEO;
      const rotVerts = geo.verts.map((v) => {
        const scaled = { x: v.x * scaleSize, y: v.y * scaleSize, z: v.z * scaleSize };
        const spun = rotatePoint(scaled, spin * 0.7, spin, spin * 0.38);
        const world = { x: spun.x + xPos, y: spun.y + solid.y + floatY, z: spun.z + solid.z };
        return rotatePoint(world, camRx, camRy);
      });
      const projVerts = rotVerts.map((rv) => projectPoint(rv, w, h, fov, cameraDist));

      for (const f of geo.faces) {
        const rTri = [rotVerts[f[0]], rotVerts[f[1]], rotVerts[f[2]]];
        if (!isWireOnly && !isFrontFacing(rTri, cameraDist)) continue;
        const pTri = [projVerts[f[0]], projVerts[f[1]], projVerts[f[2]]];
        const avgZ = (rTri[0].z + rTri[1].z + rTri[2].z) / 3;
        const ux = rTri[1].x - rTri[0].x;
        const uy = rTri[1].y - rTri[0].y;
        const uz = rTri[1].z - rTri[0].z;
        const vx = rTri[2].x - rTri[0].x;
        const vy = rTri[2].y - rTri[0].y;
        const vz = rTri[2].z - rTri[0].z;
        const nx = uy * vz - uz * vy;
        const ny = uz * vx - ux * vz;
        const nz = ux * vy - uy * vx;
        const nLen = Math.hypot(nx, ny, nz) || 1;
        const light = Math.max(0.25, Math.min(1.25, 0.65 + (nx * -0.3 + ny * 0.65 + nz * 0.6) / nLen * 0.55));

        renderQueue.push({
          z: avgZ,
          draw: () => {
            ctx.beginPath();
            ctx.moveTo(pTri[0].x, pTri[0].y);
            ctx.lineTo(pTri[1].x, pTri[1].y);
            ctx.lineTo(pTri[2].x, pTri[2].y);
            ctx.closePath();
            if (!isWireOnly) {
              ctx.fillStyle = shadeRgb(toneRgb, light, Math.min(0.34, 0.17 * intensityScale));
              ctx.fill();
            }
            ctx.lineWidth = 1.2;
            ctx.strokeStyle = polyEdge;
            ctx.stroke();
          },
        });
      }
    }

    // 4. 3D Depth-Sorted Constellation Particles & Mathematical Micro-Glyphs
    const particleCount = isMobile ? 22 : this.particles.length;
    const projectedParticles = [];
    // ctx.font assignment re-parses a CSS font string; only set it when the size changes.
    let currentFontSize = -1;
    // Particles vary only in alpha: one opaque colour per tone + numeric globalAlpha replaces
    // building and parsing a fresh rgba() string for each of the ~42 particles every frame.
    const glyphShade = p.isDark ? 1.2 : 0.95;
    const dotShade = p.isDark ? 1.25 : 1.0;
    const toneColors = {};
    for (const tone of ["primary", "accent", "success", "warning"]) {
      const rgb = this._pickToneRgb(tone, rgbs);
      toneColors[tone] = { glyph: shadeRgb(rgb, glyphShade, 1), dot: shadeRgb(rgb, dotShade, 1) };
    }
    for (let i = 0; i < particleCount; i++) {
      const pt = this.particles[i];
      const t = this.time * pt.driftSpeed + pt.phase;
      const world = {
        x: pt.baseX + Math.sin(t) * 0.22,
        y: pt.baseY + Math.cos(t * 0.85) * 0.18,
        z: pt.baseZ + Math.sin(t * 0.55) * 0.25,
      };
      const cam = rotatePoint(world, camRx * 0.9, camRy * 0.9);
      const proj = projectPoint(cam, w, h, fov, cameraDist);
      const depthAlpha = Math.max(0.12, Math.min(0.72, (0.38 + (cam.z + 3.5) * 0.08) * intensityScale));
      const toneRgb = this._pickToneRgb(pt.tone, rgbs);
      projectedParticles.push({ pt, cam, proj, depthAlpha, toneRgb });

      renderQueue.push({
        z: cam.z,
        draw: () => {
          if (pt.isGlyph && this.bgStyle !== "drafting") {
            const label =
              pt.glyphIndex % 6 === 0 && this.dynamicChips && this.dynamicChips.length > 0
                ? this.dynamicChips[(pt.glyphIndex / 6) % this.dynamicChips.length]
                : pt.glyph;
            const fontSize = Math.max(10, Math.min(16, Math.round(11 + (cam.z + 3) * 1.1)));
            if (fontSize !== currentFontSize) {
              currentFontSize = fontSize;
              ctx.font = GLYPH_FONTS[fontSize];
              ctx.textAlign = "center";
              ctx.textBaseline = "middle";
            }
            ctx.globalAlpha = depthAlpha * 0.72;
            ctx.fillStyle = toneColors[pt.tone].glyph;
            ctx.fillText(label, proj.x, proj.y);
          } else {
            ctx.beginPath();
            ctx.arc(proj.x, proj.y, pt.size, 0, Math.PI * 2);
            ctx.globalAlpha = depthAlpha * 0.65;
            ctx.fillStyle = toneColors[pt.tone].dot;
            ctx.fill();
          }
          ctx.globalAlpha = 1;
        },
      });
    }

    // Constellation links in Cosmos / Atelier modes
    if (this.bgStyle === "cosmos" || this.bgStyle === "atelier") {
      const maxDist = isMobile ? 110 : 145;
      const maxDistSq = maxDist * maxDist;
      // Links are hairlines at <=15% alpha: quantise falloff into a few alpha buckets and
      // stroke each bucket as one path behind the scene, instead of one stroke per link.
      const BUCKETS = 4;
      const buckets = Array.from({ length: BUCKETS }, () => []);
      for (let i = 0; i < projectedParticles.length; i++) {
        const a = projectedParticles[i];
        for (let j = i + 1; j < projectedParticles.length; j++) {
          const b = projectedParticles[j];
          const dx = a.proj.x - b.proj.x;
          const dy = a.proj.y - b.proj.y;
          const d2 = dx * dx + dy * dy;
          if (d2 < maxDistSq) {
            const falloff = 1 - Math.sqrt(d2) / maxDist;
            buckets[Math.min(BUCKETS - 1, Math.floor(falloff * BUCKETS))].push(a.proj, b.proj);
          }
        }
      }
      renderQueue.push({
        z: -Infinity,
        draw: () => {
          ctx.lineWidth = 0.85;
          for (let k = 0; k < BUCKETS; k++) {
            const segs = buckets[k];
            if (segs.length === 0) continue;
            const falloff = (k + 0.5) / BUCKETS;
            ctx.strokeStyle = shadeRgb(rgbs.primary, 1, falloff * 0.14 * intensityScale);
            ctx.beginPath();
            for (let s = 0; s < segs.length; s += 2) {
              ctx.moveTo(segs[s].x, segs[s].y);
              ctx.lineTo(segs[s + 1].x, segs[s + 1].y);
            }
            ctx.stroke();
          }
        },
      });
    }

    renderQueue.sort((a, b) => a.z - b.z);
    for (const item of renderQueue) {
      item.draw();
    }

    // 5. Expanding 3D Pulse Ripples on Theme / Phase / Sample / Click transitions
    for (const pulse of this.pulses) {
      const progress = pulse.life / pulse.maxLife;
      const easeOut = 1 - Math.pow(1 - progress, 3);
      const radius = (40 + easeOut * Math.max(w, h) * 0.55) * pulse.strength;
      const alpha = (1 - progress) * 0.28 * intensityScale;
      const px = typeof pulse.x === "number" ? pulse.x : w * 0.5;
      const py = typeof pulse.y === "number" ? pulse.y : h * 0.44;
      ctx.save();
      ctx.translate(px, py);
      ctx.scale(1, 0.58); // foreshortened 3D perspective ring
      ctx.beginPath();
      ctx.arc(0, 0, radius, 0, Math.PI * 2);
      ctx.lineWidth = 2.2 * (1 - progress) + 0.6;
      ctx.strokeStyle = shadeRgb(phaseAccent, 1.05, alpha);
      ctx.stroke();
      ctx.restore();
    }

    ctx.restore();
  }
}

/**
 * Syncs pointer normalized coordinates (--px, --py) onto a CSS 3D stage element
 * without layout thrashing, respecting reduced-motion and FX toggle.
 */
export function attachBackdropParallax(stageEl) {
  if (!stageEl) return () => {};
  let rafId = 0;
  let lastTime = 0;
  let targetX = 0;
  let targetY = 0;
  let curX = 0;
  let curY = 0;

  const update = (now) => {
    rafId = 0;
    if (prefersReducedMotion() || document.documentElement.dataset.fx === "off") {
      lastTime = 0;
      stageEl.style.setProperty("--px", "0");
      stageEl.style.setProperty("--py", "0");
      return;
    }
    const dt = lastTime > 0 ? Math.max(0, Math.min(0.05, (now - lastTime) / 1000)) : 1 / 60;
    lastTime = now;
    const factor = 1 - Math.exp(-13 * dt);
    curX += (targetX - curX) * factor;
    curY += (targetY - curY) * factor;
    stageEl.style.setProperty("--px", curX.toFixed(3));
    stageEl.style.setProperty("--py", curY.toFixed(3));
    if (Math.abs(targetX - curX) > 0.005 || Math.abs(targetY - curY) > 0.005) {
      rafId = requestAnimationFrame(update);
    } else {
      lastTime = 0;
    }
  };

  const onMove = (e) => {
    if (e.pointerType === "touch") return;
    if (prefersReducedMotion() || document.documentElement.dataset.fx === "off") return;
    const w = window.innerWidth || 1;
    const h = window.innerHeight || 1;
    targetX = ((e.clientX / w) - 0.5) * 2;
    targetY = ((e.clientY / h) - 0.5) * 2;
    if (!rafId) {
      rafId = requestAnimationFrame(update);
    }
  };

  window.addEventListener("pointermove", onMove, { passive: true });
  return () => {
    if (rafId) cancelAnimationFrame(rafId);
    window.removeEventListener("pointermove", onMove);
  };
}

/**
 * Celebratory geometric ink particles strictly for 'understood' mastery.
 */
export function triggerMasteryBurst(canvas) {
  if (!canvas || prefersReducedMotion()) return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const palette = readThemePalette();
  const colors = [palette.primary, palette.success, palette.warning, palette.accent];
  const rect = canvas.getBoundingClientRect();
  const w = rect.width || window.innerWidth;
  const h = rect.height || window.innerHeight;
  canvas.width = w;
  canvas.height = h;

  const cx = w * 0.5;
  const cy = h * 0.36;
  const particles = Array.from({ length: 34 }, (_, i) => {
    const angle = (Math.PI * 2 * i) / 34 + (Math.random() - 0.5) * 0.25;
    const speed = 130 + Math.random() * 210;
    return {
      x: cx,
      y: cy,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed - 70,
      size: 4 + Math.random() * 5,
      rot: Math.random() * Math.PI,
      vrot: (Math.random() - 0.5) * 7,
      color: colors[i % colors.length],
      life: 1,
    };
  });

  if (canvas._burstRafId) {
    cancelAnimationFrame(canvas._burstRafId);
    canvas._burstRafId = 0;
  }

  let last = performance.now();
  function step(now) {
    const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
    last = now;
    ctx.clearRect(0, 0, w, h);
    let alive = false;
    for (const p of particles) {
      p.vy += 320 * dt;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      p.rot += p.vrot * dt;
      p.life -= dt * 0.85;
      if (p.life <= 0) continue;
      alive = true;
      ctx.save();
      ctx.globalAlpha = Math.max(0, p.life);
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      ctx.fillRect(-p.size * 0.5, -p.size * 0.5, p.size, p.size * 0.65);
      ctx.restore();
    }
    if (alive) {
      canvas._burstRafId = requestAnimationFrame(step);
    } else {
      canvas._burstRafId = 0;
      ctx.clearRect(0, 0, w, h);
    }
  }
  canvas._burstRafId = requestAnimationFrame(step);
}

/**
 * Smooth GPU-composited 3D perspective tilt on cards with specular light tracking.
 */
export function attach3DTilt(element, maxDeg = 6) {
  if (!element) return () => {};
  let rafPending = false;
  let lastX = 0.5;
  let lastY = 0.5;
  let tracking = false;

  const applyTilt = () => {
    rafPending = false;
    if (prefersReducedMotion() || document.documentElement.dataset.fx === "off") {
      element.style.removeProperty("--tilt-rx");
      element.style.removeProperty("--tilt-ry");
      return;
    }
    // Pointer left before this frame ran: don't re-apply a stale tilt over the reset.
    if (!tracking) return;
    const rx = (0.5 - lastY) * (maxDeg * 2);
    const ry = (lastX - 0.5) * (maxDeg * 2);
    element.style.setProperty("--tilt-rx", `${rx.toFixed(2)}deg`);
    element.style.setProperty("--tilt-ry", `${ry.toFixed(2)}deg`);
    element.style.setProperty("--mx", `${(lastX * 100).toFixed(1)}%`);
    element.style.setProperty("--my", `${(lastY * 100).toFixed(1)}%`);
  };

  const onMove = (e) => {
    if (e.pointerType === "touch") return;
    if (prefersReducedMotion() || document.documentElement.dataset.fx === "off") return;
    const rect = element.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    lastX = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    lastY = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    if (!tracking) {
      // While the pointer drives the tilt, CSS drops its transform transition so the card
      // follows the cursor directly instead of re-starting a 180-250ms ease every frame.
      tracking = true;
      element.classList.add("is-tilt-tracking");
    }
    if (!rafPending) {
      rafPending = true;
      requestAnimationFrame(applyTilt);
    }
  };

  const onLeave = () => {
    if (tracking) {
      tracking = false;
      element.classList.remove("is-tilt-tracking");
    }
    element.style.setProperty("--tilt-rx", "0deg");
    element.style.setProperty("--tilt-ry", "0deg");
    element.style.setProperty("--mx", "50%");
    element.style.setProperty("--my", "50%");
  };

  element.addEventListener("pointermove", onMove, { passive: true });
  element.addEventListener("pointerleave", onLeave, { passive: true });

  return () => {
    element.removeEventListener("pointermove", onMove);
    element.removeEventListener("pointerleave", onLeave);
  };
}
