"""The service API (FastAPI). X-User stands in for your SSO.

    pip install "fastapi<0.130" "uvicorn<0.40"
    CURBCUT_SERVICE=1 CURBCUT_DB=var/service.db uvicorn curbcut.api:app --port 8000

    GET  /api/fixes                              every fix with its approvals, pull request and state
    POST /api/fixes/{id}/approve|ship            approvals by role; ship queues one pull request job
    POST /api/fixes/{id}/colour {colour}         the brand owner picks a palette colour that passes
    POST /api/tickets/{id}/assign {to}           accessibility lead only
    POST /api/audits                             audit the whole site now (it also runs weekly)
    POST /api/webhooks/cms {path, editor, html}  the CMS published a page: audit it now
    GET  /api/runs, /api/journey, /api/alerts, /api/shipped, /api/deadlines, /api/statement
    POST /api/statement/ready|sign               the lead marks it ready, the client signs
    GET  /api/jobs, /api/errors, /api/audit, /api/logs, /api/health
    POST /api/errors/{job}/retry|drop, PUT /api/settings/{key}, POST /api/worker/run
"""
from __future__ import annotations

import hmac
import os

try:
    from fastapi import Body, FastAPI, Header, HTTPException
except ImportError:  # pragma: no cover
    FastAPI = None

from .platform.auth import Forbidden
from .service import Service


def make_app(svc):
    from .platform.logs import RECENT

    app = FastAPI(title="Curbcut", version="2.0")

    def guard(fn, *a):
        try:
            return fn(*a)
        except (Forbidden, PermissionError) as e:
            raise HTTPException(403, str(e))
        except KeyError:
            raise HTTPException(404, "Not found.")
        except ValueError as e:
            raise HTTPException(409, str(e))

    def read(who):
        guard(svc.roles.require, who, "read")

    def plain(rows):
        return [{k: v for k, v in r.items() if k not in ("fingerprints",)} for r in rows]

    @app.get("/api/fixes")
    def fixes(x_user: str = Header(...)):
        read(x_user)
        return [{"id": f["id"], "title": f["title"], "impact": f["impact"], "sc": f["sc"], "ticket": f["ticket"], "approvals": f["approvals"],
                 **svc.board.state[f["id"]]} for f in svc.board.fixes.values()]

    @app.post("/api/fixes/{fid}/colour")
    def colour(fid: str, body: dict = Body(...), x_user: str = Header(...)):
        guard(svc.choose_colour, x_user, fid, body.get("colour", ""))
        return svc.board.state[fid]

    @app.post("/api/fixes/{fid}/{what}")
    def act(fid: str, what: str, x_user: str = Header(...)):
        if what not in ("approve", "ship"):
            raise HTTPException(404, "Use approve or ship.")
        if fid not in svc.fx:
            raise HTTPException(404, "Not found.")
        return guard(getattr(svc, what), x_user, fid)

    @app.post("/api/tickets/{fid}/assign")
    def assign(fid: str, body: dict = Body(...), x_user: str = Header(...)):
        guard(svc.assign, x_user, fid, body.get("to", ""))
        return svc.board.state[fid]

    @app.post("/api/audits", status_code=202)
    def audits(x_user: str = Header(...)):
        return guard(svc.run_audit, x_user, "manual")

    @app.post("/api/webhooks/cms", status_code=202)
    def cms(body: dict = Body(...), x_signature: str = Header("")):
        secret = os.environ.get("CMS_WEBHOOK_SECRET", "")
        if secret and not hmac.compare_digest(secret, x_signature):
            raise HTTPException(401, "Bad signature.")
        if body.get("path") not in svc.web["pages"]:
            raise HTTPException(404, "Unknown page.")
        return svc.cms_published(body["path"], body.get("editor", "cms"), body.get("html", ""))

    @app.get("/api/runs")
    def runs(x_user: str = Header(...)):
        read(x_user)
        return plain(svc.s.list("run"))

    @app.get("/api/journey")
    def journey(x_user: str = Header(...)):
        read(x_user)
        last = (svc.s.list("run") or [None])[-1]
        return last["journey"] if last else {}

    @app.get("/api/alerts")
    def alerts(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("alert")

    @app.get("/api/shipped")
    def shipped(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("shipped")

    @app.get("/api/deadlines")
    def deadlines(x_user: str = Header(...)):
        read(x_user)
        return svc.s.list("deadline")

    @app.get("/api/statement")
    def statement(x_user: str = Header(...)):
        read(x_user)
        return svc.s.get("statement", "current") or {}

    @app.post("/api/statement/{what}")
    def statement_act(what: str, x_user: str = Header(...)):
        if what not in ("ready", "sign"):
            raise HTTPException(404, "Use ready or sign.")
        guard(svc.statement_ready if what == "ready" else svc.sign_statement, x_user)
        return svc.s.get("statement", "current")

    @app.post("/api/worker/run")
    def worker(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.run_due()

    @app.get("/api/jobs")
    def jobs(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.list(limit=200)

    @app.get("/api/errors")
    def errors(x_user: str = Header(...)):
        read(x_user)
        return svc.jobs.list("dead")

    @app.post("/api/errors/{job_id}/{what}")
    def error_action(job_id: int, what: str, x_user: str = Header(...)):
        if what not in ("retry", "drop"):
            raise HTTPException(404, "Use retry or drop.")
        guard(svc.error_action, x_user, job_id, what)
        return svc.jobs.get(job_id)

    @app.put("/api/settings/{k}")
    def setting(k: str, body: dict = Body(...), x_user: str = Header(...)):
        guard(svc.update_setting, x_user, k, body.get("value"))
        return {"key": k, "value": svc.s.setting(k)}

    @app.get("/api/audit")
    def audit(x_user: str = Header(...)):
        read(x_user)
        return {"entries": svc.audit.entries(limit=200), "verify": svc.audit.verify()}

    @app.get("/api/logs")
    def logs(x_user: str = Header(...)):
        read(x_user)
        return list(RECENT)

    @app.get("/api/health")
    def health():
        return {"ok": True, "jobs": svc.jobs.counts(), "audit": svc.audit.verify(), "integrations": svc.integrations()}

    return app


def _service():
    from .platform.logs import setup
    from .platform.store import Store
    setup()
    os.makedirs("var", exist_ok=True)
    return make_app(Service(store=Store(os.environ.get("CURBCUT_DB", "var/service.db"))))


app = _service() if FastAPI and os.environ.get("CURBCUT_SERVICE") == "1" else None
