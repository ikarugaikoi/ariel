"""Optional local screen reading with automatic fallback on unavailable frameworks."""
from functools import lru_cache
from time import monotonic
from choose import choose
from readscreen import reader, decisive, resolve
import screen, sheet

@lru_cache(maxsize=3)
def page(key):
    from glyph import Page
    return Page(key[0])


def strong(points, target):
    if not points:return False
    score,_,_,_,_,rendered,ncc,*_=points[0]
    # Require a near-exact raster on the full label, far from any runner-up.
    full=rendered.casefold()==' '.join(target.split()).casefold()
    gap=score-points[1][0] if len(points)>1 else 1.
    return full and ncc>=.90 and gap>=.10


async def predict(path, text, mode='auto'):
    started=monotonic()
    if not text.strip():
        return dict(x=None,y=None,ms=[],error='empty_target'), {}
    index=reader.get(path)
    match=index.find(text) if index else None
    lookup=monotonic()-started
    points=[]; selection={}; focus={}; result={}
    if decisive(text,match):
        decision=match.x,match.y,'ocr'
    else:
        from numerals import rerank
        search=page(reader._key(path))
        points=rerank(search,text,search.find(text))
        decision=resolve(text,points,match)
        if decision is None and strong(points,text):
            decision=*points[0][1:3],'raster'
    spent=monotonic()-started
    if decision is None and points:
        selection=await sheet.choose(path,text,points)
        j=selection.get('pick')
        if j is not None:
            decision=*points[j][1:3],'enlarged'
    if decision is None:
        # No suitable text. The model has to reason about the original UI.
        result,focus=await screen.predict(path,text)
        hint=result['x'],result['y']
        decision=resolve(text,points,match,hint) or choose(text,points,hint)
    x,y,why=decision
    ms=[round(spent*1000)]+selection.get('ms',[])+result.get('ms',[])
    detail=dict(source=why,candidates=points,drawn=spent,lookup=lookup,read=selection,
                ocr_score=match.score if match else None,full=focus,wall=monotonic()-started)
    return dict(x=x,y=y,ms=ms,error=None if x is not None else 'no_valid_point'),detail
