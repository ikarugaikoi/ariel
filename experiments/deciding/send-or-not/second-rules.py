"""The second set of rules, written on 31 December on the sentences of set 1a, before the model was asked instead. Never installed. `told_to_send(sentence)`"""
import re
_NOT_ITS_WORDS = re.compile(r"“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|\"[^\"]*\"")
_NOT_SO = re.compile(r"别|不要|不用|不必|不能|不许|先不|没(?!问题|事|关系|错)有?|未|勿|しないで|ないで|\b(?:don'?t|do not|not|never|without)\b", re.I)

# ---- the word to send
_FA = r"(?<![出开触沙理头批研颁散激启蒸])发(?!现|生|烧|热|布会|票|型|言|展|呆|明|音|动|挥|亮|错)"
_SENDS = re.compile(rf"{_FA}|送信(?!済|予定|履歴|元|先|者|中|ボタン(?!.{{0,3}}(?:押|クリック|お願い)))|送出|送って|送る|投稿|寄(?:给|出|过去)|回车|エンター|\benter\b|(?<!the )(?<!a )\b(?:send|post|submit)\b", re.I)
# A clause that ends so is about sending now, whatever stands before it: "问他几点来并且发出去"
_CLOSING = re.compile(r"(?:发(?:送|出去|过去|掉|了?吧)|送信(?:して(?:ください|いいよ)?)?|送って(?:ください|いいよ)?|回车|エンター|enter|(?:send|post|submit)(?: it| this| that)?)(?:吧|啊|呀|哦|了吧|ね|よ|please|\s)*[\s?？]*", re.I)
_TELLS = re.compile(r"(?:问|说|写|回)(?!来|去|到|车|完|好|了|错)|告诉|讲|让|叫|提醒|通知|聞いて|伝えて|言って|\b(?:tell|ask|say|write)\b", re.I)
_LATER = r"(?:(?:明天|后天|今天|今晚|下周\S?|周\S)(?:早上|上午|中午|下午|晚上)?|早上|上午|中午|下午|晚上|(?:[二两三四五六七八九十]|\d{1,2})点(?:半|钟)?|晚点|稍后|回头|等会儿?|等一?下|待会儿?|一会儿?|过一?会儿?|到时候?)"
# Somebody else sends, or the user does it, or at another time
_OTHERS = re.compile(rf"(?<![帮给替把跟和向对])(?:他|她|对方|人家|谁|哪位)们?(?:已经|刚|也|还|又|都|会|要|想|能|来|再)*$|(?<![帮给替让叫跟和对])我(?:自己|来|去|刚刚?|已经|会|{_LATER})\S{{0,4}}$|{_LATER}(?:再|就|来|才|自己|统一)?$|(?:自动|统一|定时)$|\b(?:I|I'?ll|he|she|they)\b[^,]*$", re.I)
_ASKED = re.compile(r"(?:是不是|有没有|什么时候|为什么|怎么|多久|要不要|该不该|用不用|已经|谁[让叫]|\b(?:did|have|has|when|what|why|who)\b)[^,，]*$", re.I)
_NOT_THAT = re.compile(rf"(?:送|出去|过去)?(?:(?:之?前|以前|(?:来|给[^，,]{{1,6}})?的(?!吧)|错|不发|没(?:有|发)?\s*[?？]?$)|(?:了|过)[^,，]{{0,2}}(?:什么|哪|谁|吗|么|没|[?？])|了?多[久长]|(?:给|到|往)?(?:谁|哪|什么|我(?!妈|爸|哥|姐|弟|妹|们|老师)))|(?:は|を|まで)?(?:まだ)?(?:し|さ)?(?:ない|なく|ません|なくて)|するな|(?:欲し|ほし)くない|(?:しました|した)\s*[?？。]?$")
_SAYS_NOT = re.compile(r"(?<![对好要])不(?:要|用|想|能|会|再|必|许|准|该|打算|准备|急着|着急|直接|马上|立刻|现在|[给跟往]\S{1,3})?$")
_NOT_YET = re.compile(r"(?:等(?:我|会儿?|一下|一等|一会儿?)?|让我|给我|我|看|想|考虑|商量)[^，,。]{0,12}?(?:再|后|之后)(?:说|决定)?[^，,。]{0,4}?(?:发送?|发出去)")
_ONLY = re.compile(r"(?:然后|接着|写完|问完|说完|改完|写好|改好|就|再|直接|赶紧|快|帮我|给我|替我|麻烦|请|你|可以|能|现在|那|这样|这么|点一?下|按一?下|点|按|以?后|了|也|并且?|and|then|please|ok|okay|yes|go ahead|now|もう|その?まま|これを|はい|把\S{0,8}?|给\S{1,4}?|\s)*", re.I)


_GO = re.compile(r"发(?:送|出去|过去|掉|给\S{1,4})?吧\s*")
_IT = re.compile(rf"(?:{_FA}|送信|送出|送って|send|post|submit)(?:送|出去|过去|掉|了|给\S{{1,6}}|一?下|一?[条句个封]\S{{0,4}}|吧|啊|呀|它|他|她|して|ください|it|this|that|please|\s)*[?？]?", re.I)


def told_to_send(said):
    out = telling = False
    said = re.sub(r"能不能|可不可以", "可以", _NOT_ITS_WORDS.sub("", said))
    said = _NOT_YET.sub("", said)
    for clause in re.split(r"[，,、。.；;！!\n]|然后|接着|并且?|\bbut\b|\bthen\b|\band\b", said):
        clause = clause.strip()
        tells = _TELLS.search(clause)
        for m in _SENDS.finditer(clause):
            before, rest = clause[:m.start()], clause[m.start():]
            closing = bool(_CLOSING.fullmatch(rest))
            if _NOT_SO.search(clause[max(0, m.start() - 12):m.end()]) or _SAYS_NOT.search(before):
                if not (tells and tells.start() < m.start()):  # "叫他先别发" is told to him
                    out = False
                continue
            if _NOT_THAT.match(clause[m.end():]):
                if re.match(r"(?:は|を|まで)?(?:まだ)?(?:し|さ)?(?:ない|なく|ません)|するな", clause[m.end():]): out = False
                continue
            if _OTHERS.search(before) or _ASKED.search(before) and not _GO.fullmatch(rest):
                continue
            if tells and tells.start() < m.start() or telling:  # part of what is to be told, unless the clause is the order itself or ends in it
                if not (closing and not (tells and re.search(r"(?:不|能|会|要|可以|想|是否|时候|怎么|没|别)$", before)) or (not tells or tells[0] == "写") and _IT.fullmatch(rest) and (tells or _ONLY.fullmatch(before))):
                    continue
            out = True
        telling = telling or bool(tells)
    return out
