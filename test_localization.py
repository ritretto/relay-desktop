import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import localization as loc
import bridge
from chat_rules import ChatRules
from ui_helpers import friendly_error

class LocalizationTests(unittest.TestCase):
    def tearDown(self):
        loc.set_language("ru")
    def test_all_messages_translated(self):
        for name in ("relay_app.pyw","bridge.py","reply_bridge.py","ui_helpers.py"):
            tree=ast.parse(Path(name).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=="_" and node.args and isinstance(node.args[0],ast.Constant):
                    key=node.args[0].value
                    self.assertIn(key,loc.EN, name)
                    self.assertTrue(loc.EN[key])
    def test_language_and_error_redaction(self):
        self.assertEqual(loc.tr("Остановлен"),"Остановлен")
        loc.set_language("en")
        self.assertEqual(loc.tr("Остановлен"),"Stopped")
        self.assertEqual(loc.tr("{chosen} из {total} выбрано").format(chosen=1,total=3),"1 of 3 selected")
        self.assertIn("rejected",friendly_error(bridge.DiscordError(401,0)))
        self.assertNotIn("secret",friendly_error(ValueError("secret")))
    def test_local_preference_roundtrip(self):
        with TemporaryDirectory() as t:
            path=Path(t)
            self.assertEqual(loc.load_language(path),"ru")
            loc.save_language(path,"en")
            self.assertEqual(loc.load_language(path),"en")
            with self.assertRaises(ValueError):loc.save_language(path,"xx")
            (path/"language.txt").write_bytes(b"\xff")
            self.assertEqual(loc.load_language(path),"ru")
    def test_account_mismatch_refuses_to_forward(self):
        with TemporaryDirectory() as t:
            rules=ChatRules(Path(t)/"chats.sqlite3")
            try:
                rules.bind(100)
                bridge.verify_account(rules,100)
                with self.assertRaises(bridge.TelegramAccountMismatch):bridge.verify_account(rules,101)
                self.assertEqual(rules.active(),100)
            finally:rules.close()
