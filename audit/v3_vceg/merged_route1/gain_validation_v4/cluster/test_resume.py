"""Local state-machine tests. No reads of credentials or access to the cluster."""
from pathlib import Path
from unittest.mock import patch,Mock
from tempfile import TemporaryDirectory
import json,sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import resume as r


class Recovery(unittest.TestCase):
    def test_pack(self):
        with patch.object(r.api,'ensure',side_effect=AssertionError):
            self.assertEqual(r.resume()['state'],'LOCAL_READY')

    def test_missing_session(self):
        sock=Mock()
        sock.is_socket.return_value=False
        with patch.object(r.api,'SOCKET',sock),patch.object(r.api,'ensure',side_effect=AssertionError):
            with self.assertRaises(ValueError):r.resume('status')

    def test_parse(self):
        self.assertEqual(r.status(['EXISTS','19;cn','19|COMPLETED|0:0']),('COMPLETE','19'))
        self.assertEqual(r.status(['EXISTS','19','19|RUNNING|0:0']),('ACTIVE','19'))
        self.assertEqual(r.status(['EXISTS','19']),('AWAITING_ACCOUNTING','19'))
        for lines in ([],['EXISTS','a'],['NEW','19'],['EXISTS','19','20|PENDING|0:0'],
                      ['EXISTS','19','19|FAILED|1:0'],['EXISTS','19','19|COMPLETED|1:0']):
            with self.assertRaises(ValueError):r.status(lines)

    def test_no_duplicate(self):
        with patch.object(r,'api') as api:
            api.bundle.return_value=(r.PIN,b'')
            api.check.side_effect=lambda cond,msg: None if cond else (_ for _ in ()).throw(ValueError(msg))
            api.inspect.side_effect=[['NEW'],['EXISTS','18','18|PENDING|0:0'],['EXISTS','18']]
            self.assertEqual(r.resume('resume')['job'],'18')
            self.assertEqual(r.resume('resume')['job'],'18')
            api.submit.assert_called_once()
            api.collect.assert_not_called()

    def test_missing_receipt(self):
        check=r.api.check
        with patch.object(r,'api') as api:
            api.bundle.return_value=(r.PIN,b'')
            api.check.side_effect=check
            api.inspect.side_effect=[['NEW'],['EXISTS']]
            with self.assertRaises(ValueError):r.resume('resume')
            api.submit.assert_called_once()

    def test_uncertain_collection(self):
        check=r.api.check
        with patch.object(r,'api') as api, patch.object(r,'validate_output') as verify:
            api.bundle.return_value=(r.PIN,b'')
            api.check.side_effect=check
            api.inspect.return_value=['EXISTS','21','21|COMPLETED|0:0']
            api.collect.return_value=None
            with self.assertRaises(ValueError):r.resume('resume')
            verify.assert_not_called()
            api.submit.assert_not_called()

    def test_output_integrity(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            obj={'decision':'test only','flags':['fixture']}
            data=json.dumps(obj).encode()
            receipt=dict(configuration_sha256='test',manifest_sha256='test')
            summary=dict(**receipt,job_id='123',items=192,draws=6144,
                         arms={k:{'draws':3072} for k in 'AB'},analysis_sha256=r.api.sha(data),
                         audit_decision=obj['decision'],audit_flags=obj['flags'])
            (p/'analysis.json').write_bytes(data)
            (p/'summary.json').write_text(json.dumps(summary))
            (p/'receipt.json').write_text(json.dumps(receipt))
            self.assertEqual(r.validate_output(p,'123'),obj)
            (p/'analysis.json').write_bytes(data+b' ')
            with self.assertRaises(ValueError):r.validate_output(p,'123')
if __name__=='__main__':unittest.main()
