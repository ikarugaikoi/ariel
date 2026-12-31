"""Inspect enlarged pixels from the original screen. No model sees match scores."""
import base64
from functools import lru_cache
import io
import random
from time import monotonic
from PIL import Image,ImageDraw,ImageFont
from client import decide, fn

P = ('你负责核对屏幕文字。图中每个编号对应一行放大的截图，比较每行中间的文字。'
     '从中选出与用户指定的目标文字完全相符的一行，注意区分数字、拼写、符号以及开头和结尾。'
     '忽略大小写，优先选单独的完整按钮或链接。如果没有匹配，选0。只调用一次 pick，不说话。')
T = [fn('pick','选出文字匹配的编号',id=dict(type='integer',description='编号，0 表示没有匹配'))]
FONT=ImageFont.truetype('/System/Library/Fonts/SFNS.ttf',52)
@lru_cache(maxsize=2)
def shot(file):
    return Image.open(file).convert('RGB')

def draw(file,points):
    src=shot(file)
    sheet=Image.new('RGB',(896,896),(240,244,247))
    pen=ImageDraw.Draw(sheet)
    for j,point in enumerate(points):
        _,x,y,face,sz,txt,*more=point
        halfh=max(11,round(sz*.91))
        halfw=max(64,min(174,round(sz*max(4,min(len(txt)*.45+2,9)))))
        x,y=round(x),round(y)
        crop=src.crop((x-halfw,y-halfh,x+halfw,y+halfh))
        scale=min(100/crop.height,776/crop.width)
        crop=crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.LANCZOS)
        mid=56+j*112
        pen.rounded_rectangle((10,mid-42,83,mid+42),radius=10,fill='#172c49')
        pen.text((46,mid),str(j+1),'white',anchor='mm',font=FONT)
        sheet.paste(crop,(488-crop.width//2,mid-crop.height//2))
    buf=io.BytesIO()
    sheet.save(buf,'JPEG',quality=96,subsampling=0)
    return base64.b64encode(buf.getvalue()).decode()


async def choose(file,target,points):
    start=monotonic()
    indices=list(range(len(points)))
    random.Random(target).shuffle(indices)
    picture=draw(file,[points[j] for j in indices])
    call,result=await decide(picture,5,'请查找文字 “'+target+'”，选出正确编号。',P,T)
    ident=(call.get('arguments') or {}).get('id')
    index=indices[ident-1] if type(ident) is int and 0<ident<=len(indices) else None
    return dict(pick=index,order=indices,ms=result['ms'],calls=result['calls'],
                acknowledged=result['acknowledged'],wall=monotonic()-start)
