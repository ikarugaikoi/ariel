"""The reaction test, played by the real model and the real program against a made-up page. Nothing on the Mac is touched."""
# Needs the program of 28 December 2026, which is not published. It was run so: SKYDIVE_ALLOWED_HOSTS=testserver python <here>/game.py "玩这个反应速度测试" 5 42   (WRONG=3 forces three early clicks)
import io,json,os,random,statistics as st,sys,tempfile,threading,time
sys.path.insert(0,__import__('os').environ.get('SRC','src')); sys.path.insert(0,'.')
from PIL import Image,ImageDraw,ImageFont
from starlette.testclient import TestClient
from skydive_agent.actions import local_guard as g, screens
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.server import create_app
from skydive_agent.api.skydive_session import MEDIA_HEADER
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import load_config
from skydive_agent.context.history_store import HistoryStore
said=sys.argv[1]; ROUNDS=int(sys.argv[2]); SECONDS=float(sys.argv[3]); coach=sys.argv[4] if len(sys.argv)>4 else ''
random.seed(int(__import__('os').environ.get('SEED','5'))); F=ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',88); F2=ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',36)
PAGE={'start':((43,135,209),'Reaction Time Test','Click anywhere to start.'),'red':((206,38,54),'Wait for green',''),'green':((75,219,106),'Click!',''),'soon':((43,135,209),'Too soon!','Click to try again.'),'result':((43,135,209),'%d ms','Click to keep going'),'end':((43,135,209),'Reaction Time  %d ms','Save your score to see how you compare.   [ Save score ]   [ Try again ]')}
class Game:
    def __init__(s): s.state='start'; s.n=0; s.times=[]; s.soon=0; s.log=[]; s.seq=0; s.t0=time.monotonic(); s.lock=threading.RLock(); s.turn=0
    def draw(s):
        c,big,small=PAGE[s.state]; big=big%(s.times[-1] if s.times else 0) if '%d' in big else big
        im=Image.new('RGB',(1920,1080),'white'); d=ImageDraw.Draw(im); d.text((40,30),'HUMAN BENCHMARK    DASHBOARD',font=F2,fill='black'); d.rectangle((0,120,1920,760),fill=c); d.text((960,380),big,font=F,fill='white',anchor='mm'); d.text((960,560),small,font=F2,fill='white',anchor='mm'); d.text((80,820),'Statistics        About the test',font=F2,fill='black'); d.rectangle((1880,1060,1919,1079),fill=tuple(random.randrange(256) for _ in range(3)))
        b=io.BytesIO(); im.save(b,'JPEG',quality=80); return b.getvalue()
    def show(s):
        s.seq+=1; s.ws.send_bytes(MEDIA_HEADER.pack(1,time.monotonic()-s.t0,s.seq)+s.draw()); s.ws.send_json({'type':'media.frame.meta','data':{'seq':s.seq,'display':1,'display_bounds':[0,0,1920,1080],'change_ratio':.5,'changed_rect':[0,120,1920,640]}})
    def to(s,state):
        s.state=state; s.log.append((round(time.monotonic()-s.t0,2),state))
        if state=='green': s.at=time.monotonic()
        if state=='red':
            s.turn+=1; k=s.turn; threading.Timer(random.uniform(2.0,6.0),lambda: s.green(k)).start()
        s.show()
    def green(s,k):
        with s.lock:
            if s.state=='red' and s.turn==k: s.to('green')
    def click(s):
        with s.lock:
            if s.state in ('start','soon'): s.to('red')
            elif s.state=='result': s.to('red')
            elif s.state=='red': s.soon+=1; s.to('soon')
            elif s.state=='green':
                s.times.append(round((time.monotonic()-s.at)*1000)); s.n+=1; s.to('end' if s.n>=ROUNDS else 'result')
            elif s.state=='end': s.extra=getattr(s,'extra',0)+1
    def label(s):
        c,big,small=PAGE[s.state]; return (small or big) if s.state in ('soon','result','start') else (big%(s.times[-1] if s.times else 0) if '%d' in big else big)
