from pathlib import Path
import os, hashlib, json
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
def snapshot():
    records = {}
    for base, dirs, files in os.walk(ROOT):
        if Path(base) == HERE.parent:
            dirs.remove(HERE.name)
        for name in files:
            p = Path(base)/name
            s = p.lstat()
            records[str(p.relative_to(ROOT))] = (s.st_size, s.st_mtime_ns, s.st_ino)
    return records
if __name__ == '__main__':
    with (HERE/'outside_before.json').open('x') as f:
        json.dump(snapshot(), f, sort_keys=True)
