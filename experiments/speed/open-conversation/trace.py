"""game.py with a clock on every stage between the screen changing and the click.

SRC=<checkout>/src SEED=8 python trace.py "玩这个反应速度测试" 6 60       with the program of 28 December 2026, which is not published
"""
import sys,os,time
from pathlib import Path
HERE=Path(__file__).resolve().parent; sys.path.insert(0,str(HERE.parents[2]/'bench/desktop')); from give_way import LOG
t0=time.time()  # IDLE
size=lambda: sum(1 for l in open(LOG,errors='ignore') if l.startswith(('[ASR timing]','[voice]','[FAST','[REFLECT')))
import subprocess,threading
def others():  # other tests on the same model
    out=subprocess.run(['ps','-axo','pid,command'],capture_output=True,text=True).stdout
    return any(('game.py' in l or 'work.py' in l) and 'python' in l and 'trace.py' not in l for l in out.splitlines())
n=size(); since=time.time()
while time.time()-since<20:
    time.sleep(1)
    if size()!=n or others(): n=size(); since=time.time()
    if time.time()-t0>float(os.environ.get('PATIENCE','45')): print('someone is using Ariel, not tested'); sys.exit()
START=n
SEEN=[0]
def _look():
    while True:
        SEEN[0]+=others(); time.sleep(2)
threading.Thread(target=_look,daemon=True).start()
src=open(HERE/'game.py').read()
hook='''
import time as _t, asyncio as _a
EV=[]
def _ev(k,**x): EV.append((_t.monotonic(),k,x))
from skydive_agent.llm import client as _C
from skydive_agent import local_prompt as _LP
_raw=U._stream_fast_action_raw
async def _timed(self,messages):
    _ev('ask'); first=True
    async for d in _raw(self,messages):
        if first: _ev('first'); first=False
        yield d
    u=self.last_usage or {}; _ev('answer',new=(u.get('prompt_tokens') or 0)-((u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0),prompt=u.get('prompt_tokens'))
U._stream_fast_action_raw=_timed
_push=RT.SkyDiveRuntime.push_live_stream_update
def _pushed(self,**k):
    if k.get('frame') is not None: _ev('arrived')
    return _push(self,**k)
RT.SkyDiveRuntime.push_live_stream_update=_pushed
_to=Game.to
def _shown(s,state):
    _ev('screen',state=state); _to(s,state)
Game.to=_shown
_click=Game.click
def _clicked(s): _ev('clicked'); _click(s)
Game.click=_clicked
'''
a="cfg=load_config('config.toml'); tmp="; assert src.count(a)==1; src=src.replace(a,hook+a)
a="            for x in ev['data']['cmds']:\n"; assert src.count(a)==1; src=src.replace(a,a+"                _ev('command',line=x['line'][:30])\n")
a="sys.stdout.flush(); os._exit(0)"; assert src.count(a)==1
src=src.replace(a,'''rows=[]
for i,(t,k,x) in enumerate(EV):
    if k=='screen' and x['state']=='green':
        r={}
        for u,kk,xx in EV[i+1:]:
            if kk=='screen': break
            if kk in ('arrived','ask','first','answer','command','clicked'): r.setdefault(kk,round((u-t)*1000))
            if kk=='answer' and 'new' not in r: r['new']=xx.get('new'); r['prompt']=xx.get('prompt')
        rows.append(r)
print('used by the real Ariel meanwhile:',size()-START+SEEN[0],'signs of use'); print('ms after green:'); [print('  ',r) for r in rows]
sys.stdout.flush(); os._exit(0)''')
sys.argv[0]='game.py'; exec(compile(src,'game','exec'))
