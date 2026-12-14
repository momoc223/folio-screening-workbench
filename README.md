# Folio Screening Workbench

![A vessel search finds two provider records with one IMO. An analyst opens one case and submits it for review.](docs/media/folio-demo.gif)

[Watch the 12-second video](docs/media/folio-demo.mp4) · [One-page project summary](docs/portfolio.pdf) · [Analyst guide](docs/analyst-guide.md) · [Deployment](docs/deployment.md) · [Evaluation](docs/evaluation.md)

Folio helps an analyst answer three questions. Which records might identify this customer? What evidence supports or contradicts the match? Who reviewed it, and what did they decide?

Screen a name, spreadsheet or trade transaction. Compare each provider's evidence, route a decision to a second reviewer and retrieve the original evidence after a list refresh. The local demo starts with twelve fictional records.

## What this is / What it is not

Folio is an independent portfolio and demonstration project. It is not a certified production screening system. It has no affiliation with OpenSanctions, LSEG, Dow Jones or LexisNexis. The three commercial adapters simulate screening with fictional records. The [MIT licence](LICENSE) covers the code. The bundled [DejaVu font](src/screener/review/fonts/LICENSE-DejaVu.txt) has separate terms.

OpenSanctions bulk data is free for non-commercial use. Commercial use requires an OpenSanctions licence. The release includes fictional fixtures and evaluation examples. Review the [data licensing terms](https://www.opensanctions.org/docs/commercial/exemption/) before importing data.

## Run locally

Install Python 3.11 or 3.12 with pip, venv and SQLite FTS5. Extract the repository, open a terminal in the folder containing `demo.py` and run the Windows command below. On macOS or Linux use `python3 demo.py`.

```powershell
py -3 demo.py
```

The launcher creates a virtual environment and downloads dependencies on first use. Save the generated **admin** password from the terminal, then sign in at [127.0.0.1:8000](http://127.0.0.1:8000). Create separate analyst and reviewer accounts under **Admin → Users and case approval**. Press Ctrl+C to stop. Subsequent launches reuse the local store.

**Try the walkthrough.** Select **Screen a name → Vessel**, enter `Northglass Dawn` and select the demo and Dow Jones providers. The name belongs to a former vessel name. The shared IMO links two sources to one case. Open either alert and choose **Open case**. For an Arabic-script example, search for `محمد ولد النوري` as an individual.

[Search](docs/media/final-search.png) · [Results](docs/media/final-results.png) · [Linked case](docs/media/final-case.png) · [Review queue](docs/media/final-queue.png) · [Admin](docs/media/final-admin.png)

## How it works

```mermaid
flowchart TD
  B["Analyst or API client"] --> P["Caddy HTTPS in Compose"]
  P --> W["FastAPI and Jinja"]
  D["Local demo on loopback"] --> W
  I["Optional OIDC provider"] --> W
  W --> S["Screening service"]
  R["Refresh or import"] --> L["SQLite FTS5 index"]
  R --> M["Monitoring and batch worker"]
  M --> S
  S --> A["Selected provider adapters"]
  A --> L
  A --> Y["OpenSanctions or self-hosted yente"]
  A --> F["Three commercial simulations"]
  A --> E["Local scoring and policy"]
  E --> H["Search evidence and source alerts"]
  H --> C["Case decisions and reports"]
  C --> DB["PostgreSQL or local SQLite"]
  H --> DB
  W --> DB
```

The provider selects candidate records. One matching engine evaluates aliases, spelling, transliteration and secondary identifiers. The score measures similarity on a 100-point scale. Policy sets the referral threshold. An analyst decides identity. Each saved search records the provider outcomes, data version, rule explanation and policy.

The server renders forms and tables to keep the local setup small. SQLite FTS5 serves the replaceable index in both editions. PostgreSQL holds shared workflow data in Compose. One worker and serialized workflow writes simplify retries and evidence consistency. Throughput at larger deployments needs separate validation.

## Verification

After running the demo, stop it and use PowerShell in the same folder. Comparing releases requires Git and the included history.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation\regression_guard.py --baseline v0.4.0
.\.venv\Scripts\python.exe scripts\demo_smoke.py
```

For Linux use `.venv/bin/python` and forward slashes. The release replayed 664 synthetic pairs with zero changed traces against v0.4.0. The [evaluation report](docs/evaluation.md) explains the missed matches and false referrals. Real-world accuracy depends on the population, source coverage and candidate limits.

## Guides and source

| Task | Guide |
|---|---|
| Screen files or change referral cutoffs | [Batch and policy](docs/batch-and-policy.md) |
| Configure data, trade rules or monitoring | [Provider setup](docs/providers-trade-monitoring.md) |
| Investigate an alert or retrieve archived reports | [Review and evidence](docs/review-and-evidence.md) |
| Understand scoring | [Matching rules](docs/matching.md) · [Family-level results](docs/phase21-evaluation.md) |
| Deploy, back up, restore and configure sign-in | [Admin guide](docs/deployment.md) · [Security review](docs/security.md) |
| Review earlier releases | [Changelog](CHANGELOG.md) · [Batch measurements](docs/phase2-verification.md) · [Trade checks](docs/phase4-verification.md) |

The Python package lives in `src/screener`. Start with `domain.py` for shared types, `providers/` for retrieval, `matching/` for scoring and `review/` for the case lifecycle. The web and batch modules call the same service. See `tests/` for examples, `evaluation/` for the frozen data and `deploy/` for operational tooling.

The running app exposes `/openapi.json` and `/health`. Authenticated clients use a session cookie. Submit a query such as `{"kind":"Vessel","id_kind":"imo","id_value":"9876543"}` to `POST /api/v1/search?providers=local&providers=dj`. Check the completion count before using the result. [API access and CSRF](docs/security.md)
