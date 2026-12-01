import io
import uuid
from datetime import timedelta

import numpy as np
from PIL import Image

import config
import jobs
from tests.test_shade import lab_to_linear, to_srgb8


def png(color=(200, 180, 160), size=(64, 48)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def shade_photo(tooth_lab) -> bytes:
    cast = np.array([1.1, 1.0, 0.85])
    img = np.zeros((80, 160, 3))
    img[:, :80] = to_srgb8(lab_to_linear(50.0, 0.0, 0.0) * cast)
    img[:, 80:] = to_srgb8(lab_to_linear(*tooth_lab) * cast)
    buf = io.BytesIO()
    Image.fromarray(img.astype(np.uint8)).save(buf, "PNG")
    return buf.getvalue()


DICTATION = (
    "Ramesh Kumar came with pain in lower left back tooth. Deep caries on 36. Patient is on ecosprin. "
    "Access opening done for RCT on 36. Rx amoxicillin 500 mg tds for 5 days. "
    "Quoted 6000 for RCT, collected 1500 today. Review after 1 week."
)


async def test_clinic_day_end_to_end(doctor, make_client):
    r = await doctor.post("/api/admin/users", json={"role": "receptionist", "name": "Asha", "username": "asha", "password": "front-desk-1"})
    assert r.status_code == 200, r.text
    r = await doctor.put("/api/settings", json={"upi_vpa": "totaldental@okaxis", "upi_name": "Total Dental Care", "clinic_phone": "9876500000"})
    assert r.status_code == 200, r.text

    r = await doctor.post("/api/patients", json={"name": "Ramesh Kumar", "phone": "+91 98450 12345", "age": 52, "language": "kn"})
    patient = r.json()
    pid = patient["id"]
    assert patient["phone"] == "9845012345"

    r = await doctor.post("/api/voice", data={"text": DICTATION})
    draft = r.json()
    assert draft["status"] == "ready" and draft["patient_id"] == pid
    d = draft["data"]
    assert 36 in d["teeth"] and "rct" in d["procedures"]
    assert any(a["label"] == "Blood thinner" for a in d["alerts"])

    approve = {k: d[k] for k in ("note", "teeth", "procedures", "planned_procedures", "medications", "alerts",
                                 "next_appointment", "billing", "lab_work")}
    approve.update(patient_id=pid, transcript=draft["transcript"])
    r = await doctor.post(f"/api/drafts/{draft['id']}/approve", json=approve)
    assert r.status_code == 200, r.text
    result = r.json()
    assert {"prescription_id", "appointment_id", "bill_id"} <= set(result["created"])
    assert "Root Canal Treatment" in result["visit"]["summary"]["en"]

    p = (await doctor.get(f"/api/patients/{pid}")).json()
    assert p["balance"] == 4500
    assert any(a["label"] == "Blood thinner" for a in p["alerts"])
    chart = {t["tooth"]: t for t in (await doctor.get(f"/api/patients/{pid}/teeth")).json()["teeth"]}
    assert chart[36]["status"] == "treated"

    r = await doctor.post("/api/ask", json={"question": "What did we do for Ramesh Kumar on tooth 36?"})
    assert r.json()["sources"][0]["patient_id"] == pid

    r = await doctor.post("/api/documents", data={"patient_id": pid, "kind": "radiograph", "subtype": "IOPA", "teeth": "36",
                                                 "visible_to_patient": "true"}, files={"file": ("iopa.png", png(), "image/png")})
    xray = r.json()
    assert r.status_code == 200 and xray["thumb_url"] and xray["teeth"] == [36]
    thumb = await doctor.get(xray["thumb_url"])
    assert thumb.headers["content-type"] == "image/jpeg"
    private = (await doctor.post("/api/documents", data={"patient_id": pid, "kind": "photo"},
                                 files={"file": ("p.png", png((10, 10, 10)), "image/png")})).json()
    r = await doctor.post("/api/documents", data={"patient_id": pid, "kind": "report"},
                          files={"file": ("x.html", b"<script>alert(1)</script>", "text/html")})
    assert r.status_code == 415

    task = (await doctor.post("/api/tasks", json={"patient_id": pid, "title": "Upload your blood sugar report"})).json()
    invite = (await doctor.post(f"/api/patients/{pid}/invite", json={})).json()

    patient_app = await make_client()
    r = await patient_app.post("/api/auth/activate", json={"username": invite["username"], "code": invite["code"], "password": "ramesh-123"})
    assert r.status_code == 200, r.text
    home = (await patient_app.get("/api/portal/home")).json()
    assert home["due"] == 4500 and home["upcoming"] and len(home["tasks"]) == 1
    assert home["latest_visit"]["summary"]["en"] and "transcript" not in home["latest_visit"]

    visible = {doc["id"] for doc in (await patient_app.get("/api/portal/documents")).json()}
    assert xray["id"] in visible and private["id"] not in visible
    assert (await patient_app.get(private["url"])).status_code == 404
    assert (await patient_app.get("/api/patients")).status_code == 403
    assert (await patient_app.get(f"/api/patients/{pid}/visits")).status_code == 403

    r = await patient_app.post("/api/portal/documents", data={"kind": "report", "task_id": task["id"]},
                               files={"file": ("sugar.png", png(), "image/png")})
    assert r.status_code == 200, r.text
    assert (await patient_app.get("/api/portal/home")).json()["tasks"] == []

    bill = (await patient_app.get("/api/portal/bills")).json()[0]
    upi = (await patient_app.get(f"/api/portal/bills/{bill['id']}/upi")).json()
    assert upi["configured"] and "am=4500.00" in upi["uri"] and "<svg" in upi["svg"]
    r = await patient_app.post(f"/api/portal/bills/{bill['id']}/claim", json={"amount": 4500, "reference": "UTR998877"})
    assert r.status_code == 200
    claimed = (await doctor.get("/api/bills?status=claimed")).json()["items"][0]
    pay = next(x for x in claimed["payments"] if x["status"] == "claimed")
    assert (await doctor.patch(f"/api/payments/{pay['id']}", json={"status": "confirmed"})).status_code == 200
    assert (await doctor.get(f"/api/patients/{pid}")).json()["balance"] == 0

    r = await patient_app.put("/api/portal/history", json={"flags": {"diabetes": True}, "allergies": "penicillin", "medicines": "metformin"})
    labels = {a["label"] for a in r.json()["alerts"]}
    assert {"Diabetic", "Allergic to penicillin", "Blood thinner"} <= labels

    day = (config.clinic_today() + timedelta(days=3)).isoformat()
    r = await patient_app.post("/api/portal/appointments", json={"preferred_date": day, "preferred_time": "11:30", "reason": "Cleaning"})
    assert r.status_code == 200
    assert (await doctor.get("/api/huddle")).json()["stats"]["appointment_requests"] == 1

    desk = await make_client()
    assert (await desk.post("/api/auth/login", json={"username": "asha", "password": "front-desk-1"})).status_code == 200
    assert (await desk.post("/api/voice", data={"text": "anything"})).status_code == 403
    assert (await desk.get("/api/admin/users")).status_code == 403
    lab = (await desk.post("/api/lab", json={"patient_id": pid, "work": "Crown", "teeth": [36], "shade": "A2"})).json()
    msg = (await desk.get(f"/api/lab/{lab['id']}/message")).json()
    assert "wa.me" in msg["whatsapp_url"] and "Ramesh Kumar" in msg["text"]


async def test_mutations_need_the_csrf_header(make_client):
    bare = await make_client(headers={})
    r = await bare.post("/api/auth/login", json={"username": "x", "password": "y"})
    assert r.status_code == 403


async def test_repeated_wrong_passwords_lock_the_account(make_client):
    client = await make_client()
    for _ in range(5):
        assert (await client.post("/api/auth/login", json={"username": "nobody-here", "password": "wrong"})).status_code == 401
    assert (await client.post("/api/auth/login", json={"username": "nobody-here", "password": "wrong"})).status_code == 429


async def test_diary_pages_file_many_patients_and_carry_dates(doctor, make_client, monkeypatch):
    batch = uuid.uuid4().hex
    files = [("files", ("p1.jpg", png(), "image/png")), ("files", ("p2.png", png((90, 90, 90)), "image/png"))]
    r = await doctor.post("/api/imports", data={"batch": batch, "offset": "0"}, files=files)
    assert r.status_code == 200, r.text
    pages = r.json()["pages"]
    assert [p["page_no"] for p in pages] == [0, 1]
    await jobs.process_import(uuid.UUID(pages[0]["id"]))
    first = (await doctor.get(f"/api/imports/{pages[0]['id']}")).json()
    assert first["status"] == "review" and first["manual"] and first["document"]["patient_id"] is None

    geetha = (await doctor.post("/api/patients", json={"name": "Geetha Rao", "phone": "9811122233"})).json()
    body = {"entries": [
        {"date": "2019-03-12", "text": "Sc done. Allergic to penicillin.", "patient_id": geetha["id"], "paid": 800},
        {"date": "2019-03-12", "text": "RCT 36 1st sitting, 4500/- pd 1500", "new_patient_name": "Manjunath",
         "new_patient_phone": "9876501234", "charged": 4500, "paid": 1500},
        {"date": "2019-03-14", "text": "36 RCT completed", "new_patient_name": "Manjunath", "new_patient_phone": "98765 01234"},
    ]}
    r = await doctor.post(f"/api/imports/{pages[0]['id']}/file", json=body)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["filed"] == 3 and out["new_patients"] == 1
    assert {v["source"] for v in out["visits"]} == {"diary"}
    assert (await doctor.post(f"/api/imports/{pages[0]['id']}/file", json=body)).status_code == 409

    manju_id = out["visits"][1]["patient_id"]
    assert out["visits"][2]["patient_id"] == manju_id
    manju = (await doctor.get(f"/api/patients/{manju_id}")).json()
    assert manju["balance"] == 0, "old diary amounts must never become dues"
    visits = (await doctor.get(f"/api/patients/{manju_id}/visits")).json()
    assert {v["visit_date"] for v in visits} == {"2019-03-12", "2019-03-14"}
    assert all(36 in v["teeth"] and "rct" in v["procedures"] for v in visits)
    assert any(v["note"]["charged"] == 4500 and v["note"]["paid"] == 1500 for v in visits)
    assert any(a["label"] == "Allergic to penicillin" for a in (await doctor.get(f"/api/patients/{geetha['id']}")).json()["alerts"])

    async def fake_read(_image):
        return {"page_date_written": "", "legibility": "good", "other_notes": ["Lab paid 2000"], "entries": [
            {"date_written": "", "name": "Manjunath", "phone": "", "text": "36 crown cementation", "teeth": [36],
             "procedures": ["crown"], "charged": None, "paid": 3000},
            {"date_written": "16/3", "name": "Someone New", "phone": "", "text": "Ext 48", "teeth": [48],
             "procedures": ["extraction"], "charged": None, "paid": None},
        ]}

    monkeypatch.setattr(jobs.ai_adapter, "read_diary_page", fake_read)
    await jobs.process_import(uuid.UUID(pages[1]["id"]))
    second = (await doctor.get(f"/api/imports/{pages[1]['id']}")).json()
    first_entry, second_entry = second["result"]["entries"]
    assert (first_entry["date"], first_entry["date_source"]) == ("2019-03-14", "previous page")
    assert (second_entry["date"], second_entry["date_source"]) == ("2019-03-16", "written")
    assert first_entry["patient_id"] == manju_id and not second_entry["patient_id"]

    invite = (await doctor.post(f"/api/patients/{manju_id}/invite", json={})).json()
    patient_app = await make_client()
    r = await patient_app.post("/api/auth/activate", json={"username": invite["username"], "code": invite["code"], "password": "manju-123"})
    assert r.status_code == 200, r.text
    portal_visits = (await patient_app.get("/api/portal/visits")).json()
    assert len(portal_visits) == 2 and "note" not in portal_visits[0]
    assert portal_visits[0]["summary"]["en"].startswith("From the clinic's records")
    assert (await patient_app.get(f"/api/documents/{first['document']['id']}/file")).status_code == 404


async def test_shade_calibration_and_match(doctor):
    boxes = {"tooth_box": "0.6,0.2,0.9,0.8", "gray_box": "0.1,0.2,0.4,0.8"}
    for name, lab in (("A2", (72.0, 1.5, 16.0)), ("A3", (68.0, 2.8, 21.0)), ("B1", (78.0, -0.5, 9.0))):
        r = await doctor.post("/api/shade/refs", data={**boxes, "shade_name": name}, files={"file": ("ref.png", shade_photo(lab), "image/png")})
        assert r.status_code == 200, r.text
    r = await doctor.post("/api/shade/measure", data=boxes, files={"file": ("tooth.png", shade_photo((71.5, 1.7, 16.6)), "image/png")})
    out = r.json()
    assert out["calibrated"] and out["matches"][0]["shade"] == "A2"


async def test_scan_helpers(doctor):
    r = await doctor.get("/api/scans/marker.png?square_mm=7")
    assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n"
    b = (await doctor.get("/api/scans/budget?f_px=1400&distance_mm=100&baseline_mm=15&views=4")).json()
    assert b["budget"]["total_um"] > 0 and b["f_px_for_target"] > 0
