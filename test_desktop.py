import tempfile, unittest, runpy, pathlib, os, tkinter as tk
from unittest.mock import patch
import bridge
from chat_rules import ChatRules
MODULE=runpy.run_path(str(pathlib.Path(__file__).with_name("relay_app.pyw")))
class DesktopTests(unittest.TestCase):
    def test_config_validates_and_returns_only_supplied_values(self):
        fn=MODULE["config_text"]
        with self.assertRaises(ValueError):fn("0","bad","bad","bad")
        import tomllib
        cfg=tomllib.loads(fn("123","a"*32,"x"*30,"123456789012345678"))
        self.assertEqual(cfg["telegram"]["api_id"],123)
        self.assertEqual(cfg["discord"]["user_id"],"123456789012345678")
    def test_rules_select_only(self):
        with tempfile.TemporaryDirectory() as d:
            rules=ChatRules(pathlib.Path(d)/"test.sqlite3")
            try:
                rules.bind(10); rules.catalog(10,[(11,"Demo A","demo_a"),(12,"Demo B","demo_b")])
                rules.save(10,"only",set())
                self.assertFalse(rules.permissions(10,11))
                rules.save(10,"only",{11})
                self.assertTrue(rules.permissions(10,11));self.assertFalse(rules.permissions(10,12))
            finally:rules.close()
    def test_gui_initializes_without_account(self):
        with tempfile.TemporaryDirectory() as d:
            namespace=MODULE["App"].__init__.__globals__
            prior=bridge.ROOT; prior_loader=getattr(bridge,'CONFIG_LOADER',None)
            with patch.dict(namespace,{"DATA":pathlib.Path(d)}):
                root=tk.Tk();root.withdraw()
                try:
                    app=MODULE["App"](root)
                    root.update_idletasks()
                    self.assertEqual(app.mode.get(),"only")
                    self.assertIsNone(app.active)
                    self.assertEqual(app.state.get(),"Остановлен")
                    self.assertEqual(str(app.stop_btn["state"]),"disabled")
                finally:
                    root.destroy();bridge.ROOT=prior;bridge.CONFIG_LOADER=prior_loader
if __name__=="__main__":unittest.main()

