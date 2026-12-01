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

### How engine 1.1 reads names

- **Company forms.** The matcher removes recognised Arabic legal designators at the beginning or end of an organisation name before transliterating it. This covers شركة, مؤسسة, ذ.م.م, ش.م.م, مساهمة and ذات مسؤولية محدودة. It also recognises spellings such as *sharikat* and *mu’assasat* and trailing forms such as *joint stock company*, *SARL* and *société anonyme*. This keeps a legal description from overwhelming a short business name. Internal business words survive. Two distinct businesses can still share the same remaining name.
- **Personal spellings.** Mohd and related full spellings compare as Muhammad. Djalo, Jallow and Diallo share a comparison token, as do Camara/Kamara and Coulibaly/Kulibali. The source spelling and matched alias appear beside the comparison forms. These equivalences identify candidates for review and can increase referrals between different people.
- **Initials and abbreviations.** A leading M. now remains available as an initial. After pairing exact tokens, the matcher can pair an initial with a longer word, or *Abd.* with a longer name beginning with *Abd*. This works across reordered names. The rule needs equal token counts, compatible remaining tokens and at least one shared full token of three or more letters outside the particle list. It gives a compatible name at least 86 points. An exact shared surname and a birth date may therefore bring an abbreviated record into review.
- **Lineage.** Bin, ibn and ben share one token. Wuld and Ould share another. Ag remains distinct. When both names give explicit, different lineage markers, the name score is capped at 76. When lineage is omitted and at least two other name tokens agree exactly, the score falls in the 84–90 range. Secondary evidence still applies. This lets an omission reach review without treating it as an exact name.
- **Common names and uncommon tokens.** For people, frequency counts come from the active candidate index. Each record counts once per token even when several aliases contain it. Less frequent submitted tokens carry more evidence. Muhammad and the configured common regional surnames have a low maximum weight, even on small indexes. A short form containing Muhammad that omits a listed token and shares only relatively common tokens is capped at 78. When two names share Muhammad and another token but their one remaining token on each side has less than 75% edit similarity, the cap is 79. Otherwise, an unmatched token can reduce the score when it is rarer than the shared tokens. The explanation gives the token and deduction. Missing or misspelt tokens can look rare. Frequency reflects the indexed records, and recorded aliases affect those counts.
- **Exact, partial and weak names.** A reordered exact multiset of nonempty comparison tokens scores 100. A single-token name compared with a longer name is capped at 68. A provider-designated weak alias is capped at 75 before secondary evidence. Both single and batch results show the winning alias and applied rule. Identical names without distinguishing information can still refer two different subjects.

The six metrics above provide the starting score. The named rule modifies that score, and the secondary fields below modify it again. An IMO-only query starts with zero name points and can reach 97 through the independent typed-identifier lookup. An empty or unrecognised organisation name offers no name evidence.

| Secondary evidence | Treatment |
|---|---|
| DOB | Full date agreement +12, compatible partial date +6, conflicting dates −20. All reported dates are compared. |
| Country | Typed nationality, jurisdiction or flag agreement +4, difference −4. A generic country association adds at most 1 point and carries no difference penalty. |
| Gender | Agreement +2, difference −5. |
| IMO / issuer-qualified ID | Exact IMO or same typed number and confirmed same issuer raises the score to at least 97. Issuer-unconfirmed exact number adds 12. Comparable conflicting identifiers subtract 27. Different known issuers are excluded from comparison. |
| Missing values | Neutral. Displayed evidence identifies fields actually compared. |

Final scores are bounded to 0–100 and rounded to one decimal. The initial standard-1 policy refers individuals at 82, organisations at 85 and vessels at 85. Values are identity-similarity scores. They do not quantify legal exposure, sanctions severity, or the probability that two people are identical. Listings and PEP topics come from source evidence. The project does not derive sanctions status from a name or nationality.

The project retains provider source and dataset identifiers. An operator performing a real review needs current source information, adequate source coverage and institution-specific policy. Corpus language mix, customer population and referral costs affect appropriate thresholds.

[OpenSanctions supported formats](https://www.opensanctions.org/docs/bulk/formats/) · [Sanctions collection manifest](https://data.opensanctions.org/datasets/latest/sanctions/index.json)

Engine 1.2 adds a separate retrieval lane for personal names. It maps Arabic letters and common Latin digraphs to consonants, standardises articles and Abd compounds, and preserves lineage markers. Equal sets of ordered-within-word consonants across scripts can lift a name to 88 when at least two substantive tokens survive. The name rule displays the comparison. Weak-alias and secondary-identifier rules still apply. Vowels can distinguish people, so consonant agreement warrants review. See the [cross-script challenge](../evaluation/phase3/README.md).
