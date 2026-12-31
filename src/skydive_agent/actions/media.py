"""What macOS itself knows about the video or song that is on: which app, its title, and whether it plays.

A picture cannot tell. The icon of the play button changes late and fades out, and a talk stands still for seconds. Once
Ariel started a video with her first click and stopped it with the next, three times running. "Play" and "pause" sent to
macOS are two different commands, so neither can undo the other. Read through osascript, because since macOS 15.4 only
Apple's own programs are told; it takes 0.05 s.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass

_SCRIPT = """
ObjC.import("Foundation");
$.NSBundle.bundleWithPath("/System/Library/PrivateFrameworks/MediaRemote.framework/").load;
ObjC.bindFunction("MRMediaRemoteSendCommand", ["bool", ["unsigned int", "id"]]);
const R = $.NSClassFromString("MRNowPlayingRequest");
function look() {
  try {
    const c = R.localNowPlayingPlayerPath.client;
    let app = null, title = "", at = 0, length = 0;
    try { app = ObjC.unwrap(c.parentApplicationBundleIdentifier) } catch (e) {}
    try { title = ObjC.unwrap(R.localNowPlayingItem.nowPlayingInfo.valueForKey("kMRMediaRemoteNowPlayingInfoTitle")) || "" } catch (e) {}
    try {
      const info = R.localNowPlayingItem.nowPlayingInfo;
      at = Number(ObjC.unwrap(info.valueForKey("kMRMediaRemoteNowPlayingInfoElapsedTime"))) || 0;
      length = Number(ObjC.unwrap(info.valueForKey("kMRMediaRemoteNowPlayingInfoDuration"))) || 0;
    } catch (e) {}
    app = app || ObjC.unwrap(c.bundleIdentifier);
    return app ? {app: app, title: title, playing: !!R.localIsPlaying, at: at, length: length} : null;
  } catch (e) { return null }
}
function run(argv) {
  let now = look();
  if (argv.length && now) {
    const want = argv[0] === "play";
    if (now.playing !== want) {
      $.MRMediaRemoteSendCommand(want ? 0 : 1, $());
      for (let n = 0; n < 15 && now && now.playing !== want; n++) { delay(0.06); now = look() }
    }
  }
  return JSON.stringify(now);
}
"""
_BROWSER = re.compile(r"safari|chrom|firefox|edge|brave|vivaldi|opera|arc|thorium|browser|orion|zen", re.I)


@dataclass(frozen=True)
class Media:
    app: str  # bundle identifier
    title: str
    playing: bool
    at: float = 0.0      # seconds: where it stands while it is paused
    length: float = 0.0


@dataclass(frozen=True)
class Heard:
    media: Media | None
    window: tuple[str, str] | None  # (app, title) of the one in front then: one without a title is known by it


def _ask(*words: str) -> Media | None:
    try:
        out = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", _SCRIPT, *words], capture_output=True, text=True, timeout=2.5).stdout
        found = json.loads(out)
        return Media(str(found["app"]), str(found["title"]), bool(found["playing"]), float(found.get("at") or 0), float(found.get("length") or 0)) if found else None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def look() -> Media | None:
    """The video or song that was on last. None: there is none, or macOS does not say."""
    return _ask()


def set_playing(on: bool) -> Media | None:
    """Plays or pauses it and returns how it is then. What already is as it should be is left alone."""
    return _ask("play" if on else "pause")


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", text).lower()


def same_page(media: Media, app: str, window_title: str) -> bool:
    """Is it what that window shows? A browser may have another video in another tab, so there the title has to fit too."""
    if media.app != app:
        return False
    if not _BROWSER.search(app):
        return True
    a, b = _plain(media.title), _plain(window_title)
    return bool(a and b) and (a[:16] in b or b[:16] in a)


def on_top() -> tuple[str, str] | None:
    """(app, title) of the topmost window of the display Ariel is looking at."""
    from . import mac, screens
    view, all_ = mac.read_view(), screens.displays()
    for pid, _, (x, y, w, h) in view.windows:
        if w < 200 or h < 150 or screens.current in all_ and screens.at(x + w / 2, y + h / 2, all_) != screens.current:
            continue
        title = view.title if pid == view.front else mac.snapshot(pid, background=True).title
        return mac.bundle(pid), title
    return None


def heard() -> Heard:
    """What is on now, and before which window."""
    from . import mac
    on = look()
    try:
        top = on_top() if on is not None else None
    except Exception:
        top = None
    return Heard(on, (top[0], mac.steady(top[1])) if top else None)


def in_view(media: Media) -> bool:
    """Is it in that window?"""
    top = on_top()
    return top is not None and same_page(media, *top)


def where(m: Media) -> str:
    """Which app it is in, when that one is not in front: “切回视频” started the video behind another window."""
    try:
        if not m.app or in_view(m):
            return ""
        if not m.title and (top := on_top()) is not None and top[0] == m.app:  # Bilibili in Safari, any tab of it could be meant
            return f"，在 {_name(m.app)} 里，没报标题，不知道是不是眼前这个" + (f"（大约停在 {_clock(m.at)}，全长 {_clock(round(m.length))}）" if m.length and not m.playing else "")
        return f"，在 {_name(m.app)} 里，它现在不在最前面（用户想看它的话，用 open_app 切过去）"
    except Exception:
        return ""


def _clock(seconds: float) -> str:
    """As players write it: 05:14, 1:02:03."""
    m, s = divmod(int(seconds), 60)
    return f"{m:02}:{s:02}" if m < 60 else f"{m // 60}:{m % 60:02}:{s:02}"


def news(was: Media | None, now: Media | None, front: str = "") -> tuple[str, bool]:
    """(what is new in the app in front, whether it has begun or stopped there). Only the fact: songs go on by themselves, users press
    keys, and nobody says whether a click did it. Of the music behind it nothing: "对了，刚才音乐好像自动开始播了", it told the user."""
    plays, played = now is not None and now.playing, was is not None and was.playing
    same = was is not None and now is not None and was.app == now.app
    began = plays and (not played or not same or bool(was.title and now.title and was.title != now.title))
    if not (began or played and not plays and same) or now.app != front:
        return "", False
    title, here = f"“{now.title[:60]}”" if now.title else "视频", not (plays and played and same)
    return f"macOS 说：{_name(now.app)} 里的{title}{'开始播放了' if plays else '暂停了'}。{'截图上的播放键变得慢，别因为它没变就再点。' if here else ''}", here


def says(m: Media) -> str:
    title = f"“{m.title[:60]}”" if m.title else ""
    return f"macOS 说：现在{'正在播放' if m.playing else '暂停着'}{title}。以这句为准，截图上的播放键变得慢。"


def _name(bundle: str) -> str:
    from AppKit import NSFileManager, NSWorkspace
    url = NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(bundle)
    return str(NSFileManager.defaultManager().displayNameAtPath_(url.path())).removesuffix(".app") if url is not None else bundle


def volume(to: float | None = None, by: float | None = None, mute: bool | None = None) -> tuple[int, int, bool] | None:
    """Set the volume of the Mac (0..100): (before, after, muted) as macOS reports it. None: it could not be reached."""
    def ask(script: str) -> str:
        return subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, text=True, timeout=4).stdout.strip()

    def now() -> tuple[int, bool]:
        level, muted = ask('set v to get volume settings\nreturn (output volume of v as text) & " " & (output muted of v as text)').split()
        return int(level), muted == "true"
    try:
        before, _ = now()
        if mute is not None:
            ask(f"set volume {'with' if mute else 'without'} output muted")
        goal = to if to is not None else before + by if by is not None else None
        if goal is not None:
            ask(f"set volume output volume {max(0, min(100, round(goal)))}")
            if mute is None and goal > 0:
                ask("set volume without output muted")
        after, muted = now()
        return before, after, muted
    except Exception:  # a display without a volume of its own says "missing value"
        return None
