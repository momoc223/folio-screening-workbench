# Changelog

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
