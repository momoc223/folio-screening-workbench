# Folio Screening Workbench

Screen names, batches and trade parties against selected providers. Monitor saved customers after data refreshes. Each referral shows the source record, score breakdown and threshold policy. The demo starts with twelve fictional records and works on one machine.

## Phase 4 providers, trade and monitoring

Try **Trade screening** with applicant **Sable Quay Logistics**, vessel IMO **9876543**, and a transaction reference. Submit once to see each party's referrals. In **Monitoring**, save a customer under a stable reference to track new or changed hits after refresh.

![Trade outcomes and a sourced fictional jurisdiction flag](docs/media/trade-outcomes.png)

[Provider setup and analyst guide](docs/providers-trade-monitoring.md) · [Verification and regression counts](docs/phase4-verification.md) · [Trade GIF](docs/media/trade-demo.gif) · [Monitoring GIF](docs/media/monitoring-demo.gif) · [Trade and monitoring video](docs/media/phase4-walkthrough.mp4)

## Phase 3 review and evidence

Each referral creates an alert. Analysts can open cases, record decisions and route proposals to a different reviewer. Reports retain the original provider evidence, policy, scores and decision history. The local edition starts with named accounts and four-eyes approval enabled.

![Review queue with provider, entity, assignee, age and score filters](docs/media/review-queue.png)

[Review and evidence guide](docs/review-and-evidence.md) · [Verified walkthrough and limits](docs/phase3-verification.md) · [Review flow GIF](docs/media/review-demo.gif) · [Review flow MP4](docs/media/review-demo.mp4)

The separate 48-pair cross-script challenge recovered 23 of 24 true matches at the existing person threshold, compared with two in v0.2.1. Neither revision referred a labelled negative in this small set. [Frozen protocol and directional results](evaluation/phase3/README.md)

## Phase 2.1 matching quality

On 168 newly frozen fictional pairs, recall at the standard policy rose from 54.8% to 91.7% and precision from 66.7% to 78.6%. Six of seven remaining misses involved Arabic-script personal names compared with Latin transliterations. The complete comparison reports all three splits, each entity type and family, and eight fixed cutoffs. Review the assumptions and sample sizes before interpreting the rates.

[Release review](docs/phase21-review.md) · [Evaluation tables](docs/phase21-evaluation.md) · [Matching rules](docs/matching.md)

## What this is / What it is not

Folio is an independent portfolio tool with fictional training records. The [MIT licence](LICENSE) covers the project code. The bundled PDF font has its own [DejaVu licence](src/screener/review/fonts/LICENSE-DejaVu.txt). Folio is not a certified production screening system and has no affiliation with OpenSanctions, LSEG, Dow Jones or LexisNexis.

