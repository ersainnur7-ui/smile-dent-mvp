import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from src.config import TIMEZONE, DB_PATH, SLOT_EXPIRATION_MINUTES

ALLOWED_SPECIALIZATIONS = {"Терапевт", "Ортодонт", "Имплантолог"}

def _now(current_time: datetime | None = None) -> datetime:
    tz = ZoneInfo(TIMEZONE)
    if current_time is None:
        return datetime.now(tz)
    return current_time.replace(tzinfo=tz) if current_time.tzinfo is None else current_time.astimezone(tz)

def _load_db(db_path: str = DB_PATH) -> dict | None:
    try:
        with open(db_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def get_services(specialization: str | None = None, db_path: str = DB_PATH) -> dict:
    if specialization is not None and not isinstance(specialization, str):
        return {"status": "error", "data": [], "error": {"code": "INVALID_PARAMETER", "message": "Specialization must be a string or None"}}
    if specialization is not None and specialization not in ALLOWED_SPECIALIZATIONS:
        return {"status": "not_found", "data": [], "error": {"code": "SPECIALIZATION_NOT_FOUND", "message": f"Specialization '{specialization}' not found"}}
    db = _load_db(db_path)
    if db is None:
        return {"status": "error", "data": [], "error": {"code": "DB_READ_ERROR", "message": "Failed to read database"}}
    services = db.get("services", [])
    if specialization:
        services = [s for s in services if s.get("specialization") == specialization]
    for s in services:
        note = s.get("price_note")
        if not note or not str(note).strip():
            return {"status": "error", "data": [], "error": {"code": "PRICE_NOTE_MISSING", "message": f"Price note missing for {s.get('service_id')}"}}
    return {"status": "success", "data": services, "error": None}

def get_price(service_id: str, db_path: str = DB_PATH) -> dict:
    if not isinstance(service_id, str) or not service_id.strip():
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "service_id must be a non-empty string"}}
    db = _load_db(db_path)
    if db is None:
        return {"status": "error", "data": None, "error": {"code": "DB_READ_ERROR", "message": "Failed to read database"}}
    service = next((s for s in db.get("services", []) if s.get("service_id") == service_id), None)
    if not service:
        return {"status": "not_found", "data": None, "error": {"code": "SERVICE_NOT_FOUND", "message": f"Service '{service_id}' not found"}}
    price_note = service.get("price_note")
    if not price_note or not str(price_note).strip():
        return {"status": "error", "data": None, "error": {"code": "PRICE_NOTE_MISSING", "message": "Price note is missing for this service"}}
    return {"status": "success", "data": {"service_id": service["service_id"], "name": service["name"], "price": service["price"], "currency": service.get("currency", "KZT"), "price_type": service["price_type"], "price_note": price_note}, "error": None}

