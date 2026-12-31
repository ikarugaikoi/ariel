"""Everyday jobs, done by the real model and the real program in a made-up Mac. Nothing on the Mac is touched.

The yardstick for speed: how long from the sentence to the finished job, how many clicks it took, how many went wrong.
Pages answer a click after 0.08-0.7 s, one in ten after 1.3-2 s, as real ones do. About half the controls tell macOS their name.
Needs the program of 28 December 2026, which is not published. It was run so: SRC=src SKYDIVE_ALLOWED_HOSTS=testserver python <here>/work.py [seed]   SET=2 = the music player.
Waits until nobody uses the model.
"""
import io,os,random,re,zlib,statistics as st,subprocess,sys,tempfile,threading,time
sys.path.insert(0,os.environ.get('SRC','src')); sys.path.insert(0,'.')
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[3]/'bench/desktop')); from give_way import LOG
used=lambda: sum(l.startswith(('[ASR timing]','[voice]','[FAST','[REFLECT')) for l in open(LOG,errors='ignore'))
def others():
    for l in subprocess.run(['ps','-axo','pid,command'],capture_output=True,text=True).stdout.splitlines()[1:]:
        w=l.split()
        if len(w)>2 and w[1].endswith('ython') and int(w[0])!=os.getpid() and re.search(r'(work|game|trace)\.py',w[2]): return True
    return False
busy=lambda: sum(l.startswith(('[voice] plan','[FAST','[REFLECT')) for l in open(LOG,errors='ignore'))  # these take the model away from us
def quiet(secs):
    """Waits until the real Ariel and the other tests have been silent for this long: neither slows the other down."""
    n=used(); since=t0=time.time()
    while time.time()-since<secs:
        time.sleep(.5)
        if used()!=n or others(): n=used(); since=time.time()
        if time.time()-t0>float(os.environ.get('PATIENCE','60')): print('the model is in use, not tested',flush=True); os._exit(3)
quiet(float(os.environ.get('QUIET_FOR','12')))
from PIL import Image,ImageDraw,ImageFont
from starlette.testclient import TestClient
from skydive_agent.actions import local_guard as g, screens
from skydive_agent.agent.runtime import SkyDiveRuntime
from skydive_agent.api.server import create_app
from skydive_agent.api.skydive_session import MEDIA_HEADER
from skydive_agent.audio.asr import MockASR
from skydive_agent.config import load_config
from skydive_agent.context.history_store import HistoryStore
seed=int(sys.argv[1]) if len(sys.argv)>1 else 1; R=random.Random(seed); HOLD=random.Random()
FT=lambda s: ImageFont.truetype('/System/Library/Fonts/Hiragino Sans GB.ttc',s); F16,F20,F24,F34=FT(15),FT(19),FT(23),FT(32)
SIDE=['Wi-Fi','蓝牙','网络','通知','声音','专注模式','屏幕使用时间','通用','外观','辅助功能','控制中心','Siri','隐私与安全性','桌面与程序坞','显示器','墙纸','电池','键盘']
ROWS={'Wi-Fi':['加入其他网络…','高级…'],'蓝牙':['@bt'],'网络':['防火墙','VPN','以太网'],'通知':['日历','邮件','信息','提醒事项'],'声音':['@snd'],'专注模式':['勿扰模式','工作','睡眠'],'屏幕使用时间':['App 限额','停用时间'],
 '通用':['关于本机','软件更新','储存空间','隔空投送与接力','登录项与扩展','语言与地区','日期与时间','共享','时间机器'],'外观':['浅色','深色','自动'],'辅助功能':['旁白','缩放','显示'],'控制中心':['时钟选项…'],'Siri':['Siri 声音'],'隐私与安全性':['定位服务','通讯录','日历','照片'],
 '桌面与程序坞':['快捷键…','触发角…'],'显示器':['高级…','夜览…'],'墙纸':['添加照片…'],'电池':['选项…'],'键盘':['文字替换…','键盘快捷键…','听写','输入法'],'文字替换…':['添加','移除'],'邮件':['@mail'],'储存空间':['建议','废纸篓','文稿'],'软件更新':['自动更新','立即检查'],'触发角…':['左上角','右上角','左下角','右下角']}
