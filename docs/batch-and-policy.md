# Screen a customer file

Start the app from the extracted repository with `py -3 demo.py` in PowerShell, then visit http://127.0.0.1:8000. Choose **Batch screening**. A blank workspace uses the fictional demo dataset. Existing local indexes remain usable.

1. **Prepare the file.** Use a UTF-8 CSV or a single-sheet XLSX with unique column headings. Download a template from the upload page. Store passport, registration and IMO identifiers as text to preserve leading zeros. Dates may use YYYY, YYYY-MM or YYYY-MM-DD. Real Excel date cells are read as ISO dates.
2. **Map columns.** Choose the source column for Name. For a file of vessels with only IMO numbers, map the entity type and identifier columns. A vessel row with a valid IMO may have a blank name. Map entity type for any organisation or vessel. Rows without a mapped type default to Individual. Person/Individual, Organization/Organisation/Company and Vessel are accepted, ignoring case. The identifier type follows the entity type. An issuing country applies to passports and company registrations. Unmapped columns are ignored for matching.
3. **Preview.** Check the valid and invalid counts, the first three valid rows and the list of invalid rows with file row numbers. Use **Change column mapping** to try again. To correct source values, fix the file and upload a new batch. Starting a batch skips the displayed invalid rows.
4. **Screen valid rows.** Select a referral policy and confirm. The worker runs in the background. You can leave the page, reopen the batch and restart the app. Processing resumes when the app runs with the same data directory. The progress denominator counts valid rows. A manual refresh link works without JavaScript. A failed batch displays a resume action after the underlying cause is corrected.
5. **Inspect results.** Each referred match gets a row. A subject with zero referrals gets a single row showing its highest candidate score, or a dash when no candidate was found. Filter by score band, entity type, recorded topic or referral outcome, then select **Apply filters**. A topic filter applies to topics on referred records. A score band excludes unscored rows. Select a source row number for the pinned explanation.
6. **Export.** CSV and XLSX exports include every outcome matching the current filters across all pages. Exports include source row, submitted and listed name, provider record ID, type, score, topics, policy version, threshold and provider release. Rejected input rows are shown during preview and counted separately after completion.

Uploads accept up to 12 MiB, 25,000 data rows, 40 columns and 1,000 characters per cell. The XLSX reader also limits expanded size and rejects formula cells, error cells and macro-bearing workbooks. Exported XLSX text is explicitly typed as text, including strings beginning with a formula marker. CSV output uses quoted fields. Potentially executable text gets a visible `[text] ` prefix. The original submitted spelling remains in stored evidence. Numeric scores stay numeric in XLSX. [OWASP spreadsheet export considerations](https://owasp.org/www-community/attacks/CSV_Injection)

## Review or change thresholds

**Threshold policies** shows the version, effective time, cutoffs, author and reason. Scores equal to the cutoff are referred. Lowering a cutoff increases referrals and can increase false positives. Raising it can miss true matches. The strict preset starts at lower thresholds to favour referral.

| Initial version | Individual | Organisation | Vessel |
|---|---:|---:|---:|
| strict-1 | 76 | 79 | 79 |
| standard-1 | 82 | 85 | 85 |
| relaxed-1 | 88 | 91 | 91 |

The initial presets are operating choices for a demo. The held-out evaluation reports standard-1 and a cutoff sweep. No preset was calibrated on the held-out cases.

The history page is readable by default. To enable local policy administration, stop the app and run these PowerShell commands in the same terminal you use to launch it. The hidden prompt keeps the token out of the command history. Use a unique, high-entropy credential from your password manager.

```powershell
$env:FOLIO_ADMIN_AUTHOR = "Your administrator name"
$env:FOLIO_ADMIN_TOKEN = [System.Net.NetworkCredential]::new("", (Read-Host "Local administrator token" -AsSecureString)).Password
py -3 demo.py
```

Choose an appetite to load the three active values, change the applicable thresholds, add a reason and enter the administrator token. Leaving the effective time blank activates the version immediately. Future times need an explicit UTC offset. The application derives the author from server configuration. If the author variable is omitted, history records “Local administrator”. Each appetite has its own revision numbers. The latest effective time at or before the start of a search determines the active version. Historical rows cannot be updated or deleted through the application. SQLite constraints and triggers reject duplicate, replacement, update and delete operations on policy records.

Single-search clients may pass `?appetite=strict` or `?appetite=relaxed` to `POST /api/v1/search`. Omitting it uses standard. Each response records the selected version and threshold. Each queued batch pins its entire policy and source generation before the first row runs. A later policy change or source refresh applies to new work.

## Local data and recovery

`SCREENING_HOME` defaults to `.screening`. The workflow database `workbench.sqlite` and its journal files contain original spreadsheet values, normalized inputs, match evidence, job state and policy history. The provider index and `batch-indexes/` contain source generations. The latter uses a hard link when available and otherwise copies the source generation. Multiple jobs using the same source share the pinned file.

A file lock permits one processing worker per local store. SQLite commits the outcome and evidence for each source row in one transaction. On restart, the worker selects pending rows only. Incomplete rows can be recomputed. Historical batches retain their generation references. Data retention, encryption at rest, named accounts and a corporate deployment profile remain later-phase work. This release is intended for a trusted user on loopback. The local admin token authorizes policy changes; it does not restrict local database access.

[Screenshots and verification](phase2-verification.md)

On upgrade from v0.2.0, startup rebuilds comparison keys locally from the stored source records. Allow space for an additional index generation. Historical batch rows retain their saved score, engine and explanation. A partially processed batch keeps its source and policy, and pending rows record the upgraded engine version.
