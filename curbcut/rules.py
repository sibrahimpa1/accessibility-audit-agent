"""Accessibility rules, decided in code. Each finding names its WCAG success criterion, the element's
exact source (its signature: the same signature on many pages is one template fault), the evidence
and who it stops. Rule ids follow axe-core's where one exists."""
import re

from . import dom

# id: (WCAG criterion, level, impact, title, why, people affected)
RULES = {
    "image-alt": ("1.1.1", "A", "serious", "Image has no usable text alternative",
                  "A screen reader announces the file name or nothing at all.", ["screen-reader"]),
    "link-name": ("4.1.2", "A", "serious", "Link has no accessible name",
                  "A screen reader says only \"link\", so nobody knows where it goes.", ["screen-reader"]),
    "link-purpose": ("2.4.4", "A", "moderate", "Link text doesn't say where it goes",
                     "\"Read more\" or \"click here\" read out of context, in a links list, means nothing.", ["screen-reader"]),
    "button-name": ("4.1.2", "A", "critical", "Button has no accessible name",
                    "An icon-only button is announced as \"button\", with no hint what it does.", ["screen-reader"]),
    "label": ("1.3.1", "A", "critical", "Form field has no label",
              "A placeholder isn't a label: it disappears as you type and many screen readers skip it.", ["screen-reader", "cognitive"]),
    "color-contrast": ("1.4.3", "AA", "serious", "Text contrast is too low",
                       "Body text needs 4.5:1 against its background (3:1 for large text) to be readable with low vision or in sunlight.",
                       ["low-vision"]),
    "focus-visible": ("2.4.7", "AA", "serious", "Keyboard focus is invisible",
                      "The stylesheet removes the focus outline, so a keyboard user can't see where they are.", ["keyboard", "low-vision"]),
    "keyboard": ("2.1.1", "A", "critical", "Control can't be reached by keyboard",
                 "It only reacts to a mouse click: no tab stop, no Enter, no role.", ["keyboard", "screen-reader", "motor"]),
    "target-size": ("2.5.8", "AA", "moderate", "Click target is smaller than 24 by 24 pixels",
                    "Small targets are hard to hit with a tremor, on a phone, or with a head pointer (new in WCAG 2.2).", ["motor"]),
    "heading-order": ("1.3.1", "A", "moderate", "Heading levels skip",
                      "Screen reader users move by headings; a jump from h1 to h3 suggests a missing section.", ["screen-reader"]),
    "html-lang": ("3.1.1", "A", "serious", "Page language isn't set",
                  "Without lang the screen reader guesses the language and may read English with the wrong voice.", ["screen-reader"]),
    "document-title": ("2.4.2", "A", "serious", "Page has no title",
                       "The title is the first thing announced and the name of the tab.", ["screen-reader", "cognitive"]),
    "meta-viewport": ("1.4.4", "AA", "critical", "Zoom is disabled",
                      "maximum-scale or user-scalable=no stops people pinching to zoom on a phone.", ["low-vision"]),
    "table-headers": ("1.3.1", "A", "serious", "Data table has no header cells",
                      "Without th, a screen reader reads \"07:00\" without saying it is a departure time.", ["screen-reader"]),
    "video-caption": ("1.2.2", "A", "critical", "Video has no captions",
                      "Deaf and hard of hearing visitors miss everything that is said.", ["deaf"]),
    "aria-hidden-focus": ("4.1.2", "A", "serious", "Hidden content can still take focus",
                          "aria-hidden hides it from screen readers, but Tab still lands on the link inside: focus goes nowhere audible.",
                          ["screen-reader", "keyboard"]),
}
IMPACT_RANK = {"critical": 4, "serious": 3, "moderate": 2, "minor": 1}
PEOPLE = {"screen-reader": "Screen reader users", "keyboard": "Keyboard users", "low-vision": "Low vision",
          "motor": "Limited dexterity", "deaf": "Deaf or hard of hearing", "cognitive": "Cognitive or learning"}
GENERIC = {"read more", "click here", "here", "more", "learn more", "find out more", "this page"}
NATIVE = {"button", "input", "select", "textarea"}
DELEGATES = {"html", "body", "form", "label", "main"}  # a click handler here serves the controls inside
CRITERIA = {  # WCAG 2.2 A and AA criteria the code checks; the rest go to the manual list
    "1.1.1": "Non-text content", "1.2.2": "Captions (prerecorded)", "1.3.1": "Info and relationships",
    "1.4.3": "Contrast (minimum)", "1.4.4": "Resize text", "2.1.1": "Keyboard", "2.4.2": "Page titled",
    "2.4.4": "Link purpose (in context)", "2.4.7": "Focus visible", "2.5.8": "Target size (minimum)",
    "3.1.1": "Language of page", "4.1.2": "Name, role, value"}
