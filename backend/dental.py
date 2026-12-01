"""Deterministic dental extraction. Runs with no AI key, and checks AI output when there is one."""
import re
import warnings
from datetime import date, datetime, time

import dateparser

# dateparser asks tzlocal for the machine zone; we always pass explicit clinic dates, so its mismatch warning is noise.
warnings.filterwarnings("ignore", message="Timezone offset does not match system offset")

VALID_TEETH = {q * 10 + t for q in (1, 2, 3, 4) for t in range(1, 9)} | {
    q * 10 + t for q in (5, 6, 7, 8) for t in range(1, 6)
}

PROCEDURES: list[tuple[str, str, str]] = [
    ("consult", "Consultation", r"\b(consult(ation|ed)?|check[- ]?up|examined)\b"),
    ("scaling", "Scaling & Polishing", r"\b(scaling|oral prophylaxis|polishing|deep cleaning|cleaning)\b"),
    ("filling", "Filling", r"\b(fillings?|restoration|restored|composite|gic|amalgam)\b"),
    ("rct", "Root Canal Treatment", r"\b(rct|root canal|access opening|obturation|obturated|bmp)\b"),
    ("pulpectomy", "Pulpectomy", r"\bpulp(ectomy|otomy)\b"),
    ("crown", "Crown", r"\b(crowns?|cap|pfm|zirconia)\b"),
    ("bridge", "Bridge", r"\bbridge\b"),
    ("extraction", "Extraction", r"\b(extract(ion|ed)?|ext|xla|removed the tooth|pulled out)\b"),
    ("implant", "Implant", r"\bimplants?\b"),
    ("braces", "Braces", r"\b(braces|orthodontic|brackets?)\b"),
    ("aligners", "Clear Aligners", r"\baligners?\b"),
    ("denture", "Denture", r"\bdentures?\b"),
    ("whitening", "Whitening", r"\b(whitening|bleaching)\b"),
    ("flap", "Flap Surgery", r"\bflap\b"),
    ("xray", "X-ray", r"\b(x-?rays?|iopa|opg|rvg|radiographs?|bitewing|cbct)\b"),
]
PROCEDURE_LABELS = {code: label for code, label, _ in PROCEDURES}

CARE_INSTRUCTIONS: dict[str, list[str]] = {
    "extraction": [
        "Bite firmly on the gauze for 30-45 minutes.",
        "Do not spit, rinse or use a straw for 24 hours.",
        "Eat soft, cool food today and avoid hot drinks.",
        "No smoking or tobacco for at least 48 hours.",
        "Call the clinic if the bleeding does not stop.",
    ],
    "rct": [
        "Avoid chewing hard food on this side until the crown is placed.",
        "Mild soreness for 2-3 days is normal.",
        "Come for the next sitting on time so the tooth stays sealed.",
    ],
    "pulpectomy": ["Mild soreness for a day or two is normal. Soft food on that side."],
    "filling": [
        "If you are numb, wait until the numbness wears off before eating.",
        "Mild sensitivity to cold for a few days is normal.",
    ],
    "scaling": [
        "Mild sensitivity or gum tenderness for a few days is normal.",
        "Brush twice daily and use the mouthwash if it was prescribed.",
    ],
    "crown": ["Avoid very sticky or hard food on the new crown for 24 hours."],
    "implant": ["Soft food and no chewing on the implant side until the doctor says so.", "No smoking."],
    "denture": ["Take the denture out at night and keep it in water.", "Clean it every day with a soft brush."],
    "braces": ["Avoid hard and sticky food.", "Brush around the brackets after every meal."],
    "aligners": ["Wear the aligners at least 22 hours a day.", "Remove them to eat; brush before putting them back."],
    "whitening": ["Avoid tea, coffee and coloured food for 48 hours."],
    "flap": ["Soft cool food for 2 days.", "Do not brush the operated area until the doctor says so."],
}

