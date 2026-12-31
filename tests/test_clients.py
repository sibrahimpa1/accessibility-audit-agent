"""The live clients against a fake transport, in the shapes the services document."""
import json
import smtplib

import pytest

from curbcut import clients as K, service as S
from curbcut.platform.adapters import Mock
from curbcut.platform.jobs import Permanent
from curbcut.platform.store import Store


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    for k, v in {"GITHUB_TOKEN": "t-secret", "SITE_REPO": "owner/site", "CURBCUT_WEBHOOK_SECRET": "k-secret", "CURBCUT_WEBHOOK_URL": "https://client.example/hook",
                 "SLACK_WEBHOOK_URL": "https://hooks.slack.example/x", "SMTP_URL": "smtps://bot:p%40ss@mail.example", "MAIL_FROM": "a11y@client.example"}.items():
        monkeypatch.setenv(k, v)


def wire(*replies):
    calls, left = [], list(replies)

    def send(method, url, headers, body=None, timeout=0):
        calls.append({"method": method, "url": url, "headers": headers, "body": json.loads(body) if body else None, "raw": body})
        return 200, json.dumps(left.pop(0) if left else {}).encode()
    return send, calls


def test_the_gate_sets_a_status_and_keeps_one_comment():
    send, calls = wire({"head": {"sha": "abc"}}, {}, [{"id": 5, "body": "hi"}])
    K.GitHubChecks(send).call("status", number=12, state="failure", body="### blocked")
    assert [c["method"] for c in calls] == ["GET", "POST", "GET", "POST"] and calls[1]["url"].endswith("/repos/owner/site/statuses/abc")
    assert calls[1]["body"]["state"] == "failure" and calls[3]["url"].endswith("/issues/12/comments") and calls[3]["body"]["body"].endswith("### blocked")
    send, calls = wire({"head": {"sha": "abc"}}, {}, [{"id": 5, "body": "hi"}, {"id": 6, "body": K.MARK + "\nold"}])
    K.GitHubChecks(send).call("status", number=12, state="success", body="### passed")
    assert calls[3]["method"] == "PATCH" and calls[3]["url"].endswith("/issues/comments/6")


def test_what_is_worth_a_retry(monkeypatch):
    for status, error in ((429, ConnectionError), (503, ConnectionError), (401, Permanent), (302, Permanent)):
        monkeypatch.setattr(K.netguard, "fetch", lambda *a, **k: (status, {}, b"no"))
        with pytest.raises(error) as e:
            K.send("POST", "https://hooks.slack.example/T0/secret", {})
        assert "secret" not in str(e.value)
    monkeypatch.undo()
    for url in ("http://x.example/", "https://127.0.0.1/hook", "https://169.254.169.254/latest"):
        with pytest.raises(Permanent):
            K.send("POST", url, {}, b"{}")


def test_webhooks_are_signed_and_go_out_once():
    svc = S.Service(store=Store(), adapters={k: Mock(k) for k in S.ENV})
    send, calls = wire()
    svc.adapters["Webhook"] = K.Webhook(send)
    svc.hook("alert.raised", "A-1", {"path": "/book"})
    svc.hook("alert.raised", "A-1", {"path": "/book"})
    svc.jobs.run_due()
    assert len(calls) == 1 and calls[0]["body"]["data"] == {"path": "/book"} and calls[0]["headers"]["Curbcut-Id"] == "A-1"
    body, sig = calls[0]["raw"], calls[0]["headers"]["Curbcut-Signature"]
    t = int(sig.split(",")[0][2:])
    assert K.verify("k-secret", sig, body, t)
    assert not K.verify("k-secret", sig, body + b" ", t) and not K.verify("other", sig, body, t) and not K.verify("k-secret", sig, body, t + 301)
    assert not K.verify("k-secret", "junk", body, t) and not K.verify("k-secret", f"t={t},v1=é", body, t)


def test_slack_text_cannot_mention_everybody():
    send, calls = wire()
    K.Slack(send).call("send", to="#x", text="<!channel> & co")
    assert calls[0]["body"] == {"text": "&lt;!channel&gt; &amp; co"}


class Smtp:
    def __init__(self, fail=None):
        self.sent, self.fail, self.user = [], fail, None

    def __call__(self, url):
        return self

    __enter__ = lambda self: self

    def __exit__(self, *a):
        return False

    def login(self, user, password):
        self.user = (user, password)

    def send_message(self, m):
        if self.fail:
            raise self.fail
        self.sent.append(m)


def test_email_goes_to_one_address_and_headers_stay_whole():
    box = Smtp()
    K.Email(box).call("send", to="ann@example.com", text="Hello", subject="A\nBcc: x@evil.example")
    assert box.user == ("bot", "p@ss") and box.sent[0]["Subject"] == "A Bcc: x@evil.example" and box.sent[0]["Bcc"] is None
    for bad in ("ruth", "a@b.example, c@d.example", "a@b.example\nBcc: c@d.example", ""):
        with pytest.raises(Permanent):
            K.Email(box).call("send", to=bad, text="Hello")
    with pytest.raises(ConnectionError):
        K.Email(Smtp(smtplib.SMTPServerDisconnected("gone"))).call("send", to="ann@example.com", text="Hello")


def test_escalations_need_an_address(monkeypatch):
    svc = S.Service(store=Store(), adapters={k: Mock(k) for k in S.ENV})
    box = Smtp()
    svc.adapters["Email"] = K.Email(box)
    svc.notify("late", "a", email="ruth")
    assert svc.jobs.run_due()[0]["status"] == "dead"
    monkeypatch.setenv("CURBCUT_MAIL_TO", "priya:p@client.example, ruth: r@client.example")
    svc.notify("late", "b", email="ruth")
    svc.jobs.run_due()
    assert box.sent[0]["To"] == "r@client.example"


def test_connect_replaces_only_what_is_configured(monkeypatch):
    monkeypatch.delenv("SLACK_WEBHOOK_URL")
    svc = S.Service(store=Store(), adapters={k: Mock(k) for k in S.ENV})
    K.connect(svc.adapters)
    modes = {a["name"]: a["mode"] for a in svc.integrations()}
    assert modes["Webhook"] == modes["GitHub checks"] == modes["Email"] == "live" and modes["Slack"] == modes["GitHub"] == "mock"
