// bowsim workspace: design editor, results, shot playback, comparison, optimiser.
import { BowView, Clock, bbox, unionBox, geometryLines, frameAt, palette, stressLegend, css }
  from "./bowview.js";
import { plot, line, slot, vline, Cursor, resizeAll } from "./charts.js";

const $ = (s, root = document) => root.querySelector(s);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (v, d = 1) => (v == null || !Number.isFinite(+v) ? "–" : (+v).toFixed(d));
const pct = (v, d = 0) => (v == null ? "–" : (100 * v).toFixed(d));
const MAX_PINS = 4;

const S = {
  info: null, base: null, edit: freshEdit(), model: null, res: null, reqId: 0,
  tab: "results", dirty: new Set(), pins: [], jsonDirty: false,
  opt: { vars: null, objs: ["-arrow_velocity_m_s"], job: null, rows: [], result: null, timer: null },
};

function freshEdit() { return { abs: {}, width: 1, thick: {}, lower: 1, full: null }; }

// ------------------------------------------------------------------ API
async function api(path, body) {
  const init = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const r = await fetch(path, init);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const d = j.detail;
    throw new Error(Array.isArray(d) ? d.map((e) => `${e.loc}: ${e.msg}`).join("\n") : d || r.statusText);
  }
  return j;
}

function setStatus(text, cls = "") {
  const s = $("#status");
  s.textContent = text; s.className = `status ${cls}`; s.title = text;
}

// ------------------------------------------------------------------ model editing
const key = (k) => (/^\d+$/.test(k) ? +k : k);
function getPath(o, p) { return p.split(".").reduce((a, k) => (a == null ? undefined : a[key(k)]), o); }
function setPath(o, p, v) {
  const ks = p.split(".");
  let a = o;
  for (let i = 0; i < ks.length - 1; i++) { if (a[key(ks[i])] == null) a[key(ks[i])] = {}; a = a[key(ks[i])]; }
  a[key(ks.at(-1))] = v;
}
const scaleW = (w, k) => (typeof w === "object" ? { ...w, mm: w.mm.map((v) => v * k) } : w * k);
const fullBowOn = () => S.edit.full ?? (S.base.asymmetry != null);

/** The design = base model + editor changes (absolute values and scale factors). */
function derive() {
  const m = structuredClone(S.base), e = S.edit;
  m.limb.width = scaleW(m.limb.width, e.width);
  m.limb.layers.forEach((L, i) => { const k = e.thick[i] ?? 1; if (k !== 1) L.thickness = scaleW(L.thickness, k); });
  if (!fullBowOn()) m.asymmetry = null;
  else {
    m.asymmetry = m.asymmetry || { lower_limb: {}, grip_offset_mm: 0, nock_height_mm: 0 };
    m.asymmetry.lower_limb = m.asymmetry.lower_limb || {};
    const lw = m.asymmetry.lower_limb.width;
    if (lw != null) m.asymmetry.lower_limb.width = scaleW(lw, e.width * e.lower);
    else if (e.lower !== 1) m.asymmetry.lower_limb.width = scaleW(m.limb.width, e.lower);
  }
  for (const [p, v] of Object.entries(e.abs)) {
    if (!p.startsWith("asymmetry.") || fullBowOn()) setPath(m, p, v);
  }
  return m;
}

const FIELDS = {
  Draw: [["draw.brace_height_mm", "Brace height", "mm", 5], ["draw.draw_length_mm", "Draw length", "mm", 5]],
  Riser: [["riser.length_mm", "Length", "mm", 5], ["riser.setback_mm", "Setback (+ reflex)", "mm", 1],
          ["riser.limb_angle_deg", "Limb angle (+ to back)", "°", 1]],
  Arrow: [["arrow.mass_g", "Mass", "g", 1], ["arrow.nock_clamp_N", "Nock clamp", "N", 0.5]],
  Safety: [["settings.safety_factor", "Safety factor", "", 0.1]],
};

function numRow(path, label, unit, step, value, changed, disabled = false) {
  return `<div class="row"><label for="f-${path}">${label}${unit ? ` <span class="muted">[${unit}]</span>` : ""}</label>
    <input id="f-${path}" type="number" step="${step}" data-path="${path}" value="${value == null ? "" : +(+value).toFixed(4)}"
      class="${changed ? "changed" : ""}" ${disabled ? "disabled" : ""}></div>`;
}
function scaleRow(id, label, value, step = 0.01, disabled = false) {
  return `<div class="row"><label for="${id}">${label}</label>
    <input id="${id}" type="number" min="0.2" max="3" step="${step}" value="${value}"
      class="${value !== 1 ? "changed" : ""}" ${disabled ? "disabled" : ""}></div>`;
}
function matOptions(map, sel) {
  return Object.entries(map).map(([k, v]) =>
    `<option value="${k}" ${k === sel ? "selected" : ""} title="${esc(v.notes || "")}">${esc(v.name)}</option>`).join("");
}

function renderEditor() {
  const m = derive(), b = S.base, e = S.edit;
  const val = (p) => getPath(m, p);
  const chg = (p) => p in e.abs && e.abs[p] !== getPath(b, p);
  const sect = (title, inner, open = true) => `<details ${open ? "open" : ""}><summary>${title}</summary>${inner}</details>`;
  let h = `<div class="row"><label>Name</label></div>
    <input id="f-name" type="text" value="${esc(m.name)}" style="width:100%">`;
  for (const t of ["Draw", "Riser"]) h += sect(t, FIELDS[t].map(([p, l, u, s]) => numRow(p, l, u, s, val(p), chg(p))).join(""));
  // limb
  let limb = scaleRow("f-width", "Width ×", e.width);
  limb += `<div class="hint">Layers, back → belly: material and thickness ×</div>`;
  m.limb.layers.forEach((L, i) => {
    const p = `limb.layers.${i}.material`;
    limb += `<div class="layer"><span>${i}</span>
      <select data-path="${p}" class="${chg(p) ? "changed" : ""}">${matOptions(S.info.materials, L.material)}</select>
      <input type="number" step="0.05" min="0.2" max="3" data-thick="${i}" value="${e.thick[i] ?? 1}"
        class="${(e.thick[i] ?? 1) !== 1 ? "changed" : ""}" aria-label="Layer ${i} thickness factor"></div>`;
  });
  if (m.limb.siyah) limb += numRow("limb.siyah.angle_deg", "Siyah angle", "°", 1, val("limb.siyah.angle_deg"), chg("limb.siyah.angle_deg"));
  h += sect("Limb", limb);
  // string
  h += sect("String", `<div class="row"><label>Material</label>
      <select data-path="string.material" class="${chg("string.material") ? "changed" : ""}">${matOptions(S.info.string_materials, m.string.material)}</select></div>` +
    numRow("string.strands", "Strands", "", 1, m.string.strands, chg("string.strands")));
  h += sect("Arrow", FIELDS.Arrow.map(([p, l, u, s]) => numRow(p, l, u, s, val(p), chg(p))).join(""));
  h += sect("Shot", `<label class="row-check"><input type="checkbox" data-path="dynamics.enabled" ${m.dynamics.enabled ? "checked" : ""}> Simulate the shot</label>` +
    numRow("dynamics.limb_damping_ratio", "Limb damping ζ₀", "", 0.005, m.dynamics.limb_damping_ratio, chg("dynamics.limb_damping_ratio")));
  const on = fullBowOn(), a = m.asymmetry || {};
  h += sect("Full bow (asymmetric)", `<label class="row-check"><input type="checkbox" id="f-full" ${on ? "checked" : ""}> Simulate the full bow</label>
    <div class="hint">Upper and lower limb separately: tiller, off-centre grip, nocking point.</div>` +
    numRow("asymmetry.nock_height_mm", "Nock height", "mm", 1, a.nock_height_mm ?? 0, chg("asymmetry.nock_height_mm"), !on) +
    numRow("asymmetry.grip_offset_mm", "Grip offset (+ pivot up)", "mm", 5, a.grip_offset_mm ?? 0, chg("asymmetry.grip_offset_mm"), !on) +
    scaleRow("f-lower", "Lower limb width × (tiller)", e.lower, 0.01, !on), on);
  h += sect("Safety", FIELDS.Safety.map(([p, l, u, s]) => numRow(p, l, u, s, val(p), chg(p))).join(""), false);
  h += `<button id="f-reset" class="btn reset">Reset changes</button>`;
  $("#editor").innerHTML = h;
}

