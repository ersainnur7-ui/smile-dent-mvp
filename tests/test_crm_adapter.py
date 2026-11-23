import json
from src.crm_adapter import create_draft_booking, get_draft_by_id


def _sample_draft(draft_id="DRF-20261123-001", slot_id="SLOT-DOC06-20261123-1100"):
    return {
        "draft_id": draft_id,
        "patient_name": "Аскар",
        "patient_phone": "+77010000000",
        "service_id": "SRV-03",
        "doctor_id": "DOC-06",
        "slot_id": slot_id,
        "requested_date": "2026-11-23",
        "requested_time": "11:00",
    }


def test_2_1_create_draft_success(tmp_path):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    res = create_draft_booking(_sample_draft(), drafts_path=drafts_file, errors_path=errors_file)
    assert res["status"] == "created"
    assert res["data"]["status"] == "DRAFT_PENDING_ADMIN"
    assert get_draft_by_id("DRF-20261123-001", drafts_path=drafts_file) is not None


def test_2_2_idempotency_no_duplicates(tmp_path):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    first = create_draft_booking(_sample_draft(), drafts_path=drafts_file, errors_path=errors_file)
    second = create_draft_booking(_sample_draft(), drafts_path=drafts_file, errors_path=errors_file)

    assert first["status"] == "created"
    assert second["status"] == "already_exists"
    saved = json.loads((tmp_path / "drafts.json").read_text(encoding="utf-8"))
    assert len(saved) == 1


def test_2_3_reject_booked_slot(tmp_path):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    payload = _sample_draft(slot_id="SLOT-DOC01-20261120-1200")
    res = create_draft_booking(payload, drafts_path=drafts_file, errors_path=errors_file)

    assert res["status"] == "error"
    assert res["error"]["code"] == "SLOT_NO_LONGER_AVAILABLE"


def test_2_4_retry_succeeds_after_single_timeout(tmp_path):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    res = create_draft_booking(
        _sample_draft(),
        simulate_error="TIMEOUT_ONCE",
        drafts_path=drafts_file,
        errors_path=errors_file,
        retry_delay_sec=0.01,
    )
    assert res["status"] == "created"
    assert res["data"]["status"] == "DRAFT_PENDING_ADMIN"


def test_2_5_escalate_after_double_timeout(tmp_path):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    res = create_draft_booking(
        _sample_draft(),
        simulate_error="TIMEOUT_ALWAYS",
        drafts_path=drafts_file,
        errors_path=errors_file,
        retry_delay_sec=0.01,
    )
    assert res["status"] == "error"
    assert res["error"]["code"] == "CRM_UNAVAILABLE"
    errors = json.loads((tmp_path / "errors.json").read_text(encoding="utf-8"))
    assert len(errors) == 1
    assert errors[0]["draft_id"] == "DRF-20261123-001"
