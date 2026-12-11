"""
Template mapping: facts (+ ontology claim concepts) -> form data -> ontology rules -> validation -> format Y.

Order of authority (highest first):
  1. ontology rules            (ontology/jswindshields.ontology.json - the ultimate decider)
  2. intake answers / ontology derivations  (already shaped as claim.* facts)
  3. document facts            (via the form definition's kvp_mapping rules)
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

from pydantic import ValidationError

from . import form_render as fr
from .transforms import TRANSFORMS

REPO = Path(__file__).resolve().parent.parent


def find_definition(form_id: str) -> Path:
    for p in sorted(REPO.glob("form_schemas/*/*/*.definition.json")):
        if json.loads(p.read_text(encoding="utf-8")).get("form_id") == form_id:
            return p
    raise FileNotFoundError(f"no *.definition.json with form_id={form_id!r} under form_schemas/")


def load_model(definition_path: Path, data_model: str):
    file_name, cls_name = data_model.split(":")
    spec = importlib.util.spec_from_file_location(f"form_model_{definition_path.parent.name}",
                                                  definition_path.parent / file_name)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return getattr(mod, cls_name)


def _set(data: dict, path: str, value):
    parts = path.split(".")
    for p in parts[:-1]:
        data = data.setdefault(p, {})
    data[parts[-1]] = value


def _get(data: dict, path: str):
    return fr.get_path(data, path)


def _del(data: dict, path: str):
    parts = path.split(".")
    for p in parts[:-1]:
        data = data.get(p, {})
    data.pop(parts[-1], None)


def _validate_fieldwise(model_cls, data: dict):
    rejected = {}
    for _ in range(50):
        try:
            return model_cls.model_validate(data), rejected
        except ValidationError as e:
            for err in e.errors():
                path = ".".join(str(x) for x in err["loc"])
                if path not in rejected:
                    rejected[path] = {"type": err["type"], "error": err["msg"], "input": err.get("input")}
                    _del(data, path)
    raise RuntimeError("validation did not converge")


# ------------------------------------------------------------------ ontology rules
def _schema_yes_no(schema: dict | None) -> set[str]:
    """Paths of data_schema fields marked "x-yes-no": true (Yes/No answered by writing in a box)."""
    if not schema:
        return set()
    defs, out = schema.get("$defs", {}), set()

    def walk(node, path):
        if "$ref" in node:
            node = defs.get(node["$ref"].split("/")[-1], {})
        for sub in node.get("anyOf", []) + node.get("allOf", []):
            walk(sub, path)
        if node.get("x-yes-no"):
            out.add(path)
        for k, v in (node.get("properties") or {}).items():
            walk(v, f"{path}.{k}" if path else k)
    walk(schema, "")
    return out


def _yes_no_fields(definition: dict) -> list[str]:
    """Yes/No fields: '<field>#yes' / '<field>#no' anchor pairs, plus data_schema fields marked x-yes-no."""
    ids = {a["id"] for a in definition["anchors"]}
    pairs = {i[:-4] for i in ids if i.endswith("#yes") and i[:-4] + "#no" in ids}
    return sorted(pairs | _schema_yes_no(definition.get("data_schema")))


def _apply_ontology_rules(ontology: dict, definition: dict, data: dict, entries: dict) -> list[dict]:
    applied = []

    def entry(field):
        return entries.setdefault(field, {"field": field, "facts": [], "transform": None, "from_facts": {},
                                          "value": None, "notes": [], "review": False, "decided_by": None})

    rules = {r["id"]: r for r in ontology["rules"]}

    r = rules.get("driver_from_dl_only")
    if r:
        for f, e in entries.items():
            if f.startswith(r["form_field_prefix"]) and e["facts"] and not all(
                    any(x.startswith(p) for p in r["allowed_fact_prefixes"]) for x in e["facts"]):
                _del(data, f)
                e.update(value=None, decided_by=f"ontology:{r['id']}", status_hint="blank_by_rule")
                e["notes"].append(f"blanked: driver details only from the DL ({r['ref']})")
                applied.append({"rule": r["id"], "field": f, "action": "blanked"})

    r = rules.get("yes_no_always_no")
    if r:
        for f in _yes_no_fields(definition):
            prior = _get(data, f)
            _set(data, f, r["value"])
            e = entry(f)
            e.update(value=r["value"], decided_by=f"ontology:{r['id']}", review=False)
            note = f"set to No by rule ({r['ref']})"
            if prior is True:
                note += " - OVERRIDES the documents, which indicated Yes"
            e["notes"].append(note)
            e["overrode_document_value"] = prior if prior is not None else None
            applied.append({"rule": r["id"], "field": f, "action": "set No", "prior_value": prior})

    r = rules.get("state_full_name")
    if r:
        def walk(node, path=""):
            if isinstance(node, dict):
                for k, v in node.items():
                    walk(v, f"{path}.{k}" if path else k)
            elif isinstance(node, str) and re.search(r"\bTN\b", node):
                new = re.sub(r"\bTN\b", r["replace"]["TN"], node)
                _set(data, path, new)
                entry(path)["notes"].append(f"'TN' expanded to 'Tamil Nadu' ({r['ref']})")
                applied.append({"rule": r["id"], "field": path, "action": "expanded TN"})
        walk(data)
    return applied


# ------------------------------------------------------------------ format Y with render policy
def _font_size(a: dict, policy: dict) -> float:
    """Ontology font size; an anchor's size_class (e.g. workshop_address) picks render_policy.font_size_by_field."""
    return (policy.get("font_size_by_field") or {}).get(a.get("size_class"), policy.get("font_size", 9))


