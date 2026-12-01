from datetime import date, timedelta

import dental
from matching import PatientRef, confident_pick, find_candidates, name_similarity

TODAY = date(2026, 11, 27)


def test_teeth_from_numbers_and_anatomy():
    text = "Deep caries on 36 and 37, lower right first molar tender. Age 45, quoted rs 4500."
    assert dental.extract_teeth(text) == [46, 36, 37]


def test_teeth_ignore_doses_money_and_vitals():
    assert dental.extract_teeth("Amoxicillin 500 mg, collected 1,500 rupees, BP 140/90, 25 years old") == []


def test_teeth_palmer_shorthand():
    assert dental.extract_teeth("Mobility in LR6 and UL8") == [46, 28]


def test_billing_splits_quote_and_collection():
    items = dental.extract_billing("RCT started on 36. Quoted 6000 for RCT, collected 1500 today.")
    assert {(i["amount"], i["status"]) for i in items} == {(6000, "quoted"), (1500, "collected")}
    assert all(i["label"] == "Root Canal Treatment" for i in items)


def test_billing_handles_k_and_rupee_symbol():
    items = dental.extract_billing("Implant estimate 35k. Paid ₹2,000 by UPI.")
    assert {(i["amount"], i["status"]) for i in items} == {(35000, "quoted"), (2000, "collected")}


def test_medications_dose_frequency_days():
    meds = dental.extract_medications("Rx amoxicillin 500 mg tds for 5 days and zerodol p bd for 3 days")
    assert meds[0] == {"drug": "Amoxicillin", "dose": "500 mg", "frequency": "Three times daily", "days": 5, "notes": ""}
    assert meds[1]["drug"] == "Aceclofenac + Paracetamol"
    assert meds[1]["frequency"] == "Twice daily" and meds[1]["days"] == 3


def test_alerts_respect_negation():
    labels = [a["label"] for a in dental.extract_alerts("No diabetes. Patient is on ecosprin. Allergic to penicillin.")]
    assert labels == ["Allergic to penicillin", "Blood thinner"]


def test_next_visit_relative_date_and_time():
    nv = dental.extract_next_visit("Review after 1 week at 5 pm.", TODAY)
    assert nv == {"date": (TODAY + timedelta(days=7)).isoformat(), "time": "17:00", "reason": "Review"}


def test_next_visit_weekday():
    nv = dental.extract_next_visit("Come back next Thursday for crown cementation.", TODAY)
    assert nv is not None and date.fromisoformat(nv["date"]).weekday() == 3
    assert date.fromisoformat(nv["date"]) > TODAY


def test_booking_sentence_with_name_before_the_date():
    text = "Book Meera for crown cementation next Thursday at 5"
    nv = dental.extract_next_visit(text, TODAY)
    assert nv == {"date": "2026-12-03", "time": "17:00", "reason": "Crown"}
    assert dental.extract_next_visit("Book Ramesh at 10 next Monday for RCT", TODAY) == {
        "date": "2026-11-30", "time": "10:00", "reason": "Root Canal Treatment"}
    assert dental.guess_name(text) == "Meera"
    _, done, planned = dental.structure_note(text)
    assert done == [] and planned == ["crown"]


def test_numbers_that_are_not_dates_or_times():
    assert dental.extract_next_visit("Review the crown, 2 mm margin at 36", TODAY) is None
    assert dental.parse_time("Amoxicillin at 500 mg") is None


def test_intent():
    assert dental.detect_intent("What did we do for Anil last time?") == "question"
    assert dental.detect_intent("Book Meera for crown fitting next Thursday at 4 pm") == "appointment"
    assert dental.detect_intent("Ramesh came with pain in 46") == "note"


def test_structure_note_sections_and_plan():
    note, done, planned = dental.structure_note(
        "Came with pain in lower left back tooth. Deep caries on 36. Access opening done. Plan RCT completion and crown."
    )
    assert note["chief_complaint"].startswith("Came with pain")
    assert "caries" in note["findings"]
    assert "Access opening" in note["treatment_done"]
    assert done == ["rct"] and planned == ["crown"]


def test_name_guess():
    assert dental.guess_name("Ramesh Kumar came with pain in 46") == "Ramesh Kumar"


def test_patient_matching_handles_shared_first_names():
    refs = [PatientRef(1, "Ramesh Kumar", "9845012345"), PatientRef(2, "Ramesh Rao", None), PatientRef(3, "Anita Desai", None)]
    both = find_candidates("Ramesh", "Ramesh came with pain", refs)
    assert {c["name"] for c in both} == {"Ramesh Kumar", "Ramesh Rao"}
    assert confident_pick(both) is None
    exact = find_candidates("Ramesh Kumar", "Ramesh Kumar came with pain", refs)
    assert confident_pick(exact) == "1"
    by_phone = find_candidates(None, "patient phone 98450 12345", refs)
    assert by_phone[0]["name"] == "Ramesh Kumar"


def test_name_similarity_tolerates_titles_and_typos():
    assert name_similarity("Mrs. Lakshmi Narayan", "Lakshmi Narayanan") > 0.85
    assert name_similarity("Suresh", "Mahesh Gowda") < 0.6
