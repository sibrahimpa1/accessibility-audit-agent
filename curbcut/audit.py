"""Runs the rules over every page and turns raw findings into what a team can act on: root causes
(one per rule and source signature, so a header fault is one item, not ten), what a screen reader
says and where Tab goes on each page, who gets stuck at which step of the booking journey, and a
WCAG 2.2 conformance table."""
import re

from . import rules as R, site as S

IMPACT_W = {"critical": 8, "serious": 5, "moderate": 2, "minor": 1}


def run_site(web):
    findings, roots = [], {}
    for path, html in web["pages"].items():
        fs, root = R.check_page(path, html, web["css"])
        findings += fs
        roots[path] = root
    return findings, roots


def key(f):
    return (f["rule"], f["path"], f.get("css") or f["snippet"])


def causes(findings, n_pages):
    groups = {}
    for f in findings:
        groups.setdefault((f["rule"], f["sig"]), []).append(f)
    out = []
    for (rule, sig), fs in groups.items():
        sc, level, impact, title, why, people = R.RULES[rule]
        pages = sorted({f["path"] for f in fs}, key=lambda p: (list(S.PAGES).index(p) if p in S.PAGES else 99, p))
        scope = "sitewide" if len(pages) == n_pages else "template" if len(pages) > 1 else "page"
        out.append({"id": f"{rule}:{len(out)}", "rule": rule, "sc": sc, "level": level, "impact": impact, "title": title, "why": why,
                    "people": people, "sig": sig, "pages": pages, "count": len(fs), "scope": scope,
                    "evidence": [f["evidence"] for f in fs][:6], "weight": weight(impact, len(pages))})
    out.sort(key=lambda c: (-c["weight"], c["rule"], c["sig"]))
    for i, c in enumerate(out, 1):
        c["id"] = f"C{i:02d}"
    return out


def weight(impact, n_pages):
    return IMPACT_W[impact] * (4 + min(n_pages, 9) - 1) / 4


def score(findings):
    """0 to 100: each root cause costs its impact weight, plus a quarter for every extra page it reaches."""
    penalty = sum(c["weight"] for c in causes(findings, len(S.PAGES)))
    return int(100 * 50 / (50 + penalty) + 0.5)


# --- what assistive technology meets --------------------------------------------------------------

LANDMARK = {"header": "banner", "nav": "navigation", "main": "main", "footer": "content information"}


def screen_reader(root, findings):
    """What a screen reader announces, in reading order, with the finding behind each odd line."""
    flagged = {}
    for f in findings:
        flagged.setdefault(f["node"], []).append(f["rule"])
    lines = []

    def visit(n, hidden):
        hidden = hidden or n.get("aria-hidden") == "true"
        if n.tag in ("head", "script", "style", "svg"):
            return
        say, kind = None, "text"
        if hidden:
            for c in n.children:
                visit(c, True)
            return
        if n.tag in LANDMARK:
            say, kind = LANDMARK[n.tag] + " landmark", "landmark"
        elif n.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            say, kind = f"heading level {n.tag[1]}, {n.all_text()}", "heading"
        elif n.tag == "a" and n.get("href") is not None:
            name = R.accessible_name(n, root)
            say, kind = (f"link, {name}" if name else "link"), "link"
        elif n.tag == "button":
            name = R.accessible_name(n, root)
            say, kind = (f"{name}, button" if name else "button"), "control"
        elif n.tag == "img":
            alt = n.get("alt")
            if alt == "":
                return
            say, kind = ("image, " + (alt if alt is not None else n.get("src").rsplit("/", 1)[-1])), "image"
        elif n.tag in ("input", "select"):
            name = R.accessible_name(n, root)
            role = "combo box" if n.tag == "select" else ("edit text" if n.get("type") in (None, "text", "email", "password") else n.get("type"))
            say, kind = (f"{name}, {role}" if name else role), "control"
        elif n.tag == "table":
            rows = [c for c in n.walk() if c.tag == "tr"]
            heads = [c for c in n.walk() if c.tag == "th"]
            say, kind = f"table, {len(rows)} rows" + ("" if heads else ", no column headers"), "table"
        elif n.tag == "video":
            say, kind = "video" + ("" if any(c.tag == "track" for c in n.walk()) else ", no captions"), "media"
        elif n.tag in ("p", "div", "label", "td", "th", "option") and n.text.strip() and n.tag != "label":
            say = " ".join(n.text.split())
        if say:
            lines.append({"say": say, "kind": kind, "node": n.idx, "rules": flagged.get(n.idx, [])})
        if n.tag in ("a", "button", "img", "input", "select", "h1", "h2", "h3", "h4", "h5", "h6"):
            return
        if n.tag == "table":
            for r in [c for c in n.walk() if c.tag == "tr"][:2]:
                lines.append({"say": "row: " + ", ".join(c.all_text() for c in r.children if c.tag in ("td", "th")), "kind": "row",
                              "node": r.idx, "rules": []})
            return
        for c in n.children:
            visit(c, hidden)

    body = next((n for n in root.walk() if n.tag == "body"), root)
    visit(body, False)
    return lines


