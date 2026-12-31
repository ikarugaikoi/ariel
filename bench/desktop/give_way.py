"""Tests make way for the user: as long as they speak to Ariel, or Ariel is at work, no test asks the model anything, and what is
being answered at that moment is taken back and asked again afterwards.

    import give_way; give_way.on()          every request to 127.0.0.1:8000 made with httpx from now on gives way
    await give_way.quiet()              for tests of other models: before each piece of work
    give_way.waited                     seconds waited so far; what was timed while this changed is not worth counting

It only reads Ariel's log, and needs nothing from Ariel. A film in the room does not count, only the user's own voice.
"""
import asyncio, os, re, threading, time

LOG = os.path.expanduser("~/Library/Logs/Skydive-Agent/brain.log")
REST = 5.0        # so long after Ariel's last sign of life
waited, _used, _speaking, _others, _started = 0.0, float("-inf"), float("-inf"), float("-inf"), False


def line(text: str, now: float) -> None:
    """One line of Ariel's log."""
    global _used, _speaking, _others
    if text.startswith("[VAD] speech_start"):
        _speaking = now
    elif text.startswith("[VAD] speech_end"):
        if not theirs(now): _used = max(_used, now)   # whose it was is said in a moment
        _speaking = float("-inf")
    elif text.startswith("[voice id]") and "mine=False" in text:
        _others, _used = now, now - REST              # as after any film: at once back to work
    elif re.match(r"\[(free|FAST|SAY|PRESS|voice\]|turn\]|GUARD)", text) and not text.startswith("[voice id"):
        _used = now


def theirs(now: float) -> bool: return now - _others < 60   # somebody else spoke last, a film for example


def in_use(now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    return now - _used < REST or now - _speaking < 30 and not theirs(now)


def _follow() -> None:
    f, left = None, b""
    while True:
        try:
            if f is None or os.stat(LOG).st_ino != os.fstat(f.fileno()).st_ino or os.stat(LOG).st_size < f.tell():
                first, f = f is None, open(LOG, "rb")
                if first: f.seek(0, 2)
            *whole, left = (left + f.read()).split(b"\n")
            for one in whole: line(one.decode("utf-8", "replace"), time.monotonic())
        except OSError: f = None
        time.sleep(.1)


def start() -> None:
    global _started
    if not _started: _started = True; threading.Thread(target=_follow, daemon=True).start()


async def quiet() -> None:
    global waited
    start(); began = time.monotonic()
    while in_use(): await asyncio.sleep(.1)
    if (gone := time.monotonic() - began) > .05: waited += gone


def on(host: str = "127.0.0.1:8000") -> None:
    import httpx
    start(); send = httpx.AsyncClient.send

    async def polite(self, request, **k):
        global waited
        if host not in str(request.url): return await send(self, request, **k)
        while True:
            await quiet(); began = time.monotonic(); job = asyncio.ensure_future(send(self, request, **k))
            try:
                while not job.done():
                    await asyncio.wait([job], timeout=.1)
                    if not job.done() and in_use(): break
            except asyncio.CancelledError: job.cancel(); raise
            if job.done(): return job.result()
            job.cancel(); await asyncio.gather(job, return_exceptions=True); waited += time.monotonic() - began
    httpx.AsyncClient.send = polite
