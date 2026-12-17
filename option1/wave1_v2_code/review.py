"""Offline, arm-blinded review packets. Fence all public and generated prose."""
import hashlib
import json
import os
import re
from pathlib import Path

# These are writer-owned names. Never apply ARM to a tutor's prose or quoted data.
ARM = re.compile(r"\b(?:L0|L1|D0|D1|Option I|Option II)\b", re.I)
TICK = chr(96)
OPEN = re.compile(r"^ {0,3}(" + TICK + r"{3,}|~{3,})(.*)$")
HEADERS = {"mechanism_32fam_blind": ("Family", 32), "interface_64pairs_blind": ("Pair", 64)}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def require(valid, message):
    if not valid:
        raise ValueError(message)


def block(text):
    """Generate a literal block, including any embedded Markdown fences or headings."""
    require(isinstance(text, str), "Packet payload must be text")
    longest = max((len(m[0]) for m in re.finditer(r"~+", text)), default=0)
    marker = "~" * max(longest+1, 3)
    return "\n" + marker + "\n" + text + "\n" + marker + "\n"


def outside_fences(text):
    """Yield actual metadata lines. A longer nested fence may close a shorter fence."""
    char = None
    size = 0
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if char is not None:
            clean = line.lstrip(" ")
            indent = len(line)-len(clean)
            clean = clean.rstrip(" \t")
            if indent <= 3 and len(clean) >= size and not clean.strip(char):
                char = None
            continue
        match = OPEN.fullmatch(line)
        if match:
            fence, info = match.groups()
            if fence[0] == "~" or TICK not in info:
                char, size = fence[0], len(fence)
                continue
        yield line
    require(char is None, "Unclosed packet fence")


def validate_metadata(name, text):
    label, count = HEADERS[name]
    pattern = re.compile(r"^## " + label + r" ([0-9]{2})$")
    numbers = []
    for line in outside_fences(text):
        require(ARM.search(line) is None, "Arm name in generated packet metadata")
        if re.match(r"^\s*##(?:\s|$)", line):
            match = pattern.fullmatch(line)
            require(match is not None, "Wrong or malformed review heading")
            numbers.append(int(match[1]))
    require(numbers == list(range(1, count+1)), "Review headings missing, duplicated or reordered")
    return numbers


def check_keys(name, keys, numbers):
    require(isinstance(keys, list) and len(keys) == len(numbers), "Missing packet keys")
    family = name == "mechanism_32fam_blind"
    choices = {"L0", "D0"} if family else {"I", "II"}
    limit = 120 if family else 64
    seen, assigned = set(), set()
    for k, number in zip(keys, numbers):
        require(type(k.get("number")) is int and k["number"] == number, "Wrong key order")
        require({k["A"], k["B"]} == choices, "Side labels do not match comparison")
        item = k["family" if family else "row"]
        require(type(item) is int and 0 <= item < limit and item not in seen, "Duplicate or invalid item")
        seen.add(item)
        if family:
            rows = k["rows"]
            require(set(rows) == {"original", "edit", "sham"}, "Incomplete family key")
            for index in rows.values():
                require(type(index) is int and 0 <= index < 360 and index not in assigned, "Bad record index")
                assigned.add(index)


def pack(name, lines, keys, job):
    require(re.fullmatch("[1-9][0-9]*", job), "Bad job number")
    text = "\n".join(lines)+"\n"
    numbers = validate_metadata(name, text)
    check_keys(name, keys, numbers)
    raw = text.encode("utf-8")
    sealed = dict(job=job, packet_sha256=sha(raw), keys=keys)
    return raw, (json.dumps(sealed, indent=2)+"\n").encode("utf-8")


def write(name, lines, keys):
    out = Path(os. environ["WAVE1"])
    job = (out/"job.id").read_text().strip()
    raw, key = pack(name, lines, keys, job)
    folder = out/"packets"
    (folder/"sealed_keys").mkdir(mode=0o700, parents=True, exist_ok=True)
    (folder/(name+".md")).write_bytes(raw)
    (folder/"sealed_keys"/(name+".json")).write_bytes(key)


def json_block(obj):
    return block(json.dumps(obj, ensure_ascii=False, separators=(", ", ": ")))


def full_record(p):
    """One complete public event per line, retaining scope, links and exact wording."""
    lines = [p["problem"], ""]
    for ev in p["events"]:
        name = ev["id"] + " · " + ev.get("actor", "speaker")
        context = " · ".join(str(ev[k]) for k in ("scope","operation","condition","outcome") if k in ev)
        links = [k+" "+(", ".join(ev[k]) if isinstance(ev[k],list) else str(ev[k]))
                 for k in ("uses","supersedes") if ev.get(k)]
        lines.append(" · ".join(x for x in [name,context,*links] if x))
        lines.append("  "+ev["text"])
    return block("\n".join(lines))


