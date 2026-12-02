import json
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from src.config import TIMEZONE, DB_PATH
from src.tools import get_slot_by_id

DRAFTS_PATH = "data/crm_drafts.json"
ERRORS_PATH = "data/crm_errors.json"

REQUIRED_FIELDS = {
    "draft_id",
    "patient_name",
    "patient_phone",
    "service_id",
    "doctor_id",
    "slot_id",
    "requested_date",
    "requested_time",
}


def _now_iso() -> str:
    return datetime.now(ZoneInfo(TIMEZONE)).isoformat(timespec="seconds")


def _load_json_list(path: str) -> list:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_json_list(path: str, items: list) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=2)


def get_draft_by_id(draft_id: str, drafts_path: str = DRAFTS_PATH) -> dict | None:
    drafts = _load_json_list(drafts_path)
    return next((d for d in drafts if d.get("draft_id") == draft_id), None)


def create_draft_booking(
    draft_data: dict,
    simulate_error: str | None = None,
    drafts_path: str = DRAFTS_PATH,
    errors_path: str = ERRORS_PATH,
    db_path: str = DB_PATH,
    retry_delay_sec: float = 0.2,
) -> dict:
    if not isinstance(draft_data, dict):
        return {"status": "error", "data": None, "error": {"code": "INVALID_PAYLOAD", "message": "Payload must be a dict"}}

    missing = [f for f in REQUIRED_FIELDS if not draft_data.get(f)]
    if missing:
        return {
            "status": "error",
            "data": None,
            "error": {"code": "INVALID_PAYLOAD", "message": f"Missing fields: {', '.join(missing)}"},
        }

    draft_id = draft_data["draft_id"]

    # 1. Проверка идемпотентности (не создан ли черновик ранее)
    existing = get_draft_by_id(draft_id, drafts_path=drafts_path)
    if existing:
        return {"status": "already_exists", "data": existing, "error": None}

    # 2. Контрольная проверка слота перед записью
    slot_check = get_slot_by_id(draft_data["slot_id"], service_id=draft_data["service_id"], db_path=db_path)
    if slot_check["status"] != "success" or not slot_check["data"].get("is_available"):
        return {
            "status": "error",
            "data": None,
            "error": {"code": "SLOT_NO_LONGER_AVAILABLE", "message": "Selected slot is no longer available"},
        }

    # 3. Попытки отправки в CRM (максимум 2: основная + 1 ретрай)
    for attempt in range(1, 3):
        # Перед повторной попыткой сверяем, не успела ли заявка сохраниться перед сбоем
        if attempt > 1:
            existing_after_timeout = get_draft_by_id(draft_id, drafts_path=drafts_path)
            if existing_after_timeout:
                return {"status": "already_exists", "data": existing_after_timeout, "error": None}

        if simulate_error == "TIMEOUT_ALWAYS" or (simulate_error == "TIMEOUT_ONCE" and attempt == 1):
            if attempt == 1:
                time.sleep(retry_delay_sec)
                continue
            # Если вторая попытка тоже упала — логируем инцидент для администратора
            errors = _load_json_list(errors_path)
            error_record = {
                "draft_id": draft_id,
                "failed_at": _now_iso(),
                "error_code": "CRM_UNAVAILABLE",
                "payload": draft_data,
            }
            errors.append(error_record)
            _save_json_list(errors_path, errors)
            return {
                "status": "error",
                "data": None,
                "error": {"code": "CRM_UNAVAILABLE", "message": "CRM timeout after retry. Escalated to admin."},
            }

        # Успешная запись черновика
        record = {
            **draft_data,
            "status": "DRAFT_PENDING_ADMIN",
            "created_at": _now_iso(),
        }
        drafts = _load_json_list(drafts_path)
        drafts.append(record)
        _save_json_list(drafts_path, drafts)
        return {"status": "created", "data": record, "error": None}