function onEditorInput(ev) {
  const t = ev.target, e = S.edit;
  if (t.id === "f-name") { e.abs.name = t.value; }
  else if (t.id === "f-width") { e.width = +t.value || 1; }
  else if (t.id === "f-lower") { e.lower = +t.value || 1; }
  else if (t.id === "f-full") { e.full = t.checked; renderEditor(); }
  else if (t.dataset.thick !== undefined) { e.thick[+t.dataset.thick] = +t.value || 1; }
  else if (t.dataset.path) {
    if (t.type === "number" && t.value === "") return;      // mid-edit: wait for a number
    const p = t.dataset.path;
    e.abs[p] = t.type === "checkbox" ? t.checked : t.type === "number" ? +t.value : t.value;
  } else return;
  if (t.classList && t.tagName !== "DETAILS") t.classList.add("changed");
  schedule();
}

// ------------------------------------------------------------------ running
let timer = null;
function schedule(delay = 450) { clearTimeout(timer); timer = setTimeout(run, delay); }

async function run() {
  S.model = derive();
  const id = ++S.reqId;
  setStatus("Simulating…", "busy");
  $("main").classList.add("stale");
  try {
    const res = await api("/api/simulate", { model: S.model });
    if (id !== S.reqId) return;
    S.res = res;
    setStatus(`${res.name} · ${fmt(res.elapsed_s, 1)} s`);
    ["results", "shot", "json", "plan"].forEach((t) => S.dirty.add(t));
    if (!S.opt.vars) S.dirty.add("optimise");
    renderTab(S.tab);
  } catch (err) {
    if (id === S.reqId) setStatus(err.message, "error");
  } finally {
    if (id === S.reqId) $("main").classList.remove("stale");
  }
}

function setBase(model, { keepOpt = false } = {}) {
  S.base = model; S.edit = freshEdit(); S.jsonDirty = false;
  if (!keepOpt) S.opt.vars = null;
  renderEditor();
  schedule(0);
}

// ------------------------------------------------------------------ tabs
function showTab(name) {
  document.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === name));
  document.querySelectorAll(".tab").forEach((s) => (s.hidden = s.id !== `tab-${name}`));
  S.tab = name;
  renderTab(name, true);
}

function renderTab(name, shown = false) {
  if (S.dirty.has(name)) {
    S.dirty.delete(name);
    ({ results: renderResults, shot: renderShot, compare: renderCompare,
       optimise: renderOptimise, json: renderJson, plan: renderPlan })[name]();
  } else if (name === "learn") {
    renderLearn();
  } else if (shown) {
    resizeAll($(`#tab-${name}`));
  }
}

// ------------------------------------------------------------------ results
// "?" links: each result label points at its entry in the wiki's results reference
const HELP_ALIAS = { "Max stress (static)": "max_stress_utilisation", "Max stress (shot)": "max_stress_utilisation_dynamic",
  "Nock line": "nock_angle_brace_deg", "Bow turns in hand": "bow_rotation_during_draw_deg" };
function helpKey(label) {
  if (label in HELP_ALIAS) return HELP_ALIAS[label];
  const ex = (S.info && S.info.explain) || {};
  return Object.keys(ex).find((k) => ex[k].label === label) || null;
}
function help(label) {
  const k = helpKey(label);
  if (!k) return "";
  const e = S.info.explain[k];
  return `<a class="help" href="#learn/results-reference/${k}" title="${esc(e.short)} Click for more."
    aria-label="What is ${esc(e.label)}?">?</a>`;
}
function tile(k, v, unit = "", sub = "", chip = "") {
  const key = helpKey(k), tip = key ? ` title="${esc(S.info.explain[key].short)}"` : "";
  return `<div class="tile"${tip}><div class="k">${k}${help(k)}</div><div class="v">${v}${unit ? `<small>${unit}</small>` : ""}</div>${sub ? `<div class="sub">${sub}</div>` : ""}${chip}</div>`;
}
function stressChip(r) {
  if (r == null) return "";
  return r > 1 ? `<div class="chip bad">⚠ over the limit</div>` : `<div class="chip ok">✓ within limits</div>`;
}

