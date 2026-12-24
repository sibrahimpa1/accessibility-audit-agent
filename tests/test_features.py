import csv
import io
import itertools
import json
import random
import subprocess
import sys
from pathlib import Path

import pytest

from curbcut import audit, dom, exceptions as X, fixes as F, focus, gate, plan, report, rules as R, service as S, site as Site
from curbcut.platform.auth import Forbidden
from curbcut.platform.store import Conflict
from test_hardening import drain, make, ready

RES = audit.run()
FIXES = F.propose(RES["web"], RES["findings"], RES["causes"])
STEPS = [p for p, _ in Site.JOURNEY]
PR = {p["number"]: p for p in Site.PULLS}
POLICY = {"block_at": "serious", "focus": True}


def orders():
    after = F.apply_all(RES["web"], FIXES)
    _, roots = audit.run_site(after)
    return {p: focus.record(roots[p], after["css"]) for p in STEPS}


ORDERS = orders()


def judge(edits, policy=POLICY, covered=(), web=None):
    return gate.evaluate(web or RES["web"], edits, policy, ORDERS, covered)


# --- the gate -------------------------------------------------------------------------------------

def test_a_new_barrier_blocks_and_the_offered_change_passes():
    r = judge(PR[231]["edits"])
    assert r["verdict"] == "fail" and [(i["rule"], i["component"], i["status"]) for i in r["items"]] == [("keyboard", "/book", "new")]
    fix = r["items"][0]["suggestion"]
    assert judge(PR[231]["edits"] + [fix])["verdict"] == "pass"


def test_a_shared_style_that_gets_worse_is_one_item_with_every_page():
    r = judge(PR[232]["edits"])
    (i,) = r["items"]
    assert i["status"] == "worse" and i["component"] == "site.css .footer a" and len(i["pages"]) == len(Site.PAGES) and i["was"].startswith("4.39:1")
    assert judge(PR[232]["edits"] + [i["suggestion"]])["verdict"] == "pass"


def test_old_barriers_dont_block_even_when_their_markup_is_edited():
    r = judge(PR[233]["edits"])
    assert r["verdict"] == "pass" and r["items"] == [] and r["carried"] == len(RES["findings"])


def test_a_broken_focus_order_blocks_without_any_rule_failing():
    r = judge(PR[234]["edits"])
    assert r["verdict"] == "fail" and r["items"] == []
    (c,) = r["focus"][0]["changes"]
    assert (c["kind"], c["label"], c["after"]) == ("moved", "Pay £58.00", "Expiry date")
    assert judge(PR[234]["edits"], {"block_at": "serious", "focus": False})["verdict"] == "pass"
    assert judge(PR[234]["edits"] + [r["focus"][0]["suggestion"]])["verdict"] == "pass"


def test_the_policy_decides_what_blocks():
    assert judge(PR[235]["edits"])["verdict"] == "pass"
    assert judge(PR[235]["edits"], {"block_at": "moderate", "focus": True})["verdict"] == "fail"
    for bad in ({}, {"block_at": "none", "focus": True}, {"block_at": "serious", "focus": 1}, {"block_at": "serious", "focus": True, "x": 1}, None):
        with pytest.raises(ValueError):
            gate.check_policy(bad)


def test_an_exception_covers_its_own_barrier_only():
    sig = '<div class="promo-cta" onclick="applyWinterCode()">'
    assert judge(PR[231]["edits"], covered=[("keyboard", sig)])["verdict"] == "pass"
    assert judge(PR[231]["edits"], covered=[("keyboard", sig + "x"), ("label", sig)])["verdict"] == "fail"


def test_main_moved_is_a_conflict_not_a_pass():
    web = F.apply(F.copy(RES["web"]), next(f for f in FIXES if f["id"] == "F-contrast-footer"))
    r = judge(PR[232]["edits"], web=web)
    assert r["verdict"] == "conflict" and "site.css" in r["why"]


def test_a_second_copy_of_the_same_barrier_is_new():
    div = '<div class="datepick" onclick="openCalendar()">Choose a date</div>'
    r = judge([{"file": "/book", "before": div, "after": div + div}])
    assert r["verdict"] == "fail" and r["items"][0]["count"] == 1


