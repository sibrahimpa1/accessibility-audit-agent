"""The service API (FastAPI). Every request carries a personal token: Authorization: Bearer <token>.

    pip install -r requirements-service.txt
    python -m curbcut token priya                 # prints a token and its entry for CURBCUT_TOKENS
    CURBCUT_SERVICE=1 CURBCUT_DB=var/service.db uvicorn curbcut.api:app --port 8000

    GET  /api/fixes                              every fix with its approvals, pull request and state
    POST /api/fixes/{id}/approve|ship|reopen     approvals by role; ship queues one pull request job
    POST /api/fixes/{id}/reject {reason}
    POST /api/fixes/{id}/colour {colour}         the brand owner picks a palette colour that passes
    POST /api/tickets/{id}/assign {to}           accessibility lead only
    POST /api/audits                             audit the whole site now (it also runs weekly)
    POST /api/webhooks/cms {path, editor, html}  the CMS published a page: audit it now (signed)
    GET  /api/runs, /api/journey, /api/alerts, /api/shipped, /api/deadlines, /api/statement
    POST /api/statement/ready, /api/statement/sign {version}
    GET  /api/plan?hours=12&must=keyboard        the fixes that let most people through in the hours there are
    GET  /api/pulls, /api/pulls/{n}; POST /api/pulls {number, title, edits}, /api/pulls/{n}/merge
    PUT  /api/gate/policy {block_at, focus}
    GET  /api/focus?path=/book; PUT the same {expected, version}
    GET  /api/exceptions; POST {cause, ground, reason, instead, until}, /api/exceptions/{id}/accept|decline|withdraw
    PUT  /api/criteria/{sc} {result, note}       a manual test result
    POST /api/check {html, css}                  audit any one page and get a fixed copy; nothing is stored
    GET  /api/report.json, /api/report.csv, /api/report.html
    GET  /api/jobs, /api/errors, /api/audit, /api/logs
    POST /api/errors/{job}/retry|drop, PUT /api/settings/{key}, POST /api/worker/run
    GET  /healthz, /readyz                       no token needed
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager

try:
    from fastapi import Body, Depends, FastAPI, HTTPException, Request
    from fastapi.responses import HTMLResponse, JSONResponse, Response
except ImportError:  # pragma: no cover
    FastAPI = None

from . import audit as A, check as C, fixes as F, report as Rp
from .platform.auth import Forbidden, HeaderAuth, TokenAuth, check_webhook
from .platform.store import Conflict
from .service import Service

log = logging.getLogger("curbcut.api")
MAX_BODY = 2_000_000
HEADERS = [(b"x-content-type-options", b"nosniff"), (b"cache-control", b"no-store"), (b"referrer-policy", b"no-referrer"),
           (b"x-frame-options", b"DENY"), (b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'")]


class Edge:
    """Size limit and response headers for every request, before any route sees it."""

    def __init__(self, app, limit=MAX_BODY):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def out(msg):
            if msg["type"] == "http.response.start":
                msg = dict(msg, headers=list(msg.get("headers", [])) + HEADERS)
            await send(msg)

        async def refuse():
            await JSONResponse({"detail": "The request is too large."}, 413)(scope, receive, out)

        length = dict(scope["headers"]).get(b"content-length", b"0")
        if not length.isdigit() or int(length) > self.limit:
            return await refuse()
        # read the body here, counted, so a request without a length can't get past the limit either
        body, more = b"", True
        while more:
            msg = await receive()
            if msg["type"] != "http.request":
                return
            body, more = body + msg.get("body", b""), msg.get("more_body", False)
            if len(body) > self.limit:
                return await refuse()
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await self.app(scope, replay, out)


class Worker(threading.Thread):
    """Runs due jobs and the calendar in the API process. stop() lets the job in hand finish."""

    def __init__(self, svc, every=5.0):
        super().__init__(name="curbcut-worker", daemon=True)
        self.svc, self.every, self.quit, self.beat = svc, every, threading.Event(), time.monotonic()

    def run(self):
        while not self.quit.is_set():
            try:
                self.svc.tick()
                self.svc.jobs.run_due(limit=1)
                while not self.quit.is_set() and self.svc.jobs.due():
                    self.beat = time.monotonic()
                    self.svc.jobs.run_due(limit=1)
            except Exception:  # noqa: BLE001 - the loop must outlive one bad round
                log.exception("worker round failed")
            self.beat = time.monotonic()
            self.quit.wait(self.every)

    def alive(self):
        return self.is_alive() and time.monotonic() - self.beat < 120

    def stop(self, timeout=30):
        self.quit.set()
        self.join(timeout)


def make_app(svc, auth=None, cms_secret=None, worker=None):
    """auth defaults to the X-User header for tests and local trials; _service() never uses that default."""
    from .platform.logs import RECENT
    trial = auth is None or isinstance(auth, HeaderAuth)
    auth = auth or HeaderAuth()

    @asynccontextmanager
    async def life(_):
        if worker:
            worker.start()
        yield
        if worker:
            worker.stop()

    app = FastAPI(title="Curbcut", version="3.0", lifespan=life, docs_url="/docs" if trial else None, redoc_url=None,
                  openapi_url="/openapi.json" if trial else None)
    app.add_middleware(Edge)

    def who(request: Request):
        user = auth.user(request.headers)
        if user is None:
            raise HTTPException(401, "Sign in first.", headers={"WWW-Authenticate": "Bearer"})
        return user

    def guard(fn, *a):
        try:
            return fn(*a)
        except (Forbidden, PermissionError) as e:
            raise HTTPException(403, str(e))
        except KeyError:
            raise HTTPException(404, "Not found.")
        except Conflict:
            raise HTTPException(409, "Someone else changed this. Load it again.")
        except ValueError as e:
            raise HTTPException(409, str(e))

    def may(perm):
        def check(user: str = Depends(who)):
            guard(svc.roles.require, user, perm)
            return user
        return Depends(check)

    def plain(rows):
        return [{k: v for k, v in r.items() if k != "fingerprints"} for r in rows]

    @app.get("/api/fixes")
    def fixes(user: str = may("read")):
        return [{"id": f["id"], "title": f["title"], "impact": f["impact"], "sc": f["sc"], "ticket": f["ticket"], "approvals": f["approvals"],
                 **svc.board.state[f["id"]]} for f in svc.board.fixes.values()]

    @app.post("/api/fixes/{fid}/colour")
    def colour(fid: str, body: dict = Body(...), user: str = Depends(who)):
        guard(svc.choose_colour, user, fid, body.get("colour"))
        return svc.board.state[fid]

    @app.post("/api/fixes/{fid}/reject")
    def reject(fid: str, body: dict = Body(...), user: str = Depends(who)):
        guard(svc.reject, user, fid, body.get("reason"))
        return svc.board.state[fid]

    @app.post("/api/fixes/{fid}/{what}")
    def act(fid: str, what: str, user: str = Depends(who)):
        if what not in ("approve", "ship", "reopen"):
            raise HTTPException(404, "Use approve, ship, reject, reopen or colour.")
        return guard({"approve": svc.approve, "ship": svc.ship, "reopen": svc.reopen}[what], user, fid) or svc.board.state[fid]

    @app.post("/api/tickets/{fid}/assign")
    def assign(fid: str, body: dict = Body(...), user: str = Depends(who)):
        guard(svc.assign, user, fid, body.get("to"))
        return svc.board.state[fid]

    @app.post("/api/audits", status_code=202)
    def audits(user: str = Depends(who)):
        return guard(svc.run_audit, user, "manual")

    @app.post("/api/webhooks/cms", status_code=202)
    async def cms(request: Request):
        raw = await request.body()
        sig = request.headers.get("x-signature", "")
        if cms_secret:
            if not check_webhook(cms_secret, request.headers.get("x-timestamp", ""), raw, sig, time.time()):
                raise HTTPException(401, "Bad signature.")
        elif not trial:
            raise HTTPException(503, "The CMS webhook isn't configured.")
        try:
            body = json.loads(raw)
        except ValueError:
            raise HTTPException(422, "Send JSON.")
        if not isinstance(body, dict) or not isinstance(body.get("path"), str):
            raise HTTPException(422, "path is missing.")
        delivery = hashlib.sha256(sig.encode()).hexdigest()[:24] if cms_secret else None
        return guard(svc.cms_published, body["path"], body.get("editor", "cms"), body.get("html"), delivery)

    @app.get("/api/runs")
    def runs(user: str = may("read")):
        return plain(svc.s.list("run"))

    @app.get("/api/journey")
    def journey(user: str = may("read")):
        last = svc.s.last("run")
        return last["journey"] if last else {}

    @app.get("/api/alerts")
    def alerts(user: str = may("read")):
        return svc.s.list("alert")

    @app.get("/api/shipped")
    def shipped(user: str = may("read")):
        return svc.s.list("shipped")

    @app.get("/api/deadlines")
    def deadlines(user: str = may("read")):
        return svc.s.list("deadline")

    @app.get("/api/statement")
    def statement(user: str = may("read")):
        return svc.s.get("statement", "current") or {}

    @app.post("/api/statement/ready")
    def statement_ready(user: str = Depends(who)):
        guard(svc.statement_ready, user)
        return svc.s.get("statement", "current")

    @app.post("/api/statement/sign")
    def statement_sign(body: dict = Body(default={}), user: str = Depends(who)):
        guard(svc.sign_statement, user, body.get("version"))
        return svc.s.get("statement", "current")

    @app.get("/api/plan")
    def plan(hours: float = 12, must: str = "", user: str = may("read")):
        return guard(svc.plan, user, hours, [m for m in must.split(",") if m])

    @app.get("/api/pulls")
    def pulls(user: str = may("read")):
        return [dict({k: r[k] for k in ("number", "title", "author", "opened", "verdict")}, status=r["_status"]) for r in svc.s.list("gate")]

    @app.get("/api/pulls/{number}")
    def pull(number: int, user: str = may("read")):
        return guard(svc.pull, number)

    @app.post("/api/pulls", status_code=201)
    def open_pull(body: dict = Body(...), user: str = Depends(who)):
        return guard(svc.open_pull, user, body)

    @app.post("/api/pulls/{number}/merge")
    def merge_pull(number: int, user: str = Depends(who)):
        return guard(svc.merge_pull, user, number)

    @app.put("/api/gate/policy")
    def policy(body: dict = Body(...), user: str = Depends(who)):
        guard(svc.set_policy, user, body)
        return svc.s.setting("gate_policy")

    @app.get("/api/focus")
    def focus_get(path: str, user: str = may("read")):
        return guard(svc.focus_view, path)

    @app.put("/api/focus")
    def focus_put(path: str, body: dict = Body(...), user: str = Depends(who)):
        return guard(svc.set_focus, user, path, body.get("expected"), body.get("version"))

    @app.get("/api/exceptions")
    def exceptions(user: str = may("read")):
        return svc.s.list("exception")

    @app.post("/api/exceptions", status_code=201)
    def propose(body: dict = Body(...), user: str = Depends(who)):
        return guard(svc.propose_exception, user, body)

    @app.post("/api/exceptions/{eid}/{what}")
    def decide(eid: str, what: str, body: dict = Body(default={}), user: str = Depends(who)):
        if what == "withdraw":
            guard(svc.withdraw_exception, user, eid)
        elif what in ("accept", "decline"):
            guard(svc.decide_exception, user, eid, what == "accept", body.get("note", ""))
        else:
            raise HTTPException(404, "Use accept, decline or withdraw.")
        return svc.s.get("exception", eid)

    @app.put("/api/criteria/{sc}")
    def criterion(sc: str, body: dict = Body(...), user: str = Depends(who)):
        guard(svc.record_manual, user, sc, body.get("result"), body.get("note", ""))
        return svc.s.get("manual", sc)

    @app.get("/api/report.{kind}")
    def report(kind: str, user: str = may("read")):
        res = A.run(F.copy(svc.web))
        rows, doc = svc.rows(res), svc.statement_doc(res)
        if kind == "csv":
            return Response(Rp.to_csv(rows), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="conformance.csv"'})
        if kind == "html":
            return HTMLResponse(Rp.to_html(rows, doc, "Accessibility conformance report", f"WCAG 2.2 level A and AA, {len(res['web']['pages'])} pages"),
                                headers={"Content-Disposition": 'attachment; filename="conformance.html"'})
        if kind == "json":
            return {"criteria": rows, "standing": Rp.standing(rows), "statement": doc}
        raise HTTPException(404, "Use json, csv or html.")

    @app.post("/api/check")
    def check(body: dict = Body(...), user: str = may("read")):
        return guard(C.check, body.get("html"), body.get("css") or "")

    @app.post("/api/worker/run")
    def run_worker(user: str = may("jobs.run")):
        return svc.jobs.run_due()

    @app.get("/api/jobs")
    def jobs(user: str = may("ops.read")):
        return svc.jobs.list(limit=200)

    @app.get("/api/errors")
    def errors(user: str = may("ops.read")):
        return svc.jobs.list("dead")

    @app.post("/api/errors/{job_id}/{what}")
    def error_action(job_id: int, what: str, user: str = Depends(who)):
        if what not in ("retry", "drop"):
            raise HTTPException(404, "Use retry or drop.")
        guard(svc.error_action, user, job_id, what)
        return svc.jobs.get(job_id)

    @app.put("/api/settings/{k}")
    def setting(k: str, body: dict = Body(...), user: str = Depends(who)):
        guard(svc.update_setting, user, k, body.get("value"))
        return {"key": k, "value": svc.s.setting(k)}

    @app.get("/api/audit")
    def audit(user: str = may("ops.read")):
        return {"entries": svc.audit.entries(limit=200), "verify": svc.audit.verify()}

    @app.get("/api/logs")
    def logs(user: str = may("logs.read")):
        return list(RECENT)

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    @app.get("/readyz")
    def readyz():
        try:
            svc.s.x("SELECT 1 FROM jobs LIMIT 1")
            ok = worker is None or worker.alive()
        except Exception:  # noqa: BLE001 - not ready, whatever the reason
            ok = False
        return JSONResponse({"ok": ok}, 200 if ok else 503)

    @app.get("/api/health")
    def health():
        return {"ok": True, "jobs": svc.jobs.counts(), "audit": svc.audit.verify()}

    return app


def _service():
    from .platform.logs import setup
    from .platform.store import Store
    if os.environ.get("CURBCUT_TOKENS"):
        auth = TokenAuth(os.environ["CURBCUT_TOKENS"])
    elif os.environ.get("CURBCUT_TRIAL") == "1":
        auth = HeaderAuth()
    else:
        raise SystemExit("Set CURBCUT_TOKENS (python -m curbcut token <user>), or CURBCUT_TRIAL=1 to try it on this machine only.")
    setup()
    svc = Service(store=Store(os.environ.get("CURBCUT_DB", "var/service.db")))
    return make_app(svc, auth, os.environ.get("CMS_WEBHOOK_SECRET"), Worker(svc))


app = _service() if FastAPI and os.environ.get("CURBCUT_SERVICE") == "1" else None