function renderResults() {
  const res = S.res; if (!res) return;
  const m = res.metrics, shot = m.arrow_velocity_m_s != null;
  let t = tile("Draw weight", fmt(m.draw_weight_lbf), "lbf", `${fmt(m.draw_weight_N, 0)} N at ${fmt(m.draw_length_mm, 0)} mm`) +
    tile("Stored energy", fmt(m.stored_energy_J), "J", `${fmt(m.stored_energy_ftlbf)} ft·lbf`);
  if (shot) t += tile("Arrow speed", fmt(m.arrow_velocity_m_s), "m/s", `${fmt(m.arrow_velocity_fps, 0)} ft/s`) +
    tile("Efficiency", pct(m.efficiency, 1), "%", `virtual mass ${fmt(m.virtual_mass_g)} g`);
  t += tile("Max stress", pct(m.max_stress_utilisation), "%", "of the working limit", stressChip(m.max_stress_utilisation)) +
    tile("Static quality q", fmt(m.static_quality_q, 3), "", `hump ratio ${fmt(m.hump_ratio, 3)}`) +
    tile("Stacking", fmt(m.stacking_rate_lbf_per_in, 2), "lbf/in", "over the last 2 in") +
    tile("Limb mass", fmt(m.limb_mass_g, 0), "g", "both limbs");
  if (res.full_bow) {
    t += tile("Tiller", fmt(m.tiller_mm), "mm", "upper − lower") +
      tile("Nock line", `${fmt(m.nock_angle_brace_deg)}° → ${fmt(m.nock_angle_full_draw_deg)}`, "°", "brace → full draw") +
      tile("Bow turns in hand", fmt(m.bow_rotation_during_draw_deg, 2), "°", "during the draw");
  }
  $("#tiles").innerHTML = t;
  $("#warnings").innerHTML = res.warnings.map((w) => {
    const crit = /overstress|fail|unstable|snap/i.test(w);
    return `<li class="${crit ? "critical" : ""}"><span class="icon">${crit ? "⚠" : "!"}</span><span>${esc(w)}</span></li>`;
  }).join("");

  // shape
  if (!S.bowView) S.bowView = new BowView($("#bow"), $("#bow-tip"));
  S.bowView.setBox(bbox(geometryLines(res, false)));
  S.bowView.draw({ res, kind: "static" });
  const P = palette(), rigid = res.geometry.limbs.some((l) => l.rigid.some(Boolean));
  $("#bow-legend").innerHTML =
    `<span><span class="sw" style="background:${P.axis}"></span>unbraced</span>
     <span><span class="sw" style="background:${P.ink2}"></span>braced</span>
     <span><span class="sw" style="background:${P.grid}"></span>during the draw</span>
     <span><span class="sw" style="background:${P.ink}"></span>string at full draw</span>` +
    stressLegend(P, { rigid });

  // curves
  const c = res.curves, x = c.draw_mm, ink2 = css("--text-secondary");
  const xD = x.at(-1), FD = c.force_lbf.at(-1);
  plot($("#ch-force"), [
    line(x, c.force_lbf, "draw force", slot(0), { customdata: c.force_N,
      hovertemplate: "%{y:.1f} lbf (%{customdata:.0f} N)<extra></extra>" }),
    line([x[0], xD], [0, FD], "linear reference", ink2, { line: { width: 1, dash: "dot" }, hoverinfo: "skip" }),
  ], { x: "draw [mm]", y: "force [lbf]",
       annotations: [{ x: x[0] + 0.62 * (xD - x[0]), y: 0.62 * FD, text: "linear", showarrow: false,
                       xanchor: "left", yanchor: "top", font: { size: 11, color: ink2 } }] });
  plot($("#ch-stiff"), [line(x, c.stiffness_N_per_mm, "stiffness", slot(0),
    { hovertemplate: "%{y:.3f} N/mm<extra></extra>" })], { x: "draw [mm]", y: "dF/dx [N/mm]" });
  plot($("#ch-energy"), [line(x, c.stored_energy_J, "stored energy", slot(0),
    { hovertemplate: "%{y:.2f} J<extra></extra>" })], { x: "draw [mm]", y: "energy [J]" });
  plot($("#ch-tension"), [line(x, c.string_tension_N, "string tension", slot(0),
    { hovertemplate: "%{y:.0f} N<extra></extra>" })], { x: "draw [mm]", y: "tension [N]" });
  renderLayers(res);
}

function renderLayers(res) {
  const ls = res.layer_stress, traces = [], shapes = [];
  ls.limbs.forEach((limb, li) => {
    for (const f of limb.fibres) {
      const lower = limb.name === "lower";
      traces.push(line(limb.s_mm, f.stress_MPa,
        lower ? `lower limb · L${f.layer} ${f.face}` : `L${f.layer} ${f.material} · ${f.face}`, slot(f.layer), {
          line: { dash: f.face === "back" ? "solid" : "dash", width: lower ? 1 : 2 },
          opacity: lower ? 0.55 : 1, showlegend: !lower || (f.layer === 0 && f.face === "back"),
          legendgroup: lower ? "lower" : `L${f.layer}${f.face}`,
          hovertemplate: `%{y:.1f} MPa<extra>${lower ? "lower " : ""}L${f.layer} ${f.face}</extra>`,
        }));
    }
    if (li === 0) {
      for (const [a, b] of limb.rigid_ranges_mm) {
        shapes.push({ type: "rect", x0: a, x1: b, yref: "paper", y0: 0, y1: 1, layer: "below",
                      fillcolor: css("--surface-2"), line: { width: 0 } });
      }
    }
  });
  for (const L of ls.layers) {
    for (const y of [L.limit_tension_MPa, -L.limit_compression_MPa]) {
      shapes.push({ type: "line", xref: "paper", x0: 0, x1: 1, y0: y, y1: y,
                    line: { color: slot(L.layer), width: 1, dash: "dot" } });
    }
  }
  plot($("#ch-layers"), traces, { x: "arc length from the limb root s [mm]", y: "stress [MPa]  (+ tension)",
                                  legend: true, shapes, hovermode: "x" });
  const full = res.full_bow, rows = res.metrics.layers;
  $("#layer-table").innerHTML = `<tr>${full ? "<th>Limb</th>" : ""}<th${full ? "" : ' style="text-align:left"'}>Layer</th><th style="text-align:left">Material</th>
      <th>Tension / limit [MPa]</th><th>Compression / limit [MPa]</th><th>Utilisation</th><th>Critical at s [mm]</th></tr>` +
    rows.map((r) => `<tr>${full ? `<td>${r.limb}</td>` : ""}<td${full ? "" : ' style="text-align:left"'}>${r.layer}</td><td style="text-align:left">${esc(r.material)}</td>
      <td>${fmt(r.max_tension_MPa)} / ${fmt(r.limit_tension_MPa, 0)}</td>
      <td>${fmt(r.max_compression_MPa)} / ${fmt(r.limit_compression_MPa, 0)}</td>
      <td class="${r.ok ? "" : "bad"}">${r.ok ? "" : "⚠ "}${pct(r.utilisation)} %</td><td>${fmt(r.critical_s_mm, 0)}</td></tr>`).join("");
}

// ------------------------------------------------------------------ shot
function shotTiles(m, full) {
  let t = tile("Arrow speed", fmt(m.arrow_velocity_m_s), "m/s", `${fmt(m.arrow_velocity_fps, 0)} ft/s · ${fmt(m.arrow_energy_J)} J`) +
    tile("Efficiency", pct(m.efficiency, 1), "%", "arrow energy / stored energy") +
    tile("Virtual mass", fmt(m.virtual_mass_g), "g", "Klopsteg") +
    tile("Arrow leaves at", fmt(m.exit_time_ms, 2), "ms") +
    tile("Peak string force", fmt(m.peak_string_force_N, 0), "N", `× ${fmt(m.string_force_ratio)} draw weight`) +
    tile("Peak hand recoil", fmt(m.peak_recoil_N, 0), "N", "toward the archer") +
    tile("Max stress in the shot", pct(m.max_stress_utilisation_dynamic), "%", "of the working limit",
         stressChip(m.max_stress_utilisation_dynamic)) +
    tile("Limb frequency", fmt(m.limb_frequency_hz), "Hz", "first mode, unbraced");
  if (full) {
    t += tile("Nock sideways speed", fmt(m.nock_transverse_velocity_m_s, 2), "m/s", "at arrow exit") +
      tile("Peak hand torque", fmt(m.peak_hand_torque_Nm), "N·m");
  }
  return t;
}

