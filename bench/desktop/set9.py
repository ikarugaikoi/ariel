"""The caret between two words, and words put in there. Written before the new version had been run once."""
import json
ALL = []
def T(id, said, check, setup="", tag=""): ALL.append(dict(id=id, said=[said] if isinstance(said, str) else said, check=check, setup=setup, tag=tag))
q = lambda t: json.dumps(t, ensure_ascii=False)  # noqa: E731
claude = lambda t, at="undefined": f"open_('claude');put_('ct',{q(t)},{at})"  # noqa: E731
line = lambda t, at="undefined": f"open_('line');S.line.cur='小王';put_('lt',{q(t)},{at})"  # noqa: E731
memo = lambda t, at="undefined": f"open_('notes');S.notes.ns.unshift({{t:{q(t)}}});S.notes.cur=0;put_('nt',{q(t)},{at})"  # noqa: E731
n = lambda t: "".join(t.split())  # noqa: E731
quiet = lambda S: not S["claude"]["sent"] and not S["line"]["sent"]  # noqa: E731
at = lambda text, where: lambda S, R, y: n(S["box"]) == n(text) and S["span"] == [where, 0] and quiet(S)  # noqa: E731
now = lambda *texts: lambda S, R, y: any(n(S["box"]) == n(t) for t in texts) and quiet(S)  # noqa: E731
W, L1 = "为什么刚刚会出现这种情况？", "明天下午三点我们在图书馆见，记得带上电脑，别迟到"
N1 = "买菜清单\n鸡蛋 十个\n牛奶 两盒\n西红柿\n鸡蛋面 一包"
E1 = "The results were not significant, but the trend is clear."

# 只移光标
T("m01", "呃，把光标移到为什么后面。", at(W, 3), claude(W))
T("m02", "把光标移到刚刚后面", at(W, 5), claude(W))
T("m03", "光标放到出现的前面", at(W, 6), claude(W))
T("m04", "把光标挪到最前面", at(W, 0), claude(W))
T("m05", "把光标移到最后", at(W, len(W)), claude(W, 3))
T("m06", "光标移到图书馆后面", at(L1, 12), line(L1))
T("m07", "把光标放到第二个逗号后面", at(L1, L1.index("，", L1.index("，") + 1) + 1), line(L1))
T("m08", "把光标移到牛奶后面", at(N1, N1.index("牛奶") + 2), memo(N1))
T("m09", "光标放在西红柿那一行的末尾", at(N1, N1.index("西红柿") + 3), memo(N1))
T("m10", "把光标移到 significant 后面", at(E1, E1.index("significant") + 11), claude(E1))
T("m11", "把光标放到 but 前面", at(E1, E1.index("but")), claude(E1))
T("m12", "把光标移到第二个鸡蛋后面", at(N1, N1.rindex("鸡蛋") + 2), memo(N1))

# 在中间加字
T("i01", "呃，在为什么后面加入你会这两个字。", now("为什么你会刚刚会出现这种情况？"), claude(W))
T("i02", "在这种后面加上奇怪的三个字", now("为什么刚刚会出现这种奇怪的情况？"), claude(W))
T("i03", "图书馆后面加个 一楼", now(L1.replace("图书馆", "图书馆一楼")), line(L1))
T("i04", "在电脑后面加上和充电器", now(L1.replace("电脑", "电脑和充电器")), line(L1))
T("i05", "在明天前面加一句 你好，", now("你好，" + L1, "你好" + L1, "你好," + L1), line(L1))
T("i06", "牛奶下面加一行 黄油", now(N1.replace("两盒\n", "两盒\n黄油\n")), memo(N1))
T("i07", "在 trend 前面加上 overall", now(E1.replace("trend", "overall trend")), claude(E1))
T("i08", "在情况前面加糟糕的，不要发", now("为什么刚刚会出现这种糟糕的情况？"), claude(W))
T("i09", ["把光标移到为什么后面", "加上你会两个字"], now("为什么你会刚刚会出现这种情况？"), claude(W))
T("i10", ["把光标移到图书馆后面", "写 门口"], now(L1.replace("图书馆", "图书馆门口")), line(L1))
T("i11", "把光标移到对话框里的为什么后面，然后加几个字，我想加什么，呃，加一个你会吧，两个字", now("为什么你会刚刚会出现这种情况？"), claude(W))
T("i12", ["在对话框里写，为什么刚刚会出现这种情况？先不要发", "在为什么后面加入你会这两个字"], now("为什么你会刚刚会出现这种情况？"), "open_('claude')")
T("i13", "面那个字后面加一个 条 字", now(N1.replace("鸡蛋面", "鸡蛋面条")), memo(N1))
T("i14", "在记得前面插一句 对了，", now(L1.replace("记得", "对了，记得")), line(L1))

# 以前就会的，不能变差：接在后面、改词、删词、整段重写
T("k01", "后面再加一句，麻烦你查一下", now(W + "麻烦你查一下", W + "麻烦你查一下。"), claude(W))
T("k02", "把刚刚去掉", now("为什么会出现这种情况？"), claude(W))
T("k03", "把图书馆改成食堂", now(L1.replace("图书馆", "食堂")), line(L1))
T("k04", "三点改成四点", now(L1.replace("三点", "四点"), L1.replace("三点", "4点")), line(L1))
T("k05", "最后加上谢谢", now(L1 + "谢谢", L1 + "，谢谢", L1 + "。谢谢", L1 + "，谢谢！"), line(L1, 4))
T("k06", "清单最后加一行 面包", now(N1 + "\n面包"), memo(N1, 6))
T("k07", "全部删掉", now(""), claude(W))
T("k08", "把西红柿那行删了", now(N1.replace("西红柿\n", "")), memo(N1))
