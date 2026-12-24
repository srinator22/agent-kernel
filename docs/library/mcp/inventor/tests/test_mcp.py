"""The real server process over stdio, as a client sees it, with the fake Inventor."""

import asyncio
import os
import sys
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_server_over_stdio(tmp_path):
    env = dict(os.environ, INVENTOR_MCP_HOME=str(tmp_path), INVENTOR_MCP_COM="tests.fake_inventor:FakeCom", PYTHONPATH=ROOT)

    async def go():
        p = StdioServerParameters(command=sys.executable, args=["-m", "src.server"], cwd=ROOT, env=env)
        async with stdio_client(p) as (r, w), ClientSession(r, w) as c:
            await c.initialize()
            tools = (await c.list_tools()).tools
            assert len(tools) > 45 and all(t.description for t in tools)

            async def call(name, /, **a):
                x = await c.call_tool(name, a)
                assert x.structuredContent is None
                return x.isError, x.content[0].text

            e, t = await call("status")
            assert e and "[no_session]" in t
            e, t = await call("connect")
            assert e and "Nothing was started" in t
            e, t = await call("session", action="open", name="a")
            assert not e and "ready" in t
            t0 = time.time()
            # a long call must not block other tools of the server
            slow, (_, other) = await asyncio.gather(call("execute_python", code="import time; time.sleep(2); print(5)"), call("blocklist"))
            assert slow == (False, "5") and "AddVariableRadiusEdgeSet" in other and time.time() - t0 < 8
            e, t = await call("execute_python", code="x.AddVariableRadiusEdgeSet()")
            assert e and "[blocked]" in t
            e, t = await call("session")
            return t
    t = asyncio.run(go())
    pid = int(t.split('"pid":')[1].split(",")[0])
    from src import winproc
    end = time.time() + 15
    while winproc.alive(pid) and time.time() < end:
        time.sleep(0.2)
    assert not winproc.alive(pid)  # the client went away: the private instance is gone too
