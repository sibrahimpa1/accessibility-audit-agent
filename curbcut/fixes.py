"""One fix per root cause, built by code wherever code can know the answer (a colour that reaches
4.5:1, a label from the placeholder, a page title from the h1). Claude only drafts words code can't
know: what a photo shows, what an icon button does, a better link sentence. Every draft is checked
here; a draft that fails is held back and a fallback from facts a person wrote is used instead.

Every fix is applied alone to a copy of the site, which is audited again: "resolves" is measured,
and a fix that would introduce a new finding is not offered."""
import json
import re
from pathlib import Path

from . import audit, dom, rules as R, site as S

RECORDED = json.loads((Path(__file__).parent / "recorded.json").read_text())
SOCIAL = {"fb": "Facebook", "ig": "Instagram", "x": "X"}
HOURS = {"style": 1.0, "markup": 1.5, "content": 0.5, "page": 0.5, "ticket": 6.0}  # a first estimate; the lead can change it
SLOW = {"keyboard": 3.0}  # a real control needs its behaviour tested too
TWO_KEYS = {"style"}  # visual changes also need the brand owner
NUM = re.compile(r"\d[\d,.]*")


def check_draft(kind, text, ctx):
    """Problems with a model draft, decided in code. An empty list means it may be offered."""
    p, t = [], (text or "").strip()
    if kind == "alt":
        if ctx.get("kind") == "decorative":
            return [] if t == "" else ["a decorative image needs alt=\"\" so screen readers skip it"]
        if not t:
            p.append("empty alt on an image that carries meaning")
        if len(t) > 125:
            p.append(f"{len(t)} characters; keep alt under 125 and put more in the caption")
        if re.match(r"(image|picture|photo|graphic) of\b", t, re.I):
            p.append(f"starts with \"{t.split()[0]} of\"; the screen reader already says \"image\"")
        if re.search(r"\.(jpe?g|png|svg|gif|webp)\b", t, re.I):
            p.append("contains a file name")
        extra = set(NUM.findall(t)) - set(NUM.findall(ctx.get("facts", "")))
        if extra:
            p.append("states " + ", ".join(sorted(extra)) + ", which the image notes don't")
        if re.search(r"\b(book now|buy|click|£|\$|€)", t, re.I):
            p.append("sells instead of describing")
    elif kind == "name":
        if not 2 <= len(t) <= 40:
            p.append("a button name should be 2 to 40 characters")
        if re.search(r"\bbutton\b", t, re.I):
            p.append("says \"button\"; the role is announced already")
        if t.lower() in R.GENERIC or t.lower() in ("icon", "click", "submit"):
            p.append("doesn't say what it does")
    elif kind == "link":
        if t.lower().strip(" .") in R.GENERIC:
            p.append("still generic link text")
        if len(t) > 60:
            p.append("too long for link text")
        target = set(w for w in re.findall(r"[a-z]{4,}", ctx.get("target_h1", "").lower()))
        if target and not target & set(re.findall(r"[a-z]{4,}", t.lower())):
            p.append(f"doesn't name the destination (\"{ctx.get('target_h1')}\")")
    return p


def colour_options(fg, nearest, bgs, need, css):
    """The nearest passing colour, plus the site's own palette colours that pass on every background
    (closest to the original first), so the brand owner can pick one they already use."""
    def dist(a, b):
        return sum((x - y) ** 2 for x, y in zip(dom.hex_rgb(a), dom.hex_rgb(b))) ** 0.5
    opts = [{"color": nearest, "label": "nearest passing", "ratio": round(min(dom.contrast(nearest, b) for b in bgs), 2)}]
    palette = sorted(set(re.findall(r"color:(#[0-9a-f]{6})", css)) | set(re.findall(r"background:(#[0-9a-f]{6})", css)))
    ok = [c for c in palette if c != nearest and all(dom.contrast(c, b) >= need for b in bgs)]
    for c in sorted(ok, key=lambda c: dist(c, fg))[:3]:
        opts.append({"color": c, "label": "brand palette", "ratio": round(min(dom.contrast(c, b) for b in bgs), 2)})
    return opts


def recolour(fx, colour, css):
    """The same fix with another colour, as long as it still passes; used when the brand owner picks."""
    sw = fx["swatch"]
    colour = dom.valid_hex(colour)
    if any(dom.contrast(colour, b) < sw["need"] for b in sw["bgs"]):
        raise ValueError(f"{colour} doesn't reach {sw['need']:g}:1 on every background")
    old = fx["ops"][0][1]
    return dict(fx, ops=[("css", old, old.replace(f"color:{sw['before']}", f"color:{colour}"))],
                swatch=dict(sw, after=colour))


