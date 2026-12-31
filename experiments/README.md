# What we tried

[中文](README.zh-CN.md)

In the days when Ariel was made (27 December 2026 to 1 January 2027) we tried some thirty-odd things. Some worked, some did not. All of it is written down here.

**As much detail as you want:**

1. **Only what was tried and whether it worked**: the tables on this page.
2. **The scores**: follow the name in a row. There you find the comparison, what we took from it, and what the test does not show.
3. **To do it yourself**: each attempt has a folder with the scripts and the raw scores.

**What is most worth knowing:**

- Whether the instructions suit the model matters more than the size of the picture or the choice of the model.
- A little thinking is the best bargain. None at all costs many right answers, more only costs time.
- Remembering the whole conversation is much better than the last 24 sentences, and no slower.
- What makes it fast is doing things **at the same time**: write down while listening, think while listening. Every attempt to look at less of the screen cost right answers.
- A screen on which things move, and a person who really speaks, are nothing like a quiet made-up desk and synthetic voices. What has only been tested on the latter may fail at once on the former.

## Which model → [details](models/README.md)

| Tried | Outcome | |
|---|---|---|
| [Long or short instructions for the model](models/README.md#1-a-long-prompt-or-a-short-one) | clicking on 60 targets: 11 hit with the original's long prompt (not written for Qwen), 43 with our short one | ✅ short |
| [Glimmer 1.5 instead (local, too)](models/README.md#2-glimmer-15) | points better (all of 116, Qwen4 107), but a small job takes 11 s instead of 3.5 | ❌ |
| [Claude Haiku 5.5, Sonnet 5.6 instead (online)](models/README.md#3-claude-haiku-55-and-sonnet-56) | both did all 24 small jobs; Haiku 2.8 s and about $0.002 each, Sonnet 3.2 s and about $0.03 | ✅ Haiku, as a choice in the menu |
| [MiniCPM-o 5.5, ears and eyes in one](models/README.md#4-minicpm-o-55-ears-and-eyes-in-one) | [improved with much work](models/README.md#how-it-was-improved), clicks 53 → 111 of 140, 125 with a text finder; Qwen4 127; 22 GB more memory | ❌ |
| [Agent-Venus instead (a Qwen4 trained for computers)](models/README.md#5-agent-venus) | 414 of 499 tasks, Qwen4 469 | ❌ |
| [In which form the model says "click here"](models/README.md#6-how-a-click-is-written-down) | as `Click(point=[x, y])` it hits 133 of 140 without thinking; in our present form 128 | ➖ close, not used yet |
| [How much it thinks before it acts](models/README.md#7-how-much-it-thinks) | of 149 tasks: none 128, a little 142, more 141, the most 142, but two to three times slower on average | ✅ a little |

## How to make it faster → [details](speed/README.md)

| Tried | Outcome | |
|---|---|---|
| [Write down, look and think at the same time](speed/README.md#1-listen-look-and-plan-at-the-same-time) | from your last word to the first action: 1.85 → 0.77 s | ✅ |
| [Begin to think before you have finished](speed/README.md#4-think-while-the-user-is-still-speaking) | from your last word to the first action: 2.16 → 1.18 s, as many right | ✅ |
| [Read only the new screenshot, not the old text again](speed/README.md#3-keep-the-conversation-open) | one round of a reaction game 614 → 340 ms | ✅ |
| [Smaller screenshots](speed/README.md#2-smaller-pictures) | 3.2 → 2.1 s a sentence, but 5 of 256 tasks fewer | 🔘 an option, off |
| [Change the engine to look only at what is new on the screen](speed/README.md#5-look-again-only-at-what-has-changed) | twice as fast a picture, but it reads what was there before: the basket says 1, it says 0 | ❌ |
| [Send only the changed piece of the screenshot](speed/README.md#7-send-only-the-changed-piece) | it often gets the place wrong | ❌ |
| [A shorter answer when it looks again before a click](speed/README.md#6-a-shorter-answer-for-the-second-look) | saves 0.1 s, but 281 instead of 292 of 312 targets | ❌ |
| [Limits for the memory](speed/README.md#8-limits-for-the-memory) | the big model 57 → 32 GB, the speech model 18 → 5 GB, no slower. The big one can probably go lower, we have not tried: the engine makes room for a context of 1M tokens, Ariel uses 200,000 at most | ✅ |
| [How many screenshots a second](speed/README.md#9-how-many-looks-a-second) | 60, 30 and 15 notice a change equally fast, 8 a little later | ➖ |
| [A shorter way for plainly harmless requests](speed/README.md#10-a-shorter-way-for-harmless-requests) | a small job 5.8 → 3.8 s, 40 of 40 right instead of 37 | ✅ then; gone since it was written anew |
| [Where the time of a step goes now](speed/README.md#where-the-time-of-a-step-goes-now) | 1.4 s: 0.87 the model, 0.31 waiting for the screen, 0.25 doing it | |

## How it decides what to do → [details](deciding/README.md)

| Tried | Outcome | |
|---|---|---|
| [Work by fixed rules, or let the model decide](deciding/README.md#rules-or-the-model) | of 256 tasks: an early version with rules 126, the model by itself 247 | ✅ the model |
| [How much of the talk to remember](deciding/README.md#long-talks) | sentences that make sense only with what was said before: 53 % right with the last 24 sentences, 81 % with all | ✅ all |
| [Keep its earlier thoughts, too](deciding/README.md#long-talks) | some 5 points more, but 2 s slower a sentence, and it makes up more numbers | ❌ |
| [Hear whether a sentence is an order to send](deciding/README.md#send-or-not) | "tell him I'll send it tomorrow" is none. Of 729 like that, rules let 395 through, the model 1 | ✅ ask the model |
| [A noise is heard as "yes"](deciding/README.md#stray-words) | and went out as your answer: 10 of 12 times → 0 | ✅ stopped by the program |
| [Who is "you" in what is passed on?](deciding/README.md#you-means-ariel) | "ask Claude why you are so slow": "you" is Ariel; copied as it is, Claude takes it for itself. Right in 7 of 15 sentences instead of 1 | ✅ better, half still wrong |
| [Run commands the user has stored](deciding/README.md#the-users-own-commands) | you only ask how long starting takes, and it starts the machine: 10 of 60 times → 1 | ✅ |
| [Put the caret between two words; write, and wait for "send"](deciding/README.md#the-caret-and-the-word-send) | caret 33 of 34; to send or not 24 of 24 | ✅ |
| [The whole program written anew](deciding/README.md#written-anew) | 464 of 499 tasks before, 469 after | ➖ as good |
| [After all tests have passed, ask somebody who has not seen it](deciding/README.md#reviews) | every round found real faults, the first one 23 | ✅ after each larger change |

## Waiting and reacting → [details](watching/README.md)

| Tried | Outcome | |
|---|---|---|
| [How it knows that the download is done, the button lit](watching/README.md#1-how-does-it-know-that-it-has-come) | shown only how it is now: right in 37 of 51; shown how it was, too: 67 of 79 | ✅ two pictures |
| [The reaction test](watching/README.md#2-the-reaction-test-on-a-real-page) | about 2000 ms → 458 (rules that knew such pages) → about 4800 (without them) → 367 to 514 (a general way) | ✅ |
| [Watch one window only while waiting](watching/README.md#3-looking-at-one-window-only) | drawn away by a small moving figure in the corner: 12 of 12 times → 0 | ✅ |
| [Play was always pressed twice](watching/README.md#4-pressing-play-twice) | the picture is late, so it thought it had missed. Now macOS is asked whether it plays: 28 → 44 of 44 | ✅ |

## Who said what → [details](hearing/README.md)

| Tried | Outcome | |
|---|---|---|
| [Guess whether you have finished speaking](hearing/README.md#1-when-is-a-sentence-over) | by the words: mostly only 0.14 s more; a model that goes by the sound knew only 22 of 32 finished sentences | ✅ words, ❌ sound |
| [A more exact model hears the sentence again](hearing/README.md#2-a-second-more-exact-recogniser) | exactly right in 12 of 12 instead of 10, for 23 ms more | ✅ |
| [Tell it beforehand which names may come](hearing/README.md#3-a-list-of-words-to-expect) | names of apps 126 → 139 of 159; the place in the list matters, too | ✅ |
| [Listen to one person only](hearing/README.md#4-whose-voice-is-it) | you and people in videos can be told apart; steady only when checked while idle | ✅ |
| [Proofread what was dictated](hearing/README.md#5-proofreading-what-was-dictated) | 15 of 20 slips put right, none of 28 good sentences spoilt | ✅ |

## [What macOS did that cost us hours](macos/README.md)

Not an experiment, but what we ran into: the sound service hangs, shortcuts "stick", Chrome shows no controls, permission prompts, a library that sends statistics. Each with what one sees, how sure the cause is, and what helps.

## To be clear

- We wrote the tasks and the checks ourselves, and ran them on one Mac (M5 Ultra, 96 GB). Most sets are small; a difference of two or three tasks means nothing.
- The instructions were made for Qwen4, so any other model starts with a handicap. "Not used" means that it did not win on our tasks, not that it is bad.
- Numbers marked "from our notes" were written down at the time; the raw answers were not kept.
- Recordings, pictures of the real screen, web pages and what was really said are not included, so a few scripts cannot be run as they are. Their folders say what is missing.
