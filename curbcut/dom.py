"""A small DOM and stylesheet model, enough to decide accessibility rules in code: every element keeps
its exact start tag from the source (so a fix can replace it and a template fault is recognised
on every page it appears), its attributes, its text and its computed colours. Markup is read the way
a browser reads it: end tags people leave out are implied, and scripts, templates and noscript
content are not part of the page. web/core.js has the same reader."""
import functools
import html as _html
import re
from html.entities import name2codepoint

VOID = {"meta", "link", "img", "input", "br", "hr", "source", "track", "area", "col", "wbr", "base", "embed", "param"}
RAW = {"script", "style", "template", "noscript", "iframe", "noembed", "noframes", "xmp"}  # their content is not markup on the page
RCDATA = {"title", "textarea"}  # text only, with entities
SILENT = RAW | {"option", "title"}
ENDS_P = set("address article aside blockquote details dialog div dl fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 "
             "header hgroup hr main menu nav ol p pre section table ul".split())
TABLE = {"table", "thead", "tbody", "tfoot", "tr", "td", "th", "caption"}
CELL = {"td", "th", "caption"}
MAX_DEPTH = 256  # like browsers, elements nested deeper than this are attached at the limit

TAG = re.compile(r"<([a-zA-Z][^\s/>]*)((?:[^>=]+|=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)?)*)")
END = re.compile(r"</([a-zA-Z][^\s/>]*)[^>]*>")
ATTR = re.compile(r"([^\s/>=][^\s/>=]*)(?:\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]*))?")
ENTITY = re.compile(r"&(?:#([0-9]+)|#[xX]([0-9a-fA-F]+)|([a-zA-Z][a-zA-Z0-9]*));")
CLOSE = {t: re.compile(rf"</{t}(?=[\s/>])", re.I | re.A) for t in RAW | RCDATA}


def unescape(s):
    """Character references with their semicolon; an unknown name stays as it was typed."""
    return ENTITY.sub(lambda m: m.group(0) if m.group(3) and m.group(3) not in name2codepoint and m.group(3) != "apos"
                      else _html.unescape(m.group(0)), s) if "&" in s else s


class Node:
    def __init__(self, tag, attrs, raw, parent, at=0):
        self.tag, self.attrs, self.raw, self.parent, self.at = tag, attrs, raw, parent, at
        self.children, self._text = [], []
        self.idx = 0

    @property
    def text(self):
        if len(self._text) > 1:
            self._text = ["".join(self._text)]
        return self._text[0] if self._text else ""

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
        return " ".join(" ".join([self.text] + [c.all_text() for c in self.children if c.tag not in RAW]).split())


def _implied(cur, tag):
    """The open element that the start of `tag` ends by itself (a <li> ends the last <li>), or None."""
    def up(find, stop):
        n = cur
        while n is not None and n.tag not in stop:
            if n.tag in find:
                return n
            n = n.parent
        return None
    if tag == "li":
        hit = up({"li"}, {"ul", "ol", "menu"} | CELL)
    elif tag in ("dt", "dd"):
        hit = up({"dt", "dd"}, {"dl"} | CELL)
    elif tag in ("option", "optgroup"):
        hit = up({"option"} if tag == "option" else {"option", "optgroup"}, {"select", "datalist"})
        if tag == "optgroup" and hit is not None and hit.parent.tag == "optgroup":
            hit = hit.parent
    elif tag in ("td", "th"):
        hit = up({"td", "th"}, {"tr", "table"})
    elif tag == "tr":
        hit = up({"tr"}, {"table"})
    elif tag in ("thead", "tbody", "tfoot"):
        hit = up({"thead", "tbody", "tfoot"}, {"table"})
        if hit is None:
            hit = up({"tr"}, {"table"})
    elif tag in ("a", "button"):
        hit = up({tag}, CELL)
    else:
        hit = None
    if hit is None and tag in ENDS_P:
        hit = up({"p"}, CELL | {"button", "table", "object", "svg"})
    return hit


