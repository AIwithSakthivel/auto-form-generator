# New India Assurance - motor claim packet (D.O. Tiruvannamalai)

`form_id: new_india_assurance.motor_claim_form` · built per [docs/ADDING_AN_INSURER_FORM.md](../../../docs/ADDING_AN_INSURER_FORM.md)

| Page | Content | Size |
|---|---|---|
| 1 | Claim intimation letter (From / To RO-DO-BO / particulars / office use) | A4 portrait |
| 2-3 | Motor own damage claim form (insured, policy, vehicle, accident, damage; driver, private/commercial, third party, declaration) | A4 portrait |
| 4 | Repairers' settlement intimation voucher, D.O. 713000 Tiruvannamalai (bank details for ECS) | A4 portrait |
| 5 | Satisfaction voucher, Form No. AC-10 (scanned sideways, recreated upright) | A4 landscape |

- Scan: `document_templates/new_india_2026.pdf` (untouched). Template: `document_templates/new_india_assurance_motor_claim_form_print.pdf`.
- `new_india_motor_claim_form.definition.json` - template sha, `data_schema` + `kvp_mapping` (hand-kept), `rendering` + 146 `anchors` (generated).
- `models.py` - `NewIndiaMotorClaimForm`. `samples/sample_claim.json` is fictional; `samples/filled_preview.pdf` its fill.
- Rebuild: `powershell -ExecutionPolicy Bypass -File form_schemas\new_india_assurance\motor_claim_form\source\build.ps1`

Decisions
- Yes/No: printed `YES / NO` / `Yes / No` words are token checkboxes; the licence-suspended box is `x-yes-no`. Ontology sets all to **No**.
- Page 1 date: the printed `20` stays; `DD/MM/` is written before it and `YY` after. Page 5's obsolete `200` is masked and month + year written.
- "To RO / DO / BO" lines come from the ontology (`insurers[new_india].office`), not hard-coded.
- Inspection place = branch workshop name + address (8 pt); repairer phone = branch phone; estimate = intake estimate.
- Driver relationship blank (driver details only from the DL). Theft section and insurer office fields are not filled.
- Page-2 Place box is 29 mm: the app limits place input to 17 characters for this insurer.