def _h1(html):
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    return re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else ""


def _draft(key, kind, ctx, fallback=None):
    text = RECORDED.get(key)
    problems = check_draft(kind, text, ctx)
    used = text if not problems else fallback
    return {"key": key, "kind": kind, "text": text, "problems": problems, "used": used,
            "source": "claude" if not problems else ("facts" if fallback is not None else "none")}


def _fix(fid, cause, title, kind, ops, note, source="code", draft=None, ticket=False):
    approvals = [] if ticket else (["a11y", "brand"] if kind in TWO_KEYS else ["a11y"])
    return {"id": fid, "causes": [cause["id"]], "title": title, "kind": kind, "ops": ops, "note": note, "source": source,
            "draft": draft, "ticket": ticket, "approvals": approvals, "pages": cause["pages"], "sc": cause["sc"],
            "rule": cause["rule"], "impact": cause["impact"], "hours": SLOW.get(cause["rule"], HOURS[kind])}


def build(cause, web, findings):
    rule, sig, pages = cause["rule"], cause["sig"], web["pages"]
    fs = [f for f in findings if f["rule"] == rule and f["sig"] == sig]
    first = fs[0]
    src = pages[first["path"]]

    if rule == "color-contrast":
        sel = first["css"]
        fg = first["fg"]
        worst = max(fs, key=lambda f: f["need"] / f["ratio"])
        bgs = sorted({f["bg"] for f in fs})
        need = max(f["need"] for f in fs)
        # one colour has to pass on every background this selector's text sits on
        cand = fg
        for _ in range(3):
            for bg in bgs:
                if dom.contrast(cand, bg) < need:
                    cand = dom.nearest_passing(cand, bg, need)
        css_rule = re.search(re.escape(sel) + r"\{[^}]*\}", web["css"]).group(0)
        new_rule = css_rule.replace(f"color:{fg}", f"color:{cand}")
        ratios = ", ".join(f"{dom.contrast(cand, b):.2f}:1 on {b}" for b in bgs)
        return _fix(f"F-contrast-{sel.strip('.').split()[0]}", cause, f"Darken {sel} text to {cand}", "style",
                    [("css", css_rule, new_rule)],
                    f"The smallest change that passes: {fg} → {cand} ({ratios}). Was {worst['ratio']:.2f}:1.",
                    ) | {"swatch": {"before": fg, "after": cand, "bgs": bgs, "need": need, "selector": sel,
                                    "options": colour_options(fg, cand, bgs, need, web["css"])}}

    if rule == "focus-visible":
        rule_txt = re.search(r"\.nav a:focus\{[^}]*\}", web["css"]).group(0)
        new = ".nav a:focus-visible{outline:3px solid #ffd166;outline-offset:2px}"
        return _fix("F-focus-ring", cause, "Bring back a visible focus ring in the navigation", "style",
                    [("css", rule_txt, new)],
                    f"A 3px ring in the brand yellow, shown only for keyboard focus (:focus-visible). "
                    f"It has {dom.contrast('#ffd166', '#0b3954'):.1f}:1 against the header, above the 3:1 non-text minimum.")

    if rule == "target-size":
        rule_txt = re.search(r"\.icon-btn\{[^}]*\}", web["css"]).group(0)
        return _fix("F-target-size", cause, "Make icon buttons at least 32 × 32 px", "style",
                    [("css", rule_txt, ".icon-btn{min-width:32px;min-height:32px}")],
                    "WCAG 2.2 asks for 24 × 24 at least; 32 gives room for a thumb without changing the layout.")

    if rule == "image-alt":
        img = first["snippet"]
        srcm = re.search(r'src="([^"]+)"', img).group(1)
        meta = S.IMAGES.get(srcm, {})
        if meta.get("kind") == "logo":
            new = img.replace("<img ", f'<img alt="{S.BRAND} home" ')
            return _fix("F-logo-alt", cause, "Name the logo link \"Saltmarsh Ferries home\"", "markup", [("all", img, new)],
                        "The logo is the only thing in the home link, so its alt is the link's name. Fixes the empty link too.")
        facts = meta.get("facts", "")
        fallback = facts[0].upper() + facts[1:] if facts else None
        d = _draft("alt:" + srcm, "alt", meta, fallback)
        new = re.sub(r'\salt="[^"]*"', "", img).replace("<img ", f'<img alt="{d["used"]}" ')
        return _fix("F-alt-" + srcm.rsplit("/", 1)[-1].split(".")[0], cause, f"Describe {srcm.rsplit('/', 1)[-1]}", "content",
                    [("all", img, new)], "Alt text says what the photo shows, in one sentence, for this page's purpose.",
                    source=d["source"], draft=d)

    if rule == "link-name":
        if 'class="social"' in sig:
            ops = []
            for f in fs:
                if f["path"] != first["path"]:
                    continue
                code = f["snippet"].split("saltmarsh-")[1].split('"')[0]
                ops.append(("all", f["snippet"], f["snippet"].replace("<a ", f'<a aria-label="{S.BRAND} on {SOCIAL[code]}" ')))
            return _fix("F-social-names", cause, "Name the three social icon links", "markup", ops,
                        "The name comes from the link's address, so it can't drift from where the link goes.")
        return None  # the logo link is fixed by F-logo-alt

    if rule == "link-purpose":
        ops = []
        if "Read more" in sig:
            for f in fs:
                html = pages[f["path"]]
                href = re.search(r'href="([^"]+)"', f["snippet"]).group(1)
                card = re.search(r"<h3>([^<]+)</h3><p>[^<]*</p>" + re.escape(f'<a href="{href}">Read more</a>'), html)
                place = card.group(1) if card else href.rsplit("/", 1)[-1].title()
                ops.append(("all", f'<a href="{href}">Read more</a>',
                            f'<a href="{href}">Read more<span class="sr-only"> about crossings to {place}</span></a>'))
            return _fix("F-read-more", cause, "Say which route each \"Read more\" opens", "markup", ops,
                        "Visible text stays the same; the hidden part comes from the card's own heading.")
        f = first
        href = re.search(r'href="([^"]+)"', f["snippet"]).group(1)
        target_h1 = _h1(pages.get(href, ""))
        d = _draft(f"link:{f['path']} {href}", "link", {"target_h1": target_h1}, None)
        old = f'To see the new timetable, <a href="{href}">click here</a>.'
        new = f'<a href="{href}">{d["used"]}</a>.' if d["used"] else old
        return _fix("F-click-here", cause, "Rewrite the \"click here\" sentence", "content", [("page", f["path"], old, new)],
                    f"The link now names where it goes (\"{target_h1}\").", source=d["source"], draft=d)

    if rule == "button-name":
        btn = first["snippet"]
        d = _draft("name:icon-btn swap", "name", {}, None)
        new = btn.replace("<button ", f'<button aria-label="{d["used"]}" ') if d["used"] else btn
        return _fix("F-swap-name", cause, "Name the swap button", "content", [("page", first["path"], btn, new)],
                    "An icon can't be read out; aria-label says what the button does.", source=d["source"], draft=d)

    if rule == "label":
        ops = []
        for f in fs:
            el = f["snippet"]
            name = re.search(r'name="([^"]+)"', el).group(1)
            ph = re.search(r'placeholder="([^"]+)"', el)
            text = ph.group(1) if ph else name.capitalize()
            new = f'<label for="{name}">{text}</label> ' + el.replace(f'name="{name}"', f'id="{name}" name="{name}"')
            ops.append(("page", f["path"], el, new))
        what = "the From and To fields" if len(fs) > 1 else "the route menu"
        return _fix("F-labels-" + first["path"].strip("/").replace("/", "-"), cause, f"Add visible labels to {what}", "markup", ops,
                    "The label text is the placeholder (or the field name), now permanent and tied to the field with for/id.")

    if rule == "keyboard":
        el = first["snippet"]
        m = re.search(re.escape(el) + r"([^<]*)</div>", src)
        old = m.group(0)
        new = (el.replace("<div ", '<button type="button" aria-haspopup="dialog" ') + m.group(1) + "</button>")
        return _fix("F-datepicker-button", cause, "Make \"Choose a date\" a real button", "markup", [("page", first["path"], old, new)],
                    "A <button> gets Tab, Enter, Space and the right role for free; aria-haspopup says a calendar opens.")

    if rule == "meta-viewport":
        el = first["snippet"]
        return _fix("F-allow-zoom", cause, "Let people zoom the checkout", "page",
                    [("page", first["path"], el, el.replace(", maximum-scale=1, user-scalable=no", ""))],
                    "Removes maximum-scale and user-scalable=no; nothing else in the layout depends on them.")

    if rule == "html-lang":
        return _fix("F-help-lang", cause, "Set the language on /help", "page",
                    [("page", first["path"], "<html>", '<html lang="en">')], "The rest of the site is in English with lang=\"en\".")

    if rule == "document-title":
        h1 = _h1(src)
        anchor = re.search(r'<meta name="viewport"[^>]*>', src).group(0)
        return _fix("F-help-title", cause, f"Give /help the title \"{h1} | {S.BRAND}\"", "page",
                    [("page", first["path"], anchor, anchor + f"<title>{h1} | {S.BRAND}</title>")],
                    "Built from the page's h1 and the site name, like every other page.")

    if rule == "heading-order":
        return _fix("F-heading-routes", cause, "Make \"Popular routes\" an h2", "markup",
                    [("page", first["path"], "<h3>Popular routes</h3>", "<h2>Popular routes</h2>")],
                    "The route cards' h3s now sit under an h2, as the outline expects. The look stays the same through CSS.")

    if rule == "table-headers":
        m = re.search(r"<table>\s*<tr>(.*?)</tr>", src, re.S)
        row = m.group(0)
        new = re.sub(r"<td>([^<]*)</td>", r'<th scope="col">\1</th>', row)
        return _fix("F-timetable-headers", cause, "Mark the timetable's first row as column headers", "markup",
                    [("page", first["path"], row, new)], "Every time is now read with its column: \"Departs, 07:00\".")

    if rule == "aria-hidden-focus":
        old = '<div class="upsell" aria-hidden="true">'
        return _fix("F-upsell-visible", cause, "Stop hiding the cabin offer from screen readers", "markup",
                    [("page", first["path"], old, '<div class="upsell">')],
                    "The offer is visible to everyone, so it should be heard too; hiding it left a silent tab stop.")

    if rule == "video-caption":
        return _fix("T-captions-crossing", cause, "Caption the crossing video", "ticket", [],
                    "Needs a captions file from the spoken audio (2:10). Code can't write it; a transcription service or a person can. "
                    "Add <track kind=\"captions\" srclang=\"en\" src=\"/media/crossing.en.vtt\">.", ticket=True)
    return None


