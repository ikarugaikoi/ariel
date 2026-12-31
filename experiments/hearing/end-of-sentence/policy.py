"""policy.py [pauses in ms, comma separated]: how long the program waits after which words, and how often it would cut somebody off.
No model, no sound: `wait_ms` in src/skydive_agent/endpoint.py looks at the words only. The pauses are those INSIDE sentences, counted from the
moment the voice detector says "over" (after 320 ms of quiet). We used 23 real ones of one person; they are not here. The ones below are made up.
Every text is crossed with every pause; a sentence that ends in a whole command and yet goes on is possible, and counted on purpose."""
import sys
from pathlib import Path
from statistics import median, mean
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src")); sys.dont_write_bytecode = True
from skydive_agent.endpoint import wait_ms, incomplete
gaps = [int(x) for x in sys.argv[1].split(",")] if len(sys.argv) > 1 else [50, 100, 150, 200, 250, 300, 400, 500, 600, 700, 800, 900]
groups={
# a plain step
"direct":"双击收件箱|点一下下载记录|打开日历|把页面放大一点|切换到 Safari|请点击左侧个人资料|往下滚动一点|向上滑动|Click the overview tab|点一下搜索框|展开更多选项|按一下播放|点开蓝牙设置|打开系统设置|返回上一页|点一下 Improve this page",
# a step with consequences, or words to write
"careful":"按一下发送|点确认按钮|把这条留言删掉|删除上一个段落|同意|提交申请|请输入明早见|键入 Berlin|回车|可以|搜索明天的天气|在消息框里输入好的，先别发",
# a question or a free wish
"unknown":"你能看懂这张图吗|我想知道检查结果|把表格内容按日期排好|请概括下这段文字|这里显示了什么|帮我读一下右边这条消息",
# not finished
"fragment":"把这个|呃…|帮我在搜索框里输入|然后|在刚才那个对话框里面|我想让你帮我|把左边那一行|你先|请在地址栏里|点一下那个|你给我打开|帮我把选中的内容复制到|先选中然后|第一个不是|我说的是|点击右边的|切换到|嗯就是|不是这个，我是说|我我我|帮我帮我|那个那个|请点击一下|打开一下那个|帮我帮我就是|现在把这段文字|你你你|写一句|你把那个文件先|在备忘录里写上|搜一下|输一下|点击……然后呢|我要把|把这段呃|这个位置的那个|输入冒号|再帮我看看这个|click on the|could you please|switch to|and then|type in the|uh|我想问一下|点击第三个，呃|但是我希望你|就是那个|请先不要|我我想",
# sounds finished, but somebody may go on
"ambiguous":"点击工具栏|打开文件|向下滑|点击发送|把这句删掉|输入你好|切换到浏览器|点一下收藏|你能看到吗|我想要三份"
}
for g, items in groups.items():
    items = items.split('|')
    extra = [wait_ms(t, silence_ms=320) for t in items]
    print(g, len(items), 'quiet needed in all, ms: min/median/mean/max', *(round(f(extra) + 320) for f in (min, median, mean, max)))
    if g in ('fragment', 'ambiguous'):
        for name, holds in [('always 500 ms', [500] * len(items)), ('by the words', extra)]:
            print('   cut off,', name, sum(e <= gap for e in holds for gap in gaps), '/', len(items) * len(gaps))
