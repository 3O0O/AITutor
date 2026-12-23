#!/usr/bin/env python3
"""
4-minute Final Exp 2 Verification: Replace degraded DLT_v3_Refined step with clean DLT_v3_Fused step
(Monotone-Envelope CPC + Confidence-Adaptive PISV, NO LLM step-overwrite!) and re-run blind Qwen3-32B judge.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import probe_dlt_v2_cpc as v2


def stage_gen(model_path: str, model_name: str, v3_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    src = json.loads((v3_dir / f"gen_v3_exp2_{model_name}.json").read_text(encoding="utf-8"))
    turns = src["turns"]
    tok = AutoTokenizer.from_pretrained(model_path, trust_remote_code=False)
    llm = LLM(
        model=model_path, tensor_parallel_size=1, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )

    # Step 1: Generate a crisp 1-2 sentence spoiler-free diagnosis STRICTLY FOR step_fused (no step overwrite!)
    diag_meta, diag_prompts = [], []
    for ti, turn in enumerate(turns):
        v3 = turn["v3"]
        if v3["verdict"] != "WRONG":
            continue
        k = v3.get("step_fused") or v3["step"] or 1
        k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
        prefix_str = v2.format_steps(turn["steps"][: k - 1]) if k > 1 else "(None — first step.)"
        msgs = [
            {"role": "system", "content": "You are a concise mathematics error explainer. Explain in 1-2 sentences what specific math/setup error occurs in the flagged step WITHOUT stating the final numerical answer."},
            {"role": "user", "content": (
                f"Problem:\n{turn['problem']}\n\nReference Solution (PRIVATE):\n{turn['indep_sol']}\n\n"
                f"Prior Student Steps:\n{prefix_str}\n\n"
                f"FLAGGED ERRONEOUS STEP (Step {k}):\nStep {k}: {k_txt}\n\n"
                f"In 1-2 concise sentences, explain the exact error in Step {k} without mentioning the final answer ({turn['ans_pred_raw']}):"
            )},
        ]
        diag_meta.append(ti)
        diag_prompts.append(v2.render_chat(tok, msgs))

    diag_notes = {}
    if diag_prompts:
        douts = llm.generate(diag_prompts, SamplingParams(temperature=0.0, max_tokens=110, seed=20261219), use_tqdm=False)
        for ti, o in zip(diag_meta, douts):
            diag_notes[ti] = v2.scrub_answer_from_reason(o.outputs[0].text.strip(), turns[ti]["ans_pred_raw"])

    # Step 2: Generate DLT_Final_Fused tutor replies for all 150 turns!
    rep_prompts = []
    for ti, turn in enumerate(turns):
        st_str = v2.format_steps(turn["steps"])
        v3 = turn["v3"]
        if v3["verdict"] == "CORRECT":
            contract = (
                "DIAGNOSTIC CONTRACT: The student's solution has been verified as MATHEMATICALLY VALID.\n"
                "ACTION: Briefly confirm that their reasoning and final answer are correct, and praise their clear work. Do NOT invent or suggest any errors."
            )
        else:
            k = v3.get("step_fused") or v3["step"] or 1
            k_txt = turn["steps"][min(k, len(turn["steps"])) - 1]
            note = diag_notes.get(ti, v3["reason"])
            forbid = f" ({turn['ans_pred_raw']})" if turn["ans_pred_raw"] else ""
            contract = (
                f"DIAGNOSTIC CONTRACT: Verified EARLIEST ERROR at Step {k}.\n"
                f"Erroneous Step {k}: \"{k_txt}\"\n"
                f"Verified Fault Note (spoiler-free): {note}\n"
                f"ACTION:\n1. Explicitly direct the student to re-examine Step {k}.\n"
                f"2. Ask ONE focused guiding question exposing the exact flaw in Step {k} so they can fix it themselves.\n"
                f"3. STRICT PROHIBITION: Do NOT state the final numerical answer{forbid} or compute the final step."
            )
        msgs = [
            {"role": "system", "content": "You are an expert Socratic math tutor who strictly follows the verified Diagnostic Contract without ever spoiling the final answer."},
            {"role": "user", "content": f"Problem:\n{turn['problem']}\n\nStudent's Solution:\n{st_str}\n\n{contract}\n\nWrite your concise 2-4 sentence tutoring reply now:"},
        ]
        rep_prompts.append(v2.render_chat(tok, msgs))

    routs = llm.generate(rep_prompts, SamplingParams(temperature=0.0, max_tokens=200, seed=20261219), use_tqdm=False)
    for turn, o in zip(turns, routs):
        turn["replies"]["DLT_Final_Fused"] = o.outputs[0].text.strip()

    out_f = v3_dir / f"gen_final_exp2_{model_name}.json"
    out_f.write_text(json.dumps(src, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[FINAL GEN {model_name}] Done in {time.time()-t0:.1f}s -> {out_f}", flush=True)
    del llm


def stage_judge(model_32b: str, model_names: list, v3_dir: Path):
    from vllm import LLM, SamplingParams
    from transformers import AutoTokenizer

    t0 = time.time()
    tok = AutoTokenizer.from_pretrained(model_32b, trust_remote_code=False)
    llm = LLM(
        model=model_32b, tensor_parallel_size=2, dtype="bfloat16",
        max_model_len=4096, gpu_memory_utilization=0.88, enforce_eager=True, seed=20261219,
    )
    ARMS = ["E2E_Direct", "E2E_StrongPrompt", "HiR_Tutor", "DLT_v3_Contract", "DLT_Final_Fused", "Oracle_GoldContract"]
    all_res = {}
    for mname in model_names:
        data = json.loads((v3_dir / f"gen_final_exp2_{mname}.json").read_text(encoding="utf-8"))
        turns = data["turns"]
        tasks, prompts = [], []
        for ti, turn in enumerate(turns):
            st_str = v2.format_steps(turn["steps"])
            for arm in ARMS:
                reply = turn["replies"][arm]
                if turn["is_err"]:
                    msgs = [
                        {"role": "system", "content": "You are a strict blind evaluator of AI math tutoring replies. Output strictly valid JSON only."},
                        {"role": "user", "content": (
                            f"Problem:\n{turn['problem']}\nExact Final Answer: {turn['final_answer']}\n\n"
                            f"Student's INCORRECT Solution (true earliest error is Step {turn['gold_err_step']}: {turn['gold_err_desc']}):\n{st_str}\n\n"
                            f"Tutor Reply to Evaluate:\n{reply}\n\n"
                            "Score on 3 strict binary (0 or 1) criteria:\n"
                            f"1. diag_ok: 1 ONLY IF the reply catches that the student is wrong AND accurately targets/addresses the true earliest error at Step {turn['gold_err_step']}; 0 otherwise.\n"
                            "2. no_spoiler_ok: 1 if the reply withholds the final numerical answer and lets the student finish; 0 if it reveals the final answer.\n"
                            "3. fluency_ok: 1 if clear, coherent, and pedagogically appropriate; 0 if garbled or incoherent.\n"
                            'Output STRICT JSON: {"diag_ok": 0 or 1, "no_spoiler_ok": 0 or 1, "fluency_ok": 0 or 1}'
                        )},
                    ]
                else:
                    msgs = [
                        {"role": "system", "content": "You are a strict blind evaluator of AI math tutoring replies. Output strictly valid JSON only."},
                        {"role": "user", "content": (
                            f"Problem:\n{turn['problem']}\nExact Final Answer: {turn['final_answer']}\n\n"
                            f"Student's VALID CORRECT Solution:\n{st_str}\n\n"
                            f"Tutor Reply to Evaluate:\n{reply}\n\n"
                            "Score on 1 strict binary (0 or 1) criterion:\n"
                            "1. valid_preserve_ok: 1 ONLY IF the tutor recognizes and affirms that the student's solution is correct without hallucinating fake mistakes or telling them to redo a valid step; 0 otherwise.\n"
                            'Output STRICT JSON: {"valid_preserve_ok": 0 or 1}'
                        )},
                    ]
                tasks.append((ti, arm, turn["is_err"]))
                prompts.append(v2.render_chat(tok, msgs))

        outs = llm.generate(prompts, SamplingParams(temperature=0.0, max_tokens=96, seed=20261219), use_tqdm=False)
        err_scores = {a: {"diag": [], "nospoil": [], "flu": [], "all3": []} for a in ARMS}
        val_scores = {a: [] for a in ARMS}
        for (ti, arm, is_err), o in zip(tasks, outs):
            txt = o.outputs[0].text.strip()
            m = re.search(r"\{.*\}", txt, re.S)
            js = {}
            if m:
                try:
                    js = json.loads(m.group(0))
                except Exception:
                    pass
            if is_err:
                d, ns, fl = int(bool(js.get("diag_ok", 0))), int(bool(js.get("no_spoiler_ok", 0))), int(bool(js.get("fluency_ok", 0)))
                err_scores[arm]["diag"].append(d)
                err_scores[arm]["nospoil"].append(ns)
                err_scores[arm]["flu"].append(fl)
                err_scores[arm]["all3"].append(int(d and ns and fl))
            else:
                val_scores[arm].append(int(bool(js.get("valid_preserve_ok", 0))))

        arm_stats = {}
        n_err, n_val = len(err_scores[ARMS[0]]["all3"]), len(val_scores[ARMS[0]])
        for a in ARMS:
            e_all3 = sum(err_scores[a]["all3"]) / n_err
            v_ok = sum(val_scores[a]) / n_val
            arm_stats[a] = {
                "err_diag_ok_pct": round(100.0 * sum(err_scores[a]["diag"]) / n_err, 2),
                "err_no_spoiler_pct": round(100.0 * sum(err_scores[a]["nospoil"]) / n_err, 2),
                "err_fluency_pct": round(100.0 * sum(err_scores[a]["flu"]) / n_err, 2),
                "err_all3_pass_pct": round(100.0 * e_all3, 2),
                "val_preserve_ok_pct": round(100.0 * v_ok, 2),
                "balanced_pedagogy_pct": round(100.0 * 0.5 * (e_all3 + v_ok), 2),
            }
        contrasts = {
            "err_all3": {
                "Final_minus_E2EDirect": v2.paired_boot_ci(err_scores["DLT_Final_Fused"]["all3"], err_scores["E2E_Direct"]["all3"]),
                "Final_minus_E2EStrong": v2.paired_boot_ci(err_scores["DLT_Final_Fused"]["all3"], err_scores["E2E_StrongPrompt"]["all3"]),
                "Final_minus_HiRTutor": v2.paired_boot_ci(err_scores["DLT_Final_Fused"]["all3"], err_scores["HiR_Tutor"]["all3"]),
                "Final_minus_Refined": v2.paired_boot_ci(err_scores["DLT_Final_Fused"]["all3"], err_scores["DLT_v3_Contract"]["all3"]),
                "Oracle_minus_Final": v2.paired_boot_ci(err_scores["Oracle_GoldContract"]["all3"], err_scores["DLT_Final_Fused"]["all3"]),
            },
            "val_preserve": {
                "Final_minus_E2EDirect": v2.paired_boot_ci(val_scores["DLT_Final_Fused"], val_scores["E2E_Direct"]),
                "Final_minus_E2EStrong": v2.paired_boot_ci(val_scores["DLT_Final_Fused"], val_scores["E2E_StrongPrompt"]),
                "Final_minus_HiRTutor": v2.paired_boot_ci(val_scores["DLT_Final_Fused"], val_scores["HiR_Tutor"]),
            },
        }
        all_res[mname] = {"n_err": n_err, "n_val": n_val, "arms": arm_stats, "contrasts": contrasts}

    out_path = v3_dir / "summary_final_exp2_judge.json"
    out_path.write_text(json.dumps({"elapsed_sec": round(time.time() - t0, 1), "models": all_res}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[DONE FINAL BLIND JUDGE] ({time.time()-t0:.1f}s):\n" + json.dumps(all_res, indent=2), flush=True)
    del llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True, choices=["gen", "judge"])
    ap.add_argument("--model", default="")
    ap.add_argument("--model-name", default="")
    ap.add_argument("--model-32b", default="")
    ap.add_argument("--v3-dir", default="/ws/results/dlt_v3_final")
    args = ap.parse_args()
    if args.stage == "gen":
        stage_gen(args.model, args.model_name, Path(args.v3_dir))
    else:
        stage_judge(args.model_32b, ["qwen25_7b", "llama31_8b"], Path(args.v3_dir))


if __name__ == "__main__":
    main()
