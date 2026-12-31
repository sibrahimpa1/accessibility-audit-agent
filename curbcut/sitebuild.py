"""Builds site/index.html: one self-contained page (inline CSS and JS, no CDN) from the same audit the
tests run. Each audited page is rendered inside the demo from its real source, with node numbers so
findings point at the exact element; image placeholders are inline SVG. A content security policy
lists the hash of each script, so nothing else can run."""
import base64
import hashlib
import json
import re
from html.entities import name2codepoint
from pathlib import Path
from urllib.parse import quote

from . import audit, browser as Br, evals, evidence as Ev, exceptions as X, fixes as F, focus, gate, plan, report, review as Rv, rules as R, site as S, visitors as V
from .service import DEFAULT_SETTINGS

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"

# Layout only, so the made-up site looks like a site. It sets no text colour or background on any
# element the rules check, so what you see in the frame is what was audited.
PRESENT = """
*{box-sizing:border-box}body{margin:0;font-family:Georgia,'Times New Roman',serif;line-height:1.5}
.hdr{display:flex;align-items:center;gap:28px;padding:14px 28px}.hdr img{display:block}
.nav{display:flex;gap:20px;font-family:system-ui,sans-serif;font-size:15px}.nav a{text-decoration:none}
.promo{padding:9px 28px;font-family:system-ui,sans-serif;font-weight:600}
main{max-width:860px;margin:0 auto;padding:22px 28px 40px}main>img{width:100%;height:auto;border-radius:10px;display:block}
h1{font-size:40px;line-height:1.1;margin:22px 0 8px}h2,h3{margin:26px 0 8px}
.card{display:inline-block;vertical-align:top;width:31%;margin-right:2%;padding:14px;border:1px solid #d8dbe2;border-radius:10px}
.card h3{margin:0 0 4px}.card p{margin:0 0 8px;font-size:15px}
.btn,.btn-ghost{display:inline-block;padding:11px 20px;border-radius:8px;text-decoration:none;font-family:system-ui,sans-serif;border:0;cursor:pointer}
.btn-ghost{border:1px solid #c9d6d5}
form{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-top:16px}
input,select{font:16px system-ui,sans-serif;padding:10px 12px;border:1px solid #9aa1ad;border-radius:6px}
.datepick{padding:10px 14px;border:1px dashed #9aa1ad;border-radius:6px;font-family:system-ui,sans-serif;cursor:pointer}
.icon-btn{display:inline-grid;place-items:center;padding:0;border:1px solid #9aa1ad;border-radius:4px;background:#fff;font-size:12px}
.icon-btn svg{width:12px;height:12px}
table{border-collapse:collapse;margin:14px 0;font-family:system-ui,sans-serif}td,th{padding:8px 16px;border-bottom:1px solid #e1e4ea;text-align:left}
.upsell{margin:16px 0;padding:12px 16px;border:1px dashed #d8dbe2;border-radius:8px}
video{display:block;width:100%;max-width:640px;height:220px;background:#16324a;border-radius:10px}
.footer{padding:22px 28px;font-family:system-ui,sans-serif}.footer a{margin-right:14px}
.social{display:inline-block;width:26px;height:26px;border-radius:50%;background:#c9ced6;vertical-align:middle}
.social svg{display:none}label{font-family:system-ui,sans-serif;font-size:15px}
"""


