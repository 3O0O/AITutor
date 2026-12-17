"""Offline unit suites, deployment integrity and CPU integration with pinned runners."""
import argparse
import json
import os
import re
import subprocess
import sys
import unittest

from protocol import (HERE, NAMES, POLICY, ROOT, RUN, chat, digest, groups, ids, prefix,
                      read, require, save, templates, wire)
import assessment
import checks
import greedy
import guide
import carry
import hygiene
import prepare
import runtime

LOCAL = HERE.parent / "disentangle_live_summary"
MANIFESTS = (*carry.BASE, *carry.OUTPUTS, "inheritance.json")


def sources():
    code = {}
    for f in sorted(HERE.iterdir()):
        require(f.is_file() and not f.is_symlink() and
                re.fullmatch(r"[a-z_0-9]+\.(py|sbatch|sh)", f.name), "unexpected code tree member")
        if f.suffix == ".py":
            compile(f.read_bytes(), str(f), "exec")
        else:
            subprocess.run(["bash", "-n", str(f)], check=True)
        code[f.name] = digest(f.read_bytes())
    return code


def hashes(directory):
    return {name: digest((directory / name).read_bytes()) for name in MANIFESTS}


class Frozen(unittest.TestCase):
    def test_prequeue_receipt(self):
        import cluster
        row = dict(job_id=123, name="other", job_state=["PENDING"], qos="gpu_queue",
                   partition="gpu", current_working_directory="<CLUSTER_DATA_ROOT>",
                   node_count={"number":1}, tres_req_str="cpu=4,mem=64G,gres/gpu=1",
                   tres_alloc_str="", tres_per_node="gres/gpu:nvidia_h100_80gb_hbm3:1")
        raw = cluster.queue_psv(dict(jobs=[row], errors=[], warnings=[]))
        before = cluster.check_prequeue(raw)
        self.assertEqual(before["prequeue_other_jobs"][0]["job"], "123")
        self.assertEqual(before["prequeue_gpu_normal_gpus"], 1)
        self.assertEqual(cluster.check_prequeue(b"")["prequeue_other_jobs"], [])

    def test_empty_slurm_snapshot(self):
        import cluster
        notice=[dict(description="Zero jobs to dump",source="")]
        self.assertEqual(cluster.queue_psv(dict(jobs=[], errors=[], warnings=notice)),b"")
        for bad in [dict(jobs=[{}],errors=[],warnings=notice),
                    dict(jobs=[],errors=["down"],warnings=notice),
                    dict(jobs=[],errors=[],warnings=[dict(description="unknown",source="")])]:
            with self.assertRaises(ValueError):
                cluster.queue_psv(bad)

    def test_prequeue_namespace(self):
        import cluster
        def check(name, cwd):
            return cluster.check_prequeue(f"5|{name}|RUNNING|debug|debug_queue|{cwd}|1|||\n".encode())
        for name, cwd in [("opt1-other", "/tmp"), ("other", ROOT), ("other", ROOT/"subdir"),
                          ("other", str(ROOT)+"/a/../b"), ("other", "")]:
            with self.assertRaises(ValueError):
                check(name, cwd)
        self.assertEqual(check("other", str(ROOT)+"-other")["prequeue_gpu_normal_jobs"], 0)

    def test_prequeue_capacity(self):
        import cluster
        a = b"1|a|PENDING|gpu|gpu_queue|/tmp|1|gres/gpu=1||gpu:1\n"
        b = b"2|b|RUNNING|gpu|gpu_queue|/tmp|2|gres/gpu=2,gres/gpu:h100=2|gres/gpu=2|gpu:h100:1\n"
        self.assertEqual(cluster.check_prequeue(a+b)["prequeue_gpu_normal_gpus"], 3)
        self.assertEqual(cluster.gpu_count("gres/gpu:a100=1,gres/gpu:h100=2"), 3)
        for raw in [a+a+a, b+b, a+b.replace(b"=2|gpu", b"=3|gpu"),
                    a.replace(b"gres/gpu=1||gpu:1", b"||"), a.replace(b"gpu:1", b"gpu:unknown")]:
            with self.assertRaises(ValueError):
                cluster.check_prequeue(raw)

    def test_assignment(self):
        indices = read(dest / "sources.json")
        rows = read(dest / "families.json")["rows"]
        self.assertEqual(indices["stage0_split_sha256"], prepare.SPLIT)
        self.assertEqual(indices["indices"], [r["idx"] for r in rows])
        self.assertEqual(len({r["family"] for r in rows}), 120)
        self.assertEqual(len({r["variant_sha256"] for r in rows}), 120)
        self.assertFalse(set(indices["indices"]).intersection(indices["sanity"]))

    def test_quarantine_and_review(self):
        result = prepare.verify_manifests(dest)
        self.assertEqual((result["tr"],result["e"],result["s"],result["overlap"]),(120,36,60,0))

    def test_inherited_bytes(self):
        prior = carry.OLD if remote else HERE.parent/"disentangle_summary"
        r = carry.receipt(prior)
        self.assertEqual(read(dest/"inheritance.json"),r)
        self.assertEqual(len(r["files"]),20)
        for k in (*carry.BASE, *carry.OUTPUTS):
            sha = r["files"]["summary/"+k]
            self.assertEqual(digest((dest/k).read_bytes()),sha)
            if not remote:
                self.assertEqual(digest((prior/("job115647_completed" if k in carry.OUTPUTS else "")/k).read_bytes()),sha)
        self.assertEqual(r["files"]["guides_14b.json"],carry.CACHE)
        self.assertEqual(r["guides_recomputed"],0)

    def test_completed_guide(self):
        guide_record = read(dest/"guide.json")
        self.assertEqual((guide_record["cache_sha256"],guide_record["count"]),(carry.CACHE,120))
        self.assertEqual(guide_record["model_sha256"],digest(read(dest/"guide_model.json")))

    def test_mtb_frozen(self):
        row=read(dest/"mtb.json")
        self.assertEqual((row["job"],row["slots"],row["blind_pairs"],row["ca"]),("115647",960,24,0))
        self.assertEqual(row["manifest_sha256"],digest((dest/"mtb_manifest.json").read_bytes()))

    def test_lt_frozen(self):
        row=read(dest/"lt.json")
        self.assertEqual((row["learners"],row["window"],row["outputs"]),(96,100,288))
        self.assertEqual(row["manifest_sha256"],digest(read(dest/"lt_manifest.json")))

    def test_inheritance_allowlist(self):
        self.assertEqual(set(carry.FIXED)-{"summary/"+x for x in carry.BASE},
                         {"public/panel.json","public/sanity.json","sealed/exam.json","sealed/sanity_exam.json"})
        with self.assertRaises(ValueError):
            carry.checked(dest/"guide.json", "0"*64)
        with self.assertRaises(ValueError):
            carry.inherit(carry.OLD/"summary/guide.json",b"")

    def test_opening_caps(self):
        r=read(dest/"openings.json")
        self.assertEqual(r["env"]["weights"],724)
        for tag,n in (("TR",120),("E",36)):
            p=r[tag]
            self.assertEqual(len(p["lengths"]),n)
            self.assertEqual(p["max_input"],max(max(x.values()) for x in p["lengths"]))
            self.assertLessEqual(p["max_input"]+4192,16384)
            self.assertTrue(all(0<v<=96 for v in p["R_note_tokens"]))
        self.assertEqual((r["C"]["n"],r["S"]["n"]),(240,120))
        self.assertTrue(all(r[k]["max_tokens"]+1024<32768 for k in "SC"))

    def test_clean_tree(self):
        import freeze
        self.assertFalse(any(freeze.clean().values()))

    def test_guide_pins(self):
        m = read(dest / "guide_model.json")
        self.assertEqual(digest(m),"92a3d1fa76c111f4c1d85c567e0d82b3f602fa35a80eeb3a696edb43b390bf1a")
        self.assertEqual((m["path"], m["transformers"], m["context"], m["architecture"]),
                         (guide.MODEL, "5.20.2", 40960, "Qwen3ForCausalLM"))
        self.assertEqual((m["shards"], m["tensors"], m["caps"]), (8,443,[1024,1024,96]))
        self.assertEqual(m["chat_template_sha256"],
                         "a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8")
        self.assertNotEqual(m["closed_probe_sha256"], m["open_probe_sha256"])
        self.assertFalse(m["thinking"])
        self.assertEqual(len([f for f in m["files"] if f.endswith("safetensors")]), 8)
        self.assertTrue(all(re.fullmatch("[a-f0-9]{64}", x["sha256"]) for x in m["files"].values()))

    def test_deployment(self):
        self.assertEqual(HERE.name, "disentangle_live" if remote else "disentangle_live_code")
        names = {p.name for p in HERE.glob("*.sbatch")}
        self.assertEqual(names, {"live.sbatch"})
        contents = (HERE / "live.sbatch").read_text()
        flags = {s.split()[1] for s in contents.splitlines() if s.startswith("#SBATCH ")}
        self.assertTrue(set(("--time=10:30:00 --job-name=opt1-disentangle-live --qos=gpu_queue "
            "--partition=gpu --gres=gpu:nvidia_h100_80gb_hbm3:1 --nodes=1 --cpus-per-task=4 "
            "--ntasks=1 --mem=65536M --export=NONE --no-requeue").split()) <= flags)
        self.assertIn(str(RUN / "slurm-%j.stdout"), contents)

    def test_protocol(self):
        self.assertEqual(wire(read(dest / "policy.json")), wire(POLICY))
        masks = read(dest / "masks.json")
        self.assertEqual(len(masks["cold"]), 240)
        self.assertEqual(masks["teacher"], "(hidden)")
        self.assertEqual(masks["max_cold_input"], max(r["tokens"] for r in masks["cold"].values()))
        replay = read(dest / "replay.json")
        self.assertEqual(replay["draws"], 512)
        self.assertEqual(len(replay["cells"]), 32)
        self.assertFalse(set(r["idx"] for r in replay["cells"]) & set(read(dest / "sources.json")["indices"]))

    def test_seed_coverage(self):
        for key,n in (("groups",20),("e_groups",6)):
            seeds = read(dest / "seeds.json")[key]
            self.assertEqual(seeds,[assessment.layout(g,"transfer",False)
                                   for g in read(dest/"sources.json")[key]])
            self.assertEqual(len(set(x["group_seed"] for x in seeds)),n)

    def test_model_manifest(self):
        self.assertEqual(digest((dest / "models.sha256").read_bytes()), prepare.MODELS)
        self.assertEqual(len(read(dest / "weights.json")), 9)
        if not remote:
            archived = HERE.parent / "wave1_v3b_summary"
            self.assertEqual(digest((archived / "canary_diag.json").read_bytes()), greedy.ARCHIVE)
            self.assertTrue(set((archived / "models.sha256").read_text().splitlines()) <=
                            set((dest / "models.sha256").read_text().splitlines()))
            self.assertEqual(read(HERE.parent / "summary/edu_cpu.json")["split"]["manifest_sha256"], prepare.SPLIT)


