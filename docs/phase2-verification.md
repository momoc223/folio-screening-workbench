# Phase 2 verification

## Batch performance

The first timed run on 25 November 2026 screened 10,000 distinct inputs in **180.842 seconds (55.3 rows/second)**. The local JSON sanctions index held **68,651 records**, release `20261125134705-dui`. Candidate retrieval returned the intended source record for **1,988 of 2,000 known queries (99.4%)**. Twelve intended records were absent from the retrieved candidate pool. The 8,000 remaining generated names have no assigned reference identity and are excluded from the recall denominator.

A second complete run on 26 November 2026 used the next publisher release. Changing the reference corpus also changes the fixed-seed sample. The two runs demonstrate repeatable throughput on these two workloads; the difference in recall is not evidence of a scoring improvement.

| Sanctions data release | Indexed records | Completed rows | Elapsed | Throughput | Known target retrieved |
|---|---:|---:|---:|---:|---:|
| 25 November · `20261125134705-dui` | 68,651 | 10,000 | 180.842 s | 55.30 rows/s | 1,988/2,000 (99.40%) |
| 26 November · `20261126134706-ofq` | 68,671 | 10,000 | 179.180 s | 55.81 rows/s | 1,993/2,000 (99.65%) |

[Machine-readable benchmark results](phase2-benchmarks.json)

The workload uses a fixed seed. It samples targets from indexed individuals, organisations and vessels, then mixes primary names, aliases when available, and one-character deletions. It adds fictional names and shuffles the rows before writing the in-memory CSV. Workload construction, dataset download, import, HTTP transport, Excel export and browser rendering are outside the timer. Timed work includes parsing the CSV, recording the draft, mapping and validating all rows, pinning the policy and index, and committing each processed row with its evidence. Preparation took 0.156 seconds in the first run. Exactly one worker used the normal application row processor; no parallel scorers or cached query answers were used. The benchmark verifies that the job reached completed state and 10,000 results were committed.

Both measurements use Linux x86-64, Python 3.12.14, SQLite on local storage and an AMD EPYC 9V74 shared host with nine available logical CPUs and roughly 9.7 GiB visible memory. Runs start after building and sampling the index, with no OS cache flush. The result describes single-batch throughput on this dataset and workload. Simultaneous users, different portfolios and a cold disk can give different timings.

## Classification evaluation

Standard-1 reproduced the original **30 TP, 1 FP, 3 FN and 22 TN** on the 56 accepted pairs. In the larger evaluation, development contained 224 pairs and the disjoint test contained 168. On the test split, **60 TP, 16 FP, 24 FN and 68 TN** give **78.95% precision, 71.43% recall and 0.7500 F1**. All 84 held-out positive targets reached the scorer. The six Arabic legal-form positives all fell below referral. The full family and entity breakdown shows where the development and test results diverge. [Evaluation tables and cutoff sweeps](phase2-evaluation.md) · [Fixed evaluation protocol](../evaluation/phase2_protocol.md)

## Functional checks

- A fresh virtual environment installed through the one-command launcher, served the v0.2.0 OpenAPI description and returned a valid two-row XLSX template.
- **55 pytest tests passed** under Linux/Python 3.12.14. The environment emitted one existing upstream Starlette TestClient deprecation warning.
- Both template formats round-tripped through the parser, including an Arabic-script name. Tests checked invalid input, invalid dates, duplicate or missing mappings, excessive inputs, Excel formula cells and invalid workbooks.
- A subprocess exited abruptly while processing its second row. One row had committed. The test replaced the active generation twice and created a new policy before restarting. The restarted job reused the original generation and policy, preserved the first result, processed only the pending valid rows and finished without duplicate outcomes.
- A controlled in-flight test verified the progress endpoint and analyst page at one of two committed rows and checked that export was unavailable until completion.
- Tests verified current and future policy activation, author and reason, invalid cutoffs, authorisation, and rejection of direct changes, deletions and replacements of historical policy records.
- Tests read exported CSV and XLSX data back, checking formula-like strings, quoted fields and numeric scores. A browser uploaded an Excel workbook, mapped five differently named columns, previewed four valid rows and one invalid row, completed screening, combined all four filters, downloaded the filtered Excel export, opened the vessel's evidence and created a new strict policy version.
- Axe-core 4.14.1 reported **zero violations and zero incomplete findings in 20 tested states** across the batch/policy and single-search/coverage walkthroughs. Checks included dark mode and a 320-CSS-pixel viewport. Local axe injection was enabled solely in the test browser. Windows, Excel Desktop and assistive-technology user testing were not executed for this release. These checks do not constitute a WCAG certification. [Recorded states](phase2-accessibility.json)

## Review the interface

[Upload](media/batch-upload.png) · [Mapping](media/batch-mapping.png) · [Invalid-row preview](media/batch-preview.png) · [Completed batch](media/batch-results.png) · [Policy history](media/threshold-policies.png) · [Demo GIF](media/batch-demo.gif)

## Reproduce on Windows

From the extracted repository folder, run the launcher and open http://127.0.0.1:8000.

```powershell
py -3 demo.py
```

In a second PowerShell window in the same folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation/evaluate.py
.\.venv\Scripts\python.exe evaluation/evaluate_phase2.py
```

For a benchmark, set a **separate** data directory in this second window. Refreshing that directory leaves the demo's fictional index available for the analyst walkthrough.

```powershell
$env:SCREENING_HOME = Join-Path $env:LOCALAPPDATA "FolioBenchmark"
.\.venv\Scripts\screening.exe refresh --collection sanctions --format json
.\.venv\Scripts\python.exe evaluation/batch_benchmark.py $env:SCREENING_HOME
```

The current publisher release may differ from the measured release. Index contents and hardware affect retrieval and timing. The benchmark creates a temporary workflow database and outputs aggregate metrics. Neither the repository nor the release ZIP includes real source records or screened names from the benchmark.

To regenerate the batch screenshots and GIF, install the media extra and Playwright Chromium, then run `scripts/capture_batch.py`. The script uses a disposable synthetic workspace and a randomly generated administrator credential. The application itself needs neither Playwright nor Node.js. See [batch operations and local policy setup](batch-and-policy.md).
