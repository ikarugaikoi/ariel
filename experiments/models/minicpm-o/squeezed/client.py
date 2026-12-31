"""File-only local audio and picture transport for one duplex session.

No tool is actually run. Each tool result is a receipt to let decoding finish.
"""
import asyncio
import base64
from functools import lru_cache
import io
import json
from time import monotonic
import wave

import numpy as np
from PIL import Image
import websockets

SR = 16000
URL = 'ws://127.0.0.1:19095/backend'


def clip(path):
    """Load samples only. Use the practice client's band-limited rate conversion."""
    with wave.open(str(path)) as wav:
        rate, channels = wav.getframerate(), wav.getnchannels()
        if wav.getsampwidth() != 2:
            raise ValueError('Expected PCM16 WAV')
        x = np.frombuffer(wav.readframes(wav.getnframes()), '<i2').astype('f') / 32768
    if channels > 1:
        x = x.reshape(-1, channels).mean(axis=1)
    if len(x) and rate != SR:
        n = max(1, int(len(x) * SR / rate))
        spectrum = np.fft.rfft(x)
        x = (np.fft.irfft(spectrum[:n//2+1], n) * (n/len(x))).astype('f')
    return x


def quiet(seconds):
    return np.random.default_rng(1).normal(0, .0004, int(seconds*SR)).astype('f')


@lru_cache(maxsize=4)
def jpg(path):
    with Image.open(path) as src:
        image = src.convert('RGB')
    data = io.BytesIO()
    image.save(data, 'JPEG', quality=90)
    return base64.b64encode(data.getvalue()).decode(), image.size


def fn(name, description, /, **props):
    schema = dict(type='object', properties=props, required=list(props))
    return dict(type='function', function=dict(name=name, description=description, parameters=schema))


async def session(audio, prompt, tools, *, pictures=None, slices=9, typed=None, stop=None,
                  extra=None, schedule=None, single=False, source_epoch=None):
    """Send consecutive one-second blocks. With a schedule, pace them on the source clock."""
    result = dict(calls=[], ms=[], warn=[], started=[])
    if single:
        result['events'] = []
    init = dict(mode='full_duplex', fc_duplex=True, input_mode='omni' if pictures else 'audio',
                generate_audio=False, use_tts=False,
                system=dict(segments=[dict(kind='text', text=prompt)], tools=tools),
                config=dict(decode_mode='greedy', decoding_policy='constrained_decoding'))
    if extra:
        init.update(extra)
    t0 = monotonic()
    async with websockets.connect(URL, max_size=1<<26, open_timeout=240,
                                  close_timeout=2, ping_interval=None, proxy=None) as ws:
        async def receive(timeout=240):
            return json.loads(await asyncio.wait_for(ws.recv(), timeout))
        await ws.send(json.dumps(dict(type='session.init', payload=init)))
        created = await receive(240)
        if created.get('type') != 'session.created':
            raise RuntimeError(created.get('reason','Session creation failed'))
        epoch = monotonic()
        result['init_s'] = epoch-t0
        for i, pos in enumerate(range(0,len(audio),SR)):
            block = audio[pos:pos+SR]
            if len(block)<SR:
                block = np.concatenate((block,quiet(1)[:SR-len(block)]))
            if schedule is not None:
                origin = epoch if source_epoch is None else source_epoch
                await asyncio.sleep(max(0,origin+schedule[i]-monotonic()))
            start = monotonic()
            result['started'].append(start-epoch)
            payload = dict(input_id=f'u{i}', sample_rate=SR,
                           audio=base64.b64encode(block.astype('<f4').tobytes()).decode())
            if pictures:
                payload['video_frames'] = [pictures[min(i,len(pictures)-1)]]
                payload['max_slice_nums'] = slices if isinstance(slices,int) else slices[i]
            if typed and i in typed:
                await ws.send(json.dumps(dict(type='input.standalone_event',
                                              content=typed[i], event_id=f'e{i}')))
            await ws.send(json.dumps(dict(type='input.append', input=payload)))
            while True:
                event = await receive()
                kind = event.get('type')
                if single:
                    result['events'].append(event)
                if kind == 'response.tool_call.done':
                    call = event.get('call') or dict(error=event.get('error') or 'invalid_tool')
                    result['calls'].append(dict(**call, second=i, after=monotonic()-start))
                    if single:
                        continue
                    await ws.send(json.dumps(dict(type='input.tool_result',
                                                  tool_call_id=event.get('tool_call_id'),
                                                  content={'status':'ok'})))
                elif kind == 'response.warning':
                    result['warn'].append(event.get('code'))
                elif kind in ('session.closed','error'):
                    raise RuntimeError(event.get('reason',kind))
                elif kind == 'response.unit.committed':
                    if init['config'].get('think_limit'):
                        result['reasoning']=event.get('think_trial')
                    break
            result['ms'].append(round((monotonic()-start)*1000))
            if stop and stop(result,i):
                break
        try:
            await ws.send('{"type":"session.close"}')
            # Trailing metrics can arrive before the session is released.
            async with asyncio.timeout(60):
                while (await receive()).get('type')!='session.closed':
                    pass
        except (TimeoutError, websockets.ConnectionClosed):
            pass
    return result


def checked_choice(events, slot):
    """Require an acknowledged request, one tool start, its result and the commit."""
    unit, token, choice = None, None, None
    for event in events:
        kind = event['type']
        current = event.get('unit_index')
        if kind == 'response.warning':
            return None
        if kind == 'response.unit.started':
            seen = [e.get('event_id') for e in event.get('standalone_events',[])]
            if unit is not None or event.get('input_id') != 'u0' or seen != ['e0'] or current is None:
                return None
            unit = current
        if kind in ('response.tool_call.begin','response.tool_call.done','response.unit.committed'):
            if unit is None or current != unit:
                return None
            if kind == 'response.tool_call.begin':
                if token is not None:
                    return None
                token = event.get('tool_call_id')
            elif kind == 'response.tool_call.done':
                if not token or token != event.get('tool_call_id') or choice is not None or event.get('error'):
                    return None
                choice = event.get('call') or {}
                if choice.get('name') != slot or not isinstance(choice.get('arguments'),dict):
                    return None
            else:
                return choice
    return None


async def decide(picture, slices, query, prompt, tools):
    """A typed, one-unit, single-use request. No action or tool result is sent."""
    state = await session(quiet(1),prompt,tools,pictures=[picture],slices=slices,typed={0:query},
                          single=True)
    choice = checked_choice(state.pop('events'), tools[0]['function']['name'])
    state['acknowledged'] = choice is not None
    return choice or {},state
