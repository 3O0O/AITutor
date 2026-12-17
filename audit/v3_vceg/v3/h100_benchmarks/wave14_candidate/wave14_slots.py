"""Reject public answer obligations the numeric IR cannot discharge."""
import re

BLANKS = re.compile(r"（\s*）|\(\s*\)|_{3,}")
DECIMAL_DIRECTION = re.compile(r"小数点[^。！？]{0,30}向(?:左|右)?(?:平)?移")
ENUM = re.compile(r"[（(]\s*\$*\s*(\d+)\s*\$*\s*[）)]")
CERTAINTY = re.compile(r"(?:probability|\bP\s*\()[^.?!]{0,100}?(?:equal(?:s| to)?|=|of|is)\s*(?:1\b|one\b|100\s*%)|with certainty|almost surely|概率(?:等于|为)\s*1",re.I)

def check_public_slots(stem, arity):
    if CERTAINTY.search(stem):
        raise ValueError("Probability-one coverage requires a certified all-outcomes model; existential numeric optimization is insufficient")
    blanks=len(BLANKS.findall(stem))
    if DECIMAL_DIRECTION.search(stem):
        # Some XES exports erase the underlines in 向[ ]移动[ ]位，变为[ ].
        if re.search(r"向移动|向平移|向\s*(?:（\s*）|_{3,})",stem):
            raise ValueError("A missing direction is categorical; the numeric IR cannot certify every requested slot")
    enumerated=ENUM.findall(stem)
    if "奇数还是偶数" in stem and enumerated==[str(i+1) for i in range(len(enumerated))]:
        blanks=max(blanks,len(enumerated))
    if arity<blanks:
        raise ValueError(f"Public stem requires {blanks} answer slots; requested has {arity}. Preserve all slots in order.")
