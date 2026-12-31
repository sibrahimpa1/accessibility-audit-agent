"""What keeps the report true after the audit: manual tests that expire, barriers visitors report,
results from a real browser and the weekly message."""
import json
import subprocess
import sys

import pytest

from curbcut import audit, browser as Br, digest as Dg, evidence as Ev, exceptions as X, fixes as F, report as Rp, service as S, site as T, visitors as V
from curbcut.platform.adapters import Mock
from curbcut.platform.auth import Forbidden
from curbcut.platform.store import Store

RES = audit.run()
DAY = 86400


def make(web=None):
    clock = [float(S.T0)]
    svc = S.Service(web or T.site(), Store(clock=lambda: clock[0]), {k: Mock(k) for k in S.ENV})
    svc.run_audit("priya", "baseline")
    svc.jobs.run_due()
    return svc, clock


def publish(svc, clock, path, old, new):
    assert old in svc.web["pages"][path]
    svc.cms_published(path, "Leo", svc.web["pages"][path].replace(old, new, 1))
    clock[0] += 60
    svc.jobs.run_due()


def row(svc, sc):
    return next(r for r in svc.rows() if r["sc"] == sc)


# ---- manual tests
def test_every_criterion_says_what_it_rests_on_and_how_to_test_it():
    assert set(Ev.GUIDE) == {w[0] for w in Rp.WCAG}
    assert all(how.endswith(".") and len(how) < 140 for _, how in Ev.GUIDE.values())


def test_a_pass_stops_counting_when_what_it_rests_on_changes():
    svc, clock = make()
    for sc in ("2.1.2", "3.3.1", "1.4.10"):
        svc.record_manual("priya", sc, "Supports")
    publish(svc, clock, "/about", "since 1968", "since 1969")  # words: none of the three rests on them
    assert all(row(svc, sc)["result"] == "Supports" for sc in ("2.1.2", "3.3.1", "1.4.10"))
    publish(svc, clock, "/about", "<h2>Our fleet</h2>", '<h2>Our fleet</h2><button onclick="more()">More</button>')
    r = row(svc, "2.1.2")
    assert r["result"] == "Not evaluated" and "/about" in r["remarks"] and row(svc, "3.3.1")["result"] == "Supports"
    svc.record_manual("priya", "2.1.2", "Supports")
    assert row(svc, "2.1.2")["result"] == "Supports" and row(svc, "2.1.2")["remarks"] == ""


def test_a_failure_stands_until_somebody_tests_again():
    svc, clock = make()
    svc.record_manual("priya", "3.3.1", "Does not support", "An expired card gives no message")
    publish(svc, clock, "/checkout", 'id="exp" type="text"', 'id="exp" type="text" required')
    r = row(svc, "3.3.1")
    assert r["result"] == "Does not support" and "out of date" in r["remarks"]


def test_a_pass_has_an_age_limit_and_an_unknown_version_does_not_count():
    svc, clock = make()
    svc.record_manual("priya", "2.1.2", "Supports")
    clock[0] += 366 * DAY
    assert "365 days" in svc.tested()["2.1.2"]["stale"]["why"]
    old = {"2.1.2": {"sc": "2.1.2", "result": "Supports", "by": "Priya Nair"}}
    assert Ev.settle(old, Ev.Site(svc.web), "2026-12-05")["2.1.2"]["stale"]


def test_the_signed_statement_goes_with_its_tests():
    svc, clock = make()
    svc.record_manual("priya", "2.1.2", "Supports")
    svc.statement_ready("priya")
    svc.sign_statement("ruth")
    publish(svc, clock, "/about", "<h2>Our fleet</h2>", '<h2>Our fleet</h2><a href="/fleet">The fleet in pictures</a>')
    st = svc.s.get("statement", "current")
    assert st["_status"] == "needs review" and "2.1.2" in st["review_reason"]


def test_the_queue_starts_with_what_was_true():
    svc, clock = make()
    svc.record_manual("priya", "2.1.2", "Supports")
    svc.record_manual("priya", "3.2.2", "Supports")
    assert not {"2.1.2", "3.2.2"} & {q["sc"] for q in svc.test_queue()}
    publish(svc, clock, "/checkout", "<h1>Payment</h1>", '<h1>Payment</h1><button onclick="x()">Use a voucher</button>')
    q = svc.test_queue()
    assert q[0]["sc"] == "2.1.2" and q[0]["why"] == "changed" and q[0]["pages"] == ["/checkout"] and any("onclick" in x for x in q[0]["look"]["/checkout"])
    failing = {r["sc"] for r in svc.rows() if r["result"] in ("Partially supports", "Does not support")}
    assert not failing & {x["sc"] for x in q}  # fix first, then test


