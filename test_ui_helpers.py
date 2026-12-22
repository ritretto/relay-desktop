import unittest
from ui_helpers import friendly_error, pixels, startup_command

class UIHelpersTest(unittest.TestCase):
    def test_secret_in_error_not_displayed(self):
        secret="secret-api-key"
        class PhoneCodeInvalidError(Exception): pass
        self.assertNotIn(secret,friendly_error(PhoneCodeInvalidError(secret)))
        self.assertIn("код",friendly_error(PhoneCodeInvalidError(secret)).lower())
        class DiscordError(Exception): status=401
        self.assertIn("токен",friendly_error(DiscordError(secret)).lower())
        self.assertNotIn(secret,friendly_error(DiscordError(secret)))
    def test_executable_path_is_quoted(self):
        self.assertEqual(startup_command(r"C:\Program Files\Relay\Relay.exe","unused",True),r'"C:\Program Files\Relay\Relay.exe"')
    def test_autostart_flag_is_opt_in(self):
        self.assertNotIn('--autostart',startup_command('Relay.exe','unused',True))
        self.assertTrue(startup_command('Relay.exe','unused',True,True).endswith(' --autostart'))
    def test_icon_rgba(self):
        p=pixels(); self.assertEqual(len(p),32);self.assertTrue(all(len(r)==32 for r in p))
        self.assertEqual(p[0][0][3],0);self.assertEqual(p[16][16][3],255)
