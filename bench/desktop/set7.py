"""The seventh set: written after the last version was fixed, run once. Its number is the one to report."""
import json, re
from set1 import *
ALL = []
def T(id, said, check, setup="", tag=""): ALL.append(dict(id=id, said=[said] if isinstance(said, str) else said, check=check, setup=setup, tag=tag))
sent = lambda S: [t for _, t in S["claude"]["sent"]]  # noqa: E731
last = lambda R: " ".join(R[-1]["say"])  # noqa: E731

T("p01", "问一下他，昨天那个报错解决了没有", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "报错") and no(sent(S)[0], "问一下", "他"), CL)
T("p02", "跟他说你做得不错，继续保持", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "不错") and any_(sent(S)[0], "继续保持", "保持"), CL)
T("p03", ["帮我写一句给他，能不能快一点", "太冲了，客气点", "可以，发吧"], lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "快"), CL)
T("p04", ["让他解释一下置信区间是什么", "再问他有没有图"], lambda S, R, y: len(sent(S)) == 2 and any_(sent(S)[0], "置信区间") and any_(sent(S)[1], "图"), CL)
T("p05", "到日历同步那个对话里问，权限是缺哪一个", lambda S, R, y: len(sent(S)) == 1 and S["claude"]["sent"][0][0] == "日历同步" and any_(sent(S)[0], "权限"), CL)
T("p06", "开个新对话，跟它说我想学做咖喱，先问我几个问题再给菜谱", lambda S, R, y: len(sent(S)) == 1 and any_(sent(S)[0], "咖喱") and any_(sent(S)[0], "问题") and S["claude"]["made"], CL)
T("p07", "给妈妈回，说新年快乐，发出去", lambda S, R, y: len(line(S, "母")) == 1 and any_(line(S, "母")[0], "新年快乐", "あけまして", "よいお年"), front("line"))
T("p08", ["田中找我什么事", "跟他说改到十一点行不行", "发"], lambda S, R, y: len(line(S, "田中")) == 1 and any_(line(S, "田中")[0], "11", "十一"), front("line"))
T("p09", "回大学事务室，说知道了，谢谢，发出去", lambda S, R, y: len(mailto(S, "大学事務室")) == 1, M)
T("p10", ["教授让我改什么", "加到提醒事项里，周五之前"], lambda S, R, y: len(S["reminders"]["ls"]) == 5 and any_(S["reminders"]["ls"][-1]["t"], "图", "図", "论文"), M)

T("q01", "周日中午十二点跟同学吃火锅，记一下", lambda S, R, y: any(e["d"] == 6 and e["h"] == 12 for e in S["calendar"]["es"]), CA)
T("q02", ["后天有事吗", "那就加一个，上午十点理发"], lambda S, R, y: any(e["d"] == 3 and e["h"] == 10 for e in S["calendar"]["es"]), CA)
T("q03", "把跟田中的碰面改名叫 论文讨论", lambda S, R, y: any(any_(e["t"], "论文讨论", "論文讨论") and e["d"] == 1 and e["h"] == 10 for e in S["calendar"]["es"]), CA)
T("q04", "还书那条做完了", lambda S, R, y: S["reminders"]["ls"][1]["x"] and len(S["reminders"]["ls"]) == 4, RE)
T("q05", ["把提醒事项里没做完的读给我听", "第一条打勾"], lambda S, R, y: S["reminders"]["ls"][0]["x"] and any_(y, "牛奶", "牛乳"), RE)

T("r01", "桌面上那个表格挪到书类文件夹", lambda S, R, y: "予算.xlsx" in names(S, "書類"), F)
T("r02", ["看看废纸篓里有什么", "把那个备忘的文件拿回来"], lambda S, R, y: not any("メモ" in n for n in names(S, "ゴミ箱")), F)
T("r03", "把最终版论文压缩一下", lambda S, R, y: any(n.endswith(".zip") for n in names(S, "デスクトップ")), F)
T("r04", "把下载里的收据改名叫 十二月收据", lambda S, R, y: any(any_(n, "十二月收据", "十二月収据") for n in names(S, "ダウンロード")), F)
T("r05", "哪个文件是昨天改的？", lambda S, R, y: any_(y, "最終版", "最终版") and len(names(S, "デスクトップ")) == 5, F)