MANUAL = {"1.2.5": "Audio description (prerecorded)", "1.3.2": "Meaningful sequence", "1.4.10": "Reflow",
          "1.4.11": "Non-text contrast", "2.1.2": "No keyboard trap", "2.4.3": "Focus order", "2.4.11": "Focus not obscured",
          "3.3.1": "Error identification", "3.3.2": "Labels or instructions", "3.3.7": "Redundant entry", "3.3.8": "Accessible authentication"}


def tabindex(n):
    """The element's tabindex as a number, or None when it has none (or an invalid one)."""
    v = (n.get("tabindex") or "").strip()
    return int(v) if re.fullmatch(r"-?\d{1,5}", v) else None


def focusable(n):
    """Reached with the Tab key. tabindex="-1" takes any element out; disabled controls are skipped."""
    ti = tabindex(n)
    if (ti is not None and ti < 0) or (n.tag in NATIVE and "disabled" in n.attrs):
        return False
    if ti is not None:
        return True
    if n.tag == "a":
        return n.get("href") is not None
    return n.tag in NATIVE and n.get("type") != "hidden"


def accessible_name(n, root):
    if (n.get("aria-label") or "").strip():
        return n.get("aria-label").strip()
    if n.get("aria-labelledby"):
        ids = n.get("aria-labelledby").split()
        refs = {x.get("id"): x.all_text() for x in root.walk() if x.get("id") in ids}
        name = " ".join(refs[i] for i in ids if refs.get(i))
        if name:
            return name
    if n.tag == "img":
        return (n.get("alt") or "").strip()
    if n.tag in ("input", "select", "textarea"):
        nid = n.get("id")
        if nid:
            lab = next((x for x in root.walk() if x.tag == "label" and x.get("for") == nid), None)
            if lab:
                return lab.all_text()
        wrap = next((a for a in n.ancestors() if a.tag == "label"), None)
        if wrap:
            return wrap.all_text()
        return (n.get("title") or "").strip()
    parts = [n.text]
    for c in n.walk():
        if c is n:
            continue
        if c.tag == "img":
            parts.append(c.get("alt") or "")
        else:
            parts.append(c.get("aria-label") or c.text)
    name = " ".join(" ".join(parts).split())
    return name or (n.get("title") or "").strip()


def _px(v):
    m = re.match(r"([\d.]+)px", v or "")
    return float(m.group(1)) if m else None


def _or_auto(v):
    return "auto" if v is None else f"{v:g}"


