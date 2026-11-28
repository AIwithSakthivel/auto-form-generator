# kvp_pipeline — documents in, form fields out

```
uploaded PDF ─► page images ─► Claude vision (structured JSON) ─► page KVPs, format X (as printed)
             ─► normalise + validate ─► canonical values ─► reconcile (ontology source precedence) ─► facts
intake answers ─► ontology derivations (narration, occupants, bank, form from branch) ─► claim concepts
facts + claim concepts ─► form definition's kvp_mapping ─► ONTOLOGY RULES (override) ─► models.py validation
             ─► format Y per anchor, with the ontology render policy and real font-metric fit checks
```

The ontology (`ontology/jswindshields.ontology.json`) is the ultimate decider; see `ontology/README.md`.

## Run

```powershell
.venv\Scripts\python -m kvp_pipeline.run user_documents\user_document_1.pdf --intake intake.json   # live (needs ANTHROPIC_API_KEY or .env)
.venv\Scripts\python -m kvp_pipeline.run <pdf> --intake kvp_pipeline\eval\intake.test.json --extraction-fixture kvp_pipeline\eval\user_document_1.golden.json   # offline replay
.venv\Scripts\python -m kvp_pipeline.run --remap logs\uploads\<upload_id>             # re-apply mapping only
.venv\Scripts\python -m kvp_pipeline.evaluate logs\uploads\<upload_id> kvp_pipeline\eval\user_document_1.golden.json
```

## Logs (JSON, one folder per upload: `logs/uploads/<yyyymmdd-hhmmss>-<sha8>/`)

| File | Contents |
|---|---|
| `kvp_extraction.json` | upload (name, sha256, pages), extraction run (model, tokens, errors), detected `documents`, per-page `kvps` with **`raw_value` (format X) → `format_x` → `canonical`**, validation issues, confidence, plus reconciled `facts` with every candidate and agreement |
| `template_mapping.json` | `ontology_resolution` (intake, questions still to ask, claim concepts, form chosen from branch, commercial-document check), `ontology_rules_applied`, the form's `mapping_spec`, `render_policy`, and per form field: source facts, transform, value, **`decided_by`** (ontology rule / intake / documents), status (`filled` / `needs_review` / `blank_by_rule` / `print_overflow` / `rejected` / `missing`), and **`format_y`** = exact string or mark each anchor will print, with font size and fit; `form_data` + summary. `status: blocked` when the branch (which selects the form) is not answered |
| `evaluation.json` | only when `evaluate` is run against a reference |

## Files

| File | Role |
|---|---|
| `catalog.py` | Document types, their keys, and which keys evidence which vendor-neutral fact |
| `ingest.py` | PDF → JPEG page images (≤2000 px) + scanner OCR text (hint only) |
| `extract.py` | One Claude request per page: `claude-opus-5-5`, effort high, JSON-schema structured output, server-side refusal fallback |
| `normalize.py` | Format X detection, canonicalisation, validation (PAN, DL, VIN, regn no., mobile …), Aadhaar masking |
| `facts.py` | Reconciliation: source priority, agreement grading, review flags, derived facts (e.g. transport vehicle) |
| `transforms.py` | Named transforms the form's `kvp_mapping` refers to |
| `mapping.py` | Applies `kvp_mapping`, validates field-by-field against the form model, renders format Y |
| `form_render.py` | Formatters + value templates (Python twin of the definition's rendering rules; reused by the PDF filler) |
| `eval/*.golden.json` | Hand-labelled reference extractions |

## Privacy

Aadhaar numbers/VIDs are never requested from the model and any 12/16-digit sequence is masked before logging.
Page images are not stored. Logs still hold personal data (names, addresses, PAN, licence) — keep `logs/` out of
version control and shared drives.
