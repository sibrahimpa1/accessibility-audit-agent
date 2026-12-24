"""The pull request gate. The site as it is and the site as the pull request would leave it are both
audited, and the difference is attributed to the component that causes it. A barrier that was there
already is carried, even when its markup was edited, so old debt never blocks unrelated work. What is
new, or measurably worse, is weighed against the policy. An exception in force covers its own barrier
and nothing else. Suggested changes are applied and audited before they are offered."""
import os
import re
from pathlib import Path

from . import audit as A, dom, fixes as F, focus, rules as R, site as S

POLICY = {"block_at": "serious", "focus": True}
LEVELS = ("critical", "serious", "moderate")
SAME = 0.5      # share of words two versions of an element must have in common to be the same element
WORSE = 0.05    # a contrast ratio has to drop by more than this to count
MAX_FILE = 2_000_000


def check_policy(p):
    if not isinstance(p, dict) or set(p) != set(POLICY) or p["block_at"] not in LEVELS or not isinstance(p["focus"], bool):
        raise ValueError("a policy has block_at (critical, serious or moderate) and focus (true or false)")
    return dict(p)


def head_of(web, edits):
    """The site after a pull request. Each edit replaces one exact piece of source, once; when the
    piece is gone, main has moved and the pull request has a conflict."""
    head = F.copy(web)
    for e in edits:
        src = head["css"] if e["file"] == "css" else head["pages"].get(e["file"])
        if src is None or not e["before"] or e["before"] not in src:
            raise ValueError(f"{'site.css' if e['file'] == 'css' else e['file']} changed on main")
        src = src.replace(e["before"], e["after"], 1)
        if e["file"] == "css":
            head["css"] = src
        else:
            head["pages"][e["file"]] = src
    return head


def words(s):
    return set(re.findall(r"[a-z0-9-]+", s.lower()))


def alike(a, b):
    x, y = words(a["snippet"] + " " + a["evidence"]), words(b["snippet"] + " " + b["evidence"])
    return len(x & y) / len(x | y) if x | y else 1.0


def component(f, root):
    """Where to fix it: a stylesheet rule, a shared landmark, or the page itself."""
    if f.get("css"):
        return "site.css " + f["css"]
    node = next((n for n in root.walk() if n.idx == f["node"]), None)
    for a in ([node] + list(node.ancestors())) if node else []:
        if a.tag in ("header", "footer"):
            return a.tag.capitalize()
    return f["path"]


def _dropped(now, old):
    return now["rule"] == "color-contrast" and old["ratio"] / old["need"] - now["ratio"] / now["need"] > WORSE / now["need"]


def match(before, after):
    """Pairs every finding after the change with the one it was before. Returns (new, worse, carried, gone)."""
    left = list(range(len(before)))
    worse, carried = [], []
    by_key = {}
    for i in left:
        by_key.setdefault(A.key(before[i]), []).append(i)
    rest = []
    used = set()
    for f in after:
        pool = by_key.get(A.key(f), [])
        if pool:
            i = pool.pop(0)
            used.add(i)
            (worse if _dropped(f, before[i]) else carried).append((f, before[i]))
        else:
            rest.append(f)
    left = [i for i in left if i not in used]
    pairs = sorted(((-alike(before[i], f), k, i) for k, f in enumerate(rest) for i in left
                    if before[i]["rule"] == f["rule"] and before[i]["path"] == f["path"]))
    done = set()
    for neg, k, i in pairs:
        if -neg < SAME or k in done or i in used:
            continue
        done.add(k)
        used.add(i)
        (worse if _dropped(rest[k], before[i]) else carried).append((rest[k], before[i]))
    new = [f for k, f in enumerate(rest) if k not in done]
    return new, worse, carried, [before[i] for i in range(len(before)) if i not in used]


def group(findings, roots, status, was=None):
    out = {}
    for n, f in enumerate(findings):
        comp = component(f, roots[f["path"]])
        k = (f["rule"], f["sig"], comp)
        g = out.setdefault(k, {"status": status, "rule": f["rule"], "sig": f["sig"], "component": comp, "title": R.RULES[f["rule"]][3],
                               "impact": f["impact"], "sc": f["sc"], "people": f["people"], "pages": [], "count": 0,
                               "evidence": f["evidence"], "was": was[n]["evidence"] if was else None, "node": f["node"], "path": f["path"]})
        g["count"] += 1
        if f["path"] not in g["pages"]:
            g["pages"].append(f["path"])
    return list(out.values())


