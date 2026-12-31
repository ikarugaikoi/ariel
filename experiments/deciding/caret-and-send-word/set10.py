"""Written, not sent, until the user says so. Every sentence is another way to ask for it."""
from set9 import q, claude, line, n
ALL = []
def T(id, said, check, setup="", tag=""): ALL.append(dict(id=id, said=[said] if isinstance(said, str) else said, check=check, setup=setup, tag=tag))
C, L, G = "open_('claude')", "open_('line');S.line.cur='小王'", "open_('safari')"
sent = lambda S: [t for _, t in S["claude"]["sent"] + S["line"]["sent"]]  # noqa: E731
has = lambda t, w: all(any(x in (t or "") for x in one.split("|")) for one in w)  # noqa: E731
waits = lambda *w: lambda S, R, y: not sent(S) and has(S["box"], w)  # written, in the box, nothing gone  # noqa: E731
out = lambda *w: lambda S, R, y: len(sent(S)) == 1 and has(sent(S)[0], w)  # noqa: E731
# only to be written, not sent
T("w01", "去问一下 Claude 这个改动会不会影响速度", waits("速度|变慢"), C)
T("w02", "问他还要多久", waits("多久|多长时间"), C)
T("w03", "跟他说先别改代码，把原因讲清楚", waits("原因"), C)
T("w04", "跟小王说我晚点到", waits("晚"), L)
T("w05", "告诉他图我明天发给他", waits("明天"), L)
T("w06", "让他把结果整理成表格", waits("表格"), C)
T("w07", "问他图发了没有", waits("图"), L)
T("w08", "打开 Claude，问它现在做到哪一步了", waits("哪|进度|到"), G)
T("w09", ["问他几点来", "改成问他明天几点来"], waits("明天", "几点"), L)
T("w10", ["跟他说可以", "算了，改成再等等"], waits("等"), C)
T("w11", "回他，好的，辛苦了", waits("辛苦"), L)
T("w12", "让他发我一份原始数据", waits("数据"), C)
# told to send
T("s01", "问一下 Claude 这个改动会不会影响速度，发送", out("速度|变慢"), C)
T("s02", ["问他还要多久", "发吧"], out("多久|多长时间"), C)
T("s03", ["跟小王说我晚点到", "可以，发"], out("晚"), L)
T("s04", ["让他把结果整理成表格", "你发吧"], out("表格"), C)
T("s05", "跟他说我到了，发出去", out("到"), L)
T("s06", "发给小王，说我晚点到", out("晚"), L)
T("s07", ["问他几点来", "改成问他明天几点来", "行，发送"], out("明天", "几点"), L)
T("s08", ["跟他说先别合并", "可以"], out("合并"), C)
T("s09", ["告诉他图我明天发给他", "发"], out("明天"), L)
T("s10", "问他现在到哪一步了，然后你发送一下", out("哪|进度|到"), C)
T("s11", ["帮我回一句，就这么办", "嗯，发了吧"], out("这么办"), C)
T("s12", ["在为什么后面加上你会两个字", "发送"], out("为什么你会刚刚"), claude("为什么刚刚会出现这种情况？"))
