"""One test per security or reliability problem that was found and fixed."""
import json
import threading
import time

import pytest

from curbcut import audit, dom, review as Rv, rules as R, service as S, fixes as F
from curbcut.platform.adapters import Mock
from curbcut.platform.audit import Audit
from curbcut.platform.auth import TokenAuth, new_token, sign_webhook
from curbcut.platform.jobs import Jobs, Permanent
from curbcut.platform.store import Store
from curbcut.site import site


def make(path=":memory:", clock=None):
    clock = clock or [float(S.T0)]
    return S.Service(site(), Store(path, clock=lambda: clock[0]), {k: Mock(k) for k in S.ENV}), clock


def drain(svc, clock, minutes):
    for _ in range(minutes):
        svc.jobs.run_due()
        clock[0] += 60
    svc.jobs.run_due()


def findings(html, css="", rule=None):
    fs, _ = R.check_page("/", f'<html lang="en"><head><title>t</title></head><body>{html}</body></html>', css)
    return [f for f in fs if rule is None or f["rule"] == rule]


# --- real stylesheets and markup ------------------------------------------------------------------

@pytest.mark.parametrize("css,ratio", [
    ("p{color:#999}", 2.85), ("p{color:rgb(153, 153, 153)}", 2.85), ("p{color:rgba(153,153,153,1)}", 2.85),
    (":root{--soft:#999}p{color:var(--soft)}", 2.85), ("p{color:#000}/* p{} */ .x{} p{color:#999}", 2.85),
    ("#a{color:#999}p{color:#000}", 2.85), ("p{color:#999 !important}#a{color:#000}", 2.85), ("p{color:#777;background-color:#eee}", 3.86)])
def test_common_css_is_understood(css, ratio):
    f = findings('<p id="a">Hello</p>', css, "color-contrast")
    assert len(f) == 1 and f[0]["ratio"] == pytest.approx(ratio, abs=0.01)


@pytest.mark.parametrize("css", [
    "p{color:rgba(0,0,0,.2)}", "p{color:#999;background:url(x.png)}", "@media print{p{color:#fff}}", "p{color:#999;display:none}",
    "p{color:hsl(0 0% 60%)}", "p{color:#8a8a8a;font-size:1.5rem}", "p{"])
def test_what_css_alone_cant_decide_is_not_reported(css):
    assert findings("<p>Hello</p>", css, "color-contrast") == []


def test_child_selector_and_attributes():
    css = 'main > p{color:#999} a[class="x"]{color:#999}'
    assert len(findings('<main><p>one</p><div><p>two</p></div><a class="x" href="/a">three</a></main>', css, "color-contrast")) == 2


def test_very_deep_markup_is_audited():
    assert findings("<div>" * 5000 + '<img src="a.png">' + "</div>" * 5000 + '<img src="b.png">', rule="image-alt")


def test_positive_tabindex_goes_first_and_minus_one_is_skipped():
    root = dom.parse('<a href="/a">a</a><a href="/b" tabindex="-1">b</a><button disabled>c</button>'
                     '<button tabindex="2">d</button><button tabindex="1">e</button><a href="/f" hidden>f</a>')
    assert [s["name"] for s in audit.tab_path(root, [], "")["stops"]] == ["e", "d", "a"]


def test_names_from_several_ids_and_nested_labels():
    assert findings('<b id="x">Pay</b><b id="y">now</b><button aria-labelledby="x y"></button>', rule="button-name") == []
    assert findings('<a href="/"><svg aria-label="Home"></svg></a>', rule="link-name") == []


def test_a_role_without_a_tab_stop_is_still_unreachable():
    assert findings('<div role="button" onclick="go()">Go</div>', rule="keyboard")


# --- injection ------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", ["#0b3954;} body{display:none", "#0b3954\n", "red", "#fff", None, 7])
def test_a_colour_cant_carry_other_css(colour):
    svc, _ = make()
    with pytest.raises(ValueError):
        svc.choose_colour("ines", "F-contrast-promo", colour)
    assert svc.fx["F-contrast-promo"]["ops"][0][2].count("{") == 1


# --- approvals and shipping -----------------------------------------------------------------------

def ready(svc, fid):
    for role in svc.fx[fid]["approvals"]:
        svc.approve({"a11y": "priya", "brand": "ines"}[role], fid)


