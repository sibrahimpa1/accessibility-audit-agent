"""The demo's own state: the same approval rules as the service, over a site that is really re-audited."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from curbcut import audit, sitebuild

ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


@pytest.fixture(scope="module")
def played():
    out = subprocess.run(["node", str(ROOT / "tests" / "board.js")], input=json.dumps(sitebuild.tidy(sitebuild.payload())), capture_output=True, text=True, encoding="utf-8")
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_people_can_only_do_their_part(played):
    assert all(played["refused"].values()), played["refused"]


def test_a_new_colour_needs_the_lead_again(played):
    assert played["again"] == "waiting"


def test_fixes_and_pull_requests_in_any_order_leave_a_clean_site(played):
    assert (played["conflict"], played["rebased"], played["fixed"]) == ("conflict", "fail", "pass")
    findings, _ = audit.run_site(played["web"])
    assert [f["rule"] for f in findings] == played["left"]
    assert 'data-part="swap"' in played["swap"] and "aria-label=" in played["swap"]  # both changes to one button survive
    assert set(played["left"]) <= {"heading-order"}  # the help page's h4, which the policy lets through


def test_a_signed_statement_goes_stale(played):
    assert played["signed"] == "signed" and played["stale"] == "stale"


def test_saved_state_is_checked_before_use(played):
    assert played["reload"] is True and played["bad"] == [None] * 8


def test_the_plan_lets_through_who_it_says(played):
    assert sorted(played["through"]) == sorted(g for g, lv in played["plan"]["levels"].items() if lv)
    assert played["inForce"] == 1 and "already covers" in played["dup"]


def test_only_listed_scripts_can_run():
    html = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    csp = html.split('Content-Security-Policy" content="')[1].split('"')[0]
    assert "default-src 'none'" in csp and "script-src 'sha256-" in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert " onclick=" not in html.split("<script>")[0]


def test_a_visitor_is_matched_answered_and_told(played):
    p = played
    assert [v[0] for v in p["voices"]] == ["keyboard", "meta-viewport", "video-caption", None, None]
    assert p["dates"][0] == "2026-12-13" and "isn't the date" in p["dates"][1] and "client answers" in p["devReply"]
    assert (p["answered"], p["gone"][0], p["told"]) == ("answered", "fixed", "closed") and "is fixed" in p["gone"][1]
    assert "matched" in p["tell"][0] and "x@example.com" not in p["tell"][1] and p["matched"] == "Image has no usable text alternative"


def test_tests_expire_and_browser_results_count(played):
    p = played
    assert p["expired"] and p["first"]["why"] == "changed" and p["first"]["pages"] == ["/book"]
    assert "2 pages read" in p["axe"] and p["more"] == 1 and p["both"] == [["/account/login", 0, 1, False], ["/book", 1, 1, False]]
    assert p["unsure"] == ["1.4.13"] and p["retest"] is False and p["reload2"] is True and p["bad2"] == [None] * 4
