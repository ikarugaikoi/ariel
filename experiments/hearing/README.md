# What was said, and by whom

**中文小结**
- 一句话算不算说完：看这几个字像不像说完了来决定再等多久。23 处真实停顿里，被抢话的从旧版的 5 处降到 2 处，多等的中间值只有 0.14 秒。**在用。** 专门判断“说完没有”的声学模型（smart-turn-v3）说完的只放过 22/32，**没用。**
- 第二个识别模型：SenseVoice 单独 10/12 句全对，后面加 Qwen3-ASR 重听是 12/12。先打草稿、说完再核对，88 → 23 毫秒，文字 20/20 相同。**在用。** 固定成中文没有好处，还把日语听坏，**没用。**
- 热词表：应用名 126 → 139/159，提高全在新加的七个词上。放在表里第几个也要紧：同一个词放最后 0/18，放最前 15/18。
- 认声音（WeSpeaker）：本人 0.47–0.79，视频里的人第一次测最高 0.18，实际用了一小时最高 0.33，界线 0.35。只在它闲着的时候查。**在用。**
- 听写后让本地模型校对一遍：听错的 20 处改对 15 处，28 句好的一句没改坏，0.26 秒。**在用。**

All of this ran on one Mac (M5 Ultra, 96 GB). Unless it says otherwise the voices are synthetic, and we wrote the sentences ourselves, with Claude and GPT. Real rooms and real voices are harder. Where real speech of one person was used, only totals are given.

## 1. When is a sentence over?

**Question.** Hands-free, the program has to guess from a pause that somebody has finished. Too early cuts people off, too late feels slow. A voice detector (Silero) says "quiet" after 320 ms; how much longer should one wait?

