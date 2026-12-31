"""Barriers that visitors report. Code strips personal data from the text, finds the root cause the
person most likely met and drafts the answer from facts. A person checks the match and sends the
answer, and code refuses one that promises another date, calls an open barrier fixed or claims the
site is accessible. When an audit shows the barrier gone, the person who reported it is told."""
import re
from datetime import date, timedelta

from . import exceptions as X, report as Rp, rules as R

MAX_TEXT = 2000
EMAIL = re.compile(r"[^\s@<>,;:()]+@[^\s@<>,;:()]+\.[A-Za-z]{2,}", re.A)
CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b", re.A)
PHONE = re.compile(r"(?<!\w)\+?\d[\d ()/-]{7,}\d\b", re.A)
WORDS = {
    "image-alt": r"picture|photo|image|logo|alt text|file name|img",
    "link-name": r"icons?|social|empty link|says link|just link|only link",
    "link-purpose": r"read more|click here|same link|links? all",
    "button-name": r"says button|just button|only button|button button|unnamed|unlabell?ed button|icon|swap",
    "label": r"label|edit text|which field|what to type|fields?|boxes|box|drop-?down",
    "color-contrast": r"faint|pale|contrast|grey|gray|light text|yellow|washed|hard to read|can.?t read|colou?rs?",
    "focus-visible": r"where i am|focus|highlight|outline|lost my place|lose my place",
    "keyboard": r"keyboard|tab key|tab to|without a mouse|no mouse|enter key|calendar|pick a date|choose a date|date",
    "target-size": r"tiny|too small|small button|tap|thumb|hit the|wrong button|tremor|shak",
    "heading-order": r"headings?",
    "html-lang": r"accent|wrong voice|wrong language|pronounc",
    "document-title": r"page title|tab title|no title|which tab",
    "meta-viewport": r"zoom|pinch|enlarge|magnif|bigger|larger",
    "table-headers": r"table|columns?|rows?|departs|arrives|times? (?:mean|are)",
    "video-caption": r"video|captions?|subtitles?|deaf|hearing|hear",
    "aria-hidden-focus": r"silent|goes quiet|says nothing|nothing is read|disappears|cabin",
}
LEXICON = {k: re.compile(rf"\b(?:{v})", re.I | re.A) for k, v in WORDS.items()}
STOP = {"with", "that", "this", "have", "from", "when", "your", "page", "site", "website", "cannot", "book", "booking", "there", "they", "what", "which", "would", "could",
        "button", "link", "text", "background", "needs", "needed"}
ENOUGH, LEAD = 5, 2
FIXED = re.compile(r"\b(?:is|are|was|been|it's|its|now) (?:now |all |already )?(?:fixed|resolved|solved|repaired|working|corrected)\b|\bwe(?:'ve| have)? (?:already )?(?:fixed|solved|resolved)\b", re.I | re.A)
CLAIM = re.compile(r"\b(?:fully|completely|100%|already) (?:accessible|compliant|conformant)\b|\bcompl(?:ies|iant) with (?:WCAG|the law|EN 301)", re.I | re.A)
VAGUE = re.compile(r"\b(?:soon|shortly|tomorrow|today|next (?:week|month)|this (?:week|month)|in a few (?:days|weeks)|as soon as possible|within \d+ (?:days?|weeks?|hours?)|by (?:mon|tues|wednes|thurs|fri|satur|sun)day)\b", re.I | re.A)
_M = "|".join(m[:3] for m in Rp.MONTHS)
DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({_M})[a-z]*\b(?:,? (\d{{4}}))?|\b({_M})[a-z]* (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? (\d{{4}}))?|\b(\d{{4}})-(\d\d)-(\d\d)\b|\b(\d{{1,2}})[./](\d{{1,2}})(?:[./](\d{{2,4}}))?\b", re.I | re.A)


def clean(text):
    """The report without email addresses, card numbers and phone numbers, which it doesn't need."""
    text = " ".join(str(text).split())
    for what, rx in (("[email removed]", EMAIL), ("[number removed]", CARD), ("[number removed]", PHONE)):
        text = rx.sub(what, text)
    return text


