"""Results from a real browser. axe-core, run by Playwright, Cypress or the browser extension, sees what
a stylesheet and a source file can't show: scripts, hover, media queries, text over images. Its JSON is
read here, matched element by element with this audit's own findings, and only what is new is added.
It stays open until a later result for the same page no longer has it."""
import hashlib
import re
import urllib.parse

from . import dom, report as Rp, rules as R

MAX_ITEMS = 500
OWN = {"image-alt": "image-alt", "link-name": "link-name", "button-name": "button-name", "label": "label", "select-name": "label", "input-button-name": "button-name",
       "color-contrast": "color-contrast", "html-has-lang": "html-lang", "document-title": "document-title", "meta-viewport": "meta-viewport", "video-caption": "video-caption",
       "aria-hidden-focus": "aria-hidden-focus", "target-size": "target-size"}
WHO = {"1.1.1": ["screen-reader"], "1.2": ["deaf"], "1.3": ["screen-reader"], "1.3.5": ["cognitive", "motor"], "1.4": ["low-vision"], "2.1": ["keyboard", "screen-reader", "motor"],
       "2.2": ["cognitive"], "2.4": ["screen-reader", "keyboard"], "2.4.7": ["keyboard", "low-vision"], "2.5": ["motor"], "3.1": ["screen-reader"], "3.3": ["cognitive", "screen-reader"], "4.1": ["screen-reader"]}
LEVELS = {w[0]: w[1] for w in Rp.WCAG}


def people(sc):
    return WHO.get(sc) or WHO.get(sc.rsplit(".", 1)[0]) or ["screen-reader"]


def criterion(tags):
    """"wcag1412" is 1.4.12. None for best practices and for criteria outside A and AA."""
    for t in tags if isinstance(tags, list) else []:
        m = re.fullmatch(r"wcag(\d)(\d)(\d{1,2})", str(t))
        if m and ".".join(m.groups()) in LEVELS:
            return ".".join(m.groups())
    return None


def _text(v, n):
    return " ".join(str(v or "").split())[:n]


def _items(raw, kind):
    if not isinstance(raw, list):
        raise ValueError(f"{kind} must be a list, as axe-core writes it")
    out = []
    for v in raw:
        sc = criterion(v.get("tags")) if isinstance(v, dict) else None
        if sc is None:
            continue
        for n in v.get("nodes") if isinstance(v.get("nodes"), list) else []:
            if not isinstance(n, dict):
                continue
            target = n.get("target")
            impact = n.get("impact") or v.get("impact")
            out.append({"rule": _text(v.get("id"), 60), "sc": sc, "help": _text(v.get("help"), 160), "impact": impact if impact in R.IMPACT_RANK else "moderate",
                        "html": _text(n.get("html"), 600), "target": _text(target[-1] if isinstance(target, list) and target else target, 200),
                        "why": re.sub(r"^Fix (?:any|all) of the following: ?", "", _text(n.get("failureSummary"), 300))})
            if len(out) > MAX_ITEMS:
                raise ValueError(f"up to {MAX_ITEMS} elements in one result")
    return out


def read(data, pages):
    """axe-core's JSON for one page or a list of pages, as {path: result}. Raises ValueError with what is wrong."""
    runs = data if isinstance(data, list) else [data]
    if not 0 < len(runs) <= 100:
        raise ValueError("send the results of 1 to 100 pages")
    out = {}
    for r in runs:
        if not isinstance(r, dict) or "violations" not in r or not isinstance(r.get("url"), str):
            raise ValueError("this isn't an axe-core result: url and violations are missing")
        path = urllib.parse.unquote(urllib.parse.urlsplit(r["url"]).path)
        path = path.rstrip("/") or "/"
        if path not in pages:
            raise ValueError(f"{path[:80]} isn't a page of this site")
        engine = r.get("testEngine") if isinstance(r.get("testEngine"), dict) else {}
        out[path] = {"path": path, "tool": _text(engine.get("name") or "axe-core", 40), "version": _text(engine.get("version"), 20),
                     "violations": _items(r["violations"], "violations"), "unsure": _items(r.get("incomplete") or [], "incomplete"),
                     "passes": sorted({_text(p.get("id"), 60) for p in r.get("passes") or [] if isinstance(p, dict)} if isinstance(r.get("passes"), list) else [])}
    return out


