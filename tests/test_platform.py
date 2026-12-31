import sqlite3

import pytest

from curbcut.platform.adapters import Mock
from curbcut.platform.audit import Audit
from curbcut.platform.auth import Forbidden, Roles
from curbcut.platform.jobs import Jobs, Permanent
from curbcut.platform.store import Conflict, Store


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def env():
    c = Clock()
    s = Store(clock=c)
    a = Audit(s)
    return c, s, a, Jobs(s, a, base_delay=10)


def test_records_version_and_conflict(env):
    _, s, _, _ = env
    assert s.put("docs", "a", {"x": 1}, "new") == 1
    assert s.put("docs", "a", {"x": 2}, "ok", expect_version=1) == 2
    with pytest.raises(Conflict):
        s.put("docs", "a", {"x": 3}, "ok", expect_version=1)
    assert s.get("docs", "a")["x"] == 2 and s.counts("docs") == {"ok": 1}


def test_jobs_idempotent_retry_then_dead(env):
    c, s, a, j = env
    m = Mock("crm")
    m.fail_next(5)

    @j.handler("sync")
    def sync(p, job):
        return m.call("upsert", **p)

    first = j.enqueue("sync", {"id": 1}, key="sync:1", max_attempts=3)
    assert j.enqueue("sync", {"id": 1}, key="sync:1")["duplicate"]
    assert j.run_due()[0]["status"] == "retry"
    assert j.run_due() == []          # backoff: not due yet
    c.t += 10
    assert j.run_due()[0]["status"] == "retry"
    c.t += 20
    assert j.run_due()[0]["status"] == "dead"
    assert a.entries()[0]["action"] == "job.dead"
    j.retry(first["id"], "ops")
    m._fail.clear()
    assert j.run_due()[0]["status"] == "done"
    assert j.get(first["id"])["result"]["op"] == "upsert"


def test_permanent_errors_skip_retries(env):
    _, _, _, j = env

    @j.handler("bad")
    def bad(p, job):
        raise Permanent("invalid input")

    j.enqueue("bad", {})
    assert j.run_due()[0]["status"] == "dead"


def test_audit_chain_detects_tampering(env):
    _, s, a, _ = env
    for i in range(3):
        a.record("u1", "approve", f"doc:{i}", {"n": i}, role="lead")
    assert a.verify()["ok"]
    for sql in ("UPDATE audit SET actor='x'", "DELETE FROM audit"):
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            s.x(sql)
    s.x("DROP TRIGGER audit_no_update")  # somebody with the file in their hands
    s.x("UPDATE audit SET detail='{\"n\": 9}' WHERE seq=2")
    assert a.verify() == {"ok": False, "broken_at": 2}


def test_roles():
    r = Roles({"ann": {"name": "Ann", "role": "admin"}, "bo": {"name": "Bo", "role": "viewer"}}, {"settings.edit": ["admin"]})
    assert r.can("ann", "settings.edit") and not r.can("bo", "settings.edit")
    with pytest.raises(Forbidden):
        r.require("bo", "settings.edit")


def test_an_older_database_is_brought_up_to_date(tmp_path):
    from curbcut.platform.store import MIGRATIONS, SCHEMA
    path = str(tmp_path / "old.db")
    db = sqlite3.connect(path)
    for sql in SCHEMA:
        db.execute(sql.replace(", lease_until REAL", ""))
    db.execute("INSERT INTO schema_version VALUES (7)")
    db.execute("INSERT INTO records VALUES ('docs', 'a', 'new', '{\"x\": 1}', 1, 1, 1)")
    db.commit()
    db.close()
    s = Store(path)
    assert s.get("docs", "a")["x"] == 1 and s.x("SELECT version FROM schema_version").fetchone()[0] == MIGRATIONS[-1][0]
    assert "lease_until" in {r["name"] for r in s.x("PRAGMA table_info(jobs)")}
    Store(path)  # nothing runs twice
    s.x("UPDATE schema_version SET version=99")
    with pytest.raises(RuntimeError, match="newer"):
        Store(path)


def test_paging_finds_the_text_as_written(env):
    _, s, a, _ = env
    for i in range(7):
        s.put("docs", str(i), {"n": i, "t": "50% off" if i == 3 else "50 off"}, "new" if i % 2 else "old")
    p = s.page("docs", limit=3, offset=3)
    assert p["total"] == 7 and [d["n"] for d in p["items"]] == [3, 2, 1]
    assert [d["n"] for d in s.page("docs", q="50%")["items"]] == [3] and s.page("docs", status="new")["total"] == 3
    a.record("priya", "fix.approved", "F-1")
    a.record("tom", "fix.shipped", "F-1")
    assert a.page(q="shipped")["total"] == 1 and a.page(q="%")["total"] == 0 and a.page(limit=1)["total"] == 2
