from datetime import date

import diary

TODAY = date(2026, 12, 1)


def test_dates_are_read_day_first_and_years_carry_forward():
    parse = diary.parse_written_date
    assert parse("12/3/19", None, TODAY) == date(2019, 3, 12)
    assert parse("Tue 12.03.2019", None, TODAY) == date(2019, 3, 12)
    assert parse("12th March 2019", None, TODAY) == date(2019, 3, 12)
    assert parse("2019-03-12", None, TODAY) == date(2019, 3, 12)
    assert parse("14/3", date(2019, 3, 12), TODAY) == date(2019, 3, 14)
    assert parse("2/1", date(2019, 12, 28), TODAY) == date(2020, 1, 2), "a diary moves forward into the new year"
    assert parse("11/3", date(2019, 3, 12), TODAY) == date(2019, 3, 11), "a day back is a correction, not next year"
    assert parse("14/3", None, TODAY) is None, "no year and nothing before it: ask the person"
    assert parse("31/2/19", None, TODAY) is None
    assert parse("12/3/27", None, TODAY) is None, "future dates are never invented"
    assert parse("Ramesh", None, TODAY) is None


def test_every_entry_gets_a_date_and_says_where_it_came_from():
    pages = [
        {"page_date_written": "12/3/19", "entries": [{"date_written": ""}, {"date_written": "14/3"}, {"date_written": ""}]},
        {"page_date_written": "", "entries": [{"date_written": ""}]},
        {"last_date": "2019-04-02", "entries": [{"date_written": "9/9/99"}]},
        {"page_date_written": "", "entries": [{"date_written": "5/4"}]},
    ]
    diary.resolve_pages(pages, TODAY)
    got = [(e["date"], e["date_source"]) for p in pages for e in p["entries"] if "date" in e]
    assert got == [
        ("2019-03-12", "page"),
        ("2019-03-14", "written"),
        ("2019-03-14", "entry above"),
        ("2019-03-14", "previous page"),
        ("2019-04-05", "written"),
    ]
    assert "date" not in pages[2]["entries"][0], "a filed page keeps what the user confirmed"


def test_missing_dates_stay_missing():
    pages = [{"page_date_written": "", "entries": [{"date_written": ""}]}]
    diary.resolve_pages(pages, TODAY)
    assert (pages[0]["entries"][0]["date"], pages[0]["entries"][0]["date_source"]) == ("", "missing")


def test_clean_page_rederives_teeth_and_rejects_junk():
    page = diary.clean_page({
        "page_date": " 12/3/19 ",
        "legibility": "excellent",
        "other_notes": ["Lab paid 2000", "", 5],
        "entries": [
            {"name": "Ramesh", "phone": "+91 98450 12345", "text": "RCT 36 started, 4500/- pd 1500", "teeth": [99, "46"],
             "charged": "4500/-", "paid": 1500},
            {"name": "", "text": ""},
            "not an entry",
            {"name": "Lakshmi", "text": "Ext 48", "charged": -5, "paid": True},
        ],
    })
    assert page["page_date_written"] == "12/3/19" and page["legibility"] == "fair"
    assert page["other_notes"] == ["Lab paid 2000"]
    first, second = page["entries"]
    assert first["teeth"] == [46, 36] and first["procedures"] == ["rct"]
    assert (first["phone"], first["charged"], first["paid"]) == ("9845012345", 4500, 1500)
    assert second["teeth"] == [48] and (second["charged"], second["paid"]) == (None, None)


def test_patient_line_only_states_written_facts():
    assert diary.summary_line(["rct"], [36]) == "From the clinic's records: Root Canal Treatment (tooth 36)."
    assert diary.summary_line([], []) == "A visit from the clinic's records."
