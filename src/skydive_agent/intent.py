"""What the program itself has to understand of a spoken sentence: an order, an answer to a question, "暂停", words for somebody else.

Everything else is up to the model. When unsure: not an order, not an answer. Words to be passed on ("等我说完再发") can never
count as an order.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------- words for somebody else

_KNOWN = r"(?:他们?|她们?|它|对方|人家|大家|claude(?: code)?|codex|chatgpt|[小老阿][\u4e00-\u9fff]|[\u4e00-\u9fff]老师|妈妈|爸爸)"
_CUE = re.compile(  # 跟我说 / 对我讲 is a question to Ariel, 我跟你讲 is not a message either
    rf"(?:(?:跟|和|对|给)\s*(?![你我])(?:{_KNOWN}|[^,，。\s]{{1,8}}?)\s*(?:讲说|说讲|说|讲|回复|回)(?:一下|一声)?|告诉\s*{_KNOWN}|(?:问一?下?|问问|去问)\s*{_KNOWN}(?:说)?|回复?\s*{_KNOWN}?\s*说"
    rf"|给\s*{_KNOWN}\s*(?:转述|转达|带话|带句话)(?:一下)?|回复(?!框|栏|按钮|的|了|一下|到|这|那)\s*{_KNOWN}?"
    r"|(?:^(?:嗯|呃|啊|哦|那|你|就|去|帮我|[,，\s])*)(?:让|叫|请)\s*(?:他们?|她们?|对方|claude(?: code)?|codex|chatgpt)(?!们)"
    r"|(?:(?:键入|写入|填入|输入)(?!框|法|栏|的|了|到)|写上|打上|写一句|打一句|填上))[\s,，:：]*", re.I)
_SEP = r"[,，。；;！!？?\s]"
_AFTER = r"(?:然后|接着|再|就|并|顺便|最后|\s)*(?:切回|切到|切换|回到|返回|打开|关掉|关闭|关上|最小化|隐藏|告诉我)[^,，。；;！!？?]{0,20}"
# A closing order is its own clause. "我马上出发", "等我说完再发" and "不能再发了" are words, not orders.
_TAIL = re.compile(
    rf"{_SEP}+(?P<order>(?:然后|接着|最后|并且|就|再|你|帮我|给他|\s)*(?:直接)?(?:发送|发出去|发给[他她它]|发吧|发了吧|发掉|按?回车|先?(?:别|不要|不用)(?:发送|发出去|发))(?:吧|啊|哦|就行)?"
    rf"|(?:然后|接着|再|就)+发(?:了|吧)?|发完了?(?:之后|以后)?(?={_SEP}*{_AFTER}[\s。.!！]*$))"
    rf"(?:{_SEP}*(?P<after>{_AFTER}))?[\s。.!！]*$")
_GLUED = re.compile(rf"(?P<order>(?:然后|接着|并且)(?:再|就|直接)*(?:发送|发出去)(?:吧|啊|哦|就行)?)(?:{_SEP}*(?P<after>{_AFTER}))?[\s。.!！]*$")  # no pause heard before 然后
_WAIT = re.compile(r"^(?:我?先|等(?!于)|如果|要是|假如|万一)|(?:之后|以后|的话|完了?|时候|先)$")
_COMPOSE = re.compile(r"描述|总结|概括|介绍|解释|说明|整理|汇报|讲讲|写[一封份个段]")  # Ariel is to find the words itself
_ASIDE = re.compile(rf"[,，。？?！!；;\s]+(?:你|就|去|帮我)*(?:问一?下?|问问|告诉|跟)\s*{_KNOWN}(?:说)?(?:一下)?[\s。.!！吧]*$", re.I)


@dataclass(frozen=True)
class Relay:
    before: str       # "OK，跟他说"
    words: str        # what is for the other person
    order: str        # "然后发送" / "先别发" / ""
    after: str        # "切回备忘录": what is left to do once it is sent


def relay(goal: str) -> Relay | None:
    """A sentence with words in it that are meant for somebody else. None: it is all meant for Ariel."""
    goal = goal.strip()
    cue = _CUE.search(goal)
    if not cue:
        return None
    body, order, after = goal[cue.end():], "", ""
    if tail := _TAIL.search(body) or _GLUED.search(body):
        words = body[:tail.start()]
        waits = bool(_WAIT.search(re.split(_SEP, words)[-1].strip()))
        if not (waits and re.match(r"(?:再|就)", tail["order"].strip())):  # "等我说完，再发送" belongs to the message
            body, order, after = words, tail["order"].strip(), (tail["after"] or "").strip()
    body = _ASIDE.sub("", body)
    body = re.sub(r"(?:(?<=[,，。？！?!\s])|^)(?:呃+|嗯+|啊+|哎+|诶|那个|就是|然后)[,，\s]+", "", body).strip(" ,，")
    if not re.search(r"\w", body) or re.fullmatch(r"(?:一下|一声|吧|啊|呀|的|了|来|去|过来|回来|[\W_])+", body) or _COMPOSE.search(goal[:cue.start()]):
        return None
    if cue[0].startswith("回复") and re.search(r"(?:邮件|消息|信|评论|私信|微信|帖子)$", body):  # "回复老师的邮件" is a task
        return None
    return Relay(goal[:cue.end()].rstrip(" ,，:："), body, order, after)


def request_part(goal: str) -> str:
    """What the user wants done, without the words meant for someone else."""
    found = relay(goal)
    return "，".join(x for x in (found.before, found.order, found.after) if x) if found else goal


# ---------------------------------------------------------------- orders


_NOT_AN_ORDER = re.compile(
    r"为什么|为啥|怎么|什么|哪|吗|嘛|呢|[?？]|能不能|是不是|不|别|没|勿|等|谁|几|多少|晚点|晚些|待会|回头|稍后|以后|到时|明天|后天|下次|\b(?:don'?t|not|never|why|how|what|later|wait)\b", re.I)
_REVOKED = re.compile(
    r"先别|不要|不用|不必|别发|别删|别点|别按|别再|不要再|算了|等一下|不对|改口|取消|说错|不是|别动|别确认|别提交|别确定|别同意|别执行|不发|不删|不提交|不要了|\b(?:not|never|cancel|wait|don.t)\b", re.I)
# One condition anywhere in the request, and nothing in it is an order yet: "等我说完，再发", "发送，等会儿".
_CONDITION = re.compile(r"等(?!于)|如果|要是|假如|万一|的话|之前|以前|先问|之后再|以后再|完了?再|后再|确认后|[^然最]后[,，]|晚点|晚些|待会|回头|稍后|到时|\b(?:if|when|after|until|unless|wait|later)\b", re.I)
# A clause that only looks, opens, switches, plays or scrolls has to be built like one: the verb first, or "把 ... 关掉".
_LEAD = r"(?:嗯|呃|啊|哦|好的?|行|那|就|你|请|麻烦|帮我|给我|直接|现在|赶紧|快|可以|去|来|把(?:它|他|(?:这|那)[条个封句段]?(?:消息|信息|邮件|话|内容)?|消息|内容)|please|\s)*(?:点击|单击|按下|点|按|选择|选|click|press|hit)?(?:一下|the)?(?:那个|这个|右下角的?|下面的?|旁边的?|[“「\"\s])*"
_END = r"[”」\"]?(?:出去|掉|了|它|他|按钮|键|button|给[他她它]们?|\s)*(?:一下|吧|啊|呀|哦|就行|\s)*"
_ORDERS = {k: re.compile(_LEAD + v + _END, re.I) for k, v in {
    "send": r"(?:发送|发出去|发出|发掉|发布|发表|送信|投稿|提交|回车键?|send|post|publish|submit|enter|return|发(?=吧|了|给|掉|$))",
    "confirm": r"(?:确认|确定|同意|允许|接受|confirm|allow|agree|accept|ok)",
    "overwrite": r"(?:全选|select all|重新?写|重新?打|重新?输入?|改写|修改|删掉重|清空|剪切|cut)(?:.{1,18}?)?",
}.items()}


def ordered(said: str) -> set[str]:
    """What the sentence itself is an order for: only one that is nothing but the order ("按一下发送")."""
    if relay(said) or _REVOKED.search(said) or _CONDITION.search(said):
        return set()
    clauses = [c for part in re.split(r"[,，。.!！;；、\n]", said) if (c := part.strip()) and not re.fullmatch(r"(?:嗯|呃|啊|哦|那|那个|就|你)+", c)]  # "你好，发给他" and "好的，发给他" name words to send
    if len(clauses) != 1 or _NOT_AN_ORDER.search(clauses[0]):
        return set()
    return {k for k, rx in _ORDERS.items() if rx.fullmatch(clauses[0])}


# ---------------------------------------------------------------- answers to a question Ariel just asked


_SMALL = r"(?:的|吧|啊|呀|呗|嘞|哦|就行|就是了)*"
_YES = re.compile(rf"(?:可以|好|行|没问题|确认|确定|同意|继续|对|是|没错|当然|嗯嗯|ok|okay|yes|yep|来吧|弄吧|搞吧|做吧|点吧|按|按吧|点)(?:{_SMALL}[,，\s]*(?:可以|好|行|对|是|继续|按|点)?{_SMALL})", re.I)
_YES_FOR = {
    "send": re.compile(rf"(?:直接|赶紧|快|按一?下|按|点一?下|点击|点|你|就|帮我)*(?:发|发送|发出去|发了|发给[他她它])(?:一下)?{_SMALL}"),
    "delete": re.compile(rf"(?:直接)?(?:删|删除|删掉|删了|清空)(?:一下)?{_SMALL}"),
    "overwrite": re.compile(rf"(?:直接)?(?:改|改掉|替换|换掉|重写|重打|覆盖|全选)(?:一下)?{_SMALL}"),
    "leave": re.compile(rf"(?:直接)?(?:退出|退|关掉|关|关机|重启|重新启动|注销|登出|卸载|卸)(?:一下)?{_SMALL}"),
}
_YES_FOR["money"] = re.compile(rf"(?:就|那就|直接|赶紧|快|帮我|你|给我)*(?:购?买|下单|订|付|付款|付钱|支付)(?:掉|了|它|这个|这单|单|一下|下去)*{_SMALL}")
_YES_FOR["wipe"] = re.compile(rf"(?:就|那就|直接|赶紧|快|帮我|你|给我|都)*(?:删|删除|清|清空|清掉|倒|抹|抹掉|执行|跑)(?:掉|了|它|这个|一下)*{_SMALL}")
_IT_IS_DONE = re.compile(rf"^(?:就|那就|直接|赶紧|快|帮我|你|给我)+|(?:掉?了|它|这个|一下)*{_SMALL}$")  # what stands around the word itself
_AGREED = r"(?:可以|好的?|行|嗯+|对|是的?|没问题|同意|确[定认]|当然|ok(?:ay)?|yes|はい|うん|いいよ?|大丈夫(?:です)?|お願い(?:します)?)"
_NO = re.compile(r"(?:不用|不要|不行|不可以|不发|不删|不按|不|别|算了|取消|别动|别按|别发|别删|先别|先不|停|等|等等|等一下|等会儿?|先等等|no|nope|cancel|stop)(?:了|吧|啊|呀|按|动|发|删|点|送|\s)*", re.I)


def _names(kind: str, text: str) -> bool:
    """Of one of the user's commands (kind "command:<what it does>") the word has to be what is done there: how its name begins, or ends
    after 把. 关吧 is a yes to 关掉虚拟机 and to 把 Windows 电脑关机, 备份吧 is none to 删除旧备份."""
    kind, _, does = kind.partition(":")
    if kind == "command":
        word, does = ("".join(s.split()).lower() for s in (_IT_IS_DONE.sub("", text), does))
        return word in ("执行", "运行", "跑") or bool(word) and (does.endswith(word) or does[-2:].startswith(word) if does.startswith("把") else does.startswith(word))
    return kind in _YES_FOR and _YES_FOR[kind].fullmatch(text) is not None


def answer(kind: str, text: str) -> bool | None:
    """Yes or no to a question of this kind; None when it is something else, such as a new request.

    Naming an action only agrees to that action: "删吧" is no yes to "要发送吗", and "发给小王" is a new request.
    """
    if _YES.fullmatch(re.sub(r"[\s。.!！~～,，…、]+$", "", text.strip())):  # "嗯嗯", "来吧": below, how they begin is taken for a hum
        return True
    t = re.sub(r"^(?:嗯+(?!嗯)|呃+|啊+|哦+|那个|那|就|你|来|[,，、。！!\s])+|[\s。.!！~～,，…、]+$", "", text.strip())
    if not t:
        return None
    if _NO.fullmatch(t.rstrip("？? ")):
        return False
    first, _, more = t.replace("，", ",").partition(",")  # "可以，发吧"
    if (_YES.fullmatch(t) or _names(kind, t)
            or (more and _YES.fullmatch(first) and _names(kind, more.strip()))):
        return True
    words = re.sub(r"[\s，,。.！!、~～…]+", "", text)  # "好的，那就重启吧", "はい、お願いします"
    if (m := re.match(rf"(?:{_AGREED}{_SMALL})+", words, re.I)) and (not (rest := words[m.end():]) or _names(kind, re.sub(r"^(?:那就|那|就)", "", rest))):
        return True
    return None


# ---------------------------------------------------------------- going on, and what asks for care


_KEEPS_GOING = re.compile(
    r"(?<!好)玩(?!具|家|笑)|游戏|通关|打完|一直|不停|直到|循环|反复|连续|挂机|自动结束|反应(?:速度|测试)|每(?:次|当|隔)|多(?:做|试|来|玩|测|点)几?"
    r"|(?:做|测|试|点|来|跑|弄)[^,，。]{0,6}(?:几|\d+|[两三四五六七八九十])\s*(?:次|轮|遍|局|把|关)")


def keeps_going(goal: str) -> bool:
    """A game, a test with rounds, something done over and over: it ends when the screen says so, not after a few steps."""
    return bool(_KEEPS_GOING.search(request_part(goal)))


_RESUME = re.compile(r"(?:怎么|为什么|为啥|干嘛)(?:又|就|都)?(?:不(?:点|动|玩|做|弄|继续|接着)|停)|(?<!不)(?<!别)(?:继续|接着)(?:吧|啊|呀|点|玩|做|弄|来|[。！!]|$)|别停")


def resumes(said: str) -> bool:
    """"你怎么不点了？", "继续": go on with what was being done."""
    return len(said) <= 20 and relay(said) is None and bool(_RESUME.search(said)) and not re.search(r"(?:不要|不用|不必|别|不想)再?(?:继续|接着)", said)


_BEGINS = r"(?:[嗯呃啊哦欸诶好对那就先再来你请快\s]|麻烦|帮我|帮忙|给我|能不能|可不可以|可以|现在|然后|接着|之后|最后)*"
_LOOKS = (r"(?:连续?点|(?:连续?)?按.{0,14}(?:按钮|开关|图标)|[下上]一(?:首|页|个|张|条|集|曲)|打开|点开|点击|点|单击|双击|选中|选一?下|切换?到?|切|换到|跳到|转到|去|进入|进|返回|回到|后退|前进|看看|看一?下|看|查看|播放|放一?下?|听|暂停|继续|停止?|翻|滚动?|往[上下左右前后](?:翻|滚|拉|划|走)?|"
          r"拉到|划到|关掉|关闭|关上|关了|关|开启|开|展开|收起|放大|缩小|全屏|最[小大]化|刷新|静音|玩|试一?下|做一?下?.{0,12}(?:测试|游戏)$)")
_DOES = r"(?:打开|点开|关掉|关闭|关上|关了|关一下|开启|开一下|展开|收起|放大|缩小|全屏|变成全屏|最[小大]化|暂停|停掉|播放|放出来|调[大小高低])(?:一点|一些|一下|点|吧|了|看看|瞧瞧)*"
_PLAIN = re.compile(rf"{_BEGINS}(?:{_LOOKS}.*|在.{{1,16}}(?:里面?|中|上面?)|(?:把|将).+?{_DOES})\s*|(?:please |then |now |and )*(?:open|click|tap|select|switch|go|back|show|look|play|pause|stop|scroll|close|expand|zoom)\b.*", re.I)
_FILLER = re.compile(rf"{_BEGINS}(?:吧|呢|了|的)?")
_TOUCHES = re.compile(r"输入|打字|键入|填|写|回|(?<![触开])发(?![现生展])|送|删|除|清|提交|投稿|贴|抄|复制|拷贝|剪切|转|付|买|购|订(?:购|票|阅|单)|下单|预[订约]|加(?![载号速])|添|改|换成|替换|修|编辑|去掉|去了|弄掉|移(?!动到)|拖|挪|归档|分享|共享|邀请|命名|标(?:记|为|成|上)"
                      r"|保存|存(?:到|成|为|一下|盘)|新建|创建|建(?:一|个|立)|上传|下载|安装|装上|卸载|登录|登出|注销|退出|关机|重启|确认|确定|同意|接受|拒绝|允许|授权|关注|拉黑|举报|点赞|搜|说|告诉|问|叫|聊|给(?!我)|跟|定(?:到|在|个|成|为|时|闹)|约|外卖|报名|(?<!标)签|画|设(?:为|成|置成)|公开|隐藏|踢|批准|通过|审批|核准|禁(?:言|用|止)|启用|绑|解除|补|减(?!小)|涨|降|兑|领|抢|投(?!影)|评分|打分|回滚|还原|恢复|重置|按(?!钮|键(?!盘)|照|(?:(?!然后|接着)[^，,。；;点按再并和后]){0,14}(?:按钮|开关|图标))|敲|回车|快捷键|[⌘⌃⌥]|录|拍|截|放(?:到|进|入)|扔|丢"
                      r"|(?<![A-Za-z])(?:cmd|ctrl|command)|(?<![A-Za-z])(?:press|type|write|fill|reply|answer|send|post|publish|submit|delete|remove|clear|erase|paste|copy|cut|pay|buy|order|add|edit|change|rename|move|drag|share|invite|save|create|upload|download|install|log|sign|confirm|accept|allow|search|say|tell|ask|trash|archive)(?![A-Za-z])", re.I)


def delicate(goal: str) -> bool:
    """False only when the words clearly ask for nothing but opening, clicking, looking, switching, playing or scrolling.

    Only such tasks take the faster way. Lists of dangerous words are never complete ("加一句", "回小王一句"), so what is not
    understood counts as delicate: that is only slower, while the other mistake could put a text into the wrong chat.
    """
    said = request_part(goal)
    if ordered(goal) or relay(goal) or _TOUCHES.search(re.sub(r"返回|回到|回去|回来|转到", "去", said)):
        return True
    if keeps_going(goal):  # "你继续玩，要玩几次它才结束": a game, however it is put
        return False
    parts = [p for p in re.split(r"[，,。.!！?？;；\n]|然后|接着|之后|再", said) if p.strip()]
    return not any(_PLAIN.fullmatch(p.strip()) for p in parts) or not all(_PLAIN.fullmatch(p.strip()) or _FILLER.fullmatch(p.strip()) for p in parts)


# ---------------------------------------------------------------- the video or the music


_VIDEO = r"(?:这个|那个|当前的?|现在的?|刚才的?)?(?:视频|影片|短片|片子|音乐|歌曲?|电影|番剧?|直播|画面|播放|它)(?:画面)?"
_SOFT = r"(?:先|就|再|快|给我|帮我|你|请|麻烦|把|将|吧|啊|呀|呗|哦|一下|了|嘛|\s)*"
_PAUSE = rf"(?:{_VIDEO})?{_SOFT}暂停{_SOFT}(?:{_VIDEO})?|{_VIDEO}{_SOFT}停(?:一下|掉|住|下来?)?|停(?:一下|止|掉)(?:播放|{_VIDEO})|(?:别|不要|不用)再?(?:播放?|放)(?:{_VIDEO})?了?|pause(?: (?:it|the (?:video|music)))?"
_PLAY = (rf"(?:继续|接着|恢复|开始|重新)(?:播放?|放)(?:{_VIDEO})?|(?:继续|接着)看{_VIDEO}|(?:点击?|按)(?:一下)?(?:继续)?播放(?:键|按钮|按键)?|播放(?:一下)?(?:{_VIDEO})?|"
         rf"(?:{_VIDEO}){_SOFT}(?:继续)?(?:播放|放出来|放)|取消暂停|(?:play|resume)(?: (?:it|the (?:video|music)))?")
_ONLY_PLAYS = re.compile(rf"{_SOFT}(?:(?P<pause>{_PAUSE})|(?P<play>{_PLAY})){_SOFT}", re.I)
_CLAUSE = re.compile(r"[，,。.!！?？;；\n]|然后|接着(?!播|放|看)|之后|最后|(?<!不)再(?=点|按|播|放|暂)")
_IS_PAUSED = re.compile(r"没有?(?:在)?(?:播|放|动)|不在(?:播|放)|(?:是|又|还|给我|被).{0,5}暂停|暂停(?:了|着|状态)|停(?:住|着|了)")
_IS_PLAYING = re.compile(r"(?:还|又|是|正)在?(?:播|放)|没有?(?:停|暂停)|停不下来")


def _plays_only(clause: str) -> bool | None:
    m = _ONLY_PLAYS.fullmatch(re.sub(r"^(?:[嗯呃啊哦诶哎欸好那对\s]|那个|行|好的)+", "", clause.strip()))
    return None if m is None else m["pause"] is None


def only_plays(goal: str) -> bool | None:
    """Nothing is asked but that the video or song that is on plays (True) or stops (False). "停" alone means Ariel."""
    said = request_part(goal)
    parts = [p for p in _CLAUSE.split(said) if p and re.sub(r"[嗯呃啊哦诶哎欸那个\s]", "", p)]
    wishes = [_plays_only(p) for p in parts]
    return wishes[-1] if wishes and None not in wishes else None


def wants_playing(goal: str) -> tuple[bool | None, bool]:
    """(what the request wants of the video at its end, whether that is the last thing it asks for)."""
    if relay(goal) is not None:  # "跟他说暂停一下" is a text
        return None, False
    parts = [p for p in _CLAUSE.split(request_part(goal)) if p and re.sub(r"[嗯呃啊哦诶哎欸那个\s]", "", p)]
    wishes = [_plays_only(p) for p in parts]
    found = [w for w in wishes if w is not None]
    return (found[-1], wishes[-1] is not None) if found else (None, False)


def says_it_plays(goal: str) -> bool | None:
    """A remark on how the video is now: "现在是暂停状态啊" (False), "怎么还在放" (True)."""
    said = request_part(goal)
    if len(said) > 40 or wants_playing(goal)[0] is not None:
        return None
    paused, playing = _IS_PAUSED.search(said), _IS_PLAYING.search(said)
    return None if bool(paused) == bool(playing) else bool(playing)