def get_available_slots(specialization: str, requested_date: str, service_id: str, doctor_id: str | None = None, db_path: str = DB_PATH, current_time: datetime | None = None) -> dict:
    if not all(isinstance(x, str) and x.strip() for x in (specialization, requested_date, service_id)):
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "Invalid string parameters"}}
    if doctor_id is not None and (not isinstance(doctor_id, str) or not doctor_id.strip()):
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "Invalid doctor_id"}}
    if specialization not in ALLOWED_SPECIALIZATIONS:
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": f"Unknown specialization '{specialization}'"}}
    try:
        req_date_obj = datetime.strptime(requested_date, "%Y-%m-%d").date()
    except ValueError:
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "requested_date must be YYYY-MM-DD"}}
    now_dt = _now(current_time)
    if req_date_obj < now_dt.date():
        return {"status": "error", "data": None, "error": {"code": "PAST_DATE_NOT_ALLOWED", "message": "Cannot search slots in the past"}}
    db = _load_db(db_path)
    if db is None:
        return {"status": "error", "data": None, "error": {"code": "DB_READ_ERROR", "message": "Failed to read database"}}
    service = next((s for s in db.get("services", []) if s.get("service_id") == service_id), None)
    if not service or service.get("specialization") != specialization:
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "Service not found or does not match specialization"}}
    duration = service["duration_minutes"]
    doctors = {d["doctor_id"]: d for d in db.get("doctors", []) if d.get("specialization") == specialization}
    if doctor_id:
        if doctor_id not in doctors:
            return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "Doctor not found or wrong specialization"}}
        target_doctor_ids = {doctor_id}
    else:
        target_doctor_ids = set(doctors.keys())
    weekday = req_date_obj.weekday()
    valid_doctors = {did for did in target_doctor_ids if weekday in doctors[did].get("working_days", [])}
    tz = ZoneInfo(TIMEZONE)
    found_slots = []
    for slot in db.get("slots", []):
        if slot.get("doctor_id") in valid_doctors and slot.get("date") == requested_date and slot.get("status") == "available":
            start_dt = datetime.strptime(f"{requested_date} {slot['start_time']}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
            if start_dt <= now_dt:
                continue
            end_dt = start_dt + timedelta(minutes=duration)
            doc_info = doctors[slot["doctor_id"]]
            found_slots.append({"slot_id": slot["slot_id"], "doctor_id": slot["doctor_id"], "doctor_name": doc_info["name"], "start_time": slot["start_time"], "end_time": end_dt.strftime("%H:%M"), "status": "available"})
    if not found_slots:
        return {"status": "not_found", "data": None, "error": {"code": "NO_SLOTS_AVAILABLE", "message": "No available slots found"}}
    found_slots.sort(key=lambda x: (x["start_time"], x["doctor_id"]))
    return {"status": "success", "data": {"requested_date": requested_date, "specialization": specialization, "duration_minutes": duration, "slots": found_slots}, "error": None}

def get_slot_by_id(slot_id: str, service_id: str | None = None, db_path: str = DB_PATH, current_time: datetime | None = None) -> dict:
    if not isinstance(slot_id, str) or not slot_id.strip():
        return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "slot_id must be a non-empty string"}}
    db = _load_db(db_path)
    if db is None:
        return {"status": "error", "data": None, "error": {"code": "DB_READ_ERROR", "message": "Failed to read database"}}
    slot = next((s for s in db.get("slots", []) if s.get("slot_id") == slot_id), None)
    if not slot:
        return {"status": "not_found", "data": None, "error": {"code": "SLOT_NOT_FOUND", "message": f"Slot '{slot_id}' not found"}}
    doctors = {d["doctor_id"]: d for d in db.get("doctors", [])}
    doc = doctors.get(slot["doctor_id"], {})
    spec = doc.get("specialization", "")
    if service_id:
        service = next((s for s in db.get("services", []) if s.get("service_id") == service_id), None)
        if not service or service.get("specialization") != spec:
            return {"status": "error", "data": None, "error": {"code": "INVALID_PARAMETER", "message": "Service not found or specialization mismatch"}}
    else:
        service = next((s for s in db.get("services", []) if s.get("specialization") == spec), None)
    duration = service["duration_minutes"] if service else 30
    start_dt = datetime.strptime(f"{slot['date']} {slot['start_time']}", "%Y-%m-%d %H:%M")
    end_dt = start_dt + timedelta(minutes=duration)
    now_dt = _now(current_time)
    expires_dt = now_dt + timedelta(minutes=SLOT_EXPIRATION_MINUTES)
    return {"status": "success", "data": {"slot_id": slot["slot_id"], "doctor_id": slot["doctor_id"], "doctor_name": doc.get("name", ""), "specialization": spec, "date": slot["date"], "start_time": slot["start_time"], "end_time": end_dt.strftime("%H:%M"), "is_available": slot.get("status") == "available", "checked_at": now_dt.isoformat(timespec="seconds"), "slot_expires_at": expires_dt.isoformat(timespec="seconds")}, "error": None}
