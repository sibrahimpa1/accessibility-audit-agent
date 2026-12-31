"""The browser engine (web/core.js) and Python must decide the same thing on the same input."""
import itertools
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from curbcut import audit, browser as Br, check, dom, evidence as Ev, exceptions as X, fixes as F, focus, gate, plan, report, sitebuild, site as S, visitors as V
from curbcut import rules as R

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
RES = audit.run()
FIXES = F.propose(RES["web"], RES["findings"], RES["causes"])
STEPS = [p for p, _ in S.JOURNEY]


def js(cases):
    data = json.dumps({"tables": sitebuild.tables(), "cases": cases})
    out = subprocess.run(["node", str(ROOT / "tests" / "parity.js")], input=data, capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def plain(x):
    return json.loads(json.dumps(x))


def contracts():
    after = F.apply_all(RES["web"], FIXES)
    _, roots = audit.run_site(after)
    return {p: focus.record(roots[p], after["css"]) for p in STEPS}


def py_audit(web):
    fs, roots = audit.run_site(web)
    n = len(web["pages"])
    tab = [audit.tab_path(roots[p], fs, web["css"])["stops"] for p in web["pages"]]
    return plain({
        "findings": [[f["rule"], f["path"], f["sig"], f["evidence"], f["node"], f["snippet"], f["impact"], f.get("css"), f.get("ratio")] for f in fs],
        "causes": audit.causes(fs, n), "score": audit.score(fs), "journey": audit.journey(fs),
        "conformance": [[c["sc"], c["status"], c["pages"]] for c in audit.conformance(fs)],
        "sr": [audit.screen_reader(roots[p], [f for f in fs if f["path"] == p]) for p in web["pages"]],
        "stops": [[[[s["key"], s["node"], s["label"]] for s in part] for part in focus.stops(roots[p], web["css"])] for p in web["pages"]],
        "seen": [[[s["node"], s["visible_focus"], s["hidden"]] for s in t] for t in tab]})


def test_contrast_in_the_page_matches_python():
    pairs = [[f["fg"], f["bg"]] for f in RES["findings"] if f["rule"] == "color-contrast"]
    for fx in FIXES:
        if fx.get("swatch"):
            pairs += [[o["color"], b] for o in fx["swatch"]["options"] for b in fx["swatch"]["bgs"]]
    assert js([{"kind": "contrast", "pairs": pairs}])[0] == [round(dom.contrast(a, b), 4) for a, b in pairs]


ODD = {"pages": {"/x": """<!DOCTYPE html><html lang=en><head><title>T &amp; Co</title><style>p{color:red}</style><script>if (a<b) x("</p>")</script></head>
<body class='a  b'><!-- <img src=x> --><P ID=one>Fish &#38; chips &pound;5 &unknown;</P><div onclick="go()" tabindex=0>ok</div><div role=button onclick=go()>dead</div>
<ul><li>one<li>two</ul><button disabled>off</button><button tabindex=3></button><input type=checkbox><label>Name <input name="n"></label>
<table><tr><td>a<td>b</table><a href='/q' aria-labelledby="one two">x</a><b id="two">2</b><img alt="Photo of a cat" src=c.png><img alt src="d.png">
<h2>H</h2><h4 style="color:#aaa">deep</h4><p hidden>no</p><span class="big soft">s</span><br/><svg/><i>after</i>
<nav><a href="/1">Here.</a><a href="/1">more</a></nav></body></html>"""},
       "css": """@import "x.css"; :root{--c:#999;--d:var(--c)} /* p{color:#fff} */ @media (max-width:9px){span{color:#fff}} .soft{color:var(--d)} span.big{font-size:2rem;font-weight:bold}
#one{color:#888 !important} p{color:#000} nav > a{color:#bbb;width:20px} body a[href="/q"]{color:rgb(200, 200, 200)} i{color:rgba(0,0,0,.1)} button{min-width:10px}
a:focus,button:focus{outline:0} button:focus-visible{outline:2px solid} li{background:url(x.png);color:#777}"""}


def test_audit_matches_on_the_site_every_fix_every_pull_request_and_odd_markup():
    webs = [RES["web"], F.apply_all(RES["web"], FIXES), ODD]
    webs += [F.apply(F.copy(RES["web"]), fx) for fx in FIXES if not fx["ticket"]]
    webs += [gate.head_of(RES["web"], p["edits"]) for p in S.PULLS]
    got = js([{"kind": "audit", "web": w} for w in webs])
    for w, g in zip(webs, got):
        want = py_audit(w)
        for part in want:
            assert g.get(part) == want[part], (part, g.get("stack"))


BITS = ("<p>", "<p class=a>", "</p>", "<div class='b c'>", "</div>", "<ul><li>", "<li>", "</ul>", "<table>", "<tr>", "<td>", "<th>", "</table>", "<a href=/x/>", "<a href='/y' class=\"b\">", "</a>",
        "<button>", "<button disabled title=T>", "</button>", "<img alt src=a.png>", "<img data-src=b.jpg>", "<img src='IMG_1.jpg' alt='IMG_1.jpg'>", "<svg><title>Icon</title><path/></svg>", "<svg/>", "<style>.b{color:#bbb}</style>",
        "<script>if (a<b) '</p>'</script>", "<noscript><img src=t.gif></noscript>", "<template><p class=a>x</template>", "<!-- c -->", "<!-->", "<!doctype html>", "&eacute; &#146; &#0; &nope;", " plain text ", "1 < 2", "<", "</", "</3>",
        "<label>Name", "</label>", "<input>", "<input type=RESET>", "<input type=image alt=Go>", "<select><option>one<option>two</select>", "<h1>", "</h1>", "<h4>Deep</h4>", "<div aria-hidden=true>", "<div hidden>",
        "<span onclick='go()'>", "</span>", "<textarea></p>", "</textarea>", "<fieldset disabled>", "</fieldset>", "<html lang=''>", "<title>T &amp; <b></title>", "<meta name=Viewport content='user-scalable=0'>", "<video><source src=v.mp4></video>",
        "<table role=presentation>", "<div style='color:#ccc;background:url(x.png)'>", "<p title=it's>", "<div inert>", "<summary>", "<details>", "<constructor>", "\u0130", "\u00a0")
SHEET = """:focus{outline:0} .b:focus-visible{box-shadow:0 0 3px #000} .a{color:#999;content:"}"} a[href^="/x"]{color:#aaa} [class~=c]{font:bold 12px/1.4 Arial;color:#888;background:#eee}
.b{color:#777;&:hover{background:#000}} button{width:1rem;padding:2px 3px} a.b{display:inline-block;height:10px} li{visibility:hidden} li .a{visibility:visible} span{opacity:.5} /* open"""


def test_both_read_broken_markup_the_same_way():
    rnd = random.Random(11)
    webs = [{"pages": {"/x": "".join(rnd.choice(BITS) for _ in range(rnd.randint(1, 30)))}, "css": rnd.choice(("", SHEET))} for _ in range(400)]
    for w, g in zip(webs, js([{"kind": "audit", "web": w} for w in webs])):
        want = py_audit(w)
        assert {k: g.get(k) for k in want} == want, (w["pages"]["/x"], g.get("stack"))


def test_checking_a_page_from_outside_matches():
    rnd = random.Random(5)
    pages = [((ROOT / "web" / "example.html").read_text(encoding="utf-8"), "")] + [(p, S.CSS) for p in S.PAGES.values()]
    pages += [("x" + "".join(rnd.choice(BITS) for _ in range(rnd.randint(5, 40))), SHEET) for _ in range(60)]
    for (html, css), got in zip(pages, js([{"kind": "check", "html": h, "css": c} for h, c in pages])):
        r = check.check(html, css)
        assert got.get("fixed") == plain(r["fixed"]), got.get("stack")
        assert (got["score"], got["people"], got["sr"]) == (r["score"], r["people"], plain(r["screen_reader"]))
        assert r["fixed"]["left"] + len(r["fixed"]["changes"]) <= sum(c["count"] for c in r["causes"])


def test_applying_fixes_matches():
    cases = [fx for fx in FIXES if not fx["ticket"]]
    got = js([{"kind": "fix", "web": RES["web"], "ops": fx["ops"]} for fx in cases])
    assert got == [F.apply(F.copy(RES["web"]), fx) for fx in cases]


def test_gate_matches_for_every_pull_request_and_policy():
    con, cases, want = contracts(), [], []
    footer = next(f for f in FIXES if f["id"] == "F-contrast-footer")
    moved = F.apply(F.copy(RES["web"]), footer)  # main changed under the footer pull request: a conflict
    cover = [["keyboard", '<div class="promo-cta" onclick="applyWinterCode()">']]
    for web, p, level, on in itertools.product((RES["web"], moved), S.PULLS, gate.LEVELS, (True, False)):
        pol = {"block_at": level, "focus": on}
        cases.append({"kind": "gate", "web": web, "edits": p["edits"], "policy": pol, "contracts": con, "covered": cover if on else []})
        want.append(plain(gate.evaluate(web, p["edits"], pol, con, cover if on else [])))
    got = js(cases)
    assert got == want
    assert {w["verdict"] for w in want} == {"pass", "fail", "conflict"}


def test_focus_order_matches_on_shuffled_contracts():
    rnd, cases, want = random.Random(7), [], []
    for p in STEPS:
        html, css = RES["web"]["pages"][p], RES["web"]["css"]
        root = dom.parse(html)
        for _ in range(25):
            exp = focus.record(root, css)
            rnd.shuffle(exp)
            exp = exp[: rnd.randint(1, len(exp))] + [{"key": "main/name:gone", "label": "Gone"}]
            cases.append({"kind": "order", "html": html, "css": css, "expected": exp})
            want.append(plain(focus.compare(exp, root, css)))
    assert js(cases) == want


def test_plan_matches_for_every_budget():
    fx = [{"id": f["id"], "hours": f["hours"], "clears": plan.clears(f, RES["findings"], RES["causes"])} for f in FIXES]
    cases, want = [], []
    for half in range(0, 68, 3):
        for must in ([], ["deaf"], ["screen-reader", "keyboard"]):
            args = {"findings": RES["findings"], "causes": RES["causes"], "fixes": fx, "steps": STEPS, "hours": half / 2, "must": must}
            cases.append(dict(args, kind="plan"))
            want.append(plain(plan.plan(**args)))
    assert js(cases) == want


def test_exception_rules_match():
    today, cases, want = "2026-12-04", [], []
    fix_of = {c: f for f in FIXES for c in f["causes"]}
    for cause in RES["causes"]:
        for ground, until, instead in itertools.product(list(X.GROUNDS) + ["none"], ["2026-12-04", "2026-12-20", "2027-03-01", "2040-01-01", "2026-02-30", None],
                                                        ["", "Call the harbour office to book."]):
            e = {"ground": ground, "until": until, "instead": instead, "reason": "Waiting for the new supplier contract.", "fix_cost": 900, "run_cost": 1e6, "funded": instead == ""}
            f = fix_of.get(cause["id"])
            args = {"e": e, "cause": cause, "fix": f, "findings": RES["findings"], "today": today}
            if until in (None, "2026-02-30"):
                want.append(X.problems(e, cause, f, RES["findings"], today))
                cases.append(dict(args, kind="exception"))
            else:
                want.append([X.problems(e, cause, f, RES["findings"], today), X.state(dict(e, status="accepted"), today)])
                cases.append(dict(args, kind="exception"))
    got = js(cases)
    for g, w, c in zip(got, want, cases):
        assert (g[0] if c["e"]["until"] in (None, "2026-02-30") else g) == w


def test_report_and_statement_match():
    con = contracts()
    _, roots = audit.run_site(RES["web"])
    issues = {p: focus.compare(e, roots[p], RES["web"]["css"]) for p, e in con.items()}
    cap = next(c for c in RES["causes"] if c["rule"] == "video-caption")
    e = {"cause": X.key(cap), "ground": "burden", "until": "2026-12-20", "instead": "Read the <transcript>.", "status": "accepted"}
    manual = {"2.1.2": {"result": "Supports", "note": "", "by": "Priya Nair"}, "1.4.10": {"result": "Partially supports", "note": '=HYPERLINK("x")', "by": "Priya Nair"},
              "1.1.1": {"result": "Supports", "note": "", "by": "Priya Nair"}, "2.4.4": {"result": "Does not support", "note": "Worse by ear", "by": "Priya Nair"}}
    after = audit.run(F.apply_all(RES["web"], FIXES))
    cases, want = [], []
    for r, man, ex, iss in ((RES, manual, [e], issues), (RES, {}, [], None), (after, {}, [], None),
                            (after, {w[0]: {"result": "Supports", "note": "", "by": "P"} for w in report.WCAG}, [], None)):
        rs = report.rows(r["conformance"], r["causes"], man, iss, {x["cause"] for x in ex})
        doc = report.statement_doc(rs, r["causes"], ex, "2026-12-04")
        want.append(plain([rs, report.standing(rs), report.to_csv(rs), doc, report.to_html(rs, doc, "Report <1>", "About")]))
        cases.append({"kind": "report", "conformance": r["conformance"], "causes": r["causes"], "manual": man, "issues": iss, "excepted": [x["cause"] for x in ex],
                      "exceptions": ex, "prepared": "2026-12-04"})
    assert js(cases) == want


def test_people_and_rules_come_from_one_place():
    t = sitebuild.tables()
    assert t["people"] == R.PEOPLE and len(t["wcag"]) == 55


RESULTS = ("Supports", "Partially supports", "Does not support", "Not applicable")


def test_expired_tests_and_the_queue_match():
    rnd, cases, want = random.Random(3), [], []
    odd = lambda: {"pages": {p: "".join(rnd.choice(BITS) for _ in range(rnd.randint(3, 25))) for p in ("/", "/x", "/checkout")}, "css": rnd.choice(("", SHEET, S.CSS, "/* open"))}  # noqa: E731
    shipped = F.apply_all(RES["web"], FIXES)
    pairs = [(RES["web"], RES["web"]), (RES["web"], shipped), (shipped, RES["web"]), (RES["web"], gate.head_of(RES["web"], S.PULLS[0]["edits"]))] + [(odd(), odd()) for _ in range(60)]
    for was, web in pairs:
        results = {sc: rnd.choice(RESULTS) for sc in Ev.GUIDE}
        day = rnd.choice(("2026-11-26", "2025-11-26"))
        unsure = [{"sc": "1.4.13", "path": "/"}, {"sc": "2.4.4", "path": "/nope"}]
        before, site = Ev.Site(was), Ev.Site(web)
        manual = {sc: {"sc": sc, "result": results[sc], "day": day, "by": "P", "seen": Ev.snapshot(before, sc)} for sc in Ev.GUIDE}
        settled = Ev.settle(manual, site, "2026-12-04", 365)
        some = {sc: m for i, (sc, m) in enumerate(settled.items()) if i % 3}
        rows = report.rows([], [], settled)
        want.append({"settled": settled, "queue": Ev.queue(rows, some, site, STEPS, unsure), "rows": rows})
        cases.append({"kind": "evidence", "was": was, "web": web, "results": results, "day": day, "today": "2026-12-04", "rows": rows, "steps": STEPS, "unsure": unsure})
    for w, g in zip(plain(want), js(cases)):
        for part in w:
            assert g.get(part) == w[part], (part, g.get("stack"))


def test_visitor_reports_match():
    rnd, cases, want = random.Random(9), [], []
    bits = [t for _, _, t, _ in V.CASES] + ["mail me at a.b@example.co.uk", "call +44 (0)20 7946 0018 now", "card 4111-1111-1111-1111", "é ünï \u00a0 x", "", "TABLE Columns zoom"]
    for _ in range(200):
        r = {"path": rnd.choice(list(S.PAGES)), "who": rnd.choice([None, *R.PEOPLE]), "text": " ".join(rnd.sample(bits, 2))}
        causes = rnd.sample(RES["causes"], rnd.randint(1, len(RES["causes"])))
        cases.append({"kind": "voice", "report": r, "causes": causes})
        r = dict(r, text=V.clean(r["text"]))
        want.append([r["text"], V.match(r, causes), V.gone(dict(r, cause=X.key(causes[0])), causes[1:])])
    for kind in ("open", "looking", "fixed"):
        for until, today in (("2026-12-18", "2026-12-04"), ("2027-01-03", "2026-12-20"), ("2028-02-29", "2028-02-01")):
            f = {"kind": kind, "title": "Video has no captions", "until": until, "today": today, "instead": rnd.choice(("", "Call us."))}
            texts = [t for t, _ in V.REPLIES] + [f"Thank you for telling us about it, we expect it on {d}." for d in (
                "3 January", "Jan 3rd, 2027", "03.01.27", "3/1", "31 February", "29 Feb", "29 February 2028", "2027-01-03", "2027-13-01", "18th of December", "99/99/99", "0/0/0", "1 May 0000")]
            for t in texts:
                cases.append({"kind": "reply", "text": t, "facts": f, "path": "/book/passengers"})
                want.append([V.problems(t, f), V.draft(f, V.page_name("/book/passengers"))])
    for c, w, g in zip(cases, plain(want), js(cases)):
        assert g == w, c


def test_browser_results_match():
    odd = [{"url": "http://h/x%C3%A9?q#/z", "violations": []}, {"url": "/book/", "violations": [None, {"id": 5, "tags": ["wcag412"], "nodes": [None, {"html": None, "target": [["a"], "b"]}, {"html": "<p", "target": "x"}]}], "incomplete": None, "passes": "x"},
           {"url": "https://h", "violations": [{"id": "image-alt", "impact": "odd", "tags": ["wcag111"], "nodes": [{"html": '<img  height="40" src="/img/logo.svg" WIDTH=160 loading=lazy>', "failureSummary": "Fix all of the following: x"}] * 2}], "passes": [{"id": "link-name"}, {"id": "label"}, {"id": None}]}]
    for data in (S.AXE, odd[1:], [odd[1]], S.AXE + odd[1:]):
        runs = Br.read(data, RES["web"]["pages"])
        cs = Br.causes(runs, RES["findings"], len(RES["web"]["pages"]))
        want = plain([runs, [Br.merge(r, RES["findings"]) for r in runs.values()], cs, [[c["sc"], c["status"], c["pages"]] for c in Br.join(audit.conformance(RES["findings"]), cs)], Br.unsure(runs)])
        got = js([{"kind": "axe", "data": data, "web": RES["web"]}])[0]
        assert got == want, got
    assert "isn't a page" in js([{"kind": "axe", "data": odd[0], "web": RES["web"]}])[0]["error"]
