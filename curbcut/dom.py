"""A small DOM and stylesheet model, enough to decide accessibility rules in code: every element keeps
its exact start tag from the source (so a fix can replace it and a template fault is recognised
on every page it appears), its attributes, its text and its computed colours."""
import re
from html.parser import HTMLParser

VOID = {"meta", "link", "img", "input", "br", "hr", "source", "track", "area", "col", "wbr"}


class Node:
    def __init__(self, tag, attrs, raw, parent, line):
        self.tag, self.attrs, self.raw, self.parent, self.line = tag, dict(attrs), raw, parent, line
        self.children, self.text = [], ""
        self.idx = 0

    def get(self, k, d=None):
        v = self.attrs.get(k, d)
        return d if v is None and d is not None else v

    def classes(self):
        return (self.attrs.get("class") or "").split()

    def ancestors(self):
        n = self.parent
        while n is not None:
            yield n
            n = n.parent

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def all_text(self):
        return " ".join(" ".join([self.text] + [c.all_text() for c in self.children]).split())


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {}, "", None, 0)
        self.cur, self.n = self.root, 0

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.get_starttag_text(), self.cur, self.getpos()[0])
        self.n += 1
        node.idx = self.n
        self.cur.children.append(node)
        if tag not in VOID:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.cur = self.cur.parent

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.text += data


def parse(html):
    b = _Builder()
    b.feed(html)
    return b.root


# --- stylesheet ---------------------------------------------------------------------------------

def parse_css(css):
    rules = []
    for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", css):
        props = {}
        for decl in body.split(";"):
            if ":" in decl:
                k, v = decl.split(":", 1)
                props[k.strip()] = v.strip()
        for s in sel.split(","):
            rules.append((s.strip(), props))
    return rules


def _matches(node, simple):
    """Matches a simple selector: tag, .class or tag.class (no pseudo-classes)."""
    m = re.fullmatch(r"([a-z0-9]*)((?:\.[\w-]+)*)", simple)
    if not m:
        return False
    tag, cls = m.group(1), [c for c in m.group(2).split(".") if c]
    return (not tag or node.tag == tag) and all(c in node.classes() for c in cls)


def selector_matches(node, sel):
    parts = sel.split()
    if not parts or not _matches(node, parts[-1]):
        return False
    anc = list(node.ancestors())
    for p in reversed(parts[:-1]):
        while anc and not _matches(anc[0], p):
            anc.pop(0)
        if not anc:
            return False
        anc.pop(0)
    return True


def own_style(node, rules):
    out = {}
    for sel, props in rules:
        if ":" not in sel and selector_matches(node, sel):
            out.update({k: (v, sel) for k, v in props.items()})
    return out


def computed(node, rules):
    """Colour, background, size and weight as a browser would compute them for this element's text,
    with the selector each one came from."""
    st = own_style(node, rules)
    res = {"color": st.get("color"), "background": st.get("background"), "font-size": st.get("font-size"),
           "font-weight": st.get("font-weight")}
    for a in node.ancestors():
        ast = own_style(a, rules)
        for k in ("color", "font-size", "font-weight"):
            if res[k] is None and k in ast:
                res[k] = ast[k]
        if res["background"] is None and "background" in ast:
            res["background"] = ast["background"]
    res["color"] = res["color"] or ("#000000", "browser default")
    res["background"] = res["background"] or ("#ffffff", "browser default")
    res["font-size"] = res["font-size"] or ("16px", "browser default")
    res["font-weight"] = res["font-weight"] or ("400", "browser default")
    return res


def pseudo_rules(rules, pseudo):
    return [(s, p) for s, p in rules if s.endswith(":" + pseudo)]


# --- colour -------------------------------------------------------------------------------------

def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def luminance(h):
    def ch(c):
        c = c / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in hex_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def large_text(size_px, weight):
    return size_px >= 24 or (size_px >= 18.66 and int(weight) >= 700)


def nearest_passing(fg, bg, target):
    """The smallest change to the text colour that reaches the target ratio: mix it towards black
    or white, whichever gets there with less change, keeping the hue as far as possible."""
    best = None
    for end in ((0, 0, 0), (255, 255, 255)):
        f = hex_rgb(fg)
        for step in range(1, 101):
            t = step / 100
            cand = rgb_hex(tuple(f[i] + (end[i] - f[i]) * t for i in range(3)))
            if contrast(cand, bg) >= target:
                if best is None or t < best[1]:
                    best = (cand, t)
                break
    return best[0] if best else None
