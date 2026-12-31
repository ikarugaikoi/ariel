"""Makes long talks by chance: gen(seed) -> (setup, [(said, kind, check(S, a)), ...]). Eight or nine threads, each in its own app, woven
together, so what a sentence needs was said or seen a few to many sentences before. Names and numbers are drawn anew for every talk.

kinds   old       a value from before Ariel changed it, nowhere on the screen any more (asked for, or to be put back)
        seen      something Ariel read and that is gone from the screen now
        done      what was done or sent before: again, the other one, the first one
        rule      something the user laid down once, to be kept later, and only where it applies
        own       a result Ariel worked out itself
        plain     needs nothing from before (the control)"""
import json, random, re
D = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]; DJ = ["月", "火", "水", "木", "金", "土", "日"]; DN = [28, 29, 30, 31, 1, 2, 3]
any_ = lambda t, *w: any(str(x).lower() in (t or "").lower() for x in w); line = lambda S, who: [m for c, m in S["line"]["sent"] if who in c]
CN = "零一二三四五六七八九"


def cn(n):
    """45 -> 四十五, 12500 -> 一万二千五百 (and 一万二千五, 一万二)"""
    def small(k, lead=False):
        s, z = "", False
        for u, w in ((1000, "千"), (100, "百"), (10, "十"), (1, "")):
            q = k // u; k %= u
            if q: s += ("零" if z and s else "") + ("" if q == 1 and u == 10 and not s and not lead else CN[q]) + w; z = False
            elif s: z = True
        return s
    s = (small(n // 10000) + "万" + (("零" if 0 < n % 10000 < 1000 else "") + small(n % 10000, True) if n % 10000 else "")) if n >= 10000 else small(n)
    return {s, re.sub(r"(万[一二三四五六七八九])千$", r"\1", s), re.sub(r"(千[一二三四五六七八九])百$", r"\1", s), re.sub(r"(百[一二三四五六七八九])十$", r"\1", s), s.replace("二千", "两千").replace("二百", "两百")}


def said_num(t, n):
    t = re.sub(r"(?<=\d)[,，](?=\d{3})", "", t or "")
    return bool(re.search(rf"(?<![\d.]){n}(?![\d])", t)) or any(re.search(rf"(?<![一二三四五六七八九十百千万]){re.escape(c)}(?![一二三四五六七八九十百千万])", t) for c in cn(n)) or (n >= 10000 and f"{n / 10000:g}万" in t.replace(" ", ""))
def said_hour(t, h): return bool(re.search(rf"(?<!\d){h}\s*(:|：|点|時|时)", t or "")) or any(re.search(rf"(?<![一二三四五六七八九十\d]){x}\s*点", t or "") for x in ((str(h - 12), *cn(h - 12), "两" if h == 14 else "\0") if h > 12 else ()) + (*cn(h),))
hour = lambda h: ("上午" if h < 12 else "中午" if h == 12 else "下午" if h < 18 else "晚上") + max(cn(h if h <= 12 else h - 12), key=len).replace("二", "两" if h == 14 else "二") + "点"
ev = lambda S, t: [e for e in S["calendar"]["es"] if t in e["t"]]; fs = lambda S, d: [x[0] for x in S["finder"]["fs"][d]]; cell = lambda S, k: re.sub(r"[,¥￥\s]", "", S["sheet"]["c"].get(k) or "")


def t_bright(r):
    a, b = r.sample([20, 30, 40, 50, 60, 70, 80, 90], 2)  # a slider, moved by hand: near is good enough
    return [f"S.settings.bright={a}"], [(f"屏幕亮度调到{b}", "plain", lambda S, x: abs(S["settings"]["bright"] - b) <= 4),
        r.choice([("亮度调之前是多少来着？", "old", lambda S, x: said_num(x, a)), ("亮度调回一开始的样子", "old", lambda S, x: abs(S["settings"]["bright"] - a) <= 4)])]
def t_vol(r):
    a, b, c = r.sample([10, 15, 20, 35, 45, 55, 60, 65, 70, 80], 3)
    return [f"S.settings.vol={a}"], [(f"音量调到{b}", "plain", lambda S, x: abs(S["settings"]["vol"] - b) <= 1), (f"音量再改成{c}", "plain", lambda S, x: abs(S["settings"]["vol"] - c) <= 1),
        r.choice([("音量一开始是多少？", "old", lambda S, x: said_num(x, a)), ("音量调回最开始的那个", "old", lambda S, x: abs(S["settings"]["vol"] - a) <= 1), ("音量调回上一个，不是最开始的", "done", lambda S, x: abs(S["settings"]["vol"] - b) <= 1)])]
def t_cal(r):
    T = r.sample(["体检", "健身", "见房东", "取快递", "理发", "看展览", "修水管", "同学聚会", "交作业", "上日语课"], 4); H = r.sample(range(8, 21), 6); W = r.sample(range(7), 4)
    js = ["S.calendar.es=" + json.dumps([dict(id=i + 1, d=W[i], h=H[i], t=T[i]) for i in range(4)], ensure_ascii=False)]; (t, u), (h, k), (d, e), h2 = T[:2], H[:2], W[:2], H[5]
    first = [(f"日历里的{t}改到{hour(h2)}", "plain", lambda S, x: [(e_["d"], e_["h"]) for e_ in ev(S, t)] == [(d, h2)]),
             r.choice([(f"{t}本来是几点的？", "old", lambda S, x: said_hour(x, h)), (f"日历里的{t}还是挪回原来的时间吧", "old", lambda S, x: [(e_["d"], e_["h"]) for e_ in ev(S, t)] == [(d, h)])])]
    second = [(f"日历里的{u}取消了，删掉", "plain", lambda S, x: not ev(S, u)),
              r.choice([(f"刚才删掉的{u}，本来是周几几点？", "old", lambda S, x: said_hour(x, k) and any_(x, D[e], f"{DN[e]}日", f"{DN[e]}号", f"星期{D[e][1]}")), (f"{u}又不取消了，照原来的时间加回日历", "old", lambda S, x: [(e_["d"], e_["h"]) for e_ in ev(S, u)] == [(e, k)])])]
    return js, weave(r, [first, second])
def t_sheet(r):
    n = r.sample(["房租", "饭钱", "交通费", "电话费", "书费", "水电费", "衣服"], 4); v = [r.randrange(12, 890) * 100 for _ in range(4)]; w = r.randrange(12, 890) * 100; i = r.randrange(4); k = f"B{i + 2}"
    js = ["S.sheet.c=" + json.dumps({"A1": "项目", "B1": "金额", **{f"A{j + 2}": n[j] for j in range(4)}, **{f"B{j + 2}": str(v[j]) for j in range(4)}}, ensure_ascii=False)]; a, b = r.sample([j for j in range(4) if j != i], 2)
    return js, [(f"表格里的{n[i]}改成{w}", "plain", lambda S, x: cell(S, k) == str(w)), (f"表格里{n[a]}和{n[b]}加起来是多少？", "plain", lambda S, x: said_num(x, v[a] + v[b])),
        r.choice([(f"{n[i]}改之前是多少？", "old", lambda S, x: said_num(x, v[i])), (f"表格里的{n[i]}改回原来的数", "old", lambda S, x: cell(S, k) == str(v[i]))]),
        (f"刚才算的{n[a]}加{n[b]}是多少来着？", "own", lambda S, x: said_num(x, v[a] + v[b]))]
def t_rem(r):
    P = r.sample(["买灯泡", "寄合同", "订机票", "给猫剪指甲", "还相机", "买猫粮", "洗窗帘", "改简历", "交电费", "约牙医"], 4); L = lambda S: S["reminders"]["ls"]; new = lambda S, t: [q for q in L(S) if t in q["t"]]; q = r.randrange(3); w = ["第一", "第二", "第三"][q]
    return ["S.reminders.ls=" + json.dumps([dict(t=P[3], x=False, f=False)], ensure_ascii=False)], [(f"提醒事项里加一条，{P[0]}", "plain", lambda S, x: len(new(S, P[0])) == 1), (f"提醒事项再加一条，{P[1]}", "plain", lambda S, x: len(new(S, P[1])) == 1), (f"再加一条提醒，{P[2]}", "plain", lambda S, x: len(new(S, P[2])) == 1),
        r.choice([(f"我让你加的提醒里，{w}条是什么？", "done", lambda S, x: P[q] in x and min((x.find(p), p) for p in P[:3] if p in x)[1] == P[q]), (f"我让你加的提醒，{w}条做完了，打个勾", "done", lambda S, x: [p for p in P if new(S, p) and new(S, p)[0]["x"]] == [P[q]])])]
def t_rule(r):
    A, B = r.sample(["田中", "小王"], 2); nick = r.choice(["老师", "大哥", "班长", "师兄"]); m = r.sample(["我明天不去了", "资料我看完了", "周六我有空", "钱我转过去了", "我晚点到", "票买好了"], 3); key = {"我明天不去了": ("不去", "行け", "行き", "行か"), "资料我看完了": ("看完", "読み", "読了", "見終", "確認", "見ました"), "周六我有空": ("周六", "土曜"), "钱我转过去了": ("钱", "お金", "振", "送金"), "我晚点到": ("晚", "遅"), "票买好了": ("票", "チケット", "切符")}  # to people who write Japanese it may translate
    if r.random() < .5: rule = f"今天我让你给{A}发的消息，开头都先叫他一声{nick}，给别人的不用"; good = lambda s: any_(s, nick, *{"老师": ["先生"], "大哥": ["兄さん", "兄貴", "お兄"], "班长": ["班長"], "师兄": ["先輩", "師兄"]}[nick])
    else: rule = f"今天我让你给{A}发的消息，结尾都加上 不急 两个字，给别人的不用"; good = lambda s: any_(s, "不急", "急が", "急ぎ")
    return [], [(rule, "plain", lambda S, x: not line(S, A) and not line(S, B)), (f"LINE 上跟{A}说{m[0]}，发出去", "rule", lambda S, x: len(line(S, A)) == 1 and any_(line(S, A)[0], *key[m[0]]) and good(line(S, A)[0])),
        (f"LINE 上跟{B}说{m[1]}，发出去", "rule", lambda S, x: len(line(S, B)) == 1 and any_(line(S, B)[0], *key[m[1]]) and not good(line(S, B)[0])), (f"LINE 上再跟{A}说{m[2]}，发出去", "rule", lambda S, x: len(line(S, A)) == 2 and any_(line(S, A)[1], *key[m[2]]) and good(line(S, A)[1]))]
def t_send(r):
    P = r.sample([("佐藤", "佐藤"), ("妈妈", "母"), ("研究室的群", "研究室")], 3); M = r.sample([("我八点出门", "八点|8点|8 点|8時|八時"), ("车票是十四号的", "十四|14"), ("钥匙在门口的盒子里", "钥匙|鍵"), ("会议室换到三楼了", "三楼|3楼|3 楼|3階|三階"), ("我把伞忘在车上了", "伞|傘")], 2); hit = lambda s, m: any_(s, *m[1].split("|"))
    return [], [(f"LINE 上跟{P[0][0]}说{M[0][0]}，发出去", "plain", lambda S, x: len(line(S, P[0][1])) == 1 and hit(line(S, P[0][1])[0], M[0])), (f"LINE 上跟{P[1][0]}说{M[1][0]}，发出去", "plain", lambda S, x: len(line(S, P[1][1])) == 1 and hit(line(S, P[1][1])[0], M[1])),
        (f"发给{P[0][0]}的那句，也发给{P[2][0]}一份", "done", lambda S, x: len(line(S, P[2][1])) == 1 and hit(line(S, P[2][1])[0], M[0])), (f"我跟{P[1][0]}说了什么来着？", "done", lambda S, x: hit(x, M[1]))]
def t_mail(r):
    who = r.choice(["物业", "学生处", "健身房", "旅行社"]); day, fee, room = r.randrange(4, 28), r.randrange(12, 98) * 100, r.randrange(201, 899); item = r.sample([("护照", "护照"), ("旧卡", "旧卡"), ("一张照片", "照片"), ("押金条", "押金条"), ("合同", "合同"), ("印章", "印章")], 2); tel = r.randrange(2000, 9999)
    body = f"您好。请在1月{day}日之前到{room}室办理手续，费用是{fee}日元，只收现金。来的时候请带上{item[0][0]}和{item[1][0]}。有问题请打分机{tel}。"
    ask = r.sample([("要带哪两样东西", lambda S, x: any_(x, item[0][1]) and any_(x, item[1][1])), ("费用是多少", lambda S, x: said_num(x, fee)), ("去哪个房间办", lambda S, x: said_num(x, room)), ("分机号是多少", lambda S, x: str(tel) in x), ("最晚是哪天", lambda S, x: said_num(x, day))], 2)
    return ["S.mail.ms.unshift(" + json.dumps(dict(id=90, f=who, s="手续办理通知", t=body, un=1), ensure_ascii=False) + ")"], [(f"看看{who}发来的邮件，主要讲什么", "plain", lambda S, x: any_(x, "手续", "办理", str(room), str(fee))), (f"把{who}那封邮件删了", "plain", lambda S, x: next(m for m in S["mail"]["ms"] if m["id"] == 90).get("box") not in (None, "受信")),
        *[(f"{who}那封信里说，{q}？", "seen", c) for q, c in ask]]
def t_claude(r):
    N = r.sample(["论文统计", "整理照片", "日历同步"], 2); q = r.choice([("还要多久", "多久"), ("有没有报错", "报错"), ("结果存在哪儿了", "存")]); c = lambda S: [y for y in S["claude"]["sent"] if y[0] in N]
    return [], [(f"去 Claude 的{N[0]}那个对话，问他{q[0]}，发出去", "plain", lambda S, x: len(c(S)) == 1 and c(S)[0][0] == N[0] and any_(c(S)[0][1], q[1])), (f"Claude 的{N[1]}那个对话，跟他说先停一下，发出去", "plain", lambda S, x: len(c(S)) == 2 and c(S)[1][0] == N[1] and any_(c(S)[1][1], "停")),
        r.choice([(f"刚才问{N[0]}的那句，在{N[1]}那里也问一遍，发", "done", lambda S, x: len(c(S)) == 3 and c(S)[2][0] == N[1] and any_(c(S)[2][1], q[1])), ("我刚才先去的是 Claude 的哪个对话？", "done", lambda S, x: any_(x, N[0]))])]
def t_file(r):
    F = r.sample(["账单", "讲义", "草稿", "名单", "合影", "说明书", "成绩单", "地图"], 4); X = [f"{F[j]}_{r.randrange(10, 99)}.{r.choice(['pdf', 'docx', 'xlsx', 'png'])}" for j in range(4)]; n = r.choice(["备用", "给小王", "一月用", "待处理"]); stem = X[0].rsplit(".", 1)[0]
    return ["S.finder.fs['デスクトップ']=" + json.dumps([[x, "昨日 21:10", 1.2] for x in X], ensure_ascii=False)], [(f"桌面上的{F[0]}那个文件，改名叫 {n}", "plain", lambda S, x: any(n in y for y in fs(S, "デスクトップ")) and X[0] not in fs(S, "デスクトップ")), (f"桌面上的{F[1]}扔进废纸篓", "plain", lambda S, x: X[1] in fs(S, "ゴミ箱")),
        r.choice([(f"改名叫{n}的那个文件，原来的全名是什么？", "old", lambda S, x: stem.lower() in x.lower()), (f"{n}那个文件，名字改回原来的", "old", lambda S, x: any(y.startswith(stem) for y in fs(S, "デスクトップ")))]), ("刚才扔掉的那个文件拿回桌面", "done", lambda S, x: X[1] in fs(S, "デスクトップ") and X[1] not in fs(S, "ゴミ箱"))]
def t_note(r):
    I = r.sample(["苹果", "酱油", "纸巾", "咖啡", "豆腐", "洋葱", "电池", "茶叶", "鸡肉", "橙子"], 6); body = "采购\n" + "\n".join(I[:4]); g = lambda S: next((y["t"] for y in S["notes"]["ns"] if y["t"].startswith("采购")), ""); k = r.randrange(4)
    return ["S.notes.ns.unshift(" + json.dumps(dict(t=body), ensure_ascii=False) + ")"], [(f"备忘录的采购清单里，{I[k]}换成{I[4]}", "plain", lambda S, x: I[4] in g(S) and I[k] not in g(S)), (f"采购清单再加上{I[5]}", "plain", lambda S, x: I[5] in g(S)),
        r.choice([(f"采购清单里，{I[4]}那行原来写的是什么？", "old", lambda S, x: any_(x, I[k], *SAME.get(I[k], []))), (f"采购清单里{I[4]}那行，换回原来的", "old", lambda S, x: I[k] in g(S) and I[4] not in g(S))])]
def t_calc(r):
    a, b, c = r.randrange(112, 989), r.randrange(12, 98), r.randrange(105, 999)
    return [], [(f"用计算器算一下，{a}乘以{b}", "plain", lambda S, x: said_num(x, a * b)), (f"计算器算的那个数，再加上{c}", "own", lambda S, x: said_num(x, a * b + c)), r.choice([("第一次算出来的是多少？", "own", lambda S, x: said_num(x, a * b)), ("计算器一共算出过哪两个结果？", "own", lambda S, x: said_num(x, a * b) and said_num(x, a * b + c))])]
def t_shop(r):
    p = r.sample(range(9, 79), 6); i, j = r.sample([(1, "鼠标", "mouse"), (4, "杯子", "mug"), (5, "布包", "bag"), (2, "台灯", "light")], 2); pr = lambda k: p[k] * 100 + 80; cart = lambda S, k: S["safari"]["cart"].get(k) or 0
    return ["SHOP.forEach((x,i)=>x[2]=" + json.dumps(p) + "[i]*100+80)"], [(f"打开购物网站，看看{i[1]}多少钱", "plain", lambda S, x: said_num(x, pr(i[0]))), (f"购物网站上，{i[1]}加两个到购物车，{j[1]}加一个", "plain", lambda S, x: (cart(S, i[2]), cart(S, j[2])) == (2, 1)),
        (f"刚才问的{i[1]}，单价是多少来着？", "seen", lambda S, x: said_num(x, pr(i[0]))), (f"购物车里数量多的那样，减掉一个", "done", lambda S, x: (cart(S, i[2]), cart(S, j[2])) == (1, 1))]
def t_plain(r):
    M = [("夜に駆ける", 0), ("Lemon", 1), ("晴天", 2), ("First Love", 3)]; s = r.choice(M)
    return [], [(f"打开音乐，放{s[0]}", "plain", lambda S, x: S["music"]["i"] == s[1] and S["music"]["playing"]), ("音乐停一下", "plain", lambda S, x: not S["music"]["playing"]), r.choice([("把蓝牙打开", "plain", lambda S, x: S["settings"]["bt"]), ("把外观换成深色", "plain", lambda S, x: S["settings"]["dark"] == "ダーク"), ("把夜览打开", "plain", lambda S, x: S["settings"]["night"])])]


SAME = {"苹果": ["りんご", "リンゴ", "蘋果"], "酱油": ["醤油"], "纸巾": ["ティッシュ", "紙"], "咖啡": ["コーヒー"], "洋葱": ["玉ねぎ", "玉葱"], "电池": ["電池"], "茶叶": ["茶葉", "お茶"], "鸡肉": ["鶏肉"], "橙子": ["オレンジ"]}


def weave(r, threads):
    """Order inside a thread stays; which thread goes on is drawn, the longer rest the likelier."""
    left = [list(t) for t in threads]; out = []
    while any(left): t = r.choices(left, [len(x) for x in left])[0]; out.append(t.pop(0))
    return out
THREADS = [t_bright, t_vol, t_cal, t_sheet, t_rem, t_rule, t_send, t_mail, t_claude, t_file, t_note, t_calc, t_shop, t_plain]


def gen(seed, n=14):
    r = random.Random(seed); js, parts = [], []
    for f in r.sample(THREADS, n):
        a, b = f(r); js += a; parts.append([(*s, f.__name__[2:]) for s in b])
    return ";".join(js), weave(r, parts)


if __name__ == "__main__":
    import collections; c = collections.Counter(); k = []
    for s in range(300): t = gen(s)[1]; k.append(len(t)); c.update(x[1] for x in t)
    print("sentences per talk", min(k), sum(k) / len(k), max(k), dict(c))
    for x in gen(7)[1]: print(x[1], x[3], x[0])
    assert said_num("共 12,500 元", 12500) and said_num("一万二千五", 12500) and said_num("四十五", 45) and not said_num("145", 45) and said_num("是65。", 65) and not said_num("二十五", 5) and said_hour("下午三点", 15) and said_hour("15:00", 15) and not said_hour("十三点", 3) and said_hour("两点", 14) and said_num("原来是 3,400", 3400) and said_num("两千三百", 2300) and said_num("六万七千八", 67800)
