from datetime import date, timedelta

from leadbot.utils import add_months, local_today

from conftest import (
    ADMIN_CHAT,
    ADMIN_TOKEN,
    CLIENT_TOKEN,
    CLIENT_TOKEN_2,
    FakeLLM,
    Harness,
    message,
    run,
)


async def say(h: Harness, text: str | None = None, chat: int = ADMIN_CHAT, **extra) -> str:
    await h.sup.admin.handle(message(chat, text, **extra))
    return h.tg.last_to(ADMIN_TOKEN, chat)["text"]


def test_login_required():
    async def scenario():
        h = Harness()
        stranger = 777
        assert "служебный бот" in await say(h, "/clients", chat=stranger)
        assert await say(h, "/login wrong", chat=stranger) == "Неверный пароль."
        reply = await say(h, "/login secret-pass", chat=stranger)
        assert "Вы вошли как администратор" in reply
        assert h.db.is_admin(stranger)
        assert "Клиентов пока нет" in await say(h, "/clients", chat=stranger)

        brute = 778
        for _ in range(5):
            await say(h, "/login nope", chat=brute)
        assert "Слишком много попыток" in await say(h, "/login secret-pass", chat=brute)
        assert not h.db.is_admin(brute)
        await h.close()

    run(scenario())


def test_new_client_wizard():
    async def scenario():
        h = Harness()
        assert "Шаг 1 из 5" in await say(h, "/new")
        assert "Шаг 2 из 5" in await say(h, "Стоматология «Улыбка»")
        assert "не похоже на токен" in await say(h, "абракадабра")
        assert "Токен не подошёл" in await say(h, "999999:XXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXXX")
        reply = await say(h, CLIENT_TOKEN)
        assert "@ulybka_bot найден" in reply and "Шаг 3 из 5" in reply
        assert "всего" in await say(h, "Чистка зубов — 4500 ₽.")
        await say(h, "Работаем с 9 до 21.")
        assert "Шаг 4 из 5" in await say(h, "/done")
        assert "Шаг 5 из 5" in await say(h, "ул. Ленина, 10")
        assert "число" in await say(h, "много")
        final = await say(h, "2 500 ₽")

        clients = h.db.list_clients()
        assert len(clients) == 1
        c = clients[0]
        assert c["name"] == "Стоматология «Улыбка»" and c["monthly_fee"] == 2500
        assert c["knowledge"] == "Чистка зубов — 4500 ₽.\n\nРаботаем с 9 до 21."
        assert c["contacts"] == "ул. Ленина, 10"
        assert c["paid_until"] == (local_today("Europe/Moscow") + timedelta(days=7)).isoformat()
        assert f"/owner {c['owner_code']}" in final and "@ulybka_bot" in final
        assert h.sup.is_running(c["id"])

        # тот же токен второй раз подключить нельзя
        await say(h, "/new")
        await say(h, "Другая компания")
        assert "уже подключён" in await say(h, CLIENT_TOKEN)
        await say(h, "/cancel")
        await h.sup.shutdown()

    run(scenario())


def test_edit_commands():
    async def scenario():
        h = Harness(llm=FakeLLM(["Чистка — 4500 ₽."]))
        cid = h.add_client()
        h.tg.files[f"documents/f1.txt"] = "Новый прайс: пломба 3000 руб.".encode("cp1251")

        await say(h, f"/kb {cid}")
        await say(h, None, document={"file_id": "f1", "file_name": "price.txt"})
        assert "сохранена" in await say(h, "/done")
        assert h.db.get_client(cid)["knowledge"] == "Новый прайс: пломба 3000 руб."

        await say(h, f"/contacts {cid}")
        await say(h, "Новый адрес")
        assert h.db.get_client(cid)["contacts"] == "Новый адрес"
        await say(h, f"/contacts {cid}")
        await say(h, "-")
        assert h.db.get_client(cid)["contacts"] is None

        await say(h, f"/greeting {cid}")
        await say(h, "Добро пожаловать!")
        assert h.db.get_client(cid)["greeting"] == "Добро пожаловать!"

        await say(h, f"/ai {cid} off")
        assert h.db.get_client(cid)["ai_enabled"] == 0
        await say(h, f"/ai {cid} on")
        await say(h, f"/consent {cid} on")
        assert h.db.get_client(cid)["explicit_consent"] == 1
        await say(h, f"/limit {cid} 100")
        assert h.db.get_client(cid)["ai_monthly_limit"] == 100
        assert "https://" in await say(h, f"/webhook {cid} http://insecure")
        await say(h, f"/webhook {cid} https://example.ru/hook")
        assert h.db.get_client(cid)["webhook_url"] == "https://example.ru/hook"
        await say(h, f"/privacy {cid} https://example.ru/privacy")
        assert h.db.get_client(cid)["privacy_url"] == "https://example.ru/privacy"
        await say(h, f"/fee {cid} 3000")
        assert h.db.get_client(cid)["monthly_fee"] == 3000

        old_code = h.db.get_client(cid)["owner_code"]
        assert old_code in await say(h, f"/code {cid}")
        await say(h, f"/code {cid} new")
        assert h.db.get_client(cid)["owner_code"] != old_code

        answer = await say(h, f"/test {cid} Сколько стоит чистка?")
        assert "Чистка — 4500 ₽." in answer

        card = await say(h, f"/client {cid}")
        assert "Улыбка" in card and "3000 ₽/мес" in card
        assert "нет" in await say(h, "/client 99")
        await h.close()

    run(scenario())


