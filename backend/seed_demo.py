"""Fill an empty clinic with realistic demo data so every screen has something to show.

    python seed_demo.py --password <password for the demo accounts>

Creates the doctor (sandhya), receptionist (asha) and one patient app account (Ramesh, phone 9000000101), all with
the same password, plus patients, dictated visits, X-rays, bills, lab work, today's appointments and two old diary
pages waiting to be filed.
Run only on an empty database.
"""
import argparse
import asyncio
import io
import os
import uuid
from datetime import datetime, timedelta

os.environ.setdefault("RUN_WORKERS", "0")

import httpx  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

import config  # noqa: E402
import diary  # noqa: E402
from database import SessionLocal  # noqa: E402
from main import app  # noqa: E402
from models import ImportJob  # noqa: E402

H = {"X-Chatty": "1"}

PATIENTS = [
    {"name": "Ramesh Kumar", "phone": "9000000101", "age": 52, "sex": "M", "language": "kn", "file_no": "1042"},
    {"name": "Lakshmi Narayan", "phone": "9000000102", "age": 61, "sex": "F", "language": "kn", "file_no": "0877"},
    {"name": "Meera Iyer", "phone": "9000000103", "age": 29, "sex": "F", "language": "ta"},
    {"name": "Anil Deshpande", "phone": "9000000104", "age": 44, "sex": "M", "language": "mr", "file_no": "1310"},
    {"name": "Fatima Sheikh", "phone": "9000000105", "age": 35, "sex": "F", "language": "hi"},
    {"name": "Arjun Rao", "phone": "9000000106", "age": 9, "sex": "M", "language": "en"},
]

DICTATIONS = [
    ("Ramesh Kumar", "Ramesh Kumar came with pain in lower left back tooth since 3 days. Deep caries on 36, tender on percussion. "
     "Patient is on ecosprin. Diagnosed irreversible pulpitis 36. Access opening done for RCT on 36. "
     "Rx amoxicillin 500 mg tds for 5 days and zerodol p bd for 3 days. Quoted 6000 for RCT, collected 1500 today. Review after 1 week at 5 pm."),
    ("Lakshmi Narayan", "Lakshmi Narayan, diabetic, for scaling. Generalised calculus and bleeding gums. Scaling and polishing done. "
     "Advised chlorhexidine mouthwash bd for 7 days. Collected 1500."),
    ("Meera Iyer", "Meera Iyer, impression taken for zirconia crown on 21, shade A2, sent to lab. Quoted 9000, collected 4000. "
     "Come back next Thursday for crown cementation."),
    ("Anil Deshpande", "Anil Deshpande, mobility grade 3 in 46, extraction done under LA. "
     "Paracetamol 650 mg sos for 3 days. Plan implant on 46 after 3 months. Collected 1500."),
    ("Arjun Rao", "Arjun Rao, 9 years, caries on 75 and 85. GIC filling done on 75. Plan pulpectomy 85. Collected 800."),
]


def fake_iopa(seed: int = 0) -> bytes:
    img = Image.new("L", (600, 800), 18)
    d = ImageDraw.Draw(img)
    for x0 in (120, 330):
        d.rounded_rectangle([x0, 120, x0 + 170, 360], radius=60, fill=200)
        d.polygon([(x0 + 25, 340), (x0 + 70, 340), (x0 + 60, 700), (x0 + 40, 700)], fill=165)
        d.polygon([(x0 + 100, 340), (x0 + 145, 340), (x0 + 130, 690), (x0 + 112, 690)], fill=165)
        d.rectangle([x0 + 40, 360, x0 + 130, 400], fill=120)
    d.ellipse([190 + seed * 5, 180, 260, 250], fill=250)
    d.line([(165, 380), (170, 690)], fill=240, width=6)
    img = img.filter(ImageFilter.GaussianBlur(3))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


# Two pages of an old appointment diary. The second page has no date: it continues the day above.
DIARY_PAGES = [
    {"page_date": "12/3/19", "entries": [
        {"name": "Ramesh Kumar", "text": "c/o pain 36. RCT 36 started. 4500/- pd 1500", "charged": 4500, "paid": 1500},
        {"name": "Geetha", "phone": "9000000107", "text": "Sc + polishing. pd 800", "paid": 800},
        {"name": "Lakshmi N.", "text": "Ext 48 under LA. Diabetic, on metformin", "paid": 500},
    ]},
    {"page_date": "", "entries": [
        {"name": "Meera Iyer", "text": "Composite 11, 21. pd 2000", "paid": 2000},
        {"date": "14/3", "name": "Ramesh Kumar", "text": "RCT 36 completed, obturation done. pd 3000", "paid": 3000},
    ]},
]


def fake_diary_page(page: dict, tilt: float) -> bytes:
    img = Image.new("RGB", (1200, 1600), (246, 240, 224))
    d = ImageDraw.Draw(img)
    for y in range(160, 1560, 64):
        d.line([(60, y), (1140, y)], fill=(196, 208, 222), width=2)
    d.line([(150, 60), (150, 1560)], fill=(214, 150, 150), width=3)
    ink, font = (28, 44, 112), ImageFont.load_default(size=34)
    y = 96
    if page["page_date"]:
        d.text((180, y), page["page_date"], fill=ink, font=font)
    y += 128
    for e in page["entries"]:
        if e.get("date"):
            d.text((180, y), e["date"], fill=ink, font=font)
            y += 64
        d.text((180, y), f"{e['name']} {e.get('phone', '')}".strip(), fill=ink, font=font)
        d.text((230, y + 64), e["text"], fill=ink, font=font)
        y += 192
    img = img.rotate(tilt, expand=False, fillcolor=(90, 80, 70)).filter(ImageFilter.GaussianBlur(0.6))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)
    return out.getvalue()