def test_nothing_to_test_is_said_so():
    web = {"pages": {"/": "<html lang=en><title>A</title><h1>A</h1></html>"}, "css": ""}
    site = Ev.Site(web)
    rows = Rp.rows(audit.conformance([]), [])
    none = {q["sc"] for q in Ev.queue(rows, {}, site, []) if q["none"]}
    assert none == set(Ev.ONLY)


# ---- visitors
@pytest.mark.parametrize("path,who,text,want", V.CASES)
def test_a_report_finds_its_barrier_or_nothing(path, who, text, want):
    got, _ = V.match({"path": path, "who": who, "text": text}, RES["causes"])
    assert (got.split("|")[0] if got else None) == want


@pytest.mark.parametrize("text,ok", V.REPLIES)
def test_an_answer_keeps_to_the_facts(text, ok):
    f = {"kind": "open", "title": "Control can't be reached by keyboard", "until": "2026-12-18", "today": "2026-12-04", "instead": ""}
    assert (not V.problems(text, f)) == ok


def test_every_draft_passes_its_own_check():
    for kind in ("open", "looking", "fixed"):
        for until in ("2026-12-18", "2027-01-03"):
            f = {"kind": kind, "title": "Video has no captions", "until": until, "today": "2026-12-20", "instead": "The harbour office emails a transcript"}
            assert V.problems(V.draft(f, V.page_name("/book/passengers")), f) == []


def test_dates_are_read_in_every_usual_form():
    f = {"kind": "open", "title": "x", "until": "2027-01-03", "today": "2026-12-20", "instead": ""}
    for d in ("3 January", "3 January 2027", "3rd of January", "January 3, 2027", "2027-01-03", "3/1/2027", "3.1.2027"):
        assert V.problems(f"Thank you for telling us. It will be repaired by {d}, sorry for the trouble.", f) == [], d
    for d in ("4 January", "3 January 2026", "31 February", "1/3/2027"):
        assert V.problems(f"Thank you for telling us. It will be repaired by {d}, sorry for the trouble.", f), d


def test_personal_data_is_taken_out_of_the_text():
    t = V.clean("I am ann@example.com, +44 7700 900 123, card 4111 1111 1111 1111. The 07:00 crossing on 12 December costs £58.00")
    assert "ann@" not in t and "7700" not in t and "4111" not in t and "07:00" in t and "12 December" in t and "£58.00" in t


REPORT = {"path": "/book", "who": "keyboard", "text": "I can't pick a date with the keyboard, the calendar never opens.", "contact": "ann@example.com"}


def test_a_report_from_first_word_to_told():
    svc, clock = make()
    before = next(d for d in svc.s.list("deadline") if d["id"].startswith("keyboard|"))
    vid = svc.receive_report(REPORT)["id"]
    assert svc.receive_report(REPORT) == {"id": vid, "duplicate": True}
    v = svc.visitor_view("priya", vid)
    assert v["cause"] == before["id"] and v["contact"] == "ann@example.com" and svc.visitor_view("tom", vid)["contact"] == "hidden"
    after = svc.s.get("deadline", before["id"])
    assert after["due_ts"] == clock[0] + 10 * DAY < before["due_ts"]  # a person is waiting now
    with pytest.raises(ValueError, match="isn't the date"):
        svc.reply_report("priya", vid, v["draft"].replace("14 December", "9 December"))
    svc.reply_report("priya", vid, v["draft"])
    svc.jobs.run_due()
    mail = svc.adapters["Email"].calls[-1]
    assert mail["to"] == "ann@example.com" and "14 December 2026" in mail["text"]
    assert "ann@example.com" not in json.dumps([dict(r) for r in svc.s.x("SELECT * FROM jobs").fetchall()] + [dict(r) for r in svc.s.x("SELECT * FROM audit").fetchall()])
    # an edit that leaves it broken is not a fix
    div = '<div class="datepick" onclick="openCalendar()">Choose a date</div>'
    publish(svc, clock, "/book", div, div.replace("datepick", "datepick big"))
    assert svc.s.get("visitor", vid)["_status"] == "answered"
    publish(svc, clock, "/book", div.replace("datepick", "datepick big"), '<button type="button" onclick="openCalendar()">Choose a date</button>')
    v = svc.visitor_view("priya", vid)
    assert v["status"] == "fixed" and "is fixed" in v["draft"]
    svc.reply_report("ruth", vid, v["draft"])
    assert svc.s.get("visitor", vid)["_status"] == "closed"
    # the address goes a month after the report is closed
    clock[0] += 31 * DAY
    svc.check_deadlines()
    svc.jobs.run_due()
    assert svc.s.get("visitor", vid)["contact"] is None


