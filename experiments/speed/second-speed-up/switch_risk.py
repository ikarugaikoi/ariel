"""How often does a click land on another page because the user looked at it for a moment? Nothing real is touched, no model is asked.

Two cameras, the same window title, the same place for every control, pictures that differ. The request is about camera A. At a
random moment the user goes to camera B for a random while. Whoever plays the model follows one fixed rule for both versions: it does
what the picture it was shown calls for. Counted at the end of the task: was B changed, and was A done?
Needs the program of 28 December 2026, which is not published. It was run so: SRC=src python <here>/switch_risk.py 320        (SRC=another version to compare; the same seeds give the same user)
"""
import asyncio,base64,io,os,random,sys,tempfile,time
from concurrent.futures import ProcessPoolExecutor
SRC=os.environ.get('SRC','src')
def one(seed):
    sys.path.insert(0,SRC); os.environ['SKYDIVE_ALLOWED_HOSTS']='testserver'; sys.stdout=open(os.devnull,'w')
    from PIL import Image,ImageDraw
    from skydive_agent.actions import local_guard as g
    from skydive_agent.actions.executor import CallbackExecutor
    from skydive_agent.agent.runtime import SkyDiveRuntime
    from skydive_agent.audio.asr import MockASR
    from skydive_agent.config import load_config
    from skydive_agent.context.history_store import HistoryStore
    from skydive_agent.llm.client import LLMCallResult
    from skydive_agent.types import ActionResult,ScreenFrame
    R=random.Random(seed); state={c:{'open':c=='B','on':True} for c in 'AB'}; T={}; away=(R.uniform(0,6),R.uniform(.25,2.0)) if seed%10 else (99,0)
    slow=R.uniform(.05,.7) if R.random()<.9 else R.uniform(1.3,2.0); lights=R.random()<.6; think=R.uniform(.35,.6); lit=[]
    pics={}
    def look(): t=time.monotonic()-T['0']; return 'B' if away[0]<=t<=away[0]+away[1] else 'A'
    def picture(cam,opened,on,glow):
        k=(cam,opened,on,glow)
        if k not in pics:
            im=Image.new('RGB',(1920,1080),(244,244,246)); d=ImageDraw.Draw(im); d.rectangle((300,120,1000,560),fill=(70,110,90) if cam=='A' else (120,80,60)); d.text((320,580),'camera '+cam,fill='black')
            d.rectangle((1100,160,1260,200),fill=(60,120,240) if glow else (225,225,230))
            if opened:
                for y in range(300,900,60): d.rectangle((1100,y,1700,y+40),fill='white')
                d.rectangle((1600,305,1650,335),fill=(60,190,90) if on else (170,170,175))
            b=io.BytesIO(); im.save(b,'JPEG',quality=70); pics[k]=b.getvalue()
        return pics[k]
    def now(): c=look(); s=state[c]; return ScreenFrame(jpeg_bytes=picture(c,s['open'],s['on'],c=='A' and bool(lit)),width=1920,height=1080,ts=time.time(),display_id=1)
    seen={picture(c,o,n,l):(c,o,n) for c in 'AB' for o in (0,1) for n in (0,1) for l in (0,1)}
    def shown(messages):
        for m in reversed(messages):
            for p in reversed(m['content'] if isinstance(m['content'],list) else []):
                if p.get('type')=='image_url':
                    raw=base64.b64decode(p['image_url']['url'].split(',')[1]); im=Image.open(io.BytesIO(raw)).convert('RGB').resize((1920,1080)); green=im.getpixel((1625,320)); return im.getpixel((1400,310))[0]>250,(green[1]-green[0])>60
        return False,True
    class Llm:
        last_usage,last_ttft_ms,newer,careful,goal={},1.0,None,None,''
        async def stream_fast_action(self,messages):
            await asyncio.sleep(think); opened,on=shown(messages); yield 'click 615 167 left # 设置\n' if not opened else 'click 846 296 left # 隐私模式\n' if on else 'done "ok"\n'
        async def reflect_low_thinking(self,messages):
            await asyncio.sleep(R.uniform(.6,1.6)); opened,on=shown(messages); ok=opened and not on
            return LLMCallResult(content='{"task_completed": %s, "should_continue": %s, "next_action_plan": "%s"}'%(('true','false','') if ok else ('false','true','go on')),reasoning_content='',elapsed_ms=1.0,usage={})
        async def aclose(self): return None
    g.check=lambda verb,args,points,out=None,named='': None
    g.read_view=lambda: g.Snapshot(windows=((7,70,(0,0,1920,1080)),),front=7,title='设备管理')
    g.front_pid=lambda: 7
    def pressed():  # going to the other camera and coming back are clicks of the user
        t=time.monotonic()-T['0']; at=[x for x in (away[0],away[0]+away[1]) if x<=t]; return time.time()-(t-max(at)) if at else time.time()-999
    g.user_acted_at=pressed
    import skydive_agent.actions.executor as X
    X.get_macos_logical_bounds=lambda *a,**k:(0,0,1920,1080); g.start_session()
    async def execute(cmd,frame):
        if cmd.verb!='click': return ActionResult(command=cmd,ok=True,elapsed_ms=1.0)
        await asyncio.sleep(.04); f=now(); why=g.refusal(cmd,frame,coord_space='normalized',now=f)
        if why: return ActionResult(command=cmd,ok=False,error=g.explain(why),elapsed_ms=1.0)
        getattr(rt,'dispatching',lambda *a:None)(); await asyncio.sleep(.05); c=look()
        if '设置' in cmd.raw:
            if c=='A' and not state['A']['open']:
                if lights: lit.append(1)
                asyncio.get_running_loop().call_later(slow,lambda:(state['A'].update(open=True),lit.clear()))
        elif state[c]['open']: state[c]['on']=not state[c]['on']; hits.append(c)
        return ActionResult(command=cmd,ok=True,elapsed_ms=90.0)
    hits=[]; tmp=tempfile.mkdtemp(); cfg=load_config(os.environ.get('CFG','config.toml')); cfg.context.runs_dir=tmp; cfg.agent.restore_recent_memory=False
    async def provide(seq): await asyncio.sleep(.045); return now()
    rt=SkyDiveRuntime(cfg,llm=Llm(),asr=MockASR(''),executor=CallbackExecutor(execute),history=HistoryStore(tmp,session_id='s'),fresh_frame_provider=provide); rt._resolved_target=lambda:'macos'
    async def run():
        T['0']=time.monotonic(); rt._latest_frame=rt.history.save_frame(now(),label='start'); last=None
        async def show():
            nonlocal last
            while True:
                f=now()
                if last is None or f.jpeg_bytes!=last:
                    last=f.jpeg_bytes; getattr(rt,'note_screen',lambda f:None)(f)
                    if not rt.is_idle: rt.push_live_stream_update(frame=f,change_ratio=.05)
                await asyncio.sleep(.03)
        s=asyncio.create_task(show())
        status=''
        try: status=(await asyncio.wait_for(rt.submit_text('点开设置，把这台摄像头的隐私模式关掉',wait=True),20))['status']
        except asyncio.TimeoutError: pass
        s.cancel(); return time.monotonic()-T['0'],status
    took,status=asyncio.run(run()); return hits.count('B'),not state['A']['on'],took,away[0]<took,status
if __name__=='__main__':
    n=int(sys.argv[1]); first=int(sys.argv[2]) if len(sys.argv)>2 else 0
    with ProcessPoolExecutor(16) as pool: rows=list(pool.map(one,range(first,first+n)))
    import statistics as st
    print(f"{SRC.split('/')[-1]}: {n} tasks, the user looked at the other camera during {sum(r[3] for r in rows)} of them | the other camera changed {sum(r[0]>0 for r in rows)} | this one done {sum(r[1] for r in rows)} | stopped and asked {sum(r[4]=='paused' for r in rows)} | median {st.median(r[2] for r in rows):.2f} s")