async def seed_diary(doc: httpx.AsyncClient) -> None:
    """Without an AI key pages wait for typing, so the demo fills in what automatic reading would return."""
    files = [("files", (f"diary-{i + 1}.jpg", fake_diary_page(p, tilt), "image/jpeg"))
             for i, (p, tilt) in enumerate(zip(DIARY_PAGES, (0.8, -0.6)))]
    pages = (await doc.post("/api/imports", data={"offset": "0"}, files=files)).json()["pages"]
    async with SessionLocal() as db:
        for page, raw in zip(pages, DIARY_PAGES):
            job = await db.get(ImportJob, uuid.UUID(page["id"]))
            read = diary.clean_page({**raw, "legibility": "good"})
            job.result = {**job.result, **read, "demo": True}
            job.status = "review"
        await db.commit()


async def main(password: str) -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://seed", headers=H, timeout=120) as doc:
        status = (await doc.get("/api/auth/setup-status")).json()
        if not status["needs_setup"]:
            raise SystemExit("This database already has users. Seed only an empty clinic (python init_db.py --reset).")
        r = await doc.post("/api/auth/setup", json={"name": "Dr. Sandhya", "username": "sandhya", "password": password,
                                                    "clinic_name": "Dr. Sandhya's Total Dental Care"})
        r.raise_for_status()
        await doc.put("/api/settings", json={"clinic_phone": "9000000100", "clinic_address": "Jayanagar, Bengaluru",
                                             "upi_vpa": "yourclinic@upi", "upi_name": "Total Dental Care"})
        await doc.post("/api/admin/users", json={"role": "receptionist", "name": "Asha", "username": "asha", "password": password})

        ids = {}
        for p in PATIENTS:
            ids[p["name"]] = (await doc.post("/api/patients", json=p)).json()["id"]

        for name, text in DICTATIONS:
            draft = (await doc.post("/api/voice", data={"text": text, "patient_id": ids[name]})).json()
            d = draft["data"]
            body = {k: d[k] for k in ("note", "teeth", "procedures", "planned_procedures", "medications", "alerts",
                                      "next_appointment", "billing", "lab_work")}
            body.update(patient_id=ids[name], transcript=draft["transcript"])
            (await doc.post(f"/api/drafts/{draft['id']}/approve", json=body)).raise_for_status()

        today = config.clinic_today()
        for i, (name, hour, reason) in enumerate([
            ("Lakshmi Narayan", 10, "Gum check after scaling"),
            ("Meera Iyer", 11, "Crown trial"),
            ("Fatima Sheikh", 12, "New patient: sensitivity"),
            ("Anil Deshpande", 17, "Extraction review"),
        ]):
            starts = datetime(today.year, today.month, today.day, hour, 30 if i % 2 else 0, tzinfo=config.CLINIC_TZ)
            await doc.post("/api/appointments", json={"patient_id": ids[name], "starts_at": starts.isoformat(), "reason": reason})

        for k, (subtype, teeth, ago) in enumerate([("IOPA", "36", 0), ("IOPA", "36", 400)]):
            await doc.post("/api/documents", data={"patient_id": ids["Ramesh Kumar"], "kind": "radiograph", "subtype": subtype,
                                                  "teeth": teeth, "visible_to_patient": "true",
                                                  "taken_on": (today - timedelta(days=ago)).isoformat(), "title": f"{subtype} {teeth}"},
                           files={"file": (f"iopa{k}.jpg", fake_iopa(k), "image/jpeg")})

        await doc.post("/api/tasks", json={"patient_id": ids["Ramesh Kumar"], "title": "Upload your blood sugar (HbA1c) report"})
        await doc.post("/api/tasks", json={"patient_id": ids["Ramesh Kumar"], "title": "Fill your medical history", "kind": "history"})
        invite = (await doc.post(f"/api/patients/{ids['Ramesh Kumar']}/invite", json={})).json()
        await doc.post("/api/scans/benchmark", json={"preset": "quick"})
        await seed_diary(doc)

    async with httpx.AsyncClient(transport=transport, base_url="http://seed", headers=H) as pat:
        r = await pat.post("/api/auth/activate", json={"username": invite["username"], "code": invite["code"], "password": password})
        r.raise_for_status()
        await pat.post("/api/portal/appointments", json={"preferred_date": (today + timedelta(days=4)).isoformat(),
                                                         "preferred_time": "11:00", "reason": "Cleaning for my wife too?"})

    print("Demo clinic ready.")
    print("  Doctor:       sandhya")
    print("  Receptionist: asha")
    print("  Patient app:  9000000101")
    print("  (all use the password you passed in)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--password", required=True, help="password for all demo accounts (min 6 characters)")
    asyncio.run(main(parser.parse_args().password))