function renderShot() {
  const res = S.res; if (!res) return;
  const sh = res.shot;
  $("#shot-empty").hidden = !!sh; $("#shot-body").hidden = !sh;
  $("#shot-tiles").innerHTML = sh ? shotTiles(res.metrics, res.full_bow) : "";
  if (!sh) return;
  if (!S.player) {
    S.player = new BowView($("#player"), null);
    S.clock = new Clock({
      onTime: (t) => drawShotFrame(t),
      onState: (p) => { $("#play").textContent = p ? "❚❚" : "▶"; $("#play").setAttribute("aria-label", p ? "Pause" : "Play"); },
    });
    S.cursors = ["#ch-vel", "#ch-sforce", "#ch-grip", "#ch-epart"].map((s) => new Cursor($(s)));
  }
  S.clock.duration = +$("#speed").value;
  S.player.setBox(bbox(geometryLines(res, true)));
  const s = sh.series, t = s.t_ms, ex = vline(sh.t_exit_ms, " arrow leaves");
  const tl = { x: "time after release [ms]", shapes: [ex.shape], annotations: [ex.ann] };
  const charts = [
    plot($("#ch-vel"), [line(t, s.arrow_vel, "arrow velocity", slot(0), { hovertemplate: "%{y:.2f} m/s<extra></extra>" })], { ...tl, y: "m/s" }),
    plot($("#ch-sforce"), [line(t, s.string_force, "string force", slot(0), { hovertemplate: "%{y:.0f} N<extra></extra>" })], { ...tl, y: "N" }),
    plot($("#ch-grip"), [line(t, s.grip_force, "grip force", slot(0), { hovertemplate: "%{y:.0f} N<extra></extra>" })], { ...tl, y: "N" }),
    plot($("#ch-epart"), [
      ["energy_potential", "elastic (bow + string)"], ["energy_kinetic_bow", "kinetic: limbs + string"],
      ["energy_kinetic_arrow", "kinetic: arrow"], ["energy_dissipated", "dissipated"],
    ].map(([k, n], i) => ({ x: t, y: s[k], name: n, type: "scatter", mode: "lines", stackgroup: "e",
                           line: { color: slot(i), width: 1 }, hovertemplate: `%{y:.2f} J<extra>${n}</extra>` })),
      { ...tl, annotations: [], y: "J", legend: true }),
  ];
  Promise.all(charts).then(() => {
    ["#ch-vel", "#ch-sforce", "#ch-grip", "#ch-epart"].forEach((sel) => {
      const el = $(sel);
      if (!el.__seek) { el.on("plotly_click", (d) => S.clock.seek(d.points[0].x)); el.__seek = true; }
    });
    S.clock.set(sh.frames.at(-1).t_ms);
    $("#player-legend").innerHTML = stressLegend(palette(), { rigid: res.geometry.limbs.some((l) => l.rigid.some(Boolean)),
      extra: `<span><span class="sw" style="background:${palette().grid}"></span>braced</span>` });
  });
}

function drawShotFrame(t) {
  const sh = S.res && S.res.shot; if (!sh) return;
  const f = sh.frames[frameAt(sh.frames, t)];
  S.player.draw({ res: S.res, kind: "frame", frame: f });
  $("#scrub").value = Math.round((1000 * t) / S.clock.tMax);
  $("#frame-info").textContent = `t = ${t.toFixed(2)} ms · arrow ${fmt(f.arrow_velocity)} m/s · ` +
    (f.attached ? "on the string" : "arrow away");
  S.cursors.forEach((c) => c.set(t));
}

// ------------------------------------------------------------------ compare
function freeSlot() {
  for (let i = 0; i < MAX_PINS; i++) if (!S.pins.some((p) => p.slot === i)) return i;
  return -1;
}
function savePins() {
  localStorage.setItem("bowsim.pins", JSON.stringify(S.pins.map(({ name, slot: sl, model }) => ({ name, slot: sl, model }))));
  const b = $("#pin-count"); b.hidden = !S.pins.length; b.textContent = S.pins.length;
}

function pin(res, model, name) {
  const sl = freeSlot();
  if (sl < 0) { setStatus(`Compare holds ${MAX_PINS} designs: remove one first.`, "error"); return; }
  let nm = name || res.name, k = 2;
  while (S.pins.some((p) => p.name === nm)) nm = `${name || res.name} (${k++})`;
  S.pins.push({ name: nm, slot: sl, model: structuredClone(model), res });
  savePins();
  S.dirty.add("compare");
  setStatus(`Pinned “${nm}” for comparison`);
  if (S.tab === "compare") renderTab("compare");
}

const CMP = [
  ["Draw weight", "draw_weight_lbf", "lbf", 1], ["Stored energy", "stored_energy_J", "J", 1],
  ["Arrow speed", "arrow_velocity_m_s", "m/s", 1], ["Efficiency", "efficiency", "%", 1, 100],
  ["Virtual mass", "virtual_mass_g", "g", 1], ["Static quality q", "static_quality_q", "", 3],
  ["Hump ratio", "hump_ratio", "", 3], ["Stacking", "stacking_rate_lbf_per_in", "lbf/in", 2],
  ["Max stress (static)", "max_stress_utilisation", "%", 0, 100],
  ["Max stress (shot)", "max_stress_utilisation_dynamic", "%", 0, 100],
  ["Peak string force", "peak_string_force_N", "N", 0], ["Peak hand recoil", "peak_recoil_N", "N", 0],
  ["Limb mass", "limb_mass_g", "g", 0], ["String tension at brace", "string_tension_brace_N", "N", 0],
  ["Brace height", "brace_height_mm", "mm", 0], ["Draw length", "draw_length_mm", "mm", 0],
  ["Tiller", "tiller_mm", "mm", 1], ["Nock sideways speed", "nock_transverse_velocity_m_s", "m/s", 2],
  ["Peak hand torque", "peak_hand_torque_Nm", "N·m", 1],
];

