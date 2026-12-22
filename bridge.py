from localization import tr as _
import argparse
import asyncio
import hashlib
import json
import logging
import re
import tomllib
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
API = "https://discord.com/api/v10"
MAX_FILE = 8 * 1024 * 1024
MAX_TEXT = 1900
SERVICE_CHATS = {777000, 489000}
LOG = logging.getLogger("bridge")


class BridgeError(Exception):
    pass


class TelegramNotAuthorized(BridgeError):
    pass


class TelegramAccountMismatch(BridgeError):
    pass


class TransientBridgeError(BridgeError):
    pass


class DiscordError(BridgeError):
    def __init__(self, status, code):
        self.status = status
        self.code = code if type(code) is int else None
        code = self.code if self.code is not None else '?'
        message = _("Discord HTTP {status} (код {code}).").format(status=status, code=code)
        if status == 401:
            message += _(" Проверь токен бота в config.toml.")
        if code == 50007:
            message += _(" Проверь общий сервер с ботом и разрешение на личные сообщения.")
        if status == 413:
            message += _(" Вложение превышает лимит Discord.")
        super().__init__(message)


class Discord:
    def __init__(self, http, user_id):
        self.http = http
        self.user_id = user_id
        self.channel_id = None

    async def post(self, path, payload, attachment=None):
        for attempt in range(5):
            try:
                if attachment:
                    filename, data = attachment
                    response = await self.http.post(
                        API + path,
                        data={"payload_json": json.dumps(payload, ensure_ascii=True)},
                        files={"files[0]": (filename, data, "application/octet-stream")},
                    )
                else:
                    response = await self.http.post(API + path, json=payload)
            except httpx.TransportError:
                if attempt == 4:
                    raise TransientBridgeError(_("Нет связи с Discord после повторных попыток.")) from None
                await asyncio.sleep(2**attempt)
                continue
            try:
                body = response.json()
            except ValueError:
                body = {}
            if not isinstance(body, dict):
                body = {}
            if response.is_success:
                return body
            if response.status_code == 429 and attempt < 4:
                try:
                    delay = float(body.get("retry_after", 1))
                except (TypeError, ValueError):
                    delay = 1
                if 0 <= delay <= 120:
                    await asyncio.sleep(delay + 0.1)
                    continue
            if response.status_code >= 500 and attempt < 4:
                await asyncio.sleep(2**attempt)
                continue
            raise DiscordError(response.status_code, body.get("code", "?"))

    async def open_dm(self):
        result = await self.post("/users/@me/channels", {"recipient_id": self.user_id})
        recipients = [str(x.get("id")) for x in result.get("recipients", [])]
        if result.get("type") != 1 or recipients != [self.user_id]:
            raise BridgeError(_("Не удалось подтвердить личку нужного получателя. Ничего не отправлено."))
        self.channel_id = str(result.get("id", ""))
        if not self.channel_id.isdecimal():
            raise BridgeError(_("Discord не вернул ID личного чата."))

    async def send(self, content, key, attachment=None):
        if not self.channel_id:
            raise BridgeError(_("Личный чат Discord не подтверждён."))
        nonce = hashlib.sha256(key.encode()).hexdigest()[:24]
        payload = {
            "content": content,
            "flags": 4,  # no link previews
            "allowed_mentions": {"parse": []},
            "nonce": nonce,
            "enforce_nonce": True,
        }
        if attachment:
            payload["attachments"] = [{"id": 0, "filename": attachment[0]}]
        return await self.post(f"/channels/{self.channel_id}/messages", payload, attachment)


def compact(value):
    return " ".join(str(value or "").split())[:160]


def label(entity, fallback):
    if entity is None:
        return fallback
    return (
        compact(getattr(entity, "title", None))
        or compact(" ".join(getattr(entity, k, None) or "" for k in ("first_name", "last_name")))
        or compact(getattr(entity, "username", None))
        or fallback
    )


def markdown_safe(value):
    return re.sub(r"([\\`*_~|<>\[\]#])", r"\\\1", value)


def chunks(value, size=MAX_TEXT):
    # Count UTF-16 units as a conservative ceiling for emoji-heavy Discord messages.
    piece, units = [], 0
    for char in value:
        width = 2 if ord(char) > 0xFFFF else 1
        if units + width > size:
            yield "".join(piece)
            piece, units = [], 0
        piece.append(char)
        units += width
    if piece:
        yield "".join(piece)


def supported(event, chat, excluded):
    msg = event.message
    return not (
        event.chat_id is None
        or getattr(msg, "out", False)
        or event.chat_id in excluded
        or event.sender_id in SERVICE_CHATS
        or getattr(chat, "noforwards", False)
        or getattr(msg, "noforwards", False)
        or getattr(msg, "ttl_period", None)
        or getattr(getattr(msg, "media", None), "ttl_seconds", None)
    )


def attachment_name(file, message_id):
    name = getattr(file, "name", None) or f"telegram-{message_id}{getattr(file, 'ext', None) or '.bin'}"
    name = re.split(r"[/\\]", name)[-1]
    return re.sub(r'[^a-zA-Z0-9._-]', "_", name)[:100].strip(". ") or f"telegram-{message_id}.bin"


