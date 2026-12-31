"""Associate speech across pauses. Each note has a source time and a release time."""
from dataclasses import dataclass
import asyncio
import re
from time import monotonic

import numpy as np
from client import SR
from join import boundary, connect
from transcribe import review, classify


def words(text):
    return re.sub(r'[\W_]+','',text).casefold()


def corroborated(stage):
    """Require independent word agreement after the whole utterance was heard."""
    decision=stage.get('review',{})
    if decision.get('tag')!='NO' or stage['cut'] or not words(decision.get('text','')):
        return False
    fc=stage['fc']
    if fc['warn'] or len(fc['calls'])!=1:
        return False
    call=fc['calls'][0]
    q=(call.get('arguments') or {}).get('request')
    return call.get('name')=='do' and isinstance(q,str) and words(q)==words(decision['text'])


@dataclass
class Part:
    samples: np.ndarray
    start: int
    heard: float
    end: float
    text: str
    tag: str
    cut: bool
    count: int = 1
    carry_text: bool = False
    fallback: str = ''

    @property
    def complete(self):
        return self.tag=='YES' and not self.cut and bool(self.text)


class Conversation:
    def __init__(self,out,epoch,real_time,apps,*,wait=3.3):
        self.out=out
        self.epoch=epoch
        self.real_time=real_time
        self.apps=apps
        self.hold=wait
        self.pending=None
        self.deadline=0.
        self.ready=0.

    async def publish(self,at):
        part=self.pending
        if part is None:return
        text=part.text if part.complete else part.fallback
        at=max(at,self.ready)
        if text and not part.cut:
            if self.real_time:
                await asyncio.sleep(max(0.,self.epoch+at-monotonic()))
                at=monotonic()-self.epoch
            self.out['accepted'].append(dict(text=text,heard=part.heard,at=at))
        self.pending=None

    async def before(self,confirmed):
        if self.pending is not None and confirmed>self.deadline:
            await self.publish(self.deadline)

    async def recheck(self,left,right,samples,tail):
        # Limit acoustic replay even for long runs of non-command chatter.
        extended=left.carry_text or len(left.samples)+len(samples)+round(.18*SR)>20*SR
        if extended:
            start=monotonic()
            text=left.text+right.text
            tag=await classify(text)
            cost=monotonic()-start
            result=dict(text=text,tag=tag,seconds=cost,ms=[round(1000*cost)])
            kept=right.samples
        else:
            combined=connect([left.samples,samples])
            result=await review(combined,self.apps)
            kept=combined[:-tail] if tail else combined
        self.out['ms'].extend(result['ms'])
        return result,kept,extended

    async def reconcile(self,left,right,samples,tail,stage):
        rel=await boundary(left.text,right.text)
        self.out['ms'].append(round(rel['seconds']*1000))
        stage['relation']=rel
        independent=rel['label']=='NEW'
        if independent and left.complete and right.complete:
            return right,True
        result,kept,extended=await self.recheck(left,right,samples,tail)
        stage['joint']=result
        text=result['text']
        tag=result['tag']
        if independent and tag=='NO' and not left.complete:
            return right,True
        if left.complete:
            # A suffix can change a command even when it cannot be executed
            # alone. Keep the restriction if the joint ASR lost the ending.
            if words(right.text) and not words(text).endswith(words(right.text)):
                text=left.text+right.text
            if tag=='NO':tag='YES'
        if tag=='NO' and left.count>=2:
            right.tag='NO'
            return right,False
        return Part(kept,left.start,right.heard,right.end,text,tag,right.cut,
                    count=left.count+1,carry_text=extended),False

    async def advance(self,span,samples,stage,free,*,anchor=None):
        decision=stage.get('review',{})
        text=decision.get('text') or stage.get('primary','')
        tag=decision.get('tag','YES' if stage['note'] else 'NO')
        if corroborated(stage):
            tag='YES'
            stage['agreed']=True
        now=Part(samples[:span.end-span.start],anchor if anchor is not None else span.start,span.heard/SR,span.end/SR,
                 text,tag,stage['cut'])
        prev=self.pending
        if prev is not None:
            start=monotonic()
            now,separate=await self.reconcile(prev,now,samples,span.heard-span.end,stage)
            free=monotonic()-self.epoch if self.real_time else free+monotonic()-start
            if separate:
                await self.publish(free)
        self.pending=now
        stage.update(provisional=now.text if now.complete else '',parts=now.count,assessed=free)
        self.ready=free
        self.deadline=now.end+(20. if now.tag=='WAIT' else self.hold)
        return free
