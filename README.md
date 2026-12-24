# Curbcut: accessibility audit and monitoring that shows who gets stuck, proves its fixes and keeps the statement true

Curbcut audits a website against WCAG 2.2 AA and answers the question a business actually has: can everyone finish the thing the site is for? It walks the booking journey as six groups of people (screen reader users, keyboard users, low vision, limited dexterity, Deaf or hard of hearing, cognitive) and shows where each one is blocked. Findings are traced to root causes, so a fault in the shared header is one item, not one per page. Every fix is applied to a copy of the site and audited again before anyone sees it, so "resolves" is measured, not promised. Claude drafts the words (alt text, link text, button names); code checks each draft against the facts on file. The accessibility lead approves every fix, the brand owner also approves anything that changes the look and may pick a brand colour that still passes, and the front-end lead ships each fix once as a pull request. The client signs the accessibility statement the European Accessibility Act asks for.

**Live demo: https://sibrahimpa1.github.io/accessibility-audit-agent/**

The demo audits a made-up ferry operator, Saltmarsh Ferries, whose site has the faults real sites have: a logo link with no name, placeholder-only form fields, an icon button with no name, a date picker built from a div that the keyboard can't reach, focus outlines removed in the navigation, grey text that fails contrast, "Read more" links, a hero image whose alt text is a file name, a video with no captions, a checkout page that blocks zoom, a help page with no language or title, and more. Switch between Priya (accessibility lead), Ines (brand), Tom (front-end lead) and Ruth (the client) at the top right. You can:
- see which groups can't get through which booking step, and open any square on the page itself;
- look at each page through five lenses: barriers, what a screen reader says (it can read it aloud), where the Tab key goes, low vision, and the page after every fix;
- review the fix queue: before and after, Claude's draft and its checks, the colour options with live contrast, approvals and the pull request;
- approve, reject with a reason, pick a colour, assign tickets and ship, and watch the score, the journey and the conformance table move;
- mark the accessibility statement ready and sign it as the client;
- open **Monitoring** for the month after the audit: every audit with the journey, a CMS publish that blocked keyboard users caught within a minute, deadlines and the statement signed again; and **Admin** for jobs, roles, integrations, the audit log and structured logs.

![The booking journey: who is blocked at which step](docs/screenshots/journey.png)

## What it does

- **Rules in code.** Rules with axe-style ids, each mapped to a WCAG 2.2 success criterion, level and impact: image alt, link and button names, form labels, contrast (computed from the stylesheet, with inherited colours and backgrounds), focus visibility, keyboard reachability, target size, heading order, link purpose, page language and title, zoom, table headers, captions and content hidden from screen readers. Every finding carries its evidence and the exact element.
- **Root causes.** Findings are grouped by rule and source signature (a CSS selector, a template element), so the same fault on every page is one cause with a scope: sitewide, several pages or one page. The score charges each cause once by impact, plus a little for every extra page.
- **Who gets stuck.** For each booking step and each group of people: blocked, hard, friction or gets through, from the worst finding that affects them.
- **What assistive technology meets.** The screen reader transcript in reading order and every Tab stop, with the finding behind each odd line or invisible stop, and the controls Tab never reaches.
- **Fixes proved by re-audit.** Each fix is applied alone to a copy of the site, which is audited again. It lists what it resolves and must introduce nothing. Contrast fixes compute the nearest colour that passes on every background the selector sits on, and offer brand palette colours that pass too. Captions become a ticket, because they need a person.
- **Checked drafts.** Claude's alt text must say what the image shows without "image of", use only facts in the image notes, and leave decorative images empty; link text must name where it goes. A draft that fails is held back with its reasons and a plain fallback built from the facts is used.
- **Two keys, ship once.** The accessibility lead approves every fix; colour, focus ring and size changes also need the brand owner, and a new colour sends the fix back to the lead. Only the front-end lead ships, one pull request per fix with the branch name as its key, so a retry opens nothing new. A fix whose source changed since the audit is refused until the site is audited again.
- **Release plan.** Given the hours there are, which fixes let the most groups of people through the booking journey, in which order, and what the next group would cost.
- **Pull request gate.** Main and the pull request are both audited and the difference is traced to the component behind it. Old barriers are carried, even when their markup was edited; new or worse ones block by policy. It offers a change when a re-audit proves it.
- **Focus order.** The lead records the order Tab should visit on a page; audits and the gate compare with it and name only the stops that moved.
- **Exceptions.** A register with ground (European Accessibility Act), alternative and end date, checked by rule, proposed by the lead and decided by the client. An exception never counts as conformance, and when it ends the barrier is overdue.
- **Report.** All 55 WCAG 2.2 A and AA criteria with their EN 301 549 clauses, as CSV or HTML, and the accessibility statement. An automated pass is never reported as conformance: that takes a recorded manual test.

