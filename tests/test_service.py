import pytest

from curbcut import service as S
from curbcut.platform.adapters import Mock
from curbcut.platform.auth import Forbidden
from curbcut.platform.store import Store
from curbcut.site import site


@pytest.fixture(scope="module")
def run():
    return S.demo_run()


def make():
    clock = [float(S.T0)]
    svc = S.Service(site(), Store(clock=lambda: clock[0]), {k: Mock(k) for k in S.ENV})
    return svc, clock


def drain(svc, clock, minutes):
    for _ in range(minutes):
        svc.jobs.run_due()
        clock[0] += 60
    svc.jobs.run_due()


def approve_all(svc, fid):
    for role in svc.fx[fid]["approvals"]:
        svc.approve({"a11y": "priya", "brand": "ines"}[role], fid)


def test_every_fix_ships_as_one_pull_request_and_holds(run):
    shipped = run.s.list("shipped")
    assert len(shipped) == len([f for f in run.fixes if not f["ticket"]])
    assert {s["_status"] for s in shipped} == {"holding"}
    assert len(run.board.gh.prs) == len(shipped)
    assert len(run.adapters["GitHub"].calls) == len(shipped) + 1  # one timeout, retried


def test_github_timeout_retries_with_the_same_branch(run):
    retried = [j for j in run.jobs.list(limit=300) if j["attempts"] > 1]
    assert [j["kind"] for j in retried] == ["fix.ship"]
    calls = [c["branch"] for c in run.adapters["GitHub"].calls]
    assert calls[0] == calls[-1] or calls.count(calls[0]) == 2


def test_verify_audit_an_hour_later(run):
    runs = run.s.list("run")
    assert [r["reason"] for r in runs[:2]] == ["baseline", "verify"]
    assert runs[0]["score"] == 21 and runs[1]["score"] == 86 and runs[1]["at"] == "Fri 4 Dec 15:00"


def test_publish_audit_catches_a_blocked_step_within_minutes(run):
    a = run.s.list("alert")[0]
    assert a["raised_at"] == "Wed 9 Dec 10:20" and a["change"]["editor"] == "Leo (marketing)"
    assert {(w["step"], w["who"], w["to"]) for w in a["worse"]} >= {("Choose route and date", "keyboard", "blocked")}
    assert a["_status"] == "resolved" and a["resolved_at"] == "Wed 9 Dec 11:50"


def test_statement_follows_conformance(run):
    acts = [(e["action"], e["target"]) for e in reversed(run.audit.entries(limit=500)) if e["action"].startswith("statement")]
    assert acts == [("statement.ready", "statement:v1"), ("statement.signed", "statement:v1"), ("statement.back_in_line", "statement:v1"),
                    ("statement.ready", "statement:v2"), ("statement.signed", "statement:v2")]
    st = run.s.get("statement", "current")
    assert st["_status"] == "signed" and st["failing"] == [] and st["signed_by"] == "ruth"
    assert any("needs review" in c["text"] for c in run.adapters["Slack"].calls)


def test_overdue_captions_escalated_to_the_client(run):
    d = [x for x in run.s.list("deadline") if x["id"].startswith("video-caption")][0]
    assert d["due"] == "18 Dec" and d["overdue_since"] == "Sat 19 Dec 08:00" and d["on_time"] is False and d["_status"] == "closed"
    mails = [m for m in run.adapters["Email"].calls if m["to"] == "ruth" and not m["text"].startswith("Accessibility this week")]
    assert len(mails) == 1 and mails[0]["to"] == "ruth" and "Harbour Media" in mails[0]["text"]
    assert all(x["on_time"] for x in run.s.list("deadline") if not x["id"].startswith("video-caption"))


def test_refusals_audited_and_chain_intact(run):
    refused = {(e["actor"], e["target"]) for e in run.audit.entries(limit=500) if e["action"] == "refused"}
    assert {("ruth", "fix.approve"), ("priya", "fix.ship"), ("priya", "statement.sign"), ("tom", "settings.edit")} <= refused
    assert run.audit.verify()["ok"] and run.jobs.counts() == {"done": len(run.jobs.list(limit=500))}


def test_brand_changes_need_the_brand_owner():
    svc, clock = make()
    svc.approve("priya", "F-focus-ring")
    with pytest.raises(Forbidden, match="brand owner"):
        svc.ship("tom", "F-focus-ring")
    with pytest.raises(Forbidden):
        svc.approve("ines", "F-logo-alt")  # not a visual change: the brand owner has no say
    svc.approve("ines", "F-focus-ring")
    assert svc.ship("tom", "F-focus-ring")["status"] == "queued"
    assert svc.ship("tom", "F-focus-ring")["duplicate"]