async def relay(event, discord, excluded, started, remember=None, select_chat=None):
    if (not event.is_private or event.message.date < started
            or event.chat_id in excluded or event.sender_id in SERVICE_CHATS):
        return False
    chat = await event.get_chat()
    # Fail closed rather than copy a message whose chat protections could not be checked.
    if chat is None or not supported(event, chat, excluded):
        return False
    if select_chat is not None and not select_chat(event.chat_id, chat):
        return False
    try:
        sender = await event.get_sender()
    except Exception:
        sender = None
    sender_name = label(sender, label(chat, _("Неизвестный отправитель")))
    header = "Telegram · " + markdown_safe(sender_name)
    text = event.raw_text or ""
    media_note = ""
    attachment = None
    file = event.message.file
    if file:
        size = getattr(file, "size", None)
        if size is None or size > MAX_FILE:
            media_note = _("[Вложение не переслано: неизвестный размер или больше 8 МиБ.]")
        else:
            try:
                data = await asyncio.wait_for(event.download_media(file=bytes), timeout=60)
                if not isinstance(data, bytes) or not data or len(data) > MAX_FILE:
                    raise ValueError
                attachment = (attachment_name(file, event.message.id), data)
            except Exception:
                media_note = _("[Не удалось скачать вложение. Оно осталось в Telegram.]")
    elif event.message.media and type(event.message.media).__name__ not in ("MessageMediaWebPage", "MessageMediaEmpty"):
        media_note = _("[Открой оригинал в Telegram: этот тип вложения не поддерживается.]")
    body = "\n".join(s for s in (header, text, media_note) if s)
    key = f"{event.chat_id}:{event.message.id}"
    parts = list(chunks(body))
    async def deliver(content, suffix, file=None):
        if file:
            result = await discord.send(content, f"{key}:{suffix}", file)
        else:
            result = await discord.send(content, f"{key}:{suffix}")
        if remember and isinstance(result, dict):
            message_id = str(result.get("id", ""))
            if message_id.isdecimal() and str(result.get("channel_id")) == discord.channel_id:
                try:
                    remember(message_id, event.chat_id, event.message.id)
                except Exception as exc:
                    LOG.warning(_("Переслано без возможности ответа (%s)."), type(exc).__name__)

    for index, part in enumerate(parts):
        if select_chat is not None and not select_chat(event.chat_id, chat):
            return False
        await deliver(part, str(index))
    if attachment:
        if select_chat is not None and not select_chat(event.chat_id, chat):
            return False
        try:
            await deliver(_("Вложение из Telegram"), "file", attachment)
        except DiscordError as exc:
            if exc.status not in (400, 413):
                raise
            await deliver(_("[Discord не принял файл. Он остался в Telegram.]"), "fallback")
    return True


def parse_config(test):
    loader = globals().get("CONFIG_LOADER")
    try:
        path = ROOT / "config.toml"
        raw = loader() if loader else path.read_text(encoding="utf-8-sig")
        cfg = tomllib.loads(raw)
    except Exception:
        raise BridgeError(_("Не удалось открыть конфигурацию Relay. Проверь и сохрани ключи в приложении.")) from None
    ds = cfg.get("discord", {})
    token, user_id = ds.get("bot_token"), ds.get("user_id")
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{20,}", token):
        raise BridgeError(_("Укажи токен Discord-бота в config.toml."))
    if not isinstance(user_id, str) or not re.fullmatch(r"[0-9]{16,22}", user_id):
        raise BridgeError(_("Укажи ID своего пользователя Discord цифрами в кавычках."))
    tg = cfg.get("telegram", {})
    if not test:
        if type(tg.get("api_id")) is not int or tg["api_id"] <= 0 or not re.fullmatch(
            r"[0-9a-fA-F]{32}", str(tg.get("api_hash", ""))
        ):
            raise BridgeError(_("Укажи свой Telegram api_id и api_hash в config.toml."))
        if not isinstance(tg.get("skip_chats", []), list) or any(
            type(i) is not int for i in tg.get("skip_chats", [])
        ):
            raise BridgeError(_("skip_chats должен быть списком числовых ID."))
    return token, user_id, tg


def verify_account(rules, account):
    expected = rules.active()
    if expected is not None and expected != account:
        raise TelegramAccountMismatch(_("Сеанс Telegram не совпадает с выбранной учётной записью. Войди в Telegram заново в Relay."))


