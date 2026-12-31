"""The service around the audit: audits on every publish and every week, fixes shipped as pull
requests and verified by a re-audit, remediation deadlines, and an accessibility statement that
stays true, as background jobs with roles and a hash-chained audit log.

- When the CMS publishes a page, a webhook queues an audit of that page within a minute. Every
  Monday the whole site is audited. Findings are compared with the last audit by fingerprint
  (rule, page, element). A new finding that makes a step of the booking journey worse for a group
  of people (gets through to hard or blocked) raises an alert naming the step and the people.
- Fixes ship only after the approvals they need, as one pull request per fix through its own job.
  The branch name is the idempotency key, so a GitHub timeout retries without opening a second pull
  request. An hour later a re-audit checks that every finding the fix was meant to clear is gone.
- Every open root cause has a deadline by impact (critical 14 days, serious 30, moderate 60). A
  daily job flags what is overdue and escalates it to the client.
- A pull request is audited before it is merged (curbcut/gate.py): what it makes worse blocks it, what
  was there already doesn't. Exceptions, focus orders and the policy feed the same verdict.
- The signed accessibility statement is tied to the conformance it describes. If an audit finds the
  site has got worse, or better, the statement is marked for review and has to be signed again.
"""
from __future__ import annotations

import calendar
import copy
import hashlib
import json
import logging
import os
import re
import time
from contextlib import contextmanager

from . import (audit as A, browser as Br, digest as Dg, evidence as Ev, exceptions as X, fixes as F, focus, gate as G, plan as P, report as Rp, rules as R, site as S, visitors as V)
from .platform.adapters import Mock
from .platform.audit import Audit
from .platform.auth import Forbidden, Roles
from .platform.jobs import Jobs, Permanent
from .platform.store import Store
from .review import Board, pull_request

log = logging.getLogger("curbcut")

USERS = {"priya": {"name": "Priya Nair", "role": "Accessibility lead"}, "ines": {"name": "Ines Moreau", "role": "Brand owner"},
         "tom": {"name": "Tom Becker", "role": "Front-end lead"}, "ruth": {"name": "Ruth Ellis", "role": "Client"},
         "sam": {"name": "Sam Okafor", "role": "Admin"}}
PERMISSIONS = {
    "audit.run": ["Accessibility lead", "Front-end lead", "Admin"], "fix.approve": ["Accessibility lead", "Brand owner"],
    "fix.reject": ["Accessibility lead", "Brand owner", "Front-end lead"], "fix.ship": ["Front-end lead"], "ticket.assign": ["Accessibility lead"], "statement.ready": ["Accessibility lead"],
    "statement.sign": ["Client"], "errors.manage": ["Admin"], "settings.edit": ["Admin"],
    "focus.edit": ["Accessibility lead"], "manual.record": ["Accessibility lead"], "exception.propose": ["Accessibility lead"],
    "exception.decide": ["Client"], "gate.open": ["Front-end lead", "Accessibility lead", "Brand owner"], "gate.merge": ["Front-end lead"],
    "gate.policy": ["Accessibility lead"], "browser.import": ["Accessibility lead", "Front-end lead"],
    "visitor.read": ["Accessibility lead", "Brand owner", "Front-end lead", "Client", "Admin"], "visitor.contact": ["Accessibility lead", "Client"],
    "visitor.match": ["Accessibility lead"], "visitor.reply": ["Accessibility lead", "Client"],
    "ops.read": ["Accessibility lead", "Front-end lead", "Admin"], "logs.read": ["Admin"], "jobs.run": ["Front-end lead", "Admin"],
    "read": ["Accessibility lead", "Brand owner", "Front-end lead", "Client", "Admin"],
}
DEFAULT_SETTINGS = {"audit_weekday": "Mon", "audit_hour": 6, "verify_after_min": 60, "alert_channel": "#accessibility",
                    "deadline_days": {"critical": 14, "serious": 30, "moderate": 60, "minor": 90}, "gate_policy": dict(G.POLICY),
                    "reply_days": 3, "visitor_fix_days": 10, "retest_days": Ev.MAX_DAYS}
ENV = {"CMS webhook": ["CMS_WEBHOOK_SECRET"], "Site fetcher": ["SITE_ORIGIN"], "GitHub": ["GITHUB_TOKEN", "SITE_REPO"], "GitHub checks": ["GITHUB_TOKEN", "SITE_REPO"],
       "Jira": ["JIRA_URL", "JIRA_TOKEN"], "Slack": ["SLACK_WEBHOOK_URL"], "Email": ["SMTP_URL", "MAIL_FROM"], "Webhook": ["CURBCUT_WEBHOOK_URL", "CURBCUT_WEBHOOK_SECRET"], "Claude": ["ANTHROPIC_API_KEY"]}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MAX_PAGE = 1_000_000  # characters of HTML in one published page
RANK = {"ok": 0, "friction": 1, "hard": 2, "blocked": 3}
STEP = dict(S.JOURNEY)
KEEP_CONTACT = 30 * 86400  # how long after a report is closed its email address is kept


def fmt(ts):
    t = time.gmtime(ts)
    return f"{time.strftime('%a', t)} {t.tm_mday} {time.strftime('%b', t)} {t.tm_hour:02d}:{t.tm_min:02d}"


def day(ts):
    t = time.gmtime(ts)
    return f"{t.tm_mday} {time.strftime('%b', t)}"


def iso(ts):
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def check_setting(k, v):
    """Settings are used by jobs that nobody watches, so a bad value is refused here."""
    whole = lambda x, lo, hi: isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi  # noqa: E731
    ok = {"audit_weekday": lambda: v in WEEKDAYS, "audit_hour": lambda: whole(v, 0, 23), "verify_after_min": lambda: whole(v, 1, 1440),
          "alert_channel": lambda: isinstance(v, str) and re.fullmatch(r"#[a-z0-9_-]{1,79}", v) is not None,
          "deadline_days": lambda: isinstance(v, dict) and set(v) == set(DEFAULT_SETTINGS["deadline_days"]) and all(whole(d, 1, 365) for d in v.values()),
          "reply_days": lambda: whole(v, 1, 30), "visitor_fix_days": lambda: whole(v, 1, 90), "retest_days": lambda: whole(v, 30, 730),
          "gate_policy": lambda: bool(G.check_policy(v))}
    if not ok[k]():
        raise ValueError(f"{k} can't be set to that value")


def bare(r):
    return {k: v for k, v in r.items() if not k.startswith("_")}


def fp(f):
    return f"{f['rule']}|{f['path']}|{f.get('css') or f['snippet']}"


class GitHubOut:
    """Board opens pull requests through this: the GitHub adapter is called first, so a timeout
    fails the job before anything is recorded; the branch name makes the retry a no-op."""

    def __init__(self, adapter, inner):
        self.adapter, self.inner = adapter, inner

    @property
    def prs(self):
        return self.inner.prs

    def open_pr(self, pr):
        if pr["branch"] not in self.inner.prs:
            self.adapter.call("open_pr", repo=pr["repo"], branch=pr["branch"], title=pr["title"])
        return self.inner.open_pr(pr)


