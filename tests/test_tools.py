import json
from src.tools import get_services, get_price, get_available_slots, get_slot_by_id


# --- Тесты get_services() (1.1 - 1.4) ---
def test_1_1_get_all_services():
    res = get_services()
    assert res["status"] == "success"
    assert len(res["data"]) == 5


def test_1_2_get_services_by_specialization():
    res = get_services("Имплантолог")
    assert res["status"] == "success"
    assert len(res["data"]) == 1
    assert res["data"][0]["service_id"] == "SRV-03"
    assert res["data"][0]["duration_minutes"] == 45


def test_1_3_get_services_not_found():
    res = get_services("Окулист")
    assert res["status"] == "not_found"
    assert res["error"]["code"] == "SPECIALIZATION_NOT_FOUND"


def test_1_4_get_services_invalid_param():
    res = get_services(123)
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_PARAMETER"


# --- Тесты get_price() (2.1 - 2.5) ---
def test_2_1_get_price_fixed():
    res = get_price("SRV-01")
    assert res["status"] == "success"
    assert res["data"]["price"] == 5000
    assert res["data"]["price_type"] == "fixed"


def test_2_2_get_price_from_with_note():
    res = get_price("SRV-05")
    assert res["status"] == "success"
    assert res["data"]["price"] == 30000
    assert res["data"]["price_type"] == "from"
    assert "осмотре" in res["data"]["price_note"]


def test_2_3_get_price_not_found():
    res = get_price("SRV-999")
    assert res["status"] == "not_found"
    assert res["error"]["code"] == "SERVICE_NOT_FOUND"


def test_2_4_get_price_invalid_param():
    res = get_price(101)
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_PARAMETER"


def test_2_5_get_price_missing_note(tmp_path):
    bad_db = tmp_path / "bad_db.json"
    bad_db.write_text(json.dumps({
        "services": [{"service_id": "SRV-01", "name": "Test", "price": 1000, "price_type": "fixed", "price_note": ""}]
    }), encoding="utf-8")
    res = get_price("SRV-01", db_path=str(bad_db))
    assert res["status"] == "error"
    assert res["error"]["code"] == "PRICE_NOTE_MISSING"


# --- Тесты расписания (3.1 - 3.7) ---
def test_3_1_available_slots_implantologist_nov23(mock_now):
    res = get_available_slots("Имплантолог", "2026-11-23", "SRV-03", current_time=mock_now)
    assert res["status"] == "success"
    slots = res["data"]["slots"]
    assert len(slots) == 2
    assert slots[0]["doctor_id"] == "DOC-06"
    assert slots[0]["start_time"] == "11:00"
    assert slots[0]["end_time"] == "11:45"


def test_3_2_no_slots_implantologist_nov20(mock_now):
    res = get_available_slots("Имплантолог", "2026-11-20", "SRV-03", current_time=mock_now)
    assert res["status"] == "not_found"
    assert res["error"]["code"] == "NO_SLOTS_AVAILABLE"


def test_3_3_past_date_not_allowed(mock_now):
    res = get_available_slots("Терапевт", "2026-11-17", "SRV-01", current_time=mock_now)
    assert res["status"] == "error"
    assert res["error"]["code"] == "PAST_DATE_NOT_ALLOWED"


def test_3_4_get_slot_by_id_available(mock_now):
    res = get_slot_by_id("SLOT-DOC06-20261123-1100", "SRV-03", current_time=mock_now)
    assert res["status"] == "success"
    assert res["data"]["is_available"] is True
    assert "+05:00" in res["data"]["checked_at"]
    assert "+05:00" in res["data"]["slot_expires_at"]


def test_3_5_get_slot_by_id_not_found(mock_now):
    res = get_slot_by_id("SLOT-UNKNOWN-999", "SRV-01", current_time=mock_now)
    assert res["status"] == "not_found"
    assert res["error"]["code"] == "SLOT_NOT_FOUND"


def test_3_6_service_specialization_mismatch(mock_now):
    res = get_available_slots("Терапевт", "2026-11-20", "SRV-03", current_time=mock_now)
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_PARAMETER"


def test_3_7_get_slot_by_id_booked(mock_now):
    res = get_slot_by_id("SLOT-DOC01-20261120-1200", "SRV-01", current_time=mock_now)
    assert res["status"] == "success"
    assert res["data"]["is_available"] is False


def test_1_5_get_services_missing_price_note(tmp_path):
    bad_db = tmp_path / "bad_services.json"
    bad_db.write_text(json.dumps({"services": [{"service_id": "SRV-01", "name": "Осмотр", "specialization": "Терапевт", "price": 5000, "price_note": ""}]}), encoding="utf-8")
    res = get_services(db_path=str(bad_db))
    assert res["status"] == "error"
    assert res["error"]["code"] == "PRICE_NOTE_MISSING"

def test_3_8_get_slot_by_id_with_60min_service(mock_now):
    res = get_slot_by_id("SLOT-DOC01-20261120-1000", service_id="SRV-04", current_time=mock_now)
    assert res["status"] == "success"
    assert res["data"]["start_time"] == "10:00"
    assert res["data"]["end_time"] == "11:00"

def test_3_9_available_slots_filters_past_time_today():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    same_day_afternoon = datetime(2026, 11, 20, 14, 0, 0, tzinfo=ZoneInfo("Asia/Almaty"))
    res = get_available_slots("Терапевт", "2026-11-20", "SRV-01", current_time=same_day_afternoon)
    assert res["status"] == "success"
    times = [s["start_time"] for s in res["data"]["slots"]]
    assert "10:00" not in times
    assert "14:30" in times


def test_3_10_get_slot_by_id_missing_service_id(mock_now):
    res = get_slot_by_id("SLOT-DOC01-20261120-1000", "", current_time=mock_now)
    assert res["status"] == "error"
    assert res["error"]["code"] == "INVALID_PARAMETER"