function renderCompare() {
  const pins = S.pins;
  $("#compare-empty").hidden = pins.length > 0; $("#compare-body").hidden = !pins.length;
  if (S.mclock) S.mclock.pause();
  if (!pins.length) return;
  const sw = (p) => `<span class="key" style="background:${slot(p.slot)}"></span>`;
  $("#pins").innerHTML = pins.map((p, i) => {
    const m = p.res.metrics;
    return `<div class="pin"><div class="head">${sw(p)}<input value="${esc(p.name)}" data-rename="${i}" aria-label="Name"></div>
      <div class="meta">${fmt(m.draw_weight_lbf)} lbf · ${m.arrow_velocity_m_s != null ? `${fmt(m.arrow_velocity_m_s)} m/s · ` : ""}stress ${pct(m.max_stress_utilisation)} %</div>
      <div class="actions"><button class="btn btn-small" data-load="${i}">Load into editor</button>
      <button class="btn btn-small" data-unpin="${i}">Remove</button></div></div>`;
  }).join("");

  // side-by-side playback, same scale and time
  const multi = $("#multi");
  multi.style.gridTemplateColumns = `repeat(${pins.length}, minmax(0, 1fr))`;
  multi.innerHTML = pins.map((p, i) => `<div class="cell"><h4>${sw(p)}${esc(p.name)}</h4><canvas class="bow" data-cell="${i}"></canvas></div>`).join("");
  let box = null, tMax = 0;
  for (const p of pins) {
    box = unionBox(box, bbox(geometryLines(p.res, true)));
    if (p.res.shot) tMax = Math.max(tMax, p.res.shot.frames.at(-1).t_ms);
  }
  S.mviews = pins.map((p, i) => { const v = new BowView($(`canvas[data-cell="${i}"]`)); v.setBox(box); return v; });
  if (!S.mclock) {
    S.mclock = new Clock({
      onTime: (t) => drawMulti(t),
      onState: (pl) => { $("#mplay").textContent = pl ? "❚❚" : "▶"; },
    });
  }
  S.mclock.duration = 6;
  S.mclock.set(tMax || 1);
  S.mclock.seek(0);

  // overlaid curves
  const lg = { legend: true };
  plot($("#cc-force"), pins.map((p) => line(p.res.curves.draw_mm, p.res.curves.force_lbf, p.name, slot(p.slot),
    { hovertemplate: "%{y:.1f} lbf" })), { ...lg, x: "draw [mm]", y: "force [lbf]" });
  const shots = pins.filter((p) => p.res.shot);
  plot($("#cc-vel"), shots.map((p) => line(p.res.shot.series.t_ms, p.res.shot.series.arrow_vel, p.name, slot(p.slot),
    { hovertemplate: "%{y:.2f} m/s" })), { ...lg, x: "time after release [ms]", y: "arrow velocity [m/s]" });
  plot($("#cc-sforce"), shots.map((p) => line(p.res.shot.series.t_ms, p.res.shot.series.string_force, p.name, slot(p.slot),
    { hovertemplate: "%{y:.0f} N" })), { ...lg, x: "time after release [ms]", y: "string force [N]" });

  // metrics table (the table view of everything above)
  const ref = pins[0].res.metrics;
  let h = `<tr><th>Metric</th>${pins.map((p) => `<th>${sw(p)} ${esc(p.name)}</th>`).join("")}</tr>`;
  for (const [label, k, unit, d, mul = 1] of CMP) {
    const vals = pins.map((p) => p.res.metrics[k]);
    if (vals.every((v) => v == null)) continue;
    h += `<tr><td>${label}${help(label)}${unit ? ` <span class="muted">[${unit}]</span>` : ""}</td>` + vals.map((v, i) => {
      if (v == null) return "<td>–</td>";
      let delta = "";
      if (i > 0 && ref[k] != null) {
        const dv = (v - ref[k]) * mul;
        const rel = ref[k] ? ` (${dv >= 0 ? "+" : ""}${((100 * (v - ref[k])) / Math.abs(ref[k])).toFixed(0)} %)` : "";
        delta = `<span class="delta">${dv >= 0 ? "+" : "−"}${Math.abs(dv).toFixed(d)}${mul === 1 ? rel : ""}</span>`;
      }
      const bad = k.startsWith("max_stress") && v > 1;
      return `<td class="${bad ? "bad" : ""}">${bad ? "⚠ " : ""}${(v * mul).toFixed(d)}${delta}</td>`;
    }).join("") + "</tr>";
  }
  $("#compare-table").innerHTML = h;
}

function drawMulti(t) {
  S.pins.forEach((p, i) => {
    const v = S.mviews[i], sh = p.res.shot;
    if (sh) v.draw({ res: p.res, kind: "frame", frame: sh.frames[frameAt(sh.frames, t)] });
    else v.draw({ res: p.res, kind: "static" });
  });
  $("#mscrub").value = Math.round((1000 * t) / S.mclock.tMax);
  $("#mframe-info").textContent = `t = ${t.toFixed(2)} ms`;
}

async function restorePins() {
  let saved = [];
  try { saved = JSON.parse(localStorage.getItem("bowsim.pins") || "[]"); } catch { saved = []; }
  for (const s of saved.slice(0, MAX_PINS)) {
    try {
      const res = await api("/api/simulate", { model: s.model });
      S.pins.push({ name: s.name, slot: s.slot, model: s.model, res });
    } catch { /* model no longer valid: drop it */ }
  }
  savePins();
  S.dirty.add("compare");
}

// ------------------------------------------------------------------ optimise
const LABELS = {
  arrow_velocity_m_s: ["Arrow speed", "m/s"], efficiency: ["Efficiency", ""], stored_energy_J: ["Stored energy", "J"],
  static_quality_q: ["Static quality q", ""], max_stress_utilisation: ["Max stress (static)", "× limit"],
  max_stress_utilisation_dynamic: ["Max stress (shot)", "× limit"], peak_recoil_N: ["Peak hand recoil", "N"],
  peak_string_force_N: ["Peak string force", "N"], stacking_rate_lbf_per_in: ["Stacking", "lbf/in"],
  limb_mass_g: ["Limb mass", "g"], draw_weight_lbf: ["Draw weight", "lbf"], max_width_mm: ["Max width", "mm"],
};
const OBJECTIVES = ["-arrow_velocity_m_s", "-efficiency", "-stored_energy_J", "-static_quality_q",
  "max_stress_utilisation", "max_stress_utilisation_dynamic", "peak_recoil_N", "peak_string_force_N",
  "stacking_rate_lbf_per_in", "limb_mass_g"];
const mkey = (o) => o.replace(/^-/, "");
const mlabel = (k) => (LABELS[k] ? LABELS[k][0] : k);
const munit = (k) => (LABELS[k] ? LABELS[k][1] : "");

function defaultVars(m) {
  const v = [{ path: "riser.setback_mm", min: -10, max: 25, options: "" },
             { path: "riser.limb_angle_deg", min: -20, max: 10, options: "" }];
  m.limb.layers.forEach((L, i) => {
    const t = L.thickness;
    if (typeof t === "number") v.push({ path: `limb.layers.${i}.thickness`, min: +(0.5 * t).toFixed(2), max: +(1.5 * t).toFixed(2), options: "" });
    else v.push({ path: `limb.layers.${i}.thickness.mm.0`, min: +(0.6 * t.mm[0]).toFixed(2), max: +(1.5 * t.mm[0]).toFixed(2), options: "" });
  });
  const m0 = m.limb.layers[0].material, cat = S.info.materials[m0]?.category;
  if (cat && cat !== "natural") {
    v.push({ path: "limb.layers.0.material", min: "", max: "", options: `${m0}, ${m0 === "carbon_sm" ? "e_glass" : "carbon_sm"}` });
  }
  return v;
}

function renderOptimise() {
  if (!S.res) return;
  const o = S.opt;
  if (!o.vars) {
    o.vars = defaultVars(S.res.model);
    $("#opt-norm").value = Math.round(S.res.metrics.draw_weight_lbf);
  }
  $("#opt-vars").innerHTML = `<tr><th>Model path</th><th>min</th><th>max</th><th>or options (comma-separated)</th><th></th></tr>` +
    o.vars.map((v, i) => `<tr>
      <td><input data-var="${i}" data-f="path" value="${esc(v.path)}" list="paths"></td>
      <td><input data-var="${i}" data-f="min" type="number" step="any" value="${v.min}"></td>
      <td><input data-var="${i}" data-f="max" type="number" step="any" value="${v.max}"></td>
      <td><input data-var="${i}" data-f="options" value="${esc(v.options)}"></td>
      <td><button class="btn btn-small" data-delvar="${i}" aria-label="Remove">✕</button></td></tr>`).join("");
  $("#opt-objs").innerHTML = OBJECTIVES.map((ob) => {
    const k = mkey(ob), n = o.objs.indexOf(ob);
    return `<label><input type="checkbox" data-obj="${ob}" ${n >= 0 ? "checked" : ""}>
      ${mlabel(k)} <span class="muted">(${ob.startsWith("-") ? "max" : "min"})${n >= 0 ? ` #${n + 1}` : ""}</span></label>`;
  }).join("");
  if (o.rows.length) renderOptResults();
}

