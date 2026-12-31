"""Causal speech boundaries plus MiniCPM's own decision to record or wait."""
import json
from pathlib import Path

import numpy as np
from client import SR, clip, fn, quiet, session
from gate import segments, truncated
from time import monotonic
import asyncio
import runtime
from transcribe import review, classify
from conversation import Conversation

APPS = json.loads(Path(__file__).with_name('apps.example.json').read_text())
PROMPT = ('你是这台 Mac 的语音指令记录员。你一直在听用户说话，只记录用户叫电脑做的事。\n'
          '命令可以很短，只有一两个词也是完整的命令，比如“刷新”“退出”“放大”。'
          '用户说完一条完整的命令，就马上调用一次 do。request 照抄用户的原话，一个字都不要改，'
          '不要换成别的说法，也不要补充用户没说的内容。\n用户还没说完、停下来想的时候，等他说完，'
          '再一次记下整件事。用户自言自语、跟别人说话、随口感叹、只是在说一件事，'
          '都不是叫电脑做事：什么都不要做。不要说话。\n'
          '用户要打开或切换应用时，应用名照下面的写法：'+'、'.join(APPS)+'。')
TOOLS = [fn('do', '记下用户叫电脑做的一件事，交给本机的助手去做',
            request={'type':'string', 'description':'用户的原话'})]
EXTRA = dict(non_spoken_budgets_while_listening=[96],non_spoken_budgets_while_speaking=[96])


def packets(samples, heard, opened):
    """Concatenate pre-roll, any held sound, and the current span.

    Only the last packet may be padded. Record its actual availability.
    A retained prefix cannot be sent before the new onset is confirmed.
    """
    lead = quiet(.46)
    data = np.concatenate([lead,samples])
    ready = [max(opened,heard-(len(data)-i)/SR) for i in range(SR,len(data),SR)]
    ready.append(heard)
    if len(data)%SR:
        data = np.concatenate([data,quiet(1)[:SR-len(data)%SR]])
    return data,ready


def primary_note(result, span, ready):
    """An earlier or duplicate call needs a separate reading of the whole span."""
    if len(result['calls'])!=1 or result['warn']:
        return ''
    call = result['calls'][0]
    if call.get('name')!='do' or ready[call['second']]<span.end/SR:
        return ''
    val = (call.get('arguments') or {}).get('request')
    return val.strip() if isinstance(val,str) else ''


VERIFY = (
    '你是这台 Mac 的语音指令记录员。你一直在听用户说话，只记录用户叫电脑或助手做的事。'
    '先判断用户是否在向你提出任务、话是否已经说完、刚才用的原词是什么。'
    '命令可以很短，只有一两个词也是完整的命令，比如“刷新”“退出”“放大”。'
    '用户说完一条完整的命令，就马上调用一次 do。request 照抄用户的原话，一个字都不要改，'
    '不要换成别的说法，也不要补充用户没说的内容。用户还没说完、停下来想的时候，等他说完，'
    '再一次记下整件事。用户自言自语、跟别人说话、随口感叹、只是在说一件事，都不是叫电脑做事，'
    '什么都不要做。不要说话。用户要打开或切换应用时，应用名照下面的写法：'+'、'.join(APPS)+'。'
)


async def reconsider(samples):
    """A second decision on actual sound with the original pauses intact.

    Only the last packet is eligible for a call. Give the model 64 tokens
    to deliberate and a separate allowance to finish the answer.
    """
    slot=(len(samples)-1)//SR
    config=dict(decode_mode='greedy',decoding_policy='constrained_decoding',
                think_limit=64,think_units=[slot],think_drop=False,decide_only_units=True,
                non_spoken_budgets_while_listening=[512],non_spoken_budgets_while_speaking=[512])
    runtime.clear()
    r=await session(samples,VERIFY,TOOLS,extra=dict(config=config))
    trial=r.get('reasoning') or {}
    if not trial.get('closed') or trial.get('forced_call') or trial.get('steps',0)>=576:
        return '',r
    if len(r['calls'])!=1 or r['warn']:
        return '',r
    call=r['calls'][0]
    val=(call.get('arguments') or {}).get('request')
    if call['second']==slot and call.get('name')=='do' and isinstance(val,str):
        return val.strip(),r
    return '',r


