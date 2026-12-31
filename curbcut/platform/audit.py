"""Append-only audit log: the database refuses to change or delete an entry. Each entry carries the hash of the one before it, so editing or deleting
any past entry breaks every hash after it and verify() names the first broken entry."""
import hashlib
import json

from .store import like

GENESIS = "0" * 64


def _hash(prev, at, actor, role, action, target, detail):
    raw = json.dumps([prev, round(at, 6), actor, role, action, target, detail], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()


class Audit:
    def __init__(self, store):
        self.s = store

    def record(self, actor, action, target=None, detail=None, role=None):
        with self.s.tx():
            last = self.s.x("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
            prev = last[0] if last else GENESIS
            at = self.s.clock()
            d = json.dumps(detail or {}, sort_keys=True, ensure_ascii=False)
            h = _hash(prev, at, actor, role, action, target, d)
            self.s.x("INSERT INTO audit (at, actor, role, action, target, detail, prev_hash, hash) VALUES (?,?,?,?,?,?,?,?)",
                     (at, actor, role, action, target, d, prev, h))
            return h

    def entries(self, target=None, limit=200):
        q, a = "SELECT * FROM audit", []
        if target:
            q, a = q + " WHERE target=?", [target]
        rows = self.s.x(q + " ORDER BY seq DESC LIMIT ?", a + [limit]).fetchall()
        return [dict(r, detail=json.loads(r["detail"])) for r in rows]

    def page(self, q="", limit=50, offset=0):
        where, a = "1=1", []
        if q:
            where, a = "actor LIKE ? ESCAPE '!' OR action LIKE ? ESCAPE '!' OR target LIKE ? ESCAPE '!'", [like(q)] * 3
        total = self.s.x(f"SELECT COUNT(*) FROM audit WHERE {where}", a).fetchone()[0]
        rows = self.s.x(f"SELECT * FROM audit WHERE {where} ORDER BY seq DESC LIMIT ? OFFSET ?", a + [limit, offset]).fetchall()
        return {"total": total, "items": [dict(r, detail=json.loads(r["detail"])) for r in rows]}

    def verify(self):
        prev = GENESIS
        for r in self.s.x("SELECT * FROM audit ORDER BY seq").fetchall():
            if r["prev_hash"] != prev or _hash(prev, r["at"], r["actor"], r["role"], r["action"], r["target"], r["detail"]) != r["hash"]:
                return {"ok": False, "broken_at": r["seq"]}
            prev = r["hash"]
        return {"ok": True, "broken_at": None}
