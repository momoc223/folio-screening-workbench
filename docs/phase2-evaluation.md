# Phase 2 matching evaluation

The fixed standard-1 policy referred **60 of 84 held-out positive pairs**. Sixteen of 84 held-out negatives crossed the cutoff. All 84 positives appeared in the candidate pool, so the 24 false negatives occurred during scoring or thresholding. Held-out precision was **78.95%**, recall **71.43%**, and F1 **0.7500**.

The corpus contains **392 explicitly labelled fictional pairs** and 68 reference records. Development contains the 56 original pairs and 168 new pairs. The held-out split contains 168 new pairs. Each independently constructed identity, its variants and its nominated negative comparisons belong to a single split. The evaluator checks group IDs, target IDs and submitted names for cross-split reuse. The index contains all reference records, as in deployment. Legacy fixtures stay together in development.

Name-family groups contain deliberately generated stress cases. Every new family contributes just 12 held-out pairs, six positive and six negative. Treat family metrics as diagnostics. They do not establish real-world precision, recall, or the suitability of a production threshold. The 50% positive share in the test split is artificial. A false-positive label applies to the nominated fictional pair and does not label every other candidate.

**Largest observed gaps.** English and French legal-form families referred all six held-out positives each. Arabic legal forms referred zero of six. The lineage-particle family produced three false referrals and two misses. The original three abbreviated-name misses and one Ould/Ag false referral were reproduced on the development subset. Scoring and cutoffs were frozen before held-out evaluation; no model or policy adjustment was made in response to these results.

## Results

Standard-1 uses 82 for people and 85 for organisations and vessels. The numeric policies below are descriptive sweeps applying one common threshold to all three entity types. An em dash denotes undefined precision because the scorer referred no pair in that subgroup.

