"""Run locally from project root. The manifests contain locators only."""
from pathlib import Path
import re
import hashlib
import json

BASE = Path("audit/v3_vceg")
LONG = BASE / "OPTION1_LONG_HORIZON_ERROR_ANALYSIS_AND_BLUEPRINTS.md"
SHORT = BASE / "OPTION1_UNIFIED_CONSENSUS_BLUEPRINT.md"
memo, unified = [path.read_text() for path in (LONG, SHORT)]
casebook = memo.split("## 3. LongTutor casebook")[1].split("## 4. EduardoRL")[0]
focal, controls = {}, {}
no_target = set()
for line in casebook.splitlines():
    if not line.startswith("|[样本错例核查]|"):
        continue
    fields = line.split("|")
    uid, qid = re.match(r"(\d+) · (\d+) ·", fields[2]).groups()
    assert uid not in focal
    focal[uid] = qid
    positive = re.match(r"(\d+) · (\d+) ", fields[-2])
    if positive:
        controls[positive[1]] = positive[2]
    else:
        auxiliary = re.match(r"(\d+) (?:HC|MR) ", fields[-2])
        if auxiliary:
            no_target.add(auxiliary[1])
assert (len(focal), len(controls), len(no_target)) == (42, 20, 3)
# Nested contrast in the T3 table, item 784 discussion, and PLCD note.
quoted_uids = {"7550", "14728", "5179", "13958", "13781", "8140", "8791", "3033"}
# Round 2 contrasts, including the two specified in the task.
round2 = {"5179", "13958", "6647", "7732", "4908"}
# Includes named image-marker targets as well as all cited historical
# items (even when the text mentioned only a solved prerequisite).
context = set("""
449 1364 5812 782 5112 783 784 2293 2294 418
1101 1282 2675 2736 1350 448 2295 2286 1094 771 2997
2282 1531 4138 4294 4295 4296 765 760 3251 1960 404 2426 2287
2285 260 780 2423 4145 2379 1361 1210
""".split())
for u in quoted_uids | no_target | round2 - {"4908"}:
    assert re.search(r"(?<!\d)" + u + r"(?!\d)", memo + unified)
for u in focal.keys() & controls.keys():
    assert focal[u] == controls[u]
manifest = dict(
    sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (LONG, SHORT)},
    focal=focal, controls=controls, positive_uid_only=sorted(no_target),
    discussion_and_nested=sorted(quoted_uids), unified_and_user=sorted(round2),
    cited_items_and_precedents=sorted(context, key=int),
)
Path(__file__).with_name("lt_cpu_exclusions.json").write_text(json.dumps(manifest, indent=2) + "\n")