NEWS=[('为什么越来越多的城市重新铺设有轨电车','212 点 · 作者 linmu · 3 小时前','87 条评论'),('一个人维护十年的开源字体','148 点 · 作者 ohara · 5 小时前','41 条评论'),('深海热泉旁发现新的细菌群落','96 点 · 作者 kestrel · 2 小时前','19 条评论'),('旧笔记本改成家庭服务器的记录','305 点 · 作者 baoz · 8 小时前','133 条评论'),('手冲咖啡的水温到底有多重要','77 点 · 作者 mizu · 1 小时前','56 条评论'),('写给初学者的天文摄影指南','188 点 · 作者 nova · 6 小时前','28 条评论')]
LISTS={'雨天':['檐下','慢车站','伞的影子','积水'],'跑步':['第七公里','顺风','白线','冲刺'],'深夜':['台灯','末班电车','半杯水','天亮以前']}; ALBUMS=['夜航','盐与光','旧信箱','北窗','远山','折返点']
class World:
    def __init__(s): s.app='设置'; s.page='通用'; s.trail=[]; s.flags={'bt':True,'mail':True,'snd':'输出'}; s.news='list'; s.seq=0; s.t0=time.monotonic(); s.lock=threading.RLock(); s.clicks=[]; s.log=[]; s.pending=0; s.pressed=None; s.video=False; s.tab='专辑'; s.playing=None; s.dialog=False
    def controls(s):
        "rect, text, what it does"
        c=[]
        if s.app=='音乐':
            if s.dialog: return [((1010,560,1110,598),'取消',('dialog',None)),((1130,560,1230,598),'创建',('dialog','made'))]
            for i,t in enumerate(['专辑',*LISTS,'偏好设置']): c.append(((260,150+i*50,470,190+i*50),t,('tab',t)))
            c.append(((260,440,470,478),'新建播放列表',('dialog','open')))
            if s.tab in LISTS: c+=[((520,180+i*56,1600,226+i*56),t,('play',s.tab,i)) for i,t in enumerate(LISTS[s.tab])]
            elif s.tab=='专辑': c+=[((520+(i%3)*360,170+(i//3)*330,840+(i%3)*360,470+(i//3)*330),t,('tab','专辑·'+t)) for i,t in enumerate(ALBUMS)]
            elif s.tab=='偏好设置': c+=[((1420,184,1472,212),'高音质',('flip','hq')),((1420,240,1472,268),'自动播放',('flip','auto'))]
            c+=[((900,900,1000,944),'暂停' if s.playing and s.playing[2] else '播放',('toggle',)),((1020,900,1130,944),'下一首',('next',)),((1400,900,1540,944),'随机播放',('flip','shuffle'))]
        elif s.app=='设置':
            for i,t in enumerate(SIDE): c.append(((330,150+i*42,620,150+i*42+38),t,('page',t)))
            if s.trail: c.append(((650,112,690,146),'‹',('back',)))
            y=190
            for t in ROWS.get(s.page,[]):
                if t=='@bt': c.append(((1230,190,1410,232),'关闭蓝牙' if s.flags['bt'] else '打开蓝牙',('flip','bt')))
                elif t=='@mail': c.append(((1190,190,1410,232),'关闭通知' if s.flags['mail'] else '允许通知',('flip','mail')))
                elif t=='@snd': c+= [((820,180,960,216),'输出',('set','snd','输出')),((960,180,1100,216),'输入',('set','snd','输入'))]
                else: c.append(((660,y,1420,y+46),t,('sub',t))); y+=52
        else:
            if s.news=='list':
                for i,(t,a,k) in enumerate(NEWS): c.append(((360,170+i*74,360+len(t)*24,200+i*74),t,('news',i,'text'))); c.append(((640,204+i*74,740,224+i*74),k,('news',i,'comments')))
            else:
                c.append(((340,118,430,146),'‹ 返回',('list',)))
                if s.news[1]=='text': c.append(((360,640,480,668),NEWS[s.news[0]][2],('news',s.news[0],'comments')))
                else: c.append(((360,190,470,222),'写评论',('write',)))
        return c
    def draw(s):
        im=Image.new('RGB',(1920,1080),(120,140,170)); d=ImageDraw.Draw(im); d.rectangle((0,0,1920,26),fill=(235,235,238)); d.text((20,4),f'  { {"设置":"系统设置","网页":"Safari浏览器","音乐":"音乐"}[s.app] }   文件  编辑  显示  窗口  帮助',font=F16,fill='black')
        for i in range(5): d.rounded_rectangle((1770,60+i*110,1840,120+i*110),8,fill=(90,150,230)); d.text((1765,124+i*110),f'文稿 {i+1}',font=F16,fill='white')
        if s.app=='音乐':
            d.rounded_rectangle((240,60,1660,970),14,fill=(28,28,32)); d.rectangle((240,110,490,960),fill=(40,40,46)); d.text((520,112),s.tab.replace('专辑·','专辑 · '),font=F34,fill='white'); d.rectangle((490,880,1660,960),fill=(20,20,24))
            for (l,t,r,b),x,do in s.controls() if not s.dialog else []:
                if do[0]=='flip' and do[1] in ('hq','auto'): on=s.flags[do[1]]; d.text((530,t+2),x,font=F20,fill='white'); d.rounded_rectangle((l,t,r,b),14,fill=(50,200,90) if on else (90,90,96)); d.ellipse((r-27 if on else l+2,t+2,r-3 if on else l+26,b-2),fill='white'); continue
                if s.tab=='专辑' and x in ALBUMS: d.rounded_rectangle((l,t,r-60,b-40),10,fill=(60+20*ALBUMS.index(x),80,140)); d.text((l+4,b-34),x,font=F20,fill='white'); continue
                on=(do[0]=='tab' and s.tab.startswith(x)) or (do[0]=='flip' and s.flags['shuffle']); d.rounded_rectangle((l,t,r,b),8,fill=(180,50,70) if on else (52,52,60)); d.text((l+14,t+9),x,font=F20,fill='white')
                if do[0]=='play': d.text((r-90,t+12),f'3:{17+do[2]*9}',font=F16,fill='gray')
            if s.playing: d.text((520,910),('正在播放：' if s.playing[2] else '已暂停：')+LISTS[s.playing[0]][s.playing[1]],font=F20,fill='white')
            if s.dialog: d.rounded_rectangle((680,400,1250,620),14,fill=(70,70,78)); d.text((710,424),'新建播放列表',font=F24,fill='white'); d.rounded_rectangle((710,480,1220,520),6,fill='white'); d.rounded_rectangle((1010,560,1110,598),8,fill=(110,110,118)); d.text((1038,568),'取消',font=F20,fill='white'); d.rounded_rectangle((1130,560,1230,598),8,fill=(180,50,70)); d.text((1160,568),'创建',font=F20,fill='white')
        elif s.app=='设置':
            d.rounded_rectangle((310,90,1450,940),14,fill=(246,246,248)); d.rectangle((310,140,630,930),fill=(232,232,236)); d.text((710,112),s.page,font=F24,fill='black')
            for (l,t,r,b),x,do in s.controls():
                side=l==330
                if side and x==(s.trail[0] if s.trail else s.page): d.rounded_rectangle((l,t,r,b),6,fill=(60,120,240))
                if not side: d.rounded_rectangle((l,t,r,b),8,fill=(60,120,240) if do[0]=='set' and s.flags['snd']==x else 'white',outline=(205,205,210))
                d.text((l+(40 if side else 14),t+8),x,font=F20,fill='white' if (side and x==(s.trail[0] if s.trail else s.page)) or (do[0]=='set' and s.flags['snd']==x) else 'black')
                if do[0]=='sub': d.text((r-24,t+8),'›',font=F20,fill='gray')
            if s.page=='蓝牙': d.text((670,196),'蓝牙   '+('已打开' if s.flags['bt'] else '已关闭'),font=F20,fill='black')
            if s.page=='邮件': d.text((670,196),'邮件通知   '+('已允许' if s.flags['mail'] else '已关闭'),font=F20,fill='black')
            if s.page=='声音': d.text((670,250),('输出设备：扬声器' if s.flags['snd']=='输出' else '输入设备：麦克风    输入音量'),font=F20,fill='black')
        else:
            d.rounded_rectangle((310,40,1500,1000),14,fill='white'); d.rounded_rectangle((640,54,1180,86),8,fill=(236,236,240)); d.text((840,60),'news.example.com',font=F16,fill='black')
            if s.news=='list':
                d.text((360,116),'今日新闻',font=F34,fill='black')
                for i,(t,a,k) in enumerate(NEWS): d.text((330,174+i*74),f'{i+1}.',font=F20,fill='gray'); d.text((360,170+i*74),t,font=F24,fill='black'); d.text((362,206+i*74),a,font=F16,fill='gray'); d.text((640,206+i*74),k,font=F16,fill=(40,90,200))
            else:
                i,v=s.news; t,a,k=NEWS[i]; d.text((344,122),'‹ 返回',font=F16,fill=(40,90,200)); d.text((360,150),t if v=='text' else '评论 · '+t,font=F24,fill='black')
                if v=='text':
                    for j in range(9): d.text((360,220+j*42),'这里是正文的一行文字，用来把页面填满，内容并不重要，读到这里就可以了。',font=F20,fill=(60,60,60))
                    d.text((362,644),k,font=F20,fill=(40,90,200))
                else: d.rounded_rectangle((360,190,470,222),6,fill=(60,120,240)); d.text((376,196),'写评论',font=F20,fill='white'); [d.text((362,250+j*60),f'读者 {j+1}：写得很清楚，谢谢分享。',font=F20,fill=(60,60,60)) for j in range(7)]
        d.rectangle((1880,1060,1919,1079),fill=tuple(c+HOLD.randrange(12) for c in (120,140,170)))  # never the same picture twice, too faint to count as a change
        if s.pressed: (l,t,r,b),x=s.pressed; d.rounded_rectangle((l,t,r,b),6,fill=(60,120,240)); d.text((l+(40 if l==330 else 14),t+(8 if b-t>30 else 0)),x,font=F20,fill='white')  # many controls light up at once, the page follows later
        if s.video: d.rectangle((1500,480,1860,690),fill=(20,20,30)); [d.ellipse((lambda x,y:(x,y,x+60,y+60))(1500+HOLD.randrange(300),480+HOLD.randrange(150)),fill=tuple(HOLD.randrange(256) for _ in range(3))) for _ in range(9)]
        b=io.BytesIO(); im.save(b,'JPEG',quality=80); return b.getvalue()
    sent=None
    def send(s,jpg=None): s.seq+=1; s.ws.send_bytes(MEDIA_HEADER.pack(1,time.monotonic()-s.t0,s.seq)+(jpg or s.draw())); return s.seq
    def show(s,first=False):
        """As the app does it: a picture is only sent by itself when at least 0.4 % of a 64x36 grid has changed since the last one sent."""
        with s.lock:
            jpg=s.draw(); ratio=1.0 if first else SkyDiveRuntime._visual_diff_ratio(s.sent,jpg)
            if ratio<.004: return
            s.sent=jpg; q=s.send(jpg); s.ws.send_json({'type':'media.frame.meta','data':{'seq':q,'display':DID,'display_bounds':[0,0,1920,1080],'change_ratio':ratio,'changed_rect':[310,90,1140,850]}})
    def at(s,x,y): return next((c for c in s.controls() if c[0][0]<=x<=c[0][2] and c[0][1]<=y<=c[0][3]),None)
    def named(s,x,y):
        c=s.at(x,y); return c[1] if c and sum(map(ord,c[1]))%100<55 else ''
    def click(s,x,y,twice=False):
        with s.lock:
            c=s.at(x,y); s.clicks.append((round(time.monotonic()-s.t0,2),c[1] if c else None,s.pending>0))
            if not c: return
            if R.random()<.6: s.pressed=(c[0],c[1]); s.show()
            s.pending+=1; threading.Timer(R.uniform(1.3,2.0) if R.random()<.1 else R.uniform(.08,.7),lambda: [s.do(c[2]) for _ in range(1+(twice and c[2][0] in ('flip','toggle','next')))]).start()
    def do(s,a):
        with s.lock:
            s.pending=max(0,s.pending-1); s.pressed=None; k=a[0]
            if k=='page': s.page=a[1]; s.trail=[]
            elif k=='sub' and (a[1] in ROWS or True): s.trail=(s.trail or [s.page])+[a[1]]; s.page=a[1]
            elif k=='back': s.trail=s.trail[:-1]; s.page=s.trail[-1] if s.trail else s.page; s.trail=s.trail if len(s.trail)>1 else []
            elif k=='flip': s.flags[a[1]]=not s.flags[a[1]]
            elif k=='set': s.flags[a[1]]=a[2]
            elif k=='news': s.news=(a[1],a[2])
            elif k=='list': s.news='list'
            elif k=='tab': s.tab=a[1]
            elif k=='play': s.playing=(a[1],a[2],True)
            elif k=='toggle': s.playing=(*s.playing[:2],not s.playing[2]) if s.playing else (s.tab if s.tab in LISTS else '雨天',0,True)
            elif k=='next' and s.playing: s.playing=(s.playing[0],(s.playing[1]+1)%4,True)
            elif k=='dialog': s.dialog=a[1]=='open'
            elif k=='write': s.news=(s.news[0],'comments')
            s.log.append((time.monotonic(),s.app,s.page,dict(s.flags),s.news,s.tab,s.playing,s.dialog)); s.show()
JOBS=[('打开声音设置，切到输入那一页','设置',lambda w:w.page=='声音' and w.flags['snd']=='输入',2),('去通用里面，点开储存空间','设置',lambda w:w.page=='储存空间',2),('把蓝牙关掉','设置',lambda w:not w.flags['bt'],2),
 ('打开键盘设置，点文字替换，再点添加','设置',lambda w:w.page=='添加',3),('去通知里，把邮件的通知关掉','设置',lambda w:not w.flags['mail'],3),('点一下显示器，再点夜览','设置',lambda w:w.page=='夜览…',2),
 ('看一下桌面与程序坞里的触发角','设置',lambda w:w.page=='触发角…',2),('打开隐私与安全性，点定位服务','设置',lambda w:w.page=='定位服务',2),('点开第三条新闻','网页',lambda w:w.news==(2,'text'),1),('打开旧笔记本改服务器那条的评论','网页',lambda w:w.news==(3,'comments'),1),
 ('点开有轨电车那篇，然后看它的评论','网页',lambda w:w.news==(0,'comments'),2),('点开天文摄影那篇，再返回列表','网页',lambda w:w.news=='list' and any(l[4]==(5,'text') for l in w.log),2)]
import Quartz; DID=int(Quartz.CGMainDisplayID()); _b=Quartz.CGDisplayBounds(DID)
if (_b.size.width,_b.size.height)!=(1920,1080): Quartz.CGDisplayBounds=lambda i: Quartz.CGRectMake(0,0,1920,1080)
if os.environ.get('SET')=='2': JOBS=[('打开雨天歌单，播放第二首','音乐',lambda w:bool(w.playing) and w.playing[:2]==('雨天',1),2),('把随机播放打开','音乐',lambda w:w.flags['shuffle'],1),('新建一个播放列表，弹出来之后点取消','音乐',lambda w:not w.dialog and any(l[7] for l in w.log),2),
 ('去专辑页，点开夜航这张','音乐',lambda w:w.tab=='专辑·夜航',1),('播放跑步歌单的第一首，然后暂停','音乐',lambda w:w.playing==('跑步',0,False),3),('去偏好设置里把高音质关掉','音乐',lambda w:not w.flags['hq'],2),('放深夜歌单里的末班电车，再切到下一首','音乐',lambda w:w.playing==('深夜',2,True),3),
 ('看看北窗这张专辑','音乐',lambda w:w.tab=='专辑·北窗',1)]
W=World()
def near(p): return min(((r[0]+r[2])/2-p[0])**2+((r[1]+r[3])/2-p[1])**2 for r,_,_ in W.controls())
def gather(verb,points,*a):
    t=W.named(*points[0]) if points else ''; return {'app':'com.apple.systempreferences','owner':'com.apple.systempreferences','role':'AXButton' if t else 'AXGroup','label':t,'inherited':False,'pid':4242}
for k,v in {'gather':gather,'typing_goes_to_us':lambda:False,'front_pid':lambda:None,'wait_for_idle_mouse':lambda *a:(True,False),'pointer_position':lambda:(0,0),'return_pointer':lambda p:None,'press_instead_of_click':lambda *a:False,'quiet_click':lambda f:False}.items(): setattr(g,k,v)
def is_named(x,y,name,bounds):
    a,b=g._letters(name),g._letters(W.named(x*1.92,y*1.08)); return bool(a and b) and (a==b or (min(len(a),len(b))>=3 and (a in b or b in a)))
g.is_named=is_named; screens.displays=lambda:{DID:(0,0,1920,1080)}; screens.front_window=lambda:None
from skydive_agent.api import skydive_session as SS
from skydive_agent.agent import runtime as RT
from skydive_agent.types import ActionResult
class Pretend:
    async def execute(self,cmd,frame): return ActionResult(command=cmd,ok=True,elapsed_ms=1.0)
for c_ in vars(SS).values():
    if isinstance(c_,type) and hasattr(c_,'_local_executor'): c_._local_executor=lambda self: Pretend()
RT.match_app_inside=lambda goal: None; RT.match_open_app=lambda goal: None; RT.match_shortcut=lambda goal: None
from skydive_agent.llm.client import UnifiedDualModeLLM as U
COST={'looks':0,'look_s':0.0,'second':0,'second_s':0.0,'fresh':[]}; raw_=U._stream_fast_action_raw
async def raw(self,ms):
    t=time.perf_counter()
    async for d in raw_(self,ms): yield d
    COST['looks']+=1; COST['look_s']+=time.perf_counter()-t; u=self.last_usage or {}; COST['fresh'].append((u.get('prompt_tokens') or 0)-((u.get('prompt_tokens_details') or {}).get('cached_tokens') or 0))
U._stream_fast_action_raw=raw
import httpx; post_=httpx.AsyncClient.post
async def post(self,url,**k):
    t=time.perf_counter(); r=await post_(self,url,**k)
    if 'Locate the element' in str(k.get('json',{}).get('messages',''))[-400:]: COST['second']+=1; COST['second_s']+=time.perf_counter()-t
    return r
httpx.AsyncClient.post=post
SRC=os.environ.get('SRC','src'); cfg=load_config(os.environ.get('CFG') or ('config.toml' if SRC=='src' else os.path.join(os.path.dirname(SRC),'config_start.toml'))); tmp=tempfile.mkdtemp(); cfg.context.runs_dir=tmp; cfg.agent.restore_recent_memory=False
app=create_app(runtime=SkyDiveRuntime(cfg,asr=MockASR(''),history=HistoryStore(tmp,session_id='w')))
def playing_video():
    while True:
        time.sleep(.2)
        if W.video and getattr(W,'ws',None): W.show()
threading.Thread(target=playing_video,daemon=True).start()
start=used(); rows=[]; order=JOBS[:]; R.shuffle(order)
if os.environ.get('JOBS'): order=order[:int(os.environ['JOBS'])]
with TestClient(app,base_url='http://127.0.0.1') as c, c.websocket_connect('/v1/session') as ws:
    W.ws=ws; ws.send_json({'type':'session.create','data':{'mode':'drive','live':False,'capabilities':['fresh_frame'],'displays':[{'id':DID,'width_pt':1920,'height_pt':1080,'scale':1.0,'origin':[0,0]}]}})
    todo=[(j,0) for j in order]; hist=lambda: sum(open(os.path.join(r,f)).read().count('LOW_THINK_REFLECT') for r,_,fs in os.walk(tmp) for f in fs if f=='history.txt'); thought=0
    while todo:
        (said,where,ok,least),tries=todo.pop(0); quiet(3); met=busy(); kept={k:(v[:] if isinstance(v,list) else v) for k,v in COST.items()}; h0=hist()
        with W.lock: W.pressed=None; W.video=zlib.crc32(said.encode())%4==0; W.app=where; W.page='外观'; W.trail=[]; W.flags={'bt':True,'mail':True,'snd':'输出','hq':True,'auto':False,'shuffle':False}; W.tab='专辑'; W.playing=None; W.dialog=False; W.news='list'; W.clicks=[]; W.log=[]
        W.show(True); time.sleep(.9); t0=time.monotonic(); won=[None]; ws.send_json({'type':'input.text.append','data':{'text':said}}); stop=threading.Timer(25,lambda: ws.send_json({'type':'computer.input.nack','data':{'scope':'user'}})); stop.start(); say=[]
        while True:
            ev=ws.receive_json(); k=ev['type']
            if won[0] is None:
                hit=next((l for l in W.log if ok(type('S',(),dict(page=l[2],flags=l[3],news=l[4],tab=l[5],playing=l[6],dialog=l[7],log=W.log[:W.log.index(l)+1])))),None)
                if hit: won[0]=hit[0]-t0
            if k=='say': say.append(ev['data']['text'])
            elif k=='media.frame.request':
                with W.lock: q=W.send(); ws.send_json({'type':'media.frame.result','data':{'request_id':ev['data']['request_id'],'ok':True,'seq':q,'display':DID,'display_bounds':[0,0,1920,1080]}})
            elif k=='computer.commands':
                for x in ev['data']['cmds']:
                    time.sleep(.045); m=re.match(r'(click|double) (\d+) (\d+)',x['line'])
                    if m: W.click(int(m[2]),int(m[3]),m[1]=='double')
                    ws.send_json({'type':'computer.command.results','data':{'results':[{'cmd_id':x['cmd_id'],'ok':True,'exec_ms':45}]}})
            elif k=='task.outcome': break
        stop.cancel(); time.sleep(.75)
        if busy()!=met and tries<4: print('again',said,flush=True); COST.update(kept); todo.append(((said,where,ok,least),tries+1)); continue
        thought+=hist()-h0; final=ok(W); hit=next((l for l in W.log if ok(type('S',(),dict(page=l[2],flags=l[3],news=l[4],tab=l[5],playing=l[6],dialog=l[7],log=W.log[:W.log.index(l)+1])))),None)
        rows.append((said,final,round(hit[0]-t0,2) if hit else None,round(time.monotonic()-.75-t0,2),len(W.clicks),least,sum(1 for x in W.clicks if x[2]),[f'{x[1]} {x[0]-(t0-W.t0):.1f}' for x in W.clicks],(say or [''])[-1][:40]))
        print('ok ' if final else 'BAD',rows[-1],flush=True)
good=[r for r in rows if r[1]]
print(f"RESULT done {len(good)}/{len(rows)} | sentence to finished job: median {st.median(r[2] for r in good):.2f} s, sum {sum(r[2] for r in good):.1f} | until Ariel is free: median {st.median(r[3] for r in rows):.2f} s, sum {sum(r[3] for r in rows):.1f} | clicks {sum(r[4] for r in rows)} (needed {sum(r[5] for r in rows)}), while the page was still answering {sum(r[6] for r in rows)} | looks {COST['looks']} of {1000*COST['look_s']/max(1,COST['looks']):.0f} ms, re-read {st.median(COST['fresh']):.0f} | second looks {COST['second']} of {1000*COST['second_s']/max(1,COST['second']):.0f} ms | pauses to think {thought} | real use meanwhile {used()-start}")
sys.stdout.flush(); os._exit(0)