## Run it

```bash
python -m curbcut demo                       # audit, root causes, journey, fixes and a shipped run on the demo site
python -m curbcut eval                       # planted faults found, control pages clean, contrast, draft and guardrail cases
python -m curbcut check page.html site.css   # audit one saved page with its stylesheet
python -m curbcut gate dist-main dist-pr     # the gate on two built copies of your site; exit code 1 blocks
python -m curbcut focus dist-main /book      # record a page's focus order for the gate's --config file
python -m curbcut site                       # rebuild the live demo
pip install -r requirements.txt && python -m pytest -q
docker compose up --build                    # the service and its API
```

Python 3.9+ with the standard library. The tests also use Node.js, to check that the contrast maths in the page matches Python's. No API key is needed: Claude's drafts are recorded in `curbcut/recorded.json`. With `CURBCUT_LIVE=1` and `ANTHROPIC_API_KEY`, `curbcut/live.py` asks Claude for each draft from the image and its notes, and the same checks apply. Shipping to a real repository uses a GitHub token and `SITE_REPO` (see `.env.example`); the demo records pull requests in a mock.

The rules read the HTML and the stylesheet without a browser, so they see the styles the CSS sets, not what scripts change at runtime. For a production audit the same root causes, fixes and review flow would run on findings from a real browser (Playwright with axe-core), plus the manual checks the report lists.

## The service

The audit is one moment; a site changes every week. The service keeps watching (`curbcut/service.py`, FastAPI in `curbcut/api.py`, SQLite through `curbcut/platform`):

- **Audit on publish.** The CMS webhook queues an audit of the published page within a minute; the whole site is audited every Monday. Findings are compared with the last audit by fingerprint (rule, page, element). If a step of the booking journey gets worse for a group of people, an alert names the step, the people and the edit that caused it, and closes itself when a later audit shows everyone through again.
- **Ship, then verify.** Each approved fix goes out as one pull request through its own job; the branch name is the idempotency key, so a GitHub timeout retries without opening a second pull request. A fix whose source changed since the audit goes to the error queue instead. An hour later a re-audit checks that every finding the fix was meant to clear is gone; a fix that stops holding later is flagged.
- **Deadlines.** Every open root cause gets a deadline by impact (critical 14 days, serious 30, moderate 60). A daily job marks what is overdue and emails the client, naming who it is assigned to.
- **A statement that stays true.** The signed accessibility statement is stored with the conformance it describes. If an audit finds the site worse or better, it is marked for review; if the site goes back to what was signed, it returns to signed. A new version needs the lead and the client again.
- **Roles and audit.** Accessibility lead, brand owner, front-end lead, client and admin. Every action and every refusal is written to a hash-chained audit log. Jobs, errors (retry or drop), settings and structured JSON logs are in the admin view and the API.
- **Adapters.** The CMS webhook, the page fetcher, GitHub, Jira, Slack, email and Claude sit behind one small interface. This repo ships the mocks (for the demo, tests and failure drills); a live client is one `call(op, ...)` method per integration.

The demo month (`demo_run`): the baseline on Fri 4 Dec, approvals (the client is refused, and only the front-end lead ships), every fix shipped at 14:00 and verified at 15:00, the statement signed at 16:00. On Wed 9 Dec a marketer publishes a "winter code" box built from a div; the page is audited at once, keyboard, screen reader and limited dexterity users are blocked at "Choose route and date", and the statement goes back for review; the front-end lead swaps it for a button by 11:50 and both return to normal. The captions ticket is due on 18 Dec, escalated on the 19th and closed on Mon 21 Dec, when the statement is signed again with no automated criterion open.

```bash
python -m curbcut token priya                 # a token for Priya and its entry for CURBCUT_TOKENS in .env
docker compose up --build                     # the API on http://localhost:8010, data in a volume
curl -H "Authorization: Bearer $TOKEN" localhost:8010/api/deadlines
```

- **Sign-in.** Each person has a token; the service stores only its hash and doesn't start without any (`CURBCUT_TRIAL=1` accepts an `X-User` header instead, for a trial on your own machine).
- **CMS webhook.** Send `X-Timestamp` and `X-Signature: sha256=` + HMAC-SHA256 of `timestamp.body`. Signatures count for five minutes, and a repeated delivery changes nothing.
- **Restarts and crashes.** Approvals, the audited site and pull requests live in the database. A change is saved completely or not at all, and a job whose worker died runs again when its lease ends. One process runs the API and the worker.

