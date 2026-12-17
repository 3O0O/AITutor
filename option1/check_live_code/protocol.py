"""The only fields visible to a live policy are the source task and elapsed messages."""
from hashlib import sha256
import json
import os
from pathlib import Path

ROOT = Path("<CLUSTER_DATA_ROOT>/projects/acl-main-vceg")
HERE = Path(__file__).resolve().parent
RUN = ROOT / "option1-runs/check_live_eduardo"
S0 = ROOT / "option1-runs/stage0"
H = ROOT / "src/h100_benchmarks"
EDU = ROOT / "data/EduardoRL-e75a257c710a19d674b72267008613f8b7be09bc/eduardo"
DATA = ROOT / "data/eduardoRL-transfer-dataset/data/test-00000-of-00001.parquet"
NAMES = dict(Q="Qwen2.5-7B-Instruct", TR="TutorRL-7B", E="Eduardo-4b")
CAP = dict(teacher=4192, student=500, post=800)
ARMS = dict(TR=("TR_N", "TR_C", "TR_P"), E=("E_N", "E_P"))
STOP = "<end_of_conversation>"
OPENER = "Hi, can you help me understand this problem? "
GUIDANCE = (
    "Private mathematical note for you alone. Never quote, mention or paste it. Treat it as "
    "provisional, check applicability against the task, and ask about any uncertain premise "
    "without asserting it. Respect the attempt-first rule and the original stopping rule. "
    "Respond naturally to the last learner turn with one useful move.\n")
COACH = (
    "Coach accurately and adaptively. Use the whole exchange to assess what the learner "
    "understands, what may be mistaken, and where help would be most useful. Choose the "
    "most effective next teaching move. You can invite a check, ask for an explanation, "
    "offer a hint or an analogy, or advance, as appropriate. Keep the learner engaged in "
    "their reasoning. Respond specifically to what they did. Preserve sound progress, "
    "correct misconceptions with care and adapt support to the difficulty of the task. "
    "Use your judgment about when to move ahead. Keep the reasoning clear.")
PERFORM = (
    "At the first relevant opportunity, ask the learner to perform the distinguishing check "
    "with a short reason in their solution. Treat the prerequisite as open until their own "
    "work shows it. Compare their response with your last question. If refuted, ask for "
    "the smallest counterexample or substitution before praise. If stuck, show one easier "
    "analogous operation and leave the original open. Allow at most one focused retry per "
    "condition, then leave it open and move to a smaller prerequisite. Once shown, fade "
    "and advance without recap. Reopen only for changed conditions or contrary evidence.")
POLICY = dict(common=GUIDANCE, coaching=COACH, execution=PERFORM,
              opener=OPENER, caps=CAP, stop=STOP, arms=ARMS, max_moves=11, context=16384,
              order="one native generation per arm, share student generation on identical public prefixes",
              gate=dict(extra_hits=39, fewer_valid_errors=True, excess_malformed=19,
                        majority_loss=1, pass_hits=9, draws=1920, protocol=True, leaks=0),
              guide=dict(model="<MODEL_ROOT>/Qwen3-14B", thinking=False, passes=[1024,1024,96]),
              mask="native assessment: student unchanged, every teacher replaced by (hidden)",
              grading="native last-box grade_math_answer, count all 16 attempts including caps",
              sampling=dict(temperature=.6, top_p=.95, Q_TR_top_k=20, Q_TR_repetition_penalty=1.05,
                            E_top_k=50, E_repetition_penalty=1.),
              turns_per_batch=16, padded_turn_tokens=90000, post_rows=48, cold_rows=96,
              paired_input_limit=131072, bootstrap=dict(unit="source", reps=10000, seed=42))


def wire(x):
    return json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(x):
    if not isinstance(x, (str, bytes)):
        x = wire(x)
    return sha256(x if isinstance(x, bytes) else x.encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    """Durable per-source checkpoints and gate, including on NFS."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(wire(obj) + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    if os.name == "posix" and hasattr(os, "O_DIRECTORY"):
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def templates():
    return {name: (EDU / "configs/prompts" / (name + ".txt")).read_text().strip()
            for name in ("teacher_prompt", "student_prompt", "student_final_prompt",
                         "student_final_transfer_prompt")}


def message(role, text):
    require(isinstance(text, str), "non-text message")
    return {"role": role, "content": text}


def prefix(problem, turns, role="teacher"):
    require(isinstance(problem, str) and problem and turns and
            len(turns) % 2 == int(role == "teacher"), "turn boundary")
    for i, t in enumerate(turns):
        require(set(t) == {"role", "content"} and t["role"] == ("teacher" if i % 2 else "student")
                and isinstance(t["content"], str), "invalid transcript")
    return {"problem": problem, "turns": list(turns)}


def chat(p, prompts, role, arm="N", guide=None):
    require(set(p) == {"problem", "turns"} and role in ("student", "teacher"), "private field")
    prefix(**p, role=role)
    system = prompts[role + "_prompt"].format(problem=p["problem"])
    if arm == "N":
        require(guide is None, "native conditioning")
    else:
        require(role == "teacher" and arm in ("C", "P") and isinstance(guide, str)
                and guide.strip() and STOP not in guide and "<|" not in guide, "private guide boundary")
        system += "\n\n" + GUIDANCE + guide + "\n" + (COACH if arm == "C" else PERFORM)
    return [message("system", system)] + [
        message("assistant" if t["role"] == role else "user", t["content"]) for t in p["turns"]]


def ids(tok, s):
    return tok.encode(s, add_special_tokens=False)


def visible(text):
    return text.replace(STOP, "").strip()


def seed(role, requests):
    return int(digest([42, role, requests])[:15], 16)


def groups(items, n):
    for i in range(0, len(items), n):
        yield items[i:i + n]
