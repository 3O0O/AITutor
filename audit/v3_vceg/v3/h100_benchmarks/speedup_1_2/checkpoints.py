"""Read the five quiescent project databases without SQLite locks or sidecars."""
from pathlib import Path
import json, sqlite3, hashlib, contextlib

root = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
assert Path.cwd() == root
q = "Qwen2.5-7B-Instruct"
ed = root/"outputs/eduardo"/q/"d34ba3f1c2a14b51e6564e967b6acb4abef8c24c74be201d3f6ede72896ed65b"
lt = root/"outputs/lt-comparators"/q/"530a3f87a52ddb52c6897a88854357d83ff821652631155420cedb89f4daff35-6a4627575d93"
mtb = root/"outputs/mtb"/q/"controllers"
hashes={}
def query(path,sql):
    assert path.is_file() and path.resolve()==path
    for ext in ("-wal","-journal"):
        assert not Path(str(path)+ext).exists()
    hashes[str(path.relative_to(root))]=hashlib.sha256(path.read_bytes()).hexdigest()
    with contextlib.closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
        return db.execute(sql).fetchall()
attempts=query(ed/"attempts.sqlite","select idx,kind,draw from attempts")
indices={r[0] for r in attempts}
assert set(attempts)=={(i,k,d) for i in indices for k in ("same","transfer") for d in range(16)}
assert len(attempts)==32*len(indices)
grades=query(ed/"grade-cache.sqlite","select count(*) from grades")[0][0]
assert grades==len(json.loads((ed/"cell-rates.json").read_bytes()))==2*len(indices)
traj=query(root/"outputs/eduardo/rollouts"/q/"Eduardo-4b/trajectories.sqlite","select count(*) from trajectories")[0][0]
assert traj==494
receipts=query(lt/"receipts.sqlite","select key,data from receipts")
assert len({k for k,_ in receipts})==len(receipts)
assert all(set(json.loads(data)["texts"])=={"r","u","CLEAR-Mem","PLCD","RegulaTutor"} for _,data in receipts)
for arm in ("r","u","CLEAR-Mem","PLCD","RegulaTutor"):
    assert json.loads((lt/arm/"objective-metrics.json").read_bytes())["gold"]["committed"]==len(receipts)
rows=query(mtb/"receipts.sqlite","select rowid from receipts order by rowid")
assert [n for n, in rows]==list(range(1,920))
print(json.dumps(dict(lt_bundles=len(receipts),lt_texts=5*len(receipts),eduardo_indices=len(indices),
  attempts=len(attempts),grades=grades,trajectories=traj,mtb=len(rows),sha256=hashes),indent=2))
