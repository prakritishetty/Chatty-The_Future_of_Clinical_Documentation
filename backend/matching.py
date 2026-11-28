import difflib
import re
import uuid
from dataclasses import dataclass

_TITLES = re.compile(r"\b(mr|mrs|ms|miss|master|baby|smt|shri|sri|dr|kumari|kum)\b\.?")


@dataclass
class PatientRef:
    id: uuid.UUID
    name: str
    phone: str | None
    file_no: str | None = None


def norm_name(value: str | None) -> str:
    value = _TITLES.sub(" ", (value or "").lower())
    value = re.sub(r"[^a-z\s]", " ", value)
    return " ".join(value.split())


def name_similarity(a: str, b: str) -> float:
    a, b = norm_name(a), norm_name(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = a.split(), b.split()
    short, long_ = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    token_scores = [max(difflib.SequenceMatcher(None, s, t).ratio() for t in long_) for s in short]
    token_score = sum(token_scores) / len(token_scores)
    coverage = len(short) / len(long_)
    full = difflib.SequenceMatcher(None, a, b).ratio()
    return round(max(full, token_score * (0.85 + 0.15 * coverage)), 3)


def find_candidates(heard: str | None, transcript: str, patients: list[PatientRef], limit: int = 5) -> list[dict]:
    scores: dict[uuid.UUID, float] = {}
    text = f" {norm_name(transcript)} "
    phones = set(re.findall(r"\d{10}", re.sub(r"[\s-]", "", transcript)))
    for p in patients:
        score = name_similarity(heard, p.name) if heard else 0.0
        name = norm_name(p.name)
        if name and f" {name} " in text:
            score = max(score, 0.97)
        elif name:
            first = name.split()[0]
            if len(first) >= 3 and f" {first} " in text:
                score = max(score, 0.75)
        if p.phone and p.phone in phones:
            score = 0.99
        if p.file_no and re.search(rf"\b(file|card|reg)\w*\s*(no\.?|number)?\s*{re.escape(p.file_no.lower())}\b", transcript.lower()):
            score = max(score, 0.95)
        if score >= 0.6:
            scores[p.id] = score
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    by_id = {p.id: p for p in patients}
    return [
        {"id": str(pid), "name": by_id[pid].name, "phone": by_id[pid].phone, "score": score}
        for pid, score in ranked
    ]


def confident_pick(candidates: list[dict]) -> str | None:
    if not candidates or candidates[0]["score"] < 0.9:
        return None
    if len(candidates) > 1 and candidates[1]["score"] > candidates[0]["score"] - 0.1:
        return None
    return candidates[0]["id"]
