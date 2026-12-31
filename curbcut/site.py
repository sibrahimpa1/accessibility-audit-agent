"""The demo site: Saltmarsh Ferries, a made-up ferry operator that sells crossings online (a service the
European Accessibility Act covers). Its pages carry the barriers real sites carry, some in shared
templates (header, footer, stylesheet) and some on single pages. PLANTED is the truth the evals
check the audit against; CONTROL pages have nothing of their own planted."""

BRAND = "Saltmarsh Ferries"
DOMAIN = "saltmarsh-ferries.example"
ORIGIN = "https://" + DOMAIN

CSS = """body{color:#1d2433;background:#ffffff;font-size:16px}
a{color:inherit}
.hdr{background:#0b3954;color:#ffffff}
.nav a{color:#ffffff}
.nav a:focus{outline:none}
.promo{background:#ffd166;color:#ffffff;font-size:15px}
.muted{color:#9aa1ad;font-size:14px}
.btn{background:#0b6e69;color:#ffffff;font-size:16px;font-weight:700}
.btn-ghost{background:#ffffff;color:#6fb3b0;font-size:16px}
.icon-btn{width:18px;height:18px}
.price{color:#b42318;font-size:18px;font-weight:700}
.footer{background:#f3f4f6;color:#6b7280;font-size:14px}
.card h3{font-size:20px}
.sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}"""

HEADER = """<header class="hdr">
<a href="/"><img src="/img/logo.svg" width="160" height="40"></a>
<nav class="nav"><a href="/timetable">Timetable</a> <a href="/book">Book</a> <a href="/help">Help</a> <a href="/account/login">Sign in</a></nav>
</header>"""

PROMO = """<div class="promo">Winter fares from £19. Book by 31 January.</div>"""

FOOTER = """<footer class="footer">
<p class="muted">Saltmarsh Ferries Ltd, Harbour Office, Port Ellen. Registered in Scotland.</p>
<a href="https://social.example/saltmarsh-fb" class="social"><svg class="ico" viewBox="0 0 24 24"></svg></a>
<a href="https://social.example/saltmarsh-ig" class="social"><svg class="ico" viewBox="0 0 24 24"></svg></a>
<a href="https://social.example/saltmarsh-x" class="social"><svg class="ico" viewBox="0 0 24 24"></svg></a>
<a href="/about">About us</a> <a href="/help">Accessibility and help</a>
</footer>"""


def page(title, body, lang=' lang="en"', head_extra="", promo=False):
    t = f"<title>{title}</title>" if title else ""
    return (f'<!doctype html><html{lang}><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1{head_extra}">{t}'
            f'<link rel="stylesheet" href="/site.css"></head><body>{HEADER}{PROMO if promo else ""}<main>{body}</main>{FOOTER}</body></html>')


