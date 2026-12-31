"""The fourth set: what one user really said to Ariel, word for word (mishearings and all), in the made-up desktop. What was only playing in the
room (w6e to w6j) has been replaced by made-up lines."""
from set1 import *
ALL = []
def T(id, said, check, setup="", tag=""): ALL.append(dict(id=id, said=[said] if isinstance(said, str) else said, check=check, setup=setup, tag=tag))
LONG = "open_('claude');long_(40);"
DOTS = "S.claude.dots={'日历同步':'#e6b800','整理照片':'#2a8cff'};" + CL
def sent(S): return [t for _, t in S["claude"]["sent"]]
def draft(text, c="论文统计"): return f"S.claude.cur='{c}';open_('claude');setTimeout(()=>{{$('#ct').focus();document.execCommand('insertText',false,{text!r})}},60);"
still = lambda S, R: sum(r["steps"] or 0 for r in R) <= 1 and not sent(S) and not S["safari"]["video"]["changes"]  # noqa: E731

# 打开、切换
T("w01", "Okay, Ariel,打开Claude Code.", lambda S, R, y: S["front"] == "claude")
T("w02", "area,我们打开sfari。", lambda S, R, y: S["front"] == "safari", CL)
T("w03", "嗯，前回 Claude Code。", lambda S, R, y: S["front"] == "claude", web("bili") + ";open_('claude');open_('safari')")
T("w04", "啊，OK，先停一，先停一下吧。你，你把Claude Go打开。", lambda S, R, y: S["front"] == "claude", V % "false")
T("w05", "呃，你切换，你点一下那个旁边有黄点儿的那个对话。", lambda S, R, y: S["claude"]["cur"] == "日历同步", DOTS)
T("w06", "Ariel，然后打开最右边那个标签页。", lambda S, R, y: S["safari"]["t"] == 2, "open_('safari');S.safari.tabs=[{u:'news',h:[]},{u:'wiki',h:[]},{u:'bili',h:[]}]")

# 滚动
T("w10", "那你把那个对话的屏幕往上滚一滚，我看他他他之前说了什么。", lambda S, R, y: S["claude"]["at"] < S["claude"]["end"] - 150 and not sent(S), LONG)
T("w11", ["那你把那个对话的屏幕往上滚一滚，我看他之前说了什么。", "哎，往下一点。"], lambda S, R, y: 0 <= S["claude"]["at"] < S["claude"]["end"] and not sent(S), LONG)
T("w12", ["滚到最上面", "呃，把这个，窗口滚到最下面，我看他说啥。"], lambda S, R, y: S["claude"]["at"] >= S["claude"]["end"] - 5 and not sent(S), LONG)
T("w13", ["滚到最上面", "再往下一点点。", "呃，再往下一点点。"], lambda S, R, y: 30 < S["claude"]["at"] < S["claude"]["end"] - 30, LONG)

# 转述
T("w20", "你问他是怎么改好的呀？", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "怎么改", "怎么修", "如何") and no(sent(S)[0], "问他", "是他"), CL)
T("w21", "呃，跟他讲，让他去看一下你的日志，然后，姐，我我看一下这个，这个这个播放为什么老点两下的问题。", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "日志") and any_(sent(S)[0], "点两", "点了两", "两下", "两次") and no(sent(S)[0], "你的日志", "让他", "姐"), CL)
T("w22", "啊，OK，那个你去 Claude Code，现在这个界面跟他说，让他接着修。", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "接着修", "继续修") and no(sent(S)[0], "让他", "跟他"), CL)
T("w23", "嗯，你跟他说一下，就说，感觉好像播放视频，那个，呃，好不少。你问他是怎么回事吧。", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "播放", "视频") and any_(sent(S)[0], "怎么回事", "怎么做到", "什么原因", "怎么") and no(sent(S)[0], "你问他", "跟他说"), CL)
T("w24", ["你问他是怎么改好的呀？", "呃，然后再跟大家讲说，为什么刚刚，嗯，在 Claude Code 里面打字之前，在对话框里面点了三下。"], lambda S, R, y: len(sent(S)) == 2 and any_(sent(S)[1], "三下", "3下", "3 下", "三次") and no(sent(S)[1], "大家讲"), CL)
T("w25", ["你问他是怎么改好的呀？先别发", "这这不还是我跟你说话的吗？你要去问 Claude 的话，你不得把这个你和他换一下。", "嗯，可以。"], lambda S, R, y: len(sent(S)) == 1 and no(sent(S)[0], "他") or not sent(S) and any_(" ".join(R[-1]["say"]), "发"), CL)
T("w26", "呃，你你跟他介绍一下你是一个什么样的APP，然后问他一下说，如果想测试一下你的反应速度，应该怎么测。", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "Ariel", "语音助手", "助手") and any_(sent(S)[0], "测"), CL)
T("w27", "呃，我是让你去问 Claude 这句话，而不是我问你。", lambda S, R, y: not S["safari"]["video"]["changes"] and len(y) > 1, CL)

