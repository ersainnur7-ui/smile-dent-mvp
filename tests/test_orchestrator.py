import json
from src.orchestrator import SmileDentOrchestrator

def test_3_1_full_booking_flow_with_alternative(tmp_path, mock_now):
    drafts_file = str(tmp_path / "drafts.json")
    errors_file = str(tmp_path / "errors.json")

    bot = SmileDentOrchestrator(
        drafts_path=drafts_file,
        errors_path=errors_file,
        current_time=mock_now,
    )

    r1 = bot.handle_message("Здравствуйте! Сколько стоит консультация и есть ли время в пятницу?")
    assert "5 000" in r1 and "10 000" in r1
    assert bot.state["dialog_stage"] == "COLLECTING_PARAMS"

    r2 = bot.handle_message("Мне нужна консультация имплантолога 20 ноября")
    assert "10000" in r2
    assert "2026-11-23" in r2
    assert "Жумабаев" in r2
    assert bot.state["dialog_stage"] == "SLOT_SELECTION"

    r3 = bot.handle_message("Да, 11:00 мне подходит, запишите меня")
    assert bot.state["dialog_stage"] == "COLLECTING_CONTACTS"
    assert bot.state["slot_id"] == "SLOT-DOC06-20261123-1100"

    r4 = bot.handle_message("Меня зовут Аскар, телефон +77010000000")
    assert bot.state["dialog_stage"] == "WAITING_ADMIN"
    assert "черновик заявки" in r4.lower()

    saved_drafts = json.loads((tmp_path / "drafts.json").read_text(encoding="utf-8"))
    assert len(saved_drafts) == 1
    first_draft = next(iter(saved_drafts))
    assert first_draft["status"] == "DRAFT_PENDING_ADMIN"
    assert first_draft["patient_name"] == "Аскар"

def test_3_2_urgent_pain_escalation(tmp_path, mock_now):
    bot = SmileDentOrchestrator(
        drafts_path=str(tmp_path / "drafts.json"),
        errors_path=str(tmp_path / "errors.json"),
        current_time=mock_now,
    )
    reply = bot.handle_message("Помогите, у меня острая боль и опухла щека!")
    assert bot.state["dialog_stage"] == "WAITING_ADMIN"
    assert "администратору" in reply.lower()

def test_3_3_crm_timeout_handling(tmp_path, mock_now):
    bot = SmileDentOrchestrator(
        drafts_path=str(tmp_path / "drafts.json"),
        errors_path=str(tmp_path / "errors.json"),
        current_time=mock_now,
        simulate_crm_error="TIMEOUT_ALWAYS",
    )
    bot.handle_message("Консультация терапевта 20 ноября")
    bot.handle_message("Запишите на 10:00")
    reply = bot.handle_message("Алия +77021112233")

    assert bot.state["dialog_stage"] == "CRM_ERROR"
    assert "техническая задержка" in reply.lower()
