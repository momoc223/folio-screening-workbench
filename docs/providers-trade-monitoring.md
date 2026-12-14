# Providers, trade screening and customer monitoring

## Select a provider

On **Screen a name**, choose providers before submitting. On a batch, choose them on the valid-row preview. The default is the local index. Each result retains the provider record ID, release information available at query time, and the local engine's explanation. The ledger links records sharing a checksum-valid IMO or a typed passport/registration number with the same known issuing country. Opening any eligible alert creates one shared case for unambiguous open members of that search. The decision and assignment apply to the group. Each source retains its alert, evidence, suppression scope and audit events. Records that bridge conflicting groups stay separate. A name or an issuerless number cannot link records.

Read the completion count before clearing a search. A service can fail even if another returns zero referrals. Search evidence lists each failed provider. In batch results, **Incomplete coverage** includes affected rows even when another provider referred a match. Incomplete rows with zero referrals are excluded from **Not referred**. CSV/XLSX exports include provider outcomes, the capture time in ISO format and the source for each hit. To repeat an incomplete check, submit another search or upload the affected rows. Both attempts remain in history.

### Load a local collection

For the first launch, follow the [demo instructions](../README.md#run-locally). Use a second PowerShell terminal from the same project folder. Choose one command below. Stop a watcher with Ctrl+C.

```powershell
.\.venv\Scripts\screening.exe refresh
.\.venv\Scripts\screening.exe refresh --collection default
.\.venv\Scripts\screening.exe refresh --format csv
.\.venv\Scripts\screening.exe watch --hours 24 --collection sanctions
```

The default collection setting is `sanctions`. Select `default` for broader coverage including PEPs. Set `SCREENING_COLLECTION` consistently on the watcher and app. The JSON export preserves more evidence than the simplified CSV. Refresh checks the manifest, size and checksum, builds an index and switches generations. Reserve room for the next generation and pinned batch indexes. Check the release, excluded records and dates in **Admin → Data coverage**. See [Compose operations](deployment.md) for a deployment.

OpenSanctions bulk data is free for non-commercial use. Commercial use requires a licence. Confirm hosted service terms and data-transfer approval before enabling external queries. [OpenSanctions terms](https://www.opensanctions.org/docs/commercial/exemption/)

### Configure the adapters

An administrator can see the connection state under **Admin → Provider settings**. The released application reads credentials from the process environment. Supply secrets through the service launcher or your secrets manager. No password or API key field is saved in the workbench database.

| Adapter key | Local setup | Evidence and status |
|---|---|---|
| `local` | The included index works at first launch. Use the existing refresh/import commands to select a real local release. | The settings page performs a local candidate probe. Fictional demo data shows **Demo data**. A successful probe against an imported index shows **Connected**. |
| `yente` | Set `FOLIO_YENTE_URL` to your HTTPS base URL, or HTTP on loopback. Set `FOLIO_YENTE_COLLECTION` to `sanctions` (default) or `default`. Supply `OPENSANCTIONS_API_KEY_FILE` pointing to a mounted secret, or `OPENSANCTIONS_API_KEY` via a secrets manager, when required by that service. Restart the process. | **Check yente connection** sends a fictional match request. A successful probe yields **Connected** for five minutes in that process. Missing, failed or unchecked configurations show **Not configured**. Each actual search records its own outcome. |
| `lseg` | `FOLIO_LSEG_MODE=mock` by default. Any other value disables the mock. | LSEG World-Check One case-screening concept. Obtain the licensed tenant and product version, case lifecycle, signing/authentication, entitlements, pagination, vendor identifiers, and test tenant from LSEG. |
| `dj` | `FOLIO_DJ_MODE=mock` by default. Any other value disables the mock. | Dow Jones Risk & Compliance screening/profile concept. Obtain the contracted dataset and delivery product, permitted screening operations, credential specification, example profiles, permissions and update rules. |
| `bridger` | `FOLIO_BRIDGER_MODE=mock` by default. Any other value disables the mock. | LexisNexis Bridger Insight XG account/payment-screening concept. Obtain the deployment edition, tenant configuration, entitled lists, authentication specification, screening workflow and result dictionary. |

The three commercial implementations contain explicit `TODO(vendor-docs)` integration points. Their fixtures use Folio's internal schema. Mock mode runs entirely in process and is marked **Mock** on provider outcomes. Disabling it produces **Not configured**. Supplying a commercial credential alone cannot enable live operation.

For hosted OpenSanctions, the base URL is `https://api.opensanctions.org`. The adapter uses the documented matching request, per-query status and returned FollowTheMoney entities. A self-hosted deployment can run without a key. The selected endpoint receives applicable identity fields. Customer reference, trade reference, goods, other parties' details, analyst identity and case comments stay local. Remote candidates are capped at 50 and the response body at 8 MiB. A provider cap or upstream omission can affect recall. Folio scores the returned candidates. Source dates or releases absent from the match response remain unknown. The batch pins its policy and, when selected, its local index. Live remote results are captured separately for each row at screening time.

[OpenSanctions request](https://www.opensanctions.org/docs/api/request/) · [Response](https://www.opensanctions.org/docs/api/response/) · [Authentication](https://www.opensanctions.org/docs/api/authentication/) · [LSEG developer portal](https://developers.lseg.com/en/api-catalog/customer-and-third-party-screening/world-check-one-api/) · [Dow Jones Risk & Compliance](https://www.dowjones.com/professional/risk/) · [Bridger Insight XG](https://risk.lexisnexis.com/products/bridger-insight-xg)

### Reproduce partial coverage without live credentials

With the default local demo, leave yente unconfigured. Choose **Vessel**, enter **Northglass Dawn**, and select local, Dow Jones and yente. Submit once. The result shows **2 of 3 providers completed**, two attributed records and a shared IMO of 9876543. Each listed record links to its own alert. Open either case to see both sources together. Selecting just an unconfigured provider produces **0 of 1 providers completed**.

## Screen a transaction

Open **Trade**, enter a transaction reference and fill the applicable parties. Applicant and beneficiary can be people or organisations. Issuing and advising banks are organisations. Enter a vessel name, valid IMO, or both. Enter port names and country codes separately. Port names are searched as organisations, which covers named operators in supported provider records. Port facility lists, geocoding and inferred countries are outside this release.

**Screen transaction** screens all supplied parties under one standard policy. Each party has its own provider coverage, search and referral links. The alert, queue, and historical evidence identify the triggering role. The transaction page keeps the entered goods, rule flags and source citations. Missing country data limits jurisdiction checks.

An admin maintains rules under **Admin → Trade rules**. Enter a country code, category, specific programme or list label, and dated source. A goods rule uses a case-insensitive whole phrase. Add a replacement and retire the superseded rule. Historical transactions retain their original flags. The starter database has zero jurisdiction or goods rules. Configure reviewed rules before using those checks. The screenshots use an explicitly fictional rule. A jurisdiction flag prompts a policy review and carries no identity score or automatic transaction decision. Entity referrals enter the review queue.

[FATF jurisdiction publications](https://www.fatf-gafi.org/en/topics/high-risk-and-other-monitored-jurisdictions.html) · [OFAC sanctions programmes](https://ofac.treasury.gov/sanctions-programs-and-country-information)

## Monitor a customer list

Open **Monitoring** and enter a list name, stable customer reference, details and providers. **Save customer** queues the first screening. Reusing the reference replaces the customer's membership and details. Each customer belongs to one named list. Use **Refresh monitoring status** to see recent results. **Stop monitoring** removes the subscription and preserves historical evidence.

While the app is running, the worker checks for newly published local-index generations and pending enrolments about every 15 seconds. After a restart it processes outstanding customers against the current release. Per-pass work is bounded to 50 customers; larger lists take multiple passes. Selected remote providers are re-queried when the local trigger fires. This release has no commercial provider change feed.

The first pass adopts an existing matching alert when applicable. A change to the customer or listed identity can raise a new referral. An unchanged hit points to its earlier alert. A capped candidate page preserves previously known hits outside the returned page. A failed provider keeps its prior known hits and is retried after five minutes. An absent hit on a successful pass leaves the active set and can raise a new alert on reappearance. Suppressed hits keep their scoped review state. The worker checkpoints search evidence, active hits, alerts and audit events together.

## REST examples

Authenticated clients can repeat the `providers` query parameter on `POST /api/v1/search`. Omitting the parameter selects local. `POST /api/v1/trades` accepts a transaction; `GET /api/v1/trades/{id}` returns saved party evidence, source flags and alert IDs. `POST /api/v1/monitoring` accepts a list name, a standard query with customer reference, and an optional provider list. Auditor accounts can read evidence. Screening and enrolment require a staff role.

```json
{
  "reference": "LC-TRAIN-014",
  "goods": "Palletised ceramic tiles",
  "providers": ["local", "dj"],
  "parties": {
    "buyer": {"kind": "Organization", "name": "Sable Quay Logistics"},
    "vessel": {"kind": "Vessel", "id_kind": "imo", "id_value": "9876543"},
    "loading": {"kind": "Organization", "name": "Marble Landing", "country": "ca"}
  }
}
```
