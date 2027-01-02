"""What the words mean before any model has seen them: misheard names, apps, yes and no, whether a sentence is over."""
import pytest

from skydive_agent import endpoint
from skydive_agent.api.voice_turn import filler
from skydive_agent.audio.asr import tidy
from skydive_agent.audio.final_asr import choose
from skydive_agent.endpoint import strip_onset, wait_ms
from skydive_agent.intent import answer, delicate, only_plays, ordered, resumes, says_it_plays, wants_playing
from skydive_agent.local_words import also_called, app_named, fix_transcript, hotwords, is_no, join_speech, match_open_app, match_volume, only_called, wants_background


@pytest.mark.parametrize("heard,right", [
    ("嗯，打开cloud god。", "嗯，打开Claude Code。"), ("呃，打开cloud code。", "呃，打开Claude Code。"), ("打开codeex。", "打开Codex。"), ("打开 codeax。", "打开 Codex。"),
    ("问一下cloud", "问一下Claude"), ("打开iCloud Drive", "打开iCloud Drive"), ("打开 Google Cloud", "打开 Google Cloud"), ("打开备忘录", "打开备忘录"),
    ("打开hugging phase", "打开Hugging Face"), ("打开git hop的页面", "打开GitHub的页面"), ("把这个绘画的标题改成Mini Sky Dive", "把这个会话的标题改成MiniSkydive"), ("看看这幅绘画作品", "看看这幅绘画作品"),
])
def test_names_the_ear_gets_wrong(heard, right):
    assert tidy(heard) == right


def test_the_better_text_is_left_alone():
    assert fix_transcript("把文件传到 Cloud 上", quick=False) == "把文件传到 Cloud 上" and fix_transcript("打开 cloud code", quick=False) == "打开 Claude Code"
    assert choose("打开cloth code，问他", "打开 Claude Code，问他。") == "打开 Claude Code，问他。" and choose("搜索攫区0", "搜索《绝区零》") == "搜索绝区零"
    assert choose("点一下设置。", "") == "点一下设置。" and choose("点一下设置。", "点" * 200) == "点一下设置。" and choose("帮我把这个窗口关掉好吗", "嗯") == "帮我把这个窗口关掉好吗"
    assert choose("点一下resources。", "Click Resources.") == "点一下resources。" and choose("Open the settings.", "Open the settings.") == "Open the settings."
    assert "Codex" in hotwords() and "Ariel" in hotwords()


def test_opening_an_app_only_when_certain():
    m = match_open_app
    assert m("呃，打开Claude Code。") == "Claude" and m("打开Codex。") == "ChatGPT" and m("帮我打开一下备忘录") == "Notes" and m("切换到 Safari") == "Safari" and app_named("备忘录") == "Notes"
    for said in ("回到 Codex。", "回到那个 Codex 的。", "回到 ChatGPT", "回到 Codex 那边去", "换到 Codex 吧"):
        assert m(said) == "ChatGPT", said
    assert m("回到 Claude Code.") == "Claude" and m("切回 Claude 的窗口") == "Claude" and m("先回到 Safari") == "Safari" and m("跳回备忘录") == "Notes"
    for other in ("打开", "打开Safari然后搜索天气", "打开第一个链接", "不要打开备忘录", "打开 github.com", "回去吧", "切回来", "回到原来的位置", "回到上一个视频", "回到 Claude，跟他说好了", "回到 Codex 问他进度",
                  "回邮件", "返回设置", "回到 Claude 那个测试的对话", "回到刚才那个网页"):
        assert m(other) is None, other
    assert "Codex" in also_called("ChatGPT") and wants_background("在后台打开计算器") and m("在后台打开计算器") == "Calculator" and not wants_background("打开计算器")


@pytest.mark.parametrize("said,yes", [("声音大一点", True), ("音量调小一点", True), ("音量调大", True), ("声音是不是太大了", False), ("跟他说声音大一点", False), ("往下滚一下", False)])
def test_the_volume(said, yes):
    assert (match_volume(said) is not None) == yes


@pytest.mark.parametrize("kind,said,want", [
    ("send", "删吧", None), ("delete", "发吧", None), ("delete", "别再删了", None), ("send", "你发了吗？", None), ("send", "等我说完再发", None),
    ("send", "发给小王", None), ("delete", "删第二条", None), ("send", "打开设置", None), ("send", "明天再发", None), ("send", "嗯。", None),
    ("send", "发吧", True), ("send", "啊！直接发。", True), ("send", "呃，直接发送。", True), ("send", "那你发给他吗？", None), ("send", "按一下发送吧", True), ("send", "等。", False), ("send", "别？", False), ("send", "可以？", None), ("send", "继续。", True),
    ("send", "对呀。", True), ("send", "嗯，可以", True), ("send", "OK", True), ("delete", "删吧", True), ("send", "可以，发吧", True), ("send", "好的，发送吧", True), ("delete", "可以，发吧", None), ("send", "别…", False),
    ("send", "no", False), ("money", "嗯嗯", True), ("send", "来吧", True), ("wipe", "嗯", None), ("money", "来一个", None), ("send", "不用了", False), ("send", "先别发", False), ("delete", "算了", False), ("send", "停", False),
])
def test_yes_no_or_something_else(kind, said, want):
    assert answer(kind, said) is want


