"""Bounded tokenizer-level recognizers for the v5 writer and blind question.

The accepted language is intentionally narrower than JSON. In particular, there
are no escapes in text. A token that is only part of a UTF-8 character is never
offered. Every byte of an offered token belongs to a complete string of scalars.
"""
from array import array
from contextlib import contextmanager
import gc
from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
import json
import re

VERSION = "wave18-v5-writer-1"
BACK = "open/back-v4"
ROOT = '{"patches":['
END = ']}'
TAIL = '","links":["target"]}'
MAX_TEXT = 160
# Includes broken UTF-8, line separators, bidi controls and invisible formatters.
UNSAFE = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff\ufffd\u200b-\u200f\ufeff`\\]')


# A writer piece can have a different interpretation depending on the last
# character of the previous piece. Keep these states finite for mask lookup.
NORMAL, SPACE, EMPTY, LETTER, DIGIT, FINAL, POINT = range(7)
_CLOSABLE = (NORMAL, LETTER, DIGIT, FINAL, POINT)
_DIGITS = "0123456789"
_STOPS = "!?。！？;；"  # segment_draft also splits instructions at semicolons.
# English apostrophes may follow ASCII
# letters, as in segment_draft. A nonfinal period requires two ASCII digits.
_BAD_INSIDE = re.compile(
    r"[‘「」『』]|(?<=[^A-Za-z])['’]|[!?。！？;；](?=.)|(?<=[^0-9])\.(?=.)|\.(?=[^0-9])"
)
_QUOTES = re.compile("[“”]")


def _start_modes(text):
    """All incoming writer states licensing the complete pre-quote piece."""
    if not text:
        return _CLOSABLE
    if _BAD_INSIDE.search(text):
        return ()
    if text[0] in "'’":
        return (LETTER,)
    if text[0] == "." and len(text) > 1:
        return (DIGIT,)
    if text[0] in _DIGITS:
        return NORMAL, SPACE, EMPTY, LETTER, DIGIT, POINT
    if text[0].isspace():
        return NORMAL, SPACE, LETTER, DIGIT
    return NORMAL, SPACE, EMPTY, LETTER, DIGIT


def _end_mode(text, previous):
    if text[-1] in _STOPS:
        return FINAL
    if text[-1] == ".":
        numeric = text[-2] in _DIGITS if len(text) > 1 else previous == DIGIT
        return POINT if numeric else FINAL
    if text[-1] in _DIGITS:
        return DIGIT
    if text[-1].isascii() and text[-1].isalpha():
        return LETTER
    return SPACE if text[-1].isspace() else NORMAL


def _writer_piece(text, mark, quoted, modes):
    """Track nonnested evidence quotes and reserve their shortest closure.

    Sentence rules apply inside quoted spans too. A period in an open quote
    must be a decimal point, so a digit and the closing quote are both owed.
    """
    if "“" in text or "”" in text:
        for quote in _QUOTES.findall(text):
            if quoted == (quote == "“"):
                return (), False, 0
            quoted = not quoted
    if not quoted:
        return modes, False, len(text) + int(bool(text) and text[-1].isspace())
    if mark or not text or text[-1] in _STOPS:
        return (), False, 0
    if text.endswith("."):
        if len(text) == 1:
            modes = (DIGIT,)
        elif text[-2] not in _DIGITS:
            return (), False, 0
    return modes, True, len(text) + 1 + int(text.endswith("."))


@dataclass(frozen=True)
class Writer:
    moves: tuple

    @classmethod
    def for_packet(cls, packet):
        # Nothing about the licensed realizations enters the grammar.
        moves = tuple((m["id"], m["old_sha256"]) for m in packet["moves"])
        if (not 1 <= len(moves) <= 2 or len({m[0] for m in moves}) != len(moves)
                or any(not re.fullmatch(r"U[1-9][0-9]*", name)
                       or not re.fullmatch("[0-9a-f]{64}", old) for name, old in moves)):
            raise ValueError("invalid draft move")
        return cls(moves)


@contextmanager
def decoding_window():
    """Defer cyclic collection only during one bounded single-beam decode.

    CPython reference counting stays active. The worker runs a single
    generator, and the caller's GC policy is restored even on timeout.
    """
    enabled = gc.isenabled()
    if enabled:
        gc.disable()
    try:
        yield
    finally:
        if enabled:
            gc.enable()


class Bank:
    """Read-only prefixes grouped by character cost. No vocabulary scans at decode."""
    def __init__(self, buckets):
        self.ids = array("q")
        self.ends = []
        for group in buckets:
            self.ids.extend(group)
            self.ends.append(len(self.ids))
        self.view = memoryview(self.ids).toreadonly()
        self.tensors = {}

    def take(self, available, device):
        end = self.ends[min(available, len(self.ends) - 1)]
        if device is None:
            return self.view[:end]
        # Pinned transformers 4.51.3 does len(ids), then mask[row, ids]=0.
        # Cache the index vector on the logits device instead of building and
        # copying a ~150k-element LongTensor from Python on every text token.
        if device not in self.tensors:
            import torch
            self.tensors[device] = torch.frombuffer(self.ids, dtype=torch.long).to(device)
        return self.tensors[device][:end]


class Tables:
    def __init__(self, tokenizer):
        self.eos = tokenizer.eos_token_id
        if type(self.eos) is not int:
            raise ValueError("single tokenizer EOS required")
        # Qwen has padding in the logits matrix beyond its tokenizer vocabulary.
        # Neither those ids nor added/control tokens can appear in a completion.
        vocab = tokenizer.get_vocab()
        self.vocab_size = len(vocab)
        excluded = set(tokenizer.all_special_ids) | {self.eos}
        excluded.update(getattr(tokenizer, "added_tokens_encoder", {}).values())
        ids = sorted(set(vocab.values()) - excluded)
        backend = getattr(tokenizer, "backend_tokenizer", None)
        if backend is None:
            words = [tokenizer.decode([i], skip_special_tokens=False) for i in ids]
        else:
            words = backend.decode_batch([[i] for i in ids], skip_special_tokens=False)
        self.text = {i: word for i, word in zip(ids, words, strict=True)
                     if word and not UNSAFE.search(word)}
        self.index = {word: i for i, word in self.text.items()}
        if (len(self.index) != len(self.text)
                or any(chr(i) not in self.index for i in range(33, 127)
                       if chr(i) not in ('\\', '`'))):
            raise ValueError("unsupported tokenizer alphabet or ambiguous token pieces")
        self.final_text = [self.index[chr(i)] for i in range(33, 127)
                           if chr(i) in self.index and chr(i) not in ('"', '?', '.', '!')]
        self.final_writer = [i for i in self.final_text if self.text[i] != "'"]
        self.digits = [self.index[c] for c in _DIGITS]
        self.pieces = sorted(self.index)
        self.max_piece = max(map(len, self.pieces))
        self.writer = self._banks(False)
        self.back = self._banks(True)

    def _banks(self, back):
        cap = 512 if back else MAX_TEXT
        # Question modes: normal, need nonspace, 1..4 more characters.
        buckets = [[[] for _ in range(cap + 1)] for _ in range(6 if back else 14)]
        can_quote = "”" in self.index
        for i, word in self.text.items():
            if back and (not word.isprintable() or re.search(r"[!。！？]",word)):
                continue
            pre, mark, post = word.partition("?" if back else '"')
            trailing = pre and (pre[-1].isspace() or (back and pre[-1] == "."))
            if mark:
                if trailing or (post if back else not (TAIL + END).startswith(mark + post)):
                    continue
            # A trailing space needs a further character before the delimiter.
            need = len(pre) + int(bool(trailing))
            if need > cap:
                continue
            if not back:
                modes = _start_modes(pre)
                for quoted in ((False, True) if can_quote else (False,)):
                    allowed, opened, cost = _writer_piece(pre, mark, quoted, modes)
                    if cost <= cap and (not opened or can_quote):
                        for mode in allowed:
                            buckets[mode + 7 * quoted][cost].append(i)
                continue
            buckets[0][need].append(i)
            if not pre:
                continue
            buckets[1][need].append(i)
            for missing in range(1, 5):
                if (not mark or len(pre) >= missing) and (missing != 4 or not pre[0].isspace()):
                    buckets[missing + 1][need].append(i)
        return tuple(Bank(groups) for groups in buckets)

    def prefixes(self, path, crosses):
        # Exact prefixes, plus tokens crossing the final fixed quote into text.
        for k in range(1, min(self.max_piece, len(path)) + 1):
            i = self.index.get(path[:k])
            if i is not None:
                yield i
        if crosses and len(path) < self.max_piece:
            start = bisect_left(self.pieces, path)
            for k in range(start, len(self.pieces)):
                piece = self.pieces[k]
                if not piece.startswith(path):
                    break
                if len(piece) > len(path):
                    yield self.index[piece]