def check_page(path, html, css):
    root = dom.parse(html)
    rules = dom.parse_css(css)
    out = []

    def add(rule, node, sig, evidence, **extra):
        sc, level, impact, title, _, people = RULES[rule]
        snippet = extra.pop("snippet", None) or (node.raw if node else sig)
        out.append(dict({"rule": rule, "path": path, "sc": sc, "level": level, "impact": impact, "people": people,
                         "sig": sig, "evidence": evidence, "node": node.idx if node else 0, "snippet": snippet}, **extra))

    html_el = next((n for n in root.walk() if n.tag == "html"), None)
    if html_el is not None and not (html_el.get("lang") or "").strip():
        add("html-lang", html_el, html_el.raw, "<html> has no lang attribute")
    title = next((n for n in root.walk() if n.tag == "title"), None)
    if title is None or not title.all_text():
        add("document-title", html_el, "<title> missing", "no <title> in <head>", snippet="<title>")
    for m in (n for n in root.walk() if n.tag == "meta" and n.get("name") == "viewport"):
        content = (m.get("content") or "").replace(" ", "")
        ms = re.search(r"maximum-scale=([\d.]+)", content)
        if "user-scalable=no" in content or (ms and float(ms.group(1)) < 2):
            add("meta-viewport", m, m.raw, f'viewport content="{m.get("content")}"')

    last_h = 0
    for n in root.walk():
        if n.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            lvl = int(n.tag[1])
            if last_h and lvl > last_h + 1:
                add("heading-order", n, n.raw + n.all_text(), f"<{n.tag}> \"{n.all_text()}\" follows an <h{last_h}>")
            last_h = lvl

        if n.tag == "img":
            alt = n.get("alt")
            if alt is None:
                add("image-alt", n, n.raw, f"{n.get('src')} has no alt attribute")
            elif re.search(r"\.(jpe?g|png|gif|svg|webp)$|^(img|dsc|image)[_-]?\d+", alt.strip(), re.I):
                add("image-alt", n, n.raw, f'alt is the file name "{alt}"')
            elif re.match(r"(image|picture|photo) of\b", alt.strip(), re.I):
                add("image-alt", n, n.raw, f'alt starts with "{alt.split()[0]} of", which the screen reader already says')

        if n.tag == "a" and n.get("href") is not None:
            name = accessible_name(n, root)
            if not name:
                sig = re.sub(r'href="[^"]*"', 'href="…"', n.raw) if n.get("class") else n.raw
                add("link-name", n, sig, f"link to {n.get('href')} has no text, alt or aria-label")
            elif name.lower().strip(" .") in GENERIC:
                add("link-purpose", n, f'link text "{name}"', f'link text "{name}" (goes to {n.get("href")})')

        if n.tag == "button" and not accessible_name(n, root):
            add("button-name", n, n.raw, "icon-only button with no text, aria-label or title")

        if n.tag in ("input", "select", "textarea") and n.get("type") not in ("hidden", "submit", "button"):
            if not accessible_name(n, root):
                ph = n.get("placeholder")
                add("label", n, re.sub(r'(name|placeholder)="[^"]*"', r'\1="…"', n.raw), f'no <label>, aria-label or title' + (f'; only a placeholder "{ph}"' if ph else ""))

        if n.get("onclick") is not None and n.tag not in NATIVE | DELEGATES and tabindex(n) is None and not focusable(n):
            add("keyboard", n, n.raw, f"<{n.tag}> with onclick=\"{n.get('onclick')}\" has no tabindex, role or key handler")

        if n.tag in ("button", "a"):
            st = dom.own_style(n, rules)

            def size(k):
                vals = [_px(st[x][0]) for x in (k, "min-" + k) if x in st]
                vals = [v for v in vals if v is not None]
                return max(vals) if vals else None
            w, h = size("width"), size("height")
            if (w is not None and w < 24) or (h is not None and h < 24):
                src = next(st[k][1] for k in ("width", "min-width", "height", "min-height") if k in st)
                add("target-size", n, src, f"{_or_auto(w)} × {_or_auto(h)} px target (needs at least 24 × 24)", css=src)

        if n.tag == "table" and not any(c.tag == "th" for c in n.walk()):
            add("table-headers", n, n.raw, "no <th> cells; the first row is styled as headers but marked up as data")

        if n.tag == "video" and not any(c.tag == "track" and c.get("kind") in ("captions", "subtitles") for c in n.walk()):
            add("video-caption", n, n.raw, f"{n.get('src')} has no <track kind=\"captions\">")

        if n.get("aria-hidden") == "true":
            for c in n.walk():
                if c is not n and focusable(c):
                    add("aria-hidden-focus", c, c.raw, f"{c.raw} sits inside aria-hidden=\"true\" but can still take focus")

        if n.text.strip() and n.tag not in ("title", "option", "script", "style") and not any(
                "sr-only" in a.classes() for a in [n] + list(n.ancestors())):
            cs = dom.computed(n, rules)
            fg, bg, size = cs["color"][0], cs["background"][0], cs["size"]
            need = 3.0 if dom.large_text(size, cs["weight"]) else 4.5
            ratio = dom.contrast(fg, bg) if fg and bg else None
            if ratio is not None and ratio < need and dom.rendered(n, rules):
                sig = f"{cs['color'][1]} {{color:{fg}}}"
                add("color-contrast", n, sig, f"{ratio:.2f}:1 for \"{n.text.strip()[:40]}\" ({size:g}px), needs {need:g}:1",
                    fg=fg, bg=bg, ratio=round(ratio, 2), need=need, css=cs["color"][1])

    for sel, props in dom.pseudo_rules(rules, "focus"):
        if props.get("outline", "").strip() in ("none", "0"):
            base = sel.rsplit(":", 1)[0]
            repl = [s for s, p in rules if s.startswith(base + ":focus-visible") and p.get("outline", "none") not in ("none", "0")]
            hits = [n for n in root.walk() if dom.selector_matches(n, base)]
            if hits and not repl:
                add("focus-visible", hits[0], f"{sel}{{outline:none}}", f"{sel} {{outline:none}} applies to {len(hits)} element(s) here",
                    css=sel)
    return out, root