def test_a_barrier_that_comes_back_opens_the_report_again():
    svc, clock = make()
    vid = svc.receive_report(REPORT)["id"]
    div, button = '<div class="datepick" onclick="openCalendar()">Choose a date</div>', '<button type="button">Choose a date</button>'
    publish(svc, clock, "/book", div, button)
    assert svc.s.get("visitor", vid)["_status"] == "fixed"
    publish(svc, clock, "/book", button, div)
    r = svc.s.get("visitor", vid)
    assert r["_status"] == "new" and r["back"] and not r["gone"]


def test_a_late_answer_is_escalated_once_and_a_person_has_the_last_word_on_the_match():
    svc, clock = make()
    vid = svc.receive_report(dict(REPORT, who=None, text="The website is not working for me at all, please help."))["id"]
    r = svc.visitor_view("priya", vid)
    assert r["cause"] is None and r["facts"]["kind"] == "looking"
    for _ in range(3):
        clock[0] += 2 * DAY
        svc.check_deadlines()
        svc.jobs.run_due()
    assert sum("has waited" in c["text"] for c in svc.adapters["Email"].calls) == 1
    with pytest.raises(ValueError):
        svc.match_report("priya", vid, next(X.key(c) for c in RES["causes"] if c["rule"] == "video-caption"))  # not on this page
    with pytest.raises(Forbidden):
        svc.match_report("tom", vid, None)
    svc.match_report("priya", vid, next(X.key(c) for c in RES["causes"] if c["rule"] == "keyboard"))
    assert svc.visitor_view("priya", vid)["facts"]["kind"] == "open"
    with pytest.raises(ValueError):
        svc.close_report("priya", vid, "spam")
    svc.close_report("priya", vid, "The visitor sent it twice")


def test_an_exception_decides_the_date_and_the_way_around():
    svc, clock = make()
    key = next(X.key(c) for c in RES["causes"] if c["rule"] == "video-caption")
    e = svc.propose_exception("priya", {"cause": key, "ground": "scheduled", "until": "2026-12-31", "reason": "Harbour Media delivers the captions file at the end of December.",
                                        "instead": "The harbour office emails a transcript on request."})
    svc.decide_exception("ruth", e["id"], True)
    vid = svc.receive_report({"path": "/", "who": "deaf", "text": "The crossing video has no subtitles so I don't know what is said."})["id"]
    f = svc.visitor_view("priya", vid)["facts"]
    assert f["until"] == "2026-12-31" and "transcript" in f["instead"]


@pytest.mark.parametrize("bad", [{"text": "short"}, {"text": 5}, {"path": "/nope"}, {"who": "cats"}, {"contact": "nope"}, {"contact": "a@b.example\nBcc: c@d.example"}, {"contact": ["x"]}, {"text": "x" * 2001}])
def test_a_bad_report_is_refused(bad):
    with pytest.raises(ValueError):
        V.check(dict(REPORT, **bad), T.PAGES)


# ---- a real browser
def axe(path, violations=(), incomplete=(), passes=()):
    return {"url": "https://saltmarsh-ferries.example" + path, "testEngine": {"name": "axe-core", "version": "4.11.0"},
            "violations": list(violations), "incomplete": list(incomplete), "passes": [{"id": p} for p in passes]}


def hit(rule, tag, html, impact="serious", help="Elements must do it right"):
    return {"id": rule, "impact": impact, "tags": ["cat.x", "wcag2a", tag], "help": help, "nodes": [{"html": html, "target": ["#x"], "failureSummary": "Fix any of the following:\n  It is wrong"}]}


AUTOCOMPLETE = hit("autocomplete-valid", "wcag135", '<input id="email" type="email" autocomplete="mail">', help="autocomplete attribute must be used correctly")