def test_a_new_colour_sends_the_fix_back_to_the_lead():
    svc, clock = make()
    approve_all(svc, "F-contrast-footer")
    brand = [o["color"] for o in svc.fx["F-contrast-footer"]["swatch"]["options"] if o["label"] == "brand palette"]
    svc.choose_colour("ines", "F-contrast-footer", brand[0])
    assert not svc.board.ready("F-contrast-footer")  # a new colour: the lead looks again
    with pytest.raises(Forbidden):
        svc.choose_colour("priya", "F-contrast-footer", brand[0])


def test_changed_source_goes_to_the_error_queue():
    svc, clock = make()
    approve_all(svc, "F-help-title")
    svc.web["pages"]["/help"] = "<html><head></head><body><p>rewritten</p></body></html>"
    svc.ship("tom", "F-help-title")
    drain(svc, clock, 2)
    j = [x for x in svc.jobs.list() if x["kind"] == "fix.ship"][0]
    assert j["status"] == "dead" and j["attempts"] == 1 and "audit again" in j["last_error"]


def test_regressed_fix_is_flagged():
    svc, clock = make()
    approve_all(svc, "F-help-lang")
    svc.ship("tom", "F-help-lang")
    drain(svc, clock, 70)
    assert svc.s.get("shipped", "F-help-lang")["_status"] == "holding"
    svc.cms_published("/help", "an editor", svc.web["pages"]["/help"].replace('<html lang="en">', "<html>", 1))
    drain(svc, clock, 2)
    assert svc.s.get("shipped", "F-help-lang")["_status"] == "regressed"


def test_weekly_audit_once_per_day():
    svc, _ = make()
    assert not svc.run_audit(None, "weekly")["duplicate"]
    assert svc.run_audit(None, "weekly")["duplicate"]


@pytest.mark.parametrize("user,fn,args", [
    ("ruth", "run_audit", ("manual",)), ("ruth", "approve", ("F-logo-alt",)), ("ines", "ship", ("F-focus-ring",)),
    ("tom", "assign", ("T-captions-crossing", "x")), ("tom", "statement_ready", ()), ("priya", "sign_statement", ()),
    ("priya", "error_action", (1, "retry")), ("tom", "update_setting", ("audit_hour", 4)), ("nobody", "run_audit", ()),
])
def test_roles(user, fn, args):
    svc, _ = make()
    with pytest.raises(Forbidden):
        getattr(svc, fn)(user, *args)


def test_api():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, clock = make()
    c = TestClient(make_app(svc))
    assert c.get("/api/fixes", headers={"X-User": "nobody"}).status_code == 403
    assert len(c.get("/api/fixes", headers={"X-User": "ruth"}).json()) == len(svc.fixes)
    assert c.post("/api/fixes/F-logo-alt/approve", headers={"X-User": "ruth"}).status_code == 403
    assert c.post("/api/fixes/F-logo-alt/approve", headers={"X-User": "priya"}).json()["ready"] is True
    assert c.post("/api/fixes/F-logo-alt/ship", headers={"X-User": "priya"}).status_code == 403
    assert c.post("/api/fixes/F-logo-alt/ship", headers={"X-User": "tom"}).json()["status"] == "queued"
    assert c.post("/api/fixes/F-nope/ship", headers={"X-User": "tom"}).status_code == 404
    assert c.post("/api/statement/sign", headers={"X-User": "ruth"}).status_code == 409
    assert c.post("/api/webhooks/cms", json={"path": "/nope"}).status_code == 404
    assert c.post("/api/audits", headers={"X-User": "tom"}).status_code == 202
    c.post("/api/worker/run", headers={"X-User": "tom"})
    assert c.get("/api/shipped", headers={"X-User": "ruth"}).json()[0]["id"] == "F-logo-alt"
    assert c.get("/api/deadlines", headers={"X-User": "ruth"}).json()
    assert c.get("/api/jobs", headers={"X-User": "sam"}).status_code == 200
    assert c.get("/api/health").json()["audit"]["ok"]


def test_the_visitor_is_answered_and_told_the_same_morning(run):
    v = run.s.get("visitor", "V-01")
    assert v["title"] == "Control can't be reached by keyboard" and v["_status"] == "closed" and v["closed"] == "fixed and told"
    assert [m["at"] for m in v["messages"]] == ["Wed 9 Dec 11:20", "Wed 9 Dec 12:15"]


def test_a_merge_puts_the_keyboard_tests_out_of_date(run):
    weeks = [d["lines"] for d in run.s.list("digest")]
    assert len(weeks) == 4 and any("out of date" in x and "2.1.1" in x for x in weeks[2]) and not any("out of date" in x for x in weeks[1])
