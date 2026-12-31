"""Manual tests that know what they were about. When a person tests a criterion, the parts of the site
that criterion depends on are fingerprinted: its controls, its text, its media, its colours. When one
of them changes, a pass stops counting until somebody tests again, and the change is named. A failure
stays a failure: only a new test can clear it. The same facts put the next tests in order and say
where to look."""
import re
from datetime import date

from . import dom, rules as R

MAX_DAYS = 365  # a pass is never older than this
SHEET = "site.css"
MEDIA, FORM = {"img", "video", "audio", "track", "source", "iframe", "object", "embed", "svg"}, {"input", "select", "textarea", "label", "fieldset", "legend", "form"}
REACH = {"type", "role", "tabindex", "onclick", "onkeydown", "href", "disabled", "contenteditable", "inert"}  # what decides if and how a control is used, not what it is called
SKIP = {"#root", "html", "head", "meta", "link", "title", "style", "script", "base"}
COLOUR = re.compile(r"^\s*(?:-webkit-)?(?:color|background|border|outline|opacity|fill|stroke|box-shadow|text-decoration)", re.A)
LAYOUT = re.compile(r"^\s*(?:width|height|min-|max-|font|line-height|letter-spacing|word-spacing|white-space|display|position|top|left|right|bottom|overflow|float|margin|padding|flex|grid|gap|clip|z-index|transform|columns)", re.A)
MOTION = re.compile(r"^\s*(?:animation|transition|scroll-behavior)", re.A)

# criterion: (what it depends on, how to test it)
GUIDE = {
    "1.1.1": (("media",), "Read each image's alt text next to the image. It says what the image does here, or is empty for decoration."),
    "1.2.1": (("av",), "Compare the transcript with the recording from start to end."),
    "1.2.2": (("av",), "Watch with the sound off. Captions carry the speech, who speaks and sounds that matter."),
    "1.2.3": (("av",), "Listen without looking. Anything shown but not said needs a description or a transcript."),
    "1.2.4": (("av",), "Join a live stream and check that captions keep up."),
    "1.2.5": (("av",), "Listen with audio description on. It covers what the dialogue doesn't."),
    "1.3.1": (("structure", "forms"), "Go through headings, lists, tables and field groups with a screen reader. What you see is announced."),
    "1.3.2": (("structure",), "Turn styles off and read the page from top to bottom. It still makes sense."),
    "1.3.3": (("text",), "Look for instructions that rely on shape, place or sound, such as \"the round button on the right\"."),
    "1.3.4": (("layout",), "Turn a phone both ways. Nothing is locked or lost."),
    "1.3.5": (("forms",), "Check autocomplete on every field about the person: name, email, phone, address, card."),
    "1.4.1": (("colour", "text"), "View in greyscale. Links, errors and states can still be told apart."),
    "1.4.2": (("av", "script"), "Load the page. Sound that plays for over three seconds can be stopped first."),
    "1.4.3": (("colour", "layout"), "Measure text over images and gradients, and text in hover and focus states."),
    "1.4.4": (("layout",), "Zoom to 200%. No text is cut off or covered."),
    "1.4.5": (("media",), "Look for images that contain words. Only logos may."),
    "1.4.10": (("layout",), "Set the window to 320 pixels wide. Everything works without scrolling sideways."),
    "1.4.11": (("colour", "reach"), "Measure field borders, icons and focus rings against what is next to them: 3:1."),
    "1.4.12": (("layout",), "Set line height to 1.5 and letter spacing to 0.12 em. Nothing overlaps."),
    "1.4.13": (("motion", "script"), "Open each tooltip and menu. It stays while pointed at and closes with Escape."),
    "2.1.1": (("reach", "script"), "Put the mouse away and complete the journey."),
    "2.1.2": (("reach", "script"), "Tab into and out of every widget, dialog and embedded frame."),
    "2.1.4": (("script",), "Press single letters outside fields. Nothing happens, or it can be turned off."),
    "2.2.1": (("script",), "Wait on each step. A time limit warns you and can be extended."),
    "2.2.2": (("motion", "script"), "Look for movement that starts by itself. It can be paused."),
    "2.3.1": (("av", "motion"), "Watch for anything that flashes more than three times a second."),
    "2.4.1": (("structure",), "Press Tab once. A link skips to the content, or landmarks do the same."),
    "2.4.2": (("title",), "Read the tab titles in a row. Each names its page and the site."),
    "2.4.3": (("reach",), "Follow the focus with Tab. The order matches the task, and closing a dialog returns you."),
    "2.4.4": (("controls",), "Open the screen reader's list of links. Each makes sense where it stands."),
    "2.4.5": (("controls",), "Find one page in two ways: menu, search or site map."),
    "2.4.6": (("text", "forms"), "Read only headings and labels. They describe what follows."),
    "2.4.7": (("colour", "reach"), "Tab through each page. You can always see where you are."),
    "2.4.11": (("layout", "reach"), "Tab with sticky bars and banners open. The focused control is never fully covered."),
    "2.5.1": (("script",), "Find swipes, pinches and paths. Each has a single tap alternative."),
    "2.5.2": (("reach", "script"), "Press a control, slide off it and let go. Nothing happens."),
    "2.5.3": (("controls",), "Say the visible label to voice control. The control responds."),
    "2.5.4": (("script",), "Shake and tilt the device. Nothing depends on it."),
    "2.5.7": (("script",), "Find anything that is dragged. It can be done with taps too."),
    "2.5.8": (("layout", "reach"), "Measure the smallest targets and the space around them: 24 by 24 pixels."),
    "3.1.1": (("title",), "Listen to each page. The voice matches the language."),
    "3.1.2": (("text",), "Find passages in another language. Each is marked with its own lang."),
    "3.2.1": (("reach", "script"), "Tab onto each control. Focus alone changes nothing."),
    "3.2.2": (("forms", "script"), "Change each field. The page doesn't move on by itself."),
    "3.2.3": (("controls",), "Compare the menus of several pages. The order stays the same."),
    "3.2.4": (("controls",), "Compare controls that do the same thing. They have the same name everywhere."),
    "3.2.6": (("controls",), "Find the way to get help. It is in the same place on every page."),
    "3.3.1": (("forms", "script"), "Submit each form empty and with wrong data. The error names the field, in text."),
    "3.3.2": (("forms",), "Read each field before filling it in. Format and required fields are stated first."),
    "3.3.3": (("forms", "script"), "Make a mistake. The message says how to correct it."),
    "3.3.4": (("forms", "script"), "Get to the final step. The order can be checked and changed before it is sent."),
    "3.3.7": (("forms",), "Go through the journey. Nothing has to be entered twice."),
    "3.3.8": (("forms",), "Sign in with a password manager and by pasting. No puzzle or memory test stands in the way."),
    "4.1.2": (("controls", "script"), "Operate each custom control with a screen reader. Name, role and state are announced."),
    "4.1.3": (("script", "forms"), "Trigger each message with a screen reader on. It is announced without moving focus."),
}
# With none of these on the site there is nothing to test
ONLY = {"1.2.1": "av", "1.2.2": "av", "1.2.3": "av", "1.2.4": "av", "1.2.5": "av", "1.4.2": "av", "1.3.5": "forms", "3.3.1": "forms", "3.3.2": "forms",
        "3.3.3": "forms", "3.3.4": "forms", "3.3.7": "forms", "3.3.8": "forms", "2.1.4": "script", "2.5.1": "script", "2.5.4": "script", "2.5.7": "script"}


