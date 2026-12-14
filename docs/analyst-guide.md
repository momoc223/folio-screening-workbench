# Analyst guide

## Before you screen

Use your named account. **Demo data** identifies the fictional local index. **Mock** identifies a simulated commercial source. Administrators and auditors can check release details in **Admin → Data coverage**. If the source supplies no date, Folio says so. The import time describes when Folio loaded the file.

## Screen a name

1. Select an entity type. Enter a name in Arabic or Latin script. Add a stable customer reference if you may need monitoring or suppression.
2. Enter available evidence. Use birth date or year, nationality, gender and passport for a person. Use jurisdiction and registration number for an organisation, or flag and IMO for a vessel. A valid IMO alone is sufficient. Enter the issuing country for a passport or registration number when known.
3. Choose the required providers. Press Enter or select **Screen name**. If validation fails, select the error in the summary to reach the field.
4. Read the completion count first. A result of **2 of 3 providers completed** means one source still needs checking. Record the gap and repeat the incomplete check once service returns. A result with zero referrals can still have incomplete coverage.
5. Read the listed name, score, status and list type. Open **Show match explanation** for the alias, spelling rules, conflicting details and source. Check candidate limits and the policy. **Edit search details** restores the submitted fields. The earlier search stays in **Search history**.

## Investigate and decide

Select a listed name in **Review queue**, or follow the alert from the results table. The queue counts source alerts. Check the submitted name, customer reference and trade role before opening a case.

**Open case** groups eligible open records from the same search when an unambiguous shared identifier supports the link. Select each provider record to inspect its saved details. The case has a shared decision and assignee. Each provider keeps its own alert, evidence and audit events. Name-only matches remain separate.

Choose **True match**, **False positive** or **Escalate**. Explain the decisive evidence, including conflicts and outstanding checks. For example, “IMO agrees on both records. Vessel name changed. Refer ownership evidence to a reviewer.” Submit for approval. When four-eyes review applies, another Reviewer or Admin must approve or return the proposal. Escalations require a recorded follow-up. A final false positive may be suppressed for one customer and one source record with a reason and expiry.

Download a search or case PDF or Excel file for a current view of saved evidence. Use an archived report link for the exact earlier export. [Approval, suppression and evidence details](review-and-evidence.md)

## Other tasks

| Task | Steps and checks |
|---|---|
| Batch | Download a template, map columns, check invalid rows and approve valid rows for processing. Filter incomplete coverage separately. [Batch guide](batch-and-policy.md) |
| Trade | Enter a reference and parties, then **Screen transaction**. Read each party's results and each sourced rule flag. Goods are context unless an explicit rule applies. [Trade guide](providers-trade-monitoring.md#screen-a-transaction) |
| Monitoring | Save a customer with a stable reference and providers. Check the initial results, then review alerts after a refresh. [Monitoring guide](providers-trade-monitoring.md#monitor-a-customer-list) |

## Walkthrough and training exercises

Try **محمد ولد النوري** for a cross-script comparison, **Sable Quay Logistics LLC** for legal suffixes, and **Northglass Dawn** with local and Dow Jones for the shared IMO. Use **Nadia Kelvar** with LSEG and Dow Jones to compare two separate name-only records.

The final browser walkthrough used a fictional admin account to screen the vessel, open a grouped case, propose escalation and return to the queue. A single submission ran both sources. Inspecting both records took one link per source. Opening an alert and opening a case are separate actions. The comment and second-person approval require deliberate input. Assignment and suppression each use an expander and a save action. Batch mapping and approval require a preview. The monitoring page needs a status refresh to display a later worker pass. These steps are worth explaining during onboarding.

[Search](media/final-search.png) · [Results](media/final-results.png) · [Case](media/final-case.png) · [Queue](media/final-queue.png) · [Admin](media/final-admin.png)