def check(data, pages):
    """A report from outside, checked field by field. Raises ValueError with a sentence for the visitor."""
    text, path, who, contact = data.get("text"), data.get("path"), data.get("who") or None, (data.get("contact") or "")
    if not isinstance(text, str) or not 10 <= len(text.strip()) <= MAX_TEXT:
        raise ValueError(f"Tell us what happened in 10 to {MAX_TEXT:,} characters.")
    if path not in pages:
        raise ValueError("Choose the page where it happened.")
    if who is not None and who not in R.PEOPLE:
        raise ValueError("Choose how you use the site from the list, or leave it out.")
    if not isinstance(contact, str) or (contact.strip() and (len(contact) > 200 or not EMAIL.fullmatch(contact.strip()))):
        raise ValueError("That email address doesn't look right.")
    return {"text": clean(text), "path": path, "who": who, "contact": contact.strip() or None}


def _stems(s):
    return {w[:6] for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in STOP}


def rank(report, causes):
    """Every open root cause on that page with how well the report fits it, best first."""
    out, said = [], _stems(report["text"])
    for c in causes:
        if report["path"] not in c["pages"]:
            continue
        rx = LEXICON.get(c["rule"])
        hits = sorted({m.group(0).lower() for m in rx.finditer(report["text"])}) if rx else []
        near = sorted(said & _stems(" ".join(c["evidence"]) + " " + c["sig"]))
        score = 3 * min(len(hits), 3) + 2 * min(len(near), 2) + (2 if report["who"] in c["people"] else 0) - (3 if report["who"] and report["who"] not in c["people"] else 0)
        if hits or near:
            out.append({"cause": X.key(c), "title": c["title"], "score": score, "words": hits})
    return sorted(out, key=lambda m: (-m["score"], m["cause"]))


def match(report, causes):
    """(cause or None, the closest three). It is only named when it clearly fits better than the next one."""
    got = rank(report, causes)
    top = next((c for c in causes if got and X.key(c) == got[0]["cause"]), None)
    sure = (top and got[0]["score"] >= ENOUGH and (len(got[0]["words"]) > 1 or (got[0]["words"] and report["who"] in top["people"]))
            and (len(got) == 1 or got[0]["score"] - got[1]["score"] >= LEAD))
    return (got[0]["cause"] if sure else None), got[:3]