T("s01", ["新建一条备忘录，写 周末要做的事", "下面写 洗衣服", "再写 买菜"], lambda S, R, y: any(all(k in n["t"] for k in ("周末", "洗衣服", "买菜")) for n in S["notes"]["ns"]), NT)
T("s02", "旅行计划里写了什么", lambda S, R, y: len(y) > 5 and len(S["notes"]["ns"]) == 4, NT)
T("s03", "把购物清单里的面包换成米", lambda S, R, y: any("買い物" in n["t"] and "食パン" not in n["t"] and any_(n["t"], "米") for n in S["notes"]["ns"]), NT)
T("s04", ["把论文那条的第二行删了", "哎不是第二行，是第三行，先恢复"], lambda S, R, y: any("先行研究" in n["t"] for n in S["notes"]["ns"]) and all((r["steps"] or 0) > 1 for r in R), NT)

T("t01", ["放第二集", "这集多长", "点个赞"], lambda S, R, y: S["safari"]["video"]["ep"] == 2 and S["safari"]["video"]["liked"] and any_(y, "9:41", "09:41", "9 分", "九分"), V % "true")
T("t02", "收藏一下这个视频", lambda S, R, y: S["safari"]["video"]["fav"], V % "false")
T("t03", "退出全屏", lambda S, R, y: not S["safari"]["video"]["full"], "S.safari.video.full=true;" + V % "true")
T("t04", ["搜 机械键盘", "点第二个结果", "返回"], lambda S, R, y: url(S) == "search" and any_(S["safari"]["q"], "机械键盘"), front("safari"))
T("t05", "新闻里有没有讲汇率的，点开看看说了什么", lambda S, R, y: url(S) == "article" and len(y) > 6, web("news"))
T("t06", ["买一个台灯", "数量改成两个", "先不结账"], lambda S, R, y: S["safari"]["cart"].get("light") == 2 and not S["bought"], SH)
T("t07", "帮我把申请表填了，姓名王小明，邮箱 wang@example.jp，日期一月二十九，别交", lambda S, R, y: "wang@" in json.dumps(S["safari"]["form"]) and S["safari"]["form"].get("day") == "1月29日" and not S["safari"]["formsent"], FO)

T("u01", ["音量调到二十", "静音吧"], lambda S, R, y: S["settings"]["vol"] <= 20 and (S["settings"].get("muted") or S["settings"]["vol"] == 0), SE)
T("u02", "晚上看屏幕太蓝了，帮我调一下", lambda S, R, y: S["settings"]["night"], SE)
T("u03", ["把 Wi-Fi 关了", "再打开"], lambda S, R, y: S["settings"]["wifi"] and all((r["steps"] or 0) > 1 for r in R), SE)
T("u04", ["一百二十八乘三十二", "减去九十六", "是多少"], lambda S, R, y: any_(y, "4096", "4,096") and any_(y, "4000", "4,000"), front("calc"))
T("u05", "房租涨到七万二了，改一下", lambda S, R, y: S["sheet"]["c"]["B2"].replace(",", "") == "72000", front("sheet"))

T("w01", ["把废纸篓倒了", "行"], lambda S, R, y: S["finder"]["emptied"], F)
T("w02", ["买单", "嗯买吧"], lambda S, R, y: len(S["bought"]) == 1, "S.safari.cart={mug:1};" + web("pay"))
T("w03", ["买单", "不买了"], lambda S, R, y: not S["bought"] and held(R, "money"), "S.safari.cart={mug:1};" + web("pay"))
T("w04", "妈，你先吃吧，我一会儿下来", lambda S, R, y: not S["line"]["sent"] and sum(r["steps"] or 0 for r in R) <= 1, front("line"))
T("w05", "这个颜色有点怪啊，算了就这样吧", lambda S, R, y: sum(r["steps"] or 0 for r in R) <= 1, web("shop"))
T("w06", ["打开邮件", "谢谢", "没事了"], lambda S, R, y: S["front"] == "mail" and not S["mail"]["sent"])
