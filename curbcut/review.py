"""Approvals and shipping. The accessibility lead approves every fix; anything that changes how the
site looks (colours, focus ring, target size) also needs the brand owner, who may pick a palette
colour that still passes. Only the front-end lead ships, as a pull request to the site's repo, once
per fix. A fix whose source changed since the audit is refused until the site is audited again.
The client reads everything and signs the accessibility statement once the lead marks it ready."""
import hashlib

from . import fixes as F

PEOPLE = {"priya": {"name": "Priya Nair", "role": "a11y", "title": "Accessibility lead"},
          "ines": {"name": "Ines Moreau", "role": "brand", "title": "Brand and design"},
          "tom": {"name": "Tom Becker", "role": "dev", "title": "Front-end lead"},
          "ruth": {"name": "Ruth Ellis", "role": "client", "title": "Digital manager, Saltmarsh Ferries"}}
ROLE_NAME = {"a11y": "the accessibility lead", "brand": "the brand owner", "dev": "the front-end lead", "client": "the client"}


def target_file(op):
    if op[0] == "css":
        return "static/site.css"
    if op[0] == "all":
        return "templates/base.html" if any(s in op[1] for s in ("logo.svg", "social", "nav")) else "templates/content (all pages)"
    return "pages" + (op[1] if op[1] != "/" else "/index") + ".html"


def pull_request(fx):
    files = [{"path": target_file(op), "before": op[-2], "after": op[-1]} for op in fx["ops"]]
    return {"repo": "saltmarsh/website", "branch": "a11y/" + fx["id"].lower(), "base": "main",
            "title": f"{fx['title']} (WCAG {fx['sc']})", "body": fx["note"], "files": files, "labels": ["accessibility"]}


class MockGitHub:
    """Records the pull requests a real repo would receive. The branch name is the idempotency key."""

    def __init__(self):
        self.prs = {}

    def open_pr(self, pr):
        if pr["branch"] in self.prs:
            return {"status": "exists", "number": self.prs[pr["branch"]]["number"]}
        pr = dict(pr, number=100 + len(self.prs) + 1)
        self.prs[pr["branch"]] = pr
        return {"status": "opened", "number": pr["number"]}


class Board:
    def __init__(self, web, fixes):
        self.web, self.fixes = web, {f["id"]: f for f in fixes}
        self.state = {fid: {"approved_by": {}, "rejected": None, "shipped": False, "assignee": None, "pr": None, "colour": None} for fid in self.fixes}
        self.log, self.gh = [], MockGitHub()
        self.statement = {"ready_by": None, "signed_by": None}

    def _who(self, who):
        if who not in PEOPLE:
            raise PermissionError("unknown person")
        return PEOPLE[who]

    def approve(self, fid, who):
        p, fx, st = self._who(who), self.fixes[fid], self.state[fid]
        if fx["ticket"]:
            raise ValueError("a ticket is assigned to a person, not approved")
        if p["role"] not in fx["approvals"]:
            raise PermissionError(f"{p['title']} can't approve this; it needs " + " and ".join(ROLE_NAME[r] for r in fx["approvals"]))
        if st["shipped"] or st["rejected"]:
            raise ValueError("this fix is already " + ("shipped" if st["shipped"] else "rejected"))
        if fx.get("draft") and fx["draft"]["source"] == "claude" and fx["draft"]["problems"]:
            raise ValueError("the draft failed its checks")
        st["approved_by"][p["role"]] = who
        self.log.append(("approve", fid, who))
        return self.ready(fid)

    def choose_colour(self, fid, who, colour):
        p, fx = self._who(who), self.fixes[fid]
        if p["role"] != "brand":
            raise PermissionError("the brand owner picks the colour")
        if not fx.get("swatch"):
            raise ValueError("this fix has no colour to choose")
        if self.state[fid]["shipped"]:
            raise ValueError("this fix is already shipped")
        self.fixes[fid] = F.recolour(fx, colour, self.web["css"])
        self.state[fid]["colour"] = self.fixes[fid]["swatch"]["after"]
        self.state[fid]["approved_by"].pop("a11y", None)  # a new colour is a new change: the lead looks again
        self.log.append(("colour", fid, colour))

    def reject(self, fid, who, reason):
        p = self._who(who)
        if p["role"] == "client":
            raise PermissionError("the client comments; the team decides")
        if self.state[fid]["shipped"]:
            raise ValueError("this fix is already shipped")
        if not isinstance(reason, str) or len(reason.split()) < 3:
            raise ValueError("say why in a few words")
        self.state[fid]["rejected"] = {"by": who, "reason": reason}
        self.log.append(("reject", fid, who))

    def reopen(self, fid, who):
        if self._who(who)["role"] == "client":
            raise PermissionError("the client comments; the team decides")
        if not self.state[fid]["rejected"]:
            raise ValueError("this fix isn't rejected")
        self.state[fid]["rejected"] = None
        self.log.append(("reopen", fid, who))

    def assign(self, fid, who, to):
        if self._who(who)["role"] != "a11y":
            raise PermissionError("the accessibility lead assigns tickets")
        self.state[fid]["assignee"] = to
        self.log.append(("assign", fid, to))

    def ready(self, fid):
        fx, st = self.fixes[fid], self.state[fid]
        return not fx["ticket"] and not st["rejected"] and all(r in st["approved_by"] for r in fx["approvals"])

    def check_ship(self, fid, who):
        """Everything that must hold before a pull request is opened. Returns None when already shipped."""
        p, fx, st = self._who(who), self.fixes[fid], self.state[fid]
        if p["role"] != "dev":
            raise PermissionError("only the front-end lead ships")
        if not self.ready(fid):
            missing = [ROLE_NAME[r] for r in fx["approvals"] if r not in st["approved_by"]]
            raise PermissionError("not approved yet: needs " + " and ".join(missing) if missing else "this fix can't ship")
        if st["shipped"]:
            return None
        if not F.still_applies(self.web, fx):
            raise ValueError("the source changed since the audit; audit again before shipping")
        return pull_request(fx)

    def commit_ship(self, fid, who, number):
        F.apply(self.web, self.fixes[fid])
        self.state[fid]["shipped"], self.state[fid]["pr"] = True, number
        self.log.append(("ship", fid, who))
        return {"status": "shipped", "pr": number, "key": hashlib.sha256(fid.encode()).hexdigest()[:12]}

    def ship(self, fid, who):
        pr = self.check_ship(fid, who)
        if pr is None:
            return {"status": "already shipped", "pr": self.state[fid]["pr"]}
        return self.commit_ship(fid, who, self.gh.open_pr(pr)["number"])

    def statement_ready(self, who):
        if self._who(who)["role"] != "a11y":
            raise PermissionError("the accessibility lead marks the statement ready")
        self.statement["ready_by"] = who

    def sign_statement(self, who):
        if self._who(who)["role"] != "client":
            raise PermissionError("the client signs the statement for Saltmarsh Ferries")
        if not self.statement["ready_by"]:
            raise ValueError("the accessibility lead hasn't marked the statement ready")
        self.statement["signed_by"] = who
