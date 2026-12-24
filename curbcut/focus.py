"""Focus order as a contract. The accessibility lead records the order Tab should visit on a page;
every audit and every pull request is compared with it. A stop is identified by what it is (its field
name, address or text), not by its position or its accessible name, so a relabelled control is still
the same stop. The smallest set of stops that has to move is reported, not everything after it."""
import re

from . import dom, rules as R

AREAS = {"header": "header", "footer": "footer", "nav": "nav"}


def _identity(n):
    for a in ("name", "id", "href", "onclick"):
        if (n.get(a) or "").strip():
            return f"{a}:{n.get(a).strip()}"
    text = n.all_text()
    return f"text:{text}" if text else f"unnamed:{n.tag}"


def stops(root, css):
    """(stops in Tab order, mouse-only controls), each with a stable key."""
    rules_css = dom.sheet(root, css)
    seen, on, off = {}, [], []
    order = sorted(root.walk(), key=lambda n: max(R.tabindex(n) or 0, 0) or 1 << 20)
    for n in order:
        reach = R.focusable(n)
        dead = not reach and n.get("onclick") is not None and n.tag not in R.NATIVE | R.DELEGATES and R.tabindex(n) is None
        if not (reach or dead) or not dom.rendered(n, rules_css):
            continue
        area = next((AREAS[a.tag] for a in n.ancestors() if a.tag in AREAS), "main")
        key = f"{area}/{_identity(n)}"
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            key += f"~{seen[key]}"
        name = R.accessible_name(n, root) or (n.get("placeholder") or "").strip() or re.sub(r"^\w+:", "", _identity(n))
        (on if reach else off).append({"key": key, "node": n.idx, "label": name})
    return on, off


def record(root, css):
    """The order as it is now, to save as the expected one."""
    return [{"key": s["key"], "label": s["label"]} for s in stops(root, css)[0]]


def _keep(seq):
    """Longest increasing run: the stops that can stay where they are."""
    best, prev = [1] * len(seq), [-1] * len(seq)
    for i in range(len(seq)):
        for j in range(i):
            if seq[j] < seq[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    if not seq:
        return set()
    i = max(range(len(seq)), key=lambda k: (best[k], -k))
    keep = set()
    while i >= 0:
        keep.add(i)
        i = prev[i]
    return keep


def compare(expected, root, css):
    """What differs from the expected order: stops out of place, never reached, or not expected."""
    on, off = stops(root, css)
    want = {s["key"]: i for i, s in enumerate(expected)}
    here = {s["key"] for s in on}
    dead = {s["key"]: s for s in off}
    common = [s for s in on if s["key"] in want]
    keep = _keep([want[s["key"]] for s in common])
    out = []
    for i, s in enumerate(common):
        if i not in keep:
            at = want[s["key"]]
            after = expected[at - 1]["label"] if at else None
            out.append({"kind": "moved", "key": s["key"], "node": s["node"], "label": s["label"], "after": after})
    for s in expected:
        if s["key"] not in here:
            d = dead.get(s["key"])
            out.append({"kind": "missing", "key": s["key"], "node": d["node"] if d else 0, "label": s["label"], "after": None})
    for s in on:
        if s["key"] not in want:
            out.append({"kind": "extra", "key": s["key"], "node": s["node"], "label": s["label"], "after": None})
    return out


def check_contract(expected):
    """A contract that came from outside: a list of distinct stops, nothing else."""
    if not isinstance(expected, list) or not 0 < len(expected) <= 200:
        raise ValueError("an expected order lists 1 to 200 stops")
    keys = []
    for s in expected:
        if not isinstance(s, dict) or not all(isinstance(s.get(k), str) and 0 < len(s[k]) <= 300 for k in ("key", "label")):
            raise ValueError("each stop needs a key and a label")
        keys.append(s["key"])
    if len(set(keys)) != len(keys):
        raise ValueError("a stop is listed twice")
    return [{"key": s["key"], "label": s["label"]} for s in expected]
