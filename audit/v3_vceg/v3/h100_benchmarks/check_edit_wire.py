"""Exercise the production parser for the edit wire on the allocated debug node."""
import hashlib
import json
import os
from pathlib import Path
import socket

from transformers import AutoTokenizer
import torch
import port_grammar


def accepts(payload, tokenizer):
    parser = port_grammar.wire_parser(tokenizer, port_grammar.EDIT)
    for char in json.dumps(payload, ensure_ascii=False, separators=(",", ":")):
        if char not in parser.get_allowed_characters():
            return False
        parser = parser.add_character(char)
    return parser.can_end()


def accepts_tokens(payload, tokenizer):
    allowed = port_grammar.allowed_tokens(tokenizer, port_grammar.EDIT)
    prefix = tokenizer.encode("Return JSON.\n", add_special_tokens=False)
    wire = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    for token in tokenizer.encode(wire, add_special_tokens=False) + [tokenizer.eos_token_id]:
        if token not in allowed(0, torch.tensor(prefix)):
            return False
        prefix.append(token)
    return True


def main():
    tokenizer = AutoTokenizer.from_pretrained(Path.cwd()/"models/Qwen2.5-7B-Instruct", local_files_only=True)
    checks = {}
    for label, char, length in (("ascii_at_limit","a",100), ("unicode_at_limit","题",100),
                                ("one_over","a",101), ("observed_overlength","a",110)):
        text = char * (length - 1) + "?"
        payload = dict(unit=0, operation="REPLACE_UNIT", question=text)
        allowed = accepts(payload, tokenizer)
        token_allowed = accepts_tokens(payload, tokenizer)
        assert token_allowed == allowed, (label, token_allowed, allowed)
        assert allowed == (length <= 100), label
        checks[label] = dict(characters=length,accepted=allowed,token_accepted=token_allowed)
    assert accepts({"abstain":"No safe edit."}, tokenizer)
    assert accepts_tokens({"abstain":"No safe edit."}, tokenizer)
    checks["abstention"] = dict(accepted=True,token_accepted=True)
    job = os. environ["SLURM_JOB_ID"]
    digest = hashlib.sha256(Path(port_grammar.__file__).read_bytes()).hexdigest()
    receipt = dict(job=job, step=os. environ["SLURM_STEP_ID"], node=socket.gethostname(),
                   grammar_sha256=digest,checks=checks)
    dst=Path.cwd()/"outputs/wave3-diagnostics"/job/"grammar-wire-check.json"
    tmp=dst.with_suffix(".partial")
    tmp.write_text(json.dumps(receipt, indent=2))
    tmp.replace(dst)
    print(json.dumps(receipt))


if __name__ == "__main__":
    main()
