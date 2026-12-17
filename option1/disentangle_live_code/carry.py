"""Inherit a fixed allowlist from job 115647. Never inherit an interrupted dialogue or score."""
import os
from protocol import ROOT, RUN, read, digest, require, wire
import prepare

OLD = ROOT / "option1-runs/disentangle_all"
JOB = "115647"
SEAL = "a2bcbffa72d1975a0b1d31e40944d319fa1c6ba558224b0b25c66b538820f1ff"
CACHE = "5a9662c1b96f6b97cdc041385f5de598ee68a5ed547d198f378de8b861d297a0"
BASE = ("sources.json","families.json","masks.json","seeds.json","policy.json",
        "models.sha256","weights.json","replay.json","guide_model.json",
        "mtb_manifest.json","lt_manifest.json","openings.json")
OUTPUTS = {"guide.json":"718e00cdcee87e223f0ae1c69be7a050e6958c74317f836cabbc92322b21f841",
           "mtb.json":"58fd5f8cefbc7b550383646c15270fc586a059b9ebc4f401943a809ca9938211",
           "lt.json":"8effa16a982635946e8764c8b3d6b734574f52b1e8847a53489f4c1b395a7ac5"}
FIXED = ["public/panel.json","public/sanity.json","sealed/exam.json","sealed/sanity_exam.json"]
FIXED += ["summary/" + x for x in BASE]


def checked(p, sha):
    require(p.is_file() and not p.is_symlink() and not p.parent.is_symlink(), "unsafe input "+p.name)
    blob = p.read_bytes()
    require(digest(blob)==sha, "digest drift "+p.name)
    return blob


def receipt(parent=OLD):
    require(not parent.is_symlink() and (parent/"job.id").read_text().strip()==JOB, "wrong parent")
    lines = checked(parent/"frozen.sha256", SEAL).decode().splitlines()
    pins = {s.split("  ",1)[1]:s[:64] for s in lines}
    require(len(pins)==len(lines)==136, "incomplete parent seal")
    files = {rel:pins[str(OLD.relative_to(ROOT)/rel)] for rel in FIXED}
    files.update({"summary/"+k:v for k,v in OUTPUTS.items()})
    files["guides_14b.json"] = CACHE
    return dict(parent_job=JOB, parent_seal=SEAL, files=files, guides_recomputed=0,
                restarted_from_first_E_move=True, panels_reused=["mtb","lt"])


def inherit(path, data):
    require(RUN in path.parents and path.resolve()==path and not path.is_symlink(), "copy outside run")
    if not path.exists():
        with path.open("xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        path.chmod(0o400)
    require(path.stat().st_nlink==1 and not path.stat().st_mode & 0o222, "mutable or linked input")
    checked(path,digest(data))


def verify():
    r = receipt()
    require(read(RUN/"summary/inheritance.json")==r, "inheritance inventory")
    for rel, sha in r["files"].items():
        checked(OLD/rel,sha)
        checked(RUN/rel,sha)
        require(not (RUN/rel).samefile(OLD/rel), "aliased parent")
    return r


def copy():
    prepare.safe()
    require(not any(p.is_symlink() for p in RUN.rglob("*")), "symlink in run")
    r = receipt()
    data = {rel:checked(OLD/rel,sha) for rel,sha in r["files"].items()}
    for rel, blob in data.items():
        inherit(RUN/rel,blob)
    inherit(RUN/"summary/inheritance.json",(wire(r)+"\n").encode())
    return verify()


if __name__ == "__main__":
    print("Verified inherited files",len(copy()["files"]),CACHE)