def test_removing_a_barrier_is_credited():
    r = judge([{"file": "/help", "before": "<html>", "after": '<html lang="en">'}])
    assert r["verdict"] == "pass" and [f["rule"] for f in r["fixed"]] == ["html-lang"] and r["score"][1] >= r["score"][0]


def test_the_comment_cant_carry_markup_from_the_page():
    evil = '<div onclick="x()" title="](https://evil.example) @everyone <img src=x> | a">Go</div>'
    md = gate.markdown(judge([{"file": "/help", "before": "<h1>Help</h1>", "after": "<h1>Help</h1>" + evil}]))
    row = next(line for line in md.splitlines() if line.startswith("| blocks"))
    assert "](https" not in row and "@everyone" not in row and "<img" not in row and row.count("|") == 6


def cli(*args, cwd=Path(__file__).resolve().parent.parent):
    return subprocess.run([sys.executable, "-m", "curbcut", *map(str, args)], capture_output=True, text=True, encoding="utf-8", cwd=str(cwd))


def test_the_gate_on_folders(tmp_path):
    base, head = tmp_path / "base", tmp_path / "head"
    for d in (base, head):
        (d / "book").mkdir(parents=True)
        (d / "site.css").write_text("p{color:#333}")
        (d / "index.html").write_text('<html lang="en"><title>Home</title><p>Hi</p><a href="/a">First</a><a href="/b">Second</a></html>')
        (d / "book" / "index.html").write_text('<html lang="en"><title>Book</title><p>Book</p></html>')
    assert cli("gate", base, head).returncode == 0
    (head / "site.css").write_text("p{color:#aaa}")
    out = cli("gate", base, head)
    assert out.returncode == 1 and "blocked" in out.stdout and "4.5:1" in out.stdout
    assert cli("gate", base, head, "--block", "critical").returncode == 0
    cfg = tmp_path / "c.json"
    rec = json.loads(cli("focus", base, "/").stdout)
    (head / "site.css").write_text("p{color:#333}")
    (head / "index.html").write_text('<html lang="en"><title>Home</title><p>Hi</p><a href="/b">Second</a><a href="/a">First</a></html>')
    cfg.write_text(json.dumps(rec))
    assert cli("gate", base, head).returncode == 0 and cli("gate", base, head, "--config", cfg).returncode == 1
    (head / "site.css").write_text("p{color:#aaa}")
    sig = json.loads(cli("gate", base, head, "--json").stdout)["items"][0]["sig"]
    for until, code in (("2999-01-01", 0), ("2020-01-01", 1)):
        cfg.write_text(json.dumps({"exceptions": [{"rule": "color-contrast", "sig": sig, "until": until}]}))
        assert cli("gate", base, head, "--config", cfg).returncode == code
    assert cli("gate", base, tmp_path / "nope").returncode == 2


def test_folders_dont_follow_links_out(tmp_path):
    secret = tmp_path / "secret.html"
    secret.write_text("<p>secret</p>")
    d = tmp_path / "site"
    d.mkdir()
    (d / "index.html").write_text("<p>ok</p>")
    (d / "leak.html").symlink_to(secret)
    assert list(gate.load_dir(d)["pages"]) == ["/"]


# --- focus order ----------------------------------------------------------------------------------

def html(*names):
    return "".join(f'<button name="{n}">{n}</button>' for n in names)


def test_only_the_stop_that_moved_is_named():
    exp = focus.record(dom.parse(html(*"abcdef")), "")
    d = focus.compare(exp, dom.parse(html(*"fabcde")), "")
    assert [(x["kind"], x["label"], x["after"]) for x in d] == [("moved", "f", "e")]


def test_a_new_name_is_the_same_stop_and_a_mouse_only_control_is_missing():
    book = {p: dom.parse(RES["web"]["pages"][p]) for p in STEPS}
    d = focus.compare(ORDERS["/book"], book["/book"], RES["web"]["css"])
    assert [(x["kind"], x["label"], bool(x["node"])) for x in d] == [("missing", "Choose a date", True)]
    assert focus.compare(ORDERS["/"], book["/"], RES["web"]["css"]) == []


