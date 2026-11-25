# Analyst guide

1. Read the green **Active dataset** panel. **Fictional demo data** identifies the training register. For live data, open **Data coverage** to see the release date, import time and excluded types.
2. Choose Individual, Organisation or Vessel. Enter the subject's name in its original spelling where available. Supply a full or partial DOB for a person. The country field accepts ISO codes or supported country names.
3. Under **Additional identifiers**, select the relevant type and enter its number. Supply the issuing country when known. A vessel IMO has seven digits and a check digit. For a person, the country field is nationality; passport issuer is a separate field.
4. Select **Run screening**. Results are ordered by identity score. Expand **Match explanation** to inspect the winning name or alias, the two comparison forms, the name rule, secondary adjustments and source evidence.
5. Interpret zero referrals in light of the index date, selected type and threshold. A truncation message means a retrieval lane reached its limit. Recheck the spelling, alias or typed identifier. Phase 1 has no disposition or approval workflow.
6. Select **Clear** to open a fresh form. Theme toggles the display and stores only the theme preference in your browser.

## Three training exercises

| Search | Evidence to inspect |
|---|---|
| Individual · محمد ولد النوري · nationality MR | Controlled Arabic transliteration and nationality corroboration. |
| Organisation · Sable Quay Logistics LLC | Corporate comparison form and the listed SARL name. |
| Vessel · Any invented name · IMO 9876543 | Independent identifier retrieval. The result explains how a strong identifier can outweigh a weak name score. |

Use Tab and Shift+Tab to move between controls, arrow keys within the entity selector and Enter or Space on disclosure controls. The result count, threshold and review label are textual. The interface supports narrow screens and light/dark colour schemes.
