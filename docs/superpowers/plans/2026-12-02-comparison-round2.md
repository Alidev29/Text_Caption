# Comparison build, round 2

## Round 1 results (owner's laptop, 78 s clip read from a script)

Laptop: one integrated AMD Radeon chip (496 MB own memory), 7.4 GB RAM.

| Run | Word errors | Min/hour (original audio) | Min/hour (cleaned audio) |
|---|---|---|---|
| A turbo, graphics | 30% | 41 | 30 |
| B turbo, CPU | 18% | 42 | 51 |
| C Gulf/Saudi model, graphics | 28% | 75 | 113 |
| D turbo, graphics, mixed prompt | 19% | 33 | 44 |

Word errors ignore hamza, diacritics and punctuation. Cleaned audio made turbo worse
(B 33%, D 24%), so the app should get the original audio.

Decisions:
- The Gulf/Saudi model is out: too slow and it invents words. It is no longer packaged.
- turbo with the mixed-language prompt is the base: without it, the graphics runs wrote
  English words in Arabic letters.
- Speed is close to the 40 min/hour limit and varies a lot between runs.

## Round 2

All runs use turbo with a prompt:

| Run | Device | Prompt | Decoding |
|---|---|---|---|
| A | graphics | 1 (round 1) | beam search (whisper-cli default, 5 beams) |
| B | graphics | 1 | greedy (`-bs 1`) |
| C | graphics | 2 (hamza + punctuation) | beam search |
| D | graphics | 2 | greedy |
| E | CPU | 2 | greedy (speed of the CPU fallback) |

The owner runs a 5-10 minute clip of original audio, so the speed is measured over
more than a minute. The result picks the decoding mode and prompt for the full app.
