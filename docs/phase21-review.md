# Phase 2.1 review

At the original standard policy, the revised matcher referred 77 of the 84 true matches in the new fictional holdout. The accepted release referred 46. False referrals fell from 23 to 21 across the 84 negative pairs. In the 156 queries that supplied a name, recall rose from 59.0% to 91.0% and precision from 66.7% to 77.2%. The baseline rejected all 12 blank-name IMO inputs, including six positives. Both releases retrieved every positive candidate whose input they accepted. The remaining seven misses were scoring decisions.

| Split | Pairs | Precision, before → after | Recall, before → after | F1, before → after |
|---|---:|---:|---:|---:|
| Development | 224 | 87.6% → 95.9% | 78.6% → 100% | 82.9% → 97.9% |
| Previous held-out, seen | 168 | 78.9% → 94.4% | 71.4% → 100% | 75.0% → 97.1% |
| New frozen holdout | 168 | 66.7% → 78.6% | 54.8% → 91.7% | 60.1% → 84.6% |

## Where errors remain

On the frozen set, six of eight Arabic-script personal names still missed their Latin-script counterpart. The seventh miss was an abbreviated personal name. The Arabic company family improved from zero to ten true referrals out of ten, with false referrals rising from one to four out of ten negatives. West African surname variants reached ten of ten positives, while five of ten near-misses also referred. The common given-name/surname family referred all eight positives and none of its eight labelled negatives. Small denominators and a 50% positive prevalence limit what these results predict about live case volume.

## Separation and evidence

The frozen records and labels predate the matcher changes. The linkage check found one shared abbreviated name pattern in development, Mohamed Camara/Kamara. The full fictional identities and birth dates differed. Excluding both affected rows yields 91.6% recall and 78.4% precision. Both rows remain in the main results. No shared typed identifiers or candidate IDs were found in either historical split. See the [linkage audit](phase21-overlap.json) and [frozen evaluation protocol](../evaluation/phase21/PROTOCOL.md).

Development used the historical reference index and only the development labels. The final comparison used source from two locked Git revisions, one per release, and the same reference records for both revisions within each experiment. The historical splits use the Phase 2 pooled target index. The new set uses its 84 frozen records. Each revision processed the new holdout once. All group summaries and sweeps use the same saved scores. Treat the new holdout as seen after this report.

[Full results by entity type and family, including the threshold sweep](phase21-evaluation.md) · [Pair-level scores and retrieval status](../evaluation/phase21-scores.csv)

## Run and verify on Windows

From the extracted screening-workbench folder with Python 3.11 or newer:

```powershell
py -3 demo.py
```

Open http://127.0.0.1:8000. In another PowerShell terminal in the same folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation\check_phase21_overlap.py
.\.venv\Scripts\python.exe evaluation\evaluate_phase21.py
```

The last command renders the report from the saved scores. An independent reviewer with Git installed can add `--rescore` to extract both locked revisions locally and check every cached score and retrieval status.

## Verification scope

The accepted archive's HEAD and tag resolve to 1c32d0d. All 55 original tests passed on that checkout. The accepted seen counts reproduced exactly. All 90 release tests passed. The updated suite exercises company designators, variant mappings, initials, lineage, rarity, corroboration, index upgrade, input errors, IMO-only batches and score display. A separate upgrade exercise started a batch on v0.2.0, committed one row, restarted under the new engine, and verified the old row byte-for-byte and the source and policy on the resumed row.

The screenshots and both GIFs come from the running fictional demo. The batch walkthrough exercised upload, mapping, preview, completion, filtering, export, row inspection and policy creation. Automated accessibility scans reported zero violations in the seven states tested. [Scan output](phase21-accessibility.json)

Execution used Linux, Python 3.12 and headless Chromium. Windows execution, live sanctions data accuracy, a fresh full-index latency benchmark and manual screen-reader testing were outside this short quality pass. The Phase 2 benchmark remains historical.
