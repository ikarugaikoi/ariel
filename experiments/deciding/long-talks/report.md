# The report (30 December)

46 talks by chance, 49 sentences each, every one done in all four ways (2,254 sentences a way, none broken off). Plan written beforehand ([plan.md](plan.md)); tasks and judging were not changed on the way. Intervals: whole talks resampled, 95 %. Translated and shortened; every number is printed by `analyze.py`.

| | thoughts gone, 24 sentences (as it was) | thoughts kept, 24 | thoughts gone, all | thoughts kept, all |
|---|---|---|---|---|
| sentences that need something from before (1,012) | 53.3 % | 59.3 % | 81.3 % | 86.5 % |
| of these, sentence 1–24 | 78.5 % | 84.9 % | 76.3 % | 84.4 % |
| of these, sentence 25–36 | 57.1 % | 59.0 % | 81.8 % | 87.7 % |
| of these, sentence 37–49 | 41.4 % | 50.0 % | 82.9 % | 86.5 % |
| sentences that need nothing (1,242) | 94.1 % | 94.7 % | 93.5 % | 93.6 % |
| all sentences | 75.8 % | 78.8 % | 88.0 % | 90.4 % |
| mean seconds a sentence, four ways at once | 8.7 | 11.5 | 8.9 | 10.4 |
| sentences in which it thought until the limit | 1 | 78 | 2 | 17 |

The three questions of the plan (sentences that need something from before):

1. **Length of memory.** Remembering all: +27.6 points (24.9 to 30.4).
2. **Earlier thoughts.** Keeping them: +5.6 points (3.5 to 7.7), mostly from "what was it before the change" (`old`: +15.6). No gain for rules the user laid down, nor for what Ariel had said or worked out itself. About 2 s slower a sentence (1.7 to 2.7).
3. **Together.** They do not depend on each other (−0.9, −3.9 to 2.2).

Added after the results were seen, so only a hint:

- "How much are rent and food together?" in the table, 46 questions: a wrong sum told without one look at the table in 9 % (24 sentences) and 20 % (all) with the thoughts gone, in 37 % and 43 % with them kept. The numbers in such an answer are made up. Few questions, wide intervals.
- Wrong and said as if it were right, all sentences: 8.7, 12.4, 5.8 and 6.2 %.

To be careful about:

- The table is hard to find on the made-up desktop, so all four ways are poor at it (about half). Without the table: memory +28.4 points, thoughts +6.5.
- Nothing past the 49th sentence was measured. A made-up desktop, typed and not spoken.

**Decision:** remember everything, go on throwing the earlier thoughts away. Forget by length (200,000 tokens), not by the number of sentences.

Measured alone afterwards: with 24,000, 65,000, 110,000 and 210,000 tokens of talk before it, the first word of the next answer came after 0.27, 0.32, 0.37 and 0.50 s. Only the first sentence after the model has been loaded anew has to read everything: 1.1, 5.9, 11.9 and 24.9 s. (From our notes; the raw times were not kept.)

And with the change built in, on eight new talks (`scores-later.csv`): 66 of 88 of the sentences that need something from before; after 147 sentences of other talks 64 of 88, and no slower.

**Corrected on 1 January:** the first version of this report gave 10.6, 13.2, 10.6 and 12.3 s a sentence. The script had counted sentences that take no time at all ("stop the music", done without the model) as 90 s. The differences between the ways stay the same.