def test_only_what_is_new_is_added():
    icon = hit("button-name", "wcag412", '<button class="icon-btn" type="button" data-hydrated="">', "critical")
    run = Br.read(axe("/book", [icon, AUTOCOMPLETE, hit("region", "best-practice", "<div>")], passes=["target-size"]), T.PAGES)["/book"]
    m = Br.merge(run, RES["findings"])
    assert m["both"] == 1 and [x["rule"] for x in m["extra"]] == ["autocomplete-valid"] and {d["rule"] for d in m["doubt"]} == {"target-size"}


def test_a_browser_barrier_counts_until_the_browser_says_it_is_gone():
    svc, clock = make()
    assert row(svc, "1.3.5")["result"] == "Not evaluated"
    out = svc.import_browser("tom", [axe("/account/login", [AUTOCOMPLETE]), axe("/about")])
    svc.jobs.run_due()
    assert out[0]["only_browser"] == 1
    r = row(svc, "1.3.5")
    assert r["result"] == "Does not support" and "/account/login" in r["remarks"]
    assert any("autocomplete" in x for s in svc.statement_doc(svc.audited()) for x in s["list"])
    assert [d["_status"] for d in svc.s.list("deadline") if d["id"].startswith("browser/")] == ["open"]
    publish(svc, clock, "/account/login", "<h1>Sign in</h1>", "<h1>Sign in to your account</h1>")
    assert row(svc, "1.3.5")["result"] == "Does not support" and svc.browser_view()[0]["changed"]
    clock[0] += 60
    svc.import_browser("tom", axe("/account/login"))
    svc.jobs.run_due()
    assert row(svc, "1.3.5")["result"] == "Automated checks pass" or row(svc, "1.3.5")["result"] == "Not evaluated"
    assert [d["_status"] for d in svc.s.list("deadline") if d["id"].startswith("browser/")] == ["closed"]


def test_what_the_browser_could_not_decide_goes_to_a_person():
    svc, _ = make()
    svc.record_manual("priya", "1.4.13", "Supports")
    svc.import_browser("priya", axe("/book", incomplete=[hit("x-hover", "wcag1413", "<a>")]))
    q = next(q for q in svc.test_queue() if q["sc"] == "1.4.13")
    assert q["why"] == "unsure" and q["pages"] == ["/book"]


@pytest.mark.parametrize("bad", [None, [], {}, "x", {"url": "/book"}, {"url": 5, "violations": []}, axe("/nope"), dict(axe("/book"), violations={"a": 1}), [axe("/book")] * 101])
def test_a_file_that_is_not_an_axe_result_is_refused(bad):
    with pytest.raises(ValueError):
        Br.read(bad, T.PAGES)


def test_odd_nodes_do_no_harm():
    odd = {"id": None, "tags": ["wcag412"], "nodes": [None, {"html": None, "target": []}, {"html": "no tag", "target": [["#a", "#b"]]}]}
    run = Br.read(axe("/book/", [odd, None, {"tags": "wcag412"}]), T.PAGES)["/book"]
    assert len(Br.merge(run, RES["findings"])["extra"]) == 2


# ---- the week
def test_the_week_names_the_first_thing_to_do():
    svc, clock = make()
    svc.record_manual("priya", "2.1.2", "Supports")
    publish(svc, clock, "/about", "<h2>Our fleet</h2>", '<h2>Our fleet</h2><a href="/fleet">Pictures</a>')
    svc.receive_report(REPORT)
    d = Dg.build(svc, clock[0])
    assert d["first"] == "Answer V-01 about /book" and any("2.1.2" in x for x in d["lines"]) and "1 visitor waiting for an answer" in d["lines"]
    clock[0] = float(S.at(7, 9))
    svc.tick()
    svc.tick()
    svc.jobs.run_due()
    svc.adapters["Email"].fail_next(1)
    texts = [c["text"] for c in svc.adapters["Slack"].calls if c["text"].startswith("Accessibility this week")]
    assert len(texts) == 1 and "First: Answer V-01" in texts[0]
    assert sum(c["event"] == "digest" for c in svc.adapters["Webhook"].calls) == 1


def test_a_service_without_an_audit_has_an_empty_week():
    svc = S.Service(T.site(), Store(clock=lambda: float(S.T0)), {k: Mock(k) for k in S.ENV})
    assert Dg.text(Dg.build(svc, S.T0)) == "Run the first audit"


