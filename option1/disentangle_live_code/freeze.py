"""Seal all code, inputs, model manifests, and preflight receipts before submission."""
from protocol import HERE, ROOT, RUN, digest, read, require, save
import os
import preflight
import prepare
import carry


def clean():
    banned = {"AppleDouble": 0, "DS_Store": 0, "symlinks": 0, "pycache": 0}
    out = RUN if HERE==ROOT/"option1-code/disentangle_live" else preflight.LOCAL
    for path in [HERE, out, *HERE.rglob("*"), *out.rglob("*")]:
        banned["AppleDouble"] += path.name.startswith("._")
        banned["DS_Store"] += path.name == ".DS_Store"
        banned["symlinks"] += path.is_symlink()
        banned["pycache"] += path.name == "__pycache__"
    require(not any(banned.values()), "unclean deployment")
    return banned


def check():
    require(not any(p.is_symlink() for p in RUN.rglob("*")), "run symlink")
    report = read(RUN / "summary/preflight.json")
    require(report["remote"] and report["passed"] and report["tests"] >= 107 and
            not any(report[k] for k in ("failures", "errors", "skips")) and
            report["manifests"] == preflight.hashes(RUN / "summary") and
            report["sources"] == preflight.sources(), "stale preflight")
    carry.verify()
    paths, weights = prepare.dependency_pins()
    require(weights == read(RUN / "summary/weights.json"), "weight inventory changed")
    return paths


def freeze():
    prepare.safe()
    banned = clean()
    deps = check()
    code = sorted(HERE.iterdir())
    deploy = dict(clean=banned, files=len(code), code_sha256=digest(preflight.sources()),
                  model_sha256=prepare.MODELS, manifests=preflight.hashes(RUN / "summary"))
    save(RUN / "summary/deployment.json", deploy)
    files = code + deps + [RUN/"guides_14b.json"]
    for directory in ("public", "sealed", "summary"):
        files.extend((RUN / directory).iterdir())
    require(all(p.is_file() for p in files), "invalid frozen file")
    lines = "".join(f"{digest(p.read_bytes())}  {p.relative_to(ROOT)}\n" for p in sorted(set(files)))
    with (RUN / "frozen.sha256").open("x") as fp:
        fp.write(lines)
        fp.flush()
        os.fsync(fp.fileno())
    for p in code + [RUN / "frozen.sha256"] + [f for f in files if RUN in f.parents]:
        p.chmod(0o400)
    HERE.chmod(0o500)
    print("frozen", len(lines.splitlines()), digest(lines), deploy)


if __name__ == "__main__":
    freeze()
