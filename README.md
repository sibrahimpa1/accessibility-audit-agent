# Curbcut

Curbcut audits a website against WCAG 2.2 AA and shows who can't finish the journey the site is for, step by step. It proves each fix by auditing the patched site, plans the release that lets the most people through, stops pull requests that make things worse, answers the visitors who report a barrier, and keeps the accessibility statement true.

**Live demo: https://sibrahimpa1.github.io/accessibility-audit-agent/**

![The booking journey by group of people, and the next release](docs/screenshots/journey.png)

The demo audits a made-up ferry company. Everything in it is live: approve, ship or edit a pull request and the site is audited again in the page. The menu at the top right switches between the accessibility lead, brand, front-end lead and client.

## What it does

- **Journey.** Six groups of people, four booking steps, and where each group is stopped.
- **Release plan.** Set the hours you have and get the fixes that let the most groups through, in order, with the hour each group gets through and what the next one costs.
- **Pages.** The audited page itself through four lenses: barriers, what a screen reader says, the path of the Tab key, and low vision. The lead can set the order Tab should follow.
- **Your page.** Paste any page's HTML and CSS, or choose the files, and see it through the same lenses, group by group. Every fix offered is proved by auditing the page with it, and you can download a copy with all of them applied. What code can't know, such as what a photo shows, is left for a person. Nothing is uploaded, and nothing on the page runs or loads.
- **Fixes.** One fix per root cause, with the change, colour options that pass, and approvals. Words such as alt text start as drafts; code checks them against the facts and refuses drafts that fail.
- **Visitors.** People report a barrier in their own words. The report is matched to a barrier the audit knows, or left for a person when none is clear, and that barrier's deadline moves up. An answer that promises the wrong date, says something is fixed when the audit still finds it, or claims the site is fully accessible can't be sent. When the barrier is gone, it is time to tell them.
- **Pull request gate.** Main and the pull request are both audited. Old barriers don't count, even when their markup was edited; new or worse ones block by policy, and so does a broken focus order. A change is only offered when an audit proves it.
- **Exceptions.** Ground (European Accessibility Act), alternative and end date, checked by rule and decided by the client. An exception never counts as conformance.
- **Report.** All 55 WCAG 2.2 A and AA criteria with their EN 301 549 clauses, as CSV or HTML, and the statement. An automated pass is never reported as conformance: that takes a recorded manual test.
- **Tests that expire.** A manual test remembers the elements it was about. When they change, the test is out of date, the criterion stops counting as supported, and the queue shows what to test first, where and how.
- **Browser results.** Import axe-core JSON from a real browser. Findings both sides share are counted once, what only the browser saw joins the report, and what it wasn't sure of goes to the test queue.
- **Monday message.** Score, new barriers, what is due or overdue and which tests expired, by Slack and email.

| | |
|---|---|
| ![Barriers marked on the booking page](docs/screenshots/pages.png) | ![A contrast fix with its colour options](docs/screenshots/fixes.png) |
| ![A visitor report matched to a barrier, with its answer](docs/screenshots/visitors.png) | ![A manual test that is out of date](docs/screenshots/tests.png) |
| ![A pull request blocked by the gate](docs/screenshots/gate.png) | ![Conformance by criterion](docs/screenshots/report.png) |

![A pasted page with its proved fixes](docs/screenshots/your-page.png)

## Run it

Python 3.9+, standard library only for the engine. No API key is needed: the drafts in the demo are sample text, not model output (`curbcut/sample_drafts.json`). With `CURBCUT_LIVE=1` and `ANTHROPIC_API_KEY`, `curbcut/live.py` asks Claude for them instead.

```bash
python -m curbcut check page.html site.css   # audit a saved page
python -m curbcut gate dist-main dist-pr     # compare two built copies of a site; exit code 1 blocks
python -m curbcut browser dist-main axe.json # what axe-core found in a browser and the rules did not
python -m curbcut focus dist-main /book      # record a page's focus order for the gate's --config file
python -m curbcut eval                       # planted faults, control pages, drafts, guardrails, gate, visitors
python -m curbcut site                       # rebuild the demo
pip install -r requirements.txt && python -m pytest -q   # some tests need Node.js
```

## The service

FastAPI over SQLite. It audits a page when the CMS publishes it and the whole site every week, raises an alert when a step gets worse for a group, opens one pull request per approved fix and audits again to see that it held, tracks deadlines, and marks the signed statement for review when the site no longer matches it.

```bash
python -m curbcut token priya                 # a token for Priya and its entry for CURBCUT_TOKENS in .env
docker compose up --build                     # http://localhost:8010, data in a volume
curl -H "Authorization: Bearer $TOKEN" localhost:8010/api/plan?hours=12
```

- **Sign-in.** Only token hashes are stored, and the service doesn't start without any (`CURBCUT_TRIAL=1` believes an `X-User` header instead, for a trial on your own machine).
- **CMS webhook.** Send `X-Timestamp` and `X-Signature: sha256=` + HMAC-SHA256 of `timestamp.body`. Signatures count for five minutes, and a repeated delivery changes nothing.
- **Crashes and retries.** A change is saved completely or not at all. A job whose worker died runs again when its lease ends, and the branch name keeps a retry from opening a second pull request.
- **Audit log.** Every action and refusal, in a hash chain. The database refuses to change or delete an entry.
- **Integrations.** Slack, email over SMTP, pull request checks on GitHub and signed webhooks to your own systems each go live when their variables in `.env` are set, and are simulated until then. Outgoing calls can't reach private addresses.
- **Limits per caller.** Requests, wrong tokens and visitor reports are rate limited. Lists take `limit`, `offset` and `q`, with the total in `X-Total-Count`.
- **Upgrades.** Numbered migrations run on start.

