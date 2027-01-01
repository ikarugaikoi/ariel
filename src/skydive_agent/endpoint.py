"""A pause is evidence, not permission. All budgets are total quiet time in ms."""
from __future__ import annotations

import re
import unicodedata

EDIT_MS = 680
CONSEQUENCE_MS = 1100
NEGATIVE_PREFIX = re.compile(r"先?(?:别|不[要用]?)")
FORBIDS = re.compile(r"先(?:别|不[要用]?)|别|不要")  # goes with what follows; 不 and 不用 alone are an answer

_FILL = r"(?:呃+|额+|嗯+|唔+|啊+|那个|就是|怎么说|然后呢|等一下|等会儿?|先等等|uh+|um+|well)"
_PREFIX = r"(?:(?:麻烦你?|请你?|你能不能|你帮我|帮我|给我|能否|能不能|现在|再|先|你|可以|来|直接|please)\s*)*"
_BARE = re.compile(
    r"(?:(?<![一两几零三四五六七八九十\d])点击?|按|敲|选[中择]?|双击|右击|右键|切换?到?|切成|打开|展开|进入|回到|启动|移动?到?|找(?:到)?|放到|拖到|"
    r"关掉|关闭|滚动?到|添加|新建|改(?:为|成)?|换成|写(?:上|入|下|成|一句|一段)?|输(?:入)?|打上|填(?:上|写|入)?|键入|"
    r"搜(?:索)?|查(?:找|询)?|说|(?<![返撤收找取])回复?|发给|发送给|粘贴到|复制到|选中|看|读|删(?:除)?|确认一下这个|"
    r"然后|还有|接着|接下来|再|并且?|之后|或者|还是|但是|如果|因为|所以|比如|就是说|的话|顺便|也|先|"
    r"帮(?:我)?|(?<!申)请你?|想(?:要)?|需要|可以帮我|我想|我的|给|对着|把|将|让|从|往|在|到|和|跟|(?<![应启停使通])用|去|"
    r"这一?个|那一?个|这[里边]|那[里边]|这个地方|这个东西|那种|(?<![上下])一个|那个什么|第[一二三四五六七八九十\d]*|的|就|往上|往下|点开一下|应该|可能|比如说|准备|我要|上面那个|最[上下左右]面|里面|算了先|以及|接下来再|"
    r"\b(?:and|but|then|or|the|a|to|in|on|with|into|for|click|open|type|write|enter into|search|switch|select|go|i mean|please))"
    r"(?:一?下|一下子|一个|一点|为|是|那个|这个)?$", re.I)
_REPAIR = re.compile(r"(?:不对|不是|说错了?|等一下|先别|算了|改口|重新说|我说的是|应该是|应该叫|怎么说|i mean|actually|no wait)$")
_RISK = re.compile(r"发[送出布表给帖]|发[了掉]|发$|提交|回车|确[认定]|同意|允许|删除?|移除|清空|清除|卸载|关闭|关掉|退出|覆盖|执行|运行|付款|购买|下单|保存|安装|分享|上传|"
                   r"\b(?:send|post|publish|submit|enter|delete|remove|confirm|ok|accept|allow|pay|buy|run|close|quit|save|share|upload)\b")
_WRITE = re.compile(r"输入|写|打字|填[上入写]|打上|回复|粘贴|键入|改成|换成|搜索|搜一下|\b(?:type|write|paste|reply|search)\b")
_SIMPLE = re.compile(
    r"(?:点击?(?:一下)?|点(?:开|选)?|单击|双击|右击|按一下|选择|切换?(?:到)?|打开|展开|收起|回到|进入|选中|启动|查看|显示|放大|缩小|跳到|"
    r"向?[上下左右]滑|往[上下左右]|滚[动到上下]|翻[到页]|[上下]一[页个首集条]|返回|后退|前进|刷新|暂停|继续播放|"
    r"(?:click|tap|switch|open|expand|scroll|go back|next|previous|show|zoom)\b)")
_STOP = re.compile(r"^(?:停(?:止|下|一下|下[来吧])?|别动|取消|打住|算了|不要了|先别动|stop|cancel)$")