ALERT_RULES: list[tuple[str, str, str]] = [
    ("Blood thinner", "high", r"\b(warfarin|acitrom|acenocoumarol|clopidogrel|ecosprin|aspirin|apixaban|rivaroxaban|dabigatran|blood thinners?|anticoagulants?)\b"),
    ("Bisphosphonates", "high", r"\b(alendronate|zoledronic|bisphosphonates?)\b"),
    ("Pregnant", "high", r"\bpregnan(t|cy)\b"),
    ("Heart condition", "high", r"\b(cardiac|heart (patient|disease|condition|problem)|stent|bypass|pacemaker|angioplasty)\b"),
    ("Diabetic", "medium", r"\b(diabet(ic|es)|sugar patient|metformin|insulin|glimepiride)\b"),
    ("High BP", "medium", r"\b(hypertensi(on|ve)|high bp|bp patient|amlodipine|telmisartan|losartan)\b"),
    ("Asthma", "medium", r"\basthma(tic)?\b"),
    ("Epilepsy", "medium", r"\b(epilep(sy|tic)|seizures?|fits)\b"),
    ("Thyroid", "low", r"\b(thyroid|thyroxine|eltroxin)\b"),
]
_ALLERGY = re.compile(r"\ballerg(?:y|ic)\s+(?:to\s+)?([a-z][a-z0-9\- ]{2,30}?)(?=[.,;]|\s+and\b|\s+but\b|$)")
_NEGATION = re.compile(r"\b(no|not|non|denies|without|nil|negative for)\b[^.;]{0,25}$")

DRUGS: dict[str, list[str]] = {
    "Amoxicillin": ["amoxicillin", "amoxycillin", "amox", "mox"],
    "Amoxicillin + Clavulanate": ["augmentin", "amoxiclav", "clavam", "moxclav"],
    "Metronidazole": ["metronidazole", "metrogyl", "flagyl"],
    "Ornidazole": ["ornidazole"],
    "Azithromycin": ["azithromycin", "azithral", "azee"],
    "Clindamycin": ["clindamycin"],
    "Ibuprofen + Paracetamol": ["combiflam"],
    "Ibuprofen": ["ibuprofen", "brufen"],
    "Aceclofenac + Paracetamol": ["zerodol-p", "zerodol p", "hifenac-p", "hifenac p"],
    "Aceclofenac": ["aceclofenac", "zerodol", "hifenac"],
    "Paracetamol": ["paracetamol", "dolo", "crocin", "calpol"],
    "Diclofenac": ["diclofenac", "voveran"],
    "Ketorolac": ["ketorolac", "ketorol"],
    "Pantoprazole": ["pantoprazole", "pan 40", "pan-40", "pantop"],
    "Chlorhexidine mouthwash": ["chlorhexidine", "hexidine", "rexidin", "clohex"],
    "Serratiopeptidase": ["serratiopeptidase", "chymoral"],
    "Benzocaine gel": ["benzocaine", "mucopain"],
}
_FREQ = [
    (r"\b(od|once daily|once a day)\b", "Once daily"),
    (r"\b(bd|bid|twice daily|twice a day|two times a day)\b", "Twice daily"),
    (r"\b(tds|tid|thrice daily|thrice a day|three times a day)\b", "Three times daily"),
    (r"\b(qid|four times a day)\b", "Four times daily"),
    (r"\b(sos|as needed|when needed|if pain|only if needed)\b", "When needed"),
    (r"\b(hs|at night|at bedtime)\b", "At night"),
]

_SECTIONS = [
    ("plan", r"\b(plan|planned|advised|advise|will (do|start|place|need|take|come)|next (visit|sitting|appointment)|review|recall|follow[- ]?up|recommend\w*|suggest\w*|needs?|to be done|quoted|estimate|book(ed)?|schedul\w*)\b"),
    ("treatment_done", r"\b(done|did|started|completed|performed|placed|extracted|given|administered|cemented|restored|obturated|delivered|fitted|removed|cleaned|irrigated|dressing)\b"),
    ("diagnosis", r"\b(diagnos\w*|impression|pulpitis|periapical|abscess|gingivitis|periodontitis|fractured?|impacted)\b"),
    ("findings", r"\b(o/e|on examination|noted|found|observed|shows?|showed|caries|mobility|mobile|swelling|tender\w*|bleeding|calculus|recession|pockets?|stains?|decay\w*|cavity|cavities|radiograph|iopa|opg)\b"),
    ("chief_complaint", r"\b(c/o|complain\w*|came (in )?with|presented with|reported with|pain|ache|sensitivity|wants|concern\w*|history of|h/o)\b"),
]

