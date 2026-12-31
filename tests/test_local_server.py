import asyncio
import socket
import sys

from skydive_agent.config import LLMConfig
from skydive_agent.llm.local_server import wake


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _cfg(tmp_path, url):
    return LLMConfig(base_url=url, start_command=f"{sys.executable} -c 'open(r\"{tmp_path}/ran\", \"a\").write(\"x\")'")


def test_starts_the_server_when_nobody_answers(tmp_path):
    assert asyncio.run(wake(_cfg(tmp_path, f"http://127.0.0.1:{_free_port()}/v1")))
    assert (tmp_path / "ran").read_text() == "x"


def test_leaves_a_running_server_alone(tmp_path):
    async def go():
        server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        async with server:
            return await wake(_cfg(tmp_path, f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1"))
    assert not asyncio.run(go())
    assert not (tmp_path / "ran").exists()


def test_never_for_a_server_elsewhere_or_without_a_command(tmp_path):
    assert not asyncio.run(wake(_cfg(tmp_path, "https://api.anthropic.com")))
    assert not asyncio.run(wake(LLMConfig(base_url=f"http://127.0.0.1:{_free_port()}/v1")))
    assert not (tmp_path / "ran").exists()


def test_a_broken_command_does_not_stop_ariel(capsys):
    assert asyncio.run(wake(LLMConfig(base_url=f"http://127.0.0.1:{_free_port()}/v1", start_command="/no/such/program")))
    assert "start command" in capsys.readouterr().out
