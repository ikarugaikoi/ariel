"""Dictation: the words go into the field as spoken. No microphone, no model, nothing typed."""
import asyncio
import time
from types import SimpleNamespace as NS

import pytest

from skydive_agent import proofread
from skydive_agent.api import dictation as d


class ASR:
    """Each piece of sound is its own words; the gaps between pieces are silence."""
    def __init__(self): self.asked = []

    async def transcribe(self, pcm, rate): return NS(text=self._read(pcm))

    async def transcribe_final(self, pcm, rate):
        self.asked.append(pcm)
        return NS(text=self._read(pcm))

    @staticmethod
    def _read(pcm): return "".join(p.decode() for p in pcm.replace(d.GAP, b"\n").split(b"\n") if p)


class Unchanged:
    async def proofread(self, text, before, words): return text


async def nothing(): pass


class Session:
    def __init__(self, ok=True):
        self.box, self.caret, self.pressed, self.hidden = "", 0, 0.0, False
        self.out, self.typed, self.ok, self.voice, self.asr = [], [], ok, NS(ids=None), ASR()
        self.vad = NS(in_speech=False, flush=lambda: [], reset=lambda: None)
        self.cfg, self.runtime = NS(vad=NS(hangover_ms=300)), NS(llm=Unchanged())

    async def emit(self, kind, **data): self.out.append((kind, data))
    async def at_rest(self): self.out.append(("label", "Listening"))
    def skip_the_rest(self, on=True): pass  # test_session.py

    async def command(self, item, timeout=0):
        """The text field, as the app changes it."""
        await asyncio.sleep(0)
        assert item["only_in"] == "com.openai.codex" and item["do"] == "retype"
        self.typed.append((item["back"], item["text"]))
        if self.ok:
            left = self.box[:self.caret]; left = left[:len(left) - item["back"]] + item["text"]
            self.box, self.caret = left + self.box[self.caret:], len(left)
        return None if self.ok else "front_changed"

    def text(self): return self.box
    def said(self): return [x["text"] for k, x in self.out if k == "say"]


def run(steps, ok=True, voice=None):
    async def main():
        s = Session(ok); s.voice = voice or s.voice
        t = d.Dictation(s)
        NOW.append(s)
        t.key(True, "com.openai.codex", "Codex", nothing)
        await asyncio.sleep(0.01)
        await steps(s, t)
        await asyncio.sleep(0.02)
        return s, t
    return asyncio.run(main())


NOW = []
LAST_PRESS = d.hands.last_press


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(d, "QUIET_S", 0.03)
    monkeypatch.setattr(d.Line, "LATE_S", 0.1)
    monkeypatch.setattr(d.fields, "over_a_marked_text", lambda app: False)
    monkeypatch.setattr(d.fields, "before_caret", lambda app: None if NOW[-1].hidden else NOW[-1].box[:NOW[-1].caret])
    monkeypatch.setattr(d.hands, "last_press", lambda: NOW[-1].pressed if NOW else 0.0)


def speak(t, words):
    t.began(); t.ended(words.encode())


def test_two_pieces_with_a_short_pause_are_heard_as_one():
    async def steps(s, t):
        speak(t, "这段代码"); await asyncio.sleep(0.01); speak(t, "为什么报错"); await asyncio.sleep(0.08)
    s, t = run(steps)
    assert s.box == "这段代码为什么报错" and t.on
    assert (0, "这段代码") in s.typed and not any(x["text"] for k, x in s.out if k == "live.transcript")  # in the field at once, not beside the ball


def test_going_on_after_a_long_pause_adds_and_loses_nothing():
    async def steps(s, t):
        speak(t, "先看日志。"); await asyncio.sleep(0.08); speak(t, "再改代码。"); await asyncio.sleep(0.08)
    assert run(steps)[0].text() == "先看日志。再改代码。"


def test_the_key_writes_what_is_being_said():
    async def steps(s, t):
        speak(t, "前半句"); t.began()
        s.vad.in_speech, s.vad.flush = True, lambda: [NS(kind="speech_end", pcm="后半句".encode())]
        t.key(False, "", "", nothing)
        assert not t.on  # what comes now is for Ariel again
        await asyncio.sleep(0.02)
    s, t = run(steps)
    assert s.text() == "前半句后半句"
    assert [x["on"] for k, x in s.out if k == "dictation.state"] == [True, False]


