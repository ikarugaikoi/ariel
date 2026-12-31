# Teaching Ariel your voice / 让 Ariel 只听你的

[English](#english) · [中文](#中文)

## English

Ariel listens all the time, so a video on your phone could give it orders. If it knows your voice, it ignores everybody else, unless they say "Ariel" first. This holds while it is idle: for a few seconds after you have spoken, and while a task of yours is running, it hears everybody. A sound of less than half a second is too short to tell: out of nothing, it can no longer send a message or agree to anything; say a little more, such as "tell him yes". **Nobody's voice comes with this repository. Without yours, Ariel hears everybody.** That works too; this step is optional.

**1. Record yourself**, about two minutes, with the microphone you will use. Say 20 to 30 sentences the way you would talk to Ariel, some of them single words ("yes", "stop"), with a second of silence between them. Any app will do, such as Voice Memos.

**2. Convert the recording** (`brew install ffmpeg` if you have none):

```bash
ffmpeg -i me.m4a -ar 16000 -ac 1 -f s16le me.pcm
```

**3. See how well it tells you apart.** `others` is optional: a piece of a video or podcast, converted the same way.

```bash
.venv/bin/python tools/learn_voice.py me.pcm --others others.pcm
```

Each line is one sentence: its length and how much it is like you, from 0 to 1. First come yours, then the others.

**4. Save it with a threshold between the two groups.** If yours are mostly above 0.5 and the others below 0.3, take 0.4. Too high and it will miss you; too low and it will obey the television.

```bash
.venv/bin/python tools/learn_voice.py me.pcm --threshold 0.4 --save voice/me.json
```

Restart Ariel; the log then says `[voice id] on`. Delete `voice/me.json` to switch it off. Then delete the recordings.

**Never publish `voice/me.json`.** It holds 512 numbers and no sound, but they are a voiceprint: with them, other recordings can be checked for your voice. It cannot be made anonymous, and you cannot change your voice later. `.gitignore` keeps it and all recordings out of git. This check is a convenience, not a lock: a good imitation or a recording of you will pass.

## 中文

Ariel 一直在听，手机里的视频也可能指挥它。让它认识你的声音以后，别人说的话它就不理了，除非先叫一声"Ariel"。这只在它空闲时管用：你刚说完的几秒里，和你的事还在做的时候，谁说话它都听。不到半秒的声音太短，认不出是谁：平时突然来这么一声，它不会替你发消息，也不会替你同意什么；说长一点就行，比如"跟他说可以"。**仓库里没有任何人的声纹。没有录过的话，谁说话它都听。** 不录也能用。

**1. 录一段自己的话**，两分钟左右，用你平时要用的麦克风。照你跟它说话的样子说 20 到 30 句，其中几句只说一两个字（"可以""停"），句子之间停一秒。用系统的"语音备忘录"就行。

**2. 转换格式**（没有 ffmpeg 就先 `brew install ffmpeg`）：

```bash
ffmpeg -i me.m4a -ar 16000 -ac 1 -f s16le me.pcm
```

**3. 看看它分不分得清。** `others` 可以不给；给的话，找一段视频或播客，用同样的方法转换。

```bash
.venv/bin/python tools/learn_voice.py me.pcm --others others.pcm
```

每行是一句话：有多长，有多像你（0 到 1）。先列你的，再列别人的。

**4. 在两组数字中间选一个界线，保存。** 比如你的大多在 0.5 以上，别人的在 0.3 以下，就用 0.4。太高会漏听你，太低会听电视的。

```bash
.venv/bin/python tools/learn_voice.py me.pcm --threshold 0.4 --save voice/me.json
```

重启 Ariel，日志里会出现 `[voice id] on`。不想用了就删掉 `voice/me.json`。最后把录音也删掉。

**千万不要公开 `voice/me.json`。** 里面是 512 个数字，没有声音，但它就是声纹：别人可以拿它去比对其他录音里有没有你。它没法脱敏，声音也没法像密码那样换掉。`.gitignore` 已经把它和所有录音挡在外面。它只是图个方便，不是锁：学得很像的人，或者播放你的录音，都能通过。
