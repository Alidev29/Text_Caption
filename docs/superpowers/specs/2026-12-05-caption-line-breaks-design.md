# Caption line breaks: no connector word at the end of a line (Design)

## Intent

In the owner's captions, lines end with words that belong to what comes next, so the
line reads cut off and the next one starts mid-phrase. Examples from the owner's clip:

```
تكون هذه المهام بسيطة مثل تحريك الاشياء او
انسان اهلي يمشي ويتكلم مثل البشر لكن في
```

Goal: a caption line never ends with such a word; it moves to the start of the next line.

## Rules (owner)

- A line holds at most 42 characters (unchanged).
- If the line would end with a word from the list below, that word moves to the next
  line, and so does the word before it if it is on the list too ("لكن في"). The moved
  words count toward the next line's 42 characters.
- Not part of this change (owner): choosing where to break from the speaker's short
  pauses. Too likely to give wrong breaks.

## The word list (agreed in the conversation)

او، و، لكن، بس، ثم، عشان، لان، اذا، لما، حتى، يعني، مثل، في، من، على، الى، عن، مع،
بين، هذا، هذه، اللي

Matching ignores hamza forms (أو/او, إلى/الى, لأن/لان) and punctuation stuck to the word.

English (owner, for English or mixed clips), any letter case:
a, an, the, and, or, but, because, if, when, than, of, to, for, with, from, at, by,
about, into, which, who

Left out on purpose, because they often end a sentence: in, on ("log in", "go on"),
so ("I think so"), this, that ("I like that").

## Approaches

- **A, step back at the break (chosen by the owner):** fill the line as today; when it
  must break, step back over list words. Small change to `captions.split_lines`, easy to read.
- B, score every possible break (pauses, list words, balanced lengths): smarter, but more
  code and numbers to tune. Not chosen.
- C, lower the pause threshold: changes nothing for fast speech and makes tiny lines for
  hesitant speech. Not chosen.

## Kept as today (builder's call)

- The 6-second limit per line, the new line after a 0.6 s silence, and the break after
  punctuation. These existed before and are not the "pauses" the owner excluded (which
  was the new idea of picking the break point from short pauses).
- "اليوم" is not on the list: it can end a sentence ("سويته اليوم"). So the owner's first
  example ("…وبركاته اليوم") stays as it is. The owner can add it.

## Left to the builder

- A line made only of list words (e.g. "و في" before a long silence) stays as it is: nothing moves.
- The 6-second limit still applies after moving words (the line that receives them can
  break again).