| Endpoint | Who |
|---|---|
| `GET /api/fixes`, `/api/runs`, `/api/journey`, `/api/alerts`, `/api/shipped`, `/api/deadlines`, `/api/statement` | everyone |
| `POST /api/fixes/{id}/approve`, `/api/fixes/{id}/colour` | accessibility lead, brand owner (each fix names its approvals) |
| `POST /api/fixes/{id}/reject`, `/reopen` | accessibility lead, brand owner, front-end lead |
| `POST /api/fixes/{id}/ship` | front-end lead |
| `POST /api/tickets/{id}/assign`, `/api/statement/ready` | accessibility lead |
| `POST /api/statement/sign` | client |
| `GET /api/plan`, `/api/pulls`, `/api/focus`, `/api/exceptions`, `/api/report.{json,csv,html}` | everyone |
| `POST /api/pulls` | front-end lead, accessibility lead, brand owner |
| `POST /api/pulls/{n}/merge` | front-end lead, only when the gate passes |
| `PUT /api/focus`, `/api/gate/policy`, `/api/criteria/{sc}`, `POST /api/exceptions` | accessibility lead |
| `POST /api/exceptions/{id}/accept`, `/decline` | client |
| `POST /api/audits` | accessibility lead, front-end lead, admin |
| `POST /api/webhooks/cms` | the CMS (signed with `CMS_WEBHOOK_SECRET`) |
| `POST /api/errors/{job}/retry`, `/drop`, `PUT /api/settings/{key}` | admin |
| `GET /api/jobs`, `/api/errors`, `/api/audit` | accessibility lead, front-end lead, admin |
| `GET /api/logs` | admin |
| `GET /healthz`, `/readyz` | no token |

## How it works

| Part | File | What it decides |
|---|---|---|
| Page model | `curbcut/dom.py` | Parsed HTML, CSS selectors, computed colour and background, contrast and the nearest passing colour |
| Rules | `curbcut/rules.py` | Every finding, its WCAG criterion, impact and who it affects |
| Audit | `curbcut/audit.py` | Root causes, the score, the screen reader transcript, Tab stops, the journey and conformance |
| Fixes | `curbcut/fixes.py` | Fixes and tickets, colour options, draft checks and the re-audit proof |
| Review | `curbcut/review.py` | Approvals by role, colour choice, reject, assign, ship once as a pull request, statement sign-off |
| Release plan | `curbcut/plan.py` | The best set of fixes for the hours, and their order |
| Gate | `curbcut/gate.py`, `curbcut/focus.py` | What a pull request makes worse, and the focus order |
| Exceptions | `curbcut/exceptions.py` | What each ground needs, and when an exception ends |
| Browser engine | `web/core.js` | The same audit, gate, plan and report rules in JavaScript; `tests/test_parity.py` compares them |
| Report | `curbcut/report.py` | The accessibility statement and tickets |
| Service | `curbcut/service.py` | Audits on publish and weekly, pull request jobs, verification, alerts, deadlines, the statement, roles and audit |
| API | `curbcut/api.py` | The REST API over the service, and the CMS webhook |
| Demo site | `curbcut/site.py` | Saltmarsh Ferries, with planted faults and clean control pages |
| Evals | `curbcut/evals.py` | Planted faults found, no false positives on controls, contrast, draft and guardrail cases |
| Contrast | `web/contrast.js` | The page's live contrast; `tests/test_parity.py` requires the same result as Python |

## Design choices

- **Start from people, not the checklist.** "Screen reader users can't choose a date" is what gets a fix funded. The first screen is the journey; the WCAG numbers are one click away.
- **Show the page, not a table.** The lens renders the audited page itself and marks each element, so a developer sees exactly what to change and a client sees why it matters.
- **Code decides, Claude drafts.** Whether text passes 4.5:1 has a right answer, so code decides. Claude writes the alt text and link names, and code checks them, because a wrong fact in alt text misleads the people it is meant to help.
- **Root causes over rows.** One template fault is one fix and one pull request.
- **Prove, then ship.** A fix is shown with what the re-audit says it clears. Anything that changes the look needs the brand owner too, so accessibility fixes don't get reverted for looking off-brand.

## Screenshots

| | |
|---|---|
| ![The page lens: barriers marked on the booking page](docs/screenshots/lens.png) | ![The fix queue: a contrast fix with brand colour options](docs/screenshots/queue.png) |
| ![Root causes grouped by WCAG principle](docs/screenshots/barriers.png) | ![The report: conformance before and now, and the statement](docs/screenshots/report.png) |

## License

MIT, see [LICENSE](LICENSE). The company, its people and its website are made up.
