"""A small DOM and stylesheet model, enough to decide accessibility rules in code: every element keeps
its exact start tag from the source (so a fix can replace it and a template fault is recognised
on every page it appears), its attributes, its text and its computed colours."""
import re
from html.parser import HTMLParser

VOID = {"meta", "link", "img", "input", "br", "hr", "source", "track", "area", "col", "wbr", "base", "embed", "param"}
MAX_DEPTH = 256  # like browsers, elements nested deeper than this are attached at the limit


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
        self.cur, self.n, self.depth = self.root, 0, 0

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.get_starttag_text(), self.cur, self.getpos()[0])
        self.n += 1
        node.idx = self.n
        self.cur.children.append(node)
        if tag not in VOID and self.depth < MAX_DEPTH:
            self.cur = node
            self.depth += 1

    def handle_startendtag(self, tag, attrs):
        # HTML ignores the slash on anything but void and SVG elements; closing here suits both
        before, depth = self.cur, self.depth
        self.handle_starttag(tag, attrs)
        self.cur, self.depth = before, depth

    def handle_endtag(self, tag):
        n, up = self.cur, 1
        while n is not None and n.tag != tag:
            n, up = n.parent, up + 1
        if n is not None and n.parent is not None:
            self.cur = n.parent
            self.depth -= up

    def handle_data(self, data):
        self.cur.text += data


def parse(html):
    b = _Builder()
    b.feed(html)
    return b.root


# --- stylesheet ---------------------------------------------------------------------------------

UA_SIZE = {"h1": 2.0, "h2": 1.5, "h3": 1.17, "h5": 0.83, "h6": 0.67, "small": 0.8333}
UA_BOLD = {"h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "th"}
SIZE_WORDS = {"xx-small": 9, "x-small": 10, "small": 13, "medium": 16, "large": 18, "x-large": 24, "xx-large": 32}
UNSET = {"inherit", "initial", "unset", "revert", "transparent", "none", ""}


class Props(dict):
    """The declarations of one rule. `important` ones are kept as a rule of their own."""
    important = False


def _blocks(css):
    """(prelude, body) for every top-level block, with balanced braces, so an @media block is one item."""
    out, depth, start, pre = [], 0, 0, ""
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                pre, start = css[start:i], i + 1
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                out.append((pre.strip(), css[start:i]))
                start = i + 1
        elif ch == ";" and depth == 0:
            start = i + 1  # @import and @charset end here
    return out


def parse_css(css):
    """Style rules in source order. Conditional blocks (@media, @supports, @font-face...) are left
    out: a rule that only applies sometimes can't decide whether the page passes."""
    rules, names = [], {}
    for sel, body in _blocks(re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        if sel.startswith("@"):
            continue
        normal, strong = Props(), Props()
        strong.important = True
        for decl in body.split(";"):
            if ":" not in decl:
                continue
            k, v = decl.split(":", 1)
            k, v = k.strip().lower(), v.strip()
            if k == "background-color":
                k = "background"
            m = re.search(r"\s*!\s*important$", v, re.I)
            (strong if m else normal)[k] = v[:m.start()] if m else v
        for s in sel.split(","):
            s = " ".join(s.replace(">", " > ").split())
            if s in (":root", "html"):
                names.update({k: v for k, v in normal.items() if k.startswith("--")})
            if normal or not strong:
                rules.append((s, normal))
            if strong:
                rules.append((s, strong))
    if names:
        for _, props in rules:
            for k, v in props.items():
                for _ in range(5):
                    if "var(" not in v:
                        break
                    v = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^()]*))?\)", lambda m: names.get(m.group(1), m.group(2) or "none"), v)
                props[k] = v
    return rules


SIMPLE = re.compile(r"([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)")
PART = re.compile(r"([.#])([\w-]+)|\[([\w-]+)(?:=[\"']?([^\"'\]]*)[\"']?)?\]")


def _matches(node, simple):
    """Matches a compound selector: tag, #id, .class and [attr=value]. Anything else matches nothing."""
    m = SIMPLE.fullmatch(simple)
    if not m or not simple:
        return False
    if m.group(1) and m.group(1) != "*" and node.tag != m.group(1).lower():
        return False
    for kind, name, attr, val in PART.findall(m.group(2) or ""):
        if kind == ".":
            ok = name in node.classes()
        elif kind == "#":
            ok = node.attrs.get("id") == name
        else:
            ok = attr in node.attrs and (not val or node.attrs[attr] == val)
        if not ok:
            return False
    return True


def selector_matches(node, sel):
    parts = sel.split()
    if not parts or not _matches(node, parts[-1]):
        return False
    anc, i = list(node.ancestors()), len(parts) - 2
    while i >= 0:
        if parts[i] == ">":
            i -= 1
            if i < 0 or not anc or not _matches(anc[0], parts[i]):
                return False
        else:
            while anc and not _matches(anc[0], parts[i]):
                anc.pop(0)
            if not anc:
                return False
        anc.pop(0)
        i -= 1
    return True


