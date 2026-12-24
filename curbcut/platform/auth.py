"""Roles and permissions. A request carries a user; the user has one role; each action names the
roles allowed to do it. Swap the user table for your identity provider (SSO, OAuth) in production."""
import hashlib
import hmac
import re
import secrets


class Forbidden(Exception):
    pass


class Roles:
    def __init__(self, users, permissions):
        self.users, self.permissions = users, permissions  # users: {id: {name, role}}, permissions: {action: [roles]}

    def user(self, user_id):
        if user_id not in self.users:
            raise Forbidden("unknown user")
        return dict(self.users[user_id], id=user_id)

    def can(self, user_id, action):
        return user_id in self.users and self.users[user_id]["role"] in self.permissions.get(action, [])

    def require(self, user_id, action):
        u = self.user(user_id)
        if u["role"] not in self.permissions.get(action, []):
            allowed = ", ".join(self.permissions.get(action, [])) or "nobody"
            raise Forbidden(f"{u['name']} ({u['role']}) can't {action}; allowed: {allowed}")
        return u

    def matrix(self):
        roles = sorted({u["role"] for u in self.users.values()})
        return {"roles": roles, "actions": {a: [r in rs for r in roles] for a, rs in self.permissions.items()}}


class HeaderAuth:
    """X-User names the user. Anyone can claim to be anyone: only for tests and a trial on your own machine."""

    def user(self, headers):
        return headers.get("x-user") or None


class TokenAuth:
    """Authorization: Bearer <token>. The configuration holds SHA-256 hashes ("priya:<hash>,tom:<hash>"),
    so reading it doesn't let anyone in."""

    def __init__(self, spec):
        self.hashes = []
        for part in filter(None, (p.strip() for p in (spec or "").split(","))):
            user, _, digest = part.partition(":")
            if not user or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("CURBCUT_TOKENS: expected user:sha256 pairs separated by commas")
            self.hashes.append((user, digest))
        if not self.hashes:
            raise ValueError("CURBCUT_TOKENS is empty")

    def user(self, headers):
        scheme, _, token = (headers.get("authorization") or "").partition(" ")
        digest = hashlib.sha256(token.strip().encode()).hexdigest()
        found = None
        for user, known in self.hashes:  # every entry is compared, whichever matches
            if hmac.compare_digest(digest, known):
                found = user
        return found if scheme.lower() == "bearer" else None


def new_token(user):
    """(token for the person, entry for CURBCUT_TOKENS)"""
    token = secrets.token_urlsafe(32)
    return token, f"{user}:{hashlib.sha256(token.encode()).hexdigest()}"


def sign_webhook(secret, timestamp, body):
    return "sha256=" + hmac.new(secret.encode(), str(timestamp).encode() + b"." + body, hashlib.sha256).hexdigest()


def check_webhook(secret, timestamp, body, signature, now, window=300):
    """The signature covers the timestamp and the exact bytes, and only counts for five minutes."""
    if not re.fullmatch(r"\d{1,12}", timestamp or "") or abs(now - int(timestamp)) > window:
        return False
    return hmac.compare_digest(sign_webhook(secret, timestamp, body).encode(), (signature or "").encode())
