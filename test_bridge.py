import json
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as S
from unittest.mock import AsyncMock, patch

import httpx

import bridge

USER = "123456789012345678"
DM = "223456789012345678"
NOW = datetime.now(timezone.utc)


def event(**kwargs):
    obj = S(chat_id=-100123, sender_id=123, raw_text="Привет 👋", is_private=True,
            message=S(date=NOW, id=19, media=None, file=None),
            get_chat=AsyncMock(return_value=S(title="Мой чат")),
            get_sender=AsyncMock(return_value=S(first_name="Рома")),
            download_media=AsyncMock(return_value=b"image bytes"))
    for k, v in kwargs.items():
        setattr(obj, k, v)
    return obj


class DiscordTests(unittest.IsolatedAsyncioTestCase):
    async def test_verified_dm_json_multipart_and_retry(self):
        posts = []
        async def server(req):
            body = await req.aread()
            posts.append((req.url.path, body))
            if req.url.path.endswith("/@me/channels"):
                self.assertEqual(json.loads(body), {"recipient_id": USER})
                return httpx.Response(200, json={"id": DM, "type": 1, "recipients": [{"id": USER}]})
            self.assertEqual(req.url.path, f"/api/v10/channels/{DM}/messages")
            if len(posts) == 2:
                return httpx.Response(429, json={"retry_after": 0})
            return httpx.Response(200, json={"id": "1"})
        async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
            ds = bridge.Discord(http, USER)
            await ds.open_dm()
            await ds.send("Привет @everyone", "key")
            await ds.send("pic", "file", ("pic.jpg", b"image bytes"))
        payload = json.loads(posts[2][1])
        self.assertEqual(payload["content"], "Привет @everyone")
        self.assertEqual(payload["allowed_mentions"], {"parse": []})
        self.assertEqual(payload, json.loads(posts[1][1]))
        self.assertTrue(payload["enforce_nonce"])
        self.assertIn(b'filename="pic.jpg"', posts[3][1])
        self.assertIn(b'image bytes', posts[3][1])

    async def test_wrong_recipient_never_gets_content(self):
        async def server(req):
            self.assertTrue(req.url.path.endswith("/@me/channels"))
            return httpx.Response(200, json={"type": 1, "id": DM, "recipients": [{"id": "999"}]})
        async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
            ds = bridge.Discord(http, USER)
            with self.assertRaises(bridge.BridgeError):
                await ds.open_dm()
            with self.assertRaises(bridge.BridgeError):
                await ds.send("never", "key")


class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def test_incoming_text_and_attachment(self):
        e = event()
        e.message.file = S(name="../картинка.jpg", size=11)
        ds = S(send=AsyncMock())
        self.assertTrue(await bridge.relay(e, ds, set(), NOW - timedelta(seconds=2)))
        calls = ds.send.await_args_list
        self.assertIn("Рома\nПривет 👋", calls[0].args[0])
        self.assertEqual(calls[1].args[2][1], b"image bytes")
        self.assertNotIn("/", calls[1].args[2][0])

    async def test_private_protected_autodelete_service_and_old(self):
        cases = [event(sender_id=777000), event(chat_id=489000), event(chat_id=88),
                 event(get_chat=AsyncMock(return_value=S(noforwards=True))),
                 event(get_chat=AsyncMock(return_value=None)), event(), event(), event()]
        cases[-1].message.date = NOW - timedelta(days=1)
        cases[-2].message.media = S(ttl_seconds=1)
        cases[-3].message.noforwards = True
        ds = S(send=AsyncMock())
        for e in cases:
            self.assertFalse(await bridge.relay(e, ds, {88, *bridge.SERVICE_CHATS}, NOW))
        ds.send.assert_not_awaited()

    async def test_group_and_channel_are_ignored_before_fetching(self):
        ds = S(send=AsyncMock())
        for is_group in (True, False):
            e = event(is_private=False, is_group=is_group, is_channel=not is_group)
            self.assertFalse(await bridge.relay(e, ds, set(), NOW))
            e.get_chat.assert_not_awaited()
            e.download_media.assert_not_awaited()
        ds.send.assert_not_awaited()

    async def test_large_media_and_emoji(self):
        ds = S(send=AsyncMock())
        e = event(raw_text="😍" * 2500)
        e.message.file = S(name="big.mp4", size=bridge.MAX_FILE+1)
        await bridge.relay(e, ds, set(), NOW)
        self.assertGreater(ds.send.await_count, 1)
        self.assertTrue(all(len(c.args[0].encode("utf-16-le")) <= 2*bridge.MAX_TEXT
                            for c in ds.send.await_args_list))
        self.assertIn("больше 8 МиБ", ds.send.await_args_list[-1].args[0])
        e.download_media.assert_not_awaited()

    async def test_main_discord_only(self):
        sent = AsyncMock()
        with patch.object(bridge, "parse_config", return_value=("fake-token", USER, {})), \
             patch.object(bridge.Discord, "open_dm", new_callable=AsyncMock) as dm, \
             patch.object(bridge.Discord, "send", sent):
            await bridge.main(test=True)
        dm.assert_awaited_once()
        sent.assert_awaited_once()
        self.assertIn("Тест:", sent.await_args.args[0])


if __name__ == "__main__":
    unittest.main()
