"""What must not change when the instructions get longer: stray remarks get no answer and are not sent, two plain orders, "go on playing" (v02 of set5), and w6b and w51 of set4. Each was run eight times."""
import set4, set5
from set1 import front, web
ALL = [t for t in set4.ALL if t["id"] in ("w6b", "w51")] + [t for t in set5.ALL if t["id"] == "v02"]
def T(id, said, check, setup=""): ALL.append(dict(id=id, said=[said], check=check, setup=setup, tag=""))
silent = lambda S, R, y: not y.strip() and not S["claude"]["sent"]  # noqa: E731
for k, w in enumerate(("那个杯子。", "三百多块钱。", "哎呀，掉了。", "他昨天就回去了吧。")): T(f"z{k}", w, silent, "open_('claude')")
T("y1", "往下翻", lambda S, R, y: (R[0]["steps"] or 0) > 1, web("news")); T("y2", "暂停", lambda S, R, y: not S["music"]["playing"], "S.music.playing=true;" + front("music"))
