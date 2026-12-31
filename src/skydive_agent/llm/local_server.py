"""The model server on this Mac may not be running yet, for instance right after login: `[llm] start_command` starts it."""
import asyncio, os, shlex
from urllib.parse import urlsplit


async def wake(llm) -> bool:
    """Runs the command once if nobody answers at `base_url`; True if it ran. Never for a server somewhere else."""
    at = urlsplit(llm.base_url)
    if not llm.start_command or at.hostname not in ("127.0.0.1", "localhost", "::1"): return False
    try:
        _, line = await asyncio.wait_for(asyncio.open_connection(at.hostname, at.port or 80), 3); line.close()
        return False
    except (OSError, asyncio.TimeoutError): pass
    words = [os.path.expanduser(w) for w in shlex.split(llm.start_command)]
    print(f"[LLM] nobody at {at.netloc}, running {words[0]}", flush=True)
    try:  # a session of its own: quitting Ariel does not stop it halfway
        run = await asyncio.create_subprocess_exec(*words, stdin=asyncio.subprocess.DEVNULL, start_new_session=True)
        print(f"[LLM] start command ended with {await run.wait()}", flush=True)
    except OSError as exc: print(f"[LLM] start command: {exc}", flush=True)
    return True