function buildSpec() {
  const o = S.opt, variables = {};
  for (const v of o.vars) {
    if (!v.path) continue;
    if (String(v.options).trim()) {
      variables[v.path] = { values: v.options.split(",").map((s) => s.trim()).filter(Boolean)
        .map((s) => (Number.isFinite(+s) ? +s : s)) };
    } else variables[v.path] = { min: +v.min, max: +v.max };
  }
  const cons = { braced_stable: { equals: true } };
  const num = (id) => ($(id).value === "" ? null : +$(id).value);
  if (num("#opt-smax") != null) cons.max_stress_utilisation = { max: num("#opt-smax") };
  if (num("#opt-dmax") != null) cons.max_stress_utilisation_dynamic = { max: num("#opt-dmax") };
  if (num("#opt-wmax") != null) cons.max_width_mm = { max: num("#opt-wmax") };
  if ($("#opt-lat").checked) cons.lateral_stability_ok = { equals: true };
  const spec = { base: S.model, variables, objectives: o.objs, constraints: cons,
                 normalize_draw_weight_lbf: num("#opt-norm"), budget: num("#opt-budget") || 80 };
  if ($("#opt-method").value) spec.method = $("#opt-method").value;
  return spec;
}

async function startOpt() {
  const o = S.opt;
  if (!o.objs.length) { setStatus("Choose at least one objective.", "error"); return; }
  try {
    const job = await api("/api/jobs", { kind: "optimize", spec: buildSpec() });
    Object.assign(o, { job: job.id, rows: [], result: null, spec: buildSpec(), objsRun: [...o.objs] });
    $("#opt-run").disabled = true; $("#opt-stop").disabled = false;
    $("#opt-progress").hidden = false; $("#opt-out").hidden = false;
    pollOpt();
  } catch (err) { setStatus(err.message, "error"); }
}

async function pollOpt() {
  const o = S.opt;
  clearTimeout(o.timer);
  try {
    const done = (s) => ["done", "cancelled", "error"].includes(s);
    let j = await api(`/api/jobs/${o.job}?since=${o.rows.length}`);
    if (done(j.status)) {          // final rows carry Pareto ranks: take them all again
      j = await api(`/api/jobs/${o.job}?since=0`);
      o.rows = [];
    }
    o.rows.push(...j.rows);
    o.result = j.result;
    const p = j.progress || {}, b = p.best;
    const k0 = mkey(o.objsRun[0]);
    const bestTxt = b ? ` · best ${mlabel(k0).toLowerCase()} ${fmt(b.metrics[k0], 3)} ${munit(k0)}` : "";
    const frac = p.total ? Math.min(1, (p.done || 0) / p.total) : 0;
    $("#opt-progress .bar").style.width = `${100 * frac}%`;
    $("#opt-progress .label").textContent = done(j.status)
      ? `${j.status === "error" ? `Error: ${j.error}` : j.status === "cancelled" ? "Stopped" : "Finished"}: ${o.rows.length} designs in ${fmt(j.elapsed_s, 0)} s${bestTxt}`
      : `${p.done || 0} / ${p.total || "?"} designs · ${p.feasible || 0} feasible${bestTxt} · ${fmt(j.elapsed_s, 0)} s`;
    if (S.tab === "optimise") renderOptResults(); else S.dirty.add("optimise");
    if (done(j.status)) {
      $("#opt-run").disabled = false; $("#opt-stop").disabled = true;
      return;
    }
  } catch (err) { setStatus(err.message, "error"); }
  o.timer = setTimeout(pollOpt, 1200);
}

const feasibleRow = (r) => r.status === "ok" && r.violation === 0;

function frontOf(rows, objs) {
  const F = rows.map((r) => objs.map((ob) => (ob.startsWith("-") ? -1 : 1) * r.metrics[mkey(ob)]));
  return rows.filter((_, i) => !F.some((g, j) => j !== i && g.every((v, k) => v <= F[i][k]) && g.some((v, k) => v < F[i][k])));
}

function renderOptResults() {
  const o = S.opt, rows = o.rows; if (!rows.length) return;
  const objs = o.objsRun, k0 = mkey(objs[0]), sgn = objs[0].startsWith("-") ? -1 : 1;
  const feas = rows.filter(feasibleRow), infeas = rows.filter((r) => !feasibleRow(r) && r.metrics[k0] != null);
  const axis = css("--axis");
  // progress: every design, and the best feasible so far
  let best = null; const bx = [], by = [];
  for (const r of rows) {
    if (feasibleRow(r) && r.metrics[k0] != null && (best == null || sgn * r.metrics[k0] < sgn * best)) best = r.metrics[k0];
    if (best != null) { bx.push(r.eval); by.push(best); }
  }
  const mk = (rs, name, color, hollow) => ({
    x: rs.map((r) => r.eval), y: rs.map((r) => r.metrics[k0]), name, type: "scatter", mode: "markers",
    marker: { size: 8, color: hollow ? "rgba(0,0,0,0)" : color, line: { color, width: hollow ? 1.5 : 2 } },
    hovertemplate: `design %{x}: %{y:.3f} ${munit(k0)}<extra>${name}</extra>`,
  });
  $("#opt-ch1-title").textContent = `${mlabel(k0)} of every design evaluated`;
  plot($("#opt-ch1"), [mk(infeas, "violates a constraint", axis, true), mk(feas, "feasible", slot(0), false),
    line(bx, by, "best feasible so far", css("--text-primary"), { line: { shape: "hv", width: 2 }, hoverinfo: "skip" })],
    { x: "design", y: `${mlabel(k0)} ${munit(k0) ? `[${munit(k0)}]` : ""}`, legend: true, hovermode: "closest" });
  // trade-off view
  let ka, kb;
  if (objs.length >= 2) { ka = mkey(objs[0]); kb = mkey(objs[1]); }
  else { ka = k0; kb = k0 === "max_stress_utilisation" ? "arrow_velocity_m_s" : "max_stress_utilisation"; }
  const usable = (r) => r.metrics[ka] != null && r.metrics[kb] != null;
  const front = objs.length >= 2 ? frontOf(feas.filter(usable), objs).sort((a, b) => a.metrics[ka] - b.metrics[ka]) : [];
  const sc = (rs, name, color, hollow, size = 8) => ({
    x: rs.map((r) => r.metrics[ka]), y: rs.map((r) => r.metrics[kb]), customdata: rs.map((r) => r.eval),
    name, type: "scatter", mode: "markers",
    marker: { size, color: hollow ? "rgba(0,0,0,0)" : color, line: { color, width: hollow ? 1.5 : 2 } },
    hovertemplate: `design %{customdata}<br>${mlabel(ka)} %{x:.3f}<br>${mlabel(kb)} %{y:.3f}<extra></extra>`,
  });
  const tr = [sc(infeas.filter(usable), "violates a constraint", axis, true), sc(feas.filter(usable), "feasible", slot(0), false)];
  if (front.length) {
    tr[1].marker.color = css("--text-secondary"); tr[1].marker.line.color = css("--text-secondary");
    tr.push({ ...sc(front, "Pareto front", slot(1), false, 10), mode: "lines+markers", line: { color: slot(1), width: 2 } });
  }
  $("#opt-ch2-title").textContent = objs.length >= 2 ? `Trade-off: ${mlabel(ka)} vs ${mlabel(kb)}` : `${mlabel(ka)} vs ${mlabel(kb)}`;
  plot($("#opt-ch2"), tr, { x: `${mlabel(ka)} ${munit(ka) ? `[${munit(ka)}]` : ""}`, y: `${mlabel(kb)} ${munit(kb) ? `[${munit(kb)}]` : ""}`,
                            legend: true, hovermode: "closest" });
  // table
  const list = (front.length ? front : feas.slice().sort((a, b) => sgn * (a.metrics[k0] - b.metrics[k0]))).slice(0, 12);
  const params = Object.keys(o.spec.variables);
  const stressCol = !objs.includes("max_stress_utilisation");
  $("#opt-table").innerHTML = list.length ? `<tr><th>Design</th>${objs.map((ob) => `<th>${mlabel(mkey(ob))}</th>`).join("")}
      ${stressCol ? "<th>Max stress</th>" : ""}${params.map((p) => `<th>${esc(p)}</th>`).join("")}<th>Width ×</th><th></th></tr>` +
    list.map((r) => `<tr><td>${r.eval}</td>${objs.map((ob) => `<td>${fmt(r.metrics[mkey(ob)], 3)}</td>`).join("")}
      ${stressCol ? `<td>${pct(r.metrics.max_stress_utilisation)} %</td>` : ""}
      ${params.map((p) => `<td>${typeof r.params[p] === "number" ? fmt(r.params[p], 3) : esc(r.params[p])}</td>`).join("")}
      <td>${r.width_scale ? fmt(r.width_scale, 3) : "–"}</td>
      <td><button class="btn btn-small" data-optload="${r.eval}">Load</button>
          <button class="btn btn-small" data-optpin="${r.eval}">Pin</button></td></tr>`).join("")
    : `<tr><td>No feasible design yet.</td></tr>`;
}

