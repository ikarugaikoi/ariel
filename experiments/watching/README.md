# Waiting for something, and acting at once

**中文小结**
- 等待：让模型看两张图（开始等的时候、现在），32 种情况里认对 67/79；只看现在这一张是 37/51。旁边再加一次稍微想一想的细看，51/53。**在用。**
- 让大模型自己回头看一眼：判断都对（27/27），但看的那一两秒没人盯着，反而错过。**没用。**
- 反应测试（真网页）：约 2000 → 458（靠认得这种网页的规则）→ 4500–5200（去掉规则）→ 367/394/514（通用的“等到就点”）→ 我们自己改坏，4–10 秒 → 494/487/433 毫秒。
- 只盯一个窗口：角落里一个小动画每次都把它引开（12/12），只看相关的那个窗口后 0/12。**在用。**
- 播放键点两下：截图里的按钮变得慢，它以为没点着又点一下，视频就停了。改成把 macOS 说的告诉它，28/44 → 44/44。**在用。**

An assistant that looks at pictures is slow at one thing people do without thinking: keep an eye on something and act the moment it comes. All of this was measured on one Mac (M5 Ultra, 96 GB) with Qwen4-35B-A3B IQ3_S. We wrote the tasks and the checks ourselves, with Claude and GPT. The sets are small, and answers vary a little from run to run.

## 1. How does it know that it has come?

**Question.** The model says in its own words what it waits for ("the download is finished"). After each change of the screen it is asked: is it so now? Quickly, without thinking, about 0.2 s. How should one ask?

**Tried.** 32 made-up situations: a download, a print job, somebody's answer, a button that is still grey. Each has three screens: before, nearly (99 %, or another file is done), and there. Right means: no, no, yes.

| The quick look sees | Cases | Right | Missed it | Too early |
|---|---|---|---|---|
| one picture, as it is now; two wordings of the tool | 51 | 37 | 12 | 2 |
| the same sentences, asked again (from our notes) | 51 | 35 | | |
| two pictures, how it was and how it is; four ways to ask (from our notes) | 51 | 42 to 45 | | |
| two pictures, in the program; three wordings of the tool | 79 | 67 (22 of 26, 23 of 27, 22 of 26) | 12 | 0 |
| two pictures and a little thinking, about 0.8 s (from our notes) | 53 | 51 | | |

**What we took from it.** **Used:** two pictures, and the slower look *beside* the watching; whichever says yes first ends the waiting. In a single picture nothing "turns from red to green" and nothing "is gone". How the tool describes its field made **no difference**. **Dropped:** giving the changed screen back to the model for a normal turn. It judged 27 of 27 rightly (from our notes), but for that second or two nobody watched, and the moment was missed.

The table takes the two wordings that were asked about all 32; `results.jsonl` holds two more with one picture, asked about half of them (8 of 15, 10 of 14).

**What it does not show.** In 5 to 7 of the 32 the model did not wait at all but clicked, typed or answered at once; these are not in the table. The way to ask was chosen on these same pictures. The answers of the runs marked "from our notes" were not kept, only their sums.

Scripts and data: [waiting](waiting/)

## 2. The reaction test on a real page

**Question.** How fast is it when only speed counts? [Human Benchmark](https://humanbenchmark.com/tests/reactiontime): click when the page turns green. The site gives 273 ms for people.

| Date | Milliseconds | How it worked then |
|---|---|---|
| 27/28 Dec | about 2000 | looks, thinks, clicks, like any other step |
| 28 Dec | 750 to 830 | smaller pictures, no thinking in a game, the click goes straight to the window |
| 28 Dec | **458** | one open conversation to which only the new picture is added; and **a rule and key words that knew this kind of page** ("Wait for..." means: do not click) |
| 29 Dec | 4498 to 5185 | the rules are gone, the model decides everything; nothing was left for waiting |
| 30 Dec | **367, 394, 514** | the general waiting of section 1: the model says what it waits for and where to click then |
| 31 Dec | 9301 (one round) | it had guessed that the page would say "Go"; it says "Click!" |
| 31 Dec | 4164, 4551, 10026, 4960 | our first repair made it worse: one picture cannot "turn from red to green" |
| 31 Dec | 1500 to 1700 (single rounds) | a small figure in the corner drew its eyes away (section 3) |
| 31 Dec | **494, 487, 433** | two pictures, one window, the closer look beside it |

Bold: averages of five rounds. The numbers of 27 to 29 December are from our notes; single rounds are in the data where we have them.

**What we took from it.** The general waiting is **used**, the rules for games were **dropped**: they were as fast, but knew one kind of page only. Before a repair goes out, replay the very case that started it, with the real model; we had not, and it cost us an evening.

**What it does not show.** So few rounds say nothing about differences of 50 ms. The waiting knows nothing about this page, but it was made because of it.

Scripts and data: [reaction-game](reaction-game/)

## 3. Looking at one window only

**Question.** While it waits, every change on the screen leads to a look of 0.2 s. A small animated figure in the corner made about two a second. When the page changed during such a look, that one had to end first; and with the first repair of 31 December each movement of the figure ended the waiting.

**Tried.** Only what changes in the window that matters counts: the one under the place to click, else the one in front, without foreign windows that lie over it. The rest is looked at every 3 s at most.

| The same scene replayed, real model | Drawn away |
|---|---|
| the whole screen counts | 12 of 12 |
| only that window counts | 0 of 12 |

**What we took from it.** **Used** (`aside` in `src/skydive_agent/actions/screens.py`).

**What it does not show.** Numbers from our notes. The replay used pictures of a real desktop and cannot be published; the same behaviour is checked without a model in `tests/test_watch_again.py` ("what moves beside it draws no look"). What moves *inside* the window, such as a film around a button, still costs looks.

## 4. Pressing play twice

**Question.** "Play this video": it clicked, the video started, the picture still showed the old play button, so it clicked again, and the video stopped. Then it said "it is playing". The page gave macOS no title for the video, so the direct way (a play command through macOS) had been refused.

**Tried.** 22 tasks on the made-up desktop, with a play button that changes its look 2.5 s late and a video without a title. macOS is asked before and after each click whether something plays, and the model is told.

| | Tasks × times | Right | Median |
|---|---|---|---|
| before | 22 × 2 | 28 of 44 | 4.4 s |
| after | 22 × 2 | **44 of 44** | 3.7 s |
| told "it is playing now, trust this" | 18 × 3 | 48 of 54 | 2.8 s |
| told "this press worked: it has begun to play" | 18 × 2 | 36 of 36 | 3.5 s |

**What we took from it.** **Used.** The words of a tool result matter: "it is playing now" was doubted ("maybe the video did not start, let me click again"), "this press worked" was believed. A review then found that "worked" can be false, since a song may go on by itself at that moment; the version in use says only "the video has begun to play". Its first form also held back steps that had nothing to do with the video; the tasks with music were written after that. **Dropped:** letting the model ask "does it play?" with the same tool. It got the same 54 of 54, but three times it turned up the volume, which nobody had asked for.

**What it does not show.** The wording was improved on these same tasks. On 170 ordinary tasks nothing changed (160 right, 159 before). When macOS itself is told later than the second click comes, nothing helps.

Scripts and data: [playing-video](playing-video/)