_STOP_NAMES = {
    "root", "canal", "crown", "review", "patient", "doctor", "dr", "tooth", "teeth", "lower", "upper", "left", "right",
    "next", "today", "tomorrow", "the", "he", "she", "they", "we", "book", "please", "also", "monday", "tuesday",
    "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december", "rct", "opg", "iopa", "came", "pain",
}

_QUADRANT = {"upper right": 1, "upper left": 2, "lower left": 3, "lower right": 4}
_VERTICAL = {"upper": "upper", "maxillary": "upper", "top": "upper", "lower": "lower", "mandibular": "lower", "bottom": "lower"}
_SPOKEN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8}
_TOOTH_TYPES = [
    (r"central incisor", 1),
    (r"lateral incisor", 2),
    (r"(?:canine|cuspid|eye tooth)", 3),
    (r"first (?:premolar|bicuspid)", 4),
    (r"second (?:premolar|bicuspid)", 5),
    (r"first molar", 6),
    (r"second molar", 7),
    (r"(?:third molar|wisdom tooth|wisdom)", 8),
]
_ANATOMICAL = re.compile(
    r"\b(upper|lower|maxillary|mandibular|top|bottom)\s+(right|left)\s+("
    + "|".join(p for p, _ in _TOOTH_TYPES)
    + r"|[1-8]|one|two|three|four|five|six|seven|eight)\b"
)
_FDI_NUMBER = re.compile(r"(?<![\d.₹/:])(?<!\d,)\b([1-8][1-8])\b(?![\d/:%])(?!,\d{3})(?!\.\d)")


def _negated(text: str, start: int) -> bool:
    return bool(_NEGATION.search(text[max(0, start - 40):start]))


def _dedupe(seq):
    seen, out = set(), []
    for item in seq:
        key = item if not isinstance(item, dict) else tuple(sorted((k, str(v)) for k, v in item.items()))
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.;!?])\s+|\n+", text) if s.strip()]


def extract_teeth(text: str) -> list[int]:
    low = text.lower()
    found: list[int] = []
    for m in _ANATOMICAL.finditer(low):
        quadrant = _QUADRANT[f"{_VERTICAL[m.group(1)]} {m.group(2)}"]
        token = m.group(3)
        number = _SPOKEN.get(token) or (int(token) if token.isdigit() else None)
        if number is None:
            number = next((n for pattern, n in _TOOTH_TYPES if re.fullmatch(pattern, token)), None)
        if number:
            found.append(quadrant * 10 + number)
    for m in re.finditer(r"\b(UR|UL|LL|LR)\s?([1-8])\b", text):
        found.append({"UR": 1, "UL": 2, "LL": 3, "LR": 4}[m.group(1)] * 10 + int(m.group(2)))
    for m in _FDI_NUMBER.finditer(low):
        n = int(m.group(1))
        if n not in VALID_TEETH:
            continue
        before = low[max(0, m.start() - 16):m.start()]
        after = low[m.end():m.end() + 14]
        if re.search(r"(age|aged|rs\.?|inr|bp|sugar|weight|pulse|temp|room|bed|₹)\s*(is|of|was|:)?\s*$", before):
            continue
        if re.match(r"\s*(years?|yrs?|y/?o|mg|ml|g\b|kg|rupees|rs\b|inr|/-|%|am\b|pm\b|min|minutes|hours?|hrs?|days?|weeks?|months?|k\b|thousand|hundred|lakh|units|mm|cm|degrees)", after):
            continue
        found.append(n)
    return _dedupe(found)


def _procedures_in(text: str) -> list[str]:
    low = text.lower()
    codes = []
    for code, _, pattern in PROCEDURES:
        for m in re.finditer(pattern, low):
            if not _negated(low, m.start()):
                codes.append(code)
                break
    return codes


