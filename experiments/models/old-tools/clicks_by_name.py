"""Clicking by name: the 60 targets of ../prompt-length without the 4 that are examples in the prompt. Goes through Ariel's own prompts; touches nothing on the Mac.
BENCH=<folder with targets.json and shots/, from ../prompt-length/collect_targets.py>"""
import asyncio,json,re,io,os,time,sys,statistics as st
from PIL import Image
from skydive_agent.config import load_config
from skydive_agent.llm.client import UnifiedDualModeLLM
from skydive_agent.context.memory import SharedKVCacheMemory32K as Mem
from skydive_agent.agent.prompts import build_system_prompt
from skydive_agent.agent.runtime import _FAST_OUTPUT
from skydive_agent.types import ScreenFrame
from pathlib import Path
B=Path(os.environ['BENCH']); D=str(B/'shots')+'/'
cfg=load_config('config.toml'); llm=UnifiedDualModeLLM(cfg.llm); T=json.load(open(B/'targets.json')); shots={}
FS={e['request'] for e in json.load(open('fewshot/examples.json'))}
def fr(p):
    if p not in shots:
        f=io.BytesIO(); Image.open(D+p+'.png').convert('RGB').resize((1920,1080),Image.LANCZOS).save(f,'JPEG',quality=80); shots[p]=f.getvalue()
    return ScreenFrame(jpeg_bytes=shots[p],width=1920,height=1080)
async def ask(p,g):
    m=Mem(build_system_prompt('macos',coord_space=cfg.agent.coord_space),cfg.context); m.append_user(f'[MODE: FAST_ACTION]\nUser request (voice): {g}\nCoordinates: normalized 0..1000.\nStep: 1/15\n'+_FAST_OUTPUT,frame=fr(p)); t=time.time(); o=''
    async for d in llm.stream_fast_action(m.messages()): o+=d
    return o.strip(),time.time()-t
async def main():
    h=n=0;ts=[];miss=[]
    for x in T:
        g=f"点击“{x['t']}”"
        if g in FS: continue
        o,t=await ask(x['page'],g); ts.append(t); n+=1; o0=o; v=re.search(r'click\s+(\d+)\s+(\d+)',o); L,a,r,B=x['b']; ok=bool(v) and L-2<=int(v[1])*1.92<=r+2 and a-2<=int(v[2])*1.08<=B+2; h+=ok
        if not ok: miss.append((x['page'],x['t'][:14],(round((L+r)/3.84),round((a+B)/2.16)),o[:45]))
    print(f'clicks {h}/{n} median {st.median(ts):.2f}s p90 {sorted(ts)[int(.9*n)]:.2f}s',*miss,sep='\n  ')
asyncio.run(main())