G=Game()
for n,v in {'gather':lambda *a:{'app':'com.apple.Safari','owner':'com.apple.Safari','role':'AXStaticText','label':G.label(),'inherited':False,'pid':4242},'typing_goes_to_us':lambda:False,'front_pid':lambda:None,'wait_for_idle_mouse':lambda *a:(True,False),'pointer_position':lambda:(0,0),'return_pointer':lambda p:None,'press_instead_of_click':lambda *a:False}.items(): setattr(g,n,v)
QUIET=os.environ.get('QUIET','works'); mouse=[0]; sent=[0]
def quiet(facts):
    sent[0]+=1
    if QUIET=='works': G.click()
    return True
g.quiet_click=quiet
screens.displays=lambda:{1:(0,0,1920,1080)}
# nothing may reach the real Mac: opening apps or pages is only pretended
from skydive_agent.api import skydive_session as SS
from skydive_agent.agent import runtime as RT
from skydive_agent.types import ActionResult
class Pretend:
    async def execute(self,cmd,frame): return ActionResult(command=cmd,ok=True,elapsed_ms=1.0)
for c_ in vars(SS).values():
    if isinstance(c_,type) and hasattr(c_,'_local_executor'): c_._local_executor=lambda self: Pretend()
RT.match_app_inside=lambda goal: None; RT.match_open_app=lambda goal: None; RT.match_shortcut=lambda goal: None
from skydive_agent.llm.client import UnifiedDualModeLLM as U
wrong=[int(__import__('os').environ.get('WRONG','0'))]; real_=U.stream_fast_action
async def misled(self,messages):   # the first few times it sees red, make it click, as it did on the real page
    if wrong[0]>0 and G.state=='red' and G.n>=1:
        wrong[0]-=1; yield 'click 492 519 left # Click!\n'; return
    async for d in real_(self,messages): yield d
U.stream_fast_action=misled
cfg=load_config('config.toml'); tmp=tempfile.mkdtemp(); cfg.context.runs_dir=tmp; cfg.agent.restore_recent_memory=False
app=create_app(runtime=SkyDiveRuntime(cfg,asr=MockASR(''),history=HistoryStore(tmp,session_id='g')))
ends=[]; says=[]
with TestClient(app,base_url='http://127.0.0.1') as c, c.websocket_connect('/v1/session') as ws:
    G.ws=ws; ws.send_json({'type':'session.create','data':{'mode':'drive','live':False,'capabilities':[],'displays':[{'id':1,'width_pt':1920,'height_pt':1080,'scale':1.0,'origin':[0,0]}]}}); G.show(); time.sleep(.3)
    ws.send_json({'type':'input.text.append','data':{'text':said}})
    stop=threading.Timer(SECONDS,lambda: ws.send_json({'type':'computer.input.nack','data':{'scope':'user'}})); stop.start()
    if coach: threading.Timer(9,lambda: ws.send_json({'type':'input.text.append','data':{'text':coach}})).start()
    while True:
        ev=ws.receive_json(); k=ev['type']
        if k=='say': says.append(ev['data']['text'])
        elif k=='computer.commands':
            for x in ev['data']['cmds']:
                time.sleep(.045)
                if x['line'].startswith('click'): mouse[0]+=1; G.click()
                ws.send_json({'type':'computer.command.results','data':{'results':[{'cmd_id':x['cmd_id'],'ok':True,'exec_ms':45}]}})
        elif k=='task.outcome':
            ends.append((round(time.monotonic()-G.t0,1),ev['data'].get('outcome') or ev['data'].get('status')))
            if not coach or len(ends)>=2 or G.state=='end' or time.monotonic()-G.t0>SECONDS: break
    stop.cancel()
import os
with open([os.path.join(r,f) for r,_,fs in os.walk(tmp) for f in fs if f=='history.txt'][0]) as f: h=f.read()
from pathlib import Path; Path(f'{tempfile.gettempdir()}/ariel_game_history{os.environ.get("TAG","")}.txt').write_text(h)
print('PAGE',G.log)
print(f'sent straight {sent[0]}, by mouse {mouse[0]}; rounds {G.n}/{ROUNDS}, too soon {G.soon}, reaction {G.times} median {st.median(G.times) if G.times else None} ms, thinking pauses {h.count("LOW_THINK_REFLECT")}, extra clicks at the end {getattr(G,"extra",0)}, ended {ends}, said {says[-2:]}')
sys.stdout.flush(); os._exit(0)
