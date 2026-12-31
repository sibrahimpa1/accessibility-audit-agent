# Round 2: what was missing

Checked on 31 December 2026 by running the tests, the offline demo and the service, and by comparing every screen of the live demo with the API.

## Closed in this round

| Gap | What it meant |
|---|---|
| Manual tests never expired | A criterion tested once stayed "Supports" after the page under it changed, so the signed statement could be untrue. |
| Nobody could report a barrier | The statement told visitors to get in touch, but nothing took a report, matched it to a known barrier or answered in time. |
| The rules never saw a real browser | Scripts, hover and media queries were out of reach, and results from axe-core had nowhere to go. |
| Manual testing had no guidance | The report said which criteria a person still had to test, not in what order, on which elements or how. |
| Every integration was simulated | No client for Slack, email, the pull request check or the client's own systems. |
| Nothing arrived without opening the app | There was no weekly summary. |
| The audit log could be edited | Editing broke the hash chain, but the database allowed it. |
| No numbered migrations, rate limit, paging or search | Lists were returned whole, and one caller could take the whole API. |

## Still open

- Fixes reach a real repository as a checked pull request only when somebody opens it: the service judges and comments on real pull requests, but opening one needs a map from pages to source files that each site has to supply.
- The CMS and Jira are simulated.
- Browser results are imported. The service doesn't run a browser itself.
- The API does not serve the page; the live demo runs on its own copy of the rules.
- One site per service, one worker process and no single sign-on.
