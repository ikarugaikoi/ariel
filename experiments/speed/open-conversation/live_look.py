"""One conversation that stays open while something goes on: every look adds only the new picture (our module).

The usual request re-reads what was said since the last cached point, 1,800-2,800 tokens for a 520-token picture.
Kept open like this, a look takes 0.20 s instead of 0.45 s. Idea from SkydiveLight (https://github.com/skydivelight/SkydiveLight, Apache-2.0), which feeds new
frames into a running request; Ariel's answers are ten tokens long, so there is nothing to interrupt.
"""
from __future__ import annotations

import base64
import io
import re
from typing import Any

EDGE = 960
MOST, KEEP = 24, 4  # looks held before the oldest are dropped, and how many stay


def small(image: dict[str, Any], edge: int = EDGE) -> dict[str, Any]:
    from PIL import Image
    with Image.open(io.BytesIO(base64.b64decode(image["image_url"]["url"].split(",", 1)[1]))) as im:
        if max(im.size) <= edge:
            return image
        k = edge / max(im.size)
        size = (round(im.width * k), round(im.height * k))
        im.draft("RGB", size)  # the JPEG decoder itself can halve it, in a third of the time
        out = io.BytesIO()
        im.convert("RGB").resize(size, Image.BILINEAR).save(out, "JPEG", quality=80)
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")}}


def speck(n: int) -> dict[str, Any]:
    """A picture too small to cost anything, different every time."""
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGB", (64, 64), (n % 256, n * 7 % 256, id(out) % 256)).save(out, "JPEG")
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode("ascii")}}


class LiveLook:
    def __init__(self) -> None:
        self.system: dict[str, Any] | None = None
        self.turns: list[dict[str, Any]] = []
        self.head = ""

    def look(self, system: dict[str, Any], text: str, image: dict[str, Any], last_reply: str) -> list[dict[str, Any]]:
        """The conversation with one more picture; words only when they say something new."""
        if self.turns and self.turns[-1]["role"] == "assistant" and last_reply and self.turns[-1]["content"] != last_reply:
            self.turns[-1] = {"role": "assistant", "content": last_reply}  # what was really done, e.g. a wait instead of an early click
        head = "\n".join(line for line in re.split(r"\n(?:Coordinates|Step|Previous action|Live stream updates)\b", text)[0].splitlines()
                         if not line.startswith(("Timestamp:", "[MODE:")))
        news = [] if head == self.head else [head + "\nEvery message that follows is the newest screenshot. Answer each one with exactly one command; wait 2500 while there is nothing to do yet.\nCoordinates: normalized 0..1000."]
        if refused := re.search(r"^Previous action: .*ERR\(.*$", text, re.M):
            news.append(refused[0][:300])
        self.head, self.system = head, system
        if len(self.turns) >= 3 * MOST:  # normally done during a wait, where it costs nobody any time
            self.trim()
        parts = [{"type": "text", "text": "[MODE: FAST_ACTION]\n" + "\n".join(news)}] if news else []
        self.turns.append({"role": "user", "content": [*parts, small(image)]})
        return [system, *self.turns]

    def instead(self, image: dict[str, Any]) -> list[dict[str, Any]]:
        """Put a newer picture in place of the one being looked at."""
        words = [p for p in self.turns[-1]["content"] if p.get("type") == "text"]
        self.turns[-1] = {"role": "user", "content": [*words, small(image)]}
        return [self.system, *self.turns]

    def answered(self, reply: str) -> None:
        self.turns.append({"role": "assistant", "content": reply.strip()})

    def trim_if_long(self) -> bool:
        if len(self.turns) < 2 * MOST:
            return False
        self.trim()
        return True

    def trim(self) -> None:
        """Forget the oldest looks but not the task."""
        first = self.turns[0]
        words = [p for p in first["content"] if p.get("type") == "text"]
        kept = self.turns[-2 * KEEP:]
        while kept and kept[0]["role"] != "user":
            kept = kept[1:]
        if kept and words and kept[0] is not first:
            kept[0] = dict(kept[0], content=[*words, *[p for p in kept[0]["content"] if p.get("type") != "text"]])
        self.turns = kept
