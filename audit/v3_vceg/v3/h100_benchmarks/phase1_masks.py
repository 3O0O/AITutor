"""Read the pinned Native RM overlap frames without opening the original fixtures.

overlap.py compares stems and contiguous (role, text) turns after NFKC,
case folding and whitespace normalization. dual_summary.py shares frames
across tasks by difficulty and index, except for the scaffolding replay.
Apply these flags to the actual committed keys for both reward models.
They give no guarantee about overlap with LREC training data.
"""

from collections import Counter
import hashlib
import json
from pathlib import Path


SOURCE = Path(__file__).with_name("mtb_overlap.json")
SOURCE_SHA256 = "e1979224483f69a38d544ce6cef0c920e1ee1df0b50155b5732ae2d70f2b9b8b"
DEFINITIONS = {
    "complete_excluded": "No contiguous match of all turns, including the stored teacher, under the same normalized stem in Native RM training.",
    "prefix_excluded": "No contiguous match of the visible turns before the stored teacher under the same normalized stem in Native RM training.",
    "known_unseen": "The normalized stem is nonempty and absent from the Native RM training stems.",
    "missing_stem": "The normalized question is empty.",
    "replay_178": "The original 200 scaffolding replay keys after excluding 22 complete dialogue matches. Only committed members contribute.",
}


def load_masks(path=SOURCE):
    """Return flags for each exact task/index key, including the hard variants."""
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("MTB overlap source digest differs from the Phase I snapshot")
    frames = json.loads(data)
    expected = {
        f"scaffolding_generation{suffix}/{i}"
        for suffix, size in (("", 1150), ("_hard", 327))
        for i in range(size)
    }
    if frames.keys() != expected:
        raise ValueError("MTB overlap key set mismatch")
    counts = Counter()
    out = {}
    for key, flags in frames.items():
        if flags.keys() != DEFINITIONS.keys() or any(type(v) is not bool for v in flags.values()):
            raise ValueError(f"Invalid overlap flags for {key}")
        counts.update(flags)
        out[key] = flags
        twin = key.replace("scaffolding_generation", "pedagogy_following")
        out[twin] = dict(flags, replay_178=False)
    if counts != Counter(complete_excluded=987, prefix_excluded=795, known_unseen=139,
                         missing_stem=210, replay_178=178):
        raise ValueError("Unexpected overlap totals in the full scaffolding frame")
    return out