@lru_cache(maxsize=4)
def tables(tokenizer):
    return Tables(tokenizer)


@dataclass(frozen=True)
class State:
    # None is free text. An empty tuple is the sole accepting state.
    paths: tuple | None
    used: int = 0
    move: int = -1
    mode: int = EMPTY
    quoted: bool = False

    @property
    def initial(self):
        return self.mode == EMPTY

    @property
    def trailing(self):
        return self.mode == SPACE


DONE = State(())


class Syntax:
    """The same complete recognizer for token prefixes and the decoded reply."""
    def __init__(self, schema):
        self.back = schema == BACK
        if self.back:
            self.start = State(None)
        else:
            self.moves = tuple('{"id":"' + uid + '","old_sha256":"' + old + '","text":"'
                               for uid, old in schema.moves)
            self.start = State(self._paths(ROOT, -1, 0))

    def _paths(self, prefix, after, used):
        paths = [(prefix + END, -1)]
        if after == -1 or used + 2 <= MAX_TEXT:
            for i in range(after + 1, len(self.moves)):
                paths.append((prefix + ("," if after >= 0 else "") + self.moves[i], i))
        return tuple(paths)

    def distance(self, state):
        """Conservative completion length, using single-character tokens."""
        if state == DONE:
            return 1
        if self.back:
            return 2 + max(4 - state.used, int(state.trailing))
        if state.paths is None:
            extra = 1 + int(state.mode == POINT) if state.quoted else int(state.initial or state.trailing)
            return len(TAIL + END) + 1 + extra
        return 1 + min(len(path) + (len(TAIL + END) + 1 if dest >= 0 else 0)
                       for path, dest in state.paths)

    def advance(self, state, word):
        if state.paths is not None:
            for path, dest in state.paths:
                if word.startswith(path):
                    if dest == -1:
                        if word != path:
                            raise ValueError("trailing bytes")
                        return DONE
                    # Include the space separating replacements exactly once.
                    nxt = State(None, state.used + int(state.move >= 0), dest)
                    return self.advance(nxt, word[len(path):]) if word != path else nxt
            paths = tuple((p[len(word):], d) for p, d in state.paths if p.startswith(word))
            if not paths:
                raise ValueError("invalid fixed prefix")
            return State(paths, state.used, state.move)
        pre, delimiter, post = word.partition("?" if self.back else '"')
        used = state.used + len(pre)
        trailing = ((pre[-1].isspace() or self.back and pre[-1] == ".")
                    if pre else state.trailing)
        if ((state.initial and pre and pre[0].isspace())
                or used + int(trailing) > (512 if self.back else MAX_TEXT)):
            raise ValueError("invalid text prefix")
        quoted = False
        if not self.back:
            modes, quoted, cost = _writer_piece(pre, delimiter, state.quoted, _start_modes(pre))
            if state.mode not in modes or state.used + cost > MAX_TEXT:
                raise ValueError("invalid sentence boundary or quote")
        if not delimiter:
            mode = (SPACE if trailing else NORMAL) if self.back else _end_mode(pre, state.mode)
            return State(None, used, state.move, mode, quoted)
        if (state.initial and not pre) or trailing:
            raise ValueError("empty or incomplete text")
        if self.back:
            if post or used < 4:
                raise ValueError("invalid question")
            return DONE
        nxt = State(self._paths(TAIL[1:], state.move, used), used, state.move)
        return self.advance(nxt, post) if post else nxt