| Endpoint | Who |
|---|---|
| `GET /api/fixes`, `/api/runs`, `/api/journey`, `/api/alerts`, `/api/shipped`, `/api/deadlines`, `/api/statement` | everyone |
| `POST /api/fixes/{id}/approve`, `/api/fixes/{id}/colour` | accessibility lead, brand owner (each fix names its approvals) |
| `POST /api/fixes/{id}/reject`, `/reopen` | accessibility lead, brand owner, front-end lead |
| `POST /api/fixes/{id}/ship` | front-end lead |
| `POST /api/tickets/{id}/assign`, `/api/statement/ready` | accessibility lead |
| `POST /api/statement/sign` | client |
| `GET /api/plan`, `/api/pulls`, `/api/focus`, `/api/exceptions`, `/api/report.{json,csv,html}` | everyone |
| `POST /api/check` | everyone; audits one page and returns it with every proved fix, and stores nothing |
| `POST /api/pulls` | front-end lead, accessibility lead, brand owner |
| `POST /api/pulls/{n}/merge` | front-end lead, only when the gate passes |
| `PUT /api/focus`, `/api/gate/policy`, `/api/criteria/{sc}`, `POST /api/exceptions` | accessibility lead |
| `POST /api/exceptions/{id}/accept`, `/decline` | client |
| `POST /api/feedback` | visitors of the site, without a token, from `SITE_ORIGIN` |
| `GET /api/feedback`, `/api/feedback/{id}` | accessibility lead, brand owner, front-end lead, client, admin; contact details only for those who answer |
| `POST /api/feedback/{id}/match` | accessibility lead |
| `POST /api/feedback/{id}/reply`, `/close` | accessibility lead, client |
| `GET /api/tests`, `/api/browser`, `/api/digest` | everyone |
| `POST /api/browser` | accessibility lead, front-end lead |
| `POST /api/audits` | accessibility lead, front-end lead, admin |
| `POST /api/webhooks/cms` | the CMS (signed with `CMS_WEBHOOK_SECRET`) |
| `POST /api/errors/{job}/retry`, `/drop`, `PUT /api/settings/{key}` | admin |
| `GET /api/jobs`, `/api/errors`, `/api/audit` | accessibility lead, front-end lead, admin |
| `GET /api/logs` | admin |
| `GET /healthz`, `/readyz` | no token |

## How it is built

| Part | File |
|---|---|
| HTML, CSS and contrast | `curbcut/dom.py` |
| Rules, root causes, journey | `curbcut/rules.py`, `curbcut/audit.py` |
| Fixes, drafts and their proof | `curbcut/fixes.py`, `curbcut/live.py` |
| Release plan | `curbcut/plan.py` |
| Gate and focus order | `curbcut/gate.py`, `curbcut/focus.py` |
| One page from outside | `curbcut/check.py` |
| Exceptions, report, statement | `curbcut/exceptions.py`, `curbcut/report.py` |
| Tests that expire, visitors, browser results, weekly message | `curbcut/evidence.py`, `curbcut/visitors.py`, `curbcut/browser.py`, `curbcut/digest.py` |
| Live clients, storage, jobs, audit log | `curbcut/clients.py`, `curbcut/platform/` |
| Approvals, service, API | `curbcut/review.py`, `curbcut/service.py`, `curbcut/api.py` |
| The same engine in the browser | `web/core.js`, `web/upkeep.js` |
| The demo's state and screens | `web/board.js`, `web/app.js` |

- **Code decides, a model only drafts.** Whether text reaches 4.5:1 has a right answer. A wrong fact in alt text misleads the people it is for, so code checks every draft.
- **Two engines, one answer.** The demo runs a JavaScript port. `tests/test_parity.py` runs both on every page, fix, pull request and a range of plans, and compares the results.
- **The plan is a search, not a ranking.** Every combination of goals for the six groups is priced and the best one that fits is taken; leftover hours go to the fixes that raise the score most.
- **The audited page is untrusted.** The demo shows it in a sandboxed frame, and the page's content security policy lists the hash of each script that may run.

## Limits

- The rules read HTML and CSS without a browser: no scripts, no media queries, no `:hover`, no text over images. A page built by JavaScript has to be saved as rendered HTML first. Rules inside a media query are skipped, so a page is judged by its base styles. Text over an image is not judged for contrast. Import axe-core results to cover those; the service doesn't run a browser itself.
- A page to check can have up to 400,000 characters and 5,000 elements. On a heavy page the fixed copy stops after a set number of audits, so some provable fixes may be missing from it.
- A fixed copy clears what the rules can see, not everything in WCAG. Read the changes before you publish it.
- Automated checks cover part of WCAG. The report says which criteria a person still has to test.
- Jira, the CMS and opening a pull request with a fix are simulated: a fix needs a map from pages to source files, which each site has to supply.
- Visitor reports are matched by words and rules in English. A report that fits nothing clearly goes to a person.
- Exceptions are checked against rules, not judged. The legal assessment stays with the organisation.
- One process runs the API and the worker.

## License

MIT, see [LICENSE](LICENSE). The typeface is Plus Jakarta Sans, under the [SIL Open Font License](web/fonts/OFL.txt); the icons are from [Lucide](web/icons-LICENSE.txt) (ISC). The company, its people and its website are made up.
