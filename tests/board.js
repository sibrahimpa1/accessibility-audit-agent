/* Drives the demo's state (web/board.js) the way people would, and prints what happened. */
const fs = require("fs"), Core = require("../web/core.js"), D = JSON.parse(fs.readFileSync(0, "utf8")), B = require("../web/board.js")(Core, D);
const out = {};
let S = B.fresh();
const as = who => { S = Object.assign({}, S, { who }); };
const go = (n, ...a) => { const [next, msg] = B.act(S, n, ...a); S = next; return msg; };
const no = (n, ...a) => { try { B.act(S, n, ...a); return null; } catch (e) { return e.message; } };
const ids = D.fixes.filter(f => !f.ticket).map(f => f.id);

out.refused = {
  shipByLead: no("ship", "F-swap-name"), brandOnly: no("colour", "F-contrast-footer", "#000000"), ticket: no("approve", "T-captions-crossing"),
  signFirst: (as("ruth"), no("sign")), clientApprove: no("approve", "F-swap-name"), policy: no("policy", { block_at: "minor", focus: true }),
  weak: (as("ines"), no("colour", "F-contrast-footer", "#999999")), css: no("colour", "F-contrast-footer", "#000000;}*{display:none}"), short: no("reject", "F-swap-name", "no"),
  unready: (as("tom"), no("ship", "F-swap-name")), blocked: no("merge", 231),
};
// every fix in a shuffled order, with the footer pull request rebased in the middle
as("priya"); go("many", "approve", ids); as("ines"); go("colour", "F-contrast-footer", "#1d2433"); out.again = B.status(S, B.fixById["F-contrast-footer"]);
go("many", "approve", ids); as("priya"); go("approve", "F-contrast-footer"); go("assign", "T-captions-crossing", "Harbour Media");
as("tom");
const order = ids.concat("T-captions-crossing").map((id, i) => [(i * 7919) % 23, id]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
go("suggest", 231, 0, "items"); go("merge", 231); go("merge", 233); go("suggest", 234, 0, "focus"); go("merge", 234); go("merge", 235);
order.forEach((id, i) => { if (B.status(S, B.fixById[id]) !== "cleared") go("ship", id); });
out.conflict = B.gate(S, 232).verdict; go("rebase", 232); out.rebased = B.gate(S, 232).verdict; go("suggest", 232, 0, "items"); out.fixed = B.gate(S, 232).verdict; go("merge", 232);
out.swap = B.site(S).pages["/book"].match(/<button[^>]*swap[^>]*>/)[0]; out.left = B.view(S).findings.map(f => f.rule); out.web = B.site(S); out.score = B.view(S).score;
// the statement goes stale when the site changes under it
as("priya"); go("ready"); as("ruth"); go("sign"); out.signed = B.statement(S); as("priya"); go("record", "2.1.2", "Does not support", "Trap in the calendar"); out.stale = B.statement(S);
out.reload = JSON.stringify(B.load(JSON.stringify(S))) === JSON.stringify(S);
// saved state is checked
const bad = f => { const x = JSON.parse(JSON.stringify(S)); f(x); return B.load(JSON.stringify(x)); };
out.bad = [B.load("{"), B.load("null"), bad(x => { x.who = "__proto__"; }), bad(x => { x.fx["F-contrast-footer"].colour = "red;}"; }), bad(x => { x.ops[0].edits = [{ file: "/etc", before: "a", after: "b" }]; }), bad(x => { x.ops[1].edits[0].before = "gone"; }), bad(x => { x.plan.must = ["cats"]; }), bad(x => { delete x.orders; })];
// the plan, audited
S = B.fresh(); const p = B.plan(S); out.plan = p; out.through = Object.keys(D.tables.people).filter(g => B.planned(S, p.order).journey.every(j => j.people[g].status !== "blocked"));
as("ruth"); go("decide", "E-01", true); out.inForce = B.inForce(S).length; out.dup = (as("priya"), no("propose", { ground: "scheduled" }, B.view(S).causes.find(c => c.rule === "video-caption")));
console.log(JSON.stringify(out));
