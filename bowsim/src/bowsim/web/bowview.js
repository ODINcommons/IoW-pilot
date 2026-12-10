// Canvas rendering of the bow (static states and shot frames) and a playback clock.
// World frame: metres, x toward the archer, y up, grip pivot at the origin.

export const css = (name) =>
  getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function rgb(hex) {
  const h = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
}
const mix = (a, b, f) => a.map((v, i) => Math.round(v + (b[i] - v) * f));

/** Palette snapshot (re-read after a theme change). */
export function palette() {
  return {
    low: rgb(css("--seq-low")), mid: rgb(css("--seq-mid")), high: rgb(css("--seq-high")),
    critical: css("--critical"), rigid: css("--rigid"), riser: css("--riser"),
    ink: css("--text-primary"), ink2: css("--text-secondary"), grid: css("--grid"),
    axis: css("--axis"), surface: css("--surface-1"),
  };
}

/** Stress utilisation -> colour: one-hue ramp for 0..1, status red above the limit. */
export function stressColor(r, P) {
  if (r > 1) return P.critical;
  const c = r < 0.5 ? mix(P.low, P.mid, r / 0.5) : mix(P.mid, P.high, (r - 0.5) / 0.5);
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

export function stressLegend(P, { rigid = false, extra = "" } = {}) {
  const g = `linear-gradient(90deg, rgb(${P.low}), rgb(${P.mid}), rgb(${P.high}))`;
  return `${extra}<span>stress / working limit: 0<span class="ramp" style="background:${g}"></span>100 %</span>
    <span><span class="box" style="background:${P.critical}"></span>⚠ over the limit</span>` +
    (rigid ? `<span><span class="box" style="background:${P.rigid}"></span>rigid (siyah)</span>` : "");
}

/** Bounding box of a set of {x:[], y:[]} lines. */
export function bbox(lines, pad = 0.04) {
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const l of lines) {
    if (!l) continue;
    for (let i = 0; i < l.x.length; i++) {
      x0 = Math.min(x0, l.x[i]); x1 = Math.max(x1, l.x[i]);
      y0 = Math.min(y0, l.y[i]); y1 = Math.max(y1, l.y[i]);
    }
  }
  return { x0: x0 - pad, x1: x1 + pad, y0: y0 - pad, y1: y1 + pad };
}

export function unionBox(a, b) {
  if (!a) return b; if (!b) return a;
  return { x0: Math.min(a.x0, b.x0), x1: Math.max(a.x1, b.x1),
           y0: Math.min(a.y0, b.y0), y1: Math.max(a.y1, b.y1) };
}

/** All lines of a results payload's geometry (and shot frames), for fitting a view. */
export function geometryLines(res, withFrames = true) {
  const g = res.geometry, out = [g.riser];
  for (const st of [g.unbraced, g.braced, g.full]) {
    for (const l of st.limbs) out.push(l.back, l.belly);
    if (st.string) out.push(st.string);
  }
  if (withFrames && res.shot) {
    for (const f of res.shot.frames) for (const l of f.limbs) out.push(l.back);
  }
  return out;
}

export class BowView {
  constructor(canvas, tip = null) {
    this.canvas = canvas;
    this.tip = tip;
    this.box = null;
    this.hot = [];          // hoverable nodes: {px, py, text}
    this.scene = null;
    this.ro = new ResizeObserver(() => this.scene && this.draw(this.scene));
    this.ro.observe(canvas);
    if (tip) {
      canvas.addEventListener("mousemove", (e) => this.hover(e));
      canvas.addEventListener("mouseleave", () => (this.tip.hidden = true));
    }
  }

  setBox(box) { this.box = box; }