@pytest.mark.parametrize("said,kinds", [
    ("跟他说我还没写完，等我说完再发", set()), ("明天再发", set()), ("别再发了", set()), ("跟他说别发送了", set()), ("告诉他把文件删掉", set()), ("为什么发送按钮会被拦截", set()), ("发现一个问题", set()), ("输入发送按钮坏了", set()),
    ("呃，你按一下发送吧。", {"send"}), ("把消息发出去", {"send"}), ("直接发", {"send"}), ("点确定", {"confirm"}), ("发送，不对，别发", set()), ("先点确定，等一下", set()), ("删除，算了", set()), ("输入，发送", set()), ("键入“删除”", set()),
])
def test_only_plain_orders_count(said, kinds):
    assert ordered(said) == kinds


@pytest.mark.parametrize("said", ["删除第一个", "帮我写一句你好", "发送", "继续"])
def test_what_the_name_alone_is_not_enough_for(said):
    assert delicate(said) or resumes(said)


def test_play_and_pause():
    assert only_plays("先暂停一下") is False and only_plays("视频继续放") is True
    for said in ("停", "继续", "播放周杰伦的歌", "播放第二个视频", "那个游戏暂停一下", "把下载暂停", "跟他说暂停一下", "你为什么要点两下呢？"):
        assert only_plays(said) is None and wants_playing(said) == (None, False), said
    assert wants_playing("点播放，然后全屏") == (True, False) and wants_playing("打开B站，播放视频") == (True, True)
    assert says_it_plays("现在没有在播放。") is False and says_it_plays("怎么还在放") is True and says_it_plays("你为什么要点两下呢？") is None


# ---------------------------------------------------------------- the name

@pytest.mark.parametrize("said,left", [
    ("Ariel，打开设置。", "打开设置。"), ("嘿 Ariel，你去点一下第二个链接。", "你去点一下第二个链接。"), ("嗯，Ariel 你帮我往下滚一点", "你帮我往下滚一点"),
    ("艾瑞尔返回上一页。", "返回上一页。"), ("Aerial，打开设置。", "打开设置。"), ("打开设置，Ariel。", "打开设置"), ("搜索，Ariel", "搜索，Ariel"), ("输入：你好，Ariel", "输入：你好，Ariel"), ("アリエル、設定を開いて。", "設定を開いて。"),
    ("搜索 Ariel", "搜索 Ariel"), ("把字体改成 Arial。", "把字体改成 Arial。"), ("Ariel 的歌放一首", "Ariel 的歌放一首"), ("在输入框里输入 Ariel 你好", "在输入框里输入 Ariel 你好"),
])
def test_being_called_by_name(said, left):
    assert strip_onset(said) == left


def test_the_name_alone_and_with_short_orders():
    assert only_called("Ariel。") and only_called("嘿，艾瑞尔？") and not only_called("Ariel，打开设置") and not only_called("你好") and not only_called("")
    assert endpoint.incomplete("Ariel。") and wait_ms("Ariel，打开设置", silence_ms=320) == wait_ms("打开设置", silence_ms=320)
    assert strip_onset(join_speech("Ariel。", "打开 Codex。")) == "打开 Codex。" and match_open_app(strip_onset("Ariel，打开 Codex。")) == "ChatGPT"
    assert answer("send", strip_onset("可以，Ariel。")) is True and ordered(strip_onset("Ariel，按一下发送。")) == {"send"}


# ---------------------------------------------------------------- noise

@pytest.mark.parametrize("text", ["크롬 열어줘", "멈춰", "꺼.", "아니요", "おしえて", "とめて。", "スクロール", "打开浏览器", "Open Chrome", "open カメラ", "停。", "行", "設定を開いて。", "下にスクロールして。"])
def test_short_commands_are_no_noise(text):
    assert not filler(text)


@pytest.mark.parametrize("text", ["", "。", "嗯", "嗯。", "没。", "음...", "어", "네.", "えっと、", "はい。", "の", "ー", "・", "ขอบคุณ", "धन्यवाद", "شكرا", "yeah", "Hmm", "あ。", "は。", "う.", "あ？", "し？", "u."])
def test_hums_and_what_noise_is_heard_as(text):
    assert filler(text)


