# What macOS did that cost us hours

**中文小结**
- 声音：开着回声消除（VoiceProcessingIO）的程序一退出，全机的声音服务就卡 11–20 秒（7 次里 7 次）；退出前先关掉它就好了。只重启 coreaudiod 会让 AirPlay 的登记翻倍，越重启越卡，要和 AirPlayXPCHelper 一起重启。
- 鼠标键盘：程序造出来的快捷键，⌘ 会“粘”到下一次按键或点击上；打出来的字被当成 fn+A，键盘跑到了程序坞。每个事件都要写明按着哪些键。
- 看屏幕：后台进程问到的“最前面的应用”是旧的；Chrome 要先打招呼才肯报出控件；盖满全屏的透明窗口会挡住所有控件。
- 权限和签名：自己做的证书，`find-identity -v` 不列出来；换了签名，权限要重给。
- 往外发数据：ONNX Runtime 1.32 默认把使用统计发给微软，设 `ORT_DISABLE_TELEMETRY=1` 关掉。
- 每条都写明是查实的、量过的，还是只是怀疑。

Notes from five days on one Mac with macOS 27.3 (Apple silicon). No scripts: most of these can take the sound or the pointer away from whoever uses the Mac.

**Proven**: the cause was seen in a log or a state, and the fix made it go away. **Measured**: it happened so and so often; why is not known. **Suspected**: it fits, nothing more.

## Sound

**The whole Mac loses its sound for 11 to 20 s when a program quits.**
*Measured.* 7 of 7 quits with echo cancellation on (`VoiceProcessingIO`, `setVoiceProcessingEnabled(true)`), 0 of 8 with it off; `coreaudiod` answers nobody during that time. A program that is killed does the same, also a small test recorder.
*Helps:* switch voice processing off before quitting, also on SIGTERM: none in about 8 quits since. Not a full cure: opened and closed again and again in a test, with other sound playing, it still hung 2 times in 12.

**Restarting `coreaudiod` makes it worse each time.** Every program with sound freezes for minutes, all cores are busy.
*Proven.* At each restart of `coreaudiod` alone, `AirPlayXPCHelper` registers its driver twice as often; the log counted 512, 1024, 2048, 4096, 7917. Every program that uses sound rebuilds its list of devices for each one.
*Helps:* restart both together, `sudo killall -9 AirPlayXPCHelper coreaudiod`, and give it some minutes. With both restarted: back in 7 s, one registration.

**Hundreds of `say` processes jam the sound.**
*Suspected.* Four to eight at a time, `coreaudiod` above 100 %, then no answer. A tool that attaches itself to every program with sound was installed, and probably had its share.
*Helps:* one at a time, or keep the clips.

**The window freezes for half a minute when the microphone opens.**
*Measured once:* 31 s with Bluetooth earphones as microphone and output, about 25 s of it in setting up voice processing.
*Helps:* open the microphone off the main thread, and do without echo cancellation when a headset is both. But then Apple's automatic gain is gone too: speech 45 dB down was not noticed at all, until we raised the level ourselves (`audio/gain.py`; then 12 of 12).

**A video in the room is taken for speech, although "headphones" are in use.**
*Proven.* Loudspeakers in the headphone jack are "external headphones" to macOS, and we had switched echo cancellation off for headphones.
*Helps:* treat the jack as loudspeakers; only Bluetooth and USB headsets go without.

**The app crashes, or the microphone never comes back, when earphones change their format** (to 24 kHz, when their microphone is used).
*Proven.* `installTap` raises an Objective-C exception that Swift cannot catch.
*Helps:* a new `AVAudioEngine` for each start, `format: nil`, and a small Objective-C function that catches it. Start then takes 0.5 s.

**The log fills up with `ProcessDownlinkAudio` errors**, some 94 times a second.
*Proven.* Voice processing on, and nothing connected to the output of the engine.
*Helps:* touch `engine.mainMixerNode` before starting. 5,600 lines in 20 s became 31.

**The microphone is there and gives nothing.** The dongle of a wireless headset stays an input when the headset is off, and delivers exact zeros. *Measured.* Look for exact zeros before anything is rounded: a very quiet room is not zero.

**The Mac takes the Bluetooth earphones away from the phone.** *Proven, in the log, once.* Any program that records counts as somebody who wants them, also the Sound page of System Settings (its level meter records). *Helps:* close that page; in the settings of the earphones, connect only when they were last used with this Mac.

