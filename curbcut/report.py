"""The client-facing output, written by code from the audit: a WCAG 2.2 conformance table, a draft
accessibility statement (the European Accessibility Act asks service providers to publish one) and
one remediation ticket per open root cause. Nothing here is written by the model."""
from . import rules as R, site as S


def statement(conformance, causes, fixed=()):
    open_causes = [c for c in causes if c["id"] not in set(fixed)]
    failing = [c for c in conformance if c["status"] != "Supports"]
    status = "fully conformant" if not failing else "partially conformant"
    lines = [f"{S.BRAND} wants everyone to be able to plan and book a crossing on {S.DOMAIN}.",
             f"Status: this website is {status} with WCAG 2.2 level AA. "
             + ("" if not failing else f"{len(failing)} of the {len(conformance)} criteria tested automatically are not yet met."),
             "What isn't accessible yet:"]
    for c in open_causes:
        where = "every page" if c["scope"] == "sitewide" else ", ".join(c["pages"][:3]) + (" …" if len(c["pages"]) > 3 else "")
        what = c["title"] + (f" in {c['sig'].split(' ')[0]}" if c["rule"] == "color-contrast" else "")
        lines.append(f"- {what} ({where}). WCAG {c['sc']}.")
    lines += ["Some criteria can only be checked by a person (" + ", ".join(list(R.MANUAL)[:5]) + " and others); "
              "they were not part of this automated audit.",
              "Tell us if something stops you: call the harbour office or use the contact form, and we will help you book.",
              "This statement was prepared from an audit on 4 December 2026 and will be reviewed after the fixes ship."]
    return lines


def tickets(causes, fixes, fixed=()):
    by_cause = {c: f for f in fixes for c in f["causes"]}
    out = []
    for c in causes:
        if c["id"] in set(fixed):
            continue
        fx = by_cause.get(c["id"])
        out.append({"key": f"A11Y-{c['id'][1:]}", "summary": f"{c['title']} — WCAG {c['sc']} ({c['level']})",
                    "priority": {"critical": "Highest", "serious": "High", "moderate": "Medium", "minor": "Low"}[c["impact"]],
                    "labels": ["accessibility", "wcag-" + c["sc"], c["scope"]],
                    "description": c["why"], "pages": c["pages"], "evidence": c["evidence"][:3],
                    "fix": fx["id"] if fx else None,
                    "acceptance": f"The re-audit finds no {c['rule']} on " + ("any page" if c["scope"] == "sitewide" else ", ".join(c["pages"]))})
    return out
