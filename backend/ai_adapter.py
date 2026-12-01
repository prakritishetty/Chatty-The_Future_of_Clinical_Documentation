"""AI calls to NVIDIA NIM, always checked against the deterministic dental rules, so every feature still works without a key.

The same code talks to NVIDIA's hosted API or to self-hosted NIM containers; only the URLs in config change.
"""
import asyncio
import base64
import json
import os
import re
import time
from datetime import date

import httpx

import audio_tools
import config
import dental
import diary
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

VOCABULARY = (
    "FDI tooth numbers like 11, 36, 46; RCT, IOPA, OPG, scaling, caries, pulpitis, periapical, extraction, crown, "
    "zirconia, PFM, composite, GIC, amoxicillin, metrogyl, zerodol, chlorhexidine"
)

POLL_SECONDS = 1.5
RETRY_SECONDS = 2.0
MAX_WAIT_SECONDS = 240.0


class AIUnavailable(Exception):
    """No key configured: callers fall back to the rules or to typing."""


class AIError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    return config.ai_provider() == "nvidia"


def _api_key() -> str:
    key = os.getenv("NVIDIA_API_KEY", "").strip()
    if not key:
        raise AIUnavailable("AI needs NVIDIA_API_KEY in backend/.env")
    return key


_http: httpx.AsyncClient | None = None


def _client() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=20.0))
    return _http


def _error_text(resp: httpx.Response) -> str:
    try:
        body = resp.json()
    except ValueError:
        return resp.text[:200]
    if isinstance(body, dict):
        err = body.get("error")
        if isinstance(err, dict):
            return str(err.get("message", ""))[:200]
        return str(body.get("detail") or body.get("message") or body.get("title") or body)[:200]
    return str(body)[:200]


async def _invoke(payload: dict) -> dict:
    """POST to chat/completions. NVIDIA answers 202 while a request is queued; we poll the status URL until it is done."""
    headers = {"Authorization": f"Bearer {_api_key()}", "Accept": "application/json"}
    client = _client()
    for attempt in range(4):
        try:
            resp = await client.post(f"{config.NVIDIA_BASE_URL}/chat/completions", json=payload, headers=headers)
            waited = 0.0
            while resp.status_code == 202:
                request_id = resp.headers.get("NVCF-REQID")
                if not request_id or waited >= MAX_WAIT_SECONDS:
                    raise AIError("NVIDIA is still working on this; try again in a minute", 202)
                await asyncio.sleep(POLL_SECONDS)
                waited += POLL_SECONDS
                resp = await client.get(f"{config.NVIDIA_BASE_URL}/status/{request_id}", headers=headers)
        except httpx.TransportError as exc:
            if attempt < 2:
                await asyncio.sleep(RETRY_SECONDS)
                continue
            raise AIError(f"Could not reach NVIDIA ({exc.__class__.__name__})")
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            retry_after = resp.headers.get("Retry-After", "")
            delay = float(retry_after) if retry_after.isdigit() else RETRY_SECONDS * 2**attempt
            await asyncio.sleep(min(delay, 30.0))
            continue
        if resp.status_code in (401, 403):
            raise AIError("NVIDIA rejected the API key; check NVIDIA_API_KEY in backend/.env", resp.status_code)
        if resp.status_code >= 400:
            raise AIError(f"NVIDIA API error {resp.status_code}: {_error_text(resp)}", resp.status_code)
        return resp.json()
    raise AIError("NVIDIA is busy right now; try again shortly", 429)


def _message_text(data: dict) -> str:
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (KeyError, IndexError, TypeError, AttributeError):
        raise AIError("NVIDIA returned an unexpected response")
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    if "</think>" in content:
        content = content.rsplit("</think>", 1)[1]
    return content.strip()


