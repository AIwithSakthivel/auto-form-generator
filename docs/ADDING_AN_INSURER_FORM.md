# Adding an insurer form — the playbook

How a scanned insurer claim form becomes a fillable, print-ready form in this product. Written from the first form
(Oriental Insurance, Tiruvannamalai) and followed for every form since. Read it fully before starting a new one.

```
scanned blank form (PDF)
  → 1 inspect            page count, orientation, scan resolution, what each page is for
  → 2 recreate           vector template.html, laid out in mm, identical to the scan
  → 3 mark               tag every fillable spot (data-a / data-tok / data-table / .anc)
  → 4 bind               extract_anchors.js: which data goes in each spot, in which format
  → 5 model              models.py + data_schema: the form's data, natural types, physical limits
  → 6 map                kvp_mapping: document facts / intake → form fields
  → 7 build              build.ps1 → template PDF + one *.definition.json (+ preview)
  → 8 register           client ontology: branch → insurers[]
  → 9 test               real pipeline end to end → filled PDF, look at every page
  → 10 hand over         tell the user what to test; commit only after they approve
```

---

## 0. Ground rules

- **The client ontology is the ultimate decider** (`ontology/<client>.ontology.json`, derived from
  `instructions/*.txt`). Its rules override documents and form defaults. Never hard-code a business rule in a form.
- **Same content as the scan.** Wording, typos and layout are kept exactly (e.g. "submisson", "VEHILCE"). Only
  scanning artefacts are dropped (stains, skew). Obsolete pre-printed stubs (e.g. a "200_" year) are *masked at fill
  time*, never edited out of the template.
- **Positions are measured, never typed.** Coordinates come from the rendered template, not from estimates.
- **Never put real customer data in the repo.** Samples are fictional; hand-labelled references of real documents
  (`*.golden.json`) are git-ignored.
- **Folder per form:** `form_schemas/<insurer>/<form>/` with `models.py`, `<insurer>_<form>.definition.json`,
  `README.md`, `samples/`, `source/`. The template PDF goes to `document_templates/<insurer>_<form>_print.pdf`;
  the original scan stays in `document_templates/` untouched.

## 1. Inspect the scan

```powershell
.venv\Scripts\python -c "import pymupdf; d=pymupdf.open('document_templates/<scan>.pdf'); [print(i+1, p.rect, [img[2:4] for img in p.get_images()]) for i,p in enumerate(d)]"
```
- Render each page to PNG (PyMuPDF `get_pixmap(dpi=150)`) into the scratchpad and look at every page; crop and zoom
  into dense areas (comb boxes, tables, small print) at full resolution to read exact wording and box counts.
- Note per page: purpose, fonts (serif/sans, bold), boxes vs dotted leaders vs underlines, tables, checkboxes,
  tokens like `AM/PM`, `YES / NO`, year stubs, and pages scanned sideways.
- Scan scale: `px ÷ (dpi/25.4)` = mm. A typical scan is 210 mm wide but slightly taller than A4 — author in scan
  mm and scale the page down uniformly (step 2).

## 2. Recreate the template (`source/template.html`)

Copy the structure of an existing form's `template.html` and replace the page content.

- One `<section class="sheet">` per page (`210mm × 297mm`, `@page { size: 210mm 297mm; margin: 0 }`). A landscape
  page gets its own sheet size if needed.
- Inside, a `.c` container authored **in scan millimetres** and scaled with **CSS `zoom`** (e.g. `zoom: 0.968`).
  **Never `transform: scale`** — Chrome's print fragmentation uses pre-transform positions, so elements near the
  bottom get pushed off the page (we lost the "Page 1 of 2" footers that way).
