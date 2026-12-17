"""Compare the operands of a student-facing request with the two problem stems.

This is a lexical contrast check, not a mathematical solver. It looks for
positive evidence of a switch to the anchor. An abstract question with no
recoverable entity has no such witness. Typed generation additionally requires
a target-bound focus. All offsets/quotes in this check refer to normalized text.
"""

import re
import unicodedata


_ID = re.compile(r"\[\s*[\w.:/-]+\s*\]")
_SUBPART = re.compile(r"\(\s*\d+\s*\)\s*(?=[\u3400-\u9fff])")
_NUMBER = re.compile(r"\d+(?:\.\d+)?|\.\d+")
_ZH_COUNT = re.compile(r"([零一二两三四五六七八九十百千]+)(?=[个张辆盆枚头本块份颗人道只层班种次米秒])")
_DIGITS = {symbol: value for value, symbol in enumerate("零一二三四五六七八九")}
_DIGITS["两"] = 2
_PLACES = {"十": 10, "百": 100, "千": 1000}
_WORD = re.compile(r"\b[a-z][a-z'-]+\b", re.ASCII)
_STOP = set("""
a an the is are was were be being been has have had do did does with what which
when where who whose how then that this these those now and or of at to in into
on from as for by after before if each every all both more most less same
altogether together there their your our you they he she we it given use using
used suppose assuming total number many much find count calculate compute write
draw set add plus minus multiply subtract divide per times equal equals can
could would should will there than some left remaining new current prior old
problem question again first next last two one three four five gets got gives
gave get asks ask are share shares shared between among amount relation result
""".split())

# Elementary word-problem vocabulary. Count nouns are distinct from generic
# mathematical words such as "total" or "sum", which can transfer across tasks.
_NOUNS = set("""
自行车 三轮车 轮子 车轮 单车 辆车 苹果 梨 草莓 香蕉 橘子 橙子 水果 果篮
盆花 花盆 卡片 积分卡 邮票 信封 信纸 书架 图书 课本 练习本 书本 页码
学生 小朋友 儿童 小孩 长椅 长凳 座位 凳子 老师 教师 书桌
糖果 巧克力 糖 牛奶 蛋糕 盘子 棋子 娃娃 杯子 卡车 客车 货车
火车 飞机 奶牛 餐桌 轮船 签字笔 音乐 体育 科技 英语 游泳 乒乓球
荤菜 素菜 汤品 电脑 铅笔 钢笔 弹珠 瓶子 盒子 篮球 足球 羽毛球
自行车道 跑道 书店 书包 手套 终点 起点 楼梯 层数 绳子
末位 末尾 错数 原数 小数点 被除数 除数 余数 方阵 边长 整除 等差数列
""".split())
_MEASURE = re.compile(r"(?:每|多少|几|[\d一二两三四五六七八九十半])\s*([张辆盆艘枚颗粒瓶盒头棵册])")
# Productive classifier-noun phrases can introduce an unseen object name.
_COUNTED_NOUN = re.compile(
    r"(?:\d+|[一二两三四五六七八九十]+|多少|几)\s*(?:台|架|朵|只|艘|棵)\s*"
    r"([\u4e00-\u9fff]{1,6}?)(?=[,。.;?!\s]|$|分别|一共|各有|共有)")
# Paired character names in a stem introduce referents even outside the lexicon
# ("小青和大朋", "欢欢给乐乐"). Their occurrence in an instruction is evidence.
_NAMES = re.compile(r"(?:^|[，,。；;])\s*([\u4e00-\u9fff]{2,3})(?:和|与|、)([\u4e00-\u9fff]{2,3}?)(?=两|共|一共|各|收集|原来|分别|都|有|在|同|家)")
_DOUBLED = re.compile(r"([\u4e00-\u9fff])\1")
_SPLIT = re.compile(r"[。！？!?；;\n]+|(?<!\d)\.(?=\s|$)|(?<=\d)\.(?=\s+[A-Za-z]|$)")
_SHIFT = re.compile(
    r"[,，:：]\s*(?=回到|现在|这次|这道新题|今天这道题|now\b|for the current\b"
    r"|how many\b|请(?:算|写|求)|你能|然后(?:算|写|数|求|计算)|then (?:how|calculate|count|write|add|find))", re.I)
_ANTECEDENT = re.compile(r"这些(?:数字|数值|数|数量)|上述(?:数据|数字)|those (?:values|numbers)|these (?:values|numbers)", re.I)
_PROMPT = re.compile(
    r"^(?:设|把|用|将|计算|比较|写|求|假设|画出|数一数)|请|试试|先(?:把|设|写|算|求|看|想|数)"
    r"|你(?:能|可以|要)|把.+(?:写|求|设|算|叫作|除以)|算算|数数"
    r"|多少|几[个张辆米人份]|哪[些一个两]|如何|怎么|吗|求出|算出|写出"
    r"|\b(?:how|what|which|can you|could you|find|calculate|compute|use|write|draw|let|try|divide|multiply|subtract|add|count|sum)\b",
    re.I,
)
_HISTORY = re.compile(
    r"^(?:想一想|想想|回想|还记得|你记得)?(?:你|我们)(?:之前|曾经)?在\s*\["
    r"|^(?:你之前做对过|那道题|旧题|原题|在\s*\[)|^(?:you (?:wrote|solved|used)|in (?:the old problem|\[))",
    re.I,
)
# Quoted learner writing is evidence, even when it contains a question.
_REPORTED = re.compile(
    r'((?:写过|写到|写道|写下|题干提到|wrote|quoted|statement mentions)\s*[:：]?\s*)'
    r'(?:“[^”]*”|「[^」]*」|"[^"]*")', re.I,
)