def parse(html):
    root = Node("#root", {}, "", None)
    cur, n, depth, i, size, foreign = root, 0, 0, 0, len(html), None
    if html[:1] == "\ufeff":
        i = 1
    while i < size:
        lt = html.find("<", i)
        if lt < 0:
            cur._text.append(unescape(html[i:]))
            break
        if lt > i:
            cur._text.append(unescape(html[i:lt]))
        i = lt
        if html.startswith("<!--", i):
            if html.startswith(("<!-->", "<!--->"), i):
                i = html.find(">", i) + 1
                continue
            e = html.find("-->", i + 4)
            i = size if e < 0 else e + 3
            continue
        nxt = html[i + 1:i + 2]
        if nxt in ("!", "?") or (nxt == "/" and not re.match(r"[a-zA-Z]", html[i + 2:i + 3])):
            e = html.find(">", i)
            i = size if e < 0 else e + 1
            continue
        if nxt == "/":
            m = END.match(html, i)
            if not m:
                break
            i, tag = m.end(), m.group(1).lower()
            x, up = cur, 1
            leaves = False
            while x is not None and x.tag != tag:
                leaves = leaves or x is foreign
                if x.tag in CELL and tag not in TABLE:
                    x = None  # a stray end tag in a cell can't close what is around the table
                    break
                x, up = x.parent, up + 1
            if x is not None and x.parent is not None:
                cur, depth = x.parent, depth - up
                if leaves or foreign is x:
                    foreign = None
            continue
        m = TAG.match(html, i)
        if not m:
            cur._text.append("<")
            i += 1
            continue
        if html[m.end():m.end() + 1] != ">":
            break  # the page ends inside a tag
        i, tag, body = m.end() + 1, m.group(1).lower(), m.group(2)
        attrs = {}
        for a in ATTR.finditer(body):
            k, v = a.group(1).lower(), a.group(2)
            if k not in attrs:  # the first one counts, as in browsers
                attrs[k] = v if v is None else unescape(v[1:-1] if v[:1] in ("'", '"') and v[-1:] == v[:1] and len(v) > 1 else v)
        shut = None if foreign else _implied(cur, tag)
        if shut is not None:
            while cur is not shut:
                cur, depth = cur.parent, depth - 1
            cur, depth = cur.parent, depth - 1
        node = Node(tag, attrs, html[lt:i], cur, lt)
        n += 1
        node.idx = n
        cur.children.append(node)
        if not foreign and tag in CLOSE:
            m = CLOSE[tag].search(html, i)
            end = m.start() if m else size
            node._text = [unescape(html[i:end]) if tag in RCDATA else html[i:end]]
            e = html.find(">", end)
            i = size if e < 0 else e + 1
            continue
        closed = tag in VOID or ((foreign or tag in ("svg", "math")) and body.rstrip().endswith("/"))
        if not closed and depth < MAX_DEPTH:
            cur, depth = node, depth + 1
            if tag in ("svg", "math") and not foreign:
                foreign = node
    return root


# --- stylesheet ---------------------------------------------------------------------------------

UA_SIZE = {"h1": 2.0, "h2": 1.5, "h3": 1.17, "h5": 0.83, "h6": 0.67, "small": 0.8333}
UA_BOLD = {"h1", "h2", "h3", "h4", "h5", "h6", "b", "strong", "th"}
SIZE_WORDS = {"xx-small": 9, "x-small": 10, "small": 13, "medium": 16, "large": 18, "x-large": 24, "xx-large": 32}
UNSET = {"inherit", "initial", "unset", "revert", "currentcolor", ""}


TOKEN = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|[{};]", re.S)


class Props(dict):
    """The declarations of one rule. `important` ones are kept as a rule of their own."""
    important = False


