# Matching and source coverage

## Import and candidate retrieval

The normalized record carries the source ID and URL, primary name, ordinary/previous names, weak aliases, original entity type group, dates of birth, countries and their relationship to the subject, genders, typed identifiers, topics, and list/programme/date evidence. PEP level and adverse media may be unknown. The nested export retains more structure than the simple CSV. The CSV importer recognises explicitly prefixed IMO identifiers. It leaves untyped numbers unclassified and treats country values as associations. A source first-seen date cannot establish a listing date.

Refresh reads the selected collection's release manifest, downloads its named export, verifies the publisher's checksum and byte length, then builds the index under a writer lock. A SQLite integrity check precedes atomic activation. The active and most recent previous generation remain available. Failed downloads or malformed rows leave active readers on their existing index. Unchanged releases skip download when format, collection and index version agree.

People, organisations, companies, vessels and generic legal entities are searchable. Generic legal entities remain ambiguous and enter both person and organisation searches. Other source schemas appear in the excluded counts. The local provider contract returns candidates, retrieval limits and snapshot metadata. Phase 1 has no network matching adapter.

The engine takes the union of indexed identifiers, order-independent exact names, ranked tokens/phonetics, and up to six of the rarest available query trigrams. The name lanes retain up to 100 rows each, with a visible truncation notice. Typed identifier lookup has an independent lane. The scoring phase evaluates every alias on each retrieved candidate until an unbeatable name result is found. Retrieval can miss a record with no intersecting keys. Numeric scores only describe evaluated candidates.

## Name and identifier evidence

Comparison forms apply Unicode decomposition, accent/case folding, punctuation handling, and controlled transliteration. Person titles and trailing company forms have separate rules. The original strings remain available. Arabic conversion combines a small named-variant dictionary with a general transliteration fallback. Unvowelled Arabic, short names and regional spellings can remain ambiguous. Metaphone is a supporting, Latin-oriented signal. Ould, Ag and other particles remain in the comparison form.

| Metric | Baseline weight |
|---|---:|
| Jaro-Winkler | 23% |
| Damerau-Levenshtein | 17% |
| Token-sort ratio | 38% |
| Token-set ratio | 12% |
| Phonetic agreement | 6% |
| Partial ratio | 4% |

Identical multisets of comparison tokens score 100, including a reordered name. A single-token partial match caps at 68. Differing particle sets cap at 87, and compatible initials can receive a floor of 73. Source-designated weak aliases cap at 75 before corroboration. Explanations show which rule applied. These overrides account for differences between the weighted sum and the displayed name score.

| Secondary evidence | Treatment |
|---|---|
| DOB | Full date agreement +9, compatible partial date +4, conflicting dates −20. All reported dates are compared. |
| Country | Typed nationality, jurisdiction or flag agreement +4, difference −4. A generic country association adds at most 1 point and carries no difference penalty. |
| Gender | Agreement +2, difference −5. |
| IMO / issuer-qualified ID | Exact IMO or same typed number and confirmed same issuer raises the score to at least 97. Issuer-unconfirmed exact number adds 12. Comparable conflicting identifiers subtract 27. Different known issuers are excluded from comparison. |
| Missing values | Neutral. Displayed evidence identifies fields actually compared. |

Final scores are bounded to 0–100 and rounded to one decimal. The initial standard-1 policy refers individuals at 82, organisations at 85 and vessels at 85. Values are identity-similarity scores. They do not quantify legal exposure, sanctions severity, or the probability that two people are identical. Listings and PEP topics come from source evidence. The project does not derive sanctions status from a name or nationality.

The project retains provider source and dataset identifiers. An operator performing a real review needs current source information, adequate source coverage and institution-specific policy. Corpus language mix, customer population and referral costs affect appropriate thresholds.

[OpenSanctions supported formats](https://www.opensanctions.org/docs/bulk/formats/) · [Sanctions collection manifest](https://data.opensanctions.org/datasets/latest/sanctions/index.json)