async def _chat(messages: list[dict], *, model: str | None = None, temperature: float = 0.2,
                max_tokens: int = 2048, json_mode: bool = False) -> str:
    payload = {
        "model": model or config.NVIDIA_TEXT_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
        # Reasoning traces are slow and can leak into the answer; these tasks do not need them.
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    try:
        data = await _invoke(payload)
    except AIError as exc:
        if not json_mode or exc.status not in (400, 422):
            raise
        payload.pop("response_format")
        data = await _invoke(payload)
    return _message_text(data)


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    match = re.search(r"\{.*\}", text, re.S)
    try:
        value = json.loads(match.group(0) if match else text)
    except json.JSONDecodeError:
        raise AIError("The AI answer was not valid JSON")
    if not isinstance(value, dict):
        raise AIError("The AI answer was not a JSON object")
    return value


async def _chat_json(system: str, user: str, *, model: str | None = None, temperature: float = 0.0,
                     max_tokens: int = 2048) -> dict:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return _parse_json(await _chat(messages, model=model, temperature=temperature, max_tokens=max_tokens, json_mode=True))


# ---------- Speech to text ----------

_RIVA_LANGUAGE = {"en": "en-US", "hi": "hi-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN", "mr": "mr-IN",
                  "ml": "ml-IN", "bn": "bn-IN", "gu": "gu-IN"}
_function_ids: dict[str, tuple[float, str]] = {}


def _norm_function(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower().removeprefix("ai-")).strip("-")


def _asr_function_id() -> str:
    """NVIDIA rotates function ids between releases, so look the current one up by name (cached for an hour)."""
    if config.NVIDIA_ASR_FUNCTION_ID:
        return config.NVIDIA_ASR_FUNCTION_ID
    wanted = _norm_function(config.NVIDIA_ASR_FUNCTION)
    cached = _function_ids.get(wanted)
    if cached and time.time() - cached[0] < 3600:
        return cached[1]
    resp = httpx.get(config.NVIDIA_FUNCTIONS_URL, params={"visibility": "public,authorized"},
                     headers={"Authorization": f"Bearer {_api_key()}"}, timeout=30)
    if resp.status_code >= 400:
        raise AIError(f"Could not list NVIDIA speech functions ({resp.status_code})", resp.status_code)
    for fn in resp.json().get("functions", []):
        if fn.get("status") == "ACTIVE" and _norm_function(fn.get("name", "")) == wanted:
            _function_ids[wanted] = (time.time(), fn["id"])
            return fn["id"]
    raise AIError(f"NVIDIA has no active speech function called {config.NVIDIA_ASR_FUNCTION}")


def _riva_transcribe(wavs: list[bytes], language: str | None) -> list[str]:
    import grpc
    import riva.client

    server = config.NVIDIA_ASR_SERVER
    cloud = "nvcf.nvidia.com" in server
    metadata = [["function-id", _asr_function_id()], ["authorization", f"Bearer {_api_key()}"]] if cloud else None
    asr = riva.client.ASRService(riva.client.Auth(uri=server, use_ssl=cloud or server.endswith(":443"), metadata_args=metadata))
    codes = [_RIVA_LANGUAGE.get(language or "", "multi")]
    if codes[0] != "multi":
        codes.append("multi")
    texts = []
    for wav in wavs:
        for i, code in enumerate(codes):
            config_ = riva.client.RecognitionConfig(language_code=code, max_alternatives=1,
                                                    enable_automatic_punctuation=True, audio_channel_count=1)
            try:
                response = asr.offline_recognize(wav, config_)
                break
            except grpc.RpcError as exc:
                if exc.code() == grpc.StatusCode.INVALID_ARGUMENT and i + 1 < len(codes):
                    continue
                raise AIError(f"{exc.code().name}: {exc.details()}") from None
        texts.append(" ".join(r.alternatives[0].transcript for r in response.results if r.alternatives))
    return texts


async def _omni_transcribe(wav: bytes) -> str:
    content = [
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(wav).decode(), "format": "wav"}},
        {"type": "text", "text": (
            "Transcribe this dental clinic dictation verbatim, with punctuation. Vocabulary hints: "
            f"{VOCABULARY}. Use these spellings only when the speech supports them. Return only the transcript."
        )},
    ]
    return await _chat([{"role": "user", "content": content}], model=config.NVIDIA_SPEECH_MODEL, temperature=0.2)


