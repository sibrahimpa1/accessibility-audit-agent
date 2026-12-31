"""The week in one message, assembled by code from what is stored. Each line is a fact somebody can
open, and the first thing to do is named."""
from . import rules as R

WEEK = 7 * 86400


def _n(n, one, many=None):
    return f"{n} {one if n == 1 else many or one + 's'}"


def through(journey):
    """The groups who get to the end of the booking."""
    return [g for g in R.PEOPLE if all(row[g] != "blocked" for row in journey.values())]


def build(svc, now):
    runs = svc.s.list("run")
    if not runs:
        return {"score": None, "was": None, "through": 0, "groups": len(R.PEOPLE), "lines": [], "first": "Run the first audit"}
    last = runs[-1]
    before = next((r for r in reversed(runs) if r["ts"] <= now - WEEK + 3600), runs[0])
    since = [r for r in runs if r["ts"] > before["ts"]]
    late, dated = svc.s.list("deadline", status="overdue"), svc.s.list("deadline", status="open")
    soon = sorted((d for d in dated if d["due_ts"] - now < WEEK), key=lambda d: d["due_ts"])
    waiting, fixed = svc.s.list("visitor", status="new"), svc.s.list("visitor", status="fixed")
    stale = sorted(sc for sc, m in svc.tested().items() if m.get("stale"))
    blocked = [g for g in svc.s.list("gate", status="open") if g["verdict"] != "pass"]
    alerts, st = svc.s.list("alert", status="open"), svc.s.get("statement", "current")
    new, gone = sum(len(r["new"]) for r in since), sum(r["gone"] for r in since)
    lines = []
    if new or gone:
        lines.append(", ".join(([_n(new, "new finding")] if new else []) + ([_n(gone, "finding") + " cleared"] if gone else [])))
    if alerts:
        lines.append(f"{_n(len(alerts), 'step')} of the booking worse than before")
    if late:
        lines.append(f"{_n(len(late), 'barrier')} overdue: {late[0]['title']}")
    if soon:
        lines.append(f"{_n(len(soon), 'barrier')} due this week: {soon[0]['title']}, {soon[0]['due']}")
    if waiting:
        lines.append(f"{_n(len(waiting), 'visitor')} waiting for an answer")
    if fixed:
        lines.append(f"{_n(len(fixed), 'visitor')} to tell that the barrier is gone")
    if stale:
        lines.append(f"{_n(len(stale), 'manual test')} out of date: {', '.join(stale[:4])}{' and others' if len(stale) > 4 else ''}")
    if blocked:
        lines.append(f"{_n(len(blocked), 'pull request')} blocked by the gate")
    if st and st["_status"] == "needs review":
        lines.append("The signed statement no longer matches the site")
    first = (f"{alerts[0]['worse'][0]['step']}: {R.PEOPLE[alerts[0]['worse'][0]['who']].lower()} are {alerts[0]['worse'][0]['to']}" if alerts else f"Fix {late[0]['title'].lower()}, due {late[0]['due']}" if late
             else f"Answer {waiting[0]['id']} about {waiting[0]['path']}" if waiting else f"Test {stale[0]} again" if stale else f"Fix {soon[0]['title'].lower()}, due {soon[0]['due']}" if soon
             else "Review the statement" if st and st["_status"] == "needs review" else "Nothing is waiting")
    return {"score": last["score"], "was": before["score"], "through": len(through(last["journey"])), "groups": len(R.PEOPLE), "lines": lines, "first": first}


def text(d):
    if d["score"] is None:
        return d["first"]
    move = "" if d["score"] == d["was"] else f", {'up' if d['score'] > d['was'] else 'down'} from {d['was']}"
    last = "Nothing is waiting." if d["first"] == "Nothing is waiting" else f"First: {d['first']}."
    return "\n".join([f"Accessibility this week: score {d['score']}{move}. {d['through']} of {d['groups']} groups can book.", *("- " + x for x in d["lines"]), last])
