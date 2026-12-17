"""Runtime closure and scheduler contracts for an isolated CPU-only smoke test."""
import ast
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import json

from .release import MODULE, SCRIPTS, payload
from .wave3_hash import code_hash


def test_sealed_runtime_in_empty_directory(tmp_path):
    build, bundle = payload()
    assert build == hashlib.sha256(bundle["SHA256SUMS"]).hexdigest()
    for name, data in bundle.items():
        assert not name.startswith("/") and ".." not in Path(name).parts
        assert Path(name).suffix in {"", ".json", ".py", ".sh", ".sbatch"}
        assert "wave17_candidate" not in name and "fixtures/" not in name and "development" not in name
        path = tmp_path/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if name.endswith(".py"):
            ast.parse(data, feature_version=(3,10))
        if name in SCRIPTS:
            subprocess.run(["bash", "-n", name], cwd=tmp_path, check=True)
        if name.endswith(".sbatch"):
            short = name in {"wave18_canary16.sbatch", "wave18_pilot_score.sbatch"}
            expected_time = b"00:15:00" if short else b"00:55:00"
            assert [s for s in data.splitlines() if s.startswith(b"#SBATCH --time")] == [
                b"#SBATCH --time=" + expected_time]
            assert all(option in data for option in (b"--partition=gpu",
                b"--gres=gpu:nvidia_h100_80gb_hbm3:1"))
    program = f"""
from {MODULE} import pilot128, manifest, port, pilot_rm, wave3_hash
from {MODULE} import open_domain, open_domain_screen, open_python_wire, open_decision
from {MODULE} import roundtrip_audit, cross_paradigm_align
from {MODULE}.wave11_alignment import compile_math_pair
import json
assert wave3_hash.code_hash() == '{code_hash()}'
assert len(manifest.load_manifest()['rows']) == 128
assert len(pilot128.canary_keys()) == 16
assert set(open_domain.STAGES) == {{'spec', 'lower', 'python', 'back', 'judge'}}
assert port.dependencies().FULL
wire = dict(reason='test',mode='equations',variables=[dict(name='x',domain='real',lb=None,ub=None)],
            constraints=['3*x + 5 == 26'],requested=['x'],objective=dict(kind='exact',expr=None))
pair = compile_math_pair(lambda *_:wire,'target','If 3x + 5 = 26, what is x?')
assert pair['alignment']['status']=='VERIFIED',pair['alignment']
assert len(port.target_paths(pair,'If 3x + 5 = 26, what is x?')) >= 2
"""
    env = dict(os. environ, PYTHONPATH=str(tmp_path/"src"), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-B", "-c", program], cwd=tmp_path, env=env,
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr


def test_queue_script_has_only_one_submit_and_no_legacy_control():
    _, files = payload()
    script = files["submit.sh"].decode()
    assert script.count("sbatch --parsable") == 1 and "count>=3" in script
    assert all(token not in script for token in ("scancel","advance.py","logs/dispatch","scontrol"))
    assert script.index("squeue ") < script.index("count>=3") < script.index("sbatch --parsable")