def extract_alerts(text: str) -> list[dict]:
    low = text.lower()
    alerts = []
    for m in _ALLERGY.finditer(low):
        if not _negated(low, m.start()):
            alerts.append({"label": f"Allergic to {m.group(1).strip()}", "severity": "high"})
    for label, severity, pattern in ALERT_RULES:
        for m in re.finditer(pattern, low):
            if not _negated(low, m.start()):
                alerts.append({"label": label, "severity": severity})
                break
    return _dedupe(alerts)


def extract_medications(text: str) -> list[dict]:
    low = text.lower()
    hits = []
    for drug, names in DRUGS.items():
        for name in names:
            for m in re.finditer(r"\b" + re.escape(name) + r"\b", low):
                hits.append((m.start(), m.end(), drug))
    hits.sort(key=lambda h: (h[0], -h[1]))
    meds, last_end = [], -1
    for i, (start, end, drug) in enumerate(hits):
        if start < last_end:
            continue
        last_end = end
        nxt = next((h[0] for h in hits[i + 1:] if h[0] >= end), len(low))
        window = low[end:min(nxt, end + 80)]
        dose = re.search(r"(\d+(?:\.\d+)?)\s*(mg|ml|g|mcg)\b", window)
        days = re.search(r"(?:for|x|×)\s*(\d+)\s*(days?|d\b|weeks?)", window)
        freq = next((label for pattern, label in _FREQ if re.search(pattern, window)), "")
        n_days = None
        if days:
            n_days = int(days.group(1)) * (7 if days.group(2).startswith("week") else 1)
        meds.append({
            "drug": drug,
            "dose": f"{dose.group(1)} {dose.group(2)}" if dose else "",
            "frequency": freq,
            "days": n_days,
            "notes": "",
        })
    return _dedupe(meds)


_AMOUNT = re.compile(
    r"(?:(?:₹|\brs\.?|\binr)\s*(?P<a1>\d[\d,]*(?:\.\d+)?)\s*(?P<m1>k\b|thousand|lakhs?)?)"
    r"|(?:(?P<a2>\d[\d,]*(?:\.\d+)?)\s*(?P<m2>k\b|thousand|lakhs?)?\s*(?:rupees|rs\b|/-|inr\b))"
    r"|(?:\b(?P<verb>collected|paid|received|quoted|estimated?|charged?|fees?|costs?|total|took|balance|pending|due)"
    r"\s+(?:is\s+|of\s+|was\s+|will be\s+|for\s+\w+\s+)?(?P<a3>\d[\d,]*(?:\.\d+)?)\s*(?P<m3>k\b|thousand|lakhs?)?)",
    re.IGNORECASE,
)


def _to_amount(raw: str, multiplier: str | None) -> int:
    value = float(raw.replace(",", ""))
    mult = (multiplier or "").lower()
    if mult in ("k", "thousand"):
        value *= 1000
    elif mult.startswith("lakh"):
        value *= 100000
    return int(round(value))


def extract_billing(text: str) -> list[dict]:
    items = []
    for sentence in sentences(text):
        low = sentence.lower()
        for m in _AMOUNT.finditer(sentence):
            raw = m.group("a1") or m.group("a2") or m.group("a3")
            mult = m.group("m1") or m.group("m2") or m.group("m3")
            amount = _to_amount(raw, mult)
            if amount < 50 or amount > 1_000_000:
                continue
            context = low[max(0, m.start() - 30):m.end()]
            status = "collected" if re.search(r"\b(collected|paid|received|took)\b", context) else "quoted"
            label = "Treatment"
            best = None
            for code, plabel, pattern in PROCEDURES:
                for pm in re.finditer(pattern, low):
                    dist = abs(pm.start() - m.start())
                    if best is None or dist < best:
                        best, label = dist, plabel
            items.append({"label": label, "amount": amount, "status": status})
    return _dedupe(items)


