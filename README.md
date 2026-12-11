# Auto Form Generator — insurance claim forms, filled from customer documents

Upload a customer's documents (vehicle RC, insurance policy, driving licence, PAN, Aadhaar … in one PDF), answer a
few questions, and get the insurer's claim form back **filled, print-ready and named consistently**.

Built as **one product for many clients**: each client (a workshop, garage, agency …) brings its own business rules,
branches and insurer forms; the extraction engine, rule engine, form filler and web app are shared.

```
customer PDF ──► Claude vision ──► document key-values (as printed) ──► normalise + validate ──► facts
                                                                                   │  reconciled across documents
client intake answers ──► client ontology (business rules = final say) ◄──────────┘
                                   │
                                   ▼
             insurer form definition (data schema + mapping + field positions)
                                   │
                                   ▼
          reportlab overlay on the insurer's blank PDF ──► print-ready filled form + JSON audit logs
```

## Concepts

| Concept | What it is | Where |
|---|---|---|
| **Client ontology** | One client's business rules: branches, which insurers each branch uses, the questions to ask, standard texts, defaults (e.g. "all Yes/No = No"), which document is trusted for which fact, print rules. **It overrides everything else.** | `ontology/<client>.ontology.json` |
| **Instruction file** | The client's human-written rules the ontology is derived from. The ontology stores its sha256 and refuses to run if the text changes without the ontology being updated. | `instructions/` |
| **Form definition** | One insurer form: its data schema, the mapping from document facts to form fields, and the exact position of every box, line and tick on the template PDF. | `form_schemas/<insurer>/<form>/*.definition.json` |
| **Template** | The insurer's blank form, recreated as a clean vector PDF. | `document_templates/` |
| **Extraction** | Claude reads each page, identifies the document type and returns key-values exactly as printed; Python normalises, validates (PAN, DL, VIN, registration …) and reconciles them across documents. | `kvp_pipeline/` |
| **Web app** | Phone-first UI + API: sign in → branch → insurer → upload → details → review → download. | `app/` |

## Quick start (local)

Requirements: Windows/macOS/Linux, Python 3.12, an Anthropic API key.

```bash
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt        # macOS/Linux: .venv/bin/pip
# create .env (see "Settings" in app/README.md), at minimum:
#   ANTHROPIC_API_KEY=...   LOGIN_USERNAME=...   LOGIN_PASSWORD=...
.venv/Scripts/python -m uvicorn app.main:app --port 8000
```

On Windows, `.\run_local.ps1` does the same (and `-Lan` shares it on the local Wi-Fi). Open http://localhost:8000.

Command line, without the web app:

```bash
python -m kvp_pipeline.run customer.pdf --intake intake.json      # writes logs + filled PDF to logs/uploads/<id>/
python -m kvp_pipeline.evaluate logs/uploads/<id> reference.golden.json   # accuracy against a hand-checked reference
```

## Deploy

Railway (or any host that runs a Python web process): see **[app/README.md](app/README.md#deploy-to-railway)**.
One deployment serves one client; select the client with `CLIENT_ONTOLOGY`.

## Adding things

**A new insurer form for an existing client** — full step-by-step playbook:
**[docs/ADDING_AN_INSURER_FORM.md](docs/ADDING_AN_INSURER_FORM.md)**. In short:
1. Recreate the blank form as a vector template (`form_schemas/<insurer>/<form>/source/template.html`) and mark each
   fillable spot; run its `build.ps1` to produce the template PDF and the `*.definition.json` (positions are measured,
   not typed).
2. Write the form's `data_schema` and `kvp_mapping` sections (which facts fill which fields).
3. Add the insurer under the right branch in the client ontology (`entities.branches.<branch>.insurers`).
4. Test with a real document set and `kvp_pipeline.evaluate`.

**A new client**
1. Add their instruction file to `instructions/` and derive `ontology/<client>.ontology.json` from it
   (branches, insurers, intake questions, rules, source precedence, render policy, output file name).
2. Deploy a separate instance with `CLIENT_ONTOLOGY=ontology/<client>.ontology.json`.

**A new document type** (e.g. tax receipt): add it to `kvp_pipeline/catalog.py` with its keys and the facts they
evidence.

## Logs and privacy

Each claim writes, next to the filled PDF:
- `kvp_extraction.json` — every value read from the documents (as printed + standardised), with confidence and
  cross-document agreement;
- `template_mapping.json` — which rule, answer or document decided each form field, what was printed where, and any
  corrections made during review.

Aadhaar numbers are never extracted (last 4 digits only) and any 12/16-digit sequence is masked before logging.
Page images are not stored. Logs and filled forms still contain personal data: `logs/`, `user_documents/`,
`.env` and hand-labelled test references are excluded from git — keep the repository **private** and the logs
folder off shared drives.

## Repository layout

```
app/                  web app (FastAPI + single-page UI)
kvp_pipeline/         extraction, normalisation, reconciliation, ontology, mapping, PDF filler
form_schemas/         insurer form definitions (+ shared contract in _spec/)
ontology/             client ontologies (business rules)
instructions/         client instruction files the ontologies are derived from
document_templates/   blank insurer form PDFs
sample_ui/            the previous single-file app, kept for reference
Procfile, requirements.txt, .python-version    deployment
```

## Current status

| Client | Branches | Insurer forms |
|---|---|---|
| JS Windshields | Dharmapuri (DP), Tiruvannamalai (TVM) | Oriental Insurance — motor claim form (TVM) |

Sign-in: user ID + password. Google sign-in is implemented but parked (leave `GOOGLE_CLIENT_ID` empty).