**A phone used as microphone is gone after three days.** *Suspected.* iOS restarts a phone that has not been unlocked for 72 hours. Ours was back by itself after about 40 s.

## Mouse and keyboard

**A file ends up in the bin; a click becomes a ⌘-click.**
*Proven.* The modifier of a made-up shortcut stays held for the next made-up event.
*Helps:* write into every single event which keys are held (`flags`, also when there are none), and let go of them explicitly.

**Typed text vanishes, and the Dock has the keyboard.**
*Proven, but for one step.* Text was sent as key events with key code 0, which is the A key, and without `flags`, so they took over whatever modifier macOS had in mind. fn+A means "keyboard to the Dock". The log of WindowServer named the Dock as `keyThief` about 30 ms after each attempt. What had held fn we do not know.
*Helps:* `flags = []`, and a key code that belongs to no shortcut (we use 38, the J key).

**The wrong thing is under the pointer: every control has the same name, or none.**
*Proven.* A see-through window over the whole screen (our own, but other apps have them too) is what the system-wide Accessibility hit test finds.
*Helps:* find the window yourself, and ask the program that owns it.

**A background process cannot see that the user presses a key.** *Seen:* the event tap is created, but never enabled. *Helps:* do it in the app that has the permission, or compare the time of the last click and key press with your own last event.

**What works well:** a click can be handed to one window without moving the pointer (`CGEventPostToPid` with the number of the window). Safari takes it.

## Looking at the screen

**The app "in front" is one that was left, or quit, long ago.**
*Proven.* `NSWorkspace.frontmostApplication` is only brought up to date in a process with a run loop.
*Helps:* the list of windows (`CGWindowListCopyWindowInfo`), or the focused application from Accessibility.

**Chrome has no buttons.**
*Proven.* It tells Accessibility nothing until somebody sets `AXEnhancedUserInterface` on it. The first answer then takes about half a second.

**A screenshot never returns.**
*Seen; cause suspected.* `CGWindowListCreateImage` and its relatives can hang when several ask at once.
*Helps:* ScreenCaptureKit. It also brings only what is new.

**It clicks twice, because the picture is older than the click.** *Proven.* While something moves on the screen a frame from just before the click may still arrive after it. *Helps:* take only a picture whose time is later than the click. More on this: [playing-video](../watching/README.md#4-pressing-play-twice).

**Whether something plays** is told only to Apple's own programs since macOS 15.4. *Seen:* asked through `osascript` it works (0.05 s), but some pages give no title.

## Signing and permissions

**The certificate one has just made is not there.** *Proven.* `security find-identity -v` leaves out a home-made one; without `-v` it is listed.

**After a new build all permissions are gone, or shown as given and not working.** *Proven.* They belong to the signature. *Helps:* always sign with the same certificate, home-made will do; when the old entries do not fit, `tccutil reset ScreenCapture <bundle id>`, `tccutil reset Accessibility <bundle id>`, and give them again. `codesign` may wait for a keychain window that nobody sees: do not stop it after a time, and swap only a verified app in.

**A permission prompt shows an old name.** *Suspected.* The name in the "local network" prompt was the one from before we renamed the app. An older copy with the same bundle identifier was still on the disk, and the program inside the app still had its old name, too. We changed both and did not look further which it was.

## Leaving the Mac without being asked

**ONNX Runtime 1.32 sends usage statistics to Microsoft.** *Proven* (it keeps a store for them, `onnxruntime.db`, and has a switch): name of the model, hardware, errors; we saw no sound, text or pictures in its list of fields. Version 1.26 did not do it here.
*Helps:* `ORT_DISABLE_TELEMETRY=1` in the environment before it is loaded. If you write "nothing leaves the Mac", look at the open connections of every process, and at what the libraries do by default.

## Models on the Mac's GPU

**The speech model grows to 13 GB in an hour.** *Proven.* MLX keeps every freed buffer, and each length of speech leaves its own.
*Helps:* `mx.set_cache_limit`. 153 requests, from our notes:

| Limit | Memory | A request |
|---|---|---|
| none | 18 GB | 25 ms |
| **2 GB (used)** | 4.9 GB | 23 ms |
| 1 GB | | 30 ms |
| 0.5 GB | | 40 ms |

**The first look after a pause is slow.** *Measured:* 0.40 s after two seconds of rest, 0.23 s while busy. *Helps:* a tiny request now and then while something is waited for. And two big models at the same time spoil every timing.