def extract_lab_work(text: str, teeth: list[int]) -> list[dict]:
    low = text.lower()
    if not re.search(r"\b(impression|sent to (the )?lab|lab work|scan sent|send to (the )?lab)\b", low):
        return []
    shade = re.search(r"\bshade\s*(?:is\s*)?([a-d]\s?[1-4](?:\.5)?)\b", low)
    work = next(
        (w.title() for w in ("crown", "bridge", "denture", "veneer", "inlay", "onlay", "aligner") if w in low),
        "Prosthesis",
    )
    return [{
        "work": work,
        "teeth": teeth,
        "shade": shade.group(1).upper().replace(" ", "") if shade else "",
        "lab_name": "",
    }]


_WHEN_START = re.compile(
    r"^(in|next|this|coming|tomorrow|day|a|one|two|three|four|five|six|\d{1,2}(st|nd|rd|th)?|\d{1,2}[/.-]\d{1,2}([/.-]\d{2,4})?"
    r"|(mon|tue|tues|wed|wednes|thu|thur|thurs|fri|sat|satur|sun)(day)?"
    r"|jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?|oct(ober)?|nov(ember)?|dec(ember)?)$"
)


def parse_when(phrase: str, today: date) -> date | None:
    if not phrase:
        return None
    cleaned = re.sub(r"\bat\s+\d{1,2}(:\d{2})?\s*(am|pm)?\b", " ", phrase.lower())
    cleaned = re.sub(r"\bafter\s+(?=(\d|an?\b|one|two|three|four|five|six|seven|eight|nine|ten|few))", "in ", cleaned)
    cleaned = re.sub(r"\b(on|by|for|the|at)\b", " ", cleaned)
    cleaned = re.sub(r"\b\d{1,2}(:\d{2})?\s*(am|pm)\b", " ", cleaned)
    words = cleaned.split()
    base = datetime.combine(today, time(9, 0))
    settings = {"PREFER_DATES_FROM": "future", "RELATIVE_BASE": base}
    # The date can follow other words ("book Meera for crown cementation next Thursday").
    for start in range(len(words)):
        if start and not _WHEN_START.match(words[start]):
            continue
        for n in range(min(len(words) - start, 5), 0, -1):
            if n == 1 and words[start].isdigit():
                continue
            parsed = dateparser.parse(" ".join(words[start:start + n]), languages=["en"], settings=settings)
            if parsed and parsed.date() > today:
                return parsed.date()
    return None


def parse_time(phrase: str) -> str | None:
    low = phrase.lower()
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low)
    if m:
        hour = int(m.group(1)) % 12 + (12 if m.group(3) == "pm" else 0)
        return f"{hour:02d}:{int(m.group(2) or 0):02d}"
    m = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\b(?!\s*(mm|mg|ml|%|days?|weeks?|months?))", low)
    if m and int(m.group(1)) <= 12 and int(m.group(2) or 0) < 60:
        hour = int(m.group(1))
        # Clinic hours: "at 5" means 5 in the evening, "at 10" the morning.
        hour += 12 if 1 <= hour <= 8 else 0
        return f"{hour:02d}:{int(m.group(2) or 0):02d}"
    return None


def extract_next_visit(text: str, today: date) -> dict | None:
    pattern = re.compile(
        r"\b(review|recall|follow[- ]?up|come back|next (?:visit|appointment|sitting)|see (?:him|her|them)(?: again)?|book(?:ed)?(?: (?:him|her|them))?(?: for)?|appointment)\b(?P<rest>[^.;]{0,80})",
        re.IGNORECASE,
    )
    for m in pattern.finditer(text):
        rest = m.group("rest")
        when = parse_when(rest, today)
        if when:
            codes = _procedures_in(rest)
            return {
                "date": when.isoformat(),
                "time": parse_time(rest),
                "reason": PROCEDURE_LABELS[codes[0]] if codes else "Review",
            }
    return None


def detect_intent(text: str) -> str:
    low = text.strip().lower()
    if low.endswith("?") or re.match(
        r"^(what|when|how|which|who|whom|whose|why|did|does|do|has|have|had|is|was|were|are|show|tell|list|find|search|give me)\b",
        low,
    ):
        return "question"
    if re.search(r"\b(book|schedule|reschedule|fix an appointment|make an appointment)\b", low) and not re.search(
        r"\b(done|started|extracted|placed|found|noted|caries|pain|complain)\w*", low
    ):
        return "appointment"
    return "note"


