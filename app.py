import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from src.config import TIMEZONE
from src.orchestrator import SmileDentOrchestrator
from src.crm_adapter import DRAFTS_PATH, ERRORS_PATH

st.set_page_config(page_title="Smile Dent AI", page_icon="🦷", layout="wide")
DEMO_TIME = datetime(2026, 11, 18, 12, 0, 0, tzinfo=ZoneInfo(TIMEZONE))

if "bot" not in st.session_state:
    st.session_state.bot = SmileDentOrchestrator(current_time=DEMO_TIME)

st.title("🦷 Smile Dent — AI-секретарь (MVP)")

with st.sidebar:
    sim_err = st.toggle("Имитировать тайм-аут CRM", value=False)
    st.session_state.bot.simulate_crm_error = "TIMEOUT_ALWAYS" if sim_err else None
    if st.button("Сбросить диалог"):
        st.session_state.bot = SmileDentOrchestrator(current_time=DEMO_TIME, simulate_crm_error="TIMEOUT_ALWAYS" if sim_err else None)
        st.rerun()
    st.markdown("**Примеры:**\n- *Сколько стоит консультация в пятницу?*\n- *Консультация имплантолога 20 ноября*\n- *Да, 11:00 подходит, запишите*\n- *Аскар, +77010000000*")

c1, c2 = st.columns([1.2, 1])

with c1:
    st.subheader("💬 Чат пациента")
    for m in st.session_state.bot.chat_history:
        with st.chat_message(m["role"]):
            st.write(m["content"])
    if txt := st.chat_input("Напишите сообщение..."):
        st.session_state.bot.handle_message(txt)
        st.rerun()

with c2:
    st.subheader("🖥️ Экран администратора")
    st.info(f"Стадия: `{st.session_state.bot.state.get('dialog_stage')}`")
    st.json(st.session_state.bot.state)
    if os.path.exists(DRAFTS_PATH):
        drafts = json.load(open(DRAFTS_PATH, encoding="utf-8"))
        for i, d in enumerate(reversed(drafts)):
            with st.container(border=True):
                st.write(f"**{d['draft_id']}** | {d['status']} | {d['patient_name']} ({d['patient_phone']}) — {d['requested_date']} {d['requested_time']}")
                if d["status"] == "DRAFT_PENDING_ADMIN" and st.button("Подтвердить запись", key=f"b_{i}"):
                    d["status"] = "CONFIRMED_BY_ADMIN"
                    json.dump(drafts, open(DRAFTS_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                    st.rerun()
    if os.path.exists(ERRORS_PATH):
        errs = json.load(open(ERRORS_PATH, encoding="utf-8"))
        if errs:
            st.error("Журнал сбоев CRM:")
            st.json(errs)
