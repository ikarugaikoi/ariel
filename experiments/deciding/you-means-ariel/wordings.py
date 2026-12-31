"""The wordings that were tried for passing a message on. RULE_* is a sentence of the system prompt; the reminders stand right behind the user's words,
only when there is a 你 in them. rule+reminder7 is used (src/skydive_agent/agent/brain.py: SYSTEM and PASS_ON)."""
RULE_BEFORE = "用户对你说话时，“你”是你 Ariel，“我”是他自己，“他”是对方；写给对方看时要换过来：对方是“你”，你自己是“Ariel”（比如“问他你的图标好不好看”要写成“Ariel 的图标好不好看？”）。"
RULE_NOW = "用户对你说话时，“你”多半是你 Ariel，“我”是他自己，“他”是对方。对方读到的“你”只会当成他自己，所以写之前先想清楚每个“你”说的是谁：说的是你，就写“Ariel”（“问他你的图标好不好看”写成“Ariel 的图标好不好看？”，“让他看看你为什么这么慢”写成“看看 Ariel 为什么这么慢”）；说的是对方，才写“你”（“跟他说你别等我了”写成“你别等我了”）。"
TEXT = "要写进去的字。用户说中文就写中文，照他的字眼，不要因为界面是日文就翻译；只有收信的人用别的语言时才用那种语言；搜索时用那里的内容会有的写法（日文的内容就搜日文）。要另起一行，就以换行开头"
EXAMPLE = "例：“跟他说你老漏字，让他看看”→“Ariel 老漏字，你看看”；“跟他说你别等我”→“你别等我”。"
RULE = {"system": [(RULE_BEFORE, RULE_NOW)]}
VARIANTS = {
    "before": {},
    "field": {"text": TEXT + "。写给别人看的：用户嘴里的“你”要是指你自己，这里写 Ariel，对方才看得懂"},
    "rule": RULE,
    "reminder1": {"tail": "\n（要写给别人看的话：说到你自己，写“Ariel”；“你”只用来叫对方。）"},
    "reminder2": {"tail": "\n（要是让你转告别人：先分清这句话里每个“你”说的是谁。说的是你自己，写给对方时要写成“Ariel”，对方看到“你”会以为在说他。）"},
    "reminder4": {"tail": "\n（要是让你转告别人：先分清每个“你”说的是谁。说的是你自己，写成“Ariel”；说的是对方，才写“你”。" + EXAMPLE + "）"},
    "rule+reminder6": {**RULE, "tail": "\n（要是让你转告别人：“你”说的事是语音助手的事（听、说、点、打字、图标、麦克风、占内存），就是在说你自己，写成“Ariel”；是对方的事，才写“你”。" + EXAMPLE + "）"},
    "rule+reminder7": {**RULE, "tail": "\n（要是让你转告别人，先想好再写：对方没听见这句话，看到“你”只会当成他自己，看到“我”只会当成用户。说到你自己的地方，都写“Ariel”。" + EXAMPLE + "）"},
}
VARIANTS["field+rule"] = {**VARIANTS["field"], **RULE}
VARIANTS["rule+reminder2"] = {**RULE, **VARIANTS["reminder2"]}
VARIANTS["rule+reminder4"] = {**RULE, **VARIANTS["reminder4"]}
