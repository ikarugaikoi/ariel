"""Which way of locating a named target is as accurate as the full picture, and what does it cost? Same decisions for all.

Written for the program of 28 December 2026, which is not published; SHOTS=<folder> as in mixed-sizes.py.
"""
import asyncio,io,json,os,random,re,statistics as st,sys,time,base64
sys.path.insert(0,'src')
from pathlib import Path
from PIL import Image,ImageDraw
from skydive_agent.config import load_config
from skydive_agent.llm.client import UnifiedDualModeLLM
from skydive_agent.context.memory import SharedKVCacheMemory32K as Mem
from skydive_agent.agent.prompts import build_system_prompt
from skydive_agent.agent.runtime import _FAST_OUTPUT
from skydive_agent.local_prompt import *
from skydive_agent.local_prompt import _words
from skydive_agent import local_prompt as L
from skydive_agent.types import ScreenFrame
B=Path(os.environ['SHOTS']); T=json.load(open(B/'targets.json')); FS={e['request'] for e in json.load(open('fewshot/examples.json'))}
cfg=load_config('config.toml'); llm=UnifiedDualModeLLM(cfg.llm); R=random.Random(11); base={}
def fr(p):
    if p not in base: base[p]=Image.open(B/'shots'/(p+'.png')).convert('RGB').resize((1920,1080),Image.LANCZOS)
    im=base[p].copy(); ImageDraw.Draw(im).rectangle((1900,1066,1919,1079),fill=tuple(R.randrange(256) for _ in range(3))); f=io.BytesIO(); im.save(f,'JPEG',quality=80); return ScreenFrame(jpeg_bytes=f.getvalue(),width=1920,height=1080)
async def post(ms):
    p=llm.build_fast_action_payload(ms); p.update(stream=False,max_tokens=80,temperature=0); p.pop('stream_options',None)
    t=time.perf_counter(); r=await llm._client.post(llm._endpoint(),headers=llm._headers(),json=p,timeout=20); return r.json()['choices'][0]['message'].get('content') or '',time.perf_counter()-t
Q=lambda n: f"Locate the element with text “{n}”. Output its bbox coordinates in JSON: [{{\"bbox_2d\": [x1,y1,x2,y2]}}]"
half=int(sys.argv[1]); todo=[x for x in T if f"点击“{x['t']}”" not in FS][half::2]
res={}
def note(k,x,xy,t,h=None):
    Lx,a,r,q=x['b']; ok=bool(xy) and Lx-2<=xy[0]*1.92<=r+2 and a-2<=xy[1]*1.08<=q+2; res.setdefault(k,[]).append((ok,t,x['page'],x['t'][:12],h)); return ok
async def main():
    for x in todo:
        m=Mem(build_system_prompt('macos',coord_space=cfg.agent.coord_space),cfg.context); m.append_user(f"[MODE: FAST_ACTION]\nUser request (voice): 点击“{x['t']}”\nCoordinates: normalized 0..1000.\nStep: 1/15\n"+_FAST_OUTPUT,frame=fr(x['page']))
        ms=m.messages(); sent=conversation(ms); full=last_image(ms); small=last_image(sent)
        t=time.perf_counter(); o=''.join([d async for d in llm._stream_fast_action_raw(sent)]); dt=time.perf_counter()-t
        tg=parse_pointer(o); note('decide only 1280',x,tg and tg[1:3],dt)
        if not tg:
            for k in ('1280','1920','talk 1280','crop960','crop1280'): note(k,x,None,0)
            continue
        n=tg[4]
        a,t1=await post(grounding_messages(small,n)); b=parse_bbox(a); c=parse_bbox_center(a); note('1280',x,c,t1,b and (b[3]-b[1])*1.08)
        a,t2=await post(with_fewshot([*sent,{'role':'assistant','content':o.strip()},{'role':'user','content':Q(n)}])); note('talk 1280',x,parse_bbox_center(a),t2)
        for k,w in (('crop960',960),('crop1280',1280)):
            at=c or tg[1:3]; piece,(l,tp,ww,hh)=crop_around(full,at[0],at[1],w,w*9//16); a,t3=await post(grounding_messages(piece,n)); f=parse_bbox_center(a); note(k,x,f and (l+f[0]/1000*ww,tp+f[1]/1000*hh),t3)
        a,t4=await post(grounding_messages(full,n)); note('1920',x,parse_bbox_center(a),t4)
    print(json.dumps(res,ensure_ascii=False))
asyncio.run(main())
