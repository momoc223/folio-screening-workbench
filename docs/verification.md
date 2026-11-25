# Phase 1 acceptance results

Verified on 25 November 2026 with Linux x86-64 and Python 3.12.14. A clean virtual environment installed the application through the documented launcher. The health endpoint responded, and posting an Arabic-script query returned the expected fictional record. Thirty-two pytest cases passed. One upstream Starlette TestClient deprecation warning appeared in the clean test environment. The included GitHub Actions matrix covers Windows and Linux with Python 3.11 and 3.12 when run on GitHub; only Linux/Python 3.12 was exercised for this release.

## Real-data import and search performance

Both the official nested JSON and simplified CSV exports for the **sanctions** collection passed byte-count and publisher checksum verification and built usable indexes. Release `20261125134705-dui` reports source update time `2026-11-25T13:47:05`. The full nested JSON artifact was 462,415,862 bytes. The resulting index occupied about 120 MiB. Allow room for the download, a new index and prior generations. The larger default collection was outside the live benchmark.

| Source scope | Records |
|---|---:|
| All targets in the tested sanctions export | 74,022 |
| Indexed people, organisations, companies, generic legal entities and vessels | 68,651 |
| Excluded aircraft / securities / crypto wallets / addresses / other assets | 342 / 2,371 / 2,603 / 19 / 36 |

The benchmark issued 160 sequential HTTP POSTs through a loopback Uvicorn server, including validation, SQLite retrieval, scoring and JSON serialization. It used a fixed random seed, sampled people, organisations and vessels approximately equally, used first aliases on alternating rows where available, and introduced a one-character deletion on some inputs. It measured one additional first request. Hardware was a shared AMD EPYC 9V74 host with nine visible logical CPUs and approximately 9.7 GiB visible memory. The OS page cache was not flushed. These results describe a single-client workload on this release. Concurrent workloads, cold storage, browser rendering and 10,000-row batch throughput require separate tests.

| Measurement | Milliseconds |
|---|---:|
| First request after server start | 70.05 |
| Median | 71.20 |
| **p95** | **108.15** |
| p99 | 140.15 |
| Maximum observed | 147.79 |

The Phase 1 target was warm p95 below 1,000 ms. The measured p95 met it. The raw output is in [benchmark.json](benchmark.json).

## Multilingual labelled evaluation

`evaluation/cases.jsonl` is a curated **development set** of 56 query/record pairs over twelve fictional entities. It includes Arabic-script queries, dialect variants, Ould/Ag near-misses, reordering, initials, changed vessel names, legal suffixes and conflicting secondary identifiers. Only the nominated query/record pairs are labelled. Precision here is pair-level. Unlabelled candidates in a result list are outside the denominator. The evaluation cannot estimate the false-alert burden in a real customer population.

56 labelled pairs; 33 positives. Positive-pair retrieval recall 33/33.

| Policy / cutoff | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 70 | 33 | 12 | 0 | 11 | 0.733 | 1.000 | 0.846 |
| 80 | 30 | 5 | 3 | 18 | 0.857 | 0.909 | 0.882 |
| 85 | 30 | 0 | 3 | 23 | 1.000 | 0.909 | 0.952 |
| 90 | 28 | 0 | 5 | 23 | 1.000 | 0.848 | 0.918 |
| 95 | 28 | 0 | 5 | 23 | 1.000 | 0.848 | 0.918 |
| standard-1 | 30 | 1 | 3 | 22 | 0.968 | 0.909 | 0.938 |

**What failed under standard-1.** A query with Ould referred the fictional Ag near-miss (84.4). Three true abbreviated pairs fell below referral: “M. Ag Tisrane” with country (79.9), “A Djelore” with year of birth (77.4) and “S Q Logistics” (73.8). Retrieval found all three. A future calibration set should include independent identities and language groups, authentic noise and realistic match prevalence before an institution selects operational thresholds.

## Reproduce the screenshots

With the synthetic demo running in one terminal, use an activated development environment in another:

```shell
python -m pip install -e ".[media]"
python -m playwright install chromium
python scripts/capture_demo.py
```

If Chromium is already installed, set `CHROMIUM_PATH` to its executable. The script captures the desk, the expanded explanation and a short GIF from the running web application. It also checks dark mode, a vessel search on a 390-pixel viewport, overflow and browser JavaScript errors. It requires the synthetic dataset before writing media.
