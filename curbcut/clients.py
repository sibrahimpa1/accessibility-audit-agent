"""Live clients. Each answers the same operations as its mock and takes `send`, so the tests run them
against a fake transport. Every request goes through netguard: public addresses only, no redirects."""
import hashlib
import hmac
import http.client
import json
import os
import re
import smtplib
import ssl
import time
import urllib.parse
from email.message import EmailMessage

from .platform import netguard
from .platform.adapters import Adapter
from .platform.jobs import Permanent

MAX_REPLY = 2_000_000
MARK = "<!-- curbcut -->"  # how the client finds its own comment on a pull request


def send(method, url, headers, body=None, timeout=30):
    """(status, body). A refusal that a retry can't change raises Permanent. Addresses stay out of the
    messages, because a Slack address is itself a secret."""
    if not url.startswith("https://"):
        raise Permanent("only https addresses are called")
    try:
        status, _, raw = netguard.fetch(method, url, headers, timeout, MAX_REPLY, body=body)
    except netguard.Blocked as e:
        raise Permanent(str(e))
    except (OSError, http.client.HTTPException) as e:
        raise ConnectionError(f"no answer from the service ({type(e).__name__})")
    if status in (408, 425, 429) or status >= 500:
        raise ConnectionError(f"HTTP {status}")
    if status >= 300:
        raise Permanent(f"HTTP {status}: {raw[:200].decode('utf-8', 'replace')}")
    return status, raw


class Client(Adapter):
    def __init__(self, send=send):
        self.send, self.count = send, 0

    def call(self, op, **kw):
        self.count += 1
        return getattr(self, "do_" + op)(**kw)

    def status(self):
        return {"name": self.name, "mode": "live", "configured": True, "calls": self.count}


class Slack(Client):
    """An incoming webhook. Slack fixed its channel when it was made, so `to` is ignored."""
    name, env = "Slack", ("SLACK_WEBHOOK_URL",)

    def do_send(self, text, to=None):
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.send("POST", os.environ["SLACK_WEBHOOK_URL"], {"Content-Type": "application/json"}, json.dumps({"text": safe}).encode())
        return {"ok": True}


class Email(Client):
    """SMTP_URL is smtps://user:password@host:465 or smtp://user:password@host:587; the second starts TLS first."""
    name, env = "Email", ("SMTP_URL", "MAIL_FROM")

    def __init__(self, connect=None):
        super().__init__(None)
        self.connect = connect or self._connect

    @staticmethod
    def _connect(u):
        ctx = ssl.create_default_context()
        if u.scheme == "smtps":
            return smtplib.SMTP_SSL(u.hostname, u.port or 465, timeout=30, context=ctx)
        s = smtplib.SMTP(u.hostname, u.port or 587, timeout=30)
        s.starttls(context=ctx)
        return s

    def do_send(self, to, text, subject="Accessibility"):
        if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", to or ""):
            raise Permanent("that isn't one email address")
        u, m = urllib.parse.urlsplit(os.environ["SMTP_URL"]), EmailMessage()
        m["From"], m["To"], m["Subject"] = os.environ["MAIL_FROM"], to, " ".join(subject.split())[:150]
        m.set_content(text)
        try:
            with self.connect(u) as s:
                if u.username:
                    s.login(urllib.parse.unquote(u.username), urllib.parse.unquote(u.password or ""))
                s.send_message(m)
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPRecipientsRefused) as e:
            raise Permanent(type(e).__name__)
        except (OSError, smtplib.SMTPException) as e:
            raise ConnectionError(f"the mail server didn't take it ({type(e).__name__})")
        return {"ok": True}


class GitHubChecks(Client):
    """The gate's verdict on a real pull request: a commit status that can be required before merging,
    and one comment that is updated, never repeated."""
    name, env = "GitHub checks", ("GITHUB_TOKEN", "SITE_REPO")

    def _api(self, method, path, body=None):
        _, raw = self.send(method, f"https://api.github.com/repos/{os.environ['SITE_REPO']}{path}",
                           {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                            "User-Agent": "Curbcut", "Content-Type": "application/json"}, None if body is None else json.dumps(body).encode())
        try:
            return json.loads(raw)
        except ValueError:
            raise ConnectionError("the reply was cut short or is not JSON")

    def do_status(self, number, state, body):
        sha = self._api("GET", f"/pulls/{int(number)}")["head"]["sha"]
        self._api("POST", f"/statuses/{sha}", {"state": state, "context": "curbcut/accessibility",
                                              "description": "No new barriers" if state == "success" else "New barriers found"})
        text, page, mine = f"{MARK}\n{body}", 1, None
        while mine is None and page <= 10:
            got = self._api("GET", f"/issues/{int(number)}/comments?per_page=100&page={page}")
            mine, page = next((c["id"] for c in got if (c.get("body") or "").startswith(MARK)), None), page + 1
            if len(got) < 100:
                break
        self._api("PATCH" if mine else "POST", f"/issues/comments/{mine}" if mine else f"/issues/{int(number)}/comments", {"body": text})
        return {"ok": True, "sha": sha}


class Webhook(Client):
    """Events for the client's own systems, signed so that they can tell ours from anybody else's:
    Curbcut-Signature is t=<unix time>,v1=<HMAC-SHA256 of "time.body" with the shared secret>."""
    name, env = "Webhook", ("CURBCUT_WEBHOOK_URL", "CURBCUT_WEBHOOK_SECRET")

    def do_send(self, id, event, data, at):
        body, now = json.dumps({"id": id, "event": event, "at": at, "data": data}, separators=(",", ":")).encode(), int(time.time())
        self.send("POST", os.environ["CURBCUT_WEBHOOK_URL"], {"Content-Type": "application/json", "User-Agent": "Curbcut", "Curbcut-Id": id,
                                                              "Curbcut-Signature": f"t={now},v1={sign(os.environ['CURBCUT_WEBHOOK_SECRET'], now, body)}"}, body)
        return {"ok": True}


def sign(secret, t, body):
    return hmac.new(secret.encode(), f"{t}.".encode() + body, hashlib.sha256).hexdigest()


def verify(secret, header, body, now, tolerance=300):
    """What the receiver runs. False for a wrong signature, and for a right one that is minutes old."""
    try:
        got = dict(x.split("=", 1) for x in header.split(","))
        t = int(got["t"])
    except (ValueError, KeyError):
        return False
    return abs(now - t) <= tolerance and hmac.compare_digest(sign(secret, t, body).encode(), got.get("v1", "").encode())


def connect(adapters):
    """The real client in place of the stand-in, for each one whose variables are set."""
    for cls in (Slack, Email, GitHubChecks, Webhook):
        if all(os.environ.get(e) for e in cls.env):
            adapters[cls.name] = cls()
    return adapters
