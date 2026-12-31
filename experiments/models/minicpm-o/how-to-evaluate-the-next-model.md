# How to evaluate the next model

Shortened from what GPT-6.3 Astra wrote down after it had worked on MiniCPM-o 5.5 with 12 helpers for four hours, and from our own mistakes with it.

**1. First ask in the form the model likes.** One tool, its natural way to write an answer, examples from its maker. Our first score for short commands was 26 of 60; the same model got 55 when asked rightly. Do not call a score low before you have tried this. Look for limits that are only defaults, too: this engine showed the model each picture as one small tile, and it hit nothing.

**2. Check that the question arrives.** Three cheap controls, each of which can fail for one reason only:
- Ask in words, then with a picture, then in words again. Here this showed that text beside a picture got lost on the way.
- Move a single button over an empty page. If it is hit everywhere, the coordinates are sound and the trouble is somewhere else (here: small, dense text).
- Send silence, a still screen, a moving pointer. Nothing should happen. A pointer alone made this model click.

**3. Write down what counts as right before you try prompts.** Name the failures apart: nothing done, the wrong thing, too early, twice, done although nobody asked. Every input needs a result, also those where the right answer is to do nothing.

**4. Split the material by what could leak.** The same sentence in two voices, or all targets of one page, belong on the same side. Eleven pages are eleven examples, not 172. Keep one exam out of reach: somebody else holds it, gives only totals, and only a few times. Search the finished program for the questions.

**5. Find out where it gets lost.** For clicks: is the right region found, is the right word picked, is the point placed well? For speech: did it hear, did it decide to act, did it run out of room? For example, the right place was among the first eight proposals 70 times of 71, but came first only 58 times. So choosing was worth the work, looking harder was not.

**6. Compare pairs, not totals.** Which cases were won, which lost? The same 15 pictures gave 11 and 9 hits on two runs. A trick that saves three known failures can lose ten others.

**7. Keep two clocks.** How long the model works, and how long the user waits from the last word. Leave out every run that had to share the machine. Pictures the server has seen before look falsely fast.

**8. Treat a pause as an experiment.** Take one beginning and let it go on in three ways: nothing more, a correction after three seconds, a new command. Whoever acts at once must be wrong on one of them. No faster model solves this; only waiting, a clear sign from the speaker, or steps that can be undone.

**9. Measure what "thinking" really does.** Check that the setting has an effect, count the tokens, and give the answer its own room after the thinking. More thinking helped a doubtful ear (60 to 71 of 76) and did nothing for the eye.

**10. Always keep the plain version beside it.** Some gains vanish against a model that simply gets a second chance.

**What was a waste here:** wording prompts while part of the input was being dropped; averaging coordinates when the wrong line had been chosen; more tiles (a finer grid bent the horizontal scale); the version twice as large (Q8 was no better: 105 against 98 of 172 places, 166 against 169 of 180 clips); boxes instead of points.
