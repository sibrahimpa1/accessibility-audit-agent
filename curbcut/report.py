"""What leaves the building, written by code from the audit: the conformance report over all 55 WCAG 2.2
A and AA criteria with their EN 301 549 clauses, the accessibility statement, and one ticket per open
root cause. An automated pass is never reported as conformance: a criterion is met only when a
person has tested it too. Nothing here is written by the model."""
import csv
import html
import io

from . import exceptions as X, rules as R, site as S

WCAG = [  # (criterion, level, name)
    ("1.1.1", "A", "Non-text content"), ("1.2.1", "A", "Audio-only and video-only"), ("1.2.2", "A", "Captions (prerecorded)"),
    ("1.2.3", "A", "Audio description or media alternative"), ("1.2.4", "AA", "Captions (live)"), ("1.2.5", "AA", "Audio description (prerecorded)"),
    ("1.3.1", "A", "Info and relationships"), ("1.3.2", "A", "Meaningful sequence"), ("1.3.3", "A", "Sensory characteristics"),
    ("1.3.4", "AA", "Orientation"), ("1.3.5", "AA", "Identify input purpose"), ("1.4.1", "A", "Use of color"), ("1.4.2", "A", "Audio control"),
    ("1.4.3", "AA", "Contrast (minimum)"), ("1.4.4", "AA", "Resize text"), ("1.4.5", "AA", "Images of text"), ("1.4.10", "AA", "Reflow"),
    ("1.4.11", "AA", "Non-text contrast"), ("1.4.12", "AA", "Text spacing"), ("1.4.13", "AA", "Content on hover or focus"),
    ("2.1.1", "A", "Keyboard"), ("2.1.2", "A", "No keyboard trap"), ("2.1.4", "A", "Character key shortcuts"), ("2.2.1", "A", "Timing adjustable"),
    ("2.2.2", "A", "Pause, stop, hide"), ("2.3.1", "A", "Three flashes or below threshold"), ("2.4.1", "A", "Bypass blocks"),
    ("2.4.2", "A", "Page titled"), ("2.4.3", "A", "Focus order"), ("2.4.4", "A", "Link purpose (in context)"), ("2.4.5", "AA", "Multiple ways"),
    ("2.4.6", "AA", "Headings and labels"), ("2.4.7", "AA", "Focus visible"), ("2.4.11", "AA", "Focus not obscured (minimum)"),
    ("2.5.1", "A", "Pointer gestures"), ("2.5.2", "A", "Pointer cancellation"), ("2.5.3", "A", "Label in name"), ("2.5.4", "A", "Motion actuation"),
    ("2.5.7", "AA", "Dragging movements"), ("2.5.8", "AA", "Target size (minimum)"), ("3.1.1", "A", "Language of page"),
    ("3.1.2", "AA", "Language of parts"), ("3.2.1", "A", "On focus"), ("3.2.2", "A", "On input"), ("3.2.3", "AA", "Consistent navigation"),
    ("3.2.4", "AA", "Consistent identification"), ("3.2.6", "A", "Consistent help"), ("3.3.1", "A", "Error identification"),
    ("3.3.2", "A", "Labels or instructions"), ("3.3.3", "AA", "Error suggestion"), ("3.3.4", "AA", "Error prevention"),
    ("3.3.7", "A", "Redundant entry"), ("3.3.8", "AA", "Accessible authentication (minimum)"), ("4.1.2", "A", "Name, role, value"),
    ("4.1.3", "AA", "Status messages")]
NEW_IN_22 = {"2.4.11", "2.5.7", "2.5.8", "3.2.6", "3.3.7", "3.3.8"}  # not in EN 301 549 V3.2.1
MANUAL_RESULTS = ("Supports", "Partially supports", "Does not support", "Not applicable")
RANK = {"Does not support": 3, "Partially supports": 2, "Supports": 1, "Not applicable": 0}