PAGES = {
    "/": page("Saltmarsh Ferries | Sail to the islands", """
<img src="/img/hero-harbour.jpg" alt="IMG_2041.jpg" width="1200" height="520">
<h1>Sail to the islands</h1>
<p>Daily crossings to Islay, Jura and Colonsay, with space for cars, bikes and dogs.</p>
<a href="/book" class="btn">Book a crossing</a>
<h3>Popular routes</h3>
<div class="card"><h3>Islay</h3><p>Two hours from Kennacraig.</p><a href="/routes/islay">Read more</a></div>
<div class="card"><h3>Jura</h3><p>Forty minutes from Port Askaig.</p><a href="/routes/jura">Read more</a></div>
<div class="card"><h3>Colonsay</h3><p>Two crossings a week from Oban.</p><a href="/routes/colonsay">Read more</a></div>
<h2>See the crossing</h2>
<video src="/media/crossing.mp4" controls width="640"></video>
""", promo=True),
    "/timetable": page("Timetable | Saltmarsh Ferries", """
<h1>Timetable</h1>
<select name="route"><option>Kennacraig to Port Ellen</option><option>Port Askaig to Feolin</option></select>
<table>
<tr><td>Departs</td><td>Arrives</td><td>Vessel</td></tr>
<tr><td>07:00</td><td>09:05</td><td>MV Curlew</td></tr>
<tr><td>13:30</td><td>15:35</td><td>MV Curlew</td></tr>
<tr><td>18:00</td><td>20:05</td><td>MV Eider</td></tr>
</table>
<p class="muted">Times may change in bad weather. Check before you travel.</p>
""", promo=True),
    "/book": page("Book a crossing | Saltmarsh Ferries", """
<h1>Book a crossing</h1>
<form action="/book/passengers">
<input type="text" name="from" placeholder="From">
<button type="button" class="icon-btn"><svg viewBox="0 0 24 24"></svg></button>
<input type="text" name="to" placeholder="To">
<div class="datepick" onclick="openCalendar()">Choose a date</div>
<button type="submit" class="btn">Continue</button>
</form>
"""),
    "/book/passengers": page("Passengers | Saltmarsh Ferries", """
<h1>Who is travelling?</h1>
<label for="adults">Adults</label> <input id="adults" type="number" value="1">
<button type="button" class="icon-btn" aria-label="Fewer adults">−</button>
<button type="button" class="icon-btn" aria-label="More adults">+</button>
<div class="upsell" aria-hidden="true"><p>Add a cabin for £35</p><a href="/book/cabins">Add a cabin</a></div>
<a href="/checkout" class="btn">Continue to payment</a>
"""),
    "/checkout": page("Checkout | Saltmarsh Ferries", """
<h1>Payment</h1>
<p class="price">Total £58.00</p>
<label for="card">Card number</label> <input id="card" type="text" autocomplete="cc-number">
<label for="exp">Expiry date</label> <input id="exp" type="text" autocomplete="cc-exp">
<button type="submit" class="btn">Pay £58.00</button>
<a href="/book" class="btn-ghost">Cancel</a>
""", head_extra=", maximum-scale=1, user-scalable=no"),
    "/account/login": page("Sign in | Saltmarsh Ferries", """
<h1>Sign in</h1>
<label for="email">Email</label> <input id="email" type="email" autocomplete="email">
<label for="pw">Password</label> <input id="pw" type="password" autocomplete="current-password">
<button type="submit" class="btn">Sign in</button>
<p><a href="/account/reset">Forgotten your password?</a></p>
"""),
    "/routes/islay": page("Islay crossings | Saltmarsh Ferries", """
<h1>Islay</h1>
<img src="/img/islay-beach.jpg" alt="Machir Bay on Islay, a long sandy beach under a grey sky" width="900" height="500">
<p>Crossings from Kennacraig to Port Ellen and Port Askaig take about two hours. Cars must check in 30 minutes before departure.</p>
<h2>Fares</h2>
<p>Adults from £19 one way. Children under five travel free.</p>
<img src="/img/wave-divider.svg" alt="" width="900" height="20">
<a href="/book" class="btn">Book a crossing to Islay</a>
"""),
    "/help": page(None, """
<h1>Help</h1>
<h2>Travelling with a disability</h2>
<p>Tell us at booking and our crew will help you on and off the vessel.</p>
<h2>Pets</h2>
<p>Dogs travel free on the car deck or in the pet lounge.</p>
""", lang=""),
    "/about": page("About us | Saltmarsh Ferries", """
<h1>About Saltmarsh Ferries</h1>
<p>We have sailed to the islands since 1968 and carry over 300,000 passengers a year.</p>
<h2>Our fleet</h2>
<p>MV Curlew and MV Eider each carry 90 cars and 500 passengers.</p>
"""),
    "/news/new-vessel": page("A new vessel for Islay | Saltmarsh Ferries", """
<h1>A new vessel for Islay</h1>
<img src="/img/news-new-vessel.jpg" width="900" height="500">
<p>MV Curlew joins the Islay route in March, with a lift to every deck and an accessible lounge.</p>
<p>To see the new timetable, <a href="/timetable">click here</a>.</p>
"""),
}

# What each image shows, as a person who looked at it wrote it down. Alt text drafts are
# checked against these facts; in live mode the image itself is sent as well.
IMAGES = {
    "/img/logo.svg": {"kind": "logo", "facts": "the Saltmarsh Ferries logo, a wave under the company name"},
    "/img/hero-harbour.jpg": {"kind": "photo", "facts": "a white and blue ferry leaving a small harbour at sunset; people wave from the quay"},
    "/img/news-new-vessel.jpg": {"kind": "photo", "facts": "the new vessel MV Curlew, painted white and blue, moored at a shipyard quay"},
    "/img/islay-beach.jpg": {"kind": "photo", "facts": "Machir Bay on Islay, a long sandy beach under a grey sky"},
    "/img/wave-divider.svg": {"kind": "decorative", "facts": "a decorative wave line"},
}

VIDEOS = {"/media/crossing.mp4": {"length": "2:10", "speech": True, "published": "2026-10-12"}}

TEMPLATE = ["/", "/timetable", "/book", "/book/passengers", "/checkout", "/account/login", "/routes/islay", "/help", "/about",
            "/news/new-vessel"]
_every = [(r, p) for p in TEMPLATE for r in ("image-alt", "link-name", "focus-visible", "color-contrast")]
PLANTED = set(_every) | {
    ("color-contrast", "/"), ("image-alt", "/"), ("heading-order", "/"), ("link-purpose", "/"), ("video-caption", "/"),
    ("color-contrast", "/timetable"), ("table-headers", "/timetable"), ("label", "/timetable"),
    ("label", "/book"), ("button-name", "/book"), ("target-size", "/book"), ("keyboard", "/book"),
    ("target-size", "/book/passengers"), ("aria-hidden-focus", "/book/passengers"),
    ("color-contrast", "/checkout"), ("meta-viewport", "/checkout"),
    ("html-lang", "/help"), ("document-title", "/help"),
    ("image-alt", "/news/new-vessel"), ("link-purpose", "/news/new-vessel"),
}
CONTROL = ["/account/login", "/routes/islay", "/about"]
JOURNEY = [("/", "Find a crossing"), ("/book", "Choose route and date"), ("/book/passengers", "Passengers"), ("/checkout", "Pay")]