@pytest.mark.parametrize("bad", [[], "x", [{"key": "a"}], [{"key": "a", "label": "A"}] * 2, [{"key": 1, "label": "A"}], [{"key": "k", "label": "l"}] * 201])
def test_contracts_from_outside_are_checked(bad):
    with pytest.raises(ValueError):
        focus.check_contract(bad)


# --- the plan -------------------------------------------------------------------------------------

def fx():
    return [{"id": f["id"], "hours": f["hours"], "clears": plan.clears(f, RES["findings"], RES["causes"])} for f in FIXES]


def through(ids, groups=R.PEOPLE):
    """Groups that get through once these fixes are in, by auditing the patched site."""
    web = F.copy(RES["web"])
    for f in FIXES:
        if f["id"] in ids and not f["ticket"]:
            F.apply(web, f)
    if "T-captions-crossing" in ids:
        web["pages"]["/"] = web["pages"]["/"].replace("></video>", '><track kind="captions" src="/c.vtt"></video>')
    j = audit.journey(audit.run_site(web)[0])
    return {g for g in groups if all(s["people"][g]["status"] != "blocked" for s in j)}


@pytest.mark.parametrize("hours", [0, 0.5, 2, 5, 5.5, 8, 11.5, 14, 20, 40])
def test_the_plan_does_what_it_says_when_the_site_is_audited_again(hours):
    p = plan.plan(RES["findings"], RES["causes"], fx(), STEPS, hours)
    assert p["hours"] <= hours and p["hours"] == sum(f["hours"] for f in FIXES if f["id"] in p["order"])
    assert through(p["order"]) == {g for g, lv in p["levels"].items() if lv}
    for m in p["marks"]:
        assert m["group"] in through(p["order"][: m["after"]])


def test_the_plan_is_the_best_there_is():
    """Against every possible set of fixes, on random small problems."""
    rnd, groups = random.Random(3), list(R.PEOPLE)
    for _ in range(40):
        findings = [{"rule": f"r{i}", "sig": "s", "path": rnd.choice(STEPS + ["/help"]), "impact": rnd.choice(["critical", "critical", "serious", "moderate"]),
                     "people": rnd.sample(groups, rnd.randint(1, 3))} for i in range(9)]
        causes = [{"rule": f["rule"], "sig": "s", "weight": rnd.randint(1, 8)} for f in findings]
        owner = [rnd.randrange(8) for _ in range(9)]  # one fix per finding, as in the queue; number 7 has no fix
        fixes = [{"id": f"F{n}", "hours": rnd.randint(1, 8) / 2, "clears": [i for i in range(9) if owner[i] == n]} for n in range(7)]
        hours = rnd.randint(0, 24) / 2
        must = rnd.sample(groups, rnd.randint(0, 1))

        def value(done):
            v = 0
            for g in groups:
                left = [f["impact"] for i, f in enumerate(findings) if i not in done and g in f["people"] and f["path"] in STEPS]
                if "critical" not in left:
                    v += (1000 if g in must else 20) + ("serious" not in left)
            return v
        best = max(value({i for f in c for i in f["clears"]}) for n in range(8) for c in itertools.combinations(fixes, n) if sum(f["hours"] for f in c) <= hours)
        p = plan.plan(findings, causes, fixes, STEPS, hours, must)
        got = value({i for f in fixes if f["id"] in p["order"] for i in f["clears"]})
        assert got == best and p["hours"] <= hours


def test_a_group_that_must_get_through_comes_first():
    p = plan.plan(RES["findings"], RES["causes"], fx(), STEPS, 6, ["deaf"])
    assert p["levels"]["deaf"] and p["order"][0] == "T-captions-crossing"
    p = plan.plan(RES["findings"], RES["causes"], fx(), STEPS, 5)
    assert p["next"] == {"group": "screen-reader", "hours": 0.5}


# --- exceptions -----------------------------------------------------------------------------------