def specificity(sel):
    return (len(re.findall(r"#[\w-]+", sel)), len(re.findall(r"\.[\w-]+|\[", sel)), len(re.findall(r"(?:^|[\s>])[a-zA-Z]", sel)))


def own_style(node, rules):
    """This element's declarations after the cascade: importance, then specificity, then order."""
    hits = [((props.important if isinstance(props, Props) else False), specificity(sel), i, sel, props)
            for i, (sel, props) in enumerate(rules) if ":" not in sel and selector_matches(node, sel)]
    out = {}
    for _, _, _, sel, props in sorted((h for h in hits if not h[0]), key=lambda h: h[:3]):
        out.update({k: (v, sel) for k, v in props.items()})
    for decl in (node.get("style") or "").split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            k = "background" if k.strip().lower() == "background-color" else k.strip().lower()
            out[k] = (v.strip(), "style attribute")
    for _, _, _, sel, props in sorted((h for h in hits if h[0]), key=lambda h: h[:3]):
        out.update({k: (v, sel) for k, v in props.items()})
    return out


def _size(value, parent):
    v = value.strip().lower()
    if v in SIZE_WORDS:
        return float(SIZE_WORDS[v])
    m = re.fullmatch(r"(\d*\.?\d+)(px|rem|em|%|pt)", v)
    if not m:
        return parent
    n = float(m.group(1))
    return {"px": n, "rem": n * 16, "em": n * parent, "%": n * parent / 100, "pt": n * 4 / 3}[m.group(2)]


def _weight(value, parent):
    v = value.strip().lower()
    return {"bold": 700, "normal": 400, "bolder": 700, "lighter": 400}.get(v) or (int(v) if re.fullmatch(r"\d{1,4}", v) else parent)


def computed(node, rules):
    """Colour, background, size and weight as a browser would compute them for this element's text,
    with the selector each colour came from. A colour this model can't resolve (an image, a
    gradient, transparency) is None: undecided, never guessed."""
    chain = [node] + [a for a in node.ancestors() if a.tag != "#root"]
    styles = [own_style(n, rules) for n in chain]
    size, weight = 16.0, 400
    for n, st in zip(reversed(chain), reversed(styles)):
        size *= UA_SIZE.get(n.tag, 1.0)
        if n.tag in UA_BOLD:
            weight = 700
        if "font-size" in st:
            size = _size(st["font-size"][0], size / UA_SIZE.get(n.tag, 1.0))
        if "font-weight" in st:
            weight = _weight(st["font-weight"][0], weight)

    def first(prop, default):
        for st in styles:
            if prop in st and st[prop][0].strip().lower() not in UNSET:
                return (parse_colour(st[prop][0]), st[prop][1])
        return (default, "browser default")
    return {"color": first("color", "#000000"), "background": first("background", "#ffffff"), "size": size, "weight": weight}


def rendered(node, rules):
    for n in [node] + list(node.ancestors()):
        if "hidden" in n.attrs or own_style(n, rules).get("display", ("",))[0].strip() == "none":
            return False
    return True


def pseudo_rules(rules, pseudo):
    return [(s, p) for s, p in rules if s.endswith(":" + pseudo)]


# --- colour -------------------------------------------------------------------------------------

HEX6 = re.compile(r"#[0-9a-fA-F]{6}")
NAMED = {"black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#008000", "blue": "#0000ff", "gray": "#808080",
         "grey": "#808080", "silver": "#c0c0c0", "navy": "#000080", "teal": "#008080", "maroon": "#800000", "orange": "#ffa500",
         "yellow": "#ffff00", "purple": "#800080", "lightgray": "#d3d3d3", "lightgrey": "#d3d3d3", "darkgray": "#a9a9a9",
         "darkgrey": "#a9a9a9", "dimgray": "#696969", "dimgrey": "#696969", "whitesmoke": "#f5f5f5"}


def parse_colour(v):
    """An opaque CSS colour as #rrggbb, or None when it can't be known from the stylesheet alone."""
    v = v.strip().lower()
    if v in NAMED:
        return NAMED[v]
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return v
    m = re.fullmatch(r"rgba?\(\s*(\d{1,3})[\s,]+(\d{1,3})[\s,]+(\d{1,3})\s*(?:[,/]\s*(1|1\.0+|100%)\s*)?\)", v)
    if m:
        return rgb_hex(tuple(int(x) for x in m.groups()[:3]))
    return None


def valid_hex(v):
    """A colour a person typed or an API sent: exactly #rrggbb, nothing that could carry other CSS."""
    if not isinstance(v, str) or not HEX6.fullmatch(v):
        raise ValueError("a colour is written as # and six hex digits")
    return v.lower()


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