def focus_changes(contracts, base_roots, head_roots, base_css, head_css):
    """Differences from the expected order that the pull request adds."""
    out = []
    for path, expected in contracts.items():
        if path not in head_roots:
            continue
        old = {(d["kind"], d["key"]) for d in focus.compare(expected, base_roots[path], base_css)} if path in base_roots else set()
        bad = [d for d in focus.compare(expected, head_roots[path], head_css)
               if d["kind"] != "extra" and (d["kind"], d["key"]) not in old]
        if bad:
            out.append({"path": path, "changes": bad})
    return out


def steps_worse(before, after):
    rank = {"ok": 0, "friction": 1, "hard": 2, "blocked": 3}
    return [{"path": b["path"], "step": b["label"], "who": who, "from": b["people"][who]["status"], "to": a["people"][who]["status"]}
            for b, a in zip(before, after) for who in b["people"] if rank[a["people"][who]["status"]] != rank[b["people"][who]["status"]]]


def suggestion(item, f, web):
    """A change to one file that clears this item, or None. The caller proves it."""
    if item["rule"] == "color-contrast" and f.get("css"):
        m = re.search(re.escape(f["css"]) + r"\{[^}]*\}", web["css"])
        if not m or not re.search(r"(?<![\w-])color:\s*" + re.escape(f["fg"]), m.group(0), re.I):
            return None
        to = dom.nearest_passing(f["fg"], f["bg"], f["need"])
        if not to:
            return None
        after = re.sub(r"(?<![\w-])color:\s*" + re.escape(f["fg"]), "color:" + to, m.group(0), count=1, flags=re.I)
        return {"file": "css", "before": m.group(0), "after": after, "text": f"Use {to}, the closest colour that reaches {f['need']:g}:1"}
    if item["rule"] == "keyboard":
        src = web["pages"][f["path"]]
        m = re.search(re.escape(f["snippet"]) + r"([^<]*)</(\w+)>", src)
        if not m:
            return None
        tag = "button type=\"button\" "
        after = re.sub(r"^<\w+\s*", "<" + tag, f["snippet"]).rstrip() + m.group(1) + "</button>"
        return {"file": f["path"], "before": m.group(0), "after": after, "text": "Make it a button"}
    return None


def focus_suggestion(path, change, root, web):
    n = next((n for n in root.walk() if n.idx == change["node"]), None)
    if n is None or (R.tabindex(n) or 0) <= 0:
        return None
    after = re.sub(r"\s+tabindex\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", n.raw)
    return {"file": path, "before": n.raw, "after": after, "text": "Remove tabindex, so it follows the page"}


def proved(fix, web, before, after_n):
    """A suggestion is only offered when a re-audit of the patched head has fewer findings and no new ones."""
    try:
        patched = head_of(web, [fix])
    except ValueError:
        return False
    fs, _ = A.run_site(patched)
    new, worse, _, _ = match(before, fs)
    return not new and not worse and len(fs) <= after_n


def evaluate(web, edits, policy=None, contracts=None, covered=()):
    """The verdict on one pull request: conflict, fail or pass, with everything it rests on.
    `covered` holds the (rule, sig) of exceptions in force today."""
    policy = policy or POLICY
    try:
        head = head_of(web, edits)
    except ValueError as e:
        return {"verdict": "conflict", "why": str(e), "items": [], "focus": [], "fixed": [], "carried": 0, "journey": [], "blocking": 0}
    return compare(web, head, policy, contracts or {}, covered)


