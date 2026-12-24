"""Release planning: which fixes to do with the hours there are. The goal is people getting through the
booking journey, not points. A group gets through when nothing critical stands in its way at any step,
and easily when nothing serious does either. Every combination of goals (3 levels for each of 6
groups) is priced and the best one that fits is taken, so the answer is exact when each finding
has one fix, as in the queue; with a choice, the cheapest fix for each finding is assumed. Hours
left over go to the fixes that raise the score most (a knapsack over half hours)."""
from itertools import product

from . import rules as R

STUCK, THROUGH, EASY = 0, 1, 2
NEEDS = {THROUGH: ("critical",), EASY: ("critical", "serious")}


def clears(fx, findings, causes):
    """The findings a fix clears: measured for a code fix, its own cause for a ticket."""
    if not fx["ticket"]:
        keys = {tuple(k) for k in fx["resolves"]}
        return [i for i, f in enumerate(findings) if (f["rule"], f["path"], f.get("css") or f["snippet"]) in keys]
    own = [(c["rule"], c["sig"]) for c in causes if c["id"] in fx["causes"]]
    return [i for i, f in enumerate(findings) if (f["rule"], f["sig"]) in own]


def requirements(findings, fixes, steps):
    """For each group and level: the cheapest fix for every finding in its way, or None when a
    finding has no fix. fixes: [{id, hours, clears}]."""
    by = {}
    for n, fx in enumerate(fixes):
        for i in fx["clears"]:
            if i not in by or fx["hours"] < fixes[by[i]]["hours"]:
                by[i] = n
    out = {}
    for g in R.PEOPLE:
        for level, impacts in NEEDS.items():
            need = 0
            for i, f in enumerate(findings):
                if f["path"] in steps and g in f["people"] and f["impact"] in impacts:
                    need = None if i not in by or need is None else need | 1 << by[i]
            out[(g, level)] = need
    return out


def cost(mask, fixes):
    return sum(fx["hours"] for n, fx in enumerate(fixes) if mask >> n & 1)


def plan(findings, causes, fixes, steps, hours, must=()):
    """findings and causes are what is open now; fixes are the ones not shipped yet."""
    req = requirements(findings, fixes, steps)
    groups = list(R.PEOPLE)
    best = (-1, 0, 0, None)
    for levels in product((STUCK, THROUGH, EASY), repeat=len(groups)):
        mask, value = 0, 0
        for g, lv in zip(groups, levels):
            if lv == STUCK:
                continue
            m = req[(g, lv)]
            if m is None:
                mask = None
                break
            mask |= m
            value += (1000 if g in must else 20) + (lv - 1)
        if mask is None:
            continue
        c = cost(mask, fixes)
        if c <= hours and (value, -c) > (best[0], -best[1]):
            best = (value, c, mask, levels)
    core = best[2]
    # hours left over: the fixes that lift the score most
    done = {i for n, fx in enumerate(fixes) if core >> n & 1 for i in fx["clears"]}
    open_causes = [(4 * c["weight"], {i for i, f in enumerate(findings) if (f["rule"], f["sig"]) == (c["rule"], c["sig"])} - done) for c in causes]
    items = []
    taken = set()
    for n, fx in enumerate(fixes):
        if core >> n & 1:
            continue
        gain = 0
        for k, (w, left) in enumerate(open_causes):
            if k not in taken and left and left <= set(fx["clears"]):
                gain += int(w)
                taken.add(k)
        if gain:
            items.append((n, int(fx["hours"] * 2), gain))
    room = int((hours - best[1]) * 2)
    table = [[0] * (room + 1)]
    for n, h, g in items:
        prev = table[-1]
        table.append([max(prev[r], prev[r - h] + g if r >= h else -1) for r in range(room + 1)])
    extra, r = [], room
    for k in range(len(items), 0, -1):
        if table[k][r] != table[k - 1][r]:
            extra.append(items[k - 1])
            r -= items[k - 1][1]
    extra.sort(key=lambda x: (-x[2] / x[1], x[0]))
    # the order of work: whoever can be let through soonest goes first
    order, marks, have, spent = [], [], 0, 0
    want = [(g, THROUGH) for g, lv in zip(groups, best[3]) if lv] + [(g, EASY) for g, lv in zip(groups, best[3]) if lv == EASY]
    while want:
        want.sort(key=lambda x: (x[1], x[0] not in must, cost(req[x] & ~have, fixes), groups.index(x[0])))
        g = want.pop(0)
        todo = [n for n in range(len(fixes)) if (req[g] & ~have) >> n & 1]
        for n in sorted(todo, key=lambda n: (fixes[n]["hours"], n)):
            order.append(fixes[n]["id"])
            spent += fixes[n]["hours"]
        have |= req[g]
        if todo or g[1] == THROUGH:
            marks.append({"group": g[0], "level": g[1], "at": spent, "after": len(order)})
    for n, _, _ in extra:
        order.append(fixes[n]["id"])
        have |= 1 << n
        spent += fixes[n]["hours"]
    # what one more step would cost
    behind = [(cost(req[(g, THROUGH)] & ~core, fixes) - (hours - best[1]), groups.index(g), g) for g, lv in zip(groups, best[3])
              if not lv and req[(g, THROUGH)] is not None]
    nxt = min(behind) if behind else None
    return {"order": order, "hours": spent, "core": sum(1 for n in range(len(fixes)) if core >> n & 1), "marks": marks,
            "levels": dict(zip(groups, best[3])), "next": {"group": nxt[2], "hours": nxt[0]} if nxt else None}


def journey_hours(findings, fixes, steps):
    """What it costs to get every group through that can get through."""
    req, mask = requirements(findings, fixes, steps), 0
    for g in R.PEOPLE:
        mask |= req[(g, THROUGH)] or 0
    return cost(mask, fixes)