def cause(rule, part=""):
    return next(c for c in RES["causes"] if c["rule"] == rule and part in c["sig"])


def ask(**kw):
    return dict({"ground": "scheduled", "reason": "The supplier delivers the new part in January.", "instead": "Call the harbour office to book.", "until": "2026-12-20"}, **kw)


def why(e, c, today="2026-12-04"):
    fix = next((f for f in FIXES if c["id"] in f["causes"]), None)
    return " ".join(X.problems(e, c, fix, RES["findings"], today))


def test_what_each_ground_needs():
    video, date, muted = cause("video-caption"), cause("keyboard"), cause("color-contrast", ".muted")
    assert why(ask(), video) == ""
    assert "after 28 June 2025" in why(ask(ground="old-media"), video)
    assert "only covers recorded" in why(ask(ground="old-media"), date)
    assert "F-datepicker-button clears this in 3 h" in why(ask(ground="burden", fix_cost=300, run_cost=90000), date)
    assert "Art. 14(6)" in why(ask(ground="burden", fix_cost=300, run_cost=90000, funded=True), video)
    assert "cost" in why(ask(ground="burden"), video)
    assert "own code" in why(ask(ground="third-party"), date)
    assert "how they can book" in why(ask(instead=""), date) and why(ask(instead=""), muted) == ""
    assert "30 days" in why(ask(until="2027-02-01"), date) and why(ask(until="2027-02-01"), muted) == ""
    assert "after today" in why(ask(until="2026-12-04"), muted) and "after today" in why(ask(until="soon"), muted)
    assert why({"ground": "because"}, muted) == "Choose a ground."


def test_an_exception_from_proposal_to_its_end():
    svc, clock = make()
    svc.run_audit("priya", "baseline")
    drain(svc, clock, 1)
    key = X.key(cause("video-caption"))
    with pytest.raises(Forbidden):
        svc.propose_exception("ruth", ask(cause=key))
    e = svc.propose_exception("priya", ask(cause=key))
    with pytest.raises(ValueError, match="already covers"):
        svc.propose_exception("priya", ask(cause=key))
    with pytest.raises(Forbidden):
        svc.decide_exception("priya", e["id"], True)  # whoever proposes can't accept
    svc.decide_exception("ruth", e["id"], True)
    d = svc.s.get("deadline", key)
    assert d["due"] == "20 Dec" and d["held_by"] == e["id"]
    row = next(r for r in svc.rows() if r["sc"] == "1.2.2")
    assert row["result"] == "Does not support" and "exception in force" in row["remarks"]  # never counted as met
    svc.statement_ready("priya")
    svc.sign_statement("ruth", 1)
    assert any("Fix scheduled, until 20 December 2026. Instead: Call the harbour office to book." in x for x in svc.s.get("statement", "current")["text"])
    clock[0] = S.at(21, 9)
    svc.check_deadlines()
    svc.jobs.run_due()
    assert svc.s.get("exception", e["id"])["_status"] == "ended"
    assert svc.s.get("deadline", key)["_status"] == "overdue"
    assert svc.s.get("statement", "current")["_status"] == "needs review"


def test_a_withdrawn_exception_gives_the_old_deadline_back_and_a_fixed_barrier_closes_it():
    svc, clock = make()
    svc.run_audit("priya", "baseline")
    drain(svc, clock, 1)
    key = X.key(cause("html-lang"))
    before = svc.s.get("deadline", key)["due"]
    e = svc.propose_exception("priya", ask(cause=key))
    svc.decide_exception("ruth", e["id"], True)
    svc.withdraw_exception("priya", e["id"])
    assert svc.s.get("deadline", key)["due"] == before
    e = svc.propose_exception("priya", ask(cause=key))
    ready(svc, "F-help-lang")
    svc.ship("tom", "F-help-lang")
    drain(svc, clock, 61)
    assert svc.s.get("exception", e["id"])["_status"] == "closed"


# --- the report -----------------------------------------------------------------------------------

