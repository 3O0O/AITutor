"""Check Phase I frame membership independently of receipt order."""

import pytest

from phase1_masks import DEFINITIONS, SOURCE, load_masks


def test_exact_mtb_frame_counts_and_replay_scope():
    masks = load_masks()
    assert len(masks) == 2954
    for task in ("scaffolding_generation", "pedagogy_following"):
        rows = [v for k, v in masks.items() if k.startswith(task)]
        assert len(rows) == 1477
        assert sum(v["replay_178"] for v in rows) == (178 if task.startswith("scaffolding") else 0)
        assert all(v["complete_excluded"] for v in rows if v["replay_178"])
        assert all(not v["missing_stem"] for v in rows if v["known_unseen"])
    for suffix, n in (("", 1150), ("_hard", 327)):
        for i in range(n):
            source = masks[f"scaffolding_generation{suffix}/{i}"]
            paired = masks[f"pedagogy_following{suffix}/{i}"]
            assert source.keys() == paired.keys() == DEFINITIONS.keys()
            assert paired == dict(source, replay_178=False)


def test_changed_mask_rejected_even_with_same_totals(tmp_path):
    data = SOURCE.read_bytes()
    stale = tmp_path / SOURCE.name
    a, b = b'"scaffolding_generation/0"', b'"scaffolding_generation/100"'
    stale.write_bytes(data.replace(a, b'"temp"').replace(b, a).replace(b'"temp"', b))
    with pytest.raises(ValueError, match="digest"):
        load_masks(stale)
