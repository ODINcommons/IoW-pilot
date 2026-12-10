// Plotly helpers: theme from CSS roles, line charts with a unified crosshair
// tooltip, and a cheap time cursor drawn over a chart (no re-layout per frame).
import { css } from "./bowview.js";

export const slot = (i) => css(`--series-${(i % 4) + 1}`);

const CONFIG = {
  displaylogo: false, responsive: true, displayModeBar: "hover",
  modeBarButtonsToRemove: ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
};

export function baseLayout(o = {}) {
  const ink2 = css("--text-secondary"), grid = css("--grid"), axis = css("--axis");
  const ax = (title, extra = {}) => ({
    title: { text: title, font: { size: 12, color: ink2 }, standoff: 6 },
    gridcolor: grid, linecolor: axis, zeroline: false, ticks: "", automargin: true,
    tickfont: { size: 11, color: ink2 }, ...extra,
  });
  return {
    paper_bgcolor: css("--surface-1"), plot_bgcolor: css("--surface-1"),
    font: { family: 'system-ui, -apple-system, "Segoe UI", sans-serif', color: ink2, size: 12 },
    margin: { l: 50, r: 14, t: o.legend ? 28 : o.annotations && o.annotations.some((a) => a && a.yref === "paper") ? 20 : 8, b: 38 },
    xaxis: ax(o.x || "", o.xaxis), yaxis: ax(o.y || "", o.yaxis),
    hovermode: o.hovermode || "x unified",
    hoverlabel: { bgcolor: css("--surface-1"), bordercolor: css("--border"),
                  font: { color: css("--text-primary"), size: 12 } },
    showlegend: !!o.legend,
    legend: { orientation: "h", x: 0, y: 1.02, yanchor: "bottom", font: { size: 11.5 },
              bgcolor: "rgba(0,0,0,0)" },
    shapes: o.shapes || [], annotations: o.annotations || [],
  };
}

export function line(x, y, name, color, extra = {}) {
  const { line: l = {}, ...rest } = extra;
  return { x, y, name, type: "scatter", mode: "lines", line: { color, width: 2, ...l }, ...rest };
}

export function plot(el, traces, layoutOpts = {}) {
  const lay = baseLayout(layoutOpts);
  return Plotly.react(el, traces, lay, CONFIG);
}

export function vline(x, label) {
  return {
    shape: { type: "line", x0: x, x1: x, yref: "paper", y0: 0, y1: 1,
             line: { color: css("--axis"), width: 1 } },
    ann: label ? { x, yref: "paper", y: 1, text: label, showarrow: false, xanchor: "left",
                   yanchor: "bottom", font: { size: 11, color: css("--text-secondary") } } : null,
  };
}

/** Time cursor: a 1 px overlay line positioned from the chart's own x scale. */
export class Cursor {
  constructor(el) {
    this.el = el;
    this.line = document.createElement("div");
    Object.assign(this.line.style, { position: "absolute", top: "0", width: "1px",
      background: css("--text-primary"), pointerEvents: "none", display: "none" });
    el.style.position = "relative";
    el.appendChild(this.line);
  }
  set(x) {
    const fl = this.el._fullLayout;
    if (!fl || !fl.xaxis || !fl.xaxis.l2p) return;
    if (!this.line.isConnected) this.el.appendChild(this.line);
    const xa = fl.xaxis, ya = fl.yaxis;
    const px = fl.margin.l + xa.l2p(x);
    if (px < fl.margin.l || px > fl.margin.l + xa._length) { this.line.style.display = "none"; return; }
    this.line.style.background = css("--text-primary");
    Object.assign(this.line.style, { display: "block", left: `${px}px`,
      top: `${fl.margin.t}px`, height: `${ya._length}px` });
  }
}

export function resizeAll(root) {
  root.querySelectorAll(".js-plotly-plot").forEach((el) => Plotly.Plots.resize(el));
}
