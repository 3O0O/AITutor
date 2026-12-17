"""Ask the single running coordinator for one debug allocation at the current source revision."""
import json
import os
from pathlib import Path
from inventory import P
from wave3_hash import code_hash


def main():
    assert os.uname().nodename == "<CLUSTER_HOST>"
    p=P/"logs/wave3-diagnostic-request.json"
    digest=code_hash()
    if p.is_file() and json.loads(p.read_bytes()).get("sha256")==digest:
        print(p.read_text())
        return
    tmp=p.with_name(f"{p.name}.{os.getpid()}.partial")
    data={"sha256":digest}
    tmp.write_text(json.dumps(data))
    tmp.replace(p)
    print("requested",digest)


if __name__=="__main__":
    main()
