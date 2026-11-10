import json

from leadbot import texts
from leadbot.llm import DisabledLLM

from conftest import (
    ADMIN_CHAT,
    ADMIN_TOKEN,
    CLIENT_TOKEN,
    CUSTOMER_CHAT,
    OWNER_CHAT,
    FakeLLM,
    Harness,
    callback,
    message,
    run,
)


async def _with_owner(h: Harness, **client_fields):
    client_id = h.add_client(**client_fields)
    h.db.add_owner(client_id, OWNER_CHAT, "Владелец")
    return client_id, h.engine(client_id)


def _owner_notifications(h: Harness):
    return [c["params"] for c in h.tg.calls_of(CLIENT_TOKEN, "sendMessage") if int(c["params"]["chat_id"]) == OWNER_CHAT]


def test_start_shows_greeting_and_menu():
    async def scenario():
        h = Harness()
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "/start"))
        last = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)
        assert "Улыбка" in last["text"]
        buttons = [b["text"] for row in last["reply_markup"]["keyboard"] for b in row]
        assert texts.BTN_LEAD in buttons and texts.BTN_CONTACTS in buttons

        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_CONTACTS))
        assert "Ленина" in h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        await h.close()

    run(scenario())


def test_full_lead_form():
    async def scenario():
        h = Harness()
        client_id, engine = await _with_owner(h, privacy_url="https://example.ru/privacy")
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_LEAD))
        first = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert "персональных данных" in first and "https://example.ru/privacy" in first
        assert texts.FORM_ASK_NAME in first

        await engine.handle(message(CUSTOMER_CHAT, "Анна"))
        phone_q = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)
        assert phone_q["text"] == texts.FORM_ASK_PHONE
        assert phone_q["reply_markup"]["keyboard"][0][0]["request_contact"] is True

        await engine.handle(message(CUSTOMER_CHAT, "не скажу"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.FORM_BAD_PHONE

        await engine.handle(message(CUSTOMER_CHAT, "8 900 123 45 67"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.FORM_ASK_REQUEST
        await engine.handle(message(CUSTOMER_CHAT, "Хочу на чистку зубов"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.FORM_ASK_TIME
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_ASAP))

        done = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert "Спасибо, Анна" in done and "+7 (900) 123-45-67" in done

        leads = h.db.list_leads(client_id)
        assert len(leads) == 1
        lead = leads[0]
        assert (lead["name"], lead["phone"], lead["request"], lead["preferred_time"], lead["source"]) == (
            "Анна", "+79001234567", "Хочу на чистку зубов", "как можно скорее", "form",
        )
        assert lead["delivered"] == 1

        note = _owner_notifications(h)[-1]
        assert note["parse_mode"] == "HTML"
        assert "Новая заявка" in note["text"] and "+7 (900) 123-45-67" in note["text"] and "@ivan" in note["text"]
        assert note["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == f"lead:{lead['id']}:in_work"
        await h.close()

    run(scenario())


def test_form_with_shared_contact_and_cancel():
    async def scenario():
        h = Harness()
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_LEAD))
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_CANCEL))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.FORM_CANCELLED
        assert h.db.get_session(client_id, CUSTOMER_CHAT)[0] == "idle"

        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_LEAD))
        await engine.handle(message(CUSTOMER_CHAT, "Пётр"))
        await engine.handle(message(CUSTOMER_CHAT, contact={"phone_number": "79161112233", "first_name": "Пётр"}))
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_SKIP))
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_SKIP))
        lead = h.db.list_leads(client_id)[0]
        assert lead["phone"] == "+79161112233" and lead["request"] is None and lead["preferred_time"] is None
        await h.close()

    run(scenario())


