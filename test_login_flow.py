import asyncio,queue,runpy,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as S
from unittest.mock import AsyncMock,patch
from chat_rules import ChatRules
import bridge
M=runpy.run_path(str(Path(__file__).with_name("relay_app.pyw")))

class FakeClients:
    def __init__(self):
        self.connect=AsyncMock()
        self.disconnect=AsyncMock()
        self.is_user_authorized=AsyncMock(return_value=False)
        self.send_code_request=AsyncMock(return_value=S(phone_code_hash="fake"))
        self.sign_in=AsyncMock()
        self.get_me=AsyncMock(return_value=S(id=900))
    async def iter_dialogs(self,**_):
        for i,user,deleted in [(900,True,False),(777000,True,False),(21,True,False),(22,False,False),(23,True,True),(24,True,False)]:
            yield S(id=i,is_user=user,entity=S(first_name="Demo",username="demo",deleted=deleted))

class LoginFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_login_catalog_and_default_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=M["App"].__new__(M["App"])
            app.events=queue.Queue()
            app.prompt=AsyncMock(side_effect=["+123456789","12345"])
            client=FakeClients()
            ns=M["App"].login_flow.__globals__
            with patch.dict(ns,{"DATA":Path(tmp),"TelegramClient":lambda *a,**k:client}),patch.object(bridge,"parse_config",return_value=("fake","123",{"api_id":123,"api_hash":"a"*32})):
                await app.login_flow()
            client.sign_in.assert_awaited_once_with(phone="+123456789",code="12345",phone_code_hash="fake")
            client.disconnect.assert_awaited_once()
            rules=ChatRules(Path(tmp)/"chat-selection.sqlite3")
            try:
                self.assertEqual(rules.active(),900)
                mode,chosen,rows=rules.snapshot(900)
                self.assertEqual(mode,"only");self.assertEqual(chosen,set())
                self.assertEqual({r[0] for r in rows},{21,24})
                self.assertFalse(rules.permissions(900,21))
            finally:rules.close()
    async def test_failed_login_disconnects_without_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=M["App"].__new__(M["App"])
            app.events=queue.Queue();app.prompt=AsyncMock(side_effect=["+123456789","00000"])
            client=FakeClients();client.sign_in.side_effect=ValueError("failure")
            ns=M["App"].login_flow.__globals__
            with patch.dict(ns,{"DATA":Path(tmp),"TelegramClient":lambda *a,**k:client}),patch.object(bridge,"parse_config",return_value=("fake","123",{"api_id":123,"api_hash":"a"*32})):
                with self.assertRaises(ValueError):await app.login_flow()
            client.disconnect.assert_awaited_once()
            self.assertFalse((Path(tmp)/"chat-selection.sqlite3").exists())
