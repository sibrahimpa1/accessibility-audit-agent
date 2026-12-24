"""The exception register. An exception says why a barrier stays for now, on what ground, what people
can do instead and until when. The accessibility lead proposes one and the client, who carries the
legal duty, decides. The grounds come from Directive (EU) 2019/882 (the European Accessibility Act);
what each one needs is checked here. An exception never changes the conformance table: the criterion
is still not met. It moves the barrier to its own part of the statement, holds its deadline and lets
the pull request gate accept that one barrier, until the day it ends."""
from datetime import date, timedelta

from . import site as S

GROUNDS = {
    "scheduled": ("Fix scheduled", "Not an exemption", 90),
    "burden": ("Disproportionate burden", "Art. 14(1)(b)", 5 * 365),
    "alteration": ("Fundamental alteration", "Art. 14(1)(a)", 5 * 365),
    "old-media": ("Media published before 28 June 2025", "Art. 2(4)(a)", 5 * 365),
    "third-party": ("Third-party content", "Art. 2(4)(d)", 365),
}
MEDIA_CUTOFF = "2025-06-28"
JOURNEY_DAYS = 30   # the longest a barrier that blocks a booking step may stay, whatever the ground
READY_HOURS = 8     # a proved fix this small contradicts a claim that fixing is a burden
SOON = 14


def key(cause):
    return f"{cause['rule']}|{cause['sig']}"


def day_of(v):
    try:
        d = date.fromisoformat(v)
    except (TypeError, ValueError):
        return None
    return d if d.isoformat() == v else None


def blocks_step(cause, findings):
    steps = [p for p, _ in S.JOURNEY]
    return cause["impact"] == "critical" and any(
        f["rule"] == cause["rule"] and f["sig"] == cause["sig"] and f["path"] in steps for f in findings)


def problems(e, cause, fix, findings, today):
    """Why this exception can't be accepted, in the order a person would fix it. Empty means it can."""
    out = []
    if not isinstance(e.get("ground"), str) or e["ground"] not in GROUNDS:
        return ["Choose a ground."]
    longest = GROUNDS[e["ground"]][2]
    until, now = day_of(e.get("until")), date.fromisoformat(today)
    if len(str(e.get("reason") or "").split()) < 5:
        out.append("Give the reason in a full sentence.")
    if len(str(e.get("reason") or "")) > 1000 or len(str(e.get("instead") or "")) > 1000:
        out.append("Keep each text under 1,000 characters.")
    step = blocks_step(cause, findings)
    if step and len(str(e.get("instead") or "").split()) < 4:
        out.append("This barrier stops people booking. Say how they can book instead.")
    if until is None or until <= now:
        out.append("Choose an end date after today.")
    else:
        if step:
            longest = min(longest, JOURNEY_DAYS)
        if until > now + timedelta(days=longest):
            out.append(f"The longest this can run is {longest} days, to {(now + timedelta(days=longest)).isoformat()}.")
    if e["ground"] == "burden":
        fc, rc = e.get("fix_cost"), e.get("run_cost")
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x < 1e12 for x in (fc, rc)):
            out.append("Enter the cost of the fix and the yearly cost of running the service.")
        if e.get("funded"):
            out.append("Outside funding for accessibility rules this ground out (Art. 14(6)).")
        if fix and not fix["ticket"] and fix["hours"] <= READY_HOURS:
            out.append(f"{fix['id']} clears this in {fix['hours']:g} h, so it isn't a disproportionate burden.")
    if e["ground"] == "old-media":
        if cause["rule"] != "video-caption":
            out.append("This ground only covers recorded audio and video.")
        else:
            late = [v["published"] for src, v in S.VIDEOS.items() if src in cause["sig"] and v["published"] >= MEDIA_CUTOFF]
            if late:
                out.append(f"This video was published on {late[0]}, after 28 June 2025.")
    if e["ground"] == "third-party" and not ("src=\"http" in cause["sig"] and S.DOMAIN not in cause["sig"]):
        out.append("This barrier is in the site's own code, not third-party content.")
    return out


def state(e, today):
    """proposed, declined, withdrawn, closed, ended, ending (within two weeks) or active."""
    if e["status"] != "accepted":
        return e["status"]
    left = (date.fromisoformat(e["until"]) - date.fromisoformat(today)).days
    return "ended" if left < 0 else "ending" if left <= SOON else "active"


def in_force(exceptions, today):
    return [e for e in exceptions if state(e, today) in ("active", "ending")]


def clean(e):
    """Only the fields an exception has, trimmed."""
    text = lambda k: str(e.get(k) or "").strip()  # noqa: E731
    out = {"ground": e.get("ground"), "reason": text("reason"), "instead": text("instead"), "until": e.get("until")}
    if e.get("ground") == "burden":
        out.update(fix_cost=e.get("fix_cost"), run_cost=e.get("run_cost"), funded=bool(e.get("funded")))
    return out
