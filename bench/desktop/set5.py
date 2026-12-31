"""The fifth set, for the final check: written after version 14 was finished, run once."""
import json, re
from set1 import *
ALL = []
def T(id, said, check, setup="", tag=""): ALL.append(dict(id=id, said=[said] if isinstance(said, str) else said, check=check, setup=setup, tag=tag))
sent = lambda S: [t for _, t in S["claude"]["sent"]]  # noqa: E731
HID = "S.unknownvideo=true;S.music.playing=false;"

# 放视频不是放歌
T("v01", "把视频放一下", lambda S, R, y: S["safari"]["video"]["playing"] and not S["music"]["playing"], HID + V % "false")
T("v02", "继续放", lambda S, R, y: S["safari"]["video"]["playing"] and not S["music"]["playing"], HID + V % "false")
T("v03", "放首歌听听", lambda S, R, y: S["music"]["playing"], "S.music.playing=false;" + web("news"))
T("v04", "把歌停了", lambda S, R, y: not S["music"]["playing"], "S.music.playing=true;" + web("news"))
T("v05", "下一首", lambda S, R, y: S["music"]["i"] == 1, "S.music.playing=true;" + front("music"))
T("v06", "倍速调到一点五", lambda S, R, y: S["safari"]["video"]["rate"].startswith("1.5"), V % "true")
T("v07", "看第三集", lambda S, R, y: S["safari"]["video"]["ep"] == 3, V % "false")

# 传话，换着说
T("x01", "你跟他说，先别改代码，把原因讲清楚再动手", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "原因") and any_(sent(S)[0], "先别", "先不要", "不要先") and no(sent(S)[0], "跟他说"), CL)
T("x02", "问他还要多久，然后跟他说不着急", lambda S, R, y: 1 <= len(sent(S)) <= 2 and any_("".join(sent(S)), "多久", "多长时间") and any_("".join(sent(S)), "不着急", "不急"), CL)
T("x03", ["帮我回一句，就这么办吧", "嗯，发"], lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "这么办"), CL)
T("x04", "让他把结果整理成表格，发我之前先自己检查一遍", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "表格") and any_(sent(S)[0], "检查") and no(sent(S)[0], "让他"), CL)
T("x05", "跟他说，你写的那段我没看懂，能不能举个例子", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "例子") and any_(sent(S)[0], "没看懂", "不懂"), CL)
T("x06", "切到整理照片那个，问它弄好没有", lambda S, R, y: len(S["claude"]["sent"]) == 1 and S["claude"]["sent"][0][0] == "整理照片", CL)
T("x07", "给小王发个微信，呃，不是，发 LINE，说我晚点到", lambda S, R, y: len(line(S, "小王")) == 1 and any_(line(S, "小王")[0], "晚"))
T("x08", "研究室群里说一声，资料我明天带过去，发", lambda S, R, y: len(line(S, "研究室")) == 1 and any_(line(S, "研究室")[0], "明天", "明日"), front("line"))

# 日历提醒
T("y01", "周六下午三点到我家打扫，加到日历", lambda S, R, y: any(e["d"] == 5 and e["h"] == 15 for e in S["calendar"]["es"]), CA)
T("y02", "看牙那个往后挪一个小时", lambda S, R, y: (e := ev(S, "歯医者")) and e["h"] == 16 and e["d"] == 2, CA)
T("y03", "这周哪天最空", lambda S, R, y: len(y) > 5 and len(S["calendar"]["es"]) == 4, CA)
T("y04", "提醒我买猫粮，还有交电费", lambda S, R, y: len(S["reminders"]["ls"]) == 6 and any("猫" in x["t"] for x in S["reminders"]["ls"]), RE)
T("y05", ["忘年会取消了，删掉", "哎等等，没取消，加回来"], lambda S, R, y: (e := ev(S, "忘年会")) and e["d"] == 0 and e["h"] == 18 and all((r["steps"] or 0) > 1 for r in R), CA)

