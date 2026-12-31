"""Our first short prompt, at three widths, and with 4 earlier right turns before the question."""
import sys,json,re,os,httpx,io,base64,time,statistics as st
API=os.environ.get('LLM_API','http://127.0.0.1:8000'); KEY=os.environ.get('LLM_KEY','')
from PIL import Image
H={'Authorization':'Bearer '+KEY}; M='Qwen4-35B-A3B-GSQ-RCO-IQ3_S'; T=json.load(open('targets.json'))
C='''You control the user's Mac. Each turn you get the latest screenshot and the user's request. Reply with exactly ONE command line, nothing else.
All coordinates are integers normalized to 0-1000 on each axis (0 0 = top-left, 1000 1000 = bottom-right). Aim at the centre of the element whose text matches.
Commands:
click 512 304
double_click 512 304
right_click 512 304
scroll 500 500 0 600
type "text"
press return
hotkey cmd+c
open_app "Safari"
open_url "https://example.com"
wait 500
say "short answer"
done "summary"
The numbers above are examples; always use the real position on the screenshot. Never send, delete or pay: stop with say and ask first.'''
c={}
def enc(k,w):
    if (k,w) not in c:
        f=io.BytesIO(); Image.open(f'shots/{k}.png').convert('RGB').resize((w,w*9//16),Image.LANCZOS).save(f,'JPEG',quality=80); c[k,w]='data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()
    return c[k,w]
def U(x,w): return {'role':'user','content':[{'type':'image_url','image_url':{'url':enc(x['page'],w)}},{'type':'text','text':f"User said: 点击“{x['t']}”"}]}
def ctr(x): L,t,R,B=x['b']; return round((L+R)/3.84),round((t+B)/2.16)
def run(name,w,hist,step=1):
    S=T[::step];h=0;ex=[];tm=[];pt=0
    for i,x in enumerate(S):
        m=[{'role':'system','content':C}]
        for j in range(hist):
            y=T[(i*7+j*13+5)%len(T)]; m+= [U(y,w),{'role':'assistant','content':'click %d %d'%ctr(y)}]
        m.append(U(x,w)); t0=time.time()
        r=httpx.post(API+'/v1/chat/completions',headers=H,timeout=200,json=dict(model=M,max_tokens=60,temperature=0,chat_template_kwargs={'enable_thinking':False},messages=m)).json()
        tm.append(time.time()-t0); o=r['choices'][0]['message'].get('content') or ''; pt=r['usage']['prompt_tokens']
        v=re.search(r'click\s*\(?(\d+)[ ,]+(\d+)',o); L,t,R,B=x['b']; ok=bool(v) and L-2<=int(v[1])*1.92<=R+2 and t-2<=int(v[2])*1.08<=B+2; h+=ok
        if not ok and len(ex)<6: ex.append((x['t'][:12],ctr(x),o[:40]))
    print(f'{name}: {h}/{len(S)} median {st.median(tm):.2f}s max {max(tm):.2f}s prompt {pt}',ex,flush=True)
run('compact 1920',1920,0); run('compact 1280',1280,0); run('compact 2560',2560,0); run('compact 1920 +4 turns',1920,4,3)