def _render_anchor(a: dict, form_data: dict, policy: dict, page_size: dict) -> dict:
    size, min_size = _font_size(a, policy), policy.get("min_font_size", 6)
    align = policy.get("text_align", "center")
    item = {"anchor": a["id"], "page": a["page"], "kind": a["kind"], "label": a.get("label")}
    m = policy.get("printer_safe_margin_mm", 0) * 72 / 25.4
    x0, y0, x1, y1 = a.get("label_rect") or a["rect"]
    if m and (x0 < m or y0 < m or x1 > page_size["width"] - m or y1 > page_size["height"] - m):
        item["margin_warning"] = f"within {policy['printer_safe_margin_mm']} mm printer margin"

    if a["kind"] in ("checkbox", "mark", "mask"):
        on = fr.test_when(a["when"], form_data)
        item["format_y"] = "marked" if on else "unmarked"
        if on and a["kind"] == "checkbox":
            yes_no = a["id"].endswith("#yes") or a["id"].endswith("#no")
            style = policy["marks"]["yes_no"] if yes_no else policy["marks"]["other_checkbox"]
            item["mark"] = {"style": style, "at": a.get("label_rect") if style.startswith("underline") else a["rect"]}
        elif on and a["kind"] == "mark":
            item["mark"] = {"style": policy["marks"]["am_pm"], "at": a["rect"]}
        return item

    val = fr.anchor_value(a, form_data)
    item["format_y"] = val
    if val is None:
        return item
    w, h = a["rect"][2] - a["rect"][0], a["rect"][3] - a["rect"][1]
    if a["kind"] == "comb":
        cells = a["cells"]
        if len(val) <= len(cells):
            cw = min(c[2] - c[0] for c in cells)
            ok = all(fr.text_width(ch, size) <= cw for ch in val)
            item["render"] = {"mode": "one_char_per_cell", "font_size": size, "align": "center", "fits": ok}
        elif policy.get("comb_overflow") == "continuous_text_centered":
            fit = fr.fit_line(val, w - 2, size, min_size)
            item["render"] = {"mode": "continuous_text_centered", "align": "center", **fit,
                              "note": f"{len(val)} characters > {len(cells)} boxes: printed unchanged as centred text "
                                      "across the box row (render policy comb_overflow)"}
        else:
            item["render"] = {"mode": "one_char_per_cell", "fits": False, "note": "more characters than boxes"}
    elif a["kind"] == "text":
        fit = fr.fit_line(val, w, size, min_size)
        if not fit["fits"] and a.get("shorten_to") == "before_comma" and "," in val:
            # small spot (e.g. a 29 mm Place box): print the first part only; long spots keep the full value
            short = val.split(",")[0].strip()
            item["format_y"], item["shortened_from"] = short, val
            fit = fr.fit_line(short, w, size, min_size)
            item["note"] = "too long for this spot: printed the part before the first comma"
        item["render"] = {"mode": "single_line", "align": align, **fit}
    elif a["kind"] == "multiline":
        item["render"] = {"mode": "wrapped", "align": align, **fr.fit_block(val, w, h, size, min_size)}
    elif a["kind"] == "image":
        item["render"] = {"mode": "image", "fits": True}
    return item


def _wrap_lines(text: str, widths: list[float], size: float) -> tuple[list[str], str]:
    """Greedy word wrap over printed lines of the given widths (pt) at a font size; returns (lines, overflow_text)."""
    words, lines, li = text.split(), [""] * len(widths), 0
    for i, w in enumerate(words):
        while li < len(widths):
            cand = f"{lines[li]} {w}".strip()
            if fr.text_width(cand, size) <= widths[li]:
                lines[li] = cand
                break
            if not lines[li]:          # a single word wider than the line: put it there anyway (flagged below)
                lines[li] = w
                break
            li += 1
        else:
            return lines, " ".join(words[i:])
    return lines, ""


