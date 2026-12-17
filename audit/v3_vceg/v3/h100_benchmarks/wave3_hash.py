import hashlib
from pathlib import Path


def code_hash():
    h=hashlib.sha256()
    for name in ("port.py","english_edit.py","port_grammar.py","controls.py","rollout.py","wave3_diagnostic.py","run.py","history.py","tasks.py","wave3_hash.py"):
        h.update((Path(__file__).parent/name).read_bytes())
    return h.hexdigest()