def test_colour_is_frozen_once_shipping_starts():
    svc, clock = make()
    ready(svc, "F-contrast-promo")
    svc.ship("tom", "F-contrast-promo")
    with pytest.raises(ValueError, match="being shipped"):
        svc.choose_colour("ines", "F-contrast-promo", "#0b3954")
    with pytest.raises(ValueError, match="being shipped"):
        svc.reject("priya", "F-contrast-promo", "changed my mind")
    drain(svc, clock, 1)
    with pytest.raises(ValueError, match="already shipped"):
        svc.choose_colour("ines", "F-contrast-promo", "#0b3954")


def test_rejected_fix_is_kept_out_until_reopened():
    svc, _ = make()
    svc.reject("priya", "F-logo-alt", "wrong name for the site")
    with pytest.raises(ValueError):
        svc.approve("priya", "F-logo-alt")
    svc.reopen("tom", "F-logo-alt")
    assert svc.approve("priya", "F-logo-alt")["ready"]


def test_state_survives_a_restart(tmp_path):
    path, clock = str(tmp_path / "s.db"), [float(S.T0)]
    a, _ = make(path, clock)
    a.choose_colour("ines", "F-contrast-promo", "#0b3954")
    ready(a, "F-contrast-promo")
    ready(a, "F-logo-alt")
    a.ship("tom", "F-contrast-promo")
    drain(a, clock, 1)
    b, _ = make(path, clock)
    assert b.web == a.web and b.board.state == a.board.state and "color:#0b3954" in b.web["css"]
    assert b.board.ready("F-logo-alt") and len(b.board.gh.prs) == 1
    b.ship("tom", "F-logo-alt")
    drain(b, clock, 1)
    assert sorted(p["number"] for p in b.board.gh.prs.values()) == [101, 102]


def test_a_failed_save_leaves_nothing_half_done(monkeypatch):
    svc, clock = make()
    ready(svc, "F-help-lang")
    before = F.copy(svc.web)
    real = svc._save_site
    monkeypatch.setattr(svc, "_save_site", lambda: (_ for _ in ()).throw(RuntimeError("disk full")))
    svc.ship("tom", "F-help-lang")
    svc.jobs.run_due()
    assert svc.web == before and not svc.board.state["F-help-lang"]["shipped"] and svc.s.get("shipped", "F-help-lang") is None
    monkeypatch.setattr(svc, "_save_site", real)
    drain(svc, clock, 6)
    assert svc.board.state["F-help-lang"]["shipped"] and len(svc.board.gh.prs) == 1


# --- jobs -----------------------------------------------------------------------------------------

def test_job_of_a_dead_worker_is_picked_up_again():
    t = [0.0]
    s = Store(clock=lambda: t[0])
    j = Jobs(s, Audit(s), lease=60)
    ran = []
    j.handler("x")(lambda p, job: ran.append(job["attempts"]))
    j.enqueue("x", {})
    s.x("UPDATE jobs SET status='running', attempts=1, lease_until=60")  # the process was killed here
    assert j.run_due() == []
    t[0] = 61
    assert j.run_due()[0]["status"] == "done" and ran == [2]


def test_a_job_that_keeps_killing_its_worker_stops():
    t = [100.0]
    s = Store(clock=lambda: t[0])
    j = Jobs(s, Audit(s))
    j.enqueue("x", {}, max_attempts=2)
    s.x("UPDATE jobs SET status='running', attempts=2, lease_until=50")
    assert j.run_due() == [] and j.list()[0]["status"] == "dead"


def test_a_late_worker_cant_overwrite_the_result():
    t = [0.0]
    s = Store(clock=lambda: t[0])
    j = Jobs(s, Audit(s), lease=10)

    def slow(p, job):
        if job["attempts"] == 1:
            t[0] = 20
            j.run_due()  # a second worker takes over and finishes
            return "late"
        return "second"
    j.handler("x")(slow)
    j.enqueue("x", {})
    j.run_due()
    assert j.list()[0]["result"] == "second"


