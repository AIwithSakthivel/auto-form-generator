"""Build step 3: fill samples/sample_claim.json (fictional data) with the production filler -> samples/filled_preview.pdf.
Positions come only from the definition's anchors; the ontology's render policy (centred, 9 pt, underline marks) applies.
usage (repo root): .venv\\Scripts\\python form_schemas\\new_india_assurance\\motor_claim_form\\source\\preview_fill.py"""
import json
import sys
from pathlib import Path

FORM = Path(__file__).resolve().parent.parent
REPO = FORM.parent.parent.parent
sys.path.insert(0, str(REPO))

from kvp_pipeline import ontology as onto  # noqa: E402
from kvp_pipeline.form_filler import fill_pdf  # noqa: E402
from kvp_pipeline.mapping import _validate_fieldwise, default_policy, load_definition, render_plan  # noqa: E402

_, _, definition, model = load_definition("new_india_assurance.motor_claim_form")
sample = json.loads((FORM / "samples" / "sample_claim.json").read_text(encoding="utf-8"))
sample.pop("_note", None)
obj, rejected = _validate_fieldwise(model, sample)
if rejected:
    raise SystemExit(f"sample_claim.json rejected by the model: {rejected}")
plan = render_plan(definition, obj.model_dump(mode="json"), default_policy(onto.load()))
pdf, warnings = fill_pdf(definition, plan)
(FORM / "samples" / "filled_preview.pdf").write_bytes(pdf)
bad = [p["anchor"] for p in plan if (p.get("render") or {}).get("fits") is False]
print("preview   :", FORM / "samples" / "filled_preview.pdf", "| does not fit:", bad or "none")
