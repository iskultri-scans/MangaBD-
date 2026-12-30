"""Unit tests for mangabd.zipio atomic publishing (pure stdlib)."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mangabd.zipio import atomic_replace_zip, atomic_tmp_for, verify_zip_crc


def _write_zip(path, payload=b"payload-bytes", stored=False):
    comp = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(str(path), "w", compression=comp) as zf:
        zf.writestr("01.png", payload)
    return Path(path)


class TestAtomicZip(unittest.TestCase):
    def test_success_replaces_and_verifies(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "chapter.lipi"
            _write_zip(dest, b"OLD")
            tmp = atomic_tmp_for(dest)
            self.assertEqual(tmp.parent, dest.parent)
            _write_zip(tmp, b"NEW-GOOD")
            out = atomic_replace_zip(tmp, dest)
            self.assertEqual(out, dest)
            self.assertTrue(dest.exists())
            with zipfile.ZipFile(str(dest)) as zf:
                self.assertIsNone(zf.testzip())
                self.assertEqual(zf.read("01.png"), b"NEW-GOOD")
            self.assertFalse(tmp.exists())
            self.assertTrue(verify_zip_crc(dest))

    def test_garbage_rejected_and_dest_kept(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "chapter.lipi"
            _write_zip(dest, b"ORIGINAL-GOOD")
            before = dest.read_bytes()
            tmp = atomic_tmp_for(dest)
            tmp.write_bytes(b"PK\x03\x04garbage-not-a-zip" * 10)
            with self.assertRaises(zipfile.BadZipFile):
                atomic_replace_zip(tmp, dest)
            self.assertEqual(dest.read_bytes(), before)
            self.assertFalse(tmp.exists())

    def test_crc_corruption_rejected_and_dest_kept(self):
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "chapter.lipi"
            _write_zip(dest, b"ORIGINAL-GOOD")
            before = dest.read_bytes()
            tmp = atomic_tmp_for(dest)
            _write_zip(tmp, b"HELLO-CRC-PAYLOAD", stored=True)
            data = bytearray(tmp.read_bytes())
            pos = data.find(b"HELLO-CRC")
            self.assertGreater(pos, 0)
            data[pos] = ord("X")
            tmp.write_bytes(bytes(data))
            self.assertFalse(verify_zip_crc(tmp))
            with self.assertRaises(ValueError):
                atomic_replace_zip(tmp, dest)
            self.assertEqual(dest.read_bytes(), before)
            self.assertFalse(tmp.exists())

    def test_verify_zip_crc_garbage_raises(self):
        with tempfile.TemporaryDirectory() as td:
            bad = Path(td) / "bad.zip"
            bad.write_bytes(b"not a zip at all" * 20)
            with self.assertRaises(zipfile.BadZipFile):
                verify_zip_crc(bad)


if __name__ == "__main__":
    unittest.main()