def digest(s):
    """32-bit FNV-1a over UTF-8, the same in the browser."""
    h = 0x811C9DC5
    for b in s.encode("utf-8", "replace"):
        h = ((h ^ b) * 0x01000193) & 0xFFFFFFFF
    return f"{h:08x}"


def _line(n, keep=lambda k: k not in ("class", "style") and not k.startswith("data-")):
    attrs = "".join(f" {k}" + (f'="{" ".join(v.split())}"' if v is not None else "") for k, v in sorted(n.attrs.items()) if keep(k))
    return f"<{n.tag}{attrs}>"


def _declared(where, body, want):
    kept = [" ".join(d.split()) for d in body.split(";") if want.search(d)]
    return [f"{where} {{ {'; '.join(kept)} }}"] if kept else []


def _sheet(css, want):
    out = []
    for part in re.sub(r"/\*[\s\S]*?(?:\*/|\Z)", " ", css).split("}"):
        at = part.rfind("{")
        if at >= 0:
            out += _declared(" ".join(part[:at].replace("{", " { ").split()), part[at + 1:], want)
    return out


CSS = {"colour": COLOUR, "layout": LAYOUT, "motion": MOTION}


def look(root, aspect):
    """The lines of one page that an aspect is about, in page order."""
    out, last = [], ""
    for n in root.walk():
        if aspect in CSS:
            if n.get("style"):
                out += _declared(f"<{n.tag}>", n.get("style"), CSS[aspect])
        elif aspect == "script":
            if n.tag == "script":
                out.append(_line(n) + " " + " ".join(n.text.split()))
            out += [f"<{n.tag} {k}=\"{' '.join((v or '').split())}\">" for k, v in sorted(n.attrs.items()) if k.startswith("on")]
        elif aspect == "title":
            if n.tag == "title" or n.tag == "html":
                out.append(_line(n) + (" " + " ".join(n.text.split()) if n.tag == "title" else ""))
        elif aspect == "media":
            if n.tag in MEDIA:
                out.append(_line(n))
        elif aspect == "av":
            if n.tag in ("video", "audio", "iframe", "object", "embed") or (n.tag in ("track", "source") and any(a.tag in ("video", "audio") for a in n.ancestors())):
                out.append(_line(n))
        elif aspect == "forms":
            if n.tag in FORM or (n.tag == "button" and any(a.tag == "form" for a in n.ancestors())):
                out.append(_line(n) + (" " + n.all_text() if n.tag in ("label", "legend", "button") else ""))
        elif aspect in ("controls", "reach"):
            if R.focusable(n) or n.get("onclick") is not None or n.tag in ("button", "input", "select", "textarea") or n.get("role") is not None:
                out.append((_line(n) + " " + n.all_text()).strip() if aspect == "controls" else _line(n, lambda k: k in REACH))
        elif n.tag not in SKIP and not any(a.tag == "svg" for a in n.ancestors()):
            words = " ".join(n.text.split())
            if aspect == "text" and words:
                out.append(f"<{n.tag}> {words}")
            elif aspect == "structure":  # each element with the one before it, so an order that changes shows
                here = f"<{n.tag}> {words}".strip()
                out.append(f"{last} {here}".strip())
                last = here
    seen = {}
    for i, x in enumerate(out):
        seen[x] = seen.get(x, 0) + 1
        out[i] = x if seen[x] == 1 else f"{x} ({seen[x]})"
    return out