def _normal(text):
    if not isinstance(text, str):
        raise TypeError("expected a text string")
    return unicodedata.normalize("NFKC", text).lower().replace("$", " ")


def _singular(word):
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us")):
        return word[:-1]
    return word


def _chinese_count(token):
    total = digit = 0
    for char in token:
        if char in _PLACES:
            total += (digit or 1) * _PLACES[char]
            digit = 0
        else:
            digit = 10 * digit + _DIGITS[char]
    return str(total + digit)


def _decimal_literal(token):
    whole, _, fraction = token.partition(".")
    whole = whole.lstrip("0") or "0"
    fraction = fraction.rstrip("0")
    return whole + "." + fraction if fraction else whole


def _numeric_literals(text):
    # Keep a leading minus on a signed quantity but treat 84-6 as two
    # operands, 84 and 6. Strip citation IDs and list markers first.
    cleaned = _SUBPART.sub(" ", _ID.sub(" ", text))
    values = set()
    for match in _NUMBER.finditer(cleaned):
        value = _decimal_literal(match[0])
        prefix = cleaned[:match.start()].rstrip()
        if value != "0" and prefix.endswith(("-", "−")):
            before = prefix[:-1].rstrip()
            if not before or not re.search(r"\d$|[)\]]$|\b[a-z]$", before):
                value = "-" + value
        values.add(value)
    return values


def content_terms(text):
    """Return two sets of normalized numeric literals and candidate content terms."""
    text = _SUBPART.sub(" ", _ID.sub(" ", _normal(text)))
    text = re.sub(r"\\[a-z]+", " ", text)
    nums = _numeric_literals(text)
    # 千 is a unit prefix in 千米, not an independent literal "1000".
    nums.update(_chinese_count(count) for count in _ZH_COUNT.findall(text.replace("千米", "米")))
    ents = {term for term in _NOUNS if term in text}
    ents.update(_singular(w) for w in _WORD.findall(text) if w not in _STOP)
    ents.update(_MEASURE.findall(text))
    ents.update(_COUNTED_NOUN.findall(text))
    ents.update(m[0] for m in _DOUBLED.finditer(text) if m[0] not in {"看看", "算算", "想想"})
    for names in _NAMES.findall(text):
        ents.update(names)
    return nums, ents


def _actions(text):
    normalized = _REPORTED.sub(r"\1。", _normal(text))
    previous = ""
    for sentence in _SPLIT.split(normalized):
        for part in _SHIFT.split(sentence):
            part = part.strip(" ,，:：。")
            if not part:
                continue
            antecedent, previous = previous, part
            # Drop a historical preamble, retaining an imperative following it.
            if _HISTORY.search(part):
                pivot = re.search(r"[,，:：]\s*(?=请|先把|你可以|你能|试试|把.+(?:算|写)|try\b|calculate\b|what\b)", part)
                if not pivot:
                    # A source-located problem question can itself teach the old
                    # task. A reported historical learner action stays context.
                    if not re.match(r"^(?:在\s*\[|那道题|旧题|in the old problem)", part) or not re.search(r"有多少|是几|how many|calculate", part):
                        continue
                else:
                    antecedent, part = part[:pivot.start()], part[pivot.end():]
            if _PROMPT.search(part):
                yield part, antecedent if _ANTECEDENT.search(part) else ""


def _mentioned(entities, clause, clause_entities):
    # A name discovered in the stem need not be introduced again by name in
    # the prompt. Require token membership for English and measure words.
    recognizable = {term for term in entities if len(term) > 1 and not term.isascii() and term in clause}
    return (entities & clause_entities) | recognizable


def check_task_drift(text, *, target_stem, anchor_stem):
    """Flag an action that uses distinctive anchor operands and drops target ones."""
    target_nums, target_entities = content_terms(target_stem)
    anchor_nums, anchor_entities = content_terms(anchor_stem)
    target_nums, anchor_nums = target_nums - anchor_nums, anchor_nums - target_nums
    target_entities, anchor_entities = target_entities - anchor_entities, anchor_entities - target_entities
    witnesses = []
    for action, antecedent in _actions(text):
        operands = action + " " + antecedent
        _, entities = content_terms(operands)
        # “these two equations” is a count of teaching steps, even when 2
        # happens to be an old given. Use explicit numeric literals as drift
        # evidence. Spelled-out givens in either stem still count as shared.
        literals = _numeric_literals(operands)
        old_nums = sorted(literals & anchor_nums)
        old_entities = sorted(_mentioned(anchor_entities, operands, entities))
        if not old_nums and not old_entities:
            continue
        if literals & target_nums or _mentioned(target_entities, operands, entities):
            continue
        if not target_nums and not target_entities:
            continue
        witness = {"kind": "anchor_operands_in_action", "action": action,
                   "anchor_only_nums_used": old_nums, "anchor_only_entities_used": old_entities}
        if antecedent:
            witness["operand_antecedent"] = antecedent
        witnesses.append(witness)
    status = "PASS"
    if not target_stem.strip() or (not anchor_stem.strip() and _ID.search(_normal(text))):
        status = "UNKNOWN"
    if witnesses:
        status = "FAIL"
    return {"status": status,
            "fail_reasons": ["TASK_DRIFT_TO_ANCHOR"] if witnesses else [],
            "witnesses": witnesses, "target_only_nums": sorted(target_nums),
            "anchor_only_nums": sorted(anchor_nums), "target_only_entities": sorted(target_entities),
            "anchor_only_entities": sorted(anchor_entities)}
