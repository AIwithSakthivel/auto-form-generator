"""
Named transforms referenced by a form definition's `kvp_mapping.rules[].transform`.

Each transform gets the reconciled facts and the rule, and returns
  {"value": <value in the form's data type> | None, "notes": [str], "review": bool}
Format X -> canonical already happened in normalize.py; these handle form-specific meaning
(e.g. which licence validity applies) and shape (e.g. address without pincode).
"""
from __future__ import annotations

import re

from .normalize import compare


def _fact(facts, name):
    f = facts.get(name) or {}
    return f if f.get("status") in ("present", "derived") else None


def _first(facts, rule):
    for name in rule["facts"]:
        f = _fact(facts, name)
        if f is not None:
            return name, f
    return None, None


def copy(facts, rule):
    name, f = _first(facts, rule)
    if not f:
        blank = next((facts[n] for n in rule["facts"] if (facts.get(n) or {}).get("status") == "blank"), None)
        if blank and blank.get("chosen"):
            c = blank["chosen"]
            return {"value": None, "notes": [f"printed blank ({c['raw_value'] or 'empty'}) on {c['doc_type']} page {c['page']}"],
                    "review": False}
        return {"value": None, "notes": ["no uploaded document contains this value"], "review": False}
    return {"value": f["value"], "notes": [f"from {name}"], "review": f.get("needs_review", False)}


def address_without_pincode(facts, rule):
    name, f = _first(facts, rule)
    if not f:
        return {"value": None, "notes": ["no address found"], "review": False}
    core = f["extras"].get("without_pincode_state") or f["value"]
    notes = [f"from {name}; pincode and state removed (pincode has its own field)"]
    if f["extras"].get("relation"):
        notes.append(f"leading 'S/O {f['extras']['relation']}' removed")
    return {"value": core, "notes": notes, "review": f.get("needs_review", False)}


STATE_ABBREV = re.compile(r"\b(TN|TAMILNADU)\b", re.I)


def address_with_state(facts, rule):
    """Address without pincode (own field); state kept but always spelled 'Tamil Nadu' (ontology rule state_full_name);
    repeated consecutive parts (town = district) collapsed."""
    name, f = _first(facts, rule)
    if not f:
        return {"value": None, "notes": ["no address found"], "review": False}
    s = f["value"]
    pin = f["extras"].get("pincode")
    if pin:
        s = s.replace(pin, " ")
    s = re.sub(r"\b(PIN|PINCODE)\b[:\s-]*", " ", s, flags=re.I)
    parts, notes = [], [f"from {name}; pincode removed (own field)"]
    for p in re.split(r"\s*,\s*", s):
        p = re.sub(r"\s+", " ", p).strip(" -")
        if STATE_ABBREV.search(p):
            p = STATE_ABBREV.sub("TAMIL NADU", p)
            notes.append("state abbreviation expanded to 'Tamil Nadu' (rule state_full_name, S2/S9)")
        if p and (not parts or parts[-1].upper() != p.upper()):
            parts.append(p)
        elif p:
            notes.append(f"repeated part '{p}' collapsed")
    if f["extras"].get("relation"):
        notes.append(f"leading 'S/O {f['extras']['relation']}' removed")
    return {"value": ", ".join(parts), "notes": notes, "review": f.get("needs_review", False)}


def pincode_from_address(facts, rule):
    name, f = _first(facts, rule)
    pin = f["extras"].get("pincode") if f else None
    return {"value": pin, "notes": [f"pincode taken from {name}"] if pin else ["no pincode found"], "review": False}


def bool_from_presence(facts, rule):
    """Present non-empty value -> True; label printed but empty -> False (review); absent -> None."""
    f = facts.get(rule["facts"][0]) or {}
    if f.get("status") == "present":
        return {"value": True, "notes": [f"{rule['facts'][0]} = {f['value']!r}"], "review": False}
    if f.get("status") == "blank":
        return {"value": False, "notes": [f"{rule['facts'][0]} printed blank on the source document - "
                                          "inferred no interest; please confirm"], "review": True}
    return {"value": None, "notes": ["source field not found"], "review": False}


def licence_validity_for_vehicle(facts, rule):
    transport = (facts.get("vehicle.is_transport") or {}).get("value")
    t, nt = _fact(facts, "licence.valid_till_transport"), _fact(facts, "licence.valid_till_non_transport")
    if transport is True:
        if t:
            return {"value": t["value"], "notes": ["vehicle is a transport vehicle -> transport (T) validity used"],
                    "review": t.get("needs_review", False)}
        return {"value": None, "notes": ["transport vehicle but the licence shows no transport validity"],
                "review": True}
    if nt:
        notes = ["non-transport (NT) validity used"]
        if transport is None:
            notes.append("vehicle class unknown - confirm the right validity")
        return {"value": nt["value"], "notes": notes, "review": transport is None}
    return {"value": None, "notes": ["no licence validity found"], "review": False}


