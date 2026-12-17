"""Convert supported mathematical notation after faithfully decoding JSON strings."""
import json
import re

OPS = {"times":"*", "cdot":"*", "div":"/", "le":"<=", "leq":"<=", "ge":">=", "geq":">=",
       "leqslant":"<=", "geqslant":">=", "neq":"!=", "ne":"!=", "gt":">","lt":"<"}
COMMAND = re.compile(r"\\(?:"+"|".join([*OPS,"frac","dfrac","tfrac","pmod","equiv","left","right"])+r")(?![a-zA-Z])|\\[()\[\]]")
FRACTION = re.compile(r"\\(?:dfrac|tfrac|frac)\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
OP = re.compile(r"\\([a-zA-Z]+)")

def normalize(text):
    text=re.sub(r"\\(?:left|right)(?=\s*[()\[\]])","",text)
    text=re.sub(r"\\[()\[\]]","",text)
    text=re.sub(r"\$([^$\n]+)\$",lambda m:m[1] if not re.match(r"\d.*\b(?:and|or|for)\b",m[1]) else m[0],text)
    text=OP.sub(lambda m:OPS.get(m[1],m[0]),text)
    # Common TeX double braces around a single atom are redundant.
    text=re.sub(r"\{\{([A-Za-z0-9_.]+)\}\}",r"{\1}",text)
    while FRACTION.search(text):text=FRACTION.sub(r"((\1)/(\2))",text)
    return text

def json_text(text):
    """Repair only known invalid escapes inside quoted strings on an actual decoder failure."""
    try:json.loads(text)
    except json.JSONDecodeError as exc:
        if not exc.msg.startswith("Invalid \\escape"):raise
    else:return text
    out=[];quoted=False;i=0
    while i<len(text):
        ch=text[i]
        if quoted and ch=="\\" and i+1<len(text):
            following=text[i+1]
            if following not in '"\\/bfnrtu' and COMMAND.match(text,i):
                out.append("\\")
            out.append(text[i:i+2]);i+=2
        else:
            out.append(ch);i+=1
            if ch=='"':quoted=not quoted
    repaired="".join(out)
    json.loads(repaired)
    return repaired