def _render_flow(group: list, form_data: dict, policy: dict) -> dict:
    size = _font_size(group[0], policy)
    val = fr.anchor_value(group[0], form_data)
    if group[0]["kind"] == "text":     # one value over several printed lines (e.g. address lines)
        widths = [g["rect"][2] - g["rect"][0] for g in group]
        s, min_size = size, policy.get("min_font_size", 6)
        while True:
            lines, overflow = _wrap_lines(val or "", widths, s)
            fits = not overflow and all(fr.text_width(l, s) <= w for l, w in zip(lines, widths))
            if fits or s <= min_size:
                break
            s = round(s - 0.25, 2)
        item = {"anchor": [g["id"] for g in group], "page": group[0]["page"], "kind": "text_flow",
                "label": group[0].get("label"), "format_y": lines if val else None,
                "render": {"mode": "wrapped_lines", "font_size": s, "align": policy.get("text_align", "center"),
                           "fits": fits if val else True}}
        if overflow:
            item["render"]["overflow_text"] = overflow
        return item
    lines, overflow = fr.wrap_words(val or "", [g["max_chars"] for g in group])
    item = {"anchor": [g["id"] for g in group], "page": group[0]["page"], "kind": "comb_flow",
            "label": group[0].get("label"), "format_y": lines,
            "render": {"mode": "one_char_per_cell", "font_size": size, "align": "center", "fits": not overflow,
                       "capacity": [g["max_chars"] for g in group]}}
    if overflow:
        item["render"]["overflow_text"] = overflow
    return item


_GEOM_KEYS = ("rect", "baseline", "cells", "label_rect", "image_height_mm", "clear_guide", "fill", "align")


def render_plan(definition: dict, form_data: dict, policy: dict) -> list[dict]:
    """Every anchor's print instruction for the given form data (what form_filler.py draws)."""
    page_sizes = {p["index"]: p for p in definition["rendering"]["pages"]}
    plan, done = [], set()
    groups: dict[str, list] = {}
    for a in definition["anchors"]:
        if a.get("flow_group"):
            groups.setdefault(a["flow_group"], []).append(a)
    for a in definition["anchors"]:
        if a.get("flow_group"):
            g = a["flow_group"]
            if g in done:
                continue
            done.add(g)
            grp = sorted(groups[g], key=lambda x: x["flow_order"])
            item = _render_flow(grp, form_data, policy)
            item["geom"] = [{k: x[k] for k in _GEOM_KEYS if k in x} for x in grp]
        else:
            item = _render_anchor(a, form_data, policy, page_sizes[a["page"]])
            item["geom"] = {k: a[k] for k in _GEOM_KEYS if k in a}
        plan.append(item)
    return plan


def load_definition(form_id: str):
    def_path = find_definition(form_id)
    raw = def_path.read_bytes()
    definition = json.loads(raw)
    return def_path, raw, definition, load_model(def_path, definition["data_model"])


def default_policy(ontology: dict | None) -> dict:
    return (ontology or {}).get("render_policy") or {"font_size": 9, "min_font_size": 6, "text_align": "left",
                                                     "marks": {"yes_no": "tick", "am_pm": "ellipse", "other_checkbox": "tick"}}


def replan_with_edits(form_id: str, form_data: dict, edits: dict, ontology: dict | None) -> dict:
    """Apply reviewer edits ({field_path: value}) to validated form data, revalidate, and re-plan printing."""
    _, _, definition, model_cls = load_definition(form_id)
    data = json.loads(json.dumps(form_data))
    for path, value in (edits or {}).items():
        _set(data, path, None if value in ("", None) else value)
    obj, rejected = _validate_fieldwise(model_cls, data)
    fd = obj.model_dump(mode="json")
    plan = render_plan(definition, fd, default_policy(ontology))
    return {"form_data": fd, "rejected": rejected, "render_plan": plan,
            "print_problems": [p["anchor"] for p in plan if (p.get("render") or {}).get("fits") is False]}


