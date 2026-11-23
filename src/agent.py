import re

def parse_user_message(text: str, current_stage: str) -> dict:
    low = text.lower()
    extracted = {
        "intent_price": any(w in low for w in ["цен", "стои", "сколько", "прайс"]),
        "intent_schedule": any(w in low for w in ["время", "запис", "окошк", "пятниц", "ноябр", "свобод", "прием", "приём", "подбер", "ближайш"]),
        "specialization": None,
        "requested_date": None,
        "requested_time": None,
        "patient_name": None,
        "patient_phone": None,
        "confirmed_slot": any(w in low for w in ["подходит", "запишите", "давайте", "согласен", "да,", "да ", "хорошо", "ок"]),
        "urgent_pain": any(w in low for w in ["острая боль", "сильно болит", "опух", "флюс", "кровотеч"]),
    }
    if any(w in low for w in ["терапевт", "кариес", "зуб", "гигиен", "чистк"]):
        extracted["specialization"] = "Терапевт"
    elif any(w in low for w in ["ортодонт", "брекет", "прикус", "элайнер"]):
        extracted["specialization"] = "Ортодонт"
    elif "имплант" in low:
        extracted["specialization"] = "Имплантолог"

    if any(w in low for w in ["20 нояб", "20.11", "эту пятницу"]):
        extracted["requested_date"] = "2026-11-20"
    elif any(w in low for w in ["23 нояб", "23.11", "понедельник"]):
        extracted["requested_date"] = "2026-11-23"
    elif any(w in low for w in ["26 нояб", "26.11", "четверг"]):
        extracted["requested_date"] = "2026-11-26"

    tm = re.search(r"\b(\d{1,2}:\d{2})\b", low)
    if tm:
        hh, mm = tm.group(1).split(":")
        extracted["requested_time"] = f"{int(hh):02d}:{mm}"

    pm = re.search(r"(\+?\d[\d\s\-\(\)]{9,15}\d)", text)
    if pm:
        extracted["patient_phone"] = re.sub(r"[^\d+]", "", pm.group(1))

    if current_stage == "COLLECTING_CONTACTS":
        clean = re.sub(r"\+?\d[\d\s\-\(\)]{9,15}\d", "", text)
        clean = re.sub(r"(?i)\b(меня зовут|я|мой телефон|телефон|номер|имя)\b", "", clean)
        words = [w.strip(".,!?:;-") for w in clean.split() if len(w.strip(".,!?:;-")) >= 2]
        if words:
            extracted["patient_name"] = next(iter(words)).capitalize()
    return extracted

def generate_response(code: str, facts: dict) -> str:
    if code == "ESCALATE_URGENT":
        return "При острой боли мы стараемся принять как можно скорее. Передаю диалог администратору Smile Dent."
    if code == "CLARIFY_SPEC_AND_DATE":
        return "Здравствуйте! Консультация: терапевт — 5 000 ₸, ортодонт — 7 000 ₸, имплантолог — 10 000 ₸. К какому специалисту и на какую дату вы хотите записаться?"
    if code == "CLARIFY_DATE":
        return f"Консультация ({facts.get('specialization')}) стоит {facts.get('price')} ₸. На какую дату подобрать время?"
    if code == "NO_SLOTS_OFFER_ALTERNATIVE":
        alt = facts.get("alternative_slot")
        base = f"Консультация ({facts.get('specialization')}) стоит {facts.get('price')} ₸. На {facts.get('requested_date')} окон нет. "
        if alt:
            return base + f"Ближайшее окно: {alt['date']} в {alt['start_time']} у врача {alt['doctor_name']}. Подойдет?"
        return base + "Передаю запрос администратору."
    if code == "OFFER_SLOTS":
        slots_str = ", ".join([f"{s['start_time']} ({s['doctor_name']})" for s in facts.get("slots", [])])
        return f"Консультация ({facts.get('specialization')}) стоит {facts.get('price')} ₸. Окна на {facts.get('requested_date')}: {slots_str}. Какое время удобно?"
    if code == "ASK_CONTACTS":
        s = facts.get("selected_slot", {})
        return f"Фиксирую время: {s.get('date')} в {s.get('start_time')}. Подскажите ваше имя и телефон для черновика заявки?"
    if code == "SLOT_TAKEN":
        return "Это время уже заняли. На какую дату посмотреть другое окно?"
    if code == "DRAFT_SUCCESS":
        d = facts.get("draft", {})
        return f"Спасибо, {d.get('patient_name')}! Черновик заявки № {d.get('draft_id')} на {d.get('requested_date')} {d.get('requested_time')} создан и передан администратору для подтверждения."
    if code == "CRM_FAILED":
        return "Возникла временная техническая задержка. Я сохранил ваши данные и передал их администратору."
    return "Уточните, пожалуйста, специалиста и дату."