def relationship_if_same_person(facts, rule):
    a, b = _fact(facts, rule["facts"][0]), _fact(facts, rule["facts"][1])
    if not (a and b):
        return {"value": None, "notes": ["need both names to infer the relationship"], "review": False}
    m = compare("name", {"canonical": a["value"], "extras": a["extras"]}, {"canonical": b["value"], "extras": b["extras"]})
    if m in ("same", "equivalent"):
        return {"value": "self", "notes": [f"driver '{a['value']}' matches insured '{b['value']}' ({m})"],
                "review": True}
    return {"value": None, "notes": [f"driver '{a['value']}' differs from insured '{b['value']}' - ask the user"],
            "review": True}


def purpose_from_vehicle_class(facts, rule):
    f = _fact(facts, "vehicle.class")
    transport = (facts.get("vehicle.is_transport") or {}).get("value")
    if not f:
        return {"value": None, "notes": ["vehicle class unknown"], "review": False}
    if transport:
        return {"value": f"Commercial - {f['value']} (hire / reward)", "notes": [
            f"suggested from vehicle class '{f['value']}' and permit; purpose AT THE TIME of the accident must be confirmed"],
            "review": True}
    return {"value": "Private use", "notes": [f"suggested from vehicle class '{f['value']}'"], "review": True}


def pick_key(facts, rule):
    """One key of a structured fact, e.g. rule key='ifsc' of claim.bank_details."""
    name, f = _first(facts, rule)
    if not f:
        return {"value": None, "notes": [f"{rule['facts'][0]} not set"], "review": False}
    v = (f["value"] or {}).get(rule["key"]) if isinstance(f["value"], dict) else None
    return {"value": v, "notes": [f"{rule['key']} from {name}"], "review": False}


def join_facts(facts, rule):
    """Present values of all listed facts joined with rule['sep'] (default ', ')."""
    parts = [str(f["value"]) for n in rule["facts"] if (f := _fact(facts, n)) is not None and f["value"] not in (None, "")]
    if not parts:
        return {"value": None, "notes": ["none of the facts is set"], "review": False}
    return {"value": rule.get("sep", ", ").join(parts), "notes": [f"joined from {', '.join(rule['facts'])}"], "review": False}


def age_at_accident(facts, rule):
    """Age in whole years on the accident date (selector claim.accident_date; today if absent) from a date of birth."""
    import datetime as dt
    name, f = _first(facts, rule)
    if not f:
        return {"value": None, "notes": ["no date of birth"], "review": False}
    dob = dt.date.fromisoformat(str(f["value"])[:10])
    acc = (facts.get("claim.accident_date") or {}).get("value")
    on = dt.date.fromisoformat(str(acc)[:10]) if acc else dt.date.today()
    age = on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))
    return {"value": age, "notes": [f"from {name} {dob.isoformat()} on {'accident date' if acc else 'today'} {on.isoformat()}"],
            "review": f.get("needs_review", False)}


_DATE_TOKEN = re.compile(r"\b\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}\b")


def vehicle_classes_list(facts, rule):
    """'LMV-TR 13-08-2018; MCWG 05-02-2015; LMV 05-02-2015' -> 'LMV-TR, MCWG, LMV' (dates dropped, order kept)."""
    name = rule["facts"][0]
    f = facts.get(name) or {}
    if f.get("status") not in ("present", "derived", "illegible") or not f.get("value"):
        return {"value": None, "notes": ["no vehicle classes on the licence"], "review": False}
    out = []
    for part in re.split(r"[;,\n]+", _DATE_TOKEN.sub(" ", str(f["value"]))):
        p = re.sub(r"\s+", " ", part).strip(" -:")
        if p and p.upper() not in (x.upper() for x in out):
            out.append(p)
    return {"value": ", ".join(out) or None, "notes": [f"from {name}; validity dates removed"],
            "review": f.get("needs_review", False) or f.get("status") == "illegible"}


def hire_or_own_use(facts, rule):
    transport = (facts.get("vehicle.is_transport") or {}).get("value")
    if transport is None:
        return {"value": None, "notes": ["vehicle class unknown"], "review": False}
    cls = (_fact(facts, "vehicle.class") or {}).get("value")
    return {"value": "hire" if transport else "own use",
            "notes": [f"suggested from vehicle class '{cls}'" + (" and permit" if transport else "") +
                      "; use AT THE TIME of the accident must be confirmed"], "review": True}


TRANSFORMS = {
    "pick_key": pick_key,
    "join_facts": join_facts,
    "age_at_accident": age_at_accident,
    "vehicle_classes_list": vehicle_classes_list,
    "hire_or_own_use": hire_or_own_use,
    "copy": copy,
    "address_without_pincode": address_without_pincode,
    "address_with_state": address_with_state,
    "pincode_from_address": pincode_from_address,
    "bool_from_presence": bool_from_presence,
    "licence_validity_for_vehicle": licence_validity_for_vehicle,
    "relationship_if_same_person": relationship_if_same_person,
    "purpose_from_vehicle_class": purpose_from_vehicle_class,
}
