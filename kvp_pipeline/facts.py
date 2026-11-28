"""
Reconcile page-level KVPs into vendor-neutral facts.

For each fact: gather every candidate (page, doc_type, key, raw X, canonical), pick the most
authoritative valid one (catalog source order, then confidence), and grade agreement of the rest.
"""
from __future__ import annotations

import re

from .catalog import FACTS
from .normalize import compare

REVIEW_CONFIDENCE = 0.75
TRANSPORT_CLASS = re.compile(r"\b(CAB|TAXI|GOODS|CARRIER|BUS|TRANSPORT|LGV|MGV|HGV|HPV|TRANS|LMV-?TR|CONTRACT)\b")


def _candidates(pages: list[dict], doc_type: str, key: str) -> list[dict]:
    out = []
    for p in pages:
        if p.get("doc_type") != doc_type:
            continue
        for kv in p.get("kvps", []):
            if kv["key"] == key:
                out.append({"page": p["page"], "doc_type": doc_type, "key": key, "status": kv["status"],
                            "raw_value": kv["raw_value"], "canonical": kv["canonical"], "valid": kv["valid"],
                            "confidence": kv["confidence"], "_norm": kv})
    return out


def _ordered_sources(spec: dict, rule: dict | None) -> list:
    """Ontology precedence: instructed document types first (in their order), then the catalog's remaining order."""
    if not rule:
        return spec["sources"]
    inst = rule["instructed"]
    first = [s for d in inst for s in spec["sources"] if s[0] == d]
    rest = [] if rule.get("strict") else [s for s in spec["sources"] if s[0] not in inst]
    return first + rest


def reconcile(pages: list[dict], precedence: dict | None = None) -> dict:
    """precedence: ontology source_precedence.facts ({fact: {"instructed": [doc_type], "strict": bool, "ref": str}})."""
    precedence = precedence or {}
    facts: dict[str, dict] = {}
    for name, spec in FACTS.items():
        rule = precedence.get(name)
        cands = []
        for rank, (doc_type, key) in enumerate(_ordered_sources(spec, rule)):
            for c in _candidates(pages, doc_type, key):
                c["source_rank"] = rank
                cands.append(c)
        present = [c for c in cands if c["status"] in ("present", "illegible") and c["canonical"] is not None]
        blank = [c for c in cands if c["status"] == "blank"]
        fact = {"type": spec["type"], "value": None, "extras": {}, "status": "missing", "confidence": 0.0,
                "chosen": None, "agreement": None, "needs_review": False, "reasons": [], "candidates": []}
        if present:
            ranked = sorted(present, key=lambda c: (not c["valid"], c["source_rank"], -c["confidence"]))
            best = ranked[0]
            matches = {"same": 0, "equivalent": 0, "similar": 0, "different": 0}
            for c in cands:
                c["match"] = "chosen" if c is best else (compare(spec["type"], best["_norm"], c["_norm"])
                                                         if c in present else c["status"])
                if c is not best and c in present:
                    matches[c["match"]] += 1
            conf = best["confidence"]
            if matches["same"] + matches["equivalent"]:
                conf = min(1.0, conf + 0.1 * (matches["same"] + matches["equivalent"]))
            fact.update(value=best["canonical"], extras=best["_norm"]["extras"], status="present",
                        confidence=round(conf, 2), agreement=matches,
                        chosen={k: best[k] for k in ("page", "doc_type", "key", "raw_value")})
            if not best["valid"]:
                fact["reasons"].append("chosen value failed validation: " + "; ".join(best["_norm"]["issues"]))
            if matches["different"]:
                fact["reasons"].append(f"{matches['different']} other document(s) disagree")
            if matches["similar"]:
                fact["reasons"].append(f"{matches['similar']} other document(s) differ slightly (spelling/format)")
            if conf < REVIEW_CONFIDENCE:
                fact["reasons"].append(f"low confidence {conf:.2f}")
            if rule:
                fact["precedence"] = {"instructed": rule["instructed"], "strict": bool(rule.get("strict")), "ref": rule.get("ref")}
                if best["doc_type"] not in rule["instructed"]:
                    fact["reasons"].append(f"instructed source {rule['instructed']} not available; "
                                           f"taken from {best['doc_type']} ({rule.get('ref')})")
            fact["needs_review"] = bool(fact["reasons"])
        elif blank:
            fact.update(status="blank", chosen={k: blank[0][k] for k in ("page", "doc_type", "key", "raw_value")},
                        confidence=blank[0]["confidence"])
            for c in cands:
                c["match"] = c["status"]
        fact["candidates"] = [{k: c.get(k) for k in ("page", "doc_type", "key", "status", "raw_value", "canonical",
                                                    "confidence", "match")} for c in cands]
        facts[name] = fact

    # ---- derived facts
    vclass = (facts.get("vehicle.class", {}).get("value") or "").upper()
    has_permit = any(p.get("doc_type") == "vehicle_permit" for p in pages)
    has_fitness = any(p.get("doc_type") == "fitness_certificate" for p in pages)
    is_transport = bool(TRANSPORT_CLASS.search(vclass)) or has_permit
    facts["vehicle.is_transport"] = {
        "type": "boolean", "value": is_transport if (vclass or has_permit) else None,
        "status": "derived" if (vclass or has_permit) else "missing", "confidence": 0.9 if vclass else 0.6,
        "needs_review": False, "derived_from": {"vehicle.class": vclass or None, "permit_present": has_permit,
                                                "fitness_certificate_present": has_fitness},
        "reasons": []}
    return facts
