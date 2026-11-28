"""
Format X -> canonical.

normalize(field_type, raw) returns:
  {"canonical": <str|int|None>, "format_x": <detected source format>, "valid": bool,
   "issues": [str], "extras": {...}}

Canonical conventions: dates ISO YYYY-MM-DD, month-year YYYY-MM, names UPPER with titles/suffixes
removed, identifiers UPPER without separators, amounts as plain decimal strings.
"""
from __future__ import annotations

import calendar
import datetime as dt
import re
from difflib import SequenceMatcher

BLANK_TOKENS = {"", "-", "--", "NA", "N/A", "NIL", "NONE", ":", "/", "0"}
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})
HONORIFICS = r"\b(MR|MRS|MS|MISS|SMT|SHRI|SRI|KUM|DR|M/S)\.?\s+"
STATES = ["TAMIL NADU", "TAMILNADU", "TN"]
AADHAAR_LIKE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
VID_LIKE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\b")


def mask_identity_numbers(text: str | None) -> str | None:
    """Defence in depth: never let a 12/16-digit Aadhaar number or VID reach a log."""
    if not text:
        return text
    text = VID_LIKE.sub(lambda m: "XXXX XXXX XXXX " + re.sub(r"\D", "", m.group())[-4:], text)
    return AADHAAR_LIKE.sub(lambda m: "XXXX XXXX " + re.sub(r"\D", "", m.group())[-4:], text)


def is_blank(raw: str | None) -> bool:
    return raw is None or raw.strip().upper().strip(" .:") in BLANK_TOKENS


def _out(canonical=None, format_x=None, valid=True, issues=None, extras=None):
    return {"canonical": canonical, "format_x": format_x, "valid": valid and canonical is not None,
            "issues": issues or [], "extras": extras or {}}


def _shape(s: str) -> str:
    """Describe a value's shape, e.g. 'TN01AB1234' -> 'AA99AA9999'."""
    return re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", s))


# ------------------------------------------------------------------ dates
_D_NUM = re.compile(r"(?<!\d)(\d{1,2})([-/.])(\d{1,2})\2(\d{4})(?!\d)")
_D_MON = re.compile(r"(?<!\d)(\d{1,2})([-\s/]?)([A-Za-z]{3,9})\.?[-\s/,]*(\d{4})(?!\d)")
_D_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)")


def norm_date(raw: str):
    found = []   # (start, end, year, month, day, format)
    for m in _D_ISO.finditer(raw):
        found.append((m.start(), m.end(), int(m.group(1)), int(m.group(2)), int(m.group(3)), "YYYY-MM-DD"))
    for m in _D_NUM.finditer(raw):
        sep = m.group(2)
        found.append((m.start(), m.end(), int(m.group(4)), int(m.group(3)), int(m.group(1)), f"DD{sep}MM{sep}YYYY"))
    for m in _D_MON.finditer(raw):
        mon = MONTHS.get(m.group(3).lower())
        if mon:
            label = "Mon" if len(m.group(3)) <= 4 else "Month"
            sep = m.group(2) or ""
            found.append((m.start(), m.end(), int(m.group(4)), mon, int(m.group(1)), f"DD{sep}{label}{sep}YYYY"))
    if not found:
        return _out(None, "unrecognised", False, [f"no date found in {raw!r}"])
    found.sort()
    start, end, y, mo, d, fmt = found[0]
    issues = [f"{len(found)} dates found; used the first"] if len(found) > 1 else []
    if raw[:start].strip() or raw[end:].strip():
        fmt = f"{fmt} (embedded in text)"
    try:
        return _out(dt.date(y, mo, d).isoformat(), fmt, True, issues)
    except ValueError as e:
        return _out(None, fmt, False, issues + [f"invalid date: {e}"])


def norm_month_year(raw: str):
    m = re.search(r"(?<!\d)(\d{1,2})[-/.](\d{4})(?!\d)", raw)
    if m and 1 <= int(m.group(1)) <= 12:
        return _out(f"{m.group(2)}-{int(m.group(1)):02d}", "MM-YYYY")
    m = re.search(r"([A-Za-z]{3,9})[-\s,]*(\d{4})", raw)
    if m and MONTHS.get(m.group(1).lower()):
        return _out(f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}", "Mon-YYYY")
    return _out(None, "unrecognised", False, [f"no month-year in {raw!r}"])


def norm_year(raw: str):
    m = re.search(r"(?<!\d)(19|20)\d{2}(?!\d)", raw)
    return _out(int(m.group()), "YYYY") if m else _out(None, "unrecognised", False, ["no year found"])


