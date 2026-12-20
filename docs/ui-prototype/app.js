(function () {
  "use strict";
  const D = window.FL_DATA;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtT = (s) => {
    s = Math.max(0, Math.round(s || 0));
    const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = Math.abs(s % 60);
    if (h) return h + "h " + String(m).padStart(2, "0") + "m";
    if (m) return m + "m " + String(r).padStart(2, "0") + "s";
    return r + "s";
  };
  const fmt = (v, d) => (v == null || !isFinite(v) ? "—" : Number(v).toFixed(d == null ? 1 : d));
  const fmtInt = (v) => (v == null || !isFinite(v) ? "—" : Math.round(v).toLocaleString());
  const stLabel = (s) => String(s || "UNKNOWN").toUpperCase();

  const P = {
    "overview": '<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>',
    "systems": '<path d="M12 3 4 7.5v9L12 21l8-4.5v-9z"/><path d="M4 7.5 12 12l8-4.5M12 12v9"/>',
    "timeline": '<path d="M3 12h4l2.5-7 4 14 2.5-7h5"/>',
    "evidence": '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="m8 12 2.5 2.5L16 9"/>',
    "report": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/>',
    "compare": '<path d="M8 4v16M16 4v16M4 8h8M12 16h8"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/>',
    "play": '<path d="m8 5 11 7-11 7z"/>',
    "pause": '<path d="M8 5v14M16 5v14"/>',
    "gps": '<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
    "rc": '<path d="M5 12a10 10 0 0 1 14 0"/><path d="M8.5 15.5a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1.2" fill="currentColor" stroke="none"/>',
    "power": '<rect x="2" y="7" width="17" height="10" rx="2"/><path d="M22 10.5v3"/><path d="M11 8.5 9 12h2.5L10 15.5"/>',
    "propulsion": '<circle cx="12" cy="12" r="2"/><path d="M12 9.6c0-3 .8-5 2.6-5 1.7 0 2 3.6-.6 5M14.4 12c3 0 5 .8 5 2.6 0 1.7-3.6 2-5-.6M12 14.4c0 3-.8 5-2.6 5-1.7 0-2-3.6.6-5M9.6 12c-3 0-5-.8-5-2.6 0-1.7 3.6-2 5 .6"/>',
    "vibration": '<path d="M2 12h3l1.6-4 3 9 2.2-13 2.4 10 1.4-2H22"/>',
    "attitude": '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5 13 13l-4.5 2.5L11 11z"/>',
    "flight": '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
    "integrity": '<path d="M12 3l7 3v5.2c0 4.4-3 7.8-7 9.8-4-2-7-5.4-7-9.8V6z"/><path d="m9 12 2.2 2.2L15.5 9.5"/>',
    "power_sys": '<rect x="2" y="7" width="17" height="10" rx="2"/><path d="M22 10.5v3"/>',
    "upload": '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/>',
    "file": '<path d="M6 2h8l5 5v15H6z"/><path d="M14 2v5h5"/>',
    "bundle": '<path d="M4 7h16v13H4z"/><path d="M4 7l2-4h12l2 4M9 12h6"/>',
    "html": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m8 9-3 3 3 3M13 9l3 3-3 3"/>',
    "close": '<path d="M6 6l12 12M18 6 6 18"/>',
    "jump": '<path d="M4 12h16"/><path d="m14 6 6 6-6 6"/>'
  };
  const ico = (name, cls) => `<span class="ic ${cls || ""}"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || P.overview}</svg></span>`;
  $$("[data-ic]").forEach((e) => { e.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[e.getAttribute("data-ic")] || ""}</svg>`; });

  const state = { view: "overview", system: "navigation", time: 1909, playing: false, timer: null };

  /* ---------- chart helpers ---------- */
  const C = { blue: "#2457C5", blue2: "#5B86DD", green: "#237A4B", amber: "#94600F", red: "#B23A32", violet: "#6B5AA6", slate: "#8C99A3", teal: "#2B7A78" };
  function chartSVG(lines, opt) {
    opt = opt || {};
    const W = 720, H = opt.h || 170, m = { l: 42, r: 10, t: 12, b: 20 };
    const ls = (lines || []).map((l) => {
      const ts = [], vs = [];
      if (l.t && l.v) for (let i = 0; i < Math.min(l.t.length, l.v.length); i++) {
        if (l.t[i] != null && l.v[i] != null) { ts.push(+l.t[i]); vs.push(+l.v[i]); }
      }
      return Object.assign({}, l, { ts, vs });
    }).filter((l) => l.ts.length > 1);
    if (!ls.length) return `<div style="color:var(--faint);font:10px var(--mono);padding:12px">No data logged</div>`;
    let xmin = opt.xmin != null ? opt.xmin : Infinity, xmax = opt.xmax != null ? opt.xmax : -Infinity;
    if (xmin === Infinity) ls.forEach((l) => l.ts.forEach((t) => { xmin = Math.min(xmin, t); xmax = Math.max(xmax, t); }));
    if (xmax <= xmin) xmax = xmin + 1;
    const ys = [];
    ls.forEach((l) => l.vs.forEach((v) => { if (l.ts.indexOf) ys.push(v); }));
    (opt.ylines || []).forEach((y) => ys.push(y));
    let ymin = Math.min.apply(null, ys), ymax = Math.max.apply(null, ys);
    if (!isFinite(ymin) || !isFinite(ymax)) { ymin = 0; ymax = 1; }
    if (ymax === ymin) { ymax += 1; ymin -= 1; }
    const pad = (ymax - ymin) * 0.08; ymin -= pad; ymax += pad;
    const X = (t) => m.l + ((t - xmin) / (xmax - xmin)) * (W - m.l - m.r);
    const Y = (v) => m.t + ((ymax - v) / (ymax - ymin)) * (H - m.t - m.b);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(opt.label || "chart")}">`;
    for (let i = 0; i <= 3; i++) {
      const v = ymin + ((ymax - ymin) * i) / 3, y = Y(v);
      s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="#E7ECE9" stroke-width="1"/>`;
      s += `<text x="${m.l - 5}" y="${y + 3}" text-anchor="end" fill="#7E8B94" font-size="9.5" font-family="IBM Plex Mono,monospace">${v.toFixed(Math.abs(ymax - ymin) > 50 ? 0 : 1)}</text>`;
    }
    for (let i = 0; i <= 3; i++) {
      const t = xmin + ((xmax - xmin) * i) / 3, x = X(t);
      s += `<text x="${x}" y="${H - 5}" text-anchor="${i === 0 ? "start" : i === 3 ? "end" : "middle"}" fill="#7E8B94" font-size="9.5" font-family="IBM Plex Mono,monospace">${fmtT(t)}</text>`;
    }
    (opt.thresholds || []).forEach((th) => {
      if (th.y < ymin || th.y > ymax) return;
      const y = Y(th.y);
      s += `<line x1="${m.l}" x2="${W - m.r}" y1="${y}" y2="${y}" stroke="${th.color || C.amber}" stroke-width="1" stroke-dasharray="4 3"/>`;
      s += `<text x="${W - m.r}" y="${y - 3}" text-anchor="end" fill="${th.color || C.amber}" font-size="9" font-family="IBM Plex Mono,monospace">${esc(th.label || "")}</text>`;
    });
    ls.forEach((l) => {
      const d = l.ts.map((t, i) => (i ? "L" : "M") + X(t).toFixed(1) + " " + Y(l.vs[i]).toFixed(1)).join(" ");
      s += `<path d="${d}" fill="none" stroke="${l.color || C.blue}" stroke-width="${l.width || 1.7}" stroke-linejoin="round" stroke-linecap="round"/>`;
    });
    if (opt.time != null && opt.time >= xmin && opt.time <= xmax) {
      const x = X(opt.time);
      s += `<line x1="${x}" x2="${x}" y1="${m.t}" y2="${H - m.b}" stroke="${C.blue}" stroke-width="1" stroke-dasharray="3 3"/>`;
    }
    s += "</svg>";
    return s;
  }
  function legend(items) {
    return `<div style="display:flex;gap:12px;flex-wrap:wrap;margin-top:6px;font:9px var(--mono);color:var(--muted)">` + items.map((it) => `<span><i style="display:inline-block;width:8px;height:8px;border-radius:2px;background:${it.color};margin-right:4px"></i>${esc(it.name)}</span>`).join("") + "</div>";
  }
  function modeBands() {
    const span = D.meta.span || 1;
    const modes = (D.modes || []).slice().sort((a, b) => a.t - b.t);
    const out = [];
    const cols = ["#2457C5", "#5B86DD", "#237A4B", "#94600F", "#6B5AA6", "#8C99A3"];
    let i = 0;
    for (const m of modes) {
      const end = i + 1 < modes.length ? modes[i + 1].t : span;
      if (end > m.t) out.push({ t0: m.t, t1: end, name: m.name || m.text || "MODE", color: cols[out.length % cols.length] });
      i++;
    }
    return out;
  }
  function localTrack() {
    const tr = D.track, home = tr.home || { lat: tr.lat[0], lng: tr.lng[0] };
    const kx = 111320 * Math.cos(home.lat * Math.PI / 180), ky = 110540;
    const pts = [];
    for (let i = 0; i < tr.t.length; i++) {
      if (tr.lat[i] == null || tr.lng[i] == null) continue;
      pts.push({ x: (tr.lng[i] - home.lng) * kx, y: (tr.lat[i] - home.lat) * ky, t: tr.t[i], rel: tr.rel[i], spd: tr.spd[i], lat: tr.lat[i], lng: tr.lng[i] });
    }
    const dists = pts.map((p) => Math.hypot(p.x, p.y)).sort((a, b) => a - b);
    const p95 = dists[Math.floor(dists.length * 0.95)] || 1;
    const cut = Math.max(2000, p95 * 3);
    const inl = pts.filter((p) => Math.hypot(p.x, p.y) <= cut);
    return { pts: inl.length > 10 ? inl : pts, omitted: pts.length - (inl.length > 10 ? inl.length : pts.length), cut };
  }
  function mapSVG(opt) {
    opt = opt || {};
    const lt = opt.track || localTrack();
    const pts = lt.pts;
    const home = { x: 0, y: 0 };
    const mission = (D.mission || []).filter((m) => m.lat != null && m.lng != null).map((m) => ({
      ...m, x: (m.lng - D.track.home.lng) * 111320 * Math.cos(D.track.home.lat * Math.PI / 180), y: (m.lat - D.track.home.lat) * 110540
    }));
    const W = opt.w || 720, H = opt.h || 310, pad = 30;
    const xs = pts.map((p) => p.x).concat(mission.map((m) => m.x), [0]);
    const ys = pts.map((p) => p.y).concat(mission.map((m) => m.y), [0]);
    let minx = Math.min.apply(null, xs), maxx = Math.max.apply(null, xs), miny = Math.min.apply(null, ys), maxy = Math.max.apply(null, ys);
    if (maxx - minx < 10) { minx -= 10; maxx += 10; }
    if (maxy - miny < 10) { miny -= 10; maxy += 10; }
    const sc = Math.min((W - 2 * pad) / (maxx - minx), (H - 2 * pad) / (maxy - miny));
    const ox = pad + ((W - 2 * pad) - (maxx - minx) * sc) / 2, oy = pad + ((H - 2 * pad) - (maxy - miny) * sc) / 2;
    const X = (x) => ox + (x - minx) * sc, Y = (y) => H - oy - (y - miny) * sc;
    const cols = ["#9DB7F0", "#5B86DD", "#2457C5", "#4C4AA8", "#8C99A3"];
    const rels = pts.map((p) => p.rel).filter((v) => v != null).sort((a, b) => a - b);
    const lo = rels[Math.floor(rels.length * 0.02)] || 0, hi = rels[Math.floor(rels.length * 0.98)] || 1;
    const bucket = (p) => p.rel == null ? 2 : Math.max(0, Math.min(4, Math.floor(((p.rel - lo) / Math.max(1, hi - lo)) * 5)));
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Flight track map">`;
    s += `<rect x="${pad}" y="${pad}" width="${W - 2 * pad}" height="${H - 2 * pad}" fill="#F7F9F8" stroke="#E3E9E6"/>`;
    for (let i = 1; i < 4; i++) {
      s += `<line x1="${pad}" x2="${W - pad}" y1="${pad + ((H - 2 * pad) * i / 4)}" y2="${pad + ((H - 2 * pad) * i / 4)}" stroke="#E9EEEC"/>`;
      s += `<line y1="${pad}" y2="${H - pad}" x1="${pad + ((W - 2 * pad) * i / 4)}" x2="${pad + ((W - 2 * pad) * i / 4)}" stroke="#E9EEEC"/>`;
    }
    for (let i = 1; i < pts.length; i++) {
      const a = pts[i - 1], b = pts[i];
      s += `<line x1="${X(a.x).toFixed(1)}" y1="${Y(a.y).toFixed(1)}" x2="${X(b.x).toFixed(1)}" y2="${Y(b.y).toFixed(1)}" stroke="${cols[bucket(b)]}" stroke-width="2.1" stroke-linecap="round"/>`;
    }
    mission.forEach((m) => {
      s += `<g><rect x="${(X(m.x) - 5).toFixed(1)}" y="${(Y(m.y) - 5).toFixed(1)}" width="10" height="10" rx="2" fill="#fff" stroke="#2457C5" stroke-width="1.3"/><text x="${(X(m.x) + 7).toFixed(1)}" y="${(Y(m.y) + 3).toFixed(1)}" font-size="9.5" fill="#2457C5" font-family="IBM Plex Mono,monospace">${esc(m.num)}</text></g>`;
    });
    s += `<circle cx="${X(0).toFixed(1)}" cy="${Y(0).toFixed(1)}" r="4" fill="#237A4B" stroke="#fff" stroke-width="1.5"/>`;
    if (opt.time != null) {
      let best = pts[0], bd = 1e30;
      pts.forEach((p) => { const d = Math.abs(p.t - opt.time); if (d < bd) { bd = d; best = p; } });
      s += `<circle cx="${X(best.x).toFixed(1)}" cy="${Y(best.y).toFixed(1)}" r="7" fill="none" stroke="#2457C5" stroke-width="1.5"/><circle cx="${X(best.x).toFixed(1)}" cy="${Y(best.y).toFixed(1)}" r="2.5" fill="#2457C5"/>`;
    }
    s += `<text x="${W - pad - 6}" y="${pad + 14}" text-anchor="end" font-size="9.5" fill="#52616B" font-family="IBM Plex Mono,monospace">N</text>`;
    s += `<path d="M${W - pad - 20} ${pad + 22} v-12 m-4 5 4-5 4 5" fill="none" stroke="#52616B" stroke-width="1"/>`;
    s += `<text x="${pad + 6}" y="${H - pad - 6}" font-size="9.5" fill="#52616B" font-family="IBM Plex Mono,monospace">${fmtInt(lt.omitted)} outlying fix(es) omitted from scale</text>`;
    s += "</svg>";
    return { svg: s, omitted: lt.omitted };
  }

  /* ---------- shared pieces ---------- */
  const statusTag = (st, text) => `<span class="status ${String(st || "unknown").toLowerCase()}">${esc(text || stLabel(st))}</span>`;
  const checksCount = (sys) => Object.entries(sys.counts).filter(([k, v]) => v > 0 && k !== "PASS").map(([k, v]) => `${v} ${k.toLowerCase()}`).join(" · ") || "all pass";
  const sysIcon = (id) => ({ navigation: "gps", rc: "rc", power: "power", propulsion: "propulsion", vibration: "vibration", attitude: "attitude", flight: "flight", integrity: "integrity" }[id] || "overview");

  function render() {
    $$("#nav button, #mnav button").forEach((b) => b.classList.toggle("active", b.getAttribute("data-view") === state.view));
    const main = $("#main");
    if (state.view === "overview") main.innerHTML = overviewView();
    else if (state.view === "systems") main.innerHTML = systemsView();
    else if (state.view === "timeline") main.innerHTML = timelineView();
    else if (state.view === "evidence") main.innerHTML = evidenceView();
    else if (state.view === "report") main.innerHTML = reportView();
    else main.innerHTML = compareView();
    bind();
  }

  /* ---------- Overview ---------- */
  function overviewView() {
    const d = D, k = d.kpis;
    const ms = mapSVG({ w: 720, h: 300 });
    const attn = d.findings.slice(0, 3).map((f, i) => `
      <div class="finding-item" data-find="${i}">
        <div class="fi-ic ${f.status.toLowerCase()}">${f.status === "FAIL" ? "✕" : "!"}</div>
        <div>
          <div class="fi-top"><span class="fi-title">${esc(f.title)}</span><span class="fi-tag">${esc(f.id)}</span></div>
          <div class="fi-sum">${esc(f.summary)}</div>
          <div class="fi-pills"><span class="pill">${esc(f.group_name)}</span>${f.evidence[0] ? `<span class="pill">${esc(f.evidence[0].slice(0, 42))}${f.evidence[0].length > 42 ? "…" : ""}</span>` : ""}<span class="fi-go">Inspect ›</span></div>
        </div>
      </div>`).join("");
    const tiles = d.systems.map((s) => `
      <button class="sys-tile" data-sys="${esc(s.id)}">
        <div class="st-top"><span class="st-ic">${ico(sysIcon(s.id))}</span><span class="st-name">${esc(s.name)}</span>${statusTag(s.status)}</div>
        <div class="st-reason">${esc(s.reason)}</div>
        <div class="st-meta"><span class="st-counts">${esc(checksCount(s))}</span><span class="st-counts">${s.checks.length} checks</span></div>
      </button>`).join("");
    const flightCards = d.flights.filter((f) => f.kind === "flight").map((f) => `
      <div class="flight">
        <div class="fl-top"><span class="fl-no">${f.n}</span><span class="fl-title">${esc(f.label)}</span>${statusTag(f.outcome === "landed" ? "pass" : f.outcome === "cut_off" ? "fail" : "caution", f.outcome.replace("_", " "))}</div>
        <div class="fl-facts"><div><b>${fmtT(f.duration_s)}</b><span>duration</span></div><div><b>${fmtInt(f.peak_agl_m)} m</b><span>peak AGL</span></div><div><b>${esc(f.mode || "—")}</b><span>mode</span></div></div>
      </div>`).join("");
    const bands = modeBands();
    const bandHtml = bands.map((b) => `<div class="mode-band" style="left:${(b.t0 / d.meta.span * 100).toFixed(2)}%;width:${((b.t1 - b.t0) / d.meta.span * 100).toFixed(2)}%;background:${b.color}22"></div>`).join("");
    const marks = (d.events || []).filter((e) => e.severity === "failsafe" || e.kind === "mode").slice(0, 40).map((e) => `<i style="left:${(e.t / d.meta.span * 100).toFixed(2)}%;background:${e.kind === "mode" ? "#2457C5" : "#94600F"}"></i>`).join("");
    return `
    <section class="verdict card">
      <div>
        <div class="v-top">${statusTag("fail")}<span class="v-kicker">Overall verdict</span><span class="v-notes">${d.warnings.length} notes on this log</span></div>
        <h1>${esc(d.verdict.title)}</h1>
        <p class="v-sum">${esc(d.verdict.summary)}</p>
      </div>
      <div class="facts">
        <div class="fact"><b>${fmtInt(k.peak_agl)} m</b><span>peak AGL</span></div>
        <div class="fact"><b>${fmtT(d.meta.span)}</b><span>duration</span></div>
        <div class="fact"><b>${fmt(k.lost_fix, 1)} s</b><span>GPS lost</span></div>
        <div class="fact"><b>${fmt(k.volt_min, 1)} V</b><span>min pack</span></div>
      </div>
    </section>
    <div class="overview-grid">
      <div class="card">
        <div class="card-h"><div><h3>Flight track</h3><small>${esc(d.track.source)} · ${fmtInt(d.track.count)} fixes · height above home</small></div><div class="map-tools"><button class="chip-btn active">Altitude</button><button class="chip-btn">Speed</button><button class="chip-btn">Mode</button></div></div>
        <div class="map-wrap">${ms.svg}</div>
        <div class="scrub"><div class="scrub-track">${bandHtml}<div class="scrub-marks">${marks}</div><div class="playhead" id="ov-playhead" style="left:${(state.time / d.meta.span * 100).toFixed(2)}%"></div></div>
          <div class="scrub-axis"><span>0s</span><span>${fmtT(d.meta.span / 3)}</span><span>${fmtT(d.meta.span * 2 / 3)}</span><span>${fmtT(d.meta.span)}</span></div></div>
        <div class="map-foot"><span><i style="background:#237A4B"></i>home</span><span><i style="border:1px solid #2457C5;background:#fff"></i>planned waypoint</span><span><i class="x" style="color:#B23A32">✕</i>impact</span><span class="spacer"></span><button class="btn-ghost">KML</button><button class="btn-ghost">GPX</button><button class="btn-ghost">GeoJSON</button><button class="btn-ghost">Series CSV</button></div>
      </div>
      <div class="card">
        <div class="card-h"><h3>Needs attention</h3><span class="attn-count">${d.findings.length} findings</span></div>
        ${attn}
        <div class="attn-foot"><span class="attn-count">${d.systems.filter((s) => s.status === "FAIL").length} systems failing</span><button class="link" data-view-go="systems">View all ${d.findings.length} findings ›</button></div>
      </div>
    </div>
    <div class="sys-head"><h3>System health</h3><span>${d.systems.length} systems · ${d.findings.filter((f) => f.status === "FAIL").length} fail · ${d.findings.filter((f) => f.status === "CAUTION").length} caution</span></div>
    <div class="sys-grid">${tiles}</div>
    <div class="sys-head"><h3>Flights</h3><span>${d.flights.filter((f) => f.kind === "flight").length} flights · ${fmtT(k.air_s)} airborne</span></div>
    <div class="flight-row">${flightCards}</div>
    <details class="narrative card" style="margin-top:14px"><summary>What happened</summary><p>${esc(d.narrative)}</p></details>
    `;
  }

  /* ---------- Systems ---------- */
  let currentSystem = "navigation";
  function systemCharts(id) {
    const c = D.charts;
    if (id === "navigation") {
      return [
        { title: "Satellites in view", sub: "primary receiver · 8–26 visible", svg: chartSVG([{ t: c.gps.nsats && c.gps.nsats.t, v: c.gps.nsats && c.gps.nsats.v, color: C.blue, name: "satellites" }], { h: 170, label: "satellites" }) },
        { title: "HDOP", sub: "lower is better · 0.50–1.68", svg: chartSVG([{ t: c.gps.hdop && c.gps.hdop.t, v: c.gps.hdop && c.gps.hdop.v, color: C.amber, name: "HDOP" }], { h: 170, label: "HDOP" }) }
      ];
    }
    if (id === "rc") {
      const rc = c.rc || {};
      return [{ title: "RC input channels", sub: "first four channels · µs", svg: chartSVG(Object.entries(rc).slice(0, 4).map(([k, l], i) => ({ t: l && l.t, v: l && l.v, color: [C.blue, C.teal, C.violet, C.amber][i], name: k.toUpperCase() })), { h: 190, label: "RC input" }) }];
    }
    if (id === "power") {
      return [{ title: "Pack voltage", sub: "measured · low 45 V · critical 43 V", svg: chartSVG([{ t: c.voltage.measured && c.voltage.measured.t, v: c.voltage.measured && c.voltage.measured.v, color: C.blue, name: "measured" }], { h: 180, label: "voltage", thresholds: [{ y: 45, label: "low 45 V", color: C.amber }, { y: 43, label: "critical 43 V", color: C.red }] }) }];
    }
    if (id === "propulsion") {
      return [{ title: "Motor output", sub: "strongest / mean / weakest · %", svg: chartSVG([{ t: c.motors.max && c.motors.max.t, v: c.motors.max && c.motors.max.v, color: C.amber, name: "strongest" }, { t: c.motors.mean && c.motors.mean.t, v: c.motors.mean && c.motors.mean.v, color: C.blue, name: "mean" }, { t: c.motors.min && c.motors.min.t, v: c.motors.min && c.motors.min.v, color: C.slate, name: "weakest" }], { h: 180, label: "motors", thresholds: [{ y: 90, label: "90%", color: C.red }] }) }];
    }
    if (id === "vibration") {
      const vb = c.vibe || {};
      return [{ title: "Vibration Z per IMU", sub: "m/s² · 30 concern · 60 fail", svg: chartSVG(Object.entries(vb).map(([k, l], i) => ({ t: l && l.t, v: l && l.v, color: [C.blue, C.teal, C.violet][i], name: "IMU " + k.replace("imu", "") })), { h: 180, label: "vibration", thresholds: [{ y: 30, label: "30 concern", color: C.amber }, { y: 60, label: "60 fail", color: C.red }] }), legend: [] }];
    }
    if (id === "attitude") {
      return [{ title: "Attitude", sub: "roll / pitch · degrees", svg: chartSVG([{ t: c.att.roll && c.att.roll.t, v: c.att.roll && c.att.roll.v, color: C.blue, name: "roll" }, { t: c.att.pitch && c.att.pitch.t, v: c.att.pitch && c.att.pitch.v, color: C.teal, name: "pitch" }], { h: 180, label: "attitude" }) }];
    }
    if (id === "flight") {
      return [{ title: "Altitude", sub: "baro AMSL · GPS AMSL · m", svg: chartSVG([{ t: c.alt.baro && c.alt.baro.t, v: c.alt.baro && c.alt.baro.v, color: C.blue, name: "baro AMSL" }, { t: c.alt.gps && c.alt.gps.t, v: c.alt.gps && c.alt.gps.v, color: C.teal, name: "GPS AMSL" }], { h: 180, label: "altitude" }) }];
    }
    return [{ title: "Pack voltage", sub: "measured · thresholds", svg: chartSVG([{ t: c.voltage.measured && c.voltage.measured.t, v: c.voltage.measured && c.voltage.measured.v, color: C.blue, name: "voltage" }], { h: 180, label: "voltage" }) }];
  }
  function systemsView() {
    const sys = D.systems.find((s) => s.id === currentSystem) || D.systems[0];
    const tabs = D.systems.map((s) => `<button class="tab ${s.id === sys.id ? "active" : ""}" data-sys-tab="${s.id}"><i class="${s.status.toLowerCase()}"></i>${esc(s.name)}</button>`).join("");
    const charts = systemCharts(sys.id);
    const checks = sys.checks.map((c) => `
      <div class="check-row">
        <div class="cr-top">
          <span class="status ${c.status.toLowerCase()}" style="min-width:48px;justify-content:center">${c.status === "FAIL" ? "✕ " : c.status === "CAUTION" ? "! " : c.status === "PASS" ? "✓ " : "? "}${stLabel(c.status)}</span>
          <div style="flex:1;min-width:0"><div class="cr-title">${esc(c.title)}</div><span class="cr-id">${esc(c.id)}</span><div class="cr-sum">${esc(c.summary)}</div></div>
          <button class="btn btn-ghost" data-inspect="${esc(c.id)}">Inspect ›</button>
        </div>
        ${c.evidence && c.evidence.length ? `<details class="evi"><summary>Evidence · ${c.evidence.length}</summary><ul class="cr-ev">${c.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul></details>` : ""}
      </div>`).join("");
    const metricPills = sys.id === "navigation"
      ? [["92.2%", "valid fix"], ["8–26", "satellites"], ["0.50–1.68", "HDOP"], ["170.2 s", "lost fix"]]
      : sys.id === "power"
        ? [["56.7 → 14.2 V", "pack voltage"], ["45 / 43 V", "low / critical"], ["5.04–5.20 V", "board Vcc"], ["—", "current"]]
        : sys.id === "vibration"
          ? [["195.1 m/s²", "peak vibration"], ["7,034", "IMU2 clip Δ"], ["359", "lane switches"], ["18", "EKF failsafe"]]
          : sys.id === "propulsion"
            ? [["62%", "cruise power"], ["1217 s", "≥90% saturation"], ["4", "thrust-loss msgs"], ["27%", "cruise imbalance"]]
            : [["—", "metric"], ["—", "metric"], ["—", "metric"], ["—", "metric"]];
    return `
    <div class="view-head"><div><h2>Systems</h2><p>Each subsystem gets one clear verdict, its key numbers, a chart and the evidence behind it.</p></div><button class="btn"><span>${sys.counts.FAIL || 0} fail · ${sys.counts.CAUTION || 0} caution</span></button></div>
    <div class="tabs">${tabs}</div>
    <div class="sys-layout">
      <div>
        <div class="card">
          <div class="card-h"><div style="display:flex;align-items:center;gap:9px"><span class="st-ic">${ico(sysIcon(sys.id))}</span><div><h3 style="font-size:15px">${esc(sys.name)}</h3><small>${esc(sys.reason)}</small></div></div>${statusTag(sys.status)}</div>
          <div class="metric-strip">${metricPills.map(([v, l]) => `<div class="metric"><b>${esc(v)}</b><span>${esc(l)}</span></div>`).join("")}</div>
          ${charts.map((ch) => `<div class="chart-box"><h4>${esc(ch.title)}</h4><small>${esc(ch.sub)}</small>${ch.svg}${ch.legend && ch.legend.length ? legend(ch.legend) : ""}</div>`).join("")}
        </div>
      </div>
      <div class="card">
        <div class="card-h"><h3>Checks</h3><small>${sys.checks.length} checks · ${sys.counts.FAIL} fail · ${sys.counts.PASS} pass</small></div>
        ${checks}
      </div>
    </div>`;
  }

  /* ---------- Timeline ---------- */
  function interpolate(line, t) {
    if (!line || !line.t || !line.t.length) return null;
    let best = 0, bd = 1e30;
    for (let i = 0; i < line.t.length; i++) { const d = Math.abs(line.t[i] - t); if (d < bd) { bd = d; best = i; } }
    return line.v[best];
  }
  function timelineView() {
    const span = D.meta.span;
    const t = state.time;
    const bands = modeBands();
    const ms = mapSVG({ w: 720, h: 280, time: t });
    const altVal = interpolate(D.charts.alt.baro, t);
    const gpsAlt = interpolate(D.charts.alt.gps, t);
    const spd = interpolate(D.charts.speed.ground, t);
    const spdV = interpolate(D.charts.speed.vertical, t);
    const volt = interpolate(D.charts.voltage.measured, t);
    const vibe = interpolate(D.charts.vibe.imu0 || D.charts.vibe.imu1, t);
    const events = (D.events || []).slice(0, 35).map((e) => `<div class="ev-item" data-t="${e.t}"><span class="ev-t">${fmtT(e.t)}</span><span class="ev-dot ${esc(e.severity || (e.kind === "mode" ? "mode" : ""))}"></span><span class="ev-txt">${esc(e.text)}${e.count > 1 ? " ×" + e.count : ""}</span></div>`).join("");
    const modeBar = bands.map((b) => `<div class="mode-band" style="left:${(b.t0 / span * 100).toFixed(2)}%;width:${((b.t1 - b.t0) / span * 100).toFixed(2)}%;background:${b.color}28"></div>`).join("");
    return `
    <div class="view-head"><div><h2>Timeline</h2><p>Scrub any moment and see the track, telemetry and logged events together.</p></div><span class="attn-count">${fmtT(t)} / ${fmtT(span)}</span></div>
    <div class="card">
      <div class="timeline-controls">
        <button class="play-btn" id="tl-play" aria-label="Play">${ico(state.playing ? "pause" : "play")}</button>
        <input class="tl-range" id="tl-range" type="range" min="0" max="${span}" step="0.1" value="${t}">
        <span class="tl-time" id="tl-time">T+ ${fmtT(t)}</span>
      </div>
      <div class="scrub-track" style="height:30px">${modeBar}<div class="playhead" style="left:${(t / span * 100).toFixed(2)}%"></div></div>
    </div>
    <div class="tl-layout" style="margin-top:12px">
      <div class="card">
        <div class="card-h"><h3>Flight track</h3><small>${fmtInt(D.track.count)} fixes · ${esc(D.track.source)}</small></div>
        <div class="map-wrap">${ms.svg}</div>
      </div>
      <div>
        <div class="card">
          <div class="card-h"><h3>At T+ ${fmtT(t)}</h3><span class="status ${t > 1900 ? "fail" : "caution"}">${t > 1900 ? "event window" : "in flight"}</span></div>
          <div class="moment-grid">
            <div><b>${fmt(altVal, 0)} m</b><span>baro altitude</span></div>
            <div><b>${fmt(gpsAlt, 0)} m</b><span>GPS altitude</span></div>
            <div><b>${fmt(spd, 1)} m/s</b><span>ground speed</span></div>
            <div><b>${fmt(spdV, 1)} m/s</b><span>vertical speed (down +)</span></div>
            <div><b>${fmt(volt, 2)} V</b><span>pack voltage</span></div>
            <div><b>${fmt(vibe, 1)} m/s²</b><span>vibration Z</span></div>
          </div>
        </div>
        <div class="card" style="margin-top:12px">
          <div class="card-h"><h3>Events</h3><small>${D.events.length} notable · click to jump</small></div>
          <div class="ev-list">${events}</div>
        </div>
      </div>
    </div>
    <div class="tl-chart-row">
      <div class="card"><div class="card-h"><h3>Altitude</h3><small>baro · GPS</small></div>${chartSVG([{ t: D.charts.alt.baro && D.charts.alt.baro.t, v: D.charts.alt.baro && D.charts.alt.baro.v, color: C.blue, name: "baro AMSL" }, { t: D.charts.alt.gps && D.charts.alt.gps.t, v: D.charts.alt.gps && D.charts.alt.gps.v, color: C.teal, name: "GPS AMSL" }], { h: 170, time: t, label: "altitude" })}${legend([{ color: C.blue, name: "baro AMSL" }, { color: C.teal, name: "GPS AMSL" }])}</div>
      <div class="card"><div class="card-h"><h3>Speed</h3><small>ground · vertical</small></div>${chartSVG([{ t: D.charts.speed.ground && D.charts.speed.ground.t, v: D.charts.speed.ground && D.charts.speed.ground.v, color: C.teal, name: "ground" }, { t: D.charts.speed.vertical && D.charts.speed.vertical.t, v: D.charts.speed.vertical && D.charts.speed.vertical.v, color: C.violet, name: "vertical" }], { h: 170, time: t, label: "speed" })}${legend([{ color: C.teal, name: "ground" }, { color: C.violet, name: "vertical (down +)" }])}</div>
    </div>`;
  }

  /* ---------- Evidence ---------- */
  function evidenceView() {
    const q = D.quality;
    const streams = q.streams.map((s) => `<div class="stream ${s.count ? "" : "miss"}"><small>${esc(s.label)}</small><b>${s.count ? fmtInt(s.count) : "not logged"}</b></div>`).join("");
    const groups = { FAIL: [], CAUTION: [], UNKNOWN: [] };
    D.findings.forEach((f) => { if (groups[f.status]) groups[f.status].push(f); });
    const unk = (q.unknown || []).map((u) => `<div class="check-row"><div class="cr-top"><span class="status unknown">UNKNOWN</span><div style="flex:1"><div class="cr-title">${esc(u.title)}</div><span class="cr-id">${esc(u.id)}</span><div class="cr-sum">${esc(u.reason)}</div></div></div></div>`).join("");
    const gaps = (q.gaps || []).slice(0, 4).map((g) => `<div class="finding-item" style="cursor:default"><div class="fi-ic caution">!</div><div><div class="fi-top"><span class="fi-title">${esc(g.message)} gap</span><span class="fi-tag">${fmt(g.max_gap_s, 1)} s at ${fmtT(g.at_t)}</span></div><div class="fi-sum">${g.gaps} recording gap(s), normal interval ${fmt(g.normal_s, 2)} s <span class="gap-bar"><i></i></span></div></div></div>`).join("");
    return `
    <div class="view-head"><div><h2>Evidence &amp; data quality</h2><p>What this log supports, what it cannot prove, and every finding behind the verdict.</p></div><button class="btn">${ico("download")} Raw JSON</button></div>
    <div class="card">
      <div class="card-h"><h3>Stream coverage</h3><small>${q.counts.total} checks · ${q.counts.FAIL || 0} fail · ${q.counts.CAUTION || 0} caution · ${q.counts.PASS || 0} pass · ${q.counts.UNKNOWN || 0} unknown</small></div>
      <div class="stream-grid" style="margin-top:8px">${streams}</div>
      <div class="map-note" style="margin-top:9px">Not logged: ${esc((q.missing || []).join(", ") || "none")}. Related checks report UNKNOWN instead of passing silently.</div>
    </div>
    <div class="sys-head"><h3>Recording gaps</h3><span>${(q.gaps || []).length} streams with dropouts</span></div>
    <div class="card" style="padding-top:4px">${gaps || '<div class="empty">No recording gaps detected.</div>'}</div>
    <div class="sys-head"><h3>Findings</h3><span>${D.findings.length} open problems</span></div>
    <div class="card" style="padding-top:4px">${D.findings.slice(0, 8).map((f) => `<div class="finding-item" data-inspect="${esc(f.id)}"><div class="fi-ic ${f.status.toLowerCase()}">${f.status === "FAIL" ? "✕" : "!"}</div><div><div class="fi-top"><span class="fi-title">${esc(f.title)}</span><span class="fi-tag">${esc(f.id)}</span></div><div class="fi-sum">${esc(f.summary)}</div></div></div>`).join("")}</div>
    <div class="sys-head"><h3>Not assessable from this log</h3><span>${(q.unknown || []).length} checks</span></div>
    <div class="card" style="padding-top:4px">${unk}</div>`;
  }

  /* ---------- Report ---------- */
  function reportView() {
    const cards = [
      ["file", "PDF dossier", "Print-ready report with verdict, fixes, checks, charts and appendix.", ["PDF", "embedded fonts", "25 pages"], "Download PDF"],
      ["html", "HTML report", "Single offline file with filterable checks", ["interactive", "self-contained"], "Download HTML"],
      ["bundle", "Evidence bundle", "ZIP with analysis, PDF, notes, tracks and checksums.", ["manifest", "SHA256SUMS", "KML"], "Download ZIP"],
      ["evidence", "Track exports", "Flight path for Google Earth and GIS tools.", ["KML", "GPX", "GeoJSON"], "Export track"],
      ["timeline", "Series CSV", "Every chart series for spreadsheets.", ["CSV", "long format"], "Download CSV"],
      ["file", "Analysis JSON", "Full machine-readable analysis object.", ["schema 1", "JSON"], "Download JSON"]
    ].map(([ic, title, desc, chips, btn]) => `<div class="export-card"><div class="st-top"><span class="st-ic">${ico(ic)}</span><h4>${title}</h4></div><p>${desc}</p><div class="chips">${chips.map((c) => `<span>${c}</span>`).join("")}</div><div style="margin-top:auto"><button class="btn btn-primary" style="width:100%;justify-content:center">${btn}</button></div></div>`).join("");
    return `
    <div class="view-head"><div><h2>Report &amp; export</h2><p>Hand off the verdict, evidence and source file. Everything stays on this machine.</p></div></div>
    <div class="report-grid">${cards}</div>
    <div class="card" style="margin-top:14px">
      <div class="card-h"><h3>Analyst notes</h3><small>included in PDF, HTML and evidence bundle</small></div>
      <textarea placeholder="Add what you observed, what to check next, or chain-of-custody notes…"></textarea>
      <div style="display:flex;align-items:center;gap:10px;margin-top:8px"><button class="btn">Save notes</button><span class="mini-meta">No notes yet</span></div>
    </div>
    <div class="card" style="margin-top:14px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
      <div><small class="card-h" style="margin:0">Source fingerprint</small><div class="mini-meta" style="color:var(--ink);margin-top:3px">SHA-256 ${esc(D.meta.sha)}…</div></div>
      <span style="flex:1"></span><button class="btn">Copy full hash</button><span class="status pass">Local only</span>
    </div>`;
  }
  function compareView() {
    return `<div class="view-head"><div><h2>Compare</h2><p>Pick another saved analysis to compare against ${esc(D.meta.file)}.</p></div></div>
      <div class="card" style="max-width:620px">
        <div class="card-h"><h3>Compare with…</h3><small>saved analyses</small></div>
        <div class="finding-item" style="grid-template-columns:24px 1fr"><div class="fi-ic fail">✕</div><div><div class="fi-top"><span class="fi-title">00000001.BIN</span><span class="fi-tag">2026-12-19 09:01</span></div><div class="fi-sum">Flew 49.1 km over 56 min, then fell 593 m — battery safety net was blind</div></div></div>
        <div class="finding-item" style="grid-template-columns:24px 1fr"><div class="fi-ic caution">!</div><div><div class="fi-top"><span class="fi-title">2026-11-07 12-16-30.bin</span><span class="fi-tag">2026-12-19 09:01</span></div><div class="fi-sum">BATT_FS_CRT_ACT=0: critical battery failsafe only warns</div></div></div>
      </div>`;
  }

  /* ---------- drawer + interactions ---------- */
  function openDrawer(f) {
    if (!f) return;
    const d = $("#drawer");
    d.innerHTML = `<div style="display:flex;align-items:center;gap:8px">${statusTag(f.status)}<span class="fi-tag">${esc(f.id)}</span><button class="d-close" id="d-close">✕</button></div>
      <h3>${esc(f.title)}</h3><div class="d-sum">${esc(f.summary)}</div>
      <h4 class="card-h" style="margin:0">Evidence</h4><ul class="d-ev">${(f.evidence || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>
      <div class="d-actions"><button class="btn btn-primary" id="d-jump">${ico("jump")} Jump to moment</button><button class="btn" id="d-close2">Close</button></div>
      <div class="d-meta">source check: ${esc(f.id)}<br>group: ${esc(f.group_name || "")}</div>`;
    $("#drawer-wrap").hidden = false;
    $("#d-close").onclick = closeDrawer; $("#d-close2").onclick = closeDrawer;
    $("#d-jump").onclick = () => { closeDrawer(); state.view = "timeline"; render(); };
  }
  function closeDrawer() { $("#drawer-wrap").hidden = true; }
  function bind() {
    $$("[data-view]").forEach((b) => { if (b.closest("#nav,#mnav")) b.onclick = () => { state.view = b.getAttribute("data-view"); render(); window.scrollTo(0, 0); }; });
    $$("[data-view-go]").forEach((b) => { b.onclick = () => { state.view = b.getAttribute("data-view-go"); render(); }; });
    $$("[data-sys]").forEach((b) => { b.onclick = () => { currentSystem = b.getAttribute("data-sys"); state.view = "systems"; render(); }; });
    $$("[data-sys-tab]").forEach((b) => { b.onclick = () => { currentSystem = b.getAttribute("data-sys-tab"); render(); }; });
    const openFromFind = (el) => {
      const id = el.getAttribute("data-inspect");
      let f = D.findings.find((x) => x.id === id);
      if (!f) { for (const s of D.systems) { const c = s.checks.find((x) => x.id === id); if (c) { f = Object.assign({ group_name: s.name }, c); break; } } }
      openDrawer(f);
    };
    $$("[data-inspect]").forEach((el) => { el.onclick = (e) => { e.stopPropagation(); openFromFind(el); }; });
    $$(".finding-item[data-find]").forEach((el) => {
      el.onclick = () => openDrawer(D.findings[+el.getAttribute("data-find")]);
    });
    const range = $("#tl-range");
    if (range) {
      range.oninput = () => { state.time = +range.value; render(); const r = $("#tl-range"); if (r) r.focus(); };
    }
    const playBtn = $("#tl-play");
    if (playBtn) playBtn.onclick = () => {
      state.playing = !state.playing;
      if (state.playing) {
        state.timer = setInterval(() => {
          state.time += 15;
          if (state.time >= D.meta.span) { state.time = D.meta.span; state.playing = false; clearInterval(state.timer); }
          if (state.view === "timeline") render();
        }, 160);
      } else clearInterval(state.timer);
      playBtn.innerHTML = ico(state.playing ? "pause" : "play");
    };
    $$(".ev-item[data-t]").forEach((el) => { el.onclick = () => { state.time = +el.getAttribute("data-t"); render(); }; });
    $$(".chip-btn").forEach((b) => { b.onclick = () => { $$(".chip-btn").forEach((x) => x.classList.remove("active")); b.classList.add("active"); }; });
    $("#btn-report").onclick = () => { state.view = "report"; render(); };
    $("#btn-compare").onclick = () => { state.view = "compare"; render(); };
    $("#m-brand").onclick = () => { state.view = "overview"; render(); };
  }
  $("#drawer-wrap").addEventListener("click", (e) => { if (e.target.id === "drawer-wrap") closeDrawer(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  $("#side-sha").textContent = D.meta.sha;
  $("#top-file").textContent = D.meta.file;
  $("#top-span").textContent = fmtT(D.meta.span);
  render();
})();
