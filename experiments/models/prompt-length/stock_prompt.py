"""stock_prompt.py <folder> <prompts.py of MiniSkydive> <widths, e.g. 1280,1920,2560>: MiniSkydive's own system prompt, every target once per picture width."""
import sys,json,io,base64,time,re,os,statistics as st,httpx
API=os.environ.get('LLM_API','http://127.0.0.1:8000'); KEY=os.environ.get('LLM_KEY','')
from PIL import Image
D=sys.argv[1]; M='Qwen4-35B-A3B-GSQ-RCO-IQ3_S'
s=open(sys.argv[2]).read().replace("from ..actions.executor import normalize_device_target","normalize_device_target=lambda t:t")
ns={'__name__':'p'}; exec(s,ns); SYS=ns['build_system_prompt']('macos',coord_space='normalized')
T=json.load(open(D+'/targets.json')); H={'Authorization':'Bearer '+KEY}
def img(page,w):
    im=Image.open(f'{D}/shots/{page}.png').convert('RGB'); im=im.resize((w,w*9//16),Image.LANCZOS); f=io.BytesIO(); im.save(f,'JPEG',quality=60); return base64.b64encode(f.getvalue()).decode()
def ask(b64,t,w):
    body=dict(model=M,stream=True,stream_options={'include_usage':True},max_tokens=80,temperature=0.1,chat_template_kwargs={'enable_thinking':False},messages=[{'role':'system','content':SYS},{'role':'user','content':[{'type':'image_url','image_url':{'url':'data:image/jpeg;base64,'+b64}},{'type':'text','text':f'Screenshot {w}x{w*9//16}. User said: 点击“{t}”\n[MODE: FAST_ACTION] Emit the next single action.'}]}])
    t0=time.time(); f=None; o='';u={}
    with httpx.stream('POST',API+'/v1/chat/completions',json=body,headers=H,timeout=400) as r:
        if r.status_code!=200: raise SystemExit(f'{r.status_code} {r.read()[:400]}')
        for l in r.iter_lines():
            if l.startswith('data: {'):
                e=json.loads(l[6:]); u=e.get('usage') or u
                c=(e.get('choices') or [{}])[0].get('delta',{}).get('content')
                if c: f=f or time.time()-t0; o+=c
    return o,f,time.time()-t0,u
t0=time.time(); print('warm',ask(img(T[0]['page'],1280),T[0]['t'],1280)[0:3],round(time.time()-t0,1),flush=True)
res=[]
for w in map(int,sys.argv[3].split(',')):
    c={}
    for x in T:
        b=c.setdefault(x['page'],img(x['page'],w)); o,f,e,u=ask(b,x['t'],w)
        m=re.search(r'click\s+\(?(\d+)[ ,]+(\d+)',o); L,Tp,R,B=x['b']; hit=False;d=None
        if m:
            X,Y=int(m[1])*1.92,int(m[2])*1.08; hit=L-2<=X<=R+2 and Tp-2<=Y<=B+2; d=[round(X-(L+R)/2),round(Y-(Tp+B)/2)]
        res.append(dict(w=w,page=x['page'],t=x['t'],icon=x['icon'],wh=[round(R-L),round(B-Tp)],hit=hit,d=d,out=o[:120],f=f,e=e,pt=u.get('prompt_tokens'),cached=(u.get('prompt_tokens_details') or {}).get('cached_tokens')))
    r=[z for z in res if z['w']==w]; print(w,f"hit {sum(z['hit'] for z in r)}/{len(r)}",'median s',round(st.median(z['e'] for z in r),2),'p90',round(sorted(z['e'] for z in r)[int(.9*len(r))],2),'tok',r[0]['pt'],'cached',r[-1]['cached'],{p:f"{sum(z['hit'] for z in r if z['page']==p)}/{sum(z['page']==p for z in r)}" for p in c},flush=True)
    for z in r:
        if not z['hit']: print('  miss',z['page'],z['t'],z['wh'],z['d'],repr(z['out'][:80]))
json.dump(res,open(D+'/res.json','w'),ensure_ascii=False,indent=1)