def test_an_automated_pass_is_never_reported_as_conformance():
    after = audit.run(F.apply_all(RES["web"], FIXES))
    rows = report.rows([dict(c, status="Supports") for c in after["conformance"]], [])
    assert report.standing(rows)["status"] == "untested" and not any(r["result"] == "Supports" for r in rows)
    assert "Full conformance isn't claimed" in " ".join(report.flat(report.statement_doc(rows, [])))
    tested = {w[0]: {"result": "Supports", "note": "", "by": "Priya"} for w in report.WCAG}
    assert report.standing(report.rows(after["conformance"], after["causes"], tested))["status"] == "partially"  # a person can't overrule a failure
    assert report.standing(report.rows([dict(c, status="Supports") for c in after["conformance"]], [], tested))["status"] == "fully"


def test_the_table_has_every_a_and_aa_criterion_once():
    assert len(report.WCAG) == 55 == len({w[0] for w in report.WCAG}) and set(R.CRITERIA) | set(R.MANUAL) <= {w[0] for w in report.WCAG}
    assert all((r["clause"] is None) == (r["sc"] in report.NEW_IN_22) for r in report.rows(RES["conformance"], RES["causes"]))


def test_a_note_cant_run_as_a_formula_or_as_html():
    man = {"1.4.10": {"result": "Partially supports", "note": '=HYPERLINK("https://evil.example")', "by": "<b>P</b>"}}
    rows = report.rows(RES["conformance"], [], man)
    cells = [c for row in csv.reader(io.StringIO(report.to_csv(rows))) for c in row]
    assert any("HYPERLINK" in c for c in cells) and not any(c[:1] in "=+-@" for c in cells if c)
    assert "<b>P</b>" not in report.to_html(rows, report.statement_doc(rows, []), "t", "a")


# --- the service and the API ----------------------------------------------------------------------

def pull(n, **kw):
    return dict({"number": n, "title": PR[n]["title"], "edits": PR[n]["edits"]}, **kw)


def test_pull_request_from_blocked_to_merged():
    svc, clock = make()
    assert svc.open_pull("ines", pull(232))["result"]["verdict"] == "fail"
    with pytest.raises(Forbidden, match="1 blocking change"):
        svc.merge_pull("tom", 232)
    fix = svc.pull(232)["result"]["items"][0]["suggestion"]
    svc.open_pull("ines", pull(232, edits=PR[232]["edits"] + [{k: fix[k] for k in ("file", "before", "after")}]))
    with pytest.raises(Forbidden):
        svc.merge_pull("ines", 232)
    assert svc.merge_pull("tom", 232)["status"] == "merged" and svc.merge_pull("tom", 232)["status"] == "already merged"
    assert fix["after"].split("{")[1] in svc.web["css"]
    drain(svc, clock, 1)
    assert svc.s.last("run")["reason"] == "merge"
    states = [c["state"] for c in svc.adapters["GitHub checks"].calls]
    assert states == ["failure", "success"]


def test_open_pull_requests_are_judged_again_when_main_moves():
    svc, clock = make()
    svc.open_pull("ines", pull(235))
    assert svc.s.get("gate", "235")["verdict"] == "pass"
    svc.set_policy("priya", {"block_at": "moderate", "focus": True})
    assert svc.s.get("gate", "235")["verdict"] == "fail"
    svc.open_pull("ines", pull(232))
    ready(svc, "F-contrast-footer")
    svc.ship("tom", "F-contrast-footer")
    drain(svc, clock, 1)
    assert svc.s.get("gate", "232")["verdict"] == "conflict"


def test_an_exception_opens_the_gate_and_its_end_closes_it():
    svc, clock = make()
    edit = [{"file": "/help", "before": '<meta charset="utf-8">', "after": '<meta charset="utf-8"><meta name="x">'}]
    div = '<div class="chat" onclick="chat()">Chat</div>'
    svc.cms_published("/help", "Leo", svc.web["pages"]["/help"].replace("<h2>Pets", div + "<h2>Pets"))
    drain(svc, clock, 1)
    e = svc.propose_exception("priya", ask(cause='keyboard|<div class="chat" onclick="chat()">'))
    svc.decide_exception("ruth", e["id"], True)
    about = [{"file": "/about", "before": "<h2>Our fleet</h2>", "after": div + "<h2>Our fleet</h2>"}]
    assert svc.open_pull("ines", pull(235, number=300, edits=edit + about))["result"]["verdict"] == "pass"
    clock[0] = S.at(21, 9)
    svc.check_deadlines()
    svc.jobs.run_due()
    assert svc.pull(300)["result"]["verdict"] == "fail"