# ------------------------------------------------------------------ names / text
def norm_name(raw: str):
    s = re.sub(r"\(.*?\)", " ", raw)                     # "(GSTIN: 0)"
    s = re.sub(r"^\s*(S|D|W|C)\s*/\s*O\s+", "", s, flags=re.I)
    s = re.sub(HONORIFICS, "", " " + s.upper()).strip()
    s = re.sub(r"[^A-Z .']", " ", s)
    s = re.sub(r"\s+", " ", s.replace(".", " ")).strip()
    if not s:
        return _out(None, "unrecognised", False, ["empty after cleaning"])
    toks = s.split()
    initials = [i for i, t in enumerate(toks) if len(t) == 1]
    order = ("initial-first" if initials and initials[0] == 0 else
             "initial-last" if initials and initials[-1] == len(toks) - 1 else "no-initial")
    case = "UPPER" if raw.upper() == raw else ("Title" if raw.title() == raw else "Mixed")
    issues = []
    if raw.upper() != s and re.search(HONORIFICS, " " + raw.upper()):
        issues.append("title removed")
    return _out(s, f"{case}, {order}", True, issues, {"tokens": toks})


def norm_text(raw: str):
    s = re.sub(r"\s+", " ", raw).strip()
    return _out(s, "free text") if s else _out(None, "empty", False)


def norm_gender(raw: str):
    s = raw.upper()
    for g in ("FEMALE", "MALE", "TRANSGENDER"):
        if g in s:
            return _out(g, "word")
    if s.strip() in ("M", "F"):
        return _out({"M": "MALE", "F": "FEMALE"}[s.strip()], "letter")
    return _out(None, "unrecognised", False, [f"gender not recognised in {raw!r}"])


# ------------------------------------------------------------------ identifiers
def norm_regn(raw: str):
    s = re.sub(r"[\s\-.]", "", raw.upper())
    ok = bool(re.fullmatch(r"[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}|\d{2}BH\d{4}[A-Z]{1,2}", s))
    fmt = "spaced" if re.search(r"\s", raw.strip()) else ("hyphenated" if "-" in raw else "compact")
    return _out(s, f"{fmt} ({_shape(s)})", ok, [] if ok else [f"not a valid Indian registration number: {s}"])


def norm_chassis(raw: str):
    s = re.sub(r"\s", "", raw.upper())
    alnum = re.sub(r"[^A-Z0-9]", "", s)
    vin, suffix = alnum[:17], alnum[17:]
    ok = len(vin) == 17 and not re.search(r"[IOQ]", vin)
    fmt = "VIN~suffix" if "~" in s else ("VIN+suffix (no separator)" if suffix else "VIN")
    issues = [] if ok else [f"VIN part is not 17 valid characters: {vin}"]
    if suffix:
        issues.append(f"suffix '{suffix}' after the 17-character VIN kept in extras")
    return _out(vin, fmt, ok, issues, {"as_printed": s, "suffix": suffix or None})


def norm_engine(raw: str):
    s = re.sub(r"[\s\-]", "", raw.upper())
    return _out(s, _shape(s), bool(re.fullmatch(r"[A-Z0-9]{5,20}", s)))


def norm_dl(raw: str):
    s = re.sub(r"[\s\-/]", "", raw.upper())
    ok = bool(re.fullmatch(r"[A-Z]{2}\d{2}(19|20)\d{2}\d{7}", s))
    fmt = "SS99 YYYY9999999 (spaced)" if " " in raw.strip() else "compact"
    return _out(s, fmt, ok, [] if ok else [f"unexpected DL number shape: {_shape(s)}"])