def stamp(web, path):
    """Which version of a page a browser saw."""
    return hashlib.sha256((web["pages"][path] + "\0" + web["css"]).encode("utf-8", "replace")).hexdigest()[:16]


def _tag(html):
    """An element as its tag and attributes, so quotes, order and what a browser adds don't matter."""
    kids = dom.parse(html).children
    if not kids:
        return None
    n = kids[0]
    return n.tag, {k: " ".join((v or "").split()) for k, v in n.attrs.items() if k not in ("class", "style")}, set(n.classes())


def same(a, b):
    """Whether two pieces of source are one element. A browser may show more attributes than the source has."""
    if a is None or b is None or a[0] != b[0]:
        return False
    return all(b[1].get(k) == v for k, v in a[1].items()) and a[2] <= b[2]


def merge(run, findings):
    """One page's browser result against this audit's findings on it."""
    mine = [f for f in findings if f["path"] == run["path"]]
    tags = [_tag(f["snippet"]) for f in mine]
    seen, extra = set(), []
    for v in run["violations"]:
        own, t = OWN.get(v["rule"]), _tag(v["html"])
        hits = [i for i, f in enumerate(mine) if f["rule"] == own and same(tags[i], t)] if own else []
        if hits:
            seen.update(hits)
        elif not any(x["rule"] == v["rule"] and x["html"] == v["html"] for x in extra):
            extra.append(v)
    cleared = {OWN[r] for r in run["passes"] if r in OWN} - {OWN.get(v["rule"]) for v in run["violations"]}
    doubt = [i for i, f in enumerate(mine) if i not in seen and f["rule"] in cleared]
    return {"both": len(seen), "extra": extra, "doubt": [{"rule": mine[i]["rule"], "path": mine[i]["path"], "evidence": mine[i]["evidence"]} for i in doubt]}


def causes(runs, findings, n_pages):
    """The barriers only the browser found, as root causes: one per rule and element, on however many pages."""
    groups = {}
    for path in sorted(runs):
        for v in merge(runs[path], findings)["extra"]:
            groups.setdefault((v["rule"], v["html"]), []).append(dict(v, path=path))
    out = []
    for (rule, html), vs in sorted(groups.items()):
        v, pages = vs[0], sorted({x["path"] for x in vs})
        out.append({"id": f"B{len(out) + 1:02d}", "rule": "browser/" + rule, "sc": v["sc"], "level": LEVELS[v["sc"]], "impact": v["impact"], "title": v["help"], "why": v["why"], "people": people(v["sc"]),
                    "sig": html, "pages": pages, "count": len(vs), "scope": "sitewide" if len(pages) == n_pages and n_pages > 1 else "template" if len(pages) > 1 else "page",
                    "evidence": sorted({x["why"] or x["target"] for x in vs})[:6]})
    return sorted(out, key=lambda c: (-R.IMPACT_RANK[c["impact"]], c["rule"], c["sig"]))


def join(conformance, extra):
    """The criteria with what the browser found counted in. A criterion no rule covers is now a checked one."""
    out = {c["sc"]: dict(c) for c in conformance}
    for c in extra:
        a = out.setdefault(c["sc"], {"sc": c["sc"], "name": next(w[2] for w in Rp.WCAG if w[0] == c["sc"]), "status": "Supports", "pages": []})
        worst = R.IMPACT_RANK[c["impact"]] >= 3 or a["status"] == "Does not support"
        a.update(status="Does not support" if worst else "Partially supports", pages=sorted(set(a["pages"]) | set(c["pages"])))
    return sorted(out.values(), key=lambda c: [int(x) for x in c["sc"].split(".")])


def unsure(runs):
    """What the browser left for a person, by criterion and page."""
    return [{"sc": sc, "path": p} for sc, p in sorted({(v["sc"], p) for p, r in runs.items() for v in r["unsure"]})]