OpenSanctions licenses its data separately. Its bulk data is free for non-commercial use. Commercial use requires an OpenSanctions licence. [OpenSanctions licensing](https://www.opensanctions.org/docs/commercial/exemption/)

## Run the demo

Install Python 3.11+ with pip, venv and SQLite FTS5. Git is optional when using the release ZIP. From the extracted repository directory run:

```shell
python demo.py
```

On Windows, `py -3 demo.py` also works. On macOS/Linux, use `python3 demo.py` if needed. Open **http://127.0.0.1:8000**. The launcher creates a project-local virtual environment and installs dependencies on first use, which requires internet access. Subsequent launches use the installed dependencies. On first setup, the terminal prints the generated password for **admin**. Sign in and create separate named analyst and reviewer accounts under **Administration**. An empty data directory starts with the fictional index. Press Ctrl+C to stop.

**Try a search.** Enter `محمد ولد النوري` and press Enter. The results page shows the listed name, score, decision status and list type. Select **Show match explanation** for the comparison and source evidence. On the search page, **Northglass Dawn** in the demo list runs a former-name vessel search in one action.

**Try a batch.** Open **Batch screening**, download either template, upload it and select **Preview rows**. Confirm which valid rows to screen. Once complete, filter on the vessel type and open the source-row link to inspect the former-name evidence.

![Batch upload, mapping, invalid-row preview, results and policy history](docs/media/batch-demo.gif)

[Watch the batch walkthrough as an MP4](docs/media/batch-demo.mp4) · [Batch and policy guide](docs/batch-and-policy.md) · [Phase 2 measurements and limitations](docs/phase2-verification.md) · [Evaluation by entity and name family](docs/phase2-evaluation.md) · [Earlier UI review](docs/ui-review.md)

## Switch to real sanctions data

After first launch, activate the environment in another terminal opened in the same directory. On PowerShell use `.\.venv\Scripts\Activate.ps1`. On macOS/Linux use `source .venv/bin/activate`. You can also call the environment's Python or screening executable directly.

| Command | Effect |
|---|---|
| `screening refresh` | Download the **sanctions** release manifest and nested JSON export. Verify file size and checksum, build a private index, then switch the active generation. |
| `screening refresh --format csv` | Use the smaller simplified CSV. It carries less evidence. |
| `screening refresh --collection default` | Switch to the broader default collection, including PEPs. Allow additional disk space and import time. |
| `screening watch --hours 24` | Refresh immediately and then every 24 hours while this process is running. Use the same collection and format arguments as for refresh. |
| `screening import targets.nested.json --source-date 2026-11-25` | Import an already downloaded file with an operator-supplied publication date. Omit the date if unknown. Specify `--format csv` for CSV. |
| `screening serve --port 8001` | Start a second local instance on a different port. |

`SCREENING_COLLECTION` sets the refresh/watch default to `sanctions` or `default`. Passing a command-line collection overrides it. Changing the variable alone does not change the active index. `SCREENING_HOME` sets the index directory and defaults to `.screening` in the current working directory. Point it at a new empty directory to start a separate fictional demo. A scheduled worker and web process must share the same directory. Downloads contain only a public dataset request. Local and commercial mock screening keep queries on the machine. Selecting yente sends the relevant screening fields to that configured service.

For release formats and source documentation, see the [OpenSanctions bulk data guide](https://www.opensanctions.org/docs/bulk/).

## Matching and data flow

```mermaid
flowchart TD
    Desk["Analyst desk"] --> S["Screening service"]
    API["REST client"] --> S
    S --> P["ScreeningProvider"]
    P --> I["Local SQLite index"]
    P --> Y["Selected yente service"]
    P --> F["Selected mock fixtures"]
    T["Saved customer lists"] --> S
    R["Verified bulk refresh"] --> I
    R --> T
    I --> M["Alias and identifier scoring"]
    F --> M
    Y --> M
    M --> E["Ranked hits and evidence"]
```

The provider retrieves candidate records. The matching engine owns scoring and referral. Exact identifiers, order-independent exact names, token/phonetic terms and rare trigrams give different ways to retrieve the same record. Each query pins one index generation. The same service handles UI and API requests.

![Expanded fictional match showing the winning name, normalized forms, metrics, secondary evidence and listing](docs/media/match-evidence.png)

## Verification

```shell
python -m pip install -e ".[test]"
python -m pytest -q
python evaluation/regression_guard.py --baseline v0.3.0
python evaluation/evaluate.py
python evaluation/evaluate_phase2.py
python evaluation/evaluate_phase21.py
python evaluation/batch_benchmark.py .screening
```

Run the batch benchmark after loading the real sanctions collection. It screens 10,000 unique rows and reports elapsed time, throughput and retrieval recall. See **[Phase 1 acceptance results](docs/verification.md)** for the measured latency, threshold sweep, test counts and failure examples. The evaluation uses labelled synthetic query/record pairs. It measures the behaviour of these rules on known examples and cannot establish real-world operating accuracy.

## API and repository

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/v1/search` | Accept a typed subject and return ranked referrals, explanations, candidate coverage and source version. |
| GET | `/api/v1/batches/{id}` | Batch status, total, valid, invalid and completed counts. |
| POST / GET | `/api/v1/trades` / `/api/v1/trades/{id}` | Screen a transaction and read its historical evidence. |
| POST | `/api/v1/monitoring` | Enrol or update a customer. |
| GET | `/api/v1/dataset` | Active index metadata and exclusions. |
| GET | `/health` | Index readiness and version. |
| GET | `/openapi.json` | Machine-readable OpenAPI specification. |

Example request body:

```json
{"kind":"Vessel","name":"Northglass Dawn","id_kind":"imo","id_value":"9876543","country":"PA"}
```

| Location | Contents |
|---|---|
| `src/screener/domain.py` | Shared query, record, evidence input and provider contract. |
| `src/screener/providers/` | OpenSanctions mappings, versioned local index and candidate retrieval. |
| `src/screener/matching/` | Comparison forms, phonetic encoding, alias scoring and secondary evidence. |
| `src/screener/batch/`, `storage.py` | Input validation, immutable policies, checkpointed jobs, filtering and spreadsheet exports. |
| `src/screener/web/` | FastAPI routes, server-rendered templates, CSS and local JavaScript. |
| `src/screener/fixtures/`, `evaluation/`, `tests/` | Fictional records, labelled cases, HTTP benchmark and automated checks. |
| `docs/`, `scripts/` | Analyst and engineering notes, measurements and reproducible README media. |

## Design decisions and release scope

FastAPI and server-rendered Jinja keep the local application small. Basic search and evidence expansion work without JavaScript. Lightweight JavaScript supports theme selection, contextual form fields and validation focus. SQLite FTS5 provides local retrieval without a separate database service. Generic legal entities appear in both person and organisation screening with their original source type.

The local edition runs on loopback with named local accounts. SQLite holds the customer data, case history, audit events and archived reports in the data directory. The application uses ordinary local storage. An operator with direct database access can modify it. See [local controls and migration](docs/review-and-evidence.md).

- **Phase 4** includes local and yente screening, three commercial mock adapters, multi-provider coverage, trade screening and monitoring.
- **Phase 5** covers corporate deployment and hardening. Hash chaining, legal hold, SAML brokerage and retention-locked storage are stretch items.

See [matching and coverage notes](docs/matching.md), [analyst guide](docs/analyst-guide.md), and [phase changelog](CHANGELOG.md).