def norm_pan(raw: str):
    s = re.sub(r"\s", "", raw.upper())
    ok = bool(re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", s))
    return _out(s, "AAAAA9999A", ok, [] if ok else [f"not a valid PAN: {s}"])


def norm_mobile(raw: str):
    d = re.sub(r"\D", "", raw)
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    ok = bool(re.fullmatch(r"[6-9]\d{9}", d))
    return _out(d if ok else None, "with +91" if raw.strip().startswith("+") else "10 digits", ok,
                [] if ok else [f"not a 10-digit Indian mobile: {raw!r}"])


def norm_email(raw: str):
    s = raw.strip().lower()
    ok = bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", s))
    return _out(s if ok else None, "email", ok, [] if ok else [f"not an email: {raw!r}"])


def norm_pincode(raw: str):
    m = re.search(r"(?<!\d)\d{6}(?!\d)", raw)
    return _out(m.group(), "999999") if m else _out(None, "unrecognised", False, ["no 6-digit pincode"])


def norm_last4(raw: str):
    d = re.sub(r"\D", "", raw)[-4:]
    return _out(d, "last 4 digits", len(d) == 4)


def norm_int(raw: str):
    m = re.search(r"\d+", raw.replace(",", ""))
    return _out(int(m.group()), "digits") if m else _out(None, "unrecognised", False, ["no integer"])


def norm_amount(raw: str):
    m = re.search(r"\d[\d,]*(\.\d{1,2})?", raw)
    if not m:
        return _out(None, "unrecognised", False, ["no amount"])
    fmt = "Indian grouping" if re.search(r"\d,\d\d,\d{3}", m.group()) else ("grouped" if "," in m.group() else "plain")
    return _out(f"{float(m.group().replace(',', '')):.2f}", fmt)


# ------------------------------------------------------------------ address
def norm_address(raw: str):
    s = re.sub(r"\s*[\r\n]+\s*", ", ", raw.strip())
    s = re.sub(r"\s+", " ", s).upper()
    extras = {}
    rel = re.match(r"^(S|D|W|C)\s*/\s*O\s*[:.]?\s*([A-Z .]+?)\s*(,|(?=\bNO\b)|(?=\d))", s)
    if rel:
        extras["relation"] = re.sub(r"\s+", " ", rel.group(2)).strip()
        s = s[rel.end():].lstrip(" ,")
    pin = re.search(r"(?<!\d)\d{6}(?!\d)", s)
    extras["pincode"] = pin.group() if pin else None
    core = s
    if pin:
        core = (core[:pin.start()] + core[pin.end():])
    core = re.sub(r"\b(PIN|PINCODE)\b[:\s-]*", " ", core)
    for st in STATES:
        core = re.sub(rf"[,\s-]*\b{st}\b[,\s-]*$", "", core.strip(" ,-"))
    core = re.sub(r"\s*,\s*,+", ",", core)
    core = re.sub(r"\s+", " ", core).strip(" ,-")
    core = re.sub(r"\s*-\s*$", "", core)
    extras["without_pincode_state"] = core
    house = re.search(r"(?<![A-Z0-9])\d+[A-Z]?\s*/\s*\d+", s)   # '28A/36' even when glued: '28A/36ARASAMARA'
    extras["house_number"] = re.sub(r"\s", "", house.group()) if house else None
    issues = [] if pin else ["no pincode in address"]
    return _out(s, "multi-line" if "\n" in raw else "single line", True, issues, extras)


NORMALISERS = {
    "date": norm_date, "month_year": norm_month_year, "year": norm_year, "name": norm_name, "text": norm_text,
    "gender": norm_gender, "regn_number": norm_regn, "chassis": norm_chassis, "engine": norm_engine,
    "dl_number": norm_dl, "pan": norm_pan, "mobile": norm_mobile, "email": norm_email, "pincode": norm_pincode,
    "last4": norm_last4, "integer": norm_int, "amount": norm_amount, "address": norm_address,
}


def normalize(field_type: str | None, raw: str | None) -> dict:
    if is_blank(raw):
        return _out(None, "blank", False, ["blank"])
    fn = NORMALISERS.get(field_type or "text", norm_text)
    return fn(raw)


# ------------------------------------------------------------------ comparison (for reconciliation)
def compare(ftype: str, a: dict, b: dict) -> str:
    """Return 'same' | 'equivalent' | 'similar' | 'different' for two normalised values."""
    va, vb = a.get("canonical"), b.get("canonical")
    if va is None or vb is None:
        return "different"
    if va == vb:
        return "same"
    if ftype == "name":
        ta = [t for t in a["extras"].get("tokens", []) if len(t) > 1]
        tb = [t for t in b["extras"].get("tokens", []) if len(t) > 1]
        if sorted(ta) == sorted(tb):
            return "equivalent"           # R KUMAR ~ KUMAR R ; SURESH A ~ SURESH
        if ta and tb and SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio() >= 0.8:
            return "similar"              # SURESH ~ SURESHH (one-letter spelling drift)
        return "different"
    if ftype == "address":
        ea, eb = a["extras"], b["extras"]
        if ea.get("pincode") and ea.get("pincode") == eb.get("pincode") and ea.get("house_number") and \
                ea.get("house_number") == eb.get("house_number"):
            return "equivalent"
        return "similar" if ea.get("pincode") and ea.get("pincode") == eb.get("pincode") else "different"
    if isinstance(va, str) and isinstance(vb, str) and SequenceMatcher(None, va, vb).ratio() >= 0.9:
        return "similar"
    return "different"
