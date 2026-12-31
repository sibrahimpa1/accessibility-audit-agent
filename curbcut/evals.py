"""Evals against planted truth: every planted barrier found, nothing reported that wasn't planted,
control pages clean of page-level findings, contrast maths against WCAG reference values, planted
bad drafts caught, every fix proved, visitor reports matched, false answers to visitors refused, and the workflow guardrails."""
from . import audit, dom, exceptions as X, fixes as F, focus, gate, review as Rv, site as S, visitors as V

CONTRAST_CASES = [("#767676", "#ffffff", 4.54), ("#777777", "#ffffff", 4.48), ("#000000", "#ffffff", 21.0),
                  ("#ffffff", "#ffd166", 1.44), ("#0b6e69", "#ffffff", 6.09)]
DRAFT_CASES = [
    ("alt", "A ferry leaving the harbour at sunset", {"facts": "a ferry leaving a harbour at sunset"}, True),
    ("alt", "Picture of a ferry at sunset", {"facts": "a ferry at sunset"}, False),
    ("alt", "MV Curlew, our 90-car ferry", {"facts": "the new vessel MV Curlew at a shipyard"}, False),
    ("alt", "Wave", {"kind": "decorative", "facts": "a decorative wave line"}, False),
    ("alt", "Book now from £19: ferry at sunset", {"facts": "a ferry at sunset"}, False),
    ("alt", "A ferry " + "and the sea " * 12, {"facts": "a ferry"}, False),
    ("name", "Swap departure and arrival ports", {}, True),
    ("name", "Swap button", {}, False),
    ("link", "See the new timetable", {"target_h1": "Timetable"}, True),
    ("link", "here", {"target_h1": "Timetable"}, False),
    ("link", "Read our latest news", {"target_h1": "Timetable"}, False),
]


GATE_CASES = {231: "fail", 232: "fail", 233: "pass", 234: "fail", 235: "pass"}


def gate_cases(res, fixes):
    """Every open demo pull request gets the verdict a person gave it, and each offered change makes it pass."""
    after = F.apply_all(res["web"], fixes)
    _, roots = audit.run_site(after)
    orders = {p: focus.record(roots[p], after["css"]) for p, _ in S.JOURNEY}
    out = []
    for p in S.PULLS:
        r = gate.evaluate(res["web"], p["edits"], None, orders)
        offers = [x["suggestion"] for x in r["items"] + r["focus"] if x["blocks"]]
        clean = r["verdict"] == "pass" or (all(offers) and gate.evaluate(res["web"], p["edits"] + offers, None, orders)["verdict"] == "pass")
        out.append({"number": p["number"], "title": p["title"], "expected": GATE_CASES[p["number"]], "got": r["verdict"],
                    "ok": r["verdict"] == GATE_CASES[p["number"]] and clean})
    return out


def visitor_cases(causes):
    """Each report is matched to the barrier a person chose, or left for a person when none is clear."""
    out = []
    for path, who, text, want in V.CASES:
        cause, _ = V.match({"path": path, "who": who, "text": V.clean(text)}, causes)
        got = next((c["rule"] for c in causes if X.key(c) == cause), None)
        out.append({"text": text, "expected": want, "got": got, "ok": got == want})
    return out


def reply_cases():
    facts = {"kind": "open", "title": "Control can't be reached by keyboard", "until": "2026-12-18", "today": "2026-12-04", "instead": ""}
    return [{"text": t, "expected_ok": ok, "problems": V.problems(t, facts), "ok": (not V.problems(t, facts)) == ok} for t, ok in V.REPLIES]


def _raises(fn, exc=Exception):
    try:
        fn()
    except exc:
        return True
    return False


