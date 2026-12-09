import socket
import subprocess
import sys
import time

import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def http_server():
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "serial_mcp.server", "--transport", "streamable-http", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            if proc.poll() is not None:
                pytest.fail("serial-mcp exited before listening")
            time.sleep(0.1)
    else:
        proc.kill()
        pytest.fail("serial-mcp did not start listening")
    yield f"http://127.0.0.1:{port}/mcp"
    proc.terminate()
    proc.wait(timeout=10)


@pytest.mark.asyncio
async def test_two_clients_share_one_streamable_http_server(http_server):
    async with streamable_http_client(http_server) as (r1, w1), ClientSession(r1, w1) as a:
        async with streamable_http_client(http_server) as (r2, w2), ClientSession(r2, w2) as b:
            await a.initialize()
            await b.initialize()
            names_a = {t.name for t in (await a.list_tools()).tools}
            names_b = {t.name for t in (await b.list_tools()).tools}
            assert "serial_open" in names_a
            assert names_a == names_b
            result = await b.call_tool("serial_list_sessions", {})
            assert not result.is_error
