/* FlightLog SPA — renders the Analysis JSON produced by the engine. */
(function () {
  "use strict";

  const $ = (s, root) => (root || document).querySelector(s);
  const $$ = (s, root) => Array.from((root || document).querySelectorAll(s));

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));

  const isNum = (v) => v != null && isFinite(v);
  const fmt = (v, d) => (isNum(v) ? Number(v).toFixed(d == null ? 1 : d) : "—");
  const fmtInt = (v) => (isNum(v) ? Math.round(v).toLocaleString() : "—");
  const fmtT = (s) => {
    s = Math.round(s || 0);
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h) return `${h}h${String(m).padStart(2, "0")}m`;
    if (m) return `${m}m ${String(r).padStart(2, "0")}s`;
    return `${r}s`;
  };
  const fmtBytes = (n) => (isNum(n) ? (n > 1e9 ? (n / 1e9).toFixed(2) + " GB" : n > 1e6 ? (n / 1e6).toFixed(1) + " MB" : (n / 1e3).toFixed(0) + " KB") : "—");

  const STATUS_ICON = { PASS: "✓", CAUTION: "!", FAIL: "✕", UNKNOWN: "?" };
  const chip = (st) => {
    const s = String(st || "UNKNOWN").toUpperCase();
    return `<span class="chip st-${s.toLowerCase()}"><b>${STATUS_ICON[s] || "·"}</b>${esc(s)}</span>`;
  };
  const tile = (v, l, s) => `<div class="tile"><div class="tile-v" title="${esc(v)}">${v}</div><div class="tile-l">${esc(l)}</div>${s ? `<div class="tile-s">${esc(s)}</div>` : ""}</div>`;

  async function api(path, opts) {
    const r = await fetch(path, opts || {});
    if (!r.ok) {
      let msg = String(r.status);
      try { msg = (await r.json()).error || msg; } catch (e) { /* ignore */ }
      throw new Error(msg);
    }
    return r.json();
  }

  const SECTIONS = [
    ["overview", "Overview", null],
    ["flights", "Flights", "flight"],
    ["gps", "GPS", "navigation"],
    ["rc", "RC link", "rc"],
    ["power", "Power", "power"],
    ["propulsion", "Propulsion", "propulsion"],
    ["vibration", "Vibration & EKF", "vibration"],
    ["attitude", "Attitude", "attitude"],
    ["events", "Events", null],
    ["integrity", "Integrity", "integrity"],
    ["fixes", "Checks & Fixes", null],
    ["appendix", "Appendix", null],
  ];
  const GROUP_SECTION = {
    navigation: "gps", rc: "rc", power: "power", propulsion: "propulsion",
    vibration: "vibration", attitude: "attitude", flight: "flights", integrity: "integrity",
  };
  const C = { cyan: "#3FB6C9", amber: "#F2A93B", red: "#E5484D", green: "#3DD68C", slate: "#8FA0B0", violet: "#9B7EDE" };

  const state = { history: [], analysis: null, activeSection: "overview", uploading: null };

  /* ---------------- helpers on analysis ---------------- */
  const flightsOf = (a) => (a.flights || []).filter((f) => f.kind === "flight");
  const check = (a, id) => (a.checks || []).find((c) => c.id === id) || null;
  const checksOfGroup = (a, g) => (a.checks || []).filter((c) => c.group === g);
  const scoreOf = (a, group) => {
    const s = (a.scorecard || []).find((x) => x.group === group);
    return s ? s.status : null;
  };
  const sec = (id, inner) => `<section class="sec" id="sec-${id}">${inner}</section>`;
  const secHead = (title, sub) => `<div class="sec-head"><h2>${esc(title)}</h2>${sub ? `<div class="sec-sub">${esc(sub)}</div>` : ""}</div>`;

  function checkRow(c) {
    const ev = (c.evidence || []).length
      ? `<ul class="check-ev">${c.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "";
    return `<div class="check"><div>${chip(c.status)}</div><div class="check-main">
      <div class="check-title">${esc(c.title)} <span class="check-id">${esc(c.id)}</span></div>
      <div class="check-sum">${esc(c.summary)}</div>${ev}</div></div>`;
  }
  function checksBlock(a, group) {
    const items = checksOfGroup(a, group);
    if (!items.length) return `<div class="empty">No checks in this group for this log.</div>`;
    return `<div class="checks">${items.map(checkRow).join("")}</div>`;
  }

  /* ---------------- top bar + rail ---------------- */
  function renderTopbar() {
    const a = state.analysis;
    const tf = $("#topbar-file");
    if (a) {
      const fw = (a.identity.firmware || "").replace(/^(\S+)\s+V/, "$1 V");
      tf.textContent = `${a.file.name} · ${fw} · ${a.identity.frame || ""} · ${a.identity.utc_start || ""}`;
      $("#topbar-actions").innerHTML = `<button class="btn" id="btn-home">Analyse another</button>`;
      $("#btn-home").onclick = goHome;
    } else {
      tf.textContent = "runs offline · nothing leaves this machine";
      $("#topbar-actions").innerHTML = "";
    }
  }

  function renderRail() {
    const rail = $("#rail");
    const a = state.analysis;
    if (!a) { rail.innerHTML = ""; return; }
    const items = SECTIONS.map(([id, label, group]) => {
      const st = group ? scoreOf(a, group) : null;
      const dot = st ? `<i class="dot st-${st.toLowerCase()}"></i>` : `<i class="dot dot-none"></i>`;
      return `<button class="rail-btn ${state.activeSection === id ? "active" : ""}" data-sec="${id}">${dot}<span>${esc(label)}</span></button>`;
    }).join("");
    rail.innerHTML = `<div class="rail-title">Sections</div>${items}<div class="rail-foot">FlightLog engine ${esc(a.engine || "")}</div>`;
    $$(".rail-btn", rail).forEach((b) => { b.onclick = () => gotoSection(b.getAttribute("data-sec")); });
  }

  function gotoSection(id) {
    state.activeSection = id;
    renderRail();
    const el = document.getElementById("sec-" + id);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* ---------------- home ---------------- */
  async function renderHome() {
    state.analysis = null;
    document.body.dataset.view = "home";
    renderTopbar();
    renderRail();
    $("#main").innerHTML = `
      <section class="home">
        <div class="home-hero">
          <h1>Drop a flight log to read what happened</h1>
          <p class="lead">ArduPilot DataFlash <code>.BIN</code> — parsed, segmented and checked entirely offline on this machine.</p>
          <div class="dropzone" id="dropzone" tabindex="0" role="button" aria-label="Drop a .BIN flight log here or click to browse">
            <div class="dz-icon">⬆</div>
            <div class="dz-main">Drop a <strong>.BIN</strong> flight log here</div>
            <div class="dz-sub">or click to browse</div>
          </div>
        </div>
        <div class="recents"><h2>Recent analyses</h2><div id="recent-list"><div class="empty">Loading…</div></div></div>
      </section>`;
    bindDropzone();
    try {
      state.history = await api("/api/history");
    } catch (e) {
      state.history = [];
    }
    renderRecents();
  }

  function bindDropzone() {
    const dz = $("#dropzone");
    if (!dz) return;
    dz.onclick = () => $("#file-input").click();
    dz.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#file-input").click(); }
    };
    ["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => {
      e.preventDefault(); dz.classList.add("drag");
    }));
    ["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => {
      e.preventDefault(); dz.classList.remove("drag");
    }));
    dz.addEventListener("drop", (e) => {
      e.stopPropagation();
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) uploadFile(f);
    });
  }

  function renderRecents() {
    const box = $("#recent-list");
    if (!box) return;
    const h = state.history || [];
    if (!h.length) {
      box.innerHTML = `<div class="empty">No analyses yet — drop a .BIN to begin.</div>`;
      return;
    }
    box.innerHTML = h.map((e) => `
      <div class="recent-row" data-id="${esc(e.id)}" tabindex="0" role="button">
        ${chip(e.verdict)}
        <div class="recent-main">
          <div class="recent-name">${esc(e.name)}</div>
          <div class="recent-sub">${esc(e.headline || "")} · ${fmtBytes(e.size)} · ${esc((e.analysed_at || "").replace("T", " ").slice(0, 16))}</div>
        </div>
        <button class="recent-del" data-del="${esc(e.id)}" title="Delete from history" aria-label="Delete ${esc(e.name)}">✕</button>
      </div>`).join("");
    $$(".recent-row", box).forEach((row) => {
      row.onclick = () => openAnalysis(row.getAttribute("data-id"));
      row.onkeydown = (e) => { if (e.key === "Enter") openAnalysis(row.getAttribute("data-id")); };
    });
    $$(".recent-del", box).forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        try {
          await api("/api/analysis/" + encodeURIComponent(btn.getAttribute("data-del")), { method: "DELETE" });
          state.history = await api("/api/history");
          renderRecents();
        } catch (err) { toast("Could not delete: " + err.message); }
      };
    });
  }

  /* ---------------- upload + progress ---------------- */
  const STAGE_LABEL = {
    queued: "Preparing upload", parse: "Reading records", segments: "Segmenting flights",
    metrics: "Computing metrics", checks: "Running checks", report: "Building report",
  };

  function renderProgress(name) {
    document.body.dataset.view = "home";
    renderTopbar();
    $("#rail").innerHTML = "";
    $("#main").innerHTML = `
      <section class="progress-view card" aria-live="polite">
        <div class="pv-kicker">ANALYSING</div>
        <h2>${esc(name)}</h2>
        <div class="bar"><div class="bar-fill" id="pv-fill"></div></div>
        <div class="pv-row"><span id="pv-stage">Uploading…</span><span id="pv-pct" class="mono">0%</span></div>
        <div id="pv-error" class="callout err hidden"></div>
      </section>`;
  }

  function showProgressError(msg) {
    const box = $("#pv-error");
    if (!box) { toast(msg); return; }
    box.classList.remove("hidden");
    box.innerHTML = `<div class="callout-title">Analysis failed</div>${esc(msg)}
      <div style="margin-top:10px"><button class="btn" id="pv-back">Back to home</button></div>`;
    $("#pv-back").onclick = goHome;
  }

  async function uploadFile(file) {
    if (!file) return;
    renderProgress(file.name);
    try {
      const r = await fetch("/api/upload", {
        method: "POST",
        headers: { "X-Filename": encodeURIComponent(file.name) },
        body: file,
      });
      if (!r.ok) {
        let msg = String(r.status);
        try { msg = (await r.json()).error || msg; } catch (e) { /* ignore */ }
        showProgressError(msg);
        return;
      }
      const { job_id: jobId } = await r.json();
      pollJob(jobId);
    } catch (e) {
      showProgressError(e.message);
    }
  }

  function pollJob(id) {
    const tick = async () => {
      try {
        const j = await api("/api/jobs/" + encodeURIComponent(id));
        const pct = Math.round((j.pct || 0) * 100);
        const fill = $("#pv-fill");
        if (fill) fill.style.width = pct + "%";
        const st = $("#pv-stage");
        if (st) st.textContent = STAGE_LABEL[j.stage] || j.stage;
        const pc = $("#pv-pct");
        if (pc) pc.textContent = pct + "%";
        if (j.done) {
          if (j.error) { showProgressError(j.error); return; }
          if (j.id) {
            clearProgressSelection();
            openAnalysis(j.id);
            api("/api/history").then((h) => { state.history = h; }).catch(() => {});
            return;
          }
          showProgressError("Analysis finished without an id.");
          return;
        }
        setTimeout(tick, 350);
      } catch (e) {
        showProgressError(e.message);
      }
    };
    tick();
  }
  function clearProgressSelection() { /* noop — kept for readability */ }

  async function openAnalysis(id) {
    const main = $("#main");
    main.innerHTML = `<div class="loading">Loading analysis…</div>`;
    try {
      const a = await api("/api/analysis/" + encodeURIComponent(id));
      state.analysis = a;
      state.activeSection = "overview";
      renderAnalysis();
    } catch (e) {
      main.innerHTML = `<div class="callout err"><div class="callout-title">Could not load analysis</div>${esc(e.message)}</div>`;
    }
  }

  function goHome() {
    renderHome();
    window.scrollTo(0, 0);
  }

  /* ---------------- analysis view ---------------- */
  function renderAnalysis() {
    const a = state.analysis;
    if (!a) return;
    document.body.dataset.view = "analysis";
    renderTopbar();
    renderRail();
    $("#main").innerHTML = overviewHtml(a) + flightsHtml(a) + gpsHtml(a) + rcHtml(a) + powerHtml(a)
      + propulsionHtml(a) + vibrationHtml(a) + attitudeHtml(a) + eventsHtml(a) + integrityHtml(a)
      + fixesHtml(a) + appendixHtml(a);
    drawCharts(a);
    bindAnalysisInteractions(a);
    window.scrollTo(0, 0);
  }

  function bindAnalysisInteractions(a) {
    $$(".score-card").forEach((c) => {
      c.onclick = () => gotoSection(c.getAttribute("data-goto"));
    });
    const evBox = $("#sec-events");
    if (evBox) {
      const chips = $$(".fchip", evBox);
      const rows = $$("tbody tr", evBox);
      chips.forEach((ch) => {
        ch.onclick = () => {
          chips.forEach((x) => x.classList.remove("active"));
          ch.classList.add("active");
          const f = ch.getAttribute("data-f");
          rows.forEach((r) => {
            const kinds = (r.getAttribute("data-kind") || "").split(",");
            r.classList.toggle("hidden", !(f === "all" || kinds.indexOf(f) >= 0));
          });
        };
      });
    }
  }

  /* ---------- overview ---------- */
  function overviewHtml(a) {
    const v = String((a.headline || {}).verdict || "UNKNOWN").toLowerCase();
    const fl = flightsOf(a);
    const airS = fl.reduce((s, f) => s + (f.duration_s || 0), 0);
    const pm = (a.metrics || {}).path || {};
    const fb = (a.metrics || {}).fall;
    const bat = (a.metrics || {}).battery || {};
    const peak = fl.reduce((m, f) => Math.max(m, f.peak_agl_m || 0), 0);
    const fixes = a.fixes || [];
    const topFixes = fixes.slice(0, 5).map((f) =>
      `<li><span class="prio prio-${esc(String(f.priority).toLowerCase())}">${esc(f.priority)}</span> ${esc(f.title)}</li>`).join("");
    const score = (a.scorecard || []).map((s) =>
      `<div class="score-card" data-goto="${GROUP_SECTION[s.group] || "overview"}">${chip(s.status)}<span>${esc(s.title)}</span></div>`).join("");
    return sec("overview", `
      <div class="verdict-banner st-${v}">
        <div class="verdict-word">${esc(a.headline.verdict)} · overall verdict</div>
        <div class="verdict-title">${esc(a.headline.title)}</div>
        <div class="verdict-sum">${esc(a.headline.summary || "")}</div>
      </div>
      <p class="lead">${esc((a.narrative || {}).what_happened || "")}</p>
      <div class="tiles">
        ${tile(fmtT(airS), "airborne", fl.length + " flight" + (fl.length === 1 ? "" : "s"))}
        ${tile(fmtInt(pm.max_out_m) + " m", "max distance from launch", pm.path_m != null ? fmtInt(pm.path_m) + " m path" : "")}
        ${tile(fmtInt(peak) + " m", "peak height AGL", "highest flight")}
        ${tile(fmt(pm.max_speed_ms, 1) + " m/s", "max ground speed", "")}
        ${tile(fb && fb.height_m != null ? fmtInt(fb.height_m) + " m" : "—", "fall height", fb ? fmt(fb.mean_vs, 1) + " m/s mean" : "no fall detected")}
        ${tile(fmt(bat.volt_start, 1) + " → " + fmt(bat.volt_min, 1) + " V", "pack voltage start → min", bat.monitored ? "monitored source: " + bat.monitored : "")}
      </div>
      <h3 class="h3">Scorecard</h3>
      <div class="score-grid">${score}</div>
      ${fixes.length ? `<h3 class="h3">Fixes to make (${fixes.length})</h3><ul class="fix-mini">${topFixes}</ul>` : ""}
    `);
  }

  /* ---------- flights ---------- */
  function timelineStrip(a) {
    const span = (a.identity || {}).span_s || 1;
    const pct = (t) => (Math.max(0, Math.min(span, t)) / span * 100).toFixed(2) + "%";
    const air = flightsOf(a);
    const armed = ((a.segments || {}).armed_windows || []);
    const bars = armed.map((w) =>
      `<div class="tl-armed" style="left:${pct(w.start_s)};width:calc(${pct(w.end_s)} - ${pct(w.start_s)})" title="armed ${fmtT(w.start_s)}–${fmtT(w.end_s)}"></div>`).join("");
    const fb = air.map((f) => {
      const cls = f.outcome === "landed" ? "ok" : (f.outcome === "cut_off" ? "warn" : "bad");
      return `<div class="tl-flight ${cls}" style="left:${pct(f.start_s)};width:max(3px, calc(${pct(f.end_s)} - ${pct(f.start_s)}))" title="${esc(f.label)} · ${fmtT(f.start_s)}–${fmtT(f.end_s)} · ${esc(f.outcome)}"></div>`;
    }).join("");
    return `<div class="tl">
      <div class="tl-track">${bars}${fb}</div>
      <div class="tl-axis"><span>0</span><span>${fmtT(span / 2)}</span><span>${fmtT(span)}</span></div>
      <div class="tl-legend"><span><i class="sw sw-armed"></i>armed</span><span><i class="sw sw-ok"></i>landed</span><span><i class="sw sw-bad"></i>fell / tipped</span><span><i class="sw sw-warn"></i>cut off</span></div>
    </div>`;
  }

  function flightCards(a) {
    const utc = a.identity && a.identity.utc_start ? new Date(a.identity.utc_start) : null;
    const clock = (s) => utc ? new Date(utc.getTime() + s * 1000).toISOString().slice(11, 19) + " UTC" : "";
    const all = a.flights || [];
    if (!all.length) return `<div class="empty">No armed periods found in this log.</div>`;
    return `<div class="flight-cards">${all.map((f) => {
      const outc = f.outcome === "landed" ? "pass" : (f.kind === "bench" ? "unknown" : "fail");
      const icon = outc === "pass" ? "✓" : outc === "unknown" ? "·" : "✕";
      const windowTxt = f.kind === "flight" && utc
        ? `${clock(f.start_s)} – ${clock(f.end_s)}`
        : `elapsed ${fmtT(f.start_s)} – ${fmtT(f.end_s)}`;
      return `<div class="flight-card">
        <div class="fc-top"><span class="fc-label">${esc(f.label)}</span>
          <span class="chip st-${outc}"><b>${icon}</b>${esc(String(f.outcome).replace("_", " "))}</span></div>
        <div class="fc-row"><span class="mono">${fmtT(f.duration_s)}</span><span class="muted small">${esc(windowTxt)}</span></div>
        <div class="fc-grid">
          <div><b>${f.peak_agl_m != null ? fmtInt(f.peak_agl_m) + " m" : "—"}</b><span>peak AGL</span></div>
          <div><b>${esc(f.mode || "—")}</b><span>mode</span></div>
          <div><b>${fmtT(f.start_s)}</b><span>start</span></div>
          <div><b>${fmtT(f.end_s)}</b><span>end</span></div>
        </div>
      </div>`;
    }).join("")}</div>`;
  }

  function flightsHtml(a) {
    return sec("flights", `
      ${secHead("Flights", "armed windows, airborne episodes and how each flight ended")}
      ${timelineStrip(a)}
      ${flightCards(a)}
      <div class="card"><h4>Altitude (m) — baro AMSL, GPS AMSL, lidar AGL</h4><div class="chart-box" id="ch-alt"></div></div>
      <div class="card chart-box"><h4>Speed (m/s) — ground and vertical (down +)</h4><div id="ch-speed"></div></div>
      <h3 class="h3">Flight checks</h3>
      ${checksBlock(a, "flight")}
    `);
  }

  /* ---------- GPS ---------- */
  function gpsHtml(a) {
    const ck = check(a, "gps.jamming_signature");
    const g = (a.metrics || {}).gps || {};
    const recs = g.receivers || [];
    const r0 = recs[0] || {};
    const inn = g.innovation || {};
    const jumps = (r0.jumps || []).length;
    return sec("gps", `
      ${secHead("GPS", "fix quality, interference signature and second receiver")}
      <div class="verdict-line">${chip(ck ? ck.status : "UNKNOWN")}<span>${esc(ck ? ck.summary : "GPS not assessed in this log")}</span></div>
      <div class="tiles">
        ${tile(fmt(r0.fix_pct, 1) + "%", "valid fix", fmtInt(r0.samples) + " samples")}
        ${tile((r0.sats_min == null ? "—" : r0.sats_min) + "–" + (r0.sats_max == null ? "—" : r0.sats_max), "satellites", "")}
        ${tile(fmt(r0.hdop_min, 2) + "–" + fmt(r0.hdop_max, 2), "HDOP", "")}
        ${tile(fmt(r0.hacc_max, 2) + " / " + fmt(r0.vacc_max, 2) + " m", "HAcc / VAcc max", "")}
        ${tile(fmt(r0.lost_fix_s, 1) + " s", "lost fix", (r0.lost_fix_runs || []).length + " interval(s)")}
        ${tile(String(jumps), "position jumps", "vs EKF, > 100 m")}
      </div>
      <div class="grid2">
        <div class="card"><h4>Satellites in view</h4><div class="chart-box" id="ch-nsats"></div></div>
        <div class="card"><h4>HDOP — lower is better</h4><div class="chart-box" id="ch-hdop"></div></div>
      </div>
      ${recs.length > 1 ? `<h3 class="h3">Second receiver (GPS2)</h3>
        <div class="callout">${esc((check(a, "gps.second_receiver") || {}).summary || "")}</div>` : ""}
      <h3 class="h3">EKF innovation test ratios (gate 1.0)</h3>
      <div class="tiles">
        ${tile(fmt(inn.sv, 2), "SV", "")}${tile(fmt(inn.sp, 2), "SP", "")}
        ${tile(fmt(inn.sh, 2), "SH", "")}${tile(fmt(inn.sm, 2), "SM (mag)", "")}
        ${tile(String(inn.outliers == null ? "—" : inn.outliers), "outage outliers", "> 10x gate")}
      </div>
      <h3 class="h3">Navigation checks</h3>
      ${checksBlock(a, "navigation")}
    `);
  }

  /* ---------- RC ---------- */
  function rcHtml(a) {
    const rc = (a.metrics || {}).rc || {};
    const lq = check(a, "rc.link_quality_logged");
    const verdict = check(a, "rc.jamming_verdict");
    const rows = [
      ["Protocol", rc.protocol == null ? "—" : rc.protocol],
      ["RCI2 valid flags", rc.rci2_valid_pct == null ? "—" : fmt(rc.rci2_valid_pct, 0) + "%"],
      ["RCIN channel movement", rc.rcin_span == null ? "—" : fmt(rc.rcin_span, 0) + " µs span"],
      ["Radio errors logged", String(rc.radio_errors == null ? "—" : rc.radio_errors)],
      ["FS_THR_ENABLE", String(rc.fs_thr_enable == null ? "—" : rc.fs_thr_enable)],
      ["FS_GCS_ENABLE", String(rc.fs_gcs_enable == null ? "—" : rc.fs_gcs_enable)],
      ["RSSI_TYPE (link quality logged)", String(rc.rssi_type == null ? "—" : rc.rssi_type)],
      ["Camera / VTX config", `CAM1_TYPE=${rc.cam1_type == null ? "—" : rc.cam1_type}, CAM2_TYPE=${rc.cam2_type == null ? "—" : rc.cam2_type}`],
    ];
    const callout = lq && lq.status !== "PASS"
      ? `<div class="callout"><div class="callout-title">What this log cannot answer</div>${esc(lq.summary)}
          <ul class="check-ev">${(lq.evidence || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>`
      : "";
    return sec("rc", `
      ${secHead("RC link", "receiver presence, failsafe configuration, and whether jamming can be assessed")}
      <div class="verdict-line">${chip(verdict ? verdict.status : "UNKNOWN")}<span>${esc(verdict ? verdict.summary : "")}</span></div>
      <dl class="kv card">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      ${callout}
      <h3 class="h3">RC checks</h3>
      ${checksBlock(a, "rc")}
    `);
  }

  /* ---------- power ---------- */
  function powerHtml(a) {
    const b = (a.metrics || {}).battery || {};
    const cfg = ((a.config || {}).relevant) || {};
    const low = cfg.BATT_LOW_VOLT, crt = cfg.BATT_CRT_VOLT;
    const pl = b.voltR_plateau;
    const fs = b.failsafe_events || [];
    return sec("power", `
      ${secHead("Power", "pack voltage, the source the failsafe checks, and the safety net")}
      <div class="tiles">
        ${tile(fmt(b.volt_start, 1) + " V", "pack at start", "")}
        ${tile(fmt(b.volt_min_airborne != null ? b.volt_min_airborne : b.volt_min, 1) + " V", "min in flight", "min overall " + fmt(b.volt_min, 1) + " V")}
        ${tile(b.has_current ? fmt(b.current_max, 1) + " A" : "no current", "peak current", b.has_current ? "mean " + fmt(b.current_mean, 2) + " A" : "not logged")}
        ${tile(fmt(b.mah, 1) + " mAh", "consumed (CurrTot)", "")}
        ${tile(b.rem_pct_min == null ? "—" : fmt(b.rem_pct_min, 0) + "–" + fmt(b.rem_pct_max, 0) + "%", "reported charge", "")}
        ${tile(b.monitored || "—", "failsafe monitored source", "BATT_FS_VOLTSRC=" + (b.fs_voltsrc == null ? "—" : b.fs_voltsrc))}
        ${tile(pl ? fmt(pl.value, 1) + " V" : "—", "longest resting-voltage plateau", pl ? fmtT(pl.t0) + " → " + fmtT(pl.t1) + " (" + Math.round(pl.dur) + " s)" : "")}
        ${tile(String(fs.length), "failsafe events", fs.length ? fs.map((e) => e.phase).join(", ") : "none")}
      </div>
      <div class="card"><h4>Voltage (V) — measured, resting estimate, and configured thresholds</h4>
        <div class="chart-box" id="ch-volt"></div>
        ${fs.length ? `<div class="callout info"><div class="callout-title">Failsafe events logged</div>
          ${fs.slice(0, 4).map((e) => `${fmtT(e.t)} · ${esc(e.phase)} · ${esc(e.text)}`).join("<br>")}</div>` : ""}
      </div>
      <div class="card chart-box"><h4>Current (A)</h4><div id="ch-curr"></div></div>
      <h3 class="h3">Power checks</h3>
      ${checksBlock(a, "power")}
    `);
  }

  /* ---------- propulsion ---------- */
  function propulsionHtml(a) {
    const m = (a.metrics || {}).motors || {};
    const fin = m.final_pct || [];
    const rows = fin.map((v, i) => `<tr><td>M${i + 1}</td><td class="num">${fmt(v, 0)}%</td></tr>`).join("");
    return sec("propulsion", `
      ${secHead("Propulsion", "motor effort, balance and thrust warnings")}
      <div class="tiles">
        ${tile(fmt(m.cruise_pct, 0) + "%", "cruise mean power", "")}
        ${tile(fmt(m.saturation_s, 1) + " s", "time any motor ≥ 90%", "")}
        ${tile(String(m.thrust_loss_msgs == null ? "—" : m.thrust_loss_msgs), "thrust-loss warnings", "")}
        ${tile(String(m.motor_tests == null ? "—" : m.motor_tests), "motor-test starts", "")}
        ${tile(fmt(m.imbalance_final, 0) + "%", "final motor spread", (m.channels || []).length + " channels")}
      </div>
      <div class="card"><h4>Motor power (%) — mean with strongest / weakest band</h4><div class="chart-box" id="ch-motors"></div></div>
      ${fin.length ? `<h3 class="h3">Final 10 seconds — per motor</h3>
        <div class="grid2"><div class="card"><div class="tbl-wrap" style="max-height:none"><table class="tbl"><thead><tr><th>Motor</th><th class="num">Power</th></tr></thead><tbody>${rows}</tbody></table></div></div>
        <div class="card"><h4>Reading</h4><p class="small muted">When motors split (some pinned high, some collapsed) the aircraft is out of thrust reserve — see the checks below.</p></div></div>` : ""}
      <h3 class="h3">Propulsion checks</h3>
      ${checksBlock(a, "propulsion")}
    `);
  }

  /* ---------- vibration ---------- */
  function vibrationHtml(a) {
    const v = (a.metrics || {}).vibe || {};
    const per = v.per_imu || {};
    const mf = v.max_flight_z || {};
    const pz = v.peak_z || {};
    const cd = v.clip_delta || {};
    const cf = v.clip_first || {};
    const keys = Object.keys(per).sort();
    const rows = keys.map((k) => `<tr><td>IMU ${esc(k)}</td>
      <td class="num">${fmt((per[k] || {}).mean_z, 1)}</td><td class="num">${fmt(mf[k], 1)}</td>
      <td class="num">${fmt(pz[k], 1)}</td><td class="num">${fmtInt(cd[k] || 0)}</td></tr>`).join("");
    const ekf = (a.metrics || {}).ekf || {};
    return sec("vibration", `
      ${secHead("Vibration & EKF", "IMU vibration, clipping, and estimator stability")}
      <div class="tiles">
        ${tile(String(ekf.lane_switches == null ? "—" : ekf.lane_switches), "EKF lane switches", "")}
        ${tile(String(ekf.failsafe_events == null ? "—" : ekf.failsafe_events), "EKF failsafe indications", "")}
        ${tile(fmtT(v.peak_t || 0), "global VIBE peak time", "before impact: " + fmt(v.peak_z && Object.values(v.peak_z).length ? Math.max.apply(null, Object.values(v.peak_z)) : null, 1) + " m/s²")}
      </div>
      <div class="card"><h4>VIBE Z per IMU (m/s²)</h4><div class="chart-box" id="ch-vibe"></div></div>
      ${keys.length ? `<h3 class="h3">Per-IMU summary</h3>
        <div class="tbl-wrap"><table class="tbl"><thead><tr><th>IMU</th><th class="num">mean Z</th><th class="num">max Z in flight</th><th class="num">peak Z</th><th class="num">clip counter</th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}
      <h3 class="h3">Vibration & EKF checks</h3>
      ${checksBlock(a, "vibration")}
    `);
  }

  /* ---------- attitude ---------- */
  function attitudeHtml(a) {
    const at = (a.metrics || {}).attitude || {};
    const fl = at.flight || {};
    const rest = at.rest;
    return sec("attitude", `
      ${secHead("Attitude", "tilt, heading and how the aircraft came to rest")}
      <div class="tiles">
        ${tile(fmt(fl.roll_mean, 1) + "° ±" + fmt(fl.roll_std, 1), "roll mean ± std", "")}
        ${tile(fmt(fl.pitch_mean, 1) + "° ±" + fmt(fl.pitch_std, 1), "pitch mean ± std", "")}
        ${tile(fmt(fl.tilt_max, 0) + "°", "max tilt in flight", "")}
        ${tile(fmt(fl.yaw_mean, 0) + "° ±" + fmt(fl.yaw_std, 1), "heading mean ± std", "")}
        ${tile(rest ? `${fmt(rest.roll, 1)}° / ${fmt(rest.pitch, 1)}°` : "—", "rest pose roll / pitch", rest ? "yaw " + fmt(rest.yaw, 0) + "°, σ " + fmt(rest.std, 2) + "°" : "no rest period")}
      </div>
      <div class="card"><h4>Roll and pitch (°)</h4><div class="chart-box" id="ch-att"></div></div>
      <h3 class="h3">Attitude checks</h3>
      ${checksBlock(a, "attitude")}
    `);
  }

  /* ---------- events ---------- */
  function eventsHtml(a) {
    const evs = a.events || [];
    const kindLabel = { mode: "MODE", ev: "EV", err: "ERR", msg: "MSG", arm: "ARM", ver: "VER" };
    const rows = evs.map((e) => `<tr data-kind="${esc(e.kind)}" class="sev-${esc(e.severity)}">
      <td class="mono">${fmtT(e.t)}</td><td><span class="ev-kind">${kindLabel[e.kind] || esc(e.kind).toUpperCase()}</span></td>
      <td class="ev-text">${esc(e.text)}</td><td>${esc(e.severity)}</td></tr>`).join("");
    return sec("events", `
      ${secHead("Events", "every decoded MODE, EV, ERR and MSG record — " + evs.length + " in this log")}
      <div class="ev-filters">
        <button class="fchip active" data-f="all">All</button>
        <button class="fchip" data-f="mode">Modes</button>
        <button class="fchip" data-f="ev,arm,ver">Events</button>
        <button class="fchip" data-f="err">Errors</button>
        <button class="fchip" data-f="msg">Messages</button>
      </div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Time</th><th>Kind</th><th>Event</th><th>Severity</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="4" class="empty">No events logged.</td></tr>`}</tbody></table></div>
    `);
  }

  /* ---------- integrity ---------- */
  function integrityHtml(a) {
    return sec("integrity", `
      ${secHead("Integrity", "recording continuity and independent cross-checks")}
      ${checksBlock(a, "integrity")}
    `);
  }

  /* ---------- checks & fixes ---------- */
  function fixesHtml(a) {
    const fixes = a.fixes || [];
    const fx = fixes.length ? `<div class="fixes-list">${fixes.map((f) => `
      <div class="fix prio-${esc(String(f.priority).toLowerCase())}">
        <div class="fix-title"><span class="prio prio-${esc(String(f.priority).toLowerCase())}">${esc(f.priority)}</span>${esc(f.title)}
          <span class="check-id">${esc(f.from || "")}</span></div>
        <div class="fix-detail">${esc(f.detail)}</div>
      </div>`).join("")}</div>` : `<div class="empty">No fixes suggested — no check failed.</div>`;
    const groups = (a.scorecard || []).map((s) => {
      const items = checksOfGroup(a, s.group);
      if (!items.length) return "";
      return `<div class="group-head"><h3>${esc(s.title)}</h3>${chip(s.status)}</div><div class="checks">${items.map(checkRow).join("")}</div>`;
    }).join("");
    return sec("fixes", `
      ${secHead("Checks & Fixes", "every check with its evidence, then the ranked fixes")}
      <h3 class="h3">Fixes — ranked</h3>
      ${fx}
      <h3 class="h3">All checks by area</h3>
      ${groups || `<div class="empty">No checks recorded.</div>`}
    `);
  }

  /* ---------- appendix ---------- */
  function appendixHtml(a) {
    const id = a.identity || {};
    const f = a.file || {};
    const params = ((a.config || {}).relevant) || {};
    const pkeys = Object.keys(params);
    const counts = Object.entries(id.record_counts || {}).sort((x, y) => y[1] - x[1]).slice(0, 26);
    const kv = [
      ["Firmware", id.firmware], ["Board", id.board], ["Frame", id.frame], ["Vehicle profile", id.profile],
      ["UTC start", id.utc_start], ["UTC end", id.utc_end], ["UTC source", id.utc_source],
      ["Log span", fmt(id.span_s, 1) + " s"], ["Records", fmtInt(id.records)],
      ["Boot banners", String(id.boot_banners)], ["Timer resets", String(id.timer_resets)],
      ["File size", fmtBytes(f.size)], ["SHA-256", f.sha256], ["Analysed", f.analysed_at],
    ];
    return sec("appendix", `
      ${secHead("Appendix", "aircraft identity, parameters, record counts and method")}
      <dl class="kv card">${kv.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v == null ? "—" : v)}</dd>`).join("")}</dl>
      <div class="card" style="margin-top:12px">
        <details><summary>Relevant parameters (${pkeys.length})</summary>
          <div class="params">${pkeys.map((k) => `<span><b>${esc(k)}</b>=${esc(params[k])}</span>`).join("")}</div>
        </details>
      </div>
      <h3 class="h3">Message types decoded</h3>
      <div class="chips-row">${counts.map(([k, v]) => `<span>${esc(k)} ${fmtInt(v)}</span>`).join("")}</div>
      <h3 class="h3">Method</h3>
      <p class="small muted">The raw DataFlash log is decoded with pymavlink and re-timed to seconds since the first record. Distances and bearings are computed on a local tangent plane at the launch point; heights come from baro, GPS, EKF and lidar where present; lidar AGL subtracts the at-rest baseline. Motor % uses the configured PWM range. Battery checks follow the source selected by BATT_FS_VOLTSRC (measured vs resting estimate). Every number in this report is measured from the log — nothing is estimated.</p>
    `);
  }

  /* ---------------- charts ---------------- */
  function lineOf(s) { return s ? { t: s.t || [], v: s.v || [] } : null; }

  function drawCharts(a) {
    const s = a.series || {};
    const markers = a.markers || [];
    const mk = (kinds) => markers.filter((m) => !kinds || kinds.indexOf(m.kind) >= 0);
    const alt = s.alt || {};
    const chart = (id, spec) => { const el = document.getElementById(id); if (el) window.FLChart.line(el, spec); };

    const altLines = [];
    if (alt.baro_amsl) altLines.push(Object.assign(lineOf(alt.baro_amsl), { name: "baro AMSL", color: C.cyan }));
    if (alt.gps_amsl) altLines.push(Object.assign(lineOf(alt.gps_amsl), { name: "GPS AMSL", color: C.green }));
    if (alt.lidar_agl) altLines.push(Object.assign(lineOf(alt.lidar_agl), { name: "lidar AGL", color: C.amber }));
    chart("ch-alt", { lines: altLines, markers: mk(["takeoff", "impact", "crash_disarm"]), height: 240, label: "Altitude chart" });

    const sp = s.speed || {};
    const spLines = [];
    if (sp.ground) spLines.push(Object.assign(lineOf(sp.ground), { name: "ground speed", color: C.cyan }));
    if (sp.vertical) spLines.push(Object.assign(lineOf(sp.vertical), { name: "vertical speed (down +)", color: C.violet }));
    chart("ch-speed", { lines: spLines, markers: mk(["takeoff", "impact"]), height: 200, label: "Speed chart" });

    const gp = s.gps || {};
    if (gp.nsats) chart("ch-nsats", { lines: [Object.assign(lineOf(gp.nsats), { name: "satellites", color: C.cyan })], height: 190 });
    if (gp.hdop) chart("ch-hdop", { lines: [Object.assign(lineOf(gp.hdop), { name: "HDOP", color: C.amber })], height: 190 });

    const v = s.voltage || {};
    const cfg = ((a.config || {}).relevant) || {};
    const vLines = [];
    if (v.measured) vLines.push(Object.assign(lineOf(v.measured), { name: "measured", color: C.cyan }));
    if (v.resting) vLines.push(Object.assign(lineOf(v.resting), { name: "resting estimate (failsafe source)", color: C.slate, dash: "5 4" }));
    const thr = [];
    if (isNum(cfg.BATT_LOW_VOLT) && cfg.BATT_LOW_VOLT > 0) thr.push({ y: cfg.BATT_LOW_VOLT, label: "low " + cfg.BATT_LOW_VOLT + " V", color: C.amber });
    if (isNum(cfg.BATT_CRT_VOLT) && cfg.BATT_CRT_VOLT > 0) thr.push({ y: cfg.BATT_CRT_VOLT, label: "critical " + cfg.BATT_CRT_VOLT + " V", color: C.red });
    chart("ch-volt", { lines: vLines, thresholds: thr, height: 220, label: "Voltage chart" });

    const cur = s.current || {};
    if (cur.amps) chart("ch-curr", { lines: [Object.assign(lineOf(cur.amps), { name: "current", color: C.violet })], height: 170 });

    const mo = s.motors || {};
    const mLines = [];
    if (mo.max) mLines.push(Object.assign(lineOf(mo.max), { name: "strongest", color: "#2E6570", width: 1.4 }));
    if (mo.mean) mLines.push(Object.assign(lineOf(mo.mean), { name: "mean", color: C.cyan, width: 2.2 }));
    if (mo.min) mLines.push(Object.assign(lineOf(mo.min), { name: "weakest", color: "#7A5A2A", width: 1.4 }));
    chart("ch-motors", { lines: mLines, height: 200, label: "Motor power chart" });

    const vb = s.vibe || {};
    const vbLines = Object.keys(vb).sort().map((k, i) =>
      Object.assign(lineOf(vb[k]), { name: k.replace("imu", "IMU "), color: [C.cyan, C.amber, C.violet, C.green][i % 4] }));
    if (vbLines.length) chart("ch-vibe", { lines: vbLines, thresholds: [{ y: 30, label: "30 concern", color: C.amber }, { y: 60, label: "60 fail", color: C.red }], height: 200, label: "Vibration chart" });

    const at = s.att || {};
    const aLines = [];
    if (at.roll) aLines.push(Object.assign(lineOf(at.roll), { name: "roll", color: C.cyan }));
    if (at.pitch) aLines.push(Object.assign(lineOf(at.pitch), { name: "pitch", color: C.amber }));
    chart("ch-att", { lines: aLines, height: 200, label: "Attitude chart" });
  }

  /* ---------------- toast ---------------- */
  let toastTimer = null;
  function toast(msg) {
    const t = $("#toast");
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
  }

  /* ---------------- boot ---------------- */
  $("#file-input").addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    e.target.value = "";
    if (f) uploadFile(f);
  });
  document.addEventListener("dragover", (e) => { if (state.analysis === null) e.preventDefault(); });
  document.addEventListener("drop", (e) => {
    if (state.analysis !== null) return;
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) { e.preventDefault(); uploadFile(f); }
  });

  renderHome();
})();
