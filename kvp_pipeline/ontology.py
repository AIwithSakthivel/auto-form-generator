"""
Business ontology (ontology/jswindshields.ontology.json, derived from instructions/JSWindshields_Instructions.txt).

The ontology is the ULTIMATE DECIDER. This module:
  - verifies the ontology still matches the instruction file it was derived from,
  - parses the user's intake answers (only the questions the ontology defines),
  - derives claim concepts (narration, occupants, bank details, workshop, declaration, form selection ...),
  - builds the output file name and the branch/insurer catalog for the app.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from zoneinfo import ZoneInfo

from .normalize import norm_amount, norm_date

REPO = Path(__file__).resolve().parent.parent
import os  # noqa: E402

# One deployment = one client. CLIENT_ONTOLOGY selects the client's rules file (relative to the repo root).
ONTOLOGY_PATH = REPO / os.environ.get("CLIENT_ONTOLOGY", "ontology/jswindshields.ontology.json")
LOCAL_TZ = ZoneInfo("Asia/Kolkata")


class OntologyStale(RuntimeError):
    pass


def load(path: Path = ONTOLOGY_PATH) -> dict:
    ont = json.loads(path.read_text(encoding="utf-8"))
    src = REPO / ont["source"]["file"]
    actual = hashlib.sha256(src.read_bytes()).hexdigest()
    if actual != ont["source"]["sha256"]:
        raise OntologyStale(f"{src.name} changed (sha256 {actual[:12]}...) since {path.name} was derived from it "
                            f"({ont['source']['sha256'][:12]}...). Re-derive the ontology before filling forms.")
    ont["_path"] = str(path.relative_to(REPO)).replace("\\", "/")
    ont["_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    return ont


def branch_catalog(ont: dict) -> list[dict]:
    """Branches and the insurers available at each - drives the app's branch and insurer screens."""
    return [{"id": bid, "display": b["display"], "file_code": b["file_code"], "address": b["address"],
             "insurers": [{"id": i["id"], "display": i["display"], "form_id": i["form_id"]} for i in b["insurers"]]}
            for bid, b in ont["entities"]["branches"].items()]


def _insurer(ont: dict, branch: str | None, insurer_id: str | None) -> dict | None:
    if not branch or not insurer_id:
        return None
    return next((i for i in ont["entities"]["branches"][branch]["insurers"] if i["id"] == insurer_id), None)


# ------------------------------------------------------------------ intake
_ALIASES = {
    "branch": {"dharmapuri": "dharmapuri", "dpi": "dharmapuri", "dp": "dharmapuri", "b1": "dharmapuri",
               "tiruvannamalai": "tiruvannamalai", "thiruvannamalai": "tiruvannamalai", "tvm": "tiruvannamalai",
               "b2": "tiruvannamalai"},
    "claim_mode": {"cashless": "cashless", "non_cashless": "non_cashless", "noncashless": "non_cashless",
                   "reimbursement": "non_cashless"},
    "accident_type": {"stone_hit": "stone_hit", "stone": "stone_hit",
                      "tree_branch_moving": "tree_branch_moving", "tree_branch_parked": "tree_branch_parked",
                      "other": "other", "manual": "other"},
}


def _key(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(s).strip().lower()).strip("_")


def _parse_time(raw: str):
    """Accepts 'hh:mm AM/PM' (12h) or 'HH:MM' (24h, e.g. from a phone time picker)."""
    s = str(raw).strip()
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})\s*([AaPp])\.?\s*[Mm]\.?", s)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), m.group(3).upper()
        if not (1 <= h <= 12 and 0 <= mi <= 59):
            return None, f"invalid 12-hour time {raw!r}"
        return dt.time((h % 12) + (12 if ap == "P" else 0), mi).isoformat(timespec="minutes"), None
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", s)
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return dt.time(int(m.group(1)), int(m.group(2))).isoformat(timespec="minutes"), None
    return None, f"expected 'hh:mm AM/PM' or 'HH:MM', got {raw!r}"


def parse_intake(ont: dict, raw: dict | None) -> dict:
    raw = raw or {}
    answers, errors, ask = {}, [], []
    for q in ont["intake"]["questions"]:
        qid, val = q["id"], raw.get(q["id"])
        cond = q.get("required_if") or {}
        required = q["required"] or (bool(cond) and all(
            (answers.get(k) or {}).get("value") == v for k, v in cond.items()))
        if cond and not required:
            continue                       # only asked / used when its condition holds (e.g. accident_type == other)
        if val in (None, ""):
            if required:
                ask.append({"id": qid, "ask": q["ask"], "ref": q["ref"]})
            continue
        parsed, err = None, None
        if q["type"] == "enum":
            parsed = _ALIASES.get(qid, {}).get(_key(val), _key(val))
            if parsed not in q["values"]:
                parsed, err = None, f"{val!r} is not one of {q['values']}"
        elif q["type"] == "insurer_for_branch":
            branch = (answers.get("branch") or {}).get("value")
            ins = _insurer(ont, branch, _key(val))
            if ins:
                parsed = ins["id"]
            else:
                avail = [i["id"] for i in ont["entities"]["branches"][branch]["insurers"]] if branch else []
                err = f"{val!r} is not an insurer for branch {branch!r} (available: {avail})"
        elif q["type"] == "date":
            n = norm_date(str(val))
            parsed, err = (n["canonical"], None) if n["valid"] else (None, f"not a valid date: {val!r}")
        elif q["type"] == "time_12h":
            parsed, err = _parse_time(val)
        elif q["type"] == "amount":
            n = norm_amount(str(val))
            parsed, err = (n["canonical"], None) if n["valid"] else (None, f"not an amount: {val!r}")
        else:
            parsed = re.sub(r"\s+", " ", str(val)).strip()
            if q.get("max_length") and len(parsed) > q["max_length"]:
                parsed, err = None, f"longer than {q['max_length']} characters"
        if err:
            errors.append({"id": qid, "error": err})
            if required:
                ask.append({"id": qid, "ask": q["ask"], "ref": q["ref"], "because": err})
        else:
            answers[qid] = {"value": parsed, "as_given": val}
    unknown = [k for k in raw if k not in {q["id"] for q in ont["intake"]["questions"]} and not k.startswith("_")]
    return {"answers": answers, "errors": errors, "questions_to_ask": ask, "ignored_keys": unknown}


