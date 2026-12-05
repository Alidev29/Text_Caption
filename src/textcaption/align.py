"""Give each script word a time, from the words Whisper heard.

Script and heard words are lined up in order. Words that match (the same, or close enough
letter by letter) take the heard word's time; the script words between two matches share
the time between them, or are dropped when nothing was said there (the owner skipped them).
"""

import re
from difflib import SequenceMatcher

from textcaption.script import ScriptWord
from textcaption.words import Word

CLOSE = 0.75          # letter similarity for a close match ("اللي"/"الي", "الموضوع"/"موضوع")
MIN_MATCHED = 0.2     # fewer matches than this share of the script: wrong script for this clip
SKIP_MIN_WORDS = 3    # this many unmatched words with no speech around them: a skipped part
LOOKAHEAD = 10        # heard words searched for each script word's close match (keeps long clips fast)

_MARKS = re.compile("[\\u064b-\\u0652\\u0670\\u0640]")  # diacritics, small alef, tatweel
_LETTERS = str.maketrans("أإآةى", "اااهي")
_NOT_A_LETTER = re.compile(r"[^\w]", re.UNICODE)


class ScriptMismatch(Exception):
    """The script does not match the speech in this clip."""


def plain(text: str) -> str:
    """The form both sides are compared in: "أَنَّ" → "ان", "المدرسة،" → "المدرسه", "The" → "the"."""
    return _NOT_A_LETTER.sub("", _MARKS.sub("", text).translate(_LETTERS)).lower()


def _anchors(sp: list[str], hp: list[str]) -> list[tuple[int, int]]:
    """(script index, heard index) pairs, in order: exact matches, then close ones in the gaps."""
    exact = [(b.a + k, b.b + k) for b in SequenceMatcher(None, sp, hp, autojunk=False).get_matching_blocks()
             for k in range(b.size)]
    found = []
    edges = [(-1, -1)] + exact + [(len(sp), len(hp))]
    for (s0, h0), (s1, h1) in zip(edges, edges[1:]):
        h = h0 + 1
        for s in range(s0 + 1, s1):  # greedy, never crossing: each match moves both sides on
            for j in range(h, min(h1, h + LOOKAHEAD)):
                if sp[s] and SequenceMatcher(None, sp[s], hp[j]).ratio() >= CLOSE:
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


def align(script: list[ScriptWord], heard: list[Word]) -> list[tuple[ScriptWord, Word]]:
    sp, hp = [plain(w.text) for w in script], [plain(w.text) for w in heard]
    anchors = _anchors(sp, hp)
    if not script or len(anchors) < MIN_MATCHED * len(script):
        raise ScriptMismatch(f"{len(anchors)} of {len(script)} script words matched")
    out: list[tuple[ScriptWord, Word]] = []
    edges = [None] + anchors + [None]  # None: before the first / after the last match
    for a, b in zip(edges, edges[1:]):
        run = script[(a[0] + 1 if a else 0):(b[0] if b else len(script))]
        if run:
            between = heard[(a[1] + 1 if a else 0):(b[1] if b else len(heard))]
            if between or len(run) < SKIP_MIN_WORDS:  # said (maybe in other words): keep
                start = heard[a[1]].end if a else (between[0].start if between else heard[b[1]].start)
                end = heard[b[1]].start if b else (between[-1].end if between else heard[a[1]].end)
                out += _spread(run, start, max(start, end))
        if b:
            s, h = b
            out.append((script[s], Word(heard[h].start, heard[h].end, script[s].text)))
    return out
