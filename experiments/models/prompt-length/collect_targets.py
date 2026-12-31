"""collect_targets.py <folder> <pages.json>   pages.json = {"name": "https://...", ...}; <folder>/shots must exist.
Takes a picture of each page and up to 12 texts on it that can be clicked, with their boxes: visible, not covered, only once on the page."""
import json,random,io,sys
from playwright.sync_api import sync_playwright
from PIL import Image
D=sys.argv[1]; random.seed(7)
P=json.load(open(sys.argv[2]))
JS='''()=>{const o=[],c={};for(const e of document.querySelectorAll('a,button,input,[role=button],[role=tab]')){
const t=(e.innerText||e.getAttribute('aria-label')||e.placeholder||'').trim().replace(/\\s+/g,' ');const r=e.getBoundingClientRect();
if(!t||r.width<6||r.height<6||r.bottom<0||r.top>innerHeight)continue;c[t]=(c[t]||0)+1;
if(t.length<2||t.length>30||r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight)continue;
const h=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);if(!h||!(e.contains(h)||h.contains(e)&&h.innerText===e.innerText))continue;
o.push({t,icon:!(e.innerText||'').trim(),b:[r.left,r.top,r.right,r.bottom]})}return o.filter(x=>c[x.t]===1)}'''
out=[]
with sync_playwright() as p:
    b=p.chromium.launch(channel="chrome",headless=True); ctx=b.new_context(viewport={"width":1920,"height":1080},device_scale_factor=2)
    for n,u in P.items():
        try:
            pg=ctx.new_page(); pg.goto(u,timeout=25000,wait_until="load"); pg.wait_for_timeout(2500)
            a=pg.evaluate(JS); pg.screenshot(path=f"{D}/shots/{n}.png",animations="disabled"); z={json.dumps(x) for x in pg.evaluate(JS)}
            a=[x for x in a if json.dumps(x) in z]; s=random.sample(a,min(12,len(a)))
            out+= [dict(page=n,**x) for x in s]; print(n,len(a),[x['t'] for x in s]); pg.close()
        except Exception as e: print(n,"FAIL",str(e)[:150])
    b.close()
json.dump(out,open(D+"/targets.json","w"),ensure_ascii=False)
