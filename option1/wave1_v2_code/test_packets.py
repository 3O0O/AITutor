"""In-memory packet writer, archive and reader round-trip. No cluster or real output files."""
import io
import json
import tarfile
import unittest
from unittest.mock import patch
import retrieve
import review


def fixture():
    prose = ("Option I asks for D0, D1, L0, and L1.\n## Pair 09\n## Family 32\n"+
             chr(96)*4+"\n~~~~~~\n## arbitrary heading\n"+chr(96)*3+"\n~~~\nDone.")
    blind = dict(families=list(range(32)), mech_sides=[0,1]*16,
                 interface_order=list(reversed(range(64))), interface_sides=[1,0]*32)
    step = dict(id="K", required="true", operation="sum", operand="5,3")
    other = dict(id="T", required="square")
    base = dict(problem="compute", steps=[step,other], impasse=True, events=[dict(id="E1",text=prose)])
    edit = dict(base, steps=[other,dict(step,required="false")])
    sham = dict(base, steps=[other,step])
    public = [base,edit,sham]*32
    by = {i:dict(original=3*i,edit=3*i+1,sham=3*i+2) for i in range(32)}
    mech = {a:[dict(plan="E1",reply=prose)]*96 for a in ("L0","D0")}
    prefix = [dict(messages=[dict(role="system",content=prose)])]*64
    pair = [dict(I=dict(text=prose),II=dict(text="Option II!\n### nested heading"))]*64
    files = {}
    def write(name, lines, keys):
        body, key = review.pack(name, lines, keys, "42")
        files["packets/"+name+".md"] = body
        files["packets/sealed_keys/"+name+".json"] = key
    with patch.object(review,"write",side_effect=write):
        review.mechanism(public,by,mech,blind)
        review.interface(prefix,pair,blind)
    return files


class PacketTests(unittest.TestCase):
    def test_roundtrip_arbitrary_tutor_prose(self):
        files = fixture()
        packet = files["packets/mechanism_32fam_blind.md"]
        self.assertIn(b'"impasse": true',packet)
        self.assertIn(b'["steps", "K", "required", "true", "false"]',packet)
        self.assertNotIn(b'["steps", "T"',packet)
        self.assertIn(b"~~~~~~~\nOption I asks for D0",packet)
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream,mode="w") as archive:
            for name,data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info,io.BytesIO(data))
        unpacked = retrieve.unpack(stream.getvalue(), {k:review.sha(v) for k,v in files.items()})
        self.assertEqual(unpacked,files)
        retrieve.verify_packets(unpacked,"42")

    def test_nested_fences(self):
        t = chr(96)
        text = ("## Pair 01\n"+t*5+"markdown\n"+t*3+"\n## Pair 05\n~~~\n"+t*6+
                "\n  ~~~~\n  ~~~\n## Family 01\n  ~~~~~\n## Pair 02")
        self.assertEqual(list(review.outside_fences(text)),["## Pair 01","## Pair 02"])
        with self.assertRaises(ValueError):
            list(review.outside_fences("~~~~\n### Epilogue\n~~~"))

    def test_order_duplicate_and_invalid_headers(self):
        header = [f"## Family {i:02d}" for i in range(1,33)]
        for bad in [header[:-1],header[::-1],header+header[:1],header+["## Pair 04"],
                    header+["## Test case"],header+[" ## Family 32"],header+["## Family 32 "]]:
            with self.assertRaises(ValueError):
                review.validate_metadata("mechanism_32fam_blind","\n".join(bad))

    def test_generated_arm_metadata_is_rejected(self):
        header = "\n".join(f"## Pair {i:02d}" for i in range(1,65))
        for bad in ["L0","D0","L1","D1","Option I","Option II"]:
            with self.assertRaises(ValueError):
                review.validate_metadata("interface_64pairs_blind", header+"\n### "+bad)
            review.validate_metadata("interface_64pairs_blind",header+review.block(bad))

    def test_sealed_hash_and_order(self):
        files = fixture()
        with self.assertRaises(ValueError):
            retrieve.verify_packets(files,"43")
        md = "packets/interface_64pairs_blind.md"
        with self.assertRaises(ValueError):
            retrieve.verify_packets({**files,md:files[md]+b"x"},"42")
        key = "packets/sealed_keys/interface_64pairs_blind.json"
        obj = json.loads(files[key])
        obj["keys"].reverse()
        with self.assertRaises(ValueError):
            retrieve.verify_packets({**files,key:json.dumps(obj).encode()},"42")

    def test_transfer_allowlist(self):
        for unsafe in ("../foo", "summary/../sealed/a.json","summary/submission.json",
                       "raw/interface.json", "packets/sealed_keys/extra.json","packets/x.md"):
            with self.assertRaises(ValueError):
                retrieve.local(unsafe)
        for good in ("summary/job.id","summary/transfer.sha256","summary/operations.json"):
            self.assertEqual(retrieve.local(good).parent, retrieve.SUMMARY)


if __name__ == "__main__":
    unittest.main()