def test_commands_are_words_here():
    async def steps(s, t):
        speak(t, "删除全部然后发送。"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.text() == "删除全部然后发送。"  # typed, no Enter, nothing done


def test_noise_writes_nothing():
    async def steps(s, t):
        speak(t, "嗯。"); await asyncio.sleep(0.08); t.key(False, "", "", nothing)
    assert run(steps)[0].box == ""


def test_another_program_in_front_ends_it_and_the_words_stay_visible():
    async def steps(s, t):
        speak(t, "这句很重要"); await asyncio.sleep(0.08)
    s, t = run(steps, ok=False)
    assert not t.on and any("这句很重要" in x for x in s.said())


def test_escape_drops_what_is_not_written():
    async def steps(s, t):
        s.box, s.caret = "以前写的。", 5
        speak(t, "算了"); await asyncio.sleep(0.015); assert s.box == "以前写的。算了"
        t.end(write=False)
    s, t = run(steps)
    assert not t.on and s.box == "以前写的。"


def test_a_film_is_left_out_but_not_a_doubtful_voice(monkeypatch):
    monkeypatch.setattr(d.voice_id, "spoken", lambda pcm, ms: pcm)
    monkeypatch.setattr(d.voice_id, "SURE_MS", 0)
    ids = NS(threshold=0.4, likeness=lambda pcm: {"电影台词": 0.05, "不太像我": 0.3}[pcm.decode()])

    async def steps(s, t):
        speak(t, "电影台词"); speak(t, "不太像我"); await asyncio.sleep(0.12)
    assert run(steps, voice=NS(ids=ids))[0].text() == "不太像我"


def test_pressed_on_and_off_at_once_does_not_stay_on():
    async def main():
        s = Session(); NOW.append(s); t = d.Dictation(s)

        async def slow(): await asyncio.sleep(0.02)
        t.key(True, "com.openai.codex", "Codex", slow); await asyncio.sleep(0.005); t.key(False, "", "", nothing); await asyncio.sleep(0.05)
        assert not t.on and {x["on"] for k, x in s.out if k == "dictation.state"} == {False}; s.out.clear()
        t.key(True, "com.openai.codex", "Codex", nothing); await asyncio.sleep(0.01); assert t.on
        t.key(False, "", "", nothing); t.key(True, "com.openai.codex", "Codex", nothing); await asyncio.sleep(0.03); assert t.on
        assert [x["on"] for k, x in s.out if k == "dictation.state"] == [True, False, True]
    asyncio.run(main())


def test_forgotten_it_ends_by_itself(monkeypatch):
    monkeypatch.setattr(d, "IDLE_S", 0.1)

    async def steps(s, t): await asyncio.sleep(1.1)
    s, t = run(steps)
    assert not t.on and s.said()


@pytest.mark.parametrize("text, before, want", [
    ("帮我写一句。", "", "帮我写一句"), ("先看日志。", "", "先看日志。"), ("Claude Code is fine.", "use", " Claude Code is fine."),
    ("点一下，嗯，左边那个，嗯，第三个。", "", "点一下，左边那个，第三个。"), ("嗯嗯，缩小一半。", "把这张图", "缩小一半。"), ("帮我写一句，嗯", "", "帮我写一句，"), ("我就用另一个。", "", "我就用另一个。"), ("对。", "", "对。"), ("把它删掉。", "", "把它删掉。"), ("把字调大一点。", "", "把字调大一点。"), ("把这个。", "", "把这个"), ("如果明天下雨的话。", "", "如果明天下雨的话"),
    ("搜一下，呃，怎么把PDF，嗯嗯，合并成一个？", "", "搜一下，怎么把PDF，合并成一个？"), ("他嗯了一声，没说话。", "", "他嗯了一声，没说话。"), ("嗯哼，可以。", "", "嗯哼，可以。"),
    ("哎，我我我我想试一下这个这个测试的功能，我看看。", "", "哎，我想试一下这个测试的功能，我看看。"), ("不对不对，往下往下翻，慢慢来，还是还是啥呀？", "", "不对不对，往下往下翻，慢慢来，还是还是啥呀？"),
    ("是我，我来了。什么什么东西，的的确确。", "", "是我，我来了。什么什么东西，的的确确。"), ("看一下  README", "请", "看一下 README"), ("OK，就这样。", "好的。", "OK，就这样。"),
])
def test_tidy(text, before, want): assert d.tidy(text, before) == want


def test_the_answer_of_the_app_can_come_in_while_the_key_is_handled():
    """The session reads one message after the other: waiting for the app inside `key` would wait forever."""
    async def main():
        s = Session(); NOW.append(s); t = d.Dictation(s); came = asyncio.Event()

        async def slow_app(item, timeout=0):
            await asyncio.wait_for(came.wait(), 1)
            s.typed.append(item["text"])
        s.command = slow_app
        t.key(True, "com.openai.codex", "Codex", nothing); await asyncio.sleep(0.01)
        speak(t, "说完了"); t.key(False, "", "", nothing)  # returns at once
        came.set(); await asyncio.sleep(0.02)
        assert s.typed and not t.on
    asyncio.run(main())


def test_a_slip_of_the_ear_is_put_right_in_the_pause():
    asked = []

    class LLM:
        async def proofread(self, text, before, words): asked.append((text, before)); return text.replace("京东", "京都")

    async def steps(s, t):
        s.runtime.llm = LLM()
        speak(t, "订一家京东的酒店。"); await asyncio.sleep(0.08); speak(t, "再看看车票。"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.text() == "订一家京都的酒店。再看看车票。"
    assert asked == [("订一家京东的酒店。", ""), ("再看看车票。", "订一家京都的酒店。")]  # once each, and it knows what stands before


@pytest.mark.parametrize("heard, answer, want", [
    ("怎么把PDF合变成一个？", "怎么把PDF合并成一个？", "怎么把PDF合并成一个？"),
    ("今天天气怎么样？", "今天天气晴，最高气温十度，适合出门。", "今天天气怎么样？"),           # answered
    ("把这句翻译成日语：明天见。", "また明日。", "把这句翻译成日语：明天见。"),                  # done
    ("温度调到0.7", "温度调到0.8", "温度调到0.7"), ("先别提交", "“先别提交”", "先别提交"), ("好的", "", "好的"),
    ("先别题交，等我看完再说。", "\"先别提交，等我看完再说。\"", "先别提交，等我看完再说。"),
])
def test_only_a_correction_is_accepted(heard, answer, want): assert proofread.accepted(heard, answer) == want


def test_going_on_to_speak_does_not_cut_the_recogniser_off():
    cut = []

    async def steps(s, t):
        read = s.asr.transcribe_final

        async def slow(pcm, rate):
            try: await asyncio.sleep(0.02)
            except asyncio.CancelledError: cut.append(pcm); raise
            return await read(pcm, rate)
        s.asr.transcribe_final = slow
        speak(t, "这句"); await asyncio.sleep(0.01); speak(t, "没说完"); await asyncio.sleep(0.15)
    s, _ = run(steps)
    assert not cut and s.text() == "这句没说完"


class Guess:
    """What the quick recogniser says, one after the other, then what the good one makes of it."""
    def __init__(self, *quick, good, twice=True): self.quick, self.good = [q for q in quick for _ in range(1 + twice)], good
    async def transcribe(self, pcm, rate): return NS(text=self.quick.pop(0))
    async def transcribe_final(self, pcm, rate): return NS(text=self.good)


async def follow(s, t, n):
    t.began()
    for i in range(n):
        for _ in range(2): t.partial(b"x"); await asyncio.sleep(0.005)  # each guess comes twice: only then it counts


def test_the_words_grow_in_the_field_and_only_the_wrong_end_is_replaced():
    async def steps(s, t):
        s.box, s.caret = "旧的话。", 4
        s.asr = Guess("让", "让 Cloud", "让 Cloud 和 area", good="让 Claude 和 Ariel 一起写。")
        await follow(s, t, 3); assert s.box == "旧的话。让 Cloud 和 area"
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.box == "旧的话。让 Claude 和 Ariel 一起写。"
    assert [b for b, _ in s.typed if b] == [len("oud 和 area")]


def test_a_guess_only_adds_to_what_stands_there():
    """What was misheard is put right once, in the pause: words that change back and forth seem to tremble."""
    async def steps(s, t):
        s.asr = Guess("打开 safari", "打开 sfari", "打开 Sfari 啊不对", good="打开 Safari 啊，不对。")
        await follow(s, t, 3); assert s.box == "打开 safari 啊不对" and not any(b for b, _ in s.typed)
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.box == "打开 Safari 啊，不对。" and sum(b > 0 for b, _ in s.typed) == 1


@pytest.mark.parametrize("live,text,now", [
    ("金天", "今天去公园", "金天去公园"), ("今天去公圆", "今天去公园散步", "今天去公圆散步"), ("That", "他说我们", "That"), ("That", "他说我们明天去", "他说我们明天去"),
    ("问一下", "或下", "问一下"), ("好", "好", "好"), ("那个那个", "那个", "那个那个"), ("打开 Crome", "打开 Chrome 看看", "打开 Crome 看看"),
    ("请看下", "请看这段代码然后下载", "请看下段代码然后下载")])
def test_how_it_grows(live, text, now):
    assert d._grown(live, text) == now


@pytest.mark.parametrize("live,text,more", [
    ("打开 Visual Studio Code 看日志", "打开 VS Code 看日志，再改代码", "，再改代码"), ("打开 VS Code 看日志", "打开 Visual Studio Code 看日志，再改代码", "，再改代码"),
    ("请问他", "请问她几点能到，然后告诉他。", "几点能到，然后告诉他。"), ("今天去公圆", "今天去公园", "")])
def test_what_comes_after_the_users_own_change_is_neither_lost_nor_doubled(live, text, more):
    """The good recogniser may write a name much shorter than the quick one, and a misheard character may come up again."""
    assert d._rest(live, text) == more


def test_text_after_the_caret_stays():
    async def steps(s, t):
        s.box, s.caret = "前面后面", 2
        s.asr = Guess("插一句", good="插一剧。"); await follow(s, t, 1); t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == "前面插一剧。后面"


@pytest.mark.parametrize("change", ["typed", "clicked"])
def test_the_users_own_hand_is_never_undone(change):
    async def steps(s, t):
        s.asr = Guess("先看看日志", "先看看日志再", good="先看一看日志，再改代码。")
        await follow(s, t, 1)
        for _ in range(100):  # on a busy Mac the guess stands there later
            if s.box: break
            await asyncio.sleep(0.01)
        assert s.box == "先看看日志"
        if change == "typed": s.box += "（重要）"; s.caret = len(s.box)
        else: s.caret = 0
        s.pressed = d.time.time() + 1
        for _ in range(2): t.partial(b"x"); await asyncio.sleep(0.01)
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert all(b == 0 for b, _ in s.typed)
    for kept in ("先看看日志", "（重要）") if change == "typed" else ("先看看日志",): assert kept in s.box
    assert "改代码。" in s.box  # and what was said is not lost


def test_the_key_that_ends_it_is_not_a_hand_in_the_field():
    async def steps(s, t):
        s.asr = Guess("问一下 Cloud", good="问一下 Claude。"); await follow(s, t, 1)
        s.vad.in_speech, s.vad.flush = True, lambda: [NS(kind="speech_end", pcm=b"x")]
        s.pressed = d.time.time(); t.key(False, "", "", nothing); await asyncio.sleep(0.03)
    assert run(steps)[0].box == "问一下 Claude。"


def test_a_noise_that_looked_like_a_word_goes_again():
    async def steps(s, t):
        s.asr = Guess("好的", good="嗯。"); await follow(s, t, 1); assert s.box == "好的"; t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == ""


def test_the_next_piece_waits_for_the_last_one_to_be_finished():
    class LLM:
        async def proofread(self, text, before, words): await asyncio.sleep(0.06); return text.replace("京东", "京都")

    async def steps(s, t):
        s.runtime.llm = LLM(); s.asr = Guess("去京东玩", "明天", "明天出发", good="去京东玩。")
        await follow(s, t, 1); t.ended(b"x"); await asyncio.sleep(0.045)
        t.began(); t.partial(b"x"); await asyncio.sleep(0.06); s.asr.good = "明天出发。"
        for _ in range(3): t.partial(b"x"); await asyncio.sleep(0.01)
        t.ended(b"x"); await asyncio.sleep(0.15)
    assert run(steps)[0].box == "去京都玩。明天出发。"


@pytest.mark.parametrize("live, text, rest", [
    ("先看看日志", "先看一看日志，再改代码。", "，再改代码。"), ("让 Cloud 和", "让 Claude 和 Ariel", " Ariel"), ("你好", "你好", ""), ("甲乙", "丙丁戊", "戊"),
])
def test_rest(live, text, rest): assert d._rest(live, text) == rest


def test_what_only_one_guess_says_is_not_written():
    async def steps(s, t):
        s.asr = Guess("把", "把字体", "把字调", "把字调大い", "把字调大一", "把字调大一点", "把字调大一点", good="把字调大一点。", twice=False)
        t.began(); seen = []
        for _ in range(7): t.partial(b"x"); await asyncio.sleep(0.005); seen.append(s.box)
        assert seen == ["", "", "把字", "把字调", "把字调大", "把字调大一", "把字调大一点"]
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.box == "把字调大一点。" and not any(b for b, _ in s.typed)


def test_not_half_an_english_word():
    async def steps(s, t):
        s.asr = Guess("让 Cl", "让 Claude", "让 Claude 写", good="让 Claude 写。", twice=False)
        t.began(); seen = []
        for _ in range(3): t.partial(b"x"); await asyncio.sleep(0.005); seen.append(s.box)
        assert seen == ["", "", "让 Claude"]  # one character alone is mostly noise
        t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == "让 Claude 写。"


def test_a_field_macos_does_not_show_gets_only_finished_words():
    async def steps(s, t):
        s.hidden = True; s.asr = Guess("让 Cloud", "让 Cloud 写", good="让 Claude 写。"); await follow(s, t, 2)
        assert s.box == ""
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.typed == [(0, "让 Claude 写。")] and not any(k == "live.transcript" for k, _ in s.out)  # nor beside the ball


def test_a_field_that_wakes_up_takes_the_words_from_then_on():
    """ChatGPT had been opened anew and said nothing of its field: for half an hour no word appeared before the end."""
    async def steps(s, t):
        s.hidden = True; s.asr = Guess("让 Cloud", "让 Cloud 写", "让 Cloud 写一封信", good="让 Claude 写一封信。"); await follow(s, t, 2)
        assert s.box == ""
        s.hidden = False; await follow(s, t, 1)
        assert s.box == "让 Cloud 写一封信"
        t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == "让 Claude 写一封信。"


def test_the_field_is_woken_when_the_dictation_begins(monkeypatch):
    """And when nothing helps, the user hears why the words come late, once."""
    woken = []
    monkeypatch.setattr(d.fields, "wake", lambda app, wanted: woken.append(app) or False)
    async def steps(s, t):
        t.key(False, "", "", nothing); await asyncio.sleep(0.02)
        t.key(True, "com.openai.codex", "Codex", nothing); await asyncio.sleep(0.02)
    s, _ = run(steps)
    assert woken == ["com.openai.codex"] * 2 and len(s.said()) == 1 and "读不到 Codex" in s.said()[0]


def test_a_field_that_answers_late_is_asked_again(monkeypatch):
    """Right after typing, the editor may still name the words as they were: the correction was given up for that."""
    late = []
    def before(app):
        late.append(1)
        return NOW[-1].box[:-1] if len(late) in (2, 3) else NOW[-1].box
    async def steps(s, t):
        monkeypatch.setattr(d.fields, "before_caret", before)
        s.asr = Guess("让 Cloud 写", good="让 Claude 写。"); await follow(s, t, 1)
        t.ended(b"x"); await asyncio.sleep(0.25)
    assert run(steps)[0].box == "让 Claude 写。" and len(late) >= 4


def test_the_letters_of_the_dictation_are_no_hand_of_the_users(monkeypatch):
    """macOS gives one time for everybody's keys. Ariel's own words passed for the user's, and a field that was a little late
    was given up at once: the correction was lost and the words stood beside the ball."""
    from skydive_agent.actions import hands
    late, real = [], Session.command
    async def command(s, item, timeout=0):
        s.pressed = time.time()  # what macOS says after it
        return await real(s, item, timeout)
    def before(app):
        late.append(1)
        return NOW[-1].box[:-1] if len(late) in (2, 3) else NOW[-1].box
    monkeypatch.setattr(Session, "command", command)
    for name, what in (("_tap", None), ("_over_at", 0.0), ("_typed_at", 0.0), ("_pressed_at", 0.0), ("last_press", LAST_PRESS)):
        monkeypatch.setattr(hands, name, what)
    monkeypatch.setattr(hands.mac, "user_acted_at", lambda: NOW[-1].pressed)
    monkeypatch.setattr(hands.mac, "clicked_at", lambda: 0.0)
    async def steps(s, t):
        monkeypatch.setattr(d.fields, "before_caret", before)
        s.asr = Guess("让 Cloud 写", good="让 Claude 写。"); await follow(s, t, 1)
        t.ended(b"x"); await asyncio.sleep(0.25)
    assert run(steps)[0].box == "让 Claude 写。" and len(late) >= 4


def test_a_text_the_user_has_marked_is_not_written_over(monkeypatch):
    """They mark the next paragraph while the last words are still on their way."""
    monkeypatch.setattr(d.fields, "over_a_marked_text", lambda app: NOW[-1].hidden)
    async def steps(s, t):
        s.asr = Guess("让他", good="让他明天来。"); await follow(s, t, 1); s.hidden = True
        t.ended(b"x"); await asyncio.sleep(0.4)
    s, t = run(steps)
    assert s.box == "让他" and t.on and len(s.said()) == 1 and "明天来" in s.said()[0]


def test_a_field_that_cannot_say_just_now_costs_no_correction(monkeypatch):
    """It changes between two questions: then the caret lies behind the end of the text."""
    asked = []
    def before(app):
        asked.append(1)
        return None if len(asked) in (2, 3) else NOW[-1].box
    async def steps(s, t):
        monkeypatch.setattr(d.fields, "before_caret", before)
        s.asr = Guess("让 Cloud", "让 Cloud 写", good="让 Claude 写。"); await follow(s, t, 2)
        t.ended(b"x"); await asyncio.sleep(0.25)
    assert run(steps)[0].box == "让 Claude 写。"


@pytest.mark.parametrize("when", ["the last words wait for a guess", "the field is read"])
def test_called_off_while_the_last_words_go_in(monkeypatch, when):
    slow = Session.command
    async def steps(s, t):
        s.box, s.caret = "以前的。", 4
        s.asr = Guess("让他", "让他明天", good="让他明天来。"); await follow(s, t, 1); await asyncio.sleep(0.02)
        async def command(item, timeout=0): await asyncio.sleep(0.1); return await slow(s, item, timeout)
        if when == "the field is read":
            monkeypatch.setattr(d.fields, "before_caret", lambda app: (time.sleep(0.05), NOW[-1].box)[1])
        else:
            s.command = command
        await follow(s, t, 1); t.ended(b"x"); await asyncio.sleep(0.06 if when == "the field is read" else 0.08)
        t.end(write=False); await asyncio.sleep(0.5)
    s, t = run(steps)
    assert s.box == "以前的。" and not t.on


def test_called_off_while_it_is_asked_what_is_marked(monkeypatch):
    """After the user's own change only the rest is added: not any more when they call it off in that moment."""
    async def steps(s, t):
        s.asr = Guess("让他", good="让他明天来。"); await follow(s, t, 1); await asyncio.sleep(0.02)
        s.box, s.caret, s.pressed = "让他！", 3, time.time()
        def asked(app): t.end(write=False); return False
        monkeypatch.setattr(d.fields, "over_a_marked_text", asked)
        t.ended(b"x"); await asyncio.sleep(0.3)
    s, t = run(steps)
    assert s.box == "让他！" and not t.on


def test_called_off_in_a_field_that_cannot_be_read_it_is_over_at_once():
    """Until then the key would only end it once more, and the next dictation never began."""
    async def steps(s, t):
        s.asr = Guess("让他", good="让他明天来。"); await follow(s, t, 1); await asyncio.sleep(0.02)
        s.hidden = True; t.end(write=False); await asyncio.sleep(0.06)
        assert [x["on"] for k, x in s.out if k == "dictation.state"] == [True, False]
    run(steps)


def test_the_last_correction_waits_for_a_field_that_cannot_say(monkeypatch):
    async def steps(s, t):
        s.asr = Guess("明天去", good="后天去。"); await follow(s, t, 1); await asyncio.sleep(0.02)
        s.hidden = True; t.ended(b"x"); await asyncio.sleep(0.25); s.hidden = False; await asyncio.sleep(0.4)
    assert run(steps)[0].box == "后天去。"


def test_sent_while_the_last_words_were_going_in():
    """Then no key of the user's is known: what stands in the field says it."""
    async def steps(s, t):
        s.asr = Guess("让他", "让他明天来", good="让他明天来。"); await follow(s, t, 1)
        s.box, s.caret = "", 0; await follow(s, t, 1); await asyncio.sleep(0.15)
        assert t.line.off and s.box == "明天来"  # only what was said after it, and nothing is taken back there
        t.ended(b"x"); await asyncio.sleep(0.1)
    s, _ = run(steps)
    assert s.box == "明天来" and not any(back for back, _ in s.typed)


def test_sent_in_the_middle_of_it_leaves_no_lone_full_stop():
    async def steps(s, t):
        s.asr = Guess("帮我看看日志", good="帮我看看日志。"); await follow(s, t, 1); assert s.box == "帮我看看日志"
        s.box, s.caret, s.pressed = "", 0, d.time.time() + 1  # Enter
        t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == ""


def test_a_failed_start_takes_no_words():
    """Whatever goes wrong while the running task is ended: the words are for Ariel again."""
    async def main():
        s = Session(); NOW.append(s); t = d.Dictation(s)

        async def fails(): raise RuntimeError("x")
        t.key(True, "com.openai.codex", "Codex", fails); assert t.takes_the_words
        await asyncio.sleep(0.01); assert not t.takes_the_words and not t.on
        assert [x["on"] for k, x in s.out if k == "dictation.state"] == [False]  # or the app would show it as on for ever
    asyncio.run(main())


def test_what_was_called_off_is_not_written_by_a_slow_proofreader():
    class LLM:
        async def proofread(self, text, before, words): await asyncio.sleep(0.05); return text

    async def steps(s, t):
        s.runtime.llm = LLM(); speak(t, "这一句不要了"); await asyncio.sleep(0.05)
        t.end(write=False); await asyncio.sleep(0.1)
    assert run(steps)[0].box == ""


def test_called_off_right_after_the_key():
    """⌘D, then at once Esc twice: the last words are still being proofread, and are not wanted any more."""
    class LLM:
        async def proofread(self, text, before, words): await asyncio.sleep(0.05); return text

    async def steps(s, t):
        s.runtime.llm = LLM(); s.asr = Guess("这一句不要了", good="这一句不要了。"); await follow(s, t, 1); assert s.box
        s.vad.in_speech, s.vad.flush = True, lambda: [NS(kind="speech_end", pcm=b"x")]
        t.key(False, "", "", nothing); await asyncio.sleep(0.02)
        t.end(write=False); await asyncio.sleep(0.1)
    s, _ = run(steps)
    assert s.box == "" and [x["on"] for k, x in s.out if k == "dictation.state"] == [True, False]


def test_an_ear_that_breaks_ends_nothing_and_is_told():
    async def steps(s, t):
        async def broken(pcm, rate): raise RuntimeError("no service")
        well, s.asr.transcribe_final = s.asr.transcribe_final, broken
        speak(t, "第一句。"); await asyncio.sleep(0.08); assert t.on and s.said()
        s.asr.transcribe_final = well; speak(t, "第二句。"); await asyncio.sleep(0.08); assert s.box == "第二句。"
        s.asr.transcribe_final = broken; speak(t, "第三句。"); t.key(False, "", "", nothing); await asyncio.sleep(0.05)
    s, _ = run(steps)
    assert [x["on"] for k, x in s.out if k == "dictation.state"] == [True, False] and len(s.said()) == 2


def test_another_field_that_ends_in_the_same_words_is_left_alone():
    async def steps(s, t):
        s.box, s.caret = "谢谢你。", 4
        s.asr = Guess("好的", good="好吧。"); await follow(s, t, 1); assert s.box == "谢谢你。好的"
        s.box, s.caret = "我自己写的：好的", 8  # the user has gone to another one
        t.ended(b"x"); await asyncio.sleep(0.08)
    s, _ = run(steps)
    assert s.box.startswith("我自己写的：好的") and all(b == 0 for b, _ in s.typed)


def test_called_off_while_the_field_is_read(monkeypatch):
    async def steps(s, t):
        s.asr = Guess("先写这个", good="先写那个。"); await follow(s, t, 1); assert s.box == "先写这个"
        import time

        def slowly(app):
            time.sleep(0.03)
            return s.box
        monkeypatch.setattr(d.fields, "before_caret", slowly)
        t.ended(b"x"); await asyncio.sleep(0.015)
        t.end(write=False)
        monkeypatch.setattr(d.fields, "before_caret", lambda app: s.box)
        await asyncio.sleep(0.1)
    assert run(steps)[0].box == ""


def test_after_a_line_break_a_guess_is_put_right_as_well():
    async def steps(s, t):
        s.box, s.caret = "第一段。\n", 5
        s.asr = Guess("先写这个话", good="先写那句话。"); await follow(s, t, 1); assert s.box == "第一段。\n先写这个话"
        t.ended(b"x"); await asyncio.sleep(0.08)
    assert run(steps)[0].box == "第一段。\n先写那句话。"
