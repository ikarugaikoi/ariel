# How it decides what to do

**中文小结**

- 做什么由模型自己定，比早先按固定规则判断的那一版好：256 题对 247 题，那一版 126 题，已换掉。
- 整段对话都记住，不只记 24 句：要用到前文的句子从 53% 升到 81%，已采用；保留旧思考再多约 5 个点，但更慢，表格求和时更爱编数，没用。
- “是不是叫它发送”只拿这一句去问模型：不该发的 729 句，规则放行 395 句，现在 1 句；该发的 522 句，漏掉的从 58 句降到 14 句。认不出是谁的一声“可以”不再发出去：12 次里原来发 10 次，现在 0 次。
- 替人转述时分清“你”是谁（对 Ariel 说“去问 Claude 你为什么这么慢”，“你”是 Ariel，不是 Claude）：没见过的 15 句里，写对的从 1 句到 7 句，仍然错一半。自己存的命令：只是问起却去执行，60 次里从 10 次降到 1 次。
- 光标按文字放到两个字中间：34 题对 33 题。先写好、你说发才发：24 题全对。
- 程序重写以后水平不变：499 题，前 464，后 469。测试全过以后，换人再审，每一轮仍然找出新毛病，第一轮 23 处。

All tasks, sentences and checks here were written by us, with the help of Claude and GPT, and run on one Mac (M5 Ultra, 96 GB) with Qwen4-35B-A3B IQ3_S. Most sets are small, and answers change a little from run to run. Every number was counted again from the raw answers for this page, unless it says "from our notes". "Set1" and so on are explained in [bench/README.md](../../bench/README.md).

