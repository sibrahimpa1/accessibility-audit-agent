/* What keeps the report true after the audit, in the browser: a port of curbcut/evidence.py,
   visitors.py and browser.py. tests/test_parity.py runs both on the same input and compares. */
(function (root, make) {
  if (typeof module !== "undefined") module.exports = make(require("./core.js"));
  else root.Upkeep = make(root.Core);
})(typeof self !== "undefined" ? self : this, function (Core) {
  "use strict";
  const { table, get, focusable, allText, squash, cmp, RAW, walk, parse, causeKey, longDate } = Core;
  const uniq = xs => Array.from(new Set(xs)), own = (o, k) => Object.prototype.hasOwnProperty.call(o, k), sortBy = Core.sorted;
  const bytes = new TextEncoder(), rx = {}, re = (k, src, flags) => rx[k + (flags || "")] || (rx[k + (flags || "")] = new RegExp(src, flags || ""));
  const pat = (k, flags) => re("p" + k, table("patterns")[k], flags);

  // ---- evidence.py ------------------------------------------------------------------------------
  const SHEET = "site.css", set = s => new Set(s.split(" "));
  const MEDIA = set("img video audio track source iframe object embed svg"), FORM = set("input select textarea label fieldset legend form"), SKIP = set("#root html head meta link title style script base");
  const AV = set("video audio iframe object embed"), CONTROL = set("button input select textarea");
  function digest(s) { let h = 0x811c9dc5; for (const b of bytes.encode(s)) h = Math.imul(h ^ b, 0x01000193) >>> 0; return h.toString(16).padStart(8, "0"); }
  const up = (n, tags) => { for (let a = n.parent; a; a = a.parent) if (tags.has(a.tag)) return true; return false; };
  const names = n => Object.keys(n.attrs).sort(cmp);
  const line = (n, keep) => `<${n.tag}${names(n).filter(keep || (k => k !== "class" && k !== "style" && !k.startsWith("data-"))).map(k => ` ${k}` + (n.attrs[k] !== null ? `="${squash(n.attrs[k])}"` : "")).join("")}>`;
  const css = a => re("c" + a, table("css_parts")[a]);
  function declared(where, body, want) { const kept = body.split(";").filter(d => want.test(d)).map(squash); return kept.length ? [`${where} { ${kept.join("; ")} }`] : []; }
  function sheet(text, want) {
    return text.replace(/\/\*[\s\S]*?(?:\*\/|$)/g, " ").split("}").flatMap(part => { const at = part.lastIndexOf("{"); return at < 0 ? [] : declared(squash(part.slice(0, at).replace(/\{/g, " { ")), part.slice(at + 1), want); });
  }
  const isCss = a => own(table("css_parts"), a);
  function look(root, aspect) {
    const out = [], reach = new Set(table("reach")); let last = "";
    walk(root).forEach(n => {
      if (isCss(aspect)) { if (get(n, "style")) out.push(...declared(`<${n.tag}>`, get(n, "style"), css(aspect))); }
      else if (aspect === "script") { if (n.tag === "script") out.push(line(n) + " " + squash(n.text)); names(n).filter(k => k.startsWith("on")).forEach(k => out.push(`<${n.tag} ${k}="${squash(n.attrs[k] || "")}">`)); }
      else if (aspect === "title") { if (n.tag === "title" || n.tag === "html") out.push(line(n) + (n.tag === "title" ? " " + squash(n.text) : "")); }
      else if (aspect === "media") { if (MEDIA.has(n.tag)) out.push(line(n)); }
      else if (aspect === "av") { if (AV.has(n.tag) || ((n.tag === "track" || n.tag === "source") && up(n, set("video audio")))) out.push(line(n)); }
      else if (aspect === "forms") { if (FORM.has(n.tag) || (n.tag === "button" && up(n, set("form")))) out.push(line(n) + (["label", "legend", "button"].includes(n.tag) ? " " + allText(n) : "")); }
      else if (aspect === "controls" || aspect === "reach") { if (focusable(n) || get(n, "onclick") !== null || CONTROL.has(n.tag) || get(n, "role") !== null) out.push(aspect === "controls" ? (line(n) + " " + allText(n)).trim() : line(n, k => reach.has(k))); }
      else if (!SKIP.has(n.tag) && !up(n, set("svg"))) {
        const words = squash(n.text);
        if (aspect === "text") { if (words) out.push(`<${n.tag}> ${words}`); }
        else if (aspect === "structure") { const here = `<${n.tag}> ${words}`.trim(); out.push(`${last} ${here}`.trim()); last = here; }
      }
    });
    const seen = new Map();
    return out.map(x => { const n = (seen.get(x) || 0) + 1; seen.set(x, n); return n === 1 ? x : `${x} (${n})`; });
  }
  /* One version of the site: pages are parsed once and each aspect is read once. */
  function Site(web, roots) {
    const memo = new Map(), tree = roots || {};
    const read = (a, p) => { const k = a + " " + p; if (!memo.has(k)) memo.set(k, p === SHEET ? (isCss(a) ? sheet(web.css, css(a)) : []) : look(tree[p] || (tree[p] = parse(web.pages[p])), a)); return memo.get(k); };
    const has = (a, p) => read(a, p).length > 0;
    return { web, has, places: Object.keys(web.pages).concat(SHEET), lines: (sc, p) => own(table("only"), sc) && p !== SHEET && !has(table("only")[sc], p) ? [] : table("guide")[sc][0].flatMap(a => read(a, p)) };
  }
  function snapshot(site, sc) { const out = {}; site.places.forEach(p => { const v = site.lines(sc, p).map(digest); if (v.length) out[p] = v; }); return out; }
  function changes(site, sc, seen) {
    return site.places.map(p => {
      const lines = site.lines(sc, p), old = new Set(own(seen, p) ? seen[p] : []), now = new Set(lines.map(digest)), fresh = lines.filter(x => !old.has(digest(x)));
      return { page: p, new: fresh.slice(0, 3).map(x => x.slice(0, 200)), count: fresh.length, gone: Array.from(old).filter(x => !now.has(x)).length };
    }).filter(c => c.count || c.gone);
  }
  const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5), later = (d, n) => new Date(Date.parse(d) + n * 864e5).toISOString().slice(0, 10);
  function settle(manual, site, today, most) {
    return Object.fromEntries(Object.keys(manual).map(sc => {
      const m = Object.assign({}, manual[sc]); delete m.stale;
      const moved = m.seen ? changes(site, sc, m.seen) : null;
      if (!moved) m.stale = { why: "It isn't known which version was tested", pages: [] };
      else if (moved.length) m.stale = { why: "Changed since: " + moved.slice(0, 3).map(c => c.page).join(", ") + (moved.length > 3 ? ` and ${moved.length - 3} more` : ""), pages: moved };
      else if (m.day && days(m.day, today) > most) m.stale = { why: `Tested more than ${most} days ago`, pages: [] };
      return [sc, m];
    }));
  }
  const BAD = ["Partially supports", "Does not support"];
  function queue(rows, settled, site, steps, unsure) {
    const doubt = {}, out = [], only = table("only"), order = { changed: 0, unsure: 1, new: 2 }; (unsure || []).forEach(u => (doubt[u.sc] = doubt[u.sc] || []).push(u.path));
    rows.forEach(r => {
      const sc = r.sc, m = settled[sc], stale = !!(m && m.stale);
      if ((BAD.includes(r.result) && !stale) || (m && !stale && !doubt[sc])) return;
      const all = Object.keys(site.web.pages), where = all.filter(p => site.lines(sc, p).length), moved = stale ? m.stale.pages.map(c => c.page).filter(p => p !== SHEET) : [], asked = (doubt[sc] || []).filter(p => own(site.web.pages, p));
      const pages = moved.length ? moved : asked.length ? asked : where;
      out.push({ sc, name: r.name, level: r.level, why: stale ? "changed" : doubt[sc] ? "unsure" : "new", detail: stale ? m.stale.why : "", pages: sortBy(pages, p => [!steps.includes(p), Math.max(0, steps.indexOf(p))]), how: table("guide")[sc][1], none: own(only, sc) && !where.some(p => site.has(only[sc], p)) });
    });
    return sortBy(out, x => [order[x.why], x.none, !x.pages.some(p => steps.includes(p)), x.level !== "A"]);
  }

  // ---- visitors.py ------------------------------------------------------------------------------
  const clean = text => [["[email removed]", "EMAIL"], ["[number removed]", "CARD"], ["[number removed]", "PHONE"]].reduce((t, [what, k]) => t.replace(pat(k, "g"), what), squash(String(text)));
  function check(d, pages) {
    const need = (ok, msg) => { if (!ok) throw new Error(msg); }, who = d.who || null, contact = String(d.contact || "").trim(), text = String(d.text || "");
    need(text.trim().length >= 10 && text.trim().length <= 2000, "Tell us what happened in 10 to 2,000 characters.");
    need(own(pages, d.path), "Choose the page where it happened."); need(who === null || own(table("people"), who), "Choose how you use the site from the list, or leave it out.");
    need(!contact || (contact.length <= 200 && re("mail", "^(?:" + table("patterns").EMAIL + ")$").test(contact)), "That email address doesn't look right.");
    return { text: clean(text), path: d.path, who, contact: contact || null };
  }
  const stems = s => { const stop = new Set(table("stopwords")); return new Set((s.toLowerCase().match(/[a-z]{4,}/g) || []).filter(w => !stop.has(w)).map(w => w.slice(0, 6))); };
  function rank(r, causes) {
    const said = stems(r.text), lex = table("lexicon"), out = [];
    causes.filter(c => c.pages.includes(r.path)).forEach(c => {
      const hits = own(lex, c.rule) ? uniq((r.text.match(re("l" + c.rule, lex[c.rule], "gi")) || []).map(x => x.toLowerCase())).sort(cmp) : [], about = stems(c.evidence.join(" ") + " " + c.sig), near = Array.from(said).filter(w => about.has(w)).length, is = c.people.includes(r.who);
      if (hits.length || near) out.push({ cause: causeKey(c), title: c.title, score: 3 * Math.min(hits.length, 3) + 2 * Math.min(near, 2) + (is ? 2 : 0) - (r.who && !is ? 3 : 0), words: hits });
    });
    return sortBy(out, m => [-m.score, m.cause]);
  }
  function match(r, causes) {
    const got = rank(r, causes), a = got[0], top = a && causes.find(c => causeKey(c) === a.cause);
    const sure = a && a.score >= 5 && (a.words.length > 1 || (a.words.length > 0 && top.people.includes(r.who))) && (got.length === 1 || a.score - got[1].score >= 2);
    return [sure ? a.cause : null, got.slice(0, 3)];
  }
  const alike = (path, rule, causes) => causes.filter(c => c.rule === rule && c.pages.includes(path)).map(causeKey).sort(cmp);
  const gone = (r, causes) => !!r.cause && !causes.some(c => causeKey(c) === r.cause) && !alike(r.path, r.cause.split("|")[0], causes).some(k => !(r.others || []).includes(k));
  const pageName = p => p === "/" ? "the home page" : "the " + p.replace(/^\/+|\/+$/g, "").replace(/[/-]+/g, " ") + " page";
  function draft(f, name) {
    const title = f.title.slice(0, 1).toLowerCase() + f.title.slice(1), help = f.instead ? f.instead.replace(/\.+$/, "") + "." : "Until then the harbour office can do it with you by phone.";
    if (f.kind === "fixed") return `Thank you for telling us about ${name}. The barrier you met is fixed: we checked the page again and it is gone. If something still stops you, reply to this message.`;
    if (f.kind === "open") return `Thank you for telling us, and we are sorry it stopped you. You found a barrier on ${name}: ${title}. It will be fixed by ${longDate(f.until)}. ${help}`;
    return `Thank you for telling us about ${name}. We are testing it ourselves and will write to you by ${longDate(f.until)}. ${help}`;
  }
  const MON = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
  function dayOf(g, today) {
    let y, m, d;
    if (g[1]) [d, m, y] = [+g[1], MON.indexOf(g[2].toLowerCase().slice(0, 3)) + 1, g[3]];
    else if (g[4]) [d, m, y] = [+g[5], MON.indexOf(g[4].toLowerCase().slice(0, 3)) + 1, g[6]];
    else if (g[7]) [y, m, d] = [g[7], +g[8], +g[9]];
    else [d, m, y] = [+g[10], +g[11], g[12]];
    const given = !!y; y = given ? +y : +today.slice(0, 4); if (y < 100) y += 2000;
    const iso = n => `${String(n).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`, t = new Date(iso(y) + "T00:00:00Z");
    if (isNaN(t) || t.toISOString().slice(0, 10) !== iso(y) || y < 1) return null;
    return !given && days(iso(y), today) > 180 && !(m === 2 && d === 29) ? iso(y + 1) : iso(y);
  }
  function problems(text, f) {
    const n = String(text || "").trim().length; if (n < 40 || n > 1500) return ["Write 40 to 1,500 characters."];
    const out = [], found = Array.from(text.matchAll(pat("DATE", "gi"))).map(m => [m[0], dayOf(m, f.today)]), wrong = found.filter(x => x[1] !== f.until), vague = text.match(pat("VAGUE", "i"));
    if (f.kind !== "fixed" && pat("FIXED", "i").test(text)) out.push(f.kind === "open" ? "It says the barrier is fixed, and the last audit still finds it." : "It says the barrier is fixed, and nobody has found it yet.");
    if (pat("CLAIM", "i").test(text)) out.push("It claims more than the report does about the site.");
    if (f.kind !== "fixed" && wrong.length) out.push(`${wrong[0][0]} isn't the date this is due: ${longDate(f.until)}.`);
    else if (f.kind !== "fixed" && !found.length) out.push(`Give the date it is due: ${longDate(f.until)}.`);
    if (vague) out.push(`Give a date instead of "${vague[0]}".`);
    return out;
  }

  // ---- browser.py -------------------------------------------------------------------------------
  const obj = x => !!x && typeof x === "object" && !Array.isArray(x), str = (v, n) => squash(v ? String(v) : "").slice(0, n);
  function criterion(tags) { for (const t of Array.isArray(tags) ? tags : []) { const m = /^wcag(\d)(\d)(\d{1,2})$/.exec(String(t)), sc = m && m.slice(1).join("."); if (sc && table("wcag").some(w => w[0] === sc)) return sc; } return null; }
  const affected = sc => { const w = table("axe_who"), k = sc.slice(0, sc.lastIndexOf(".")); return own(w, sc) ? w[sc] : own(w, k) ? w[k] : ["screen-reader"]; };
  function items(raw, kind) {
    if (!Array.isArray(raw)) throw new Error(`${kind} must be a list, as axe-core writes it`);
    const out = [];
    raw.forEach(v => {
      const sc = obj(v) ? criterion(v.tags) : null; if (!sc) return;
      (Array.isArray(v.nodes) ? v.nodes : []).filter(obj).forEach(n => {
        const t = n.target, impact = n.impact || v.impact;
        out.push({ rule: str(v.id, 60), sc, help: str(v.help, 160), impact: own(Core.rank, impact) ? impact : "moderate", html: str(n.html, 600), target: str(Array.isArray(t) && t.length ? t[t.length - 1] : t, 200), why: str(n.failureSummary, 300).replace(/^Fix (?:any|all) of the following: ?/, "") });
        if (out.length > 500) throw new Error("up to 500 elements in one result");
      });
    });
    return out;
  }
  function read(data, pages) {
    const runs = Array.isArray(data) ? data : [data], out = {};
    if (!runs.length || runs.length > 100) throw new Error("send the results of 1 to 100 pages");
    runs.forEach(r => {
      if (!obj(r) || !("violations" in r) || typeof r.url !== "string") throw new Error("this isn't an axe-core result: url and violations are missing");
      let path = r.url.replace(/^[a-zA-Z][\w+.-]*:/, "").replace(/^\/\/[^/?#]*/, "").replace(/[?#].*$/s, ""); try { path = decodeURIComponent(path); } catch (e) { /* as it is */ }
      path = path.replace(/\/+$/, "") || "/"; if (!own(pages, path)) throw new Error(`${path.slice(0, 80)} isn't a page of this site`);
      const e = obj(r.testEngine) ? r.testEngine : {};
      out[path] = { path, tool: str(e.name || "axe-core", 40), version: str(e.version, 20), violations: items(r.violations, "violations"), unsure: items(r.incomplete || [], "incomplete"), passes: Array.isArray(r.passes) ? uniq(r.passes.filter(obj).map(p => str(p.id, 60))).sort(cmp) : [] };
    });
    return out;
  }
  function tag(html) { const n = parse(html).children[0]; if (!n) return null; const a = {}; names(n).filter(k => k !== "class" && k !== "style").forEach(k => { a[k] = squash(n.attrs[k] || ""); }); return [n.tag, a, new Set(squash(n.attrs.class || "").split(" ").filter(Boolean))]; }
  const same = (a, b) => !!a && !!b && a[0] === b[0] && Object.keys(a[1]).every(k => own(b[1], k) && b[1][k] === a[1][k]) && Array.from(a[2]).every(c => b[2].has(c));
  function merge(run, findings) {
    const axe = table("axe"), mine = findings.filter(f => f.path === run.path), tags = mine.map(f => tag(f.snippet)), seen = new Set(), extra = [], rule = r => own(axe, r) ? axe[r] : null;
    run.violations.forEach(v => {
      const is = rule(v.rule), t = tag(v.html), hits = is ? mine.map((f, i) => i).filter(i => mine[i].rule === is && same(tags[i], t)) : [];
      if (hits.length) hits.forEach(i => seen.add(i)); else if (!extra.some(x => x.rule === v.rule && x.html === v.html)) extra.push(v);
    });
    const bad = new Set(run.violations.map(v => rule(v.rule))), cleared = new Set(run.passes.map(rule).filter(r => r && !bad.has(r)));
    return { both: seen.size, extra, doubt: mine.filter((f, i) => !seen.has(i) && cleared.has(f.rule)).map(f => ({ rule: f.rule, path: f.path, evidence: f.evidence })) };
  }
  function causes(runs, findings, pages) {
    const groups = new Map(), level = Object.fromEntries(table("wcag").map(w => [w[0], w[1]]));
    Object.keys(runs).sort(cmp).forEach(p => merge(runs[p], findings).extra.forEach(v => { const k = JSON.stringify([v.rule, v.html]); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(Object.assign({}, v, { path: p })); }));
    const out = sortBy(Array.from(groups.values()), vs => [vs[0].rule, vs[0].html]).map((vs, i) => {
      const v = vs[0], ps = uniq(vs.map(x => x.path)).sort(cmp);
      return { id: "B" + String(i + 1).padStart(2, "0"), rule: "browser/" + v.rule, sc: v.sc, level: level[v.sc], impact: v.impact, title: v.help, why: v.why, people: affected(v.sc), sig: v.html, pages: ps, count: vs.length, scope: ps.length === pages && pages > 1 ? "sitewide" : ps.length > 1 ? "template" : "page", evidence: uniq(vs.map(x => x.why || x.target)).sort(cmp).slice(0, 6) };
    });
    return sortBy(out, c => [-Core.rank[c.impact], c.rule, c.sig]);
  }
  function join(conf, extra) {
    const out = conf.map(c => Object.assign({}, c));
    extra.forEach(c => {
      let a = out.find(x => x.sc === c.sc); if (!a) out.push(a = { sc: c.sc, name: table("wcag").find(w => w[0] === c.sc)[2], status: "Supports", pages: [] });
      a.status = Core.rank[c.impact] >= 3 || a.status === "Does not support" ? "Does not support" : "Partially supports"; a.pages = uniq(a.pages.concat(c.pages)).sort(cmp);
    });
    return sortBy(out, c => c.sc.split(".").map(Number));
  }
  const unsure = runs => sortBy(uniq(Object.keys(runs).flatMap(p => runs[p].unsure.map(v => v.sc + " " + p))).map(x => { const [sc, path] = x.split(" "); return { sc, path }; }), u => [u.sc, u.path]);

  return { SHEET, digest, Site, snapshot, changes, settle, queue, clean, check, rank, match, alike, gone, pageName, draft, problems, later, read, merge, causes, join, unsure };
});