class Service:
    def __init__(self, web=None, store=None, adapters=None):
        self.s = store or Store()
        self.audit = Audit(self.s)
        self.jobs = Jobs(self.s, self.audit, base_delay=300)
        self.roles = Roles(USERS, PERMISSIONS)
        saved = self.s.get("site", "baseline")
        self.baseline = {"pages": saved["pages"], "css": saved["css"]} if saved else F.copy(web or S.site())
        if not saved:
            self.s.put("site", "baseline", self.baseline)
        self.web = F.copy(self.baseline)
        self.base = A.run(F.copy(self.baseline))
        self.fixes = F.propose(self.baseline, self.base["findings"], self.base["causes"])
        self.fx = {f["id"]: f for f in self.fixes}
        self.board = Board(self.web, self.fixes)
        self.adapters = adapters or {k: Mock(k) for k in ENV}
        self.board.gh = GitHubOut(self.adapters["GitHub"], self.board.gh)
        self.jobs.handler("gate.report")(lambda p, j: self._send_report(p))
        self.changes = []
        self._load()
        if self.s.count("focus") == 0:
            self._first_contracts()
        for k, v in DEFAULT_SETTINGS.items():
            if self.s.setting(k) is None:
                self.s.set_setting(k, v)
        self.jobs.handler("audit.run")(lambda p, j: self._audit(p))
        self.jobs.handler("fix.ship")(lambda p, j: self._ship(p))
        self.jobs.handler("deadline.check")(lambda p, j: self._atomic(self._deadlines, p))
        self.jobs.handler("notify")(lambda p, j: self.adapters["Email" if p.get("email") else "Slack"].call(
            "send", to=self._address(p["email"]) if p.get("email") else self.s.setting("alert_channel"), text=p["text"]))
        self.jobs.handler("visitor.reply")(lambda p, j: self._send_reply(p))
        self.jobs.handler("digest.send")(lambda p, j: self._send_digest(p))
        self.jobs.handler("hook.send")(lambda p, j: self.adapters["Webhook"].call("send", **p))

    # ---------------------------------------------------------------- state that survives a restart
    def _load(self):
        """Put the site, the approvals and the pull requests back as the store has them."""
        cur = self.s.get("site", "current")
        if cur:
            self.web["pages"], self.web["css"] = dict(cur["pages"]), cur["css"]
        for r in self.s.list("board"):
            fid = r["id"]
            if fid not in self.fx:
                continue
            self.board.state[fid].update(r["state"])
            if r["state"].get("colour"):
                self.board.fixes[fid] = self.fx[fid] = F.recolour(self.fx[fid], r["state"]["colour"], self.baseline["css"])
        for r in self.s.list("pull"):
            self.board.gh.prs[r["branch"]] = {k: v for k, v in r.items() if not k.startswith("_")}
        self.changes[:] = [{k: v for k, v in c.items() if not k.startswith("_")} for c in self.s.list("change")]

    def _save(self, fid):
        self.s.put("board", fid, {"id": fid, "state": self.board.state[fid]})

    def _save_site(self):
        self.s.put("site", "current", {"pages": self.web["pages"], "css": self.web["css"]})
        self._recheck()

    @contextmanager
    def change(self):
        """One change to the shared state: saved completely, or put back as it was."""
        with self.s.tx():
            before = (copy.deepcopy(self.board.state), dict(self.board.fixes), dict(self.fx), F.copy(self.web), list(self.changes), dict(self.board.gh.prs))
            try:
                yield
            except BaseException:
                self.board.state, self.board.fixes, self.fx = before[:3]
                self.web["pages"], self.web["css"] = before[3]["pages"], before[3]["css"]
                self.changes[:] = before[4]
                self.board.gh.prs.clear()
                self.board.gh.prs.update(before[5])
                raise

    def _atomic(self, fn, *a):
        with self.s.tx():
            return fn(*a)

    def tick(self):
        """Called by the worker every few seconds: queue what the calendar asks for. The date in each
        key makes a repeat call, or a restart, a no-op."""
        t = time.gmtime(self.s.clock())
        if WEEKDAYS[t.tm_wday] == self.s.setting("audit_weekday") and t.tm_hour >= self.s.setting("audit_hour"):
            self.run_audit(None, "weekly")
        if t.tm_hour >= 8:
            self.check_deadlines()
        if WEEKDAYS[t.tm_wday] == self.s.setting("audit_weekday") and t.tm_hour >= max(8, self.s.setting("audit_hour")):
            self.send_digest()

    def _require(self, user, perm):
        try:
            return self.roles.require(user, perm)
        except Forbidden as e:
            self.audit.record(user, "refused", perm, {"why": str(e)}, USERS.get(user, {}).get("role"))
            raise

    def _refuse(self, user, perm, why):
        self.audit.record(user, "refused", perm, {"why": why}, USERS[user]["role"])
        raise Forbidden(why)

    def _who(self, user):
        return USERS[user]["role"] if user in USERS else None

    def notify(self, text, key, email=None):
        self.jobs.enqueue("notify", {"text": text, "email": email}, key=key)

    def hook(self, event, id, data):
        """An event for the client's own systems. The id is the same on every attempt, so the receiver can drop repeats."""
        self.jobs.enqueue("hook.send", {"id": id, "event": event, "data": data, "at": int(self.s.clock())}, key=f"hook:{id}")

    def _address(self, user):
        """A person's address, from CURBCUT_MAIL_TO ("ruth:ruth@example.com,priya:..."). The stand-in needs none."""
        if isinstance(self.adapters["Email"], Mock):
            return user
        known = dict(x.strip().split(":", 1) for x in os.environ.get("CURBCUT_MAIL_TO", "").split(",") if ":" in x)
        if user not in known:
            raise Permanent(f"CURBCUT_MAIL_TO has no address for {user}")
        return known[user].strip()

    # ---------------------------------------------------------------- audits
    def run_audit(self, user, reason="weekly", pages=None, delivery=None):
        if user is not None:
            self._require(user, "audit.run")
        now = self.s.clock()
        key = f"audit:weekly:{iso(now)}" if reason == "weekly" else f"audit:{reason}:{delivery or int(now)}"
        r = self.jobs.enqueue("audit.run", {"reason": reason, "by": user, "pages": pages}, key=key)
        if not r["duplicate"]:
            self.audit.record(user or "scheduler", "audit.queued", key, {"reason": reason, "pages": pages}, self._who(user))
        return r

    def cms_published(self, path, editor, html, delivery=None):
        """The CMS webhook: a page was published. The site changes and that page is audited now. The
        same delivery sent twice changes nothing the second time."""
        if path not in self.web["pages"]:
            raise KeyError(path)
        if not isinstance(html, str) or not html.strip() or len(html) > MAX_PAGE:
            raise ValueError(f"html must be the page's source, up to {MAX_PAGE:,} characters")
        if not isinstance(editor, str) or not 0 < len(editor) <= 80:
            raise ValueError("editor must be a name of up to 80 characters")
        now = self.s.clock()
        delivery = delivery or hashlib.sha256(f"{now}|{path}|{html}".encode()).hexdigest()[:16]
        with self.change():
            old = self.jobs.by_key(f"audit:publish:{delivery}")
            if old:
                return {"id": old["id"], "status": old["status"], "duplicate": True}
            self.adapters["CMS webhook"].call("published", path=path, editor=editor)
            self.web["pages"][path] = html
            entry = {"at": fmt(now), "path": path, "editor": editor}
            self.changes.append(entry)
            self._save_site()
            self.s.put("change", delivery, entry)
            self.audit.record("cms", "page.published", path, {"editor": editor})
            return self.run_audit(None, "publish", [path], delivery)

    def _audit(self, p):
        now = self.s.clock()
        self.adapters["Site fetcher"].call("fetch", pages=p.get("pages") or list(self.web["pages"]))
        with self.s.tx():
            return self._record_audit(p, now, self.audited())

    def audited(self):
        """The site audited now, with what a real browser found on it counted in."""
        res = A.run(F.copy(self.web))
        runs = {r["path"]: r for r in self.s.list("browser") if r["path"] in self.web["pages"]}
        if runs:
            extra = Br.causes(runs, res["findings"], len(self.web["pages"]))
            res = dict(res, causes=res["causes"] + extra, conformance=Br.join(res["conformance"], extra))
        return res

    def _record_audit(self, p, now, res):
        """Everything one audit changes, saved together: the run, the shipped fixes it checks, alerts,
        deadlines and the statement."""
        found = {fp(f): f for f in res["findings"]}
        prev = self.s.last("run")
        before = set(prev["fingerprints"]) if prev else {fp(f) for f in self.base["findings"]}
        prev_journey = prev["journey"] if prev else {j["path"]: {k: v["status"] for k, v in j["people"].items()} for j in self.base["journey"]}
        new = [found[k] for k in sorted(set(found) - before)]
        gone = sorted(before - set(found))
        journey = {j["path"]: {k: v["status"] for k, v in j["people"].items()} for j in res["journey"]}
        worse = [{"path": path, "step": STEP[path], "who": who, "from": prev_journey[path][who], "to": st}
                 for path, row in journey.items() for who, st in row.items() if RANK[st] > RANK[prev_journey[path][who]]]
        failing = sorted(c["sc"] for c in res["conformance"] if c["status"] != "Supports")
        self._close_exceptions(res, now)
        rid = f"R-{self.s.count('run') + 1:02d}"
        rec = {"id": rid, "at": fmt(now), "ts": now, "reason": p["reason"], "by": p.get("by"), "pages": p.get("pages"),
               "score": res["score"], "causes": len(res["causes"]), "fingerprints": sorted(found), "journey": journey,
               "new": [{k: f[k] for k in ("rule", "path", "impact", "sc", "evidence")} for f in new], "gone": len(gone),
               "worse": worse, "failing": failing}
        self.s.put("run", rid, rec)
        # verification of shipped fixes
        for sh in self.s.list("shipped"):
            if sh["_status"] in ("verifying", "holding", "regressed"):
                left = [k for k in sh["resolves"] if k in found]
                status = "regressed" if left else "holding"
                if status != sh["_status"] or sh.get("verified_by") is None:
                    sh.update(verified_by=rid, verified_at=fmt(now), left=left)
                    self.s.put("shipped", sh["id"], bare(sh), status=status)
                    if status == "regressed":
                        self.notify(f"{sh['id']} no longer holds after {rid}", f"regressed:{sh['id']}:{rid}")
        # alerts: a step got worse for someone
        if worse:
            aid = f"A-{rid}"
            cause = next((c for c in reversed(self.changes) if c["path"] in {w["path"] for w in worse}), None)
            self.s.put("alert", aid, {"id": aid, "run": rid, "raised_at": fmt(now), "worse": worse, "new": rec["new"], "change": cause}, status="open")
            names = ", ".join(sorted({R.PEOPLE[w["who"]] for w in worse}))
            self.notify(f"{names} now {worse[0]['to']} at '{worse[0]['step']}' after a change to {worse[0]['path']}", f"alert:{aid}")
            self.hook("alert.raised", aid, {"step": worse[0]["step"], "path": worse[0]["path"], "people": sorted({w["who"] for w in worse}), "to": worse[0]["to"]})
        for a in self.s.list("alert", status="open"):
            if a["run"] != rid and all(RANK[journey[w["path"]][w["who"]]] <= RANK[w["from"]] for w in a["worse"]):
                a.update(resolved_at=fmt(now), resolved_by=rid)
                self.s.put("alert", a["id"], bare(a), status="resolved")
                self.audit.record("system", "alert.resolved", a["id"], {"run": rid})
                self.hook("alert.resolved", a["id"] + "-resolved", {"alert": a["id"], "run": rid})
        # deadlines for every open root cause
        dl = self.s.setting("deadline_days")
        open_ids = set()
        for c in res["causes"]:
            cid = f"{c['rule']}|{c['sig']}"
            open_ids.add(cid)
            known = self.s.get("deadline", cid)
            if known is None or known["_status"] == "closed":  # new, or back after it was fixed
                self.s.put("deadline", cid, {"id": cid, "title": c["title"], "impact": c["impact"], "sc": c["sc"], "pages": c["pages"],
                                             "opened": fmt(now), "opened_ts": now, "due_ts": now + dl[c["impact"]] * 86400, "due": day(now + dl[c["impact"]] * 86400)}, status="open")
        for d in self.s.list("deadline"):
            if d["_status"] in ("open", "overdue") and d["id"] not in open_ids:
                d.update(closed=fmt(now), closed_by=rid, on_time=now <= d["due_ts"])
                self.s.put("deadline", d["id"], bare(d), status="closed")
        self._visitors_after(res["causes"], rid, now)
        # the statement follows the conformance it describes
        st = self.s.get("statement", "current")
        basis = self._basis(failing)
        if st and st["_status"] == "signed" and st["basis"] != basis:
            st.update(review_reason=f"{rid} found {len(failing)} criteria not met; the signed statement lists {len(st['failing'])}"
                      if st["failing"] != failing else self._why_moved(st["basis"], basis))
            self.s.put("statement", "current", bare(st), status="needs review")
            self.notify("The accessibility statement no longer matches the site and needs review.", f"statement:review:{rid}")
        elif st and st["_status"] == "needs review" and st["basis"] == basis:
            st.update(review_reason=None, back_in_line=f"{rid}, {fmt(now)}")
            self.s.put("statement", "current", bare(st), status="signed")
            self.audit.record("system", "statement.back_in_line", f"statement:v{st['version']}", {"run": rid})
        log.info("audit done", extra={"ctx": {"run": rid, "score": res["score"], "new": len(new), "gone": len(gone), "worse": len(worse)}})
        return {"run": rid, "score": res["score"], "new": len(new), "gone": len(gone), "worse": len(worse)}

    # ---------------------------------------------------------------- approvals and shipping
    def approve(self, user, fid):
        self._require(user, "fix.approve")
        ready = self._decide(user, "fix.approve", fid, self.board.approve)
        return {"fix": fid, "ready": ready}

    def _decide(self, user, perm, fid, fn, *args):
        """One decision on the board, saved with its audit entry. A refusal is logged on its own."""
        name = {"approve": "fix.approved", "reject": "fix.rejected", "reopen": "fix.reopened", "choose_colour": "fix.colour", "assign": "ticket.assigned"}[fn.__name__]
        if fid not in self.fx:
            raise KeyError(fid)
        try:
            with self.change():
                out = fn(fid, user, *args)
                self._save(fid)
                detail = {"ready": out} if name == "fix.approved" else {"why" if name == "fix.rejected" else "to": args[0]} if args else {}
                self.audit.record(user, name, fid, detail, self._who(user))
                return out
        except PermissionError as e:
            self._refuse(user, perm, str(e))

    def reject(self, user, fid, reason):
        self._require(user, "fix.reject")
        self._not_queued(fid)
        self._decide(user, "fix.reject", fid, self.board.reject, reason)

    def reopen(self, user, fid):
        self._require(user, "fix.reject")
        self._decide(user, "fix.reject", fid, self.board.reopen)

    def _not_queued(self, fid):
        if fid not in self.fx:
            raise KeyError(fid)
        j = self.jobs.by_key("ship:" + pull_request(self.fx[fid])["branch"])
        if j and j["status"] in ("queued", "retry", "running"):
            raise ValueError("this fix is being shipped")

    def choose_colour(self, user, fid, colour):
        self._require(user, "fix.approve")
        self._not_queued(fid)
        self._decide(user, "fix.approve", fid, self.board.choose_colour, colour)
        self.fx[fid] = self.board.fixes[fid]

    def assign(self, user, fid, to, due_days=None):
        self._require(user, "ticket.assign")
        if not self.fx[fid]["ticket"]:
            raise ValueError("only tickets are assigned; fixes are approved")
        if not isinstance(to, str) or not 0 < len(to.strip()) <= 80:
            raise ValueError("name who it is assigned to")
        self._decide(user, "ticket.assign", fid, self.board.assign, to.strip())

    def ship(self, user, fid):
        self._require(user, "fix.ship")
        if not self.board.ready(fid):
            st, fx = self.board.state[fid], self.fx[fid]
            missing = [{"a11y": "the accessibility lead", "brand": "the brand owner"}[r] for r in fx["approvals"] if r not in st["approved_by"]]
            self._refuse(user, "fix.ship", ("not approved yet: needs " + " and ".join(missing)) if missing else "this fix can't ship")
        r = self.jobs.enqueue("fix.ship", {"fix": fid, "by": user}, key="ship:" + pull_request(self.fx[fid])["branch"], again=True)
        if not r["duplicate"]:
            self.audit.record(user, "fix.ship_queued", fid, {"job": r["id"]}, self._who(user))
        return r

    def _ship(self, p):
        fid = p["fix"]
        try:
            pr = self.board.check_ship(fid, p["by"])
        except (ValueError, PermissionError) as e:  # the source or the approvals changed: retrying will not help
            raise Permanent(str(e))
        if pr is None:
            return {"status": "already shipped", "pr": self.board.state[fid]["pr"]}
        number = self.board.gh.open_pr(pr)["number"]  # no lock is held while GitHub answers
        with self.change():
            return self._shipped(p, fid, pr, number)

    def _shipped(self, p, fid, pr, number):
        res = self.board.commit_ship(fid, p["by"], number)
        self._save(fid)
        self._save_site()
        self.s.put("pull", pr["branch"], dict(pr, number=number))
        now = self.s.clock()
        fx = self.board.fixes[fid]
        self.s.put("shipped", fid, {"id": fid, "title": fx["title"], "by": p["by"], "at": fmt(now), "ts": now, "pr": res["pr"],
                                    "branch": pull_request(fx)["branch"], "impact": fx["impact"], "sc": fx["sc"],
                                    "resolves": ["|".join(k) for k in fx["resolves"]], "verified_by": None}, status="verifying")
        self.audit.record(p["by"], "fix.shipped", fid, {"pr": res["pr"]}, self._who(p["by"]))
        # one audit for fixes shipped together, but never one that runs before this fix had its time to deploy
        due = now + 60 * self.s.setting("verify_after_min")
        if not any(j["kind"] == "audit.run" and j["payload"]["reason"] == "verify" and j["run_after"] >= due - 300 for j in self.jobs.waiting()):
            self.jobs.enqueue("audit.run", {"reason": "verify", "by": None}, key=f"audit:verify:{fid}:{int(due)}", delay=due - now)
        return {"fix": fid, "pr": res["pr"]}

    # ---------------------------------------------------------------- deadlines
    def check_deadlines(self):
        d = iso(self.s.clock())
        return self.jobs.enqueue("deadline.check", {"day": d}, key=f"deadlines:{d}")

    def _deadlines(self, p):
        now = self.s.clock()
        late = []
        for e in self.s.list("exception", status="accepted"):
            if X.state(e, iso(now)) == "ended":
                self._put_exception(dict(e, ended_at=fmt(now)), "ended")
                self.audit.record("system", "exception.ended", e["id"], {"until": e["until"]})
                self.notify(f"{e['id']} ended: {e['title']} is an open barrier again", f"exception:ended:{e['id']}")
                self._review_statement("an exception ended")
                self._recheck()
        for d in self.s.list("deadline", status="open"):
            if now > d["due_ts"]:
                d.update(overdue_since=fmt(now))
                self.s.put("deadline", d["id"], bare(d), status="overdue")
                late.append(d)
        for d in late:
            fx = next((f for f in self.fixes if f["rule"] == d["id"].split("|")[0] and f["ticket"]), None)
            owner = self.board.state[fx["id"]]["assignee"] if fx else None
            self.notify(f"Overdue since {d['due']}: {d['title']} ({d['impact']}, WCAG {d['sc']})" + (f", assigned to {owner}" if owner else ""),
                        f"overdue:{d['id']}", email="ruth")
            self.audit.record("system", "deadline.escalated", d["id"], {"due": d["due"], "to": "ruth"})
        for r in self.s.list("visitor"):
            if r["_status"] == "new" and now > r["reply_ts"] and not r.get("late"):
                self._put_visitor(dict(r, late=True), "new")
                self.notify(f"{r['id']}: a visitor has waited since {r['at']} for an answer about {r['path']}", f"visitor:late:{r['id']}:{int(r['reply_ts'])}", email="ruth")
                self.audit.record("system", "visitor.escalated", r["id"], {"to": "ruth"})
            if r["_status"] == "closed" and r.get("contact") and now - r["closed_ts"] > KEEP_CONTACT:
                self._put_visitor(dict(r, contact=None), "closed")
                self.audit.record("system", "visitor.contact_deleted", r["id"], {})
        return {"overdue": [d["id"] for d in late]}

    def _due(self, d):
        """When a barrier is due: by its impact, and sooner once it has stopped a real visitor."""
        out = d["opened_ts"] + self.s.setting("deadline_days")[d["impact"]] * 86400
        met = [r["ts"] for r in self.s.list("visitor") if r.get("cause") == d["id"] and not r.get("gone") and r["_status"] in ("new", "answered")]
        return min([out] + [t + self.s.setting("visitor_fix_days") * 86400 for t in met])

    def _redate(self, cause):
        d = self.s.get("deadline", cause)
        if d and d["_status"] == "open" and not d.get("held_by"):
            due = self._due(d)
            if due != d["due_ts"]:
                self.s.put("deadline", cause, dict(bare(d), due_ts=due, due=day(due)), status="open")

    # ---------------------------------------------------------------- barriers visitors report
    def _put_visitor(self, r, status):
        self.s.put("visitor", r["id"], dict(bare(r), status=status), status=status)

    def _visitor(self, vid):
        r = self.s.get("visitor", vid)
        if r is None:
            raise KeyError(vid)
        return r

    def receive_report(self, data):
        """From the form on the site. Nobody is signed in, so the text is checked, stripped of personal data
        and only ever shown as text. The same report sent twice is one report."""
        got, now = V.check(data, self.web["pages"]), self.s.clock()
        with self.s.tx():
            same = next((r for r in self.s.list("visitor") if (r["text"], r["path"], r["contact"]) == (got["text"], got["path"], got["contact"]) and now - r["ts"] < 86400), None)
            if same:
                return {"id": same["id"], "duplicate": True}
            res = self.audited()
            cause, near = V.match(got, res["causes"])
            vid = f"V-{self.s.count('visitor') + 1:02d}"
            r = dict(got, id=vid, at=fmt(now), ts=now, day=iso(now), reply_ts=now + self.s.setting("reply_days") * 86400, near=near, messages=[], matched_by="code" if cause else None)
            self._link(r, cause, res["causes"])
            self._put_visitor(r, "new")
            self.audit.record("visitor", "visitor.reported", vid, {"path": r["path"], "cause": cause})
            if cause:
                self._redate(cause)
            self.notify(f"{vid}: a visitor is stopped on {r['path']}" + (f", {r['title']}" if cause else ", and no open barrier fits"), f"visitor:{vid}")
            self.hook("visitor.reported", vid, {"path": r["path"], "who": r["who"], "matched": bool(cause)})
            return {"id": vid, "duplicate": False}

    @staticmethod
    def _link(r, cause, causes):
        c = next((c for c in causes if X.key(c) == cause), None)
        r.update(cause=cause, title=c["title"] if c else None, others=[k for k in V.alike(r["path"], c["rule"], causes) if k != cause] if c else [], gone=None)

    def visitor_facts(self, r):
        now = iso(self.s.clock())
        d = self.s.get("deadline", r["cause"]) if r.get("cause") else None
        held = next((e for e in X.in_force(self.s.list("exception", status="accepted"), now) if e["cause"] == r.get("cause")), None)
        until = iso(d["due_ts"] - 1) if d else V.by(r["day"], self.s.setting("visitor_fix_days"))
        return V.facts(r, {"title": r["title"]} if r.get("cause") else None, max(until, now), now, held["instead"] if held else "")

    def visitor_view(self, user, vid):
        self._require(user, "visitor.read")
        r = self._visitor(vid)
        f = self.visitor_facts(r)
        out = dict(bare(r), facts=f, draft=V.draft(f, V.page_name(r["path"])) if r["_status"] in ("new", "fixed") else None)
        return self._hide(user, out)

    def _hide(self, user, r):
        return r if self.roles.can(user, "visitor.contact") else dict(r, contact="hidden" if r.get("contact") else None)

    def match_report(self, user, vid, cause):
        """A person says which open barrier it was, or that it is none of them (None)."""
        self._require(user, "visitor.match")
        with self.s.tx():
            r = self._visitor(vid)
            if r["_status"] != "new" and not (r["_status"] == "answered" and not r.get("cause")):
                raise ValueError("it has been answered already")
            res, before = self.audited(), r.get("cause")
            if cause is not None and not any(X.key(c) == cause and r["path"] in c["pages"] for c in res["causes"]):
                raise ValueError("that barrier isn't open on this page")
            self._link(r, cause, res["causes"])
            self._put_visitor(dict(r, matched_by=user), "new")
            self.audit.record(user, "visitor.matched", vid, {"from": before, "to": cause}, self._who(user))
            for k in {before, cause} - {None}:
                self._redate(k)

    def reply_report(self, user, vid, text):
        """The answer, checked against the facts at the moment of sending."""
        self._require(user, "visitor.reply")
        with self.s.tx():
            r = self._visitor(vid)
            if r["_status"] not in ("new", "fixed"):
                raise ValueError("there is nothing to answer")
            if not r.get("contact"):
                raise ValueError("this visitor left no address; close the report instead")
            why = V.problems(text, self.visitor_facts(r))
            if why:
                raise ValueError(" ".join(why))
            n = len(r["messages"])
            r["messages"].append({"text": text.strip(), "by": USERS[user]["name"], "at": fmt(self.s.clock())})
            last = r["_status"] == "fixed"
            self._put_visitor(dict(r, **({"closed_ts": self.s.clock(), "closed": "fixed and told"} if last else {})), "closed" if last else "answered")
            self.jobs.enqueue("visitor.reply", {"report": vid, "n": n}, key=f"visitor:{vid}:{n}")
            self.audit.record(user, "visitor.answered", vid, {"message": n + 1}, self._who(user))

    def _send_reply(self, p):
        """The address is looked up when the mail goes out, so no job keeps it."""
        r = self._visitor(p["report"])
        if not r.get("contact"):
            raise Permanent("the address was deleted")
        return self.adapters["Email"].call("send", to=r["contact"], text=r["messages"][p["n"]]["text"], subject=f"Your message about {V.page_name(r['path'])}")

    def close_report(self, user, vid, reason):
        self._require(user, "visitor.reply")
        if not isinstance(reason, str) or not 3 <= len(reason.split()) or len(reason) > 300:
            raise ValueError("say why in a few words")
        with self.s.tx():
            r = self._visitor(vid)
            if r["_status"] == "closed":
                raise ValueError("it is closed already")
            self._put_visitor(dict(r, closed_ts=self.s.clock(), closed=reason.strip()), "closed")
            self.audit.record(user, "visitor.closed", vid, {"why": reason.strip()}, self._who(user))
            if r.get("cause"):
                self._redate(r["cause"])

    def _visitors_after(self, causes, rid, now):
        """What an audit means for the people who wrote: their barrier is gone and they are told, or it is back."""
        for r in self.s.list("visitor"):
            if not r.get("cause"):
                continue
            gone = V.gone(r, causes)
            if gone and not r.get("gone") and r["_status"] in ("new", "answered"):
                r["gone"] = rid
                self._put_visitor(dict(r, **({} if r.get("contact") else {"closed_ts": now, "closed": "fixed"})), "fixed" if r.get("contact") else "closed")
                self.audit.record("system", "visitor.fixed", r["id"], {"run": rid})
            elif not gone and r.get("gone"):
                r.update(gone=None, back=rid, reply_ts=now + self.s.setting("reply_days") * 86400, late=False)
                self._put_visitor(r, "new")
                self.audit.record("system", "visitor.back", r["id"], {"run": rid})
                self.notify(f"{r['id']}: the barrier a visitor reported is back on {r['path']}", f"visitor:back:{r['id']}:{rid}")

    # ---------------------------------------------------------------- results from a real browser
    def import_browser(self, user, data):
        """axe-core's JSON for one or more pages. The latest result of a page replaces the one before."""
        self._require(user, "browser.import")
        runs = Br.read(data, self.web["pages"])
        with self.s.tx():
            now, out = self.s.clock(), []
            for path, r in runs.items():
                self.s.put("browser", path, dict(r, at=fmt(now), by=USERS[user]["name"], stamp=Br.stamp(self.web, path)))
            found = A.run_site(self.web)[0]
            for path, r in runs.items():
                m = Br.merge(r, found)
                out.append({"path": path, "both": m["both"], "only_browser": len(m["extra"]), "doubt": m["doubt"], "unsure": len(r["unsure"])})
            self.audit.record(user, "browser.imported", ",".join(sorted(runs))[:300], {"pages": len(runs), "new": sum(x["only_browser"] for x in out)}, self._who(user))
            digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]
            self.run_audit(None, "browser", sorted(runs), digest)
            return out

    def browser_view(self):
        """Every imported result, and whether the page has changed since the browser saw it."""
        found = A.run_site(self.web)[0]
        return [dict({k: r[k] for k in ("path", "tool", "version", "at", "by")}, changed=r["stamp"] != Br.stamp(self.web, r["path"]), **Br.merge(r, found), unsure=r["unsure"])
                for r in self.s.list("browser") if r["path"] in self.web["pages"]]

    # ---------------------------------------------------------------- the week in one message
    def send_digest(self):
        d = iso(self.s.clock())
        return self.jobs.enqueue("digest.send", {"day": d}, key=f"digest:{d}")

    def _send_digest(self, p):
        """Kept as sent. Each channel is its own job, so a mail server that is down doesn't repeat the Slack message."""
        with self.s.tx():
            d = Dg.build(self, self.s.clock())
            self.s.put("digest", p["day"], dict(d, id=p["day"]))
            text = Dg.text(d)
            self.notify(text, f"digest:slack:{p['day']}")
            self.notify(text, f"digest:mail:{p['day']}", email="ruth")
            self.hook("digest", f"digest-{p['day']}", d)
        return {"lines": len(d["lines"])}

    # ---------------------------------------------------------------- the statement
    def current(self):
        last = self.s.last("run")
        res = self.audited()
        return res, last, Rp.flat(self.statement_doc(res))

    def _basis(self, failing):
        """What a statement rests on. When any of it changes, the signature no longer covers the site."""
        return {"failing": failing, "exceptions": sorted(e["id"] for e in X.in_force(self.s.list("exception", status="accepted"), iso(self.s.clock()))),
                "manual": {sc: m["result"] for sc, m in sorted(self.tested().items()) if Ev.counts(m)}}

    def _why_moved(self, was, now):
        lost = [sc for sc in was["manual"] if sc not in now["manual"]]
        return f"the test of {', '.join(lost[:3])}{' and others' if len(lost) > 3 else ''} is out of date" if lost else "an exception or a manual test result changed"

    def _review_statement(self, why):
        st = self.s.get("statement", "current")
        if st and st["_status"] == "signed":
            st.update(review_reason=why)
            self.s.put("statement", "current", bare(st), status="needs review")

    def rows(self, res=None):
        res = res or self.audited()
        on = X.in_force(self.s.list("exception", status="accepted"), iso(self.s.clock()))
        _, roots = A.run_site(self.web)
        issues = {p: focus.compare(e, roots[p], self.web["css"]) for p, e in self.contracts().items() if p in roots}
        return Rp.rows(res["conformance"], res["causes"], self.tested(), issues, {e["cause"] for e in on})

    def statement_doc(self, res):
        now = iso(self.s.clock())
        return Rp.statement_doc(self.rows(res), res["causes"], X.in_force(self.s.list("exception", status="accepted"), now), now)

    def statement_ready(self, user):
        self._require(user, "statement.ready")
        return self._atomic(self._statement_ready, user)

    def _statement_ready(self, user):
        res, last, text = self.current()
        failing = sorted(c["sc"] for c in res["conformance"] if c["status"] != "Supports")
        old = self.s.get("statement", "current")
        version = (old["version"] + 1) if old else 1
        self.s.put("statement", "current", {"id": "current", "version": version, "text": text, "failing": failing, "basis": self._basis(failing), "ready_by": user,
                                            "ready_at": fmt(self.s.clock()), "run": last and last["id"]}, status="ready")
        self.audit.record(user, "statement.ready", f"statement:v{version}", {"failing": len(failing)}, self._who(user))
        return version

    def sign_statement(self, user, version=None):
        self._require(user, "statement.sign")
        self._atomic(self._sign, user, version)

    def _sign(self, user, version):
        st = self.s.get("statement", "current")
        if not st or st["_status"] != "ready":
            raise ValueError("the accessibility lead hasn't marked the statement ready")
        if version is not None and version != st["version"]:
            raise ValueError(f"version {st['version']} is the one to sign; read it first")
        if self._basis(sorted(c["sc"] for c in self.current()[0]["conformance"] if c["status"] != "Supports")) != st["basis"]:
            raise ValueError("the site changed since this statement was prepared; it has to be marked ready again")
        st.update(signed_by=user, signed_at=fmt(self.s.clock()))
        self.s.put("statement", "current", bare(st), status="signed")
        self.s.put("statement_history", f"v{st['version']}", {"version": st["version"], "signed_at": st["signed_at"], "failing": st["failing"],
                                                              "text": st["text"]})
        self.audit.record(user, "statement.signed", f"statement:v{st['version']}", {"failing": len(st["failing"])}, self._who(user))

    # ---------------------------------------------------------------- focus order contracts
    def _first_contracts(self):
        """The booking steps start with the order the site has once every proposed fix is in."""
        after = F.apply_all(self.baseline, self.fixes)
        _, roots = A.run_site(after)
        for path, _ in S.JOURNEY:
            if path in roots:
                self.s.put("focus", path, {"path": path, "expected": focus.record(roots[path], after["css"]), "by": None})

    def contracts(self):
        return {c["path"]: c["expected"] for c in self.s.list("focus")}

    def focus_view(self, path):
        if path not in self.web["pages"]:
            raise KeyError(path)
        _, roots = A.run_site(self.web)
        rec = self.s.get("focus", path)
        on, off = focus.stops(roots[path], self.web["css"])
        return {"path": path, "stops": on, "mouse_only": off, "expected": rec["expected"] if rec else None, "version": rec["_version"] if rec else 0,
                "differences": focus.compare(rec["expected"], roots[path], self.web["css"]) if rec else []}

    def set_focus(self, user, path, expected, version=None):
        """version is the one the editor started from; someone else's newer order is never overwritten."""
        self._require(user, "focus.edit")
        if path not in self.web["pages"]:
            raise KeyError(path)
        expected = focus.check_contract(expected)
        with self.s.tx():
            self.s.put("focus", path, {"path": path, "expected": expected, "by": user}, expect_version=version)
            self.audit.record(user, "focus.expected", path, {"stops": len(expected)}, self._who(user))
            self._recheck()
        return self.focus_view(path)

    # ---------------------------------------------------------------- the pull request gate
    def _verdict(self, rec):
        on = X.in_force(self.s.list("exception", status="accepted"), iso(self.s.clock()))
        return G.evaluate(self.web, rec["edits"], self.s.setting("gate_policy"), self.contracts(), [e["cause"].split("|", 1) for e in on])

    def _report_gate(self, number, r):
        """Tells GitHub when the result differs from the last one it was told, also when it is an earlier one again."""
        n = str(number)
        digest = hashlib.sha256(json.dumps([self.s.get("gate", n)["edits"], r], sort_keys=True).encode()).hexdigest()[:16]
        last = self.s.get("gate_report", n)
        if last and last["digest"] == digest:
            return
        turn = self.s.put("gate_report", n, {"digest": digest})
        self.jobs.enqueue("gate.report", {"number": number, "state": "success" if r["verdict"] == "pass" else "failure", "body": G.markdown(r), "turn": turn},
                          key=f"gate:{number}:{turn}:{digest}")

    def _send_report(self, p):
        """A retry that comes after a newer verdict must not put the old one back on the pull request."""
        n, turn = str(p["number"]), p.pop("turn", 0)
        sent = self.s.get("gate_sent", n)
        if sent and sent["turn"] > turn:
            return {"status": "superseded"}
        out = self.adapters["GitHub checks"].call("status", **p)
        self.s.put("gate_sent", n, {"turn": turn})
        return out

    def _recheck(self):
        """main, an exception, a contract or the policy changed: every open pull request is judged again."""
        for rec in self.s.list("gate", status="open"):
            r = self._verdict(rec)
            if r["verdict"] != rec["verdict"]:
                self.s.put("gate", str(rec["number"]), dict(bare(rec), verdict=r["verdict"]), status="open")
                self._report_gate(rec["number"], r)

    def open_pull(self, user, data):
        """A pull request was opened, or pushed to again."""
        self._require(user, "gate.open")
        edits = data.get("edits")
        ok = (isinstance(data.get("number"), int) and not isinstance(data["number"], bool) and data["number"] > 0
              and isinstance(data.get("title"), str) and 0 < len(data["title"].strip()) <= 200 and isinstance(edits, list) and 0 < len(edits) <= 50
              and all(isinstance(e, dict) and all(isinstance(e.get(k), str) and len(e[k]) <= MAX_PAGE for k in ("file", "before", "after"))
                      and (e["file"] == "css" or e["file"] in self.web["pages"]) for e in edits))
        if not ok:
            raise ValueError("a pull request needs a number, a title and edits to known files (file, before, after)")
        n = str(data["number"])
        with self.s.tx():
            old = self.s.get("gate", n)
            if old and old["_status"] == "merged":
                raise ValueError(f"#{n} is already merged")
            rec = {"number": data["number"], "title": data["title"].strip(), "author": USERS[user]["name"], "opened": old["opened"] if old else fmt(self.s.clock()),
                   "edits": [{k: e[k] for k in ("file", "before", "after")} for e in edits]}
            r = self._verdict(rec)
            self.s.put("gate", n, dict(rec, verdict=r["verdict"]), status="open")
            self.audit.record(user, "gate." + r["verdict"], f"pull:{n}", {"blocking": r["blocking"]}, self._who(user))
            self._report_gate(data["number"], r)
            return dict(rec, result=r)

    def pull(self, number):
        rec = self.s.get("gate", str(number))
        if not rec:
            raise KeyError(number)
        return dict(bare(rec), status=rec["_status"], result=rec.get("result") if rec["_status"] == "merged" else self._verdict(rec))

    def merge_pull(self, user, number):
        """Judged again at the moment of merging, against main as it is now."""
        self._require(user, "gate.merge")
        with self.change():  # the verdict and the merge see the same main, and a second click finds it merged
            rec = self.s.get("gate", str(number))
            if not rec:
                raise KeyError(number)
            if rec["_status"] == "merged":
                return {"number": rec["number"], "status": "already merged"}
            r = self._verdict(rec)
            if r["verdict"] == "pass":
                now = self.s.clock()
                self.s.put("gate", str(number), dict(bare(rec), verdict="pass", merged_at=fmt(now), merged_by=user, result=r), status="merged")
                self.web.update(G.head_of(self.web, rec["edits"]))
                self._save_site()
                pages = sorted({e["file"] for e in rec["edits"] if e["file"] != "css"}) or None
                self.audit.record(user, "gate.merged", f"pull:{number}", {"score": r["score"][1]}, self._who(user))
                self.run_audit(None, "merge", pages, f"pr{number}")
                return {"number": rec["number"], "status": "merged"}
        self._refuse(user, "gate.merge", r["why"] or f"the gate found {r['blocking']} blocking change{'s' if r['blocking'] != 1 else ''}")

    def set_policy(self, user, policy):
        self._require(user, "gate.policy")
        policy = G.check_policy(policy)
        with self.s.tx():
            old = self.s.setting("gate_policy")
            self.s.set_setting("gate_policy", policy)
            self.audit.record(user, "gate.policy", "setting:gate_policy", {"from": old, "to": policy}, self._who(user))
            self._recheck()

    # ---------------------------------------------------------------- exceptions
    def _put_exception(self, e, status):
        self.s.put("exception", e["id"], dict(bare(e), status=status), status=status)

    def _cause(self, key, res=None):
        res = res or self.audited()
        cause = next((c for c in res["causes"] if X.key(c) == key), None)
        if cause is None:
            raise KeyError(key)
        return cause, res

    def propose_exception(self, user, data):
        self._require(user, "exception.propose")
        cause, res = self._cause(data.get("cause"))
        fix = next((f for f in self.fixes if f["rule"] == cause["rule"] and cause["rule"] + "|" + cause["sig"] in
                    {X.key(c) for c in self.base["causes"] if c["id"] in f["causes"] + f["resolves_causes"]}), None)
        why = X.problems(data, cause, fix, res["findings"], iso(self.s.clock()))
        if why:
            self.audit.record(user, "exception.refused", X.key(cause), {"why": " ".join(why)}, self._who(user))
            raise ValueError(" ".join(why))
        with self.s.tx():
            for e in self.s.list("exception"):
                if e["cause"] == X.key(cause) and X.state(e, iso(self.s.clock())) in ("proposed", "active", "ending"):
                    raise ValueError(f"{e['id']} already covers this barrier")
            eid = f"E-{self.s.count('exception') + 1:02d}"
            self._put_exception(dict(X.clean(data), id=eid, cause=X.key(cause), title=cause["title"], sc=cause["sc"], pages=cause["pages"],
                                     proposed_by=user, proposed_at=fmt(self.s.clock())), "proposed")
            self.audit.record(user, "exception.proposed", eid, {"ground": data["ground"], "until": data["until"]}, self._who(user))
        return self.s.get("exception", eid)

    def decide_exception(self, user, eid, accept, note=""):
        self._require(user, "exception.decide")
        with self.s.tx():
            e = self.s.get("exception", eid)
            if e is None:
                raise KeyError(eid)
            if e["_status"] != "proposed":
                raise ValueError(f"{eid} is already {e['_status']}")
            if accept and X.day_of(e["until"]).isoformat() <= iso(self.s.clock()):
                raise ValueError("its end date has passed; propose it again")
            if not accept and (not isinstance(note, str) or len(note.split()) < 3):
                raise ValueError("say why in a few words")
            self._put_exception(dict(e, decided_by=user, decided_at=fmt(self.s.clock()), note=note or ""), "accepted" if accept else "declined")
            self.audit.record(user, "exception.accepted" if accept else "exception.declined", eid, {"until": e["until"]} if accept else {"why": note}, self._who(user))
            if accept:
                d = self.s.get("deadline", e["cause"])
                if d and d["_status"] in ("open", "overdue"):
                    end = calendar.timegm(time.strptime(e["until"], "%Y-%m-%d")) + 86400
                    self.s.put("deadline", e["cause"], dict(bare(d), due_ts=end, due=day(end - 1), held_by=eid), status="open")
                self._review_statement(f"{eid} was accepted")
                self._recheck()
        return self.s.get("exception", eid)

    def withdraw_exception(self, user, eid):
        self._require(user, "exception.propose")
        with self.s.tx():
            e = self.s.get("exception", eid)
            if e is None:
                raise KeyError(eid)
            if e["_status"] not in ("proposed", "accepted"):
                raise ValueError(f"{eid} is already {e['_status']}")
            self._put_exception(e, "withdrawn")
            self.audit.record(user, "exception.withdrawn", eid, {}, self._who(user))
            if e["_status"] == "accepted":
                self._release_deadline(e)
                self._review_statement(f"{eid} was withdrawn")
                self._recheck()

    def _release_deadline(self, e):
        """The barrier is owed a fix by its normal date again."""
        d = self.s.get("deadline", e["cause"])
        if d and d.get("held_by") == e["id"] and d["_status"] == "open":
            due = self._due(d)
            self.s.put("deadline", e["cause"], dict({k: v for k, v in bare(d).items() if k != "held_by"}, due_ts=due, due=day(due)), status="open")

    def _close_exceptions(self, res, now):
        """A barrier that is gone needs no exception."""
        there = {X.key(c) for c in res["causes"]}
        for e in self.s.list("exception"):
            if e["_status"] in ("proposed", "accepted") and e["cause"] not in there:
                self._put_exception(dict(e, closed_at=fmt(now)), "closed")
                self.audit.record("system", "exception.closed", e["id"], {"why": "the barrier is gone"})

    # ---------------------------------------------------------------- manual tests and planning
    def record_manual(self, user, sc, result, note=""):
        self._require(user, "manual.record")
        if sc not in {w[0] for w in Rp.WCAG}:
            raise KeyError(sc)
        if result not in Rp.MANUAL_RESULTS or not isinstance(note, str) or len(note) > 500:
            raise ValueError("the result is one of " + ", ".join(Rp.MANUAL_RESULTS))
        if result != "Supports" and len(note.split()) < 3:
            raise ValueError("say what you found in a few words")
        with self.s.tx():
            self.s.put("manual", sc, {"sc": sc, "result": result, "note": note.strip(), "by": USERS[user]["name"], "at": fmt(self.s.clock()), "day": iso(self.s.clock()),
                                         "seen": Ev.snapshot(Ev.Site(self.web), sc)})
            self.audit.record(user, "manual.recorded", sc, {"to": result}, self._who(user))
            self._review_statement(f"WCAG {sc} was tested")

    def tested(self):
        """Every recorded test, with why it no longer counts where the site moved on."""
        return Ev.settle({m["sc"]: bare(m) for m in self.s.list("manual")}, Ev.Site(self.web), iso(self.s.clock()), self.s.setting("retest_days", Ev.MAX_DAYS))

    def test_queue(self):
        """What a person tests next, and the elements to look at on each page."""
        site = Ev.Site(self.web)
        runs = {r["path"]: r for r in self.s.list("browser")}
        return [dict(q, look={p: site.lines(q["sc"], p)[:20] for p in q["pages"]}) for q in Ev.queue(self.rows(), self.tested(), site, [p for p, _ in S.JOURNEY], Br.unsure(runs))]

    def plan(self, user, hours, must=()):
        self._require(user, "read")
        if not isinstance(hours, (int, float)) or isinstance(hours, bool) or not 0 <= hours <= 200 or hours * 2 != int(hours * 2):
            raise ValueError("hours go from 0 to 200 in half hours")
        if not isinstance(must, (list, tuple)) or not set(must) <= set(R.PEOPLE):
            raise ValueError("unknown group; one of " + ", ".join(R.PEOPLE))
        res = A.run(F.copy(self.web))
        now = {fp(f): i for i, f in enumerate(res["findings"])}
        fixes = []
        for f in self.fixes:
            if self.board.state[f["id"]]["shipped"]:
                continue
            clears = ([now[k] for k in ("|".join(r) for r in f["resolves"]) if k in now] if not f["ticket"] else
                      [i for i, x in enumerate(res["findings"]) if x["rule"] == f["rule"]])
            fixes.append({"id": f["id"], "hours": f["hours"], "clears": clears})
        return P.plan(res["findings"], res["causes"], fixes, [p for p, _ in S.JOURNEY], hours, must)

    # ---------------------------------------------------------------- admin
    def error_action(self, user, job_id, what):
        self._require(user, "errors.manage")
        (self.jobs.retry if what == "retry" else self.jobs.drop)(job_id, user)

    def update_setting(self, user, k, v):
        self._require(user, "settings.edit")
        if k not in DEFAULT_SETTINGS:
            raise KeyError(k)
        check_setting(k, v)
        old = self.s.setting(k)
        self.s.set_setting(k, v)
        self.audit.record(user, "setting.changed", f"setting:{k}", {"from": old, "to": v}, self._who(user))

    def integrations(self):
        return [dict(a.status(), env=ENV[k]) for k, a in self.adapters.items()]


