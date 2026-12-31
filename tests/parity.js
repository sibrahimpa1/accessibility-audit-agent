/* Runs the browser engine on input from tests/test_parity.py and prints what it decided. */
const fs = require("fs");
const Core = require("../web/core.js");
const Up = require("../web/upkeep.js");
const { contrast } = require("../web/contrast.js");
const { tables, cases } = JSON.parse(fs.readFileSync(0, "utf8"));
Core.init(tables);
const bare = f => [f.rule, f.path, f.sig, f.evidence, f.node, f.snippet, f.impact, f.css || null, f.ratio || null];
const run = {
  contrast: c => c.pairs.map(([a, b]) => Math.round(contrast(a, b) * 10000) / 10000),
  audit: c => {
    const [fs, roots] = Core.runSite(c.web), paths = Object.keys(c.web.pages);
    return { findings: fs.map(bare), causes: Core.causes(fs, paths.length), score: Core.score(fs), journey: Core.journey(fs), conformance: Core.conformance(fs).map(x => [x.sc, x.status, x.pages]),
      sr: paths.map(p => Core.screenReader(roots[p], fs.filter(f => f.path === p))), stops: paths.map(p => Core.stops(roots[p]).map(l => l.map(s => [s.key, s.node, s.label]))),
      seen: paths.map(p => Core.stops(roots[p])[0].map(s => [s.node, s.visible, s.silent])) };
  },
  gate: c => Core.evaluate(c.web, c.edits, c.policy, c.contracts, c.covered),
  check: c => {
    const web = Core.ownPage(c.html, c.css), [fs, roots] = Core.runSite(web);
    return { score: Core.score(fs), people: Core.groupsOf(fs), causes: Core.causes(fs, 1).map(x => [x.rule, x.sig, x.count]), sr: Core.screenReader(roots[Core.OWN], fs), fixed: Core.fixedCopy(web) };
  },
  evidence: c => {
    const site = Up.Site(c.web), was = Up.Site(c.was), scs = Object.keys(tables.guide), manual = Object.fromEntries(scs.map(sc => [sc, { sc, result: c.results[sc], day: c.day, by: "P", seen: Up.snapshot(was, sc) }]));
    const settled = Up.settle(manual, site, c.today, 365), some = Object.fromEntries(Object.entries(settled).filter(([sc], i) => i % 3));
    return { settled, queue: Up.queue(c.rows, some, site, c.steps, c.unsure), rows: Core.rows([], [], settled) };
  },
  voice: c => { const r = Object.assign({}, c.report, { text: Up.clean(c.report.text) }); return [r.text, Up.match(r, c.causes), Up.gone(Object.assign({ cause: c.causes[0] && Core.causeKey(c.causes[0]) }, r), c.causes.slice(1))]; },
  reply: c => [Up.problems(c.text, c.facts), Up.draft(c.facts, Up.pageName(c.path))],
  axe: c => { const runs = Up.read(c.data, c.web.pages), fs = Core.runSite(c.web)[0], cs = Up.causes(runs, fs, Object.keys(c.web.pages).length); return [runs, Object.keys(runs).map(p => Up.merge(runs[p], fs)), cs, Up.join(Core.conformance(fs), cs).map(x => [x.sc, x.status, x.pages]), Up.unsure(runs)]; },
  framed: c => Core.framed(c.html, c.css, "", ""),
  order: c => { const r = Core.parse(c.html); r._css = Core.parseCss(c.css); return Core.orderDiff(c.expected, r); },
  plan: c => Core.plan(c.findings, c.causes, c.fixes, c.steps, c.hours, c.must),
  fix: c => Core.applyFix(c.web, c.ops),
  exception: c => [Core.problems(c.e, c.cause, c.fix, c.findings, c.today), Core.state(Object.assign({ status: "accepted" }, c.e), c.today)],
  report: c => { const rs = Core.rows(c.conformance, c.causes, c.manual, c.issues, c.excepted); return [rs, Core.standing(rs), Core.toCsv(rs), Core.statementDoc(rs, c.causes, c.exceptions, c.prepared), Core.toHtml(rs, Core.statementDoc(rs, c.causes, c.exceptions, c.prepared), "Report <1>", "About")]; },
};
console.log(JSON.stringify(cases.map(c => { try { return run[c.kind](c); } catch (e) { return { error: e.message, stack: e.stack }; } })));
