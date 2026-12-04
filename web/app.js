/* Curbcut demo. Everything here reads window.CURB, which the Python audit wrote; the page only keeps
   the review state (approvals, colours, shipped fixes, sign-off) in localStorage. */
(function () {
  "use strict";
  const D = window.CURB;
  const $ = (s, el) => (el || document).querySelector(s);
  const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const KEY = "curbcut-demo-1";
  const ROLE_NAME = { a11y: "the accessibility lead", brand: "the brand owner", dev: "the front-end lead", client: "the client" };
  const IMPACT_RANK = { critical: 3, serious: 2, moderate: 1, minor: 0 };
  const IMPACT_W = { critical: 8, serious: 5, moderate: 2, minor: 1 };
  const PRINCIPLE = { 1: "Perceivable", 2: "Operable", 3: "Understandable", 4: "Robust" };
  const MODE_FOR = { "screen-reader": "sr", keyboard: "keyboard", "low-vision": "lowvision" };
  const fixById = Object.fromEntries(D.fixes.map(f => [f.id, f]));
  const causeById = Object.fromEntries(D.causes.map(c => [c.id, c]));
  const fixOfCause = {};
  D.fixes.forEach(f => f.causes.concat(f.resolves_causes || []).forEach(c => { if (!fixOfCause[c]) fixOfCause[c] = f.id; }));

  // ---- review state -----------------------------------------------------------------------------
  function fresh() {
    const fx = {};
    D.fixes.forEach(f => { fx[f.id] = { approved: {}, rejected: null, shipped: false, pr: null, colour: null, assignee: null }; });
    return { who: "priya", fx, statement: { ready: null, signed: null }, log: [] };
  }
  let S;
  try { S = JSON.parse(localStorage.getItem(KEY)) || fresh(); } catch (e) { S = fresh(); }
  if (!S.fx || Object.keys(S.fx).length !== D.fixes.length) S = fresh();
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* private mode */ } };
  const me = () => D.team[S.who];

  function swatchAfter(f) { return (S.fx[f.id].colour) || (f.swatch && f.swatch.after); }
  function prFiles(f) {
    const pick = S.fx[f.id].colour;
    return f.pr.files.map(x => pick && f.swatch ? Object.assign({}, x, { after: x.after.split(f.swatch.after).join(pick) }) : x);
  }
  function ready(f) {
    const st = S.fx[f.id];
    return !f.ticket && !st.rejected && f.approvals.every(r => st.approved[r]);
  }
  function status(f) {
    const st = S.fx[f.id];
    if (f.ticket) return st.assignee ? ["ticket", "Assigned"] : ["ticket", "Ticket"];
    if (st.rejected) return ["rej", "Rejected"];
    if (st.shipped) return ["shipped", "PR #" + st.pr];
    if (ready(f)) return ["ready", "Ready to ship"];
    return ["need", "Needs " + f.approvals.filter(r => !st.approved[r]).map(r => ({ a11y: "lead", brand: "brand" }[r])).join(" + ")];
  }
  function waitingOn(f, who) {
    const role = D.team[who].role, st = S.fx[f.id];
    if (st.rejected || st.shipped) return false;
    if (f.ticket) return role === "a11y" && !st.assignee;
    if (role === "dev") return ready(f);
    return f.approvals.includes(role) && !st.approved[role];
  }
  const shipped = () => D.fixes.filter(f => S.fx[f.id].shipped);
  function fixedFindings() { const s = new Set(); shipped().forEach(f => f.resolves.forEach(i => s.add(i))); return s; }
  function openCauses() {
    const done = new Set(); shipped().forEach(f => f.resolves_causes.forEach(c => done.add(c)));
    return D.causes.filter(c => !done.has(c.id));
  }
  function score() {
    const pen = openCauses().reduce((a, c) => a + c.weight, 0);
    return Math.floor(100 * 50 / (50 + pen) + 0.5);
  }
  const openFindings = () => { const fx = fixedFindings(); return D.findings.filter(f => !fx.has(f.i)); };
  function journeyNow() {
    const fs = openFindings();
    const level = { critical: "blocked", serious: "hard", moderate: "friction", minor: "friction" };
    return D.steps.map(([path, label]) => {
      const row = { path, label, people: {} };
      Object.keys(D.people).forEach(p => {
        const hits = fs.filter(f => f.path === path && f.people.includes(p));
        const worst = hits.sort((a, b) => IMPACT_RANK[b.impact] - IMPACT_RANK[a.impact])[0];
        row.people[p] = { status: worst ? level[worst.impact] : "ok", rules: Array.from(new Set(hits.map(h => h.rule))).sort() };
      });
      return row;
    });
  }
  function conformanceNow() {
    const fs = openFindings();
    return D.conformance.map(c => {
      const hits = fs.filter(f => f.sc === c.sc);
      const st = !hits.length ? "Supports" : hits.some(f => f.impact === "critical" || f.impact === "serious") ? "Does not support" : "Partially supports";
      return Object.assign({}, c, { status: st, pages: Array.from(new Set(hits.map(h => h.path))) });
    });
  }
  function currentCss() {
    let css = D.css;
    shipped().forEach(f => prFiles(f).forEach(x => { if (x.path === "static/site.css") css = css.split(x.before).join(x.after); }));
    return css;
  }

  function toast(msg) {
    const t = $("#toast"); t.textContent = msg; t.classList.add("show");
    clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 2600);
  }
  function act(fn) {
    try { const msg = fn(); save(); render(); if (msg) toast(msg); } catch (e) { toast(e.message); }
  }

  // ---- the same rules as curbcut/review.py ------------------------------------------------------
  const Board = {
    approve(id) {
      const f = fixById[id], p = me(), st = S.fx[id];
      if (f.ticket) throw new Error("A ticket is assigned to a person, not approved.");
      if (!f.approvals.includes(p.role)) throw new Error(p.title + " can't approve this; it needs " + f.approvals.map(r => ROLE_NAME[r]).join(" and ") + ".");
      if (f.draft && f.draft.source === "claude" && f.draft.problems.length) throw new Error("The draft failed its checks.");
      st.approved[p.role] = S.who; S.log.push([S.who, "approved", id]);
      return ready(f) ? "Approved. Ready for Tom to ship." : "Approved. Still needs " + f.approvals.filter(r => !st.approved[r]).map(r => ROLE_NAME[r]).join(" and ") + ".";
    },
    colour(id, hex) {
      const f = fixById[id];
      if (me().role !== "brand") throw new Error("The brand owner picks the colour.");
      const worst = Math.min.apply(null, f.swatch.bgs.map(b => contrast(hex, b)));
      if (worst < f.swatch.need) throw new Error(hex + " gives " + worst.toFixed(2) + ":1. It needs " + f.swatch.need + ":1 on every background.");
      S.fx[id].colour = hex.toLowerCase(); delete S.fx[id].approved.a11y; S.log.push([S.who, "picked " + hex, id]);
      return "Colour set. A new colour is a new change, so it goes back to Priya.";
    },
    reject(id, reason) {
      if (me().role === "client") throw new Error("The client comments; the team decides.");
      if ((reason || "").trim().split(/\s+/).length < 3) throw new Error("Say why in a few words.");
      S.fx[id].rejected = { by: S.who, reason: reason.trim() }; S.log.push([S.who, "rejected", id]);
      return "Rejected. It stays in the report as an open barrier.";
    },
    reopen(id) { S.fx[id].rejected = null; return "Back in the queue."; },
    assign(id, to) {
      if (me().role !== "a11y") throw new Error("The accessibility lead assigns tickets.");
      S.fx[id].assignee = to; S.log.push([S.who, "assigned to " + to, id]); return "Assigned to " + to + ".";
    },
    ship(id) {
      const f = fixById[id], st = S.fx[id];
      if (me().role !== "dev") throw new Error("Only the front-end lead ships.");
      if (!ready(f)) throw new Error("Not approved yet: needs " + f.approvals.filter(r => !st.approved[r]).map(r => ROLE_NAME[r]).join(" and ") + ".");
      if (st.shipped) return "Already shipped as PR #" + st.pr + ".";
      st.shipped = true; st.pr = 100 + shipped().length; S.log.push([S.who, "shipped PR #" + st.pr, id]);
      return "Opened PR #" + st.pr + " on saltmarsh/website. Score now " + score() + ".";
    },
    ready() {
      if (me().role !== "a11y") throw new Error("The accessibility lead marks the statement ready.");
      S.statement.ready = S.who; return "Statement marked ready for Ruth.";
    },
    sign() {
      if (me().role !== "client") throw new Error("The client signs the statement for Saltmarsh Ferries.");
      if (!S.statement.ready) throw new Error("Priya hasn't marked the statement ready.");
      S.statement.signed = S.who; return "Signed. The statement can go on the site.";
    },
  };

  // ---- the page frame ---------------------------------------------------------------------------
  const FRAME_CSS = "#cc-layer{position:absolute;left:0;top:0;width:0;height:0;z-index:2147483000}" +
    ".cc-m{position:absolute;border:3px solid;border-radius:6px;pointer-events:none;transition:box-shadow .2s}" +
    ".cc-m.critical{border-color:#b3124a;background:rgba(179,18,74,.08)}.cc-m.serious{border-color:#b93b0b;background:rgba(185,59,11,.07)}" +
    ".cc-m.moderate,.cc-m.minor{border-color:#c08a00;background:rgba(192,138,0,.08)}.cc-m.stop{border-color:#3b2fc9;background:rgba(59,47,201,.06)}" +
    ".cc-m.bad{border-color:#b3124a;border-style:solid}.cc-m.skip{border-color:#b3124a;border-style:dashed;background:rgba(179,18,74,.06)}" +
    ".cc-m.fixed{border-color:#2f6b3a;border-style:dotted;background:none}" +
    ".cc-m.hot{box-shadow:0 0 0 6px rgba(59,47,201,.35)}" +
    ".cc-b{position:absolute;pointer-events:auto;cursor:pointer;font:700 11px system-ui,sans-serif;color:#fff;background:#17171c;border-radius:999px;" +
    "min-width:20px;height:20px;line-height:20px;text-align:center;padding:0 5px;transform:translate(-40%,-55%);border:2px solid #fff}" +
    ".cc-b.critical,.cc-b.bad,.cc-b.skip{background:#b3124a}.cc-b.serious{background:#b93b0b}.cc-b.moderate,.cc-b.minor{background:#8a6300}.cc-b.stop{background:#3b2fc9}.cc-b.fixed{background:#2f6b3a}";
  const FRAME_JS = "(" + function () {
    var layer = document.createElement("div"); layer.id = "cc-layer"; document.body.appendChild(layer);
    var marks = [];
    function draw() {
      layer.innerHTML = "";
      marks.forEach(function (m) {
        var el = document.querySelector('[data-n="' + m.n + '"]');
        if (!el) return;
        var r = el.getBoundingClientRect();
        if (!r.width && !r.height) return;
        var x = r.left + scrollX, y = r.top + scrollY;
        var box = document.createElement("div"); box.className = "cc-m " + m.cls; box.dataset.n = m.n;
        box.style.cssText = "left:" + (x - 3) + "px;top:" + (y - 3) + "px;width:" + (r.width + 6) + "px;height:" + (r.height + 6) + "px";
        layer.appendChild(box);
        if (m.label != null) {
          var b = document.createElement("button"); b.className = "cc-b " + m.cls; b.textContent = m.label; b.tabIndex = -1;
          b.style.cssText = "left:" + x + "px;top:" + y + "px";
          b.onclick = function (e) { e.preventDefault(); parent.postMessage({ cc: "pick", n: m.n }, "*"); };
          layer.appendChild(b);
        }
      });
    }
    addEventListener("message", function (e) {
      var d = e.data || {};
      if (d.cc === "marks") { marks = d.marks; draw(); }
      if (d.cc === "hot") {
        Array.prototype.forEach.call(layer.querySelectorAll(".cc-m"), function (m) { m.classList.toggle("hot", m.dataset.n == d.n); });
        var el = document.querySelector('[data-n="' + d.n + '"]');
        if (el && el.getBoundingClientRect().width) el.scrollIntoView({ block: "center", behavior: "smooth" });
      }
    });
    document.addEventListener("click", function (e) {
      var a = e.target.closest && e.target.closest("a,button,[onclick],form");
      if (!a || a.className === "cc-b") return;
      e.preventDefault();
      if (a.tagName === "A") parent.postMessage({ cc: "nav", href: a.getAttribute("href") }, "*");
    }, true);
    document.addEventListener("submit", function (e) { e.preventDefault(); }, true);
    addEventListener("resize", draw);
    parent.postMessage({ cc: "ready" }, "*");
  } + ")();";

  function frameDoc(path, mode, opts) {
    const pg = D.pages[path];
    const after = mode === "after";
    let html = after ? pg.after : pg.lens;
    const css = after ? D.css_after : currentCss();
    let extra = "";
    if (mode === "lowvision") extra = "body>*:not(#cc-layer){filter:blur(1.3px) contrast(.82)}";
    const head = "<style>" + D.present + css + "</style><style>" + FRAME_CSS + extra + "</style>";
    html = html.indexOf("<!--CSS-->") >= 0 ? html.replace("<!--CSS-->", head) : html.replace(/<body/, head + "<body");
    if (!(opts && opts.still)) html = html.replace(/<\/body>/, "<script>" + FRAME_JS + "<\/script></body>");
    return html;
  }
  let frameMarks = [], frameWin = null;
  window.addEventListener("message", e => {
    const d = e.data || {};
    if (!frameWin || e.source !== frameWin) return;
    if (d.cc === "ready") frameWin.postMessage({ cc: "marks", marks: frameMarks }, "*");
    if (d.cc === "pick") pickNode(d.n);
    if (d.cc === "nav") {
      const href = (d.href || "").split("#")[0];
      if (D.pages[href]) location.hash = lensHash(href, route().mode);
      else toast(href ? href + " isn't part of this audit." : "That control goes nowhere in the demo.");
    }
  });
  const hot = n => { if (frameWin) frameWin.postMessage({ cc: "hot", n }, "*"); };
  function pickNode(n) {
    const el = $('[data-node="' + n + '"]');
    $$(".fitem.on,.sr li.on").forEach(x => x.classList.remove("on"));
    if (el) { el.classList.add("on"); el.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    hot(n);
  }

  // ---- routing ----------------------------------------------------------------------------------
  function lensHash(path, mode) { return "#lens/" + (mode || "barriers") + path; }
  function route() {
    const h = location.hash.replace(/^#/, "") || "journey";
    const parts = h.split("/");
    const v = parts[0];
    if (v === "lens") {
      const mode = ["barriers", "sr", "keyboard", "lowvision", "after"].includes(parts[1]) ? parts[1] : "barriers";
      let path = "/" + parts.slice(2).join("/");
      if (!D.pages[path]) path = "/";
      return { v, mode, path };
    }
    if (v === "queue") return { v, id: parts[1] && fixById[parts[1]] ? parts[1] : null };
    return { v: ["journey", "barriers", "report", "evals", "monitor", "admin"].includes(v) ? v : "journey" };
  }

  // ---- chrome -----------------------------------------------------------------------------------
  function renderChrome(r) {
    $("#domain").textContent = D.domain;
    $("#audited").textContent = "" + D.order.length + " pages · WCAG 2.2 AA · 4 Dec 2026";
    $$(".tabs a").forEach(a => { a.classList.toggle("on", a.dataset.v === (r.v === "lens" ? "lens" : r.v)); a.setAttribute("aria-current", a.classList.contains("on") ? "page" : "false"); });
    $('.tabs a[data-v="lens"]').href = lensHash(r.path || "/", r.mode || "barriers");
    const mine = D.fixes.filter(f => waitingOn(f, S.who)).length + (S.who === "ruth" && S.statement.ready && !S.statement.signed ? 1 : 0);
    $("#qcount").textContent = mine || "";
    $("#qcount").hidden = !mine;
    $("#as").innerHTML = Object.entries(D.team).map(([k, p]) =>
      `<button type="button" data-who="${k}" aria-pressed="${k === S.who}"><b>${esc(p.name.split(" ")[0])}</b>${esc(p.title.replace(", Saltmarsh Ferries", ""))}</button>`).join("");
    const sc = score(), j = journeyNow(), oc = openCauses();
    const blockedGroups = Object.keys(D.people).filter(p => j.some(s => s.people[p].status === "blocked"));
    const up = sc - D.score;
    $("#status").innerHTML =
      `<span><b>${sc}</b>/100 score${up > 0 ? ` <span class="up">+${up} since the audit</span>` : ""}</span>` +
      `<span><b>${oc.length}</b>root causes open of ${D.causes.length}</span>` +
      `<span><b>${blockedGroups.length}</b>${blockedGroups.length === 1 ? "group" : "groups"} blocked from booking</span>` +
      `<span><b>${shipped().length}</b>fixes shipped</span>` +
      `<span style="margin-left:auto">Viewing as <strong>${esc(me().name)}</strong>, ${esc(me().title)} · <button class="btn ghost" id="reset" type="button" style="padding:3px 10px;font-size:12px">Reset demo</button></span>`;
  }

  // ---- journey ----------------------------------------------------------------------------------
  function viewJourney() {
    const j = journeyNow(), sc = score();
    const blocked = Object.keys(D.people).filter(p => j.some(s => s.people[p].status === "blocked"));
    const worst = openCauses().slice().sort((a, b) => b.weight - a.weight).slice(0, 6);
    let h = `<h1>Can everyone book a crossing?</h1><p class="lede">The audit walked the four booking steps of ${esc(D.domain)} as six groups of people. Each square is the worst thing that group meets at that step. Open one to see it on the page.</p>`;
    h += `<div class="split"><div>`;
    h += `<div class="card verdict"><div class="big">${blocked.length ? blocked.length + " of 6" : "0 of 6"}</div><p><strong>${blocked.length ? "groups can't finish a booking." : "groups are blocked. Everyone can finish a booking."}</strong> ` +
      (blocked.length ? esc(blocked.map(p => D.people[p]).join(", ")) + " hit a blocker on the way. " : "") +
      `Score ${sc}/100${sc !== D.score ? ` (was ${D.score} at the audit)` : ""}. Approved fixes raise it as Tom ships them.</p></div>`;
    h += `<div class="card" style="padding:18px"><div class="steps"><div class="head"></div>`;
    j.forEach((s, i) => {
      h += `<div class="head"><div class="thumb"><iframe tabindex="-1" aria-hidden="true" sandbox="" data-thumb="${esc(s.path)}"></iframe><a href="${lensHash(s.path)}" aria-label="Open ${esc(s.label)} in the page lens"></a></div>` +
        `<div class="num" style="margin-top:8px">STEP ${i + 1}</div><div class="lbl">${esc(s.label)}</div><div class="pth">${esc(s.path)}</div></div>`;
    });
    Object.entries(D.people).forEach(([p, label]) => {
      h += `<div class="prow"><div class="who">${esc(label)}</div>`;
      j.forEach(s => {
        const c = s.people[p];
        const word = { blocked: "Blocked", hard: "Hard", friction: "Friction", ok: "Gets through" }[c.status];
        h += `<div class="cell"><a class="s-${c.status}" href="${lensHash(s.path, MODE_FOR[p] || "barriers")}">${word}<small>${c.rules.length ? esc(c.rules.slice(0, 2).join(", ")) + (c.rules.length > 2 ? " +" + (c.rules.length - 2) : "") : "nothing found"}</small></a></div>`;
      });
      h += `</div>`;
    });
    h += `</div><div class="legend"><span class="chip s-blocked">Blocked</span> a critical barrier: they can't go on <span class="chip s-hard">Hard</span> serious: they need help or a workaround <span class="chip s-friction">Friction</span> slows them down <span class="chip s-ok">Gets through</span></div></div></div>`;
    h += `<aside class="card panel"><h2>Where to start</h2><p class="plain">Root causes by weight: how bad, times how many pages share the same source. One template fix clears every page it reaches.</p>`;
    worst.forEach(c => {
      const fid = fixOfCause[c.id];
      const st = fid ? status(fixById[fid]) : ["ticket", "No fix yet"];
      h += `<a class="fitem" href="${fid ? "#queue/" + fid : "#barriers"}" style="text-decoration:none;color:inherit"><span class="chip i-${c.impact}">${c.impact}</span> <span class="tag">${c.scope === "sitewide" ? "every page" : c.pages.length + (c.pages.length > 1 ? " pages" : " page")}</span> <span class="st ${st[0]}" style="float:right">${esc(st[1])}</span>` +
        `<span class="t">${esc(c.title)}</span><span class="e">${esc(c.sig)}</span></a>`;
    });
    if (!worst.length) h += `<p>Nothing open. Every root cause found by the automated audit is fixed.</p>`;
    h += `<p class="plain" style="margin-top:12px">Automated rules can't check everything: ${Object.keys(D.manual).length} criteria, such as focus order and error messages, still need a person. They are listed in the report.</p></aside></div>`;
    $("#view").innerHTML = h;
    $$("iframe[data-thumb]").forEach(fr => { fr.srcdoc = frameDoc(fr.dataset.thumb, "barriers", { still: true }); });
  }

  // ---- page lens --------------------------------------------------------------------------------
  function viewLens(r) {
    const pg = D.pages[r.path], fixed = fixedFindings();
    const counts = p => D.findings.filter(f => f.path === p && !fixed.has(f.i)).length;
    const modes = [["barriers", "Barriers"], ["sr", "Screen reader"], ["keyboard", "Keyboard"], ["lowvision", "Low vision"], ["after", "After fixes"]];
    let h = `<div class="lensbar"><div class="seg" role="group" aria-label="Lens mode">` +
      modes.map(([m, l]) => `<button type="button" data-mode="${m}" aria-pressed="${m === r.mode}">${l}</button>`).join("") + `</div>` +
      `<div class="pages" role="navigation" aria-label="Audited pages">` +
      D.order.map(p => `<a href="${lensHash(p, r.mode)}" class="${p === r.path ? "on" : ""}" ${p === r.path ? 'aria-current="page"' : ""}>${esc(p)}${counts(p) ? `<i>${counts(p)}</i>` : ""}</a>`).join("") + `</div></div>`;
    h += `<div class="split"><div class="frame"><div class="chrome"><span class="dots"><i></i><i></i><i></i></span>${esc(D.domain + r.path)}<span style="margin-left:auto">${esc(pg.title || "(no title)")}</span></div>` +
      `<iframe id="frame" title="${esc(D.domain + r.path)} as audited" sandbox="allow-scripts"></iframe></div>`;
    h += `<aside class="card panel" id="side">${lensPanel(r, pg, fixed)}</aside></div>`;
    $("#view").innerHTML = h;
    const fr = $("#frame");
    frameWin = fr.contentWindow;
    fr.srcdoc = frameDoc(r.path, r.mode);
  }

  function lensPanel(r, pg, fixed) {
    const fs = D.findings.filter(f => f.path === r.path).sort((a, b) => (fixed.has(a.i) - fixed.has(b.i)) || IMPACT_RANK[b.impact] - IMPACT_RANK[a.impact]);
    let h = "";
    frameMarks = [];
    if (r.mode === "barriers" || r.mode === "lowvision") {
      const list = r.mode === "lowvision" ? fs.filter(f => f.people.includes("low-vision")) : fs;
      h += r.mode === "lowvision"
        ? `<h2>Low vision</h2><p class="plain">The frame is blurred and flattened the way many people with low vision see a screen. Text below 4.5:1 is the first thing to go. Each contrast fix shows the nearest colour that passes.</p>`
        : `<h2>${list.filter(f => !fixed.has(f.i)).length} barriers on this page</h2><p class="plain">Numbers on the page match the list. Click either to find the other. Faults that come from the shared header or footer are fixed once, in the template.</p>`;
      list.forEach((f, k) => {
        const done = fixed.has(f.i), c = causeById[f.cause], fid = fixOfCause[f.cause];
        frameMarks.push({ n: f.node, cls: done ? "fixed" : f.impact, label: k + 1 });
        h += `<button type="button" class="fitem${done ? " done" : ""}" data-node="${f.node}" data-fix="${fid || ""}"><span class="chip i-${f.impact}">${k + 1} · ${f.impact}</span> <span class="tag">WCAG ${esc(f.sc)}</span>${c.scope !== "page" ? ` <span class="tag">${c.scope}</span>` : ""}` +
          `<span class="t">${esc(D.rules[f.rule].title)}</span><span class="e">${esc(f.evidence)}</span>` +
          (f.fg ? `<span class="sw"><i style="background:${f.bg};color:${f.fg}">Aa</i>${f.ratio}:1, needs ${f.need}:1${fid && fixById[fid].swatch ? ` <i style="background:${f.bg};color:${swatchAfter(fixById[fid])}">Aa</i>fix` : ""}</span>` : "") + `</button>`;
      });
      if (!list.length) h += `<p>Nothing found for this lens on this page.</p>`;
    } else if (r.mode === "sr") {
      const lines = pg.sr;
      h += `<h2>What a screen reader says</h2><p class="plain">Read in page order, the way NVDA or VoiceOver would. Red lines are where a listener loses the thread.</p>` +
        `<div class="speak"><button class="btn ghost" type="button" id="speak">Read aloud</button><button class="btn ghost" type="button" id="hush">Stop</button></div><ul class="sr">`;
      lines.forEach(l => {
        const bad = l.rules.length && l.rules.some(rr => D.findings.some(f => f.path === r.path && f.node === l.node && f.rule === rr && !fixed.has(f.i)));
        if (bad) frameMarks.push({ n: l.node, cls: "critical", label: "!" });
        h += `<li class="${bad ? "bad" : ""}${l.kind === "landmark" ? " land" : ""}" data-node="${l.node}" tabindex="0"><span class="k">${esc(l.kind)}</span><span>${esc(l.say)}</span>${bad ? `<span class="r">${esc(l.rules.join(", "))}</span>` : ""}</li>`;
      });
      h += `</ul>`;
    } else if (r.mode === "keyboard") {
      const t = pg.tab;
      h += `<h2>Where Tab goes</h2><p class="plain">Every stop in order. A stop is red when you can't see where focus is, it has no name, or it is hidden from screen readers. Controls built from a div never get a stop.</p>` +
        `<div class="speak"><button class="btn" type="button" id="tabstep">Press Tab</button><span class="hint" id="tabsay"></span></div><ol class="tabs-list">`;
      t.stops.forEach((s, k) => {
        const why = [!s.visible_focus && "no visible focus", s.name === "(no name)" && "no name", s.hidden && "hidden from screen readers"].filter(Boolean);
        frameMarks.push({ n: s.node, cls: why.length ? "bad" : "stop", label: k + 1 });
        h += `<li data-node="${s.node}" data-say="${esc(s.name)}" data-why="${esc(why.join(", "))}"><span class="n${why.length ? " bad" : ""}">${k + 1}</span><span><strong>${esc(s.name)}</strong> <span class="tag">${esc(s.tag)}</span></span>${why.length ? `<span class="why">${esc(why.join(", "))}</span>` : ""}</li>`;
      });
      h += `</ol>`;
      if (t.skipped.length) {
        h += `<h2 style="margin-top:16px">Never reached</h2>`;
        t.skipped.forEach(s => {
          frameMarks.push({ n: s.node, cls: "skip", label: "×" });
          h += `<div class="fitem" data-node="${s.node}"><span class="chip i-critical">skipped</span><span class="t">${esc(s.name || s.tag)}</span><span class="e">a ${esc(s.tag)} with onclick: mouse only</span></div>`;
        });
      }
    } else {
      const here = D.fixes.filter(f => !f.ticket && f.pages.includes(r.path));
      const left = D.findings.filter(f => f.path === r.path && D.fixes.every(x => x.ticket || !x.resolves.includes(f.i)));
      h += `<h2>This page with every fix in the queue</h2><p class="plain">Rendered from the fixed source and re-audited: no fix is offered unless the re-audit shows it clears its findings and adds none.</p>`;
      h += `<div class="box"><h3>${here.length} fixes touch this page</h3>` + here.map(f => {
        const st = status(f);
        return `<a class="fitem" href="#queue/${f.id}" style="text-decoration:none;color:inherit"><span class="st ${st[0]}">${esc(st[1])}</span><span class="t">${esc(f.title)}</span></a>`;
      }).join("") + `</div>`;
      h += `<div class="box"><h3>Still open after every fix</h3>${left.length ? left.map(f => `<p><span class="chip i-${f.impact}">${f.impact}</span> ${esc(D.rules[f.rule].title)}. ${esc(f.evidence)}. A ticket, not a code change.</p>`).join("") : "<p>Nothing. The re-audit finds no automated barrier on this page.</p>"}</div>`;
      const sayBefore = pg.sr.filter(l => l.rules.length).length;
      h += `<p class="plain">Screen reader lines with a problem: ${sayBefore} before, ${pg.sr_after.filter(l => l.rules.length).length} after.</p>`;
    }
    return h;
  }

  // ---- barriers ---------------------------------------------------------------------------------
  let filt = { who: "all", scope: "all" };
  function viewBarriers() {
    const open = new Set(openCauses().map(c => c.id));
    let h = `<h1>Root causes</h1><p class="lede">The same fault on many pages is one item here, traced to the template or stylesheet rule that causes it. Fix the cause once and every page it reaches is clean.</p>`;
    h += `<div class="filters" role="group" aria-label="Who it affects"><button type="button" data-fw="all" aria-pressed="${filt.who === "all"}">Everyone</button>` +
      Object.entries(D.people).map(([k, l]) => `<button type="button" data-fw="${k}" aria-pressed="${filt.who === k}">${esc(l)}</button>`).join("") + `</div>`;
    h += `<div class="filters" role="group" aria-label="Scope">` + [["all", "Any scope"], ["sitewide", "Every page"], ["template", "Several pages"], ["page", "One page"]]
      .map(([k, l]) => `<button type="button" data-fs="${k}" aria-pressed="${filt.scope === k}">${l}</button>`).join("") + `</div>`;
    const cs = D.causes.filter(c => (filt.who === "all" || c.people.includes(filt.who)) && (filt.scope === "all" || c.scope === filt.scope));
    [1, 2, 3, 4].forEach(pr => {
      const group = cs.filter(c => c.sc[0] === String(pr));
      if (!group.length) return;
      h += `<div class="principle"><h2 style="margin:0">${PRINCIPLE[pr]}</h2><span>${group.filter(c => open.has(c.id)).length} open</span></div><div class="card">`;
      group.forEach(c => {
        const fid = fixOfCause[c.id], st = fid ? status(fixById[fid]) : ["ticket", "Manual"];
        const isFixed = !open.has(c.id);
        h += `<div class="crow${isFixed ? " fixed" : ""}"><div class="bar ${c.impact}"></div>` +
          `<div><div class="t">${esc(c.title)} <span class="tag">WCAG ${c.sc} ${c.level}</span></div><div class="sig">${esc(c.sig)}</div><div class="plain" style="margin:4px 0 0">${esc(c.why)}</div></div>` +
          `<div><span class="chip i-${c.impact}">${c.impact}</span> <span class="tag">${c.scope === "sitewide" ? "every page" : c.scope}</span><div class="plain" style="margin:6px 0 0">${esc(c.people.map(p => D.people[p]).join(", "))}</div></div>` +
          `<div><div class="dots" aria-label="${c.pages.length} of ${D.order.length} pages">${D.order.map(p => `<i class="${c.pages.includes(p) ? (isFixed ? "fixed" : "on") : ""}" title="${esc(p)}"></i>`).join("")}</div>` +
          `<a href="${lensHash(c.pages[0])}" style="font-size:12.5px">see it on ${esc(c.pages[0])}</a></div>` +
          `<div>${fid ? `<a href="#queue/${fid}" class="st ${st[0]}" style="text-decoration:none">${esc(st[1])}</a>` : ""}</div></div>`;
      });
      h += `</div>`;
    });
    if (!cs.length) h += `<p>No root cause matches these filters.</p>`;
    $("#view").innerHTML = h;
  }

  // ---- fix queue --------------------------------------------------------------------------------
  function viewQueue(r) {
    const order = D.fixes.slice().sort((a, b) => (waitingOn(b, S.who) - waitingOn(a, S.who)) || (b.ticket ? -1 : 0) - (a.ticket ? -1 : 0));
    const id = r.id || (order.find(f => waitingOn(f, S.who)) || order[0]).id;
    const f = fixById[id];
    let h = `<h1>Fix queue</h1><p class="lede">Every fix was re-audited before it got here. Priya approves each one; anything that changes the look also needs Ines, who can pick a brand colour that still passes. Tom ships, as one pull request per fix. <kbd>J</kbd> <kbd>K</kbd> move, <kbd>A</kbd> approves.</p>`;
    h += `<div class="queue"><div class="card qlist" role="listbox" aria-label="Fixes">`;
    order.forEach(x => {
      const st = status(x), w = waitingOn(x, S.who);
      h += `<button type="button" role="option" aria-selected="${x.id === id}" class="qitem${x.id === id ? " on" : ""}" data-id="${x.id}"><span class="t">${w ? "● " : ""}${esc(x.title)}</span><span class="st ${st[0]}">${esc(st[1])}</span>` +
        `<span class="m">${esc(x.id)} · WCAG ${esc(x.sc)} · ${x.pages.length === D.order.length ? "every page" : esc(x.pages.join(" "))}</span></button>`;
    });
    h += `</div><div class="card detail">${fixDetail(f)}</div></div>`;
    $("#view").innerHTML = h;
  }

  function fixDetail(f) {
    const st = S.fx[f.id], role = me().role, s = status(f), c = causeById[f.causes[0]];
    let h = `<div style="display:flex;gap:8px;align-items:center;margin-bottom:6px"><span class="st ${s[0]}">${esc(s[1])}</span><span class="chip i-${f.impact}">${f.impact}</span><span class="tag">WCAG ${esc(f.sc)}</span><span class="tag">${esc(f.kind)}</span><span class="tag">${f.source === "claude" ? "drafted by Claude" : f.source === "facts" ? "Claude's draft failed; built from the image notes" : "decided in code"}</span></div>`;
    h += `<h2>${esc(f.title)}</h2><p>${esc(f.note)}</p>`;
    if (c) h += `<p class="plain"><strong>Why it matters:</strong> ${esc(c.why)} Clears ${f.resolves.length} findings on ${f.pages.length === D.order.length ? "every page" : esc(f.pages.join(", "))}; the re-audit found it adds none.</p>`;
    if (f.swatch) h += swatchBox(f, role);
    if (f.draft) {
      const d = f.draft, failed = d.problems.length;
      h += `<div class="box"><h3>${failed ? "Claude's draft failed its checks" : "Claude's draft passed its checks"}</h3><p class="mono" style="margin:0">${esc(d.text)}</p><ul class="checks">` +
        (failed ? d.problems.map(p => `<li class="no">✕ ${esc(p)}</li>`).join("") + `</ul><p style="margin:10px 0 0">Used instead, from the facts on file: <span class="mono">${esc(d.used)}</span></p>`
          : `<li class="yes">✓ says what the ${d.kind === "alt" ? "image shows" : "control does"}, no filler words</li><li class="yes">✓ every fact is in the notes on file</li></ul>`) + `</div>`;
    }
    if (f.ticket) {
      h += `<div class="box"><h3>Not a code change</h3><p style="margin:0">The crossing video needs captions written from its audio. Curbcut can't write those from the page alone, so it becomes a ticket for a person.</p></div>`;
    } else {
      h += `<div class="diff">` + prFiles(f).map(x => `<div><h4>${esc(x.path)} · BEFORE</h4><pre class="b">${esc(x.before)}</pre></div><div><h4>AFTER</h4><pre class="a">${esc(x.after)}</pre></div>`).join("") + `</div>`;
      h += `<div class="keys">` + f.approvals.map(r => `<span class="key${st.approved[r] ? " yes" : ""}">${st.approved[r] ? "✓ " + esc(D.team[st.approved[r]].name.split(" ")[0]) : "Waiting on " + ROLE_NAME[r]}</span>`).join("") +
        `<span class="key${st.shipped ? " yes" : ""}">${st.shipped ? "✓ Shipped by Tom as PR #" + st.pr : "Ship: the front-end lead"}</span></div>`;
    }
    if (st.rejected) h += `<div class="box" style="border-color:var(--crit)"><h3>Rejected by ${esc(D.team[st.rejected.by].name)}</h3><p style="margin:0">${esc(st.rejected.reason)}</p></div>`;
    if (st.shipped) h += `<div class="box"><h3>Pull request #${st.pr} · saltmarsh/website</h3><p class="mono" style="margin:0;font-size:12.5px">${esc(f.pr.branch)} → main · ${esc(f.pr.title)} · labels: accessibility</p></div>`;
    h += `<div class="acts">`;
    if (role === "client") h += `<span class="hint">Ruth reads the queue. The team decides; she signs the accessibility statement in the report.</span>`;
    else if (f.ticket) {
      if (role === "a11y") h += `<label class="hint" for="assignee">Assign to</label><select id="assignee"><option value="">Choose…</option><option${st.assignee === "Tom Becker" ? " selected" : ""}>Tom Becker</option><option${st.assignee === "Captioning vendor" ? " selected" : ""}>Captioning vendor</option></select>`;
      else h += `<span class="hint">${st.assignee ? "Assigned to " + esc(st.assignee) + "." : "Priya assigns tickets."}</span>`;
    } else if (st.rejected) h += `<button class="btn ghost" type="button" data-do="reopen">Put back in the queue</button>`;
    else if (!st.shipped) {
      if (f.approvals.includes(role)) h += `<button class="btn" type="button" data-do="approve" ${st.approved[role] ? "disabled" : ""}>${st.approved[role] ? "Approved" : "Approve"}</button>`;
      if (role === "dev") h += `<button class="btn" type="button" data-do="ship" ${ready(f) ? "" : "disabled"}>Ship as a pull request</button>${ready(f) ? "" : `<span class="hint">Waiting on ${f.approvals.filter(r => !st.approved[r]).map(r => ROLE_NAME[r]).join(" and ")}.</span>`}`;
      if (!f.approvals.includes(role) && role !== "dev") h += `<span class="hint">${esc(me().title)} doesn't approve this one.</span>`;
      h += `<input id="why" placeholder="Reject: say why in a few words" style="flex:1;min-width:200px;padding:7px 10px;border:1px solid var(--line);border-radius:9px;font:inherit"><button class="btn ghost" type="button" data-do="reject">Reject</button>`;
    } else h += `<span class="hint">Shipped. The re-audit counts these findings as fixed.</span>`;
    h += `</div>`;
    return h;
  }

  function swatchBox(f, role) {
    const sw = f.swatch, cur = swatchAfter(f), can = role === "brand" && !S.fx[f.id].shipped;
    const bg = sw.bgs[0];
    let h = `<div class="box"><h3>Colour ${can ? "(you choose)" : "(Ines chooses)"}</h3><p class="plain">${esc(sw.selector)} sits on ${sw.bgs.map(esc).join(" and ")}. It needs ${sw.need}:1 on each. The nearest passing colour keeps the look; brand colours are offered when they pass too.</p><div class="opts">`;
    const opts = sw.options.slice();
    if (S.fx[f.id].colour && !opts.some(o => o.color === S.fx[f.id].colour)) opts.push({ color: S.fx[f.id].colour, label: "picked", ratio: +Math.min.apply(null, sw.bgs.map(b => contrast(S.fx[f.id].colour, b))).toFixed(2) });
    opts.forEach(o => {
      h += `<button type="button" class="opt" data-colour="${o.color}" aria-pressed="${o.color === cur}" ${can ? "" : "disabled"}><span class="pv">` +
        sw.bgs.map(b => `<span style="background:${b};color:${o.color}">Aa</span>`).join("") + `</span><span class="l">${o.color} · ${o.ratio}:1 · ${esc(o.label)}</span></button>`;
    });
    h += `<div class="opt" style="cursor:default"><span class="pv"><span style="background:${bg};color:${sw.before};text-decoration:line-through">Aa</span></span><span class="l">${sw.before} · ${contrast(sw.before, bg).toFixed(2)}:1 · today</span></div></div>`;
    if (can) h += `<div style="display:flex;gap:8px;align-items:center;margin-top:10px"><label class="hint" for="hex">Try any colour</label><input id="hex" value="${cur}" maxlength="7" style="width:100px;padding:6px 8px;border:1px solid var(--line);border-radius:8px;font:13px var(--mono)"><span class="hint" id="hexsay"></span><button class="btn ghost" type="button" data-do="usehex">Use it</button></div>`;
    return h + `</div>`;
  }

  // ---- report -----------------------------------------------------------------------------------
  function viewReport() {
    const before = D.conformance, now = conformanceNow(), oc = openCauses(), sc = score();
    const failing = now.filter(c => c.status !== "Supports");
    const openIds = new Set(oc.map(c => c.id));
    let h = `<article class="card doc"><p class="meta">Accessibility audit · ${esc(D.brand)} · ${esc(D.domain)} · 4 December 2026 · WCAG 2.2 level AA</p>`;
    h += `<h1>${failing.length ? "Partially conformant" : "Conformant on every automated check"}</h1>`;
    h += `<p>Score <strong>${sc}/100</strong> (${D.score} at the audit, ${D.score_after} with every fix in the queue). ${oc.length} of ${D.causes.length} root causes are still open across ${D.order.length} pages.</p>`;
    h += `<h2>Conformance</h2><table><thead><tr><th>Criterion</th><th>Level</th><th>At the audit</th><th>Now</th><th>Pages</th></tr></thead><tbody>` +
      now.map((c, k) => `<tr><td>${c.sc} ${esc(c.name)}</td><td>${c.level}</td><td class="cs ${before[k].status.split(" ")[0]}">${before[k].status}</td><td class="cs ${c.status.split(" ")[0]}">${c.status}</td><td class="mono" style="font-size:12px">${c.pages.length ? (c.pages.length === D.order.length ? "every page" : esc(c.pages.join(" "))) : "–"}</td></tr>`).join("") + `</tbody></table>`;
    h += `<h2>Accessibility statement</h2><div class="stmtv">` + statementNow(now, oc).map(l => `<p>${esc(l)}</p>`).join("") + `</div>`;
    const sig = S.statement;
    h += `<div class="sign">${sig.signed ? `<span class="chip s-ok">Signed by ${esc(D.team[sig.signed].name)} for ${esc(D.brand)}</span>` :
      sig.ready ? `<span class="chip s-friction">Ready, waiting on Ruth</span>${S.who === "ruth" ? `<button class="btn" type="button" data-do="sign">Sign the statement</button>` : ""}` :
        `<span class="chip s-hard">Draft</span>${S.who === "priya" ? `<button class="btn" type="button" data-do="stready">Mark ready for Ruth</button>` : `<span class="hint">Priya marks it ready, then Ruth signs.</span>`}`}</div>`;
    h += `<h2>Tickets for what's still open</h2><table><thead><tr><th>Key</th><th>Summary</th><th>Priority</th><th>Acceptance</th></tr></thead><tbody>` +
      D.tickets.filter(t => openIds.has("C" + t.key.split("-")[1])).map(t => `<tr><td class="mono">${t.key}</td><td>${esc(t.summary)}</td><td>${t.priority}</td><td style="font-size:12.5px">${esc(t.acceptance)}</td></tr>`).join("") + `</tbody></table>`;
    h += `<h2>Needs a person</h2><p>These criteria can't be judged from the page source. They go to a manual test with a screen reader and a keyboard:</p><p class="mono" style="font-size:13px">` +
      Object.entries(D.manual).map(([k, v]) => esc(k + " " + v)).join(" · ") + `</p></article>`;
    $("#view").innerHTML = h;
  }
  function statementNow(conf, oc) {
    const failing = conf.filter(c => c.status !== "Supports");
    const L = [D.statement[0], "Status: this website is " + (failing.length ? "partially conformant" : "fully conformant") + " with WCAG 2.2 level AA." +
      (failing.length ? " " + failing.length + " of the " + conf.length + " criteria tested automatically are not yet met." : "")];
    if (oc.length) {
      L.push("What isn't accessible yet:");
      oc.forEach(c => L.push("- " + c.title + (c.rule === "color-contrast" ? " in " + c.sig.split(" ")[0] : "") + " (" + (c.scope === "sitewide" ? "every page" : c.pages.slice(0, 3).join(", ") + (c.pages.length > 3 ? " …" : "")) + "). WCAG " + c.sc + "."));
    }
    return L.concat(D.statement.slice(-3));
  }

  // ---- evals ------------------------------------------------------------------------------------
  function viewEvals() {
    const e = D.evals;
    let h = `<h1>Evals</h1><p class="lede">The same checks CI runs on every push. Faults were planted in the made-up site on purpose; the audit has to find each one, and nothing on the clean control pages.</p><div class="egrid">`;
    h += `<div class="card"><h2>Planted faults</h2><p style="font-size:30px;font-weight:900;margin:0">${e.found} / ${e.planted}</p><p class="plain">Missed: ${e.missed.length ? esc(e.missed.join(", ")) : "none"}. Extra findings: ${e.extra.length ? esc(e.extra.join(", ")) : "none"}. Control pages (${esc(e.control_pages.join(", "))}) raised ${e.control_own.length ? esc(e.control_own.join(", ")) : "nothing of their own"}.</p></div>`;
    h += `<div class="card"><h2>Fixes proved by re-audit</h2><table style="width:100%;font-size:13px">` + e.proofs.map(p => `<tr><td class="mono">${esc(p.fix)}</td><td>${p.resolves} cleared</td><td>${p.introduces} added</td><td class="${p.ok ? "ok" : "no"}">${p.ok ? "✓" : "✕"}</td></tr>`).join("") + `</table><p class="plain">Left open with every fix applied: ${esc(e.after_open.join(", "))} (a ticket).</p></div>`;
    h += `<div class="card"><h2>Guardrails</h2><ul class="checks">` + Object.entries(e.guardrails).map(([k, v]) => `<li class="${v ? "yes" : "no"}">${v ? "✓" : "✕"} ${esc(k)}</li>`).join("") + `</ul></div>`;
    h += `<div class="card"><h2>Contrast maths</h2><table style="width:100%;font-size:13px">` + e.contrast.map(c => `<tr><td><span class="sw"><i style="background:${c.bg};color:${c.fg}">Aa</i></span></td><td class="mono">${c.fg} on ${c.bg}</td><td>${c.got}:1</td><td class="${c.ok ? "ok" : "no"}">${c.ok ? "✓" : "✕"}</td></tr>`).join("") + `</table><p class="plain">The browser and Python share the formula; a test keeps them equal.</p></div>`;
    h += `<div class="card" style="grid-column:span 2"><h2>Draft checks</h2><p class="plain">Claude's alt text and link names only reach the queue if they pass. These cases must pass or fail as expected.</p><table style="width:100%;font-size:13px">` +
      e.drafts.map(d => `<tr><td class="tag">${esc(d.kind)}</td><td>${esc(d.text)}</td><td>${d.expected_ok ? "should pass" : "should fail"}</td><td style="color:var(--soft)">${esc(d.problems.join("; "))}</td><td class="${d.ok ? "ok" : "no"}">${d.ok ? "✓" : "✕"}</td></tr>`).join("") + `</table></div>`;
    h += `</div><p class="plain" style="margin-top:16px">${e.ok ? "All evals pass." : "Some evals fail."}</p>`;
    $("#view").innerHTML = h;
  }

  // ---- render and events ------------------------------------------------------------------------
  let last = "";
  // ---- the service: a month of monitoring (curbcut/service.py demo_run) -------------------------
  function viewMonitor() {
    const V = D.svc, U = V.users, runs = V.runs, first = runs[0], lastR = runs[runs.length - 1], al = V.alerts[0];
    const who = u => (U[u] ? U[u].name : (u || "scheduler"));
    const blocked = r => Object.values(r.journey).reduce((a, row) => a + Object.values(row).filter(s => s === "blocked").length, 0);
    const holding = V.shipped.filter(s => s.status === "holding").length;
    let h = `<h1>Monitoring</h1><p class="lede">The month after the audit, as the service ran it. Every fix went out as a pull request and was checked by a re-audit an hour later. Every page the CMS publishes is audited within a minute, the whole site every Monday, every open problem has a deadline, and the signed accessibility statement follows what the audits find.</p>`;
    h += `<div class="kpis">` + [
      [`${first.score} → ${lastR.score}`, "accessibility score, first audit to last"],
      [`${blocked(first)} → ${blocked(lastR)}`, "journey squares where someone is blocked"],
      [`${holding} of ${V.shipped.length}`, "pull requests still holding"],
      ["1 h 30 min", "publish alert, raised to closed"],
      [`v${V.statement.version} signed`, "accessibility statement, " + (V.statement.failing.length ? V.statement.failing.length + " criteria open" : "no automated criterion open")]
    ].map(k => `<div class="card kpi"><b>${esc(k[0])}</b><span>${esc(k[1])}</span></div>`).join("") + `</div>`;
    // every audit: score and the journey
    h += `<div class="card pad"><h2>Every audit</h2><table class="tbl runs"><thead><tr><th>Run</th><th>When</th><th>Score</th>` + D.steps.map(s => `<th>${esc(s[1])}</th>`).join("") + `<th>What changed</th></tr></thead><tbody>` + runs.map(r => {
      const cells = D.steps.map(s => {
        const row = r.journey[s[0]], b = Object.keys(row).filter(p => row[p] === "blocked"), hd = Object.keys(row).filter(p => row[p] === "hard");
        const cls = b.length ? "s-blocked" : hd.length ? "s-hard" : "s-ok";
        const txt = b.length ? `${b.length} blocked` : hd.length ? `${hd.length} hard` : "everyone through";
        const tip = b.concat(hd).map(p => D.people[p]).join(", ");
        return `<td><span class="chip ${cls}" title="${esc(tip)}">${txt}</span></td>`;
      }).join("");
      const note = r.worse.length ? `<span class="badt">${esc(r.new.map(n => n.rule + " on " + n.path).join(", "))}</span>` : r.gone ? `<span class="okt">${r.gone} finding${r.gone === 1 ? "" : "s"} gone</span>` : `<span class="soft">no change</span>`;
      return `<tr><td class="mono">${r.id}</td><td class="nw">${esc(r.at)}<div class="small soft">${esc(r.reason === "publish" ? "on publish, " + r.pages.join(", ") : r.reason)}${r.by ? ", " + esc(who(r.by)) : ""}</div></td><td><div class="sbar"><i style="width:${r.score}%;background:var(--${r.score >= 80 ? "ok" : r.score >= 50 ? "mod" : "crit"})"></i></div><b class="mono">${r.score}</b></td>${cells}<td class="small">${note}</td></tr>`;
    }).join("") + `</tbody></table></div>`;
    // the publish alert
    if (al) {
      const ch = al.change, w = al.worse;
      h += `<div class="card pad alertcard"><h2>A publish that would have locked people out</h2><div class="story">` + [
        [ch.at, `${esc(ch.editor)} published ${esc(ch.path)}`, `A “winter code” box built from a <code>&lt;div onclick&gt;</code>. It looks like a button; the keyboard can't reach it and a screen reader doesn't announce it.`],
        [al.raised_at, "Audited within a minute", `${esc([...new Set(w.map(x => D.people[x.who]))].join(", "))}: <span class="chip s-blocked">blocked</span> at “${esc(w[0].step)}”. Alert sent to the team; the signed statement marked for review.`],
        [al.resolved_at, "Tom swapped it for a real button", `The next publish was audited, every group got through again and the alert closed itself. The statement matched the site again, so it went back to signed.`],
        ["deadline", "A deadline was set anyway", `The new critical problem got its 14-day deadline the moment it was found, and closed on time.`]
      ].map((s, i) => `<div class="mstep"><span class="dot${i === 1 ? " red" : i === 2 ? " green" : ""}"></span><div class="mono small soft">${esc(s[0])}</div><b>${s[1]}</b><div class="small">${s[2]}</div></div>`).join("") + `</div></div>`;
    }
    // deadlines and statements
    const late = V.deadlines.filter(d => d.on_time === false || d.status === "overdue");
    h += `<div class="two"><div class="card pad"><h2>Deadlines</h2><p class="small soft" style="margin-top:-4px">Critical 14 days, serious 30, moderate 60, from the day a problem is found. Overdue work is escalated to the client by email.</p><table class="tbl"><thead><tr><th>Problem</th><th>Impact</th><th>Due</th><th>Closed</th></tr></thead><tbody>` +
      late.concat(V.deadlines.filter(d => !late.includes(d)).slice(0, 7)).map(d => `<tr><td>${esc(d.title)}<div class="small soft mono">WCAG ${esc(d.sc)} · ${esc(d.pages.slice(0, 2).join(", "))}</div></td><td><span class="chip i-${d.impact}">${d.impact}</span></td><td class="nw">${esc(d.due)}</td><td class="nw small">${d.closed ? esc(d.closed) : "open"}<div class="${d.on_time ? "okt" : "badt"}">${d.on_time ? "on time" : "late, escalated " + esc((d.overdue_since || "").replace(" 08:00", ""))}</div></td></tr>`).join("") +
      `</tbody></table><p class="small soft">${V.deadlines.length - late.length - 7 > 0 ? (V.deadlines.length - late.length - 7) + " more closed on time. " : ""}Captions were assigned to ${esc(V.tickets["T-captions-crossing"] || "a vendor")}.</p></div>`;
    h += `<div class="card pad"><h2>The accessibility statement</h2><p class="small soft" style="margin-top:-4px">Tied to the conformance it describes: if an audit finds the site worse or better, it goes back for review and is signed again.</p>` + V.statements.map(s => `<div class="stmtv"><div><b>Version ${s.version}</b> <span class="chip s-ok">signed</span></div><div class="small soft">${esc(s.signed_at)} by Ruth Ellis (client) · ${s.failing.length ? "open: WCAG " + esc(s.failing.join(", ")) : "no automated criterion open"}</div><div class="small">${esc(s.text[1])}</div></div>`).join("") +
      `<h2 style="margin-top:16px">Shipped and verified</h2><table class="tbl"><tbody>` + V.shipped.slice(0, 8).map(s => `<tr><td><a class="mono" href="#queue/${s.id}">${s.id}</a></td><td class="mono small">PR #${s.pr}</td><td><span class="chip i-${s.impact}">${s.impact}</span></td><td class="small"><span class="okt">${s.status}</span> <span class="soft">${esc(s.verified_by)}</span></td></tr>`).join("") + `</tbody></table><p class="small soft">${V.shipped.length - 8} more, all holding.</p></div></div>`;
    $("#view").innerHTML = h;
  }

  function viewAdmin() {
    const V = D.svc, R = V.roles, U = V.users, refusals = V.audit.filter(e => e.action === "refused").length;
    let h = `<h1>Admin</h1><p class="lede">Every audit, pull request, deadline check and notice is a background job with an idempotency key. Failures retry with backoff; a job that can never succeed waits in the error queue for an admin. Every action, and every refusal, is in a hash-chained audit log.</p>`;
    h += `<div class="kpis">` + [[V.counts.done || 0, "jobs done"], [V.notable.length, "recovered after a failure"], [refusals, "refused by role"], [V.integrations.length, "integrations, all mocked here"], [V.verify.ok ? "intact" : "broken", "audit chain"]]
      .map((k, i) => `<div class="card kpi"><b${i === 4 ? ` class="${V.verify.ok ? "okt" : "badt"}"` : ""}>${esc(k[0])}</b><span>${esc(k[1])}</span></div>`).join("") + `</div>`;
    h += `<div class="two"><div class="card pad"><h2>Jobs</h2><table class="tbl"><thead><tr><th>Kind</th><th class="r">Done</th><th class="r">Retried</th></tr></thead><tbody>` + V.kinds.map(k => `<tr><td class="mono">${esc(k.kind)}</td><td class="r">${k.done}</td><td class="r">${k.retried || "·"}</td></tr>`).join("") + `</tbody></table>` +
      `<h2 style="margin-top:16px">Failures</h2>` + V.notable.map(j => `<div class="jr"><span class="mono">#${j.id} ${esc(j.kind)} ${esc(j.what)}</span> <span class="tag">done on attempt ${j.attempts}</span><div class="small soft">${esc(j.at)}: ${esc(j.error)}. Retried after 5 minutes with the same branch name, so no second pull request was opened.</div></div>`).join("") +
      `<h2 style="margin-top:16px">Settings</h2><table class="tbl"><tbody>` + Object.keys(V.settings).map(k => `<tr><td class="mono">${k}</td><td class="mono">${esc(typeof V.settings[k] === "object" ? Object.entries(V.settings[k]).map(e => e[0] + " " + e[1] + "d").join(", ") : V.settings[k])}</td></tr>`).join("") + `</tbody></table></div>`;
    h += `<div><div class="card pad"><h2>Who may do what</h2><table class="tbl mx"><thead><tr><th>Permission</th>` + R.roles.map(r => `<th class="c">${esc(r)}</th>`).join("") + `</tr></thead><tbody>` + Object.keys(R.actions).map(p => `<tr><td class="mono">${esc(p)}</td>` + R.actions[p].map(x => `<td class="c">${x ? '<span class="okt">●</span>' : '<span class="soft">·</span>'}</td>`).join("") + `</tr>`).join("") + `</tbody></table><p class="small soft">On top of the roles, each fix names its approvals: the accessibility lead on every fix, the brand owner as well on anything that changes the look.</p></div>` +
      `<div class="card pad" style="margin-top:16px"><h2>Integrations</h2><table class="tbl"><tbody>` + V.integrations.map(a => `<tr><td><b>${esc(a.name)}</b></td><td><span class="tag">${a.mode}</span></td><td class="r mono">${a.calls}</td><td class="small soft mono">${esc(a.env.join(" "))}</td></tr>`).join("") + `</tbody></table></div></div></div>`;
    h += `<div class="card pad" style="margin-top:16px"><h2>Audit log, newest first</h2><div class="audit">` + V.audit.slice(0, 16).map(e => {
      const d = e.detail || {}, extra = d.why || d.editor || d.error || (d.to !== undefined ? (typeof d.to === "string" ? d.to : JSON.stringify(d.to)) : "") || (d.pr ? "PR #" + d.pr : "") || (d.run ? "by " + d.run : "") || (d.due ? "due " + d.due : "");
      return `<div class="arow"><span class="mono soft">${esc(e.at)}</span><span class="act${e.action === "refused" ? " badt" : ""}">${esc(e.action)}</span><span>${esc(U[e.actor] ? U[e.actor].name : e.actor)}${e.target ? ` <span class="soft">${esc(e.target)}</span>` : ""}${extra ? `<div class="small soft">${esc(String(extra).slice(0, 110))}</div>` : ""}</span><span class="mono soft">${esc(e.hash)}</span></div>`;
    }).join("") + `</div></div>`;
    h += `<div class="card pad" style="margin-top:16px"><h2>Structured logs</h2><pre class="logs">${V.logs.slice(-14).map(l => esc(JSON.stringify(l))).join("\n")}</pre></div>`;
    $("#view").innerHTML = h;
  }

  function render() {
    const r = route();
    renderChrome(r);
    if (r.v !== "lens") frameWin = null;
    ({ journey: viewJourney, lens: viewLens, barriers: viewBarriers, queue: viewQueue, report: viewReport, evals: viewEvals, monitor: viewMonitor, admin: viewAdmin })[r.v](r);
    const key = location.hash.split("/")[0];
    if (key !== last) { $("#view").focus({ preventScroll: true }); window.scrollTo(0, 0); last = key; }
  }
  window.addEventListener("hashchange", render);

  let tabAt = -1;
  document.addEventListener("click", e => {
    const t = e.target.closest("button,[data-node]");
    if (!t) return;
    if (t.dataset.who) { S.who = t.dataset.who; save(); render(); toast("Viewing as " + D.team[S.who].name + "."); return; }
    if (t.id === "reset") { S = fresh(); save(); render(); toast("Demo reset to the audit."); return; }
    if (t.dataset.mode) { const r = route(); location.hash = lensHash(r.path, t.dataset.mode); return; }
    if (t.dataset.fw) { filt.who = t.dataset.fw; render(); return; }
    if (t.dataset.fs) { filt.scope = t.dataset.fs; render(); return; }
    if (t.dataset.id) { location.hash = "#queue/" + t.dataset.id; return; }
    const id = route().id || ($(".qitem.on") && $(".qitem.on").dataset.id);
    if (t.dataset.colour) { act(() => Board.colour(id, t.dataset.colour)); return; }
    const d = t.dataset.do;
    if (d === "approve") act(() => Board.approve(id));
    else if (d === "ship") act(() => Board.ship(id));
    else if (d === "reject") act(() => Board.reject(id, $("#why").value));
    else if (d === "reopen") act(() => Board.reopen(id));
    else if (d === "usehex") act(() => Board.colour(id, $("#hex").value.trim()));
    else if (d === "stready") act(() => Board.ready());
    else if (d === "sign") act(() => Board.sign());
    else if (t.id === "speak") speak();
    else if (t.id === "hush") { if (window.speechSynthesis) speechSynthesis.cancel(); }
    else if (t.id === "tabstep") {
      const items = $$(".tabs-list li"); if (!items.length) return;
      tabAt = (tabAt + 1) % items.length; const li = items[tabAt];
      pickNode(+li.dataset.node);
      $("#tabsay").textContent = "Stop " + (tabAt + 1) + ": " + li.dataset.say + (li.dataset.why ? " — " + li.dataset.why : " — fine");
    } else if (t.dataset.node) {
      pickNode(+t.dataset.node);
    }
  });
  document.addEventListener("mouseover", e => { const t = e.target.closest && e.target.closest("[data-node]"); if (t) hot(+t.dataset.node); });
  document.addEventListener("change", e => {
    if (e.target.id === "assignee" && e.target.value) act(() => Board.assign(route().id || $(".qitem.on").dataset.id, e.target.value));
  });
  document.addEventListener("input", e => {
    if (e.target.id !== "hex") return;
    const v = e.target.value.trim(), f = fixById[route().id || $(".qitem.on").dataset.id];
    if (!/^#[0-9a-fA-F]{6}$/.test(v)) { $("#hexsay").textContent = "use #rrggbb"; return; }
    const w = Math.min.apply(null, f.swatch.bgs.map(b => contrast(v, b)));
    $("#hexsay").innerHTML = `<span class="sw" style="display:inline-flex"><i style="background:${f.swatch.bgs[0]};color:${v}">Aa</i></span> ${w.toFixed(2)}:1 ${w >= f.swatch.need ? '<span class="ok">passes</span>' : '<span class="no">too low</span>'}`;
  });
  document.addEventListener("keydown", e => {
    if (route().v !== "queue" || /INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName)) return;
    const items = $$(".qitem"), i = items.findIndex(x => x.classList.contains("on"));
    if (e.key === "j" || e.key === "k") { const n = items[Math.max(0, Math.min(items.length - 1, i + (e.key === "j" ? 1 : -1)))]; if (n) location.hash = "#queue/" + n.dataset.id; }
    if (e.key === "a" && items[i]) act(() => Board.approve(items[i].dataset.id));
  });
  function speak() {
    if (!window.speechSynthesis) { toast("This browser can't speak; read the list instead."); return; }
    speechSynthesis.cancel();
    $$(".sr li").forEach(li => {
      const u = new SpeechSynthesisUtterance(li.children[1].textContent);
      u.rate = 1.15; u.onstart = () => pickNode(+li.dataset.node);
      speechSynthesis.speak(u);
    });
  }
  render();
})();
