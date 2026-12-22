import os, tempfile, unittest
from pathlib import Path
from credential_store import load_text,save_text,CredentialError,NAME,LEGACY,MAGIC

@unittest.skipUnless(os.name=="nt","DPAPI is Windows-only")
class CredentialTests(unittest.TestCase):
    def test_encrypted_storage_and_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); secret='[discord]\nbot_token = "mock-secret-value"\n'
            (p/LEGACY).write_text(secret,encoding="utf8")
            self.assertEqual(load_text(p),secret)
            self.assertFalse(save_text(p,secret))
            self.assertEqual(load_text(p),secret)
            self.assertFalse((p/LEGACY).exists())
            self.assertTrue((p/NAME).read_bytes().startswith(MAGIC))
            self.assertNotIn(b"mock-secret-value",(p/NAME).read_bytes())
            self.assertNotIn("mock-secret-value".encode("utf-16le"),(p/NAME).read_bytes())
    def test_corrupt_encrypted_file_never_falls_back_to_plaintext(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/NAME).write_bytes(b"bad")
            (p/LEGACY).write_text("legacy",encoding="utf8")
            with self.assertRaises(CredentialError):load_text(p)
    def test_wrong_blob_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/NAME).write_bytes(MAGIC+b"invalid")
            with self.assertRaises(CredentialError):load_text(p)