# ------------------------------------------------------------------ derivations
def derive(ont: dict, intake: dict, today: dt.date | None = None) -> tuple[dict, dict]:
    """Returns (claim_concepts, form_selection). Each concept: {value, decided_by, rule_id, ref}."""
    a = {k: v["value"] for k, v in intake["answers"].items()}
    today = today or dt.datetime.now(LOCAL_TZ).date()
    claim = {}
    branch = ont["entities"]["branches"].get(a.get("branch")) if a.get("branch") else None

    def put(name, value, d, by="derivation", note=None):
        claim[name] = {"value": value, "decided_by": by, "rule_id": d["id"], "ref": d["ref"]}
        if note:
            claim[name]["note"] = note

    for d in ont["derivations"]:
        src = d["from"].split(".", 1)[1]
        if src not in a:
            continue
        v = a[src]
        if d["id"] == "narration_from_accident_type":
            if ont["accident_types"][v].get("manual"):       # typed by the user: printed as given
                if a.get("accident_description"):
                    put(d["sets"], a["accident_description"], d, by="intake", note="accident described by the user")
            else:
                put(d["sets"], ont["accident_types"][v]["description"], d)
        elif d["id"] == "occupants_from_vehicle_state":
            state = a.get("vehicle_state") if ont["accident_types"][v].get("manual") else ont["accident_types"][v]["vehicle_state"]
            if state in d["map"]:
                put(d["sets"], d["map"][state], d)
        elif d["id"] == "bank_details_if_cashless":
            if v == "cashless":
                put(d["sets"], ont["entities"]["bank_for_cashless"], d)
            else:
                put(d["sets"], None, d, note="non-cashless: bank details left blank")
        elif d["id"] == "declaration_date_today":
            put(d["sets"], today.isoformat(), d)
        elif d["id"] == "declaration_place_from_branch" and branch:
            put(d["sets"], branch["display"], d)
        elif d["id"] == "workshop_from_branch" and branch:
            put(d["sets"], ont["entities"]["business"]["name"], d)
            put("claim.workshop_address", branch["address"], d)
            put("claim.workshop_phone", branch["phone"], d)
        elif d["id"] == "form_from_insurer":
            continue
        elif d["id"] == "insurer_office_from_insurer":
            ins = _insurer(ont, a.get("branch"), v)
            if ins and ins.get("office"):
                put(d["sets"], {k: ins["office"][k] for k in ("name", "lines") if k in ins["office"]}, d)
        elif "from" in d and d["from"].startswith("intake."):
            put(d["sets"], v, d, by="intake")

    form = {"branch": a.get("branch"), "insurer": a.get("insurer"), "form_id": None, "status": "branch/insurer not given"}
    if branch:
        form.update(branch_display=branch["display"], branch_file_code=branch["file_code"])
        ins = _insurer(ont, a.get("branch"), a.get("insurer"))
        if ins:
            form.update(insurer_display=ins["display"], insurer_file_short=ins["file_short"], form_id=ins["form_id"],
                        status="selected")
        elif not branch["insurers"]:
            form["status"] = f"no insurer forms available yet for {branch['display']}"
        else:
            form["status"] = "insurer not given"
    return claim, form


def claim_facts(claim: dict) -> dict:
    """Shape claim concepts like reconciled facts so kvp_mapping rules can reference them uniformly."""
    return {name: {"type": "ontology", "value": c["value"], "extras": {}, "status": "present" if c["value"] is not None
                   else "blank", "confidence": 1.0, "needs_review": False, "reasons": [],
                   "chosen": {"decided_by": c["decided_by"], "rule_id": c["rule_id"], "ref": c["ref"]}}
            for name, c in claim.items()}


def output_file_name(ont: dict, form_sel: dict, customer_name: str | None) -> str:
    """{insurer_file_short}_{customer_name}_{branch_file_code}.pdf - e.g. Oriental_R_KUMAR_TVM.pdf"""
    cust = re.sub(r"[^A-Z0-9_]", "", re.sub(r"\s+", "_", (customer_name or "CUSTOMER").strip().upper())) or "CUSTOMER"
    cust = re.sub(r"_+", "_", cust).strip("_")
    return ont["output"]["file_name"].format(insurer_file_short=form_sel["insurer_file_short"], customer_name=cust,
                                            branch_file_code=form_sel["branch_file_code"])
