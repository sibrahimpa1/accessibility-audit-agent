"""Problems found by giving the audit ordinary web pages, and the service two people at once."""
import re
import shutil
import threading

import pytest

from curbcut import audit, check, dom, gate, rules as R, service as S, sitebuild
from curbcut.site import PAGES, PULLS
from test_hardening import drain, findings, make, ready
from test_parity import js

LINK = '<a href="/fares">See all fares</a>'


# --- pages that used to stop the audit --------------------------------------------------------------

@pytest.mark.parametrize("html,css", [
    ('<img data-src="lazy.jpg">', ""), ('<meta name="viewport" content="maximum-scale=1.0.0">', ""), (LINK, "a{width:1.2.3px}")])
def test_an_odd_page_is_audited_not_a_crash(html, css):
    res = audit.run({"pages": {"/": f"<html lang=en><title>t</title>{html}</html>"}, "css": css})
    assert res["pages"]["/"]["sr"] is not None


def test_a_lazy_image_on_one_page_does_not_take_the_service_down():
    svc, clock = make()
    svc.cms_published("/help", "Leo", PAGES["/help"].replace("<h1>", '<img data-src="/a.jpg"><h1>'))
    drain(svc, clock, 2)
    assert [j["status"] for j in svc.jobs.list()] == ["done"] and svc.plan("priya", 12)["order"]


# --- barriers that were missed ----------------------------------------------------------------------

@pytest.mark.parametrize("rule,html,css", [
    ("focus-visible", LINK, ":focus{outline:none}"), ("focus-visible", LINK, "*{outline:0}"),
    ("focus-visible", LINK, "a:focus-visible{outline:0 none}"),
    ("meta-viewport", '<meta name="Viewport" content="width=device-width, user-scalable=0">', ""),
    ("color-contrast", LINK, "body{background:#111;color:#fff}"),                        # an unstyled link is blue, not white
    ("color-contrast", '<style>.q{color:#ccc}</style><p class="q">Fares</p>', ""),
    ("color-contrast", "<p>Fares</p>", '.i::before{content:"}"} p{color:#ccc}'),
    ("color-contrast", "<h1>Fares</h1>", "h1{font:14px/1.4 Arial;color:#888}"),
    ("button-name", '<button><span aria-hidden="true">×</span></button>', ""),
    ("button-name", "<button><svg><style>.a{fill:red}</style></svg></button>", ""),
    ("target-size", '<button class="x">×</button>', ".x{width:1rem;height:1rem;padding:0}")])
def test_barriers_a_person_would_meet_are_found(rule, html, css):
    assert findings(html, css, rule)


def test_an_icon_title_is_not_the_page_title_and_a_page_without_html_has_no_language():
    fs, _ = R.check_page("/", "<body><svg><title>Menu</title></svg><p>Hi</p>", "")
    assert {f["rule"] for f in fs} == {"document-title", "html-lang"}


# --- things reported that stop nobody ---------------------------------------------------------------

@pytest.mark.parametrize("html,css", [
    ("<img src=line.png alt>", ""), ('<img src="line.png" role="presentation">', ""),
    ('<noscript><img src="https://t.example/p.gif"></noscript>', ""), ("<template><img src=a.png></template>", ""),
    (LINK, 'a{color:#036}a[href^="http"]{color:#ccc}'),
    (LINK, "a{color:#036}*:focus{outline:none} :focus-visible{outline:2px solid #000}"),
    (LINK, "a{color:#036}a:focus{outline:none;box-shadow:0 0 0 3px #036}"),
    ("<button disabled>Pay</button>", "button{color:#999}"), ('<input type="reset"><input type="SUBMIT"><input type="image" src="a.png" alt="Search">', ""),
    ('<p class="m">Muted<p>Normal', ".m{color:#767676}.m p{color:#ccc}"), ('<table role="presentation"><tr><td>a</table>', ""),
    ('<div style="display:none"><input name="q"></div>', ""), ("<p>On a photo</p>", "p{background-color:#000;background-image:url(a.jpg);color:#222}"),
    ('<a href=/x/>Fares and times</a>', "a{color:#036}"), ('<a class="x" href="/f">Fares</a>', "a{color:#036}.x{display:inline-block;height:16px;padding:8px}"),
    ('<span class="v">Skip</span>', ".v{position:absolute;width:1px;height:1px;color:#fff}")])