async def main(test):
    token, user_id, tg = parse_config(test)
    async with httpx.AsyncClient(headers={"Authorization": "Bot " + token}, timeout=35, trust_env=False) as http:
        discord = Discord(http, user_id)
        await discord.open_dm()
        if test:
            await discord.send(_("Тест: пересылка Telegram → Discord настроена на эту личку."), f"test:{datetime.now(timezone.utc).isoformat()}")
            LOG.info(_("Тест отправлен. Проверь личку Discord."))
            return

        from telethon import TelegramClient, events

        client = TelegramClient(str(ROOT / "telegram"), tg["api_id"], tg["api_hash"],
                                sequential_updates=True, catch_up=False)
        excluded = SERVICE_CHATS | set(tg.get("skip_chats", []))
        started = datetime.now(timezone.utc).replace(microsecond=0)

        remember = None
        store = gateway = job = None

        from chat_rules import ChatRules
        rules = sync_job = account = None
        seen = {}

        def row(peer, entity):
            return (peer, label(entity, _("Чат {peer}").format(peer=peer)),
                    compact(getattr(entity, "username", None)))

        def select_chat(peer, entity):
            if (rules is None or account is None or type(peer) is not int
                    or peer <= 0 or peer == account or peer in excluded
                    or getattr(entity, "deleted", False)):
                return False
            entry = row(peer, entity)
            if seen.get(peer) != entry:
                rules.catalog(account, [entry])
                seen[peer] = entry
            return rules.permissions(account, peer)

        async def sync_chats():
            try:
                batch = []
                async for dialog in client.iter_dialogs(ignore_migrated=True):
                    peer = dialog.id
                    if (dialog.is_user and type(peer) is int and peer > 0
                            and peer != account and peer not in excluded
                            and not getattr(dialog.entity, "deleted", False)):
                        batch.append(row(peer, dialog.entity))
                        if len(batch) >= 50:
                            rules.catalog(account, batch)
                            batch.clear()
                if batch:
                    rules.catalog(account, batch)
                LOG.info(_("Список личных чатов для окна выбора обновлён."))
            except Exception as exc:
                LOG.warning(_("Не удалось полностью обновить список личек (%s). Новые лички добавятся при получении сообщений."), type(exc).__name__)

        @client.on(events.NewMessage(incoming=True, func=lambda event: event.is_private))
        async def on_message(event):
            try:
                if await relay(event, discord, excluded, started, remember, select_chat):
                    LOG.info(_("Входящее сообщение доставлено в Discord."))
            except BridgeError as exc:
                LOG.warning(_("Не доставлено: %s"), exc)
            except Exception as exc:
                LOG.warning(_("Сообщение не обработано (%s)."), type(exc).__name__)

        try:
            await client.connect()
            if not await client.is_user_authorized():
                raise TelegramNotAuthorized('Please sign into Telegram in Relay first.')
            rules = ChatRules(ROOT / "chat-selection.sqlite3")
            account = (await client.get_me()).id
            verify_account(rules, account)
            rules.bind(account)
            if not rules.db.execute('SELECT 1 FROM modes WHERE account=?',(account,)).fetchone():
                rules.save(account,'only',set())
            hook = globals().get('READY_HOOK')
            if hook:
                hook()
            sync_job = asyncio.create_task(sync_chats())
            LOG.info(_("Пересылка из личных чатов запущена. Для остановки нажми Ctrl+C."))
            try:
                from reply_bridge import ReplyGateway, ReplyStore
                store = ReplyStore(ROOT / "reply-routes.sqlite3")
                gateway = ReplyGateway(owner=user_id, channel=discord.channel_id,
                                       account=account, telegram=client, store=store, excluded=excluded,
                                       allowed=lambda peer: rules.permissions(account, peer),
                                       status_hook=globals().get("REPLY_HOOK"))

                def remember(discord_id, peer, original):
                    if type(peer) is int and peer > 0 and peer not in excluded:
                        store.remember(discord.channel_id, discord_id, account, peer, original)

                async def listen():
                    try:
                        await gateway.start(token, reconnect=True)
                    except Exception as exc:
                        if globals().get("REPLY_HOOK"): globals()["REPLY_HOOK"](False)
                        LOG.warning(_("Ответы Discord недоступны (%s); пересылка продолжает работать."), type(exc).__name__)

                job = asyncio.create_task(listen())
            except Exception as exc:
                if globals().get("REPLY_HOOK"): globals()["REPLY_HOOK"](False)
                LOG.warning(_("Ответы Discord не запущены (%s); пересылка продолжает работать."), type(exc).__name__)
            await client.run_until_disconnected()
        finally:
            try:
                if gateway is not None:
                    await gateway.close()
                if job is not None:
                    job.cancel()
                    await asyncio.gather(job, return_exceptions=True)
            finally:
                if sync_job is not None:
                    sync_job.cancel()
                    await asyncio.gather(sync_job, return_exceptions=True)
                await client.disconnect()
                if rules is not None:
                    rules.close()
                if store is not None:
                    store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=_("Пересылка новых сообщений из личных чатов Telegram в личку Discord."))
    parser.add_argument("--test-discord", action="store_true", help=_("Один тест в Discord без входа в Telegram"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    LOG.setLevel(logging.INFO)
    for name in ("httpx", "httpcore", "telethon", "discord"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    try:
        asyncio.run(main(args.test_discord))
    except KeyboardInterrupt:
        LOG.info(_("Остановлено."))
    except BridgeError as exc:
        LOG.error("%s", exc)
        raise SystemExit(1) from None
    except Exception as exc:
        LOG.error(_("Не удалось запустить (%s). Проверь настройки, вход и соединение."), type(exc).__name__)
        raise SystemExit(1) from None
