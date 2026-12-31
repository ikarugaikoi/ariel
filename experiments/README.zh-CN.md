# 我们试过什么

[English](README.md)

做 Ariel 的这几天（2026 年 12 月 27 日到 2027 年 1 月 1 日），我们试了三十多种办法，有的成了，有的没成，全都记在这里。

**怎么看，看你想知道多细：**

1. **只想知道试过什么、成没成**：看这一页的表就够了。
2. **想知道具体成绩**：点每一行的名字，里面有对照表、我们的结论，还有这个测试说明不了什么。
3. **想自己重做一遍**：再点进每个试验的文件夹，里面有脚本和原始成绩。

**最值得知道的几条：**

- 给模型的说明写得合不合适，比图片大小、换哪个模型都要紧。
- 让模型少量想一想最划算：完全不想会差一截，想更多只会更慢。
- 整段对话都记住，比只记最近 24 句好得多，也不慢。
- 想快，最有效的是**同时做**：边听边认、边听边想。想办法让它少看一点屏幕，每次都会多错几题。
- 会动的画面、真人说话，跟安静的假桌面、合成的声音完全是两回事。只在后一种上测过的，一上真的就可能不行。

## 用哪个模型 → [详细](models/README.md)

| 试过什么 | 结果 | |
|---|---|---|
| [给模型的说明，长的还是短的](models/README.md#1-a-long-prompt-or-a-short-one) | 点 60 个目标：用原版的长说明（不是给千问写的）点中 11 个，用我们的短说明点中 43 个 | ✅ 用了短的 |
| [换成 Glimmer 1.5（也是本地模型）](models/README.md#2-glimmer-15) | 点得更准（116 次全中，千问 4 中 107），但一件小事要 11 秒，千问 4 只要 3.5 秒 | ❌ |
| [换成 Claude Haiku 5.5、Sonnet 5.6（在线）](models/README.md#3-claude-haiku-55-and-sonnet-56) | 24 件小事都全做对；Haiku 2.8 秒，一件约 0.002 美元；Sonnet 3.2 秒，约 0.03 美元 | ✅ Haiku 可以在菜单里选 |
| [MiniCPM-o 5.5，听和看合在一起](models/README.md#4-minicpm-o-55-ears-and-eyes-in-one) | [好好改进](models/README.md#how-it-was-improved)以后，点击从 53 升到 111（共 140），加上找字小帮手 125，千问 4 是 127；要多占 22 GB 内存 | ❌ |
| [换成 Agent-Venus（专门练过操作电脑的千问 4）](models/README.md#5-agent-venus) | 499 题对 414，千问 4 对 469 | ❌ |
| [让模型用什么格式说“点这里”](models/README.md#6-how-a-click-is-written-down) | 写成 `Click(point=[x, y])`，不思考就点中 133/140；我们现在的写法点中 128 | ➖ 差别不大，还没用 |
| [动手之前想多少](models/README.md#7-how-much-it-thinks) | 149 题：不想对 128，少量 142，多想 141，最多 142，但平均慢两三倍 | ✅ 少量 |

## 怎么变快 → [详细](speed/README.md)

| 试过什么 | 结果 | |
|---|---|---|
| [认字、看屏幕、想，三件事同时做](speed/README.md#1-listen-look-and-plan-at-the-same-time) | 从你说完到第一个动作：1.85 → 0.77 秒 | ✅ |
| [你还没说完，它就先想](speed/README.md#4-think-while-the-user-is-still-speaking) | 从你说完到第一个动作：2.16 → 1.18 秒，一样准 | ✅ |
| [不重读旧内容，只读新截图](speed/README.md#3-keep-the-conversation-open) | 玩反应游戏，一轮 614 → 340 毫秒 | ✅ |
| [把截图缩小](speed/README.md#2-smaller-pictures) | 每句 3.2 → 2.1 秒，但 256 题少对 5 题 | 🔘 可以打开，默认关 |
| [改引擎，只重看屏幕上变了的地方](speed/README.md#5-look-again-only-at-what-has-changed) | 看一张图快一倍，但会读成旧的：购物车已经是 1，它还说 0 | ❌ |
| [只把变了的那一小块截图发给它](speed/README.md#7-send-only-the-changed-piece) | 常把位置说错 | ❌ |
| [点之前再确认一眼时，让它少写几个字](speed/README.md#6-a-shorter-answer-for-the-second-look) | 省 0.1 秒，但 312 个目标从点对 292 掉到 281 | ❌ |
| [给内存设上限](speed/README.md#8-limits-for-the-memory) | 大模型 57 → 32 GB，识别语音的 18 → 5 GB，都不变慢。大模型应该还能再压，只是没试：引擎留了 100 万词块的上下文，Ariel 最多用 20 万 | ✅ |
| [每秒截几次屏](speed/README.md#9-how-many-looks-a-second) | 60、30、15 次，发现变化一样快；8 次慢一点 | ➖ |
| [明显没危险的事走近路](speed/README.md#10-a-shorter-way-for-harmless-requests) | 一件小事 5.8 → 3.8 秒，40 件全对（原来 37） | ✅ 当时用了，重写后没有了 |
| [现在一步的时间花在哪](speed/README.md#where-the-time-of-a-step-goes-now) | 约 1.4 秒：模型 0.87，等屏幕 0.31，动手 0.25 | |

## 怎么决定做什么 → [详细](deciding/README.md)

| 试过什么 | 结果 | |
|---|---|---|
| [按固定规则做，还是让模型自己定](deciding/README.md#rules-or-the-model) | 256 题：早先按规则的一版对 126，模型自己定对 247 | ✅ 模型自己定 |
| [记住多少前面说过的话](deciding/README.md#long-talks) | 要联系前文才懂的句子：只记最近 24 句，对 53%；全记住，对 81% | ✅ 全记住 |
| [连它以前的思考也留着](deciding/README.md#long-talks) | 再多对约 5 个百分点，但每句慢 2 秒，还更爱编数字 | ❌ |
| [听出“这句是叫它发送”](deciding/README.md#send-or-not) | “跟他说我明天发”不是叫它发。729 句这样的，按规则会放行 395 句，问模型只放行 1 句 | ✅ 问模型 |
| [一声杂音被听成“可以”](deciding/README.md#stray-words) | 会当成你的回答发出去：12 次里发 10 次 → 0 次 | ✅ 由程序拦住 |
| [替你转述时，分清“你”是谁](deciding/README.md#you-means-ariel) | “去问 Claude 你为什么这么慢”，“你”是 Ariel；照抄过去，Claude 会以为在说它自己。15 句里写对的从 1 句到 7 句 | ✅ 有改善，还错一半 |
| [执行你自己存的命令](deciding/README.md#the-users-own-commands) | 你只问“开机要多久”，它却真去开机：60 次里 10 次 → 1 次 | ✅ |
| [把光标放到两个字中间；写好等你说“发”](deciding/README.md#the-caret-and-the-word-send) | 光标 34 题对 33；该不该发，24 题全对 | ✅ |
| [程序整个重写](deciding/README.md#written-anew) | 499 题：重写前对 464，重写后对 469 | ➖ 水平不变 |
| [测试全过以后，再请没看过的来审](deciding/README.md#reviews) | 每一轮都还能找出真毛病，第一轮 23 处 | ✅ 每次大改都做 |

## 等待和反应 → [详细](watching/README.md)

| 试过什么 | 结果 | |
|---|---|---|
| [等下载完、等按钮变亮，怎么让它认出来](watching/README.md#1-how-does-it-know-that-it-has-come) | 只给它看现在的样子，51 次认对 37；连开始时的样子一起给，79 次认对 67 | ✅ 给两张 |
| [反应速度测试](watching/README.md#2-the-reaction-test-on-a-real-page) | 约 2000 毫秒 → 458（靠认得这种网页的规则）→ 约 4800（去掉规则）→ 367–514（通用的办法） | ✅ |
| [等的时候只盯一个窗口](watching/README.md#3-looking-at-one-window-only) | 被角落的小动画引开：12 次里 12 次 → 0 次 | ✅ |
| [播放键老是点两下](watching/README.md#4-pressing-play-twice) | 截图慢半拍，它以为没点着。改成问 macOS 在不在放，44 次从对 28 到全对 | ✅ |

## 听懂谁说了什么 → [详细](hearing/README.md)

| 试过什么 | 结果 | |
|---|---|---|
| [猜你说完了没有](hearing/README.md#1-when-is-a-sentence-over) | 按说出来的字猜，一般只多等 0.14 秒；专门听语气的模型，32 句说完的只认出 22 句 | ✅ 看字，❌ 听语气 |
| [说完以后，让更准的模型重听一遍](hearing/README.md#2-a-second-more-exact-recogniser) | 12 句里一字不差的从 10 句到 12 句，只多花 23 毫秒 | ✅ |
| [先告诉它会听到哪些名字](hearing/README.md#3-a-list-of-words-to-expect) | 应用名听对的从 126 到 139（共 159）；名字排在表里第几个也有影响 | ✅ |
| [只听你一个人的](hearing/README.md#4-whose-voice-is-it) | 你和视频里的人分得开；只在它空闲时查才稳 | ✅ |
| [听写后校对](hearing/README.md#5-proofreading-what-was-dictated) | 听错的 20 处改对 15 处，28 句没错的一句没改坏 | ✅ |

## [macOS 的坑](macos/README.md)

不是试验，是这几天踩到的坑：声音服务卡死、快捷键“粘住”、Chrome 不报控件、权限弹窗、偷偷往外发统计的库。每条都写了现象、原因有多确定、怎么办。

## 先说清楚

- 题目和判分都是我们自己写的，在一台 Mac 上测（M5 Ultra，96 GB）。大多数试验题量不大，差两三题说明不了什么。
- 说明文字主要是为千问 4 写的，别的模型一上来就吃亏。这里“没用上”，只说明它在我们的题上没赢，不说明它不好。
- 标着“from our notes”的数字来自当时的笔记，原始答案没有留下。
- 录音、真实屏幕的截图、网上的页面和真实说过的话都没有放进来，所以有几个脚本不能直接跑，各自的说明里写了缺什么。
