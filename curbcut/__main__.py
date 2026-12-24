import json
import sys

from . import audit, evals, fixes as F, review as Rv


def demo():
    res = audit.run()
    print(f"Audited {len(res['web']['pages'])} pages; score {res['score']}/100; {len(res['causes'])} root causes "
          f"from {len(res['findings'])} raw findings\n")
    for c in res["causes"]:
        print(f"  {c['id']} [{c['impact']:8}] WCAG {c['sc']:6} {c['title']}  ({c['scope']}, {len(c['pages'])} page(s))")
    print("\nBooking journey (who gets stuck where):")
    for j in res["journey"]:
        bad = {p: v["status"] for p, v in j["people"].items() if v["status"] in ("blocked", "hard")}
        print(f"  {j['label']:24} {bad}")
    fixes = F.propose(res["web"], res["findings"], res["causes"])
    print("\nFixes, each proved by auditing a patched copy:")
    for f in fixes:
        d = f"  draft by {f['draft']['source']}" if f["draft"] else ""
        print(f"  {f['id']:24} {'ticket' if f['ticket'] else 'resolves ' + str(len(f['resolves']))}{d}")
        if f["draft"] and f["draft"]["problems"]:
            print(f"      held back: {f['draft']['text']!r}: " + "; ".join(f["draft"]["problems"]))
    b = Rv.Board(F.copy(res["web"]), fixes)
    for f in fixes:
        if f["ticket"]:
            continue
        for who in ("priya", "ines"):
            if Rv.PEOPLE[who]["role"] in f["approvals"]:
                b.approve(f["id"], who)
        b.ship(f["id"], "tom")
    after = audit.run(b.web)
    print(f"\nAfter every approved fix shipped as a pull request: score {after['score']}/100, "
          f"{len(b.gh.prs)} pull requests, still open: {sorted({f['rule'] for f in after['findings']})}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    elif cmd == "eval":
        r = evals.run()
        print(json.dumps(r, indent=1, ensure_ascii=False))
        sys.exit(0 if r["ok"] else 1)
    elif cmd == "site":
        from . import sitebuild
        print("wrote", sitebuild.build())
    elif cmd == "check" and len(argv) > 2:
        from . import rules as R
        css = "\n".join(open(f, encoding="utf-8").read() for f in argv[3:])
        findings, _ = R.check_page("/", open(argv[2], encoding="utf-8").read(), css)
        for f in findings:
            print(f"[{f['impact']:8}] WCAG {f['sc']:6} {f['rule']:16} {f['evidence']}")
        sys.exit(1 if any(f["impact"] in ("critical", "serious") for f in findings) else 0)
    elif cmd == "token" and len(argv) == 3:
        from .platform.auth import new_token
        from .service import USERS
        if argv[2] not in USERS:
            sys.exit("unknown user; one of " + ", ".join(USERS))
        token, entry = new_token(argv[2])
        print(f"token for {argv[2]} (shown once): {token}\nadd to CURBCUT_TOKENS:          {entry}")
    else:
        print("usage: python -m curbcut [demo|eval|site|token user|check page.html [style.css ...]]")
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
