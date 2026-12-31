"""Has the user said that it is to go out? And has Ariel just spoken of something that has not gone out yet?

Asking somebody, telling somebody something: that is only written, so that the user can look at it and change it (the user's word). It goes out on a word of their own.

What that word is was first told by rules, and every new batch of everyday sentences found holes in them ("跟妈妈说我九点出发",
"小王刚才发消息来了，你跟他说我在开会", "让他把合同发过去"): 124 of 309 wrong. The model, asked nothing but this about the sentence alone,
gets nearly all of them right. So only what needs no understanding is said here: no word of sending at all, or nothing else.
"""
from __future__ import annotations

import re

NOT_ITS_WORDS = re.compile(r"“[^”]*”|「[^」]*」|『[^』]*』|‘[^’]*’|\"[^\"]*\"")  # words to be written are no order
NOT_SO = re.compile(r"别|不要|不用|不必|不能|不许|先不|没(?!问题|事|关系|错)有?|未|勿|しないで|ないで|\b(?:don'?t|do not|not|never|without)\b", re.I)
SAYS_NOT = re.compile(r"(?<![对好要])不(?:要|用|想|能|会|再|必|许|准|该|打算|准备|急着|着急|直接|马上|立刻|现在|[给跟往]\S{1,3})?$")  # "不删", but "不改了删吧" is an order
NOT_AFTER = re.compile(r"(?:は|を|まで)?(?:まだ)?(?:し|さ)?(?:ない|なく|ません)|するな|(?:欲し|ほし)くない")  # 削除しないで

_WORD = re.compile(r"[发送寄传傳發転]|回车|私信|投稿|エンター|リターン|メール|メッセージ|ライン|\b(?:enter|return|sen[dt]|post|submit|e?-?mail|message|msg|text|forward|line|dm|fire|shoot|drop)\b", re.I)
_NOTHING_ELSE = re.compile(r"(?:嗯+|呃+|啊+|哦+|好+的?|行了?|对|可以了?|没问题|那|就|你|请|麻烦|帮我|直接|赶紧|快|现在|这样|ok|okay|yes|please|はい|うん|じゃあ|もう|[\s，,、。.!！])*"
                           r"(?:发(?:送|出去|过去|掉|给[他她它])?|(?:点|按|敲)(?:一?下)?(?:发送|回车)键?|回车|送信(?:して)?|送って|send(?: it)?|(?:press |hit )?enter)"
                           r"(?:一下|了?吧|啊|呀|哦|ください|ね|please|now|[\s，,。.!！])*", re.I)


def surely(said: str) -> bool | None:
    """Is it an order to send? None: that has to be understood (agent/brain.py: told_to_send)."""
    if not _WORD.search(said):
        return False
    return True if _NOTHING_ELSE.fullmatch(said.strip()) else None


QUESTION = """语音助手替用户写消息。规矩：写好先放在输入框里，用户亲口叫它发，它才能按发送。
下面是用户刚对助手说的一句话（语音识别来的，可能没有标点）。这句话里，用户有没有叫助手自己现在就发送？

有：用户叫助手发送、发出去、发给某人、给某人发条消息、按回车或发送键。例：“发吧”“写完直接发”“跟小王说我到了，然后发出去”“给妈妈发个微信说我晚点到”“发邮件给老师说明天请假”“把这条发给他”“送って”“send it”。
没有：
- 只叫助手写、说、问、回复、转告，或者先写草稿、想想怎么写。例：“跟小王说我到了”“问他几点来”“我想给老师发封邮件，你先帮我写写看”。
- “发”是要转告、要写下来的内容。例：“跟他说我马上发过去”“告诉他你先发吧”“输入发送两个字”。
- 叫别人发，或用户自己发。例：“让他发给我”“叫他把合同发出去”“我自己来发”。
- 不是现在发：说了以后的时间或条件，或者先不发。例：“明天帮我发”“今晚八点发给他”“等我看完再发”“先别发”。
- 在问、在说已经发的东西。例：“发了吗”“这个怎么发”“他发来的图”“他发消息问我几点到”。

只回答“有”或“没有”。

用户说："""


_FA = r"(?<![出开触沙理头批研颁散激启蒸])发(?!现|生|烧|热|布会|票|型|言|展|呆|明|音|动|挥|亮|错)"
_UNSENT = re.compile(rf"(?:没有?|未|别|要|要不要|可以|说|等你|先不|不会|不|直接|现在|就|再)(?:要?我|帮你|替你|你说|直接|现在|就|先|给\S{{1,4}}|\s)*(?:{_FA}|送出)|{_FA}(?!(?:送|出去|过去|给[^。，,！!?？]{{1,8}})?(?:了|过|的|来))[^。！!?？]{{0,24}}[吗?？]"
                     r"|まだ送|送っていません|送信していません|送りますか|送信しますか|\b(?:not|haven't|hasn't)\b[^.]{0,12}\bsen[dt]\b|\bsend\b[^.]{0,20}\?", re.I)


def speaks_of_sending(text: str) -> bool:
    """ "写好了，还没发" and "要我发吗？" do: a yes after it is a yes to that. "发出去了，等他回" and "不会触发什么" do not."""
    return bool(_UNSENT.search(NOT_ITS_WORDS.sub("", text)))