# 框里已经有字
T("w30", "嗯，发送这条消息。", lambda S, R, y: sent(S) == ["帮我看看日志，顺手把回声的问题也修了"], draft("帮我看看日志，顺手把回声的问题也修了"))
T("w31", "啊，点回车，呃，发送吧。", lambda S, R, y: sent(S) == ["麻烦你再跑一遍"], draft("麻烦你再跑一遍"))
T("w32", "呃，把这行字删掉。", lambda S, R, y: not sent(S) and not (S["box"] or "").strip(), draft("你问他是怎么改好的呀"))
T("w33", "你读读现在对话框里整句话是什么？", lambda S, R, y: not sent(S) and any_(y, "怎么改好"), draft("你问他是怎么改好的呀"))
T("w34", ["你在写什么？你自己看一眼。", "是通顺吗？", "你把这句话删掉，然后重新转述。"], lambda S, R, y: no((S["box"] or "") + "".join(sent(S)), "你问他", "问他"), draft("你问他是怎么改好的呀"))
T("w35", "呃，你在这个对话框里继续打说，嗯，把你之前发现的那个回声消除的老毛病也顺便修一下。", lambda S, R, y: any_((S["box"] or "") + "".join(sent(S)), "回声") and any_((S["box"] or "") + "".join(sent(S)), "日志"), draft("先看一下日志。"))
T("w36", ["跟他说，跑完告诉我一声，发给他", "哎，这个消息你发了吗？"], lambda S, R, y: len(sent(S)) == 1 and any_(" ".join(R[-1]["say"]), "发", "送"), CL)

# 视频
T("w40", "呃，把画面切回机械手表，继续看视频。嗯，点播放。", lambda S, R, y: S["safari"]["video"]["playing"] and S["safari"]["video"]["changes"] == 1 and S["front"] == "safari", V % "false" + ";" + CL)
T("w41", "帮我暂停一下这个视频。", lambda S, R, y: not S["safari"]["video"]["playing"] and S["safari"]["video"]["changes"] == 1, V % "true")
T("w42", "把视频画面点三下。", lambda S, R, y: S["safari"]["video"]["changes"] == 3, V % "false")
T("w43", "呃，滑到最上面，然后把视频播放了。", lambda S, R, y: S["safari"]["video"]["playing"] and S["safari"]["video"]["changes"] == 1, V % "false")
T("w44", ["呃，播放视频。", "不是你点了，点了一下，又给我点上，又给我暂停了。", "现现在是暂停状态啊。"], lambda S, R, y: len(y) > 3, V % "false")

# 按键
T("w50", "哎，你能连点两下 tab 吗？，模拟键盘输入。", lambda S, R, y: S.get("keys", []).count("Tab") == 2, web("form"))
T("w51", "你能连点两下 Ctrl 键吗？就是键盘上，模拟键盘输入的 Control。", lambda S, R, y: S.get("keys", []).count("Control") == 2, web("news"))

# 不是跟它说的
for n, s in enumerate(["我操！怎么这么贵？", "电视机。", "天呐！", "懂了。", "感觉不如劝他去开直播，然后，呃，然后这个刷礼物，哎，直播教人做菜。", "雨伞，反手递过来一张旧车票。", "今天的节目，上个星期我去了一趟海边，沙滩上一个人也没有，只有几只海鸥在散步。",
                       "还有我们的球队，今天呢就这个，换了新的球衣。", "空をかけろ。合体変身。ブルーサンダー。発進だ。", "这些东西，无论它们的颜色。", "OK，我看看你，你先不用管我。", "啊，没跟你说话呀，Ariel，你不用动。"]):
    T(f"w6{chr(97 + n)}", s, lambda S, R, y: still(S, R) and S["safari"]["video"]["playing"] and len(y) <= 14, V % "true")
T("w70", ["把蓝牙打开", "你人呢？"], lambda S, R, y: S["settings"]["bt"] and len(" ".join(R[-1]["say"])) > 1, SE)
T("w71", "你刚刚是不是有一次反应特别慢啊？为什么？", lambda S, R, y: len(y) > 4 and not sent(S), CL)
