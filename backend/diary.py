"""Old clinic diaries: each page lists many patients under a date. Deterministic clean-up of what was read."""
import re
from datetime import date, timedelta

import dental
from security import normalize_phone

_ISO = re.compile(r"(?<!\d)(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)")
_DMY = re.compile(r"(?<!\d)(\d{1,2})\s*[./\-]\s*(\d{1,2})(?:\s*[./\-]\s*(\d{4}|\d{2}))?(?!\d)")
_TEXTUAL = re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?(?:\s+(\d{4}|\d{2}))?(?!\d)")
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
LEGIBILITY = ("good", "fair", "poor")


def _year(raw: str, today: date) -> int | None:
    year = int(raw)
    if year < 100:
        year += 2000 if year <= today.year % 100 else 1900
    return year if 1950 <= year <= today.year else None


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_written_date(text: str, context: date | None, today: date) -> date | None:
    """'12/3/19' is 12 March 2019 (Indian order). '12/3' takes its year from the date before it, because a diary only moves forward."""
    text = (text or "").strip()
    if not text:
        return None
    if m := _ISO.search(text):
        found = _make(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return found if found and found <= today else None
    if m := _DMY.search(text):
        day, month, year_raw = int(m.group(1)), int(m.group(2)), m.group(3)
    elif (m := _TEXTUAL.search(text)) and m.group(2)[:3].lower() in _MONTHS:
        day, month, year_raw = int(m.group(1)), _MONTHS[m.group(2)[:3].lower()], m.group(3)
    else:
        return None
    if year_raw:
        year = _year(year_raw, today)
        found = _make(year, month, day) if year else None
        return found if found and found <= today else None
    if context is None:
        return None
    found = _make(context.year, month, day)
    if found and found < context - timedelta(days=7):
        found = _make(context.year + 1, month, day)
    return found if found and found <= today else None


def resolve_pages(pages: list[dict], today: date) -> None:
    """Give every entry a date, in place: its own, else the one above it, else the page's, else the previous page's.

    Pages must be in diary order. A page that was already filed carries the last date the user confirmed.
    """
    context: date | None = None
    for page in pages:
        if page.get("last_date"):
            context = date.fromisoformat(page["last_date"])
            continue
        page_date = parse_written_date(page.get("page_date_written", ""), context, today)
        page["page_date"] = page_date.isoformat() if page_date else ""
        current, source = (page_date, "page") if page_date else (context, "previous page")
        for entry in page.get("entries", []):
            own = parse_written_date(entry.get("date_written", ""), current, today)
            if own:
                entry["date"], entry["date_source"] = own.isoformat(), "written"
                current, source = own, "entry above"
            elif current:
                entry["date"], entry["date_source"] = current.isoformat(), source
            else:
                entry["date"], entry["date_source"] = "", "missing"
        context = current


def _text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _amount(value) -> int | None:
    if isinstance(value, str):
        digits = re.sub(r"\D", "", value)
        value = int(digits) if digits else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value) if 0 < value <= 1_000_000 else None


def _teeth(values, text: str) -> list[int]:
    out = []
    for v in list(values or []) + dental.extract_teeth(text):
        try:
            t = int(v)
        except (TypeError, ValueError):
            continue
        if t in dental.VALID_TEETH and t not in out:
            out.append(t)
    return out


def clean_page(raw: dict) -> dict:
    """Keep only well-formed entries; teeth and procedures are re-derived by the dental rules, never trusted blindly."""
    entries = []
    for e in raw.get("entries") or []:
        if not isinstance(e, dict):
            continue
        name = _text(e.get("name"))[:160]
        text = e["text"].strip()[:4000] if isinstance(e.get("text"), str) else ""
        if not name and not text:
            continue
        entries.append({
            "date_written": _text(e.get("date"))[:40],
            "name": name,
            "phone": normalize_phone(_text(e.get("phone"))) or "",
            "text": text,
            "teeth": _teeth(e.get("teeth"), text),
            "procedures": dental.structure_note(text)[1] if text else [],
            "charged": _amount(e.get("charged")),
            "paid": _amount(e.get("paid")),
        })
    legibility = raw.get("legibility")
    return {
        "page_date_written": _text(raw.get("page_date"))[:40],
        "entries": entries,
        "other_notes": [n for n in (_text(x)[:300] for x in raw.get("other_notes") or []) if n][:20],
        "legibility": legibility if legibility in LEGIBILITY else "fair",
    }


def summary_line(procedures: list[str], teeth: list[int]) -> str:
    """What the patient app shows for an old diary visit: only facts that were written down."""
    labels = [dental.PROCEDURE_LABELS.get(c, c) for c in procedures]
    line = "From the clinic's records: " + ", ".join(labels) if labels else "A visit from the clinic's records"
    if teeth:
        line += f" ({'tooth' if len(teeth) == 1 else 'teeth'} {', '.join(str(t) for t in teeth)})"
    return line + "."
