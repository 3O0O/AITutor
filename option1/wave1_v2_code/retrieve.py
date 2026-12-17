"""Retrieve completed v2 summaries and arm-blinded packets using a pinned submission receipt."""
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

from review import HEADERS, check_keys, require, sha, validate_metadata

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT/"wave1_v2_code"
SUMMARY = ROOT/"wave1_v2_summary"
PACKETS = ROOT/"wave1_v2_packets"
SSH = ROOT.parent/"scripts/local_connection_adapter.sh"
REMOTE = "<CLUSTER_DATA_ROOT>/projects/acl-main-vceg/option1-runs/stage1_wave1_v2"
PUBLIC_FILES = {"packets/"+s+".md" for s in HEADERS}
KEY_FILES = {"packets/sealed_keys/"+s+".json" for s in HEADERS}
SAFE_NAME = re.compile(r"summary/(?:[a-zA-Z0-9_-]+\.(?:json|csv|psv|sha256)|job\.id)")


def local(name):
    if name in PUBLIC_FILES | KEY_FILES:
        return PACKETS/name.split("/",1)[1]
    require(SAFE_NAME.fullmatch(name) and name != "summary/submission.json", "Not an approved summary")
    return SUMMARY/name.split("/",1)[1]


def parse(data):
    items = {}
    for line in data.decode().splitlines():
        h, name = line.split("  ", 1)
        require(re.fullmatch("[0-9a-f]{64}", h) and name and name not in items, "Invalid checksum line")
        items[name] = h
    require(items, "Empty manifest")
    return items


def receipt():
    sub = json.loads((SUMMARY/"submission.json").read_bytes())
    require(re.fullmatch("[1-9][0-9]*", sub["job"]), "Invalid submission job")
    for k in ("frozen_sha256", "post_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", sub[k]), "Missing submission digest")
    return sub


def remote(command, job):
    cmd = ("set -eu; cd "+REMOTE+
           '; test "$(cat job.id)" = '+job+'; test "$(cat complete)" = '+job+
           '; test ! -e STOP; '+command)
    return subprocess.check_output([str(SSH), "exec", "slurm", "--", "bash", "-c", cmd])


def validate_transfer(manifest):
    expected = parse(manifest)
    needed = {"summary/job.id", "summary/verified.json", "summary/frozen.sha256",
              "summary/post.sha256", "summary/accounting.psv"} | PUBLIC_FILES | KEY_FILES
    require(needed <= set(expected), "Required receipt missing")
    require("summary/transfer.sha256" not in expected, "Self-referential manifest")
    for name in expected:
        local(name)
    return expected


def unpack(body, expected):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(body), mode="r:") as archive:
        for member in archive:
            require(member.isfile() and member.name in expected and member.name not in files,
                    "Unexpected, duplicate or non-regular archive member")
            files[member.name] = archive.extractfile(member).read()
    require({name: sha(data) for name,data in files.items()} == expected, "Transfer hash mismatch")
    return files


def verify_packets(files, job):
    for name in HEADERS:
        data = files["packets/"+name+".md"]
        key = json.loads(files["packets/sealed_keys/"+name+".json"])
        require(key["job"] == job and key["packet_sha256"] == sha(data), "Stale packet or key")
        numbers = validate_metadata(name, data.decode("utf-8"))
        check_keys(name, key["keys"], numbers)


def verify(files, sub):
    job = files["summary/job.id"].decode().strip()
    require(job == sub["job"], "Different Slurm allocation")
    require(json.loads(files["summary/verified.json"])["accounting"]["job"] == job,
            "Incorrect accounting job")
    rows = [line.split("|") for line in files["summary/accounting.psv"].decode().splitlines()]
    for role in (job, job+".batch"):
        require([row[2:4] for row in rows if row[0] == role] == [["COMPLETED","0:0"]],
                "Incomplete or duplicate accounting records")
    for stem in ("frozen", "post"):
        manifest = files["summary/"+stem+".sha256"]
        require(sha(manifest) == sub[stem+"_sha256"], "Submission manifest changed")
        for path, h in parse(manifest).items():
            # Never follow arbitrary paths named by a remote manifest.
            if "/option1-code/wave1_v2/" in "/"+path:
                source = CODE/Path(path).name
                require(source.is_file() and not source.is_symlink() and sha(source.read_bytes()) == h,
                        "Local source differs from submitted source")
            elif "/summary/" in path:
                require(sha(files["summary/"+Path(path).name]) == h, "Frozen summary changed")
    verify_packets(files, job)


def retrieve():
    sub = receipt()
    job = sub["job"]
    manifest = remote("cat summary/transfer.sha256", job)
    expected = validate_transfer(manifest)
    body = remote("tar -cf - "+" ".join(sorted(expected)), job)
    files = unpack(body, expected)
    verify(files, sub)
    files["summary/transfer.sha256"] = manifest
    os.umask(0o077)
    for name,data in files.items():
        path = local(name)
        require(not path.is_symlink() and not path.parent.is_symlink() and
                not SUMMARY.is_symlink() and not PACKETS.is_symlink(), "Unsafe retrieval destination")
        require(not path.exists() or path.read_bytes() == data, "Existing local receipt differs")
    for name,data in files.items():
        path = local(name)
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            with path.open("xb") as f:
                f.write(data)
        require(path.read_bytes() == data, "Failed local verification")
    print("Verified",len(expected),"files for",job,"transfer SHA-256",sha(manifest))


if __name__ == "__main__":
    retrieve()
