/* FlightLog SPA — renders the Analysis JSON produced by the engine.
   Light Instamart-inspired UI: hero + recent cards on home; sheet-style report sections
   with quick-nav category tiles, sticky rail, scroll-spy, hash deep-links and search. */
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
    const r = Math.abs(s % 60);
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
  const prio = (p) => `<span class="prio prio-${esc(String(p || "").toLowerCase())}">${esc(p)}</span>`;

  const SESSION_MSG = "Session expired — reopen the FlightLog launch link printed in the Terminal, then retry.";

  async function api(path, opts) {
    const r = await fetch(path, opts || {});
    if (!r.ok) {
      let msg = String(r.status);
      try { msg = (await r.json()).error || msg; } catch (e) { /* ignore */ }
      if (r.status === 401) msg = SESSION_MSG;
      const err = new Error(msg);
      err.status = r.status;
      throw err;
    }
    return r.json();
  }

  /* ---------------- icons ---------------- */
  const svg = (inner) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${inner}</svg>`;
  const IC = {
    overview: svg('<rect x="3" y="3" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/>'),
    fixes: svg('<path d="M14.7 6.3a4.2 4.2 0 0 0-5.4 5.4L3.5 17.5V20h2.5l5.8-5.8a4.2 4.2 0 0 0 5.4-5.4l-2.4 2.4-2.2-2.2z"/>'),
    flights: svg('<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>'),
    gps: svg('<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>'),
    rc: svg('<path d="M5 12a10 10 0 0 1 14 0"/><path d="M8.5 15.5a5 5 0 0 1 7 0"/><circle cx="12" cy="19" r="1.2" fill="currentColor" stroke="none"/>'),
    power: svg('<rect x="2" y="7" width="17" height="10" rx="3"/><path d="M22 10.5v3"/><path d="M11 8.5 9 12h2.5L10 15.5"/>'),
    propulsion: svg('<circle cx="12" cy="12" r="2"/><path d="M12 9.6c0-3 .8-5 2.6-5 1.7 0 2 3.6-.6 5M14.4 12c3 0 5 .8 5 2.6 0 1.7-3.6 2-5-.6M12 14.4c0 3-.8 5-2.6 5-1.7 0-2-3.6.6-5M9.6 12c-3 0-5-.8-5-2.6 0-1.7 3.6-2 5 .6"/>'),
    vibration: svg('<path d="M2 12h3l1.6-4 3 9 2.2-13 2.4 10 1.4-2H22"/>'),
    attitude: svg('<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5 13 13l-4.5 2.5L11 11z"/>'),
    events: svg('<path d="M8.5 6H21M8.5 12H21M8.5 18H21"/><circle cx="4" cy="6" r="1" fill="currentColor" stroke="none"/><circle cx="4" cy="12" r="1" fill="currentColor" stroke="none"/><circle cx="4" cy="18" r="1" fill="currentColor" stroke="none"/>'),
    integrity: svg('<path d="M12 3l7 3v5.2c0 4.4-3 7.8-7 9.8-4-2-7-5.4-7-9.8V6z"/><path d="m9 12 2.2 2.2L15.5 9.5"/>'),
    allchecks: svg('<rect x="3" y="3" width="18" height="18" rx="4.5"/><path d="m8 12 2.6 2.6L16 9"/>'),
    appendix: svg('<path d="M5 4.5A2.5 2.5 0 0 1 7.5 2H19v17.5H7.5A2.5 2.5 0 0 0 5 22z"/><path d="M5 19.5A2.5 2.5 0 0 1 7.5 17H19"/>'),
    download: svg('<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/>'),
    search: svg('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>'),
    quality: svg('<path d="M4 5h16v14H4z"/><path d="M8 9h8M8 13h8M8 17h5"/>'),
  };

  /* ---------------- section layout ---------------- */
  const SECTIONS = [
    { id: "overview", label: "Overview", group: null, icon: "overview", cluster: "Summary" },
    { id: "fixes", label: "Verdict & Fixes", group: "@overall", icon: "fixes", cluster: "Summary" },
    { id: "flights", label: "Flights", group: "flight", icon: "flights", cluster: "Forensics" },
    { id: "gps", label: "GPS", group: "navigation", icon: "gps", cluster: "Forensics" },
    { id: "rc", label: "RC link", group: "rc", icon: "rc", cluster: "Forensics" },
    { id: "power", label: "Power", group: "power", icon: "power", cluster: "Forensics" },
    { id: "propulsion", label: "Propulsion", group: "propulsion", icon: "propulsion", cluster: "Forensics" },
    { id: "vibration", label: "Vibration & EKF", group: "vibration", icon: "vibration", cluster: "Forensics" },
    { id: "attitude", label: "Attitude", group: "attitude", icon: "attitude", cluster: "Forensics" },
    { id: "events", label: "Events", group: null, icon: "events", cluster: "Evidence" },
    { id: "integrity", label: "Integrity", group: "integrity", icon: "integrity", cluster: "Evidence" },
    { id: "quality", label: "Data quality", group: null, icon: "quality", cluster: "Evidence" },
    { id: "allchecks", label: "All checks", group: null, icon: "allchecks", cluster: "Evidence" },
    { id: "appendix", label: "Appendix", group: null, icon: "appendix", cluster: "Evidence" },
  ];
  const CLUSTERS = ["Summary", "Forensics", "Evidence"];
  const GROUP_SECTION = {
    navigation: "gps", rc: "rc", power: "power", propulsion: "propulsion",
    vibration: "vibration", attitude: "attitude", flight: "flights", integrity: "integrity",
  };
  const C = {
    brand: "#2457C5", teal: "#2B7A78", green: "#237A4B", red: "#B23A32",
    violet: "#6B5AA6", blue: "#5B86DD", gray: "#8C99A3", amber: "#94600F",
  };
  const FINDING_ORDER = [
    "power.sag_compensation", "power.current_sensor", "power.failsafe_fired", "power.critical_action",
    "gps.position_consistency", "gps.second_receiver", "gps.loss", "gps.jamming_signature",
    "ekf.failsafe", "vibration.clipping", "vibration.level", "attitude.ending", "attitude.stability",
    "propulsion.thrust_loss", "propulsion.saturation", "propulsion.imbalance", "power.voltage_range",
    "power.capacity_usage", "flight.completion", "flight.outcome", "flight.speed_discipline",
    "rc.receiver_present", "integrity.climb_feasible", "vibration.lane_switches", "rc.failsafe_config",
  ];

  const state = {
    history: [], analysis: null, activeSection: "overview", onlyProblems: false,
    observer: null, pendingSection: null,
    eventsState: { filter: "all", q: "", expanded: false, allRendered: false },
    checksFilter: "all", searchSel: -1, searchResults: [],
    chartRange: "flights", evTotal: 0, evUtcBase: null, spyLockUntil: 0, spyScrolling: false,
    historyError: null, compare: null, compareDone: false,
  };

  /* ---------------- analysis helpers ---------------- */
  const flightsOf = (a) => (a.flights || []).filter((f) => f.kind === "flight");
  const check = (a, id) => (a.checks || []).find((c) => c.id === id) || null;
  const checksOfGroup = (a, g) => (a.checks || []).filter((c) => c.group === g);
  const scoreOf = (a, group) => {
    const s = (a.scorecard || []).find((x) => x.group === group);
    return s ? s.status : null;
  };
  function secStatus(a, def) {
    if (!def.group) return null;
    if (def.group === "@overall") return (a.headline || {}).verdict || null;
    return scoreOf(a, def.group);
  }
  function groupCounts(a, group) {
    const n = { FAIL: 0, CAUTION: 0, PASS: 0, UNKNOWN: 0 };
    checksOfGroup(a, group).forEach((c) => { n[c.status] = (n[c.status] || 0) + 1; });
    return n;
  }

  /* ---------------- tiny view builders ---------------- */
  const kpi = (v, l, s) => `<div class="kpi"><b>${v}</b><span>${esc(l)}</span>${s ? `<em>${esc(s)}</em>` : ""}</div>`;
  const kpis = (...items) => `<div class="kpis">${items.map((it) => kpi(it[0], it[1], it[2])).join("")}</div>`;
  const stat = (ic, cls, v, l, s) => `<div class="stat"><div class="stat-ic ${cls}">${ic}</div><div><div class="stat-v">${v}</div><div class="stat-l">${esc(l)}</div>${s ? `<div class="stat-s">${esc(s)}</div>` : ""}</div></div>`;
  const secStatChip = (a, group) => { const st = secStatus(a, { group }); return st ? chip(st) : ""; };
  const lineSrc = (s) => (s ? { t: s.t || [], v: s.v || [] } : null);
  const hasLine = (s) => Boolean(s && (s.t || []).length);

  function secOpen(id, title, sub, chipHtml) {
    const def = SECTIONS.find((s) => s.id === id) || { icon: "overview" };
    return `<section class="sec" id="sec-${id}">
      <div class="sec-head">
        <div class="sec-ic" aria-hidden="true">${IC[def.icon] || ""}</div>
        <div class="sec-title-wrap"><h2>${esc(title)}</h2>${sub ? `<div class="sec-sub">${esc(sub)}</div>` : ""}</div>
        ${chipHtml || ""}
      </div>`;
  }

  function checkRow(c, opts) {
    opts = opts || {};
    const st = String(c.status || "UNKNOWN").toLowerCase();
    const soft = (st === "pass" || st === "unknown") ? ' data-soft="1"' : "";
    const ev = !opts.compact && (c.evidence || []).length
      ? `<ul class="check-ev">${c.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "";
    return `<div class="check st-${st}" data-check-id="${esc(c.id)}"${soft}>
      <div class="check-mark" aria-hidden="true">${STATUS_ICON[String(c.status || "UNKNOWN").toUpperCase()] || "·"}</div>
      <div class="check-main">
        <div class="check-top"><span class="check-title">${esc(c.title)}</span><span class="check-id">${esc(c.id)}</span></div>
        <div class="check-sum">${esc(c.summary || "")}</div>${ev}
      </div></div>`;
  }

  function areaChecks(a, group) {
    const all = checksOfGroup(a, group);
    if (!all.length) return `<div class="empty">No checks in this area for this log.</div>`;
    const bad = all.filter((c) => c.status === "FAIL" || c.status === "CAUTION");
    const unk = all.filter((c) => c.status === "UNKNOWN");
    const pass = all.filter((c) => c.status === "PASS");
    return `${bad.length || unk.length ? `<div class="checks">${bad.map((c) => checkRow(c)).join("")}${unk.map((c) => checkRow(c, { compact: true })).join("")}</div>` : ""}
      ${pass.length ? `<details class="pass-group" data-soft="1"><summary>${pass.length} passed check${pass.length > 1 ? "s" : ""}</summary><div class="checks">${pass.map((c) => checkRow(c, { compact: true })).join("")}</div></details>` : ""}`;
  }

  /* ---------------- top bar ---------------- */
  function renderTopbar() {
    const a = state.analysis;
    const fileEl = $("#topbar-file");
    const act = $("#topbar-actions");
    if (!a) {
      fileEl.textContent = "";
      act.innerHTML = "";
      return;
    }
    const fw = String((a.identity || {}).firmware || "").split(" (")[0];
    fileEl.textContent = `${a.file.name} · ${fmtT((a.identity || {}).span_s)} · ${fw}`;
    fileEl.title = a.file.name;
    const rangeLabel = state.chartRange === "all" ? "whole log" : state.chartRange === "incident" ? "incident" : "flights";
    act.innerHTML = `
      <button class="btn toggle ${state.chartRange !== "flights" ? "active" : ""}" id="btn-range" aria-pressed="${state.chartRange !== "flights"}" title="Charts range: flight windows → whole log → incident window">Charts: ${rangeLabel}</button>
      <button class="btn toggle ${state.onlyProblems ? "active" : ""}" id="btn-only" aria-pressed="${state.onlyProblems}" title="Hide PASS and UNKNOWN checks">Only problems</button>
      <button class="btn" id="btn-compare">Compare</button>
      <button class="btn btn-soft" id="btn-pdf">Export</button>
      <button class="btn" id="btn-json">${IC.download} JSON</button>
      <button class="btn btn-brand" id="btn-new">Analyse another</button>`;
    $("#btn-range").onclick = () => {
      const order = ["flights", "all", "incident"];
      state.chartRange = order[(order.indexOf(state.chartRange) + 1) % order.length];
      try { localStorage.setItem("fl_chart_range", state.chartRange); } catch (e) { /* ignore */ }
      renderTopbar();
      if (state.analysis) drawCharts(state.analysis);
    };
    $("#btn-only").onclick = () => {
      state.onlyProblems = !state.onlyProblems;
      try { localStorage.setItem("fl_only_problems", state.onlyProblems ? "1" : "0"); } catch (e) { /* ignore */ }
      document.body.classList.toggle("only-problems", state.onlyProblems);
      renderTopbar();
    };
    const cb = $("#btn-compare");
    if (cb) cb.onclick = openComparePicker;
    $("#btn-pdf").onclick = downloadPdf;
    $("#btn-json").onclick = downloadJson;
    $("#btn-new").onclick = goHome;
  }

  function downloadPdf() {
    const a = state.analysis;
    if (!a || !a.id) return;
    const link = document.createElement("a");
    link.href = "/api/analysis/" + encodeURIComponent(a.id) + "/pdf";
    link.download = "";
    document.body.appendChild(link);
    link.click();
    link.remove();
    toast("Building PDF report…");
  }

  function downloadJson() {
    const a = state.analysis;
    if (!a) return;
    const blob = new Blob([JSON.stringify(a, null, 1)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = String(a.file.name || "flightlog").replace(/\.bin$/i, "") + ".analysis.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
    toast("Analysis JSON downloaded");
  }

  /* ---------------- rail ---------------- */
  function renderRail() {
    const rail = $("#rail");
    const a = state.analysis;
    if (!a) { rail.innerHTML = ""; return; }
    const fixCount = (a.fixes || []).length;
    const failCount = (a.checks || []).filter((c) => c.status === "FAIL").length;
    let html = "";
    for (const cl of CLUSTERS) {
      html += `<div class="rail-group">${cl}</div>`;
      for (const s of SECTIONS.filter((x) => x.cluster === cl)) {
        const st = secStatus(a, s);
        const dot = st ? `<i class="rdot st-${st.toLowerCase()}"></i>` : "";
        let badge = "";
        if (s.id === "fixes" && fixCount) badge = `<span class="rcount">${fixCount}</span>`;
        if (s.id === "allchecks" && failCount) badge = `<span class="rcount bad">${failCount}</span>`;
        const cur = state.activeSection === s.id ? ' aria-current="true"' : "";
        html += `<button class="rail-btn ${state.activeSection === s.id ? "active" : ""}" data-sec="${s.id}"${cur}>
          <span class="ric">${IC[s.icon] || ""}</span><span class="rlbl">${esc(s.label)}</span>${dot}${badge}</button>`;
      }
    }
    rail.innerHTML = html;
    $$(".rail-btn", rail).forEach((b) => { b.onclick = () => gotoSection(b.getAttribute("data-sec")); });
  }

  function railSetActive(id) {
    $$(".rail-btn", $("#rail")).forEach((b) => {
      const on = b.getAttribute("data-sec") === id;
      b.classList.toggle("active", on);
      if (on) b.setAttribute("aria-current", "true"); else b.removeAttribute("aria-current");
    });
  }

  /* ---------------- routing ---------------- */
  function hashFor(id, sec) {
    return "#/analysis/" + encodeURIComponent(id) + (sec && sec !== "overview" ? "/" + sec : "");
  }
  function parseHash() {
    const m = /^#\/analysis\/([0-9a-f]{16})(?:\/([a-z]+))?/.exec(location.hash || "");
    if (m) return { kind: "analysis", id: m[1], sec: m[2] || null };
    const c = /^#\/compare\/([0-9a-f]{16})\/([0-9a-f]{16})/.exec(location.hash || "");
    return c ? { kind: "compare", a: c[1], b: c[2] } : null;
  }
  function gotoSection(id, fromUser) {
    const a = state.analysis;
    if (!a) return;
    state.activeSection = id;
    railSetActive(id);
    if (fromUser !== false) {
      history.replaceState(null, "", hashFor(a.id, id));
      state.spyLockUntil = Date.now() + 250;
    }
    const el = document.getElementById("sec-" + id);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function jumpToSection(el) {
    const root = document.documentElement;
    const prev = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    el.scrollIntoView({ block: "start" });
    root.style.scrollBehavior = prev;
  }
  function goHome() {
    if (state.observer) { state.observer.disconnect(); state.observer = null; }
    state.analysis = null;
    state.compare = null;
    closeComparePicker();
    history.replaceState(null, "", location.pathname + location.search);
    closeSearch();
    renderHome();
    window.scrollTo(0, 0);
  }
  function openAnalysis(id, section) {
    return (async () => {
      const main = $("#main");
      if (state.observer) { state.observer.disconnect(); state.observer = null; }
      document.body.dataset.view = "analysis";
      main.innerHTML = `<div class="loading">Loading analysis…</div>`;
      try {
        const a = await api("/api/analysis/" + encodeURIComponent(id));
        state.analysis = a;
        state.compare = null;
        state.activeSection = section || "overview";
        state.pendingSection = section || null;
        state.eventsState = { filter: "all", q: "", expanded: false, allRendered: false };
        state.checksFilter = "all";
        history.replaceState(null, "", hashFor(id, section || "overview"));
        renderAnalysis();
      } catch (e) {
        main.innerHTML = `<div class="sec"><div class="callout err"><div class="callout-title">Could not load analysis</div>${esc(e.message)}</div></div>`;
      }
    })();
  }
  window.addEventListener("hashchange", () => {
    const h = parseHash();
    if (!h) { if (state.analysis || state.compare) renderHomeFromHash(); return; }
    if (h.kind === "compare") {
      if (!state.compare || state.compare.a.id !== h.a || state.compare.b.id !== h.b) openCompare(h.a, h.b);
      return;
    }
    if (state.analysis && state.analysis.id === h.id) {
      if (h.sec && h.sec !== state.activeSection) gotoSection(h.sec, false);
    } else {
      openAnalysis(h.id, h.sec);
    }
  });
  function renderHomeFromHash() {
    if (state.observer) { state.observer.disconnect(); state.observer = null; }
    state.analysis = null;
    state.compare = null;
    renderHome();
  }

  /* ---------------- home ---------------- */
  async function renderHome() {
    document.body.dataset.view = "home";
    renderTopbar();
    renderRail();
    $("#main").innerHTML = `
      <section class="home">
        <div class="hero">
          <div class="hero-copy">
            <span class="hero-badge">Offline · Deterministic · Local</span>
            <h1>Flight-log forensics,<br>run on your machine.</h1>
            <p class="hero-sub">Decode an ArduPilot DataFlash <code>.BIN</code> into a causal verdict, evidence-backed checks and an exportable dossier. No network, no model, no upload.</p>
          </div>
          <div class="dropzone" id="dropzone" tabindex="0" role="button" aria-label="Drop a .BIN flight log here or click to browse">
            <div class="dz-ic" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg></div>
            <div class="dz-txt">
              <div class="dz-main">Drop a DataFlash <b>.BIN</b> file</div>
              <div class="dz-sub">or <label for="file-input" class="dz-link">browse files</label> · analysed locally</div>
            </div>
          </div>
        </div>
        <div class="recents">
          <div class="recents-head"><h2>Recent analyses</h2><span class="muted small" id="recent-count"></span></div>
          <div id="recent-grid" class="recent-grid"><div class="empty">Loading…</div></div>
        </div>
      </section>`;
    bindDropzone();
    state.historyError = null;
    try { state.history = await api("/api/history"); } catch (e) { state.history = []; state.historyError = e; }
    renderRecents();
  }

  function bindDropzone() {
    const dz = $("#dropzone");
    if (!dz) return;
    dz.onclick = (e) => {
      if (e.target && e.target.closest && e.target.closest("label[for='file-input']")) return;
      $("#file-input").click();
    };
    dz.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("#file-input").click(); }
    };
    ["dragenter", "dragover"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.add("drag"); }));
    ["dragleave", "drop"].forEach((ev) => dz.addEventListener(ev, (e) => { e.preventDefault(); dz.classList.remove("drag"); }));
    dz.addEventListener("drop", (e) => {
      e.stopPropagation();
      document.body.classList.remove("dragging");
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) uploadFile(f);
    });
  }

  function renderRecents() {
    const grid = $("#recent-grid");
    if (!grid) return;
    if (state.historyError) {
      grid.innerHTML = `<div class="callout err"><div class="callout-title">Could not load history</div>${esc(state.historyError.message)}</div>`;
      return;
    }
    const h = state.history || [];
    const cnt = $("#recent-count");
    if (cnt) cnt.textContent = h.length ? `${h.length} saved` : "";
    if (!h.length) {
      grid.innerHTML = `<div class="empty">No analyses yet — drop a .BIN above to begin.</div>`;
      return;
    }
    grid.innerHTML = h.map((e) => `
      <div class="recent-card">
        <button class="rc-open" data-id="${esc(e.id)}" aria-label="Open ${esc(e.name)}">
          <span class="rc-top">${chip(e.verdict)}</span>
          <span class="rc-name">${esc(e.name)}</span>
          <span class="rc-head">${esc(e.headline || "")}</span>
          <span class="rc-meta"><span>${fmtBytes(e.size)}</span><span>${esc((e.analysed_at || "").replace("T", " ").slice(0, 16))}</span></span>
        </button>
        <button class="rc-del" data-del="${esc(e.id)}" title="Remove from history" aria-label="Remove ${esc(e.name)}">✕</button>
      </div>`).join("");
    $$(".rc-open", grid).forEach((card) => {
      card.onclick = () => openAnalysis(card.getAttribute("data-id"));
    });
    $$(".rc-del", grid).forEach((btn) => {
      btn.onclick = async (e) => {
        e.stopPropagation();
        const id = btn.getAttribute("data-del");
        const entry = (state.history || []).find((x) => x.id === id);
        if (!confirm(`Remove "${entry ? entry.name : id}" from recent analyses?`)) return;
        try {
          await api("/api/analysis/" + encodeURIComponent(id), { method: "DELETE" });
          state.history = await api("/api/history");
          renderRecents();
          toast("Removed from history");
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
      <section class="progress-view" aria-live="polite">
        <div class="pv-card">
          <div class="pv-kicker">ANALYSING</div>
          <h2>${esc(name)}</h2>
          <div class="bar"><div class="bar-fill" id="pv-fill"></div></div>
          <div class="pv-row"><span id="pv-stage">Uploading…</span><span id="pv-pct" class="mono">0%</span></div>
          <div id="pv-error" class="callout err hidden"></div>
        </div>
      </section>`;
  }
  function setProgress(pct, stage) {
    const p = Math.max(0, Math.min(100, pct));
    const f = $("#pv-fill");
    if (f) f.style.width = p + "%";
    const pc = $("#pv-pct");
    if (pc) pc.textContent = Math.round(p) + "%";
    if (stage != null) { const s = $("#pv-stage"); if (s) s.textContent = stage; }
  }
  function showProgressError(msg) {
    const box = $("#pv-error");
    if (!box) { toast(msg); return; }
    box.classList.remove("hidden");
    box.innerHTML = `<div class="callout-title">Analysis failed</div>${esc(msg)}
      <div style="margin-top:10px"><button class="btn" id="pv-back">Back to home</button></div>`;
    $("#pv-back").onclick = goHome;
  }
  function uploadFile(file) {
    if (!file) return;
    renderProgress(file.name);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/upload");
    xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) setProgress(Math.min(99, Math.round((e.loaded / e.total) * 100)), "Uploading…");
    };
    xhr.onload = () => {
      if (xhr.status !== 202) {
        let msg = "HTTP " + xhr.status;
        try { msg = JSON.parse(xhr.responseText).error || msg; } catch (e) { /* ignore */ }
        if (xhr.status === 401) msg = SESSION_MSG;
        showProgressError(msg);
        return;
      }
      try {
        const j = JSON.parse(xhr.responseText);
        setProgress(0, "Upload complete — starting analysis…");
        pollJob(j.job_id);
      } catch (e) { showProgressError("Bad response from server"); }
    };
    xhr.onerror = () => showProgressError("Upload failed — is the local FlightLog server still running?");
    xhr.send(file);
  }
  function pollJob(id) {
    const tick = async () => {
      try {
        const j = await api("/api/jobs/" + encodeURIComponent(id));
        setProgress((j.pct || 0) * 100, STAGE_LABEL[j.stage] || j.stage);
        if (j.done) {
          if (j.error) { showProgressError(j.error); return; }
          if (j.id) {
            api("/api/history").then((h) => { state.history = h; }).catch(() => {});
            openAnalysis(j.id);
            return;
          }
          showProgressError("Analysis finished without an id.");
          return;
        }
        setTimeout(tick, 350);
      } catch (e) { showProgressError(e.message); }
    };
    tick();
  }

  /* ---------------- analysis render ---------------- */
  function renderAnalysis() {
    const a = state.analysis;
    if (!a) return;
    document.body.dataset.view = "analysis";
    const se = $("#side-engine"); if (se) se.textContent = a.engine || "";
    const sf = $("#side-file"); if (sf) sf.textContent = (a.file || {}).name || "";
    document.body.classList.toggle("only-problems", state.onlyProblems);
    renderTopbar();
    renderRail();
    $("#main").innerHTML = [
      overviewHtml, fixesHtml, flightsHtml, gpsHtml, rcHtml, powerHtml, propulsionHtml,
      vibrationHtml, attitudeHtml, eventsHtml, integrityHtml, qualityHtml, allchecksHtml,
      appendixHtml,
    ].map((fn) => fn(a)).join("");
    drawCharts(a);
    bindAnalysis(a);
    setupSpy();
    if (state.pendingSection) {
      const sec = state.pendingSection;
      state.pendingSection = null;
      state.activeSection = sec;
      railSetActive(sec);
      state.spyLockUntil = Date.now() + 250;
      jumpToSection(document.getElementById("sec-" + sec));
    } else {
      jumpToSection(document.body);
    }
  }

  function spySync() {
    if (!state.analysis) return;
    const last = SECTIONS[SECTIONS.length - 1];
    let cur = SECTIONS[0].id;
    const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4;
    if (atBottom) {
      cur = last.id;
    } else {
      for (const s of SECTIONS) {
        const el = document.getElementById("sec-" + s.id);
        if (el && el.getBoundingClientRect().top <= 130) cur = s.id;
      }
    }
    if (cur !== state.activeSection) {
      state.activeSection = cur;
      railSetActive(cur);
      history.replaceState(null, "", hashFor(state.analysis.id, cur));
    }
  }

  function setupSpy() {
    if (state.observer) state.observer.disconnect();
    const obs = new IntersectionObserver(() => {
      if (state.spyScrolling || Date.now() < state.spyLockUntil) return;
      spySync();
    }, { rootMargin: "-70px 0px -55% 0px", threshold: 0 });
    SECTIONS.forEach((s) => { const el = document.getElementById("sec-" + s.id); if (el) obs.observe(el); });
    state.observer = obs;
  }

  /* ---------------- overview ---------------- */
  function primaryFlight(a) {
    const fl = flightsOf(a);
    if (!fl.length) return null;
    return fl.find((f) => f.outcome === "fell" || f.outcome === "tip_over" || f.outcome === "cut_off") || fl[0];
  }

  function phaseHtml(a) {
    const f = primaryFlight(a);
    if (!f) return "";
    const marks = (a.markers || []).filter((m) => m.flight === f.n);
    const mk = (k) => marks.find((m) => m.kind === k);
    const m = a.metrics || {};
    const cards = [["TAKEOFF", fmtT(f.start_s), ""]];
    if (f.kind === "flight") {
      if (f.peak_agl_m != null) cards.push(["PEAK HEIGHT", fmtInt(f.peak_agl_m) + " m", "above ground"]);
      if ((m.path || {}).cruise_speed_ms != null) cards.push(["CRUISE SPEED", fmt(m.path.cruise_speed_ms, 1) + " m/s", "max " + fmt(m.path.max_speed_ms, 1) + " m/s"]);
    }
    const fs = mk("fall_start");
    if (fs) cards.push(["FALL STARTS", fmtT(fs.t), m.fall && m.fall.height_m ? fmtInt(m.fall.height_m) + " m drop" : ""]);
    const im = mk("impact");
    if (im) cards.push(["IMPACT", fmtT(im.t), m.impact && m.impact.vibe_peak ? "VIBE " + fmt(m.impact.vibe_peak, 0) + " m/s²" : ""]);
    const rest = (m.attitude || {}).rest;
    if (rest) cards.push(["CAME TO REST", `${fmt(rest.pitch, 1)}° / ${fmt(rest.roll, 1)}°`, `pitch / roll · yaw ${fmt(rest.yaw, 0)}°`]);
    if (f.outcome === "landed") cards.push(["LANDED", fmtT(f.end_s), "normal"]);
    if (f.outcome === "cut_off") cards.push(["LOG ENDS", fmtT(f.end_s), "still airborne"]);
    const cd = mk("crash_disarm");
    if (cd) cards.push(["CRASH DISARM", fmtT(cd.t), "AngErr / crash check"]);
    return `<h3 class="h3">${esc(f.label)} — flight in moments</h3>
      <div class="phases">${cards.map(([k, v, s]) => `<div class="phase"><div class="ph-k">${esc(k)}</div><div class="ph-v">${v}</div>${s ? `<div class="ph-s">${esc(s)}</div>` : ""}</div>`).join("")}</div>`;
  }


  function notesCard(a) {
    const notes = a.notes || "";
    return `<div class="notes-card">
      <h3 class="h3">Analyst notes</h3>
      <textarea id="analyst-notes" class="notes-input" rows="3" placeholder="Add investigator notes for this log (stored locally; included in the PDF and evidence bundle)…">${esc(notes)}</textarea>
      <div class="notes-row"><button class="btn" id="save-notes">Save notes</button><span class="muted small" id="notes-state">${notes ? "Saved" : "No notes yet"}</span></div>
    </div>`;
  }

  const OV_SYS = {
    navigation: { label: "Navigation & GPS", section: "gps", icon: "gps" },
    rc: { label: "RC link", section: "rc", icon: "rc" },
    power: { label: "Power & safety net", section: "power", icon: "power" },
    propulsion: { label: "Propulsion", section: "propulsion", icon: "propulsion" },
    vibration: { label: "Vibration & EKF", section: "vibration", icon: "vibration" },
    attitude: { label: "Attitude & control", section: "attitude", icon: "attitude" },
    flight: { label: "Flight & ending", section: "flights", icon: "flights" },
    integrity: { label: "Recording integrity", section: "integrity", icon: "integrity" },
  };

  function ovModeBands(a) {
    const span = (a.identity || {}).span_s || 1;
    const modes = (a.events || []).filter((e) => e.kind === "mode").sort((x, y) => x.t - y.t);
    const out = [];
    const cols = ["#2457C5", "#5B86DD", "#237A4B", "#94600F", "#6B5AA6", "#8C99A3"];
    for (let i = 0; i < modes.length; i++) {
      const m = modes[i];
      const end = i + 1 < modes.length ? modes[i + 1].t : span;
      if (end > m.t) out.push({ t0: m.t, t1: end, name: m.name || m.text || "MODE", color: cols[i % cols.length] });
    }
    return out;
  }

  function ovMapSvg(a) {
    const tr = a.track || {};
    if (!tr.available || !(tr.t || []).length) return "";
    const lat = tr.lat || [], lng = tr.lng || [], rel = tr.rel_m || [];
    const home = tr.home || { lat: lat[0], lng: lng[0] };
    const kx = 111320 * Math.cos(home.lat * Math.PI / 180), ky = 110540;
    const raw = [];
    for (let i = 0; i < lat.length; i++) {
      if (!isNum(lat[i]) || !isNum(lng[i])) continue;
      raw.push({ x: (lng[i] - home.lng) * kx, y: (lat[i] - home.lat) * ky, t: tr.t[i], rel: isNum(rel[i]) ? +rel[i] : null });
    }
    if (raw.length < 2) return "";
    const dsort = raw.map((p) => Math.hypot(p.x, p.y)).sort((x, y) => x - y);
    const p95 = dsort[Math.floor(dsort.length * 0.95)] || 1;
    const cut = Math.max(2000, p95 * 3);
    const inl = raw.filter((p) => Math.hypot(p.x, p.y) <= cut);
    const pts = inl.length >= Math.max(20, raw.length * 0.5) ? inl : raw;
    const step = Math.max(1, Math.floor(pts.length / 450));
    const draw = pts.filter((_, i) => i % step === 0 || i === pts.length - 1);
    const omitted = raw.length - pts.length;
    const mission = (a.mission || []).filter((m) => m.lat != null && m.lng != null).map((m) => ({ ...m, x: (m.lng - home.lng) * kx, y: (m.lat - home.lat) * ky }));
    const W = 720, H = 300, pad = 32;
    const xs = draw.map((p) => p.x).concat(mission.map((m) => m.x), [0]);
    const ys = draw.map((p) => p.y).concat(mission.map((m) => m.y), [0]);
    let minx = Math.min.apply(null, xs), maxx = Math.max.apply(null, xs), miny = Math.min.apply(null, ys), maxy = Math.max.apply(null, ys);
    if (maxx - minx < 10) { minx -= 10; maxx += 10; }
    if (maxy - miny < 10) { miny -= 10; maxy += 10; }
    const sc = Math.min((W - 2 * pad) / (maxx - minx), (H - 2 * pad) / (maxy - miny));
    const ox = pad + ((W - 2 * pad) - (maxx - minx) * sc) / 2, oy = pad + ((H - 2 * pad) - (maxy - miny) * sc) / 2;
    const X = (x) => ox + (x - minx) * sc, Y = (y) => H - oy - (y - miny) * sc;
    const rv = draw.map((p) => p.rel).filter((v) => v != null).sort((x, y) => x - y);
    const lo = rv.length ? rv[Math.floor(rv.length * 0.02)] : 0, hi = rv.length ? rv[Math.floor(rv.length * 0.98)] : 1;
    const cols = ["#9DB7F0", "#5B86DD", "#2457C5", "#4C4AA8", "#8C99A3"];
    const bucket = (p) => p.rel == null ? 2 : Math.max(0, Math.min(4, Math.floor(((p.rel - lo) / Math.max(1, hi - lo)) * 5)));
    let out = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Flight track map">`;
    out += `<rect x="${pad}" y="${pad}" width="${W - 2 * pad}" height="${H - 2 * pad}" fill="#F7F9F8" stroke="#E3E9E6"/>`;
    for (let i = 1; i < 4; i++) {
      out += `<line x1="${pad}" x2="${W - pad}" y1="${(pad + (H - 2 * pad) * i / 4).toFixed(0)}" y2="${(pad + (H - 2 * pad) * i / 4).toFixed(0)}" stroke="#E9EEEC"/>`;
      out += `<line y1="${pad}" y2="${H - pad}" x1="${(pad + (W - 2 * pad) * i / 4).toFixed(0)}" x2="${(pad + (W - 2 * pad) * i / 4).toFixed(0)}" stroke="#E9EEEC"/>`;
    }
    for (let i = 1; i < draw.length; i++) {
      const p0 = draw[i - 1], p1 = draw[i];
      out += `<line x1="${X(p0.x).toFixed(1)}" y1="${Y(p0.y).toFixed(1)}" x2="${X(p1.x).toFixed(1)}" y2="${Y(p1.y).toFixed(1)}" stroke="${cols[bucket(p1)]}" stroke-width="2.1" stroke-linecap="round"/>`;
    }
    mission.forEach((m) => {
      out += `<rect x="${(X(m.x) - 5).toFixed(1)}" y="${(Y(m.y) - 5).toFixed(1)}" width="10" height="10" rx="2" fill="#fff" stroke="#2457C5" stroke-width="1.3"/>`;
      out += `<text x="${(X(m.x) + 7).toFixed(1)}" y="${(Y(m.y) + 3).toFixed(1)}" font-size="9" fill="#2457C5" font-family="IBM Plex Mono,monospace">${esc(m.num)}</text>`;
    });
    out += `<circle cx="${X(0).toFixed(1)}" cy="${Y(0).toFixed(1)}" r="4" fill="#237A4B" stroke="#fff" stroke-width="1.5"/>`;
    out += `<text x="${W - pad - 6}" y="${pad + 14}" text-anchor="end" font-size="9.5" fill="#52616B" font-family="IBM Plex Mono,monospace">N</text>`;
    if (omitted) out += `<text x="${pad + 6}" y="${H - pad - 6}" font-size="9.5" fill="#52616B" font-family="IBM Plex Mono,monospace">${fmtInt(omitted)} outlying fix(es) omitted from scale</text>`;
    out += "</svg>";
    return out;
  }

  function overviewHtml(a) {
    const hl = a.headline || {};
    const v = String(hl.verdict || "UNKNOWN").toLowerCase();
    const m = a.metrics || {};
    const pm = m.path || {};
    const bat = m.battery || {};
    const g0 = ((m.gps || {}).receivers || [])[0] || {};
    const span = (a.identity || {}).span_s || 0;
    const fl = flightsOf(a);
    const airS = fl.reduce((s, f) => s + (f.duration_s || 0), 0);
    const soft = (a.checks || []).filter((c) => c.status === "FAIL" || c.status === "CAUTION");
    soft.sort((x, y) => {
      const sx = x.status === "FAIL" ? 0 : 1, sy = y.status === "FAIL" ? 0 : 1;
      if (sx !== sy) return sx - sy;
      const ix = FINDING_ORDER.indexOf(x.id), iy = FINDING_ORDER.indexOf(y.id);
      return (ix < 0 ? 999 : ix) - (iy < 0 ? 999 : iy);
    });
    const topFindings = soft.slice(0, 3).map((f) => {
      const target = GROUP_SECTION[f.group] || "allchecks";
      const ev = (f.evidence || [])[0] || "";
      return `<button class="ov-finding" data-goto="${target}" data-check="${esc(f.id)}">
        <span class="ov-fi-ic ${f.status === "FAIL" ? "fail" : "caution"}">${f.status === "FAIL" ? "✕" : "!"}</span>
        <span>
          <span class="ov-fi-top"><span class="ov-fi-title">${esc(f.title)}</span><span class="ov-fi-tag">${esc(f.id)}</span></span>
          <span class="ov-fi-sum">${esc(f.summary || "")}</span>
          <span class="ov-pills"><span class="ov-pill">${esc((OV_SYS[f.group] || {}).label || f.group)}</span>${ev ? `<span class="ov-pill">${esc(ev.slice(0, 42))}${ev.length > 42 ? "…" : ""}</span>` : ""}<span class="ov-link">Inspect ›</span></span>
        </span>
      </button>`;
    }).join("");
    const score = a.scorecard || [];
    const tiles = score.map((sc) => {
      const meta = OV_SYS[sc.group] || { label: sc.title, section: "allchecks", icon: "overview" };
      const cks = checksOfGroup(a, sc.group);
      const bad = cks.filter((c) => c.status === "FAIL" || c.status === "CAUTION");
      const counts = { FAIL: 0, CAUTION: 0, PASS: 0, UNKNOWN: 0 };
      cks.forEach((c) => { counts[c.status] = (counts[c.status] || 0) + 1; });
      const bits = [counts.FAIL ? counts.FAIL + " fail" : "", counts.CAUTION ? counts.CAUTION + " caution" : "", counts.UNKNOWN ? counts.UNKNOWN + " n/a" : ""].filter(Boolean).join(" · ") || "all pass";
      return `<button class="ov-tile" data-goto="${meta.section}">
        <span class="ov-tile-top"><span class="ov-tile-ic">${IC[meta.icon] || ""}</span><span class="ov-tile-name">${esc(meta.label)}</span>${chip(sc.status)}</span>
        <span class="ov-tile-reason">${esc((bad[0] && bad[0].summary) || (cks[0] && cks[0].summary) || "No issues detected.")}</span>
        <span class="ov-tile-meta"><span>${esc(bits)}</span><span>${cks.length} checks</span></span>
      </button>`;
    }).join("");
    const flightCards = a.flights.filter((f) => f.kind === "flight").map((f) => {
      const st = f.outcome === "landed" ? "pass" : f.outcome === "cut_off" ? "fail" : "caution";
      const stt = { pass: "PASS", fail: "FAIL", caution: "CAUTION" }[st];
      return `<button class="ov-flight" data-goto="flights">
        <span class="ov-fl-top"><span class="ov-fl-no">${esc(f.n)}</span><span class="ov-fl-title">${esc(f.label)}</span>${chip(stt)}</span>
        <span class="ov-fl-facts"><span><b>${fmtT(f.duration_s)}</b><span>duration</span></span><span><b>${fmtInt(f.peak_agl_m)} m</b><span>peak AGL</span></span><span><b>${esc(f.mode || "—")}</b><span>mode</span></span></span>
      </button>`;
    }).join("");
    const bands = ovModeBands(a).map((b) => `<span class="ov-band" style="left:${(b.t0 / span * 100).toFixed(2)}%;width:${((b.t1 - b.t0) / span * 100).toFixed(2)}%;background:${b.color}22"></span>`).join("");
    const marks = (a.events || []).filter((e) => e.kind === "mode" || e.severity === "failsafe").slice(0, 60).map((e) => `<i style="left:${(e.t / span * 100).toFixed(2)}%;background:${e.kind === "mode" ? "#2457C5" : "#94600F"}"></i>`).join("");
    const mapSvg = ovMapSvg(a);
    const trackMeta = a.track && a.track.available ? `${a.track.source || "track"} · ${fmtInt(a.track.count)} fixes · height above home` : "no position data";
    return `<section class="sec" id="sec-overview" style="background:transparent;border:0;padding:0;margin:0">
      <div class="ov-card ov-verdict ${v === "caution" ? "caution" : v === "pass" ? "pass" : ""}">
        <div>
          <div class="ov-topline">${chip(hl.verdict || "UNKNOWN")}<span class="ov-kicker">Overall verdict</span>${(a.warnings || []).length ? `<span class="ov-notes" title="${esc((a.warnings || []).join(" · "))}">${a.warnings.length} note${a.warnings.length > 1 ? "s" : ""} on this log</span>` : ""}</div>
          <h1>${esc(hl.title || "")}</h1>
          <p class="ov-sum">${esc(hl.summary || "")}</p>
        </div>
        <div class="ov-facts">
          <div class="ov-fact"><b>${fmtInt(pm.peak_agl_m)} m</b><span>peak AGL</span></div>
          <div class="ov-fact"><b>${fmtT(span)}</b><span>duration</span></div>
          <div class="ov-fact"><b>${fmt(g0.lost_fix_s, 1)} s</b><span>GPS lost</span></div>
          <div class="ov-fact"><b>${fmt(bat.volt_min, 1)} V</b><span>min pack</span></div>
        </div>
      </div>
      <div class="ov-grid">
        <div class="ov-card">
          <div class="ov-card-h"><div><h3>Flight track</h3><small>${esc(trackMeta)}</small></div><div class="ov-chips"><span class="ov-chip active">Altitude</span><span class="ov-chip">Speed</span><span class="ov-chip">Mode</span></div></div>
          ${mapSvg ? `<div class="ov-map-wrap">${mapSvg}</div>
          <div class="ov-scrub"><div class="ov-scrub-track">${bands}<div class="ov-marks">${marks}</div><div class="ov-ph" style="left:60%"></div></div>
            <div class="ov-axis"><span>0s</span><span>${fmtT(span / 3)}</span><span>${fmtT(span * 2 / 3)}</span><span>${fmtT(span)}</span></div></div>` : `<div class="callout info">No position track in this log.</div>`}
          <div class="ov-map-foot"><span><i style="background:#237A4B"></i>home</span><span><i style="border:1px solid #2457C5;background:#fff"></i>planned waypoint</span><span><i style="color:#B23A32">✕</i>impact</span><span style="flex:1"></span>
            <a class="btn-ghost" href="/api/analysis/${encodeURIComponent(a.id)}/export/kml" download>KML</a>
            <a class="btn-ghost" href="/api/analysis/${encodeURIComponent(a.id)}/export/gpx" download>GPX</a>
            <a class="btn-ghost" href="/api/analysis/${encodeURIComponent(a.id)}/export/geojson" download>GeoJSON</a>
            <a class="btn-ghost" href="/api/analysis/${encodeURIComponent(a.id)}/export/csv" download>Series CSV</a></div>
        </div>
        <div class="ov-card">
          <div class="ov-card-h"><h3>Needs attention</h3><span class="ov-attn-count">${soft.length} findings</span></div>
          ${topFindings || '<div class="empty">No failing or caution findings.</div>'}
          <div class="ov-attn-foot"><span class="ov-attn-count">${score.filter((s) => s.status === "FAIL").length} systems failing</span><button class="ov-link" data-goto="allchecks" style="margin-left:0">View all ${a.checks.length} checks ›</button></div>
        </div>
      </div>
      <div class="ov-sec-head"><h3>System health</h3><span>${score.length} systems · ${(a.checks || []).filter((c) => c.status === "FAIL").length} fail · ${(a.checks || []).filter((c) => c.status === "CAUTION").length} caution</span></div>
      <div class="ov-sys-grid">${tiles}</div>
      ${flightCards ? `<div class="ov-sec-head"><h3>Flights</h3><span>${fl.length} flights · ${fmtT(airS)} airborne</span></div><div class="ov-flights">${flightCards}</div>` : ""}
      <details class="ov-card ov-what" style="margin-top:14px">
        <summary>What happened, analyst notes and export tools</summary>
        <p>${esc((a.narrative || {}).what_happened || "")}</p>
        ${notesCard(a)}
        <div class="tools-row">
          <button class="btn" id="btn-compare2">Compare with another log</button>
          <a class="btn" href="/api/analysis/${encodeURIComponent(a.id)}/html" download>Self-contained HTML</a>
          <a class="btn" href="/api/analysis/${encodeURIComponent(a.id)}/bundle" download>Evidence bundle (ZIP)</a>
        </div>
      </details>
    </section>`;
  }

  /* ---------------- fixes ---------------- */
  function fixesHtml(a) {
    const fixes = a.fixes || [];
    const steps = fixes.map((f, i) => {
      const c = check(a, f.from);
      const target = c ? (GROUP_SECTION[c.group] || "allchecks") : "allchecks";
      return `<div class="step">
        <div class="step-no">${i + 1}</div>
        <div class="step-b">
          <div class="step-title">${esc(f.title)} ${prio(f.priority)}</div>
          <div class="step-d">${esc(f.detail)}</div>
          <button class="step-from mono" data-goto="${target}" data-check="${esc(f.from || "")}">from check: ${esc(f.from || "")} ›</button>
        </div></div>`;
    }).join("");
    const sc = (a.scorecard || []).map((s) => {
      const c = groupCounts(a, s.group);
      return `<div class="vr-row"><span class="vr-name">${esc(s.title)}</span>${chip(s.status)}
        <span class="vr-counts">${c.FAIL} fail · ${c.CAUTION} caution · ${c.PASS} pass</span></div>`;
    }).join("");
    return `${secOpen("fixes", "Verdict & Fixes", "what failed, and the ranked actions before the next trial", secStatChip(a, "@overall"))}
      <h3 class="h3">Fixes — in priority order</h3>
      ${steps ? `<div class="steps">${steps}</div>` : `<div class="empty">No fixes suggested — no check failed.</div>`}
      <h3 class="h3">Group summary</h3>
      <div class="vr">${sc}</div>
    </section>`;
  }

  /* ---------------- flights ---------------- */
  function timelineStrip(a) {
    const span = (a.identity || {}).span_s || 1;
    const pct = (t) => (Math.max(0, Math.min(span, t)) / span * 100).toFixed(2) + "%";
    const air = flightsOf(a);
    const armed = ((a.segments || {}).armed_windows || []);
    const bars = armed.map((w) => `<div class="tl-armed" style="left:${pct(w.start_s)};width:calc(${pct(w.end_s)} - ${pct(w.start_s)})" title="armed ${fmtT(w.start_s)}–${fmtT(w.end_s)}"></div>`).join("");
    const fb = air.map((f) => {
      const cls = f.outcome === "landed" ? "ok" : (f.outcome === "cut_off" ? "warn" : "bad");
      return `<div class="tl-flight ${cls}" style="left:${pct(f.start_s)};width:max(4px, calc(${pct(f.end_s)} - ${pct(f.start_s)}))" title="${esc(f.label)} · ${fmtT(f.start_s)}–${fmtT(f.end_s)} · ${esc(f.outcome)}"></div>`;
    }).join("");
    return `<div class="tl">
      <div class="tl-track">${bars}${fb}</div>
      <div class="tl-axis"><span>0</span><span>${fmtT(span / 2)}</span><span>${fmtT(span)}</span></div>
      <div class="tl-legend"><span><i class="sw sw-armed"></i>armed</span><span><i class="sw sw-ok"></i>landed</span><span><i class="sw sw-bad"></i>fell / tipped</span><span><i class="sw sw-warn"></i>cut off</span></div>
    </div>`;
  }

  function flightCards(a) {
    const utc = a.identity && a.identity.utc_start ? new Date(a.identity.utc_start) : null;
    const clock = (s) => (utc ? new Date(utc.getTime() + s * 1000).toISOString().slice(11, 19) + " UTC" : "");
    const all = a.flights || [];
    if (!all.length) return `<div class="empty">No armed periods found in this log.</div>`;
    return `<div class="flight-cards">${all.map((f) => {
      const outc = f.outcome === "landed" ? "pass" : (f.kind === "bench" ? "unknown" : "fail");
      const icon = outc === "pass" ? "✓" : outc === "unknown" ? "·" : "✕";
      const win = f.kind === "flight" && utc ? `${clock(f.start_s)} – ${clock(f.end_s)}` : `elapsed ${fmtT(f.start_s)} – ${fmtT(f.end_s)}`;
      return `<div class="flight-card">
        <div class="fc-top"><span class="fc-label">${esc(f.label)}</span>
          <span class="chip st-${outc}"><b>${icon}</b>${esc(String(f.outcome).replace("_", " "))}</span></div>
        <div class="fc-row"><span class="mono">${fmtT(f.duration_s)}</span><span class="muted small">${esc(win)}</span></div>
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
    const pm = (a.metrics || {}).path || {};
    const fl = flightsOf(a);
    const airS = fl.reduce((s, f) => s + (f.duration_s || 0), 0);
    const s = a.series || {};
    const alt = s.alt || {};
    const hasAlt = hasLine(alt.baro_amsl) || hasLine(alt.gps_amsl) || hasLine(alt.lidar_agl);
    const hasSpeed = hasLine((s.speed || {}).ground) || hasLine((s.speed || {}).vertical);
    return `${secOpen("flights", "Flights", "armed windows, airborne episodes and how each flight ended", secStatChip(a, "flight"))}
      ${kpis(
        [fmtT(airS), "airborne"], [String(fl.length), "flights"], [fmtInt(pm.max_out_m) + " m", "max distance"],
        [pm.path_m != null ? fmtInt(pm.path_m) + " m" : "—", "path"], [fmt(pm.cruise_speed_ms, 1) + " m/s", "cruise speed"],
        [fmt(pm.max_speed_ms, 1) + " m/s", "max speed"])}
      ${timelineStrip(a)}
      ${flightCards(a)}
      ${hasAlt ? `<div class="chart-card"><h4>Altitude (m) <span>baro AMSL · GPS AMSL · lidar AGL</span></h4><div class="chart-box" id="ch-alt"></div></div>` : ""}
      ${hasSpeed ? `<div class="chart-card"><h4>Speed (m/s) <span>ground speed · vertical speed (down +)</span></h4><div class="chart-box" id="ch-speed"></div></div>` : ""}
      <h3 class="h3">Flight checks</h3>${areaChecks(a, "flight")}
    </section>`;
  }


  function trackMapHtml(a) {
    const tr = a.track || {};
    const id = encodeURIComponent(a.id || "");
    const exp = `<div class="export-row"><span class="small muted">Export:</span>
      <a class="btn btn-line btn-sm" href="/api/analysis/${id}/export/kml" download>KML</a>
      <a class="btn btn-line btn-sm" href="/api/analysis/${id}/export/gpx" download>GPX</a>
      <a class="btn btn-line btn-sm" href="/api/analysis/${id}/export/geojson" download>GeoJSON</a>
      <a class="btn btn-line btn-sm" href="/api/analysis/${id}/export/csv" download>Series CSV</a></div>`;
    if (!tr.available || !(tr.t || []).length) {
      return `<div class="callout info"><div class="callout-title">Flight track</div>No position data in this log.${exp}</div>`;
    }
    const lat = tr.lat || [], lng = tr.lng || [], rel = tr.rel_m || [], spd = tr.spd_ms || [], ts = tr.t || [];
    const home = tr.home || { lat: lat[0], lng: lng[0] };
    const hlat = +home.lat, hlng = +home.lng;
    const kx = 111320 * Math.cos(hlat * Math.PI / 180), ky = 110540;
    const raw = [];
    for (let i = 0; i < lat.length; i++) {
      if (!isNum(lat[i]) || !isNum(lng[i])) continue;
      raw.push({ x: (lng[i] - hlng) * kx, y: (lat[i] - hlat) * ky, t: ts[i], rel: isNum(rel[i]) ? +rel[i] : null, spd: isNum(spd[i]) ? +spd[i] : null, lat: lat[i], lng: lng[i] });
    }
    if (raw.length < 2) return `<div class="callout info"><div class="callout-title">Flight track</div>Not enough position fixes.${exp}</div>`;
    const dists = raw.map((p) => Math.hypot(p.x, p.y)).sort((x, y) => x - y);
    const p95 = dists[Math.floor(dists.length * 0.95)] || dists[dists.length - 1];
    const cutoff = Math.max(2000, p95 * 3);
    const inliers = raw.filter((p) => Math.hypot(p.x, p.y) <= cutoff);
    const omitted = raw.length - inliers.length;
    const pts = inliers.length >= Math.max(20, raw.length * 0.5) ? inliers : raw;
    const stride = Math.max(1, Math.ceil(pts.length / 600));
    const draw = [];
    for (let i = 0; i < pts.length; i += stride) draw.push(pts[i]);
    if (draw[draw.length - 1] !== pts[pts.length - 1]) draw.push(pts[pts.length - 1]);
    const mission = (a.mission || []).filter((m) => m.lat != null && m.lng != null).map((m) => ({ ...m, x: (m.lng - hlng) * kx, y: (m.lat - hlat) * ky }));
    const markers = (a.markers || []).filter((m) => ["takeoff", "impact", "fall_start", "crash_disarm"].includes(m.kind));
    const markerPts = markers.map((m) => {
      let best = null, bd = 1e30;
      for (const p of raw) { const d = Math.abs(p.t - m.t); if (d < bd) { bd = d; best = p; } }
      return best ? { ...m, x: best.x, y: best.y } : null;
    }).filter(Boolean);
    const est = tr.last_estimate ? { x: (tr.last_estimate.lng - hlng) * kx, y: (tr.last_estimate.lat - hlat) * ky } : null;
    const xs = draw.map((p) => p.x).concat(mission.map((m) => m.x)).concat([0]);
    const ys = draw.map((p) => p.y).concat(mission.map((m) => m.y)).concat([0]);
    if (est) { xs.push(est.x); ys.push(est.y); }
    let minx = Math.min.apply(null, xs), maxx = Math.max.apply(null, xs), miny = Math.min.apply(null, ys), maxy = Math.max.apply(null, ys);
    if (maxx - minx < 10) { minx -= 10; maxx += 10; }
    if (maxy - miny < 10) { miny -= 10; maxy += 10; }
    const W = 760, H = 320, pad = 34;
    const sc = Math.min((W - 2 * pad) / (maxx - minx), (H - 2 * pad) / (maxy - miny));
    const ox = pad + ((W - 2 * pad) - (maxx - minx) * sc) / 2;
    const oy = pad + ((H - 2 * pad) - (maxy - miny) * sc) / 2;
    const X = (x) => ox + (x - minx) * sc;
    const Y = (y) => H - oy - (y - miny) * sc;
    const relVals = draw.map((p) => p.rel).filter((v) => v != null);
    const useRel = relVals.length >= 2;
    const relSorted = relVals.slice().sort((a, b) => a - b);
    const lo = useRel ? relSorted[Math.floor(relSorted.length * 0.02)] : 0;
    const hi = useRel ? relSorted[Math.min(relSorted.length - 1, Math.floor(relSorted.length * 0.98))] : 0;
    const cols = ["#2F7F7A", "#1B5E66", "#585278", "#94600F", "#A83A30"];
    const bucket = (p) => {
      if (!useRel || p.rel == null) return 1;
      return Math.min(cols.length - 1, Math.floor(((p.rel - lo) / Math.max(1e-9, hi - lo)) * cols.length));
    };
    let lines = "";
    for (let i = 1; i < draw.length; i++) {
      const p0 = draw[i - 1], p1 = draw[i];
      lines += `<line x1="${X(p0.x).toFixed(1)}" y1="${Y(p0.y).toFixed(1)}" x2="${X(p1.x).toFixed(1)}" y2="${Y(p1.y).toFixed(1)}" stroke="${cols[bucket(p1)]}" stroke-width="2" stroke-linecap="round"/>`;
    }
    let grid = "";
    for (let i = 1; i < 4; i++) {
      grid += `<line x1="${pad}" x2="${W - pad}" y1="${(H * i / 4).toFixed(0)}" y2="${(H * i / 4).toFixed(0)}" stroke="#EDF0F4" stroke-width="1"/>`;
      grid += `<line y1="${pad}" y2="${H - pad}" x1="${(W * i / 4).toFixed(0)}" x2="${(W * i / 4).toFixed(0)}" stroke="#EDF0F4" stroke-width="1"/>`;
    }
    let mk = "";
    const mc = { takeoff: "#2B6B4B", impact: "#A83A30", fall_start: "#A83A30", crash_disarm: "#585278" };
    markerPts.forEach((m) => {
      mk += `<circle cx="${X(m.x).toFixed(1)}" cy="${Y(m.y).toFixed(1)}" r="4.5" fill="${mc[m.kind] || "#8A94A3"}" stroke="#fff" stroke-width="1.5"><title>${esc(m.label || m.kind)} (T+${fmt(m.t, 1)} s)</title></circle>`;
    });
    mission.forEach((m) => {
      mk += `<g><rect x="${(X(m.x) - 5).toFixed(1)}" y="${(Y(m.y) - 5).toFixed(1)}" width="10" height="10" rx="2" fill="#585278"><title>WP ${esc(m.num)} · ${esc(m.label)}${m.alt_m != null ? " · " + esc(m.alt_m) + " m " + esc(m.alt_ref || "") : ""}</title></rect><text x="${(X(m.x) + 7).toFixed(1)}" y="${(Y(m.y) + 3).toFixed(1)}" font-size="9" fill="#585278">${esc(m.num)}</text></g>`;
    });
    mk += `<circle cx="${X(0).toFixed(1)}" cy="${Y(0).toFixed(1)}" r="4" fill="#2B6B4B" stroke="#fff" stroke-width="1.5"><title>Home</title></circle>`;
    if (est) mk += `<g><line x1="${(X(est.x) - 5).toFixed(1)}" y1="${(Y(est.y) - 5).toFixed(1)}" x2="${(X(est.x) + 5).toFixed(1)}" y2="${(Y(est.y) + 5).toFixed(1)}" stroke="#B03A2E" stroke-width="2"/><line x1="${(X(est.x) - 5).toFixed(1)}" y1="${(Y(est.y) + 5).toFixed(1)}" x2="${(X(est.x) + 5).toFixed(1)}" y2="${(Y(est.y) - 5).toFixed(1)}" stroke="#B03A2E" stroke-width="2"><title>Extrapolated end ±${esc(tr.last_estimate.uncertainty_m)} m</title></line></g>`;
    const svg = `<svg viewBox="0 0 ${W} ${H}" class="fl-map-svg" role="img" aria-label="Flight track map">
      ${grid}<rect x="${pad}" y="${pad}" width="${W - 2 * pad}" height="${H - 2 * pad}" fill="none" stroke="#D5DDE3" stroke-width="1"/>
      ${lines}${mk}
      <text x="${W - pad - 6}" y="${pad + 14}" text-anchor="end" font-size="10" fill="#55606C">N ↑</text>
      <text x="${pad + 4}" y="${H - 8}" font-size="10" fill="#55606C">${(maxx - minx).toFixed(0)} m across</text>
    </svg>`;
    const note = omitted ? `<div class="small muted">${omitted} outlying fix(es) beyond ${fmtInt(cutoff)} m from home omitted from the map scale.</div>` : "";
    const estTxt = tr.last_estimate ? `<div class="small muted">Extrapolated end: ${fmt(tr.last_estimate.uncertainty_m, 0)} m uncertainty from ${fmt(tr.last_estimate.dt_s, 1)} s after last fix.</div>` : "";
    return `<div class="chart-card map-card">
      <h4>Flight track <span>${esc(tr.source || "")} · ${fmtInt(tr.count)} fixes · colour = ${useRel ? "height above home" : "flight path"}</span></h4>
      <div class="fl-map">${svg}</div>
      <div class="map-legend"><span><i style="background:#2B6B4B"></i>home</span><span><i style="background:#585278"></i>planned waypoint</span>${est ? '<span><i class="mx" style="color:#A83A30"></i>extrapolated end</span>' : ""}<span class="muted">${useRel ? `height ${fmt(lo, 0)}–${fmt(hi, 0)} m` : ""}</span></div>
      ${note}${estTxt}${exp}
    </div>`;
  }

  function missionHtml(a) {
    const ms = a.mission || [];
    if (!ms.length) return "";
    const rows = ms.map((m) => `<tr>
      <td class="num">${esc(m.num)}</td><td>${esc(m.label)}</td>
      <td class="mono">${m.lat != null ? fmt(m.lat, 5) + ", " + fmt(m.lng, 5) : "—"}</td>
      <td>${m.alt_m != null ? fmt(m.alt_m, 0) + " m " + esc(m.alt_ref || "") : "—"}</td>
      <td>${m.closest_m != null ? (m.reached ? "reached" : "closest " + fmt(m.closest_m, 0) + " m") + " at " + fmtT(m.closest_t) : "—"}</td></tr>`).join("");
    return `<h3 class="h3">Mission waypoints <span class="h3s">${ms.length} planned command(s) · closest-approach measured on the logged track</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th class="num">#</th><th>Command</th><th>Lat, Lng</th><th>Alt</th><th>Closest approach</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  /* ---------------- GPS ---------------- */
  function gpsHtml(a) {
    const ck = check(a, "gps.jamming_signature");
    const g = (a.metrics || {}).gps || {};
    const recs = g.receivers || [];
    const r0 = recs[0] || {};
    const inn = g.innovation || {};
    const lost = r0.lost_fix_runs || [];
    const jumps = r0.jumps || [];
    const s = a.series || {};
    const gp = s.gps || {};
    const lostTbl = lost.length ? `<h3 class="h3">Lost-fix intervals</h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Fix lost</th><th>Regained</th><th class="num">Duration</th></tr></thead>
      <tbody>${lost.map((r) => `<tr><td class="mono">${fmtT(r.t0)}</td><td class="mono">${fmtT(r.t1)}</td><td class="num">${fmt(r.dur, 1)} s</td></tr>`).join("")}</tbody></table></div>` : "";
    const jumpTbl = jumps.length ? `<h3 class="h3">Position jumps vs EKF <span class="h3s">first divergence &gt; 100 m</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>From</th><th>To</th><th class="num">Duration</th><th class="num">Max gap</th></tr></thead>
      <tbody>${jumps.map((j) => `<tr><td class="mono">${fmtT(j.t0)}</td><td class="mono">${fmtT(j.t1)}</td><td class="num">${fmt(j.dur, 1)} s</td><td class="num">${fmtInt(j.max_gap_m)} m</td></tr>`).join("")}</tbody></table></div>` : "";
    return `${secOpen("gps", "GPS", "fix quality, interference signature and the second receiver", secStatChip(a, "navigation"))}
      <div class="verdict-line">${chip(ck ? ck.status : "UNKNOWN")}<span>${esc(ck ? ck.summary : "GPS not assessed in this log")}</span></div>
      ${kpis(
        [fmt(r0.fix_pct, 1) + "%", "valid fix", fmtInt(r0.samples) + " samples"],
        [(r0.sats_min == null ? "—" : r0.sats_min) + "–" + (r0.sats_max == null ? "—" : r0.sats_max), "satellites"],
        [fmt(r0.hdop_min, 2) + "–" + fmt(r0.hdop_max, 2), "HDOP"],
        [fmt(r0.hacc_max, 2) + " / " + fmt(r0.vacc_max, 2) + " m", "HAcc / VAcc max"],
        [fmt(r0.lost_fix_s, 1) + " s", "lost fix", lost.length + " interval(s)"],
        [String(jumps.length), "position jumps"])}
      ${trackMapHtml(a)}
      ${missionHtml(a)}
      <div class="grid2">
        ${hasLine(gp.nsats) ? `<div class="chart-card"><h4>Satellites in view</h4><div class="chart-box" id="ch-nsats"></div></div>` : ""}
        ${hasLine(gp.hdop) ? `<div class="chart-card"><h4>HDOP <span>lower is better</span></h4><div class="chart-box" id="ch-hdop"></div></div>` : ""}
      </div>
      ${lostTbl}${jumpTbl}
      ${recs.length > 1 ? `<h3 class="h3">Second receiver — GPS2</h3><div class="callout info">${esc((check(a, "gps.second_receiver") || {}).summary || "")}</div>` : ""}
      <h3 class="h3">EKF innovation test ratios <span class="h3s">gate 1.0 — above it the estimator rejected the measurement</span></h3>
      ${kpis([fmt(inn.sv, 2), "SV"], [fmt(inn.sp, 2), "SP"], [fmt(inn.sh, 2), "SH"], [fmt(inn.sm, 2), "SM · mag"],
        [String(inn.outliers == null ? "—" : inn.outliers), "outage outliers", "> 10× gate"])}
      <h3 class="h3">Navigation checks</h3>${areaChecks(a, "navigation")}
    </section>`;
  }

  /* ---------------- RC ---------------- */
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
          <ul>${(lq.evidence || []).map((e) => `<li>${esc(e)}</li>`).join("")}</ul></div>` : "";
    const rs = (a.series || {}).rc || {};
    const hasRcLine = Object.keys(rs).some((k) => hasLine(rs[k]));
    return `${secOpen("rc", "RC link", "receiver presence, failsafe configuration, and whether jamming can be assessed", secStatChip(a, "rc"))}
      <div class="verdict-line">${chip(verdict ? verdict.status : "UNKNOWN")}<span>${esc(verdict ? verdict.summary : "")}</span></div>
      <dl class="kv">${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
      ${hasRcLine ? `<div class="chart-card"><h4>RC input channels (µs) <span>first four channels — pilot stick and switch activity</span></h4><div class="chart-box" id="ch-rc"></div></div>` : ""}
      ${callout}
      <h3 class="h3">RC checks</h3>${areaChecks(a, "rc")}
    </section>`;
  }

  /* ---------------- power ---------------- */
  function powerHtml(a) {
    const b = (a.metrics || {}).battery || {};
    const cfg = ((a.config || {}).relevant) || {};
    const timer = cfg.BATT_LOW_TIMER;
    const pl = b.voltR_plateau;
    const fs = b.failsafe_events || [];
    const runs = b.runs_below_low || [];
    const s = a.series || {};
    const hasVolt = hasLine((s.voltage || {}).measured) || hasLine((s.voltage || {}).resting);
    const hasCurr = hasLine((s.current || {}).amps);
    const runsTbl = runs.length ? `<h3 class="h3">Low-voltage runs <span class="h3s">threshold BATT_LOW_VOLT ${cfg.BATT_LOW_VOLT != null ? esc(String(cfg.BATT_LOW_VOLT)) + " V" : ""} · timer ${timer != null ? esc(String(timer)) + " s" : "not set"}</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Below threshold from</th><th>To</th><th class="num">Duration</th><th class="num">vs timer</th></tr></thead>
      <tbody>${runs.map((r) => `<tr><td class="mono">${fmtT(r.t0)}</td><td class="mono">${fmtT(r.t1)}</td><td class="num">${fmt(r.dur, 1)} s</td>
        <td class="num">${timer != null ? (r.dur >= timer ? "≥ " : "< ") + esc(String(timer)) + " s" : "—"}</td></tr>`).join("")}</tbody></table></div>` : "";
    const fsTbl = fs.length ? `<h3 class="h3">Battery failsafe events</h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Time</th><th>Phase</th><th>Logged message</th></tr></thead>
      <tbody>${fs.map((e) => `<tr><td class="mono">${fmtT(e.t)}</td><td>${esc(e.phase)}</td><td>${esc(e.text)}</td></tr>`).join("")}</tbody></table></div>` : "";
    return `${secOpen("power", "Power & safety net", "pack voltage, the source the failsafe checks, and the safety net", secStatChip(a, "power"))}
      ${kpis(
        [fmt(b.volt_start, 1) + " V", "pack at start"],
        [fmt(b.volt_min_airborne != null ? b.volt_min_airborne : b.volt_min, 1) + " V", "min in flight", "min overall " + fmt(b.volt_min, 1) + " V"],
        [b.has_current ? fmt(b.current_max, 1) + " A" : "no current", "peak current", b.has_current ? "mean " + fmt(b.current_mean, 2) + " A" : "not logged"],
        [fmt(b.mah, 1) + " mAh", "consumed (CurrTot)"],
        [b.rem_pct_min == null ? "—" : fmt(b.rem_pct_min, 0) + "–" + fmt(b.rem_pct_max, 0) + "%", "reported charge"],
        [b.monitored || "—", "failsafe monitored source", "BATT_FS_VOLTSRC=" + (b.fs_voltsrc == null ? "—" : b.fs_voltsrc)],
        [pl ? fmt(pl.value, 1) + " V" : "—", "longest resting-voltage plateau", pl ? fmtT(pl.t0) + " → " + fmtT(pl.t1) + " (" + Math.round(pl.dur) + " s)" : ""])}
      ${hasVolt ? `<div class="chart-card"><h4>Voltage (V) <span>measured · resting estimate (failsafe source) · thresholds</span></h4><div class="chart-box" id="ch-volt"></div></div>` : ""}
      ${runsTbl}${fsTbl}
      ${hasCurr ? `<div class="chart-card"><h4>Current (A)</h4><div class="chart-box" id="ch-curr"></div></div>` : ""}
      <h3 class="h3">Power checks</h3>${areaChecks(a, "power")}
    </section>`;
  }

  /* ---------------- propulsion ---------------- */
  function propulsionHtml(a) {
    const m = (a.metrics || {}).motors || {};
    const fin = m.final_pct || [];
    const s = a.series || {};
    const hasMotors = hasLine((s.motors || {}).mean);
    const bars = fin.length ? `<div class="motor-bars">${fin.map((v, i) => `
      <div class="mbar"><span class="mbar-name">M${i + 1}</span>
        <div class="mbar-track"><div class="mbar-fill" style="width:${Math.max(0, Math.min(100, v))}%"></div></div>
        <span class="mbar-val">${fmt(v, 0)}%</span></div>`).join("")}</div>` : "";
    return `${secOpen("propulsion", "Propulsion", "motor effort, balance and thrust warnings", secStatChip(a, "propulsion"))}
      ${kpis(
        [fmt(m.cruise_pct, 0) + "%", "cruise mean power"],
        [fmt(m.saturation_s, 1) + " s", "time any motor ≥ 90%"],
        [String(m.thrust_loss_msgs == null ? "—" : m.thrust_loss_msgs), "thrust-loss warnings"],
        [String(m.motor_tests == null ? "—" : m.motor_tests), "motor-test starts"],
        [fmt(m.imbalance_final, 0) + "%", "final motor spread", (m.channels || []).length + " channels"])}
      ${hasMotors ? `<div class="chart-card"><h4>Motor power (%) <span>mean with strongest / weakest motor</span></h4><div class="chart-box" id="ch-motors"></div></div>` : ""}
      ${bars ? `<h3 class="h3">Final 10 seconds — per motor</h3><div class="chart-card">${bars}</div>` : ""}
      <h3 class="h3">Propulsion checks</h3>${areaChecks(a, "propulsion")}
    </section>`;
  }

  /* ---------------- vibration ---------------- */

  function spectrumHtml(a) {
    const spec = (a.metrics || {}).spectrum;
    if (!spec || !spec.series || !(spec.freq_hz || []).length) {
      return `<div class="callout info"><div class="callout-title">Raw accelerometer spectrum</div>No raw IMU batch samples (ISBH/ISBD) in this log — frequency spectrum not available.</div>`;
    }
    const peaks = spec.peaks || [];
    const rows = peaks.map((p) => `<tr><td>IMU ${esc(p.instance)}</td><td>${esc(p.axis)}</td><td class="num">${fmt(p.freq_hz, 1)} Hz</td><td class="num">${fmt(p.rel_db, 1)} dB</td></tr>`).join("");
    return `<div class="chart-card"><h4>Raw accelerometer spectrum <span>Welch, ${fmtInt(spec.blocks)} blocks @ ${fmt(spec.sample_rate_hz, 0)} Hz · relative dB</span></h4><div class="chart-box" id="ch-spectrum"></div></div>
      ${rows ? `<h3 class="h3">Spectrum peaks <span class="h3s">relative to the strongest peak; batch-sampler units are unscaled</span></h3><div class="tbl-wrap"><table class="tbl"><thead><tr><th>IMU</th><th>Axis</th><th class="num">Frequency</th><th class="num">Relative level</th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}`;
  }

  function vibrationHtml(a) {
    const v = (a.metrics || {}).vibe || {};
    const per = v.per_imu || {};
    const mf = v.max_flight_z || {};
    const pz = v.peak_z || {};
    const cd = v.clip_delta || {};
    const keys = Object.keys(per).sort();
    const s = a.series || {};
    const hasVibe = s.vibe && Object.keys(s.vibe).length;
    const rows = keys.map((k) => `<tr><td><b>IMU ${esc(k)}</b></td>
      <td class="num">${fmt((per[k] || {}).mean_z, 1)}</td><td class="num">${fmt(mf[k], 1)}</td>
      <td class="num">${fmt(pz[k], 1)}</td><td class="num">${fmtInt(cd[k] || 0)}</td></tr>`).join("");
    const ekf = (a.metrics || {}).ekf || {};
    return `${secOpen("vibration", "Vibration & EKF", "IMU vibration, clipping, and estimator stability", secStatChip(a, "vibration"))}
      ${kpis(
        [String(ekf.lane_switches == null ? "—" : ekf.lane_switches), "EKF lane switches"],
        [String(ekf.failsafe_events == null ? "—" : ekf.failsafe_events), "EKF failsafe indications"],
        [fmtT(v.peak_t || 0), "global VIBE peak time", v.peak_z ? "peak " + fmt(Math.max.apply(null, Object.values(v.peak_z).map((x) => x || 0)), 1) + " m/s²" : ""])}
      ${hasVibe ? `<div class="chart-card"><h4>VIBE Z per IMU (m/s²) <span>30 = concern, 60 = fail</span></h4><div class="chart-box" id="ch-vibe"></div></div>` : ""}
      ${keys.length ? `<h3 class="h3">Per-IMU summary</h3>
        <div class="tbl-wrap"><table class="tbl"><thead><tr><th>IMU</th><th class="num">mean Z</th><th class="num">max Z in flight</th><th class="num">peak Z</th><th class="num">clip counter Δ</th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}
      ${spectrumHtml(a)}
      <h3 class="h3">Vibration & EKF checks</h3>${areaChecks(a, "vibration")}
    </section>`;
  }

  /* ---------------- attitude ---------------- */
  function attitudeHtml(a) {
    const at = (a.metrics || {}).attitude || {};
    const fl = at.flight || {};
    const rest = at.rest;
    const s = a.series || {};
    const att = s.att || {};
    const hasAtt = hasLine(att.roll) || hasLine(att.pitch);
    return `${secOpen("attitude", "Attitude", "tilt, heading and how the aircraft came to rest", secStatChip(a, "attitude"))}
      ${kpis(
        [fmt(fl.roll_mean, 1) + "° ±" + fmt(fl.roll_std, 1), "roll mean ± std"],
        [fmt(fl.pitch_mean, 1) + "° ±" + fmt(fl.pitch_std, 1), "pitch mean ± std"],
        [fmt(fl.tilt_max, 0) + "°", "max tilt in flight"],
        [fmt(fl.yaw_mean, 0) + "° ±" + fmt(fl.yaw_std, 1), "heading mean ± std"],
        [rest ? `${fmt(rest.roll, 1)}° / ${fmt(rest.pitch, 1)}°` : "—", "rest pose roll / pitch", rest ? "yaw " + fmt(rest.yaw, 0) + "°, σ " + fmt(rest.std, 2) + "°" : "no rest period"])}
      ${hasAtt ? `<div class="chart-card"><h4>Roll and pitch (°)</h4><div class="chart-box" id="ch-att"></div></div>` : ""}
      <h3 class="h3">Attitude checks</h3>${areaChecks(a, "attitude")}
    </section>`;
  }

  /* ---------------- events ---------------- */
  function isHighlight(e) {
    if (e.kind === "mode" || e.kind === "arm") return true;
    if (e.severity === "failsafe") return true;
    if (e.kind === "err") return !String(e.code || "").startsWith("EKF_PRIMARY");
    if (e.kind === "msg") return /fail|crash|thrust|glitch|prearm|disarm|critical|low /i.test(e.text || "");
    return false;
  }

  function eventRow(e, base) {
    const kindLabel = { mode: "MODE", ev: "EV", err: "ERR", msg: "MSG", arm: "ARM", ver: "VER" };
    const utc = base ? new Date(base.getTime() + e.t * 1000).toISOString().slice(11, 19) : "—";
    return `<tr data-kind="${esc(e.kind)}" data-hl="${isHighlight(e) ? "1" : "0"}" data-text="${esc(String(e.text || "").toLowerCase())}">
      <td class="mono">${fmtT(e.t)}</td><td class="mono muted">${utc}</td>
      <td><span class="evkind k-${esc(e.kind)}">${kindLabel[e.kind] || esc(String(e.kind).toUpperCase())}</span></td>
      <td class="ev-text sev-${esc(e.severity)}">${esc(e.text)}</td></tr>`;
  }

  function eventsHtml(a) {
    const evs = a.events || [];
    const base = a.identity && a.identity.utc_start ? new Date(a.identity.utc_start) : null;
    state.evUtcBase = base;
    state.evTotal = evs.length;
    state.eventsState.allRendered = false;
    const hlRows = evs.filter(isHighlight).map((e) => eventRow(e, base)).join("");
    const body = hlRows || (evs.length ? "" : `<tr><td colspan="4" class="empty">No events logged.</td></tr>`);
    return `${secOpen("events", "Events", `every decoded MODE, EV, ERR and MSG record — ${evs.length} in this log`, "")}
      <div class="events-tools">
        <div class="esearch"><input id="ev-search" type="search" placeholder="Search events…" aria-label="Search events" value="${esc(state.eventsState.q)}"></div>
        <div class="fchips" id="ev-chips">
          <button class="fchip ${state.eventsState.filter === "all" ? "active" : ""}" data-f="all">All</button>
          <button class="fchip ${state.eventsState.filter === "mode" ? "active" : ""}" data-f="mode">Modes</button>
          <button class="fchip ${state.eventsState.filter === "ev,arm,ver" ? "active" : ""}" data-f="ev,arm,ver">Events</button>
          <button class="fchip ${state.eventsState.filter === "err" ? "active" : ""}" data-f="err">Errors</button>
          <button class="fchip ${state.eventsState.filter === "msg" ? "active" : ""}" data-f="msg">Messages</button>
        </div>
        <span class="ev-count muted small" id="ev-count"></span>
      </div>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Elapsed</th><th>UTC</th><th>Kind</th><th>Event</th></tr></thead>
        <tbody id="ev-body">${body}</tbody></table></div>
      <div class="ev-more"><button class="btn btn-line" id="ev-toggle"></button></div>
    </section>`;
  }

  function applyEvents() {
    const body = $("#ev-body");
    if (!body) return;
    const a = state.analysis;
    const st = state.eventsState;
    const evs = (a && a.events) || [];
    const total = evs.length;
    const q = st.q.trim().toLowerCase();
    const needAll = st.expanded || Boolean(q);
    if (needAll && !st.allRendered) {
      body.innerHTML = evs.map((e) => eventRow(e, state.evUtcBase)).join("")
        || `<tr><td colspan="4" class="empty">No events logged.</td></tr>`;
      st.allRendered = true;
    }
    const rows = $$("tr[data-kind]", body);
    let shown = 0;
    let hl = 0;
    rows.forEach((r) => {
      if (r.getAttribute("data-hl") === "1") hl++;
      const kind = r.getAttribute("data-kind") || "";
      const kindOk = st.filter === "all" || st.filter.split(",").includes(kind);
      const qOk = !q || (r.getAttribute("data-text") || "").includes(q);
      const hlOk = st.expanded || Boolean(q) || r.getAttribute("data-hl") === "1";
      const vis = kindOk && qOk && hlOk;
      r.classList.toggle("hidden", !vis);
      if (vis) shown++;
    });
    const cnt = $("#ev-count");
    if (cnt) cnt.textContent = `${shown} of ${total} shown`;
    const btn = $("#ev-toggle");
    if (btn) {
      btn.classList.toggle("hidden", Boolean(q) || total <= hl);
      btn.textContent = st.expanded
        ? `Show highlights only (${hl} of ${total})`
        : `Show all ${total} events`;
    }
  }

  /* ---------------- integrity ---------------- */
  function integrityHtml(a) {
    return `${secOpen("integrity", "Integrity", "recording continuity and independent cross-checks", secStatChip(a, "integrity"))}
      ${areaChecks(a, "integrity")}
    </section>`;
  }


  /* ---------------- data quality ---------------- */
  function qualityHtml(a) {
    const q = a.data_quality || {};
    const ck = q.checks || {};
    const streams = q.streams || [];
    const gaps = q.gaps || [];
    const frozen = q.frozen || [];
    const unknown = ck.unknown_items || [];
    const streamRows = streams.map((x) => `<span class="${x.count ? "" : "muted"}">${esc(x.label)} ${x.count ? "<b>" + fmtInt(x.count) + "</b>" : "—"}</span>`).join("");
    const gapTbl = gaps.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Message</th><th class="num">Normal interval</th><th class="num">Gaps</th><th class="num">Max gap</th><th class="num">First max at</th></tr></thead><tbody>${gaps.map((g) => `<tr><td class="mono">${esc(g.message)}</td><td class="num">${fmt(g.normal_s, 2)} s</td><td class="num">${esc(g.gaps)}</td><td class="num">${fmt(g.max_gap_s, 1)} s</td><td class="num mono">${fmtT(g.at_t)}</td></tr>`).join("")}</tbody></table></div>` : `<div class="small muted">No recording gaps detected in the checked streams.</div>`;
    const unkRows = unknown.map((u) => `<div class="unk-row"><span class="check-id">${esc(u.id)}</span><b>${esc(u.title)}</b><span class="muted">${esc(u.reason)}</span></div>`).join("");
    return `${secOpen("quality", "Data quality & coverage", "what this log can and cannot prove — gaps, frozen sensors and checks that could not run", "")}
      ${kpis(
        [fmtInt(q.records), "records decoded"], [q.span_s != null ? fmtT(q.span_s) : "—", "log span"],
        [`${q.streams_present || 0}/${q.streams_checked || 0}`, "key streams logged"],
        [`${ck.FAIL || 0} / ${ck.CAUTION || 0}`, "fail / caution", `${ck.PASS || 0} pass · ${ck.UNKNOWN || 0} unknown`],
        [String(gaps.length), "streams with gaps", frozen.length ? frozen.length + " frozen" : ""],
        [(q.spectrum || {}).available ? fmtInt(q.spectrum.blocks) : "—", "raw IMU batch blocks", (q.spectrum || {}).available ? "spectrum available" : "no ISBH/ISBD"])}
      <h3 class="h3">Stream coverage</h3>
      <div class="chips-row stream-chips">${streamRows}</div>
      ${(q.missing || []).length ? `<div class="callout info"><div class="callout-title">Not logged in this file</div>${esc((q.missing || []).join(", "))} — related checks report UNKNOWN rather than passing silently.</div>` : ""}
      <h3 class="h3">Recording gaps (dropouts)</h3>${gapTbl}
      ${frozen.length ? `<h3 class="h3">Frozen streams</h3><div class="callout info">${frozen.map((f) => `<div>• ${esc(f)}</div>`).join("")}</div>` : ""}
      <h3 class="h3">Not assessable from this log (${unknown.length})</h3>
      ${unkRows || `<div class="small muted">Every check could be evaluated.</div>`}
    </section>`;
  }

  /* ---------------- all checks ---------------- */
  function allchecksHtml(a) {
    const all = a.checks || [];
    const counts = { ALL: all.length, FAIL: 0, CAUTION: 0, UNKNOWN: 0, PASS: 0 };
    all.forEach((c) => { counts[c.status] = (counts[c.status] || 0) + 1; });
    const labels = { ALL: "All", FAIL: "Fail", CAUTION: "Caution", UNKNOWN: "Unknown", PASS: "Pass" };
    const chips = ["ALL", "FAIL", "CAUTION", "UNKNOWN", "PASS"].map((s) =>
      `<button class="fchip ${state.checksFilter === s ? "active" : ""}" data-cf="${s}">${labels[s]} ${counts[s]}</button>`).join("");
    const rows = all.map((c) => {
      const st = String(c.status || "UNKNOWN").toLowerCase();
      const soft = (st === "pass" || st === "unknown") ? ' data-soft="1"' : "";
      const ev = (c.evidence || []).length ? `<ul class="ac-ev">${c.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : "";
      return `<details class="acheck" data-status="${esc(c.status)}" data-check-id="${esc(c.id)}"${soft}>
        <summary>${chip(c.status)}<span class="ac-title">${esc(c.title)}</span><span class="ac-id">${esc(c.id)}</span>
          <span class="ac-sum">${esc(c.summary)}</span></summary>${ev}</details>`;
    }).join("");
    return `${secOpen("allchecks", "All checks", "every rule evaluated against this log — expand a row for the evidence", "")}
      <div class="fchips" id="ac-chips">${chips}</div>
      <div class="achecks" id="ac-list">${rows}</div>
    </section>`;
  }

  function applyChecksFilter() {
    const list = $("#ac-list");
    if (!list) return;
    const f = state.checksFilter;
    $$(".acheck", list).forEach((d) => {
      const vis = f === "ALL" || d.getAttribute("data-status") === f;
      d.classList.toggle("hidden", !vis);
    });
  }

  /* ---------------- appendix ---------------- */
  function appendixHtml(a) {
    const id = a.identity || {};
    const f = a.file || {};
    const params = ((a.config || {}).relevant) || {};
    const pkeys = Object.keys(params);
    const counts = Object.entries(id.record_counts || {}).sort((x, y) => y[1] - x[1]).slice(0, 30);
    const kv = [
      ["Firmware", id.firmware], ["Board", id.board], ["Frame", id.frame], ["Vehicle profile", id.profile],
      ["UTC start", id.utc_start], ["UTC end", id.utc_end], ["UTC source", id.utc_source],
      ["Log span", fmt(id.span_s, 1) + " s"], ["Records", fmtInt(id.records)],
      ["Boot banners", String(id.boot_banners)], ["Timer resets", String(id.timer_resets)],
      ["File size", fmtBytes(f.size)], ["SHA-256", f.sha256], ["Analysed", f.analysed_at],
    ];
    const env = (a.metrics || {}).environment || {};
    if (isNum(env.pressure_pa)) kv.push(["Baro pressure", fmt(env.pressure_pa, 0) + " Pa"]);
    if (isNum(env.board_temp_c)) kv.push(["Board temperature", fmt(env.board_temp_c, 1) + " °C"]);
    if (isNum(env.pressure_altitude_m)) kv.push(["Pressure altitude", fmt(env.pressure_altitude_m, 0) + " m"]);
    if (isNum(env.density_altitude_m)) kv.push(["Density altitude", fmt(env.density_altitude_m, 0) + " m"]);
    if (env.note) kv.push(["Environment note", env.note]);
    return `${secOpen("appendix", "Appendix", "aircraft identity, parameters, record counts and method", "")}
      <dl class="kv">${kv.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v == null ? "—" : v)}</dd>`).join("")}</dl>
      <details class="block"><summary>Relevant parameters (${pkeys.length})</summary>
        <div class="params">${pkeys.map((k) => `<span><b>${esc(k)}</b>=${esc(params[k])}</span>`).join("")}</div></details>
      <details class="block"><summary>Message types decoded (${counts.length})</summary>
        <div class="chips-row" style="margin-top:8px">${counts.map(([k, v]) => `<span>${esc(k)} ${fmtInt(v)}</span>`).join("")}</div></details>
      <h3 class="h3">Method</h3>
      <p class="small muted">The raw DataFlash log is decoded with pymavlink and re-timed to seconds since the first record. Distances and bearings are computed on a local tangent plane at the launch point; heights come from baro, GPS, EKF and lidar where present; lidar AGL subtracts the at-rest baseline. Motor % uses the configured PWM range. Battery checks follow the source selected by BATT_FS_VOLTSRC (measured vs resting estimate). Every number is measured from the log — nothing is estimated.</p>
    </section>`;
  }

  /* ---------------- charts ---------------- */
  function incidentCenter(a) {
    const marks = a.markers || [];
    for (const k of ["impact", "crash_disarm", "fall_start"]) {
      const m = marks.find((x) => x.kind === k);
      if (m) return m.t;
    }
    const bad = flightsOf(a).find((f) => ["fell", "tip_over", "cut_off"].includes(f.outcome));
    if (bad) return bad.end_s;
    return (a.identity || {}).span_s || 0;
  }

  function chartClipWins(a) {
    if (state.chartRange === "all") return null;
    if (state.chartRange === "incident") {
      const span = (a.identity || {}).span_s || 0;
      const c = incidentCenter(a);
      const lo = Math.max(0, c - 30);
      const hi = Math.min(span || c + 10, c + 10);
      return [[lo, Math.max(lo + 1, hi)]];
    }
    const wins = flightsOf(a).map((f) => [f.start_s, f.end_s]);
    return wins.length ? wins : null;
  }

  function chartDomain(a, wins) {
    const span = (a.identity || {}).span_s || 1;
    if (wins && wins.length) {
      const starts = wins.map((w) => w[0]);
      const ends = wins.map((w) => w[1]);
      return [Math.min.apply(null, starts), Math.max.apply(null, ends)];
    }
    return [0, span || 1];
  }

  function clipLine(line, wins) {
    if (!line || !wins) return line;
    const ts = [];
    const vs = [];
    const xs = line.t || [];
    const ys = line.v || [];
    for (let i = 0; i < xs.length; i++) {
      const t = xs[i];
      if (wins.some((w) => t >= w[0] && t <= w[1])) { ts.push(t); vs.push(ys[i]); }
    }
    return { t: ts, v: vs };
  }

  function drawCharts(a) {
    const s = a.series || {};
    const wins = chartClipWins(a);
    const domain = chartDomain(a, wins);
    const rawLine = lineSrc;
    const src = (ln) => clipLine(rawLine(ln), wins);
    const inWins = (t) => !wins || wins.some((w) => t >= w[0] - 1 && t <= w[1] + 1);
    const markers = (a.markers || []).filter((m) => inWins(m.t));
    const mk = (kinds) => markers.filter((m) => kinds.indexOf(m.kind) >= 0);
    const modeBands = (() => {
      const evs = (a.events || []).filter((e) => e.kind === "mode").sort((x, y) => x.t - y.t);
      if (!evs.length) return [];
      const lo = domain[0], hi = domain[1];
      const out = [];
      let cur = null, curT = lo;
      const push = (t0, t1, name) => { if (t1 > t0) out.push({ t0, t1, name }); };
      for (const e of evs) {
        if (e.t <= lo) { cur = e.name || e.text || "MODE"; continue; }
        if (e.t >= hi) break;
        if (cur != null) push(curT, e.t, cur);
        cur = e.name || e.text || "MODE"; curT = e.t;
      }
      if (cur != null) push(curT, hi, cur);
      return out;
    })();
    const chart = (id, spec) => {
      const el = document.getElementById(id);
      if (el && window.FLChart) window.FLChart.line(el, Object.assign({ tDomain: domain, modeBands }, spec));
    };

    const alt = s.alt || {};
    const altLines = [];
    if (hasLine(alt.baro_amsl)) altLines.push(Object.assign(src(alt.baro_amsl), { name: "baro AMSL", color: C.brand }));
    if (hasLine(alt.gps_amsl)) altLines.push(Object.assign(src(alt.gps_amsl), { name: "GPS AMSL", color: C.green }));
    if (hasLine(alt.lidar_agl)) altLines.push(Object.assign(src(alt.lidar_agl), { name: "lidar AGL", color: C.teal }));
    if (altLines.length) chart("ch-alt", { lines: altLines, markers: mk(["takeoff", "impact", "crash_disarm"]), height: 250, label: "Altitude chart" });

    const sp = s.speed || {};
    const spLines = [];
    if (hasLine(sp.ground)) spLines.push(Object.assign(src(sp.ground), { name: "ground speed", color: C.teal }));
    if (hasLine(sp.vertical)) spLines.push(Object.assign(src(sp.vertical), { name: "vertical speed (down +)", color: C.violet }));
    if (spLines.length) chart("ch-speed", { lines: spLines, markers: mk(["takeoff", "impact"]), height: 210, label: "Speed chart" });

    const gp = s.gps || {};
    if (hasLine(gp.nsats)) chart("ch-nsats", { lines: [Object.assign(src(gp.nsats), { name: "satellites", color: C.teal })], height: 190, label: "Satellites chart" });
    if (hasLine(gp.hdop)) chart("ch-hdop", { lines: [Object.assign(src(gp.hdop), { name: "HDOP", color: C.amber })], height: 190, label: "HDOP chart" });

    const v = s.voltage || {};
    const cfg = ((a.config || {}).relevant) || {};
    const vLines = [];
    if (hasLine(v.measured)) vLines.push(Object.assign(src(v.measured), { name: "measured", color: C.brand }));
    if (hasLine(v.resting)) vLines.push(Object.assign(src(v.resting), { name: "resting estimate (failsafe source)", color: C.gray, dash: "6 5" }));
    const thr = [];
    if (isNum(cfg.BATT_LOW_VOLT) && cfg.BATT_LOW_VOLT > 0) thr.push({ y: cfg.BATT_LOW_VOLT, label: "low " + cfg.BATT_LOW_VOLT + " V", color: C.amber });
    if (isNum(cfg.BATT_CRT_VOLT) && cfg.BATT_CRT_VOLT > 0) thr.push({ y: cfg.BATT_CRT_VOLT, label: "critical " + cfg.BATT_CRT_VOLT + " V", color: C.red });
    if (vLines.length) chart("ch-volt", { lines: vLines, thresholds: thr, height: 240, label: "Voltage chart" });

    const cur = s.current || {};
    if (hasLine(cur.amps)) chart("ch-curr", { lines: [Object.assign(src(cur.amps), { name: "current", color: C.violet })], height: 170, label: "Current chart" });

    const mo = s.motors || {};
    const mLines = [];
    if (hasLine(mo.max)) mLines.push(Object.assign(src(mo.max), { name: "strongest", color: "#F7B57E", width: 1.5 }));
    if (hasLine(mo.mean)) mLines.push(Object.assign(src(mo.mean), { name: "mean", color: C.brand, width: 2.2 }));
    if (hasLine(mo.min)) mLines.push(Object.assign(src(mo.min), { name: "weakest", color: C.gray, width: 1.5 }));
    if (mLines.length) chart("ch-motors", { lines: mLines, height: 200, label: "Motor power chart" });

    const vb = s.vibe || {};
    const vKeys = Object.keys(vb).sort();
    const vbLines = vKeys.map((k, i) => Object.assign(src(vb[k]), {
      name: k.replace("imu", "IMU "), color: [C.brand, C.teal, C.violet, C.green][i % 4],
    }));
    if (vbLines.length) chart("ch-vibe", {
      lines: vbLines, height: 200, label: "Vibration chart",
      thresholds: [{ y: 30, label: "30 concern", color: C.amber }, { y: 60, label: "60 fail", color: C.red }],
    });

    const att = s.att || {};
    const aLines = [];
    if (hasLine(att.roll)) aLines.push(Object.assign(src(att.roll), { name: "roll", color: C.brand }));
    if (hasLine(att.pitch)) aLines.push(Object.assign(src(att.pitch), { name: "pitch", color: C.teal }));
    if (aLines.length) chart("ch-att", { lines: aLines, height: 200, label: "Attitude chart" });

    const rc = s.rc || {};
    const rcLines = [];
    [["c1", "C1", C.brand], ["c2", "C2", C.teal], ["c3", "C3", C.violet], ["c4", "C4", C.amber]].forEach(([k, name, color]) => {
      const ln = src(rc[k]);
      if (hasLine(ln)) rcLines.push(Object.assign(ln, { name, color, width: 1.6 }));
    });
    if (rcLines.length) chart("ch-rc", { lines: rcLines, height: 200, label: "RC input chart" });

    const specEl = document.getElementById("ch-spectrum");
    const spec = (a.metrics || {}).spectrum;
    if (specEl && window.FLChart && spec && spec.series && (spec.freq_hz || []).length) {
      const peaks = spec.peaks || [];
      const axisOf = {};
      peaks.forEach((p) => { const k = String(p.instance); if (!(k in axisOf)) axisOf[k] = p.axis || "z"; });
      const cols = [C.brand, C.teal, C.violet, C.green];
      const keys = Object.keys(spec.series).sort((x, y) => x.localeCompare(y, undefined, { numeric: true }));
      const specLines = keys.map((inst, i) => {
        const ax = axisOf[inst] || "z";
        const vals = (spec.series[inst] || {})[ax] || [];
        return { t: spec.freq_hz, v: vals, name: "IMU " + inst + " " + ax, color: cols[i % cols.length], width: 1.8 };
      }).filter((l) => l.v.length);
      if (specLines.length) window.FLChart.line(specEl, { lines: specLines, height: 220, label: "Raw accelerometer spectrum" });
    }
    enhanceCharts();
  }

  function chartPng(svg, name) {
    const vb = svg.viewBox && svg.viewBox.baseVal ? svg.viewBox.baseVal : { x: 0, y: 0, width: 760, height: 240 };
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    clone.setAttribute("width", vb.width * 2);
    clone.setAttribute("height", vb.height * 2);
    clone.style.width = vb.width * 2 + "px";
    clone.style.height = vb.height * 2 + "px";
    const xml = new XMLSerializer().serializeToString(clone);
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement("canvas");
      cv.width = vb.width * 2; cv.height = vb.height * 2;
      const ctx = cv.getContext("2d");
      ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, cv.width, cv.height);
      ctx.drawImage(img, 0, 0, cv.width, cv.height);
      cv.toBlob((blob) => {
        if (!blob) return;
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob); a.download = name + ".png";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      }, "image/png");
    };
    img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(xml);
  }

  function chartSvgDownload(svg, name) {
    const clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
    const xml = new XMLSerializer().serializeToString(clone);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([xml], { type: "image/svg+xml" }));
    a.download = name + ".svg";
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  }

  function openChartModal(svg, title) {
    const old = $("#chart-modal"); if (old) old.remove();
    const wrap = document.createElement("div");
    wrap.className = "chart-modal"; wrap.id = "chart-modal";
    wrap.innerHTML = `<div class="chart-modal-card"><div class="chart-modal-head"><b>${esc(title)}</b>
      <span><button class="btn btn-line btn-sm" id="cm-svg">SVG</button>
      <button class="btn btn-line btn-sm" id="cm-png">PNG</button>
      <button class="btn btn-sm" id="cm-close">Close ✕</button></span></div>
      <div class="chart-modal-body"></div></div>`;
    const clone = svg.cloneNode(true);
    clone.style.width = "100%"; clone.style.height = "auto";
    clone.setAttribute("viewBox", svg.getAttribute("viewBox"));
    wrap.querySelector(".chart-modal-body").appendChild(clone);
    document.body.appendChild(wrap);
    const close = () => wrap.remove();
    $("#cm-close").onclick = close;
    wrap.onclick = (e) => { if (e.target === wrap) close(); };
    $("#cm-svg").onclick = () => chartSvgDownload(svg, "flightlog-chart");
    $("#cm-png").onclick = () => chartPng(svg, "flightlog-chart");
    const key = (e) => { if (e.key === "Escape") { close(); document.removeEventListener("keydown", key); } };
    document.addEventListener("keydown", key);
  }

  function enhanceCharts() {
    $$(".chart-card").forEach((card) => {
      const svg = card.querySelector(".chart-box svg.chart");
      if (!svg || card.querySelector(".chart-tools")) return;
      const title = ((card.querySelector("h4") || {}).textContent || "FlightLog chart").replace(/\s+/g, " ").trim();
      const tools = document.createElement("div");
      tools.className = "chart-tools";
      tools.innerHTML = `<button class="ct-btn" data-act="expand" title="Expand chart">⤢</button><button class="ct-btn" data-act="svg" title="Download SVG">SVG</button><button class="ct-btn" data-act="png" title="Download PNG">PNG</button>`;
      card.appendChild(tools);
      tools.querySelector('[data-act="expand"]').onclick = () => openChartModal(svg, title);
      tools.querySelector('[data-act="svg"]').onclick = () => chartSvgDownload(svg, "flightlog-chart");
      tools.querySelector('[data-act="png"]').onclick = () => chartPng(svg, "flightlog-chart");
    });
  }

  /* ---------------- compare ---------------- */
  function closeComparePicker() {
    const m = $("#cmp-picker");
    if (m) m.remove();
    document.removeEventListener("keydown", onCmpKey);
  }
  function onCmpKey(e) { if (e.key === "Escape") closeComparePicker(); }

  async function openComparePicker() {
    if (!state.analysis) return;
    closeComparePicker();
    const cur = state.analysis.id;
    const wrap = document.createElement("div");
    wrap.className = "cmp-modal";
    wrap.id = "cmp-picker";
    wrap.setAttribute("role", "dialog");
    wrap.setAttribute("aria-modal", "true");
    wrap.setAttribute("aria-label", "Compare with another analysis");
    wrap.innerHTML = `<div class="cmp-card"><div class="cmp-head"><h3>Compare with…</h3><button class="btn btn-line btn-sm" id="cmp-close" aria-label="Close">✕</button></div><div id="cmp-list" class="cmp-list">Loading saved analyses…</div></div>`;
    document.body.appendChild(wrap);
    document.addEventListener("keydown", onCmpKey);
    $("#cmp-close").onclick = closeComparePicker;
    wrap.onclick = (e) => { if (e.target === wrap) closeComparePicker(); };
    let list = [];
    try { list = await api("/api/history"); } catch (e) { $("#cmp-list").textContent = e.message; return; }
    const others = (list || []).filter((x) => x.id !== cur);
    const box = $("#cmp-list");
    if (!others.length) {
      box.innerHTML = '<div class="empty">No other saved analyses yet — analyse another log first.</div>';
      return;
    }
    box.innerHTML = others.map((e) => `<button class="cmp-opt" data-id="${esc(e.id)}">
        <span class="cmp-opt-top">${chip(e.verdict)}<b>${esc(e.name)}</b></span>
        <span class="cmp-opt-head">${esc(e.headline || "")}</span>
        <span class="small muted">${esc((e.analysed_at || "").replace("T", " ").slice(0, 16))}</span>
      </button>`).join("");
    $$(".cmp-opt", box).forEach((b) => {
      b.onclick = () => {
        const other = (list || []).find((x) => x.id === b.getAttribute("data-id"));
        const curEntry = (list || []).find((x) => x.id === cur);
        const t1 = (other && other.analysed_at) || "";
        const t2 = (curEntry && curEntry.analysed_at) || "";
        const [a, bb] = t1 <= t2 ? [other.id, cur] : [cur, other.id];
        closeComparePicker();
        location.hash = "#/compare/" + a + "/" + bb;
      };
    });
  }

  function openCompare(idA, idB) {
    return (async () => {
      if (state.observer) { state.observer.disconnect(); state.observer = null; }
      state.analysis = null;
      state.compare = null;
      closeComparePicker();
      document.body.dataset.view = "compare";
      const fileEl = $("#topbar-file");
      const act = $("#topbar-actions");
      fileEl.textContent = "Comparing analyses…";
      fileEl.title = "";
      act.innerHTML = '<button class="btn" id="btn-cmp-home">Home</button>';
      $("#btn-cmp-home").onclick = goHome;
      $("#rail").innerHTML = "";
      $("#main").innerHTML = '<div class="loading">Comparing analyses…</div>';
      try {
        const cmp = await api("/api/compare/" + encodeURIComponent(idA) + "/" + encodeURIComponent(idB));
        state.compare = cmp;
        fileEl.textContent = "Compare: " + (cmp.a.name || "earlier") + " → " + (cmp.b.name || "later");
        $("#main").innerHTML = compareHtml(cmp);
        window.scrollTo(0, 0);
      } catch (e) {
        $("#main").innerHTML = `<section class="sec" id="sec-compare"><div class="callout err"><div class="callout-title">Could not compare</div>${esc(e.message)}</div></section>`;
      }
    })();
  }

  function compareHtml(c) {
    const idf = c.identity || {};
    const mism = [];
    if (!idf.firmware_same) mism.push(`Firmware differs: ${esc(idf.firmware_a || "—")} → ${esc(idf.firmware_b || "—")}`);
    if (!idf.frame_same) mism.push(`Frame differs: ${esc(idf.frame_a || "—")} → ${esc(idf.frame_b || "—")}`);
    if (!idf.vehicle_same) mism.push(`Vehicle differs: ${esc(idf.vehicle_a || "—")} → ${esc(idf.vehicle_b || "—")}`);
    const tag = (ch) => {
      const label = { worse: "worse", better: "better", changed: "changed", same: "same", not_comparable: "not comparable" }[ch] || ch;
      return `<span class="cmp-tag ct-${esc(ch)}">${esc(label)}</span>`;
    };
    const fmtV = (v, d) => { if (!isNum(v)) return "—"; return d === 0 ? fmtInt(v) : fmt(v, d); };
    const mrows = (c.measurements || []).map((m) => {
      const delta = isNum(m.delta) ? (m.delta > 0 ? "+" : "") + fmtV(m.delta, m.decimals) : "—";
      return `<tr class="${m.change === "worse" ? "row-worse" : m.change === "better" ? "row-better" : ""}">
        <td>${esc(m.label)}</td><td class="num">${fmtV(m.a, m.decimals)}${m.unit ? " " + esc(m.unit) : ""}</td>
        <td class="num">${fmtV(m.b, m.decimals)}${m.unit ? " " + esc(m.unit) : ""}</td>
        <td class="num">${delta}</td><td>${m.change === "not_comparable" ? `<span class="small muted">${esc(m.reason || "")}</span>` : tag(m.change)}</td></tr>`;
    }).join("");
    const prows = (c.parameters || []).map((p) => `<tr><td class="mono">${esc(p.key)}</td><td class="num">${p.a == null ? "—" : esc(p.a)}</td><td class="num">${p.b == null ? "—" : esc(p.b)}</td><td><span class="cmp-tag ct-changed">${esc(p.change)}</span></td></tr>`).join("");
    const crows = (c.checks || []).filter((x) => x.change !== "same").map((x) => `<tr>
      <td>${x.a ? chip(x.a) : '<span class="small muted">absent</span>'}</td><td>${x.b ? chip(x.b) : '<span class="small muted">absent</span>'}</td>
      <td><b>${esc(x.title)}</b><div class="small muted">${esc(x.id || "")} · ${esc((x.summary_b || x.summary_a || "").slice(0, 160))}</div></td>
      <td><span class="cmp-tag ct-${esc(x.change)}">${esc(x.change)}</span></td></tr>`).join("");
    const A = c.a || {}, B = c.b || {};
    const nameA = `<a href="#/analysis/${esc(A.id)}">${esc(A.name || A.id)}</a>`;
    const nameB = `<a href="#/analysis/${esc(B.id)}">${esc(B.name || B.id)}</a>`;
    return `<section class="sec compare-view" id="sec-compare">
      <div class="sec-head"><div class="sec-ic" aria-hidden="true">${IC.quality}</div><div class="sec-title-wrap"><h2>Compare flights</h2>
        <div class="sec-sub">${nameA} → ${nameB} · later/earlier order matters</div></div></div>
      <div class="verdict-banner st-caution"><div class="vb-body">
        <div class="vb-kicker">COMPARISON · A → B</div>
        <div class="vb-title">${esc(A.headline || "")} → ${esc(B.headline || "")}</div>
        <div class="vb-sum">Two flights are not a controlled experiment — read changes alongside what was actually flown.</div>
      </div></div>
      ${mism.length ? `<div class="callout err"><div class="callout-title">Identity mismatch</div>${mism.map((x) => `<div>${x}</div>`).join("")}</div>` : '<div class="callout info"><div class="callout-title">Identity</div>Same airframe family and firmware in both logs.</div>'}
      ${kpis([String(c.summary.worse), "measurements worse"], [String(c.summary.better), "measurements better"],
        [String(c.summary.appeared), "findings appeared"], [String(c.summary.resolved), "findings resolved"],
        [String(c.summary.params_changed), "parameters changed"])}
      <h3 class="h3">Measurements</h3>
      <div class="tbl-wrap"><table class="tbl cmp-tbl"><thead><tr><th>Measurement</th><th class="num">Earlier (A)</th><th class="num">Later (B)</th><th class="num">Δ</th><th>Change</th></tr></thead><tbody>${mrows}</tbody></table></div>
      <h3 class="h3">Findings that changed <span class="h3s">${crows ? "" : "none changed"}</span></h3>
      ${crows ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>A</th><th>B</th><th>Check</th><th>Change</th></tr></thead><tbody>${crows}</tbody></table></div>` : '<div class="small muted">Every check present in both logs has the same status.</div>'}
      <h3 class="h3">Parameters changed <span class="h3s">learned/calibrated values excluded</span></h3>
      ${prows ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Parameter</th><th class="num">Earlier</th><th class="num">Later</th><th>Change</th></tr></thead><tbody>${prows}</tbody></table></div>` : '<div class="small muted">No configuration parameter changes between the two logs.</div>'}
    </section>`;
  }

  /* ---------------- interactions ---------------- */
  function bindAnalysis(a) {
    $$("[data-goto]").forEach((el) => {
      el.onclick = () => {
        const sec = el.getAttribute("data-goto");
        const cid = el.getAttribute("data-check");
        gotoSection(sec);
        if (cid) flashCheck(cid);
      };
    });

    // events
    const chips = $$("#ev-chips .fchip");
    chips.forEach((ch) => {
      ch.onclick = () => {
        chips.forEach((x) => x.classList.remove("active"));
        ch.classList.add("active");
        state.eventsState.filter = ch.getAttribute("data-f");
        applyEvents();
      };
    });
    const evSearch = $("#ev-search");
    if (evSearch) evSearch.oninput = () => { state.eventsState.q = evSearch.value; applyEvents(); };
    const evToggle = $("#ev-toggle");
    if (evToggle) evToggle.onclick = () => { state.eventsState.expanded = !state.eventsState.expanded; applyEvents(); };
    applyEvents();

    // all checks
    const acChips = $$("#ac-chips .fchip");
    acChips.forEach((ch) => {
      ch.onclick = () => {
        acChips.forEach((x) => x.classList.remove("active"));
        ch.classList.add("active");
        state.checksFilter = ch.getAttribute("data-cf");
        applyChecksFilter();
      };
    });
    if (state.checksFilter !== "all") applyChecksFilter();

    const cmp2 = $("#btn-compare2");
    if (cmp2) cmp2.onclick = openComparePicker;
    const saveNotes = $("#save-notes");
    if (saveNotes) {
      saveNotes.onclick = async () => {
        const ta = $("#analyst-notes");
        const st = $("#notes-state");
        if (!ta || !state.analysis) return;
        saveNotes.disabled = true;
        if (st) st.textContent = "Saving…";
        try {
          const r = await api("/api/analysis/" + encodeURIComponent(state.analysis.id) + "/notes", {
            method: "PUT", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ notes: ta.value }),
          });
          state.analysis.notes = r.notes || "";
          if (st) st.textContent = "Saved";
          toast("Notes saved");
        } catch (e) {
          if (st) st.textContent = "Save failed";
          toast("Could not save notes: " + e.message);
        } finally {
          saveNotes.disabled = false;
        }
      };
    }
  }

  function flashCheck(id) {
    setTimeout(() => {
      const rows = $$(`[data-check-id="${(window.CSS && CSS.escape) ? CSS.escape(id) : id}"]`);
      if (!rows.length) return;
      const first = rows[0];
      if (first.tagName === "DETAILS") first.open = true;
      let d = first.closest("details");
      while (d) { d.open = true; d = d.parentElement ? d.parentElement.closest("details") : null; }
      first.scrollIntoView({ behavior: "smooth", block: "center" });
      first.classList.remove("flash");
      void first.offsetWidth;
      first.classList.add("flash");
    }, 420);
  }

  /* ---------------- search palette ---------------- */
  function closeSearch() {
    const p = $("#search-panel");
    if (p) p.classList.add("hidden");
    state.searchResults = [];
    state.searchSel = -1;
  }
  function openSearch(q) {
    const panel = $("#search-panel");
    const inp = $("#search");
    if (!panel) return;
    const a = state.analysis;
    if (!a) { closeSearch(); return; }
    q = (q || "").trim().toLowerCase();
    if (!q) { closeSearch(); return; }
    const res = [];
    SECTIONS.forEach((s) => {
      if (s.label.toLowerCase().includes(q) || s.id.includes(q)) res.push({ type: "section", sec: s.id, icon: s.icon, title: s.label, sub: "Jump to section" });
    });
    (a.checks || []).forEach((c) => {
      if ((c.id + " " + c.title + " " + c.summary).toLowerCase().includes(q)) {
        res.push({ type: "check", sec: GROUP_SECTION[c.group] || "allchecks", check: c.id, status: c.status, title: c.title, sub: c.summary });
      }
    });
    (a.events || []).forEach((e) => {
      if (res.length < 40 && String(e.text || "").toLowerCase().includes(q)) {
        res.push({ type: "event", sec: "events", q: q, title: e.text, sub: "t " + fmtT(e.t) + " · " + e.kind });
      }
    });
    state.searchResults = res.slice(0, 14);
    state.searchSel = state.searchResults.length ? 0 : -1;
    if (!state.searchResults.length) {
      panel.innerHTML = `<div class="sp-empty">No matches for “${esc(q)}”.</div>`;
    } else {
      let html = "";
      let lastType = "";
      state.searchResults.forEach((r, i) => {
        if (r.type !== lastType) {
          lastType = r.type;
          html += `<div class="sp-group">${r.type === "section" ? "Sections" : r.type === "check" ? "Checks" : "Events"}</div>`;
        }
        const ic = r.type === "section" ? `<span class="sp-ic">${IC[r.icon] || ""}</span>`
          : r.type === "check" ? `<span class="sp-ic st-${String(r.status).toLowerCase()}">${STATUS_ICON[r.status] || "·"}</span>`
          : `<span class="sp-ic">${IC.events}</span>`;
        html += `<div class="sp-item ${i === state.searchSel ? "sel" : ""}" data-i="${i}" role="option">${ic}
          <div class="sp-body"><div class="sp-title">${esc(r.title)}</div><div class="sp-sub">${esc(r.sub || "")}</div></div></div>`;
      });
      panel.innerHTML = html;
    }
    panel.classList.remove("hidden");
    $$(".sp-item", panel).forEach((it) => { it.onclick = () => pickSearch(Number(it.getAttribute("data-i"))); });
    if (inp) inp.setAttribute("aria-expanded", "true");
  }
  function pickSearch(i) {
    const r = state.searchResults[i];
    if (!r) return;
    closeSearch();
    const inp = $("#search");
    if (inp) inp.value = "";
    if (r.type === "section") gotoSection(r.sec);
    else if (r.type === "check") { gotoSection(r.sec); flashCheck(r.check); }
    else if (r.type === "event") {
      state.eventsState.q = r.q;
      state.eventsState.expanded = true;
      state.eventsState.filter = "all";
      const evSearch = $("#ev-search");
      if (evSearch) evSearch.value = r.q;
      $$("#ev-chips .fchip").forEach((x) => x.classList.toggle("active", x.getAttribute("data-f") === "all"));
      applyEvents();
      gotoSection("events");
    }
  }

  function initSearch() {
    const inp = $("#search");
    if (!inp) return;
    inp.addEventListener("input", () => openSearch(inp.value));
    inp.addEventListener("focus", () => { if (inp.value.trim()) openSearch(inp.value); });
    inp.addEventListener("keydown", (e) => {
      const panel = $("#search-panel");
      if (!panel || panel.classList.contains("hidden")) return;
      if (e.key === "Escape") { closeSearch(); inp.blur(); return; }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const n = state.searchResults.length;
        if (!n) return;
        state.searchSel = (state.searchSel + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
        $$(".sp-item", panel).forEach((it) => it.classList.toggle("sel", Number(it.getAttribute("data-i")) === state.searchSel));
        return;
      }
      if (e.key === "Enter") { e.preventDefault(); pickSearch(state.searchSel >= 0 ? state.searchSel : 0); }
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest || !e.target.closest("#search-wrap")) closeSearch();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "/" && state.analysis && !(e.target && /input|textarea/i.test(e.target.tagName))) {
        e.preventDefault(); inp.focus(); inp.select();
      }
    });
  }

  /* ---------------- toast ---------------- */
  let toastTimer = null;
  function toast(msg) {
    const t = $("#toast");
    if (!t) return;
    t.textContent = msg;
    t.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
  }

  /* ---------------- global drag & scroll ---------------- */
  function initGlobal() {
    const inp = $("#file-input");
    inp.addEventListener("change", (e) => {
      const f = e.target.files && e.target.files[0];
      e.target.value = "";
      if (f) uploadFile(f);
    });
    $$(".brand-home").forEach((b) => { b.onclick = () => { if (state.analysis || state.compare) goHome(); }; });
    let dragDepth = 0;
    const canImport = () => !document.querySelector(".progress-view");
    document.addEventListener("dragenter", (e) => {
      if (!canImport() || !e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
      dragDepth++;
      document.body.classList.add("dragging");
    });
    document.addEventListener("dragover", (e) => { if (document.body.classList.contains("dragging")) e.preventDefault(); });
    document.addEventListener("dragleave", (e) => {
      if (!document.body.classList.contains("dragging")) return;
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) document.body.classList.remove("dragging");
    });
    document.addEventListener("drop", (e) => {
      if (!document.body.classList.contains("dragging")) return;
      e.preventDefault();
      dragDepth = 0;
      document.body.classList.remove("dragging");
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) uploadFile(f);
    });
    const totop = $("#totop");
    let spyIdleTimer = null;
    window.addEventListener("scroll", () => {
      if (totop) totop.classList.toggle("show", window.scrollY > 700);
      state.spyScrolling = true;
      clearTimeout(spyIdleTimer);
      spyIdleTimer = setTimeout(() => {
        state.spyScrolling = false;
        if (Date.now() < state.spyLockUntil) return;
        spySync();
      }, 150);
    }, { passive: true });
    if (totop) totop.onclick = () => window.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ---------------- boot ---------------- */
  try {
    state.onlyProblems = localStorage.getItem("fl_only_problems") === "1";
    const cr = localStorage.getItem("fl_chart_range");
    state.chartRange = cr === "all" || cr === "incident" ? cr : "flights";
  } catch (e) { /* storage unavailable */ }
  try { if ("scrollRestoration" in history) history.scrollRestoration = "manual"; } catch (e) { /* ignore */ }
  initSearch();
  initGlobal();
  const initial = parseHash();
  if (initial && initial.kind === "compare") openCompare(initial.a, initial.b);
  else if (initial) openAnalysis(initial.id, initial.sec);
  else renderHome();
})();
