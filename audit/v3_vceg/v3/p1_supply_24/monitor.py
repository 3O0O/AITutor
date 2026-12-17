import sqlite3,time
from inventory import HERE
def state():
    params='?mode=ro' if (HERE/'requests.sqlite3-wal').exists() else '?mode=ro&immutable=1'
    db=sqlite3.connect('file:'+str(HERE/'requests.sqlite3')+params,uri=True)
    try:
        return dict(completed=len(list((HERE/'checkpoints').glob('*.json'))),baselines=len(list((HERE/'baselines').glob('*.json'))),
                    judgments=len(list((HERE/'judgments').glob('*.json'))),calls=db.execute('select count(*) from attempts').fetchone()[0],
                    metered=db.execute('select sum(total_tokens) from attempts').fetchone()[0],
                    latest=db.execute('select logical_key,status from attempts order by id desc limit 1').fetchone())
    finally:
        db.close()
if __name__=='__main__':print(state())