def guess_name(text: str) -> str | None:
    patterns = [
        r"\b(?:patient|pt\.?)\s*(?:name\s*)?(?:is|:)?\s+((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+){0,2})",
        r"^\s*(?:(?:Mr|Mrs|Ms|Miss|Master|Baby|Smt|Shri)\.?\s+)?((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+){0,2})\s*(?:,|came|is|was|has|had|presented|reported|aged|age|visited|\d)",
        r"\b(?i:for|book|booked|of|with|did for|done for)\s+(?:(?:Mr|Mrs|Ms|Miss|Master|Baby|Smt|Shri)\.?\s+)?((?:[A-Z][a-z]+)(?:\s+[A-Z][a-z]+)?)",
    ]
    for pattern in patterns:
        for m in re.finditer(pattern, text):
            words = [w for w in m.group(1).split() if w.lower() not in _STOP_NAMES]
            if words:
                return " ".join(words)
    return None


def structure_note(text: str) -> tuple[dict, list[str], list[str]]:
    note = {k: [] for k in ("chief_complaint", "findings", "diagnosis", "treatment_done", "plan")}
    done, planned = [], []
    for sentence in sentences(text):
        low = sentence.lower()
        is_rx = re.match(r"^\s*(rx|prescribed|medicines?|tab\.?|cap\.?)\b", low) or (
            extract_medications(sentence) and re.search(r"\b(mg|ml|tds|bd|od|sos|days?)\b", low)
        )
        section = "plan" if is_rx else next((name for name, pattern in _SECTIONS if re.search(pattern, low)), "findings")
        note[section].append(sentence)
        codes = _procedures_in(sentence)
        (planned if section == "plan" else done).extend(codes)
    return {k: " ".join(v) for k, v in note.items()}, _dedupe(done), [c for c in _dedupe(planned) if c not in done]


def analyze_rules(text: str, today: date) -> dict:
    note, done, planned = structure_note(text)
    teeth = extract_teeth(text)
    return {
        "intent": detect_intent(text),
        "patient_name": guess_name(text),
        "note": note,
        "teeth": teeth,
        "procedures": done,
        "planned_procedures": planned,
        "medications": extract_medications(text),
        "alerts": extract_alerts(text),
        "next_appointment": extract_next_visit(text, today),
        "billing": extract_billing(text),
        "lab_work": extract_lab_work(text, teeth),
    }


def care_instructions(procedures: list[str]) -> list[str]:
    out: list[str] = []
    for code in procedures:
        out.extend(CARE_INSTRUCTIONS.get(code, []))
    return _dedupe(out)


def summary_template(note: dict, procedures: list[str], teeth: list[int], medications: list[dict], next_visit: str | None) -> str:
    parts = []
    labels = [PROCEDURE_LABELS.get(c, c) for c in procedures if c != "consult"]
    tooth_txt = f" (tooth {', '.join(str(t) for t in teeth)})" if teeth else ""
    if labels:
        parts.append(f"Today we did: {', '.join(labels)}{tooth_txt}.")
    elif note.get("treatment_done"):
        parts.append(f"Today: {note['treatment_done']}")
    if note.get("diagnosis"):
        parts.append(f"What we found: {note['diagnosis']}")
    if medications:
        meds = []
        for m in medications:
            bits = [m.get("drug", ""), m.get("dose", ""), m.get("frequency", "")]
            if m.get("days"):
                bits.append(f"for {m['days']} days")
            meds.append(" ".join(b for b in bits if b))
        parts.append("Medicines: " + "; ".join(meds) + ".")
    care = care_instructions(procedures)
    if care:
        parts.append("Please remember: " + " ".join(care))
    if next_visit:
        parts.append(f"Next visit: {next_visit}.")
    elif note.get("plan"):
        parts.append(f"Next: {note['plan']}")
    return " ".join(parts) or "Visit recorded."
