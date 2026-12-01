# Frozen Arabic–Latin personal names

48 fictional query/target pairs across 24 independent targets. Each direction has 12 positives and 12 plausible negatives. Each target appears in a single direction. The labels identify fictional people. Short transliterations are often ambiguous.

Freeze before any code change. Compare target IDs, all query names and target names with the historical development, seen and Phase 2.1 frozen data. Record and review exact and close keys before scoring. Use the accepted engine as baseline. Develop only with other examples. Lock the candidate revision before evaluating. Screen end to end once per revision against these same 24 records, with standard-1 (82 for people), including retrieval misses. Report overall and directional TP/FP/FN/TN, precision and recall. No holdout-driven follow-up edits.

The overlap check compared canonical and near-equal full names (ratio ≥86), known aliases, query forms and IDs. It flagged zero names or IDs across all three older splits. This check cannot prove identity equivalence across every transcription. No frozen pair contains a DOB or document number.

The baseline is aa8c20c and the locked matcher is fc53af6. The evaluation included blocking and referral. Both revisions used the same 24 reference records. Counts below are TP / FP / FN / TN.

| Direction | Before | After | Recall | Precision |
|---|---|---|---|---|
| Arabic query, Latin record | 1 / 0 / 11 / 12 | 12 / 0 / 0 / 12 | 8.3% → 100% | 100% → 100% |
| Latin query, Arabic record | 1 / 0 / 11 / 12 | 11 / 0 / 1 / 12 | 8.3% → 91.7% | 100% → 100% |
| Both | 2 / 0 / 22 / 24 | 23 / 0 / 1 / 24 | 8.3% → 95.8% | 100% → 100% |

Precision is based on only two baseline referrals and 23 release referrals. The fictional set is balanced and small. These figures measure this specific cross-script challenge. The 168-pair Phase 2.1 result remains the published evidence for the prior release. Use before.jsonl and after.jsonl to inspect this comparison without rescoring.
