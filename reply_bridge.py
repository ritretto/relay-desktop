from localization import tr as _
import logging
import sqlite3

import discord
from telethon import types

LOG = logging.getLogger("bridge")


class ReplyStore:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS routes(
                channel TEXT, discord_id TEXT, account TEXT, peer INTEGER, original INTEGER,
                PRIMARY KEY(channel, discord_id))""")
            self.db.execute("""CREATE TABLE IF NOT EXISTS attempts(
                channel TEXT, discord_id TEXT, PRIMARY KEY(channel, discord_id))""")

    def remember(self, channel, discord_id, account, peer, original):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO routes VALUES (?,?,?,?,?)",
                            (str(channel), str(discord_id), str(account), peer, original))

    def lookup(self, channel, discord_id, account):
        return self.db.execute("SELECT peer, original FROM routes WHERE channel=? AND discord_id=? AND account=?",
                               (str(channel), str(discord_id), str(account))).fetchone()

    def claim(self, channel, discord_id):
        with self.db:
            return self.db.execute("INSERT OR IGNORE INTO attempts VALUES (?,?)",
                                   (str(channel), str(discord_id))).rowcount == 1

    def close(self):
        self.db.close()


class ReplyGateway(discord.Client):
    def __init__(self, *, owner, channel, account, telegram, store, excluded, allowed=None, status_hook=None):
        intents = discord.Intents.none()
        intents.dm_messages = True
        super().__init__(intents=intents, max_messages=None)
        self.owner = int(owner)
        self.dm = int(channel)
        self.account = account
        self.tg = telegram
        self.store = store
        self.excluded = excluded
        self.allowed = allowed or (lambda _peer: True)
        self.status_hook = status_hook

    async def on_ready(self):
        if self.status_hook: self.status_hook(True)
        LOG.info(_("Ответы из лички Discord подключены (только текстовые реплаи)."))

    async def on_disconnect(self):
        if self.status_hook: self.status_hook(False)

    async def on_resumed(self):
        if self.status_hook: self.status_hook(True)

    async def feedback(self, msg, emoji):
        try:
            await msg.add_reaction(emoji)
        except Exception:
            LOG.warning(_("Не удалось поставить отметку на ответ в Discord."))

    async def on_message(self, msg):
        if (msg.guild is not None or msg.channel.id != self.dm
                or msg.channel.type != discord.ChannelType.private
                or msg.author.id != self.owner or msg.author.bot
                or msg.type != discord.MessageType.reply):
            return
        ref = msg.reference
        if (not ref or ref.channel_id != self.dm or not ref.message_id
                or ref.type != discord.MessageReferenceType.default):
            return
        if not msg.content.strip() or msg.attachments or msg.stickers:
            await self.feedback(msg, "⚠️")
            return
        try:
            route = self.store.lookup(self.dm, ref.message_id, self.account)
            if not route:
                await self.feedback(msg, "⚠️")
                return
            peer_id, original_id = route
            if peer_id <= 0 or peer_id == self.account or peer_id in self.excluded or not self.allowed(peer_id):
                await self.feedback(msg, "⚠️")
                return
            if not self.store.claim(self.dm, msg.id):
                return
            peer = await self.tg.get_input_entity(types.PeerUser(peer_id))
            if not isinstance(peer, types.InputPeerUser) or peer.user_id != peer_id:
                raise ValueError("Wrong Telegram peer")
            original = await self.tg.get_messages(peer, ids=original_id)
            actual = getattr(original, "peer_id", None)
            if (not isinstance(actual, types.PeerUser) or actual.user_id != peer_id
                    or original.id != original_id or original.out
                    or getattr(original, "noforwards", False)
                    or getattr(original, "ttl_period", None)
                    or getattr(getattr(original, "media", None), "ttl_seconds", None)):
                await self.feedback(msg, "⚠️")
                return
        except Exception as exc:
            LOG.warning(_("Ответ не отправлен: не удалось проверить сообщение Telegram (%s)."), type(exc).__name__)
            await self.feedback(msg, "⚠️")
            return
        try:
            # Re-check after asynchronous validation: a deselected chat must not receive a reply.
            if not self.allowed(peer_id):
                await self.feedback(msg, "⚠️")
                return
            # A Discord reply is the user's send action. Never retry it as a new send.
            sent = await self.tg.send_message(peer, msg.content, reply_to=original_id,
                                              parse_mode=None, link_preview=False)
            if not sent or not getattr(sent, "id", None):
                raise ValueError("No Telegram message ID")
        except Exception as exc:
            LOG.warning(_("Не удалось подтвердить отправку ответа в Telegram (%s)."), type(exc).__name__)
            await self.feedback(msg, "⚠️")
            return
        LOG.info(_("Ответ доставлен в исходный Telegram-диалог."))
        await self.feedback(msg, "✅")