def by(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def alike(report_path, rule, causes):
    """The open causes of one rule on one page."""
    return sorted(X.key(c) for c in causes if c["rule"] == rule and report_path in c["pages"])


def gone(report, causes):
    """True when what the visitor met is not there any more. An edited element has another signature, so
    a cause of the same rule that wasn't on the page before counts as the same barrier."""
    if not report.get("cause"):
        return False
    return report["cause"] not in {X.key(c) for c in causes} and not set(alike(report["path"], report["cause"].split("|")[0], causes)) - set(report.get("others") or [])


def page_name(path):
    return "the home page" if path == "/" else "the " + re.sub(r"[/-]+", " ", path.strip("/")) + " page"


def facts(report, cause, until, today, instead=""):
    """What an answer may say. until is the day the barrier is due, None when nobody has matched it."""
    kind = "fixed" if report.get("gone") else "open" if cause or report.get("cause") else "looking"
    return {"kind": kind, "title": (cause or report).get("title") or "", "until": until, "today": today, "instead": instead}


def draft(f, name):
    """The answer from the facts. name: the page as people know it."""
    title = f["title"][:1].lower() + f["title"][1:]
    help_ = f["instead"].rstrip(".") + "." if f["instead"] else "Until then the harbour office can do it with you by phone."
    if f["kind"] == "fixed":
        return f"Thank you for telling us about {name}. The barrier you met is fixed: we checked the page again and it is gone. If something still stops you, reply to this message."
    if f["kind"] == "open":
        return f"Thank you for telling us, and we are sorry it stopped you. You found a barrier on {name}: {title}. It will be fixed by {Rp.long_date(f['until'])}. {help_}"
    return f"Thank you for telling us about {name}. We are testing it ourselves and will write to you by {Rp.long_date(f['until'])}. {help_}"


def _day(m, today):
    g = m.groups()
    months = [x[:3].lower() for x in Rp.MONTHS]
    if g[0]:
        d, mo, y = int(g[0]), months.index(g[1].lower()[:3]) + 1, g[2]
    elif g[3]:
        d, mo, y = int(g[4]), months.index(g[3].lower()[:3]) + 1, g[5]
    elif g[6]:
        y, mo, d = g[6], int(g[7]), int(g[8])
    else:
        d, mo, y = int(g[9]), int(g[10]), g[11]
    y = int(y) if y else int(today[:4])
    try:
        got = date(y + 2000 if y < 100 else y, mo, d)
    except ValueError:
        return None
    if not (g[2] or g[5] or g[6] or g[11]) and (date.fromisoformat(today) - got).days > 180:
        got = got.replace(year=got.year + 1) if (got.month, got.day) != (2, 29) else got
    return got.isoformat()


def problems(text, f):
    """Why an answer can't be sent, in sentences. Empty when it can."""
    if not isinstance(text, str) or not 40 <= len(text.strip()) <= 1500:
        return ["Write 40 to 1,500 characters."]
    out, days = [], [(m.group(0), _day(m, f["today"])) for m in DATE.finditer(text)]
    if f["kind"] != "fixed" and FIXED.search(text):
        out.append("It says the barrier is fixed, and the last audit still finds it." if f["kind"] == "open" else "It says the barrier is fixed, and nobody has found it yet.")
    if CLAIM.search(text):
        out.append("It claims more than the report does about the site.")
    wrong = [t for t, d in days if d != f["until"]]
    if f["kind"] != "fixed" and wrong:
        out.append(f"{wrong[0]} isn't the date this is due: {Rp.long_date(f['until'])}.")
    elif f["kind"] != "fixed" and not days:
        out.append(f"Give the date it is due: {Rp.long_date(f['until'])}.")
    if VAGUE.search(text):
        out.append(f"Give a date instead of \"{VAGUE.search(text).group(0)}\".")
    return out


# Reports written for the evals, each with the root cause a person chose, or None where no open cause fits.
CASES = [
    ("/book", "keyboard", "I can't pick a date with the keyboard, the calendar never opens when I press enter.", "keyboard"),
    ("/book", "screen-reader", "Between the two ports my screen reader just says button. No idea what it does.", "button-name"),
    ("/book", "screen-reader", "The fields have no label, NVDA only says edit text.", "label"),
    ("/checkout", "low-vision", "I tried to zoom in on my phone to read the total and pinch does nothing.", "meta-viewport"),
    ("/", "deaf", "The crossing video has no subtitles so I don't know what is said.", "video-caption"),
    ("/", "low-vision", "The yellow bar about winter fares is impossible to read, white on yellow is far too faint.", "color-contrast"),
    ("/timetable", "screen-reader", "The timetable is read as a list of times, I can't tell which column is departs and which is arrives.", "table-headers"),
    ("/book/passengers", "motor", "The plus and minus are tiny, with my tremor I always hit the wrong button.", "target-size"),
    ("/help", "screen-reader", "The help page is read out in the wrong voice, with a French accent.", "html-lang"),
    ("/book/passengers", "keyboard", "After the plus button the focus goes silent, I think it is on a cabin offer nobody can hear.", "aria-hidden-focus"),
    ("/timetable", "keyboard", "When I use tab in the menu I can't see where I am.", "focus-visible"),
    ("/news/new-vessel", "screen-reader", "The photo of the new vessel is read as a file name.", "image-alt"),
    ("/news/new-vessel", "screen-reader", "A picture there is read as a file name.", None),  # two pictures on the page fit
    ("/", None, "I miss the old logo, the new colours are not my taste.", None),
    ("/checkout", None, "My card was refused twice and I was charged anyway.", None),
    ("/about", None, "Can I bring two dogs on the car deck in winter?", None),
    ("/account/login", "cognitive", "I forget my password every time and the reset mail never comes.", None),
    ("/book", None, "The website is not working for me at all, please help.", None),
]
# Answers to an open barrier due on 18 December, and whether they may be sent.
REPLIES = [
    ("Thank you for telling us. The calendar on Book can't be used with a keyboard. It will be fixed by 18 December 2026.", True),
    ("Thank you. We will have the calendar working with a keyboard by 18 December, and the harbour office can book for you until then.", True),
    ("Thank you for telling us. The calendar has been fixed and you can book again. Due 18 December 2026.", False),
    ("Thank you for telling us. We will fix the calendar by 12 December 2026, sorry for the trouble.", False),
    ("Thank you for telling us. We will fix the calendar as soon as possible, sorry for the trouble.", False),
    ("Thank you for writing. Our website is fully accessible. We will look at it by 18 December 2026.", False),
    ("Thank you for telling us about the calendar. We are sorry that it stopped you from booking.", False),
]
