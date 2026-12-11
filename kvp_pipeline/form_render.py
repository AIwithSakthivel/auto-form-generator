"""
Format Y: render form data into each anchor's printed string, following the form definition's
`rendering` rules (same semantics as form_schemas/.../source/preview_fill.js). Shared with the PDF filler.
"""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
ONES = ["", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE", "TEN", "ELEVEN", "TWELVE",
        "THIRTEEN", "FOURTEEN", "FIFTEEN", "SIXTEEN", "SEVENTEEN", "EIGHTEEN", "NINETEEN"]
TENS = ["", "", "TWENTY", "THIRTY", "FORTY", "FIFTY", "SIXTY", "SEVENTY", "EIGHTY", "NINETY"]


def _d(v) -> dt.date:
    return v if isinstance(v, dt.date) else dt.date.fromisoformat(str(v)[:10])


def _t(v) -> dt.time:
    return v if isinstance(v, dt.time) else dt.time.fromisoformat(str(v))


def _two(n: int) -> str:
    return ONES[n] if n < 20 else TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")


def _three(n: int) -> str:
    head = ONES[n // 100] + " HUNDRED" if n >= 100 else ""
    tail = _two(n % 100) if n % 100 else ""
    return (head + (" " if head and tail else "") + tail).strip()


def _words(n: int) -> str:
    if n == 0:
        return "ZERO"
    parts = []
    for size, name in ((10_000_000, "CRORE"), (100_000, "LAKH"), (1000, "THOUSAND")):
        if n >= size:
            parts.append(_words(n // size) + " " + name)
            n %= size
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def _inr(v) -> str:
    q = f"{Decimal(str(v)):.2f}"
    whole, frac = q.split(".")
    last3, rest = whole[-3:], whole[:-3]
    rest = re.sub(r"\B(?=(\d{2})+(?!\d))", ",", rest)
    return (rest + "," if rest else "") + last3 + "." + frac


def _inr_words(v) -> str:
    whole, frac = f"{Decimal(str(v)):.2f}".split(".")
    s = "RUPEES " + _words(int(whole))
    if int(frac):
        s += " AND " + _two(int(frac)) + " PAISE"
    return s + " ONLY"


def _ordinal(n: int) -> str:
    suf = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf}"


FORMATTERS = {
    "upper": lambda v: str(v).upper(),
    "upper_compact": lambda v: re.sub(r"\s+", "", str(v).upper()),
    "vehicle_reg": lambda v: re.sub(r"[\s\-.]+", "", str(v).upper()),
    "digits": lambda v: re.sub(r"\D", "", str(v)),
    "int": lambda v: str(int(v)),
    "date_ddmmyyyy": lambda v: _d(v).strftime("%d%m%Y"),
    "date_dmy": lambda v: _d(v).strftime("%d/%m/%Y"),
    "time_hhmm_12h": lambda v: f"{(_t(v).hour % 12) or 12:02d}{_t(v).minute:02d}",
    "time_12h": lambda v: f"{(_t(v).hour % 12) or 12:02d}:{_t(v).minute:02d} {'AM' if _t(v).hour < 12 else 'PM'}",
    "day_ordinal": lambda v: _ordinal(_d(v).day),
    "month_year": lambda v: f"{MONTHS[_d(v).month - 1]} {_d(v).year}",
    "inr": _inr,
    "inr_words": _inr_words,
    "yes_no": lambda v: "YES" if v else "NO",
    # added for New India (see form_schemas/new_india_assurance/...): printed "20" year stubs, AM/PM tokens, table years
    "time_hm_12h": lambda v: f"{(_t(v).hour % 12) or 12:02d}:{_t(v).minute:02d}",
    "date_dm_slash": lambda v: _d(v).strftime("%d/%m/"),
    "year_yy": lambda v: _d(v).strftime("%y"),
    "year": lambda v: str(v)[:4],
    "month_name": lambda v: MONTHS[_d(v).month - 1],
}

PLACEHOLDER = re.compile(r"\{([^}|]+)(?:\|([a-z_0-9]+))?\}")


def get_path(data, path: str):
    cur = data
    for part in re.sub(r"\[(\d+)\]", r".\1", path).split("."):
        if cur is None:
            return None
        if isinstance(cur, list):
            idx = int(part)
            cur = cur[idx] if idx < len(cur) else None
        elif isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def paths_in(template: str) -> list[str]:
    return [m.group(1) for m in PLACEHOLDER.finditer(template or "")]


def render_template(template: str, data) -> str | None:
    """None when a mandatory placeholder (outside [[ ]]) is empty."""
    dead = False

    def sub(s: str, optional: bool) -> str:
        nonlocal dead
        bad = False

        def rep(m):
            nonlocal bad
            v = get_path(data, m.group(1))
            if v is None or v == "":
                bad = True
                return ""
            return FORMATTERS[m.group(2)](v) if m.group(2) else str(v)

        out = PLACEHOLDER.sub(rep, s)
        if bad and not optional:
            dead = True
        return "" if bad else out

    out = re.sub(r"\[\[(.*?)\]\]", lambda m: sub(m.group(1), True), template)
    out = sub(out, False)
    return None if dead else out


def anchor_value(anchor: dict, data) -> str | None:
    v = render_template(anchor["value"], data) if anchor.get("value") else None
    for fb in anchor.get("fallback") or []:
        if v is not None:
            break
        v = render_template(fb, data)
    return v


def test_when(when: dict, data) -> bool:
    v = get_path(data, when["path"])
    op = when["op"]
    if op == "true":
        return v is True
    if op == "false":
        return v is False
    if op == "eq":
        return v == when.get("value")
    if op == "not_null":
        return v not in (None, "")
    if op in ("am", "pm"):
        return v is not None and ((_t(v).hour < 12) == (op == "am"))
    return False


# ------------------------------------------------------------------ print fit (real font metrics)
from reportlab.pdfbase.pdfmetrics import stringWidth  # noqa: E402

FONT = "Helvetica"


def text_width(s: str, size: float) -> float:
    return stringWidth(s, FONT, size)


def fit_line(text: str, width: float, size: float, min_size: float) -> dict:
    s = size
    while text_width(text, s) > width and s > min_size:
        s = round(s - 0.25, 2)
    return {"font_size": s, "fits": text_width(text, s) <= width, "text_width_pt": round(text_width(text, s), 1),
            "box_width_pt": round(width, 1)}


def wrap_to_width(text: str, width: float, size: float) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        cand = f"{cur} {w}".strip()
        if text_width(cand, size) <= width or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def fit_block(text: str, width: float, height: float, size: float, min_size: float, line_height: float = 1.2) -> dict:
    s = size
    while True:
        lines = wrap_to_width(text, width, s)
        ok = len(lines) * s * line_height <= height and all(text_width(l, s) <= width for l in lines)
        if ok or s <= min_size:
            return {"font_size": s, "fits": ok, "lines": lines}
        s = round(s - 0.25, 2)


def wrap_words(text: str, widths: list[int]) -> tuple[list[str], str]:
    """Greedy word wrap over comb rows; returns (lines, overflow_text)."""
    words, lines, li = text.split(), [""] * len(widths), 0
    leftover = []
    for w in words:
        while li < len(widths):
            cand = f"{lines[li]} {w}" if lines[li] else w
            if len(cand) <= widths[li]:
                lines[li] = cand
                break
            if not lines[li]:
                lines[li], w = w[:widths[li]], w[widths[li]:]
            li += 1
        else:
            leftover.append(w)
    return lines, " ".join(leftover)
