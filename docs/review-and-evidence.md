# Review and evidence

## First sign-in on Windows

Extract the ZIP, open PowerShell in `screening-workbench` and run `py -3 demo.py` with Python 3.11 or later. The first launch installs dependencies, creates the workflow database, and prints a random password for the first local account, **admin**, to the terminal. Save it and open **http://127.0.0.1:8000**. Subsequent launches use the same accounts. With an existing installation of the package, `screening bootstrap` performs the same first-account setup. The setup command only creates an account in an empty account store.

Sign in as admin, then use **Admin → Users and case approval → Create an account** for each person. Use separate named accounts for the analyst and reviewer. Choose the relevant role and enter a password of 15–256 characters. **Change account access** changes a role or disables an account and signs that user out of all sessions. The administrator cannot disable or demote their own account.

| Capability | Analyst | Reviewer | Admin | Read-only auditor |
|---|:---:|:---:|:---:|:---:|
| View prior searches, queues, cases and evidence reports | Yes | Yes | Yes | Yes |
| Screen, assign, open cases, propose decisions and suppress final false positives | Yes | Yes | Yes | |
| Approve or return another person's proposal, complete escalation follow-up | | Yes | Yes | |
| View and filter the audit log | | | Yes | Yes |
| Manage access, approval settings and threshold policies | | | Yes | |

The queue is shared across the local review team. Assignment records ownership for routing. Roles control access. Report downloads made by an auditor are logged as system evidence of the download.

## Analyst and reviewer tasks

1. **Screen.** Enter a name or batch of names. Supply the customer system's stable **Customer reference** if the customer may need a suppression. Every valid completed screening has a search ID, including zero-referral results. Each referred provider record gets an alert. Batch searches use the identity of the person who starts the batch.
2. **Review evidence.** Select the alert link in single or batch results, or open the listed name in **Review queue**. Inspect the winning alias, score, corroboration, customer reference, provider identity and source version. **View full search evidence** opens the stored search and algorithm breakdown.
3. **Open and decide.** Select **Open case**. A shared strong identifier can link several open alerts from the same search into one case. Follow each provider record link to check the evidence before deciding. All members share the decision, assignment and approval. Existing separate cases keep their original history. Choose **True match**, **False positive** or **Escalate**, enter a reason, then save. Opening an unassigned case assigns it to the opener. **Change assignment** lets the team route work to another active staff member.
4. **Approve.** Four-eyes review is on by default. The setting at case opening remains pinned to that case. A different Reviewer or Admin signs in, opens the proposal and selects **Approve decision**, or **Return to analyst** with a reason. The original proposal and any returned proposals stay in the audit history. With four-eyes off, the analyst's submitted decision is immediately final. An approved escalation, or a single-review escalation when permitted, stays in **Reviewer work** until a reviewer records its follow-up outcome. External notifications are outside the local workflow.
5. **Suppress a repeat false positive.** From a final false-positive case with a customer reference, expand **Suppress repeat referrals**, enter a reason and future expiry, and save. The UI uses midnight UTC at the beginning of the selected date. The API also accepts an offset-aware timestamp. The rule applies only to that exact customer reference, provider and record ID. Another customer with the same name, or another record sharing the same name, gets its own alert.
6. **Retrieve evidence.** Open **Search history** or a case. **Download PDF** and **Download Excel** use stored comparison evidence and the decision history at export. The PDF opens with a review summary. The workbook contains Summary and Evidence sheets. **Previously generated reports** retrieves the exact original bytes of an earlier export, including a proposal exported before approval.
7. **Audit.** In **Audit log**, filter by username, event or reference. **Show details** reveals the saved event. Search, alert, assignment, decision, approval, return, escalation follow-up, policy, suppression, access change and export events carry a UTC timestamp and actor.

The queue shows counts by state and a filtered total. Filters support minimum age in whole days, minimum score, entity type, provider or list source, assignee and status. Active work includes new alerts, open cases, pending approvals and escalations. Suppressed referrals are visible under **Suppressed** or **All statuses**. Raw match scores and the historical threshold remain visible.

## Suppression lifecycle

The customer signature includes the submitted identity fields. The provider record signature includes its normalized names, aliases, entity type, dates, countries, identifiers, topics and listing details. Whitespace, case, list order and the record URL are excluded from material changes. A new source version with identical identity/listing fields keeps the suppression. Missing or added customer information can re-open review. This is deliberately conservative.

On a subsequent screen, the app checks the customer signature, expiry and matching record before suppressing. While running, the worker also checks expiry and changed index generations in groups of 32, every 15 seconds. A rule that expires or loses its record match is ended permanently. For the same active provider, the worker re-screens the saved customer under the current version of the original appetite and raises new alerts for current referrals. An unlisted record need not give rise to another alert. Switching providers never applies a rule to a different provider. After downtime, checks resume at startup. These checks cover active suppression rules only.

## Download and API provenance

Reports record submitted fields, stamped search or import time, search analyst, data release, policy, thresholds, scores, matched aliases, rules, metrics, secondary evidence, decision, comments and decision/approval times. A report requested after a list refresh or policy change still uses the historical search result. A subsequent decision can create another report version. The archive keeps earlier versions. Workbook values originating as text remain text, including formula-like inputs.

Programmatic clients sign in with a form POST to `/login` and retain its session cookie. UI and JSON actions enforce the same permissions. `/openapi.json` describes the request models. The local edition does not provide a service-account token flow.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/search` | Returns a search ID and each referral's alert ID and initial review state. |
| GET | `/api/v1/queue` | Counts and paginated alerts. Query parameters include state, score, age, kind, source, assignee and p. |
| GET | `/api/v1/alerts/{id}` | Saved evidence and current case metadata. |
| POST | `/api/v1/alerts/{id}/{operation}` | open, assign, decision, approve, return, suppress or followup. Send an empty JSON object for open or approve. |
| GET | `/api/v1/audit` | Filter by action, actor and subject. Pass the returned next_before value as before to page backward. |
| GET | `/reports/{search\|case}/{id}/{pdf\|xlsx}` | Download a report. Content-Location identifies its archived version. |
| GET | `/reports/archive/{id}` | Retrieve an archived report unchanged. |

## Upgrade and local controls

For an upgrade using an existing store, stop the old app, back up its data directory and point `SCREENING_HOME` at that directory before starting the new release. Startup rebuilds retrieval keys from the same stored source records. It imports available completed Phase 2 batch results into history and creates their alerts once. It labels the previously unrecorded actor **Legacy (unknown)** and timestamps the evidence import. The original result bytes remain intact. Pending batch rows resume on their pinned source and policy using the new engine. Earlier single searches that were never saved cannot be recovered.

Passwords use Argon2id with individual salts. The database stores session-token digests and an eight-hour expiry. Session cookies are HttpOnly and SameSite=Strict. Set `FOLIO_SECURE_COOKIE=1` when serving over HTTPS. Five failed password attempts for a known account trigger a five-minute account delay. Login, logout and account changes are audited. [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) · [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html)

SQLite transactions link each result, alert and audit event. Database triggers reject edits, deletes and conflicting replacements of audit rows. A person with direct filesystem and database-administrator access can alter the database or its triggers. This edition stores personal data, case comments and report files in ordinary local SQLite. OS access controls and the operator's storage protections apply. See the [deployment guide](deployment.md) for PostgreSQL, OIDC, encrypted storage and the optional signed audit checkpoint.