  _fit() {
    const c = this.canvas, dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight;
    if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
      c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    }
    const ctx = c.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const b = this.box, m = 10;
    const s = Math.min((w - 2 * m) / (b.x1 - b.x0), (h - 2 * m) / (b.y1 - b.y0));
    const ox = m + ((w - 2 * m) - s * (b.x1 - b.x0)) / 2 - s * b.x0;
    const oy = m + ((h - 2 * m) - s * (b.y1 - b.y0)) / 2 + s * b.y1;
    this.s = s;
    this.X = (x) => ox + s * x;
    this.Y = (y) => oy - s * y;
    return { ctx, w, h };
  }

  _line(ctx, l, color, width, dash = []) {
    if (!l || !l.x.length) return;
    ctx.beginPath();
    ctx.moveTo(this.X(l.x[0]), this.Y(l.y[0]));
    for (let i = 1; i < l.x.length; i++) ctx.lineTo(this.X(l.x[i]), this.Y(l.y[i]));
    ctx.strokeStyle = color; ctx.lineWidth = width; ctx.setLineDash(dash);
    ctx.stroke(); ctx.setLineDash([]);
  }

  _riser(ctx, r, P) {
    ctx.beginPath();
    ctx.moveTo(this.X(r.x[0]), this.Y(r.y[0]));
    for (let i = 1; i < r.x.length; i++) ctx.lineTo(this.X(r.x[i]), this.Y(r.y[i]));
    ctx.closePath(); ctx.fillStyle = P.riser; ctx.fill();
  }

  /** A limb coloured by stress: a stroke along the section mid-line, at least 4 px wide. */
  _stressLimb(ctx, limb, meta, P, label) {
    const n = limb.back.x.length;
    const mx = (i) => 0.5 * (limb.back.x[i] + limb.belly.x[i]);
    const my = (i) => 0.5 * (limb.back.y[i] + limb.belly.y[i]);
    ctx.lineCap = "round";
    for (let i = 0; i < n - 1; i++) {
      const th = Math.hypot(limb.back.x[i] - limb.belly.x[i], limb.back.y[i] - limb.belly.y[i]);
      ctx.lineWidth = Math.max(4, th * this.s);
      const rigid = meta && meta.rigid[i] && meta.rigid[i + 1];
      ctx.strokeStyle = rigid ? P.rigid : stressColor(0.5 * (limb.ratio[i] + limb.ratio[i + 1]), P);
      ctx.beginPath();
      ctx.moveTo(this.X(mx(i)), this.Y(my(i)));
      ctx.lineTo(this.X(mx(i + 1)), this.Y(my(i + 1)));
      ctx.stroke();
    }
    ctx.lineCap = "butt";
    if (this.tip && meta) {
      for (let i = 0; i < n; i++) {
        const r = meta.rigid[i] ? "rigid" : `${Math.round(limb.ratio[i] * 100)} % of working limit`;
        this.hot.push({ px: this.X(mx(i)), py: this.Y(my(i)),
                        text: `${meta.name} limb · s = ${Math.round(meta.s_mm[i])} mm · ${r}${label}` });
      }
    }
  }

  /** scene: {res, kind: "static"} or {res, kind: "frame", frame} */
  draw(scene) {
    this.scene = scene;
    if (!this.box || !this.canvas.clientWidth) return;
    const P = palette();
    const { ctx, w, h } = this._fit();
    ctx.clearRect(0, 0, w, h);
    this.hot = [];
    const g = scene.res.geometry, metas = g.limbs;
    // axes cross at the pivot
    ctx.strokeStyle = P.grid; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(0, this.Y(0)); ctx.lineTo(w, this.Y(0)); ctx.stroke();
    this._riser(ctx, g.riser, P);

    if (scene.kind === "static") {
      for (const l of g.unbraced.limbs) this._line(ctx, l.back, P.axis, 1.2);
      for (const st of g.intermediate) {
        for (const l of st.limbs) this._line(ctx, l.back, P.grid, 1);
        this._line(ctx, st.string, P.grid, 1);
      }
      for (const l of g.braced.limbs) this._line(ctx, l.back, P.ink2, 1.5);
      this._line(ctx, g.braced.string, P.ink2, 1, [4, 3]);
      g.full.limbs.forEach((l, i) => this._stressLimb(ctx, l, metas[i], P, " (full draw)"));
      this._line(ctx, g.full.string, P.ink, 1.2);
      if (g.arrow_line) {
        for (const [p, c] of [[g.arrow_line.braced, P.ink2], [g.arrow_line.full, P.ink]]) {
          this._line(ctx, { x: [0, p[0]], y: [0, p[1]] }, c, 1, [2, 3]);
        }
      }
    } else {
      const f = scene.frame;
      for (const l of g.braced.limbs) this._line(ctx, l.back, P.grid, 1);
      f.limbs.forEach((l, i) => this._stressLimb(ctx, l, metas[i], P, ` at ${f.t_ms.toFixed(2)} ms`));
      this._line(ctx, f.string, P.ink, 1.2);
      this._arrow(ctx, f.arrow, P);
    }
    // pivot marker
    ctx.strokeStyle = P.ink; ctx.lineWidth = 1.5;
    const px = this.X(0), py = this.Y(0);
    ctx.beginPath(); ctx.moveTo(px - 6, py); ctx.lineTo(px + 6, py);
    ctx.moveTo(px, py - 6); ctx.lineTo(px, py + 6); ctx.stroke();
  }

  _arrow(ctx, a, P) {
    const [nock, point] = a;
    const x0 = this.X(nock[0]), y0 = this.Y(nock[1]), x1 = this.X(point[0]), y1 = this.Y(point[1]);
    ctx.strokeStyle = P.ink; ctx.fillStyle = P.ink; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.stroke();
    const ang = Math.atan2(y1 - y0, x1 - x0), L = 9;
    ctx.beginPath();
    ctx.moveTo(x1 + Math.cos(ang) * 4, y1 + Math.sin(ang) * 4);
    ctx.lineTo(x1 - Math.cos(ang - 0.4) * L, y1 - Math.sin(ang - 0.4) * L);
    ctx.lineTo(x1 - Math.cos(ang + 0.4) * L, y1 - Math.sin(ang + 0.4) * L);
    ctx.closePath(); ctx.fill();
    // fletching
    ctx.lineWidth = 2;
    for (const k of [0.04, 0.07]) {
      const fx = x0 + (x1 - x0) * k, fy = y0 + (y1 - y0) * k;
      ctx.beginPath();
      ctx.moveTo(fx - Math.cos(ang - 0.6) * 7, fy - Math.sin(ang - 0.6) * 7); ctx.lineTo(fx, fy);
      ctx.lineTo(fx - Math.cos(ang + 0.6) * 7, fy - Math.sin(ang + 0.6) * 7);
      ctx.stroke();
    }
  }

  hover(e) {
    const r = this.canvas.getBoundingClientRect();
    const x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, d2 = 24 * 24;
    for (const h of this.hot) {
      const d = (h.px - x) ** 2 + (h.py - y) ** 2;
      if (d < d2) { d2 = d; best = h; }
    }
    if (!best) { this.tip.hidden = true; return; }
    this.tip.hidden = false;
    this.tip.textContent = best.text;
    const left = Math.min(x + 14, r.width - this.tip.offsetWidth - 4);
    this.tip.style.left = `${Math.max(0, left)}px`;
    this.tip.style.top = `${y + 14}px`;
  }
}

