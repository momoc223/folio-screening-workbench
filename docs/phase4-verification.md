# Phase 4 verification

## Regression guard

The guard compared v0.3.0 at `585f958` with the release implementation using local Git source and identical versioned fixtures. It rebuilt each index and screened the nominated pairs. Counts use the original standard thresholds. Each baseline row below reproduced exactly.

| Evaluation | Pairs | TP | FP | FN | TN | Changed traces |
|---|---:|---:|---:|---:|---:|---:|
| Phase 1 | 56 | 33 | 0 | 0 | 23 | 0 |
| Phase 2 development | 224 | 117 | 5 | 0 | 102 | 0 |
| Phase 2 seen test | 168 | 84 | 5 | 0 | 79 | 0 |
| Phase 2.1 frozen | 168 | 83 | 22 | 1 | 62 | 0 |
| Phase 3 directional Arabic challenge | 48 | 23 | 0 | 1 | 24 | 0 |

The early fixtures record retrieved scores, including below-threshold candidates. The Arabic protocol records scores for referred candidates and a missing value for all other candidates. These are regression comparisons on known fictional data. They do not measure live provider retrieval recall.

## Local verification

- All 133 tests passed on Linux with Python 3.12. Two installed test dependencies emitted deprecation warnings. Windows commands appear below; this run did not use Windows.
- A database created by v0.3.0 retained its saved search bytes, alert count and report evidence after opening it with v0.4.0.
- Each of the five adapters passed the same candidate-schema, attributed-referral and secondary-evidence test. The yente tests exercised its HTTP client with a real loopback server and controlled HTTP responses, including unauthorised, redirected and incomplete responses. No hosted yente instance or licensed vendor account was exercised.
- A three-provider search returned two successful outcomes, an explicit failure, and a shared IMO group. Identical names, numbers without issuers and conflicting issuers stayed separate. Partial batch coverage survived a worker restart. The exported rows identified their sources and incomplete outcomes.
- A localhost Chromium walkthrough screened seven roles in one transaction. The buyer and vessel referred; five parties had zero referrals. A fictional rule flagged the loading country with a source. The generic goods text produced no goods flag. Automated tests also exercised all three jurisdiction categories, explicit goods rules and historical flags after a rule was retired.
- Two saved customers started with one monitoring referral. Publishing an index containing the second customer produced exactly one new alert. Publishing the same records as a further release produced zero duplicates. Tests also exercised a material record change, adoption of a manual referral, a partial-provider retry and a restart between customers.
- Seven captured browser states passed automated axe WCAG-tag checks. The GIFs use actual browser screenshots. The walkthrough ran against a fresh training database and a loopback web server. It did not use a live FATF feed or a commercial service. A full accessibility audit and live-data throughput benchmark were outside this verification.

## Actions in the analyst walkthrough

| Task | What took more than one action |
|---|---|
| Compare providers | Select the additional providers, then submit. The completion count and names of failed providers are on the result page. |
| Run a batch | Upload, map and preview as before. Select providers before starting. A partial row opens from the ledger for failure details; a dedicated filter collects all incomplete rows. |
| Screen a trade | Enter a reference, the relevant parties, IMO and country details, then submit once. From the result, one link opens the triggering alert. The party-name link opens the full search instead. |
| Configure jurisdiction or goods coverage | An admin opens Trade rules from Administration, enters the category, selector, label and source, then saves. This is a separate task from screening a trade. |
| Monitor two customers | Save each stable reference once under the same list. The background worker handles refreshes automatically. Refresh the monitoring page to see its latest pass, then open the search link for hit details. |
| Check a live connection | An admin opens Provider settings and selects Check yente connection. The probe uses a fictional subject. |

## Reproduce on Windows

Start from the extracted folder containing `demo.py`, with Python 3.11+ and Git available:

```powershell
py -3 demo.py
```

Use a second PowerShell terminal in that folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation\regression_guard.py --baseline v0.3.0
```

To reproduce the recorded walkthrough, install the optional media dependencies and Chromium:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[media]"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts\phase4_walkthrough.py
```

The capture uses a temporary database and replaces only the Phase 4 screenshot/GIF files. Set `AXE_PATH` to a local axe-core script to enable the optional accessibility scans. The regression command returns a nonzero exit status on changed traces. Future phases can select the newly accepted release with `--baseline`.
