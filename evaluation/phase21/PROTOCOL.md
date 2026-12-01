# Phase 2.1 frozen evaluation

Frozen on 2026-12-01 before inspecting development errors, changing the matcher or scoring these pairs. This checkpoint contains evaluation inputs only. All identities, affiliations and labels are fictional. None of the records represents a listed party.

## Inputs and labels

The 168 labelled pairs reference 84 candidate identities. Each identity has one query for that identity and one query for a different identity. Candidate IDs group related queries. The records file supplies the candidate names, strong aliases and optional secondary fields. The pairs file supplies the query, family, correct candidate reference and expected referral. For a negative example the reference identifies the candidate that should be rejected. Empty vessel names with an IMO number mean identifier-only screening.

Some negative examples have plausible spelling differences or omit a distinguishing middle name. Their labels encode fictional identities. An analyst could reasonably refer some of them on the available evidence. This challenge set measures the cost of that ambiguity. Its deliberately balanced prevalence and repeated perturbation patterns do not estimate positive predictive value on a corporate customer list.

The 11 families cover abbreviations (20 pairs), lineage (16), West African surnames (20), Arabic script (16), common given name and surname (16), Arabic legal forms (20), English/French legal forms (12), former vessel names (12), IMO-only queries (12), passport corroboration (12) and punctuation in compound organisation names (12).

## Evaluation procedure

1. Verify both SHA-256 digests. Check that all pairs resolve to a record. Compare the frozen identities, aliases and query identities against the accepted development and seen splits for duplicate identities before scoring. Record any overlap and its impact. Do not quietly replace overlapping examples or exclude difficult cases.
2. Use only the accepted development split for matching decisions. Do not use these records, queries, labels or their token counts to design rules, regression tests, weights, thresholds or abbreviation dictionaries. Corpus-frequency weights may be built from the candidate index in each evaluation run using the same procedure as live screening.
3. Lock the baseline to the accepted v0.2.0 tag. Lock the proposed matcher commit and standard-1 policy before the final run. Score each pair once per revision in the final comparison. Use the same records and policy for both revisions. Treat a missing candidate as a non-referral in end-to-end measurements. If reporting direct pair scores, label those figures separately. Cache scores and retrieval decisions for report generation.
4. Report TP, FP, FN, TN, precision, recall and F1 overall and by entity type and family. Show denominators. Report undefined rates as undefined. Derive the fixed sweep at 60, 65, 70, 75, 80, 85, 90 and 95 from the cached results using inclusive cutoffs. Also report the standard-1 per-type operating point. Keep the previous held-out split labelled “seen”. Do not select a release threshold from either held-out report.
5. After the comparison, treat this set as seen for future development. Any further tuning requires a fresh holdout for another independent evaluation.

## Reproduce the integrity check on Windows

From the repository root in PowerShell, compare the two hashes with SHA256SUMS.

```powershell
Get-FileHash evaluation/phase21/records.jsonl, evaluation/phase21/pairs.jsonl -Algorithm SHA256
```

## Linkage review before scoring

The baseline tag is 1c32d0d. The frozen digests match the separate freeze commit f905ff6. The audit in ../check_phase21_overlap.py compares every candidate name, ordinary/weak/former alias, and submitted name against each historical split. It compares entity type plus sorted, transliterated tokens with selected spelling variants folded, typed identifier numbers independent of issuer, and record IDs. It flags same-kind name keys with character similarity of at least 88 for manual inspection. This is an identity-linkage check, independent of the screening score.

One short name key appears in development. H21-037 is Mohamed Mady Camara, born in 1980. FICT-043 is Mohamed Marven Kamara, recorded birth year 1970. Their short queries share a name pattern. No target identity or typed number was found to cross splits. The seen split had no flagged names. These checks cannot establish real-world identity. Keep all 168 pairs in the main results and show a sensitivity row omitting both queries for H21-037. Treat a query rejected at input validation as a non-referral, and count rejections separately. Report the name-bearing subset separately if input support differs across revisions.
