"""An explicit typed request is required before predicting a click."""
import re
from time import monotonic
from client import fn, jpg, decide

PROMPT = ('你在替用户操作电脑，画面就是现在的屏幕。用户有时说话，有时打字。用户要你点什么，'
          '就看清楚它在画面的哪里，用 click 点它，只点一次，不要说话。'
          '画面上有几处相像的字时，先核对整行，选跟用户说的完全一样的那一处。')
TOOLS = [fn('click', '点屏幕上的一个地方',
            point={'type':'string','description':'它正中间的位置，写成 x,y，各是 0 到 1000 的整数，例如 512,300'})]


def parse(call, size):
    if call.get('name') != 'click':
        return None,None
    value = str((call.get('arguments') or {}).get('point',''))
    value=value.strip()
    if (value[:1],value[-1:]) in [('(',')'),('[',']'),('（','）')]:
        value=value[1:-1]
    m = re.fullmatch(r'\s*([0-9]{1,4})\s*[,，]\s*([0-9]{1,4})\s*',value)
    if not m or max(map(int,m.groups()))>1000:
        return None,None
    return tuple(min(limit-1, int(n)*limit/1000) for n,limit in zip(m.groups(),size))


async def locate(path, text, slices=9):
    picture,size = jpg(path)
    call,result = await decide(picture,slices,f'用户打字说：点一下“{text}”。',PROMPT,TOOLS)
    return parse(call,size), result


async def predict(path,text,mode='model'):
    if not text.strip():
        return dict(x=None,y=None,ms=[],error='empty_target'), {}
    (x,y),state = await locate(path,text)
    return dict(x=x,y=y,ms=state['ms'],error=None if x is not None else 'no_valid_point'), state