# ---------------------------------------------------------------- is the sentence over?

def test_a_pause_does_not_cut_a_request_in_two():
    assert join_speech("呃，在搜索框里输入。", "卡芙卡。") == "呃，在搜索框里输入，卡芙卡。" and join_speech("", "好") == "好" and join_speech("好。", "") == "好。"
    assert is_no("先别发") and is_no("算了") and not is_no("不要打开这个，打开那个")


@pytest.mark.parametrize("words", ["呃……", "我说的是", "然后", "这个，这个", "打开一下那个", "把这个", "在表格中输入", "给右边的同事写一句", "你好请帮我在搜索框里", "点击第", "我想让你", "click on the", "and then",
                                   "打开那个", "嗯，点一下那个", "你帮我输入", "点一下搜索，呃", "然后，啊", "把左边的那个", "可以，等一下", "可以帮我"])
def test_what_dangles_is_waited_for(words):
    assert wait_ms(words, silence_ms=320) > 920 and wait_ms(words, silence_ms=3000) == 0


@pytest.mark.parametrize("words", ["打开系统设置", "点一下搜索框", "往下滚动一点", "切换到邮件", "展开选项", "Click About", "返回", "下一个", "上一首"])
@pytest.mark.parametrize("onset", ["", "嗯，", "呃。啊，"])
def test_a_plain_order_goes_at_once(words, onset):
    assert not endpoint.incomplete(onset + words) and wait_ms(onset + words + "。", silence_ms=320) == 0


@pytest.mark.parametrize("words", ["发送", "点一下发布", "确认", "删除全部", "提交申请", "输入一行字"])
def test_what_cannot_be_taken_back_waits_a_little(words):
    assert 600 < wait_ms(words) < 1150 and wait_ms(words, silence_ms=300) == wait_ms(words) - 300


@pytest.mark.parametrize("words", ["帮我概括一下这篇文章", "你能看懂这张图吗", "把它移动到新建的文件夹里", "能帮我读一下这行字吗", "帮我把这个窗口最小化", "请把文档再往下翻一页", "把下面两句话合并成一行", "把页面调整到百分之八十", "我想让你帮我把它拖过去"])
def test_a_whole_sentence_is_a_whole_sentence(words):
    assert not endpoint.incomplete(words) and wait_ms("嗯，" + words + "。", silence_ms=320) < 500


@pytest.mark.parametrize("words", ["把任务移到", "把表格转换为", "帮我改成", "我觉得这个就是"])
def test_half_an_order(words):
    assert endpoint.incomplete(words)


@pytest.fixture
def some_apps(monkeypatch):
    from skydive_agent import local_words as w
    files = {"Xcode": "Xcode", "SoundSource": "SoundSource", "RStudio": "RStudio", "EBMac": "EBMac", "AnyDesk": "AnyDesk", "LM Studio": "LM Studio", "FindMy": "Find My"}
    monkeypatch.setattr(w, "_installed", {f.lower(): f for f in files})
    monkeypatch.setattr(w, "_spaceless", {w._tight(f): f for f in files})
    monkeypatch.setattr(w, "_spelled", {w._tight(f): shown for f, shown in files.items()})
    monkeypatch.setattr(w, "hotwords", lambda: ["GitHub", "Claude Code", "OpenCode"])


@pytest.mark.parametrize("heard,written", [
    ("这个 X Code 也认不出来。", "这个 Xcode 也认不出来。"), ("切到 Sound Source.", "切到 SoundSource."), ("E B Mac 和 R Studio", "EBMac 和 RStudio"), ("L M Studio", "LM Studio"),
    ("我装好 open code了", "我装好 OpenCode了"), ("推到 Git Hub 上", "推到 GitHub 上"), ("用 Claude code 写", "用 Claude Code 写"),
    ("any desk will do", "any desk will do"), ("Find my phone", "Find my phone"), ("打开 Find My", "打开 Find My"), ("X 和 Code", "X 和 Code"), ("the X, Code", "the X, Code"), ("max Code", "max Code"),
])
def test_a_name_heard_in_pieces_is_written_as_one(some_apps, heard, written):
    """"Xcode" was always heard as "X Code", and no app goes by that name."""
    assert fix_transcript(heard, quick=False) == written


def test_an_app_opens_however_its_name_is_spaced(some_apps):
    assert [match_open_app(f"打开 {n}") for n in ("X Code。", "x code", "Sound Source", "LMStudio", "find my", "Any Desk", "X")] == ["Xcode", "Xcode", "SoundSource", "LM Studio", "FindMy", "AnyDesk", None]
