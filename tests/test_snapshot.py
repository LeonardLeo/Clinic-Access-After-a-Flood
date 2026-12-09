import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from clinic_access.snapshot import pack,restore

class SnapshotTests(unittest.TestCase):
    def test_complete_archive_round_trip(self):
        # Use actual expected names without contacting an external source.
        from clinic_access.snapshot import MIRROR_FILES,MANIFESTS
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"source";target=Path(d)/"target"
            names=[*MIRROR_FILES,"data/raw/osm.json"]
            lock={"sha256":{}}
            for name in names+list(MANIFESTS):
                p=root/name;p.parent.mkdir(parents=True,exist_ok=True);raw=name.encode();p.write_bytes(raw)
                if name in names:lock["sha256"][name]=hashlib.sha256(raw).hexdigest()
            for base in (root,target):
                (base/"data").mkdir(parents=True,exist_ok=True);(base/"data/snapshot-lock.json").write_text(json.dumps(lock))
            archive=pack(root,Path(d)/"full.zip",True)
            restore(target,archive)
            for name in names: self.assertEqual((target/name).read_bytes(),(root/name).read_bytes())
    def test_restore_rejects_unexpected_member(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"data").mkdir();(root/"data/snapshot-lock.json").write_text('{"sha256":{}}')
            p=root/"bad.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../outside.txt","unsafe")
            with self.assertRaisesRegex(ValueError,"Unexpected snapshot members"):restore(root,p)