class Site:
    """One version of the site. Pages are parsed once and each aspect is read once."""

    def __init__(self, web):
        self.web, self.roots, self.memo = web, {}, {}

    def lines(self, sc, page):
        out = []
        if sc in ONLY and page != SHEET and not _has(self, ONLY[sc], page):  # a script on a page without a form says nothing about forms
            return out
        for a in GUIDE[sc][0]:
            if (a, page) not in self.memo:
                if page == SHEET:
                    self.memo[a, page] = _sheet(self.web["css"], CSS[a]) if a in CSS else []
                else:
                    if page not in self.roots:
                        self.roots[page] = dom.parse(self.web["pages"][page])
                    self.memo[a, page] = look(self.roots[page], a)
            out += self.memo[a, page]
        return out

    def places(self):
        return list(self.web["pages"]) + [SHEET]


def snapshot(site, sc):
    """What a test of this criterion rests on: a fingerprint of each line, page by page."""
    out = {p: [digest(x) for x in site.lines(sc, p)] for p in site.places()}
    return {p: v for p, v in out.items() if v}


def changes(site, sc, seen):
    """Where the site differs from what was tested: the lines that are new, and how many are gone."""
    out = []
    for p in site.places():
        lines, old = site.lines(sc, p), set(seen.get(p, []))
        new, now = [x for x in lines if digest(x) not in old], {digest(x) for x in lines}
        gone = len(old - now)
        if new or gone:
            out.append({"page": p, "new": [x[:200] for x in new[:3]], "count": len(new), "gone": gone})
    return out


def settle(manual, site, today, days=MAX_DAYS):
    """The recorded tests with what has happened to them since. `stale` says why one is out of date."""
    out = {}
    for sc, m in manual.items():
        m = {k: v for k, v in m.items() if k != "stale"}
        moved = changes(site, sc, m["seen"]) if m.get("seen") is not None else None
        old = m.get("day") and (date.fromisoformat(today) - date.fromisoformat(m["day"])).days > days
        if moved is None:
            m["stale"] = {"why": "It isn't known which version was tested", "pages": []}
        elif moved:
            m["stale"] = {"why": "Changed since: " + ", ".join(c["page"] for c in moved[:3]) + (f" and {len(moved) - 3} more" if len(moved) > 3 else ""), "pages": moved}
        elif old:
            m["stale"] = {"why": f"Tested more than {days} days ago", "pages": []}
        out[sc] = m
    return out


def counts(m):
    """Whether a recorded result still says something about the site."""
    return not m.get("stale") or m["result"] in ("Partially supports", "Does not support")


def queue(rows, settled, site, steps, unsure=()):
    """What a person tests next. First what was true and may no longer be, then what a browser couldn't
    decide, then what was never tested; the journey comes before the other pages."""
    out, doubt = [], {}
    for u in unsure:
        doubt.setdefault(u["sc"], []).append(u["path"])
    for r in rows:
        sc, m = r["sc"], settled.get(r["sc"])
        stale = bool(m and m.get("stale"))
        failing = r["result"] in ("Partially supports", "Does not support")
        if (failing and not stale) or (m and not stale and sc not in doubt):
            continue
        where = [p for p in site.web["pages"] if site.lines(sc, p)]
        moved = [c["page"] for c in m["stale"]["pages"]] if stale else []
        pages = [p for p in moved if p != SHEET] or [p for p in doubt.get(sc, []) if p in site.web["pages"]] or where
        none = sc in ONLY and not any(p for p in where if _has(site, ONLY[sc], p))
        out.append({"sc": sc, "name": r["name"], "level": r["level"], "why": "changed" if stale else "unsure" if sc in doubt else "new",
                    "detail": m["stale"]["why"] if stale else "", "pages": sorted(pages, key=lambda p: (p not in steps, steps.index(p) if p in steps else 0)),
                    "how": GUIDE[sc][1], "none": none})
    rank = {"changed": 0, "unsure": 1, "new": 2}
    return sorted(out, key=lambda x: (rank[x["why"]], x["none"], not any(p in steps for p in x["pages"]), x["level"] != "A"))


def _has(site, aspect, page):
    if page not in site.roots:
        site.roots[page] = dom.parse(site.web["pages"][page])
    return bool(look(site.roots[page], aspect))