def _blocks(css):
    """(prelude, body, start, end) for every top-level block, with balanced braces, so an @media block
    is one item. A brace inside quotes (content:"}") is text."""
    out, depth, start, first, pre = [], 0, 0, 0, ""
    for m in TOKEN.finditer(css):
        ch, i = m.group(0), m.start()
        if ch == "{":
            if depth == 0:
                pre, first, start = css[start:i], start, i + 1
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                out.append((pre.strip(), css[start:i], first + len(pre) - len(pre.lstrip()), i + 1))
                start = i + 1
        elif ch == ";" and depth == 0:
            start = i + 1  # @import and @charset end here
    return out


def _clean(css):
    """Comments blanked out, so every position still points at the source."""
    return re.sub(r"/\*.*?(?:\*/|$)", lambda m: " " * len(m.group(0)), css, flags=re.S)


def selectors(prelude):
    return [" ".join(s.replace(">", " > ").split()) for s in prelude.split(",")]


def _own(body):
    """The block's own declarations, without rules nested in it."""
    while "{" in body:
        cut = re.sub(r"[^;{}]*\{[^{}]*\}?", "", body)
        if cut == body:
            break
        body = cut
    return body


def locate(css, sel, prop):
    """The source text of the last block for this selector that sets `prop`, or None."""
    found = None
    for pre, body, a, b in _blocks(_clean(css)):
        if not pre.startswith("@") and sel in selectors(pre) and re.search(rf"(?<![\w-]){prop}\s*:", _own(body), re.I):
            found = css[a:b]
    return found


def _declare(props, decl):
    """Adds one declaration. A shorthand also sets the longhands the rules look at."""
    k, v = decl.split(":", 1)
    k, v = k.strip().lower(), v.strip()
    if k == "background-color":
        k = "background"
    elif k == "background":
        props["background-image"] = "none"
    elif k == "font":
        size = re.search(r"(?:^|\s)(\d*\.?\d+(?:px|rem|em|%|pt)|(?:xx?-)?(?:small|large)|medium)(?=[\s/]|$)", v, re.I)
        if size:
            heavy = re.search(r"(?:^|\s)(bold|bolder|[1-9]00)\s", v[:size.start(1)] + " ", re.I)
            props["font-size"], props["font-weight"] = size.group(1), heavy.group(1) if heavy else "normal"
    props[k] = v


def parse_css(css):
    """Style rules in source order. Conditional blocks (@media, @supports, @font-face...) are left
    out: a rule that only applies sometimes can't decide whether the page passes."""
    rules, names = [], {}
    for sel, body, _, _ in _blocks(_clean(css)):
        if sel.startswith("@"):
            continue
        normal, strong = Props(), Props()
        strong.important = True
        for decl in _own(body).split(";"):
            if ":" not in decl:
                continue
            m = re.search(r"\s*!\s*important\s*$", decl, re.I)
            _declare(strong if m else normal, decl[:m.start()] if m else decl)
        for s in selectors(sel):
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


class Rules(list):
    """Rules filed by the last part of their selector, so an element is only tested against rules that can match it."""

    def near(self, node):
        if not hasattr(self, "_filed"):
            self._filed = {}
            for i, (sel, props) in enumerate(self):
                m = SIMPLE.fullmatch(sel.split()[-1]) if sel.split() and ":" not in sel else None
                if m:
                    names = [a + b for a, b, _ in PART.findall(m.group(2) or "") if a]
                    tag = (m.group(1) or "*").lower()
                    self._filed.setdefault(next((n for n in names if n[0] == "#"), names[0] if names else tag), []).append((i, sel, props))
        keys = {"*", node.tag, "#" + (node.attrs.get("id") or "")} | {"." + c for c in node.classes()}
        return [r for k in keys for r in self._filed.get(k, ())]


@functools.lru_cache(maxsize=16)
def _rules(css):
    return Rules(parse_css(css))


def sheet(root, css):
    """The rules that apply to one page: the stylesheet and then the page's own <style> elements."""
    if getattr(root, "_sheet", None) is None or root._sheet[0] != css:
        own = [n.text for n in root.walk() if n.tag == "style" and (n.get("media") or "all").strip().lower() in ("all", "screen", "")]
        root._sheet = (css, _rules("\n".join([css] + own)))
    return root._sheet[1]


