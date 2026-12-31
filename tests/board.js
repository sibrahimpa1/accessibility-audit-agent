/* Drives the demo's state (web/board.js) the way people would, and prints what happened. */
const fs = require("fs"), Core = require("../web/core.js"), D = JSON.parse(fs.readFileSync(0, "utf8")), B = require("../web/board.js")(Core, D, require("../web/upkeep.js"));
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
// visitors, tests that expire and browser results
S = B.fresh(); as("priya"); const st = id => B.voiceStatus(S, B.voice(S, id));
out.voices = S.voices.map(r => [r.cause && r.cause.split("|")[0], st(r.id)]); out.expired = Object.values(B.tested(S)).filter(m => m.stale).map(m => m.sc || m.stale.why).length; out.first = B.tests(S)[0];
const dated = B.due(S, B.view(S).causes.find(c => c.rule === "keyboard"));
out.dates = [dated, no("reply", "V-01", B.voiceDraft(S, B.voice(S, "V-01")).replace(/by \d+/, "by 9"))];
go("reply", "V-01", B.voiceDraft(S, B.voice(S, "V-01"))); out.answered = st("V-01"); go("approve", "F-datepicker-button"); as("tom"); out.devReply = no("reply", "V-02", "x"); go("ship", "F-datepicker-button"); out.gone = [st("V-01"), B.voiceDraft(S, B.voice(S, "V-01"))];
as("ruth"); go("reply", "V-01", out.gone[1]); out.told = st("V-01"); as("priya");
out.tell = [go("tell", { path: "/help", who: "screen-reader", text: "The help page is read out in the wrong voice, write to me at x@example.com", contact: "" }), B.voice(S, "V-06").text];
go("match", "V-04", B.view(S).causes.filter(c => c.rule === "image-alt" && c.pages.includes("/news/new-vessel")).map(c => B.core.causeKey(c))[0]); out.matched = B.voice(S, "V-04").title;
const f0 = B.report(S).rows.filter(r => r.result === "Does not support").length; out.axe = go("axe", D.axe); out.more = B.report(S).rows.filter(r => r.result === "Does not support").length - f0; out.both = B.browser(S).map(b => [b.path, b.both, b.extra.length, b.changed]); out.unsure = B.tests(S).filter(q => q.why === "unsure").map(q => q.sc);
go("record", "2.1.2", "Supports", ""); out.retest = B.tests(S).some(q => q.sc === "2.1.2"); out.reload2 = JSON.stringify(B.load(JSON.stringify(S))) === JSON.stringify(S);
out.bad2 = [bad2(x => { x.voices[0].cause = 5; }), bad2(x => { x.axe["/book"].violations[0].impact = "<b>"; }), bad2(x => { x.manual["2.1.2"].seen = { "/": ["<img>"] }; }), bad2(x => { x.voices[0].day = "2026-99-99"; })];
function bad2(f) { const x = JSON.parse(JSON.stringify(S)); f(x); return B.load(JSON.stringify(x)); }
console.log(JSON.stringify(out));
