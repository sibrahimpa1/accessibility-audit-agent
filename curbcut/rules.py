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


def kind(n):
    """The type of an input, as browsers read it."""
    return (n.get("type") or "").strip().lower()


def inactive(n):
    """Disabled itself, or by a fieldset around it (a legend's own controls stay active)."""
    if n.tag not in NATIVE:
        return False
    legend = False
    for a in [n] + list(n.ancestors()):
        if "disabled" in a.attrs and (a is n or (a.tag == "fieldset" and not legend)):
            return True
        legend = a.tag == "legend"
    return False


def focusable(n):
    """Reached with the Tab key. tabindex="-1" takes any element out; disabled controls are skipped."""
    ti = tabindex(n)
    if (ti is not None and ti < 0) or inactive(n) or "inert" in n.attrs or any("inert" in a.attrs for a in n.ancestors()):
        return False
    if ti is not None:
        return True
    if n.tag in ("a", "area"):
        return n.get("href") is not None
    if n.tag == "summary":
        return n.parent.tag == "details"
    if "contenteditable" in n.attrs:
        return (n.get("contenteditable") or "true").lower() != "false"
    return n.tag in NATIVE and kind(n) != "hidden"


def accessible_name(n, root):
    if (n.get("aria-label") or "").strip():
        return n.get("aria-label").strip()
    if n.get("aria-labelledby"):
        ids = n.get("aria-labelledby").split()
        refs = {x.get("id"): x.all_text() for x in root.walk() if x.get("id") in ids}
        name = " ".join(refs[i] for i in ids if refs.get(i))
        if name:
            return name
    if n.tag == "img" or (n.tag == "input" and kind(n) == "image"):
        return (n.get("alt") or n.get("title") or "").strip()
    if n.tag == "input" and kind(n) in ("submit", "reset", "button"):
        return (n.get("value") or {"submit": "Submit", "reset": "Reset"}.get(kind(n)) or n.get("title") or "").strip()
    if n.tag in ("input", "select", "textarea"):
        nid = n.get("id")
        lab = next((x for x in root.walk() if x.tag == "label" and x.get("for") == nid), None) if nid else None
        wrap = next((a for a in n.ancestors() if a.tag == "label"), None)
        return (lab.all_text() if lab else "") or (wrap.all_text() if wrap else "") or (n.get("title") or "").strip()
    parts = [n.text]

    def inside(c):
        if c.tag in dom.RAW or c.get("aria-hidden") == "true":
            return
        parts.append((c.get("alt") or "") if c.tag == "img" and not c.get("aria-label") else c.get("aria-label") or c.text)
        for x in c.children:
            inside(x)
    for c in n.children:
        inside(c)
    name = " ".join(" ".join(parts).split())
    return name or (n.get("title") or "").strip()


def _target(n, rules):
    """(width, height, selector) of a link or button as far as the stylesheet fixes them, padding included.
    A width does nothing on an inline link, so that says nothing about its size."""
    st = dom.own_style(n, rules)
    val = lambda k: st.get(k, ("",))[0].strip().lower()  # noqa: E731
    if n.tag == "a" and val("display") in ("", "inline") and val("float") in ("", "none") and val("position") not in ("absolute", "fixed"):
        if dom.own_style(n.parent, rules).get("display", ("",))[0].strip().lower() not in ("flex", "inline-flex", "grid", "inline-grid"):
            return None, None, None
    pad = [dom.length(x) for x in val("padding").split()] or [0]
    top, right, bottom, left = {1: pad * 4, 2: pad * 2, 3: pad + pad[1:2]}.get(len(pad), pad[:4])
    side = {"top": top, "right": right, "bottom": bottom, "left": left}
    for k in side:
        if "padding-" + k in st:
            side[k] = dom.length(val("padding-" + k))

    def size(k, a, b):
        vals = [v for v in (dom.length(val(x)) for x in (k, "min-" + k) if x in st) if v is not None]
        if not vals or side[a] is None or side[b] is None:
            return None
        around = side[a] + side[b]
        return max(max(vals), around) if val("box-sizing") == "border-box" or n.tag == "button" else max(vals) + around
    src = next((st[k][1] for k in ("width", "min-width", "height", "min-height") if k in st), None)
    return size("width", "left", "right"), size("height", "top", "bottom"), src


FILE_NAME = re.compile(r"\.(jpe?g|png|gif|svg|webp|avif)$|^(img|dsc|image)[_-]?\d+", re.I)


def _zoom_off(content):
    """True when a viewport meta tag stops people zooming to 200%."""
    for part in re.split(r"[,;]", content.lower()):
        k, _, v = (x.strip() for x in part.partition("="))
        if k == "user-scalable" and v in ("no", "0"):
            return True
        if k == "maximum-scale" and re.fullmatch(r"\d+(\.\d*)?|\.\d+", v) and float(v) < 2:
            return True
    return False


def _or_auto(v):
    return "auto" if v is None else f"{v:g}"


