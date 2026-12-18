import csv
import copy
import json
from pathlib import Path

from triage import triage


ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "client-inbox.json").read_text(encoding="utf-8"))


def rows_by_id():
    return {row["id"]: row for row in triage(DATA)}


def test_checked_in_csv_has_24_rows_and_no_sensitive_numbers():
    output = ROOT / "output" / "triage.csv"
    contents = output.read_text(encoding="utf-8")
    assert "4521 8890 1234" not in contents
    assert "+91 90000 11223" not in contents
    with output.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 24
    assert len(contents.splitlines()) == 25
    assert "data_as_of" in rows[0]
    assert rows == triage(DATA)
    assert all(bool(row["draft"]) == bool(row["data_as_of"]) for row in rows)
    assert all("\n" not in row["draft"] and "\r" not in row["draft"] for row in rows)


def test_csv_orders_urgent_then_review_then_specialists_then_drafts():
    with (ROOT / "output" / "triage.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    priority = {"human_urgent": 0, "human_review": 1, "status_draft": 3}
    ranks = [priority.get(row["route"], 2) for row in rows]
    assert ranks == sorted(ranks)
    assert [row["id"] for row in rows if row["route"] == "human_urgent"] == [
        "m01", "m03", "m07", "m11", "m15", "m20"
    ]


def test_unknown_and_partial_references_get_no_draft():
    rows = rows_by_id()
    assert rows["m14"]["case"] == "email:m14"
    assert rows["m14"]["draft"] == ""
    assert rows["m21"]["case"] == "SR-40160"
    assert rows["m21"]["draft"] == ""
    assert rows["m24"]["case"] == "SR-40133"


def test_safety_complaints_and_refunds_never_get_drafts():
    rows = rows_by_id()
    for message_id in ("m03", "m11", "m20", "m02", "m18"):
        assert rows[message_id]["draft"] == ""


def test_same_day_repeat_escalates_but_next_day_repeat_gets_drafts():
    rows = rows_by_id()
    for message_id in ("m01", "m07", "m15"):
        assert rows[message_id]["case"] == "SR-40112"
        assert rows[message_id]["route"] == "human_urgent"
        assert rows[message_id]["draft"] == ""
    assert rows["m01"]["category"] == "repeat_visit_followup"
    assert rows["m12"]["case"] == rows["m22"]["case"] == "SR-40099"
    assert rows["m12"]["route"] == "covered_by_latest"
    assert "m22" in rows["m12"]["reason"]
    assert rows["m12"]["draft"] == rows["m12"]["data_as_of"] == ""
    assert rows["m22"]["route"] == "status_draft"
    assert "12 Dec, 10 am–1 pm" in rows["m22"]["draft"]
    assert "2026-12-11T07:00:00+05:30" in rows["m22"]["data_as_of"]
    assert "2026-12-11" not in rows["m22"]["draft"]


def test_awaiting_part_gets_draft_and_unassigned_goes_to_human():
    rows = rows_by_id()
    assert "waiting for a part" in rows["m10"]["draft"]
    assert "chimney" in rows["m10"]["draft"]
    assert "isn't a visit date" in rows["m10"]["draft"]
    assert rows["m04"]["route"] == "human_review"
    assert rows["m04"]["draft"] == ""


def test_drafts_are_customer_facing_and_export_warning_is_agent_only():
    rows = rows_by_id()
    draft = rows["m05"]["draft"]
    assert draft.startswith("Hi, thanks for getting in touch.")
    assert "split AC" in draft
    assert "12 Dec, 2–5 pm" in draft
    assert draft.endswith("Regards, Kelvin Support")
    assert "export" not in draft.lower()
    assert "verify current status before sending" in rows["m05"]["data_as_of"]
    assert rows["m11"]["data_as_of"] == ""


def test_new_wordings_fail_closed_on_risk_and_only_clear_status_gets_draft():
    data = copy.deepcopy(DATA)
    bodies = {
        "new_damage": "Your technician broke my cupboard door, SR-40087",
        "new_safety": "The AC plug is sparking; can you update me on SR-40087?",
        "new_money": "You charged me twice for SR-40087. Can I get an update?",
        "new_legal": "My lawyer is preparing a notice for SR-40087. What's the status?",
        "new_hinglish": "Bahut gussa hai, SR-40087 kab aayega?",
        "new_status": "Could you confirm the visit date for SR-40087?",
    }
    for message_id, body in bodies.items():
        data["inbox"].append(
            {"id": message_id, "received": "2026-12-11T17:00:00+05:30", "subject": "Service", "body": body}
        )
    rows = {row["id"]: row for row in triage(data)}
    expected_risk_categories = {
        "new_damage": "complaint",
        "new_safety": "safety",
        "new_money": "money_issue",
        "new_legal": "legal_complaint",
        "new_hinglish": "complaint",
    }
    for message_id, category in expected_risk_categories.items():
        assert rows[message_id]["draft"] == ""
        assert rows[message_id]["route"] in {"human_review", "human_urgent"}
        assert rows[message_id]["category"] == category
    assert rows["new_status"]["route"] == "status_draft"
    assert "split AC" in rows["new_status"]["draft"]


def test_later_complaint_clears_an_earlier_status_draft():
    data = copy.deepcopy(DATA)
    data["inbox"].append(
        {
            "id": "later_complaint",
            "received": "2026-12-11T18:00:00+05:30",
            "subject": "Service problem",
            "body": "Your technician damaged my door, SR-40087.",
        }
    )
    rows = {row["id"]: row for row in triage(data)}
    assert rows["m05"]["route"] == "covered_by_latest"
    assert rows["m05"]["draft"] == rows["m05"]["data_as_of"] == ""
    assert "later_complaint" in rows["m05"]["reason"]
    assert rows["later_complaint"]["route"] == "human_urgent"
