# v0.1.1 review

This release covers housekeeping and the Phase 1 interface. Use the fictional dataset for the walkthrough. The matching engine, provider mapping, index and threshold policy are the accepted v0.1.0 implementations.

## Before and after

| Task | Accepted v0.1.0 | Revised v0.1.1 |
|---|---|---|
| Enter a search | [Screening desk](media/before/screening-desk.png) | [Screen a name](media/screening-desk.png) |
| Inspect a referral | [Expanded result on the search page](media/before/match-evidence.png) | [Results rows](media/results.png) · [Expanded evidence](media/match-evidence.png) |
| Check the source | [Data coverage](media/before/coverage.png) | [Data coverage](media/coverage.png) |

[Validation summary and field errors](media/validation.png) · [Eight-second walkthrough](media/screening-demo.gif)

The search and result screenshots use the same fictional subjects across both versions. The coverage import time reflects the capture's local index. The GIF and new screenshots were captured in Chromium against the running app with its normal content security policy.

## Analyst walkthrough

These are observed actions through the interface. Counts distinguish entering or amending information from committing a search.

| Goal | Actions from the relevant page |
|---|---|
| Screen an individual | Enter the name, then press Enter. Individual is preselected. The required submit is the only action after entry. |
| Screen a specific organisation or vessel | Choose its entity type, enter the name, then submit. Choosing the type is the extra action needed to use the correct search scope. |
| Corroborate by IMO | With Vessel selected, type the number directly into the IMO field. The name still has to be supplied. A renamed demonstration vessel matched by IMO despite a different submitted name. |
| Run a demonstration | Select one named example. It submits immediately. Checked all three examples. |
| Read the result | Name, score, decision status and list type are visible together on desktop. Smaller screens stack the same labelled facts. Multiple hits remain separate rows. |
| Understand the score | Activate **Show match explanation** for the relevant row once. The matching alias, rules, adjustments, algorithm table and source listing all open together. |
| Refine a search | Select **Edit search details**, change the field and resubmit. Entered spellings are restored. This is a multi-step task because the analyst reviews and confirms the changed input. |
| Correct invalid input | The summary receives focus. Activate an error to jump to its input, correct the value and resubmit. Two simultaneous errors were tested, including keyboard-only navigation from the summary to the field. |
| Interpret zero referrals | The count, threshold, dataset, spelling/identifier guidance and edit action appear together. The requested common-name query returned zero on the training register. |
| Check dataset or change theme | **Data coverage** opens the source details in one action. **Dark mode** toggles the appearance in one action. |

One intentional extra entry remains for a qualified passport or registration check: enter the document number, then its issuing country if known. Entering the number reveals the issuer field automatically. The UI provides referral status; writing a decision belongs to the later case workflow.

## Accessibility verification

The form, summary lists, inline errors, table, details and buttons adapt public GOV.UK patterns with system fonts and project-specific navigation. Errors use text and a border. A referral uses the text “Awaiting review.” The desktop reading order carries through to narrow layouts. [GOV.UK error summary](https://design-system.service.gov.uk/components/error-summary/) · [Summary lists](https://design-system.service.gov.uk/components/summary-list/) · [Details](https://design-system.service.gov.uk/components/details/)

On Linux, the browser script checked skip-link focus, Enter-to-submit, summary/error-link focus, selection of all demo subjects, Enter/Space disclosure, restoring input after editing, theme switching, no horizontal page overflow and basic vessel screening with JavaScript disabled. The run used Playwright and headless Chromium 158. The media script also exercised the normal content security policy.

Axe-core 4.14.1 ran its WCAG 2.0, 2.1 and 2.2 A/AA tagged rules on **13 states** with **zero violations and zero incomplete results**. These covered the desktop form, single and multiple results, expanded evidence, invalid fields, an empty result, coverage in both themes, and four states at 320 CSS pixels in dark mode. The test browser permits script injection to load the local axe library. The application ships without that library. See the [state-by-state results](accessibility-results.json).

The target is WCAG 2.2 AA. Automated rules and browser-driven keyboard checks cover part of the standard. Windows assistive technology, speech input, physical-device interaction and a human conformance audit remain unverified. [WCAG 2.2](https://www.w3.org/TR/WCAG22/)

## Regression and repository checks

- The pytest suite passed all **35** cases on Linux/Python 3.12, with the existing upstream Starlette TestClient deprecation warning. Three additional regression tests cover linked field errors, inferred IMO identifiers and search editing.
- The 56-pair evaluation reproduced **TP 30, FP 1, FN 3, TN 22** under standard-1. Positive-pair retrieval recall was 33/33.
- Gitleaks scanned all reachable Git history locally with redaction. There were no findings. The path and Git object inventory contained no bulk provider export, SQLite index, virtual environment, private key or environment credentials. The committed data consists of fictional fixtures, labels and aggregate verification metadata. The largest reachable blob is the earlier demonstration GIF (298,547 bytes).
- Git history and tags are included in the ZIP; the repository has no configured remote. This revision did not remeasure Phase 1 full-index latency. The prior benchmark is preserved with its release context.

## Run the checks on Windows

From the extracted repository, start the demo in PowerShell:

```powershell
py -3 demo.py
```

Open http://127.0.0.1:8000. In a second terminal in the same folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation/evaluate.py
```

For optional browser verification, install the media extra and Playwright Chromium, then run the checking script against the fictional demo. Pass the local copy of axe-core 4.14.1's `axe.min.js`. These are reproduction commands. Verification for this release ran on Linux.

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[media]"
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts/check_accessibility.py --axe "C:\tools\axe-core\axe.min.js"
```
