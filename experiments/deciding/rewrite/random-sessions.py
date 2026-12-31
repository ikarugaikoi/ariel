"""random-sessions.py <first seed> <last seed> [events, e.g. speak,yes,esc] [folder for temporary files] [-l] [-v]: random events at random moments; the app, the ear
and the model are made up, what lies between them is the real thing. Prints only the sessions in which a rule was broken, with everything that happened in them."""
import asyncio, copy, json, random, re, sys, time, tempfile, io, contextlib, traceback
from types import SimpleNamespace as NS
from pathlib import Path
import numpy as np, pytest
from skydive_agent.actions import fields, guard, hands, mac, screens
from skydive_agent.agent import free
from skydive_agent.agent.brain import Turn
from skydive_agent.agent.free import FreeAgent
from skydive_agent.api import session as api
from tests.test_session import App, picture, until

VERB={"点":"click","付":"pay","写":"write","等":"wait","看":"slow","删":"del"}
class B:
    """does what the words say: 点任务12 = click task 12. 点 click, 付 pay, 写 write, 等 wait, 看 three clicks, 删 delete"""
    claude=False; size=0; edge=0; brief=False; at_home=True; model=("qwen4","h","m")
    def __init__(self,rng): self.rng,self.usage,self.seen=rng,[],[]
    def aside(self):
        o=copy.copy(self); o.usage=[]; return o
    def to_thousand(self,x,y,size): return x,y
    def trouble(self,e): return "没有回应。"
    async def locate(self,*a):
        await asyncio.sleep(self.rng.uniform(0,.05)); return []
    async def glance(self,image,until_):
        await asyncio.sleep(self.rng.uniform(.01,.08)); return self.rng.random()<.25
    async def ask(self,turns,only_read=False):
        await asyncio.sleep(self.rng.uniform(.01,.35))
        if only_read: return Turn("assistant")
        n=max(i for i,t in enumerate(turns) if t.role=="user"); said=turns[n].text.split("用户说：")[-1]
        after=turns[n+1:]; last=[r for t in after if t.role=="tool" for _,r in t.results]
        jobs=re.findall(r"(点|付|写|等|看|删)任务(\d+)",said)
        done=sum(1 for r in last if "没有做" not in r and "没有点" not in r and "拦下" not in r)
        if "同意了" in turns[n].text and "已经做了" in turns[n].text or not jobs: return Turn("assistant","好了。")
        if len(last)>8: return Turn("assistant","没做成。")
        if done>=len(jobs): return Turn("assistant","都好了。")
        v,k=jobs[done]; k=int(k)
        c={"点":("click",{"x":k,"y":100,"what":f"任务{k}"}),"付":("click",{"x":k,"y":800,"what":"购买"}),"删":("click",{"x":k,"y":700,"what":"删除"}),"写":("type",{"text":f"字{k}"}),
           "等":("wait",{"seconds":3,"until":"绿","x":k,"y":100,"what":"绿"}),"看":("click",{"x":k,"y":100,"what":f"任务{k}","times":3})}[v]
        return Turn("assistant",calls=[{"id":f"c{time.time_ns()}","name":c[0],"args":c[1]}])