# Remove discourse particles only at the start. Never rewrite a literal.
_ONSET = re.compile(r"^(?:(?:嗯+|呃+|额+|唔+|啊+|哦+|那个(?=[，,、。\s]|你|请|帮|给|麻烦|点|打开)|(?:uh+|um+)\b)[，,、。….\s]*)+", re.I)
_REPLY = re.compile(r"(?:可以|好的?|行|没问题|没错|是的?|对|ok|yes|go ahead|不用|不行|不可以)(?:的|吧|啊|呀)?$")
_QUESTION = re.compile(r"(?:[吗呢嘛么]|怎么样|如何|多少|哪里|哪儿|几点|对不对|好不好|行不行|怎么回事|怎么做|干什么用的|是什么意思|怎么办|怎么操作|怎么看|在哪[里儿]?|怎么用|怎么弄|是谁|是谁的|哪个|什么情况)$")
# A location plus an operation and a result is a complete request even
# if it begins with 把/在. A location on its own still needs a predicate.
_MOTION = re.compile(
    r"(?:(?:移动?|挪动?|拖动?|搬|调|翻|滑动?|滚动?|拉|推|切|换)(?:过[去来]|回[来去]|开|走|动|到[上下左右]|上去|下来|上来|下去|"
    r"一点儿?|一下|一会儿?|[一二两三四五六七八九十几\d]+[页行格步屏次])|(?:最[大小]|全屏|静音|置顶|还原|复原|撤[销回]|切回|取消静音)化?)(?:吧|一下|一点儿?|了)?$")
_TRANSFORM = re.compile(r"(?:调整|调节|设置|设|更改|转[为换]?|变|改|合并|拆分|分|缩放|放大|缩小|排列|排|换|调|替换|调大|调小|增加|减少)(?:为|成|到|至).+")
_SOFT_END = re.compile(r"(?:看看|看一下|读一下|看下|解释一下)(?:这个|这里|这边)$")
_REQUEST = re.compile(r"总结|概括|说明|解释|介绍|翻译|整理|检查|读|念|显示|看[看下]|看一下|告诉我|分析|标[出来注]|找(?:[到出下]|一下)|新建|拖进|挪到|移动到|传到|放到|拖入|拷到|改名|比较|列出|描述|复制|粘贴|放大|缩小|展开|收起|切换|滚动|排序|排好|截[图屏]|隐藏|播放|暂停|刷新|返回|调[大小高低]|选中|打开|点[击开一]|移到|拖到|跳到|换到|切到|搜索|查一下|查下|帮我查|我想知道|我想问问|合并|拆分|旋转|翻转|重排|导出|导入|定位|标记|置顶|最[大小]化|静音|全屏|撤销|还原|排序|收起|刷新|重命名|朗读|对齐")
_RESTART = re.compile(r"不对|不是[,，]|说错|等一下|等会|其实|我想说|或者|[,，]\s*(?:嗯|呃|啊|就是)|(?:我|你|帮我|就是|然后|这个|那个){3,}")


def strip_onset(text: str) -> str:
    from .local_words import strip_name
    return _ONSET.sub("", strip_name(_ONSET.sub("", text.strip())))


def normalized(text: str) -> str:
    return unicodedata.normalize("NFKC", strip_onset(text)).lower().strip().rstrip(" ，、,。.!?！？:：…~～」”'\"")


