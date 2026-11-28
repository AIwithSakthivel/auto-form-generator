"""
Score an extraction log against a hand-labelled reference.

  .venv\\Scripts\\python -m kvp_pipeline.evaluate logs\\uploads\\<upload_id> kvp_pipeline\\eval\\user_document_1.golden.json

Metrics: page doc-type accuracy; key recall (reference keys found); canonical accuracy (normalised values
equal - what matters for filling); raw exact-match rate (format X transcription fidelity).
Writes evaluation.json next to the logs.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import catalog
from .normalize import normalize


def evaluate(log_dir: Path, golden_path: Path) -> dict:
    log = json.loads((log_dir / "kvp_extraction.json").read_text(encoding="utf-8"))
    gold = json.loads(golden_path.read_text(encoding="utf-8"))
    pages = {p["page"]: p for p in log["pages"]}
    doc_ok, total, found, canon_ok, raw_ok, misses = 0, 0, 0, 0, 0, []
    for gp in gold["pages"]:
        g, p = gp["result"], pages.get(gp["page"], {})
        if p.get("doc_type") == g["doc_type"]:
            doc_ok += 1
        got = {kv["key"]: kv for kv in p.get("kvps", [])}
        for f in g["fields"]:
            if f["status"] == "illegible":
                continue                            # reference itself uncertain - not scored
            total += 1
            kv = got.get(f["key"])
            exp = normalize(catalog.field_type(g["doc_type"], f["key"]), f["raw_value"] if f["status"] != "blank" else None)
            if not kv:
                misses.append({"page": gp["page"], "key": f["key"], "expected": f["raw_value"], "got": None, "why": "not extracted"})
                continue
            found += 1
            if kv["canonical"] == exp["canonical"]:
                canon_ok += 1
            else:
                misses.append({"page": gp["page"], "key": f["key"], "expected": f["raw_value"], "got": kv["raw_value"],
                               "expected_canonical": exp["canonical"], "got_canonical": kv["canonical"], "why": "value differs"})
            if (kv["raw_value"] or "") == (f["raw_value"] or "") or (f["status"] == "blank" and kv["status"] == "blank"):
                raw_ok += 1
    res = {
        "reference": str(golden_path), "upload_id": log["upload_id"],
        "doc_type_accuracy": f"{doc_ok}/{len(gold['pages'])}",
        "key_recall": round(found / total, 3) if total else None,
        "canonical_accuracy": round(canon_ok / total, 3) if total else None,
        "raw_exact_match": round(raw_ok / total, 3) if total else None,
        "scored_keys": total, "mismatches": misses,
    }
    (log_dir / "evaluation.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return res


if __name__ == "__main__":
    r = evaluate(Path(sys.argv[1]), Path(sys.argv[2]))
    print({k: v for k, v in r.items() if k != "mismatches"})
    for m in r["mismatches"]:
        print("  ", m)
