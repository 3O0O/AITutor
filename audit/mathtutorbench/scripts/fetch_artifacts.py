"""Fetch pinned public data, verify Hub blob IDs, and decode the five benchmark splits."""
import argparse
import concurrent.futures
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCES = {
    "stepverify": ("datasets", "eth-nlped/stepverify", "c80445dd89bb21fab744d6284ea28a2e0cf5791b"),
    "gsm8k": ("datasets", "openai/gsm8k", "740312add88f781978c0658806c59bc2815b9866"),
    "rm-data": ("datasets", "dmacjam/pedagogical-rewardmodel-data", "d9dc0c40bf26f417e5eb1ab87d997d48364d1f78"),
    "rm": ("models", "eth-nlped/Qwen2.5-1.5B-pedagogical-rewardmodel", "b1cf3e323398713e10ed88a4dbfa27f4a8f3b8dc"),
    "pilot-model": ("models", "Qwen/Qwen2.5-Math-7B-Instruct", "ef9926d75ab1d54532f6a30dd5e760355eb9aa4d"),
}
PAPER = "https://aclanthology.org/2025.emnlp-main.11.pdf"


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def fetch(url):
    return subprocess.check_output(["curl", "-fsSL", "--retry", "3", "--max-time", "120", url])


def read_or_fetch(path, url, offline):
    if path.is_file():
        return path.read_bytes()
    if offline:
        raise FileNotFoundError(path)
    data = fetch(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(key, offline):
    kind, repo, rev = SOURCES[key]
    directory = DATA / key
    api_url = f"https://huggingface.co/api/{kind}/{repo}/revision/{rev}?blobs=true"
    metadata = json.loads(read_or_fetch(directory / "hub.json", api_url, offline))
    assert metadata["sha"] == rev and metadata["id"] == repo
    base = f"https://huggingface.co/{'datasets/' if kind == 'datasets' else ''}{repo}"
    manifest = {"repo": repo, "revision": rev, "url": base, "metadata_url": api_url,
                "gated": metadata["gated"], "private": metadata["private"],
                "card_license": metadata.get("cardData", {}).get("license"), "files": []}
    if kind == "models":
        tensors = metadata["safetensors"]
        manifest["parameters"] = tensors
        manifest["stored_weight_shard_bytes"] = sum(f["size"] for f in metadata["siblings"]
                                                   if f["rfilename"].endswith(".safetensors"))
        manifest["bf16_weight_only_gib"] = tensors["total"] * 2 / 2**30
    # Include historical RM parquet aliases in the inventory, even outside the card's split map.
    for item in metadata["siblings"]:
        name = item["rfilename"]
        if name.startswith(".") or name == "eval.yaml":
            continue
        url = f"{base}/resolve/{rev}/{name}"
        entry = {"path": name, "bytes": item["size"], "url": url}
        model_metadata = {"README.md", "config.json", "model.safetensors.index.json", "tokenizer.json", "tokenizer_config.json"}
        if kind == "models" and name not in model_metadata:
            entry["downloaded"] = False
            if "lfs" in item:
                entry["hub_sha256"] = item["lfs"]["sha256"]
        else:
            buf = read_or_fetch(directory / name, url, offline)
            digest = sha(buf)
            assert len(buf) == item["size"], name
            if "lfs" in item:
                assert digest == item["lfs"]["sha256"], name
            else:
                header = f"blob {len(buf)}\0".encode()
                assert hashlib.sha1(header + buf).hexdigest() == item["blobId"], name
            entry.update(downloaded=True, sha256=digest)
        manifest["files"].append(entry)
    return manifest


def main():
    import pyarrow.parquet as pq
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Use downloaded snapshots and verify all bytes.")
    args = parser.parse_args()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        sources = dict(zip(SOURCES, pool.map(lambda key: snapshot(key, args.offline), SOURCES)))
    decoded = DATA / "decoded"
    decoded.mkdir(exist_ok=True)
    for prefix, rows in [("stepverify-default-train", json.loads((DATA / "stepverify/stepverify.json").read_bytes()))] + [
        (f"gsm8k-{config}-{split}", pq.read_table(DATA / f"gsm8k/{config}/{split}-00000-of-00001.parquet").to_pylist())
        for config in ("main", "socratic") for split in ("train", "test")
    ]:
        with (decoded / f"{prefix}.jsonl").open("w") as out:
            for row in rows:
                out.write(json.dumps(row, separators=(",", ":"), ensure_ascii=False) + "\n")
    paper = read_or_fetch(DATA / "2025.emnlp-main.11.pdf", PAPER, args.offline)
    assert sha(paper) == "4704f6d35a09d7c1b93340a741ef51ef25ac8e499b5605ab1dbd49359b2f600b"
    upstream = ROOT.parents[1] / "third_party/MathTutorBench"
    rev = subprocess.check_output(["git", "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    assert rev == "6faed173ec2bef55cb899b2a3e0f93982f9cb176"
    dialog_sources = {}
    for path in sorted((upstream / "datasets").glob("*.json")):
        buf = path.read_bytes()
        tracked = subprocess.check_output(["git", "-C", str(upstream), "show", "HEAD:datasets/" + path.name])
        assert buf == tracked
        dialog_sources[path.name] = {"bytes": len(buf), "sha256": sha(buf)}
    dump(DATA / "sources.json", {"paper": {"url": PAPER, "bytes": len(paper), "sha256": sha(paper)},
        "git": {"url": subprocess.check_output(["git", "-C", str(upstream), "remote", "get-url", "origin"], text=True).strip(),
                "revision": rev, "files": dialog_sources}, "hub": sources})
    print("Verified Git and Hub snapshots and decoded five benchmark source splits.")


if __name__ == "__main__":
    main()
