"""The model has the whole conversation, the screen and what really came of each step, and decides by itself.

The user: "基本上就让他自主决定，然后只给他加一些非常危险的死限制，用黑名单而不是白名单". Before this every sentence was sorted
into one of ten kinds, a form was filled in, and rules threw the answer away when it did not fit: with a good answer from the
model in hand, "你问他是怎么回事吧" was typed as it had been said. What stays fixed is in `guard.danger` (money, deleting for
good, passwords, sending to people unasked, shutting down) and the truth: each step reports what macOS says about it.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from ..actions import commands, fields, guard, mac, screens
from ..local_words import also_called
from ..sending import speaks_of_sending, surely
from . import frames
from .ahead import Ahead, Look, Thought, same_chat, view
from .brain import PASS_ON, Brain, Turn
from .steps import NOT_YET, Again, Failed, Steps, same_deed, same_step

if TYPE_CHECKING:
    from .runtime import Runtime

_TURNS_THE_SCREEN = ("open_app", "open_url", "look_at_screen", "scroll")  # after these the places in the picture are no longer right


class FreeAgent(Steps):
    MOST = 200_000   # so long may the talk get, in tokens, many hundred sentences; past that the older half goes at once. One at a time would
                     # change its beginning with every sentence, and the model would have to read all of it again. It used to be 24 requests:
                     # of what needed something from before, 53 of 100 came out right after that, against 81 now, no slower
    MOST_CLAUDE = 90_000  # Haiku costs five times as much for each token from 100,000 on
    STEPS = 30       # answers of the model for one request; the last one must not ask for anything more
    A_YES_S = 180    # so long a question stays open

    def __init__(self, rt: "Runtime"):
        super().__init__(rt, Brain(rt.llm))
        self.turns: list[Turn] = []
        self.told_at, self.last_told = 0.0, ""
        self.told_over: Any = None  # what was in front then
        self.ahead: Ahead | None = None
        self.first: Thought | None = None  # the thought this request begins with, until it is answered

    # ---------------------------------------------------------------- what is remembered
    def joined(self, said: str, frame: Any, note: str) -> tuple[list[Turn], bool]:
        """What went before stays as words. Old screenshots go, and so does what the screen was like then: it is no longer so."""
        turns = []
        for t in self.turns:
            t = replace(t, image=None, raw=None, small=None)
            if t.role == "tool":
                t.results = [(i, came.split("\n", 1)[0][:200]) for i, came in t.results]
            elif t.role == "user":
                t.text = t.text[max(0, t.text.find("用户说：")):].removesuffix(PASS_ON)
            turns.append(t)
        if turns and turns[-1].role == "assistant" and turns[-1].calls:
            turns.append(cut_off(turns[-1], []))
        if turns and turns[-1].role in ("tool", "user"):
            turns.append(Turn("assistant", "（被用户打断）"))
        starts = [n for n, t in enumerate(turns) if t.role == "user"]
        if shorter := self.brain.size > (self.MOST_CLAUDE if self.brain.claude else self.MOST) and len(starts) > 1:
            del turns[:starts[len(starts) // 2]]
        turns.append(Turn("user", f"{note}用户说：{said}{PASS_ON if '你' in said else ''}", image=frame.jpeg_bytes if frame else None, size=(frame.width, frame.height) if frame else (1920, 1080)))
        return turns, shorter

    def _go_on(self, said: str, frame: Any, note: str) -> None:
        self.turns, shorter = self.joined(said, frame, note)
        if shorter:
            self.brain.size = 0  # not known before the next answer

    def heard(self, said: str, did: str) -> None:
        """Something was done without asking the model ("暂停"): it has to know. And a "可以" after it is about this."""
        self.not_ready()
        self._go_on(said, None, "")
        self.turns.append(Turn("assistant", did))
        self.told_at, self.last_told = time.monotonic(), did

    async def delivered(self) -> None:
        """The user has the answer, or the question, only now: what they began to say before is no yes to it."""
        self.told_at = time.monotonic()
        if self.asked is not None:
            self.asked = self.asked[0], self.told_at, self.asked[2]
        self.told_over = await asyncio.to_thread(view) if speaks_of_sending(self.last_told) else None

    def offers_to_send(self) -> bool:
        """ "写好了，还没发": a "可以" would send it."""
        return self.told_over is not None and time.monotonic() - self.told_at < self.A_YES_S

    def _still_there(self, now: Any) -> bool:
        """The keyboard may have left the box, but not gone into another one."""
        return same_chat(self.told_over, now) and now.field in (None, self.told_over.field)

    def open_question(self) -> str | None:
        """What an answer as short as "可以" or "发吧" would be about: without this it passes for a noise."""
        if self.asked is not None and time.monotonic() - self.asked[1] < self.A_YES_S:
            return self.asked[0].about
        last = self.turns[-1] if self.turns else None
        if last is not None and last.role == "assistant" and not last.calls and time.monotonic() - self.told_at < 60 and re.search(r"[?？吗]|要.{0,12}(?:说一声|告诉我|跟我说)", last.text[-40:]):
            return "send" if speaks_of_sending(last.text[-40:]) else "front"
        return None

    def forget(self) -> None:
        """Another model, and not the user's own: what was said up to now is not told to it."""
        self.drop()
        self.turns, self.news, self.brain.size = [], [], 0

    def drop(self) -> None:
        """Called off, by a word or a key: a "可以" about something else, a minute later, must not bring it back."""
        self.asked, self.told_at, self.told_over = None, 0.0, None
        self.not_ready()

    # ---------------------------------------------------------------- what is so
    def _state(self) -> str:
        """What macOS says about the place: a picture does not show a thin line in a field."""
        try:
            now = mac.read_view()
        except Exception as exc:
            print(f"[free] nothing known about the place ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
            return ""
        out = []
        if now.front:
            side = screens.elsewhere() if self.rt.look_at is not None else ""
            out.append(f"最前面：{mac.app_name(now.front) or '？'}" + (f"，窗口“{now.title[:80]}”" if now.title else "")
                       + (f"（它在{side}那块屏幕上，这张截图里没有它。要动它，先 look_at_screen {side}）" if side else ""))
        if now.field is None:
            out.append("光标不在输入框里。")
        else:
            text = now.draft
            out.append("光标在一个输入框里，" + ("里面看不到文字。" if text is None else f"框里现在写着：“{text[:800]}”" if text.strip() else "框是空的。"))
            if at := fields.where_caret(now.field, text):
                out.append(at)
        return "；".join(out)

    async def look(self, frame: Any) -> Look:
        """What macOS says goes with this picture."""
        several = self.rt.look_at is not None
        if several and isinstance(shown := getattr(frame, "display_id", None), int) and shown > 0:
            screens.current = shown  # right after a start no picture has come by itself yet
        apps = [f"{a}（也叫 {'、'.join(more)}）" if (more := also_called(a)) else a for a in await asyncio.to_thread(mac.running_apps)]
        place = ((await asyncio.to_thread(self._state)) + (f"；开着的应用：{'、'.join(apps)}" if apps else "")
                 + (f"；截图只是一块屏幕，{rest}" if several and (rest := await asyncio.to_thread(screens.others)) else "") + "\n")
        return Look(frame, place, await asyncio.to_thread(view), getattr(frame, "ts", 0.0))

    # ---------------------------------------------------------------- while the user is still speaking
    def get_ready(self, said: str = "") -> None:
        """Called when the user begins to speak, and with the words each time they pause. The answer is used only if these are
        the words in the end; until then it is thought about and nothing else."""
        if self.asked is not None or self.rt.eyes.fresh is None or not self.brain.at_home:
            return  # what a yes is about is known already; and half sentences go to no service that is not the user's own
        if self.ahead is None or not self.ahead.of_now() or not said and time.monotonic() - self.ahead.since > 8:
            self.not_ready()
            self.ahead = Ahead(self)
        self.ahead.words(said)

    def not_ready(self) -> None:
        """It was a noise, or somebody else, or it needs no answer."""
        on, self.ahead = self.ahead, None
        if on is not None:
            on.end()

    # ---------------------------------------------------------------- one request
    async def run(self, said: str, source: str = "voice") -> tuple[str, str, int]:
        """(how it ended, what the user is told, how many answers it took)"""
        try:
            return await self._run(said, source == "voice" and not self.rt.voice_known)
        finally:
            for left in (self.first and self.first.task, self.aimed and self.aimed.task, self.order):
                if left is not None:
                    left.cancel()
            self.first = self.aimed = self.order = None

    async def _start(self, said: str, doubted: bool) -> bool | Failed:
        """What was agreed to, the picture, and what macOS says about it: the turn of the user. False: there is no picture."""
        rt, waiting = self.rt, self.asked
        self.order = asyncio.create_task(self.brain.told_to_send(said)) if surely(said) is None else None
        meant = lambda at: at < rt.said_at and time.monotonic() - at < self.A_YES_S  # noqa: E731  # "好的" that was begun before the question is no answer to it
        self.begin(said)
        guard.doubt_voice(doubted)
        yes = lambda kind: not doubted and guard.agrees(kind, said)  # noqa: E731  # a noise agrees to nothing
        if self.offers_to_send() and meant(self.told_at) and yes("send") and self._still_there(await asyncio.to_thread(view)):
            guard.allow_sending()  # "写好了，没发" — "可以": what stands in that very box, also when the user has changed it
        if waiting is not None and meant(waiting[1]) and yes(waiting[0].about):
            sent = rt.dispatched_at
            try:
                cmd = waiting[2]
                if isinstance(cmd, commands.Command) and cmd not in commands.known():
                    return Failed("命令表变了，没有执行。请重新说一次。")
                note = await self._as_agreed(waiting[0], cmd)
                if again := guard.held():  # the key would now buy something else
                    self.asked = again, NOT_YET, cmd
                    return True
                self.news.append(note)
            except asyncio.CancelledError:  # "可以……买吧": the rest of it comes before the step went out, and is a yes too
                if rt.dispatched_at == sent:
                    self.asked = waiting
                raise
        eyes = rt.eyes
        taken = await eyes.pull()
        frame = eyes.keep(taken, "initial") if taken is not None else await eyes.last("initial")
        if frame is None:
            return False
        now = await self.look(frame)
        ahead, self.ahead = self.ahead, None
        picture, self.first = await ahead.take(said, "".join(self.news), now, taken is not None) if ahead is not None else (frame, None)
        self._go_on(said, picture, "".join(self.news) + now.place)
        self.news = []  # not before: the user may have spoken on meanwhile
        if self.first is not None:
            self.pictured = self.first.looked.result().at
        return True

    async def _as_agreed(self, held: guard.Held, cmd: Any) -> str:
        """The user has said yes: at once, not after another look. The guard checks that the very same thing is there still."""
        if isinstance(cmd, commands.Command):
            return f"（他同意了：{held.question}{(await self.execute(0, cmd))[0]}）"
        guard.grant(held)
        result = await self._carry_out(0, cmd)
        if not result.ok:
            guard.no_longer_expected()
            return f"（他同意了你刚才问的那一步：{held.question} 但现在做不成：{result.error}。重新找到它再做。）"
        there, _ = guard.hit()
        await asyncio.sleep(0.35)
        return f"（他同意了：{held.question} 这一步已经做了{f'，点到的是{there}' if there else ''}，不用再做。）"

    async def _answer(self) -> Turn:
        if self.aimed is not None:  # its picture is of the step before
            self.aimed.task.cancel()
        thought, self.aimed, self.first = self.first, None, None
        if thought is not None:
            try:
                reply = await asyncio.shield(thought.reply)
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():  # it is this request that was stopped
                    thought.task.cancel()
                    raise
            else:
                # Now it is known where it wants to click. There even what moves all the time must be as it was.
                aims, now = thought.aims_at(), self.rt.eyes.latest
                if aims is None or await asyncio.to_thread(frames.same_spot, thought.looked.result().frame.jpeg_bytes, now.jpeg_bytes, *aims[1:]):
                    self.brain.size, self.brain.usage, self.aimed = thought.brain.size, [*self.brain.usage, *thought.brain.usage], thought
                    return reply
                print("[free ahead] something changed where it wants to click: asked again", flush=True)
                self.turns[-1] = replace(self.turns[-1], image=now.jpeg_bytes, small=None)
            thought.task.cancel()
        return await self.brain.ask(self.turns)  # nothing was thought ahead, or it came to nothing

    async def _run(self, said: str, doubted: bool) -> tuple[str, str, int]:
        rt = self.rt
        await rt.emit("task.started", goal=said)
        started = await self._start(said, doubted)
        if isinstance(started, Failed):
            return "error", str(started), 0
        if self.asked is not None:
            self.heard(said, self.asked[0].question)
            return "completed", self.last_told, 0
        if not started:
            return "error", "我现在看不到屏幕，没法做。看一下“录屏”权限是不是开着。", 0
        seen, told, status, step = self.turns[-1], "", "completed", 0
        again = Repeats()
        blank = 0
        while step < self.STEPS:
            step += 1
            began = time.monotonic()
            self.brain.brief = blank > 0 and self.turns[-1].role == "user"
            try:
                reply = await self._answer()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                print(f"[free] {type(exc).__name__}: {str(exc)[:300]}", flush=True)
                told, status = self.brain.trouble(exc), "error"
                self.turns.append(Turn("assistant", told))
                break
            print(f"[free {step}] {time.monotonic() - began:.2f}s {[(c['name'], c['args']) for c in reply.calls]} {reply.text[:120]!r}", flush=True)
            self.turns.append(reply)
            if not reply.calls and not reply.text and blank < 2:  # it thought until there was no room left, and neither did nor said anything
                blank += 1
                self.turns[-1] = Turn("assistant", "（没有给出动作，也没有回答）")
                self.turns.append(Turn("user", "（用户还在等。别再多想：接着做下一步，或者用一句话说明做到哪里了。）"))
                continue
            if not reply.calls:
                told = reply.text or "刚才没想出来，你再说一遍？"
                if not reply.text:  # a service refuses every later question when there is an empty answer in the talk
                    self.turns[-1] = Turn("assistant", told)
                break
            if step == self.STEPS or again.useless >= 3:
                break
            asked = time.monotonic()
            answer, new, before, since = await self._steps(step, reply, seen, again)
            done = time.monotonic()
            if self.taken or self.unsent:
                words = said.strip("。.，,！!？? ")
                told = "你自己来了，我停手。要我接着做，跟我说“继续”。" if self.taken else f"听到一声“{words}”，没认准是不是你，所以没发。要发就说长一点，比如“跟他说{words}”。"
                status = "stopped"
                self.turns += [answer, Turn("assistant", told)]
                break
            if self.asked is not None:  # asked in so many words, by the program: a "可以" to another question must not pay
                told = self.asked[0].question
                self.turns += [answer, Turn("assistant", told)]
                break
            try:
                if since and await self._look_again(step, reply, answer, new, before, since, again):
                    seen = answer
                looked = time.monotonic()
                place = await asyncio.to_thread(self._state)
            except asyncio.CancelledError:  # the user speaks on: what was done was done
                self.turns.append(answer)
                raise
            print(f"[free time {step}] thought {asked - began:.2f} did {done - asked:.2f} waited {looked - done:.2f} read {time.monotonic() - looked:.2f}", flush=True)
            end = "\n到此为止，不能再用工具了。用一两句话如实告诉用户：做成了什么，什么没做成，卡在哪里。" if step == self.STEPS - 1 or again.useless >= 3 else ""
            last, what = answer.results[-1]
            answer.results[-1] = (last, f"{what}\n{place}{end}")
            self.turns.append(answer)
        if self.turns[-1].calls:  # it went on calling after it was told to stop
            self.turns[-1].calls, status = [], "max_steps"
            told = self.turns[-1].text = self.turns[-1].text or "这件事我没做完，卡住了。你看一眼。"
        elif again.useless >= 3 or step >= self.STEPS:
            status = "max_steps"
        self.told_at, self.last_told = time.monotonic(), told
        if not re.search(r"\w", told) or re.match(r"(?:…|\.\.\.)", told):  # not meant for it: nothing is said, also no word about why
            told = ""
        return status, told, step

    async def _steps(self, step: int, reply: Turn, seen: Turn, again: "Repeats") -> tuple[Turn, list[str], Any, float]:
        """All that the model has asked for in one breath: (what came of it, which steps were new ones, the picture before the last of
        them, since when the screen may look different or 0)."""
        rt, results, changed, new, turned, shown = self.rt, [], False, [], False, screens.current
        before, since = rt.eyes.latest, time.time()
        try:
            for n, c in enumerate(reply.calls):
                print(f"[free step {step}] {c['name']} {json.dumps(c['args'], ensure_ascii=False)[:300]}", flush=True)
                if not (results and c["name"] == "wait"):  # what it waits for may come from the click just before
                    rt.dispatched_at = None
                before, since = rt.eyes.latest, time.time()
                if results and isinstance(results[-1][1], Failed):
                    results.append((c["id"], Failed("前一步没有做成，所以这一步没有做。")))
                    continue
                if results and (turned or screens.current != shown) and any(k in c["args"] for k in ("x", "x1")):
                    results.append((c["id"], Failed("屏幕已经换了样子，照旧截图定的位置不能用了，所以没有点。看新的截图再来。")))
                    continue
                turned |= c["name"] in _TURNS_THE_SCREEN or c["name"] == "key" and re.search(r"cmd|ctrl|command|control", str(c["args"].get("keys") or ""), re.I) is not None
                if why := again.refuses(c):
                    what, moved = Failed(why), False
                else:
                    self.in_a_row = n > 0
                    what, moved = await self.do(step, c["name"], c["args"], seen)
                    if not isinstance(what, Again) and not (c["name"] == "wait" and what.startswith("等到了")):  # what it waited for did come: the next round is no repetition
                        new.append(same_step(c))
                    if self.asked is None and not self.taken and not self.unsent:
                        what = again.note(c, what)
                changed |= moved
                results.append((c["id"], what))
                if self.asked is not None or self.taken or self.unsent:
                    results += [(x["id"], "用户自己动手了，没有做。" if self.taken else "没有做。" if self.unsent else "前一步在等用户同意，没有做。") for x in reply.calls[n + 1:]]
                    break
                if moved and c is not reply.calls[-1]:
                    await asyncio.sleep(0.15)
        except asyncio.CancelledError:
            self.turns.append(cut_off(reply, results))
            raise
        return Turn("tool", results=results), new, before, (rt.dispatched_at or since) if changed else 0.0

    async def _look_again(self, step: int, reply: Turn, answer: Turn, new: list[str], before: Any, since: float, again: "Repeats") -> bool:
        """The screen after these steps goes with the answer to the model."""
        eyes, last, shot = self.rt.eyes, reply.calls[-1]["name"], None
        if before is not None and last != "look_at_screen":
            shot = await eyes.answered(before, f"after_step_{step}", 0.7 if last in ("click", "open_app", "open_url") else 0.35, since=since)
        shot = shot or await eyes.after(f"after_step_{step}")
        if shot is None:
            return False
        self.pictured = shot.ts
        answer.image, answer.size = shot.jpeg_bytes, (shot.width, shot.height)
        hearing = asyncio.create_task(self._hear()) if self.played is not None else None
        still = new and before is not None and before.width == shot.width and before.display_id == shot.display_id and await asyncio.to_thread(frames.nothing_new, before.jpeg_bytes, shot.jpeg_bytes)
        news, here = await self._plays(await hearing) if hearing is not None else ("", False)
        i, what = answer.results[-1]
        if still and not here and last not in ("play_video", "run_command"):  # what macOS says of it counts, and a command shows nothing
            self.still = True
            if not isinstance(what, Failed):  # Safari's shortcut in another browser: nothing happened, and it was reported as done
                news = "（屏幕上什么都没有变。）" + news
        answer.results[-1] = (i, type(what)(what + news))
        again.looked(new, await asyncio.to_thread(frames.small, shot.jpeg_bytes))
        return True


def cut_off(reply: Turn, results: list[tuple[str, str]]) -> Turn:
    """The user spoke on in the middle of these steps: what has come of them so far, and that the rest was not done."""
    left = lambda c: "用户打断了，这一步没有做完。" if c["name"] != "run_command" else "用户打断了。后面没说已经执行了，就是没有执行。"  # noqa: E731
    return Turn("tool", results=[*results, *((c["id"], left(c)) for c in reply.calls[len(results):])])


class Repeats:
    """What has been tried in this request and how it went: the same thing over and over is stopped."""

    def __init__(self) -> None:
        self.came: dict[str, list[Any]] = {}     # a step -> how the screen looked after it, each time
        self.failed: dict[str, list[str]] = {}   # a step -> why it did not come off, each time since it last did
        self.useless = 0                         # from 3 on it is over

    def refuses(self, c: dict[str, Any]) -> str | None:
        looks, fails, limit = self.came.get(same_step(c), []), self.failed.get(same_deed(c), []), 2 if c["name"] in ("click", "drag", "type", "open_app", "open_url") else 4
        if len(fails) >= 2 and fails[-1] == fails[-2]:
            # a live desktop never looks the same twice, so the pictures did not show it: click, type, click, type, twelve steps
            print(f"[free again] {same_deed(c)[:80]!r} failed twice: {fails[-1][:80]}", flush=True)
            self.useless = max(self.useless + 1, 3)
            return "没有做：这一步连着两次都是同一个样子没做成，再做也一样。"
        if len(looks) >= limit and all(frames.alike(looks[-1], one) for one in looks[-limit:-1]):
            # it opened the same dead menu 25 times, and marked two files in turn 15 times
            self.useless += 1
            return f"没有做：这一步已经做过 {len(looks)} 次，每次屏幕都停在同一个样子，再做也一样。换一个不同的办法；没有别的办法，就停下来，如实告诉用户卡在哪里。"
        return None

    def note(self, c: dict[str, Any], what: str) -> str:
        fails = self.failed.setdefault(same_deed(c), [])
        if not isinstance(what, Failed):
            fails.clear()
        elif c["name"] != "wait" and not isinstance(what, Again):  # that something takes long, or was only asked about, is no failure of Ariel's
            fails.append(what.split("没有做成：")[-1])
            if len(fails) >= 2 and fails[-1] == fails[-2]:
                return Failed(what + "（连着两次都这样了，不要再照做。换一个不同的办法；没有别的办法，就停下来，如实告诉用户卡在哪里。）")
        return what

    def looked(self, steps: list[str], screen: Any) -> None:
        for one in steps:
            self.came.setdefault(one, []).append(screen)
