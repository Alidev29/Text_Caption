"""Give each script word a time, from the words Whisper heard.

Script and heard words are lined up in order. Words that match (the same, or close enough
letter by letter) take the heard word's time; the script words between two matches share
the time of the speech between them, or are dropped when too little was said there to hold
them (the owner skipped them).
"""

import re
from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher

from textcaption.script import ScriptWord
from textcaption.words import Word

CLOSE = 0.75          # letter similarity for a close match ("اللي"/"الي", "الموضوع"/"موضوع")
MIN_MATCHED = 0.2     # fewer matches than this share of the script: wrong script for this clip
SKIP_MIN_WORDS = 3    # this many unmatched words with no speech around them: a skipped part
WORDS_PER_HEARD = 3   # a run needs at least one heard word per this many script words, or it was skipped
LOOKAHEAD = 10        # heard words searched for each script word's close match (keeps long clips fast)
MAX_REPEATS = 200     # a word heard more often than this is too common to anchor on

_MARKS = re.compile("[\\u064b-\\u0652\\u0670\\u0640]")  # diacritics, small alef, tatweel
_LETTERS = str.maketrans("أإآةىیک", "اااهييك")  # also Persian ی/ک, which Whisper sometimes writes
_NOT_A_LETTER = re.compile(r"[^\w]", re.UNICODE)


class ScriptMismatch(Exception):
    """The script does not match the speech in this clip."""

    def __init__(self, message: str, matched_share: float = 0.0):
        super().__init__(message)
        self.matched_share = matched_share


@dataclass
class Alignment:
    timed: list[tuple[ScriptWord, Word]]
    matched_share: float  # share of the script's longer words found in the speech


def plain(text: str) -> str:
    """The form both sides are compared in: "أَنَّ" → "ان", "المدرسة،" → "المدرسه", "The" → "the"."""
    return _NOT_A_LETTER.sub("", _MARKS.sub("", text).translate(_LETTERS)).lower()


def _long(word: str) -> bool:
    return len(word) > 2  # "في", "من", "و": too common to say where we are


def _exact_anchors(sp: list[str], hp: list[str]) -> list[tuple[int, int]]:
    """The longest chain of equal longer words, in order on both sides (best alignment overall,
    not the longest block first, which can lock onto a far-away copy of a repeated phrase)."""
    where = defaultdict(list)
    for j, w in enumerate(hp):
        if _long(w):
            where[w].append(j)
    pairs = [(i, j) for i, w in enumerate(sp) if _long(w) and len(where.get(w, ())) <= MAX_REPEATS
             for j in reversed(where.get(w, ()))]  # j descending: one heard word per script word
    # Longest increasing run of heard positions (patience sorting), keeping links to rebuild it.
    tails, tail_k, back = [], [], [None] * len(pairs)
    for k, (_, j) in enumerate(pairs):
        pos = bisect_left(tails, j)
        if pos == len(tails):
            tails.append(j)
            tail_k.append(k)
        else:
            tails[pos], tail_k[pos] = j, k
        back[k] = tail_k[pos - 1] if pos else None
    chain, k = [], tail_k[-1] if tail_k else None
    while k is not None:
        chain.append(pairs[k])
        k = back[k]
    return chain[::-1]


def _anchors(sp: list[str], hp: list[str]) -> list[tuple[int, int]]:
    """(script index, heard index) pairs in order: exact longer words, then close ones in the gaps."""
    exact = _exact_anchors(sp, hp)
    found = []
    edges = [(-1, -1)] + exact + [(len(sp), len(hp))]
    for (s0, h0), (s1, h1) in zip(edges, edges[1:]):
        h = h0 + 1
        for s in range(s0 + 1, s1):  # greedy, never crossing: each match moves both sides on
            for j in range(h, min(h1, h + LOOKAHEAD)):
                if sp[s] and hp[j] and SequenceMatcher(None, sp[s], hp[j]).ratio() >= CLOSE:
                    found.append((s, j))
                    h = j + 1
                    break
        if (s1, h1) != (len(sp), len(hp)):
            found.append((s1, h1))
    return found


def _spread(run: list[ScriptWord], start: float, end: float) -> list[tuple[ScriptWord, Word]]:
    """The run's words share start..end in proportion to their length."""
    total = sum(len(w.text) for w in run)
    out, t = [], start
    for w in run:
        step = (end - start) * len(w.text) / total
        out.append((w, Word(t, t + step, w.text)))
        t += step
    return out


def _place_run(run: list[ScriptWord], between: list[Word], a_end: float | None,
               b_start: float | None) -> list[tuple[ScriptWord, Word]]:
    """Times for unmatched script words between two matches (a_end/b_start None at the edges)."""
    if between:
        if len(between) * WORDS_PER_HEARD < len(run):
            return []  # far too little said here for these words: skipped
        return _spread(run, between[0].start, between[-1].end)  # only where the speech is
    if len(run) >= SKIP_MIN_WORDS or a_end is None or b_start is None or b_start <= a_end:
        return []  # nothing said here (or no time at all): skipped
    return _spread(run, a_end, b_start)  # a word or two Whisper ran together with its neighbours


def align_report(script: list[ScriptWord], heard: list[Word]) -> Alignment:
    sp, hp = [plain(w.text) for w in script], [plain(w.text) for w in heard]
    anchors = _anchors(sp, hp)
    long_words = sum(1 for w in sp if _long(w))
    matched = sum(1 for s, _ in anchors if _long(sp[s]))  # "في", "من" match anywhere: not counted
    share = matched / long_words if long_words else 0.0
    if not script or share < MIN_MATCHED:
        raise ScriptMismatch(f"{matched} of {long_words} longer script words matched", share)
    out: list[tuple[ScriptWord, Word]] = []
    edges = [None] + anchors + [None]  # None: before the first / after the last match
    for a, b in zip(edges, edges[1:]):
        run = script[(a[0] + 1 if a else 0):(b[0] if b else len(script))]
        if run:
            between = heard[(a[1] + 1 if a else 0):(b[1] if b else len(heard))]
            out += _place_run(run, between, heard[a[1]].end if a else None, heard[b[1]].start if b else None)
        if b:
            s, h = b
            out.append((script[s], Word(heard[h].start, heard[h].end, script[s].text)))
    return Alignment(out, share)


def align(script: list[ScriptWord], heard: list[Word]) -> list[tuple[ScriptWord, Word]]:
    return align_report(script, heard).timed