def rows(conformance, causes, manual=None, focus_issues=None, excepted=()):
    """One row per criterion. manual: {sc: {result, note, by, at}} from a person; focus_issues:
    {path: [differences]} for pages with an expected focus order."""
    manual, auto = manual or {}, {c["sc"]: c for c in conformance}
    out = []
    for sc, level, name in WCAG:
        a, m, notes, old = auto.get(sc), manual.get(sc), [], None
        if m and m.get("stale"):
            old = m["stale"]["why"]
            if m["result"] in ("Supports", "Not applicable"):  # a pass has to be earned again; a failure stands
                m = None
        found = a["status"] if a and a["status"] != "Supports" else None
        checked = a is not None
        if sc == "2.4.3" and focus_issues is not None:
            checked = True
            bad = [p for p, d in focus_issues.items() if d]
            if bad:
                found = "Partially supports"
                notes.append("Focus order differs from the expected order on " + ", ".join(bad))
        for c in causes:
            if c["sc"] == sc and found:
                where = "every page" if c["scope"] == "sitewide" else ", ".join(c["pages"])
                notes.append(f"{c['title']} ({where})" + (", exception in force" if X.key(c) in excepted else ""))
        if m and m.get("note"):
            notes.append(m["note"])
        if old:
            notes.append(f"Test out of date. {old}")
        if m and found:
            result = max(found, m["result"], key=lambda r: RANK[r])
        else:
            result = found or (m["result"] if m else "Automated checks pass" if checked else "Not evaluated")
        how = " and ".join(([("Automated")] if checked else []) + ([f"tested by {m['by']}" if checked else f"Tested by {m['by']}"] if m else [])) or "Not tested"
        out.append({"sc": sc, "level": level, "name": name, "clause": None if sc in NEW_IN_22 else "9." + sc, "result": result, "how": how,
                    "remarks": "; ".join(notes)})
    return out


def standing(rs):
    """fully only when every criterion was tested by a person and none fails."""
    failing = sum(r["result"] in ("Does not support", "Partially supports") for r in rs)
    untested = sum(r["result"] in ("Automated checks pass", "Not evaluated") for r in rs)
    return {"failing": failing, "untested": untested, "status": "partially" if failing else "untested" if untested else "fully"}


def cell(v):
    """A spreadsheet runs a cell that starts with one of these, so it gets a leading apostrophe."""
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def to_csv(rs):
    f = io.StringIO()
    w = csv.writer(f, lineterminator="\r\n", quoting=csv.QUOTE_ALL)
    w.writerow(["WCAG 2.2", "Level", "Name", "EN 301 549 V3.2.1", "Result", "How", "Remarks"])
    for r in rs:
        w.writerow([cell(x) for x in (r["sc"], r["level"], r["name"], r["clause"] or "Not in this version", r["result"], r["how"], r["remarks"])])
    return f.getvalue()