SIMPLE = re.compile(r"([a-zA-Z][a-zA-Z0-9-]*|\*)?((?:[.#][\w-]+|\[[^\]]+\])*)")
PART = re.compile(r"([.#])([\w-]+)|\[([^\]]*)\]")
TEST = re.compile(r"\s*([\w-]+)\s*(?:([~|^$*]?=)\s*(?:\"([^\"]*)\"|'([^']*)'|([\w-]+))\s*)?")


def _attr(node, test):
    """One [attribute] test. One this model doesn't know matches nothing."""
    m = TEST.fullmatch(test)
    if not m or m.group(1).lower() not in node.attrs:
        return False
    if not m.group(2):
        return True
    have, op = node.attrs[m.group(1).lower()] or "", m.group(2)
    want = next(g for g in m.groups()[2:] if g is not None)
    if op == "=":
        return have == want
    if op == "|=":
        return have == want or have.startswith(want + "-")
    if op == "~=":
        return want in have.split()
    return bool(want) and (have.startswith(want) if op == "^=" else have.endswith(want) if op == "$=" else want in have)


def _matches(node, simple):
    """Matches a compound selector: tag, #id, .class and [attr=value]. Anything else matches nothing."""
    m = SIMPLE.fullmatch(simple)
    if not m or not simple:
        return False
    if m.group(1) and m.group(1) != "*" and node.tag != m.group(1).lower():
        return False
    for kind, name, test in PART.findall(m.group(2) or ""):
        if kind == ".":
            ok = name in node.classes()
        elif kind == "#":
            ok = node.attrs.get("id") == name
        else:
            ok = _attr(node, test)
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
    sel = re.sub(r"\[[^\]]*\]", "[", sel)
    return (len(re.findall(r"#[\w-]+", sel)), len(re.findall(r"\.[\w-]+|\[", sel)), len(re.findall(r"(?:^|[\s>])[a-zA-Z]", sel)))


def own_style(node, rules):
    """This element's declarations after the cascade: importance, then specificity, then order."""
    kept = getattr(node, "_own", None)
    if kept is None or kept[0] is not rules:
        kept = node._own = (rules, _cascade(node, rules))
    return kept[1]


def _cascade(node, rules):
    hits = [((props.important if isinstance(props, Props) else False), specificity(sel), i, sel, props)
            for i, sel, props in (rules if isinstance(rules, Rules) else Rules(rules)).near(node) if selector_matches(node, sel)]
    out = {}
    for _, _, _, sel, props in sorted((h for h in hits if not h[0]), key=lambda h: h[:3]):
        out.update({k: (v, sel) for k, v in props.items()})
    inline = {}
    for decl in (node.get("style") or "").split(";"):
        if ":" in decl:
            _declare(inline, re.sub(r"\s*!\s*important\s*$", "", decl, flags=re.I))
    out.update({k: (v, "style attribute") for k, v in inline.items()})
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


# what a browser gives these before any stylesheet: links and form controls don't take the text colour around them
UA_COLOR = {"a": "#0000ee", "button": "#000000", "input": "#000000", "select": "#000000", "textarea": "#000000"}
UA_BACK = {"button": "#efefef", "input": "#ffffff", "select": "#ffffff", "textarea": "#ffffff"}
CLEAR = {"transparent", "none"}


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
    fg, bg = ("#000000", "browser default"), ("#ffffff", "browser default")
    for n, st in zip(chain, styles):
        v = st["color"][0].strip().lower() if "color" in st else None
        if v is not None and v not in UNSET:
            fg = (parse_colour(v), st["color"][1])
            break
        if v is None and n.tag in UA_COLOR and (n.tag != "a" or n.get("href") is not None):
            fg = (UA_COLOR[n.tag], "browser default")
            break
    for n, st in zip(chain, styles):
        v = st["background"][0].strip().lower() if "background" in st else None
        if st.get("background-image", ("none",))[0].strip().lower() not in CLEAR | UNSET:
            bg = (None, st["background-image"][1])
            break
        if v is not None and v not in UNSET | CLEAR:
            bg = (parse_colour(v), st["background"][1])
            break
        if v is None and n.tag in UA_BACK:
            bg = (UA_BACK[n.tag], "browser default")
            break
    if any(st.get("opacity", ("1",))[0].strip() not in ("1", "1.0", "100%") for st in styles):
        fg = (None, fg[1])
    return {"color": fg, "background": bg, "size": size, "weight": weight}