async function optModel(ev) { return api(`/api/jobs/${S.opt.job}/model/${ev}`); }

// ------------------------------------------------------------------ JSON
function renderJson() {
  if (!S.jsonDirty && S.res) $("#json").value = JSON.stringify(S.res.model, null, 2);
}

// ------------------------------------------------------------------ wiring
// ------------------------------------------------------------------ build plan
function planProfile() {
  const f = new FormData($("#plan-form")), p = Object.fromEntries(f.entries());
  p.budget = p.budget === "" ? null : Number(p.budget);
  localStorage.setItem("bowsim.planProfile", JSON.stringify(p));
  return p;
}
function restorePlanProfile() {
  try {
    const p = JSON.parse(localStorage.getItem("bowsim.planProfile") || "{}");
    for (const [k, v] of Object.entries(p)) { const el = $("#plan-form").elements[k]; if (el && v != null) el.value = v; }
  } catch { /* ignore a bad saved profile */ }
}
const currentModel = () => S.model || derive();

function renderPlan() {
  const stale = S.plan && S.plan.key !== JSON.stringify(currentModel());
  $("#plan-status").textContent = !S.plan ? "" :
    stale ? "The design has changed since this plan was made: make it again." : `Plan for ${S.plan.name}.`;
}

async function makePlan() {
  const model = currentModel(), btn = $("#plan-make");
  btn.disabled = true; $("#plan-status").textContent = "Making the plan…";
  try {
    const r = await api("/api/plan", { model, profile: planProfile() });
    S.plan = { key: JSON.stringify(model), name: r.data.design.name };
    const fr = $("#plan-frame");
    fr.hidden = false;
    fr.onload = () => { try { fr.style.height = fr.contentDocument.documentElement.scrollHeight + 20 + "px"; } catch { /* */ } };
    fr.srcdoc = r.html;
    renderPlan();
  } catch (err) {
    $("#plan-status").textContent = `Could not make the plan: ${err.message}`;
  } finally { btn.disabled = false; }
}

async function downloadPlan() {
  const model = currentModel(), btn = $("#plan-zip");
  btn.disabled = true; $("#plan-status").textContent = "Building the pack…";
  try {
    const r = await fetch("/api/plan", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model, profile: planProfile(), format: "zip" }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = `${(model.name || "bow").replace(/[^\w.-]+/g, "-")}-plan.zip`;
    a.click(); URL.revokeObjectURL(a.href);
    $("#plan-status").textContent = "Downloaded: plan.html, templates.pdf, cutlist.csv, plan.json, design.json.";
  } catch (err) {
    $("#plan-status").textContent = `Could not build the pack: ${err.message}`;
  } finally { btn.disabled = false; }
}

// ------------------------------------------------------------------ learn (the wiki)
// Routes: #learn/<page> and #learn/<page>/<anchor>. Links between wiki pages are
// rewritten to these by the server, so they work inside the app and on GitHub.
function learnRoute() {
  const [, page = "Home", anchor = ""] = location.hash.slice(1).split("/");
  return [decodeURIComponent(page), decodeURIComponent(anchor)];
}

async function renderLearn() {
  const [page, anchor] = learnRoute();
  const art = $("#learn-page");
  try {
    if (!S.wiki) S.wiki = { pages: await api("/api/wiki"), cache: {} };
    if (!S.wiki.cache[page]) S.wiki.cache[page] = await api(`/api/wiki/${encodeURIComponent(page)}`);
  } catch (err) {
    art.innerHTML = `<h1>Page not found</h1><p>${esc(err.message)}. <a href="#learn/Home">Back to the start</a>.</p>`;
    return;
  }
  $("#learn-nav").innerHTML = S.wiki.pages.map((p) =>
    `<a href="#learn/${p.slug}"${p.slug === page ? ' aria-current="page"' : ""}>${esc(p.title)}</a>`).join("");
  if (art.dataset.page !== page) {
    art.innerHTML = S.wiki.cache[page].html;   // rendered and escaped by the server
    art.dataset.page = page;
    document.title = `${S.wiki.cache[page].title} · bowsim`;
  }
  const el = anchor && art.querySelector(`[id="${CSS.escape(anchor)}"]`);
  art.querySelectorAll(".target").forEach((e) => e.classList.remove("target"));
  if (el) {
    const block = el.tagName === "A" ? el.parentElement : el;
    const head = el.tagName === "A" && block.previousElementSibling && /^H\d$/.test(block.previousElementSibling.tagName)
      ? block.previousElementSibling : block;
    head.classList.add("target");
    head.scrollIntoView({ block: "start" });
  } else {
    window.scrollTo(0, 0);
  }
  S.learnHash = location.hash;
}

function route() {
  if (location.hash.startsWith("#learn")) {
    if (S.tab !== "learn") { S.prevTab = S.tab; showTab("learn"); } else renderLearn();
  } else if (S.tab === "learn") {
    showTab(S.prevTab || "results");
  }
}