def to_html(rs, doc, title, about):
    """A standalone file a client can send on: the statement and the table, no scripts."""
    e = html.escape
    st = "".join(f"<h2>{e(s['heading'])}</h2>" + "".join(f"<p>{e(b)}</p>" for b in s["body"])
                 + ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in s["list"]) + "</ul>" if s["list"] else "") for s in doc)
    body = "".join(f"<tr><th scope=\"row\">{r['sc']} {e(r['name'])}</th><td>{r['level']}</td><td>{r['clause'] or 'Not in V3.2.1'}</td><td>{e(r['result'])}</td>"
                   f"<td>{e(r['how'])}</td><td>{e(r['remarks'])}</td></tr>" for r in rs)
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{e(title)}</title><style>body{{font:16px/1.5 system-ui,sans-serif;max-width:1000px;margin:40px auto;padding:0 20px;color:#1b1c1e}}"
            "table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #c9cac6}"
            f"thead th{{border-bottom:2px solid #1b1c1e}}</style></head><body><main><h1>{e(title)}</h1><p>{e(about)}</p>{st}<h2>Conformance by criterion</h2><table>"
            "<thead><tr><th scope=\"col\">Criterion</th><th scope=\"col\">Level</th><th scope=\"col\">EN 301 549 V3.2.1</th><th scope=\"col\">Result</th>"
            f"<th scope=\"col\">How</th><th scope=\"col\">Remarks</th></tr></thead><tbody>{body}</tbody></table></main></body></html>")


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def long_date(iso):
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def _where(c):
    return "every page" if c["scope"] == "sitewide" else ", ".join(c["pages"][:3]) + (f" and {len(c['pages']) - 3} more" if len(c["pages"]) > 3 else "")


def statement_doc(rs, causes, exceptions=(), prepared="2026-12-04"):
    """The statement in the sections people expect, from what is true on the day it is prepared."""
    st, covered = standing(rs), {e["cause"]: e for e in exceptions}
    line = {"fully": "This website fully conforms to WCAG 2.2 level AA.",
            "untested": f"No failures were found, and {st['untested']} of {len(rs)} criteria haven't been tested by a person yet. Full conformance isn't claimed.",
            "partially": f"This website is partially conformant with WCAG 2.2 level AA: {st['failing']} of {len(rs)} criteria aren't fully met"
                         + (f" and {st['untested']} haven't been tested by a person yet." if st["untested"] else ".")}[st["status"]]
    doc = [{"heading": "Our commitment", "body": [f"{S.BRAND} wants everyone to be able to plan and book a crossing on {S.DOMAIN}."], "list": []},
           {"heading": "Status", "body": [line], "list": []}]
    plain = [f"{c['title']}" + (f" in {c['sig'].split(' ')[0]}" if c["rule"] == "color-contrast" else "") + f" ({_where(c)}). WCAG {c['sc']}."
             for c in causes if X.key(c) not in covered]
    plain = list(dict.fromkeys(plain))
    if plain:
        doc.append({"heading": "What isn't accessible yet", "body": [], "list": plain})
    held = [f"{c['title']} ({_where(c)}). {X.GROUNDS[covered[X.key(c)]['ground']][0]}"
            + ("" if covered[X.key(c)]["ground"] == "scheduled" else f", Directive (EU) 2019/882 {X.GROUNDS[covered[X.key(c)]['ground']][1]}")
            + f", until {long_date(covered[X.key(c)]['until'])}." + (f" Instead: {covered[X.key(c)]['instead'].rstrip('.')}." if covered[X.key(c)]["instead"] else "")
            for c in causes if X.key(c) in covered]
    if held:
        doc.append({"heading": "Exceptions", "body": [], "list": held})
    doc += [{"heading": "Tell us", "body": ["If something stops you, call the harbour office or use the contact form and we will help you book. "
                                            "If our answer doesn't help, you can contact the accessibility authority in your country."], "list": []},
            {"heading": "This statement", "body": [f"Prepared on {long_date(prepared)} from an audit of the site."], "list": []}]
    return doc


def flat(doc):
    return [x for s in doc for x in s["body"] + ([s["heading"] + ":"] if s["list"] else []) + ["- " + x for x in s["list"]]]


def statement(conformance, causes, fixed=(), prepared="2026-12-04", **kw):
    open_causes = [c for c in causes if c["id"] not in set(fixed)]
    return flat(statement_doc(rows(conformance, open_causes, **kw), open_causes, prepared=prepared))


def tickets(causes, fixes, fixed=()):
    by_cause = {c: f for f in fixes for c in f["causes"]}
    out = []
    for c in causes:
        if c["id"] in set(fixed):
            continue
        fx = by_cause.get(c["id"])
        out.append({"key": f"A11Y-{c['id'][1:]}", "summary": f"{c['title']}, WCAG {c['sc']} ({c['level']})",
                    "priority": {"critical": "Highest", "serious": "High", "moderate": "Medium", "minor": "Low"}[c["impact"]],
                    "labels": ["accessibility", "wcag-" + c["sc"], c["scope"]],
                    "description": c["why"], "pages": c["pages"], "evidence": c["evidence"][:3],
                    "fix": fx["id"] if fx else None,
                    "acceptance": f"The re-audit finds no {c['rule']} on " + ("any page" if c["scope"] == "sitewide" else ", ".join(c["pages"]))})
    return out
