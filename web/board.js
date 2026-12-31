/* The demo's state, without the DOM: who approved what, and a log of the changes that reached main.
   The site is the audited one with that log replayed over it, and everything shown (barriers, journey,
   gate, plan, report) is audited again from the result. Same rules as curbcut/review.py and service.py. */
(function (root, make) {
  if (typeof module !== "undefined") module.exports = make;
  else root.Board = make(root.Core, root.CURB, root.Upkeep);
})(typeof self !== "undefined" ? self : this, function (Core, D, Up) {
  "use strict";
  Core.init(D.tables);
  const T = D.tables, own = (o, k) => Object.prototype.hasOwnProperty.call(o, k), clone = x => JSON.parse(JSON.stringify(x));
  const ROLE = { a11y: "the accessibility lead", brand: "the brand owner", dev: "the front-end lead", client: "the client" };
  const STEPS = T.journey.map(j => j[0]), PATHS = Object.keys(D.web.pages);
  const fixById = Object.fromEntries(D.fixes.map(f => [f.id, f])), pullBy = Object.fromEntries(D.pulls.map(p => [p.number, p]));
  const RESULTS = ["Supports", "Partially supports", "Does not support", "Not applicable"];
  const TRACK = ["page", "/", "></video>", '><track kind="captions" srclang="en" src="/media/crossing.en.vtt"></video>'];
  const need = (ok, msg) => { if (!ok) throw new Error(msg); };
  const role = S => D.team[S.who].role;
  const only = (S, r, msg) => need(role(S) === r, msg);

  /* The reports that came in before the audit, matched by the same code as a new one. */
  let seeded = null;
  const voices0 = () => seeded || (seeded = D.voices.map((v, i) => received(v, base().causes, v.day, "V-" + String(i + 1).padStart(2, "0"))));
  function received(v, causes, day, id) {
    const r = Up.check(v, D.web.pages), [cause, near] = Up.match(r, causes);
    return link(Object.assign(r, { id, day, near, by: cause ? "code" : null, messages: [], told: false, closed: null }), cause, causes);
  }
  function link(r, cause, causes) {
    const c = causes.find(x => Core.causeKey(x) === cause);
    return Object.assign(r, { cause: c ? cause : null, title: c ? c.title : null, others: c ? Up.alike(r.path, c.rule, causes).filter(k => k !== cause) : [] });
  }

  function fresh() {
    return { v: 3, who: "priya", fx: Object.fromEntries(D.fixes.map(f => [f.id, { ok: {}, rejected: null, colour: null, assignee: null, hours: f.hours, pr: null }])),
      ops: [], pulls: Object.fromEntries(D.pulls.map(p => [p.number, { edits: clone(p.edits), merged: false }])),
      policy: clone(D.policy), orders: clone(D.orders), exceptions: clone(D.exceptions), manual: clone(D.manual), voices: clone(voices0()), axe: {},
      statement: { ready: null, signed: null }, plan: { hours: 12, must: [] }, log: [] };
  }
  const str = (x, n) => typeof x === "string" && x.length <= (n || 4000);
  /* A saved state comes from the browser's storage, so it is checked like any other input. */
  function load(text) {
    try {
      const S = JSON.parse(text), base = fresh();
      need(S && S.v === 3 && own(D.team, S.who) && Object.keys(base).every(k => own(S, k)), "shape");
      need(Object.keys(base.fx).every(id => { const f = S.fx[id]; return f && typeof f.ok === "object" && typeof f.hours === "number" && f.hours >= 0.5 && f.hours <= 80 && (f.colour === null || Core.validHex(f.colour)); }), "fixes");
      need(Object.keys(S.fx).length === D.fixes.length && Object.keys(S.pulls).every(n => own(pullBy, n)) && Object.keys(base.pulls).every(n => S.pulls[n] && okEdits(S.pulls[n].edits)), "pulls");
      need(Array.isArray(S.ops) && S.ops.every(o => o.t === "fix" ? own(fixById, o.id) && Array.isArray(o.ops) : o.t === "pr" ? own(pullBy, o.n) && okEdits(o.edits) : o.t === "captions"), "ops");
      need(["critical", "serious", "moderate", "minor"].includes(S.policy.block_at) && typeof S.policy.focus === "boolean", "policy");
      need(STEPS.every(p => Array.isArray(S.orders[p]) && S.orders[p].every(s => str(s.key) && str(s.label))), "orders");
      need(Array.isArray(S.exceptions) && S.exceptions.every(e => own(T.grounds, e.ground) && str(e.cause) && str(e.reason) && Array.isArray(e.pages) && /^\d{4}-\d\d-\d\d$/.test(e.until)), "exceptions");
      need(Object.keys(S.manual).every(sc => T.wcag.some(w => w[0] === sc) && RESULTS.includes(S.manual[sc].result) && str(S.manual[sc].note) && isDay(S.manual[sc].day) && hashes(S.manual[sc].seen)), "manual");
      need(Array.isArray(S.voices) && S.voices.length <= 200 && S.voices.every(okVoice), "voices");
      need(S.axe && Object.keys(S.axe).every(p => own(D.web.pages, p) && S.axe[p].path === p && isDay(S.axe[p].day) && okRun(S.axe[p])), "browser");
      need(S.plan.hours >= 0 && S.plan.hours <= 40 && S.plan.must.every(g => own(T.people, g)) && Array.isArray(S.log), "plan");
      view(S);
      return S;
    } catch (e) { return null; }
  }
  const isDay = d => typeof d === "string" && /^\d{4}-\d\d-\d\d$/.test(d) && !isNaN(Date.parse(d)), hashes = x => !!x && typeof x === "object" && Object.values(x).every(l => Array.isArray(l) && l.every(h => /^[0-9a-f]{8}$/.test(h)));
  const okVoice = r => r && /^V-\d+$/.test(r.id) && str(r.text) && own(D.web.pages, r.path) && isDay(r.day) && (r.who === null || own(T.people, r.who)) && (r.contact === null || str(r.contact, 200)) && (r.cause === null || str(r.cause) && str(r.title)) &&
    Array.isArray(r.others) && r.others.every(k => str(k)) && Array.isArray(r.near) && r.near.every(m => str(m.cause) && str(m.title) && Array.isArray(m.words) && m.words.every(w => str(w))) && Array.isArray(r.messages) && r.messages.every(m => str(m.text) && str(m.by) && isDay(m.day)) && (r.closed === null || str(r.closed));
  const okRun = r => [r.violations, r.unsure].every(l => Array.isArray(l) && l.every(v => T.wcag.some(w => w[0] === v.sc) && ["rule", "help", "html", "target", "why"].every(k => str(v[k])) && ["critical", "serious", "moderate", "minor"].includes(v.impact))) && Array.isArray(r.passes) && r.passes.every(x => str(x)) && str(r.tool) && str(r.version) && str(r.stamp);
  const okEdits = es => Array.isArray(es) && es.length > 0 && es.every(e => (e.file === "css" || own(D.web.pages, e.file)) && str(e.before) && e.before && str(e.after, 20000));

  // ---- the site now ------------------------------------------------------------------------------
  const memo = new Map();
  function once(k, make) { if (!memo.has(k)) { if (memo.size > 400) memo.clear(); memo.set(k, make()); } return memo.get(k); }
  const step = (web, o) => o.t === "pr" ? Core.headOf(web, o.edits) : Core.applyFix(web, o.t === "captions" ? [TRACK] : o.ops);
  const site = S => once("web" + JSON.stringify(S.ops), () => S.ops.reduce(step, D.web));
  const auditOf = web => once("audit" + JSON.stringify(web), () => {
    const [findings, roots] = Core.runSite(web), causes = Core.causes(findings, PATHS.length);
    return { web, findings, roots, causes, score: Core.score(findings), journey: Core.journey(findings), conformance: Core.conformance(findings) };
  });
  const view = S => auditOf(site(S));
  const base = () => auditOf(D.web);

  /* Three-way merge by token: what `ours` and `theirs` each did to `base`. Where both changed the same
     words, ours is kept, and the audit judges the result. */
  const cut = t => t.match(/[\w#.%-]+|\s+|[^\w\s]/g) || [];
  function hunks(a, b) { // [start, end, new tokens] against a, by longest common subsequence
    const L = Array.from({ length: a.length + 1 }, () => new Uint16Array(b.length + 1));
    for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--) L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    const out = []; let i = 0, j = 0;
    while (i < a.length || j < b.length) {
      if (i < a.length && j < b.length && a[i] === b[j]) { i++; j++; continue; }
      const h = [i, i, []];
      while ((i < a.length || j < b.length) && !(i < a.length && j < b.length && a[i] === b[j])) { if (j < b.length && (i >= a.length || L[i][j + 1] >= L[i + 1][j])) h[2].push(b[j++]); else i++; }
      h[1] = i; out.push(h);
    }
    return out;
  }
  function merge3(base, ours, theirs) {
    const a = cut(base), x = hunks(a, cut(ours)), y = hunks(a, cut(theirs)).filter(t => !x.some(o => o[0] < t[1] && t[0] < o[1] || (o[0] !== o[1] || t[0] !== t[1]) && o[0] <= t[0] && t[1] <= o[1]));
    const all = y.map(h => [h, 0]).concat(x.map(h => [h, 1])).sort((p, q) => p[0][0] - q[0][0] || p[0][1] - q[0][1] || p[1] - q[1]);
    let out = "", at = 0; all.forEach(([h]) => { out += a.slice(at, h[0]).join("") + h[2].join(""); at = Math.max(at, h[1]); });
    return out + a.slice(at).join("");
  }
  // a waiting change (before, after) moved onto what main has become since it was written
  function carry(S, file, before, after) {
    S.ops.forEach(o => {
      const pairs = o.t === "pr" ? o.edits.map(e => [e.file, e.before, e.after]) : (o.t === "captions" ? [TRACK] : o.ops).map(x => [x[0] === "css" ? "css" : x[0] === "all" ? "*" : x[1], x[x.length - 2], x[x.length - 1]]);
      pairs.forEach(([f, a, b]) => {
        if (f !== file && !(f === "*" && file !== "css") && !(file === "*" && f !== "css")) return;
        if (before.includes(a)) { const next = before.split(a).join(b); after = merge3(before, after, next); before = next; }
        else if (a.includes(before) && !b.includes(before)) { after = merge3(a, a.split(before).join(after), b); before = b; }
      });
    });
    return [before, after];
  }
  function fixOps(S, f) {
    if (f.ticket) return [TRACK];
    const g = S.fx[f.id].colour ? Core.recolour(f, S.fx[f.id].colour) : f, web = site(S);
    const here = op => op[0] === "css" ? web.css.includes(op[1]) : op[0] === "all" ? PATHS.some(p => web.pages[p].includes(op[1])) : web.pages[op[1]].includes(op[2]);
    return g.ops.map(op => {
      if (here(op)) return op;
      const file = op[0] === "css" ? "css" : op[0] === "all" ? "*" : op[1], n = op.length;
      return op.slice(0, n - 2).concat(carry(S, file, op[n - 2], op[n - 1]));
    });
  }
  /* The findings a fix clears now. When main has edited the markup, the fix is carried over and tried. */
  const clears = (S, f) => once("clears" + f.id + JSON.stringify([S.ops, S.fx[f.id].colour]), () => {
    const fs = view(S).findings, direct = fs.map((x, i) => i).filter(i => f.cause_keys.includes(fs[i].rule + "|" + fs[i].sig));
    if (direct.length || !fs.some(x => x.rule === f.rule)) return direct;
    try { const m = Core.match(fs, auditOf(fixOps(S, f).reduce((w, op) => Core.applyFix(w, [op]), site(S))).findings); return m[0].length || m[1].length ? [] : m[3].map(x => fs.indexOf(x)); } catch (e) { return []; }
  });
  function fixFor(S, key) {
    const fs = view(S).findings;
    return D.fixes.find(f => f.cause_keys.includes(key) && !S.fx[f.id].pr) || D.fixes.find(f => !S.fx[f.id].pr && f.rule === key.split("|")[0] && clears(S, f).some(i => fs[i].rule + "|" + fs[i].sig === key)) || null;
  }
  const colourOf = (S, f) => S.fx[f.id].colour || f.swatch.after;

  function status(S, f) {
    const st = S.fx[f.id];
    if (st.pr) return "shipped";
    if (st.rejected) return "rejected";
    if (!clears(S, f).length) return "cleared";
    if (f.ticket) return st.assignee ? "assigned" : "unassigned";
    return f.approvals.every(r => st.ok[r]) ? "ready" : "waiting";
  }
  const lacks = (S, f) => f.approvals.filter(r => !S.fx[f.id].ok[r]);
  function mine(S, f) {
    const s = status(S, f), r = role(S);
    if (s === "unassigned") return r === "a11y";
    if (s === "ready" || s === "assigned") return r === "dev";
    return s === "waiting" && lacks(S, f).includes(r);
  }

  // ---- what is derived ---------------------------------------------------------------------------
  const inForce = S => Core.inForce(S.exceptions, D.today);
  const covered = S => inForce(S).map(e => { const i = e.cause.indexOf("|"); return [e.cause.slice(0, i), e.cause.slice(i + 1)]; });
  const gate = (S, n) => once("gate" + JSON.stringify([S.ops, S.pulls[n].edits, S.policy, S.orders, covered(S)]), () => Core.evaluate(site(S), S.pulls[n].edits, S.policy, S.orders, covered(S)));
  const gateFor = (S, edits) => Core.evaluate(site(S), edits, S.policy, S.orders, covered(S));
  const focusIssues = S => { const v = view(S); return Object.fromEntries(STEPS.map(p => [p, Core.orderDiff(S.orders[p], v.roots[p])])); };
  function plan(S) {
    const v = view(S), fixes = D.fixes.filter(f => !["shipped", "rejected", "cleared"].includes(status(S, f))).map(f => ({ id: f.id, hours: S.fx[f.id].hours, clears: clears(S, f) }));
    return once("plan" + JSON.stringify([S.ops, fixes, S.plan]), () => Core.plan(v.findings, v.causes, fixes, STEPS, S.plan.hours, S.plan.must));
  }
  function planned(S, order) { return auditOf(order.reduce((web, id) => Core.applyFix(web, fixOps(S, fixById[id])), site(S))); }
  /* What each number of hours buys: the score and the groups through after the best release that fits. */
  function curve(S) {
    const open = D.fixes.filter(f => !["shipped", "rejected", "cleared"].includes(status(S, f)));
    return once("curve" + JSON.stringify([S.ops, S.plan.must, open.map(f => [f.id, S.fx[f.id].hours, S.fx[f.id].colour])]), () => Array.from({ length: 41 }, (_, h) => {
      const v = planned(S, plan(Object.assign({}, S, { plan: { hours: h, must: S.plan.must } })).order);
      return { h, score: v.score, through: Object.keys(T.people).filter(g => v.journey.every(j => j.people[g].status !== "blocked")).length };
    }));
  }
  const allFixed = S => planned(S, D.fixes.filter(f => !["shipped", "cleared"].includes(status(S, f))).map(f => f.id));
  // tests, browser results and visitors, against the site as it is now
  const siteOf = S => { const v = view(S); return once("site" + JSON.stringify(S.ops), () => Up.Site(v.web, Object.assign({}, v.roots))); };
  const tested = S => once("tested" + JSON.stringify([S.ops, S.manual]), () => Up.settle(S.manual, siteOf(S), D.today, D.care.retest_days));
  const extra = S => once("extra" + JSON.stringify([S.ops, S.axe]), () => Up.causes(S.axe, view(S).findings, PATHS.length));
  const allCauses = S => view(S).causes.concat(extra(S));
  const stamp = (web, p) => Up.digest(web.pages[p] + "\0" + web.css);
  const browser = S => Object.keys(S.axe).sort().map(p => Object.assign({ path: p, tool: S.axe[p].tool, version: S.axe[p].version, day: S.axe[p].day, unsure: S.axe[p].unsure, changed: S.axe[p].stamp !== stamp(site(S), p) }, Up.merge(S.axe[p], view(S).findings)));
  const tests = S => once("tests" + JSON.stringify([S.ops, S.manual, S.axe, S.orders, S.exceptions]), () => Up.queue(report(S).rows, tested(S), siteOf(S), STEPS, Up.unsure(S.axe)));
  const voice = (S, id) => S.voices.find(r => r.id === id);
  const isGone = (S, r) => Up.gone(r, allCauses(S));
  function voiceStatus(S, r) {
    if (r.closed) return "closed";
    if (isGone(S, r)) return r.told || !r.contact ? "closed" : "fixed";
    return r.messages.length && !r.told ? "answered" : "new";
  }
  function voiceFacts(S, r) {
    const held = inForce(S).find(e => e.cause === r.cause), c = allCauses(S).find(x => Core.causeKey(x) === r.cause), until = c ? due(S, c) : Up.later(r.day, D.care.visitor_fix_days);
    return { kind: isGone(S, r) ? "fixed" : r.cause ? "open" : "looking", title: r.title || "", until: until < D.today ? D.today : until, today: D.today, instead: held ? held.instead : "" };
  }
  const voiceDraft = (S, r) => Up.draft(voiceFacts(S, r), Up.pageName(r.path));
  const replyBy = r => Up.later(r.day, D.care.reply_days);

  function report(S) {
    const v = view(S), ex = inForce(S), found = extra(S), causes = v.causes.concat(found), rows = Core.rows(Up.join(v.conformance, found), causes, tested(S), focusIssues(S), ex.map(e => e.cause));
    const doc = Core.statementDoc(rows, causes, ex, D.today);
    return { rows, doc, standing: Core.standing(rows), basis: JSON.stringify(doc.slice(1, -2)) };
  }
  function statement(S) {
    const st = S.statement, b = report(S).basis;
    if (st.signed) return st.signed === b ? "signed" : "stale";
    return st.ready ? (st.ready === b ? "ready" : "changed") : "draft";
  }
  const due = (S, c) => { const e = inForce(S).find(x => x.cause === Core.causeKey(c)); if (e) return e.until;
    const met = S.voices.filter(r => r.cause === Core.causeKey(c) && !r.closed).map(r => Up.later(r.day, D.care.visitor_fix_days)); // a person is waiting for this one
    return met.concat(Up.later(D.today, D.deadline_days[c.impact])).sort()[0];
  };

  // ---- actions: each checks who is asking and throws a sentence for the person ---------------------
  const note = (S, what, id) => { S.log.push([S.who, what, String(id)]); };
  const open = (S, id) => { const f = fixById[id], s = f && status(S, f); need(f, "That fix doesn't exist."); need(s !== "shipped", "This fix is already shipped."); need(s !== "cleared", "This barrier is already gone."); return f; };
  const acts = {
    approve(S, id) {
      const f = open(S, id), r = role(S);
      need(!f.ticket, "A ticket is assigned to a person, not approved.");
      need(!S.fx[id].rejected, "This fix is rejected. Reopen it first.");
      need(f.approvals.includes(r), `This needs ${f.approvals.map(x => ROLE[x]).join(" and ")}.`);
      S.fx[id].ok[r] = S.who; note(S, "approved", id);
      const left = lacks(S, f); return left.length ? `Approved. Still needs ${ROLE[left[0]]}.` : "Approved. Ready to ship.";
    },
    colour(S, id, hex) {
      const f = open(S, id); only(S, "brand", "The brand owner picks the colour."); need(f.swatch, "This fix has no colour.");
      Core.recolour(f, hex); S.fx[id].colour = hex.toLowerCase(); delete S.fx[id].ok.a11y; note(S, "picked " + hex, id);
      return "Colour changed. The accessibility lead looks at it again.";
    },
    reject(S, id, reason) {
      const f = open(S, id); need(role(S) !== "client", "The team decides on fixes.");
      need(!f.ticket, "A ticket can't be rejected."); need(String(reason || "").trim().split(/\s+/).length >= 3 && reason.length <= 500, "Say why in a few words.");
      S.fx[id].rejected = { by: S.who, reason: reason.trim() }; note(S, "rejected", id); return "Rejected. The barrier stays in the report.";
    },
    reopen(S, id) { need(role(S) !== "client", "The team decides on fixes."); need(S.fx[id].rejected, "This fix isn't rejected."); S.fx[id].rejected = null; note(S, "reopened", id); return "Reopened."; },
    assign(S, id, to) { const f = open(S, id); only(S, "a11y", "The accessibility lead assigns tickets."); need(f.ticket && str(to, 80) && to.trim(), "Choose who does it."); S.fx[id].assignee = to; note(S, "assigned to " + to, id); return "Assigned to " + to + "."; },
    hours(S, id, h) { open(S, id); need(["a11y", "dev"].includes(role(S)), "The lead or front-end sets the hours."); h = Math.round(Number(h) * 2) / 2; need(h >= 0.5 && h <= 80, "Enter 0.5 to 80 hours."); S.fx[id].hours = h; return "Estimate saved."; },
    ship(S, id) {
      const f = open(S, id), s = status(S, f); only(S, "dev", "Only the front-end lead ships.");
      need(s === "ready" || s === "assigned", s === "rejected" ? "This fix is rejected." : f.ticket ? "Assign it first." : "Still needs " + lacks(S, f).map(x => ROLE[x]).join(" and ") + ".");
      const op = f.ticket ? { t: "captions" } : { t: "fix", id, ops: fixOps(S, f) };
      try { step(site(S), op); } catch (e) { throw new Error("The page changed under this fix. Change it by hand."); }
      const v0 = view(S).findings.length; S.ops.push(op);
      S.fx[id].pr = 236 + S.ops.filter(o => o.t !== "pr").length - 1; note(S, "shipped", id);
      const n = v0 - view(S).findings.length; return `#${S.fx[id].pr} merged. The new audit finds ${n} fewer.`;
    },
    edits(S, n, edits) { need(!S.pulls[n].merged, "This pull request is merged."); need(role(S) !== "client", "The team changes pull requests."); need(okEdits(edits), "That change can't be read."); S.pulls[n].edits = clone(edits); note(S, "changed", "#" + n); return ""; },
    suggest(S, n, i, kind) {
      const r = gate(S, n), it = r[kind === "focus" ? "focus" : "items"][i]; need(it && it.suggestion, "There is nothing to apply.");
      const s = it.suggestion, edits = clone(S.pulls[n].edits), hit = edits.find(e => e.file === s.file && e.after.includes(s.before));
      if (hit) hit.after = hit.after.replace(s.before, () => s.after); else edits.push({ file: s.file, before: s.before, after: s.after });
      acts.edits(S, n, edits); return "Applied and audited again.";
    },
    rebase(S, n) {
      const edits = S.pulls[n].edits.map(e => { const [before, after] = carry(S, e.file, e.before, e.after); return { file: e.file, before, after }; });
      need(gateFor(S, edits).verdict !== "conflict", "Main changed the same lines. Resolve it by hand."); return acts.edits(S, n, edits) || "Updated from main.";
    },
    merge(S, n) {
      only(S, "dev", "Only the front-end lead merges."); need(!S.pulls[n].merged, "Already merged."); const r = gate(S, n);
      need(r.verdict === "pass", r.verdict === "conflict" ? "Update it from main first." : `${r.blocking} blocking ${r.blocking === 1 ? "change" : "changes"}.`);
      S.ops.push({ t: "pr", n: Number(n), edits: clone(S.pulls[n].edits) }); S.pulls[n].merged = true; note(S, "merged", "#" + n); return `#${n} merged.`;
    },
    policy(S, p) { only(S, "a11y", "The accessibility lead sets the policy."); S.policy = { block_at: p.block_at, focus: !!p.focus }; note(S, "changed the policy", ""); return "Policy saved. Open pull requests checked again."; },
    order(S, path, list) { only(S, "a11y", "The accessibility lead sets the expected order."); need(STEPS.includes(path) && list.length, "There is no order to save."); S.orders[path] = clone(list); note(S, "set the focus order of", path); return "Expected order saved."; },
    propose(S, e, cause) {
      only(S, "a11y", "The accessibility lead proposes exceptions."); need(cause, "Choose a barrier."); const k = Core.causeKey(cause);
      need(!S.exceptions.some(x => x.cause === k && ["proposed", "active", "ending"].includes(Core.state(x, D.today))), "An exception already covers this barrier.");
      const bad = Core.problems(e, cause, estimate(S, fixFor(S, k)), view(S).findings, D.today); if (bad.length) { const err = new Error(bad[0]); err.list = bad; throw err; }
      const id = "E-" + String(S.exceptions.length + 1).padStart(2, "0");
      S.exceptions.unshift({ id, cause: k, title: cause.title, sc: cause.sc, pages: cause.pages, ground: e.ground, reason: e.reason.trim(), instead: (e.instead || "").trim(), until: e.until, fix_cost: e.fix_cost || null, run_cost: e.run_cost || null, funded: !!e.funded, proposed_by: S.who, status: "proposed" });
      note(S, "proposed", id); return "Sent to the client.";
    },
    decide(S, id, yes) { only(S, "client", "The client decides on exceptions."); const e = S.exceptions.find(x => x.id === id); need(e && e.status === "proposed", "This one is already decided."); e.status = yes ? "accepted" : "declined"; e.decided_by = S.who; note(S, e.status, id); return yes ? "Accepted. It goes into the statement." : "Declined. The deadline stands."; },
    withdraw(S, id) { only(S, "a11y", "The accessibility lead withdraws exceptions."); const e = S.exceptions.find(x => x.id === id); need(e && ["proposed", "accepted"].includes(e.status), "This one is closed."); e.status = "withdrawn"; note(S, "withdrew", id); return "Withdrawn."; },
    record(S, sc, result, text) {
      only(S, "a11y", "The accessibility lead records manual tests."); need(T.wcag.some(w => w[0] === sc), "That criterion doesn't exist.");
      if (!result) { delete S.manual[sc]; note(S, "cleared the test of", sc); return "Test removed."; }
      need(RESULTS.includes(result), "Choose a result."); need(String(text || "").length <= 500, "Keep the note under 500 characters.");
      S.manual[sc] = { result, note: (text || "").trim(), by: D.team[S.who].name, day: D.today, seen: Up.snapshot(siteOf(S), sc) }; note(S, "tested", sc); return "Test recorded.";
    },
    tell(S, data) {
      need(S.voices.length < 200, "That's enough reports for a demo."); const r = received(data, allCauses(S), D.today, "V-" + String(S.voices.length + 1).padStart(2, "0"));
      S.voices.push(r); S.log.push(["visitor", "reported", r.id]); return r.cause ? "Received and matched to a barrier." : "Received. A person looks for the barrier.";
    },
    match(S, id, cause) {
      only(S, "a11y", "The accessibility lead matches reports."); const r = voice(S, id); need(r && (voiceStatus(S, r) === "new" || (voiceStatus(S, r) === "answered" && !r.cause)), "This report is already answered.");
      need(!cause || allCauses(S).some(c => Core.causeKey(c) === cause && c.pages.includes(r.path)), "That barrier isn't open on this page.");
      link(r, cause || null, allCauses(S)); r.by = S.who; note(S, cause ? "matched" : "unmatched", id); return cause ? "Matched. The deadline follows the visitor." : "Left without a barrier.";
    },
    reply(S, id, text) {
      need(["a11y", "client"].includes(role(S)), "The accessibility lead or the client answers."); const r = voice(S, id); need(r && ["new", "fixed"].includes(voiceStatus(S, r)), "There is nothing to answer."); need(r.contact, "This visitor left no address.");
      const f = voiceFacts(S, r), bad = Up.problems(text, f); if (bad.length) { const e = new Error(bad[0]); e.list = bad; throw e; }
      r.messages.push({ text: text.trim(), by: D.team[S.who].name, day: D.today }); r.told = f.kind === "fixed"; note(S, "answered", id); return "Sent.";
    },
    shut(S, id, why) { need(["a11y", "client"].includes(role(S)), "The accessibility lead or the client closes reports."); const r = voice(S, id); need(r && voiceStatus(S, r) !== "closed", "It is closed already."); need(String(why || "").trim().split(/\s+/).length >= 3 && why.length <= 300, "Say why in a few words."); r.closed = why.trim(); note(S, "closed", id); return "Closed."; },
    axe(S, data) {
      need(["a11y", "dev"].includes(role(S)), "The lead or front-end imports browser results."); const runs = Up.read(data, D.web.pages), before = extra(S).length;
      Object.keys(runs).forEach(p => { S.axe[p] = Object.assign(runs[p], { day: D.today, stamp: stamp(site(S), p) }); }); note(S, "imported results for", Object.keys(runs).join(", ").slice(0, 200));
      const n = extra(S).length - before; return `${Object.keys(runs).length} ${Object.keys(runs).length === 1 ? "page" : "pages"} read. ${n > 0 ? n + (n === 1 ? " new barrier." : " new barriers.") : "Nothing new."}`;
    },
    ready(S) { only(S, "a11y", "The accessibility lead marks it ready."); S.statement = { ready: report(S).basis, signed: null }; note(S, "marked the statement ready", ""); return "Ready for the client to sign."; },
    sign(S) { only(S, "client", "The client signs the statement."); need(statement(S) === "ready", "The accessibility lead marks this version ready first."); S.statement.signed = report(S).basis; note(S, "signed the statement", ""); return "Signed."; },
    planner(S, hours, must) { S.plan = { hours: Math.max(0, Math.min(40, Math.round(hours * 2) / 2)), must: must.filter(g => own(T.people, g)) }; return ""; },
    many(S, what, ids) { let n = 0, last = null; ids.forEach(id => { try { acts[what](S, id); n++; } catch (e) { last = e; } }); if (!n && last) throw last; return `${n} ${n === 1 ? "fix" : "fixes"} ${what === "ship" ? "shipped" : "approved"}.`; },
  };
  const estimate = (S, f) => f && Object.assign({}, f, { hours: S.fx[f.id].hours });
  /* Runs an action on a copy, so a refused one changes nothing. */
  function act(S, name, ...args) { const next = clone(S), msg = acts[name](next, ...args); return [next, msg]; }

  return { up: Up, siteOf, tested, extra, allCauses, browser, tests, voice, voiceStatus, voiceFacts, voiceDraft, replyBy, core: Core, cut, hunks, D, T, STEPS, PATHS, RESULTS, ROLE, fixById, pullBy, fresh, load, act, role, site, view, base, auditOf, status, lacks, mine, clears, fixFor, fixOps, colourOf, gate, gateFor, focusIssues, plan, planned, curve, allFixed, report, statement, inForce, due };
});
