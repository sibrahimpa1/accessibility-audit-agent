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
- The signed accessibility statement is tied to the conformance it describes. If an audit finds the
  site has got worse, or better, the statement is marked for review and has to be signed again.
"""
from __future__ import annotations

import calendar
import copy
import hashlib
import logging
import re
import time
from contextlib import contextmanager

from . import audit as A, fixes as F, report as Rp, rules as R, site as S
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
    "ops.read": ["Accessibility lead", "Front-end lead", "Admin"], "logs.read": ["Admin"], "jobs.run": ["Front-end lead", "Admin"],
    "read": ["Accessibility lead", "Brand owner", "Front-end lead", "Client", "Admin"],
}
DEFAULT_SETTINGS = {"audit_weekday": "Mon", "audit_hour": 6, "verify_after_min": 60, "alert_channel": "#accessibility",
                    "deadline_days": {"critical": 14, "serious": 30, "moderate": 60, "minor": 90}}
ENV = {"CMS webhook": ["CMS_WEBHOOK_SECRET"], "Site fetcher": ["SITE_ORIGIN"], "GitHub": ["GITHUB_TOKEN", "SITE_REPO"],
       "Jira": ["JIRA_URL", "JIRA_TOKEN"], "Slack": ["SLACK_WEBHOOK_URL"], "Email": ["SMTP_URL"], "Claude": ["ANTHROPIC_API_KEY"]}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MAX_PAGE = 1_000_000  # characters of HTML in one published page
RANK = {"ok": 0, "friction": 1, "hard": 2, "blocked": 3}
STEP = dict(S.JOURNEY)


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
          "deadline_days": lambda: isinstance(v, dict) and set(v) == set(DEFAULT_SETTINGS["deadline_days"]) and all(whole(d, 1, 365) for d in v.values())}
    if not ok[k]():
        raise ValueError(f"{k} can't be set to that value")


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
        self.changes = []
        self._load()
        for k, v in DEFAULT_SETTINGS.items():
            if self.s.setting(k) is None:
                self.s.set_setting(k, v)
        self.jobs.handler("audit.run")(lambda p, j: self._audit(p))
        self.jobs.handler("fix.ship")(lambda p, j: self._ship(p))
        self.jobs.handler("deadline.check")(lambda p, j: self._atomic(self._deadlines, p))
        self.jobs.handler("notify")(lambda p, j: self.adapters["Email" if p.get("email") else "Slack"].call(
            "send", to=p.get("email") or self.s.setting("alert_channel"), text=p["text"]))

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
        old = self.jobs.by_key(f"audit:publish:{delivery}")
        if old:
            return {"id": old["id"], "status": old["status"], "duplicate": True}
        self.adapters["CMS webhook"].call("published", path=path, editor=editor)
        with self.change():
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
            return self._record_audit(p, now, A.run(F.copy(self.web)))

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
        rid = f"R-{self.s.count('run') + 1:02d}"
        rec = {"id": rid, "at": fmt(now), "ts": now, "reason": p["reason"], "by": p.get("by"), "pages": p.get("pages"),
               "score": res["score"], "causes": len(res["causes"]), "fingerprints": sorted(found), "journey": journey,
               "new": [{k: f[k] for k in ("rule", "path", "impact", "sc", "evidence")} for f in new], "gone": len(gone),
               "worse": worse, "failing": failing}
        self.s.put("run", rid, rec)
        # verification of shipped fixes
        for sh in self.s.list("shipped"):
            if sh["_status"] in ("verifying", "holding"):
                left = [k for k in sh["resolves"] if k in found]
                status = "regressed" if left else "holding"
                if status != sh["_status"] or sh.get("verified_by") is None:
                    sh.update(verified_by=rid, verified_at=fmt(now), left=left)
                    self.s.put("shipped", sh["id"], {k: v for k, v in sh.items() if not k.startswith("_")}, status=status)
                    if status == "regressed":
                        self.notify(f"{sh['id']} no longer holds after {rid}", f"regressed:{sh['id']}:{rid}")
        # alerts: a step got worse for someone
        if worse:
            aid = f"A-{rid}"
            cause = next((c for c in reversed(self.changes) if c["path"] in {w["path"] for w in worse}), None)
            self.s.put("alert", aid, {"id": aid, "run": rid, "raised_at": fmt(now), "worse": worse, "new": rec["new"], "change": cause}, status="open")
            names = ", ".join(sorted({R.PEOPLE[w["who"]] for w in worse}))
            self.notify(f"{names} now {worse[0]['to']} at '{worse[0]['step']}' after a change to {worse[0]['path']}", f"alert:{aid}")
        for a in self.s.list("alert", status="open"):
            if a["run"] != rid and all(RANK[journey[w["path"]][w["who"]]] <= RANK[w["from"]] for w in a["worse"]):
                a.update(resolved_at=fmt(now), resolved_by=rid)
                self.s.put("alert", a["id"], {k: v for k, v in a.items() if not k.startswith("_")}, status="resolved")
                self.audit.record("system", "alert.resolved", a["id"], {"run": rid})
        # deadlines for every open root cause
        dl = self.s.setting("deadline_days")
        open_ids = set()
        for c in res["causes"]:
            cid = f"{c['rule']}|{c['sig']}"
            open_ids.add(cid)
            if self.s.get("deadline", cid) is None:
                self.s.put("deadline", cid, {"id": cid, "title": c["title"], "impact": c["impact"], "sc": c["sc"], "pages": c["pages"],
                                             "opened": fmt(now), "due_ts": now + dl[c["impact"]] * 86400, "due": day(now + dl[c["impact"]] * 86400)}, status="open")
        for d in self.s.list("deadline"):
            if d["_status"] in ("open", "overdue") and d["id"] not in open_ids:
                d.update(closed=fmt(now), closed_by=rid, on_time=now <= d["due_ts"])
                self.s.put("deadline", d["id"], {k: v for k, v in d.items() if not k.startswith("_")}, status="closed")
        # the statement follows the conformance it describes
        st = self.s.get("statement", "current")
        if st and st["_status"] == "signed" and st["failing"] != failing:
            st.update(review_reason=f"{rid} found {len(failing)} criteria not met; the signed statement lists {len(st['failing'])}")
            self.s.put("statement", "current", {k: v for k, v in st.items() if not k.startswith("_")}, status="needs review")
            self.notify("The accessibility statement no longer matches the site and needs review.", f"statement:review:{rid}")
        elif st and st["_status"] == "needs review" and st["failing"] == failing:
            st.update(review_reason=None, back_in_line=f"{rid}, {fmt(now)}")
            self.s.put("statement", "current", {k: v for k, v in st.items() if not k.startswith("_")}, status="signed")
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
        r = self.jobs.enqueue("fix.ship", {"fix": fid, "by": user}, key="ship:" + pull_request(self.fx[fid])["branch"])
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
        self.jobs.enqueue("audit.run", {"reason": "verify", "by": None}, key=f"audit:verify:{int(now // 3600)}",
                          delay=60 * self.s.setting("verify_after_min"))
        return {"fix": fid, "pr": res["pr"]}

    # ---------------------------------------------------------------- deadlines
    def check_deadlines(self):
        d = iso(self.s.clock())
        return self.jobs.enqueue("deadline.check", {"day": d}, key=f"deadlines:{d}")

    def _deadlines(self, p):
        now = self.s.clock()
        late = []
        for d in self.s.list("deadline", status="open"):
            if now > d["due_ts"]:
                d.update(overdue_since=fmt(now))
                self.s.put("deadline", d["id"], {k: v for k, v in d.items() if not k.startswith("_")}, status="overdue")
                late.append(d)
        for d in late:
            fx = next((f for f in self.fixes if f["rule"] == d["id"].split("|")[0] and f["ticket"]), None)
            owner = self.board.state[fx["id"]]["assignee"] if fx else None
            self.notify(f"Overdue since {d['due']}: {d['title']} ({d['impact']}, WCAG {d['sc']})" + (f", assigned to {owner}" if owner else ""),
                        f"overdue:{d['id']}", email="ruth")
            self.audit.record("system", "deadline.escalated", d["id"], {"due": d["due"], "to": "ruth"})
        return {"overdue": [d["id"] for d in late]}

    # ---------------------------------------------------------------- the statement
    def current(self):
        last = self.s.last("run")
        res = A.run(F.copy(self.web))
        return res, last, Rp.statement(res["conformance"], res["causes"], ())

    def statement_ready(self, user):
        self._require(user, "statement.ready")
        return self._atomic(self._statement_ready, user)

    def _statement_ready(self, user):
        res, last, text = self.current()
        failing = sorted(c["sc"] for c in res["conformance"] if c["status"] != "Supports")
        old = self.s.get("statement", "current")
        version = (old["version"] + 1) if old else 1
        self.s.put("statement", "current", {"id": "current", "version": version, "text": text, "failing": failing, "ready_by": user,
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
        if sorted(c["sc"] for c in self.current()[0]["conformance"] if c["status"] != "Supports") != st["failing"]:
            raise ValueError("the site changed since this statement was prepared; it has to be marked ready again")
        st.update(signed_by=user, signed_at=fmt(self.s.clock()))
        self.s.put("statement", "current", {k: v for k, v in st.items() if not k.startswith("_")}, status="signed")
        self.s.put("statement_history", f"v{st['version']}", {"version": st["version"], "signed_at": st["signed_at"], "failing": st["failing"],
                                                              "text": st["text"]})
        self.audit.record(user, "statement.signed", f"statement:v{st['version']}", {"failing": len(st["failing"])}, self._who(user))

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
    blocked at 'Choose route and date'; the statement is marked for review; Tom swaps it for a
    button by noon and the alert closes. Sat 19 Dec: the captions ticket is a day overdue and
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
        if d == 9:
            until(at(9, 10, 20))
            clean_book = svc.web["pages"]["/book"]
            svc.cms_published("/book", "Leo (marketing)", clean_book.replace('<button type="submit"', PROMO + '<button type="submit"', 1))
            until(at(9, 11, 50))
            svc.cms_published("/book", "Tom Becker", clean_book.replace(
                '<button type="submit"', '<button type="button" class="btn-ghost" onclick="applyWinterCode()">Apply winter code</button>\n<button type="submit"', 1))
            attempt(svc.update_setting, "tom", "verify_after_min", 30)
        until(at(d, 8))
        svc.check_deadlines()
        if d == 21:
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
