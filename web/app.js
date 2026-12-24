/* The demo's screens. Every number on them comes from web/board.js, which audits the site again after
   each change; this file only draws and passes on what people do. */
(function () {
  "use strict";
  const B = window.Board, D = B.D, T = B.T, KEY = "curbcut-demo-2", REPO = "https://github.com/sibrahimpa1/accessibility-audit-agent";
  const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const PEOPLE = T.people, GROUPS = Object.keys(PEOPLE), IMPACT = { critical: "Blocks", serious: "Hard", moderate: "Friction", minor: "Friction" };
  const WORD = { blocked: "Blocked", hard: "Hard", friction: "Friction", ok: "Clear" }, CLS = { critical: "blocked", serious: "hard", moderate: "friction", minor: "friction" };
  const LENS = { barriers: "Barriers", sr: "Screen reader", keyboard: "Keyboard", lowvision: "Low vision" }, LENS_FOR = { "screen-reader": "sr", keyboard: "keyboard", "low-vision": "lowvision" };
  const NAV = [["journey", "Journey"], ["pages", "Pages"], ["fixes", "Fixes"], ["gate", "Gate"], ["report", "Report"], ["history", "History"]];
  const SETTINGS = { evals: "Evals", jobs: "Jobs", roles: "Roles", integrations: "Integrations", audit: "Audit log", logs: "Logs" };
  const SEE = { mild: "Blurred", faded: "Faded", zoom: "Zoomed 200%" };

  let stored = null; try { stored = localStorage.getItem(KEY); } catch (e) { /* storage is off */ }
  let S = (stored && B.load(stored)) || B.fresh();
  const undo = [], ui = { when: "now", fixes: "open", group: "", criteria: "all", see: "mild", exc: null, open: null, edit: null, errors: [], draft: {}, log: "" };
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
      return { v: "pages", mode: mode === "after" ? "barriers" : mode, after: mode === "after", path: D.web.pages[path] ? path : "/" };
    }
    if (v === "fixes" || v === "queue" || v === "barriers") return { v: "fixes", id: B.fixById[a] ? a : null };
    if (v === "gate") return { v, id: B.pullBy[a] ? +a : D.pulls[0].number, picked: !!B.pullBy[a] };
    if (v === "report") return { v, tab: ["conformance", "exceptions", "statement"].includes(a) ? a : "conformance" };
    if (v === "history" || v === "monitor") return { v: "history" };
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
  const MARK = { blocked: '<rect x="2" y="2" width="20" height="20"/><path d="M6 12h12" stroke="#fff" stroke-width="4"/>', hard: '<path d="M12 1.5 23 21.5H1z"/><path d="M12 9v5M12 16.5v2" stroke="#fff" stroke-width="2.4"/>',
    friction: '<path d="M12 2 22 12 12 22 2 12z"/>', ok: '<circle cx="12" cy="12" r="7" fill="#fff" stroke="currentColor" stroke-width="4"/>' };
  const mark = s => `<svg class="mark ${s}" viewBox="0 0 24 24" aria-hidden="true" fill="currentColor">${MARK[s]}</svg>`;
  const impact = i => `<span class="imp">${mark(CLS[i])}${IMPACT[i]}</span>`;
  const btn = (act, label, attrs, main) => `<button class="${main ? "btn" : "btn quiet"}" data-act="${act}" ${attrs || ""}>${label}</button>`;
  const seg = (act, items, on, label) => `<div class="seg" role="group" aria-label="${label}">${Object.keys(items).map(k => `<button data-act="${act}" data-v="${k}" aria-pressed="${k === on}">${items[k]}</button>`).join("")}</div>`;
  const tabs = (base, items, on, label) => `<nav class="tabs" aria-label="${label}">${Object.keys(items).map(k => `<a href="#${base}/${k}" ${k === on ? 'aria-current="page"' : ""}>${items[k]}</a>`).join("")}</nav>`;
  const head = (h, right) => `<div class="head"><h1>${h}</h1>${right || ""}</div>`;
  const pages = ps => ps.length === B.PATHS.length ? "Every page" : ps.map(title).join(", ");
  /* One line of source, with what changed marked. */
  function diff(a, b) {
    const side = (from, to, tag) => { const t = B.cut(from); let out = "", at = 0; B.hunks(t, B.cut(to)).forEach(h => { const gone = t.slice(h[0], h[1]).join(""); out += esc(t.slice(at, h[0]).join("")) + (gone ? `<${tag}>${esc(gone)}</${tag}>` : ""); at = h[1]; }); return out + esc(t.slice(at).join("")); };
    return `<pre class="diff"><code><span class="sr">Before: </span>${side(a, b, "del")}</code><code><span class="sr">After: </span>${side(b, a, "ins")}</code></pre>`;
  }

  // ---- frames -------------------------------------------------------------------------------------
  const FRAME = "#cc-layer{position:absolute;inset:0 auto auto 0;pointer-events:none;z-index:9}#cc-layer svg{position:absolute;left:0;top:0;fill:none;stroke:#1b1c1e;stroke-width:2;stroke-dasharray:5 4}" +
    ".cc-m{position:absolute;border:2px solid currentColor;border-radius:3px;box-shadow:0 0 0 1px #fff}.cc-m.hot{outline:5px solid #ffcd00}.cc-m.blocked,.cc-b.blocked{color:#b3123f}.cc-m.hard,.cc-b.hard{color:#a14a00}.cc-m.friction,.cc-b.friction{color:#5d5d12}.cc-m.stop{color:#1b1c1e;opacity:.55}" +
    ".cc-b{position:absolute;transform:translate(-50%,-50%);pointer-events:auto;min-width:24px;height:24px;padding:0 5px;border:2px solid #fff;border-radius:3px;background:currentColor;font:700 13px/1 system-ui;white-space:nowrap;cursor:pointer}.cc-b::first-line{color:#fff}.cc-b.stop{color:#1b1c1e;border-radius:12px}";
  function doc(web, path, live) {
    let h = B.core.numbered(web.pages[path]).replace(/<link [^>]*href="\/site\.css"[^>]*>/, "").replace(/src="(\/[^"]+)"/g, (m, p) => D.img[p] ? `src="${D.img[p]}"` : "").replace(/<meta [^>]*name="viewport"[^>]*>/, "");
    h = h.replace("</head>", () => `<style>${D.present}\n${web.css}${live ? FRAME : ""}</style></head>`);
    return live ? h.replace("</body>", () => `<script>${D.frame}</` + "script></body>") : h;
  }
  const thumb = (web, path) => `<span class="thumb"><iframe tabindex="-1" aria-hidden="true" title="" sandbox="" srcdoc="${esc(doc(web, path))}"></iframe></span>`;

  // ---- journey ------------------------------------------------------------------------------------
  const ends = (journey, g) => journey.find(s => s.people[g].status === "blocked");
  function journeyView() {
    const p = B.plan(S), v = ui.when === "audit" ? B.base() : ui.when === "release" ? B.planned(S, p.order) : B.view(S), done = v.journey;
    const row = g => {
      const end = ends(done, g); let past = false;
      return `<tr><th scope="row">${esc(PEOPLE[g])}</th>` + done.map((s, i) => {
        const st = s.people[g].status, cls = `${past ? "past" : ""} ${st === "blocked" && !past ? "stop" : ""}`; if (st === "blocked") past = true;
        return `<td class="${cls}"><button data-act="cell" data-g="${g}" data-p="${esc(s.path)}" aria-label="${esc(PEOPLE[g])}, ${esc(s.label)}: ${WORD[st]}">${mark(st)}<span>${WORD[st]}</span></button></td>`;
      }).join("") + `<td class="end ${end ? "no" : "yes"}">${end ? "Stopped" : "Through"}</td></tr>`;
    };
    const through = GROUPS.filter(g => !ends(done, g)).length;
    return head("Booking journey", seg("when", { audit: "4 Dec audit", now: "Now", release: "After release" }, ui.when, "Which version of the site")) +
      `<div class="cols planner"><section class="sheet route" aria-label="Journey by people"><p class="sum"><b>${through} of ${GROUPS.length}</b> groups get through. Score <b>${v.score}</b>.</p>
      <table><thead><tr><td></td>${done.map(s => `<th scope="col"><a href="${lensHash("barriers", s.path)}">${thumb(v.web, s.path)}${esc(s.label)}</a></th>`).join("")}<td></td></tr></thead><tbody>${GROUPS.map(row).join("")}</tbody></table></section>
      <section class="sheet plan" aria-labelledby="plan-h">${planner(p)}</section></div>`;
  }
  function planner(p) {
    const left = D.fixes.filter(f => !["shipped", "rejected", "cleared"].includes(B.status(S, f)));
    if (!left.length) return '<h2 id="plan-h">Next release</h2><p class="empty">Every fix is shipped.</p>';
    const marks = p.marks.slice(), items = []; let h = 0;
    const flush = n => { while (marks.length && marks[0].after <= n) { const m = marks.shift(); if (m.at) items.push(`<li class="goal">${mark("ok")}<span>${esc(WHO[m.group])} ${m.level === 2 ? "get through easily" : "get through"}</span><span class="num">${m.at} h</span></li>`); } };
    flush(0);
    p.order.forEach((id, i) => { const f = B.fixById[id], st = B.status(S, f); h += S.fx[id].hours; items.push(`<li><a href="#fixes/${id}">${esc(f.title)}</a><span class="soft">${STATUS(f, st)}</span><span class="num">${S.fx[id].hours} h</span></li>`); flush(i + 1); });
    const can = p.order.filter(id => B.mine(S, B.fixById[id]) && !["unassigned"].includes(B.status(S, B.fixById[id])));
    const what = role() === "dev" ? ["ship", "Ship"] : ["approve", "Approve"];
    return `<h2 id="plan-h">Next release</h2><div class="hours"><label for="hrs">Hours</label><input type="range" id="hrs" min="0" max="40" step="0.5" value="${S.plan.hours}"><output for="hrs">${S.plan.hours} h</output></div>
      <details ${ui.must ? "open" : ""} id="must"><summary>Must get through${S.plan.must.length ? `: ${S.plan.must.map(g => PEOPLE[g]).join(", ")}` : ""}</summary><div class="checks">${GROUPS.map(g => `<label><input type="checkbox" data-must="${g}" id="must-${g}" ${S.plan.must.includes(g) ? "checked" : ""}>${esc(PEOPLE[g])}</label>`).join("")}</div></details><div id="plan-rest">
      ${items.length ? `<ol class="steps">${items.join("")}</ol>` : '<p class="empty">Nothing fits in these hours.</p>'}
      ${p.next ? `<p class="soft next">${p.next.hours} h more lets ${esc(mid(WHO[p.next.group]))} through.</p>` : ""}
      ${can.length ? btn("many", `${what[1]} ${plural(can.length, "fix")}`, `data-what="${what[0]}" data-ids="${can.join(",")}"`, true) : ""}</div>`;
  }
  /* Moving the slider redraws around it: a replaced slider would drop the drag, a replaced thumbnail would flash. */
  function replan() {
    const t = document.createElement("template"); t.innerHTML = journeyView();
    [".sum", ".route tbody", "#plan-rest", "#must summary", ".hours output"].forEach(q => { $(q).innerHTML = $(q, t.content).innerHTML; });
    const next = $$(".thumb iframe", t.content); $$(".thumb iframe").forEach((f, i) => { const d = next[i].getAttribute("srcdoc"); if (f.getAttribute("srcdoc") !== d) f.srcdoc = d; });
  }
  function STATUS(f, st) {
    st = st || B.status(S, f);
    if (st === "waiting") return "Needs " + B.lacks(S, f).map(r => ({ a11y: "lead", brand: "brand" }[r])).join(" and ");
    return { ready: "Ready to ship", shipped: `Merged #${S.fx[f.id].pr}`, rejected: "Rejected", cleared: "No longer needed", unassigned: "Not assigned", assigned: S.fx[f.id].assignee }[st];
  }
  function openCell(g, path) {
    const v = ui.when === "audit" ? B.base() : ui.when === "release" ? B.planned(S, B.plan(S).order) : B.view(S), hits = v.causes.filter(c => c.people.includes(g) && c.pages.includes(path));
    sheet(`${WHO[g]}: ${T.journey.find(j => j[0] === path)[1]}`, hits.length ? `<ul class="rows">${hits.map(c => { const f = B.fixFor(S, B.core.causeKey(c)); return `<li>${impact(c.impact)}<span class="grow">${esc(c.title)}<small>${esc(c.evidence[0])}</small></span>${f ? `<a href="#fixes/${f.id}">Fix</a>` : ""}</li>`; }).join("")}</ul>` : '<p class="empty">No barriers found here.</p>',
      `<a class="btn quiet" href="${lensHash(LENS_FOR[g] || "barriers", path)}">Open the page</a>`);
  }
  function sheet(h, body, foot) {
    let d = $("#sheet"); if (!d) { d = document.createElement("dialog"); d.id = "sheet"; document.body.appendChild(d); d.addEventListener("click", e => { if (e.target === d || e.target.closest("a")) d.close(); }); }
    d.setAttribute("aria-labelledby", "sheet-h"); d.innerHTML = `<div class="in"><div class="head"><h2 id="sheet-h">${esc(h)}</h2>${btn("close", "Close")}</div>${body}${foot ? `<div class="acts">${foot}</div>` : ""}</div>`; d.showModal();
  }

  // ---- pages --------------------------------------------------------------------------------------
  function pageParts(r) {
    const v = r.after ? B.allFixed(S) : B.view(S), fs = v.findings.filter(f => f.path === r.path), root = v.roots[r.path];
    let marks = [], side = "", path = false;
    const groups = []; fs.forEach(f => { const k = f.rule + "|" + f.sig; let g = groups.find(x => x.k === k); if (!g) groups.push(g = { k, f, nodes: [] }); g.nodes.push(f.node); });
    groups.sort((a, b) => a.nodes[0] - b.nodes[0]);
    const rows = list => list.length ? `<ol class="rows">${list.map(g => { const fx = B.fixFor(S, g.k); return `<li data-n="${g.nodes[0]}"><button class="pin ${CLS[g.f.impact]}" data-act="hot" data-n="${g.nodes[0]}" aria-label="Show ${groups.indexOf(g) + 1} on the page">${groups.indexOf(g) + 1}</button><span class="grow">${esc(T.rules[g.f.rule][3])}<small>${esc(g.f.evidence)}</small></span>${fx && !r.after ? `<a href="#fixes/${fx.id}">Fix</a>` : ""}</li>`; }).join("")}</ol>` : '<p class="empty">No barriers found.</p>';
    const pins = list => list.forEach(g => g.nodes.forEach((n, i) => {
      const same = marks.find(m => m.n === n), no = i ? null : String(groups.indexOf(g) + 1);
      if (same) { if (no) same.label = same.label ? same.label + ", " + no : no; } else marks.push({ n, cls: CLS[g.f.impact], label: no });
    }));
    if (r.mode === "sr") {
      const lines = B.core.screenReader(root, fs);
      side = `<div class="bar">${btn("speak", ui.speaking ? "Stop" : "Listen", 'id="speak"')}</div><ol class="said">${lines.map(l => `<li><button data-act="hot" data-n="${l.node}" class="${l.kind}${l.rules.length ? " bad" : ""}">${esc(l.say)}${l.rules.length ? `<small>${esc(T.rules[l.rules[0]][3])}</small>` : ""}</button></li>`).join("")}</ol>`;
      marks = lines.filter(l => l.rules.length).map(l => ({ n: l.node, cls: CLS[T.rules[l.rules[0]][2]], label: null }));
    } else if (r.mode === "keyboard") {
      path = true; const [on, off] = B.core.stops(root), want = S.orders[r.path], draft = ui.edit && ui.edit.path === r.path ? ui.edit.list : null;
      const issues = want ? B.core.orderDiff(want, root) : [], bad = Object.fromEntries(issues.map(i => [i.key, i]));
      marks = on.map((s, i) => ({ n: s.node, cls: s.silent || !s.named ? "hard" : "stop", label: String(i + 1), stop: 1 })).concat(off.map(s => ({ n: s.node, cls: "blocked", label: "–" })));
      const why = s => [bad[s.key] && bad[s.key].kind === "moved" ? (bad[s.key].after ? `Expected after ${bad[s.key].after}` : "Expected first") : "", !s.named ? "No name" : "", !s.visible ? "No visible focus" : "", s.silent ? "Hidden from screen readers" : ""].filter(Boolean).join(". ");
      side = draft ? `<ol class="stops edit">${draft.map((s, i) => `<li><span class="n">${i + 1}</span><span class="grow">${esc(s.label)}</span><button class="mini" data-act="move" data-i="${i}" data-d="-1" id="up-${i}" aria-label="Move ${esc(s.label)} up" ${i ? "" : "disabled"}>↑</button><button class="mini" data-act="move" data-i="${i}" data-d="1" id="dn-${i}" aria-label="Move ${esc(s.label)} down" ${i < draft.length - 1 ? "" : "disabled"}>↓</button></li>`).join("")}</ol><div class="acts">${btn("order-save", "Save expected order", "", true)}${btn("order-cancel", "Cancel")}</div>`
        : `${want ? `<div class="bar"><span class="soft">${issues.length ? plural(issues.length, "difference") + " from the expected order" : "Matches the expected order"}</span>${role() === "a11y" && !r.after ? btn("order-edit", "Edit order") : ""}</div>` : ""}
        ${issues.filter(i => i.kind === "missing").map(i => `<p class="flag">${mark("blocked")}<span>${esc(i.label)} can't be reached with Tab</span></p>`).join("") || off.map(s => `<p class="flag">${mark("blocked")}<span>${esc(s.label)} can't be reached with Tab</span></p>`).join("")}
        <ol class="stops">${on.map((s, i) => `<li><button data-act="hot" data-n="${s.node}"><span class="n">${i + 1}</span><span class="grow">${esc(s.label)}${why(s) ? `<small class="warn">${esc(why(s))}</small>` : ""}</span></button></li>`).join("")}</ol>`;
    } else if (r.mode === "lowvision") {
      const list = groups.filter(g => ["color-contrast", "focus-visible", "meta-viewport"].includes(g.f.rule)); pins(list);
      side = `<div class="bar">${seg("see", SEE, ui.see, "Kind of low vision")}</div>${rows(list)}`;
    } else { pins(groups); side = rows(groups); }
    return { v, marks, side, path };
  }
  let sent = null;
  function pagesView(r) {
    const p = pageParts(r), key = JSON.stringify([r.path, r.after, S.ops, r.after ? S.fx : 0]), old = $("#lens"), counts = B.view(S);
    const nav = B.PATHS.map(x => { const n = new Set(counts.findings.filter(f => f.path === x).map(f => f.rule + f.sig)).size; return `<a href="${lensHash(r.after ? "after" : r.mode, x)}" ${x === r.path ? 'aria-current="page"' : ""}><span>${esc(title(x))}</span><span class="num">${n || ""}</span></a>`; }).join("");
    const top = `<h1>${esc(title(r.path))}</h1><label class="pick"><span class="sr">Page</span><select id="page-pick">${B.PATHS.map(x => `<option value="${esc(x)}" ${x === r.path ? "selected" : ""}>${esc(title(x))}</option>`).join("")}</select></label>${seg("lens", LENS, r.mode, "Lens")}<label class="switch"><input type="checkbox" id="after" ${r.after ? "checked" : ""}>All fixes applied</label>`;
    sent = p;
    if (old && old.dataset.key === key) { $("#lens-top").innerHTML = top; $("#lens-nav").innerHTML = nav; $("#lens-side").innerHTML = p.side; send(); }
    else $("#view").innerHTML = `<div class="lens" id="lens"><div class="head" id="lens-top">${top}</div><nav class="sheet list" id="lens-nav" aria-label="Pages">${nav}</nav><div class="sheet screen"><iframe id="frame" title="${esc(title(r.path))}, as audited" sandbox="allow-scripts"></iframe></div><section class="sheet side" id="lens-side" aria-label="Findings">${p.side}</section></div>`;
    if (!old || old.dataset.key !== key) { $("#lens").dataset.key = key; $("#frame").srcdoc = doc(p.v.web, r.path, true); }
    $(".screen").className = "sheet screen " + (r.mode === "lowvision" ? ui.see : "");
  }
  const send = () => { const f = $("#frame"); if (f && sent && f.contentWindow) f.contentWindow.postMessage({ cc: "marks", marks: sent.marks, path: sent.path }, "*"); };
  const hot = (n, scroll) => { const f = $("#frame"); if (f) f.contentWindow.postMessage({ cc: "hot", n: +n, scroll }, "*"); };
  addEventListener("message", e => {
    const f = $("#frame"), d = e.data || {}; if (!f || e.source !== f.contentWindow) return;
    if (d.cc === "ready") send();
    if (d.cc === "nav" && typeof d.href === "string") { const r = route(); if (Object.prototype.hasOwnProperty.call(D.web.pages, d.href)) location.hash = lensHash(r.after ? "after" : r.mode, d.href); }
    if (d.cc === "pick") { hot(d.n, false); const el = $(`#lens-side [data-act="hot"][data-n="${Number(d.n)}"]`); if (el) el.focus(); }
  });
  function speak() {
    if (!window.speechSynthesis) return toast("This browser can't read aloud.");
    if (ui.speaking) { ui.speaking = false; speechSynthesis.cancel(); return draw(); }
    ui.speaking = true; draw();
    const lines = $$("#lens-side .said button"); lines.forEach((b, i) => { const u = new SpeechSynthesisUtterance(b.firstChild.textContent); u.lang = "en"; u.onstart = () => { hot(b.dataset.n, true); }; if (i === lines.length - 1) u.onend = () => { ui.speaking = false; if (route().v === "pages") draw(); }; speechSynthesis.speak(u); });
  }

  // ---- fixes --------------------------------------------------------------------------------------
  const FILTER = { mine: "For you", open: "Open", done: "Done" };
  function fixList() {
    const w = { critical: 0, serious: 1, moderate: 2, minor: 3 }, done = s => ["shipped", "cleared", "rejected"].includes(s);
    return D.fixes.filter(f => (ui.fixes === "mine" ? B.mine(S, f) : ui.fixes === "done" ? done(B.status(S, f)) : !done(B.status(S, f))) && (!ui.group || T.rules[f.rule][5].includes(ui.group))).sort((a, b) => w[a.impact] - w[b.impact]);
  }
  function fixesView(r) {
    const list = fixList(), f = r.id ? B.fixById[r.id] : list[0], orphans = B.view(S).causes.filter(c => !B.fixFor(S, B.core.causeKey(c)));
    return head("Fixes", `${seg("filter", FILTER, ui.fixes, "Which fixes")}<label class="pick wide"><span class="sr">People</span><select id="group"><option value="">Everyone</option>${GROUPS.map(g => `<option value="${g}" ${g === ui.group ? "selected" : ""}>${esc(PEOPLE[g])}</option>`).join("")}</select></label>`) +
      `<div class="cols listing ${r.id ? "picked" : ""}"><nav class="sheet list" aria-label="Fixes">${list.map(x => `<a href="#fixes/${x.id}" ${f && x.id === f.id ? 'aria-current="page"' : ""}>${mark(CLS[x.impact])}<span class="grow">${esc(x.title)}<small>${esc(STATUS(x))}</small></span></a>`).join("") || `<p class="empty">${ui.fixes === "mine" ? "Nothing is waiting for you." : "Nothing here."}</p>`}
      ${ui.fixes === "open" && orphans.length ? `<h2>Without a fix</h2>${orphans.map(c => `<div class="row">${mark(CLS[c.impact])}<span class="grow">${esc(c.title)}<small>${esc(pages(c.pages))}</small></span></div>`).join("")}` : ""}</nav>
      <section class="sheet detail" aria-label="Fix">${f ? fixDetail(f) : '<p class="empty">Choose a fix.</p>'}</section></div>`;
  }
  function fixDetail(f) {
    const st = B.status(S, f), me = S.fx[f.id], live = !["shipped", "cleared"].includes(st), cs = B.view(S).causes.filter(c => (B.fixFor(S, B.core.causeKey(c)) || {}).id === f.id), rl = role(), id = `data-id="${f.id}"`;
    const ops = live && !f.ticket ? B.fixOps(S, f) : f.ops, colour = f.swatch && B.colourOf(S, f), acts = [];
    if (live && !me.rejected) {
      if (!f.ticket && f.approvals.includes(rl) && !me.ok[rl]) acts.push(btn("approve", "Approve", id, true));
      if (rl === "dev" && (st === "ready" || st === "assigned")) acts.push(btn("ship", f.ticket ? "Add captions file" : "Ship", id, true));
      if (rl === "a11y" && cs.length) acts.push(btn("except", "Request exception", `data-key="${esc(B.core.causeKey(cs[0]))}"`));
      if (!f.ticket && rl !== "client") acts.push(btn("reject-open", "Reject", id));
    }
    if (me.rejected && rl !== "client") acts.push(btn("reopen", "Reopen", id, true));
    const swatches = f.swatch && live ? `<h3>Colour</h3><div class="swatches">${f.swatch.options.concat(f.swatch.options.some(o => o.color === colour) ? [] : [{ color: colour }]).map(o => `<button data-act="colour" ${id} data-v="${esc(o.color)}" id="sw-${esc(o.color.slice(1))}" aria-pressed="${o.color === colour}" ${rl === "brand" ? "" : "disabled"}><span class="demo" style="color:${esc(o.color)};background:${esc(f.swatch.bgs[0])}">Aa</span>${esc(o.color)}<small>${Math.min(...f.swatch.bgs.map(b => B.core.contrast(o.color, b))).toFixed(2)}:1</small></button>`).join("")}${rl === "brand" ? `<label class="any">Other<input type="color" id="colour" data-id="${f.id}" value="${esc(colour)}"></label>` : ""}</div>` : "";
    const d = f.draft, draft = d ? `<h3>Text</h3><p class="quote">${esc(d.used)}</p>${d.problems.length ? `<p class="flag">${mark("hard")}<span>The model's draft was refused: “${esc(d.text)}” ${esc(d.problems.join("; "))}.</span></p>` : ""}` : "";
    return `<a class="back" href="#fixes">All fixes</a><h2>${esc(f.swatch ? f.title.replace(f.swatch.after, colour) : f.title)}</h2>
      <dl class="facts"><div><dt>Impact</dt><dd>${impact(f.impact)}</dd></div><div><dt>WCAG</dt><dd>${f.sc}</dd></div><div><dt>Pages</dt><dd>${esc(pages(f.pages))}</dd></div><div><dt>Status</dt><dd>${esc(STATUS(f, st))}</dd></div>
      ${live && cs.length ? `<div><dt>Due</dt><dd>${day(B.due(S, cs[0]))}</dd></div>` : ""}<div><dt><label for="est">Hours</label></dt><dd>${live && ["a11y", "dev"].includes(rl) ? `<input id="est" type="number" min="0.5" max="80" step="0.5" value="${me.hours}" data-id="${f.id}">` : me.hours}</dd></div></dl>
      ${me.rejected ? `<p class="flag">${mark("friction")}<span>${esc(name(me.rejected.by))}: ${esc(me.rejected.reason)}</span></p>` : ""}
      ${swatches}${draft}${f.ticket ? `<p>The video needs a captions file made from its spoken audio (2:10).</p>${live && rl === "a11y" ? `<label class="field">Assign to<select id="assign" data-id="${f.id}"><option value="">Choose</option>${["Harbour Media (captions vendor)", "Leo Hart", "Tom Becker"].map(x => `<option ${x === me.assignee ? "selected" : ""}>${x}</option>`).join("")}</select></label>` : ""}` : `<h3>Change</h3>${ops.map((o, i) => `<div class="file">${esc(f.files[i] || f.files[0])}</div>${diff(o[o.length - 2], o[o.length - 1])}`).join("")}`}
      ${ui.open === "reject:" + f.id ? `<form class="inline" data-form="reject" ${id}><label class="field">Reason<input id="reason" maxlength="500" autocomplete="off"></label>${btn("submit", "Reject", 'type="submit"', true)}${btn("cancel", "Cancel", 'type="button"')}</form>` : acts.length ? `<div class="acts">${acts.join("")}</div>` : ""}
      <p class="see">${f.pages.slice(0, 1).map(p => `<a href="${lensHash("barriers", p)}">See it on ${esc(title(p))}</a>`).join("")}</p>`;
  }

  // ---- gate ---------------------------------------------------------------------------------------
  const VERDICT = { pass: ["ok", "Passes"], fail: ["blocked", "Blocked"], conflict: ["friction", "Needs an update from main"] };
  function gateView(r) {
    const pol = S.policy, lead = role() === "a11y", p = B.pullBy[r.id];
    return head("Pull request gate", `<label class="pick wide">Block at<select id="block" ${lead ? "" : "disabled"}>${Object.keys(IMPACT).map(k => `<option ${k === pol.block_at ? "selected" : ""}>${k}</option>`).join("")}</select></label><label class="switch"><input type="checkbox" id="pol-focus" ${pol.focus ? "checked" : ""} ${lead ? "" : "disabled"}>Focus order</label>`) +
      `<div class="cols listing ${r.picked ? "picked" : ""}"><nav class="sheet list" aria-label="Pull requests">${D.pulls.map(x => { const v = S.pulls[x.number].merged ? null : B.gate(S, x.number).verdict; return `<a href="#gate/${x.number}" ${x.number === r.id ? 'aria-current="page"' : ""}>${mark(v ? VERDICT[v][0] : "ok")}<span class="grow">${esc(x.title)}<small>#${x.number} ${esc(x.author)}. ${v ? VERDICT[v][1] : "Merged"}</small></span></a>`; }).join("")}</nav>
      <section class="sheet detail" aria-label="Pull request"><a class="back" href="#gate">All pull requests</a><h2>${esc(p.title)}</h2><p class="soft">#${p.number} by ${esc(p.author)}, ${esc(p.branch)}, ${day(p.opened)}</p>
      <div id="verdict">${gateResult(p.number)}</div>${gateCode(p.number)}</section></div>`;
  }
  function gateResult(n) {
    if (S.pulls[n].merged) return `<p class="verdict">${mark("ok")}Merged</p>`;
    const r = B.gate(S, n), w = VERDICT[r.verdict], can = role() !== "client";
    const fix = (s, i, kind) => s && can ? btn("suggest", esc(s.text), `data-n="${n}" data-i="${i}" data-kind="${kind}"`) : "";
    const items = r.items.map((x, i) => `<li>${impact(x.impact)}<span class="grow">${esc(x.title)}<small>${esc(x.component)}, ${x.pages.length === B.PATHS.length ? "every page" : esc(x.pages.map(title).join(", "))}. ${esc(x.evidence)}${x.was ? `. Was ${esc(x.was.split(" ")[0])}` : ""}</small>${x.excepted ? "<small>Covered by an exception</small>" : !x.blocks ? "<small>Below the policy, so it doesn't block</small>" : ""}</span>${fix(x.suggestion, i, "items")}</li>`)
      .concat(r.focus.map((o, i) => `<li>${`<span class="imp">${mark(o.blocks ? "blocked" : "friction")}Focus</span>`}<span class="grow">Focus order changes on ${esc(title(o.path))}<small>${o.changes.map(c => c.kind === "missing" ? `${esc(c.label)} can't be reached` : `${esc(c.label)} should come ${c.after ? "after " + esc(c.after) : "first"}`).join(". ")}</small></span>${fix(o.suggestion, i, "focus")}</li>`));
    const moves = r.journey.map(m => `<li>${mark(m.to)}<span class="grow">${esc(PEOPLE[m.who])}, ${esc(m.step)}: ${WORD[m.from].toLowerCase()} to ${WORD[m.to].toLowerCase()}</span></li>`);
    const btns = [r.verdict === "conflict" && can ? btn("rebase", "Update from main", `data-n="${n}"`, true) : "", role() === "dev" && r.verdict !== "conflict" ? btn("merge", "Merge", `data-n="${n}" ${r.verdict === "pass" ? "" : "disabled"}`, true) : ""].join("");
    return `<p class="verdict">${mark(w[0])}${w[1]}${r.why ? `<span class="soft">${esc(r.why)}</span>` : ""}</p>${items.length ? `<ul class="rows">${items.join("")}</ul>` : ""}${moves.length ? `<h3>On the journey</h3><ul class="rows tight">${moves.join("")}</ul>` : ""}
      ${r.verdict !== "conflict" ? `<p class="soft">${plural(r.carried, "older barrier")} on main ${r.carried === 1 ? "doesn't" : "don't"} count against it.${r.fixed.length ? ` It also fixes ${r.fixed.length}.` : ""}</p>` : ""}${btns ? `<div class="acts">${btns}</div>` : ""}`;
  }
  const gateCode = n => `<h3>Change</h3>${S.pulls[n].edits.map((e, i) => `<div class="file">${e.file === "css" ? "site.css" : esc(e.file)}</div>${diff(e.before, e.after)}${S.pulls[n].merged || role() === "client" ? "" : `<label class="field">New code<textarea id="code-${i}" data-n="${n}" data-i="${i}" spellcheck="false" rows="${Math.min(8, 2 + Math.ceil(e.after.length / 70))}">${esc(e.after)}</textarea></label>`}`).join("")}`;

  // ---- report -------------------------------------------------------------------------------------
  const STAND = { "Does not support": "blocked", "Partially supports": "hard", Supports: "ok", "Automated checks pass": "ok", "Not evaluated": "friction", "Not applicable": "ok" };
  function reportView(r) {
    const rep = B.report(S), rows = rep.rows;
    const down = btn("html", "Download report") + btn("csv", "Download CSV");
    let body;
    if (r.tab === "conformance") {
      const by = { all: () => true, failing: x => ["Does not support", "Partially supports"].includes(x.result), untested: x => ["Automated checks pass", "Not evaluated"].includes(x.result) };
      const n = k => rows.filter(by[k]).length;
      body = `<div class="bar">${seg("criteria", { all: `All ${rows.length}`, failing: `Not met ${n("failing")}`, untested: `Not tested by a person ${n("untested")}` }, ui.criteria, "Which criteria")}</div>
      <div class="sheet"><table class="data crit"><thead><tr><th scope="col">Criterion</th><th scope="col">EN 301 549</th><th scope="col">Result</th><th scope="col">How</th><th scope="col"><span class="sr">Test</span></th></tr></thead><tbody>${rows.filter(by[ui.criteria]).map(x => `<tr><th scope="row"><span class="num">${x.sc}</span> ${esc(x.name)} <span class="soft">${x.level}</span>${x.remarks ? `<small>${esc(x.remarks)}</small>` : ""}</th><td class="num">${x.clause || '<span class="soft">Not in V3.2.1</span>'}</td><td><span class="imp ${x.result === "Not evaluated" || x.result === "Automated checks pass" ? "dim" : ""}">${mark(STAND[x.result])}${x.result}</span></td><td>${esc(x.how)}</td><td>${role() === "a11y" ? btn("test", S.manual[x.sc] ? "Edit" : "Record test", `data-sc="${x.sc}" id="t-${x.sc}" aria-label="${S.manual[x.sc] ? "Edit" : "Record"} test of ${x.sc}"`) : ""}</td></tr>`).join("")}</tbody></table></div>`;
    } else if (r.tab === "exceptions") body = exceptions();
    else {
      const st = B.statement(S), v = { draft: "Draft", ready: "Ready to sign", changed: "Changed since it was marked ready", signed: "Signed by Ruth Ellis", stale: "The site or the report changed since it was signed" }[st];
      body = `<article class="sheet paper"><div class="bar"><span class="imp">${mark(st === "signed" ? "ok" : st === "stale" || st === "changed" ? "hard" : "friction")}${v}</span><span>${role() === "a11y" && !["ready", "signed"].includes(st) ? btn("ready", "Mark ready", "", true) : ""}${role() === "client" && st === "ready" ? btn("sign", "Sign", "", true) : ""}</span></div><h2>Accessibility statement for ${esc(T.brand)}</h2>${rep.doc.map(s => `<h3>${esc(s.heading)}</h3>${s.body.map(b => `<p>${esc(b)}</p>`).join("")}${s.list.length ? `<ul>${s.list.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}`).join("")}</article>`;
    }
    return head("Report", down) + tabs("report", { conformance: "Conformance", exceptions: "Exceptions", statement: "Statement" }, r.tab, "Report") + body;
  }
  const ESTATE = { proposed: "Waiting for the client", declined: "Declined", withdrawn: "Withdrawn", active: "In force", ending: "In force, ends soon", ended: "Ended" };
  function exceptions() {
    const causes = B.view(S).causes, d = ui.draft, lead = role() === "a11y";
    const form = lead && ui.exc !== null ? `<form class="sheet form" data-form="exception"><h2>Request an exception</h2><label class="field full">Barrier<select id="x-cause">${causes.map(c => { const k = B.core.causeKey(c); return `<option value="${esc(k)}" ${k === ui.exc ? "selected" : ""}>${esc(c.title)}, ${esc(pages(c.pages))}: ${esc(c.evidence[0].slice(0, 60))}</option>`; }).join("")}</select></label>
      <label class="field">Ground<select id="x-ground">${Object.keys(T.grounds).map(g => `<option value="${g}" ${d.ground === g ? "selected" : ""}>${esc(T.grounds[g][0])}, ${esc(T.grounds[g][1])}</option>`).join("")}</select></label><label class="field">Until<input type="date" id="x-until" value="${esc(d.until || "")}"></label>
      <label class="field full">Reason<textarea id="x-reason" rows="2" maxlength="1000">${esc(d.reason || "")}</textarea></label><label class="field full">What people can do instead<input id="x-instead" maxlength="1000" autocomplete="off" value="${esc(d.instead || "")}"></label>
      ${d.ground === "burden" ? `<label class="field">Cost of the fix (£)<input type="number" min="1" id="x-fix" value="${esc(d.fix_cost || "")}"></label><label class="field">Yearly cost of the service (£)<input type="number" min="1" id="x-run" value="${esc(d.run_cost || "")}"></label><label class="switch full"><input type="checkbox" id="x-funded" ${d.funded ? "checked" : ""}>Accessibility work gets outside funding</label>` : ""}
      ${ui.errors.length ? `<ul class="errors full" role="alert">${ui.errors.map(e => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}<div class="acts full">${btn("submit", "Send to the client", 'type="submit"', true)}${btn("exc-cancel", "Cancel", 'type="button"')}</div></form>` : "";
    return `${lead && ui.exc === null && causes.length ? `<div class="bar">${btn("except", "Request exception", 'data-key=""', true)}</div>` : ""}${form}${S.exceptions.length ? `<div class="sheet"><table class="data exc"><thead><tr><th scope="col">Barrier</th><th scope="col">Ground</th><th scope="col">Until</th><th scope="col">Status</th><th scope="col"><span class="sr">Actions</span></th></tr></thead><tbody>${S.exceptions.map(e => { const st = B.core.state(e, D.today); return `<tr><th scope="row">${esc(e.title)}<small>${esc(pages(e.pages))}. ${esc(e.reason)}${e.instead ? ` Instead: ${esc(e.instead)}` : ""}</small></th><td>${esc(T.grounds[e.ground][0])}<small>${esc(T.grounds[e.ground][1])}</small></td><td class="num">${day(e.until)}</td><td>${ESTATE[st]}</td><td class="acts">${st === "proposed" && role() === "client" ? btn("accept", "Accept", `data-id="${e.id}"`, true) + btn("decline", "Decline", `data-id="${e.id}"`) : ""}${lead && ["proposed", "active", "ending"].includes(st) ? btn("withdraw", "Withdraw", `data-id="${e.id}"`) : ""}</td></tr>`; }).join("")}</tbody></table></div>` : '<p class="empty">No exceptions.</p>'}`;
  }
  function testSheet(sc) {
    const w = T.wcag.find(x => x[0] === sc), m = S.manual[sc] || {};
    sheet(`${sc} ${w[2]}`, `<form data-form="test" data-sc="${sc}"><label class="field">Result<select id="m-result">${B.RESULTS.map(x => `<option ${x === m.result ? "selected" : ""}>${x}</option>`).join("")}</select></label><label class="field">Note<textarea id="m-note" rows="3" maxlength="500">${esc(m.note || "")}</textarea></label><div class="acts">${btn("submit", "Save", 'type="submit"', true)}${m.result ? btn("untest", "Remove test", `type="button" data-sc="${sc}"`) : ""}</div></form>`);
  }

  // ---- history and settings -----------------------------------------------------------------------
  const WHY = { baseline: "First audit", verify: "After the release", weekly: "Weekly audit", publish: "After a CMS change", merge: "After a merge" };
  function historyView() {
    const V = D.svc, runs = V.runs.slice().reverse();
    const grid = j => `<svg class="mini-j" viewBox="0 0 ${T.journey.length * 14} ${GROUPS.length * 10}" role="img" aria-label="${GROUPS.filter(g => T.journey.every(s => j[s[0]][g] !== "blocked")).length} of 6 groups get through">${GROUPS.map((g, y) => T.journey.map((s, x) => `<rect class="${j[s[0]][g]}" x="${x * 14}" y="${y * 10}" width="12" height="8"/>`).join("")).join("")}</svg>`;
    const al = V.alerts, side = al.map(a => `<li>${mark("blocked")}<span class="grow">${esc(a.change.editor)} published ${esc(a.change.path)}<small>${esc(T.rules[a.new[0].rule][3])}. ${esc(a.worse.map((w, i) => i ? mid(WHO[w.who]) : WHO[w.who]).join(", "))} blocked from ${esc(a.raised_at)} to ${esc(a.resolved_at)}</small></span></li>`);
    return head("History", '<span class="soft">4 to 28 December</span>') + `<div class="cols hist"><section class="sheet" aria-label="Audits"><table class="data runs"><thead><tr><th scope="col">Audit</th><th scope="col">Journey</th><th scope="col">Score</th><th scope="col">Barriers</th><th scope="col">Changed</th></tr></thead><tbody>${runs.map(r => `<tr><th scope="row">${esc(r.at)}<small>${WHY[r.reason]}${r.pages ? ", " + esc(r.pages.join(", ")) : ""}</small></th><td>${grid(r.journey)}</td><td class="num">${r.score}</td><td class="num">${r.causes}</td><td>${r.new.length ? `<span class="imp">${mark("blocked")}${r.new.length} new</span>` : r.gone ? `${r.gone} gone` : '<span class="soft">None</span>'}</td></tr>`).join("")}</tbody></table></section>
      <div class="stack"><section class="sheet"><h2>Alerts</h2><ul class="rows">${side.join("")}</ul></section>
      <section class="sheet"><h2>Decisions</h2><ul class="rows">${V.exceptions.map(e => `<li><span class="grow">Exception ${esc(e.status)}: ${esc(e.title)}<small>${esc(e.decided_at)}, ${esc(V.users[e.decided_by].name)}. ${esc(e.note)}</small></span></li>`).join("")}${V.pulls.map(p => `<li><span class="grow">#${p.number} ${esc(p.title)}<small>Merged ${esc(p.merged_at)}</small></span></li>`).join("")}${V.statements.slice().reverse().map(s => `<li><span class="grow">Statement ${s.version} signed<small>${esc(s.signed_at)}. ${s.failing.length ? "Not met: " + s.failing.join(", ") : "No open failures"}</small></span></li>`).join("")}</ul></section>
      <section class="sheet"><h2>Deadlines</h2><table class="data small"><thead><tr><th scope="col">Barrier</th><th scope="col">Due</th><th scope="col">Closed</th></tr></thead><tbody>${V.deadlines.slice(0, ui.all ? 99 : 6).map(d => `<tr><th scope="row">${esc(d.title)}</th><td class="num">${esc(d.due)}</td><td class="num">${esc((d.closed || "").replace(/^\w+ | \d\d:\d\d$/g, "") || "Open")}</td></tr>`).join("")}</tbody></table>${ui.all ? "" : btn("all", `Show all ${V.deadlines.length}`)}</section></div></div>`;
  }
  function settingsView(r) {
    const V = D.svc, E = D.evals, table = (hs, rows, cls) => `<div class="sheet"><table class="data ${cls || ""}"><thead><tr>${hs.map(h => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows.map(c => `<tr>${c.map((x, i) => i ? `<td>${x}</td>` : `<th scope="row">${x}</th>`).join("")}</tr>`).join("")}</tbody></table></div>`;
    const ok = b => `<span class="imp">${mark(b ? "ok" : "blocked")}${b ? "Pass" : "Fail"}</span>`, who = a => esc(V.users[a] ? V.users[a].name : a);
    const body = {
      evals: () => table(["Check", "Result"], [["Planted barriers found", `${E.found} of ${E.planted}`], ["False alarms on control pages", String(E.extra.length)], ["Contrast maths", ok(E.contrast.every(x => x.ok))], ["Bad drafts refused, good ones kept", ok(E.drafts.every(x => x.ok))], ["Each fix clears its barrier and adds none", ok(E.proofs.every(x => x.ok))]].concat(E.gate.map(g => [`Gate: ${esc(g.title)}`, ok(g.ok)]), Object.keys(E.guardrails).map(k => [esc(k[0].toUpperCase() + k.slice(1)), ok(E.guardrails[k])]))),
      jobs: () => table(["Job", "Done", "Retried"], V.kinds.map(k => [esc(k.kind), k.done, k.retried]), "nums") + (V.notable.length ? table(["Failed once", "Error", "Attempts"], V.notable.map(j => [`${esc(j.kind)} ${esc(j.what)}<small>${esc(j.at)}</small>`, esc(j.error), j.attempts])) : ""),
      roles: () => `<div class="scroll" tabindex="0" role="region" aria-label="Roles">${table(["Action"].concat(V.roles.roles.map(esc)), Object.keys(V.roles.actions).map(a => [esc(a)].concat(V.roles.actions[a].map(y => y ? '<span class="yes">Yes</span>' : '<span class="soft">No</span>'))))}</div>`,
      integrations: () => table(["Service", "Mode", "Calls", "Settings"], V.integrations.map(i => [esc(i.name), i.mode === "mock" ? "Simulated" : "Live", i.calls, `<code>${i.env.map(esc).join(", ")}</code>`])),
      audit: () => `<div class="bar"><label class="field row">Find<input id="find" autocomplete="off" value="${esc(ui.log)}"></label><span class="soft">${V.verify.ok ? "Hash chain intact" : "Hash chain broken"}</span></div>` + table(["When", "Who", "What", "Hash"], V.audit.filter(e => (e.at + who(e.actor) + e.action + e.target).toLowerCase().includes(ui.log.toLowerCase())).slice(0, 60).map(e => [esc(e.at), who(e.actor), `${esc(e.action)}<small>${esc(e.target)}</small>`, `<code>${esc(e.hash)}</code>`])),
      logs: () => table(["Message", "Logger", "Detail"], V.logs.slice(-60).reverse().map(l => [esc(l.msg), esc(l.logger), `<code>${esc(Object.keys(l).filter(k => !["msg", "logger", "level"].includes(k)).map(k => k + "=" + l[k]).join(" "))}</code>`])),
    }[r.tab]();
    return head("Settings") + tabs("settings", SETTINGS, r.tab, "Settings") + body;
  }

  // ---- drawing ------------------------------------------------------------------------------------
  function chrome(r) {
    const n = { fixes: D.fixes.filter(f => B.mine(S, f)).length, gate: D.pulls.filter(p => !S.pulls[p.number].merged && B.gate(S, p.number).verdict !== "pass").length, report: role() === "client" ? S.exceptions.filter(e => e.status === "proposed").length + (B.statement(S) === "ready" ? 1 : 0) : 0 };
    $("#nav").innerHTML = NAV.map(([k, l]) => `<a href="#${k === "pages" ? "lens/barriers/" : k}" ${k === r.v ? 'aria-current="page"' : ""}>${l}${n[k] ? `<span class="n" aria-label="${n[k]} waiting">${n[k]}</span>` : ""}</a>`).join("");
    const p = D.team[S.who], open = ui.menu;
    $("#menu").innerHTML = `<a class="demo-link" href="${REPO}">Demo data</a><button data-act="menu" id="menu-b" aria-expanded="${!!open}" aria-controls="menu-p"><span class="full">${esc(p.name)}</span><span class="short" aria-hidden="true">${esc(p.name.split(" ").map(x => x[0]).join(""))}</span></button>
      <div id="menu-p" class="pop" ${open ? "" : "hidden"}>${Object.keys(D.team).map(w => `<button data-act="who" data-v="${w}" aria-pressed="${w === S.who}">${esc(D.team[w].name)}<small>${esc(D.team[w].title)}</small></button>`).join("")}<hr><a href="#settings/evals">Settings</a><a href="${REPO}">Source on GitHub</a><button data-act="reset">Start over</button></div>`;
  }
  let last = "";
  function draw() {
    const r = route(), a = document.activeElement, keep = a && a.id ? "#" + CSS.escape(a.id) : a && a.dataset && a.dataset.act ? `[data-act="${a.dataset.act}"]` + ["v", "id", "n", "i", "g", "p"].filter(k => a.dataset[k] != null).map(k => `[data-${k}="${CSS.escape(a.dataset[k])}"]`).join("") : null, sel = a && a.selectionStart;
    chrome(r);
    const here = r.v + ":" + (r.tab || r.id || ""), scroll = $$(".list").map(x => x.scrollTop);
    if (r.v === "pages") pagesView(r); else { sent = null; $("#view").innerHTML = { journey: journeyView, fixes: fixesView, gate: gateView, report: reportView, history: historyView, settings: settingsView }[r.v](r); }
    $$(".list").forEach((x, i) => { x.scrollTop = scroll[i] || 0; });
    document.title = `${r.v === "pages" ? title(r.path) : { journey: "Booking journey", fixes: "Fixes", gate: "Gate", report: "Report", history: "History", settings: "Settings" }[r.v]} | Curbcut`;
    if (keep) { const el = $(keep); if (el && el !== document.activeElement) { el.focus({ preventScroll: true }); if (sel != null && el.setSelectionRange) try { el.setSelectionRange(sel, sel); } catch (e) { /* not a text field */ } } }
    last = here;
  }

  const on = {
    skip: () => $("#view").focus(), undo() { const s = undo.pop(); if (s) { S = JSON.parse(s); save(); draw(); toast("Undone."); } },
    menu() { ui.menu = !ui.menu; draw(); }, who(b) { undo.push(JSON.stringify(S)); S = Object.assign({}, S, { who: b.dataset.v }); ui.menu = false; ui.open = null; ui.exc = null; ui.edit = null; save(); draw(); $("#menu-b").focus(); },
    reset() { undo.push(JSON.stringify(S)); S = B.fresh(); ui.menu = false; ui.edit = null; save(); draw(); toast("Back to the day of the audit.", true); },
    when(b) { ui.when = b.dataset.v; draw(); }, cell: b => openCell(b.dataset.g, b.dataset.p), close: () => $("#sheet").close(), many: b => run("many", b.dataset.what, b.dataset.ids.split(",")),
    lens(b) { const r = route(); ui.edit = null; stopTalking(); location.hash = lensHash(b.dataset.v, r.path); }, see(b) { ui.see = b.dataset.v; draw(); }, hot: b => hot(b.dataset.n, true), speak,
    "order-edit"() { const r = route(); ui.edit = { path: r.path, list: S.orders[r.path].slice() }; draw(); }, "order-cancel"() { ui.edit = null; draw(); },
    move(b) { const l = ui.edit.list, i = +b.dataset.i, j = i + +b.dataset.d; [l[i], l[j]] = [l[j], l[i]]; draw(); const el = $(`#${b.dataset.d < 0 ? "up" : "dn"}-${j}`); if (el) (el.disabled ? $(`#${b.dataset.d < 0 ? "dn" : "up"}-${j}`) : el).focus(); },
    "order-save"() { const e = ui.edit; ui.edit = null; run("order", e.path, e.list); },
    filter(b) { ui.fixes = b.dataset.v; if (route().id) location.hash = "#fixes"; draw(); }, approve: b => run("approve", b.dataset.id), ship: b => run("ship", b.dataset.id), reopen: b => run("reopen", b.dataset.id), colour: b => run("colour", b.dataset.id, b.dataset.v),
    "reject-open"(b) { ui.open = "reject:" + b.dataset.id; draw(); $("#reason").focus(); }, cancel() { ui.open = null; draw(); },
    except(b) { ui.exc = b.dataset.key; ui.draft = { ground: "scheduled" }; ui.errors = []; if (route().tab === "exceptions") draw(); else location.hash = "#report/exceptions"; }, "exc-cancel"() { ui.exc = null; ui.errors = []; draw(); },
    suggest: b => run("suggest", +b.dataset.n, +b.dataset.i, b.dataset.kind), rebase: b => run("rebase", +b.dataset.n), merge: b => run("merge", +b.dataset.n),
    criteria(b) { ui.criteria = b.dataset.v; draw(); }, test: b => testSheet(b.dataset.sc), untest(b) { $("#sheet").close(); run("record", b.dataset.sc, null); },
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
    if (f.dataset.form === "reject") { const id = f.dataset.id; if (run("reject", id, $("#reason").value)) { ui.open = null; draw(); } }
    if (f.dataset.form === "test") { const a = [f.dataset.sc, $("#m-result").value, $("#m-note").value]; if (run("record", ...a)) { $("#sheet").close(); } }
    if (f.dataset.form === "exception") { readDraft(); const c = B.view(S).causes.find(x => B.core.causeKey(x) === ui.exc); if (run("propose", ui.draft, c)) { ui.exc = null; ui.errors = []; draw(); } }
  });
  document.addEventListener("change", e => {
    const t = e.target, r = route();
    if (t.id === "after") location.hash = lensHash(t.checked ? "after" : r.mode, r.path);
    if (t.id === "page-pick") location.hash = lensHash(r.after ? "after" : r.mode, t.value);
    if (t.id === "group") { ui.group = t.value; draw(); }
    if (t.id === "est") run("hours", t.dataset.id, t.value); if (t.id === "assign" && t.value) run("assign", t.dataset.id, t.value); if (t.id === "colour") run("colour", t.dataset.id, t.value);
    if (t.id === "block" || t.id === "pol-focus") run("policy", { block_at: $("#block").value, focus: $("#pol-focus").checked });
    if (t.dataset.must) { ui.must = true; S = B.act(S, "planner", S.plan.hours, $$("[data-must]").filter(x => x.checked).map(x => x.dataset.must))[0]; save(); replan(); }
    if (t.id === "x-ground") { readDraft(); draw(); }
  });
  document.addEventListener("input", e => {
    const t = e.target;
    if (t.id === "hrs") { S = B.act(S, "planner", +t.value, S.plan.must)[0]; save(); replan(); }
    if (t.id === "find") { ui.log = t.value; draw(); }
    if (t.id.startsWith("code-")) { clearTimeout(on.t); on.t = setTimeout(() => { // audit what is typed, and leave the field alone
      const edits = JSON.parse(JSON.stringify(S.pulls[t.dataset.n].edits)); edits[t.dataset.i].after = t.value;
      try { const next = B.act(S, "edits", +t.dataset.n, edits)[0]; undo.push(JSON.stringify(S)); S = next; save(); $("#verdict").innerHTML = gateResult(+t.dataset.n); const d = $$(".diff")[t.dataset.i]; d.outerHTML = diff(edits[t.dataset.i].before, t.value); chrome(route()); } catch (x) { toast(x.message); } }, 250); }
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && ui.menu) { ui.menu = false; chrome(route()); $("#menu-b").focus(); } });
  document.addEventListener("toggle", e => { if (e.target.id === "must") ui.must = e.target.open; }, true);
  addEventListener("hashchange", () => {
    if (location.hash === "#view") return; if (route().v !== last.split(":")[0]) toast(""); ui.menu = false; ui.open = null; if (route().v !== "report") { ui.exc = null; ui.errors = []; } if (route().v !== "pages") { stopTalking(); ui.edit = null; }
    const was = last; draw(); if (last !== was) { window.scrollTo(0, 0); $("#view").focus({ preventScroll: true }); }
  });
  draw();
})();