def _svg(w, h, body):
    return "data:image/svg+xml," + quote(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{body}</svg>')


IMG = {
    "/img/logo.svg": _svg(160, 40, '<path d="M4 26 q8-10 16 0 t16 0" fill="none" stroke="#ffd166" stroke-width="4"/>'
                                    '<text x="44" y="27" font-family="Georgia" font-size="17" fill="#fff">Saltmarsh</text>'),
    "/img/hero-harbour.jpg": _svg(1200, 520, '<defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6a35b"/>'
                                             '<stop offset=".55" stop-color="#e8706b"/><stop offset=".56" stop-color="#2d5d7c"/><stop offset="1" stop-color="#173a52"/></linearGradient></defs>'
                                             '<rect width="1200" height="520" fill="url(#s)"/><circle cx="820" cy="250" r="60" fill="#ffd8a0"/>'
                                             '<path d="M380 300 h260 l-30 40 h-210z" fill="#f4f7fb"/><rect x="440" y="262" width="120" height="38" fill="#f4f7fb"/>'
                                             '<rect x="470" y="242" width="18" height="22" fill="#0b3954"/><rect x="0" y="360" width="300" height="160" fill="#203543"/>'),
    "/img/news-new-vessel.jpg": _svg(900, 500, '<rect width="900" height="500" fill="#c9d6df"/><rect y="330" width="900" height="170" fill="#5b7d93"/>'
                                               '<path d="M180 330 h520 l-50 70 h-420z" fill="#fff"/><rect x="300" y="270" width="260" height="60" fill="#fff"/>'
                                               '<rect x="300" y="300" width="260" height="10" fill="#0b3954"/><rect x="560" y="120" width="14" height="210" fill="#e0a03b"/>'),
    "/img/islay-beach.jpg": _svg(900, 500, '<rect width="900" height="500" fill="#b9c3c9"/><path d="M0 300 q450-60 900 0 v200 h-900z" fill="#e4d3ad"/>'
                                           '<path d="M0 260 q450-40 900 0 v40 q-450-60-900 0z" fill="#7d98a8"/>'),
    "/img/wave-divider.svg": _svg(900, 20, '<path d="M0 10 q15-10 30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 '
                                           't30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0 t30 0" fill="none" stroke="#9fb7c4" stroke-width="2"/>'),
}


def tidy(x):
    if isinstance(x, float):
        return float(f"{x:.6g}")
    if isinstance(x, dict):
        return {k: tidy(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [tidy(v) for v in (sorted(x) if isinstance(x, set) else x)]
    return x


def tables():
    """Everything the browser engine needs that isn't code, written from the Python modules."""
    return {"rules": {k: list(v) for k, v in R.RULES.items()}, "people": R.PEOPLE, "journey": [list(j) for j in S.JOURNEY], "criteria": R.CRITERIA,
            "wcag": [list(w) for w in report.WCAG], "new22": sorted(report.NEW_IN_22), "grounds": {k: list(v) for k, v in X.GROUNDS.items()},
            "videos": S.VIDEOS, "order": list(S.PAGES), "domain": S.DOMAIN, "brand": S.BRAND, "entities": name2codepoint,
            "guide": {k: [list(a), how] for k, (a, how) in Ev.GUIDE.items()}, "only": Ev.ONLY, "reach": sorted(Ev.REACH), "css_parts": {k: v.pattern for k, v in Ev.CSS.items()},
            "lexicon": {k: v.pattern for k, v in V.LEXICON.items()}, "stopwords": sorted(V.STOP), "axe": Br.OWN, "axe_who": Br.WHO,
            "patterns": {k: getattr(V, k).pattern for k in ("EMAIL", "CARD", "PHONE", "FIXED", "CLAIM", "VAGUE", "DATE")}}


# Where the interactive demo starts, on the day of the audit: one exception waiting for the client and
# the manual tests done so far.
DEMO_EXCEPTION = {"ground": "scheduled", "until": "2026-12-31", "reason": "Harbour Media delivers the captions file in the last week of December.",
                  "instead": "The harbour office emails a transcript on request."}
DEMO_MANUAL = [("1.3.2", "Supports", ""), ("1.4.10", "Partially supports", "The timetable scrolls sideways at 320 px"), ("1.4.11", "Supports", ""),
               ("2.1.2", "Supports", ""), ("2.4.11", "Supports", ""), ("3.3.1", "Does not support", "An expired card gives no message"),
               ("3.3.8", "Supports", ""), ("2.5.1", "Not applicable", "No gestures on the site")]


def payload():
    res = audit.run()
    web, findings = res["web"], res["findings"]
    fixes = F.propose(web, findings, res["causes"])
    after = F.apply_all(web, fixes)
    _, roots = audit.run_site(after)
    captions = next(c for c in res["causes"] if c["rule"] == "video-caption")
    problems = X.problems(DEMO_EXCEPTION, captions, None, findings, "2026-12-04")
    assert not problems, problems
    # Priya's last round of tests was before the date field became a calendar
    before = Ev.Site({"pages": dict(web["pages"], **{"/book": web["pages"]["/book"].replace(*S.OLD_DATE)}), "css": web["css"]})
    out = []
    for fx in fixes:
        d = {k: v for k, v in fx.items() if k not in ("before", "after", "introduces", "resolves")}
        d["ops"] = [list(o) for o in fx["ops"]]
        d["clears"] = plan.clears(fx, findings, res["causes"])
        d["files"] = [Rv.target_file(o) for o in fx["ops"]]
        d["cause_keys"] = sorted({X.key(c) for c in res["causes"] if c["id"] in set(fx["causes"]) | set(fx["resolves_causes"])})
        out.append(d)
    return {"tables": tables(), "today": "2026-12-04", "web": web, "present": PRESENT, "img": IMG, "fixes": out, "team": Rv.PEOPLE, "pulls": S.PULLS,
            "orders": {p: focus.record(roots[p], after["css"]) for p, _ in S.JOURNEY}, "policy": gate.POLICY,
            "exceptions": [dict(DEMO_EXCEPTION, id="E-01", cause=X.key(captions), title=captions["title"], sc=captions["sc"], pages=captions["pages"],
                                proposed_by="priya", status="proposed")],
            "manual": {sc: {"result": r, "note": n, "by": "Priya Nair", "day": "2026-11-26", "seen": Ev.snapshot(before, sc)} for sc, r, n in DEMO_MANUAL},
            "voices": S.VOICES, "axe": S.AXE, "care": {k: DEFAULT_SETTINGS[k] for k in ("reply_days", "visitor_fix_days", "retest_days")},
            "deadline_days": DEFAULT_SETTINGS["deadline_days"], "evals": evals.run(), "svc": svc_payload()}


def svc_payload():
    """The month run on the service (curbcut/service.py demo_run), for the Monitoring and Admin pages."""
    from .platform import logs
    from .service import USERS as SUSERS, demo_run, fmt
    logs.RECENT.clear()
    svc = demo_run()
    jobs = sorted(svc.jobs.list(limit=500), key=lambda j: j["id"])
    errs = {}
    for l in logs.RECENT:
        if l.get("msg") == "job failed" and l.get("job") not in errs:
            errs[l["job"]] = l.get("error")
    kinds = {}
    for j in jobs:
        k = kinds.setdefault(j["kind"], {"kind": j["kind"], "done": 0, "retried": 0})
        k["done"] += j["status"] == "done"
        k["retried"] += j["attempts"] > 1
    notable = [{"id": j["id"], "kind": j["kind"], "what": j["payload"].get("fix"), "attempts": j["attempts"], "error": errs[j["id"]],
                "at": fmt(j["created_at"])} for j in jobs if j["id"] in errs]
    clean = lambda r: dict({k: v for k, v in r.items() if not k.startswith("_") and k not in ("fingerprints", "ts", "due_ts")}, status=r.get("_status"))  # noqa: E731
    deadlines = sorted((clean(d) for d in svc.s.list("deadline")), key=lambda d: ({"critical": 0, "serious": 1, "moderate": 2, "minor": 3}[d["impact"]], d["id"]))
    return {"users": SUSERS, "runs": [clean(r) for r in svc.s.list("run")], "alerts": [clean(a) for a in svc.s.list("alert")],
            "shipped": [clean(x) for x in sorted(svc.s.list("shipped"), key=lambda x: (x["ts"], x["id"]))], "deadlines": deadlines,
            "statements": [clean(x) for x in svc.s.list("statement_history")], "statement": clean(svc.s.get("statement", "current")),
            "digests": svc.s.list("digest"), "visitors": [{k: v for k, v in clean(x).items() if k in ("id", "path", "who", "text", "at", "title", "closed", "messages")} for x in svc.s.list("visitor")],
            "changes": svc.changes, "exceptions": [clean(x) for x in svc.s.list("exception")],
            "pulls": [{k: v for k, v in clean(x).items() if k not in ("edits", "result")} for x in svc.s.list("gate")], "tickets": {f["id"]: svc.board.state[f["id"]]["assignee"] for f in svc.fixes if f["ticket"]},
            "counts": svc.jobs.counts(), "kinds": list(kinds.values()), "notable": notable, "roles": svc.roles.matrix(),
            "integrations": svc.integrations(), "verify": svc.audit.verify(),
            "audit": [{"at": fmt(e["at"]), "actor": e["actor"], "action": e["action"], "target": e.get("target"), "detail": e.get("detail"),
                       "hash": e["hash"][:10]} for e in svc.audit.entries(limit=500)],
            "settings": {k: svc.s.setting(k) for k in ("audit_weekday", "audit_hour", "verify_after_min", "alert_channel", "deadline_days")},
            "logs": [{k: v for k, v in l.items() if k != "ts"} for l in list(logs.RECENT)]}


def build(out=ROOT / "site" / "index.html"):
    read = lambda f: (WEB / f).read_text(encoding="utf-8")  # noqa: E731
    font = base64.b64encode((WEB / "fonts" / "plus-jakarta-sans.woff2").read_bytes()).decode()
    frame = read("frame.js")
    data = json.dumps(dict(tidy(payload()), frame=frame, example=read("example.html")), separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    scripts = {"/*DATA*/": "window.CURB = " + data + ";", "/*ICONS*/": read("icons.js"), "/*CONTRAST*/": read("contrast.js"), "/*CORE*/": read("core.js"), "/*UPKEEP*/": read("upkeep.js"), "/*BOARD*/": read("board.js"), "/*APP*/": read("app.js")}
    # only these exact scripts may run, here and in the frames, which inherit the policy
    hashes = " ".join("'sha256-" + base64.b64encode(hashlib.sha256(x.encode()).digest()).decode() + "'" for x in [*scripts.values(), frame])
    csp = f"default-src 'none'; script-src {hashes}; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'"
    html = read("index.html")
    for k, v in {"/*CSP*/": csp, "/*CSS*/": read("style.css").replace("/*FONT*/", font), **scripts}.items():
        assert html.count(k) == 1 and "</script" not in v, k
        html = html.replace(k, v)
    assert not re.search(r"<script[^>]+src=|<link[^>]+href=\"http", html), "the demo page must be self-contained"
    Path(out).parent.mkdir(exist_ok=True)
    Path(out).write_text(html, encoding="utf-8")
    return str(Path(out).relative_to(ROOT)) if ROOT in Path(out).parents else str(out)
