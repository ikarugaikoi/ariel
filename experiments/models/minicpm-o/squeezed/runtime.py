"""One read-only Q4 model, one server and private ephemeral inference outputs."""
from contextlib import contextmanager
from pathlib import Path
import os
import tempfile

import host


def token_path():
    return Path(os.environ['O55_TOKEN_FILE'])


def clear():
    """A fresh buffer is essential on requests that might not produce a call."""
    token_path().write_text('')


def read():
    return [line.split() for line in token_path().read_text().splitlines()]


@contextmanager
def service(*, attention=False, speech=61, screen=0):
    """Do not keep prompts, audio, screenshots or decoder traces between batches."""
    with tempfile.TemporaryDirectory(dir=host.ROOT/'home',prefix='decisions-') as folder:
        active = dict(OMNI_FC_PREFIX='2', OMNI_VPM_CACHE='1', OMNI_SWITCH_MODE='1',
                      OMNI_CACHE_SLOTS=os.getenv('OMNI_CACHE_SLOTS','4'), UB='512',
                      OMNI_TA_LRU='1', OMNI_TA_TEXT='1', OMNI_TA_FUSED='1', OMNI_TA_LIGHT='1', OMNI_TA_SYSCACHE='1',
                      OMNI_FC_FAST=str(screen), O55_SPEECH_FAST=str(speech),
                      O55_TOKEN_FILE=str(Path(folder)/'scores.txt'))
        if attention:
            active['ATTN_CAPTURE']=str(Path(folder)/'attention.bin')
            active['ATTN_DIGITS']='1'
        old={k:os.environ.get(k) for k in active}
        try:
            os.environ.update(active)
            with host.engine(15,binary=host.ROOT/'engine-local/build/bin/llama-omni-server') as process:
                yield process
        finally:
            for k,v in old.items():
                if v is None:
                    os.environ.pop(k,None)
                else:
                    os.environ[k]=v