def test_paid_pause_resume_delete_and_stats():
    async def scenario():
        h = Harness()
        today = local_today("Europe/Moscow")
        cid = h.add_client(paid_until=(today + timedelta(days=5)).isoformat(), monthly_fee=2500)
        cid2 = h.add_client(token=CLIENT_TOKEN_2, name="Салон", paid_until=(today - timedelta(days=3)).isoformat(), monthly_fee=1500)

        await say(h, f"/paid {cid} 1")
        assert h.db.get_client(cid)["paid_until"] == add_months(today + timedelta(days=5), 1).isoformat()
        await say(h, f"/paid {cid2} 1")  # просрочен — продлевается от сегодня
        assert h.db.get_client(cid2)["paid_until"] == add_months(today, 1).isoformat()
        await say(h, f"/paid {cid} 31.12.2027")
        assert h.db.get_client(cid)["paid_until"] == date(2027, 12, 31).isoformat()

        stats = await say(h, "/stats")
        assert "4000 ₽" in stats

        assert await h.sup.start_client(cid) is None
        assert h.sup.is_running(cid)
        await say(h, f"/pause {cid}")
        assert h.db.get_client(cid)["status"] == "paused" and not h.sup.is_running(cid)
        assert "<b>1500 ₽</b>" in await say(h, "/stats")  # остановленный клиент не входит в доход
        await say(h, f"/resume {cid}")
        assert h.db.get_client(cid)["status"] == "active" and h.sup.is_running(cid)

        assert "Подтвердите" in await say(h, f"/delete {cid}")
        assert h.db.get_client(cid)
        await say(h, f"/delete {cid} ДА")
        assert h.db.get_client(cid) is None and not h.sup.is_running(cid)

        listing = await say(h, "/clients")
        assert "Салон" in listing and "Улыбка" not in listing
        await h.sup.shutdown()

    run(scenario())


def test_unknown_command_and_help():
    async def scenario():
        h = Harness()
        assert "Не понял команду" in await say(h, "/whatever")
        assert "/new" in await say(h, "/help")
        assert "Укажите номер клиента" in await say(h, "/client")
        await h.close()

    run(scenario())


def test_demo_command_creates_ready_demo_bot():
    async def scenario():
        h = Harness()
        listing = await say(h, "/demo")
        assert "Демо-боты" in listing and "1." in listing and "Улыбка+" in listing
        assert "Демо-боты" in await say(h, "/demo 999")  # неверный номер — снова список
        number = [line for line in listing.splitlines() if "Улыбка+" in line][0].split(".")[0]
        assert "Пришлите токен" in await say(h, f"/demo {number}")
        reply = await say(h, CLIENT_TOKEN)
        assert "Демо-бот" in reply and "https://t.me/ulybka_bot" in reply
        client = h.db.list_clients()[0]
        assert "(демо)" in client["name"] and "Профессиональная гигиена" in client["knowledge"]
        assert client["contacts"] and "Адрес" in client["contacts"]
        assert h.db.is_owner(client["id"], ADMIN_CHAT)
        assert h.sup.is_running(client["id"])
        await h.sup.shutdown()

    run(scenario())