def test_phone_in_free_text_creates_lead_then_asks_name():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Хочу отбеливание"))
        await engine.handle(message(CUSTOMER_CHAT, "перезвоните мне 89001234567"))
        reply = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert "+7 (900) 123-45-67" in reply and "как к вам обращаться" in reply

        lead = h.db.list_leads(client_id)[0]
        assert lead["source"] == "phone" and "отбеливание" in lead["request"].lower()
        assert len(_owner_notifications(h)) == 1

        await engine.handle(message(CUSTOMER_CHAT, "Мария"))
        assert h.db.get_lead(lead["id"])["name"] == "Мария"
        notes = _owner_notifications(h)
        assert len(notes) == 2 and "Уточнение к заявке" in notes[-1]["text"]
        assert "Мария" in h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]

        # форма сразу после — дополняет ту же заявку, а не создаёт дубль
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_LEAD))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"].endswith(texts.FORM_ASK_REQUEST)
        await engine.handle(message(CUSTOMER_CHAT, "Отбеливание в субботу"))
        await engine.handle(message(CUSTOMER_CHAT, "в субботу утром"))
        leads = h.db.list_leads(client_id)
        assert len(leads) == 1
        assert leads[0]["request"] == "Отбеливание в субботу" and leads[0]["preferred_time"] == "в субботу утром"
        await h.close()

    run(scenario())


def test_ai_answer_uses_knowledge_and_history():
    async def scenario():
        llm = FakeLLM(["**Чистка** стоит 4500 ₽.", "Работаем с 9 до 21."])
        h = Harness(llm=llm)
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Сколько стоит чистка?"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == "Чистка стоит 4500 ₽."
        await engine.handle(message(CUSTOMER_CHAT, "А во сколько открываетесь?"))

        assert "Профессиональная чистка зубов — 4500 ₽" in llm.calls[0]["system"]
        assert "Улыбка" in llm.calls[0]["system"]
        history = llm.calls[1]["messages"]
        assert [m["role"] for m in history] == ["user", "assistant", "user"]
        assert history[-1]["text"] == "А во сколько открываетесь?"
        assert h.tg.calls_of(CLIENT_TOKEN, "sendChatAction")
        assert h.db.list_leads(client_id) == []
        await h.close()

    run(scenario())


def test_ai_marker_updates_lead_and_is_hidden():
    async def scenario():
        marker = '[ЗАЯВКА] {"name": "Олег", "phone": "+79001234567", "request": "чистка", "time": "завтра в 18:00"}'
        llm = FakeLLM([f"Отлично, Олег! Передал администратору, вас запишут на завтра в 18:00.\n{marker}"])
        h = Harness(llm=llm)
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "+7 900 123 45 67"))
        await engine.handle(message(CUSTOMER_CHAT, "Олег"))
        await engine.handle(message(CUSTOMER_CHAT, "Запишите меня на чистку завтра в 18:00"))

        reply = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert "[ЗАЯВКА]" not in reply and "Олег" in reply
        leads = h.db.list_leads(client_id)
        assert len(leads) == 1
        assert leads[0]["preferred_time"] == "завтра в 18:00" and leads[0]["request"] == "чистка"
        await h.close()

    run(scenario())


def test_ai_marker_with_invented_phone_is_ignored():
    async def scenario():
        marker = '[ЗАЯВКА] {"name": "Олег", "phone": "+79990000000", "request": "чистка", "time": ""}'
        h = Harness(llm=FakeLLM([f"Записал!\n{marker}"]))
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Запишите меня на чистку"))
        assert h.db.list_leads(client_id) == []
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == "Записал!"
        await h.close()

    run(scenario())


def test_fallback_without_ai_and_on_error_and_limit():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Сколько стоит отбеливание зубов?"))
        reply = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert "Отбеливание зубов — 15000 ₽" in reply
        await engine.handle(message(CUSTOMER_CHAT, "Вы делаете имплантацию?"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.AI_UNAVAILABLE
        await h.close()

        broken = FakeLLM(error=True)
        h = Harness(llm=broken)
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Сколько стоит чистка?"))
        assert "4500" in h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        await h.close()

        llm = FakeLLM()
        h = Harness(llm=llm)  # AI_PER_USER_PER_DAY=5
        client_id, engine = await _with_owner(h)
        for i in range(7):
            await engine.handle(message(CUSTOMER_CHAT, f"Вопрос про кариес {i}"))
        assert len(llm.calls) == 5
        assert "кариеса" in h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        await h.close()

    run(scenario())


def test_monthly_limit_alerts_admin_once():
    async def scenario():
        llm = FakeLLM()
        h = Harness(llm=llm)
        client_id, engine = await _with_owner(h, ai_monthly_limit=2)
        for i in range(4):
            await engine.handle(message(CUSTOMER_CHAT + i, "Сколько стоит чистка?"))
        assert len(llm.calls) == 2
        alerts = [t for t in h.tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT) if "лимит" in t]
        assert len(alerts) == 1
        await h.close()

    run(scenario())


def test_owner_login_lockout_and_success():
    async def scenario():
        h = Harness()
        client_id = h.add_client(owner_code="654321")
        engine = h.engine(client_id)
        for _ in range(5):
            await engine.handle(message(OWNER_CHAT, "/owner 000000"))
        await engine.handle(message(OWNER_CHAT, "/owner 654321"))
        assert h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT)["text"] == texts.OWNER_CODE_LOCKED
        assert not h.db.is_owner(client_id, OWNER_CHAT)

        await engine.handle(message(OWNER_CHAT + 1, "/owner 654321"))
        assert h.db.is_owner(client_id, OWNER_CHAT + 1)
        assert "Вы подключены как владелец" in h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT + 1)["text"]
        scoped = [c for c in h.tg.calls_of(CLIENT_TOKEN, "setMyCommands") if c["params"]["scope"].get("chat_id") == OWNER_CHAT + 1]
        assert scoped
        assert any("подключился владелец" in t for t in h.tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT))
        await h.close()

    run(scenario())


