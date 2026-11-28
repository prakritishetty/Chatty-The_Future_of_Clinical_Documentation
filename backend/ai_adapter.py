"""AI calls (Groq) with a deterministic fallback, so every feature still works without a key."""
import base64
import json
import re
from datetime import date

import dateparser
from groq import AsyncGroq

import config
import dental
import storage
from specialty import clinician, domain_terms

LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "kn": "Kannada",
    "ta": "Tamil",
    "te": "Telugu",
    "mr": "Marathi",
    "ml": "Malayalam",
    "bn": "Bengali",
    "gu": "Gujarati",
}

WHISPER_PROMPT = (
    "Dental clinic dictation from India. FDI tooth numbers like 11, 36, 46. Terms: RCT, IOPA, OPG, scaling, caries, "
    "pulpitis, periapical, extraction, crown, zirconia, PFM, composite, GIC, amoxicillin, metrogyl, zerodol, chlorhexidine."
)


class AIUnavailable(Exception):
    pass


_client: AsyncGroq | None = None


def enabled() -> bool:
    return config.ai_provider() == "groq"


def _groq() -> AsyncGroq:
    global _client
    if _client is None:
        _client = AsyncGroq()
    return _client


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    match = re.search(r"\{.*\}", text, re.S)
    return json.loads(match.group(0) if match else text)