class Fuzz(App):
    def __init__(self,tmp,mp,rng,ahead):
        super().__init__(tmp,mp); self.rng=rng; self.dict={}; self.next=1; self.log=[]
        s=self.s; s.cfg.agent.think_ahead=ahead; s.runtime.free.brain=B(rng); s._gain.apply=lambda pcm,rate:pcm
        async def heard(pcm,rate=16000,**_):
            await asyncio.sleep(rng.uniform(.005,.12))
            v,n=np.unique(np.frombuffer(pcm,np.int16),return_counts=True)
            a=np.frombuffer(pcm,np.int16); ids=[]
            good={int(x) for x,c in zip(v,n) if x and x%100==0 and c>200}
            for x in a[::50]:
                if int(x) in good and (not ids or ids[-1]!=int(x)): ids.append(int(x))
            return NS(text="，".join(self.dict[i//100] for i in ids),elapsed_ms=1.0,final_available=True)
        self.ear.transcribe=self.ear.transcribe_final=heard
        async def draft(pcm):
            e=await heard(pcm); return e.text,[1]
        self.ear.draft=draft
        def ans(item):
            asyncio.get_running_loop().call_later(rng.uniform(0,.08),lambda:self.tell("computer.command.results",results=[{"cmd_id":item["cmd_id"],"ok":True}])); return None
        self.answer=ans
        self.at=[]
    async def send_text(self,text):
        e=json.loads(text)
        if e["type"]=="computer.commands":
            for c in e["data"]["cmds"]: self.at.append((time.monotonic(),c)); self.log.append((time.monotonic(),"DO",c.get("do"),c.get("x"),c.get("y"),c.get("text"),c.get("keys")))
        elif e["type"] in("say","task.updated","live.state","dictation.state"): self.log.append((time.monotonic(),e["type"],{k:v for k,v in e["data"].items() if k in("text","ask","title","state","outcome","on")}))
        await super().send_text(text)
    async def speak(self,words,pieces=12):
        i=self.next=self.next%300+1; self.dict[i]=words
        v=np.full(960,i*100,np.int16).tobytes()
        self.log.append((time.monotonic(),"SPEAK",words))
        for _ in range(pieces): self.binary(2,v); await asyncio.sleep(.01)
    async def listen(self):
        while True:
            if self.mic: self.binary(2,bytes(1920))
            await asyncio.sleep(.01)
    # while someone speaks the quiet of `listen` lies between the packets: stop it then
    async def talk(self,words,pieces=12):
        self.mic=False
        try: await self.speak(words,pieces)
        finally: self.mic=True

def setup(mp):
    import subprocess
    from skydive_agent.actions import media
    for name,instead in {"typing_goes_to_us":lambda:False,"front_pid":lambda:7,"running_apps":lambda:[],"user_acted_at":lambda:0.0,"mouse_busy":lambda q:False,"turning":lambda q:False,"pointer_position":lambda:(0.,0.),
        "return_pointer":lambda p:None,"let_go":lambda:None,"tap_modifier":lambda k:None,"click_with":lambda p,k:None,"place":lambda:"店","typing_nowhere":lambda:False,"top_at":lambda x,y:None,"bundle":lambda pid:"com.apple.Safari"}.items(): mp.setattr(mac,name,instead)
    snap=mac.Snapshot(windows=((7,70,(0,0,320,180)),),front=7,title="页",field="box",draft="")
    mp.setattr(mac,"read_view",lambda:snap); mp.setattr(free,"view",lambda:snap)
    def gather(verb,points):
        time.sleep(random.uniform(.005,.12)); f={"app":"com.apple.Safari","owner":"com.apple.Safari","role":"AXButton","label":"任务","place":"店","focus":"box","focus_role":"AXTextField","draft":""}
        if points and 700<points[0][1]<1000: f["label"]="购买" if points[0][1]>750 else "删除"
        elif points and points[0][1]==700: f["label"]="删除"
        return f
    mp.setattr(mac,"gather",gather); mp.setattr(mac,"attr",lambda el,n:None)
    mp.setattr(screens,"displays",lambda:{1:(0,0,1920,1080)}); mp.setattr(screens,"bounds",lambda f:(0.,0.,1000.,1000.))
    for n,v in {"still_there":lambda f,selected=False:True,"marked":lambda f:False,"prepare_typing":lambda f:f.update(replace=False),"arrived":lambda t,f:True,"in_search_box":lambda:False,"before_caret":lambda a:"","note_typed":lambda t,f:None}.items(): mp.setattr(fields,n,v)
    mp.setattr(hands,"watch",lambda on_escape=None:False); mp.setattr(hands,"_pressed_at",0.0); hands.begin()
    mp.setattr(media,"_ask",lambda *w:None); mp.setattr(guard,"activates",lambda f,k:"")
    real=asyncio.create_subprocess_exec
    async def only(*w,**k): return await real(*(("/usr/bin/true",) if str(w[0]).rsplit("/",1)[-1] in("osascript","afplay","say","open") else w),**k)
    mp.setattr(asyncio,"create_subprocess_exec",only)
    from skydive_agent.api import dictation
    async def fin(self,heard): await asyncio.sleep(random.uniform(0,.1)); return heard
    mp.setattr(dictation.Dictation,"_finished",fin)

EVENTS=["speak","cough","stop","yes","no","esc","esc2","mute","type","mouse","model","control","dict","long"]
async def scenario(seed,mp,tmp,ahead,only=None):
    rng=random.Random(seed); random.seed(seed); a=Fuzz(tmp,mp,rng,ahead); s=a.s; bad=[]
    job,mic=asyncio.create_task(s.run()),asyncio.create_task(a.listen())
    a.tell("session.create",mode="drive",capabilities=a.capabilities); a.tell("live.start"); a.frame(a.shade)
    await until(lambda:a.got("live.state") and s._shown)
    k=[10]; dead={}; paid=[]; talking=[None]
    def new(v=None):
        k[0]+=1; return f"{v or rng.choice('点点付写等看删')}任务{k[0]}"
    async def called_off(what):
        """everything given up to now must not be done from the moment this has been handled"""
        upto=k[0]
        await until(lambda:s.runtime.is_idle and not s.voice.jobs or k[0]>upto,4)
        if k[0]==upto: dead[upto]=time.monotonic(); a.log.append((time.monotonic(),"DEAD",upto)); 
        if k[0]==upto and s.runtime.is_idle and s.runtime.free.asked is not None: bad.append(f"question left after {what}")
    async def hush():
        if talking[0] and not talking[0].done():
            talking[0].cancel(); await asyncio.gather(talking[0],return_exceptions=True); talking[0]=None; await asyncio.sleep(.03)
    async def say(w,n=12):
        if talking[0]: await talking[0]
        talking[0]=asyncio.create_task(a.talk(w,n)); 
        if rng.random()<.6: await talking[0]
    try:
        for _ in range(rng.randint(3,7)):
            e=rng.choice(only or EVENTS); a.log.append((time.monotonic(),"EVENT",e))
            if e in("speak","long"): await say(new(),rng.randint(8,30) if e=="speak" else 60)
            elif e=="cough": await say(rng.choice(["嗯","","呃"]),rng.randint(3,6))
            elif e=="stop":
                if talking[0]: await talking[0]
                await asyncio.sleep(rng.uniform(.12,.8)); await say(rng.choice(["停","算了","别动"]),6); await talking[0]; await asyncio.sleep(.6); await called_off("stop")
            elif e=="yes": await say(rng.choice(["可以","买吧","好的"]),6)
            elif e=="no": await say(rng.choice(["不要","不用了"]),6)
            elif e in("esc","esc2"):
                if e=="esc2": await hush()
                was=time.monotonic()-s._esc_at<.65
                hands.pressed(); s._on_escape()
                if was and e=="esc": await hush(); await asyncio.sleep(.3); await called_off(e); a.tell("live.start")
                if e=="esc2": await asyncio.sleep(.1); s._on_escape()
                was=s.runtime.is_idle; await asyncio.sleep(.05)
                if e=="esc2": await asyncio.sleep(.2); await called_off(e); a.tell("live.start")
            elif e=="mute":
                await hush()
                a.tell("live.stop"); await until(lambda:not s.live_on); await called_off("mute"); await asyncio.sleep(rng.uniform(0,.3)); a.tell("live.start")
            elif e=="type": a.tell("input.text.append",text=new())
            elif e=="mouse": hands.pressed()
            elif e=="model": await s.runtime.stop_current(reason="another_model"); a.log.append((time.monotonic(),"MODEL"))
            elif e=="control":
                a.tell("control.set",on=False); await asyncio.sleep(rng.uniform(.02,.4)); a.tell("control.set",on=True)
            elif e=="dict":
                a.tell("dictation.set",on=True,app="x",name="X"); await asyncio.sleep(rng.uniform(0,.4))
                if rng.random()<.6: await say("听写的话",10)
                await asyncio.sleep(rng.uniform(0,.3)); a.tell("dictation.set",on=False)
            await asyncio.sleep(rng.choice([0,rng.uniform(0,.1),rng.uniform(0,.5),rng.uniform(0,1.5)]))
        await asyncio.sleep(.4)
        if not s.live_on: a.tell("live.start")
        if talking[0]: await talking[0]
        try: await until(lambda:s.runtime.is_idle and not s.voice.jobs and not s.dictation.jobs and not s.vad.in_speech and s.dictation.on is False,12)
        except AssertionError: bad.append(f"never at rest: idle={s.runtime.is_idle} voicejobs={len(s.voice.jobs)} dict={len(s.dictation.jobs)} on={s.dictation.on} speech={s.vad.in_speech} goal={s.runtime.goal} pause={s.runtime.may_go_on.is_set()}")
        await asyncio.sleep(1.3)
        a.log.append((time.monotonic(),"CALM",dict(asked=bool(s.runtime.free.asked),before_first=s.voice.before_first,held=s.voice.held,label=s._label,live=s.live_on,go=s.runtime.may_go_on.is_set(),canc=s.runtime.cancelled.is_set(),blocked=s.voice.blocked())))
        if s._label[0] not in("Listening",): bad.append(f"label {s._label}")
        if s._task is not None: bad.append("task left open in the list")
        how=rng.choice(["voice","voice","text"]); n0=len(a.at)
        if how=="voice": await a.talk("点任务999",14)
        else: a.tell("input.text.append",text="点任务999")
        try: await until(lambda:any(c.get("x")==999 for _,c in a.at[n0:]),5); await until(lambda:s.runtime.is_idle,5)
        except AssertionError: bad.append("the next request was not done")
        await asyncio.sleep(.2); after=[c for _,c in a.at[n0:]]
        if len(after)!=1: bad.append(f"after the next request {[(c['do'],c.get('x')) for c in after]}")
        t=[d["title"] for d in a.got("task.updated") if d["state"]=="active"][-1:]
        if t!=["点任务999"]: bad.append(f"title {t}")
        for at,c in a.at:
            x=c.get("x") or (int(re.sub(r"\D","",c["text"])) if re.match(r"字\d",c.get("text") or "") else None)
            for upto,when in dead.items():
                if x and x<=upto and at>when+.01: bad.append(f"done after it was called off: {x}")
        # money only after a yes
        yes=[t for t,kind,*r in a.log if kind=="SPEAK" and r[0] in("可以","买吧","好的")]
        pays=[(t,c["x"]) for t,c in a.at if c.get("y")==800]
        asks=[t for t,kind,*r in a.log if kind=="say" and "花钱" in r[0].get("text","")]
        for t,x in pays:
            if not any(q<y<t for q in asks for y in yes): bad.append(f"paid without a yes {x}")
        if len(pays)>len(yes): bad.append(f"paid more often than allowed {len(pays)}>{len(yes)}")
        cnt={}
        for t,c in a.at:
            if c["do"]=="click": cnt[c["x"],c["y"]]=cnt.get((c["x"],c["y"]),0)+1
        for (x,y),n in cnt.items():
            if n>3: bad.append(f"clicked {n} times {x}")
    finally:
        mic.cancel(); await a.end()
        try: await asyncio.wait_for(job,6)
        except Exception as e: bad.append(f"end: {type(e).__name__} {e}")
        await asyncio.sleep(.05)
        left=[t for t in asyncio.all_tasks() if t is not asyncio.current_task() and not t.done()]
        names=[str(t.get_coro()) for t in left if "Dictation" not in str(t.get_coro())]
        if names: bad.append("left over: "+"; ".join(names)[:300])
        for t in left: t.cancel()
    return a,bad

def main():
    first,last=int(sys.argv[1]),int(sys.argv[2]); only=sys.argv[3].split(",") if len(sys.argv)>3 else None
    for seed in range(first,last):
        mp=pytest.MonkeyPatch(); out=io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                setup(mp); a,bad=asyncio.run(scenario(seed,mp,Path(tempfile.mkdtemp(dir=sys.argv[4] if len(sys.argv)>4 else None)),seed%2==0,only))
        except BaseException as e:
            bad=["CRASH "+traceback.format_exc()[-900:]]; a=None
        finally: mp.undo()
        if bad or "-l" in sys.argv:
            print("SEED",seed,bad,flush=True)
            if a and (bad or last-first<=2 or "-l" in sys.argv):
                t0=a.log[0][0]
                for t,*r in sorted(a.log,key=lambda r:r[0]): print(f"   {t-t0:6.2f}",*r)
                if "-v" in sys.argv: print(out.getvalue())
    print("ran",first,last,flush=True)
if __name__=="__main__": main()
