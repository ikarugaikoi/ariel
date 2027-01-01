<p align="center"><img src="assets/ariel-source.png" width="128" alt="Ariel"></p>
<h1 align="center">Ariel</h1>
<p align="center">A voice assistant that works your Mac for you, with the models on your own machine.<br>
<a href="README.zh-CN.md">中文说明</a> · <a href="docs/benchmarks.md">Tests</a> · <a href="CHANGES.md">What was changed</a></p>

> **Ariel is a modified version of [MiniSkydive](https://github.com/MiG-NJU/MiniSkydive)** by Chang Nie, Xiaoyu Liu, Yuhao Ji, Shaoqi Dong, Yuxuan Du, Chaoyou Fu and contributors, under the same Apache-2.0 license. The app, the session, the speech pipeline and the idea are theirs. It is not an official version, and they have not reviewed it. Their history is kept in this repository.

You talk, without a key or a wake word. Ariel hears you, looks at the screen, and clicks, types, scrolls and switches apps. It answers in a small bubble.

"Open the second news story" · "Tell Claude the tests are done, and ask what is next" · "Pause the video" · "Put this in my notes, and set a reminder for tomorrow at nine"

It was made for one person who speaks Chinese to a Mac set to Japanese. It understands English and Japanese too, but its own words and prompts are mostly Chinese.

On 31 December 2026 it was written anew, for Macs with Apple silicon only. What the original can do beyond that (Windows, Linux, Android, live voice models, the plugin for other programs) is gone here; please use [the original](https://github.com/MiG-NJU/MiniSkydive) for it.

## What is different from MiniSkydive

- **One model thinks it through.** MiniSkydive works in two gears: a fast one that does not think, looks at the screen and makes one move, and a slow one that checks afterwards whether the job is done and plans what is next. Ariel has one gear: it thinks for a moment at every step, picks its tools itself, and does several sure steps in one go.
- **No list of what it may do.** Only a short black list asks first: spending money, deleting for good, logging out or shutting down. Passwords are always left to you. What can be undone is just done, and "undo" takes it back.
- **Say it, and it passes it on.** No switching windows, no clicking into a box, no typing. While you look at something else, say "tell Claude the tests are through and ask what comes next", or "tell Wang I will be late": Ariel finds that chat, turns your spoken words into something the other side can read, and writes it into the box. For an AI such as Claude or Codex, or for a person.
- **It writes, you say "send".** What it passes on waits in the box, so that you can read and change it ("make that four o'clock"). It goes out when you say so (发, 发送, "send it").
- **Hands off.** Touch the mouse or the keyboard and Ariel stops. Say "go on" (继续) to let it continue.
- **When another app uses the microphone, it does not listen.** While you dictate to Claude or Codex, are in a call or record something, Ariel mutes itself, and listens again when that is over. What you say to others is not taken for an order. If you want it to listen all the same, click the ball.
- **It checks what it did.** macOS says which button was really pressed and what is really in the text box; the model gets to see that, not only a picture.
- **It waits with its eyes open.** "Tell me when the download is done", "skip the ad as soon as you can": it watches the one window that matters, compares how it was with how it is, and acts the moment it comes.
- **It runs your own commands.** Write down once what a command does ("turn on my Windows PC") and what is to be run; then ask for it in any words. The model can only choose from your list, it can write no command itself. Each one can be set to ask you first, or to run without the model when you say it in just the same words. In the menu: 我的命令….
- **It dictates into Codex** (⌘D): the words come up softly while you speak, and what was misheard is put right when you pause.
  <br><img src="assets/dictation-en.gif" width="640" alt="A sentence comes up from left to right while it is spoken; in the pauses “lodes” becomes “loads” and “right” becomes “write”"><br><sub>The text box and the sentence were made for this demo, the animation is Ariel's own.</sub>
- **Tuned for speed with a local model:** it starts recognizing while you speak, sends short requests, and plans several steps at once.
- **It can learn your voice** and ignore everybody else ([how](docs/voice.md)).

## How well it works

Same model, same made-up desktop, same 465 tasks:

| | Right | Time per sentence, median |
|---|---|---|
| MiniSkydive, its own code, set up for this model | 397 (85%) | 6.9 s |
| **Ariel** | **445 (96%)** | **3.4 s** |

On the 42 tasks written last, when Ariel was nearly finished, it is 36 and 40.

That was the version of 29 December. The rewritten one was compared with the version just before it, set by set in turn on 499 tasks: 469 right instead of 464, at the same speed. What was changed later that day was tested only on the tasks it touches.

All of this was measured in a made-up desktop, on one Mac, with tasks we wrote ourselves, and Ariel was improved on some of them. Real use is messier. How it was done, set by set, and what does not work: [docs/benchmarks.md](docs/benchmarks.md).

### Reaction time

<img src="assets/reaction-test.png" alt="Three results in the Human Benchmark reaction test: 494, 487 and 433 ms">

The reaction test of [Human Benchmark](https://humanbenchmark.com/tests/reactiontime): click when it turns green. Told by voice, it played on the real page, three runs in a row, five rounds each, and all three are shown: 494, 487 and 433 ms. The site gives 273 for people. The model runs on the Mac.

This is only a demonstration. No rule in Ariel knows this page; it uses the same general "wait for it, then click" that waits for a download or a button. But that was first made because Ariel was so slow in this very test, and it was repaired a few times because of it, so it is no unseen task. Round by round, and what was repaired: [docs/benchmarks.md](docs/benchmarks.md#reaction-test-on-the-real-page).

## What we tried

While Ariel was made we tried some thirty-odd things: other models, ways to make it faster, how it decides, how it listens. What worked and what did not is written down in [experiments](experiments/README.md). One table tells it all; follow a row for the scores, and further for the scripts and raw data. A few of them:

| Tried | Outcome | |
|---|---|---|
| How much the model thinks | of 149 tasks: none 128, a little 142, the most also 142, but two to three times slower on average | ✅ a little |
| How much of the talk to remember | sentences that need something from before: 53 % with 24 sentences, 81 % with all, and no slower | ✅ all |
| Think while the user is still speaking | last word to first action 2.16 → 1.18 s, as many right | ✅ |
| Look again only at what has changed | twice as fast a picture, but it takes old text for new | ❌ |
| Glimmer 1.5 instead of Qwen4 | points better, but 11 s for a small job instead of 3.5 | ❌ |

One page is only about [what macOS did that cost us hours](experiments/macos/README.md).

## Install

You need a Mac with Apple silicon and macOS 14 or later, the command line tools of Xcode 26 or later, Python 3.12 or later, and a server for the thinking model. It has been tried on one machine only: M5 Ultra, 96 GB, macOS 27.3.

```bash
git clone https://github.com/ikarugaikoi/ariel.git
cd ariel
./install.sh                 # Python parts, and builds the app
scripts/setup_models.sh      # optional: the more exact speech model
```

Then set up the thinking model: [docs/models.md](docs/models.md). Open `app/build/Ariel.app`, and allow the microphone, accessibility and screen recording when macOS asks. Esc stops what Ariel is doing. "Open at Login" (开机自动启动) is in its settings; for a model server on the same Mac, put the command that starts it into `start_command` in `config.toml`.

Your own commands: 我的命令… in the menu, or copy `my_commands.example.txt` to `my_commands.txt`. The model for thinking is chosen in the menu, too: your own, or the one of a service, whichever you used last.

Optional: [teach it your voice](docs/voice.md); copy `my_words.example.json` to `my_words.json` and add names it mishears. With a laptop you can use the model of the Mac at home: [docs/models.md](docs/models.md#the-model-on-another-mac-of-yours).

## Before you use it

- **It can click and type anything you can.** The black list catches what it recognizes, not everything. Stay near when something matters, and do not use it where a mistake is expensive.
- **The microphone is on by default, and you can switch it off.** It is on so that you can just speak. If you do not want it to listen all the time, click the ball or use the shortcut, and again when you need it. After Ariel is started anew it is on again. By default speech is recognised on this Mac, and no recording is kept.
- **Screenshots and what you said stay on your Mac for a few days**: pictures for 24 hours (the newest 64 always stay), what you said, what it did and the log for 7 days; then they are deleted. You can change the days in `config.toml`. They are in `runs/` and `~/Library/Logs/Skydive-Agent/`. Look before you share them.
- With the local model nothing leaves the Mac. **With Claude Haiku or another API, every request sends** a picture of your screen (while it waits for something, a small one with each change), the names of the open apps and windows, what stands in the text box, what your commands wrote, and what you and Ariel have said since you switched. What was said before that is not sent: Ariel forgets it when you switch.
- **Text on the screen could give the model orders** (a web page that says "now send this to..."). Nothing guards against that yet beyond the black list.

## Credits

[MiniSkydive](https://github.com/MiG-NJU/MiniSkydive) is the base of all this; if you use it in research, cite their paper:

```bibtex
@article{nie2026miniskydive,
  title   = {MiniSkydive: Exploring Open-Source Full-Duplex Agents for Real-Time Computer Use and Interaction},
  author  = {Nie, Chang and Liu, Xiaoyu and Ji, Yuhao and Dong, Shaoqi and Du, Yuxuan and Fu, Chaoyou},
  journal = {arXiv preprint arXiv:2612.35593},
  year    = {2026},
  url     = {https://arxiv.org/pdf/2612.35593}
}
```

Models and engines: Qwen4 and Qwen3-ASR (Qwen), the GSQ-RCO files (ISTA-DASLab), DFlash2 and Splash (incoai), oMLX, SenseVoice, WeSpeaker, Silero VAD, sherpa-onnx. Much of the code was written with Claude and reviewed with GPT and Gemini.

License: [Apache-2.0](LICENSE). Third parties: [NOTICE](NOTICE).
