import argparse
import json
import sys
from datetime import date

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


def gate(args):
    """The pull request gate on two built copies of a site. Exit code 0 passes, 1 blocks, 2 is a usage error."""
    from . import focus, gate as G
    ap = argparse.ArgumentParser(prog="curbcut gate", description="Compare two built copies of a site and block what makes it less accessible.")
    ap.add_argument("base", help="folder with main as built")
    ap.add_argument("head", help="folder with the pull request as built")
    ap.add_argument("--config", help="JSON with policy, focus (expected orders by page) and exceptions (rule, sig, until)")
    ap.add_argument("--block", choices=G.LEVELS, help="block from this impact up (default: serious)")
    ap.add_argument("--json", action="store_true", help="the full result instead of a comment in Markdown")
    a = ap.parse_args(args)
    try:
        cfg = json.loads(open(a.config, encoding="utf-8").read()) if a.config else {}
        policy = G.check_policy(dict(G.POLICY, **cfg.get("policy", {}), **({"block_at": a.block} if a.block else {})))
        orders = {p: focus.check_contract(e) for p, e in cfg.get("focus", {}).items()}
        today = date.today().isoformat()
        covered = [(e["rule"], e["sig"]) for e in cfg.get("exceptions", []) if date.fromisoformat(e["until"]).isoformat() >= today]
        r = G.compare(G.load_dir(a.base), G.load_dir(a.head), policy, orders, covered)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        sys.stderr.write(f"curbcut gate: {e}\n")
        sys.exit(2)
    print(json.dumps(r, indent=1, ensure_ascii=False) if a.json else G.markdown(r))
    sys.exit(0 if r["verdict"] == "pass" else 1)


def browser(args):
    """What axe-core found in a real browser and the rules didn't, for a built copy of the site. Exit code 1 when something serious is new."""
    from . import browser as Br, gate as G
    try:
        web = G.load_dir(args[0])
        with open(args[1], encoding="utf-8") as f:
            runs = Br.read(json.load(f), web["pages"])
    except (OSError, ValueError) as e:
        sys.stderr.write(f"curbcut browser: {e}\n")
        sys.exit(2)
    found = Br.causes(runs, audit.run_site(web)[0], len(web["pages"]))
    for c in found:
        print(f"[{c['impact']:8}] WCAG {c['sc']:6} {c['title']}  ({', '.join(c['pages'])})")
    for u in Br.unsure(runs):
        print(f"[by hand ] WCAG {u['sc']:6} {u['path']}")
    sys.exit(1 if any(c["impact"] in ("critical", "serious") for c in found) else 0)


def record_focus(folder, path):
    """The Tab order of one page as it is now, in the form the gate's config takes."""
    from . import dom, focus, gate as G
    web = G.load_dir(folder)
    if path not in web["pages"]:
        sys.exit("no such page; one of " + ", ".join(sorted(web["pages"])))
    print(json.dumps({"focus": {path: focus.record(dom.parse(web["pages"][path]), web["css"])}}, indent=1, ensure_ascii=False))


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
    elif cmd == "gate":
        gate(argv[2:])
    elif cmd == "browser" and len(argv) == 4:
        browser(argv[2:])
    elif cmd == "focus" and len(argv) == 4:
        record_focus(argv[2], argv[3])
    elif cmd == "token" and len(argv) == 3:
        from .platform.auth import new_token
        from .service import USERS
        if argv[2] not in USERS:
            sys.exit("unknown user; one of " + ", ".join(USERS))
        token, entry = new_token(argv[2])
        print(f"token for {argv[2]} (shown once): {token}\nadd to CURBCUT_TOKENS:          {entry}")
    else:
        print("usage: python -m curbcut [demo|eval|site|gate base head|browser folder axe.json|focus folder /page|token user|check page.html [style.css ...]]")
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
