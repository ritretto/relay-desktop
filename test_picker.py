import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from types import SimpleNamespace as S
import unittest
from unittest.mock import AsyncMock

from chat_rules import ChatRules


class RulesTest(unittest.TestCase):
    def test_shared_state_scope_and_live_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'chats.db'
            writer = ChatRules(p)
            reader = ChatRules(p)
            try:
                reader.bind(111)
                reader.catalog(111, [(22, 'А', 'a'), (33, 'Б', 'b')])
                self.assertFalse(reader.permissions(111, 33))
                writer.save(111, 'only', {22, 888})
                self.assertTrue(reader.permissions(111, 22))
                self.assertFalse(reader.permissions(111, 33))
                self.assertFalse(reader.permissions(111, 888))
                self.assertEqual(writer.snapshot(111)[1], {22})
                writer.save(111, 'only', set())
                self.assertFalse(reader.permissions(111, 22))
                writer.save(111, 'all', {22})
                self.assertTrue(reader.permissions(111, 33))
                reader.bind(222)
                with self.assertRaises(ValueError):
                    writer.save(111, 'only', {22})
            finally:
                reader.close()
                writer.close()


class RelayTest(unittest.IsolatedAsyncioTestCase):
    async def test_live_filter_prevents_download_and_discord_delivery_in_release(self):
        for mode in ('release',):
            path = Path(__file__).with_name('bridge.py')
            spec = importlib.util.spec_from_file_location(f'bridge_{mode}', path)
            bridge = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bridge)
            now = datetime.now(timezone.utc)
            send = AsyncMock()
            ds = S(send=send)
            for peer, allowed in ((22, True), (33, False)):
                e = S(chat_id=peer, sender_id=peer, is_private=True, raw_text='test',
                      message=S(id=1, date=now, media=None, file=None),
                      get_chat=AsyncMock(return_value=S(first_name='test')),
                      get_sender=AsyncMock(return_value=S(first_name='test')),
                      download_media=AsyncMock())
                self.assertEqual(await bridge.relay(e, ds, set(), now,
                    select_chat=lambda chat, _entity: chat == 22), allowed)
                if not allowed:
                    e.get_sender.assert_not_awaited()
                    e.download_media.assert_not_awaited()
            send.assert_awaited_once()

class FilterDuringDelivery(unittest.IsolatedAsyncioTestCase):
    async def test_deselection_after_initial_check_prevents_delivery(self):
        import bridge
        now=datetime.now(timezone.utc)
        ds=S(send=AsyncMock())
        event=S(chat_id=22,sender_id=22,is_private=True,raw_text="mock",
                message=S(id=1,date=now,media=None,file=None),
                get_chat=AsyncMock(return_value=S(first_name="Demo")),
                get_sender=AsyncMock(return_value=S(first_name="Demo")),
                download_media=AsyncMock())
        allowed=iter([True,False])
        self.assertFalse(await bridge.relay(event,ds,set(),now,select_chat=lambda *_:next(allowed)))
        ds.send.assert_not_awaited()