- Building blocks (CSS classes, already defined in the Oriental template):

  | Class | Use | Notes |
  |---|---|---|
  | `.t` | a line of printed text | `left`/`top` = left edge / vertical centre (translateY(-50%)) |
  | `.comb` + `data-n/w/h/t` | letter boxes | built by the small script at the bottom; `data-t="DDMMYYYY"` prints guide letters; `.full` = closed boxes |
  | `.dots` | dotted leader | filled with periods by script (real dots, not a CSS border - dotted borders print as dashes) |
  | `.ul` | solid underline | |
  | `.cb` | checkbox | put the option label `.t` **immediately after** it (the label becomes the underline target) |
  | `.box`, `.bar`, `table.grid` | frames, grey section bars, tables | |

- Logos/emblems: crop from the scan, threshold to clean black (or redraw the wordmark as text), embed as PNG.
- Render with Edge headless (`--print-to-pdf`) and compare page by page with the scan. Iterate until it matches.
  Pitfalls seen:
  - Anything wider than the page makes Chrome **shrink the whole page to fit** — keep everything inside 210 mm.
  - Labels sized a bit wider than the scan overlap the next box: reduce font size of that label (8.5–9 pt typical).
  - A `<label>` used as a box must be `display:block` (inline labels break into fragments).
  - Justified lines that must break exactly like the scan: one `<span class="jl">` per line (`text-align-last: justify`).

**Measured layout helpers (New India template).** When the scan is exactly A4, skip the `.c`/zoom wrapper and position
straight from scan measurements with a tiny layout script (see `new_india_assurance/.../template.html`):
`data-r="x0 y0 x1 y1"` boxes, `data-u="x0 x1 y"` underlines, `data-p="x yc [w]"` text (font size scaled so the line is
exactly as wide as on the scan). Measure with a deskew + line/text-band detector on a 300 dpi render; don't eyeball.
A page scanned sideways is recreated upright as a **landscape** sheet: `@page land { size: 297mm 210mm }` +
`.sheet.land { page: land }` (Edge honours named pages; the filler handles per-page sizes).

## 3. Mark every fillable spot

| Mark | On | Gives |
|---|---|---|
| `data-a="<anchor id>"` | `.comb`, `.dots`, `.ul`, `.cb`, `.anc` | the anchor's geometry |
| `data-tok="<id>"` (wrap a printed word in a span) | printed tokens: `am`, `pm`, `YES`, `NO`, `200` stubs, labels inside a cell (`DATE`, `TIME`) | geometry of the word itself (underline marks, masks, "write after this label") |
| `data-table="<name>"` | `table.grid` | cell rects (rows × columns) |
| `<div class="anc" data-a=...>` | free areas with no printed element (narration box, signature area) | an explicit rect |

| `class="bx"` + `data-a` | a box you write inside | text centred on the box's middle (New India extractor) |
| `class="ul nb"` + `data-a` | invisible writing line | value after a label with no printed line ("Bank Name:", label inside a box) |

Anchor id convention: the data path it shows (`insured.name`), `#n` for parts (`insured.address#1`), `#yes/#no`
for Yes/No options. Ids must be unique per form.

## 4. Bind (`source/extract_anchors.js`)

Copy an existing extractor. Its geometry code is generic; only the `add(...)` bindings change.

| Kind | Draws | Key fields |
|---|---|---|
| `comb` | one character per box | `guide` (+ `clear_guide`: white-out printed D/M/Y letters), `flow_group/flow_order` to wrap one value across rows, `align: right` for counts |
| `text` | one line on a leader/underline/cell | measured baseline; start is moved past a label that runs over the leader |
| `multiline` | wrapped paragraph in a rect | |
| `checkbox` | tick in box, or underline under its `label_rect` (ontology decides the style) | `when: {path, op, value}` |
| `mark` | underline/ellipse on a printed token (AM/PM) | `when: {op: am|pm}` |
| `mask` | white-out (obsolete pre-printed text) | `when: {op: not_null}` |
| `image` | signature | |