async def _chat_json(system: str, user: str, temperature: float = 0.0) -> dict:
    resp = await _groq().chat.completions.create(
        model=config.GROQ_TEXT_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    return _parse_json(resp.choices[0].message.content)


async def transcribe(audio: bytes, filename: str, mime: str, language: str | None = None) -> str:
    if not enabled():
        raise AIUnavailable("Speech-to-text needs GROQ_API_KEY in backend/.env. You can type the note instead.")
    kwargs = {
        "file": (filename, audio, mime),
        "model": config.GROQ_WHISPER_MODEL,
        "response_format": "json",
        "temperature": 0.0,
        "prompt": WHISPER_PROMPT,
    }
    if language and language != "auto":
        kwargs["language"] = language
    result = await _groq().audio.transcriptions.create(**kwargs)
    return result.text.strip()


_ANALYZE_SYSTEM = """You turn a {clinician}'s spoken dictation into a structured record for an Indian clinic.
Today is {today}. Use only what was said. Never invent findings, teeth, drugs, dates or amounts.
Teeth use FDI numbering (11-48, primary teeth 51-85). Amounts are Indian rupees as integers.
Domain terms you may hear: {terms}.
Procedure codes you may use: {codes}.
Return JSON with exactly these keys:
{{"intent": "note" | "question" | "appointment",
 "patient_name": string or null,
 "note": {{"chief_complaint": "", "findings": "", "diagnosis": "", "treatment_done": "", "plan": ""}},
 "teeth": [int],
 "procedures": [codes done today],
 "planned_procedures": [codes planned for later],
 "medications": [{{"drug": "", "dose": "", "frequency": "", "days": int or null, "notes": ""}}],
 "alerts": [{{"label": "", "severity": "high" | "medium" | "low"}}],
 "next_appointment": {{"when": "the exact words used", "time": "HH:MM" or null, "reason": ""}} or null,
 "billing": [{{"label": "", "amount": int, "status": "collected" | "quoted"}}],
 "lab_work": [{{"work": "", "teeth": [int], "shade": "", "lab_name": ""}}]}}
Alerts are only medical risks that matter for dental treatment: allergies, blood thinners, diabetes, blood pressure,
pregnancy, heart disease, bisphosphonates, asthma, epilepsy."""


def _str(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def _teeth(values) -> list[int]:
    out = []
    for v in values or []:
        try:
            t = int(v)
        except (TypeError, ValueError):
            continue
        if t in dental.VALID_TEETH and t not in out:
            out.append(t)
    return out


def _codes(values) -> list[str]:
    return [c for c in dict.fromkeys(values or []) if isinstance(c, str) and c in dental.PROCEDURE_LABELS]


def merge_analysis(raw: dict, rules: dict, today: date) -> dict:
    """AI output is checked against the deterministic pass: invalid teeth, unknown codes and bad amounts are dropped."""
    out = dict(rules)
    if raw.get("intent") in ("note", "question", "appointment"):
        out["intent"] = raw["intent"]
    out["patient_name"] = _str(raw.get("patient_name")) or rules["patient_name"]
    raw_note = raw.get("note") if isinstance(raw.get("note"), dict) else {}
    out["note"] = {k: _str(raw_note.get(k)) or rules["note"][k] for k in rules["note"]}
    out["teeth"] = _teeth(list(raw.get("teeth") or []) + rules["teeth"])
    out["procedures"] = _codes(list(raw.get("procedures") or []) + rules["procedures"])
    out["planned_procedures"] = [
        c for c in _codes(list(raw.get("planned_procedures") or []) + rules["planned_procedures"])
        if c not in out["procedures"]
    ]
    meds = []
    for m in raw.get("medications") or []:
        if isinstance(m, dict) and _str(m.get("drug")):
            days = m.get("days")
            meds.append({
                "drug": _str(m.get("drug")),
                "dose": _str(m.get("dose")),
                "frequency": _str(m.get("frequency")),
                "days": days if isinstance(days, int) and 0 < days < 120 else None,
                "notes": _str(m.get("notes")),
            })
    out["medications"] = meds or rules["medications"]
    alerts, seen = [], set()
    for a in list(raw.get("alerts") or []) + rules["alerts"]:
        if isinstance(a, dict) and _str(a.get("label")) and a.get("severity") in ("high", "medium", "low"):
            key = a["label"].strip().lower()
            if key not in seen:
                seen.add(key)
                alerts.append({"label": a["label"].strip(), "severity": a["severity"]})
    out["alerts"] = alerts
    nxt = raw.get("next_appointment")
    if isinstance(nxt, dict) and _str(nxt.get("when")):
        when = dental.parse_when(nxt["when"], today)
        if when:
            raw_time = _str(nxt.get("time"))
            out["next_appointment"] = {
                "date": when.isoformat(),
                "time": raw_time if re.fullmatch(r"\d{2}:\d{2}", raw_time) else dental.parse_time(nxt["when"]),
                "reason": _str(nxt.get("reason")) or "Review",
            }
    billing = []
    for b in raw.get("billing") or []:
        if isinstance(b, dict) and isinstance(b.get("amount"), (int, float)) and 50 <= b["amount"] <= 1_000_000:
            billing.append({
                "label": _str(b.get("label")) or "Treatment",
                "amount": int(b["amount"]),
                "status": b.get("status") if b.get("status") in ("collected", "quoted") else "quoted",
            })
    out["billing"] = billing or rules["billing"]
    lab = []
    for item in raw.get("lab_work") or []:
        if isinstance(item, dict) and _str(item.get("work")):
            lab.append({
                "work": _str(item.get("work")),
                "teeth": _teeth(item.get("teeth")) or out["teeth"],
                "shade": _str(item.get("shade")).upper(),
                "lab_name": _str(item.get("lab_name")),
            })
    out["lab_work"] = lab or rules["lab_work"]
    return out


async def analyze(transcript: str, today: date) -> dict:
    rules = dental.analyze_rules(transcript, today)
    rules["engine"] = "rules"
    if not enabled() or not transcript.strip():
        return rules
    system = _ANALYZE_SYSTEM.format(
        clinician=clinician(),
        today=today.isoformat(),
        terms=domain_terms(),
        codes=", ".join(f"{c} ({label})" for c, label in dental.PROCEDURE_LABELS.items()),
    )
    try:
        raw = await _chat_json(system, transcript)
    except Exception as exc:
        print(f"AI analysis failed, using rules: {exc}")
        rules["ai_error"] = str(exc)[:200]
        return rules
    merged = merge_analysis(raw, rules, today)
    merged["engine"] = "ai+rules"
    return merged


async def patient_summary(
    note: dict, procedures: list[str], teeth: list[int], medications: list[dict], next_visit: str | None,
    language: str, first_name: str,
) -> dict:
    out = {"en": dental.summary_template(note, procedures, teeth, medications, next_visit)}
    if not enabled():
        return out
    lang = language if language in LANGUAGES else "en"
    system = (
        "You write short, warm visit summaries for dental patients in India. Use plain words a grandparent would "
        "understand, no jargon and no new medical facts. Keep every medicine, dose and date exactly as given. "
        "4 to 7 short sentences, including the care instructions. Address the patient by first name. "
        f'Return JSON {{"en": "English summary", "{lang}": "the same summary in {LANGUAGES[lang]} script"}}.'
    )
    payload = {
        "patient": first_name,
        "visit": note,
        "procedures": [dental.PROCEDURE_LABELS.get(c, c) for c in procedures],
        "teeth": teeth,
        "medicines": medications,
        "care_instructions": dental.care_instructions(procedures),
        "next_visit": next_visit,
    }
    try:
        raw = await _chat_json(system, json.dumps(payload, ensure_ascii=False), temperature=0.3)
    except Exception as exc:
        print(f"Summary generation failed, using template: {exc}")
        return out
    for key in {"en", lang}:
        if _str(raw.get(key)):
            out[key] = raw[key].strip()
    return out


_HANDWRITING_PROMPT = """This is a photo of a handwritten dental case sheet from an Indian clinic. Transcribe it faithfully.
Return JSON only:
{"patient": {"name": "", "age": int or null, "sex": "", "phone": "", "file_no": ""},
 "entries": [{"date": "as written", "text": "exact transcription of this dated entry", "teeth": [int], "amount": int or null}],
 "raw_text": "the full page, line by line",
 "legibility": "good" | "fair" | "poor"}
Dental shorthand you will see: c/o, o/e, RCT, XLA, IOPA, OPG, Rx, BD, TDS, # for tooth. Teeth may be written in Palmer
notation (a cross with numbers 1-8 in a quadrant); convert them to FDI numbers. Dates are usually DD/MM/YY.
If a word is unreadable write [?]. Never guess names, drugs or amounts."""


def _norm_entry_date(raw: str) -> str:
    if not raw:
        return ""
    parsed = dateparser.parse(raw, settings={"DATE_ORDER": "DMY", "PREFER_DAY_OF_MONTH": "first"})
    return parsed.date().isoformat() if parsed else ""


async def read_handwritten(image: bytes) -> dict:
    if not enabled():
        raise AIUnavailable("Reading handwriting needs GROQ_API_KEY. The page is saved; type it in on the review screen.")
    jpeg = storage.downscale_jpeg(image, max_px=1800)
    content = [
        {"type": "text", "text": _HANDWRITING_PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()}},
    ]
    try:
        resp = await _groq().chat.completions.create(
            model=config.GROQ_VISION_MODEL,
            messages=[{"role": "user", "content": content}],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
    except Exception:
        resp = await _groq().chat.completions.create(
            model=config.GROQ_VISION_MODEL, messages=[{"role": "user", "content": content}], temperature=0.0
        )
    raw = _parse_json(resp.choices[0].message.content)
    patient = raw.get("patient") if isinstance(raw.get("patient"), dict) else {}
    entries = []
    for e in raw.get("entries") or []:
        if not isinstance(e, dict) or not _str(e.get("text")):
            continue
        text = _str(e.get("text"))
        amount = e.get("amount")
        entries.append({
            "date": _norm_entry_date(_str(e.get("date"))),
            "date_written": _str(e.get("date")),
            "text": text,
            "teeth": _teeth(list(e.get("teeth") or []) + dental.extract_teeth(text)),
            "procedures": dental.structure_note(text)[1],
            "amount": int(amount) if isinstance(amount, (int, float)) and amount > 0 else None,
        })
    age = patient.get("age")
    return {
        "patient": {
            "name": _str(patient.get("name")),
            "age": age if isinstance(age, int) and 0 < age < 120 else None,
            "sex": _str(patient.get("sex")),
            "phone": _str(patient.get("phone")),
            "file_no": _str(patient.get("file_no")),
        },
        "entries": entries,
        "raw_text": _str(raw.get("raw_text")),
        "legibility": raw.get("legibility") if raw.get("legibility") in ("good", "fair", "poor") else "fair",
    }


async def answer_question(question: str, notes: list[dict]) -> str:
    if not notes:
        return "I could not find anything about that in the notes."
    if not enabled():
        top = notes[0]
        return f"Closest note ({top['date']}, {top['patient_name']}): {top['text'][:400]}"
    context = "\n\n".join(f"[{n['date']}] {n['patient_name']}: {n['text']}" for n in notes)
    system = (
        f"You help a {clinician()} search their own clinic notes. Answer only from the notes below, in one to three "
        "sentences, and cite the date in square brackets like [2026-03-12]. If the notes do not answer the question, "
        "say so plainly.\n\nNotes:\n" + context
    )
    try:
        resp = await _groq().chat.completions.create(
            model=config.GROQ_TEXT_MODEL,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": question}],
            temperature=0.1,
        )
        return resp.choices[0].message.content.strip()
    except Exception as exc:
        print(f"Answering failed: {exc}")
        top = notes[0]
        return f"Closest note ({top['date']}, {top['patient_name']}): {top['text'][:400]}"
