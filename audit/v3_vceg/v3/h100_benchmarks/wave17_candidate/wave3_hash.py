import hashlib
from pathlib import Path

FILES = (
    "port.py", "english_edit.py", "port_grammar.py", "controls.py", "rollout.py",
    "wave3_diagnostic.py", "run.py", "history.py", "tasks.py", "wave3_hash.py",
    "eduardo.py", "wave5_wire.py", "wave5_cohort.py", "wave7_grounding.py", "wave9_compiler.py","wave11_ir.py","wave11_alignment.py","wave11_decision.py","wave10_grouping.py","wave12_literals.py","wave12_grounding.py","wave13_tex.py","wave14_slots.py","wave15_targets.py","wave15_coordinates.py","wave15_scope.py","wave17_grounding.py",
)


def code_hash():
    digest = hashlib.sha256()
    for name in FILES:
        digest.update(Path(__file__).with_name(name).read_bytes())
    return digest.hexdigest()