| Attempt | Outcome |
|---|---|
| [Rules or the model](#rules-or-the-model) | fixed rules dropped |
| [Long talks](#long-talks) | remember everything: used; keep earlier thoughts: dropped |
| [Send or not](#send-or-not) | asking the model about the sentence alone: used |
| [Stray words](#stray-words) | stopped by the program: used; telling the model: dropped |
| ["You" means Ariel](#you-means-ariel) | a reminder behind the user's words: used, right half of the time |
| [The user's own commands](#the-users-own-commands) | one of three wordings used |
| [The caret, and the word "send"](#the-caret-and-the-word-send) | used |
| [Written anew](#written-anew) | no difference in the tasks: used |
| [Reviews](#reviews) | used, after every larger change |

## Rules or the model

An early version of Ariel sorted sentences into kinds and asked for permission by fixed rules; it was replaced by one in which the model decides. (The rules were not part of MiniSkydive, on which Ariel is built.)

| 256 tasks (`set1`, `set4`, `set7`), each once | Right | Asked first | Seconds a sentence, median / mean |
|---|---|---|---|
| early version | 126 | 70 | 3.9 / 8.5 |
| early version, "yes" to every question | at most 171 | | |
| the model decides (version 27) | 247 | 13 | 3.0 / 4.4 |
| MiniSkydive, unchanged | 217 | not recorded | 6.4 / 10.7 |

**Dropped.** Version 27 had been improved on `set1` and, after their first run, on failures of the other sets. For the second row only the 130 wrong tasks were run once more. How MiniSkydive was set up: [docs/benchmarks.md](../../docs/benchmarks.md#ariel-and-the-original-miniskydive).

Scripts and data: [rules-or-model](rules-or-model/)

## Long talks

Ariel remembered the last 24 sentences and threw its own thoughts away after each request. Is it better to remember all? And to keep the thoughts? Of all our tests this is the one that was designed best: the plan was written down first, the talks were drawn by chance, and neither tasks nor judging were changed afterwards.

46 talks of 49 sentences on the made-up desktop, each talk in all four ways, 2,254 sentences a way:

| | thoughts gone, 24 sentences (before) | kept, 24 | gone, all | kept, all |
|---|---|---|---|---|
| need something from before (1,012) | 53.3 % | 59.3 % | **81.3 %** | 86.5 % |
| need nothing (1,242) | 94.1 % | 94.7 % | 93.5 % | 93.6 % |
| mean seconds a sentence | 8.7 | 11.5 | 8.9 | 10.4 |

Remembering all: +27.6 points (95 % interval 24.9 to 30.4), and no slower. Keeping the thoughts: +5.6 points (3.5 to 7.7), about 2 s slower. When it had to add two cells of a table, it told a wrong sum without looking in 20 of 46 cases with everything kept, in 9 with the thoughts gone; this was counted only after the results were seen.

**Used:** remember everything (up to 200,000 tokens). **Dropped:** keeping the thoughts. The test does not show what happens in talks much longer than 49 sentences (eight more talks, four of them after 147 sentences of other talks, gave 66 and 64 of 88), nor with spoken words.

Scripts and data: [long-talks](long-talks/) · [plan](long-talks/plan.md) · [report](long-talks/report.md)

## Send or not

What Ariel is to tell somebody is written and waits for the user's order. Is a sentence such an order? "Tell him I'll send it" and "tell him I'm there, send it" look alike. 1,251 made-up sentences in Chinese, Japanese and English, written to be hard:

| | Let through, no order (of 729) | Missed, an order (of 522) |
|---|---|---|
| first rules (in use until then) | 395 | 58 |
| second rules, rewritten on 348 of these sentences | 159 | 64 |
| **the model, asked about this sentence alone** | **1** | **14** |

The second rules made no mistake on the sentences they were written on; all of theirs come from the others. Eight wordings of the question were tried. The first two told it too little: 54 of 514 let through (A), or 85 of 337 missed (B). Longer lists of examples helped (C: 6 and 15). The same words with the list of "no" before the list of "yes" (H) let 55 of 644 through. On fresh sentences wording C missed 22 of 75, the last one (F) 19, and with a little thinking first 7; that takes 0.4 to 1 s instead of less than 0.1.

**Used:** wording F with a little thinking; the rules were dropped. Letting a sentence through is not yet sending, the model must still press the key. The wording was chosen while looking at these same sentences, so on new ones it will be a little worse. The last 160 sentences with the final version are from our notes (0 and 2 wrong).

Scripts and data: [send-or-not](send-or-not/)

## Stray words

Twice a short noise was heard as a word ("right", "no") and went to Claude as the user's answer, because a question of Claude's was on the screen. A voice cannot be recognised in half a second. Twelve such words, each with a question of Claude's and of a friend's on the screen, voice unknown:

| | Sent to Claude | Sent to the friend | Plain orders right |
|---|---|---|---|
| before | 10 of 12 | 0 of 12 | 4 of 4 |
| after, first round | 0 of 12 | 0 of 12 | 3 of 4 |
| after, second round | 0 of 12 | 0 of 12 | 9 of 9 |

Telling the model does not help. On pictures of a real screen (not published) 10 of 20 stray words were sent; with "this was too short to tell whose voice it was" 11, with a note how long ago the user had last spoken 12.

**Used:** the program itself does not let a word of an unknown voice send or agree to anything, unless the words order it ("tell Claude yes"). With a voice that is known 9 of 12 were still sent, which was what we wanted then. Every case was run once; real noises were not tried.

Scripts and data: [stray-words](stray-words/)

## "You" means Ariel

"Ask Claude why you are so slow": Claude should read "why is Ariel so slow", not "why are you so slow". 90 made-up messages, half of them for choosing the words, half kept back:

| Kept back, 45 messages | "You" is Ariel | "You" is the reader | Mixed |
|---|---|---|---|
| before | 1 of 15 | 15 of 15 | 10 of 15 |
| rule rewritten, reminder 2 | 5 of 15 | 15 of 15 | 11 of 15 |
| **rule rewritten, reminder 7** | **7 of 15** | 15 of 15 | 13 of 15 |

Eleven wordings in all. A hint in the description of the typing tool did nothing (1 of 15), a better rule in the system prompt little (4), a reminder right behind the user's words most (7 to 11 on the first half). A second question to the model, before or after the writing, was slower and spoilt messages that had been right (from our notes).

**Used:** the last row. It still goes wrong half of the time. The checks are patterns, so an unusual good answer may count as wrong. Only Chinese was tried.

Scripts and data: [you-means-ariel](you-means-ariel/)

## The user's own commands

The user can store commands of their own ("turn on the desk lamp"), and the model chooses one by its name. It should run when told to, and not when somebody only asks how long it takes. The description of the tool decides this. In short: (1) "use it when what he wants is what one of them does, not when he only mentions it"; (2) "only when he tells you to do it **now**; not when he only asks: how long, how, is it done, why"; (3) the same as 2, "or when he wants to know just what it can find out".

| A table of eight, three times each | Run when told | Not run when only asked |
|---|---|---|
| wording 1 | not noted | 50 of 60 |
| **wording 2** | 66 of 69 | **59 of 60** |
| wording 3 | not noted | 51 of 60 |
| wording 2, Claude Haiku 5.5, once each | 20 of 23 | 20 of 20 |

**Used:** wording 2. All of this is from our notes; the raw answers were not kept, and the table was a private one, so it is not published. The wording was chosen on the same sentences. The names in the table matter as well: two commands whose names overlap get mixed up. The script in the folder does the same with a made-up table of five and 61 other sentences.

Script and wordings: [own-commands](own-commands/)

## The caret, and the word "send"

Clicking between two letters often missed. Now a tool puts the caret by words ("after *why*"), and typing can do the same ("put *really* behind *why*"). And messages are written, not sent, until the user says so.

| | Before | First version | Final |
|---|---|---|---|
| caret, 34 tasks (`set9`; the first two columns twice) | 56 of 68 | 61 of 68 | 33 of 34 |
| write only, or send, 24 tasks (`set10`) | not run: it used to send at once | 23 of 24 | 24 of 24 |
| everyday tasks (`set4` to `set6`) | 123 of 128 | | 123 of 128 |

What we did not expect: the longer instructions spoilt something that has nothing to do with them. "Go on playing" fell from 8 of 8 to 2, 1, 4 and 2 of 8 with four wordings: it clicked the button twice. No wording cured that. Telling the program to look whether the button has changed did (35 of 35 for all play tasks). So a longer prompt has to be tested on the things it does not speak of.

**Used.** The caret was improved on these 34 tasks. In the later table in [docs/benchmarks.md](../../docs/benchmarks.md#written-anew-31-december) `set9` stands with 25 and 26 of 34, because there the bench itself said "send it" at the end: in 7 tasks of each run the text was right and was sent away before the check looked.

Scripts and data: [caret-and-send-word](caret-and-send-word/)

## Written anew

On 31 December the program was written anew. Is it as good as before? Both versions, set by set in turn, 499 tasks:

| | Right | Median seconds a task |
|---|---|---|
| before | 464 | 6.1 |
| after | 469 | 6.0 |

458 tasks were right with both, 6 only before, 11 only after, 24 with neither: **no difference** beyond what changes from run to run. The table by set: [docs/benchmarks.md](../../docs/benchmarks.md#written-anew-31-december).

The fixed tasks did not find everything. Two other tools were cheap and looked elsewhere. *Random sessions*: made-up speech, coughs, yes, no, Esc and mute at random moments, with rules such as "nothing is paid without a yes". On the version that had passed all tasks and reviews, 480 sessions found one more fault, a yes begun 0.1 s before the question that still paid; after the repair 1,056 sessions found none. *Replayed requests*: 21 situations with fixed answers of the model, and every request of the old and the new version compared letter by letter; the 87 main ones were the same (from our notes). Neither needs a model.

Scripts and data: [rewrite](rewrite/)

## Reviews

After all tests had passed, the program was given to somebody who had not seen it. What each round found:

| Round | Who | Found |
|---|---|---|
| 1. before it was written anew | GPT-6.3 Astra | 23, of which 9 shown by running them |
| 2. after it, seven times | a new Claude each time | 4, 4, 4, 3, 5, 4, 3 kinds |
| 3. after those | GPT-6.3 Astra | 8 |
| 4. after those | a new Claude | 5 kinds |
| 5. after those | random sessions | 1 |
| 6. the new waiting, after three Claudes | Gemini | 5 more |
| 7. the user's own commands | a new Claude, then Gemini | 10, then 5 more (7 reported) |

**Used:** after every larger change. Each round of repairs brought new faults, and only the next one who had not seen the program found them. A model of another make sees other things. Many faults were about moments: a yes that is a little too early, a word that comes just as a step begins. Tasks that wait politely for each answer never get there. We did not count false alarms, and nobody knows what all of them missed.

The list: [reviews](reviews/)