def test_two_workers_never_run_the_same_job():
    s = Store()
    j = Jobs(s, Audit(s))
    ran = []
    j.handler("x")(lambda p, job: (time.sleep(0.001), ran.append(job["id"])))
    for i in range(40):
        j.enqueue("x", {"i": i})
    ts = [threading.Thread(target=j.run_due) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(ran) == sorted(set(ran)) and len(ran) == 40


def test_retry_and_drop_only_where_they_make_sense():
    svc, _ = make()
    with pytest.raises(KeyError):
        svc.error_action("sam", 999, "retry")
    svc.run_audit("priya", "manual")
    svc.jobs.run_due()
    with pytest.raises(ValueError):
        svc.error_action("sam", 1, "drop")


def test_an_older_database_gains_the_lease_column(tmp_path):
    import sqlite3
    p = str(tmp_path / "old.db")
    db = sqlite3.connect(p)
    db.execute("""CREATE TABLE jobs (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, payload TEXT NOT NULL, idempotency_key TEXT UNIQUE,
        status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL DEFAULT 4, run_after REAL NOT NULL,
        last_error TEXT, result TEXT, created_at REAL NOT NULL, finished_at REAL)""")
    db.commit()
    db.close()
    j = Jobs(Store(p))
    j.handler("x")(lambda p, job: 1)
    j.enqueue("x", {})
    assert j.run_due()[0]["status"] == "done"


# --- the calendar and long histories --------------------------------------------------------------

def test_weekly_audit_runs_again_a_year_later():
    svc, clock = make()
    clock[0] = S.at(7, 6)
    svc.run_audit(None, "weekly")
    clock[0] += 364 * 86400 + 86400  # 7 December again
    assert not svc.run_audit(None, "weekly")["duplicate"]
    svc.check_deadlines()
    clock[0] += 365 * 86400
    assert not svc.check_deadlines()["duplicate"]


def test_the_newest_run_is_compared_after_hundreds_of_runs():
    s = Store()
    for i in range(1, 603):
        s.put("run", f"R-{i:02d}", {"i": i})
    assert s.last("run")["i"] == 602 and s.count("run") == 602 and len(s.list("run")) == 602


def test_two_pages_published_in_the_same_second_are_both_audited():
    svc, _ = make()
    a = svc.cms_published("/help", "Leo", svc.web["pages"]["/help"])
    b = svc.cms_published("/about", "Leo", svc.web["pages"]["/about"])
    assert a["id"] != b["id"] and not b["duplicate"]


def test_the_worker_queues_what_the_calendar_asks_for_once():
    svc, clock = make()
    clock[0] = S.at(7, 9)
    svc.tick()
    svc.tick()
    assert sorted(j["kind"] for j in svc.jobs.list()) == ["audit.run", "deadline.check", "digest.send"]


@pytest.mark.parametrize("k,v", [("verify_after_min", "soon"), ("verify_after_min", True), ("audit_hour", 24), ("audit_weekday", "Someday"),
                                 ("deadline_days", {"critical": 1}), ("alert_channel", "#a\nb")])
def test_settings_are_checked(k, v):
    svc, _ = make()
    with pytest.raises(ValueError):
        svc.update_setting("sam", k, v)


def test_a_statement_is_only_signed_for_the_site_it_describes():
    svc, clock = make()
    ready(svc, "F-help-lang")
    svc.statement_ready("priya")
    with pytest.raises(ValueError, match="read it first"):
        svc.sign_statement("ruth", 7)
    svc.ship("tom", "F-help-lang")
    drain(svc, clock, 1)
    with pytest.raises(ValueError, match="site changed"):
        svc.sign_statement("ruth", 1)


# --- the API --------------------------------------------------------------------------------------

@pytest.fixture
def api():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, _ = make()
    tokens = {u: new_token(u) for u in S.USERS}
    now = [0.0]

    def clock():  # half a minute between calls, so the limits are out of the way here
        now[0] += 30
        return now[0]
    c = TestClient(make_app(svc, TokenAuth(",".join(t[1] for t in tokens.values())), "whsec", clock=clock))
    return svc, c, lambda u: {"Authorization": "Bearer " + tokens[u][0]}


def test_tokens_decide_who_you_are(api):
    _, c, as_ = api
    assert c.get("/api/fixes").status_code == 401
    assert c.get("/api/fixes", headers={"X-User": "priya"}).status_code == 401
    assert c.get("/api/fixes", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert c.get("/api/fixes", headers=as_("ruth")).status_code == 200
    assert c.post("/api/fixes/F-logo-alt/approve", headers=dict(as_("ruth"), **{"X-User": "priya"})).status_code == 403


def test_every_route_needs_a_token_except_health(api):
    _, c, _ = api
    for r in c.app.routes:
        for m in getattr(r, "methods", None) or []:
            path = r.path.replace("{job_id}", "1").replace("{fid}", "F-logo-alt").replace("{what}", "approve").replace("{k}", "audit_hour")
            code = c.request(m, path, json={}).status_code
            if (m, path) == ("POST", "/api/feedback"):  # visitors have no token; an empty report is refused
                assert code == 422
                continue
            assert code == (200 if path in ("/healthz", "/readyz", "/api/health") else 401), (m, path, code)


def test_the_client_cant_read_logs_or_drive_the_worker(api):
    _, c, as_ = api
    for m, p in (("get", "/api/logs"), ("get", "/api/audit"), ("get", "/api/jobs"), ("post", "/api/worker/run")):
        assert getattr(c, m)(p, headers=as_("ruth")).status_code == 403
    assert c.get("/api/logs", headers=as_("sam")).status_code == 200


def hook(c, body, secret="whsec", at=None, sig=None):
    raw, ts = json.dumps(body).encode(), str(int(at or time.time()))
    return c.post("/api/webhooks/cms", content=raw, headers={"X-Timestamp": ts, "X-Signature": sig or sign_webhook(secret, ts, raw)})


def test_webhook_signature_age_and_replay(api):
    svc, c, _ = api
    body = {"path": "/help", "editor": "Leo", "html": svc.web["pages"]["/help"]}
    assert hook(c, body, secret="other").status_code == 401
    assert hook(c, body, sig="whsec").status_code == 401
    assert hook(c, body, sig="caf\u00e9".encode("latin-1")).status_code == 401
    assert hook(c, body, at=time.time() - 3600).status_code == 401
    now = time.time()
    assert hook(c, body, at=now).json()["duplicate"] is False
    assert hook(c, body, at=now).json()["duplicate"] is True and len(svc.changes) == 1
    assert hook(c, {"path": "/help", "html": ["x"]}).status_code == 409
    assert hook(c, ["/help"]).status_code == 422


def test_webhook_without_a_secret_is_closed():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, _ = make()
    c = TestClient(make_app(svc, TokenAuth(new_token("tom")[1]), None))
    assert c.post("/api/webhooks/cms", json={"path": "/help", "html": "x"}).status_code == 503


def test_request_size_and_headers(api):
    _, c, as_ = api
    r = c.post("/api/fixes/F-logo-alt/reject", content=b"x" * 2_100_000, headers=as_("priya"))
    assert r.status_code == 413
    chunks = (b"x" * 100_000 for _ in range(25))
    assert c.post("/api/fixes/F-logo-alt/reject", content=chunks, headers=as_("priya")).status_code == 413
    h = c.get("/healthz").headers
    assert h["x-content-type-options"] == "nosniff" and "default-src 'none'" in h["content-security-policy"]


def test_the_worker_runs_jobs_and_stops_cleanly():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import Worker, make_app
    svc, _ = make()
    svc.run_audit("priya", "manual")
    w = Worker(svc, every=0.01)
    with TestClient(make_app(svc, worker=w)) as c:
        for _ in range(200):
            if svc.s.last("run"):
                break
            time.sleep(0.02)
        assert svc.s.last("run") and c.get("/readyz").status_code == 200
    assert not w.is_alive() and c.get("/readyz").status_code == 503


def test_service_refuses_to_start_open(monkeypatch):
    pytest.importorskip("fastapi")
    from curbcut import api as Api
    monkeypatch.delenv("CURBCUT_TOKENS", raising=False)
    monkeypatch.delenv("CURBCUT_TRIAL", raising=False)
    with pytest.raises(SystemExit):
        Api._service()
    with pytest.raises(ValueError):
        TokenAuth("priya:short")


def test_lost_approvals_stop_a_queued_ship_at_once():
    svc, _ = make()
    ready(svc, "F-help-lang")
    svc.ship("tom", "F-help-lang")
    svc.board.state["F-help-lang"]["approved_by"].clear()
    svc.jobs.run_due()
    j = svc.jobs.by_key("ship:" + Rv.pull_request(svc.fx["F-help-lang"])["branch"])
    assert j["status"] == "dead" and j["attempts"] == 1 and Permanent.__name__ in j["last_error"]
