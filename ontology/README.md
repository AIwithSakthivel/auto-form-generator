# ontology — business rules, the ultimate decider

`jswindshields.ontology.json` is the machine-readable form of `instructions/JSWindshields_Instructions.txt`.
Every rule carries a `ref` back to its section (S1–S9) of the text file.

**Authority:** these rules override document facts, form defaults and inferences. Where the instruction file is
silent, document facts and the form's `kvp_mapping` apply.

**Integrity:** the ontology stores the sha256 of the instruction file. If the text file is edited, the pipeline
refuses to run until the ontology is re-derived (update the JSON, then its `source.sha256`).

| Section | Holds | Used by |
|---|---|---|
| `entities` | business, team, bank, branches (each branch → its claim form), related business | form selection, bank details |
| `intake` | the only questions ever asked (S3 STEP 1), types and allowed values | `kvp_pipeline/ontology.py` `parse_intake` |
| `accident_types` | the three standard descriptions (S4) and moving / parked | narration, occupants |
| `derivations` | intake → claim concepts (narration, occupants, bank details, form) | `derive` |
| `rules` | Yes/No → No, AM/PM underline, no mobile → blank, driver from DL only, policy no from policy, Tamil Nadu never TN | `mapping.py` (applied last, overrides) |
| `source_precedence` | which document each fact must come from (S5) | `facts.py` reconciliation |
| `extraction` | required keys per document, commercial-vehicle extras, model | extraction + completeness check |
| `render_policy` | centre align, 9 pt (workshop address 8), fit-or-shrink, comb overflow, mark styles, printer margin, reportlab overlay | format Y in the mapping log; the PDF filler |
| `work_orders`, `letterpads`, `app_conventions` | S6–S9, recorded for other tools | — |

## Decisions recorded here that the text file does not state

| Item | Decision | Why |
|---|---|---|
| Extraction model | `claude-opus-5-5` | File names `claude-sonnet-4-20250514` (retired 2026-06-15); user instructed Opus 5.5 |
| Comb overflow | print unchanged as centred text across the box row | S3 print rule: never overflow; value must not be altered |
| Printer-safe margin | 5 mm | S9 requires margins but gives no figure — **assumption** |
| Minimum font size | 6 pt | S9 allows reducing font size; no floor given — **assumption** |
