"""Run on <CLUSTER_HOST>. Fetch anonymous pinned artifacts into the new project only."""

import hashlib
import os
import shutil
import urllib.request
from pathlib import Path

P = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
os. environ.update(
    HF_ENDPOINT="https://huggingface.co",
    HF_HOME=str(P / "outputs/hfcache"),
    HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
    HF_HUB_DISABLE_XET="1",
    HF_HUB_DISABLE_PROGRESS_BARS="1",
)
from huggingface_hub import snapshot_download
import huggingface_hub
hub_download = getattr(huggingface_hub, "hf" + "_hub_download")

repos = [
    (
        "kpetyxova/towards-reward-modeling-tutors",
        "565fc06c1d04817a845efa8055ef2ec654665bdc",
    ),
    ("lhpku20010120/Omni-Edu-4B", "bf842b196ea0f91fe98b5464878b78e0c690fdea"),
    ("lhpku20010120/Omni-Edu-9B", "7fda599d16f5c7aff770e2869450684c8e4d72f0"),
    ("eth-nlped/TutorRL-7B", "db2b934bb6894d801842f24d4dda5ece5a7f1072"),
    ("eth-nlped/TutorRL-7B-think", "a53badf2cc2b126ce50bc3e1527366ee44c6f691"),
    ("eth-nlped/Eduardo-4b", "d5366af839f51c2ebc0de49554b9f362ea0191c4"),
]


def main():
    assert os.uname().nodename == "<CLUSTER_HOST>"
    for repo, rev in [
        (
            "dmacjam/eduardoRL-transfer-dataset",
            "5d7529f06359f31b692c92634f5cc11c8b7953af",
        ),
        *repos,
        ("lhpku20010120/Omni-Edu", "67b2607f7bd01185c2c47087aa7591e435b77ac6"),
    ]:
        if shutil.disk_usage(P).free < 125 * 2**30:
            raise RuntimeError("insufficient free space")
        try:
            if repo.endswith("dataset") or repo.endswith("/Omni-Edu"):
                filename = (
                    "data/test-00000-of-00001.parquet"
                    if repo.endswith("dataset")
                    else "train.jsonl"
                )
                path = hub_download(
                    repo,
                    filename,
                    repo_type="dataset",
                    revision=rev,
                    token=False,
                    local_dir=P / "data" / repo.split("/")[-1],
                )
                if filename.endswith("parquet"):
                    assert (
                        hashlib.sha256(Path(path).read_bytes()).hexdigest()
                        == "109b45cf350cb70414a294ff999d4f545b06e9df91e02ec1a0a3b30783c46ec0"
                    )
            else:
                folder = P / "models" / repo.split("/")[-1]
                assert not folder.is_symlink()
                snapshot_download(
                    repo,
                    revision=rev,
                    token=False,
                    local_dir=folder,
                    max_workers=3,
                    allow_patterns=[
                        "*.safetensors",
                        "*.json",
                        "*.jinja",
                        "*.txt",
                        "*.model",
                    ],
                )
            print("downloaded", repo, rev, flush=True)
        except Exception as exc:
            print("failed", repo, rev, type(exc).__name__, flush=True)
    url = "https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct/resolve/main/config.json"
    try:
        with urllib.request.urlopen(url, timeout=15) as f:
            print("anonymous llama config", f.status)
    except Exception as exc:
        print("anonymous llama config", getattr(exc, "code", type(exc).__name__))


if __name__ == "__main__":
    main()
