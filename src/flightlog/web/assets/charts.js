/* Minimal dependency-free SVG line charts for FlightLog. */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";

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

  function nice(v) {
    const a = Math.abs(v);
    if (a >= 100) return 0;
    if (a >= 10) return 1;
    return 2;
  }

  function line(el, spec) {
    if (!el) return;
    el.innerHTML = "";
    const W = 760;
    const H = spec.height || 220;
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
    let ymin = Math.min.apply(null, ys);
    let ymax = Math.max.apply(null, ys);
    if (spec.xmin != null) xmin = spec.xmin;
    if (spec.xmax != null) xmax = spec.xmax;
    if (xmax === xmin) xmax = xmin + 1;
    if (ymax === ymin) { ymax += 1; ymin -= 1; }
    const padY = (ymax - ymin) * 0.08;
    ymin -= padY;
    ymax += padY;
    if (spec.y0 != null) ymin = Math.min(ymin, spec.y0);

    const X = (t) => m.l + ((t - xmin) / (xmax - xmin)) * (W - m.l - m.r);
    const Y = (v) => m.t + ((ymax - v) / (ymax - ymin)) * (H - m.t - m.b);

    const svg = seg("svg", {
      viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
      "aria-label": spec.label || "chart",
    });
    svg.style.width = "100%";
    svg.style.height = "auto";
    svg.style.display = "block";

    // y grid + labels
    const nt = 4;
    const dec = nice((ymax - ymin) / nt);
    for (let i = 0; i <= nt; i++) {
      const v = ymin + ((ymax - ymin) * i) / nt;
      const y = Y(v);
      svg.appendChild(seg("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: "#22303F", "stroke-width": 1 }));
      const tx = seg("text", { x: m.l - 6, y: y + 3, "text-anchor": "end", fill: "#7C8EA0", "font-size": 10 });
      tx.textContent = v.toFixed(dec);
      svg.appendChild(tx);
    }
    // x ticks
    for (let i = 0; i <= 4; i++) {
      const t = xmin + ((xmax - xmin) * i) / 4;
      const x = X(t);
      const tx = seg("text", {
        x, y: H - 6, "text-anchor": i === 0 ? "start" : i === 4 ? "end" : "middle",
        fill: "#7C8EA0", "font-size": 10,
      });
      tx.textContent = fmtT(t);
      svg.appendChild(tx);
    }
    // thresholds
    (spec.thresholds || []).forEach((th) => {
      const y = Y(th.y);
      if (y < m.t - 2 || y > H - m.b + 2) return;
      svg.appendChild(seg("line", {
        x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: th.color || "#F2A93B",
        "stroke-width": 1.2, "stroke-dasharray": "5 4",
      }));
      const tx = seg("text", { x: W - m.r, y: y - 3, "text-anchor": "end", fill: th.color || "#F2A93B", "font-size": 10 });
      tx.textContent = th.label || "";
      svg.appendChild(tx);
    });
    // event markers
    const mkColors = { takeoff: "#3DD68C", impact: "#E5484D", fall_start: "#E5484D", crash_disarm: "#E5484D", disarm: "#8FA0B0" };
    const labelled = new Set();
    (spec.markers || []).forEach((mk) => {
      if (mk.t < xmin || mk.t > xmax) return;
      const col = mkColors[mk.kind] || "#8FA0B0";
      const x = X(mk.t);
      svg.appendChild(seg("line", {
        x1: x, x2: x, y1: m.t, y2: H - m.b, stroke: col, "stroke-width": 1,
        "stroke-dasharray": "3 4", opacity: 0.75,
      }));
      if (!labelled.has(mk.kind)) {
        labelled.add(mk.kind);
        const tx = seg("text", { x: x + 3, y: m.t + 9, fill: col, "font-size": 9.5 });
        tx.textContent = mk.label || mk.kind;
        svg.appendChild(tx);
      }
    });
    // data lines
    lines.forEach((l) => {
      const d = l.pts
        .map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`)
        .join(" ");
      const path = seg("path", {
        d, fill: "none", stroke: l.color || "#3FB6C9", "stroke-width": l.width || 2,
        "stroke-linejoin": "round", "stroke-linecap": "round",
      });
      if (l.dash) path.setAttribute("stroke-dasharray", l.dash);
      if (l.opacity != null) path.setAttribute("opacity", l.opacity);
      svg.appendChild(path);
    });

    el.appendChild(svg);

    if (showLegend) {
      const lg = document.createElement("div");
      lg.className = "legend";
      lines.forEach((l) => {
        const it = document.createElement("span");
        it.className = "legend-item";
        it.innerHTML = `<i style="background:${l.color || "#3FB6C9"}"></i>${l.name || ""}`;
        lg.appendChild(it);
      });
      el.appendChild(lg);
    }
  }

  window.FLChart = { line };
})();
