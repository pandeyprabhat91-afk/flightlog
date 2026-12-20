/* Minimal dependency-free SVG line charts for FlightLog (light theme). */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const GRID = "#EDF0F4";
  const TICK = "#8B95A3";
  const MK = {
    takeoff: "#0C831F", impact: "#C92A2A", fall_start: "#C92A2A",
    crash_disarm: "#C92A2A", disarm: "#8A94A3",
  };


  const CHARTS = [];
  const NS2 = NS;

  function fmtVal(v) {
    if (v == null || !isFinite(v)) return "—";
    const a = Math.abs(v);
    if (a >= 1000) return v.toFixed(0);
    if (a >= 100) return v.toFixed(1);
    return v.toFixed(2).replace(/\.?0+$/, "");
  }

  function nearest(pts, t) {
    if (!pts.length) return null;
    let lo = 0, hi = pts.length - 1;
    while (hi - lo > 1) {
      const mid = (lo + hi) >> 1;
      if (pts[mid][0] < t) lo = mid; else hi = mid;
    }
    const a = pts[lo], b = pts[hi];
    return Math.abs(a[0] - t) <= Math.abs(b[0] - t) ? a : b;
  }

  function clearCursors() {
    CHARTS.forEach((c) => { c.cursor.setAttribute("opacity", "0"); c.tip.style.display = "none"; });
  }

  function setGlobalTime(t, source) {
    CHARTS.forEach((c) => {
      if (t < c.xmin || t > c.xmax) { c.cursor.setAttribute("opacity", "0"); return; }
      const x = c.X(t);
      c.cursor.setAttribute("x1", x);
      c.cursor.setAttribute("x2", x);
      c.cursor.setAttribute("opacity", "1");
      if (source === c) {
        let html = `<div class="ct-time">T+ ${fmtVal(t)} s</div>`;
        c.lines.forEach((l) => {
          const p = nearest(l.pts, t);
          if (p) html += `<div class="ct-row"><i style="background:${l.color || "#FC8019"}"></i>${l.name || ""}<b>${fmtVal(p[1])}</b></div>`;
        });
        c.tip.innerHTML = html;
        c.tip.style.display = "block";
        const frac = (x - c.m.l) / (760 - c.m.l - c.m.r);
        const box = c.el.getBoundingClientRect();
        const left = Math.max(4, Math.min(box.width - 170, frac * box.width + 10));
        c.tip.style.left = left + "px";
      } else {
        c.tip.style.display = "none";
      }
    });
  }

  function localX(chart, clientX) {
    const box = chart.svg.getBoundingClientRect();
    if (!box.width) return 0;
    const vb = chart.vb;
    return vb.x + ((clientX - box.left) / box.width) * vb.w;
  }

  function bindHover(chart) {
    const { svg, m } = chart;
    let dragging = null;
    svg.addEventListener("pointermove", (e) => {
      if (dragging) {
        const box = svg.getBoundingClientRect();
        if (!box.width) return;
        const dx = ((e.clientX - dragging.cx) / box.width) * chart.vb.w;
        const dy = ((e.clientY - dragging.cy) / box.height) * chart.vb.h;
        chart.vb.x = dragging.vx - dx;
        chart.vb.y = dragging.vy - dy;
        applyViewBox(chart);
        return;
      }
      const ux = localX(chart, e.clientX);
      const frac = (ux - m.l) / (760 - m.l - m.r);
      if (frac < 0 || frac > 1) { clearCursors(); return; }
      const t = chart.xmin + frac * (chart.xmax - chart.xmin);
      setGlobalTime(t, chart);
    });
    svg.addEventListener("pointerleave", clearCursors);
    svg.addEventListener("dblclick", () => {
      chart.vb = { x: 0, y: 0, w: 760, h: chart.h };
      applyViewBox(chart);
    });
    svg.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      dragging = { cx: e.clientX, cy: e.clientY, vx: chart.vb.x, vy: chart.vb.y };
      svg.setPointerCapture && svg.setPointerCapture(e.pointerId);
      svg.style.cursor = "grabbing";
    });
    const endDrag = () => { dragging = null; svg.style.cursor = ""; };
    svg.addEventListener("pointerup", endDrag);
    svg.addEventListener("pointercancel", endDrag);
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const box = svg.getBoundingClientRect();
      if (!box.width || !box.height) return;
      const ux = chart.vb.x + ((e.clientX - box.left) / box.width) * chart.vb.w;
      const uy = chart.vb.y + ((e.clientY - box.top) / box.height) * chart.vb.h;
      const k = e.deltaY > 0 ? 1.18 : 1 / 1.18;
      const nw = Math.max(120, Math.min(760, chart.vb.w * k));
      const nh = Math.max(60, Math.min(chart.h, chart.vb.h * k));
      chart.vb.x = ux - ((ux - chart.vb.x) / chart.vb.w) * nw;
      chart.vb.y = uy - ((uy - chart.vb.y) / chart.vb.h) * nh;
      chart.vb.w = nw; chart.vb.h = nh;
      applyViewBox(chart);
    }, { passive: false });
  }

  function applyViewBox(chart) {
    const vb = chart.vb;
    chart.svg.setAttribute("viewBox", `${vb.x.toFixed(1)} ${vb.y.toFixed(1)} ${vb.w.toFixed(1)} ${vb.h.toFixed(1)}`);
  }

  function seg(name, attrs) {
    const e = document.createElementNS(NS, name);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }

  function fmtT(t) {
    const s = Math.round(t || 0);
    const m = Math.floor(s / 60);
    const r = Math.abs(s % 60);
    return m > 0 ? `${m}m${String(r).padStart(2, "0")}s` : `${s}s`;
  }

  function decimals(span) {
    if (span >= 100) return 0;
    if (span >= 10) return 1;
    return 2;
  }

  function line(el, spec) {
    if (!el) return;
    el.innerHTML = "";
    const W = 760;
    const H = spec.height || 230;
    const showLegend = spec.legend !== false;
    const m = { l: 50, r: 14, t: showLegend ? 26 : 12, b: 22 };

    const lines = (spec.lines || [])
      .map((l) => {
        const ts = l.t || [];
        const vs = l.v || [];
        const pts = [];
        for (let i = 0; i < ts.length; i++) {
          if (ts[i] != null && vs[i] != null && isFinite(vs[i])) pts.push([+ts[i], +vs[i]]);
        }
        return Object.assign({}, l, { pts });
      })
      .filter((l) => l.pts.length > 0);

    const xs = [];
    const ys = [];
    lines.forEach((l) => l.pts.forEach((p) => { xs.push(p[0]); ys.push(p[1]); }));
    (spec.thresholds || []).forEach((th) => ys.push(th.y));
    (spec.markers || []).forEach((mk) => xs.push(mk.t));

    if (!xs.length) {
      el.innerHTML = '<div class="empty">no data logged</div>';
      return;
    }

    let xmin = Math.min.apply(null, xs);
    let xmax = Math.max.apply(null, xs);
    if (Array.isArray(spec.tDomain) && spec.tDomain.length === 2 && isFinite(spec.tDomain[0]) && isFinite(spec.tDomain[1]) && spec.tDomain[1] > spec.tDomain[0]) {
      xmin = spec.tDomain[0];
      xmax = spec.tDomain[1];
    }
    let ymin = Math.min.apply(null, ys);
    let ymax = Math.max.apply(null, ys);
    if (xmax === xmin) xmax = xmin + 1;
    if (ymax === ymin) { ymax += 1; ymin -= 1; }
    const padY = (ymax - ymin) * 0.09;
    ymin -= padY;
    ymax += padY;

    const X = (t) => m.l + ((t - xmin) / (xmax - xmin)) * (W - m.l - m.r);
    const Y = (v) => m.t + ((ymax - v) / (ymax - ymin)) * (H - m.t - m.b);

    const svg = seg("svg", {
      viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img", "aria-label": spec.label || "chart",
    });
    svg.style.width = "100%";
    svg.style.height = "auto";
    svg.style.display = "block";

    const MODE_COLS = ["#F07A12", "#0E8A94", "#6C4BD1", "#0C831F", "#C97A0A", "#1C6FD6"];
    (spec.modeBands || []).forEach((b, i) => {
      const x1 = Math.max(m.l, Math.min(W - m.r, X(Math.max(xmin, b.t0))));
      const x2 = Math.max(m.l, Math.min(W - m.r, X(Math.min(xmax, b.t1))));
      if (x2 - x1 < 2) return;
      svg.appendChild(seg("rect", {
        x: x1, y: m.t, width: x2 - x1, height: H - m.t - m.b,
        fill: MODE_COLS[i % MODE_COLS.length], opacity: 0.08,
      }));
      if (x2 - x1 > 34) {
        const tx = seg("text", { x: x1 + 3, y: H - m.b - 3, fill: TICK, "font-size": 8 });
        tx.textContent = b.name || "";
        svg.appendChild(tx);
      }
    });

    const nt = 4;
    const dec = decimals(ymax - ymin);
    for (let i = 0; i <= nt; i++) {
      const v = ymin + ((ymax - ymin) * i) / nt;
      const y = Y(v);
      svg.appendChild(seg("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: GRID, "stroke-width": 1 }));
      const tx = seg("text", { x: m.l - 6, y: y + 3, "text-anchor": "end", fill: TICK, "font-size": 10 });
      tx.textContent = v.toFixed(dec);
      svg.appendChild(tx);
    }
    for (let i = 0; i <= 4; i++) {
      const t = xmin + ((xmax - xmin) * i) / 4;
      const x = X(t);
      const tx = seg("text", {
        x, y: H - 5, "text-anchor": i === 0 ? "start" : i === 4 ? "end" : "middle",
        fill: TICK, "font-size": 10,
      });
      tx.textContent = fmtT(t);
      svg.appendChild(tx);
    }
    (spec.thresholds || []).forEach((th) => {
      const y = Y(th.y);
      if (y < m.t - 2 || y > H - m.b + 2) return;
      svg.appendChild(seg("line", {
        x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: th.color || "#C97A0A",
        "stroke-width": 1.3, "stroke-dasharray": "5 4",
      }));
      const tx = seg("text", { x: W - m.r, y: y - 4, "text-anchor": "end", fill: th.color || "#C97A0A", "font-size": 10 });
      tx.textContent = th.label || "";
      svg.appendChild(tx);
    });
    const labelled = new Set();
    (spec.markers || []).forEach((mk) => {
      if (mk.t < xmin || mk.t > xmax) return;
      const col = MK[mk.kind] || "#8A94A3";
      const x = X(mk.t);
      svg.appendChild(seg("line", {
        x1: x, x2: x, y1: m.t, y2: H - m.b, stroke: col, "stroke-width": 1,
        "stroke-dasharray": "3 4", opacity: 0.7,
      }));
      if (!labelled.has(mk.kind)) {
        labelled.add(mk.kind);
        const tx = seg("text", { x: x + 3, y: m.t + 9, fill: col, "font-size": 9.5 });
        tx.textContent = mk.label || mk.kind;
        svg.appendChild(tx);
      }
    });
    lines.forEach((l) => {
      const d = l.pts.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join(" ");
      const path = seg("path", {
        d, fill: "none", stroke: l.color || "#FC8019", "stroke-width": l.width || 2,
        "stroke-linejoin": "round", "stroke-linecap": "round",
      });
      if (l.dash) path.setAttribute("stroke-dasharray", l.dash);
      if (l.opacity != null) path.setAttribute("opacity", l.opacity);
      svg.appendChild(path);
    });
    const cursor = seg("line", {
      x1: 0, x2: 0, y1: m.t, y2: H - m.b, stroke: "#1B2A38", "stroke-width": 1,
      "stroke-dasharray": "3 3", opacity: 0, "pointer-events": "none", class: "fl-cursor",
    });
    svg.appendChild(cursor);
    el.appendChild(svg);

    const oldIdx = CHARTS.findIndex((c) => c.el === el);
    if (oldIdx >= 0) CHARTS.splice(oldIdx, 1);
    let tip = el.querySelector(".chart-tip");
    if (!tip) {
      tip = document.createElement("div");
      tip.className = "chart-tip";
      el.appendChild(tip);
    }
    tip.style.display = "none";
    const chart = { el, svg, xmin, xmax, X, m, lines, cursor, tip, h: H, vb: { x: 0, y: 0, w: W, h: H } };
    CHARTS.push(chart);
    bindHover(chart);

    if (showLegend) {
      const lg = document.createElement("div");
      lg.className = "legend";
      lines.forEach((l) => {
        const it = document.createElement("span");
        it.className = "legend-item";
        it.innerHTML = `<i style="background:${l.color || "#FC8019"}"></i>${l.name || ""}`;
        lg.appendChild(it);
      });
      el.appendChild(lg);
    }
  }

  window.FLChart = { line };
})();
