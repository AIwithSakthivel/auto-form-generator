"""
Upload -> KVP extraction -> facts -> ontology (intake, derivations, rules) -> template mapping.

Two JSON logs per upload:
  logs/uploads/<upload_id>/kvp_extraction.json     page KVPs (format X + canonical) and reconciled facts
  logs/uploads/<upload_id>/template_mapping.json   ontology resolution + the form's mapping layer as applied -> format Y

Usage (repo root):
  .venv\\Scripts\\python -m kvp_pipeline.run <pdf> --intake intake.json
  .venv\\Scripts\\python -m kvp_pipeline.run <pdf> --intake intake.json --extraction-fixture kvp_pipeline\\eval\\user_document_1.golden.json
  .venv\\Scripts\\python -m kvp_pipeline.run --remap logs\\uploads\\<upload_id> [--intake intake.json]

intake.json holds answers to the ontology's intake questions, e.g.
  {"branch": "Tiruvannamalai", "claim_mode": "Cashless", "accident_date": "15-11-2026",
   "accident_time": "04:30 PM", "accident_place": "...", "accident_type": "stone_hit", "estimate_amount": "8500"}
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

from . import catalog
from . import ontology as onto
from .facts import reconcile
from .ingest import load_pdf_bytes
from .mapping import REPO, apply_mapping
from .normalize import mask_identity_numbers, normalize

LOG_ROOT = Path(os.environ.get("LOGS_DIR") or (REPO / "logs")) / "uploads"   # LOGS_DIR -> a Railway volume


def _load_dotenv():
    env = REPO / ".env"
    if os.environ.get("ANTHROPIC_API_KEY") or not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _write(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")


def _rel(p: Path) -> str:
    return str(p.resolve().relative_to(REPO)).replace("\\", "/")


def build_page_record(number: int, result: dict | None, request: dict | None, error: str | None,
                      error_code: str | None = None) -> dict:
    rec = {"page": number, "doc_type": None, "side": None, "page_quality": None, "request": request, "error": error,
           "error_code": error_code,
           "kvps": [], "unlisted": []}
    if not result:
        return rec
    doc_type = result["doc_type"]
    rec.update(doc_type=doc_type, side=result["side"], page_quality=result["page_quality"])
    allowed = catalog.DOC_TYPES.get(doc_type, {}).get("fields", {})
    for f in result["fields"]:
        raw = mask_identity_numbers(f.get("raw_value"))
        if f["key"] not in allowed:
            rec["unlisted"].append({"label": f.get("label") or f["key"], "raw_value": raw,
                                    "note": f"key '{f['key']}' is not defined for {doc_type}"})
            continue
        ftype = catalog.field_type(doc_type, f["key"])
        n = normalize(ftype, raw) if f["status"] != "blank" else normalize(ftype, None)
        status = "blank" if f["status"] == "blank" or n["format_x"] == "blank" else f["status"]
        rec["kvps"].append({
            "key": f["key"], "label": f.get("label"), "field_type": ftype, "status": status,
            "raw_value": raw,                       # format X, exactly as printed
            "format_x": n["format_x"],
            "canonical": n["canonical"], "extras": n["extras"],
            "valid": n["valid"], "issues": n["issues"],
            "confidence": max(0.0, min(1.0, float(f.get("confidence", 0)))),
            "note": mask_identity_numbers(f.get("note")),
        })
    rec["unlisted"] += [{"label": u["label"], "raw_value": mask_identity_numbers(u["raw_value"])}
                        for u in result.get("unlisted_fields", [])]
    return rec


def _documents(pages):
    docs = {}
    for p in pages:
        if p["doc_type"]:
            d = docs.setdefault(p["doc_type"], {"doc_type": p["doc_type"], "pages": [], "kvp_count": 0})
            d["pages"].append({"page": p["page"], "side": p["side"], "quality": p["page_quality"]})
            d["kvp_count"] += len(p["kvps"])
    return list(docs.values())


def _commercial_check(ont, pages, facts):
    """Ontology S5: for commercial vehicles also FC, permit and tax receipt number & validity."""
    if not (facts.get("vehicle.is_transport") or {}).get("value"):
        return None
    have = {p["doc_type"] for p in pages}
    need = {k: v for k, v in ont["extraction"]["commercial_vehicle_extra"].items() if k != "ref"}
    out = {}
    for doc, keys in need.items():
        got = {kv["key"] for p in pages if p["doc_type"] == doc for kv in p["kvps"] if kv["status"] == "present"}
        out[doc] = {"document_uploaded": doc in have, "missing_keys": [k for k in keys if k not in got]}
    return {"vehicle_is_commercial": True, "requirements": out, "ref": ont["extraction"]["commercial_vehicle_extra"]["ref"]}


def resolve_and_map(out_dir: Path, kvp_log: dict, ont: dict, intake_raw: dict | None, form_override: str | None):
    intake = onto.parse_intake(ont, intake_raw)
    claim, form_sel = onto.derive(ont, intake)
    facts = reconcile(kvp_log["pages"], ont["source_precedence"]["facts"])
    resolution = {
        "ontology_path": ont["_path"], "ontology_sha256": ont["_sha256"], "ontology_version": ont["version"],
        "instruction_file": ont["source"]["file"], "instruction_file_sha256": ont["source"]["sha256"],
        "intake_given": intake_raw or {}, "intake": intake, "questions_to_ask": intake["questions_to_ask"],
        "claim_concepts": claim, "form_selection": form_sel,
        "commercial_vehicle_documents": _commercial_check(ont, kvp_log["pages"], facts),
    }
    form_id = form_sel["form_id"]
    if form_override and form_override != form_id:
        resolution["form_override_ignored"] = (f"--form {form_override} ignored: the insurer chosen for the branch "
                                               f"selects the form ({form_id!r})") if form_id else None
        if not form_id:
            form_id = form_override
            resolution["form_selection"]["status"] = "branch/insurer unanswered; --form used provisionally"
    base = {"log_type": "template_mapping", "log_version": "1.2.0", "upload_id": kvp_log["upload_id"],
            "created_at": _now(), "kvp_log": "kvp_extraction.json", "ontology_resolution": resolution}
    if not form_id:
        log = {**base, "status": "blocked", "reason": f"no form: {form_sel['status']}",
               "summary": {"questions_to_ask": intake["questions_to_ask"]}}
        _write(out_dir / "template_mapping.json", log)
        return {"status": "blocked", "log": log, "form_selection": form_sel}
    all_facts = {**facts, **onto.claim_facts(claim)}
    mapping = apply_mapping(all_facts, form_id, ont)
    mapping["summary"]["questions_to_ask"] = intake["questions_to_ask"]
    plan = mapping.pop("render_plan")
    log = {**base, "status": "mapped", **mapping}
    _write(out_dir / "template_mapping.json", log)
    return {"status": "mapped", "log": log, "render_plan": plan, "form_selection": form_sel, "form_id": form_id}


def extract_upload(pdf_bytes: bytes, file_name: str, ont: dict, fixture: Path | None = None) -> tuple[Path, dict]:
    """Stage 1: PDF -> page KVPs -> facts; writes kvp_extraction.json. Returns (log folder, kvp_log)."""
    upload = load_pdf_bytes(pdf_bytes, file_name)
    upload_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + upload.sha256[:8]
    out_dir = LOG_ROOT / upload_id
    t0 = time.monotonic()

    if fixture:
        fx = json.loads(fixture.read_text(encoding="utf-8"))
        if fx.get("_pdf_sha256") and fx["_pdf_sha256"] != upload.sha256:
            raise ValueError("Test mode replays a stored sample and only works with that sample PDF "
                             f"({fixture.name}); this upload is a different PDF.")
        by_page = {p["page"]: p for p in fx["pages"]}
        raw_results = [{"result": by_page.get(p.number, {}).get("result"), "request": None,
                        "error": None if p.number in by_page else "page missing from fixture"} for p in upload.pages]
        source = {"source": "fixture", "fixture": _rel(fixture), "note": "no API call; replays a stored extraction"}
    else:
        from .extract import EFFORT, extract_pages
        _load_dotenv()
        model = ont["extraction"]["model"]
        raw_results = extract_pages(upload.pages, model=model)
        source = {"source": "claude_vision", "model": model, "model_decided_by": ont["extraction"]["model_decided_by"],
                  "effort": EFFORT, "fallbacks": "default", "structured_output": "output_config.format json_schema"}

    pages = [build_page_record(p.number, r["result"], r["request"], r["error"], r.get("error_code"))
             for p, r in zip(upload.pages, raw_results)]
    facts = reconcile(pages, ont["source_precedence"]["facts"])
    usage = [p["request"]["usage"] for p in pages if p.get("request") and p["request"].get("usage")]
    kvp_log = {
        "log_type": "kvp_extraction",
        "log_version": "1.1.0",
        "upload_id": upload_id,
        "created_at": _now(),
        "upload": {"file_name": upload.path.name, "sha256": upload.sha256, "size_bytes": upload.size_bytes,
                   "page_count": len(upload.pages), "producer": upload.producer},
        "extraction": {**source, "catalog_version": catalog.CATALOG_VERSION,
                       "seconds": round(time.monotonic() - t0, 1),
                       "tokens": {"input": sum(u["input_tokens"] for u in usage),
                                  "output": sum(u["output_tokens"] for u in usage)} if usage else None,
                       "page_errors": [{"page": p["page"], "error": p["error"], "code": p.get("error_code")}
                                       for p in pages if p["error"]]},
        "source_precedence": {"from": ont["_path"], "policy": ont["source_precedence"]["policy"]},
        "documents": _documents(pages),
        "pages": pages,
        "facts": facts,
        "privacy": {"aadhaar_number": "never extracted; only last 4 digits, and any 12/16-digit sequence is masked",
                    "page_images_stored": False},
    }
    _write(out_dir / "kvp_extraction.json", kvp_log)
    return out_dir, kvp_log


def fill_and_save(out_dir: Path, ont: dict, mapped: dict, render_plan: list | None = None) -> dict:
    """Stage 3: render plan -> reportlab overlay PDF, saved next to the logs under the output file name."""
    from .form_filler import fill_pdf
    from .mapping import load_definition
    _, _, definition, _ = load_definition(mapped["form_id"])
    form_data = mapped["log"]["form_data"]
    pdf, warnings = fill_pdf(definition, render_plan or mapped["render_plan"])
    name = onto.output_file_name(ont, mapped["form_selection"], fr_get(form_data, "insured.name"))
    (out_dir / name).write_bytes(pdf)
    return {"file_name": name, "path": out_dir / name, "bytes": pdf, "warnings": warnings}


def fr_get(data, path):
    from .form_render import get_path
    return get_path(data, path)


def process_claim(pdf_bytes: bytes, file_name: str, intake_raw: dict | None, fixture: Path | None = None,
                  form_override: str | None = None, fill: bool = True) -> dict:
    """Full pipeline used by both the CLI and the web app."""
    ont = onto.load()
    out_dir, kvp_log = extract_upload(pdf_bytes, file_name, ont, fixture)
    mapped = resolve_and_map(out_dir, kvp_log, ont, intake_raw, form_override)
    result = {"upload_id": kvp_log["upload_id"], "out_dir": out_dir, "kvp_log": kvp_log, **mapped}
    if fill and mapped["status"] == "mapped":
        result["output"] = fill_and_save(out_dir, ont, mapped)
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", nargs="?", type=Path)
    ap.add_argument("--intake", type=Path, help="JSON answers to the ontology's intake questions")
    ap.add_argument("--form", help="only used when the branch (which selects the form) is not answered")
    ap.add_argument("--extraction-fixture", type=Path)
    ap.add_argument("--remap", type=Path, help="re-run ontology + mapping for an existing upload log folder")
    a = ap.parse_args(argv)
    intake_raw = json.loads(a.intake.read_text(encoding="utf-8")) if a.intake else None
    if a.remap:
        kvp_log = json.loads((a.remap / "kvp_extraction.json").read_text(encoding="utf-8"))
        if intake_raw is None and (a.remap / "template_mapping.json").exists():
            prev = json.loads((a.remap / "template_mapping.json").read_text(encoding="utf-8"))
            intake_raw = (prev.get("ontology_resolution") or {}).get("intake_given") or None
        ont = onto.load()
        mapped = resolve_and_map(a.remap, kvp_log, ont, intake_raw, a.form)
        if mapped["status"] == "mapped":
            print("filled:", fill_and_save(a.remap, ont, mapped)["path"])
        out = a.remap
    elif a.pdf:
        res = process_claim(a.pdf.read_bytes(), a.pdf.name, intake_raw, a.extraction_fixture, a.form)
        out = res["out_dir"]
        if res.get("output"):
            print("filled:", res["output"]["path"], *(["warnings:"] + res["output"]["warnings"] if res["output"]["warnings"] else []))
    else:
        ap.error("give a PDF or --remap")
    m = json.loads((out / "template_mapping.json").read_text(encoding="utf-8"))
    print(f"logs: {out}  [{m.get('status')}]")
    for k, v in m["summary"].items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            v = [q["id"] for q in v]
        print(f"  {k}: {v if not isinstance(v, list) or len(v) < 9 else len(v)}")


if __name__ == "__main__":
    sys.exit(main())
