"""No system prompt. First nine buttons on an empty picture, then the 60 targets asked in three ways: a plain click, a point as JSON, a box as JSON. Run it in the folder with targets.json and shots/."""
import sys,json,io,base64,time,re,os,httpx
API=os.environ.get('LLM_API','http://127.0.0.1:8000'); KEY=os.environ.get('LLM_KEY','')
from PIL import Image,ImageDraw,ImageFont
M='Qwen4-35B-A3B-GSQ-RCO-IQ3_S'; H={'Authorization':'Bearer '+KEY}; T=json.load(open('targets.json'))
def enc(im,fmt='JPEG'):
    f=io.BytesIO(); im.save(f,fmt,quality=85); return f'data:image/{fmt.lower()};base64,'+base64.b64encode(f.getvalue()).decode()
def ask(url,txt,think=False,mt=120,imgfirst=True):
    c=[{'type':'image_url','image_url':{'url':url}},{'type':'text','text':txt}]
    r=httpx.post(API+'/v1/chat/completions',headers=H,timeout=200,json=dict(model=M,max_tokens=mt,temperature=0.0,chat_template_kwargs={'enable_thinking':think},messages=[{'role':'user','content':c if imgfirst else c[::-1]}]))
    r.raise_for_status(); return r.json()['choices'][0]['message']['content'] or ''
def pt(o):
    n=re.findall(r'-?\d+(?:\.\d+)?',o.split('point_2d')[-1].split('bbox_2d')[-1]); return list(map(float,n[:4]))
# synthetic grid
W,Hh=1920,1080; im=Image.new('RGB',(W,Hh),'white'); d=ImageDraw.Draw(im); F=ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',28)
pos={}
for i,(x,y) in enumerate([(200,150),(960,150),(1700,150),(200,540),(960,540),(1700,540),(200,950),(960,950),(1700,950)]):
    n='ABCDEFGHI'[i]*2; pos[n]=(x,y); d.rounded_rectangle([x-80,y-35,x+80,y+35],8,fill='#3366cc'); d.text((x,y),n,font=F,fill='white',anchor='mm')
u=enc(im)
print('describe:',ask(u,'Describe the layout of this image briefly.')[:300])
for n,(x,y) in pos.items(): print(n,'true',round(x/W*1000),round(y/Hh*1000),'got',ask(u,f'Locate the button "{n}". Output only JSON: {{"point_2d": [x, y]}} with coordinates normalized to 0-1000.')[:80].replace('\n',' '))
P={'simple':'Click on “{t}”. Reply only: click X Y, integers normalized 0-1000.','json':'Locate the element with text “{t}”. Output only JSON: {{"point_2d": [x, y], "label": "..."}}, coordinates normalized to 0-1000.','bbox':'Locate the element with text “{t}”, output its bbox coordinates in JSON: [{{"bbox_2d": [x1,y1,x2,y2]}}]'}
c={}
for name,p in P.items():
    h=0;ex=[]
    for x in T:
        k=x['page']
        if k not in c: c[k]=enc(Image.open(f'shots/{k}.png').convert('RGB').resize((1920,1080),Image.LANCZOS))
        o=ask(c[k],p.format(t=x['t'])); v=pt(o); L,t,R,B=x['b']; ok=False
        if len(v)>=2:
            if name=='bbox' and len(v)==4: v=[(v[0]+v[2])/2,(v[1]+v[3])/2]
            X,Y=v[0]*1.92,v[1]*1.08; ok=L-2<=X<=R+2 and t-2<=Y<=B+2
            if not ok and len(ex)<8: ex.append((x['t'][:16],'true',round((L+R)/3.84),round((t+B)/2.16),'got',v[:2]))
        h+=ok
    print(name,h,'/',len(T),ex,flush=True)