async def hear(audio, *, real_time=False):
    """Simulate a live source or play its samples to the server on their source clock.

    The clock starts with a warm server. Include handshake, backlog, the final
    commit and closing each session. The caller owns the action policy.
    """
    epoch=monotonic()
    out=dict(accepted=[],ms=[],passages=[],calls=[],ready=[],ends=[])
    free=0.
    pending=Conversation(out,epoch,real_time,APPS)
    last=0
    for span in segments(audio,gap=.36):
        now=span.heard/SR
        out['ends'].append(now)
        samples=audio[span.start:span.heard]
        await pending.before(span.confirmed/SR)
        opened=max(free,span.confirmed/SR)
        data,ready=packets(samples,now,span.confirmed/SR)
        if real_time:
            await asyncio.sleep(max(0.,epoch+opened-monotonic()))
        start=monotonic()
        runtime.clear()
        fc=await session(data,PROMPT,TOOLS,extra=EXTRA,source_epoch=epoch,
                         schedule=ready if real_time else None)
        elapsed=monotonic()-start
        out['ms'].extend(fc['ms'])
        out['ready'].extend(ready)
        out['calls'].extend(fc['calls'])
        if real_time:
            free=monotonic()-epoch
        else:
            free=opened+fc['init_s']
            for at,ms in zip(ready,fc['ms']):
                free=max(free,at)+ms/1000
            free+=max(0.,elapsed-fc['init_s']-sum(fc['ms'])/1000)
        text=primary_note(fc,span,ready)
        low=min((float(p) for t,p,*rest in runtime.read()),default=1.)
        cut=truncated(audio,span)
        detail=dict(start=span.start/SR,heard=now,opened=opened,primary=text,
                    primary_at=free,lowest=low,cut=cut,fc=fc)
        # At a weak token the combined probability of alternatives exceeds
        # that of the chosen token. Verify the span again with no action tool.
        if not text or low<.5 or cut:
            second=await review(samples,APPS)
            out['ms'].extend(second['ms'])
            free=monotonic()-epoch if real_time else free+second['seconds']
            detail['review']=second
            text=second['text'] if second['tag']=='YES' else ''
        detail['note']=text
        out['passages'].append(detail)
        anchor=max(last,(span.start//SR-1)*SR)
        last=span.heard
        free=await pending.advance(span,samples,detail,free,anchor=anchor)
        part=pending.pending
        unsupported=part.count==1 and part.complete and not fc['calls']
        if (part.tag=='NO' or unsupported) and not part.cut and 0<last-part.start<=20*SR:
            t0=monotonic()
            proposed,recheck=await reconsider(audio[part.start:last])
            out['ms'].extend(recheck['ms'])
            detail['recheck']=recheck
            if proposed and not part.complete:
                part.fallback=proposed
            if unsupported and not proposed:
                t1=monotonic()
                opinion=await classify(part.text,thought=16)
                out['ms'].append(round(1000*(monotonic()-t1)))
                detail['opinion']=opinion
                if opinion!='YES':
                    part.tag=opinion
            free=monotonic()-epoch if real_time else free+monotonic()-t0
            pending.ready=free
            if part.tag=='WAIT':pending.deadline=part.end+20.
            detail.update(provisional=part.text if part.complete else part.fallback,assessed=free)
    await pending.publish(pending.deadline)
    out['free']=max(free,max((q['at'] for q in out['accepted']),default=0.))
    return out


async def predict(path):
    x=np.concatenate([quiet(.6),clip(path),quiet(4.)])
    result=await hear(x)
    # Only the reporting clock uses the reference client's loud-sample rule.
    loud=np.flatnonzero(abs(x)>.02)
    end=float(loud[-1]+1)/SR if len(loud) else len(x)/SR
    result['end']=end
    requests=[dict(text=q['text'],after_s=round(q['at']-end,3)) for q in result['accepted']]
    return dict(requests=requests,ms=result['ms']),result
