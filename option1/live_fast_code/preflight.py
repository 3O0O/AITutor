"""Offline unit suites, deployment integrity and CPU integration with pinned runners."""
import argparse
import json
import os
import re
import subprocess
import sys
import unittest

from protocol import (HERE, NAMES, POLICY, ROOT, RUN, chat, digest, groups, ids, orders, prefix,
                      read, require, save, templates, wire)
import assessment
import checks
import greedy
import prepare
import runtime

LOCAL = HERE.parent / "live_fast_summary"
MANIFESTS = ("sources.json", "families.json", "masks.json", "seeds.json", "policy.json",
             "models.sha256", "weights.json", "replay.json")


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
    def test_assignment(self):
        indices = read(dest / "sources.json")
        rows = read(dest / "families.json")["rows"]
        self.assertEqual(indices["stage0_split_sha256"], prepare.SPLIT)
        self.assertEqual(indices["indices"], [r["idx"] for r in rows])
        self.assertEqual(len({r["family"] for r in rows}), 96)
        self.assertEqual(len({r["variant_sha256"] for r in rows}), 96)
        self.assertFalse(set(indices["indices"]).intersection(indices["sanity"]))

    def test_deployment(self):
        self.assertEqual(HERE.name, "live_fast" if remote else "live_fast_code")
        names = {p.name for p in HERE.glob("*.sbatch")}
        self.assertEqual(names, {"live.sbatch"})
        contents = (HERE / "live.sbatch").read_text()
        flags = {s.split()[1] for s in contents.splitlines() if s.startswith("#SBATCH ")}
        self.assertTrue(set(("--time=12:00:00 --job-name=opt1-live-eduardo --qos=gpu_queue "
            "--partition=gpu --gres=gpu:nvidia_h100_80gb_hbm3:1 --nodes=1 --cpus-per-task=4 "
            "--ntasks=1 --mem=65536M --export=NONE --no-requeue").split()) <= flags)
        self.assertIn(str(RUN / "slurm-%j.stdout"), contents)

    def test_protocol(self):
        self.assertEqual(wire(read(dest / "policy.json")), wire(POLICY))
        masks = read(dest / "masks.json")
        self.assertEqual(len(masks["cold"]), 192)
        self.assertEqual(masks["teacher"], "(hidden)")
        self.assertEqual(masks["max_cold_input"], 732)
        replay = read(dest / "replay.json")
        self.assertEqual(replay["draws"], 512)
        self.assertEqual(len(replay["cells"]), 32)
        self.assertFalse(set(r["idx"] for r in replay["cells"]) & set(read(dest / "sources.json")["indices"]))

    def test_seed_coverage(self):
        seeds = read(dest / "seeds.json")["groups"]
        indices = read(dest / "sources.json")["indices"]
        self.assertEqual(seeds, [assessment.layout(g, kind, cold) for g in groups(indices, 6)
                                 for kind in assessment.KINDS for cold in (False, True)])
        for cold in (True, False):
            self.assertEqual(len({g["group_seed"] for g in seeds if (g["microbatch"] == 96) == cold}), 32)

    def test_model_manifest(self):
        self.assertEqual(digest((dest / "models.sha256").read_bytes()), prepare.MODELS)
        self.assertEqual(len(read(dest / "weights.json")), 9)
        if not remote:
            archived = HERE.parent / "wave1_v3b_summary"
            self.assertEqual(digest((archived / "canary_diag.json").read_bytes()), greedy.ARCHIVE)
            self.assertTrue(set((archived / "models.sha256").read_text().splitlines()) <=
                            set((dest / "models.sha256").read_text().splitlines()))
            self.assertEqual(read(HERE.parent / "summary/edu_cpu.json")["split"]["manifest_sha256"], prepare.SPLIT)


def omni_check():
    from greedy import no_overrides
    with no_overrides():
        e = runtime.Agent("E", check=True)
    p = checks.synthetic()
    for alt in (False, True):
        rendered = e.render(chat(p, templates(), "teacher", alt))
        require(p["problem"] in rendered and len(ids(e.tokenizer, rendered))+4192 <= 16384, "omni template")
    return e. env


class Cluster(unittest.TestCase):
    def test_reconstruct_every_input(self):
        for name, value in prepare.design().items():
            self.assertEqual(digest(value), digest(read(RUN / name)), name)

    def test_separate_omni(self):
        out = subprocess.check_output([str(ROOT / ".venv-omni/bin/python"), "-B", __file__, "--omni"], text=True)
        env = json.loads(out)
        self.assertEqual(env["transformers"], "5.20.2")
        self.assertEqual(env["weights"], 724)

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
            for agent, requests in [(tr, [chat(p, prompts, "teacher", x) for x in (False, True)]),
                                    (q, orders(p, "candidate 1", "candidate 2", "F", q.tokenizer))]:
                self.assertTrue(all(len(ids(agent.tokenizer, agent.render(m))) + 4192 < 16384 for m in requests))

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
            self.assertEqual(record["output"], actual[:, 32:].tolist())
            self.assertEqual(model(**x, use_cache=False, logits_to_keep=1).logits.shape, (2, 1, 152064))


def main():
    global remote, dest
    parser = argparse.ArgumentParser()
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--omni", action="store_true")
    args = parser.parse_args()
    require(__debug__ and sys.dont_write_bytecode, "require python -B, no optimization")
    if args.omni:
        print(wire(omni_check()))
        return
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
    require(len(names) == len(set(names)) and len(names) >= 78 + 5*remote, "suite discovery")
    result = unittest.TextTestRunner(verbosity=2, buffer=True).run(suite)
    require(result.wasSuccessful() and not result.skipped and not result.expectedFailures and
            not result.unexpectedSuccesses and result.testsRun == len(names), "preflight did not pass")
    receipt = dict(tests=result.testsRun, failures=0, errors=0, skips=0, passed=True, remote=remote,
                   names=names, sources=pins, manifests=hashes(dest))
    save(dest / ("preflight.json" if remote else "local_preflight.json"), receipt)
    print(f"PASS tests={result.testsRun} failures=0 errors=0 skips=0 remote={remote}")


if __name__ == "__main__":
    main()
