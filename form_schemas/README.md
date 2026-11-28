# form_schemas — form registry

One folder per vendor form, and **one consolidated JSON per form** — the form definition — that downstream tasks consume:

```
extracted user-document data ──► validate against definition.data_schema ──► place via definition.anchors ──► filled PDF
```

## Layout

```
form_schemas/
  _spec/form_definition.schema.json        vendor-neutral contract every *.definition.json must satisfy
  <vendor>/<form>/
    <vendor>_<form>.definition.json         THE form definition (see sections below)
    models.py                               optional Pydantic v2 mirror of data_schema, for Python consumers
    samples/sample_claim.json               fictional record that validates against data_schema
    samples/filled_preview.pdf              that record drawn using only the definition's anchors (visual QA)
    source/                                 how the template + definition were produced (re-runnable)
```

Forms are discovered by globbing `form_schemas/*/*/*.definition.json`; `form_id` is `<vendor>.<form>`.

## Inside a definition file

| Section | What | Maintained |
|---|---|---|
| `form_id`, `form_version`, `vendor`, `title` | identity | by hand (in the generator) |
| `template` | template PDF path, page count, **sha256** | generated |
| `data_schema` | JSON Schema of the data to be filled | **by hand** — the build carries it over unchanged |
| `kvp_mapping` | mapping layer: which document facts (`kvp_pipeline`) fill which `data_schema` field, via which transform | **by hand** — carried over unchanged |
| `rendering` | coordinate system, page sizes, kinds, value syntax, formatters | generated |
| `anchors` | every fillable spot: page, rect/baseline/cells, value template, conditions | generated |
| `build_errors` | must be empty | generated |

## Contract (applies to every vendor)

| Concern | Rule |
|---|---|
| Units / origin | PDF points, **top-left origin, y down** (PyMuPDF native). ReportLab: `y = page_h - y`. |
| Template binding | `template.sha256` — the filler must refuse a template whose hash differs. |
| Data → field | anchor `value`: `{dotted.path\|formatter}`; list items `a.b[0].c`; `[[ ... ]]` = optional segment. Every path must exist in `data_schema`. |
| Empty values | Empty placeholder outside `[[ ]]` → try `fallback` templates → else leave the field blank. |
| Kinds | `comb`, `text`, `multiline`, `checkbox`, `mark`, `mask`, `image` (semantics in `rendering.kinds`). |
| Overflow | Shrink to `min_font_size`; comb overflow or still-too-long text is an **error**, never silent truncation. |
| Formatting | Data holds natural types (ISO dates, 24h time, decimals). Presentation is only via `rendering.formatters`. |

## Adding a vendor form

1. Recreate or obtain a clean vector template → `document_templates/`.
2. Mark fillable regions in the template source (here: `data-a` attributes in `source/template.html`).
3. Write the data schema + bindings (`source/extract_anchors.js` pattern) and build the definition.
4. Check `build_errors` is empty and review `samples/filled_preview.pdf`.

If a vendor ships a PDF that cannot be regenerated from source, the same definition format applies; geometry
then comes from the PDF's own drawings (e.g. PyMuPDF `page.get_drawings()` / AcroForm widget rects) instead of the DOM.
