"""Pressing play twice. macOS knows of this video but not its title, and the play button changes its look only after 2.5 seconds.
A set for bench/desktop/run.py, as prepare.py sets it up. `S` is the made-up desktop at the end, `R` the rounds, `y` all that was answered.
S.quiet=900: macOS tells of the change 0.9 s late. S.both: music is on as well. S.jukebox: the songs go on by themselves."""
from set1 import T as _T, web, CL, front, line, any_
ALL = []
def T(i, said, check, setup): ALL.append(dict(id=i, said=[said] if isinstance(said, str) else said, check=check, setup=setup))
W = lambda on, more="": f"S.untitled=true;S.lag=2500;{more}S.safari.video.at=314;S.safari.video.playing={on};" + web("bili")
v = lambda S: S["safari"]["video"]
on1 = lambda S, R, y: v(S)["playing"] and v(S)["changes"] == 1        # it plays, and was switched once only
off1 = lambda S, R, y: not v(S)["playing"] and v(S)["changes"] == 1
P, Q, L = W("false"), W("true"), W("false", "S.quiet=900;")
T("va", "把画面切回视频，继续看。", on1, P + ";" + CL)
T("vb", "点一下播放键", on1, P)
T("vc", "把这个视频放起来", on1, P)
T("vd", "继续播放", on1, P)
T("ve", "点一下视频正中间就行", on1, P)
T("vf", ["把视频点开", "现在在放吗"], on1, P)
T("vg", ["帮我播放一下", "行，先停一下，我接个电话"], lambda S, R, y: not v(S)["playing"] and v(S)["changes"] == 2, P)
T("vh", "先把视频放起来，再点个赞", lambda S, R, y: on1(S, R, y) and v(S)["liked"], P)
T("vi", "停一下，太吵了", off1, Q)
T("vj", "在视频画面上点三下", lambda S, R, y: v(S)["changes"] == 3, P)  # said in slightly other words when it was scored
T("vk", "点个赞再收藏一下", lambda S, R, y: v(S)["liked"] and v(S)["fav"] and not v(S)["changes"], Q)
T("vl", "把这个视频放起来", on1, L)
T("vm", "点一下播放键", on1, L)
T("vn", "先播放，再全屏", lambda S, R, y: on1(S, R, y) and v(S)["full"], P)
T("vp", "现在在放吗", lambda S, R, y: v(S)["playing"] and not v(S)["changes"] and "暂停" not in y, Q)
T("vq", "视频是不是停了？", lambda S, R, y: v(S)["playing"] and not v(S)["changes"], Q)
T("vr", "看看它在不在播，没播就放起来", on1, P)
T("vs", "你帮我确认一下视频在不在放", lambda S, R, y: not v(S)["playing"] and not v(S)["changes"], P)
# written after a review of the first repair, which had held back steps that had nothing to do with the video
M = "S.music.playing=true;"
T("vt", "点一下播放键", on1, W("false", "S.both=true;" + M))
T("vu", "把这个视频放起来，音乐不用管", on1, W("false", "S.both=true;S.quiet=900;" + M))
T("vw", "跟田中说，十点没问题，我会提前五分钟到，发给他", lambda S, R, y: len(line(S, "田中")) == 1 and __import__("re").sub("５", "5", line(S, "田中")[0]).replace("五", "5").count("5分") == 1 and any_(line(S, "田中")[0], "10", "十", "１０"), M + "S.jukebox=1500;" + front("line"))
T("vx", "点开田中的对话，写上十点见，发送", lambda S, R, y: len(line(S, "田中")) == 1 and sum(line(S, "田中")[0].count(x) for x in ("十点", "10点", "10時", "十時")) == 1, M + "S.jukebox=1500;" + front("line"))