# ------------------------------------------------------------------ main
def apply_mapping(facts: dict, form_id: str, ontology: dict | None = None) -> dict:
    def_path, raw_def, definition, model_cls = load_definition(form_id)
    mapping = definition.get("kvp_mapping")
    if not mapping:
        raise ValueError(f"{def_path.name} has no kvp_mapping section")
    policy = default_policy(ontology)

    # 1. document facts / claim concepts -> fields (kvp_mapping)
    data: dict = {}
    entries: dict[str, dict] = {}
    for rule in mapping["rules"]:
        res = TRANSFORMS[rule["transform"]](facts, rule)
        snapshot = {n: {k: facts[n].get(k) for k in ("value", "status", "confidence", "chosen", "needs_review", "reasons",
                                                     "precedence") if k in facts[n]}
                    for n in rule["facts"] if n in facts}
        origin = "intake/derivation" if all(n.startswith("claim.") for n in rule["facts"]) else "documents"
        entries[rule["field"]] = {"field": rule["field"], "facts": rule["facts"], "transform": rule["transform"],
                                  "from_facts": snapshot, "value": res["value"],
                                  "notes": res["notes"] + ([rule["note"]] if rule.get("note") else []),
                                  "review": res["review"] or bool(rule.get("review")),
                                  "decided_by": origin if res["value"] is not None else None}
        if res["value"] is not None:
            _set(data, rule["field"], res["value"])

    # 2. ontology rules override
    applied = _apply_ontology_rules(ontology, definition, data, entries) if ontology else []
    for f, why in (mapping.get("blank_by_rule") or {}).items():
        e = entries.setdefault(f, {"field": f, "facts": [], "transform": None, "from_facts": {}, "value": None,
                                   "notes": [], "review": False})
        e.update(decided_by="ontology:driver_from_dl_only", status_hint="blank_by_rule")
        e["notes"].append(why)

    # 3. validate
    form_obj, rejected = _validate_fieldwise(model_cls, data)
    form_data = form_obj.model_dump(mode="json")

    # 4. format Y
    page_sizes = {p["index"]: p for p in definition["rendering"]["pages"]}
    by_field: dict[str, list] = {}
    for a in definition["anchors"]:
        refs = set(fr.paths_in(a.get("value"))) | {p for t in a.get("fallback") or [] for p in fr.paths_in(t)}
        if a.get("when"):
            refs.add(a["when"]["path"])
        for r in refs:
            by_field.setdefault(r, []).append(a)
    groups: dict[str, list] = {}
    for a in definition["anchors"]:
        if a.get("flow_group"):
            groups.setdefault(a["flow_group"], []).append(a)

    fields = []
    for f, e in entries.items():
        if f in rejected:
            e["status"] = "rejected"
            e["validation_error"] = rejected[f]
        elif e.pop("status_hint", None) == "blank_by_rule":
            e["status"] = "blank_by_rule"
        elif e["value"] is None:
            e["status"] = "missing"
        else:
            e["status"] = "needs_review" if e["review"] else "filled"
        e["value_in_form"] = fr.get_path(form_data, f)
        rendered, done = [], set()
        for a in by_field.get(f, []):
            if a.get("flow_group"):
                if a["flow_group"] not in done:
                    done.add(a["flow_group"])
                    rendered.append(_render_flow(sorted(groups[a["flow_group"]], key=lambda x: x["flow_order"]),
                                                 form_data, policy))
                continue
            rendered.append(_render_anchor(a, form_data, policy, page_sizes[a["page"]]))
        e["format_y"] = rendered
        if any((r.get("render") or {}).get("fits") is False for r in rendered):
            e["status"] = "print_overflow"
            e["notes"].append("does not fit its printed field even at the minimum font size - must be shortened")
        fields.append(e)

    def pick(*st):
        return [e["field"] for e in fields if e["status"] in st]

    mapped = {e["field"] for e in fields}
    summary = {
        "filled": pick("filled"),
        "needs_review": pick("needs_review"),
        "set_by_ontology_rule": sorted({x["field"] for x in applied}),
        "blank_by_rule": pick("blank_by_rule"),
        "print_overflow": pick("print_overflow"),
        "rejected": pick("rejected"),
        "missing_from_documents": pick("missing"),
        "user_input_required": [f for f in mapping.get("user_input_fields", []) if f not in mapped],
        "not_on_template": mapping.get("not_on_template", {}),
        "missing_for_submission": form_obj.missing_for_submission() if hasattr(form_obj, "missing_for_submission") else None,
    }
    return {
        "form": {"form_id": definition["form_id"], "form_version": definition["form_version"],
                 "definition_path": str(def_path.relative_to(REPO)).replace("\\", "/"),
                 "definition_sha256": hashlib.sha256(raw_def).hexdigest(),
                 "template_path": definition["template"]["path"], "template_sha256": definition["template"]["sha256"]},
        "mapping_spec": mapping,
        "ontology_rules_applied": applied,
        "render_policy": policy,
        "fields": fields,
        "form_data": form_data,
        "summary": summary,
        "render_plan": render_plan(definition, form_data, policy),   # consumed by form_filler; not written to the log
    }