def test_owner_commands_status_buttons_and_reply():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Позвоните мне +79001234567", username=None))
        lead = h.db.list_leads(client_id)[0]
        note_id = None
        for c in h.tg.calls_of(CLIENT_TOKEN, "sendMessage"):
            if int(c["params"]["chat_id"]) == OWNER_CHAT:
                note_id = c
        notification_message_id = h.db._scalar("SELECT message_id FROM lead_notifications WHERE lead_id = ?", (lead["id"],))
        assert notification_message_id

        await engine.handle(message(OWNER_CHAT, "/leads"))
        assert f"#{lead['id']}" in h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT)["text"]

        await engine.handle(message(OWNER_CHAT, "/stats"))
        assert "Заявок сегодня: 1" in h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT)["text"]

        await engine.handle(message(OWNER_CHAT, "/export"))
        doc = h.tg.calls_of(CLIENT_TOKEN, "sendDocument")[-1]["params"]
        assert "﻿".encode() in doc["_multipart"] and "+7 (900) 123-45-67".encode() in doc["_multipart"]

        # кнопка статуса от постороннего — отказ, от владельца — меняет статус
        await engine.handle(callback(CUSTOMER_CHAT, f"lead:{lead['id']}:done"))
        assert h.db.get_lead(lead["id"])["status"] == "new"
        assert h.tg.calls_of(CLIENT_TOKEN, "answerCallbackQuery")[-1]["params"]["text"] == "Нет доступа"
        await engine.handle(callback(OWNER_CHAT, f"lead:{lead['id']}:in_work", message_id=notification_message_id))
        assert h.db.get_lead(lead["id"])["status"] == "in_work"
        assert h.tg.calls_of(CLIENT_TOKEN, "editMessageReplyMarkup")

        # ответ владельца на уведомление пересылается клиенту
        reply = message(OWNER_CHAT, "Здравствуйте! Можем принять завтра в 10:00", reply_to_message={"message_id": notification_message_id})
        await engine.handle(reply)
        to_customer = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"]
        assert to_customer.startswith("💬 Сообщение от менеджера") and "10:00" in to_customer
        assert h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT)["text"] == texts.OWNER_REPLY_SENT

        h.tg.blocked_chats.add(CUSTOMER_CHAT)
        await engine.handle(message(OWNER_CHAT, "Вы тут?", reply_to_message={"message_id": notification_message_id}))
        assert h.tg.last_to(CLIENT_TOKEN, OWNER_CHAT)["text"] == texts.OWNER_REPLY_FAILED

        await engine.handle(message(OWNER_CHAT, "/owner_off"))
        assert not h.db.is_owner(client_id, OWNER_CHAT)
        await h.close()

    run(scenario())


def test_lead_without_owner_alerts_admin_and_webhook_is_sent():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id = h.add_client(webhook_url="https://script.google.com/macros/s/abc/exec")
        engine = h.engine(client_id)
        await engine.handle(message(CUSTOMER_CHAT, "89001234567"))
        await h.sup.delivery.wait_background()
        alerts = h.tg.texts_to(ADMIN_TOKEN, ADMIN_CHAT)
        assert any("не доставлена" in t and "123456" in t for t in alerts)
        lead = h.db.list_leads(client_id)[0]
        assert lead["delivered"] == 0
        assert h.tg.webhooks and h.tg.webhooks[0]["url"].startswith("https://script.google.com")
        body = h.tg.webhooks[0]["body"]
        assert body["event"] == "lead.created" and body["lead"]["phone"] == "+79001234567"
        assert body["client"]["name"] == "Стоматология «Улыбка»"
        await h.close()

    run(scenario())


