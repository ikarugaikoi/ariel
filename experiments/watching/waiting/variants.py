"""The wordings tried for the tool `wait` (what the model is told about its field `until`). "used" is what is in the program you have.
In English: "short": "what the screen looks like then; what can be seen, e.g. 'the download button is lit'".
"seen": "only how it looks then, not how it was before; do not guess words you have not seen". "seen-alone": the same, and "it will be compared
with one new picture after the other, each alone, so do not write 'from this to that'". "concrete": "which thing, and how it is then"."""
VARIANTS = {
    "used": {},
    "seen": {"until": "等到以后屏幕上是什么样子。只写那时看得见的主要样子，不写原来什么样；还没见过的字别猜。比如“进度条满了”"},
    "seen-alone": {"until": "等到了的时候，屏幕上看得见什么。之后会拿一张张新截图来对这句话，每次只看得到那一张：所以只写到时候的样子，别写“从什么变成什么”，还没见过的字也别猜。比如“下载按钮是亮的”"},
    "short": {"until": "等到屏幕上是什么样子，写看得见的样子，比如“下载按钮亮了”"},
    "concrete": {"until": "在等屏幕变成什么样子。写具体：哪个东西、到时候是什么样。还没见过的字别猜。比如“右边那个下载按钮亮了，能点”"},
}