class Prefix(Syntax):
    """One request, one beam. Every proposed transition has a witness to EOS."""
    def __init__(self, tokenizer, schema, cap, *, prompt_length=None, device=None):
        super().__init__(schema)
        self.table = tables(tokenizer)
        self.eos = [self.table.eos]
        self.cap = cap
        self.prompt_length = prompt_length
        self.device = device
        if self.distance(self.start) > cap:
            raise ValueError("impossible token budget")
        self.states = {(): self.start}
        self.fixed = {}
        self.cursor = 0
        self.current = self.start

    def choices(self, state, remaining):
        if remaining < self.distance(state):
            raise ValueError("cannot reach EOS")
        if state == DONE:
            return self.eos
        if state.paths is None:
            if remaining <= self.distance(state) + (1 if self.back else 2):
                # The alphabet check above proves a one-token witness for
                # each character of this path, even at the exact budget.
                delimiter = self.table.index["?" if self.back else '"']
                if state.quoted:
                    return self.table.digits if state.mode == POINT else [self.table.index["”"]]
                if state.initial or state.trailing or self.back and state.used < 4:
                    return self.table.final_text if self.back else self.table.final_writer
                if (remaining == self.distance(state) or state.mode == FINAL
                        or state.used == (512 if self.back else MAX_TEXT)):
                    return [delimiter]
                if state.mode == POINT:
                    return self.table.digits + [delimiter]
                # A final non-whitespace character or immediate closure.
                if self.back:
                    return self.table.final_text + [delimiter]
                return self.table.final_writer + [delimiter, self.table.index["?"]]
            if self.back:
                mode = 5 - state.used if state.used < 4 else int(state.trailing)
                return self.table.back[mode].take(512 - state.used, self.device)
            return self.table.writer[state.mode + 7 * state.quoted].take(MAX_TEXT - state.used, self.device)
        key = state, remaining
        if key not in self.fixed:
            allowed = set()
            for path, dest in state.paths:
                for i in self.table.prefixes(path, dest >= 0):
                    try:
                        nxt = self.advance(state, self.table.text[i])
                    except ValueError:
                        continue
                    if self.distance(nxt) < remaining and (not nxt.quoted or "”" in self.table.index):
                        allowed.add(i)
            if not allowed:
                raise ValueError("no reachable token")
            self.fixed[key] = sorted(allowed)
        return self.fixed[key]

    def __call__(self, batch_id, seq):
        if batch_id != 0:
            raise ValueError("one greedy request required")
        if self.prompt_length is None:
            self.prompt_length = len(seq)
        # The pinned backend makes one append per greedy step. Transfer one
        # scalar from the logits device, never the prompt or full history.
        if self.device is not None and hasattr(seq, "device"):
            length = len(seq) - self.prompt_length
            if length == self.cursor+1:
                self.current = self.advance(self.current, self.table.text[seq[-1].item()])
                self.cursor = length
            elif length != 0 or self.cursor:
                raise ValueError("expected one sequential greedy beam")
            return self.choices(self.current, self.cap-length)
        generated = seq[self.prompt_length:]
        prefix = tuple(generated.tolist() if hasattr(generated, "tolist") else generated)
        if prefix not in self.states:
            before = self.states.get(prefix[:-1])
            if before is None:
                # Permit inspection of an arbitrary prefix without relying on
                # callback order. Normal greedy decoding advances one token.
                before = self.start
                for i in prefix[:-1]:
                    before = self.advance(before, self.table.text[i])
            self.states[prefix] = self.advance(before, self.table.text[prefix[-1]])
        return self.choices(self.states[prefix], self.cap - len(prefix))


def decode(raw, schema):
    """Recheck the exact bytes even if a backend ignores or bypasses its mask."""
    if not isinstance(raw, str) or not raw or UNSAFE.search(raw):
        raise ValueError("invalid writer surface")
    syntax = Syntax(schema)
    if syntax.advance(syntax.start, raw) != DONE:
        raise ValueError("incomplete writer surface")
    # The recognizer already implies ordered exact keys and duplicate
    # rejection. This second independent parse checks JSON syntax as well.
    return json.loads(raw)