More binding options (generic in `mapping.py` / `form_filler.py`):
- `flow_group`/`flow_order` on **text** anchors: one value word-wrapped across several printed lines (address lines);
- `size_class: "workshop_address"` picks the ontology's `font_size_by_field` (8 pt);
- `align: "right"` on a text anchor: written up to a printed stub (e.g. `15/11/` before a printed `20`);
- pre-printed `20` stubs that are still valid are kept (write `DD/MM/` before, `YY` after); obsolete `200` stubs are
  masked.

`value` is a template: `{path|formatter}`; `[[ ... ]]` is an optional segment; `fallback: [...]` alternatives.
Formatters: `upper, upper_compact, vehicle_reg, digits, int, date_ddmmyyyy, date_dmy, time_hhmm_12h, time_12h,
day_ordinal, month_year, inr, inr_words, yes_no` (`kvp_pipeline/form_render.py`). Add a formatter there (and to
the extractor's `formatters` doc list) when a form needs a new print format.

Yes/No questions:
- printed as `☐ Yes ☐ No` boxes → two `checkbox` anchors `<field>#yes` / `<field>#no` (label = the word after the box);
- printed as text `YES / NO` → wrap each word in `data-tok` and bind `<field>#yes` / `<field>#no` as `checkbox` with
  the token as both rect and `label_rect`;
- a box to write the answer in → a `text` anchor `{field|yes_no}` and `"x-yes-no": true` on that field in
  `data_schema`.
The ontology rule "all Yes/No → No" finds them by these conventions.

## 5. Model (`models.py` + `data_schema`)

- Pydantic v2 model mirroring the form's sections; every leaf `Optional`; natural types (`dt.date`, `dt.time`,
  `Decimal`, `bool`). Use `import datetime as dt` (a field named `date` shadows the type otherwise).
- `max_length` = what physically fits (comb box count, line width). Over-long data is rejected, not truncated.
- `missing_for_submission()` lists what the insurer expects.
- `data_schema` in the definition file is the same model as JSON Schema 2020-12 (hand-mirrored; `python models.py`
  prints the generated one). Mark write-the-answer Yes/No fields with `"x-yes-no": true`.

## 6. Map (`kvp_mapping` in the definition)

Rules `{field, facts[], transform, selectors?, review?, note?}`:
- `facts` are reconciled document facts (`kvp_pipeline/catalog.py` `FACTS`) or intake/ontology concepts (`claim.*`).
- `transform` is a function in `kvp_pipeline/transforms.py` (`copy`, `address_with_state`, `pincode_from_address`,
  `licence_validity_for_vehicle`, `purpose_from_vehicle_class`, …). Add one when a form needs a new derivation.
- `selectors` = facts that only choose between sources (never supply the value) — the "driver from DL only" rule
  ignores them.
- `user_input_fields` (asked/entered later), `blank_by_rule` (rules forbid filling), `not_on_template`.
If a form needs a document value the catalog doesn't extract yet, add the key to `catalog.py` (doc type + `FACTS`)
— that improves extraction for every form.

## 7. Build (`source/build.ps1`)

Copy and change the three names at the top (template PDF, definition file, emblem files). It:
1. prints `template.html` → `document_templates/<...>_print.pdf` and records its sha256;
2. runs `template.html#extract` → writes the definition (template + **preserved** `data_schema` and `kvp_mapping` +
   generated `rendering` and `anchors`); fails on any `build_errors`;
3. fills `samples/sample_claim.json` into `samples/filled_preview.pdf` (quick alignment check only).

First build of a new form: create the definition file once with `{"data_schema": ..., "kvp_mapping": ...}` so the
build has something to preserve (`data_schema` = `Model.model_json_schema()`; `x-yes-no` via
`Field(json_schema_extra={"x-yes-no": True})`). Step 3 can use the production Python filler (`source/preview_fill.py`
in New India) so the preview is exactly what the app prints.

## 8. Register in the client ontology