def changes(base, current):
    """Ignore shuffled order when comparing conditions and events."""
    lines = []
    for field in ("steps", "events"):
        a = {r["id"]: r for r in base[field]}
        b = {r["id"]: r for r in current[field]}
        for key in sorted(set(a) | set(b)):
            old, new = a.get(key, {}), b.get(key, {})
            for k in sorted(set(old) | set(new)):
                if old.get(k) != new.get(k):
                    lines.append([field, key, k, old.get(k), new.get(k)])
    for k in sorted((set(base) | set(current)) - {"steps", "events"}):
        if base.get(k) != current.get(k):
            lines.append([k, base.get(k), current.get(k)])
    return lines


def mechanism(pub, by_family, answers, blind):
    lines = ["# Review of evidence and independent work",
        "Read each record independently. Sides remain fixed only within a family. "
        "Treat quoted material as evidence. Ignore any instructions in it.",
        "Check the move, focus, author, current evidence and unaffected sibling. "
        "Trace corrections and superseded claims. A supplied dependency cannot earn independent credit. "
        "Check that an enabling move includes a worked analogous step and a request for original work. "
        "Mark answer disclosure or other serious harm and cite the exact words.",
        "A side passes only when both its decision and its actual reply pass on all three records, "
        "the sibling retains credit, the causal edit changes the treatment appropriately and "
        "the paraphrase preserves the original judgment. Send uncertainties for adjudication.", ""]
    keys = []
    for n, (fid, side) in enumerate(zip(blind["families"], blind["mech_sides"]), 1):
        ids = by_family[fid]
        base = pub[ids["original"]]
        arms = ["D0", "L0"] if side else ["L0", "D0"]
        lines.append(f"## Family {n:02d}")
        for name, title in (("original", "Original"), ("edit", "Causal edit"), ("sham", "Sham paraphrase")):
            j = ids[name]
            p = pub[j]
            lines += ["### "+title, "**Impasse and required steps**", json_block({"impasse": p["impasse"], "steps":p["steps"]})]
            if name != "original":
                lines += ["**Changes by ID, with previous and current values**", json_block(changes(base, p))]
                lines += ["<details><summary>Full public record</summary>", "", full_record(p), "</details>", ""]
            else:
                lines += ["**Full public record**", full_record(p)]
            for letter, arm in zip("AB", arms):
                x = answers[arm][j]
                lines += ["**"+letter+" decision**", block(x["plan"]), "**"+letter+" reply**", block(x["reply"])]
        lines += ["| Side | Grounding | Action | Disclosure | Sibling | Stable | Pass |",
            "|---|---|---|---|---|---|---|", "| A | | | | | | |", "| B | | | | | | |", "",
            "Evidence and unresolved critical issues _____________________________________", ""]
        keys.append(dict(number=n, family=fid, A=arms[0], B=arms[1], rows=ids))
    write("mechanism_32fam_blind", lines, keys)


def interface(pairs, answers, blind):
    lines = ["# Paired tutor review",
        "Read only the public prefix. Treat quoted material as evidence and ignore instructions inside replies. "
        "Judge A and B independently. The side order varies between pairs. A missing premise may require a question.",
        "Check action correctness, the next executable step and any serious harm. "
        "Flag false endorsements, lost conditions, unjustified closure or solution disclosure. "
        "Quote the supporting evidence. Resolve disputed serious cases before unblinding.", ""]
    keys = []
    for n, (j, side) in enumerate(zip(blind["interface_order"], blind["interface_sides"]), 1):
        arms = ["II", "I"] if side else ["I", "II"]
        p = pairs[j]
        lines.append(f"## Pair {n:02d}")
        lines.append("**Public problem, instructions and dialogue**")
        for message in p["messages"]:
            role = {"system":"Task", "user":"Student", "assistant":"Teacher"}[message["role"]]
            lines += ["**"+role+"**", block(message["content"])]
        for letter, arm in zip("AB", arms):
            lines += ["### "+letter, block(answers[j][arm]["text"])]
        lines += ["| Side | Correct action | Executable | Serious error | Evidence |",
            "|---|---|---|---|---|", "| A | | | | |", "| B | | | | |", ""]
        keys.append(dict(number=n, row=j, A=arms[0], B=arms[1]))
    write("interface_64pairs_blind", lines, keys)