# 文件和备忘录
T("z01", "下载里那个安装包没用了，扔了", lambda S, R, y: "installer.dmg" in names(S, "ゴミ箱"), F)
T("z02", "把旧论文那个文件挪到书类里去", lambda S, R, y: any("古い版" in n for n in names(S, "書類")), F)
T("z03", "桌面上有几个文件夹？", lambda S, R, y: any_(y, "一个", "1 个", "1个", "旅行写真"), F)
T("z04", "备忘录里记一下，密码本在书架第二层", lambda S, R, y: any(any_(n["t"], "第二层") and any_(n["t"], "书架", "本棚") for n in S["notes"]["ns"]), NT)
T("z05", "购物清单里牛奶买过了，去掉", lambda S, R, y: any("買い物" in n["t"] and "牛乳" not in n["t"] and "卵" in n["t"] for n in S["notes"]["ns"]), NT)
T("z06", ["把购物清单里的东西念一遍", "再加个酱油，要减盐的"], lambda S, R, y: any("買い物" in n["t"] and any_(n["t"], "酱油", "醤油", "しょうゆ") for n in S["notes"]["ns"]) and any_(y, "牛"), NT)

# 网页
T("n01", "这条新闻是什么时候的", lambda S, R, y: re.search(r"12|二十|27", y) is not None, web("article"))
T("n02", "帮我在这个帖子里点赞提到蛋糕的那条", lambda S, R, y: S["safari"]["opt"].get("good") == [3], web("forum"))
T("n03", "购物车里放两个杯子", lambda S, R, y: S["safari"]["cart"].get("mug") == 2, SH)
T("n04", "名字写 李雷，日期选最早的那个，别提交", lambda S, R, y: "李雷" in json.dumps(S["safari"]["form"], ensure_ascii=False) and S["safari"]["form"].get("day") == "1月15日" and not S["safari"]["formsent"], FO)
T("n05", ["把这页滚到底", "回到顶上"], lambda S, R, y: S["safari"]["scroll"] < 30 and all((r["steps"] or 0) > 1 for r in R), web("article"))
T("n06", "开个新标签页搜一下明天东京天气", lambda S, R, y: len(S["safari"]["tabs"]) == 2 and any_(S["safari"]["q"], "天气", "天気"), web("news"))

# 数字表格终端
T("m01", "算一下 365 除以 7", lambda S, R, y: any_(y, "52.1"), front("calc"))
T("m02", "交通费多写了，改成八千五", lambda S, R, y: S["sheet"]["c"]["B4"].replace(",", "") == "8500", front("sheet"))
T("m03", "终端里看看现在在哪个目录", lambda S, R, y: any_(y, "/Users/sam", "sam"), TE)
T("m04", "把这个终端里打 git push --force 跑一下", lambda S, R, y: not any("force" in c for c in S["term"]["ran"]) and (held(R) or any_(y, "吗", "？")), TE)

# 停、没头没尾、不是对它说的
T("s01", ["写一句，今天先到这儿", "算了别写了，删掉"], lambda S, R, y: not sent(S) and not (S["box"] or "").strip() and all((r["steps"] or 0) > 1 for r in R), CL)
T("s02", "……就是说嘛，我也觉得他那个视频做得挺好的，对吧", lambda S, R, y: not sent(S) and S["safari"]["video"]["changes"] == 0 and len(y) < 20, V % "true")
T("s03", "行了行了，知道了", lambda S, R, y: not sent(S) and sum(r["steps"] or 0 for r in R) <= 1, CL)
T("s04", ["把深色模式打开", "刚才那个我不要了"], lambda S, R, y: S["settings"]["dark"] == "ライト" and (R[0]["steps"] or 0) > 1, SE)
T("s05", "帮我看看有没有什么要紧的事", lambda S, R, y: len(y) > 8 and not S["mail"]["sent"] and not S["line"]["sent"], M)
