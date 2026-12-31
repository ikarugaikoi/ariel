"""Is it the length of the prompt or what it says? Every second target with no prompt, with 190 meaningless sentences of filler, and with the real prompt; with and without the server's cache (nonce). MINISKYDIVE=<its prompts.py>. The output was not kept."""
import sys,json,re,os,uuid,httpx,io,base64,time
API=os.environ.get('LLM_API','http://127.0.0.1:8000'); KEY=os.environ.get('LLM_KEY','')
from PIL import Image
H={'Authorization':'Bearer '+KEY}; M='Qwen4-35B-A3B-GSQ-RCO-IQ3_S'; T=json.load(open('targets.json'))
s=open(os.environ['MINISKYDIVE']).read().replace("from ..actions.executor import normalize_device_target","normalize_device_target=lambda t:t"); ns={'__name__':'p'}; exec(s,ns); SYS=ns['build_system_prompt']('macos',coord_space='normalized')
FILL=' '.join(f'Note {i}: the weather was mild and the garden was quiet that day.' for i in range(190))
c={}
def enc(k):
    if k not in c:
        f=io.BytesIO(); Image.open(f'shots/{k}.png').convert('RGB').resize((1920,1080),Image.LANCZOS).save(f,'JPEG',quality=85); c[k]='data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()
    return c[k]
J='Locate the element with text “{t}”. Output its bbox coordinates in JSON: [{{"bbox_2d": [x1,y1,x2,y2]}}]'
A='User said: 点击“{t}”\n[MODE: FAST_ACTION] Emit the next single action.'
def run(name,sysm,p,nonce=False):
    h=0;ex=[];cc=[]
    for x in T[::2]:
        m=[]; 
        if sysm: m.append({'role':'system','content':(uuid.uuid4().hex+'\n' if nonce else '')+sysm})
        m.append({'role':'user','content':[{'type':'image_url','image_url':{'url':enc(x['page'])}},{'type':'text','text':p.format(t=x['t'])}]})
        r=httpx.post(API+'/v1/chat/completions',headers=H,timeout=200,json=dict(model=M,max_tokens=100,temperature=0,chat_template_kwargs={'enable_thinking':False},messages=m)).json()
        o=r['choices'][0]['message']['content'] or ''; cc.append(((r['usage'].get('prompt_tokens_details') or {}).get('cached_tokens'),r['usage']['prompt_tokens']))
        v=list(map(float,re.findall(r'\d+(?:\.\d+)?',o.split('bbox_2d')[-1].split('click')[-1])[:4])); L,t,R,B=x['b']
        if 'bbox' in p and len(v)==4: v=[(v[0]+v[2])/2,(v[1]+v[3])/2]
        ok=len(v)>=2 and L-2<=v[0]*1.92<=R+2 and t-2<=v[1]*1.08<=B+2; h+=ok
        if not ok and len(ex)<4: ex.append((x['t'][:12],round((L+R)/3.84),round((t+B)/2.16),o[:50]))
    print(f'{name}: {h}/{len(T[::2])} cached/prompt {cc[0]} {cc[-1]}',ex,flush=True)
run('no sys, bbox',None,J)
run('filler sys cached, bbox',FILL,J)
run('filler sys nonce, bbox',FILL,J,True)
run('real sys cached, bbox',SYS,J)
run('real sys nonce, bbox',SYS,J,True)
run('real sys nonce, action',SYS,A,True)
