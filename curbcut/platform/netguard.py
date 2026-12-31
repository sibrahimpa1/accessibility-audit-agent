"""HTTP for URLs we do not control. A crawler follows links and redirects written by other people,
so every request, including each redirect hop and each image, goes through fetch(): http and https
only, public addresses only, and the connection is opened to the address that was checked, so a DNS
answer that changes in between cannot redirect it. Redirects are returned, never followed."""
import http.client
import ipaddress
import socket
import ssl
import time
import urllib.parse


class Blocked(ValueError):
    """The URL points somewhere a crawler has no business going."""


def is_public(ip):
    a = ipaddress.ip_address(ip)
    if a.version == 6:
        inner = a.ipv4_mapped or a.sixtofour
        if inner is None and a in ipaddress.ip_network("64:ff9b::/96"):
            inner = ipaddress.ip_address(int(a) & 0xFFFFFFFF)
        if inner is not None:
            return is_public(str(inner))
    return a.is_global and not a.is_multicast


def resolve(host, port, allow_private=False):
    """The addresses of a host. One private address among them blocks the host."""
    ips = list(dict.fromkeys(i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    if not allow_private and not all(is_public(ip.split("%")[0]) for ip in ips):
        raise Blocked(f"{host} resolves to a private address")
    return ips


def fetch(method, url, headers=None, timeout=15, max_bytes=3_000_000, allow_private=False, body=None):
    """(status, headers, body bytes). Raises Blocked, or OSError and HTTPException on a network fault."""
    u = urllib.parse.urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Blocked("only http and https URLs are fetched")
    if u.username or u.password:
        raise Blocked("URLs with a user name or password are not fetched")
    try:
        port = u.port or (443 if u.scheme == "https" else 80)
    except ValueError:
        raise Blocked("invalid port")
    deadline = time.monotonic() + timeout
    ip = resolve(u.hostname, port, allow_private)[0]
    sock = socket.create_connection((ip, port), timeout=timeout)
    try:
        if u.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
        conn = http.client.HTTPConnection(u.hostname, port, timeout=timeout)
        conn.sock = sock
        target = urllib.parse.quote(u.path or "/", safe="/%:@!$&'()*+,;=~-._") + ("?" + urllib.parse.quote(u.query, safe="/%:@!$&'()*+,;=~-._?[]") if u.query else "")
        conn.request(method, target, body, headers or {})
        r = conn.getresponse()
        got = b""
        while method != "HEAD" and len(got) < max_bytes:
            if time.monotonic() > deadline:
                raise TimeoutError("the page took too long to load")
            chunk = r.read(min(65536, max_bytes - len(got)))
            if not chunk:
                break
            got += chunk
        return r.status, {k.lower(): v for k, v in r.getheaders()}, got
    finally:
        sock.close()
