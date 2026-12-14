# What the screening tests show

**Folio 1.0 reproduced the previous release's results on all 664 fictional comparisons.** The deployment and review changes left the recorded matching results unchanged. We can use this check to detect a software regression. It cannot measure how often a real institution would miss a sanctioned person.

## What changed when the matcher was developed

The strongest evidence comes from the first use of each reserved set. The team fixed the example pairs in Git before changing the matching rules.

- **Phase 2.1** reserved 168 pairs at `5a584d3`. Of 84 true matches, the old engine found 46 and the revised engine found 77. Recall rose from **54.8% to 91.7%**. Precision rose from **66.7% to 78.6%**. The revised engine missed seven true matches. Six involved Arabic personal names across scripts. [Original comparison](phase21-evaluation.md)
- **Phase 3** reserved a separate 48-pair Arabic challenge at `094699f`. The prior engine found 2 of 24 true matches. The updated engine found 23 of 24. Neither version referred any of the 24 different identities. One additional miss would move recall by more than four percentage points in this sample. [Cross-script protocol](../evaluation/phase3/README.md)

## Current release replay

Recall is the share of true matches found. Precision is the share of referrals that were true matches. An incorrect referral consumes investigator time. A missed match may never reach an investigator.

| Set | Pairs | True matches found | False referrals | Misses | Correct exclusions | Recall | Precision | Changed traces |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 1 examples | 56 | 33 | 0 | 0 | 23 | 100% | 100% | 0 |
| Phase 2 development | 224 | 117 | 5 | 0 | 102 | 100% | 95.9% | 0 |
| Phase 2 seen test | 168 | 84 | 5 | 0 | 79 | 100% | 94.4% | 0 |
| Phase 2.1 frozen, now seen | 168 | 83 | 22 | 1 | 62 | 98.8% | 79.0% | 0 |
| Phase 3 Arabic, now seen | 48 | 23 | 0 | 1 | 24 | 95.8% | 100% | 0 |

All five sets are now known to the developers. For example, the 83 matches found in the Phase 2.1 replay reflect later work on Arabic names. Use the original 77 of 84 when describing that phase's first evaluation. Development and seen results serve as checks of known behaviour.

The Phase 2.1 replay sent 105 pairs to review. Of those, 22 involved different identities. Real customer populations can contain far fewer true matches than these deliberately balanced examples. Even a similar rate of false alarms could leave analysts with a much lower share of correct referrals.

## Limits and reproduction

The examples are synthetic. Individual name families have small samples. Candidate limits, missing identifiers and incomplete lists can change results. The sets do not measure current sanctions coverage, live yente retrieval, commercial vendor quality or a compliance team's decisions. Before operational use, validate against independently labelled and appropriately authorised cases, examine misses by language and entity type, and measure the review workload at the intended cutoffs.

Run `python evaluation/regression_guard.py --baseline v0.4.0` in the installed environment with Git history available. The guard rebuilds the fixture indexes and compares labelled scores and referrals under the original standard thresholds with `638eb74`. The Arabic protocol stores scores for referrals only. It treats all other scores as missing. This comparison does not cover changes in unrecorded candidate ranks or explanation text.

[Matcher rules](matching.md) · [Earlier regression record](phase4-verification.md) · [Family and threshold tables](phase21-evaluation.md)