def test_ignores_paused_groups_and_handles_media():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Привет", chat_type="group"))
        assert not h.tg.calls_of(CLIENT_TOKEN, "sendMessage")

        await engine.handle(message(CUSTOMER_CHAT, None, photo=[{"file_id": "x"}]))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.ONLY_TEXT

        h.db.update_client(client_id, status="paused")
        h.tg.clear()
        await engine.handle(message(CUSTOMER_CHAT, "/start"))
        assert not h.tg.calls_of(CLIENT_TOKEN, "sendMessage")
        await h.close()

    run(scenario())


def test_long_messages_are_split():
    async def scenario():
        long_answer = "Очень длинный ответ. " * 400
        h = Harness(llm=FakeLLM([long_answer]))
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Расскажите всё про чистку"))
        sent = h.tg.texts_to(CLIENT_TOKEN, CUSTOMER_CHAT)
        assert len(sent) >= 2 and all(len(t) <= 4096 for t in sent)
        await h.close()

    run(scenario())


def test_prompt_contains_safety_rules():
    async def scenario():
        llm = FakeLLM(["ok"])
        h = Harness(llm=llm)
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, "Что у меня болит?"))
        system = llm.calls[0]["system"]
        assert "Никогда не выдумывай цены" in system
        assert "Не ставь диагнозы" in system
        assert '"phone"' in system  # пример служебной строки корректно отформатирован
        json.loads(system.split("[ЗАЯВКА] ")[1].split("\n")[0])
        await h.close()

    run(scenario())


def test_explicit_consent_before_form_and_phone():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h, explicit_consent=1, privacy_url="https://example.ru/soglasie")

        # номер в сообщении без согласия не сохраняется, пока клиент не нажмёт «Согласен»
        await engine.handle(message(CUSTOMER_CHAT, "Перезвоните 89001234567"))
        ask = h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)
        assert "согласие" in ask["text"] and "https://example.ru/soglasie" in ask["text"]
        assert ask["reply_markup"]["keyboard"][0][0]["text"] == texts.BTN_AGREE
        assert h.db.list_leads(client_id) == []

        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_AGREE))
        leads = h.db.list_leads(client_id)
        assert len(leads) == 1 and leads[0]["phone"] == "+79001234567"
        assert h.db.get_session(client_id, CUSTOMER_CHAT)[1].get("consent_at")

        # второй клиент отказывается — ничего не сохраняется
        other = CUSTOMER_CHAT + 1
        await engine.handle(message(other, texts.BTN_LEAD))
        assert "согласие" in h.tg.last_to(CLIENT_TOKEN, other)["text"]
        await engine.handle(message(other, texts.BTN_CANCEL))
        assert h.tg.last_to(CLIENT_TOKEN, other)["text"] == texts.CONSENT_DECLINED
        assert "pending" not in h.db.get_session(client_id, other)[1]

        # третий соглашается и проходит форму; в форме уже нет повторного уведомления
        third = CUSTOMER_CHAT + 2
        await engine.handle(message(third, texts.BTN_LEAD))
        await engine.handle(message(third, texts.BTN_AGREE))
        assert h.tg.last_to(CLIENT_TOKEN, third)["text"] == texts.FORM_ASK_NAME
        await h.close()

    run(scenario())


def test_command_inside_form_repeats_question():
    async def scenario():
        h = Harness(llm=DisabledLLM())
        client_id, engine = await _with_owner(h)
        await engine.handle(message(CUSTOMER_CHAT, texts.BTN_LEAD))
        await engine.handle(message(CUSTOMER_CHAT, "/menu"))
        assert h.tg.last_to(CLIENT_TOKEN, CUSTOMER_CHAT)["text"] == texts.FORM_ASK_NAME
        assert h.db.get_session(client_id, CUSTOMER_CHAT)[1]["form"].get("name") is None
        await h.close()

    run(scenario())
