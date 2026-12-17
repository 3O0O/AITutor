"""Hash committed SQLite row prefixes in insertion order without changing the databases."""
import argparse
from datetime import datetime
import hashlib
import json
import os
import sqlite3
from inventory import P

OUT=P/"outputs"
MANIFEST=OUT/"wave3-start-prefixes.json"
TABLES={"results","trajectories","scores","attempts","receipts"}


def digest(db, table, n):
    h=hashlib.sha256()
    rows=0
    for row in db.execute("select * from "+table+" order by rowid limit ?",(n,)):
        packet=json.dumps(row,separators=(",",":"),ensure_ascii=False).encode()
        h.update(len(packet).to_bytes(8,"big"))
        h.update(packet)
        rows+=1
    if rows!=n:
        raise ValueError(f"lost rows in {table}")
    return h.hexdigest()


def verify(create=False):
    if create and MANIFEST.exists():
        raise FileExistsError(MANIFEST)
    ref={} if create else json.loads(MANIFEST.read_bytes())["prefixes"]
    result={}
    paths=(f.relative_to(OUT).as_posix() for scope in ("mtb","lt","eduardo") for f in (OUT/scope).rglob("*.sqlite")) if create else sorted(ref)
    for name in paths:
        with sqlite3.connect((OUT/name).as_uri()+"?mode=ro",uri=True,timeout=30) as db:
            db.execute("begin")
            tables={t for t, in db.execute("select name from sqlite_master where type='table'")} & TABLES if create else set(ref[name])
            for t in sorted(tables):
                assert t in TABLES
                n=db.execute("select count(*) from "+t).fetchone()[0] if create else ref[name][t]["count"]
                record={"count":n,"sha256":digest(db,t,n)}
                if not create and record != ref[name][t]:
                    raise ValueError("changed prefix: "+name+"/"+t)
                result.setdefault(name,{})[t]=record
    if create:
        tmp=MANIFEST.with_suffix(f".{os.getpid()}.partial")
        tmp.write_text(json.dumps(dict(as_of=datetime.now().astimezone().isoformat(),prefixes=result),indent=2))
        os.link(tmp,MANIFEST)
        tmp.unlink()
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--snapshot",action="store_true")
    r=verify(parser.parse_args().snapshot)
    print("verified",len(r),"databases",sum(t["count"] for v in r.values() for t in v.values()),"committed rows")
