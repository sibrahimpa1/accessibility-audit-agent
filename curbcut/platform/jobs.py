"""Background jobs. Enqueue with an idempotency key and the same work is never queued twice.
A worker runs due jobs; a failure is retried with exponential backoff until max_attempts, then it
is parked as dead for a person to retry or drop from the admin view. Errors that can't succeed
on retry (bad input, permission) raise Permanent and go straight to dead. A running job holds a
lease: if its worker dies, the job is picked up again once the lease ends, so handlers must be safe
to run twice."""
import json
import logging
import traceback

log = logging.getLogger("jobs")


class Permanent(Exception):
    """Retrying won't help."""


class Jobs:
    def __init__(self, store, audit=None, base_delay=30.0, lease=300.0):
        self.s, self.audit, self.base_delay, self.handlers, self.lease = store, audit, base_delay, {}, lease

    def handler(self, kind):
        def wrap(fn):
            self.handlers[kind] = fn
            return fn
        return wrap

    def enqueue(self, kind, payload, key=None, max_attempts=4, delay=0.0, again=False):
        """again: a job with this key that failed or was dropped is queued afresh, because a person asked for it."""
        now = self.s.clock()
        with self.s.tx():
            if key:
                row = self.s.x("SELECT id, status FROM jobs WHERE idempotency_key=?", (key,)).fetchone()
                if row and again and row["status"] in ("dead", "dropped"):
                    self.s.x("UPDATE jobs SET status='queued', payload=?, attempts=0, run_after=?, last_error=NULL, finished_at=NULL WHERE id=?",
                             (json.dumps(payload), now + delay, row["id"]))
                    return {"id": row["id"], "status": "queued", "duplicate": False}
                if row:
                    return {"id": row["id"], "status": row["status"], "duplicate": True}
            cur = self.s.x("INSERT INTO jobs (kind, payload, idempotency_key, status, max_attempts, run_after, created_at) VALUES (?,?,?,?,?,?,?)",
                           (kind, json.dumps(payload), key, "queued", max_attempts, now + delay, now))
            return {"id": cur.lastrowid, "status": "queued", "duplicate": False}

    def get(self, job_id):
        r = self.s.x("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return None if r is None else self._row(r)

    def _row(self, r):
        d = dict(r)
        d["payload"] = json.loads(d["payload"])
        d["result"] = json.loads(d["result"]) if d["result"] else None
        return d

    def list(self, status=None, limit=200):
        q, a = "SELECT * FROM jobs", []
        if status:
            q, a = q + " WHERE status=?", [status]
        return [self._row(r) for r in self.s.x(q + " ORDER BY id DESC LIMIT ?", a + [limit]).fetchall()]

    def page(self, status=None, limit=50, offset=0):
        where, a = ("WHERE status=?", [status]) if status else ("", [])
        total = self.s.x(f"SELECT COUNT(*) FROM jobs {where}", a).fetchone()[0]
        return {"total": total, "items": [self._row(r) for r in self.s.x(f"SELECT * FROM jobs {where} ORDER BY id DESC LIMIT ? OFFSET ?", a + [limit, offset]).fetchall()]}

    def waiting(self):
        return [self._row(r) for r in self.s.x("SELECT * FROM jobs WHERE status IN ('queued','retry') ORDER BY id").fetchall()]

    def counts(self):
        return {r[0]: r[1] for r in self.s.x("SELECT status, COUNT(*) FROM jobs GROUP BY status")}

    def due(self):
        now = self.s.clock()
        return self.s.x("SELECT 1 FROM jobs WHERE status IN ('queued','retry') AND run_after<=? LIMIT 1", (now,)).fetchone() is not None

    def run_due(self, limit=100):
        """Run every job that is due now. Returns what happened, for logs and tests."""
        done = []
        for _ in range(limit):
            now = self.s.clock()
            with self.s.tx():
                self.s.x("UPDATE jobs SET status=CASE WHEN attempts>=max_attempts THEN 'dead' ELSE 'retry' END, run_after=?, "
                         "last_error='the worker stopped before finishing' WHERE status='running' AND COALESCE(lease_until, 0)<=?", (now, now))
                r = self.s.x("SELECT * FROM jobs WHERE status IN ('queued','retry') AND run_after<=? ORDER BY run_after, id LIMIT 1", (now,)).fetchone()
                if not r:
                    break
                self.s.x("UPDATE jobs SET status='running', attempts=attempts+1, lease_until=? WHERE id=?", (now + self.lease, r["id"]))
            job = self._row(r)
            job["attempts"] += 1
            done.append(self._run(job))
        return done

    def _run(self, job):
        fn = self.handlers.get(job["kind"])
        try:
            if fn is None:
                raise Permanent(f"no handler for {job['kind']}")
            result = fn(job["payload"], job)
            self.s.x("UPDATE jobs SET status='done', result=?, last_error=NULL, finished_at=? WHERE id=? AND status='running' AND attempts=?",
                     (json.dumps(result), self.s.clock(), job["id"], job["attempts"]))
            log.info("job done", extra={"ctx": {"job": job["id"], "kind": job["kind"], "attempt": job["attempts"]}})
            return {"id": job["id"], "status": "done"}
        except Exception as e:  # noqa: BLE001 - every failure is recorded on the job
            permanent = isinstance(e, Permanent) or job["attempts"] >= job["max_attempts"]
            status = "dead" if permanent else "retry"
            delay = self.base_delay * (2 ** (job["attempts"] - 1))
            self.s.x("UPDATE jobs SET status=?, last_error=?, run_after=? WHERE id=? AND status='running' AND attempts=?",
                     (status, f"{type(e).__name__}: {e}"[:500], self.s.clock() + delay, job["id"], job["attempts"]))
            log.warning("job failed", extra={"ctx": {"job": job["id"], "kind": job["kind"], "attempt": job["attempts"], "status": status, "error": str(e)}})
            if status == "dead" and self.audit:
                self.audit.record("system", "job.dead", f"job:{job['id']}", {"kind": job["kind"], "error": str(e)})
            if not isinstance(e, (Permanent, ConnectionError, TimeoutError, RuntimeError, ValueError, KeyError)):
                log.debug(traceback.format_exc())
            return {"id": job["id"], "status": status, "error": str(e)}

    def by_key(self, key):
        r = self.s.x("SELECT * FROM jobs WHERE idempotency_key=?", (key,)).fetchone()
        return self._row(r) if r else None

    def retry(self, job_id, actor="system"):
        self._move(job_id, actor, "job.retry", "UPDATE jobs SET status='queued', run_after=?, attempts=0 WHERE id=? AND status='dead'",
                   "only a failed job can be retried")

    def drop(self, job_id, actor="system"):
        self._move(job_id, actor, "job.drop", "UPDATE jobs SET status='dropped', finished_at=? WHERE id=? AND status IN ('dead','queued','retry')",
                   "only a failed or waiting job can be dropped")

    def _move(self, job_id, actor, action, sql, why):
        with self.s.tx():
            if self.get(job_id) is None:
                raise KeyError(job_id)
            if not self.s.x(sql, (self.s.clock(), job_id)).rowcount:
                raise ValueError(why)
            if self.audit:
                self.audit.record(actor, action, f"job:{job_id}")
