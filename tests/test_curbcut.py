import pytest

from curbcut import audit, dom, evals, fixes as F, report, review as Rv, rules as R, site as S


@pytest.fixture(scope="module")
def res():
    return audit.run()


@pytest.fixture(scope="module")
def fixes(res):
    return F.propose(res["web"], res["findings"], res["causes"])


def test_every_planted_barrier_found_and_nothing_else(res):
    got = {(f["rule"], f["path"]) for f in res["findings"]}
    assert got == S.PLANTED


def test_contrast_reference_values():
    assert round(dom.contrast("#767676", "#ffffff"), 2) == 4.54
    assert round(dom.contrast("#000000", "#ffffff"), 1) == 21.0
    assert dom.large_text(24, "400") and dom.large_text(19, "700") and not dom.large_text(18, "700")


def test_nearest_passing_is_the_smallest_change():
    c = dom.nearest_passing("#9aa1ad", "#ffffff", 4.5)
    assert dom.contrast(c, "#ffffff") >= 4.5
    worse = dom.rgb_hex(tuple(max(0, x - 6) for x in dom.hex_rgb(c)))
    assert dom.contrast(worse, "#ffffff") > dom.contrast(c, "#ffffff")


def test_template_faults_are_one_cause(res):
    logo = [c for c in res["causes"] if c["rule"] == "image-alt" and "logo" in c["sig"]]
    assert len(logo) == 1 and logo[0]["scope"] == "sitewide" and len(logo[0]["pages"]) == len(S.PAGES)
    social = [c for c in res["causes"] if c["rule"] == "link-name" and "social" in c["sig"]]
    assert len(social) == 1 and social[0]["count"] == 3 * len(S.PAGES)


def test_placeholder_is_not_a_label(res):
    fs = [f for f in res["findings"] if f["rule"] == "label" and f["path"] == "/book"]
    assert len(fs) == 2 and "placeholder" in fs[0]["evidence"]


def test_screen_reader_and_tab_path(res):
    sr = [l["say"] for l in res["pages"]["/book"]["sr"]]
    assert "edit text" in sr and "button" in sr and "heading level 1, Book a crossing" in sr
    tab = res["pages"]["/book"]["tab"]
    assert [s["name"] for s in tab["skipped"]] == ["Choose a date"]
    assert not next(s for s in tab["stops"] if s["name"] == "Timetable")["visible_focus"]


def test_aria_hidden_link_is_still_a_tab_stop(res):
    tab = res["pages"]["/book/passengers"]["tab"]
    assert any(s["hidden"] for s in tab["stops"])
    assert not any("Add a cabin" in l["say"] for l in res["pages"]["/book/passengers"]["sr"])


def test_journey_blocks(res):
    j = {s["path"]: s["people"] for s in res["journey"]}
    assert j["/book"]["keyboard"]["status"] == "blocked" and j["/book"]["screen-reader"]["status"] == "blocked"
    assert j["/checkout"]["low-vision"]["status"] == "blocked"
    assert j["/checkout"]["deaf"]["status"] == "ok"


def test_every_fix_resolves_and_introduces_nothing(fixes):
    for fx in fixes:
        assert fx["ticket"] or (fx["resolves"] and not fx["introduces"]), fx["id"]


def test_all_fixes_leave_only_the_ticket(res, fixes):
    after = audit.run(F.apply_all(res["web"], fixes))
    assert {f["rule"] for f in after["findings"]} == {"video-caption"}
    assert after["score"] > res["score"]


def test_contrast_fix_passes_on_every_background(fixes):
    fx = next(f for f in fixes if f["id"] == "F-contrast-muted")
    sw = fx["swatch"]
    assert len(sw["bgs"]) == 2 and all(dom.contrast(sw["after"], b) >= 4.5 for b in sw["bgs"])
    assert all(o["ratio"] >= sw["need"] for o in sw["options"])


def test_held_back_draft_uses_facts(fixes):
    fx = next(f for f in fixes if f["id"] == "F-alt-news-new-vessel")
    assert fx["draft"]["problems"] and fx["draft"]["source"] == "facts"
    assert "90-car" not in fx["after"] and "MV Curlew" in fx["after"]


def test_draft_checks():
    assert F.check_draft("alt", "Image of a boat", {"facts": "a boat"})
    assert F.check_draft("alt", "Our 90 car ferry", {"facts": "a ferry"})
    assert F.check_draft("alt", "x", {"kind": "decorative"})
    assert not F.check_draft("alt", "", {"kind": "decorative"})
    assert F.check_draft("name", "Submit button", {})
    assert F.check_draft("link", "click here", {"target_h1": "Timetable"})


def test_board_roles_and_once_only(res, fixes):
    b = Rv.Board(F.copy(res["web"]), fixes)
    with pytest.raises(PermissionError):
        b.approve("F-logo-alt", "ruth")
    b.approve("F-logo-alt", "priya")
    with pytest.raises(PermissionError):
        b.ship("F-logo-alt", "priya")
    assert b.ship("F-logo-alt", "tom")["status"] == "shipped"
    assert b.ship("F-logo-alt", "tom")["status"] == "already shipped"
    assert len(b.gh.prs) == 1
    pr = next(iter(b.gh.prs.values()))
    assert pr["files"][0]["path"] == "templates/base.html" and pr["branch"] == "a11y/f-logo-alt"


def test_brand_picks_a_palette_colour(res, fixes):
    b = Rv.Board(F.copy(res["web"]), fixes)
    with pytest.raises(PermissionError):
        b.choose_colour("F-contrast-promo", "priya", "#0b3954")
    b.choose_colour("F-contrast-promo", "ines", "#0b3954")
    b.approve("F-contrast-promo", "priya")
    b.approve("F-contrast-promo", "ines")
    b.ship("F-contrast-promo", "tom")
    assert ".promo{background:#ffd166;color:#0b3954" in b.web["css"]


def test_stale_source_refused(res, fixes):
    b = Rv.Board(F.copy(res["web"]), fixes)
    b.web["css"] = b.web["css"].replace(".nav a:focus{outline:none}", ".nav a:focus{outline:0}")
    b.approve("F-focus-ring", "priya")
    b.approve("F-focus-ring", "ines")
    with pytest.raises(ValueError):
        b.ship("F-focus-ring", "tom")


def test_conformance_and_statement(res, fixes):
    conf = {c["sc"]: c["status"] for c in res["conformance"]}
    assert conf["2.1.1"] == "Does not support" and conf["2.4.4"] == "Partially supports"
    after = audit.run(F.apply_all(res["web"], fixes))
    conf2 = {c["sc"]: c["status"] for c in after["conformance"]}
    assert [sc for sc, s in conf2.items() if s != "Supports"] == ["1.2.2"]
    st = report.statement(res["conformance"], res["causes"])
    assert any("partially conformant" in l for l in st)
    t = report.tickets(res["causes"], fixes)
    assert len(t) == len(res["causes"]) and t[0]["priority"] in ("Highest", "High")


def test_evals_pass():
    assert evals.run()["ok"]