# ---- the API
@pytest.fixture
def api():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, clock = make()
    now = [0.0]
    return svc, TestClient(make_app(svc, origin="https://saltmarsh-ferries.example", clock=lambda: now[0])), now


def test_visitors_report_without_a_token_a_few_times_a_minute(api):
    svc, c, now = api
    r = c.post("/api/feedback", json=REPORT, headers={"Origin": "https://saltmarsh-ferries.example"})
    assert r.status_code == 201 and r.headers["access-control-allow-origin"] == "https://saltmarsh-ferries.example" and set(r.json()) == {"id", "duplicate"}
    assert "access-control-allow-origin" not in c.post("/api/feedback", json=REPORT, headers={"Origin": "https://evil.example"}).headers
    assert c.post("/api/feedback", json={"text": "x"}).status_code == 422
    codes = [c.post("/api/feedback", json=REPORT).status_code for _ in range(4)]
    assert codes == [201, 201, 429, 429]
    now[0] += 60
    assert c.post("/api/feedback", json=REPORT).status_code == 201
    assert c.post("/api/feedback/V-01/close", json={"reason": "Not one of ours"}, headers={"X-User": "ines"}).status_code == 403
    assert c.get("/api/feedback", headers={"X-User": "tom"}).json()[0]["contact"] == "hidden"
    v = c.get("/api/feedback/V-01", headers={"X-User": "priya"}).json()
    assert c.post("/api/feedback/V-01/reply", json={"text": "It is fixed now, thank you for writing to us about it."}, headers={"X-User": "priya"}).status_code == 409
    assert c.post("/api/feedback/V-01/reply", json={"text": v["draft"]}, headers={"X-User": "priya"}).json()["status"] == "answered"


def test_lists_are_paged_and_callers_are_limited(api):
    svc, c, now = api
    as_ = {"X-User": "priya"}
    r = c.get("/api/deadlines?limit=2&offset=1&status=open", headers=as_)
    assert len(r.json()) == 2 and int(r.headers["x-total-count"]) == len(svc.s.list("deadline"))
    assert c.get("/api/deadlines?q=captions", headers=as_).headers["x-total-count"] == "1"
    assert c.get("/api/deadlines?limit=9999", headers=as_).status_code == 422
    assert c.get("/api/audit?q=audit.queued&limit=1", headers=as_).json()["total"] == 1
    assert c.get("/api/tests", headers=as_).json()["next"] and "score" in c.get("/api/digest", headers=as_).json()
    assert c.post("/api/browser", json=axe("/book", [AUTOCOMPLETE]), headers=as_).status_code == 201
    assert c.post("/api/browser", json={"a": 1}, headers=as_).status_code == 409
    assert c.get("/api/browser", headers=as_).json()[0]["extra"][0]["rule"] == "autocomplete-valid"
    codes = {c.get("/healthz").status_code for _ in range(5)}
    for _ in range(260):
        last = c.get("/api/journey", headers=as_)
    assert codes == {200} and last.status_code == 429 and int(last.headers["retry-after"]) >= 1
    assert c.get("/api/journey", headers={"X-User": "ruth"}).status_code == 200


def test_browser_results_from_the_command_line(tmp_path):
    for p, h in T.PAGES.items():
        (tmp_path / "dist" / p.strip("/")).mkdir(parents=True, exist_ok=True)
        (tmp_path / "dist" / p.strip("/") / "index.html").write_text(h, encoding="utf-8")
    (tmp_path / "dist" / "site.css").write_text(T.CSS, encoding="utf-8")
    axe = tmp_path / "axe.json"

    def cli(data):
        axe.write_text(data, encoding="utf-8")
        return subprocess.run([sys.executable, "-m", "curbcut", "browser", str(tmp_path / "dist"), str(axe)], capture_output=True, text=True)
    r = cli(json.dumps(T.AXE))
    assert r.returncode == 1 and "WCAG 4.1.2" in r.stdout and "Buttons must have" not in r.stdout and "1.4.13" in r.stdout
    assert cli(json.dumps([dict(x, violations=[]) for x in T.AXE])).returncode == 0
    bad = cli("{")
    assert bad.returncode == 2 and bad.stderr.startswith("curbcut browser:") and "Traceback" not in bad.stderr
