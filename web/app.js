/* The demo's screens. Every number on them comes from web/board.js, which audits the site again after
   each change; this file only draws and passes on what people do. */
(function () {
  "use strict";
  const B = window.Board, D = B.D, T = B.T, KEY = "curbcut-demo-3", REPO = "https://github.com/sibrahimpa1/accessibility-audit-agent";
  const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const PEOPLE = T.people, GROUPS = Object.keys(PEOPLE), IMPACT = { critical: "Blocks", serious: "Hard", moderate: "Friction", minor: "Friction" };
  const WORD = { blocked: "Blocked", hard: "Hard", friction: "Friction", ok: "Clear" }, CLS = { critical: "blocked", serious: "hard", moderate: "friction", minor: "friction" };
  const LENS = { barriers: "Barriers", sr: "Screen reader", keyboard: "Keyboard", lowvision: "Low vision" }, LENS_FOR = { "screen-reader": "sr", keyboard: "keyboard", "low-vision": "lowvision" };
  const NAV = [["journey", "Journey", "route"], ["pages", "Pages", "app-window"], ["fixes", "Fixes", "wrench"], ["visitors", "Visitors", "message-square"], ["gate", "Gate", "git-pull-request"], ["report", "Report", "clipboard-check"]];
  const PICTURE = { "screen-reader": "audio-lines", keyboard: "keyboard", "low-vision": "glasses", motor: "hand", deaf: "captions", cognitive: "brain" }, LENSICON = { barriers: "scan-search", sr: "audio-lines", keyboard: "keyboard", lowvision: "glasses" };
  const SETTINGS = { evals: "Evals", jobs: "Jobs", roles: "Roles", integrations: "Integrations", audit: "Audit log", logs: "Logs" };
  const REPORT = { conformance: "Conformance", tests: "Tests", exceptions: "Exceptions", statement: "Statement", history: "History" };
  const SEE = { mild: "Blurred", faded: "Faded", zoom: "Zoomed 200%" };

  const OWN = B.core.OWN, OWNKEY = "curbcut-own-page"; // a page someone pasted: kept in this tab only
  let stored = null; try { stored = localStorage.getItem(KEY); } catch (e) { /* storage is off */ }
  let S = (stored && B.load(stored)) || B.fresh();
  const undo = [], ui = { when: "now", fixes: "open", group: "", criteria: "all", see: "mild", pick: {}, exc: null, open: null, edit: null, errors: [], draft: {}, log: "", voices: "open", note: "", own: null, paste: null };
  try { const x = JSON.parse(sessionStorage.getItem(OWNKEY)); if (x && typeof x.html === "string" && typeof x.css === "string") ui.own = { html: x.html, css: x.css }; } catch (e) { /* nothing kept */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) { /* storage is off */ } };
  const role = () => B.role(S), plural = (n, w) => `${n} ${w}${n === 1 ? "" : /[xsh]$/.test(w) ? "es" : "s"}`, name = id => (D.team[id] || {}).name || id;
  const day = iso => { const [y, m, d] = iso.split("-"); return `${+d} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m - 1]}${y === D.today.slice(0, 4) ? "" : " " + y}`; };
  const title = p => p === "/" ? "Home" : p.slice(1).split("/").map(x => x[0].toUpperCase() + x.slice(1).replace(/-/g, " ")).join(" / ");
  const WHO = { "screen-reader": "Screen reader users", keyboard: "Keyboard users", "low-vision": "People with low vision", motor: "People with limited dexterity", deaf: "Deaf and hard of hearing people", cognitive: "People with cognitive disabilities" };
  const mid = s => /^(Deaf|Screen|Keyboard|People)/.test(s) ? s[0].toLowerCase() + s.slice(1) : s;

  // ---- routes: old links keep working ---------------------------------------------------------------
  function route() {
    let h = location.hash.replace(/^#/, ""); try { h = decodeURIComponent(h); } catch (e) { h = ""; }
    const parts = h.split("/"), [v, a] = parts;
    const lens = v === "lens" || v === "pages";
    if (lens) {
      const mode = a === "after" || LENS[a] ? a : "barriers", path = "/" + parts.slice(2).join("/");
      return { v: "pages", mode: mode === "after" ? "barriers" : mode, after: mode === "after", own: path === OWN, path: path === OWN || Object.prototype.hasOwnProperty.call(D.web.pages, path) ? path : "/" };
    }
    if (v === "fixes" || v === "queue" || v === "barriers") return { v: "fixes", id: B.fixById[a] ? a : null };
    if (v === "gate") return { v, id: B.pullBy[a] ? +a : D.pulls[0].number, picked: !!B.pullBy[a] };
    if (v === "visitors") return { v, id: B.voice(S, a) ? a : null };
    if (v === "report") return { v, tab: REPORT[a] ? a : "conformance", sc: a === "tests" && T.guide[parts[2]] ? parts[2] : null };
    if (v === "history" || v === "monitor") return { v: "report", tab: "history" };
    if (v === "evals") return { v: "settings", tab: "evals" };
    if (v === "settings" || v === "admin") return { v: "settings", tab: SETTINGS[a] ? a : v === "admin" ? "jobs" : "evals" };
    return { v: "journey" };
  }
  const lensHash = (mode, path) => `#lens/${mode}${path}`;

  // ---- doing things -------------------------------------------------------------------------------
  function toast(msg, canUndo) {
    const t = $("#toast"); t.innerHTML = msg ? `<span>${esc(msg)}</span>${canUndo ? '<button data-act="undo">Undo</button>' : ""}` : "";
    t.classList.toggle("show", !!msg); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), canUndo ? 9000 : 6000);
  }
  function run(what, ...args) {
    try { const [next, msg] = B.act(S, what, ...args); undo.push(JSON.stringify(S)); if (undo.length > 30) undo.shift(); S = next; save(); draw(); if (msg) toast(msg, true); return true; }
    catch (e) { ui.errors = e.list || []; if (e.list) draw(); toast(e.message); return false; }
  }
  function download(file, type, text) { const a = document.createElement("a"), url = URL.createObjectURL(new Blob([text], { type })); a.href = url; a.download = file; a.click(); setTimeout(() => URL.revokeObjectURL(url), 5000); }

  // ---- small parts --------------------------------------------------------------------------------
  const ico = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICONS[n]}</svg>`;
  const MARK = { blocked: "octagon-x", hard: "triangle-alert", friction: "circle-dot", ok: "circle-check" };
  const badge = (tone, text, icon) => `<span class="badge ${tone}">${icon ? ico(icon) : ""}${text}</span>`;
  const mark = (s, text) => badge(s, text || WORD[s], MARK[s]), impact = i => mark(CLS[i], IMPACT[i]);
  const tile = (icon, tone) => `<span class="tile-i ${tone || ""}">${ico(icon)}</span>`;
  const btn = (act, label, attrs, main, icon) => `<button class="btn ${main === true ? "primary" : main || ""}" data-act="${act}" ${attrs || ""}>${icon ? ico(icon) : ""}${label}</button>`;
  const seg = (act, items, on, label, icons) => `<div class="seg" role="group" aria-label="${label}">${Object.keys(items).map(k => `<button data-act="${act}" data-v="${k}" aria-pressed="${k === on}">${icons ? ico(icons[k]) : ""}${items[k]}</button>`).join("")}</div>`;
  const tabs = (base, items, on, label) => `<nav class="seg" aria-label="${label}">${Object.keys(items).map(k => `<a href="#${base}/${k}" ${k === on ? 'aria-current="page"' : ""}>${items[k]}</a>`).join("")}</nav>`;
  const head = (h, sub, right) => `<div class="head"><div><h1>${h}</h1>${sub ? `<p>${sub}</p>` : ""}</div>${right || ""}</div>`;
  const chip = (icon, label) => `<h2 class="chip"><span class="ico">${ico(icon)}</span>${label}</h2>`;
  const kpi = (label, value, note, tone, dot) => `<div class="card kpi"><div class="label"><span class="dot" style="--c:${dot || "var(--a2)"}"></span>${label}</div><div class="row"><div class="value">${value}</div>${note ? badge(tone || "", note) : ""}</div></div>`;
  const empty = (icon, text) => `<div class="empty">${tile(icon, "accent")}<p>${text}</p></div>`;
  const folk = list => `<div class="badges">${list.map(g => badge("", esc(PEOPLE[g]), PICTURE[g])).join("")}</div>`;
  const pages = ps => ps.length === B.PATHS.length ? "Every page" : ps.map(title).join(", ");
  /* One line of source, with what changed marked. */
  function diff(a, b) {
    const side = (from, to, tag) => { const t = B.cut(from); let out = "", at = 0; B.hunks(t, B.cut(to)).forEach(h => { const gone = t.slice(h[0], h[1]).join(""); out += esc(t.slice(at, h[0]).join("")) + (gone ? `<${tag}>${esc(gone)}</${tag}>` : ""); at = h[1]; }); return out + esc(t.slice(at).join("")); };
    return `<pre class="diff"><code><span class="sr">Before: </span>${side(a, b, "del")}</code><code><span class="sr">After: </span>${side(b, a, "ins")}</code></pre>`;
  }
  const file = f => `<div class="file">${ico("file-code-2")}${esc(f)}</div>`;
  /* A smooth area over [x, y] points, with the value under the pointer. */
  function chart(o) {
    const { points, w, h, max, color, id, ticks, marks, label } = o, top = 14, X = x => (x - points[0].x) / (points[points.length - 1].x - points[0].x) * w, Y = y => top + (1 - y / max) * (h - top);
    const line = points.map((p, i) => { if (!i) return `M${X(p.x).toFixed(1)} ${Y(p.y).toFixed(1)}`; if (o.step) return `H${X(p.x).toFixed(1)}V${Y(p.y).toFixed(1)}`; const q = points[i - 1], m = (X(q.x) + X(p.x)) / 2; return `C${m.toFixed(1)} ${Y(q.y).toFixed(1)} ${m.toFixed(1)} ${Y(p.y).toFixed(1)} ${X(p.x).toFixed(1)} ${Y(p.y).toFixed(1)}`; }).join("");
    const data = points.map(p => [+(X(p.x) / w).toFixed(4), +(Y(p.y) / (h + (ticks ? 24 : 4))).toFixed(4), p.tip, p.sub || ""]);
    return `<div class="chart ${o.grid ? "scaled" : ""}" data-chart="${esc(JSON.stringify(data))}"><svg viewBox="0 0 ${w} ${h + (ticks ? 24 : 4)}" role="img" aria-label="${esc(label)}"><defs><linearGradient id="${id}" x1="0" x2="0" y1="0" y2="1"><stop stop-color="${color}" stop-opacity=".42"/><stop offset="1" stop-color="${color}" stop-opacity=".02"/></linearGradient></defs>
      ${(o.grid || []).map(y => `<path d="M0 ${Y(y)}H${w}" stroke="currentColor" stroke-opacity=".13"/><text x="-10" y="${Y(y) + 4}" text-anchor="end">${y}</text>`).join("")}<path d="${line}V${h}H0Z" fill="url(#${id})"/><path d="${line}" fill="none" stroke="${color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
      ${(marks || []).map(m => `<circle cx="${X(m.x)}" cy="${Y(m.y)}" r="${m.r || 5}" fill="${m.fill || "#fff"}" stroke="${m.stroke || color}" stroke-width="3"/>`).join("")}${(ticks || []).map(t => `<text x="${X(t.x)}" y="${h + 20}" text-anchor="${t.x === points[0].x ? "start" : t.x === points[points.length - 1].x ? "end" : "middle"}">${esc(t.t)}</text>`).join("")}</svg></div>`;
  }

  // ---- frames -------------------------------------------------------------------------------------
  const FRAME = "#cc-layer{position:absolute;inset:0 auto auto 0;pointer-events:none;z-index:2147483000}#cc-layer svg{position:absolute;left:0;top:0;fill:none;stroke:#a16207;stroke-width:2.5;stroke-dasharray:1 7;stroke-linecap:round}" +
    ".cc-m{position:absolute;border:2px solid currentColor;border-radius:8px;box-shadow:0 0 0 1px #fff}.cc-m.hot{box-shadow:0 0 0 5px #facc15;background:rgb(250 204 21/.16)}.cc-m.blocked,.cc-b.blocked{color:#be123c}.cc-m.hard,.cc-b.hard{color:#b93c0b}.cc-m.friction,.cc-b.friction{color:#475569}.cc-m.stop{color:#475569;opacity:.5}" +
    ".cc-b{position:absolute;transform:translate(-50%,-50%);pointer-events:auto;min-width:28px;height:28px;padding:0 7px;border:2px solid #fff;border-radius:99px;background:currentColor;box-shadow:0 6px 14px -4px rgb(20 20 26/.55);font:700 13px/1 system-ui;white-space:nowrap;cursor:pointer}.cc-b::first-line{color:#fff}.cc-b.stop{color:#334155}.cc-b:hover{transform:translate(-50%,-50%) scale(1.12)}";
  function doc(web, path, live) {
    let h = B.core.numbered(web.pages[path]).replace(/<link [^>]*href="\/site\.css"[^>]*>/, "").replace(/src="(\/[^"]+)"/g, (m, p) => D.img[p] ? `src="${D.img[p]}"` : "").replace(/<meta [^>]*name="viewport"[^>]*>/, "");
    h = h.replace("</head>", () => `<style>${D.present}\n${web.css}${live ? FRAME : ""}</style></head>`);
    return live ? h.replace("</body>", () => `<script>${D.frame}</` + "script></body>") : h;
  }
  const thumb = (web, path) => `<span class="thumb"><iframe tabindex="-1" aria-hidden="true" title="" sandbox="" srcdoc="${esc(doc(web, path))}"></iframe></span>`;

  // ---- journey ------------------------------------------------------------------------------------
  const ends = (journey, g) => journey.find(s => s.people[g].status === "blocked");
  const stopped = v => GROUPS.filter(g => ends(v.journey, g)).length;
  const seen = p => ui.when === "audit" ? B.base() : ui.when === "release" ? B.planned(S, p.order) : B.view(S);
  function journeyView() {
    const p = B.plan(S), v = seen(p), done = v.journey, after = B.planned(S, p.order);
    const row = g => {
      const end = ends(done, g); let past = false;
      return `<tr><th scope="row"><span>${tile(PICTURE[g])}${esc(PEOPLE[g])}</span></th>` + done.map(s => {
        const st = s.people[g].status, cls = `${past ? "past" : ""} ${st === "blocked" && !past ? "stop" : ""}`; if (st === "blocked") past = true;
        return `<td class="${cls}"><button class="cell ${st}" data-act="cell" data-g="${g}" data-p="${esc(s.path)}" aria-label="${esc(PEOPLE[g])}, ${esc(s.label)}: ${WORD[st]}">${ico(MARK[st])}<span>${WORD[st]}</span></button></td>`;
      }).join("") + `<td class="end">${end ? badge("bad", "Stopped") : badge("good", "Through")}</td></tr>`;
    };
    const blocks = v.causes.filter(c => c.impact === "critical").length, my = D.fixes.filter(f => B.mine(S, f)), dueOn = my.map(f => B.view(S).causes.find(c => (B.fixFor(S, B.core.causeKey(c)) || {}).id === f.id)).filter(Boolean).map(c => B.due(S, c)).sort()[0];
    const gain = after.score - v.score;
    return head("Booking journey", `${esc(T.brand)}, ${plural(B.PATHS.length, "page")}`, seg("when", { audit: "4 Dec audit", now: "Now", release: "After release" }, ui.when, "Which version of the site") + `<a class="btn" href="${lensHash("barriers", OWN)}">${ico("upload")}Check your page</a>`) +
      `<div class="grid g4" data-part="kpis">${kpi("Groups who can book", `${GROUPS.length - stopped(v)}<small>of ${GROUPS.length}</small>`, stopped(v) ? `${stopped(v)} stopped` : "Everyone", stopped(v) ? "bad" : "good", "var(--good)")}${kpi("Score", v.score, gain > 0 ? `+${gain} after release` : "", "good")}${kpi("Open barriers", v.causes.length + (ui.when === "now" ? B.extra(S).length : 0), blocks ? `${blocks} ${blocks === 1 ? "blocks" : "block"} people` : "", "bad", "var(--bad)")}${kpi("Waiting for you", my.length, dueOn ? `Due ${day(dueOn)}` : "", "warn", "var(--hard)")}</div>
      <div class="grid side even"><section class="card route" aria-label="Journey by people"><table><thead><tr><td></td>${done.map(s => `<th scope="col"><a href="${lensHash("barriers", s.path)}">${thumb(v.web, s.path)}<span>${esc(s.label)}</span></a></th>`).join("")}<td></td></tr></thead><tbody data-part="rows">${GROUPS.map(row).join("")}</tbody></table></section>
      <div class="stack two">${hero(p, after)}${needs()}</div></div>
      <div data-part="stages">${stages(p)}</div>`;
  }
  const openFixes = () => D.fixes.filter(f => !["shipped", "rejected", "cleared"].includes(B.status(S, f)));
  function hero(p, after) {
    if (!openFixes().length) return `<section class="card hero">${badge("", "Next release", "circle-check")}<div class="big">Every fix is shipped</div><p>Score ${B.view(S).score}</p><div class="acts"><a class="btn" href="#report">Open the report</a></div></section>`;
    const c = B.curve(S), at = c[Math.min(40, Math.round(S.plan.hours))], can = p.order.filter(id => B.mine(S, B.fixById[id]) && B.status(S, B.fixById[id]) !== "unassigned"), what = role() === "dev" ? ["ship", "Ship"] : ["approve", "Approve"];
    return `<section class="card hero" aria-labelledby="plan-h"><h2 id="plan-h" class="badge">${ico("calendar-days")}Next release</h2><div data-part="big"><div class="big">${GROUPS.length - stopped(after)} of ${GROUPS.length} groups</div><p>can book, score ${after.score}</p></div>
      <div data-part="curve">${chart({ id: "g-curve", w: 340, h: 92, max: 100, color: "#fff", points: c.map(x => ({ x: x.h, y: x.score, tip: `Score ${x.score}, ${x.through} of ${GROUPS.length} groups`, sub: `${x.h} h` })), marks: [{ x: at.h, y: at.score, r: 6, fill: "#a16207", stroke: "#fff" }], label: `Score by hours spent: ${c[0].score} now, ${at.score} with ${at.h} hours, ${c[40].score} with 40` })}</div>
      <div class="hours"><label class="sr" for="hrs">Hours for the release</label><input type="range" id="hrs" min="0" max="40" step="0.5" value="${S.plan.hours}" style="--at:${S.plan.hours / 40 * 100}%"><output for="hrs" data-part="out">${S.plan.hours} h</output></div>
      <div data-part="go">${p.next ? `<p class="next">${p.next.hours} h more lets ${esc(mid(WHO[p.next.group]))} through.</p>` : ""}${can.length ? `<div class="acts">${btn("many", `${what[1]} ${plural(can.length, "fix")}`, `data-what="${what[0]}" data-ids="${can.join(",")}"`, false, "check")}</div>` : ""}</div></section>`;
  }
  /* What waits for the person who is signed in, one line each. */
  function needs() {
    const r = role(), list = [], my = D.fixes.filter(f => B.mine(S, f)), tick = my.filter(f => f.ticket), rest = my.filter(f => !f.ticket), st = B.statement(S);
    const pr = D.pulls.filter(p => !S.pulls[p.number].merged).map(p => B.gate(S, p.number).verdict), n = k => pr.filter(x => x === k).length;
    if (rest.length) list.push(["wrench", "", plural(rest.length, "fix"), r === "dev" ? "Ready to ship" : "To approve", "#fixes", "mine"]);
    tick.forEach(f => list.push(["captions", "", esc(f.title), r === "dev" ? "Ready to ship" : "Nobody is assigned", "#fixes/" + f.id]));
    if (r !== "client" && n("fail")) list.push(["git-pull-request", "blocked", plural(n("fail"), "pull request"), "Blocked by the gate", "#gate"]);
    if (r === "dev" && n("pass")) list.push(["git-merge", "ok", plural(n("pass"), "pull request"), "Ready to merge", "#gate"]);
    const wait = S.voices.filter(x => voiceMine(x)).length, old = Object.values(B.tested(S)).filter(m => m.stale).length;
    if (wait) list.push(["message-square", "", plural(wait, "visitor"), "Waiting for an answer", "#visitors"]);
    if (r === "a11y" && old) list.push(["list-checks", "hard", plural(old, "manual test"), "Out of date", "#report/tests"]);
    if (r === "client") S.exceptions.filter(e => B.core.state(e, D.today) === "proposed").forEach(e => list.push(["flag", "", "Exception to decide", esc(e.title), "#report/exceptions"]));
    if (r === "a11y" && ["changed", "stale"].includes(st)) list.push(["file-text", "hard", "Accessibility statement", "The site changed under it", "#report/statement"]);
    if (r === "client" && st === "ready") list.push(["pen-line", "", "Accessibility statement", "Ready to sign", "#report/statement"]);
    return `<section class="card flush"><div class="card-head">${chip("list-checks", "Needs you")}</div>${list.length ? `<div class="list">${list.map(([i, tone, a, b, href, filter]) => `<a href="${href}" ${filter ? `data-act="open-mine"` : ""}>${tile(i, tone || "accent")}<span class="grow"><b>${a}</b><small>${b}</small></span>${ico("arrow-right")}</a>`).join("")}</div>` : empty("circle-check", "Nothing is waiting for you.")}</section>`;
  }
  /* The release in order: each card ends where another group gets through. */
  function stages(p) {
    if (!openFixes().length) return "";
    const out = [], marks = p.marks.slice(); let cur = { fixes: [], who: [] }, h = 0;
    const flush = n => { while (marks.length && marks[0].after <= n) { const m = marks.shift(); if (m.at) cur.who.push(m); } if (cur.who.length) { out.push(Object.assign(cur, { at: h })); cur = { fixes: [], who: [] }; } };
    flush(0); p.order.forEach((id, i) => { h += S.fx[id].hours; cur.fixes.push(id); flush(i + 1); }); if (cur.fixes.length) out.push(Object.assign(cur, { at: h }));
    const must = `<fieldset class="must end"><legend>Must get through</legend>${GROUPS.map(g => `<label class="tag"><input type="checkbox" data-must="${g}" id="must-${g}" ${S.plan.must.includes(g) ? "checked" : ""}>${ico(PICTURE[g])}${esc(PEOPLE[g])}</label>`).join("")}</fieldset>`;
    return `<section class="card" aria-label="Release in order"><div class="card-head">${chip("flag", "Release in order")}${must}</div>${out.length ? `<ol class="stages">${out.map(s => `<li class="stage"><div class="at"><span>${s.at} h</span>${s.who.length ? badge("good", s.who.some(m => m.level !== 2) ? "Through" : "Easy", "circle-check") : badge("", "Also fits")}</div>${s.who.map(m => `<div class="who-in">${tile(PICTURE[m.group], "accent")}${esc(PEOPLE[m.group])}</div>`).join("")}<ul>${s.fixes.map(id => { const f = B.fixById[id]; return `<li><a href="#fixes/${id}">${esc(f.title)}</a><span class="num muted">${S.fx[id].hours} h</span><small>${esc(STATUS(f))}</small></li>`; }).join("")}</ul></li>`).join("")}</ol>` : empty("clock", "Nothing fits in these hours.")}</section>`;
  }
  /* Moving the slider redraws around it: a replaced slider would drop the drag, a replaced thumbnail would flash. */
  function replan() {
    const t = document.createElement("template"), a = document.activeElement, id = a && a.id; t.innerHTML = journeyView();
    $$("[data-part]").forEach(el => { const next = $(`[data-part="${el.dataset.part}"]`, t.content); if (next && next.innerHTML !== el.innerHTML) el.innerHTML = next.innerHTML; });
    $("#hrs").style.setProperty("--at", S.plan.hours / 40 * 100 + "%");
    const next = $$(".thumb iframe", t.content); $$(".thumb iframe").forEach((f, i) => { const d = next[i].getAttribute("srcdoc"); if (f.getAttribute("srcdoc") !== d) f.srcdoc = d; });
    if (id && document.activeElement !== $("#" + id)) $("#" + id).focus({ preventScroll: true });
  }
  function STATUS(f, st) {
    st = st || B.status(S, f);
    if (st === "waiting") return "Needs " + B.lacks(S, f).map(r => ({ a11y: "lead", brand: "brand" }[r])).join(" and ");
    return { ready: "Ready to ship", shipped: `Merged #${S.fx[f.id].pr}`, rejected: "Rejected", cleared: "No longer needed", unassigned: "Not assigned", assigned: S.fx[f.id].assignee }[st];
  }
  const TONE = { waiting: "warn", ready: "accent", shipped: "good", rejected: "", cleared: "good", unassigned: "warn", assigned: "accent" };
  const state = f => { const st = B.status(S, f); return badge(TONE[st], esc(STATUS(f, st))); };
  function openCell(g, path) {
    const v = seen(B.plan(S)), hits = v.causes.filter(c => c.people.includes(g) && c.pages.includes(path));
    sheet(T.journey.find(j => j[0] === path)[1], hits.length ? `<ul class="items">${hits.map(c => { const f = B.fixFor(S, B.core.causeKey(c)); return `<li>${impact(c.impact)}<span class="grow"><b>${esc(c.title)}</b><small>${esc(c.evidence[0])}</small></span>${f ? `<a class="btn sm" href="#fixes/${f.id}">Fix</a>` : ""}</li>`; }).join("")}</ul>` : empty("circle-check", "No barriers found here."),
      `<a class="btn primary" href="${lensHash(LENS_FOR[g] || "barriers", path)}">${ico("eye")}Open the page</a>`, esc(WHO[g]));
  }
  function sheet(h, body, foot, sub) {
    let d = $("#sheet"); if (!d) { d = document.createElement("dialog"); d.id = "sheet"; document.body.appendChild(d); d.addEventListener("click", e => { if (e.target === d || e.target.closest("a")) d.close(); }); }
    d.setAttribute("aria-labelledby", "sheet-h"); d.innerHTML = `<div class="dlg"><div class="top"><div><h2 id="sheet-h">${esc(h)}</h2>${sub ? `<p class="muted">${sub}</p>` : ""}</div>${btn("close", "", 'aria-label="Close"', "sm", "x")}</div>${body}${foot ? `<div class="acts">${foot}</div>` : ""}</div>`; d.showModal();
  }

  // ---- pages --------------------------------------------------------------------------------------
  const groupsOn = (v, path) => {
    const groups = []; v.findings.filter(f => f.path === path).forEach(f => { const k = f.rule + "|" + f.sig; let g = groups.find(x => x.k === k); if (!g) groups.push(g = { k, f, nodes: [] }); g.nodes.push(f.node); });
    return groups.sort((a, b) => a.nodes[0] - b.nodes[0]);
  };
  /* The fix beside its pin: what changes, and the button for whoever is signed in. */
  function fixCard(f) {
    const st = B.status(S, f), rl = role(), ops = f.ticket ? [] : B.fixOps(S, f), id = `data-id="${f.id}"`, acts = [];
    if (!f.ticket && f.approvals.includes(rl) && !S.fx[f.id].ok[rl] && st === "waiting") acts.push(btn("approve", "Approve", id, true, "check"));
    if (rl === "dev" && ["ready", "assigned"].includes(st)) acts.push(btn("ship", f.ticket ? "Add captions file" : "Ship", id, true, "git-merge"));
    acts.push(`<a class="btn" href="#fixes/${f.id}">Open fix</a>`);
    return `<div class="fix"><div class="top"><b>${esc(titleOf(f))}</b></div><div class="badges">${state(f)}${badge("", `${S.fx[f.id].hours} h`, "clock")}</div>${ops.slice(0, 1).map(o => `<div class="change">${diff(o[o.length - 2], o[o.length - 1])}</div>`).join("")}<div class="acts">${acts.join("")}</div></div>`;
  }
  /* The pasted page, audited once, and its fixed copy, made when it is first asked for. */
  function mine(after) {
    const o = ui.own, look = web => { const [findings, roots] = B.core.runSite(web); return { web, findings, roots, score: B.core.score(findings), people: B.core.groupsOf(findings) }; };
    if (!o.now) o.now = look(B.core.ownPage(o.html, o.css));
    if (!o.fixed) { o.fixed = B.core.fixedCopy(o.now.web); o.after = look({ pages: { [OWN]: o.fixed.html }, css: o.fixed.css }); }
    return after ? o.after : o.now;
  }
  const viewOf = r => r.own ? mine(r.after) : r.after ? B.allFixed(S) : B.view(S);
  function offerCard(g) {
    const o = ui.own.offers = ui.own.offers || {}; if (!(g.k in o)) o[g.k] = B.core.offer(g.f, ui.own.now.web, ui.own.now.findings);
    const x = o[g.k]; return x ? `<div class="fix"><div class="top"><b>${esc(x.text)}</b></div><div class="change">${diff(x.before, x.after)}</div></div>` : `<div class="badges">${badge("warn", "Needs a person", "user-check")}</div>`;
  }
  function ownForm() {
    const d = ui.paste || ui.own || { html: "", css: "" };
    return `${head("Check your page", "It stays in this browser.", ui.own ? btn("own-back", "Back to the results", "", "", "arrow-left") : "")}<nav class="strip" aria-label="Pages">${stripLinks({ mode: "barriers", path: OWN, own: true })}</nav>
      <form class="card own" data-form="own" id="own"><label class="field"><span>HTML</span><textarea class="src" id="own-html" rows="14" spellcheck="false" autocapitalize="off" placeholder="&lt;!doctype html&gt;">${esc(d.html)}</textarea></label>
      <label class="field"><span>Stylesheet</span><textarea class="src" id="own-css" rows="14" spellcheck="false" autocapitalize="off" placeholder="body { }">${esc(d.css)}</textarea></label>
      <div class="acts full">${`<button class="btn primary" type="submit">${ico("scan-search")}Check</button>`}<label class="btn file-pick">${ico("upload")}Choose files<input type="file" id="own-files" accept=".html,.htm,.css,text/html,text/css" multiple></label>${btn("own-example", "Use an example", "", "", "file-code-2")}</div></form>`;
  }
  /* Who the pasted page works for, before and after the proved fixes. */
  function ownBar(r) {
    const v = viewOf(r), f = ui.own.fixed;
    return `<div class="own-score"><b>${v.score}</b><span>${r.after ? `was ${ui.own.now.score}` : f.changes.length ? `${f.score} when fixed` : "Score"}</span></div><ul class="own-who">${GROUPS.map(g => `<li>${tile(PICTURE[g], v.people[g])}<span>${esc(PEOPLE[g])}<small>${WORD[v.people[g]]}</small></span></li>`).join("")}</ul>
      <div class="acts">${f.changes.length ? btn("own-save", `Download with ${plural(f.changes.length, "fix")}`, "", true, "download") : ""}${btn("own-edit", "Change", "", "", "pen-line")}</div>`;
  }
  function pageParts(r) {
    const v = viewOf(r), fs = v.findings.filter(f => f.path === r.path), root = v.roots[r.path], groups = groupsOn(v, r.path);
    let marks = [], side = "", path = false, hotNode = null;
    const rows = list => {
      if (!list.length) return empty("circle-check", "No barriers found.");
      const want = ui.pick[r.path], on = want === "" ? null : (list.find(g => g.k === want) || list[0]); if (on) hotNode = on.nodes[0];
      return `<ol>${list.map(g => { const fx = r.own ? null : B.fixFor(S, g.k), no = groups.indexOf(g) + 1, rule = T.rules[g.f.rule], is = g === on; return `<li class="issue ${is ? "on" : ""}"><button data-act="pick" data-n="${g.nodes[0]}" data-k="${esc(g.k)}" aria-expanded="${is}"><span class="pin ${CLS[g.f.impact]}">${no}</span><span>${esc(rule[3])}<small>${IMPACT[g.f.impact]}, WCAG ${rule[0]}${g.nodes.length > 1 ? `, ${g.nodes.length} places` : ""}</small></span>${ico("chevron-down")}</button>${is ? `<div class="more"><p>${esc(g.f.evidence)}</p>${folk(rule[5])}${r.after ? "" : r.own ? offerCard(g) : fx ? fixCard(fx) : ""}</div>` : ""}</li>`; }).join("")}</ol>`;
    };
    const pins = list => list.forEach(g => g.nodes.forEach((n, i) => {
      const same = marks.find(m => m.n === n), no = i ? null : String(groups.indexOf(g) + 1);
      if (same) { if (no) same.label = same.label ? same.label + ", " + no : no; } else marks.push({ n, cls: CLS[g.f.impact], label: no });
    }));
    let bar = "";
    if (r.mode === "sr") {
      const lines = B.core.screenReader(root, fs);
      bar = chip("audio-lines", "What is read out") + btn("speak", ui.speaking ? "Stop" : "Listen", 'id="speak"', "sm end", ui.speaking ? "square" : "play");
      side = `<ol class="said">${lines.map(l => `<li><button data-act="hot" data-n="${l.node}" class="${l.kind}${l.rules.length ? " bad" : ""}"><span>${esc(l.say)}${l.rules.length ? `<small>${esc(T.rules[l.rules[0]][3])}</small>` : ""}</span></button></li>`).join("")}</ol>`;
      marks = lines.filter(l => l.rules.length).map(l => ({ n: l.node, cls: CLS[T.rules[l.rules[0]][2]], label: null }));
    } else if (r.mode === "keyboard") {
      path = true; const [on, off] = B.core.stops(root), want = S.orders[r.path], draft = ui.edit && ui.edit.path === r.path ? ui.edit.list : null;
      const issues = want ? B.core.orderDiff(want, root) : [], bad = Object.fromEntries(issues.map(i => [i.key, i]));
      marks = on.map((s, i) => ({ n: s.node, cls: s.silent || !s.named ? "hard" : "stop", label: String(i + 1), stop: 1 })).concat(off.map(s => ({ n: s.node, cls: "blocked", label: "–" })));
      const why = s => [bad[s.key] && bad[s.key].kind === "moved" ? (bad[s.key].after ? `Expected after ${bad[s.key].after}` : "Expected first") : "", !s.named ? "No name" : "", !s.visible ? "No visible focus" : "", s.silent ? "Hidden from screen readers" : ""].filter(Boolean).join(". ");
      const lost = s => `<p class="flag blocked">${ico("octagon-x")}<span>${esc(s.label)} can't be reached with Tab</span></p>`;
      bar = chip("keyboard", draft ? "Expected order" : "Tab order") + (draft ? "" : want ? badge(issues.length ? "warn" : "good", issues.length ? plural(issues.length, "difference") : "As expected") + (role() === "a11y" && !r.after ? btn("order-edit", "Edit", "", "sm end", "pen-line") : "") : "");
      side = draft ? `<ol class="stops edit">${draft.map((s, i) => `<li><span class="n">${i + 1}</span><span class="grow">${esc(s.label)}</span><button class="mini" data-act="move" data-i="${i}" data-d="-1" id="up-${i}" aria-label="Move ${esc(s.label)} up" ${i ? "" : "disabled"}>${ico("arrow-up")}</button><button class="mini" data-act="move" data-i="${i}" data-d="1" id="dn-${i}" aria-label="Move ${esc(s.label)} down" ${i < draft.length - 1 ? "" : "disabled"}>${ico("arrow-down")}</button></li>`).join("")}</ol>`
        : `${issues.filter(i => i.kind === "missing").map(lost).join("") || off.map(lost).join("")}
        <ol class="stops">${on.map((s, i) => `<li><button data-act="hot" data-n="${s.node}"><span class="n">${i + 1}</span><span class="grow">${esc(s.label)}${why(s) ? `<small class="warn">${esc(why(s))}</small>` : ""}</span></button></li>`).join("")}</ol>`;
      if (draft) return { v, marks, side, path, bar, foot: btn("order-save", "Save order", "", true, "check") + btn("order-cancel", "Cancel") };
    } else if (r.mode === "lowvision") {
      const list = groups.filter(g => ["color-contrast", "focus-visible", "meta-viewport"].includes(g.f.rule)); pins(list);
      bar = seg("see", SEE, ui.see, "Kind of low vision"); side = rows(list);
    } else { pins(groups); bar = chip("scan-search", "Barriers") + `<span class="muted">${groups.length}</span>`; side = rows(groups); }
    return { v, marks, side, path, bar, hot: hotNode };
  }
  let sent = null;
  function stripLinks(r) {
    const now = r.after && !r.own ? B.allFixed(S) : B.view(S);
    return `<a class="add" href="${lensHash(r.mode, OWN)}" ${r.own ? 'aria-current="page"' : ""}>${ico("upload")}Your page</a>` + B.PATHS.map(x => { const list = groupsOn(now, x), bad = list.some(g => g.f.impact === "critical"); return `<a href="${lensHash(r.after ? "after" : r.mode, x)}" ${x === r.path ? 'aria-current="page"' : ""}>${esc(title(x))}${list.length ? badge(bad ? "bad" : "warn", list.length) : badge("good", "", "check")}</a>`; }).join("");
  }
  function pagesView(r) {
    if (r.own && (!ui.own || ui.paste)) { sent = null; $("#view").innerHTML = ownForm(); return; }
    let p; try { p = pageParts(r); } catch (e) { if (!r.own) throw e; ui.paste = { html: ui.own.html, css: ui.own.css }; ui.own = null; sent = null; $("#view").innerHTML = ownForm(); toast(e.message); return; }
    if (r.own && !ui.own.id) ui.own.id = ++pagesView.n;
    const key = JSON.stringify(r.own ? [OWN, r.after, ui.own.id] : [r.path, r.after, S.ops, r.after ? S.fx : 0]), old = $("#lens"), nav = stripLinks(r);
    const top = `<div><h1>${esc(title(r.path))}</h1></div>${seg("lens", LENS, r.mode, "Lens", LENSICON)}<label class="switch"><input type="checkbox" id="after" ${r.after ? "checked" : ""}>${r.own ? "Fixes applied" : "All fixes applied"}</label>`;
    const panel = `<div class="card-head">${p.bar}</div><div class="body">${p.side}</div>${p.foot ? `<div class="foot">${p.foot}</div>` : ""}`;
    sent = p;
    if (old && old.dataset.key === key) { const y = $("#lens-side .body").scrollTop; $("#lens-top").innerHTML = top; $("#lens-nav").innerHTML = nav; if (r.own) $("#own-bar").innerHTML = ownBar(r); $("#lens-side").innerHTML = panel; $("#lens-side .body").scrollTop = y; send(); }
    else { $("#view").innerHTML = `<div class="lens ${r.own ? "mine" : ""}" id="lens"><div class="head" id="lens-top">${top}</div><nav class="strip" id="lens-nav" aria-label="Pages">${nav}</nav>${r.own ? `<section class="card own-bar" id="own-bar" aria-label="Your page by people">${ownBar(r)}</section>` : ""}<div class="card flush screen"><div class="chrome"><span class="lights"><i></i><i></i><i></i></span><span class="address">${r.own ? "your-page.html" : esc(T.domain + (r.path === "/" ? "" : r.path))}</span></div><div class="view"><iframe id="frame" title="${esc(title(r.path))}, as audited" sandbox="allow-scripts"></iframe></div></div><section class="card flush panel" id="lens-side" aria-label="Findings">${panel}</section></div>`;
      $("#lens").dataset.key = key; $("#frame").srcdoc = r.own ? B.core.framed(p.v.web.pages[OWN], p.v.web.css, FRAME, D.frame) : doc(p.v.web, r.path, true); const cur = $("#lens-nav [aria-current]"); if (cur.offsetLeft + cur.offsetWidth > $("#lens-nav").offsetLeft + $("#lens-nav").clientWidth) $("#lens-nav").scrollLeft = cur.offsetLeft - 40; }
    $(".screen").className = "card flush screen " + (r.mode === "lowvision" ? ui.see : "");
  }
  pagesView.n = 0;
  function checkOwn(html, css) {
    try { B.core.ownPage(html, css); } catch (e) { return toast(e.message); }
    ui.own = { html, css }; ui.paste = null; delete ui.pick[OWN]; try { sessionStorage.setItem(OWNKEY, JSON.stringify(ui.own)); } catch (e) { /* too large to keep, or storage is off */ }
    toast(""); if (route().after) location.hash = lensHash("barriers", OWN); else draw(); window.scrollTo(0, 0); $("#view").focus({ preventScroll: true });
  }
  async function ownFiles(list) {
    const files = Array.from(list).filter(f => /\.(html?|css)$/i.test(f.name)), read = async re => (await Promise.all(files.filter(f => re.test(f.name)).map(f => f.text()))).join("\n");
    if (!files.length) return toast("Choose an HTML file, and its CSS if it has one.");
    if (files.reduce((a, f) => a + f.size, 0) > 2e6) return toast("Up to 400,000 characters at a time.");
    if (files.filter(f => /html?$/i.test(f.name)).length > 1) return toast("One HTML file at a time.");
    const html = await read(/\.html?$/i), css = await read(/\.css$/i), d = ui.paste || ui.own || { html: "", css: "" };
    ui.paste = { html: html || d.html, css: css || (html ? "" : d.css) }; if (route().own) draw();
  }
  const hot = (n, scroll) => { const f = $("#frame"); if (f) f.contentWindow.postMessage({ cc: "hot", n: +n, scroll }, "*"); };
  const send = () => { const f = $("#frame"); if (f && sent && f.contentWindow) { f.contentWindow.postMessage({ cc: "marks", marks: sent.marks, path: sent.path }, "*"); if (sent.hot != null) hot(sent.hot, false); } };
  addEventListener("message", e => {
    const f = $("#frame"), d = e.data || {}; if (!f || e.source !== f.contentWindow) return;
    if (d.cc === "ready") send();
    if (d.cc === "nav" && typeof d.href === "string") { const r = route(); if (!r.own && Object.prototype.hasOwnProperty.call(D.web.pages, d.href)) location.hash = lensHash(r.after ? "after" : r.mode, d.href); }
    if (d.cc === "pick") {
      const r = route(), g = groupsOn(viewOf(r), r.path).find(x => x.nodes.includes(Number(d.n)));
      if (g && ["barriers", "lowvision"].includes(r.mode)) { ui.pick[r.path] = g.k; draw(); } hot(d.n, false);
      const el = g && $(`#lens-side [data-k="${CSS.escape(g.k)}"]`) || $(`#lens-side [data-act="hot"][data-n="${Number(d.n)}"]`); if (el) { el.focus({ preventScroll: true }); (el.closest(".issue") || el).scrollIntoView({ block: "nearest" }); }
    }
  });
  function speak() {
    if (!window.speechSynthesis) return toast("This browser can't read aloud.");
    if (ui.speaking) { ui.speaking = false; speechSynthesis.cancel(); return draw(); }
    ui.speaking = true; draw();
    const lines = $$("#lens-side .said button"); lines.forEach((b, i) => { const u = new SpeechSynthesisUtterance(b.firstChild.firstChild.textContent); u.lang = "en"; u.onstart = () => { hot(b.dataset.n, true); $$("#lens-side .speaking").forEach(x => x.classList.remove("speaking")); b.classList.add("speaking"); b.scrollIntoView({ block: "nearest" }); }; if (i === lines.length - 1) u.onend = () => { ui.speaking = false; if (route().v === "pages") draw(); }; speechSynthesis.speak(u); });
  }

  // ---- fixes --------------------------------------------------------------------------------------
  const FILTER = { mine: "For you", open: "Open", done: "Done" };
  const titleOf = f => f.swatch ? f.title.replace(f.swatch.after, B.colourOf(S, f)) : f.title;
  function fixList() {
    const w = { critical: 0, serious: 1, moderate: 2, minor: 3 }, done = s => ["shipped", "cleared", "rejected"].includes(s);
    return D.fixes.filter(f => (ui.fixes === "mine" ? B.mine(S, f) : ui.fixes === "done" ? done(B.status(S, f)) : !done(B.status(S, f))) && (!ui.group || T.rules[f.rule][5].includes(ui.group))).sort((a, b) => w[a.impact] - w[b.impact]);
  }
  function fixesView(r) {
    const list = fixList(), f = r.id ? B.fixById[r.id] : list[0], orphans = B.allCauses(S).filter(c => !B.fixFor(S, B.core.causeKey(c))), all = D.fixes.map(x => B.status(S, x)), left = openFixes();
    return head("Fixes", `${plural(left.length, "fix")} open, ${+left.reduce((n, x) => n + S.fx[x.id].hours, 0).toFixed(1)} hours`, `<label class="pick"><span class="sr">People</span><select id="group"><option value="">Everyone</option>${GROUPS.map(g => `<option value="${g}" ${g === ui.group ? "selected" : ""}>${esc(PEOPLE[g])}</option>`).join("")}</select></label>${seg("filter", FILTER, ui.fixes, "Which fixes")}`) +
      `<div class="grid listing ${r.id ? "picked" : ""}"><nav class="card flush" aria-label="Fixes"><div class="scrolls list">${list.map(x => `<a href="#fixes/${x.id}" ${f && x.id === f.id ? 'aria-current="page"' : ""}>${tile(MARK[CLS[x.impact]], CLS[x.impact])}<span class="grow"><b>${esc(titleOf(x))}</b>${state(x)}</span></a>`).join("") || empty("circle-check", ui.fixes === "mine" ? "Nothing is waiting for you." : "Nothing here.")}
      ${ui.fixes === "open" && orphans.length ? `<h2 class="group">Without a fix</h2>${orphans.map(c => `<div class="row">${tile(MARK[CLS[c.impact]], CLS[c.impact])}<span class="grow"><b>${esc(c.title)}</b><small>${esc(pages(c.pages))}${c.rule.startsWith("browser/") ? ", found in the browser" : ""}</small></span></div>`).join("")}` : ""}</div></nav>
      <section class="card" aria-label="Fix">${f ? fixDetail(f) : empty("wrench", all.every(s => s === "shipped") ? "Every fix is shipped." : "Choose a fix.")}</section></div>`;
  }
  function fixDetail(f) {
    const st = B.status(S, f), me = S.fx[f.id], live = !["shipped", "cleared"].includes(st), cs = B.view(S).causes.filter(c => (B.fixFor(S, B.core.causeKey(c)) || {}).id === f.id), rl = role(), id = `data-id="${f.id}"`;
    const ops = live && !f.ticket ? B.fixOps(S, f) : f.ops, colour = f.swatch && B.colourOf(S, f), acts = [];
    if (live && !me.rejected) {
      if (!f.ticket && f.approvals.includes(rl) && !me.ok[rl]) acts.push(btn("approve", "Approve", id, true, "check"));
      if (rl === "dev" && (st === "ready" || st === "assigned")) acts.push(btn("ship", f.ticket ? "Add captions file" : "Ship", id, true, "git-merge"));
      if (rl === "a11y" && cs.length) acts.push(btn("except", "Request exception", `data-key="${esc(B.core.causeKey(cs[0]))}"`));
      if (!f.ticket && rl !== "client") acts.push(btn("reject-open", "Reject", id));
    }
    if (me.rejected && rl !== "client") acts.push(btn("reopen", "Reopen", id, true, "rotate-ccw"));
    const swatches = f.swatch && live ? `<div><h3>Colour</h3><div class="swatches">${f.swatch.options.concat(f.swatch.options.some(o => o.color === colour) ? [] : [{ color: colour }]).map(o => `<button data-act="colour" ${id} data-v="${esc(o.color)}" id="sw-${esc(o.color.slice(1))}" aria-pressed="${o.color === colour}" ${rl === "brand" ? "" : "disabled"}><span class="demo" style="color:${esc(o.color)};background:${esc(f.swatch.bgs[0])}">Aa</span>${esc(o.color)}<small>${Math.min(...f.swatch.bgs.map(b => B.core.contrast(o.color, b))).toFixed(2)}:1</small></button>`).join("")}${rl === "brand" ? `<label class="any"><input type="color" id="colour" data-id="${f.id}" value="${esc(colour)}">Other</label>` : ""}</div></div>` : "";
    const d = f.draft, draft = d ? `<div><h3>Text</h3><p class="quote">${esc(d.used)}</p>${d.problems.length ? `<p class="flag">${ico("triangle-alert")}<span>Sample draft refused: “${esc(d.text)}” ${esc(d.problems.join("; "))}.</span></p>` : ""}</div>` : "";
    const met = S.voices.filter(v => v.cause && (cs.some(c => B.core.causeKey(c) === v.cause) || f.cause_keys.includes(v.cause))), heard = met.length ? `<div><h3>From visitors</h3>${met.map(v => `<a class="said-by" href="#visitors/${v.id}">${tile("message-square", "accent")}<span class="grow">${esc(v.text)}<small>${v.who ? esc(PEOPLE[v.who]) + ", " : ""}${day(v.day)}</small></span></a>`).join("")}</div>` : "";
    return `<div class="detail"><a class="back btn sm" href="#fixes">${ico("arrow-left")}All fixes</a><div class="title"><div><div class="badges">${impact(f.impact)}${state(f)}</div><h2>${esc(titleOf(f))}</h2>${folk(T.rules[f.rule][5])}</div>${acts.length && ui.open !== "reject:" + f.id ? `<div class="acts">${acts.join("")}</div>` : ""}</div>
      ${ui.open === "reject:" + f.id ? `<form class="well inline" data-form="reject" ${id}><label class="field">Reason<input id="reason" maxlength="500" autocomplete="off"></label>${btn("submit", "Reject", 'type="submit"', true)}${btn("cancel", "Cancel", 'type="button"')}</form>` : ""}
      ${me.rejected ? `<p class="flag note">${ico("message-square")}<span>${esc(name(me.rejected.by))}: ${esc(me.rejected.reason)}</span></p>` : ""}
      <dl class="facts"><div class="well"><dt>WCAG</dt><dd>${f.sc}</dd></div><div class="well"><dt>Pages</dt><dd>${f.pages.length === 1 ? `<a href="${lensHash("barriers", f.pages[0])}">${esc(title(f.pages[0]))}</a>` : f.pages.length === B.PATHS.length ? "Every page" : esc(pages(f.pages))}</dd></div>
      ${live && cs.length ? `<div class="well"><dt>Due</dt><dd>${day(B.due(S, cs[0]))}</dd></div>` : ""}<div class="well"><dt><label for="est">Hours</label></dt><dd>${live && ["a11y", "dev"].includes(rl) ? `<input id="est" type="number" min="0.5" max="80" step="0.5" value="${me.hours}" data-id="${f.id}">` : me.hours}</dd></div></dl>
      ${heard}${swatches}${draft}${f.ticket ? `<p class="quote">The video needs a captions file made from its spoken audio (2:10).</p>${live && rl === "a11y" ? `<label class="field">Assign to<select id="assign" data-id="${f.id}"><option value="">Choose</option>${["Harbour Media (captions vendor)", "Leo Hart", "Tom Becker"].map(x => `<option ${x === me.assignee ? "selected" : ""}>${x}</option>`).join("")}</select></label>` : ""}` : `<div><h3>Change</h3>${ops.map((o, i) => `<div class="change">${file(f.files[i] || f.files[0])}${diff(o[o.length - 2], o[o.length - 1])}</div>`).join("")}</div>`}
      <div class="acts"><a class="btn" href="${lensHash("barriers", f.pages[0])}">${ico("eye")}See it on ${esc(title(f.pages[0]))}</a></div></div>`;
  }

  // ---- gate ---------------------------------------------------------------------------------------
  const VERDICT = { pass: ["ok", "Passes"], fail: ["blocked", "Blocked"], conflict: ["friction", "Needs an update from main"] };
  function gateView(r) {
    const pol = S.policy, lead = role() === "a11y", p = B.pullBy[r.id], open = D.pulls.filter(x => !S.pulls[x.number].merged);
    return head("Pull request gate", `${open.filter(x => B.gate(S, x.number).verdict === "pass").length} of ${open.length} open can merge`, `<label class="pick">Block at<select id="block" ${lead ? "" : "disabled"}>${Object.keys(IMPACT).map(k => `<option value="${k}" ${k === pol.block_at ? "selected" : ""}>${k[0].toUpperCase() + k.slice(1)}</option>`).join("")}</select></label><label class="switch"><input type="checkbox" id="pol-focus" ${pol.focus ? "checked" : ""} ${lead ? "" : "disabled"}>Focus order</label>`) +
      `<div class="grid listing ${r.picked ? "picked" : ""}"><nav class="card flush" aria-label="Pull requests"><div class="list">${D.pulls.map(x => { const v = S.pulls[x.number].merged ? null : B.gate(S, x.number).verdict; return `<a href="#gate/${x.number}" ${x.number === r.id ? 'aria-current="page"' : ""}>${tile(v ? "git-pull-request" : "git-merge", v ? VERDICT[v][0] : "ok")}<span class="grow"><b>${esc(x.title)}</b><small>#${x.number}, ${esc(x.author)}</small>${v ? mark(VERDICT[v][0], VERDICT[v][1]) : badge("good", "Merged", "git-merge")}</span></a>`; }).join("")}</div></nav>
      <section class="card" aria-label="Pull request"><div class="detail"><a class="back btn sm" href="#gate">${ico("arrow-left")}All pull requests</a><div class="title"><div><h2>${esc(p.title)}</h2><div class="badges">${badge("", `#${p.number}`, "git-pull-request")}${badge("", esc(p.author))}${badge("", esc(p.branch), "code")}${badge("", day(p.opened), "calendar-days")}</div></div></div>
      <div id="verdict">${gateResult(p.number)}</div>${gateCode(p.number)}</div></section></div>`;
  }
  function gateResult(n) {
    const banner = (tone, icon, a, b, right) => `<div class="verdict ${tone}">${tile(icon)}<div class="grow"><b>${a}</b>${b ? `<p>${b}</p>` : ""}</div>${right || ""}</div>`;
    if (S.pulls[n].merged) return banner("ok", "git-merge", "Merged");
    const r = B.gate(S, n), w = VERDICT[r.verdict], can = role() !== "client";
    const fix = (s, i, kind) => s && can ? btn("suggest", esc(s.text), `data-n="${n}" data-i="${i}" data-kind="${kind}"`, "sm", "wrench") : "";
    const items = r.items.map((x, i) => `<li>${impact(x.impact)}<span class="grow"><b>${esc(x.title)}</b><small>${esc(x.component)}, ${x.pages.length === B.PATHS.length ? "every page" : esc(x.pages.map(title).join(", "))}. ${esc(x.evidence)}${x.was ? `. Was ${esc(x.was.split(" ")[0])}` : ""}</small>${x.excepted ? "<small>Covered by an exception</small>" : !x.blocks ? "<small>Below the policy, so it doesn't block</small>" : ""}</span>${fix(x.suggestion, i, "items")}</li>`)
      .concat(r.focus.map((o, i) => `<li>${mark(o.blocks ? "blocked" : "friction", "Focus")}<span class="grow"><b>Focus order changes on ${esc(title(o.path))}</b><small>${o.changes.map(c => c.kind === "missing" ? `${esc(c.label)} can't be reached` : `${esc(c.label)} should come ${c.after ? "after " + esc(c.after) : "first"}`).join(". ")}</small></span>${fix(o.suggestion, i, "focus")}</li>`));
    const moves = r.journey.map(m => `<li>${tile(PICTURE[m.who])}<span class="grow"><b>${esc(PEOPLE[m.who])}</b><small>${esc(m.step)}</small></span><span class="badges">${mark(m.from)}${ico("arrow-right")}${mark(m.to)}</span></li>`);
    const act = r.verdict === "conflict" && can ? btn("rebase", "Update from main", `data-n="${n}"`, true) : role() === "dev" && r.verdict !== "conflict" ? btn("merge", "Merge", `data-n="${n}" ${r.verdict === "pass" ? "" : "disabled"}`, true, "git-merge") : "";
    const older = r.verdict === "conflict" ? esc(r.why || "") : `${r.why ? esc(r.why) + ". " : ""}${plural(r.carried, "older barrier")} on main ${r.carried === 1 ? "doesn't" : "don't"} count against it.${r.fixed.length ? ` It also fixes ${r.fixed.length}.` : ""}`;
    return banner(w[0], r.verdict === "pass" ? "shield-check" : r.verdict === "fail" ? "octagon-x" : "rotate-ccw", w[1], older, act) + (items.length ? `<ul class="items">${items.join("")}</ul>` : "") + (moves.length ? `<ul class="items">${moves.join("")}</ul>` : "");
  }
  const gateCode = n => `<div><h3>Change</h3>${S.pulls[n].edits.map((e, i) => `<div class="change">${file(e.file === "css" ? "site.css" : e.file)}${diff(e.before, e.after)}${S.pulls[n].merged || role() === "client" ? "" : `<label class="field">New code<textarea id="code-${i}" data-n="${n}" data-i="${i}" spellcheck="false" rows="${Math.min(8, 2 + Math.ceil(e.after.length / 70))}">${esc(e.after)}</textarea></label>`}</div>`).join("")}</div>`;

  // ---- report -------------------------------------------------------------------------------------
  const STAND = { "Does not support": "blocked", "Partially supports": "hard", Supports: "ok", "Automated checks pass": "accent", "Not evaluated": "", "Not applicable": "" };
  const PAINT = { "Does not support": "#be123c", "Partially supports": "#ea7a3a", Supports: "#0f9d6d", "Automated checks pass": "#eab308", "Not evaluated": "#cbd2dc", "Not applicable": "#8492a6" };
  const VERB = { draft: "Draft", ready: "Ready to sign", changed: "Changed since it was marked ready", signed: "Signed by Ruth Ellis", stale: "The site or the report changed since it was signed" };
  function standing(rows) {
    const count = Object.keys(PAINT).map(k => [k, rows.filter(x => x.result === k).length]).filter(x => x[1]), R = 58, C = 2 * Math.PI * R; let at = 0;
    const ring = count.map(([k, n]) => { const len = n / rows.length * C, s = `<circle cx="74" cy="74" r="${R}" fill="none" stroke="${PAINT[k]}" stroke-width="17" stroke-dasharray="${Math.max(1, len - 3)} ${C}" stroke-dashoffset="${-at}" transform="rotate(-90 74 74)"/>`; at += len; return s; }).join("");
    const met = rows.filter(x => ["Supports", "Not applicable"].includes(x.result)).length;
    const parts = ["Perceivable", "Operable", "Understandable", "Robust"].map((p, i) => { const r = rows.filter(x => x.sc[0] === String(i + 1)); return `<li><div class="lbl">${p}<span>${r.filter(x => ["Does not support", "Partially supports"].includes(x.result)).length} of ${r.length} not met</span></div><div class="stackbar" aria-hidden="true">${count.map(([k]) => { const n = r.filter(x => x.result === k).length; return n ? `<i style="flex:${n};background:${PAINT[k]}" title="${k}: ${n}"></i>` : ""; }).join("")}</div></li>`; }).join("");
    const st = B.statement(S), act = role() === "a11y" && !["ready", "signed"].includes(st) ? btn("ready", "Mark ready", "", false, "check") : role() === "client" && st === "ready" ? btn("sign", "Sign", "", false, "pen-line") : `<a class="btn" href="#report/statement">Open</a>`;
    return `<div class="grid g3"><section class="card donut" aria-label="Result by criterion"><svg viewBox="0 0 148 148" aria-hidden="true">${ring}<text class="mid" x="74" y="77" text-anchor="middle">${met}</text><text x="74" y="95" text-anchor="middle">of ${rows.length} met</text></svg><ul class="legend">${count.map(([k, n]) => `<li><span class="dot" style="--c:${PAINT[k]}"></span>${k}<b>${n}</b></li>`).join("")}</ul></section>
      <section class="card" aria-label="By principle"><ul class="bars">${parts}</ul></section>
      <section class="card hero">${badge("", "Accessibility statement", "file-text")}<div class="big">${{ draft: "Draft", ready: "Ready to sign", changed: "Changed", signed: "Signed", stale: "Out of date" }[st]}</div><p>${st === "signed" ? "By Ruth Ellis" : st === "ready" ? "Waiting for Ruth Ellis" : st === "draft" ? "Not signed yet" : "The site or the report moved on"}</p><div class="acts">${act}</div></section></div>`;
  }
  function reportView(r) {
    const rep = B.report(S), rows = rep.rows;
    let body;
    if (r.tab === "conformance") {
      const by = { all: () => true, failing: x => ["Does not support", "Partially supports"].includes(x.result), untested: x => ["Automated checks pass", "Not evaluated"].includes(x.result) };
      const n = k => rows.filter(by[k]).length;
      body = standing(rows) + `<section class="card flush"><div class="card-head">${chip("clipboard-check", "Criteria")}<div class="end">${seg("criteria", { all: `All ${rows.length}`, failing: `Not met ${n("failing")}`, untested: `Not tested by a person ${n("untested")}` }, ui.criteria, "Which criteria")}</div></div>
      ${rows.some(by[ui.criteria]) ? `<table class="data"><thead><tr><th scope="col">Criterion</th><th scope="col">EN 301 549</th><th scope="col">Result</th><th scope="col">How</th><th scope="col"><span class="sr">Test</span></th></tr></thead><tbody>${rows.filter(by[ui.criteria]).map(x => `<tr><th scope="row">${x.sc} ${esc(x.name)}<small>Level ${x.level}${x.remarks ? `. ${esc(x.remarks)}` : ""}</small></th><td class="num nowrap">${x.clause || '<span class="muted">Not in V3.2.1</span>'}</td><td>${badge(STAND[x.result], x.result)}</td><td>${esc(x.how)}</td><td><div class="acts"><a class="btn sm" href="#report/tests/${x.sc}" aria-label="Test ${x.sc}">${role() === "a11y" ? "Test" : "Open"}</a></div></td></tr>`).join("")}</tbody></table>` : empty("circle-check", "None.")}</section>`;
    } else if (r.tab === "exceptions") body = exceptions();
    else if (r.tab === "tests") body = testsView(r);
    else if (r.tab === "history") body = historyView();
    else {
      const st = B.statement(S);
      body = `<article class="card paper"><div class="card-head">${badge(st === "signed" ? "good" : st === "stale" || st === "changed" ? "hard" : "accent", VERB[st], st === "signed" ? "circle-check" : "file-text")}<span class="end">${role() === "a11y" && !["ready", "signed"].includes(st) ? btn("ready", "Mark ready", "", true, "check") : ""}${role() === "client" && st === "ready" ? btn("sign", "Sign", "", true, "pen-line") : ""}</span></div><h2>Accessibility statement for ${esc(T.brand)}</h2>${rep.doc.map(s => `<h3>${esc(s.heading)}</h3>${s.body.map(b => `<p>${esc(b)}</p>`).join("")}${s.list.length ? `<ul>${s.list.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`).join("")}</article>`;
    }
    return head("Report", "WCAG 2.2 AA and EN 301 549", `<div class="acts">${btn("csv", "CSV", 'aria-label="Download CSV"', false, "download")}${btn("html", "Report", 'aria-label="Download report"', true, "download")}</div>`) + `<div>${tabs("report", REPORT, r.tab, "Report")}</div>` + body;
  }
  const ESTATE = { proposed: ["accent", "Waiting for the client"], declined: ["bad", "Declined"], withdrawn: ["", "Withdrawn"], active: ["good", "In force"], ending: ["warn", "In force, ends soon"], ended: ["", "Ended"] };
  function exceptions() {
    const causes = B.view(S).causes, d = ui.draft, lead = role() === "a11y";
    const form = lead && ui.exc !== null ? `<form class="card form" data-form="exception"><h2 class="full">Request an exception</h2><label class="field full">Barrier<select id="x-cause">${causes.map(c => { const k = B.core.causeKey(c); return `<option value="${esc(k)}" ${k === ui.exc ? "selected" : ""}>${esc(c.title)}, ${esc(pages(c.pages))}: ${esc(c.evidence[0].slice(0, 60))}</option>`; }).join("")}</select></label>
      <label class="field">Ground<select id="x-ground">${Object.keys(T.grounds).map(g => `<option value="${g}" ${d.ground === g ? "selected" : ""}>${esc(T.grounds[g][0])}, ${esc(T.grounds[g][1])}</option>`).join("")}</select></label><label class="field">Until<input type="date" id="x-until" value="${esc(d.until || "")}"></label>
      <label class="field full">Reason<textarea id="x-reason" rows="2" maxlength="1000">${esc(d.reason || "")}</textarea></label><label class="field full">What people can do instead<input id="x-instead" maxlength="1000" autocomplete="off" value="${esc(d.instead || "")}"></label>
      ${d.ground === "burden" ? `<label class="field">Cost of the fix (£)<input type="number" min="1" id="x-fix" value="${esc(d.fix_cost || "")}"></label><label class="field">Yearly cost of the service (£)<input type="number" min="1" id="x-run" value="${esc(d.run_cost || "")}"></label><label class="switch full"><input type="checkbox" id="x-funded" ${d.funded ? "checked" : ""}>Accessibility work gets outside funding</label>` : ""}
      ${ui.errors.length ? `<ul class="errors full" role="alert">${ui.errors.map(e => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}<div class="acts full">${btn("submit", "Send to the client", 'type="submit"', true)}${btn("exc-cancel", "Cancel", 'type="button"')}</div></form>` : "";
    return `${form}<section class="card flush"><div class="card-head">${chip("flag", "Exceptions")}${lead && ui.exc === null && causes.length ? `<span class="end">${btn("except", "Request exception", 'data-key=""', true, "plus")}</span>` : ""}</div>${S.exceptions.length ? `<table class="data"><thead><tr><th scope="col">Barrier</th><th scope="col">Ground</th><th scope="col">Until</th><th scope="col">Status</th><th scope="col"><span class="sr">Actions</span></th></tr></thead><tbody>${S.exceptions.map(e => { const st = B.core.state(e, D.today); return `<tr><th scope="row">${esc(e.title)}<small>${esc(pages(e.pages))}. ${esc(e.reason)}${e.instead ? ` Instead: ${esc(e.instead)}` : ""}</small></th><td>${esc(T.grounds[e.ground][0])}<small>${esc(T.grounds[e.ground][1])}</small></td><td class="num nowrap">${day(e.until)}</td><td>${badge(...ESTATE[st])}</td><td><div class="acts">${st === "proposed" && role() === "client" ? btn("accept", "Accept", `data-id="${e.id}"`, "primary sm") + btn("decline", "Decline", `data-id="${e.id}"`, "sm") : ""}${lead && ["proposed", "active", "ending"].includes(st) ? btn("withdraw", "Withdraw", `data-id="${e.id}"`, "sm") : ""}</div></td></tr>`; }).join("")}</tbody></table>` : empty("flag", "No exceptions.")}</section>`;
  }
  // ---- tests by hand and in a browser -------------------------------------------------------------
  const WHYT = { changed: ["hard", "Out of date", "rotate-ccw"], unsure: ["accent", "Browser unsure", "circle-help"], new: ["", "Never tested", "clock"], done: ["good", "Tested", "circle-check"] };
  function testsView(r) {
    const q = B.tests(S), old = B.tested(S), sc = r.sc || (q[0] && q[0].sc), lead = role() === "a11y", can = ["a11y", "dev"].includes(role());
    const link = x => `<a href="#report/tests/${x.sc}" ${x.sc === sc ? 'aria-current="page"' : ""}><span class="grow"><b>${x.sc} ${esc(x.name)}</b><small>${esc(x.detail || (x.none ? "Nothing of the kind on the site" : x.pages.length === B.PATHS.length ? "Every page" : x.pages.map(title).join(", ")))}</small></span>${badge(...WHYT[x.why])}</a>`;
    const runs = B.browser(S), box = `<section class="card flush" aria-label="Browser results"><div class="card-head">${chip("app-window", "Browser results")}${can ? `<div class="acts end">${btn("axe-example", "Use an example", "", "", "file-code-2")}<label class="btn file-pick">${ico("upload")}Import axe-core<input type="file" id="axe-file" accept=".json,application/json"></label></div>` : ""}</div>${runs.length ? `<table class="data"><thead><tr><th scope="col">Page</th><th scope="col">Both found</th><th scope="col">Only the browser</th><th scope="col">Browser disagrees</th></tr></thead><tbody>${runs.map(x => `<tr><th scope="row"><a href="${lensHash("barriers", x.path)}">${esc(title(x.path))}</a><small>${esc(x.tool)} ${esc(x.version)}, ${day(x.day)}${x.changed ? ". The page changed since" : ""}</small></th><td class="num">${x.both}</td><td>${x.extra.map(e => `<div>${esc(e.help)}<small>WCAG ${e.sc}, ${esc(e.target)}</small></div>`).join("") || '<span class="muted">None</span>'}</td><td>${x.doubt.map(e => `<div>${esc(T.rules[e.rule][3])}<small>${esc(e.evidence)}</small></div>`).join("") || '<span class="muted">None</span>'}</td></tr>`).join("")}</tbody></table>` : empty("app-window", "No results yet.")}</section>`;
    return `<div class="grid listing ${r.sc ? "picked" : ""}"><nav class="card flush" aria-label="What to test"><div class="scrolls list">${q.map(link).join("") || empty("circle-check", "Everything is tested.")}</div></nav><section class="card" aria-label="Test">${sc ? testDetail(sc, q.find(x => x.sc === sc), old[sc], lead) : empty("circle-check", "Everything is tested.")}</section></div>${box}`;
  }
  function testDetail(sc, q, m, lead) {
    const w = T.wcag.find(x => x[0] === sc), row = B.report(S).rows.find(x => x.sc === sc), site = B.siteOf(S), where = q ? q.pages : B.PATHS.filter(p => site.lines(sc, p).length), moved = m && m.stale ? m.stale.pages : [];
    const at = where.includes(ui.testPage) ? ui.testPage : where[0], change = moved.find(c => c.page === at), sheetMoved = moved.find(c => c.page === B.up.SHEET), lines = at ? site.lines(sc, at) : [], fresh = Array.from(new Set((change ? change.new : []).concat(sheetMoved ? sheetMoved.new : [])));
    const pick = q && q.none ? "Not applicable" : "";
    return `<div class="detail"><a class="back btn sm" href="#report/tests">${ico("arrow-left")}All tests</a><div class="title"><div><div class="badges">${badge(...WHYT[q ? q.why : m ? "done" : "new"])}${badge("", "Level " + w[1])}${row.result !== "Not evaluated" ? badge(STAND[row.result], row.result) : ""}</div><h2>${sc} ${esc(w[2])}</h2></div></div>
      <p class="quote">${esc(T.guide[sc][1])}</p>
      ${m ? `<p class="flag ${m.stale ? "" : "note"}">${ico(m.stale ? "triangle-alert" : "user-check")}<span>${esc(m.by)}, ${day(m.day)}: ${esc(m.result)}.${m.note ? " " + esc(m.note) + "." : ""}${m.stale ? " " + esc(m.stale.why) + "." : ""}</span></p>` : ""}
      ${at ? `<div><h3>Where to look</h3><nav class="strip" aria-label="Pages to test">${where.map(p => `<button data-act="test-page" data-v="${esc(p)}" aria-pressed="${p === at}">${esc(title(p))}${moved.some(c => c.page === p) ? badge("hard", "Changed") : ""}</button>`).join("")}</nav><ol class="look">${fresh.map(x => `<li class="new"><code>${esc(x)}</code></li>`).join("")}${Array.from(new Set(lines)).filter(x => !fresh.includes(x.slice(0, 200))).slice(0, moved.length ? 0 : 8).map(x => `<li><code>${esc(x.slice(0, 200))}</code></li>`).join("")}</ol><div class="acts"><a class="btn" href="${lensHash(/^(2\.1|2\.4\.[37]|2\.4\.11)/.test(sc) ? "keyboard" : /^1\.4/.test(sc) ? "lowvision" : /^(1\.[13]|4)/.test(sc) ? "sr" : "barriers", at)}">${ico("eye")}Open ${esc(title(at))}</a></div></div>` : ""}
      ${lead ? `<form class="well result" data-form="test" data-sc="${sc}"><label class="field">Note<input id="m-note" maxlength="500" autocomplete="off" value="${esc(ui.testNote && ui.testNote[0] === sc ? ui.testNote[1] : m ? m.note : "")}"></label><div class="acts">${B.RESULTS.map(x => `<button class="btn ${x === pick ? "primary" : ""}" type="submit" value="${x}">${x}</button>`).join("")}${m ? btn("untest", "Remove test", `type="button" data-sc="${sc}"`, "plain") : ""}</div></form>` : ""}</div>`;
  }

  // ---- visitors -----------------------------------------------------------------------------------
  const VSTATE = { new: ["warn", "To answer", "clock"], answered: ["accent", "Answered", "check"], fixed: ["good", "Fixed, tell them", "circle-check"], closed: ["", "Closed", "check"] };
  const voiceMine = x => ["a11y", "client"].includes(role()) && ["new", "fixed"].includes(B.voiceStatus(S, x));
  function visitorsView(r) {
    const st = x => B.voiceStatus(S, x), rank = { fixed: 0, new: 1, answered: 2, closed: 3 }, all = S.voices.slice().sort((a, b) => rank[st(a)] - rank[st(b)] || (a.day < b.day ? -1 : a.day > b.day ? 1 : 0));
    const list = all.filter(x => ui.voices === "all" || (st(x) === "closed") === (ui.voices === "done")), v = r.id ? B.voice(S, r.id) : list[0], open = all.filter(x => ["new", "fixed"].includes(st(x)));
    return head("Visitors", open.length ? `${open.length} waiting for an answer` : "Everyone has an answer", seg("voices", { open: "Open", done: "Closed", all: "All" }, ui.voices, "Which reports") + btn("tell-open", "New report", "", true, "plus")) +
      `<div class="grid listing ${r.id ? "picked" : ""}"><nav class="card flush" aria-label="Reports"><div class="scrolls list">${list.map(x => `<a href="#visitors/${x.id}" ${v && x.id === v.id ? 'aria-current="page"' : ""}>${tile(x.who ? PICTURE[x.who] : "message-square", "accent")}<span class="grow"><b class="two-lines">${esc(x.text)}</b><small>${esc(title(x.path))}, ${day(x.day)}</small>${badge(...VSTATE[st(x)])}</span></a>`).join("") || empty("message-square", "No reports here.")}</div></nav>
      <section class="card" aria-label="Report">${v ? voiceDetail(v, st(v)) : empty("message-square", "Choose a report.")}</section></div>`;
  }
  function voiceDetail(v, st) {
    const f = B.voiceFacts(S, v), lead = role() === "a11y", can = lead || role() === "client", causes = B.allCauses(S).filter(c => c.pages.includes(v.path)), cause = causes.find(c => B.core.causeKey(c) === v.cause), fx = cause && B.fixFor(S, v.cause), late = B.replyBy(v) < D.today;
    const why = v.near.find(m => m.cause === v.cause), edit = lead && (st === "new" || (st === "answered" && !v.cause));
    const text = ui.reply && ui.reply[0] === v.id ? ui.reply[1] : B.voiceDraft(S, v), bad = B.up.problems(text, f);
    return `<div class="detail"><a class="back btn sm" href="#visitors">${ico("arrow-left")}All reports</a><div class="title"><div><div class="badges">${badge(...VSTATE[st])}${v.who ? badge("", esc(PEOPLE[v.who]), PICTURE[v.who]) : ""}</div><blockquote>${esc(v.text)}</blockquote></div></div>
      <dl class="facts"><div class="well"><dt>Page</dt><dd><a href="${lensHash("barriers", v.path)}">${esc(title(v.path))}</a></dd></div><div class="well"><dt>Received</dt><dd>${day(v.day)}</dd></div>${st === "new" ? `<div class="well"><dt>Answer by</dt><dd class="${late ? "late" : ""}">${day(B.replyBy(v))}</dd></div>` : ""}<div class="well"><dt>Contact</dt><dd>${v.contact ? can ? esc(v.contact) : "Hidden" : "None left"}</dd></div></dl>
      <div><h3>Barrier</h3><div class="barrier ${f.kind}">${tile(f.kind === "fixed" ? "circle-check" : v.cause ? MARK[CLS[(cause || { impact: "serious" }).impact]] : "circle-help", f.kind === "fixed" ? "ok" : cause ? CLS[cause.impact] : "")}<span class="grow"><b>${v.cause ? esc(v.title) : "Nothing we know of fits"}</b><small>${f.kind === "fixed" ? "Gone in the last audit" : v.cause ? `Due ${day(f.until)}${why && why.words.length ? `. Matched on ${why.words.map(w => `“${esc(w)}”`).join(", ")}` : v.by && v.by !== "code" ? `. Matched by ${esc(name(v.by))}` : ""}` : v.near.length > 1 ? "More than one is close" : `Test the page by ${day(f.until)}`}</small></span>${fx ? `<a class="btn sm" href="#fixes/${fx.id}">Open fix</a>` : ""}</div>
      ${edit ? `<label class="field">Change the match<select id="match" data-id="${v.id}"><option value="">None of these</option>${causes.map(c => { const k = B.core.causeKey(c); return `<option value="${esc(k)}" ${k === v.cause ? "selected" : ""}>${esc(c.title)}: ${esc(c.evidence[0].slice(0, 60))}</option>`; }).join("")}</select></label>` : ""}</div>
      ${v.messages.length ? `<div><h3>Sent</h3>${v.messages.map(m => `<div class="sent"><p>${esc(m.text)}</p><small>${esc(m.by)}, ${day(m.day)}</small></div>`).join("")}</div>` : ""}
      ${can && ["new", "fixed"].includes(st) && v.contact ? `<form data-form="reply" data-id="${v.id}" class="reply"><label class="field"><span>Answer</span><textarea id="reply" rows="6" maxlength="1500" data-id="${v.id}">${esc(text)}</textarea></label><div id="reply-check" aria-live="polite">${replyCheck(bad)}</div><div class="acts">${`<button class="btn primary" type="submit" id="reply-go" ${bad.length ? "disabled" : ""}>${ico("check")}Send</button>`}${ui.reply && ui.reply[0] === v.id ? btn("reply-reset", "Use the draft", 'type="button"') : ""}${btn("shut-open", "Close without an answer", `type="button" data-id="${v.id}"`, "plain")}</div></form>` : can && st !== "closed" ? `<div class="acts">${btn("shut-open", "Close", `data-id="${v.id}"`)}</div>` : ""}
      ${ui.open === "shut:" + v.id ? `<form class="well inline" data-form="shut" data-id="${v.id}"><label class="field">Reason<input id="shut-why" maxlength="300" autocomplete="off"></label>${btn("submit", "Close report", 'type="submit"', true)}${btn("cancel", "Cancel", 'type="button"')}</form>` : ""}
      ${v.closed ? `<p class="flag note">${ico("check")}<span>${esc(v.closed)}</span></p>` : ""}</div>`;
  }
  const replyCheck = bad => bad.length ? `<ul class="errors">${bad.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : badge("good", "Matches the audit", "shield-check");
  function tellSheet() {
    sheet("Report a barrier", `<form class="dlg" data-form="tell"><label class="field">Page<select id="v-path">${B.PATHS.map(p => `<option value="${esc(p)}" ${p === "/book" ? "selected" : ""}>${esc(title(p))}</option>`).join("")}</select></label><label class="field">How you use the site<select id="v-who"><option value="">Prefer not to say</option>${GROUPS.map(g => `<option value="${g}">${esc(PEOPLE[g])}</option>`).join("")}</select></label><label class="field">What happened<textarea id="v-text" rows="4" maxlength="2000"></textarea></label><label class="field">Email for the answer (optional)<input id="v-contact" type="email" maxlength="200" autocomplete="off"></label><p id="v-error" class="flag blocked" role="alert" hidden></p><div class="acts">${btn("submit", "Send", 'type="submit"', true)}</div></form>`);
  }

  // ---- history and settings -----------------------------------------------------------------------
  const narrow = matchMedia("(max-width:760px)"); narrow.addEventListener("change", () => { if (route().tab === "history") draw(); });
  const WHY = { baseline: "First audit", verify: "After the release", weekly: "Weekly audit", publish: "After a CMS change", merge: "After a merge" };
  const when = at => { const m = at.match(/(\d+) \w+ (\d+):(\d+)/); return +m[1] + (+m[2] + m[3] / 60) / 24; };
  function historyView() {
    const V = D.svc, runs = V.runs.slice().reverse(), last = runs[0], first = V.runs[0], through = j => GROUPS.filter(g => T.journey.every(s => j[s[0]][g] !== "blocked")).length, met = V.deadlines.filter(d => d.on_time).length;
    const grid = j => `<svg class="mini-j" viewBox="0 0 ${T.journey.length * 14} ${GROUPS.length * 8}" role="img" aria-label="${through(j)} of ${GROUPS.length} groups get through">${GROUPS.map((g, y) => T.journey.map((s, x) => `<rect class="${j[s[0]][g]}" x="${x * 14}" y="${y * 8}" width="12" height="6"/>`).join("")).join("")}</svg>`;
    const names = w => w.map((x, i) => i ? mid(WHO[x.who]) : WHO[x.who]), and = l => l.length > 1 ? l.slice(0, -1).join(", ") + " and " + l[l.length - 1] : l[0];
    const events = V.alerts.map(a => [when(a.raised_at), "bell", "blocked", `${esc(a.change.editor)} published ${esc(title(a.change.path))}`, `${esc(T.rules[a.new[0].rule][3])}. ${esc(and(names(a.worse)))} blocked from ${esc(a.raised_at)} to ${esc(a.resolved_at)}`])
      .concat(V.visitors.map(v => [when(v.at), "message-square", "accent", "A visitor reported it", `${esc(v.at)}. Answered ${esc(v.messages[0].at)}, told it was fixed ${esc(v.messages[1].at)}`]), V.exceptions.map(e => [when(e.decided_at), "flag", "", `Exception ${esc(e.status)}: ${esc(e.title)}`, `${esc(e.decided_at)}, ${esc(V.users[e.decided_by].name)}. ${esc(e.note)}`]), V.pulls.map(p => [when(p.merged_at), "git-merge", "ok", `#${p.number} ${esc(p.title)}`, `Merged ${esc(p.merged_at)}`]), V.statements.map(s => [when(s.signed_at), "pen-line", "accent", `Statement ${s.version} signed`, `${esc(s.signed_at)}. ${s.failing.length ? "Not met: " + s.failing.join(", ") : "No open failures"}`])).sort((a, b) => b[0] - a[0]);
    const pts = V.runs.map(r => ({ x: when(r.at), y: r.score, tip: `Score ${r.score}`, sub: `${r.at}, ${WHY[r.reason].toLowerCase()}` }));
    const week = V.digests[ui.week == null ? V.digests.length - 1 : ui.week];
    return `<div class="grid g4">${kpi("Score", last.score, `+${last.score - first.score}`, "good")}${kpi("Groups who can book", `${through(last.journey)}<small>of ${GROUPS.length}</small>`, `${through(first.journey)} at the start`, "good", "var(--good)")}${kpi("Alerts", V.alerts.length, V.alerts.every(a => a.resolved_at) ? "Resolved" : "Open", V.alerts.every(a => a.resolved_at) ? "good" : "bad", "var(--bad)")}${kpi("Deadlines met", `${met}<small>of ${V.deadlines.length}</small>`, V.deadlines.some(d => !d.closed) ? `${V.deadlines.filter(d => !d.closed).length} open` : "All closed", "good")}</div>
      <div class="grid side"><div class="stack"><section class="card"><div class="card-head">${chip("activity", "Score by audit")}</div>${chart({ id: "g-hist", w: narrow.matches ? 300 : 880, h: narrow.matches ? 170 : 220, max: 100, grid: [50, 100], color: "#a16207", points: pts, marks: pts.map(p => ({ x: p.x, y: p.y, r: 4 })), ticks: (narrow.matches ? [4, 14, 28] : [4, 9, 14, 21, 28]).map(d => ({ x: d === 4 ? pts[0].x : d === 28 ? pts[pts.length - 1].x : d + .3, t: `${d} Dec` })), label: `Score by audit: ${V.runs.map(r => r.score).join(", ")}` })}</section>
      <section class="card flush"><div class="card-head">${chip("scan-search", "Audits")}</div><table class="data keep"><thead><tr><th scope="col">Audit</th><th scope="col">Journey</th><th scope="col">Score</th><th scope="col">Changed</th></tr></thead><tbody>${runs.map(r => `<tr><th scope="row">${esc(r.at)}<small>${WHY[r.reason]}${r.pages ? ", " + esc(r.pages.map(title).join(", ")) : ""}</small></th><td>${grid(r.journey)}</td><td class="num">${r.score}</td><td>${r.new.length ? badge("bad", `${r.new.length} new`) : r.gone ? badge("good", `${r.gone} gone`) : '<span class="muted">None</span>'}</td></tr>`).join("")}</tbody></table></section></div>
      <div class="stack"><section class="card" aria-label="Weekly message"><div class="card-head">${chip("calendar-days", "Monday message")}<span class="end">${seg("week", Object.fromEntries(V.digests.map((d, i) => [i, day(d.id).split(" ")[0]])), String(V.digests.indexOf(week)), "Week")}</span></div><b class="week">${week.first === "Nothing is waiting" ? "Nothing is waiting" : esc(week.first)}</b><ul class="dots">${[`Score ${week.score}${week.score === week.was ? "" : `, was ${week.was}`}`, `${week.through} of ${week.groups} groups can book`].concat(week.lines).map(x => `<li>${esc(x)}</li>`).join("")}</ul></section>
      <section class="card flush"><div class="card-head">${chip("bell", "What happened")}</div><ul class="timeline">${events.map(e => `<li>${tile(e[1], e[2])}<b>${e[3]}</b><small>${e[4]}</small></li>`).join("")}</ul></section>
      <section class="card flush"><div class="card-head">${chip("calendar-days", "Deadlines")}</div><ul class="list">${V.deadlines.slice(0, ui.all ? 99 : 6).map(d => `<li><span class="grow"><b>${esc(d.title)}</b><small>Due ${esc(d.due)}</small></span>${d.closed ? badge(d.on_time ? "good" : "warn", esc(d.closed.replace(/^\w+ | \d\d:\d\d$/g, "")), "check") : badge("warn", "Open")}</li>`).join("")}</ul>${ui.all ? "" : `<div class="foot">${btn("all", `Show all ${V.deadlines.length}`, "", "sm")}</div>`}</section></div></div>`;
  }
  function settingsView(r) {
    const V = D.svc, E = D.evals, table = (label, icon, hs, rows, cls, extra) => `<section class="card flush"><div class="card-head">${chip(icon, label)}${extra || ""}</div><div class="scroll" tabindex="0" role="region" aria-label="${label}"><table class="data ${cls || ""}"><thead><tr>${hs.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map(c => `<tr>${c.map((x, i) => i ? `<td>${x}</td>` : `<th scope="row">${x}</th>`).join("")}</tr>`).join("")}</tbody></table></div></section>`;
    const ok = b => b ? badge("good", "Pass", "check") : badge("bad", "Fail", "x"), who = a => esc(V.users[a] ? V.users[a].name : a);
    const body = {
      evals: () => { const rows = [["Contrast maths", E.contrast.every(x => x.ok)], ["Bad drafts refused, good ones kept", E.drafts.every(x => x.ok)], ["Each fix clears its barrier and adds none", E.proofs.every(x => x.ok)], ["Visitor reports matched to the right barrier", E.visitors.every(x => x.ok)], ["False or vague answers to visitors refused", E.replies.every(x => x.ok)]].concat(E.gate.map(g => [`Gate: ${esc(g.title)}`, g.ok]), Object.keys(E.guardrails).map(k => [esc(k[0].toUpperCase() + k.slice(1)), E.guardrails[k]]));
        return `<div class="grid g3">${kpi("Planted barriers found", `${E.found}<small>of ${E.planted}</small>`, E.found === E.planted ? "All" : "", "good", "var(--good)")}${kpi("False alarms", E.extra.length, "Control pages", "")}${kpi("Checks passed", `${rows.filter(x => x[1]).length}<small>of ${rows.length}</small>`, "", "")}</div>` + table("Checks", "shield-check", ["Check", "Result"], rows.map(x => [x[0], ok(x[1])])); },
      jobs: () => table("Jobs", "activity", ["Job", "Done", "Retried"], V.kinds.map(k => [`<code>${esc(k.kind)}</code>`, k.done, k.retried ? badge("warn", k.retried) : "0"]), "keep") + (V.notable.length ? table("Failed once", "rotate-ccw", ["Job", "Error", "Attempts"], V.notable.map(j => [`${esc(j.kind)} ${esc(j.what)}<small>${esc(j.at)}</small>`, esc(j.error), j.attempts])) : ""),
      roles: () => table("Roles", "users", ["Action"].concat(V.roles.roles.map(esc)), Object.keys(V.roles.actions).map(a => [esc(a)].concat(V.roles.actions[a].map(y => y ? badge("good", "Yes", "check") : '<span class="muted">No</span>'))), "keep"),
      integrations: () => `<div class="grid g3">${V.integrations.map(i => `<section class="card stack" style="gap:14px"><div class="gone">${tile("plug", "accent")}<div class="grow"><h2>${esc(i.name)}</h2><small>${plural(i.calls, "call")}</small></div>${badge(i.mode === "mock" ? "" : "good", i.mode === "mock" ? "Simulated" : "Live")}</div><code class="muted">${i.env.map(esc).join(", ")}</code></section>`).join("")}</div>`,
      audit: () => table("Audit log", "file-text", ["When", "Who", "What", "Hash"], V.audit.filter(e => (e.at + who(e.actor) + e.action + e.target).toLowerCase().includes(ui.log.toLowerCase())).slice(0, 60).map(e => [esc(e.at), who(e.actor), `${esc(e.action)}<small>${esc(e.target)}</small>`, `<code>${esc(e.hash)}</code>`]), "", `${V.verify.ok ? badge("good", "Hash chain intact", "shield-check") : badge("bad", "Hash chain broken")}<label class="search end">${ico("search")}<span class="sr">Search the audit log</span><input id="find" placeholder="Search" autocomplete="off" value="${esc(ui.log)}"></label>`),
      logs: () => table("Logs", "code", ["Message", "Logger", "Detail"], V.logs.slice(-60).reverse().map(l => [esc(l.msg), esc(l.logger), `<code>${esc(Object.keys(l).filter(k => !["msg", "logger", "level"].includes(k)).map(k => k + "=" + l[k]).join(" "))}</code>`])),
    }[r.tab]();
    return head("Settings") + `<div>${tabs("settings", SETTINGS, r.tab, "Settings")}</div>` + body;
  }

  // ---- drawing ------------------------------------------------------------------------------------
  function chrome(r) {
    const n = { fixes: D.fixes.filter(f => B.mine(S, f)).length, gate: D.pulls.filter(p => !S.pulls[p.number].merged && B.gate(S, p.number).verdict !== "pass").length, visitors: S.voices.filter(voiceMine).length, report: role() === "a11y" ? Object.values(B.tested(S)).filter(m => m.stale).length : role() === "client" ? S.exceptions.filter(e => e.status === "proposed").length + (B.statement(S) === "ready" ? 1 : 0) : 0 };
    $("#nav").innerHTML = NAV.map(([k, l, i]) => `<a href="#${k === "pages" ? "lens/barriers/" : k}" ${k === r.v ? 'aria-current="page"' : ""}>${ico(i)}${l}${n[k] ? `<span class="n" aria-label="${n[k]} waiting">${n[k]}</span>` : ""}</a>`).join("");
    const p = D.team[S.who], open = ui.menu;
    const face = w => `<span class="avatar" aria-hidden="true">${esc(D.team[w].name.split(" ").map(x => x[0]).join(""))}</span>`;
    $("#menu").innerHTML = `<a class="demo-link" href="${REPO}">Demo data</a><button class="who" data-act="menu" id="menu-b" aria-expanded="${!!open}" aria-controls="menu-p" aria-label="${esc(p.name)}, switch person">${face(S.who)}<span class="name">${esc(p.name)}</span>${ico("chevron-down")}</button>
      <div id="menu-p" class="pop" ${open ? "" : "hidden"}>${Object.keys(D.team).map(w => `<button data-act="who" data-v="${w}" aria-pressed="${w === S.who}">${face(w)}<span>${esc(D.team[w].name)}<small>${esc(D.team[w].title)}</small></span></button>`).join("")}<hr><a href="#settings/evals">${ico("settings")}Settings</a><a href="${REPO}">${ico("code")}Source on GitHub</a><button data-act="reset">${ico("rotate-ccw")}Start over</button></div>`;
  }
  let last = "";
  function draw() {
    const r = route(), a = document.activeElement, keep = a && a.id ? "#" + CSS.escape(a.id) : a && a.dataset && a.dataset.act ? `[data-act="${a.dataset.act}"]` + ["v", "id", "k", "n", "i", "g", "p"].filter(k => a.dataset[k] != null).map(k => `[data-${k}="${CSS.escape(a.dataset[k])}"]`).join("") : null, sel = a && a.selectionStart;
    chrome(r);
    const here = r.v + ":" + (r.tab || r.id || "") + (r.sc || ""), scroll = $$(".scrolls").map(x => x.scrollTop);
    if (r.v === "pages") pagesView(r); else { sent = null; $("#view").innerHTML = { journey: journeyView, fixes: fixesView, gate: gateView, visitors: visitorsView, report: reportView, settings: settingsView }[r.v](r); }
    $$(".scrolls").forEach((x, i) => { x.scrollTop = scroll[i] || 0; });
    document.title = `${r.v === "pages" ? title(r.path) : { journey: "Booking journey", fixes: "Fixes", gate: "Gate", visitors: "Visitors", report: "Report", settings: "Settings" }[r.v]} | Curbcut`;
    $$(".seg").forEach(x => { const c = $("[aria-pressed=true],[aria-current]", x); if (c && x.scrollWidth > x.clientWidth) x.scrollLeft = c.offsetLeft - x.offsetLeft - 40; });
    if (keep) { const el = $(keep); if (el && el !== document.activeElement) { el.focus({ preventScroll: true }); if (sel != null && el.setSelectionRange) try { el.setSelectionRange(sel, sel); } catch (e) { /* not a text field */ } } }
    last = here;
  }

  const on = {
    skip: () => $("#view").focus(), undo() { const s = undo.pop(); if (s) { S = JSON.parse(s); save(); draw(); toast("Undone."); } },
    menu() { ui.menu = !ui.menu; draw(); }, who(b) { undo.push(JSON.stringify(S)); S = Object.assign({}, S, { who: b.dataset.v }); ui.menu = false; ui.open = null; ui.exc = null; ui.edit = null; save(); draw(); $("#menu-b").focus(); },
    reset() { undo.push(JSON.stringify(S)); S = B.fresh(); ui.menu = false; ui.edit = null; save(); draw(); toast("Back to the day of the audit.", true); },
    when(b) { ui.when = b.dataset.v; draw(); }, cell: b => openCell(b.dataset.g, b.dataset.p), close: () => $("#sheet").close(), many: b => run("many", b.dataset.what, b.dataset.ids.split(",")),
    lens(b) { const r = route(); ui.edit = null; stopTalking(); location.hash = lensHash(b.dataset.v, r.path); }, see(b) { ui.see = b.dataset.v; draw(); }, hot: b => hot(b.dataset.n, true), speak,
    pick(b) { const r = route(), shut = b.getAttribute("aria-expanded") === "true"; ui.pick[r.path] = shut ? "" : b.dataset.k; draw(); if (!shut) hot(b.dataset.n, true); },
    "own-example"() { ui.paste = { html: D.example, css: "" }; checkOwn(D.example, ""); }, "own-edit"() { ui.paste = { html: ui.own.html, css: ui.own.css }; stopTalking(); draw(); }, "own-back"() { ui.paste = null; draw(); },
    "own-save"() { const f = ui.own.fixed; download("your-page-fixed.html", "text/html", f.html); if (f.css !== ui.own.css) setTimeout(() => download("your-page-fixed.css", "text/css", f.css), 400); },
    "open-mine"() { ui.fixes = "mine"; location.hash = "#fixes"; },
    "order-edit"() { const r = route(); ui.edit = { path: r.path, list: S.orders[r.path].slice() }; draw(); }, "order-cancel"() { ui.edit = null; draw(); },
    move(b) { const l = ui.edit.list, i = +b.dataset.i, j = i + +b.dataset.d; [l[i], l[j]] = [l[j], l[i]]; draw(); const el = $(`#${b.dataset.d < 0 ? "up" : "dn"}-${j}`); if (el) (el.disabled ? $(`#${b.dataset.d < 0 ? "dn" : "up"}-${j}`) : el).focus(); },
    "order-save"() { const e = ui.edit; ui.edit = null; run("order", e.path, e.list); },
    filter(b) { ui.fixes = b.dataset.v; if (route().id) location.hash = "#fixes"; draw(); }, approve: b => run("approve", b.dataset.id), ship: b => run("ship", b.dataset.id), reopen: b => run("reopen", b.dataset.id), colour: b => run("colour", b.dataset.id, b.dataset.v),
    "reject-open"(b) { ui.open = "reject:" + b.dataset.id; draw(); $("#reason").focus(); }, cancel() { ui.open = null; draw(); },
    except(b) { ui.exc = b.dataset.key; ui.draft = { ground: "scheduled" }; ui.errors = []; if (route().tab === "exceptions") draw(); else location.hash = "#report/exceptions"; }, "exc-cancel"() { ui.exc = null; ui.errors = []; draw(); },
    suggest: b => run("suggest", +b.dataset.n, +b.dataset.i, b.dataset.kind), rebase: b => run("rebase", +b.dataset.n), merge: b => run("merge", +b.dataset.n),
    criteria(b) { ui.criteria = b.dataset.v; draw(); }, untest(b) { ui.testNote = null; run("record", b.dataset.sc, null); }, "test-page"(b) { ui.testPage = b.dataset.v; draw(); }, "axe-example": () => run("axe", D.axe), week(b) { ui.week = +b.dataset.v; draw(); },
    voices(b) { ui.voices = b.dataset.v; if (route().id) location.hash = "#visitors"; draw(); }, "tell-open": tellSheet, "reply-reset"() { ui.reply = null; draw(); }, "shut-open"(b) { ui.open = "shut:" + b.dataset.id; draw(); $("#shut-why").focus(); },
    accept: b => run("decide", b.dataset.id, true), decline: b => run("decide", b.dataset.id, false), withdraw: b => run("withdraw", b.dataset.id), ready: () => run("ready"), sign: () => run("sign"), all() { ui.all = true; draw(); },
    csv: () => download("conformance.csv", "text/csv", B.core.toCsv(B.report(S).rows)), html() { const r = B.report(S); download("accessibility-report.html", "text/html", B.core.toHtml(r.rows, r.doc, `Accessibility report: ${T.brand}`, `${T.domain}, ${B.core.longDate(D.today)}`)); },
  };
  const stopTalking = () => { if (ui.speaking) { ui.speaking = false; speechSynthesis.cancel(); } };
  const readDraft = () => { const v = id => ($("#x-" + id) || {}).value || ""; ui.exc = v("cause"); ui.draft = { ground: v("ground"), until: v("until"), reason: v("reason"), instead: v("instead"), fix_cost: +v("fix") || 0, run_cost: +v("run") || 0, funded: !!($("#x-funded") || {}).checked }; };
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-act]");
    if (b && b.dataset.act !== "submit" && on[b.dataset.act]) { if (b.tagName === "A") e.preventDefault(); on[b.dataset.act](b); }
    else if (ui.menu && !e.target.closest("#menu")) { ui.menu = false; chrome(route()); }
  });
  document.addEventListener("submit", e => {
    const f = e.target; e.preventDefault();
    if (f.dataset.form === "own") checkOwn($("#own-html").value, $("#own-css").value);
    if (f.dataset.form === "reject") { const id = f.dataset.id; if (run("reject", id, $("#reason").value)) { ui.open = null; draw(); } }
    if (f.dataset.form === "test") { const sc = f.dataset.sc; if (!e.submitter || !e.submitter.value) return; if (run("record", sc, e.submitter.value, $("#m-note").value)) { ui.testNote = null; if (route().sc) location.hash = "#report/tests/" + sc; } }
    if (f.dataset.form === "reply") { const id = f.dataset.id; if (run("reply", id, $("#reply").value)) { ui.reply = null; if (route().id !== id) location.hash = "#visitors/" + id; else draw(); } }
    if (f.dataset.form === "shut") { if (run("shut", f.dataset.id, $("#shut-why").value)) { ui.open = null; draw(); } }
    if (f.dataset.form === "tell") {
      const data = { path: $("#v-path").value, who: $("#v-who").value, text: $("#v-text").value, contact: $("#v-contact").value };
      try { B.up.check(data, D.web.pages); } catch (x) { const p = $("#v-error"); p.hidden = false; p.textContent = x.message; return; }
      $("#sheet").close(); if (run("tell", data)) { ui.voices = "open"; location.hash = "#visitors/" + S.voices[S.voices.length - 1].id; }
    }
    if (f.dataset.form === "exception") { readDraft(); const c = B.view(S).causes.find(x => B.core.causeKey(x) === ui.exc); if (run("propose", ui.draft, c)) { ui.exc = null; ui.errors = []; draw(); } }
  });
  document.addEventListener("change", e => {
    const t = e.target, r = route();
    if (t.id === "own-files") { ownFiles(t.files); t.value = ""; return; }
    if (t.id === "axe-file" && t.files[0]) { const f = t.files[0]; if (f.size > 5e6) return toast("Up to 5 MB at a time."); f.text().then(x => { let d; try { d = JSON.parse(x); } catch (e) { return toast("This file isn't JSON."); } run("axe", d); }); t.value = ""; return; }
    if (t.id === "match") { ui.reply = null; run("match", t.dataset.id, t.value); }
    if (t.id === "after") location.hash = lensHash(t.checked ? "after" : r.mode, r.path);
    if (t.id === "group") { ui.group = t.value; draw(); }
    if (t.id === "est") run("hours", t.dataset.id, t.value); if (t.id === "assign" && t.value) run("assign", t.dataset.id, t.value); if (t.id === "colour") run("colour", t.dataset.id, t.value);
    if (t.id === "block" || t.id === "pol-focus") run("policy", { block_at: $("#block").value, focus: $("#pol-focus").checked });
    if (t.dataset.must) { S = B.act(S, "planner", S.plan.hours, $$("[data-must]").filter(x => x.checked).map(x => x.dataset.must))[0]; save(); replan(); }
    if (t.id === "x-ground") { readDraft(); draw(); }
  });
  document.addEventListener("input", e => {
    const t = e.target;
    if (t.id === "own-html" || t.id === "own-css") ui.paste = { html: $("#own-html").value, css: $("#own-css").value };
    if (t.id === "hrs") { S = B.act(S, "planner", +t.value, S.plan.must)[0]; save(); replan(); }
    if (t.id === "m-note") ui.testNote = [t.form.dataset.sc, t.value];
    if (t.id === "reply") { const had = !!ui.reply; ui.reply = [t.dataset.id, t.value]; const v = B.voice(S, t.dataset.id), bad = B.up.problems(t.value, B.voiceFacts(S, v)); if (!had) draw(); else { $("#reply-check").innerHTML = replyCheck(bad); $("#reply-go").disabled = !!bad.length; } }
    if (t.id === "find") { ui.log = t.value; draw(); }
    if (t.id.startsWith("code-")) { clearTimeout(on.t); on.t = setTimeout(() => { // audit what is typed, and leave the field alone
      const edits = JSON.parse(JSON.stringify(S.pulls[t.dataset.n].edits)); edits[t.dataset.i].after = t.value;
      try { const next = B.act(S, "edits", +t.dataset.n, edits)[0]; undo.push(JSON.stringify(S)); S = next; save(); $("#verdict").innerHTML = gateResult(+t.dataset.n); const d = $$(".diff")[t.dataset.i]; d.outerHTML = diff(edits[t.dataset.i].before, t.value); chrome(route()); } catch (x) { toast(x.message); } }, 250); }
  });
  document.addEventListener("dragover", e => { if (route().own && e.dataTransfer.types.includes("Files")) e.preventDefault(); });
  document.addEventListener("drop", e => { if (route().own && e.dataTransfer.files.length) { e.preventDefault(); ownFiles(e.dataTransfer.files); } });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && ui.menu) { ui.menu = false; chrome(route()); $("#menu-b").focus(); } });
  // the value under the pointer on any chart
  document.addEventListener("pointermove", e => {
    const c = e.target.closest && e.target.closest("[data-chart]"); $$(".chart .tip").forEach(t => { if (t.parentNode !== c) t.remove(); }); if (!c) return;
    const box = $("svg", c).getBoundingClientRect(), x = (e.clientX - box.left) / box.width, p = JSON.parse(c.dataset.chart).reduce((a, b) => Math.abs(b[0] - x) < Math.abs(a[0] - x) ? b : a);
    let t = $(".tip", c); if (!t) { t = document.createElement("div"); t.className = "tip"; c.appendChild(t); }
    t.innerHTML = `${esc(p[2])}<small>${esc(p[3])}</small>`; t.style.left = Math.min(box.width - t.offsetWidth / 2, Math.max(t.offsetWidth / 2, p[0] * box.width)) + "px"; t.style.top = p[1] * box.height + "px";
  });
  addEventListener("hashchange", () => {
    if (location.hash === "#view") return; if (route().v !== last.split(":")[0]) toast(""); ui.menu = false; ui.open = null; if (route().v !== "report") { ui.exc = null; ui.errors = []; } if (route().v !== "pages") { stopTalking(); ui.edit = null; }
    const was = last; draw(); if (last !== was) { window.scrollTo(0, 0); $("#view").focus({ preventScroll: true }); }
  });
  draw();
})();
