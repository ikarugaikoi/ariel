"""Run a batch of file inputs under one queued server, with no actual Mac actions."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
import websockets
from time import monotonic

from runtime import service


def parse():
    p=argparse.ArgumentParser()
    p.add_argument('task', choices=('ears','eyes'))
    p.add_argument('cases',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    return p.parse_args()


def screen_predictor():
    if os.getenv('O55_VISION') == 'helped':
        from helped import predict
    else:
        from screen import predict
    return predict


async def batch(args):
    ears = args.task=='ears'
    if ears:
        from hearing import predict
    else:
        predict=screen_predictor()
    fields = ('file',) if ears else ('page','t')
    items = [{k:row[k] for k in fields} for row in json.loads(args.cases.read_text())]
    mode = 'auto' if os.getenv('O55_VISION')=='helped' else 'model'
    trace = os.getenv('O55_DETAIL')
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if not items:
        args.output.write_text('')
        return
    def emit(file, record):
        print(json.dumps(record,ensure_ascii=False,allow_nan=False),file=file,flush=True)

    with args.output.open('w') as output, service(attention=not ears):
        for i,row in enumerate(items):
            start = monotonic()
            for attempt in range(2):
                try:
                    if ears:
                        result,detail = await predict(args.folder / row['file'])
                    else:
                        result,detail = await predict(args.folder / (row['page']+'.png'),row['t'],mode)
                    break
                except (RuntimeError, ConnectionError, asyncio.TimeoutError, websockets.ConnectionClosed) as exc:
                    if attempt:
                        raise
                    print(f'Case {i+1} had a session error ({exc}). Retrying once.',file=sys.stderr)
                    await asyncio.sleep(.18)
            emit(output,dict(**row,**result))
            if trace:
                detail['wall']=monotonic()-start
                with open(trace,'a') as out:
                    emit(out,dict(**row,**detail))
    print(f'Completed {len(items)} cases.',file=sys.stderr)


if __name__=='__main__':
    asyncio.run(batch(parse()))