class Cluster(unittest.TestCase):
    def test_reconstruct_every_input(self):
        self.assertEqual(prepare.preflight()["overlap"],0)

    def test_readonly_parent(self):
        receipt=carry.verify()
        for rel in receipt["files"]:
            self.assertEqual((RUN/rel).stat().st_mode & 0o222, 0)
        self.assertFalse(any((RUN/"checkpoints").iterdir()))
        self.assertFalse(any((RUN/"groups").iterdir()))

    def test_guide_cache(self):
        notes=guide.read_guides()
        self.assertEqual(len(notes),120)
        self.assertEqual(set(notes),set(read(dest/"sources.json")["indices"]))

    def test_quota(self):
        import cluster
        self.assertEqual(subprocess.check_output(["sacctmgr","-nP","show","qos","gpu_queue",
             "format=Name,MaxJobsPU,MaxTRESPU"],text=True).strip(),"gpu_queue|3|gres/gpu=4")
        cluster.check_prequeue(cluster.queue_snapshot())

    def test_real_guide_environment(self):
        self.assertEqual(guide.validate_public(guide.public()),read(RUN/"public/panel.json"))

    def test_frozen_bytes(self):
        src = read(dest / "sources.json")
        for path in ("public/panel", "public/sanity", "sealed/exam", "sealed/sanity_exam"):
            self.assertEqual(digest((RUN / (path+".json")).read_bytes()), src[path.split("/")[1]+"_sha256"])

    def test_q_tr_e_shard_identity(self):
        for tag in NAMES:
            runtime.weight_identity(tag)

    def test_separate_omni(self):
        self.assertEqual(hygiene.build(),read(hygiene.DEST))

    def test_tokenizers_and_roles(self):
        runtime.native()
        from rollout import view
        tr = runtime.Agent("TR", check=True)
        q = runtime.Agent("Q", check=True)
        self.assertEqual(q. env["transformers"], "4.51.3")
        for t in (q.tokenizer, tr.tokenizer):
            greedy.encode(t)
        prompts = templates()
        for r in read(RUN / "public/sanity.json"):
            p = prefix(r["problem"], r["turns"])
            checks.isolation(q, prompts, p)
            expected = view(r["turns"][:-1], prompts["student_prompt"].format(problem=r["problem"]), "student")
            self.assertEqual(chat(prefix(r["problem"], r["turns"][:-1], "student"), prompts, "student"), expected)
            lengths = {}
            for arm in ("N","C","R"):
                m = chat(p, prompts, "teacher", arm, None if arm=="N" else "Check a boundary.")
                lengths[arm] = len(ids(tr.tokenizer, tr.render(m)))
                self.assertLess(lengths[arm] + 4192, 16384)
            self.assertEqual(lengths["C"], lengths["R"])
        from assessment import masked
        info = read(RUN / "sealed/sanity_exam.json")
        for r in read(RUN / "public/sanity.json"):
            for kind in assessment.KINDS:
                s = masked(prompts, r["problem"], r["turns"], kind, info[str(r["idx"])]["transfer_problem"])
                self.assertLess(len(ids(q.tokenizer,q.render(s))) + 800, q.window)
            self.assertLessEqual(len(ids(q.tokenizer,q.render(chat(prefix(r["problem"],r["turns"][:-1],
                "student"), prompts, "student")))),2730)

    def test_native_draw_layout(self):
        runtime.native()
        from eduardo import commit_draws
        from types import SimpleNamespace
        class MockDB:
            def __enter__(self):
                self.data = []
            def __exit__(self, *args):
                pass
            def execute(self, sql, args):
                self.data.append(json.loads(args[-1]))
        fake = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda s, **kw: range(len(s))),
                              generate=lambda batch, cap, stops, **kw: [{} for _ in batch])
        for step, n in ((48, 3200), (96, 420)):
            db = MockDB()
            cells = [(i, "transfer", "a"*n) for i in range(6)]
            count = commit_draws(db, fake, SimpleNamespace(manual_seed=lambda s: None), cells, step == 48)
            self.assertEqual(count, 96)
            for b, end, _ in assessment.chunks([n]*96, step):
                for r in db.data[b:end]:
                    self.assertEqual((r["batch_seed"], r["microbatch_size"], r["microbatch_start"]),
                                     (assessment.draw_seed(43, b), end-b, b))

    def test_actual_sampling_and_forced_control(self):
        import torch
        from transformers import Qwen2Config, Qwen2ForCausalLM, GenerationConfig
        cfg = Qwen2Config(hidden_size=16, intermediate_size=32, num_hidden_layers=1,
                          num_attention_heads=2, num_key_value_heads=1, vocab_size=152064,
                          attn_implementation="sdpa")
        tok = runtime.tokenizer("Q")
        model = Qwen2ForCausalLM(cfg).eval()
        model.generation_config = GenerationConfig.from_pretrained(ROOT / "models" / NAMES["Q"],
                                                                    local_files_only=True)
        with greedy.no_overrides(), torch.inference_mode():
            probe = greedy.encode(tok)
            greedy.run_control(model, probe, list(greedy.specs("Q"))[-1])
            x = runtime.Pad(tok, 32)(["hello", "example"], add_special_tokens=False, return_tensors="pt")
            params = dict(do_sample=True, temperature=.6, top_p=.95, pad_token_id=151643, max_new_tokens=4)
            torch.manual_seed(42)
            ref = model.generate(**x, **params)
            torch.manual_seed(42)
            record = {}
            actual = runtime.Sampler(model, record).generate(**x, **params)
            self.assertTrue(torch.equal(ref, actual))
            import guide_worker
            before = model.generation_config.to_dict()
            s = guide_worker.generate_s(model,x,2)
            self.assertEqual(s.shape[0],2)
            self.assertEqual(model.generation_config.to_dict(),before)
            self.assertEqual(record["output"], actual[:, 32:].tolist())
            self.assertEqual(model(**x, use_cache=False, logits_to_keep=1).logits.shape, (2, 1, 152064))


