# Phase 3 verification

The accepted starting revision was v0.2.1 at aa8c20c. The 48 new fictional pairs were frozen at 094699f. The cross-split linkage audit is at 7342a81 and the locked matching change at fc53af6. The target and pair files have the same hashes at release as at freeze. Both revisions were run on the new challenge once. Phase 3 review development used separate fictional demo records.

| Check | Verified outcome |
|---|---|
| New Arabic challenge | Latin queries found 11/12 Arabic records, up from 1/12. Arabic queries found 12/12 Latin records, up from 1/12. Each direction had zero false referrals in its 12 negatives before and after. The standard person threshold remained 82. |
| Role and API boundaries | Anonymous, auditor, analyst, reviewer and admin access checks; expired/disabled access controls for accounts; salted Argon2id hashes and session digests. An auditor can export a report but cannot change a case, run a screening or change a policy. |
| Four-eyes | Self-approval and unauthorised approval rejected. A second approval cannot finalise the same proposal again, including concurrent requests. Returning a proposal keeps its earlier decision and reviewer reason. Existing cases retain their original approval setting. |
| Suppressions | Same customer/record recurrence hidden from active work; different customers and distinct records remain visible. Changed customer details or record content invalidate the rule. Expiry and changed-generation checks can raise a new alert without analyst input. A release-metadata-only change keeps the rule. |
| Audit and atomicity | Search/alert creation, assignment, proposals, decisions, approvals, settings, policy, suppressions and exports write events. An injected alert-event failure rolled back the search and alert. UPDATE, DELETE and conflicting replacement of audit rows were rejected. |
| Report reproduction | Case and search PDF/XLSX exports retained their bytes after changing the list release and policy. A first export made only after a change still showed the original source/policy. A pending-decision archive stayed retrievable after approval. An independent PDF reader extracted the Arabic submitted name, Latin listed name, source, policy and score. |
| Upgrade | A real v0.2.1 process completed the first row of a two-row batch. v0.3.0 imported it once and resumed the second row against the pinned data. Original saved bytes were preserved, with engine 1.1 on the original row and 1.2 on the resumed row. Unknown historical attribution remained explicit. |
| UI | Separate analyst, reviewer and auditor browser sessions completed the handoff, report download, suppression and audit lookup. Seven review, thirteen single-search and seven batch accessibility states returned zero automated violations. Checks included mobile dark mode and a JavaScript-disabled search. |

## Actions observed in the walkthrough

| Task | What the analyst or reviewer actually does |
|---|---|
| Start review from a search result | Select the alert link, inspect the evidence, then select **Open case**. From the queue, select the listed name first. Opening the case also claims an unassigned alert. |
| Assign to somebody else | Expand **Change assignment**, choose a team member and select **Save assignment**. |
| Record a disposition | Choose a decision and enter a reason before submitting. Four-eyes adds a separate reviewer's sign-in, opening the proposal and approval. Returning a proposal also requires a reason. |
| Find a subset of the queue | Choose the filters, then select **Apply filters**. Reviewer sign-in opens pending approvals and escalations. |
| Suppress repeat referrals | From a final false positive, expand **Suppress repeat referrals**, enter the reason and expiry, then select **Save suppression**. A stable customer reference must already be in the saved search. |
| Download current case or search report | One link per format on the corresponding evidence page. To retrieve an older version, expand **Previously generated reports** and choose the version. |
| Read a particular audit event | Select a filter and apply it, then expand **Show details** on the matching row. |

## Reproduce on Windows

From the extracted folder, start the local app with `py -3 demo.py`. In a second PowerShell terminal in that folder:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe evaluation\check_phase3_overlap.py
.\.venv\Scripts\python.exe evaluation\compare_arabic.py
```

The comparison command reads the stored trace. For an independent rerun, add `--verify` with Git installed. The command extracts both locked revisions from local history and compares their output with the release files.

All 110 release tests passed on Linux with Python 3.12. The Windows commands are provided for independent execution. The accessibility checks and analyst walkthrough used headless Chromium and fictional data. No live list benchmark, corporate deployment, formal WCAG certification or SSO test was performed in this phase. The PDF uses a bundled Unicode font with Arabic shaping; glyph coverage for other writing systems depends on that font.

[Review accessibility checks](phase3-accessibility.json) · [Search checks](phase3-search-accessibility.json) · [Batch checks](phase3-batch-accessibility.json) · [Directional evaluation](../evaluation/phase3/README.md)
