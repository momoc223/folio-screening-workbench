# Changelog

## Unreleased

- Preserve the original bytes of archived evaluation fixtures when comparing older releases on Windows. The guard still checks every fixture byte for byte.
- Verify that the selected matcher file was actually loaded even when Windows gives the temporary directory a short path.

## 1.0.0 · Deployment and final review · 2026-12-14

- Consolidated administration, distinguished demo data and vendor mocks, clarified missing dates and added a [five-screen walkthrough](docs/media/folio-demo.gif).
- Linked eligible strong-identifier alerts to a shared case and decision while retaining separate evidence, suppression scope and audit entries.
- Added PostgreSQL migrations and restricted application grants, Compose services, a TLS reverse proxy, readiness checks and paired backup and restore tooling. The SQLite demo still starts with one command.
- Hardened sign-in, sessions, provider secrets and browser controls. Added OIDC with a local test provider, configurable cleanup of transient data and optional offline signed audit checkpoints.
- Added Windows and Ubuntu CI jobs, [deployment and recovery instructions](docs/deployment.md), a [security review](docs/security.md), a [one-page portfolio summary](docs/portfolio.pdf) and a [five-set evaluation](docs/evaluation.md). All 664 comparisons reproduced v0.4.0.

## 0.4.0 · Providers, trade and monitoring · 2026-12-01

- Formatted analyst-facing timestamps in UTC and added the customer reference and submitted name to the queue. Historical reports, exports and audit details retain their timestamp precision.
- Added yente and three explicit commercial mock adapters, provider checks, per-provider scoring and strong-identifier groups. Partial outcomes remain visible in single search, batch, exports and evidence reports.
- Added transaction screening for seven roles with sourced jurisdiction and goods rules, linked party alerts and immutable search snapshots.
- Added customer lists, automatic re-screening on local refresh, durable per-customer checkpoints and duplicate suppression for unchanged hits.
- Added a regression guard for all prior labelled datasets, adapter contract tests, browser walkthroughs and the [Phase 4 verification report](docs/phase4-verification.md).

## 0.3.0 · Review and evidence · 2026-12-01

- Added a separately frozen Arabic–Latin challenge, identity overlap review and indexed cross-script consonant comparison for personal names.
- Added named local roles, session authentication, user access administration and attributed policy changes.
- Saved single and batch evidence, alerts and audit events in one transaction. Added a filterable review queue, assignment, comments, dispositions, returns, independent approval and escalation follow-up.
- Added expiring customer–record suppressions with material-change checks and automatic re-screening for active rules.
- Added PDF and Excel search/case reports with archived versions, an auditor log and a migration for earlier saved batch results.
- Added the [review guide](docs/review-and-evidence.md), browser screenshots, GIF, MP4 and [verification notes](docs/phase3-verification.md).

## 0.2.1 · Phase 2.1 · 2026-12-01

- Improved recall for Arabic company forms, person-name spelling variants, abbreviations and omitted lineage. Different explicit lineage markers, uncommon tokens and secondary evidence help distinguish plausible near-misses.
- Rebuilt local comparison keys from the existing source snapshot and added genuine IMO-only input in the UI, REST API and batches.
- Standardised displayed scores and singular/plural row counts. Updated the single-search and batch walkthroughs.
- Froze 168 fictional pairs, reviewed cross-split identity linkage and compared locked revisions at the original standard policy. The release includes the pair-level score cache and a replayable evaluation report.
- See the [release review](docs/phase21-review.md) for the remaining misses and false referrals.

## 0.2.0 · Phase 2 · 2026-11-26

- Added CSV/XLSX templates, column mapping, invalid-row preview and explicit screening of valid rows.
- Added a persistent background queue, per-row transactions, generation pinning, progress, filtered result exports and historical row explanations.
- Added credential-protected, immutable policy versions with authored reasons and effective times. Single and batch searches use the same effective policy resolver.
- Expanded evaluation to 392 labelled pairs with identity-grouped development and held-out splits. Added per-family/type metrics and a descriptive cutoff sweep.
- Added a reproducible 10,000-row real-index benchmark, process-crash recovery tests, export safety checks and a browser walkthrough with updated screenshots and GIF.

## 0.1.1 · Phase 1 UI review

- Licensed the code under MIT and clarified the independent project and dataset terms.
- Split input, results and coverage into task-focused pages. Added field hints, linked validation errors and a keyboard-focused error summary.
- Put name, score, decision status and list type in each results row. Preserved source evidence and scoring detail behind an expandable explanation.
- Made example searches submit directly. Infer the document type from the entity and keep submitted details available for editing via POST.
- Added regression and browser accessibility checks, before/after captures and an updated demo GIF. See [the review report](docs/ui-review.md).

## 0.1.0 · Phase 1 · 2026-11-25

- Added a local screening desk, normalized provider contract, REST API, OpenAPI schema and index-health endpoint.
- Added checksum-verified OpenSanctions sanctions refresh, optional broader default collection, manual import, scheduled worker and atomic SQLite index activation.
- Added multilingual comparison forms, exact and fuzzy retrieval lanes, alias explanations and typed secondary-identifier scoring.
- Included ambiguous legal entities in both individual and organisation searches. Unsupported schemas are counted on the coverage page.
- Added twelve fictional records, a labelled multilingual evaluation, regression tests, a reproducible HTTP benchmark and GitHub Actions configuration.
- Captured two application screenshots and a short walkthrough GIF from the fictional dataset.
- Deferred hash chaining, legal hold, SAML brokerage and retention-locked evidence storage to Phase 5 stretch scope. Basic append-only audit remains in Phase 3.
