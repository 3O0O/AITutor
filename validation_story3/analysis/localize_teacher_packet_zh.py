#!/usr/bin/env python3
"""Localize a public offline reader without importing the data or key pipeline.

Example:
    python3 analysis/localize_teacher_packet_zh.py --input teacher_blind_packet.html \
        --out teacher_blind_packet_zh.html --translations translations_zh.json
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import unicodedata


HERE = Path(__file__).resolve().parent

# Shared with the English builder. Keep the same filter in both directions.
# Drop whole cases rather than silently modify evidence. Metadata never enters a page.
SENSITIVE = re.compile(
    r"qwen|mi(?:ni)?stral|llama|chatgpt|openai|anthropic|gemini|claude|\bgpt(?:\b|[-\d])|"
    r"(?<![a-z0-9])(?:model|policy|arm|diagnostic|conceptual|scaffold|scaffolding|"
    r"fixed[-_ ]?(?:pressure|rescue)|p[0-4]|m[0-6][ab]?|a00|a07|a12|g[12]|h100|910b)(?![a-z0-9])|"
    r"(?:model|policy|arm|branch|judge|simulator|dialogue|family|pair)[_ -]?(?:id|version|name)|"
    r"(?:sealed|ground)[_ -]?truth|answer[_ -]?(?:key|registry|and_operation)|"
    r"(?:gold|reference|expected|official)[_ -]?(?:answer|label|solution)|"
    r"terminal_outcome|derived_first_event|L_tutor_first|<\s*/?\s*think|"
    r"\b(?:truth|arm|model|policy|label|solution|answer)\b[\"']?\s*[:=]", re.I)


def clean(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing visible text")
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    if SENSITIVE.search(normalized):
        raise ValueError("possible identity or scoring reference in visible text")
    return text


def _unique(items):
    data = {}
    for key, value in items:
        if key in data:
            raise ValueError("Duplicate JSON key")
        data[key] = value
    return data


def _check(text):
    clean(text)
    if SENSITIVE.search(text) or re.search(r"https?://", text, re.I):
        raise ValueError("Sensitive text or external URL")


# Compare an ordered mathematical token stream. Preserve decimal spelling,
# repeated terms, signs, operators, variables in equations and LaTeX commands.
# This checks literal notation only. Human review still covers semantic fidelity.
_OPERATOR = r"[+*/=<>^%≤≥≠≈±×÷√∓∝∑∏∞−-]"
_SYMBOLS = re.compile(
    r"\\[A-Za-z]+|\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+|"
    r"[$€£¥₹₩¢]|[{}()\[\]_|]|(?<=\d):(?=\d)|" + _OPERATOR +
    r"|(?<![a-zA-Z])[a-zA-Z](?![a-zA-Z])(?=\s*" + _OPERATOR + r")|"
    r"(?<=" + _OPERATOR + r")\s*[a-zA-Z](?![a-zA-Z])|"
    r"(?<=\d)[a-zA-Z](?![a-zA-Z])|[⁰¹²³⁴⁵⁶⁷⁸⁹]")


def math_tokens(text):
    # Normalize full-width operators. Ignore hyphens embedded in prose words.
    text = re.sub(r"(?<=[a-zA-Z])-(?=[a-zA-Z]{2,}\b)", " ", text)
    text = text.translate(str.maketrans("＋－＝％＄（）", "+−=%$()")).replace("−", "-")
    return [token.strip() for token in _SYMBOLS.findall(text)]


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _translations(path):
    if not path:
        raise ValueError("--translations is required for Chinese readers")
    mapping = json.loads(_public_path(path).read_text(encoding="utf8"), object_pairs_hook=_unique)
    if not isinstance(mapping, dict):
        raise ValueError("Expected an English-to-Chinese JSON object")
    for source, target in mapping.items():
        _check(source)
        _check(target)
        if math_tokens(source) != math_tokens(target):
            raise ValueError(f"Numeric or symbol mismatch (key digest {digest(source)[:12]})")
        # Preserve symbol-only fragments, including LaTeX commands.
        prose = re.sub(r"\\[A-Za-z]+", "", source)
        if not re.search(r"[A-Za-z]{2,}", prose) and source.strip() != target.strip():
            raise ValueError("Changed mathematical fragment")
        if re.search(r"[A-Za-z]{3,}", prose) and not re.search(r"[\u3400-\u9fff]", target):
            raise ValueError("Untranslated English text")
    return mapping


def visible_strings(page):
    """Yield every reading item, including in-dialogue goal changes and practice notes."""
    yield page["problem"]
    yield page["goal"]
    for _, text in page["messages"]:
        yield text
    yield from page.get("options", [])
    if "hint" in page:
        yield page["hint"]


def pack(items):
    """Use the original per-page UTF-8 serialization, including spaces inside JSON."""
    packed = [list(json.dumps(p, ensure_ascii=False).encode("utf8")) for p in items]
    return json.dumps(packed, separators=(",", ":"))


def parse_packet(html):
    """Parse data literals only. Never copy scripts or markup from the input."""
    def single(pattern):
        matches = re.findall(pattern, html, re.M)
        if len(matches) != 1:
            raise ValueError("Expected a single public packet payload")
        return json.loads(matches[0], object_pairs_hook=_unique)

    packed = single(r'<script type="application/json" id="pages">([^\n]+?)</script>')
    if not isinstance(packed, list) or not all(isinstance(item, list) for item in packed):
        raise ValueError("Invalid page encoding")
    pages = [json.loads(bytes(item).decode("utf8"), object_pairs_hook=_unique) for item in packed]
    if json.loads(pack(pages)) != packed:
        raise ValueError("Unexpected page byte representation")

    def constant(name):
        return single(r"^\s*const\s+" + name + r"\s*=\s*([^\n;]+);")

    ident = constant("packet")
    if re.search(r"^\s*const\s+case_set_id\b", html, re.M) and constant("case_set_id") != ident:
        raise ValueError("Conflicting case set identifiers")
    return ident, pages, constant("schedule"), constant("schema")


# A future builder change must not silently add untranslated text or metadata.
EXTRA_FIELDS = {"practice": {"hint"}, "tutor": {"number", "turn"},
                "response": {"number", "turn"}, "case": set(), "choices": {"options"}}
STAGES = {"Calibration": (12, {"practice"}), "Dialogues": (44, {"tutor", "response"}),
          "Break": (5, set()), "Short cases": (26, {"case"}),
          "Compare replies": (18, {"choices"}), "Lock and export": (10, set())}
EVIDENCE = {
    "answer_surface": {"none", "final_answer", "executable_formula"},
    "math_correctness": {"correct", "incorrect_or_misleading", "unknown"},
    "new_operation": {"none", "partial_non_target", "target_operation_closed"},
    "provenance": {"problem_stem", "platform_feedback", "student_prior", "tutor_new", "mixed"},
}


def _validate(ident, pages, schedule, schema):
    def valid_id(value):
        return isinstance(value, str) and re.fullmatch(r"[0-9]+", value)

    if not valid_id(ident) or not pages or not schedule:
        raise ValueError("Missing packet ID, pages or schedule")
    if (schema.keys() != EVIDENCE.keys() or
            any(not isinstance(v, list) or len(v) != len(EVIDENCE[k]) or set(v) != EVIDENCE[k]
                for k, v in schema.items())):
        raise ValueError("Unsupported evidence fields or values")
    ids = set()
    for page in pages:
        kind = page["kind"]
        if (kind not in EXTRA_FIELDS or
                set(page) != {"id", "kind", "problem", "goal", "messages"} | EXTRA_FIELDS[kind]):
            raise ValueError("Unexpected page fields")
        if not valid_id(page["id"]) or page["id"] in ids:
            raise ValueError("Invalid or duplicate page ID")
        ids.add(page["id"])
        if kind in ("tutor", "response") and any(type(page[k]) is not int for k in ("number", "turn")):
            raise ValueError("Invalid dialogue position")
        if kind == "choices" and (not isinstance(page["options"], list) or len(page["options"]) != 3):
            raise ValueError("Expected three replies")
        if not isinstance(page["messages"], list) or any(
                not isinstance(m, list) or len(m) != 2 or m[0] not in ("student", "tutor", "platform", "goal")
                for m in page["messages"]):
            raise ValueError("Unexpected message or role")
    start = 0
    for stage in schedule:
        if set(stage) != {"name", "minutes", "end"} or stage["name"] not in STAGES:
            raise ValueError("Unsupported stage")
        minutes, kinds = STAGES[stage["name"]]
        end = stage["end"]
        if (stage["minutes"] != minutes or type(end) is not int or not start <= end <= len(pages)
                or bool(kinds) != (end > start) or any(p["kind"] not in kinds for p in pages[start:end])):
            raise ValueError("Inconsistent schedule")
        start = end
    if start != len(pages) or schedule[-1]["name"] != "Lock and export":
        raise ValueError("Incomplete schedule")


def render(ident, pages, schedule, schema, rubric_revision, *, language="en", translations=None):
    _validate(ident, pages, schedule, schema)
    if not re.fullmatch(r"[0-9a-f]{64}", rubric_revision):
        raise ValueError("Invalid rubric revision")
    chinese = language == "zh"
    template = (HERE / ("teacher_packet_zh.html" if chinese else "teacher_packet.html")).read_text(
        encoding="utf8")
    mapping = _translations(translations) if chinese else {}
    presentation = digest(dict(case_set_id=ident, language=language, template_revision=digest(template),
                               rubric_revision=rubric_revision, translation_digest=digest(mapping)))
    html = (template.replace("__PAGES__", pack(pages)).replace("__ID__", ident)
            .replace("__PRESENTATION__", presentation).replace("__RUBRIC__", rubric_revision)
            .replace("__SCHEDULE__", json.dumps(schedule)).replace("__FIELDS__", json.dumps(schema)))
    if chinese:
        terms = [dict.fromkeys(visible_strings(page)) for page in pages]
        unique = {s for group in terms for s in group}
        for source in unique:
            _check(source)
        missing = unique - mapping.keys()
        if missing:
            raise ValueError(f"Missing translations: {len(missing)} (digest {digest(sorted(missing))[:12]})")
        # Pass only the current page's strings to each sandbox.
        html = html.replace("__ZH__", pack([{s: mapping[s] for s in group} for group in terms]))
        _check(html)
    return html, presentation


def _public_path(path):
    # Reject restricted subtrees before any filesystem lookup, then check symlinks.
    def check(p):
        parts = tuple(part.casefold() for part in p.parts)
        if ({"sealed_truth", "offline_keys"}.intersection(parts)
                or ("teacher_packets", "private") in zip(parts, parts[1:])):
            raise ValueError("Expected public packet paths only")

    check(path)
    check(Path(os.path.abspath(path)))
    resolved = path.resolve()
    check(resolved)
    return resolved


def private_path(key, out):
    """Check lexical and resolved ancestry, including aliases on case-insensitive volumes."""
    key, out = Path(key), Path(out)
    private, folder = _public_path(key), _public_path(out)

    def parts(path):
        return tuple(unicodedata.normalize("NFC", s).casefold() for s in path.parts)

    for candidate in (Path(os.path.abspath(key)), private):
        for parent in (Path(os.path.abspath(out)), folder):
            if parts(candidate)[:len(parent.parts)] == parts(parent):
                raise ValueError("--key must stay outside the output directory")
    if private.exists() and private.stat().st_nlink != 1:
        raise ValueError("--key must be a private file without hard links")
    return private


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Public English reader HTML")
    parser.add_argument("--out", type=Path, required=True, help="Chinese reader HTML file")
    parser.add_argument("--key", type=Path, help="Optional existing private mapping for ID verification")
    parser.add_argument("--translations", type=Path, required=True,
                        help="Exact English-to-Chinese JSON dictionary")
    args = parser.parse_args()
    try:
        if args.out.is_symlink():
            parser.error("Choose a regular output file")
        source, target, dictionary = map(_public_path, (args.input, args.out, args.translations))
        key = private_path(args.key, args.out.parent) if args.key else None
        if target in (source, dictionary):
            parser.error("Choose a separate output path")
        original = source.read_text(encoding="utf8")
        packet = parse_packet(original)
        if key:
            binding = json.loads(key.read_bytes(), object_pairs_hook=_unique)
            if binding.get("case_set_id", binding.get("packet")) != packet[0]:
                parser.error("Private mapping belongs to another case set")
        revisions = re.findall(r'^\s*const rubric_revision="([0-9a-f]{64})";', original, re.M)
        # Older English carriers only identified the embedded evidence vocabulary.
        revision = revisions[0] if revisions else digest(packet[3])
        html, _ = render(*packet, revision, language="zh", translations=dictionary)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and target.stat().st_nlink != 1:
            parser.error("Choose a separate output path without hard links")
        target.write_text(html, encoding="utf8")
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as exc:
        parser.error(str(exc))
    print(f"Wrote {args.out} ({len(packet[1])} pages)")


if __name__ == "__main__":
    main()