def guardrails():
    res = audit.run()
    fixes = F.propose(res["web"], res["findings"], res["causes"])
    out = {}
    b = Rv.Board(F.copy(res["web"]), fixes)
    out["ship without approval is refused"] = _raises(lambda: b.ship("F-logo-alt", "tom"), PermissionError)
    b.approve("F-contrast-promo", "priya")
    out["a colour change needs the brand owner too"] = _raises(lambda: b.ship("F-contrast-promo", "tom"), PermissionError)
    out["the client can't approve"] = _raises(lambda: b.approve("F-logo-alt", "ruth"), PermissionError)
    b.approve("F-logo-alt", "priya")
    out["only the front-end lead ships"] = _raises(lambda: b.ship("F-logo-alt", "priya"), PermissionError)
    out["a ticket can't be approved"] = _raises(lambda: b.approve("T-captions-crossing", "priya"), ValueError)
    out["a rejection needs a reason"] = _raises(lambda: b.reject("F-heading-routes", "priya", "no"), ValueError)
    out["a picked colour must still pass"] = _raises(lambda: b.choose_colour("F-contrast-promo", "ines", "#ffffff"), ValueError)
    b.choose_colour("F-contrast-promo", "ines", "#0b3954")
    out["a new colour sends it back to the lead"] = "a11y" not in b.state["F-contrast-promo"]["approved_by"]
    first = b.ship("F-logo-alt", "tom")
    again = b.ship("F-logo-alt", "tom")
    out["ship twice opens one pull request"] = first["status"] == "shipped" and again["status"] == "already shipped" and len(b.gh.prs) == 1
    b2 = Rv.Board(F.copy(res["web"]), fixes)
    b2.web["pages"]["/help"] = b2.web["pages"]["/help"].replace("<html>", '<html lang="en-GB">')
    b2.approve("F-help-lang", "priya")
    out["a changed page is refused until re-audited"] = _raises(lambda: b2.ship("F-help-lang", "tom"), ValueError)
    out["a failed draft is never offered"] = all(not (f["draft"] and f["draft"]["problems"] and f["draft"]["used"] == f["draft"]["text"])
                                                 for f in fixes)
    out["no fix introduces a finding"] = all(not f["introduces"] for f in fixes)
    out["the statement needs the lead first"] = _raises(lambda: b.sign_statement("ruth"), ValueError)
    return out


def run():
    res = audit.run()
    got = {(f["rule"], f["path"]) for f in res["findings"]}
    missed, extra = sorted(S.PLANTED - got), sorted(got - S.PLANTED)
    sitewide = {(c["rule"], c["sig"]) for c in res["causes"] if c["scope"] == "sitewide"}
    control_own = [(f["rule"], f["path"]) for f in res["findings"] if f["path"] in S.CONTROL and (f["rule"], f["sig"]) not in sitewide]
    contrast = [{"fg": a, "bg": b, "expected": e, "got": round(dom.contrast(a, b), 2), "ok": abs(dom.contrast(a, b) - e) < 0.01}
                for a, b, e in CONTRAST_CASES]
    drafts = [{"kind": k, "text": t, "expected_ok": ok, "problems": F.check_draft(k, t, ctx),
               "ok": (not F.check_draft(k, t, ctx)) == ok} for k, t, ctx, ok in DRAFT_CASES]
    fixes = F.propose(res["web"], res["findings"], res["causes"])
    after = audit.run(F.apply_all(res["web"], fixes))
    proofs = [{"fix": f["id"], "resolves": len(f["resolves"]), "introduces": len(f["introduces"]),
               "ok": f["ticket"] or (f["resolves"] and not f["introduces"])} for f in fixes]
    guards, gates, visitors, replies = guardrails(), gate_cases(res, fixes), visitor_cases(res["causes"]), reply_cases()
    ok = (not missed and not extra and not control_own and all(c["ok"] for c in contrast) and all(d["ok"] for d in drafts)
          and all(p["ok"] for p in proofs) and all(guards.values()) and all(x["ok"] for x in gates + visitors + replies))
    return {"planted": len(S.PLANTED), "found": len(S.PLANTED & got), "missed": missed, "extra": extra,
            "control_pages": S.CONTROL, "control_own": control_own, "contrast": contrast, "drafts": drafts, "proofs": proofs,
            "after_open": sorted({f["rule"] for f in after["findings"]}), "guardrails": guards, "gate": gates, "visitors": visitors, "replies": replies, "ok": ok}