**Tried.** Always the same time; a time that depends on the words heard so far ("open the settings": now; "in the box below": wait; "send": wait, since people correct themselves); an acoustic model made for this, [smart-turn-v3](https://huggingface.co/pipecat-ai/smart-turn-v3).

| | Always 500 ms more | By the words |
|---|---|---|
| cut off at 23 real pauses inside sentences (from our notes) | 5, with the version before, which waited about as long | 1, in the version used 2 |
| 50 made-up fragments × these 23 pauses, cut off | 300 of 1150 | 0 of 1150 |
| 10 whole commands that yet go on × 23, cut off | 60 of 230 | 155 of 230 |
| extra wait after 33 made-up whole requests, median | 500 ms | 90 ms |
| extra wait after real sentences, median (from our notes) | | 140 ms |

| smart-turn-v3 alone, two natural synthetic voices (from our notes) | |
|---|---|
| finished sentences it let through | 22 of 32; it missed short commands |
| unfinished ones it wrongly let through | 6 of 32 |
| time | 17 ms |

**What we took from it.** The words are **used**; "send", "delete" and the like wait 1.1 s of quiet on purpose. smart-turn was **dropped**: on top of the words it would have slowed every third finished command.

**What it does not show.** The third line is the price: a sentence that already sounds like a whole command is cut off more often. The first version passed all our synthetic tests and failed on real speech: people begin with "um", and 28 of 33 real sentences then waited 0.74 s or more. Rules for Chinese, a little English. 23 pauses are few.

Scripts and data: [end-of-sentence](end-of-sentence/)

## 2. A second, more exact recogniser

**Question.** SenseVoice is quick enough to write along, but mishears names. Is it worth letting Qwen3-ASR (1.7B, 8 bit) hear the finished sentence again?

| Exactly right | SenseVoice alone | rewritten by Qwen3-ASR |
|---|---|---|
| 12 sentences, normal loudness | 10 | **12** |
| the same, 45 dB quieter | 7 | **10** |

| After the sentence is over, median of 20 | ms |
|---|---|
| whole sentence heard then | 88 |
| draft made during the pause, then only checked | **23** |

On 14 sentences before that, the quick model made 6 mistakes and the exact one none (from our notes). The text with a draft was the same as without in 20 of 20. Where the draft was wrong somewhere (5 of 20), the check took 35 to 86 ms.

**What we took from it.** Both are **used**. SenseVoice keeps a veto: the big one invents words on noise, so where the quick one hears nothing, nothing is written. In three times 30 s of made-up noise nothing was taken for speech. **Dropped:** fixing the language to Chinese. In 20 phrases it gained nothing and garbled the Japanese (from our notes).

**What it does not show.** Few, clean, synthetic sentences. The exact model needs about 2.5 GB, and more if its memory cache is not limited: ours grew to 13 GB in an hour ([macos](../macos/README.md)).

Scripts and data: [second-recogniser](second-recogniser/)

## 3. A list of words to expect

**Question.** Qwen3-ASR can be told names to expect. Which ones help, and does a longer list do harm?

| Right | Before | After |
|---|---|---|
| 7 names that were added, 3 voices | 7 of 21 | **20 of 21** |
| 46 other names of apps | 119 of 138 | 119 of 138 |
| 60 commands for macOS | 170 of 180 | 177 of 180 |
| 30 ordinary sentences, 2 voices | 59 of 60 | 60 of 60 |

(One of the 30 ordinary sentences is left out of the script; the answers to them were not kept. A few more, made of words close to the added ones, are in `near-words.csv`: 20 of 22.) The commands got better by one more word in the list and by one rule for a pair of words that sound alike.

| Order of the list | name A | name B | name C | "Ariel" |
|---|---|---|---|---|
| A and B not in it | 0 of 18 | 0 of 18 | 12 of 12 | 17 of 18 |
| A last | **0** | 18 | 12 | 17 |
| A sixth | 3 | 18 | 11 | 17 |
| A second | 9 | 17 | 12 | 17 |
| A first, B last | **15** | 17 | 12 | 17 |
| A first, B second | 15 | 13 | 9 | 17 |

**What we took from it.** **Used**, with care. A word in the list pulls similar sounds towards it: a name that had been put in for one occasion turned another app into itself, and was taken out. B at the front spoiled C. So test each new word on the others, and try its place. A name that sounds like two ordinary words ("A") needs the first place.

**What it does not show.** Synthetic voices only. The list was put together while looking at these same clips.

**Warning.** We made the clips with macOS's `say`, hundreds of processes, four to eight at a time, and the Mac's audio service hung. One at a time.

Scripts and data: [word-list](word-list/)

## 4. Whose voice is it?

**Question.** The microphone is always open. A video in the room must not give orders.

**Tried.** WeSpeaker ResNet34 (on the processor, about 20 ms) turns a sentence into 256 numbers, which are compared with the user's own, learnt once.

| How alike (1 = the same), from our notes | |
|---|---|
| the user's sentences | 0.47 to 0.79 |
| speech from videos, first test | at most 0.18 |
| about 500 pieces of sound from a video, in one hour of real use | none taken for the user; the highest had 0.33; two were too short to tell |
| threshold | 0.35 |
| shorter than 0.4 s | cannot tell |

**What we took from it.** **Used**, but only while Ariel is idle. We first checked every sentence, also in the middle of a task; that took 13 rounds of review, and each one found new holes around "send", "delete" and short answers such as "yes". Once somebody has given an order, for a few seconds and while the task runs, everybody is heard as before.

**What it does not show.** One person, one microphone. 0.33 is close to 0.35. Shortly after it was switched on, one sentence of 0.9 s got 0.13 and was ignored; we do not know who had spoken. A cold, whispering or a good imitation were not tried. It is a convenience, not a lock.

No data here: they would be somebody's voiceprint. How to teach it your own voice, and to see such numbers for yourself: [docs/voice.md](../../docs/voice.md), `tools/learn_voice.py`.

## 5. Proofreading what was dictated

**Question.** Even the exact recogniser writes "分之" for "分支". Can the local model put that right without touching what was meant?

**Tried.** The model gets the text and the order to change only what was misheard. An answer that changes too much, or any figure, is thrown away.

| From our notes | Put right | Good sentences spoilt | Median |
|---|---|---|---|
| with a little thinking | 15 of 20 | 0 of 28 | 0.26 s |
| without thinking | | 2 of 28 | |

**What we took from it.** **Used** for dictation, with a little thinking, and at most 2 s; after that the text goes in as it was heard. Hums and doubled words are taken out by a rule, not by the model.

**What it does not show.** The instruction was written with these sentences at hand. The slips are of our own making, in Chinese with English words in it.

Scripts: [proofreading](proofreading/)
