"""prepare.py <empty folder>: a copy of bench/desktop in which the video behaves as it did on the real page: no title, a play button that
changes late, and macOS that tells late. Then, in that folder:
    python run.py try1 --set video_tasks --after --times 2 [--shard 0/2]        needs Google Chrome and the model server (docs/models.md)
SAY=1 prints into the logs what the model was told and what it thought."""
import shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[2]; TO = Path(sys.argv[1]).resolve()
shutil.copytree(ROOT / "bench/desktop", TO, dirs_exist_ok=True, ignore=shutil.ignore_patterns("runs", "retired", "__pycache__")); shutil.copy(HERE / "video_tasks.py", TO)


def change(name, *pairs):
    f = TO / name; s = f.read_text()
    for old, new in pairs:
        assert s.count(old) == 1, f"{name} has changed since: {old[:60]}"
        s = s.replace(old, new)
    f.write_text(s)


change("apps/desk.html",
       ("""0px;background:#e8a33d"></div><div class="ctl" """, """0px;background:#e8a33d"></div>${S.untitled&&!(v.iconp??v.playing)?'<div style="position:absolute;right:36px;bottom:76px;width:92px;height:68px;border-radius:16px;background:#0008;color:#fff;font-size:40px;display:grid;place-items:center">▶</div>':''}<div class="ctl" """),
       ("""aria-label="${v.icon??""", """aria-label="${S.untitled?'播放/暂停':v.icon??"""),
       ("""v.icon=v.playing?'播放':'暂停';draw();""", """v.icon=v.playing?'播放':'暂停';if(S.quiet){v.told=v.told??!v.playing;clearTimeout(window.vq);window.vq=setTimeout(()=>{delete v.told},S.quiet)}draw();"""),
       ("""delete v.icon;draw()},900)}""", """delete v.icon;draw()},S.lag||900)}"""))
change("world.py",
       ('Path(__file__).resolve().parents[2] / "src"', f"{str(ROOT / 'src')!r}"),
       ("    return media.Media(*v) if v else None\n", """    if v and PAGE.js("!!S.jukebox&&S.music.playing"): v[1] = PAGE.js("(()=>{S.jb0=S.jb0||Date.now();return S.music.ls[(S.music.i+Math.floor((Date.now()-S.jb0)/S.jukebox))%5][0]})()")  # songs go on by themselves
    if v and PAGE.js("!!S.both&&S.safari.video.changes>0"): v = ["com.apple.Safari", "", False]  # music is on too: macOS tells of what began last
    if v and v[0].endswith("Safari") and PAGE.js("!!S.untitled"):  # macOS knows of it, but not its title, and with S.quiet it is told late
        at, told, length = PAGE.js("(()=>{const v=S.safari.video;return [v.at,v.told??v.playing,EP[v.ep-1][1]]})()"); m, sec = length.split(":")[-2:]
        return media.Media(v[0], "", told, at, int(m) * 60 + int(sec))
    return media.Media(*v) if v else None
"""),
       ("S.safari.video.playing={str(on).lower()},S.safari.video.changes++,draw())", "S.safari.video.changes+=(S.safari.video.playing!={str(on).lower()}),S.safari.video.playing={str(on).lower()},draw())"),
       ("media.in_view = lambda m: PAGE.js(\"front_().bundle\") == m.app\n", """media.in_view = lambda m: PAGE.js("front_().bundle") == m.app and bool(m.title)
media.on_top = lambda: (PAGE.js("front_().bundle"), "")
media._name = lambda bundle: bundle.rsplit(".", 1)[-1]
"""))
with open(TO / "world.py", "a") as f: f.write('''

if os.environ.get("SAY"):
    _ask, _chat = FR.Brain.ask, LLM.chat

    async def _ask_said(self, turns, *a, **k):
        for _, what in turns[-1].results: print("   TOLD", str(what).replace("\\n", " / ")[:400])
        return await _ask(self, turns, *a, **k)

    async def _chat_said(self, *a, **k):
        out = await _chat(self, *a, **k)
        try: print("   THOUGHT", str(out["choices"][0]["message"].get("reasoning_content") or out["choices"][0]["message"].get("reasoning") or "").replace("\\n", " / ")[:900])
        except Exception: pass
        return out
    FR.Brain.ask, LLM.chat = _ask_said, _chat_said
''')
print("ready:", TO)
