"""One immutable namespace for one authorized allocation."""
from common import *
from preflight import sources
import datetime
def seal():
    assert __debug__ and HERE==ROOT/'option1-code/wave1_v3b' and OUT==ROOT/'option1-runs/stage1_wave1_v3b'
    tests=read('summary/preflight.json')
    assert tests['remote'] and tests['passed'] and tests['tests']>=92 and tests['sources']==sources()
    assert not any(tests[k] for k in ('failed','errors','skips'))
    assert tests['admission_pin']==read('summary/design.json')['admission_pin']
    assert not any((OUT/path).exists() for path in ('started','job.id','submission','frozen.sha256','post.sha256','STOP'))
    for tree in (OUT,HERE):
        assert not tree.is_symlink()
        for p in tree.rglob('*'):
            assert not p.is_symlink() and p.name not in ('__pycache__','.DS_Store') and not p.name.startswith('._')
    required={'design.json','splits.json','layout.json','models.sha256','preflight.json'}
    assert {p.name for p in (OUT/'summary').iterdir()}==required
    post={HERE/n for n in ('finalize.sh','analyze.py','review.py','retrieve.py','report.py','metrics.py')}
    frozen=set(HERE.iterdir())-post
    for folder in ('summary','public','sealed','inputs'):
        entries=[p for p in (OUT/folder).rglob('*') if p.is_file()]
        assert entries
        frozen.update(entries)
    for stem,group in [('frozen',frozen),('post',post)]:
        lines=''.join(f'{digest(f.read_bytes())}  {f.relative_to(ROOT)}\n' for f in sorted(group))
        with (OUT/(stem+'.sha256')).open('x') as fp:fp.write(lines)
        print(stem,len(group),digest(lines))
if __name__=='__main__':seal()