def apply(web, fx):
    for op in fx["ops"]:
        if op[0] == "css":
            if op[1] not in web["css"]:
                raise ValueError("stylesheet changed")
            web["css"] = web["css"].replace(op[1], op[2])
        elif op[0] == "all":
            hit = False
            for p, h in web["pages"].items():
                if op[1] in h:
                    web["pages"][p] = h.replace(op[1], op[2])
                    hit = True
            if not hit:
                raise ValueError("markup changed")
        else:
            _, path, before, after = op
            if before not in web["pages"][path]:
                raise ValueError(f"{path} changed")
            web["pages"][path] = web["pages"][path].replace(before, after, 1)
    return web


def copy(web):
    return {"pages": dict(web["pages"]), "css": web["css"]}


def still_applies(web, fx):
    try:
        apply(copy(web), fx)
        return True
    except ValueError:
        return False


def prove(web, fx, base_keys):
    """Apply the fix alone to a copy, audit again, and record what it resolves and introduces."""
    if fx["ticket"]:
        return [], []
    after, _ = audit.run_site(apply(copy(web), fx))
    keys = {audit.key(f) for f in after}
    resolves = sorted(base_keys - keys)
    introduces = sorted(keys - base_keys)
    return resolves, introduces


def propose(web, findings, causes):
    base = {audit.key(f) for f in findings}
    out = []
    for c in causes:
        fx = build(c, web, findings)
        if fx is None:
            continue
        if fx["draft"] and fx["draft"]["source"] == "none":
            fx["ticket"], fx["approvals"], fx["ops"], fx["hours"] = True, [], [], HOURS["ticket"]
            fx["note"] += " Claude's draft failed its checks and there is nothing safe to fall back on, so a person writes it."
        res, intro = prove(web, fx, base)
        fx["resolves"] = [list(k) for k in res]
        fx["introduces"] = [list(k) for k in intro]
        fx["resolves_causes"] = sorted({cc["id"] for cc in causes for k in res
                                        if cc["rule"] == k[0] and k[1] in cc["pages"] and _in_cause(cc, k, findings)})
        if intro:
            continue  # never offer a fix that makes something else worse
        before, after = (fx["ops"][0][-2], fx["ops"][0][-1]) if fx["ops"] else ("", "")
        fx["before"], fx["after"] = before, after
        out.append(fx)
    return out


def _in_cause(cause, k, findings):
    return any(audit.key(f) == tuple(k) and f["sig"] == cause["sig"] for f in findings)


def apply_all(web, fixes):
    w = copy(web)
    for fx in fixes:
        if not fx["ticket"]:
            apply(w, fx)
    return w