def check_page(path, html, css):
    root = dom.parse(html)
    rules = dom.sheet(root, css)
    out = []

    def add(rule, node, sig, evidence, **extra):
        sc, level, impact, title, _, people = RULES[rule]
        snippet = extra.pop("snippet", None) or (node.raw if node else sig)
        out.append(dict({"rule": rule, "path": path, "sc": sc, "level": level, "impact": impact, "people": people,
                         "sig": sig, "evidence": evidence, "node": node.idx if node else 0, "snippet": snippet}, **extra))

    html_el = next((n for n in root.walk() if n.tag == "html"), None)
    if html_el is not None and not (html_el.get("lang") or "").strip():
        add("html-lang", html_el, html_el.raw, "<html> has no lang attribute")
    elif html_el is None:
        add("html-lang", None, "<html> missing", "no <html lang> in the page", snippet="<html>")
    title = next((n for n in root.walk() if n.tag == "title" and not any(a.tag == "svg" for a in n.ancestors())), None)
    if title is None or not title.all_text():
        add("document-title", html_el, "<title> missing", "no <title> in <head>", snippet="<title>")
    for m in (n for n in root.walk() if n.tag == "meta" and (n.get("name") or "").strip().lower() == "viewport"):
        if _zoom_off(m.get("content") or ""):
            add("meta-viewport", m, m.raw, f'viewport content="{m.get("content")}"')

    last_h = 0
    for n in root.walk():
        if n.tag == "#root" and not n.text.strip() or not dom.rendered(n, rules):
            continue
        silent = any(a.get("aria-hidden") == "true" for a in [n] + list(n.ancestors()))
        role = (n.get("role") or "").strip().lower()
        if not silent and n.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            lvl = int(n.tag[1])
            if last_h and lvl > last_h + 1:
                add("heading-order", n, n.raw + n.all_text(), f"<{n.tag}> \"{n.all_text()}\" follows an <h{last_h}>")
            last_h = lvl

        if n.tag == "img" and not silent and role not in ("presentation", "none"):
            alt = (n.get("alt") or "") if "alt" in n.attrs else None
            if alt is None and not accessible_name(n, root):
                add("image-alt", n, n.raw, f"{n.get('src') or 'an image'} has no alt attribute")
            elif alt is None:
                pass
            elif FILE_NAME.search(alt.strip()):
                add("image-alt", n, n.raw, f'alt is the file name "{alt}"')
            elif re.match(r"(image|picture|photo) of\b", alt.strip(), re.I):
                add("image-alt", n, n.raw, f'alt starts with "{alt.split()[0]} of", which the screen reader already says')

        if n.tag == "a" and n.get("href") is not None and not silent:
            name = accessible_name(n, root)
            if not name:
                sig = re.sub(r'href="[^"]*"', 'href="…"', n.raw) if n.get("class") else n.raw
                add("link-name", n, sig, f"link to {n.get('href')} has no text, alt or aria-label")
            elif name.lower().strip(" .") in GENERIC:
                add("link-purpose", n, f'link text "{name}"', f'link text "{name}" (goes to {n.get("href")})')

        if n.tag == "button" and not silent and not accessible_name(n, root):
            add("button-name", n, n.raw, "icon-only button with no text, aria-label or title")

        if n.tag in ("input", "select", "textarea") and not silent and kind(n) not in ("hidden", "submit", "reset", "button"):
            if not accessible_name(n, root):
                ph = n.get("placeholder")
                add("label", n, re.sub(r'(name|placeholder)="[^"]*"', r'\1="…"', n.raw), ('no alt on an image button' if kind(n) == "image" else 'no <label>, aria-label or title') + (f'; only a placeholder "{ph}"' if ph else ""))

        if n.get("onclick") is not None and n.tag not in NATIVE | DELEGATES and tabindex(n) is None and not focusable(n):
            add("keyboard", n, n.raw, f"<{n.tag}> with onclick=\"{n.get('onclick')}\" has no tabindex, role or key handler")

        if n.tag in ("button", "a"):
            w, h, src = _target(n, rules)
            if (w is not None and w < 24) or (h is not None and h < 24):
                add("target-size", n, src, f"{_or_auto(w)} × {_or_auto(h)} px target (needs at least 24 × 24)", css=src)

        if n.tag == "table" and role not in ("presentation", "none") and not any(c.tag == "th" for c in n.walk()):
            add("table-headers", n, n.raw, "no <th> cells; the first row is styled as headers but marked up as data")

        if n.tag == "video" and not any(c.tag == "track" and c.get("kind") in ("captions", "subtitles") for c in n.walk()):
            add("video-caption", n, n.raw, f"{n.get('src') or next((c.get('src') for c in n.children if c.tag == 'source' and c.get('src')), None) or 'a video'} has no <track kind=\"captions\">")

        if n.get("aria-hidden") == "true" and not any(a.get("aria-hidden") == "true" for a in n.ancestors()):
            for c in n.walk():
                if focusable(c) and dom.rendered(c, rules):
                    add("aria-hidden-focus", c, c.raw, f"{c.raw} sits inside aria-hidden=\"true\" but can still take focus")

        if n.text.strip() and n.tag not in dom.SILENT and not any(a.tag == "svg" or inactive(a) for a in [n] + list(n.ancestors())) \
                and not dom.visually_hidden(n, rules):
            cs = dom.computed(n, rules)
            fg, bg, size = cs["color"][0], cs["background"][0], cs["size"]
            need = 3.0 if dom.large_text(size, cs["weight"]) else 4.5
            ratio = dom.contrast(fg, bg) if fg and bg else None
            if ratio is not None and ratio < need:
                sig = f"{cs['color'][1]} {{color:{fg}}}"
                add("color-contrast", n, sig, f"{ratio:.2f}:1 for \"{n.text.strip()[:40]}\" ({size:g}px), needs {need:g}:1",
                    fg=fg, bg=bg, ratio=round(ratio, 2), need=need, css=cs["color"][1])

    for sel, hits in dom.lost_focus(root, rules, focusable):
        add("focus-visible", hits[0], f"{sel}{{outline:none}}", f"{sel} {{outline:none}} applies to {len(hits)} element(s) here", css=sel)
    return out, root