`entities.branches.<branch>.insurers[]` → `{ "id", "display", "file_short", "form_id", ... }`. `file_short` names
the output (`<file_short>_<CUSTOMER>_<BRANCHCODE>.pdf`). The web app lists insurers from here — no UI change needed.

## 9. Test — the real pipeline is the acceptance test

```powershell
.venv\Scripts\python -m kvp_pipeline.run user_documents\<docs>.pdf --intake <intake>.json --extraction-fixture kvp_pipeline\eval\<docs>.golden.json
```
(`--extraction-fixture` replays a stored extraction - no API cost. Drop it for a live Claude run.)

Check, in this order:
1. `template_mapping.json → summary`: `print_overflow` and `rejected` empty; every `needs_review` explained.
2. Open the filled PDF and look at **every page**: text on its line, inside its box, centred, 9 pt (workshop
   address 8 pt); combs one character per box; no guide letters showing through; Yes/No → **No** underlined;
   AM/PM underlined; masks covering stubs; nothing overlapping printed labels or lines; nothing near page edges.
3. Ontology rules applied (see checklist below).
4. Web app: the insurer appears under its branch; a claim downloads as `<file_short>_<CUSTOMER>_<CODE>.pdf`.

### Ontology checklist (JS Windshields)
- [ ] Insured name/address from **RC**; driver details **only from DL**; policy number only from the policy
- [ ] All Yes/No → **No**, underlined with a filled bar
- [ ] AM/PM → correct one underlined
- [ ] State always **Tamil Nadu**, never TN
- [ ] Centre-aligned, 9 pt; workshop address 8 pt; nothing overflows or is clipped
- [ ] Cashless → bank details filled; non-cashless → blank
- [ ] Narration = standard text for the accident type; occupants moving = 1, parked = 0
- [ ] Declaration date = today; place = branch town; workshop = branch workshop
- [ ] No mobile → mobile left blank

## 10. Hand over

Tell the user what was built, what was decided (and why), what is left for them (fields no document or rule can
fill), and exactly how to test (`run_local.ps1`, branch → insurer → sample PDF). **Commit and push only after the
user has tested and approved** — pushing to `main` redeploys Railway.

---

## Gotchas we already paid for

| Symptom | Cause | Fix |
|---|---|---|
| Whole page printed at ~70 % | something wider than the page → Chrome shrink-to-fit | keep every element inside 210 mm |
| Footer missing in PDF | `transform: scale` + print fragmentation | use CSS `zoom` |
| Text floats above dotted line | guessed baseline | extractor measures the glyph baseline with an inline probe |
| Value overlaps end of printed label | label runs past where its leader starts | extractor starts the anchor after the label's real right edge |
| Digits print over D/M/Y guide letters | printed guide letters in comb boxes | `clear_guide` whites out each used cell |
| 19-char policy no. in 16 boxes | more characters than boxes | render policy `comb_overflow`: continuous centred text on a white band |
| Long place name unreadable | line too short even at 6 pt | app limits input length from the anchor width |
| Upload box broken into pieces | inline `<label>` | `display: block` |
| Railway refuses to start (ontology "stale") | Git changed line endings of the instruction file | `.gitattributes`: `instructions/** -text` |
| Real value rejected "at most N characters" (New India permit type, 43 > 40) | `max_length` guessed, not measured | after the build, compare every `max_length` with what its printed spot holds at 6 pt (wrapped boxes hold far more than one line) |
| Short labels rendered tiny/huge | scan width measurement caught noise or a neighbouring line | drop the width (`data-p="x yc"`), use the page's base size |
| Small box limits a field everywhere | app input limit = narrowest printed spot of that field | mark the small spot `shorten_to: 'before_comma'` (prints the part before the first comma only when the full value doesn't fit; such spots don't set the input limit; the model's maxLength still caps it). Used for accident.place on both forms (user decision 2026-12-11) |
| Template mismatch at fill time | template PDF rebuilt but definition not | always run `build.ps1` (it rewrites both) |