def test_ordinary_markup_is_not_reported(html, css):
    assert [(f["rule"], f["evidence"]) for f in findings(html, css)] == []


def test_a_hidden_link_is_counted_once():
    assert len(findings('<div aria-hidden="true"><div aria-hidden="true">' + LINK + "</div></div>", rule="aria-hidden-focus")) == 1


# --- the gate and GitHub ----------------------------------------------------------------------------

def told(svc):
    return [(c["number"], c["state"]) for c in svc.adapters["GitHub checks"].calls]


def test_github_hears_about_a_verdict_that_comes_back():
    svc, clock = make()
    svc.open_pull("tom", PULLS[0])  # keyboard: critical
    svc.open_pull("tom", {"number": 9, "title": "Photo", "edits": [{"file": "/", "before": "<h1>", "after": '<img src="/new.jpg"><h1>'}]})
    for level in ("critical", "serious"):
        svc.set_policy("priya", {"block_at": level, "focus": True})
        drain(svc, clock, 1)
    assert svc.pull(9)["result"]["verdict"] == "fail" and told(svc)[-1] == (9, "failure")


def test_a_late_retry_cant_put_an_old_verdict_back():
    svc, clock = make()
    edit = {"file": "/", "before": "<h1>", "after": '<img src="/new.jpg"><h1>'}
    svc.adapters["GitHub checks"].fail_next(1)
    svc.open_pull("tom", {"number": 9, "title": "Photo", "edits": [edit]})
    svc.jobs.run_due()
    svc.open_pull("tom", {"number": 9, "title": "Photo", "edits": [dict(edit, after='<img src="/new.jpg" alt="The new pier"><h1>')]})
    drain(svc, clock, 10)
    assert told(svc)[-1] == (9, "success") and all(j["status"] == "done" for j in svc.jobs.list("retry") + svc.jobs.list("done"))


def test_an_ended_exception_turns_the_pull_request_red_again():
    svc, clock = make()
    svc.run_audit("priya", "first")
    drain(svc, clock, 1)
    cause = next(d["id"] for d in svc.s.list("deadline") if d["id"].startswith("button-name"))
    e = svc.propose_exception("priya", {"cause": cause, "ground": "scheduled", "until": "2026-12-20", "reason": "The new icon set arrives before the holidays.",
                                        "instead": "Type both ports into the fields."})
    svc.decide_exception("ruth", e["id"], True)
    swap = '<button type="button" class="icon-btn"><svg viewBox="0 0 24 24"></svg></button>'
    svc.open_pull("tom", {"number": 9, "title": "Second swap", "edits": [{"file": "/book", "before": swap, "after": swap + swap}]})
    drain(svc, clock, 1)
    assert told(svc)[-1] == (9, "success")
    clock[0] += 17 * 86400
    svc.check_deadlines()
    drain(svc, clock, 1)
    assert told(svc)[-1] == (9, "failure")