def compare(web, head, policy, contracts, covered=()):
    base, base_roots = A.run_site(web)
    after, roots = A.run_site(head)
    new, worse, carried, gone = match(base, after)
    items = group(new, roots, "new") + group([w[0] for w in worse], roots, "worse", [w[1] for w in worse])
    covered = {tuple(c) for c in covered}
    limit = R.IMPACT_RANK[policy["block_at"]]
    by_place = {(f["rule"], f["sig"], f["path"], f["node"]): f for f in after}
    for it in items:
        it["excepted"] = (it["rule"], it["sig"]) in covered
        it["blocks"] = R.IMPACT_RANK[it["impact"]] >= limit and not it["excepted"]
        fix = suggestion(it, by_place[(it["rule"], it["sig"], it["path"], it["node"])], head)
        it["suggestion"] = fix if fix and proved(fix, head, after, len(after) - 1) else None
    items.sort(key=lambda i: (not i["blocks"], -R.IMPACT_RANK[i["impact"]], i["component"], i["rule"]))
    order = focus_changes(contracts, base_roots, roots, web["css"], head["css"])
    for o in order:
        o["blocks"] = policy["focus"]
        fix = next((x for x in (focus_suggestion(o["path"], c, roots[o["path"]], head) for c in o["changes"]) if x), None)
        o["suggestion"] = fix if fix and proved(fix, head, after, len(after)) else None
    blocking = sum(i["blocks"] for i in items) + sum(o["blocks"] for o in order)
    return {"verdict": "fail" if blocking else "pass", "why": None, "items": items, "focus": order,
            "fixed": group(gone, base_roots, "fixed"), "carried": len(carried), "blocking": blocking,
            "journey": steps_worse(A.journey(base), A.journey(after)), "score": [A.score(base), A.score(after)]}


# --- the gate on a real repository ----------------------------------------------------------------

def load_dir(folder):
    """A built site from disk: every .html file is a page, every .css file is joined in name order.
    Links that lead outside the folder are not followed."""
    root = Path(folder).resolve()
    if not root.is_dir():
        raise ValueError(f"{folder} isn't a folder")
    pages, css = {}, []
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ("node_modules", ".git"))
        for name in sorted(files):
            p = Path(base) / name
            if p.suffix.lower() not in (".html", ".htm", ".css") or root not in p.resolve().parents:
                continue
            if p.stat().st_size > MAX_FILE:
                raise ValueError(f"{p.relative_to(root)} is larger than {MAX_FILE:,} bytes")
            text = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix.lower() == ".css":
                css.append(text)
                continue
            rel = "/" + p.relative_to(root).with_suffix("").as_posix()
            rel = re.sub(r"(^|/)index$", "", rel) or "/"
            pages[rel if rel not in pages else "/" + p.relative_to(root).as_posix()] = text  # about.html next to about/index.html
    if not pages:
        raise ValueError(f"no .html files in {folder}")
    return {"pages": pages, "css": "\n".join(css)}


def _md(s):
    """Text from a page inside a Markdown comment: no links, mentions, HTML or table breaks."""
    s = re.sub(r"\s+", " ", str(s))[:160]
    return re.sub(r"([\\`*_{}\[\]()#|!~<>&@])", lambda m: f"&#{ord(m.group(1))};", s)


def markdown(r):
    """The comment on the pull request."""
    if r["verdict"] == "conflict":
        return f"### Accessibility: conflict\n\n{_md(r['why'])}\n"
    out = [f"### Accessibility: {'blocked' if r['verdict'] == 'fail' else 'passed'}", ""]
    if r["items"]:
        out += ["| | Component | Barrier | Pages | Evidence |", "|---|---|---|---|---|"]
        for i in r["items"]:
            state = "blocks" if i["blocks"] else "excepted" if i["excepted"] else "note"
            out.append(f"| {state} | {_md(i['component'])} | {i['title']} (WCAG {i['sc']}, {i['impact']}, {i['status']}) | {len(i['pages'])} | {_md(i['evidence'])} |")
        out.append("")
    for o in r["focus"]:
        for c in o["changes"]:
            what = "is no longer reached" if c["kind"] == "missing" else f"should come after {_md(c['after'])}" if c["after"] else "should come first"
            out.append(f"- Focus order on {_md(o['path'])}: {_md(c['label'])} {what}")
    if r["focus"]:
        out.append("")
    out.append(f"{len(r['fixed'])} cleared, {r['carried']} already there, score {r['score'][0]} to {r['score'][1]}.")
    return "\n".join(out) + "\n"
