import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from src.config import TIMEZONE, DB_PATH
from src.tools import get_price, get_available_slots, get_slot_by_id
from src.crm_adapter import create_draft_booking, DRAFTS_PATH, ERRORS_PATH
from src.agent import parse_user_message, generate_response

SPEC_TO_SERVICE = {"Терапевт": "SRV-01", "Ортодонт": "SRV-02", "Имплантолог": "SRV-03"}

class SmileDentOrchestrator:
    def __init__(self, db_path=DB_PATH, drafts_path=DRAFTS_PATH, errors_path=ERRORS_PATH, current_time=None, simulate_crm_error=None):
        self.db_path = db_path
        self.drafts_path = drafts_path
        self.errors_path = errors_path
        self.current_time = current_time
        self.simulate_crm_error = simulate_crm_error
        self.chat_history = []
        self.state = {
            "patient_name": None, "patient_phone": None, "specialization": None,
            "service_id": None, "doctor_id": None, "slot_id": None,
            "slot_expires_at": None, "slot_checked_at": None,
            "requested_date": None, "requested_time": None, "dialog_stage": "COLLECTING_PARAMS",
        }
        self._offered_slots = []

    def _now(self):
        tz = ZoneInfo(TIMEZONE)
        if self.current_time is None:
            return datetime.now(tz)
        return self.current_time.replace(tzinfo=tz) if self.current_time.tzinfo is None else self.current_time.astimezone(tz)

    def handle_message(self, user_text: str) -> str:
        self.chat_history.append({"role": "user", "content": user_text})
        parsed = parse_user_message(user_text, self.state["dialog_stage"])

        if parsed["urgent_pain"]:
            self.state["dialog_stage"] = "WAITING_ADMIN"
            reply = generate_response("ESCALATE_URGENT", {})
            self.chat_history.append({"role": "assistant", "content": reply})
            return reply

        if parsed["specialization"]:
            self.state["specialization"] = parsed["specialization"]
            self.state["service_id"] = SPEC_TO_SERVICE.get(parsed["specialization"])
        if parsed["requested_date"]:
            self.state["requested_date"] = parsed["requested_date"]
        if parsed["requested_time"]:
            self.state["requested_time"] = parsed["requested_time"]
        if parsed["patient_name"]:
            self.state["patient_name"] = parsed["patient_name"]
        if parsed["patient_phone"]:
            self.state["patient_phone"] = parsed["patient_phone"]

        stage = self.state["dialog_stage"]

        if stage == "COLLECTING_CONTACTS":
            if self.state["patient_name"] and self.state["patient_phone"]:
                reply = self._finalize_draft()
            else:
                slot_info = next(iter(self._offered_slots)) if self._offered_slots else {"date": self.state["requested_date"], "start_time": self.state["requested_time"]}
                reply = generate_response("ASK_CONTACTS", {"selected_slot": slot_info})
            self.chat_history.append({"role": "assistant", "content": reply})
            return reply

        if stage == "SLOT_SELECTION" and self._offered_slots:
            chosen = None
            if self.state["requested_time"]:
                chosen = next((s for s in self._offered_slots if s["start_time"] == self.state["requested_time"]), None)
            elif len(self._offered_slots) == 1 and parsed["confirmed_slot"]:
                chosen = next(iter(self._offered_slots))

            if chosen:
                sc = get_slot_by_id(chosen["slot_id"], service_id=self.state["service_id"], db_path=self.db_path, current_time=self._now())
                if sc["status"] == "success" and sc["data"]["is_available"]:
                    d = sc["data"]
                    self.state.update({
                        "slot_id": d["slot_id"], "doctor_id": d["doctor_id"],
                        "requested_date": d["date"], "requested_time": d["start_time"],
                        "slot_checked_at": d["checked_at"], "slot_expires_at": d["slot_expires_at"],
                        "dialog_stage": "COLLECTING_CONTACTS"
                    })
                    reply = generate_response("ASK_CONTACTS", {"selected_slot": d})
                else:
                    self.state["dialog_stage"] = "CHECKING_AVAILABILITY"
                    reply = generate_response("SLOT_TAKEN", {})
                self.chat_history.append({"role": "assistant", "content": reply})
                return reply

        if not self.state["specialization"]:
            self.state["dialog_stage"] = "COLLECTING_PARAMS"
            reply = generate_response("CLARIFY_SPEC_AND_DATE", {})
            self.chat_history.append({"role": "assistant", "content": reply})
            return reply

        self.state["dialog_stage"] = "CHECKING_PRICE"
        p_res = get_price(self.state["service_id"], db_path=self.db_path)
        p_data = p_res["data"] if p_res["status"] == "success" else {}

        if not self.state["requested_date"]:
            self.state["dialog_stage"] = "COLLECTING_PARAMS"
            reply = generate_response("CLARIFY_DATE", {"specialization": self.state["specialization"], "price": p_data.get("price")})
            self.chat_history.append({"role": "assistant", "content": reply})
            return reply

        self.state["dialog_stage"] = "CHECKING_AVAILABILITY"
        s_res = get_available_slots(self.state["specialization"], self.state["requested_date"], self.state["service_id"], db_path=self.db_path, current_time=self._now())

        if s_res["status"] == "success":
            slots = s_res["data"]["slots"]
            self._offered_slots = slots
            self.state["dialog_stage"] = "SLOT_SELECTION"
            reply = generate_response("OFFER_SLOTS", {"specialization": self.state["specialization"], "price": p_data.get("price"), "requested_date": self.state["requested_date"], "slots": slots})
        else:
            alt = self._find_nearest_alternative()
            if alt:
                self._offered_slots = [alt]
                self.state["dialog_stage"] = "SLOT_SELECTION"
            else:
                self.state["dialog_stage"] = "WAITING_ADMIN"
            reply = generate_response("NO_SLOTS_OFFER_ALTERNATIVE", {"specialization": self.state["specialization"], "price": p_data.get("price"), "requested_date": self.state["requested_date"], "alternative_slot": alt})

        self.chat_history.append({"role": "assistant", "content": reply})
        return reply

    def _find_nearest_alternative(self):
        for d in ["2026-11-20", "2026-11-23", "2026-11-26"]:
            if d == self.state["requested_date"]:
                continue
            res = get_available_slots(self.state["specialization"], d, self.state["service_id"], db_path=self.db_path, current_time=self._now())
            if res["status"] == "success" and res["data"]["slots"]:
                return {**next(iter(res["data"]["slots"])), "date": d}
        return None

    def _finalize_draft(self) -> str:
        sc = get_slot_by_id(self.state["slot_id"], service_id=self.state["service_id"], db_path=self.db_path, current_time=self._now())
        if sc["status"] != "success" or not sc["data"]["is_available"]:
            self.state["slot_id"] = None
            self.state["dialog_stage"] = "CHECKING_AVAILABILITY"
            return generate_response("SLOT_TAKEN", {})
        if self.state.get("slot_expires_at") and self._now() > datetime.fromisoformat(self.state["slot_expires_at"]):
            self.state["slot_id"] = None
            self.state["dialog_stage"] = "CHECKING_AVAILABILITY"
            return generate_response("SLOT_TAKEN", {})

        payload = {
            "draft_id": f"DRF-{uuid.uuid4().hex[:8].upper()}",
            "patient_name": self.state["patient_name"], "patient_phone": self.state["patient_phone"],
            "service_id": self.state["service_id"], "doctor_id": self.state["doctor_id"],
            "slot_id": self.state["slot_id"], "requested_date": self.state["requested_date"],
            "requested_time": self.state["requested_time"],
        }
        crm_res = create_draft_booking(payload, simulate_error=self.simulate_crm_error, drafts_path=self.drafts_path, errors_path=self.errors_path, db_path=self.db_path, retry_delay_sec=0.01)
        if crm_res["status"] in ("created", "already_exists"):
            self.state["dialog_stage"] = "WAITING_ADMIN"
            return generate_response("DRAFT_SUCCESS", {"draft": crm_res["data"]})
        self.state["dialog_stage"] = "CRM_ERROR"
        return generate_response("CRM_FAILED", {})
