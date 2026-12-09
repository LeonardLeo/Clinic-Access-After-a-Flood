import hashlib,tempfile,unittest
from pathlib import Path
from clinic_access.verify_sources import lock_files

class SourceLockTests(unittest.TestCase):
    def test_lock_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/"input.csv";p.write_bytes(b"test")
            lock={"sha256":{"input.csv":hashlib.sha256(b"test").hexdigest()}}
            self.assertEqual(len(lock_files(root,lock)),1)
            p.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"Snapshot drift"):lock_files(root,lock)
    def test_lock_rejects_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"Missing locked source"):lock_files(Path(d),{"sha256":{"input.csv":"x"}})