function bind() {
  const ed = $("#editor");
  ed.addEventListener("change", onEditorInput);
  ed.addEventListener("input", (e) => { if (e.target.type === "number" || e.target.type === "text") onEditorInput(e); });
  ed.addEventListener("click", (e) => { if (e.target.id === "f-reset") { S.edit = freshEdit(); renderEditor(); schedule(0); } });

  document.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => {
    const name = b.dataset.tab;
    if (name === "learn") { location.hash = S.learnHash || "#learn/Home"; return; }
    if (location.hash) history.pushState(null, "", location.pathname + location.search);
    showTab(name);
  }));
  window.addEventListener("hashchange", route);
  $("#plan-make").addEventListener("click", makePlan);
  $("#plan-form").addEventListener("submit", (e) => { e.preventDefault(); makePlan(); });
  $("#plan-zip").addEventListener("click", downloadPlan);
  restorePlanProfile();
  $("#example").addEventListener("change", async (e) => {
    try { setBase(await api(`/api/examples/${e.target.value}`)); } catch (err) { setStatus(err.message, "error"); }
  });
  $("#upload-btn").addEventListener("click", () => $("#upload").click());
  $("#upload").addEventListener("change", async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try {
      const m = await api("/api/validate", { model: JSON.parse(await f.text()) });
      const opt = new Option(`${f.name} (opened)`, "", true, true); opt.disabled = true;
      $("#example").add(opt);
      setBase(m);
    } catch (err) { setStatus(`Could not open ${f.name}: ${err.message}`, "error"); }
    e.target.value = "";
  });
  $("#download").addEventListener("click", () => {
    const m = S.model || derive();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(m, null, 2)], { type: "application/json" }));
    a.download = `${(m.name || "bow").replace(/[^\w.-]+/g, "_")}.json`;
    a.click(); URL.revokeObjectURL(a.href);
  });
  $("#pin").addEventListener("click", () => { if (S.res) pin(S.res, S.res.model); });
  $("#theme").addEventListener("click", () => {
    const dark = document.documentElement.dataset.theme !== "dark";
    setTheme(dark ? "dark" : "light");
    localStorage.setItem("bowsim.theme", dark ? "dark" : "light");
    ["results", "shot", "compare", "optimise"].forEach((t) => S.dirty.add(t));
    renderTab(S.tab);
  });

  // shot player
  $("#play").addEventListener("click", () => S.clock && S.clock.toggle());
  $("#scrub").addEventListener("input", (e) => { if (S.clock) { S.clock.pause(); S.clock.seek((e.target.value / 1000) * S.clock.tMax); } });
  $("#speed").addEventListener("change", (e) => { if (S.clock) S.clock.duration = +e.target.value; });
  $("#mplay").addEventListener("click", () => S.mclock && S.mclock.toggle());
  $("#mscrub").addEventListener("input", (e) => { if (S.mclock) { S.mclock.pause(); S.mclock.seek((e.target.value / 1000) * S.mclock.tMax); } });
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || /INPUT|SELECT|TEXTAREA|BUTTON/.test(e.target.tagName)) return;
    const c = S.tab === "shot" ? S.clock : S.tab === "compare" ? S.mclock : null;
    if (c) { e.preventDefault(); c.toggle(); }
  });

  // compare
  $("#pins").addEventListener("click", async (e) => {
    const t = e.target;
    if (t.dataset.unpin !== undefined) {
      S.pins.splice(+t.dataset.unpin, 1); savePins(); renderCompare();
    } else if (t.dataset.load !== undefined) {
      setBase(structuredClone(S.pins[+t.dataset.load].model)); showTab("results");
    }
  });
  $("#pins").addEventListener("change", (e) => {
    if (e.target.dataset.rename !== undefined) { S.pins[+e.target.dataset.rename].name = e.target.value; savePins(); renderCompare(); }
  });

  // optimiser
  const tab = $("#tab-optimise");
  tab.addEventListener("input", (e) => {
    const t = e.target;
    if (t.dataset.var !== undefined) S.opt.vars[+t.dataset.var][t.dataset.f] = t.value;
  });
  tab.addEventListener("change", (e) => {
    const t = e.target;
    if (t.dataset.obj) {
      const o = S.opt;
      o.objs = t.checked ? [...o.objs, t.dataset.obj] : o.objs.filter((x) => x !== t.dataset.obj);
      renderOptimise();
    }
  });
  tab.addEventListener("click", async (e) => {
    const t = e.target;
    if (t.dataset.delvar !== undefined) { S.opt.vars.splice(+t.dataset.delvar, 1); renderOptimise(); }
    else if (t.id === "opt-addvar") { S.opt.vars.push({ path: "", min: "", max: "", options: "" }); renderOptimise(); }
    else if (t.id === "opt-run") startOpt();
    else if (t.id === "opt-stop") { await api(`/api/jobs/${S.opt.job}/cancel`, {}); $("#opt-stop").disabled = true; }
    else if (t.dataset.optload) {
      try { setBase(await optModel(t.dataset.optload), { keepOpt: true }); showTab("results"); } catch (err) { setStatus(err.message, "error"); }
    } else if (t.dataset.optpin) {
      try {
        setStatus("Simulating the design to pin…", "busy");
        const m = await optModel(t.dataset.optpin);
        pin(await api("/api/simulate", { model: m }), m, `design ${t.dataset.optpin}`);
      } catch (err) { setStatus(err.message, "error"); }
    }
  });

  // JSON
  $("#json").addEventListener("input", () => (S.jsonDirty = true));
  $("#json-apply").addEventListener("click", async () => {
    $("#json-err").textContent = "";
    try {
      const m = await api("/api/validate", { model: JSON.parse($("#json").value) });
      setBase(m);
    } catch (err) { $("#json-err").textContent = err.message; }
  });
}

function datalist() {
  const paths = ["riser.setback_mm", "riser.limb_angle_deg", "riser.length_mm", "draw.brace_height_mm",
    "draw.draw_length_mm", "arrow.mass_g", "string.strands", "string.material", "limb.siyah.angle_deg",
    "limb.siyah.length_mm", "asymmetry.nock_height_mm", "asymmetry.grip_offset_mm"];
  const d = document.createElement("datalist"); d.id = "paths";
  d.innerHTML = paths.map((p) => `<option value="${p}">`).join("");
  document.body.appendChild(d);
}

function setTheme(t) {
  document.documentElement.dataset.theme = t;
  $("#theme").textContent = t === "dark" ? "Light" : "Dark";
}

async function main() {
  const saved = localStorage.getItem("bowsim.theme");
  setTheme(saved || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  bind(); datalist();
  try {
    S.info = await api("/api/info");
  } catch (err) { setStatus(`Cannot reach the bowsim server: ${err.message}`, "error"); return; }
  $("#version").textContent = S.info.version;
  const ex = S.info.examples, first = ex.includes("glass_recurve") ? "glass_recurve" : ex[0];
  $("#example").innerHTML = ex.map((e) => `<option ${e === first ? "selected" : ""}>${e}</option>`).join("");
  if (!first) { setStatus("No example designs found: open a bow JSON.", "error"); return; }
  setBase(await api(`/api/examples/${first}`));
  restorePins();
  if (location.hash.startsWith("#learn")) route();
}

main();