# ---------------------------------------------------------------- the demo month
T0 = calendar.timegm((2026, 12, 4, 9, 0, 0))  # Friday 4 December, 09:00
PROMO = '<div class="promo-cta" onclick="applyWinterCode()">Apply winter code</div>\n'


def at(d, h, m=0):
    return calendar.timegm((2026, 12, d, h, m, 0))


def demo_run():
    """Four weeks with a fake clock. Fri 4 Dec: the baseline audit; Priya and Ines approve (the
    client is refused, and Priya can't ship: only the front-end lead does); Tom ships every fix as a
    pull request at 14:00 (GitHub times out once and the job retries with the same branch); the
    re-audit at 15:00 confirms them; Ruth signs the statement. Wed 9 Dec: a marketer publishes a
    winter-code box built from a div; the page is audited within a minute and keyboard users are
    blocked at 'Choose route and date'; a visitor reports it and is answered within the hour; the
    statement is marked for review; Tom swaps it for a button by noon, the alert closes and the
    visitor is told. Tue 15 Dec: Priya tests with a keyboard; the pull request merged on Wednesday
    puts those tests out of date, and she repeats them on Monday. Sat 19 Dec: the captions ticket is a day overdue and
    escalated to Ruth. Mon 21 Dec: captions are published, the last critical cause closes, and the statement
    is signed again."""
    from .platform import logs
    logs.setup()
    clock = [float(T0)]
    adapters = {k: Mock(k) for k in ENV}
    svc = Service(S.site(), Store(clock=lambda: clock[0]), adapters)

    def attempt(fn, *a):
        try:
            return fn(*a)
        except (Forbidden, ValueError, KeyError) as e:
            log.info("refused", extra={"ctx": {"action": fn.__name__, "why": str(e)}})

    def until(ts):
        while clock[0] < ts:
            svc.jobs.run_due()
            clock[0] += 60
        svc.jobs.run_due()

    svc.run_audit("priya", "baseline")
    until(at(4, 11))
    code = [f for f in svc.fixes if not f["ticket"]]
    attempt(svc.approve, "ruth", "F-logo-alt")
    for f in code:
        svc.approve("priya", f["id"])
    for f in code:
        if "brand" in f["approvals"]:
            svc.approve("ines", f["id"])
    svc.assign("priya", "T-captions-crossing", "Harbour Media (captions vendor)")
    until(at(4, 13, 30))
    attempt(svc.ship, "priya", "F-swap-name")
    until(at(4, 14))
    adapters["GitHub"].fail_next(1, ConnectionError("502 Bad Gateway from api.github.com"))
    for f in code:
        svc.ship("tom", f["id"])
    svc.ship("tom", "F-swap-name")  # a second click: the same job
    until(at(4, 15, 30))
    svc.statement_ready("priya")
    attempt(svc.sign_statement, "priya")
    until(at(4, 16))
    svc.sign_statement("ruth")

    clean_book = None
    for d in range(5, 29):
        if d in (7, 14, 21, 28):
            until(at(d, 6))
            svc.run_audit(None, "weekly")
            until(at(d, 8))
            svc.send_digest()
        if d == 9:
            until(at(9, 10, 20))
            clean_book = svc.web["pages"]["/book"]
            svc.cms_published("/book", "Leo (marketing)", clean_book.replace('<button type="submit"', PROMO + '<button type="submit"', 1))
            until(at(9, 11))
            heard = svc.receive_report({"path": "/book", "who": "keyboard", "text": "I can't apply the winter code with the keyboard, tab jumps over it.", "contact": "visitor@example.com"})["id"]
            until(at(9, 11, 20))
            svc.reply_report("priya", heard, svc.visitor_view("priya", heard)["draft"])
            until(at(9, 11, 50))
            svc.cms_published("/book", "Tom Becker", clean_book.replace(
                '<button type="submit"', '<button type="button" class="btn-ghost" onclick="applyWinterCode()">Apply winter code</button>\n<button type="submit"', 1))
            attempt(svc.update_setting, "tom", "verify_after_min", 30)
            until(at(9, 12, 15))
            svc.reply_report("priya", heard, svc.visitor_view("priya", heard)["draft"])
        if d == 15:
            until(at(15, 10))
            for sc in ("2.1.1", "2.1.2", "2.4.7", "3.2.2", "3.3.8"):
                svc.record_manual("priya", sc, "Supports")
        if d == 14:
            until(at(14, 10))
            captions = next(x["id"] for x in svc.s.list("deadline") if x["id"].startswith("video-caption"))
            ask = {"cause": captions, "ground": "old-media", "until": "2027-06-30", "reason": "The crossing video is older marketing footage.",
                   "instead": "The harbour office reads the commentary out by phone."}
            attempt(svc.propose_exception, "priya", ask)  # published in October 2026: the ground doesn't apply
            ask.update(ground="scheduled", until="2027-01-08", reason="Harbour Media needs three more weeks for the captions.")
            e = svc.propose_exception("priya", ask)
            until(at(14, 15))
            svc.decide_exception("ruth", e["id"], False, "The booking page can't wait until January")
        if d == 16:
            until(at(16, 11))
            home = '<a href="/book" class="btn">Book a crossing</a>'
            box = '<div class="promo-cta" onclick="openWinterFares()">Winter fares</div>'
            pr = {"number": 126, "title": "Winter fares on the home page", "edits": [{"file": "/", "before": home, "after": home + "\n" + box}]}
            svc.open_pull("ines", pr)
            attempt(svc.merge_pull, "tom", 126)
            until(at(16, 11, 40))
            pr["edits"][0]["after"] = home + '\n<button type="button" class="promo-cta" onclick="openWinterFares()">Winter fares</button>'
            svc.open_pull("ines", pr)
            until(at(16, 12))
            svc.merge_pull("tom", 126)
        until(at(d, 8))
        svc.check_deadlines()
        if d == 21:
            until(at(21, 9, 30))
            for sc in [x for x, m in svc.tested().items() if m.get("stale")]:  # the home page changed on Wednesday
                svc.record_manual("priya", sc, "Supports")
            until(at(21, 10))
            home = svc.web["pages"]["/"]
            svc.cms_published("/", "Harbour Media (captions vendor)", home.replace(
                '<video src="/media/crossing.mp4" controls width="640"></video>',
                '<video src="/media/crossing.mp4" controls width="640"><track kind="captions" srclang="en" src="/media/crossing.en.vtt" label="English"></video>', 1))
            until(at(21, 11))
            svc.statement_ready("priya")
            until(at(21, 14))
            svc.sign_statement("ruth")
    until(at(28, 9))
    svc.update_setting("sam", "alert_channel", "#saltmarsh-a11y")
    return svc