| Split | Group | Policy | Pairs | TP | FP | FN | TN | Precision | Recall | F1 |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| development | All | standard-1 | 224 | 92 | 13 | 25 | 94 | 0.8762 | 0.7863 | 0.8288 |
| development | Organization | standard-1 | 43 | 15 | 0 | 7 | 21 | 1.0 | 0.6818 | 0.8108 |
| development | Person | standard-1 | 162 | 67 | 11 | 18 | 66 | 0.859 | 0.7882 | 0.8221 |
| development | Vessel | standard-1 | 19 | 10 | 2 | 0 | 7 | 0.8333 | 1.0 | 0.9091 |
| development | Arabic legal suffixes | standard-1 | 12 | 0 | 0 | 6 | 6 | — | 0.0 | 0.0 |
| development | Arabic script and transliteration | standard-1 | 12 | 4 | 2 | 2 | 4 | 0.6667 | 0.6667 | 0.6667 |
| development | Camara/Kamara | standard-1 | 12 | 4 | 0 | 2 | 6 | 1.0 | 0.6667 | 0.8 |
| development | Common Mohamed surnames | standard-1 | 12 | 3 | 2 | 3 | 4 | 0.6 | 0.5 | 0.5455 |
| development | Coulibaly/Kulibali | standard-1 | 12 | 4 | 2 | 2 | 4 | 0.6667 | 0.6667 | 0.6667 |
| development | Diallo/Jallow | standard-1 | 12 | 2 | 0 | 4 | 6 | 1.0 | 0.3333 | 0.5 |
| development | Diarra | standard-1 | 12 | 4 | 0 | 2 | 6 | 1.0 | 0.6667 | 0.8 |
| development | English legal suffixes | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| development | French legal suffixes | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| development | Keïta/Keita | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| development | Lineage particles | standard-1 | 12 | 5 | 4 | 1 | 2 | 0.5556 | 0.8333 | 0.6667 |
| development | Phase 1 regression | standard-1 | 56 | 30 | 1 | 3 | 22 | 0.9677 | 0.9091 | 0.9375 |
| development | Touré/Toure | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| development | Traoré/Traore | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| development | Vessel former names and IMO | standard-1 | 12 | 6 | 2 | 0 | 4 | 0.75 | 1.0 | 0.8571 |
| development | All | 70 | 224 | 110 | 85 | 7 | 22 | 0.5641 | 0.9402 | 0.7051 |
| development | All | 75 | 224 | 102 | 73 | 15 | 34 | 0.5829 | 0.8718 | 0.6986 |
| development | All | 80 | 224 | 95 | 53 | 22 | 54 | 0.6419 | 0.812 | 0.717 |
| development | All | 85 | 224 | 84 | 8 | 33 | 99 | 0.913 | 0.7179 | 0.8038 |
| development | All | 90 | 224 | 76 | 2 | 41 | 105 | 0.9744 | 0.6496 | 0.7795 |
| development | All | 95 | 224 | 74 | 1 | 43 | 106 | 0.9867 | 0.6325 | 0.7708 |
| test | All | standard-1 | 168 | 60 | 16 | 24 | 68 | 0.7895 | 0.7143 | 0.75 |
| test | Organization | standard-1 | 36 | 12 | 0 | 6 | 18 | 1.0 | 0.6667 | 0.8 |
| test | Person | standard-1 | 120 | 42 | 14 | 18 | 46 | 0.75 | 0.7 | 0.7241 |
| test | Vessel | standard-1 | 12 | 6 | 2 | 0 | 4 | 0.75 | 1.0 | 0.8571 |
| test | Arabic legal suffixes | standard-1 | 12 | 0 | 0 | 6 | 6 | — | 0.0 | 0.0 |
| test | Arabic script and transliteration | standard-1 | 12 | 4 | 3 | 2 | 3 | 0.5714 | 0.6667 | 0.6154 |
| test | Camara/Kamara | standard-1 | 12 | 3 | 1 | 3 | 5 | 0.75 | 0.5 | 0.6 |
| test | Common Mohamed surnames | standard-1 | 12 | 3 | 2 | 3 | 4 | 0.6 | 0.5 | 0.5455 |
| test | Coulibaly/Kulibali | standard-1 | 12 | 3 | 2 | 3 | 4 | 0.6 | 0.5 | 0.5455 |
| test | Diallo/Jallow | standard-1 | 12 | 3 | 1 | 3 | 5 | 0.75 | 0.5 | 0.6 |
| test | Diarra | standard-1 | 12 | 4 | 1 | 2 | 5 | 0.8 | 0.6667 | 0.7273 |
| test | English legal suffixes | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| test | French legal suffixes | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| test | Keïta/Keita | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| test | Lineage particles | standard-1 | 12 | 4 | 3 | 2 | 3 | 0.5714 | 0.6667 | 0.6154 |
| test | Touré/Toure | standard-1 | 12 | 6 | 0 | 0 | 6 | 1.0 | 1.0 | 1.0 |
| test | Traoré/Traore | standard-1 | 12 | 6 | 1 | 0 | 5 | 0.8571 | 1.0 | 0.9231 |
| test | Vessel former names and IMO | standard-1 | 12 | 6 | 2 | 0 | 4 | 0.75 | 1.0 | 0.8571 |
| test | All | 70 | 168 | 75 | 74 | 9 | 10 | 0.5034 | 0.8929 | 0.6438 |
| test | All | 75 | 168 | 69 | 62 | 15 | 22 | 0.5267 | 0.8214 | 0.6419 |
| test | All | 80 | 168 | 62 | 47 | 22 | 37 | 0.5688 | 0.7381 | 0.6425 |
| test | All | 85 | 168 | 52 | 6 | 32 | 78 | 0.8966 | 0.619 | 0.7324 |
| test | All | 90 | 168 | 47 | 1 | 37 | 83 | 0.9792 | 0.5595 | 0.7121 |
| test | All | 95 | 168 | 46 | 1 | 38 | 83 | 0.9787 | 0.5476 | 0.7023 |

[Fixed evaluation protocol](../evaluation/phase2_protocol.md) · [Labelled pairs](../evaluation/phase2_pairs.jsonl) · [Reference records](../evaluation/phase2_targets.jsonl) · [Machine-readable metrics](phase2-metrics.json)