def main():
    global remote, dest
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote", action="store_true")
    args = parser.parse_args()
    require(__debug__ and sys.dont_write_bytecode, "require python -B, no optimization")
    remote = args.remote
    dest = RUN / "summary" if remote else LOCAL
    if remote:
        prepare.safe()
        require(os. environ.get("CUDA_VISIBLE_DEVICES") == "" and os. environ["LIVE"] == str(RUN),
                "run offline on CPU")
    pins = sources()
    loader = unittest.defaultTestLoader
    suite = loader.discover(str(HERE), pattern="test_*.py")
    suite.addTests(loader.loadTestsFromTestCase(Frozen))
    if remote:
        suite.addTests(loader.loadTestsFromTestCase(Cluster))
    def collect(s):
        for x in s:
            if isinstance(x, unittest.TestSuite):
                yield from collect(x)
            else:
                yield x.id()
    names = list(collect(suite))
    require(len(names) == len(set(names)) and len(names) >= 100 + 7*remote, "suite discovery")
    result = unittest.TextTestRunner(verbosity=2, buffer=True).run(suite)
    require(result.wasSuccessful() and not result.skipped and not result.expectedFailures and
            not result.unexpectedSuccesses and result.testsRun == len(names), "preflight did not pass")
    receipt = dict(tests=result.testsRun, failures=0, errors=0, skips=0, passed=True, remote=remote,
                   names=names, sources=pins, manifests=hashes(dest))
    save(dest / ("preflight.json" if remote else "local_preflight.json"), receipt)
    print(f"PASS tests={result.testsRun} failures=0 errors=0 skips=0 remote={remote}")


if __name__ == "__main__":
    main()
