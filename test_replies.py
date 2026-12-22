import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as S
from unittest.mock import AsyncMock, call

import discord
from telethon import types
from reply_bridge import ReplyGateway, ReplyStore


class Replies(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(tmp) / "test.sqlite3"
        self.store = ReplyStore(self.path)
        self.addCleanup(self.store.close)
        self.a, self.b = 101, 102
        self.tg = S(
            get_input_entity=AsyncMock(side_effect=lambda p: types.InputPeerUser(p.user_id, 123)),
            get_messages=AsyncMock(side_effect=lambda p, ids: S(peer_id=types.PeerUser(p.user_id), id=ids, out=False)),
            send_message=AsyncMock(return_value=S(id=88)),
        )
        self.bot = ReplyGateway(owner=321, channel=456, account=90, telegram=self.tg, store=self.store, excluded={777000})
        self.store.remember(456, 1001, 90, self.a, 501)
        self.store.remember(456, 1002, 90, self.b, 502)

    def msg(self, ref=1001, id=9001, **changes):
        values = dict(id=id, guild=None, channel=S(id=456, type=discord.ChannelType.private),
                      author=S(id=321, bot=False), type=discord.MessageType.reply,
                      reference=S(channel_id=456, message_id=ref, type=discord.MessageReferenceType.default),
                      content="ответ", attachments=[], stickers=[], add_reaction=AsyncMock())
        return S(**(values | changes))

    async def test_a_then_b_even_when_b_is_most_recent(self):
        a, b = self.msg(content="А **дословно**"), self.msg(1002, 9002, content="Б")
        await self.bot.on_message(a)
        await self.bot.on_message(b)
        self.assertEqual(self.tg.send_message.await_args_list, [
            call(types.InputPeerUser(self.a, 123), "А **дословно**", reply_to=501, parse_mode=None, link_preview=False),
            call(types.InputPeerUser(self.b, 123), "Б", reply_to=502, parse_mode=None, link_preview=False)])
        a.add_reaction.assert_awaited_once_with("✅")
        b.add_reaction.assert_awaited_once_with("✅")

    async def test_deselected_peer_cannot_receive_reply(self):
        self.bot.allowed = lambda peer: peer != self.a
        msg = self.msg()
        await self.bot.on_message(msg)
        self.tg.send_message.assert_not_awaited()
        msg.add_reaction.assert_awaited_once_with("⚠️")

    async def test_filter_change_during_validation_blocks_send(self):
        allowed = iter([True, False])
        self.bot.allowed = lambda _peer: next(allowed)
        await self.bot.on_message(self.msg())
        self.tg.send_message.assert_not_awaited()

    async def test_fail_closed(self):
        for msg in (self.msg(author=S(id=888, bot=False)), self.msg(guild=S(id=1)),
                    self.msg(type=discord.MessageType.default), self.msg(reference=None),
                    self.msg(reference=S(channel_id=777, message_id=1001, type=discord.MessageReferenceType.default)),
                    self.msg(channel=S(id=457, type=discord.ChannelType.private)), self.msg(ref=123),
                    self.msg(attachments=[S()]), self.msg(content=" ")):
            await self.bot.on_message(msg)
        self.tg.send_message.assert_not_awaited()

    async def test_deleted_or_unrelated_private_message_is_not_used(self):
        self.tg.get_messages.side_effect = [None, S(peer_id=types.PeerUser(self.b), id=501, out=False)]
        await self.bot.on_message(self.msg())
        await self.bot.on_message(self.msg(id=9002))
        self.tg.send_message.assert_not_awaited()

    async def test_duplicate_after_restart_and_different_account(self):
        await self.bot.on_message(self.msg())
        other = ReplyStore(self.path)
        self.addCleanup(other.close)
        self.bot.store = other
        await self.bot.on_message(self.msg())
        self.bot.account = 91
        await self.bot.on_message(self.msg(id=9002))
        self.tg.send_message.assert_awaited_once()
        self.assertEqual(other.lookup(456, 1002, 90), (self.b, 502))

    async def test_uncertain_send_is_not_repeated(self):
        self.tg.send_message.side_effect = TimeoutError()
        msg = self.msg()
        await self.bot.on_message(msg)
        await self.bot.on_message(msg)
        self.tg.send_message.assert_awaited_once()
        msg.add_reaction.assert_awaited_once_with("⚠️")

class ForwardMapping(unittest.IsolatedAsyncioTestCase):
    async def test_receipts_for_text_and_attachments_are_mapped_only_in_verified_dm(self):
        from datetime import timedelta
        from test_bridge import event, NOW
        from bridge import relay
        update = event(chat_id=101, raw_text="z" * 2200)
        update.message.file = S(name="test.jpg", size=11)
        discord_api = S(channel_id="456", send=AsyncMock(side_effect=[
            {"id": "81", "channel_id": "456"},
            {"id": "82", "channel_id": "999"},
            {"id": "83", "channel_id": "456"},
        ]))
        mapped = []
        self.assertTrue(await relay(update, discord_api, set(), NOW-timedelta(seconds=2),
                                    lambda *args: mapped.append(args)))
        self.assertEqual(mapped, [("81", 101, 19), ("83", 101, 19)])