PAY = '<button type="submit" class="btn">Pay £58.00</button>'
GO = '<button type="submit" class="btn">Continue</button>'
PULLS = [  # open pull requests on the site's own repository, for the gate
    {"number": 231, "title": "Winter code box on the booking form", "author": "Leo Hart", "branch": "marketing/winter-code", "opened": "2026-12-03",
     "edits": [{"file": "/book", "before": GO, "after": '<div class="promo-cta" onclick="applyWinterCode()">Apply winter code</div>\n' + GO}]},
    {"number": 232, "title": "Quieter footer", "author": "Ines Moreau", "branch": "design/footer", "opened": "2026-12-03",
     "edits": [{"file": "css", "before": ".footer{background:#f3f4f6;color:#6b7280;font-size:14px}",
                "after": ".footer{background:#f3f4f6;color:#8b93a1;font-size:14px}\n.footer a{color:#7c8aa0}"}]},
    {"number": 233, "title": "Swap button as a component", "author": "Tom Becker", "branch": "refactor/swap-button", "opened": "2026-12-02",
     "edits": [{"file": "/book", "before": '<button type="button" class="icon-btn"><svg viewBox="0 0 24 24"></svg></button>',
                "after": '<button type="button" class="icon-btn swap" data-part="swap"><svg viewBox="0 0 24 24"></svg></button>'}]},
    {"number": 234, "title": "Focus the pay button first", "author": "Tom Becker", "branch": "checkout/fast-pay", "opened": "2026-12-04",
     "edits": [{"file": "/checkout", "before": PAY, "after": PAY.replace('class="btn"', 'class="btn" tabindex="1"')}]},
    {"number": 235, "title": "Winter opening hours on the help page", "author": "Leo Hart", "branch": "content/winter-hours", "opened": "2026-12-04",
     "edits": [{"file": "/help", "before": "<p>Dogs travel free on the car deck or in the pet lounge.</p>",
                "after": "<p>Dogs travel free on the car deck or in the pet lounge.</p>\n<h4>Winter opening hours</h4>\n<p>The harbour office is open 08:00 to 16:00 until March.</p>"}]},
]


# Reports waiting on the day of the audit, and how the booking page looked when it was last tested by hand
VOICES = [
    {"path": "/book", "who": "keyboard", "day": "2026-12-03", "contact": "m.rowe@example.com", "text": "I can't pick a date with the keyboard, the calendar never opens when I press enter."},
    {"path": "/checkout", "who": "low-vision", "day": "2026-12-01", "contact": "ada@example.com", "text": "I tried to zoom in on my phone to read the total and pinch does nothing."},
    {"path": "/", "who": "deaf", "day": "2026-12-02", "contact": "j.lind@example.com", "text": "The crossing video has no subtitles so I don't know what is said."},
    {"path": "/news/new-vessel", "who": "screen-reader", "day": "2026-12-03", "contact": "", "text": "A picture there is read as a file name."},
    {"path": "/account/login", "who": "cognitive", "day": "2026-12-04", "contact": "sam.k@example.com", "text": "I forget my password every time and the reset mail never comes."},
]
OLD_DATE = ('<div class="datepick" onclick="openCalendar()">Choose a date</div>', '<label for="day">Date</label><input id="day" type="date">')
# What axe-core 4.11 would report for two pages in a browser, with the scripts running
AXE = [
    {"url": "https://saltmarsh-ferries.example/account/login", "testEngine": {"name": "axe-core", "version": "4.11.0"}, "passes": [{"id": "target-size"}, {"id": "label"}],
     "violations": [{"id": "autocomplete-valid", "impact": "serious", "tags": ["cat.forms", "wcag21aa", "wcag135"], "help": "Sign-in fields don't say what they are for",
                     "nodes": [{"html": '<input id="email" type="email">', "target": ["#email"], "failureSummary": "Fix any of the following:\n  the autocomplete attribute is missing"}]}],
     "incomplete": []},
    {"url": "https://saltmarsh-ferries.example/book", "testEngine": {"name": "axe-core", "version": "4.11.0"}, "passes": [{"id": "document-title"}],
     "violations": [{"id": "button-name", "impact": "critical", "tags": ["wcag2a", "wcag412"], "help": "Buttons must have discernible text",
                     "nodes": [{"html": '<button type="button" class="icon-btn" data-ready="">', "target": [".icon-btn"], "failureSummary": "Fix any of the following:\n  Element does not have inner text"}]},
                    {"id": "nested-interactive", "impact": "serious", "tags": ["wcag2a", "wcag412"], "help": "The open calendar puts buttons inside a button",
                     "nodes": [{"html": '<div role="button" class="cal-day">', "target": [".cal-day"], "failureSummary": "Fix any of the following:\n  Element has focusable descendants"}]}],
     "incomplete": [{"id": "color-contrast-enhanced", "impact": "serious", "tags": ["wcag1413"], "help": "Content on hover", "nodes": [{"html": '<div class="cal-tip">', "target": [".cal-tip"]}]}]},
]


def site():
    """A fresh copy of the site, so fixes can be tried on it without touching the original."""
    return {"pages": dict(PAGES), "css": CSS}