def test_two_people_editing_one_focus_order():
    svc, _ = make()
    v = svc.focus_view("/book")
    assert v["differences"][0]["label"] == "Choose a date"
    svc.set_focus("priya", "/book", v["expected"][::-1], v["version"])
    with pytest.raises(Conflict):
        svc.set_focus("priya", "/book", v["expected"], v["version"])
    with pytest.raises(Forbidden):
        svc.set_focus("tom", "/book", v["expected"])


def test_the_month_shows_the_gate_and_a_declined_exception():
    run = S.demo_run()
    acts = [e["action"] for e in reversed(run.audit.entries(limit=500))]
    assert acts.index("exception.refused") < acts.index("exception.proposed") < acts.index("exception.declined")
    assert [a for a in acts if a.startswith("gate.")] == ["gate.fail", "gate.pass", "gate.merged"]
    assert "openWinterFares" in run.web["pages"]["/"]


def test_feature_routes():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from curbcut.api import make_app
    svc, _ = make()
    c = TestClient(make_app(svc))
    as_ = lambda u: {"X-User": u}  # noqa: E731
    p = c.get("/api/plan?hours=5.5&must=keyboard", headers=as_("ruth")).json()
    assert p["levels"]["keyboard"] and p["hours"] == 5.5
    assert c.get("/api/plan?hours=0.3", headers=as_("ruth")).status_code == 409
    assert c.get("/api/plan?hours=nan", headers=as_("ruth")).status_code == 409
    assert c.get("/api/plan?hours=8&must=cats", headers=as_("ruth")).status_code == 409
    assert c.post("/api/pulls", json=pull(231), headers=as_("ruth")).status_code == 403
    assert c.post("/api/pulls", json=pull(231), headers=as_("tom")).json()["result"]["verdict"] == "fail"
    for bad in ({}, pull(231, edits=[]), pull(231, number=True), pull(231, edits=[{"file": "../etc/passwd", "before": "a", "after": "b"}])):
        assert c.post("/api/pulls", json=bad, headers=as_("tom")).status_code == 409
    assert c.post("/api/pulls/231/merge", headers=as_("tom")).status_code == 403
    assert c.get("/api/pulls", headers=as_("ruth")).json()[0]["verdict"] == "fail"
    assert c.put("/api/gate/policy", json={"block_at": "critical", "focus": False}, headers=as_("tom")).status_code == 403
    v = c.get("/api/focus?path=/book", headers=as_("tom")).json()
    assert c.put("/api/focus?path=/book", json={"expected": v["expected"], "version": v["version"] + 5}, headers=as_("priya")).status_code == 409
    e = c.post("/api/exceptions", json=ask(cause=X.key(cause("video-caption"))), headers=as_("priya"))
    assert e.status_code == 201
    assert c.post(f"/api/exceptions/{e.json()['id']}/accept", headers=as_("ruth")).json()["status"] == "accepted"
    assert c.post("/api/exceptions", json={"cause": "nope"}, headers=as_("priya")).status_code == 404
    assert c.put("/api/criteria/2.1.2", json={"result": "Supports"}, headers=as_("priya")).json()["by"] == "Priya Nair"
    assert c.put("/api/criteria/2.1.3", json={"result": "Supports"}, headers=as_("priya")).status_code == 404
    assert len(c.get("/api/report.json", headers=as_("ruth")).json()["criteria"]) == 55
    assert "attachment" in c.get("/api/report.csv", headers=as_("ruth")).headers["content-disposition"]
    assert c.get("/api/report.html", headers=as_("ruth")).text.startswith("<!doctype html>")