def test_two_clicks_on_merge_merge_once():
    svc, _ = make()
    add = {"file": "/", "before": "<h2>See the crossing</h2>", "after": "<h2>See the crossing</h2>\n<p>New for winter.</p>"}
    svc.open_pull("tom", {"number": 9, "title": "Winter line", "edits": [add]})
    gate_open, got, judge = threading.Barrier(2, timeout=1), [], svc._verdict

    def slow(rec):  # both people get their verdict before either merges, if the code lets them
        r = judge(rec)
        try:
            gate_open.wait()
        except threading.BrokenBarrierError:
            pass
        return r
    svc._verdict = slow
    ts = [threading.Thread(target=lambda: got.append(svc.merge_pull("tom", 9)["status"])) for _ in range(2)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(got) == ["already merged", "merged"] and svc.web["pages"]["/"].count("New for winter") == 1


def test_a_delivery_sent_twice_at_once_changes_the_site_once():
    svc, _ = make()
    look, both, got = svc.jobs.by_key, threading.Barrier(2, timeout=1), []

    def slow(key):
        r = look(key)
        try:
            both.wait()
        except threading.BrokenBarrierError:
            pass
        return r
    svc.jobs.by_key = slow
    ts = [threading.Thread(target=lambda: got.append(svc.cms_published("/help", "Leo", PAGES["/help"], "d1")["duplicate"])) for _ in range(2)]
    [t.start() for t in ts], [t.join() for t in ts]
    assert sorted(got) == [False, True] and len(svc.changes) == 1


# --- fixes, deadlines and exceptions ----------------------------------------------------------------

def test_a_barrier_that_comes_back_gets_a_new_deadline():
    svc, clock = make()
    svc.run_audit("priya", "first")
    drain(svc, clock, 1)
    key = next(d["id"] for d in svc.s.list("deadline") if d["id"].startswith("html-lang"))
    for days, html in ((1, PAGES["/help"].replace("<html>", '<html lang="en">')), (30, PAGES["/help"])):
        clock[0] += days * 86400
        svc.cms_published("/help", "Leo", html)
        drain(svc, clock, 1)
    d = svc.s.get("deadline", key)
    assert d["_status"] == "open" and d["due_ts"] > clock[0]
    clock[0] += 31 * 86400
    svc.check_deadlines()
    drain(svc, clock, 1)
    assert svc.s.get("deadline", key)["_status"] == "overdue"


def test_every_shipped_fix_is_checked_after_its_own_wait():
    svc, clock = make()
    svc.update_setting("sam", "verify_after_min", 5)
    for fid in ("F-help-lang", "F-help-title"):
        ready(svc, fid)
        svc.ship("tom", fid)
        drain(svc, clock, 20)  # both within one hour
    assert [x["_status"] for x in svc.s.list("shipped")] == ["holding", "holding"]


def test_a_fix_that_failed_to_ship_can_be_shipped_again():
    svc, clock = make()
    ready(svc, "F-help-lang")
    svc.adapters["GitHub"].fail_next(4)
    job = svc.ship("tom", "F-help-lang")["id"]
    drain(svc, clock, 60)
    assert svc.jobs.get(job)["status"] == "dead"
    svc.error_action("sam", job, "drop")
    assert not svc.ship("tom", "F-help-lang")["duplicate"]
    drain(svc, clock, 1)
    assert svc.board.state["F-help-lang"]["shipped"]


def test_a_regressed_fix_that_is_repaired_holds_again():
    svc, clock = make()
    ready(svc, "F-help-lang")
    svc.ship("tom", "F-help-lang")
    drain(svc, clock, 70)
    good = svc.web["pages"]["/help"]
    for html, want in ((PAGES["/help"], "regressed"), (good, "holding")):
        svc.cms_published("/help", "Leo", html)
        drain(svc, clock, 1)
        assert svc.s.get("shipped", "F-help-lang")["_status"] == want


def test_a_ground_that_is_not_a_word_is_refused():
    svc, clock = make()
    svc.run_audit("priya", "first")
    drain(svc, clock, 1)
    with pytest.raises(ValueError):
        svc.propose_exception("priya", {"cause": svc.s.list("deadline")[0]["id"], "ground": ["scheduled"]})


def test_two_files_for_one_address_are_both_audited(tmp_path):
    (tmp_path / "about").mkdir()
    (tmp_path / "about.html").write_text("<p>one</p>")
    (tmp_path / "about" / "index.html").write_text("<p>two</p>")
    assert sorted(gate.load_dir(tmp_path)["pages"].values()) == ["<p>one</p>", "<p>two</p>"]


# --- a page from outside ----------------------------------------------------------------------------

BREAD = (sitebuild.WEB / "example.html").read_text(encoding="utf-8")


def test_the_fixed_copy_keeps_the_page_and_leaves_what_a_person_must_decide():
    r = check.check(BREAD)
    fixed = r["fixed"]
    assert {c["rule"] for c in check.check(fixed["html"])["causes"]} == {"image-alt", "heading-order", "link-purpose"}
    assert fixed["score"] > r["score"] and fixed["people"]["keyboard"] == "ok" and r["people"]["keyboard"] == "blocked"
    back = fixed["html"]
    for c in reversed(fixed["changes"]):
        assert c["after"] in back
        back = back.replace(c["after"], c["before"], 1)
    assert back == BREAD


def test_a_stylesheet_of_its_own_is_fixed_too():
    r = check.check('<html lang="en"><title>t</title><p class="a">Hi</p>', "/* soft */ h1, .a { color : #bbb !important; }")["fixed"]
    assert r["left"] == 0 and r["css"].startswith("/* soft */ h1, .a { color:#") and "!important" in r["css"]


@pytest.mark.parametrize("html,css", [("", ""), ("  ", ""), (None, ""), ("<p>", 7), ("x" * 400_001, "")])
def test_a_check_needs_a_page_of_a_sensible_size(html, css):
    with pytest.raises(ValueError):
        check.check(html, css)


def test_a_check_through_the_api_stores_nothing():
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, _ = make()
    c = TestClient(make_app(svc))
    before = svc.s.x("SELECT COUNT(*) FROM records").fetchone()[0]
    r = c.post("/api/check", json={"html": BREAD}, headers={"X-User": "ruth"})
    assert r.status_code == 200 and len(r.json()["fixed"]["changes"]) == 12
    assert c.post("/api/check", json={"html": BREAD}).status_code == 401
    assert c.post("/api/check", json={"html": ""}, headers={"X-User": "ruth"}).status_code == 409
    assert svc.s.x("SELECT COUNT(*) FROM records").fetchone()[0] == before


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_pasted_page_cant_run_load_or_leave_anything():
    html = """<base href="https://e.example/"><meta http-equiv="refresh" content="0;url=https://e.example/"><body onload="x()"><script src="https://e.example/a.js"></script>
<img/onerror=x() src="https://e.example/a.png"><iframe src="https://e.example"></iframe><link rel=stylesheet href="https://e.example/a.css">
<p style="background:url('https://e.example/b.png')">hi</p><style>@import "https://e.example/c.css";p{background:url(https://e.example/d.png)}</style><!-- open <p> --><textarea><script>x()"""
    out = js([{"kind": "framed", "html": html, "css": "p{background:url(https://e.example/f.png)}</style><script>x()</script>"}])[0]
    tags = re.sub(r"<style[^>]*>.*?</style>", lambda m: "" if "e.example" not in m.group(0) else m.group(0), out, flags=re.S)  # text to a browser
    tags = re.sub(r"<textarea.*?</textarea>|\sdata-x\w+=\"[^\"]*\"", "", tags, flags=re.S)  # kept as inert data
    assert "e.example" not in tags and tags.count("<script>") == 1 and not re.search(r"[\s/]on\w+\s*=", tags)


def test_a_rule_is_never_missed_because_of_where_it_is_filed():
    css = "p{a:1}P.x{a:2}.x.y{a:3}#k.x{a:4}.x#k{a:5}[class]{a:6}*{a:7}.x[id=k]{a:8}div>.y{a:9}div p{a:10}a:hover{a:11}.a.b,p#q{a:12}::after{a:13}"
    root = dom.parse('<div id=k class="x y"><p class="y x">1<p id=q class=x>2</div><p id="">3<b class="b a">4</b></p>')
    rules = dom.sheet(root, css)
    for n in root.walk():
        every = [i for i, (sel, _) in enumerate(rules) if ":" not in sel and dom.selector_matches(n, sel)]
        assert sorted(i for i, sel, _ in rules.near(n) if dom.selector_matches(n, sel)) == every


def test_a_check_has_a_ceiling_on_elements_and_on_audits(monkeypatch):
    with pytest.raises(ValueError, match="elements"):
        check.check("<b>" * 5_001)
    runs = []
    real = audit.run_site
    monkeypatch.setattr(audit, "run_site", lambda web: runs.append(1) or real(web))
    page = '<html lang="en"><title>t</title>' + "".join(f'<div onclick="go({i})">Go {i}</div>' for i in range(1_500))
    r = check.check(page)
    assert r["fixed"]["left"] and r["fixed"]["changes"] and len(runs) < 30
