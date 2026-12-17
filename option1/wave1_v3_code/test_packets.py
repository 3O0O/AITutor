"""In-memory end-to-end packet, transfer and rejection cases. No real experiment data."""
import io
import json
import tarfile
import unittest
from unittest.mock import patch

from common import digest,VARS
import review as r
import retrieve as t


TICK=chr(96)
TEXT='Option I and D0.\n## Pair 02\n'+TICK*5+'md\n'+TICK*3+'\n## Family 64\n~~~\n'+TICK*8


def packets():
    files={}
    def emit(name,body,keys):
        files['packets/'+name+'.md']=body
        files['packets/sealed_keys/'+name+'.json']=keys
    public=[dict(problem='Look at this.',turns=[dict(speaker='learner',text=TEXT+str(i))])
            for i in range(360)]
    by={f:{v:3*f+j for j,v in enumerate(VARS)} for f in range(120)}
    answers={a:[dict(plan={'move':'Repair','arm':a},reply=TEXT) for _ in public] for a in ('L0','D0')}
    pairs=[dict(messages=[dict(role='user',content=TEXT)]) for _ in range(64)]
    outputs=[dict(I=TEXT,II=TEXT) for _ in pairs]
    blind=dict(families=list(range(32)),mech_sides=[0,1]*16,
               interface_order=list(reversed(range(64))),interface_sides=[1,0]*32)
    with patch.object(r,'emit',emit):
        r.build('42',public,by,answers,blind,pairs,outputs)
    return files


def archive(files):
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:') as tar:
        for name,body in files.items():
            entry=tarfile.TarInfo(name)
            entry.size=len(body)
            tar.addfile(entry,io.BytesIO(body))
    return buf.getvalue()


def manifest(files):
    return ''.join(digest(v)+'  '+k+'\n' for k,v in files.items()).encode()


def receipts(status):
    sources=[t.HERE/'engine.py',t.HERE/'review.py']
    frozen,post=[manifest({t.CODE_PREFIX+p.name:p.read_bytes()}) for p in sources]
    files={'summary/job.id':b'42\n','summary/verified.json':json.dumps(dict(job='42',status=status)).encode(),
           'summary/frozen.sha256':frozen,'summary/post.sha256':post,
           'summary/accounting.psv':b'42|screen|COMPLETED|0:0|3\n42.batch|batch|COMPLETED|0:0|3\n'}
    if status=='complete':files.update(packets())
    return files,dict(job='42',frozen_sha256=digest(frozen),post_sha256=digest(post))


class Packets(unittest.TestCase):
    def test_roundtrip_nested_heading_and_natural_arm_words(self):
        files,sub=receipts('complete')
        expected=t.validate_transfer(manifest(files))
        self.assertEqual(t.verify(t.unpack(archive(files),expected),sub),'complete')
        for name in r.HEADERS:
            doc=files['packets/'+name+'.md'].decode()
            self.assertIn(TEXT,doc)
            self.assertNotIn('"arm"',doc)
            self.assertNotIn('## Family 64',list(r.outside_fences(doc)))

    def test_fence_lengths_and_nested_types(self):
        test='## Pair 01\n'+TICK*6+'md\n'+TICK*5+'\n## Family 11\n'+TICK*7+'\n~~~\n## Pair 42\n~~~~\n## Pair 02'
        self.assertEqual(list(r.outside_fences(test)),['## Pair 01','## Pair 02'])
        with self.assertRaises(ValueError):list(r.outside_fences('~~~~\n~~~'))

    def test_strict_headers_and_arms(self):
        lines=[f'## Family {i:02d}' for i in range(1,33)]
        for altered in [lines[1:],lines[::-1],lines+lines[:1],lines+['## Pair 33'],
                        lines+['  ## Family 33'],lines+['## Family 33 '],lines+['## extra']]:
            with self.assertRaises(ValueError):r.validate_metadata(r.MECH,'\n'.join(altered))
        for arm in ('L0','D0','Raw-Q','Option I','Option II'):
            with self.assertRaises(ValueError):r.validate_metadata(r.MECH,'\n'.join(lines+['### '+arm]))
            self.assertEqual(len(r.validate_metadata(r.MECH,'\n'.join(lines+[r.block(arm)]))),32)

    def test_key_hash_and_roster(self):
        files,sub=receipts('complete')
        key='packets/sealed_keys/'+r.MECH+'.json'
        text='packets/'+r.MECH+'.md'
        obj=json.loads(files[key])
        with self.assertRaises(ValueError):t.verify({**files,text:files[text]+b'\n'},sub)
        obj['keys'].reverse()
        with self.assertRaises(ValueError):t.verify({**files,key:json.dumps(obj).encode()},sub)
        obj['keys'].reverse()
        obj['keys'][1]['rows']=obj['keys'][0]['rows']
        with self.assertRaises(ValueError):t.verify({**files,key:json.dumps(obj).encode()},sub)

    def test_gate_rejection_has_no_packets(self):
        files,sub=receipts('rejected')
        self.assertEqual(t.verify(files,sub),'rejected')
        with self.assertRaises(ValueError):t.verify({**files,**packets()},sub)
        with self.assertRaises(ValueError):t.verify({**files,'summary/verified.json':b'{"job":"42","status":"complete"}'},sub)

    def test_manifest_paths_and_digest(self):
        files,sub=receipts('rejected')
        for bad in ('../file','summary/../../sealed/x.json','summary/submission.json','summary/local_preflight.json',
                    'raw/prefix.json','summary/transfer.sha256','packets/secret.md','packets/sealed_keys/unexpected.json'):
            with self.assertRaises(ValueError):t.validate_transfer(manifest({**files,bad:b'x'}))
        with self.assertRaises(ValueError):t.unpack(archive({**files,'summary/job.id':b'43'}),t.parse(manifest(files)))
        with self.assertRaises(ValueError):t.verify(files,{**sub,'post_sha256':'0'*64})

    def test_source_pin_and_accounting(self):
        files,sub=receipts('rejected')
        wrong=manifest({t.CODE_PREFIX+'engine.py':b'wrong source'})
        with self.assertRaises(ValueError):
            t.verify({**files,'summary/frozen.sha256':wrong},{**sub,'frozen_sha256':digest(wrong)})
        for role in ('42','42.batch'):
            name='summary/accounting.psv'
            a=files[name].replace((role+'|').encode(),b'43|')
            with self.assertRaises(ValueError):t.verify({**files,name:a},sub)

