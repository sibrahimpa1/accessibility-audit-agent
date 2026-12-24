"""One page that isn't part of the site: anyone's HTML, audited on its own. Every change offered is proved
by auditing the page with it, and the fixed copy holds only proved changes. What code can't know (what
a photo shows, which language it is) is left for a person. Nothing is stored or fetched."""
from . import audit as A, dom, gate as G, rules as R

PATH = "/your-page"
MAX_CHARS = 400_000
MAX_ELEMENTS = 5_000
MAX_AUDITS, WORK = 80, 1_500_000  # what one fixed copy may cost: fewer audits for a heavier page
LEVEL = {"critical": "blocked", "serious": "hard", "moderate": "friction", "minor": "friction"}


def page(html, css=""):
    if not isinstance(html, str) or not isinstance(css, str) or not html.strip():
        raise ValueError("Paste the page's HTML first.")
    if len(html) + len(css) > MAX_CHARS:
        raise ValueError(f"Up to {MAX_CHARS:,} characters at a time.")
    if sum(1 for _ in dom.parse(html).walk()) - 1 > MAX_ELEMENTS:
        raise ValueError(f"Up to {MAX_ELEMENTS:,} elements at a time.")
    return {"pages": {PATH: html}, "css": css}


def budget(web):
    """How many audits the fixed copy may use. Deep nesting costs more than the same number of elements side by side."""
    work, stack = len(web["pages"][PATH]) + len(web["css"]) // 8, [(dom.parse(web["pages"][PATH]), 0)]
    while stack:
        n, depth = stack.pop()
        work += 40 + depth
        stack += [(c, depth + 1) for c in n.children]
    return max(3, min(MAX_AUDITS, WORK // work))


def people(findings):
    """How the page is for each group: ok, friction, hard or blocked."""
    out = {}
    for g in R.PEOPLE:
        hits = [f["impact"] for f in findings if g in f["people"]]
        out[g] = LEVEL[max(hits, key=lambda i: R.IMPACT_RANK[i])] if hits else "ok"
    return out


def offer(f, web, findings):
    """The proved change for one finding, or None."""
    fix = G.suggestion(f, f, web)
    return fix if fix and G.proved(fix, web, findings, len(findings) - 1) else None


def fixed(web):
    """The page with every proved change, the changes, and what is left for a person."""
    findings, _ = A.run_site(web)
    changes, tried, audits, i, most = [], set(), 0, 0, budget(web)
    while i < len(findings) and audits < most:
        f = findings[i]
        k = (f["rule"], f["sig"], f["snippet"], f.get("bg"))
        fix = None if k in tried else G.suggestion(f, f, web)
        got = None
        if k not in tried and (fix or f.get("css")):
            audits += 1
        if fix:
            got = G.after_fix(fix, web, findings, len(findings) - 1)
        if got:
            web, findings = got
            changes.append({"rule": f["rule"], "text": fix["text"], "file": fix["file"], "before": fix["before"], "after": fix["after"]})
            i = 0
        else:
            tried.add(k)
            i += 1
    return {"html": web["pages"][PATH], "css": web["css"], "changes": changes, "left": len(findings), "score": A.score(findings), "people": people(findings)}


def check(html, css=""):
    web = page(html, css)
    findings, roots = A.run_site(web)
    causes = []
    for c in A.causes(findings, 1):
        f = next(x for x in findings if (x["rule"], x["sig"]) == (c["rule"], c["sig"]))
        causes.append(dict({k: c[k] for k in ("rule", "sc", "level", "impact", "title", "why", "people", "count", "evidence")}, snippet=f["snippet"]))
    return {"score": A.score(findings), "people": people(findings), "causes": causes, "screen_reader": A.screen_reader(roots[PATH], findings),
            "tab": A.tab_path(roots[PATH], findings, css), "fixed": fixed(web)}