def _kept(name):
    """Remembers the answer on each element, so a question about its ancestors is asked once per element."""
    def wrap(fn):
        def ask(node, rules):
            kept = getattr(node, name, None)
            if kept is None or kept[0] is not rules:
                kept = (rules, fn(node, rules))
                setattr(node, name, kept)
            return kept[1]
        return ask
    return wrap


@_kept("_shown")
def _shown(node, rules):
    """(False when it or an ancestor isn't displayed, the visibility it has or inherits)."""
    st, over = own_style(node, rules), _shown(node.parent, rules) if node.parent else (True, None)
    v = st.get("visibility", ("",))[0].strip().lower()
    return (over[0] and "hidden" not in node.attrs and st.get("display", ("",))[0].strip().lower() != "none",
            v if v in ("visible", "hidden", "collapse") else over[1])


def rendered(node, rules):
    there, seen = _shown(node, rules)
    return there and seen in (None, "visible")


def length(value):
    """A length in px, or None when it depends on something else (%, auto, calc)."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)(px|rem|em|pt)?", (value or "").strip().lower())
    if not m or (m.group(2) is None and float(m.group(1))):
        return None
    return float(m.group(1)) * {"px": 1, "rem": 16, "em": 16, "pt": 4 / 3, None: 1}[m.group(2)]


@_kept("_tucked")
def visually_hidden(node, rules):
    """Text that is only there for screen readers."""
    st = own_style(node, rules)
    return bool({"sr-only", "visually-hidden", "screen-reader-text"} & set(node.classes())
                or st.get("position", ("",))[0].strip().lower() in ("absolute", "fixed") and (
                    "clip" in st or "clip-path" in st or length(st.get("width", ("",))[0]) == 1)
                or node.parent and visually_hidden(node.parent, rules))


OFF = re.compile(r"(?:none|0(?:px)?)(?:\s.*)?", re.S)
SHOWS = ("box-shadow", "border", "border-color", "border-bottom", "background", "text-decoration")


def _ring(props):
    """True when these declarations take the focus outline away, False when they show something, None when they do neither."""
    if any(k in props and props[k].strip().lower() not in ("none", "0", "transparent", "") for k in SHOWS):
        return False
    if "outline" in props:
        return bool(OFF.fullmatch(props["outline"].strip().lower()))
    if props.get("outline-style", "").strip().lower() == "none" or (props.get("outline-width") and length(props["outline-width"]) == 0):
        return True
    return None


def lost_focus(root, rules, focusable):
    """[(selector, elements)] where the stylesheet removes the focus outline and nothing takes its place."""
    offs, shows = [], []
    for sel, props in rules:
        base, on = re.subn(r":focus(?:-visible)?$", "", sel)
        if ":" in base:
            continue
        ring = _ring(props) if on else True if _ring({k: v for k, v in props.items() if k not in SHOWS}) else None
        if ring is not None:
            (offs if ring else shows).append((sel, base if base and not base.endswith((" ", ">")) else base + "*"))
    if not offs:
        return []
    stops = [n for n in root.walk() if focusable(n)]
    kept = {n.idx for n in stops if any(selector_matches(n, b) for _, b in shows)}
    out = []
    for sel, base in offs:
        hits = [n for n in stops if n.idx not in kept and selector_matches(n, base)]
        if hits:
            out.append((sel, hits))
    return out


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