async def transcribe(audio: bytes, filename: str, mime: str, language: str | None = None) -> str:
    """Whisper large-v3 on NVIDIA (any Indian language); English falls back to Nemotron Omni if Whisper is unreachable."""
    if not enabled():
        raise AIUnavailable("Speech-to-text needs NVIDIA_API_KEY in backend/.env. You can type the note instead.")
    try:
        samples = await asyncio.to_thread(audio_tools.to_pcm16k, audio)
    except Exception as exc:
        raise AIError(f"Could not read the recording ({exc})")
    chunks = [c for c in audio_tools.split(samples) if not audio_tools.is_silent(c)]
    if not chunks:
        raise AIError("No speech was heard in the recording")
    wavs = [audio_tools.wav_bytes(c) for c in chunks]
    try:
        parts = await asyncio.to_thread(_riva_transcribe, wavs, language)
    except Exception as exc:
        if language not in (None, "", "auto", "en"):
            raise AIError(f"Speech-to-text failed: {exc}")
        print(f"Whisper on NVIDIA failed ({exc}); trying {config.NVIDIA_SPEECH_MODEL}")
        parts = [await _omni_transcribe(w) for w in wavs]
    text = " ".join(p.strip() for p in parts if p and p.strip())
    if not text:
        raise AIError("No words were recognised; try again closer to the microphone")
    return text


# ---------- Structuring dictation ----------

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


# ---------- Old diary pages ----------

DIARY_PROMPT = """This is a photo of one page of an Indian dentist's daily diary. A page lists many patients one after
another, usually under a date written at the top or at the start of each day. Transcribe it faithfully, one entry per
patient, in the order written. Return JSON only:
{"page_date": "the date at the top of the page exactly as written, or empty",
 "entries": [{"date": "a date written on this entry exactly as written, or empty when it falls under the date above",
              "name": "patient name as written",
              "phone": "phone number if written, else empty",
              "text": "everything written for this patient: complaint, treatment, teeth, medicines, notes",
              "teeth": [FDI tooth numbers mentioned],
              "charged": rupees charged or quoted as an integer, or null,
              "paid": rupees paid as an integer, or null}],
 "other_notes": ["lines that are not about a patient, such as lab payments, reminders or expenses"],
 "legibility": "good" | "fair" | "poor"}
Shorthand you will see: c/o, o/e, RCT, XLA or Ext, Sc (scaling), IOPA, OPG, Rx, BD, TDS, # for tooth, "1500/-",
"pd 500" (paid), "bal 1000" (balance). Teeth may be written in Palmer notation (a quadrant cross with 1-8); convert
them to FDI numbers. Dates are written day first (DD/MM/YY or DD/MM). Write [?] for anything you cannot read.
Never guess names, numbers or amounts."""


def _page_jpeg(image: bytes) -> bytes:
    jpeg = storage.downscale_jpeg(image, max_px=2048, quality=85)
    if len(jpeg) > 1_500_000:
        jpeg = storage.downscale_jpeg(image, max_px=1600, quality=75)
    return jpeg


async def read_diary_page(image: bytes) -> dict:
    if not enabled():
        raise AIUnavailable("Reading handwriting needs NVIDIA_API_KEY. The page is saved: type its entries on the review screen.")
    jpeg = await asyncio.to_thread(_page_jpeg, image)
    content = [
        {"type": "text", "text": DIARY_PROMPT},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode(), "detail": "high"}},
    ]
    text = await _chat([{"role": "user", "content": content}], model=config.NVIDIA_VISION_MODEL,
                       temperature=0.1, max_tokens=8192, json_mode=True)
    return diary.clean_page(_parse_json(text))


# ---------- Questions about the notes ----------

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
        return await _chat([{"role": "system", "content": system}, {"role": "user", "content": question}],
                           temperature=0.1, max_tokens=400)
    except Exception as exc:
        print(f"Answering failed: {exc}")
        top = notes[0]
        return f"Closest note ({top['date']}, {top['patient_name']}): {top['text'][:400]}"