def incomplete(text: str) -> bool:
    """True for a dangling argument, not every unfamiliar request."""
    t = normalized(text)
    if NEGATIVE_PREFIX.fullmatch(t):
        return True
    if _STOP.fullmatch(t) or _REPLY.fullmatch(t) or re.fullmatch(r"(?:可以|确认|确定|好的?|行|发送|回车|发吧|ok|yes|go ahead)", t):
        return False
    if t.endswith("啊") and _QUESTION.search(t[:-1]):
        return False
    if not t or _REPAIR.search(t) or re.search(_FILL + r"$", t):
        return True
    core = re.sub("^" + _PREFIX, "", t)
    if _MOTION.search(core) or _SOFT_END.search(core):
        return False
    if re.search(r"(?:滚[动一]?|放大|缩小|调高|调低|向[上下]|往[上下]|滑动)(?:一?点|一点儿|几下|一下|一些|一页|一点点)?(?:吧)?$", core):
        return False
    if re.fullmatch(r"(?:我+|你+|那+|这+|要|或|他|嗯+|等+|先别|等会儿|咱们|行了然后)", core):
        return True
    if re.search(r"(?:想问一下|请问|希望你|你可以|能不能|麻烦|试着|我想让|先不要|顺便帮忙|你能|等一下我|好像|应该是|要不要|要把|想把|你就|之类的)$", t):
        return True
    if re.fullmatch(r"(?:把|将).{1,36}(?:打开|关掉|关闭|删掉|删除|选中|复制|剪切|保存|清空|展开|收起|排好|排序|整理好|关了|开了|停了|删了|挪走|隐藏|取消|放大|缩小|发出|发送)(?:一下|吧|了)?", core):
        return False
    if re.search(r"(?:我想说|我是说|我想问|输入冒号|我希望|我就想|说到|比如|假如|我跟你说|应该是|可不可以|你可以|能否|(?:^|,)(?:我|你|咱们|我们|它|他|她))$", t):
        return True
    if _QUESTION.search(t) and len(t) > 2 and not t.endswith(("那个什么", "这个什么", "要么")):
        return False
    if re.search(r"(?:怎么|如何|为什么|哪|什么|几次|多少|是不是|谁).+(?:的|用|打开|操作|做|看|说|写|选|显示|设置|在|点|播放)$", t):
        return False
    if re.search(r"(?:我想的是|我是想|我的意思是|我想要的是|我的意思就是|就是想|比如说我|我刚刚|我刚才|我说|怎么讲|还有就是|可不可以帮|能帮|我想让你把|你知道|那个叫|叫做|我们先|然后我|我觉得吧|比如我|我希望你能|我这边|我刚才说的|能帮忙|要不|要不然|等我|之所以|那就|我现在|我准备|你看啊)$", core):
        return True
    if not core or _BARE.search(core):
        return True
    if _TRANSFORM.search(core):
        return False
    if re.search(r"(?:拖到|拖进|移动到|传到|移到|放到|拖入|拷到|复制到|新建|打开|点击|切换到|切到|关闭|添加到|发到|移至|切换至)(?!那个$|这个$|当前$|第.个$).{2,}$", core):
        return False
    if re.search(r"(?:在|把|将|给|到|用|对|从|往)[^,。]{0,16}(?:中|里面?|上面?|下方|框|栏|窗口|页面|位置|地方|边|旁边|那里|这里)$", core):
        return True
    if re.fullmatch(r"(?:把|将|在|给|让|从|用|我想让你|能帮我|你能|我觉得|如果|比如说).{0,20}", core) and not (
        _REQUEST.search(core) or _RISK.search(core) or _WRITE.search(core)
    ):
        return True
    return bool(re.search(r"(?:^|[, ])(?:嗯|呃|我|你|那|这|啊|等|还有|就是|这个|请|呃那个)$|(.{2,6})[, ]?\1$", core))


def wait_ms(text: str, *, silence_ms: float = 0.0) -> float:
    """听到这里，还要再安静多少毫秒才算说完。0 = 现在就可以动。"""
    t = normalized(text)
    core = re.sub("^" + _PREFIX, "", t)
    if _STOP.fullmatch(t):
        budget = 180
    elif incomplete(text) or text.rstrip().endswith(("…", "...", "、", ":", "：")):
        budget = 1460
    elif _REPLY.fullmatch(t):
        budget = 280
    elif _SOFT_END.search(core) or t.endswith("啊"):
        budget = 1460
    elif re.search(r"(?:不要|别|不用|不需要|不必|不要去)(?:再|直接)?发(?:送|出去)?[了吧]?$", t) and _WRITE.search(t):
        budget = EDIT_MS
    elif _RISK.search(t):
        # A complete order can still be revoked. A 950 ms spoken repair
        # beat the old 760 ms Send gate. Leave room for onset detection.
        budget = CONSEQUENCE_MS
    elif _WRITE.search(t) and not re.fullmatch(r"(?:点(?:击)?(?:一下)?|选中|切到|打开).{0,8}(?:输入框|搜索框|搜索栏)", core):
        budget = EDIT_MS
    elif _QUESTION.search(t) or text.rstrip().endswith(("？", "?")):
        budget = 350
    elif _SIMPLE.match(core) and len(core) <= 48 and not re.search(r"[,，]|然后|接着|之后|或者|先别|不要|不对|就是|呃|嗯", t):
        budget = 280
    elif re.search(r"(?:把|将).{1,20}(?:缩小|放大|展开|收起)(?:一点儿?|一下)?$", core):
        budget = 300
    elif (_REQUEST.search(t) or _MOTION.search(core) or _TRANSFORM.search(core)) and not re.search(r"然后|接着|之后|并且|[,，]", t):
        budget = 410 if len(core) <= 36 else 540
    elif re.search(r"(?:吧|好了|一下|谢谢|就行|试试|看看|可以了|就好|完了|了|please)$", t):
        budget = 460
    elif re.search(r"(?:然后|接着|之后|并且|但是|[,，]|我觉得|好像|可能|如果|应该|就是|比如|我想|有一个)", t):
        budget = 990
    elif text.rstrip().endswith(("。", ".", "！", "!")) and len(t) > 4:
        budget = 590
    else:
        budget = 790
    if text.rstrip().endswith((",", "，")) or _RESTART.search(t):
        budget = max(budget, 1290)
    return max(0.0, budget - max(0.0, silence_ms))
