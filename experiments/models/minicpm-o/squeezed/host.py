"""One local server per batch. Invoke inside the workstation GPU queue."""
import contextlib
import ctypes
import http.client
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
ENDPOINT = ("127.0.0.1", 19095)


def request(path, obj=None, timeout=2):
    client = http.client.HTTPConnection(*ENDPOINT, timeout=timeout)
    try:
        client.request("GET" if obj is None else "POST", path, None if obj is None else json.dumps(obj),
                       {"Content-Type": "application/json"})
        response = client.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError(f"{path} failed ({response.status}), {body[:500]!r}")
        return json.loads(body)
    finally:
        client.close()


class Memory:
    """Poll our child only. Darwin rusage_info_v2 layout from sys/resource.h."""
    def __init__(self, pid):
        self.pid = pid
        self.peaks = {}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.measure, daemon=True)
        self.thread.start()

    def measure(self):
        if sys.platform != 'darwin':
            return
        lib = ctypes.CDLL('/usr/lib/libproc.dylib')
        info = (ctypes.c_uint64 * 128)()
        while not self.stop.is_set():
            if lib.proc_pid_rusage(self.pid, 2, ctypes.byref(info)) == 0:
                for name, index in (('wired', 7), ('resident', 8), ('footprint', 9)):
                    self.peaks[name] = max(self.peaks.get(name, 0), info[index])
            self.stop.wait(.15)

    def done(self):
        self.stop.set()
        self.thread.join()
        if sys.platform == 'darwin':
            self.peaks['children_max_rss'] = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        return {name + '_GiB': round(n / 2**30, 3) for name, n in self.peaks.items()}


def shutdown(*_):
    raise SystemExit(143)


@contextlib.contextmanager
def engine(cap=9, *, duplex=True, fc=True, binary=None, model=None):
    """Start, warm, and reap our own process. No input case strings enter a shell."""
    start = time.monotonic()
    server = Path(binary or os.getenv("ENGINE") or ROOT/'engine/build/bin/llama-omni-server').resolve()
    args = [str(server), '-m', str(model or ROOT/'models/MiniCPM-o-5_5-Q4_K_M.gguf'),
            '-ngl', '99', '-c', os.getenv('CTX','16384'), '-b', '2048',
            '-ub', os.getenv('UB','512'), '-t', '4', '--seed', '123',
            '--host', ENDPOINT[0], '--port', str(ENDPOINT[1])]
    try:
        request('/health')
    except ConnectionRefusedError:
        pass
    else:
        raise RuntimeError('Port 19095 already has a server. It was left alone.')
    with tempfile.TemporaryDirectory(dir=ROOT/'home', prefix='session-') as tmp:
        env = dict(os.environ, TMPDIR=tmp, OMNI_SLICE_CAP=str(cap),
                   OMNI_TTS_RETRY_FIRST='1', OMNI_O5_WINDOW_MODE='capacity',
                   OMNI_O5_EAGER_PCM='1', OMNI_O5_AUDIO_GRACE_MS='120',
                   OMNI_O5_REQUIRE_PROMPT_CACHE='1')
        log = Path(os.getenv('LOGF') or Path(tmp)/'engine.log')
        with log.open('wb') as output:
            proc = subprocess.Popen(args, env=env, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT)
            meter = Memory(proc.pid)
            original = signal.signal(signal.SIGTERM, shutdown)
            try:
                while True:
                    if proc.poll() is not None or time.monotonic() - start > 240:
                        raise RuntimeError('Engine failed to start')
                    try:
                        if request('/health').get('engine') == 'comni':
                            break
                    except OSError:
                        pass
                    time.sleep(.12)
                body = dict(media_type=2, duplex_mode=duplex, use_tts=False, fc_mode=fc,
                            vision_backend='metal', vision_coreml_model_path='', output_dir=tmp)
                if not request('/v1/stream/omni_init', body, 240).get('success'):
                    raise RuntimeError('Model initialization failed')
                print(f"Ready in {time.monotonic()-start:.3f}s", file=sys.stderr, flush=True)
                yield meter
            except Exception:
                with log.open('rb') as inp:
                    inp.seek(max(0,log.stat().st_size - 2200))
                    print(inp.read().decode(errors='replace'),file=sys.stderr)
                raise
            finally:
                signal.signal(signal.SIGTERM, original)
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(8)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
                print(json.dumps(dict(elapsed_s=round(time.monotonic()-start,3),
                                      **meter.done())),file=sys.stderr,flush=True)