def tab_path(root, findings, css):
    """Every stop the Tab key makes, in order, and the controls it never reaches."""
    from . import dom
    rules_css = dom.parse_css(css)
    invisible = set()
    for sel, props in dom.pseudo_rules(rules_css, "focus"):
        if props.get("outline", "").strip() in ("none", "0"):
            base = sel.rsplit(":", 1)[0]
            if not [s for s, p in rules_css if s.startswith(base + ":focus-visible")]:
                invisible |= {n.idx for n in root.walk() if dom.selector_matches(n, base)}
    stops, skipped = [], []
    # positive tabindex values come first, lowest first; everything else follows in source order
    order = sorted(root.walk(), key=lambda n: max(R.tabindex(n) or 0, 0) or 1 << 20)
    for n in order:
        if (R.focusable(n) or n.get("onclick") is not None) and not dom.rendered(n, rules_css):
            continue
        hidden = any(a.get("aria-hidden") == "true" for a in [n] + list(n.ancestors()))
        if R.focusable(n):
            stops.append({"node": n.idx, "name": R.accessible_name(n, root) or "(no name)", "tag": n.tag,
                          "visible_focus": n.idx not in invisible, "hidden": hidden})
        elif n.get("onclick") is not None and n.tag not in R.NATIVE | R.DELEGATES and R.tabindex(n) is None:
            skipped.append({"node": n.idx, "name": n.all_text(), "tag": n.tag})
    return {"stops": stops, "skipped": skipped}


def journey(findings):
    """For each step of the booking journey and each group of people: ok, friction, hard or blocked."""
    level = {"critical": "blocked", "serious": "hard", "moderate": "friction", "minor": "friction"}
    out = []
    for path, label in S.JOURNEY:
        row = {"path": path, "label": label, "people": {}}
        for p in R.PEOPLE:
            hits = [f for f in findings if f["path"] == path and p in f["people"]]
            worst = max(hits, key=lambda f: R.IMPACT_RANK[f["impact"]]) if hits else None
            row["people"][p] = {"status": level[worst["impact"]] if worst else "ok", "rules": sorted({f["rule"] for f in hits})}
        out.append(row)
    return out


def conformance(findings):
    out = []
    for sc, name in R.CRITERIA.items():
        fs = [f for f in findings if f["sc"] == sc]
        level = next((v[1] for v in R.RULES.values() if v[0] == sc), "A")
        if not fs:
            status = "Supports"
        elif any(f["impact"] in ("critical", "serious") for f in fs):
            status = "Does not support"
        else:
            status = "Partially supports"
        out.append({"sc": sc, "name": name, "level": level, "status": status, "pages": sorted({f["path"] for f in fs}),
                    "rules": sorted({f["rule"] for f in fs})})
    return out


def lens_html(html):
    """The page source with data-n on every start tag (the parser's node number), so the demo can
    point at the exact element a finding is about."""
    n = [0]

    def tag(m):
        n[0] += 1
        t = m.group(0)
        end = "/>" if t.endswith("/>") else ">"
        return t[: -len(end)] + f' data-n="{n[0]}"' + end
    return re.sub(r"<(?!/|!)[a-zA-Z][^>]*>", tag, html)


def run(web=None):
    web = web or S.site()
    findings, roots = run_site(web)
    cs = causes(findings, len(web["pages"]))
    pages = {}
    for path, root in roots.items():
        fs = [f for f in findings if f["path"] == path]
        pages[path] = {"sr": screen_reader(root, fs), "tab": tab_path(root, fs, web["css"])}
    return {"web": web, "findings": findings, "causes": cs, "pages": pages, "journey": journey(findings),
            "conformance": conformance(findings), "score": score(findings)}