/** Index of the last frame with t <= t_ms. */
export function frameAt(frames, t) {
  let lo = 0, hi = frames.length - 1;
  if (t <= frames[0].t_ms) return 0;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (frames[mid].t_ms <= t) lo = mid; else hi = mid - 1;
  }
  return lo;
}

/** Playback clock: maps wall time to simulation time [0, tMax] ms. */
export class Clock {
  constructor({ onTime, onState }) {
    this.onTime = onTime; this.onState = onState;
    this.tMax = 1; this.t = 0; this.duration = 5; this.playing = false; this.raf = null;
  }
  set(tMax) { this.tMax = Math.max(tMax, 1e-6); this.seek(Math.min(this.t, this.tMax)); }
  seek(t) { this.t = Math.max(0, Math.min(t, this.tMax)); this.onTime(this.t); }
  play() {
    if (this.playing) return;
    if (this.t >= this.tMax) this.t = 0;
    this.playing = true; this.onState(true);
    let last = performance.now();
    const step = (now) => {
      if (!this.playing) return;
      this.t += ((now - last) / 1000) * (this.tMax / this.duration);
      last = now;
      if (this.t >= this.tMax) { this.t = this.tMax; this.onTime(this.t); this.pause(); return; }
      this.onTime(this.t);
      this.raf = requestAnimationFrame(step);
    };
    this.raf = requestAnimationFrame(step);
  }
  pause() { this.playing = false; cancelAnimationFrame(this.raf); this.onState(false); }
  toggle() { this.playing ? this.pause() : this.play(); }
}
