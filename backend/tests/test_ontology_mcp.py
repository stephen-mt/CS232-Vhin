"""Exercise the real MCP SDK over stdio (optional extra)."""
import json
import os
from pathlib import Path
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import pytest

mcp = pytest.importorskip("mcp")
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@pytest.mark.asyncio
async def test_mcp_stdio_search():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path=="/api/ontology/context-search"
            payload=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            body=json.dumps({"results":[{"id":"page:test","title":payload["query"]}],"search_id":"receipt"}).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    server=HTTPServer(("127.0.0.1",0),Handler)
    thread=Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        env=dict(os.environ,VHIN_ONTOLOGY_API=f"http://127.0.0.1:{server.server_port}",VHIN_MCP_ALLOW_WRITE="off")
        params=StdioServerParameters(command=sys.executable,args=[str(Path("scripts/ontology_mcp.py").resolve())],env=env)
        async with stdio_client(params) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                tools=await session.list_tools()
                assert {t.name for t in tools.tools}=={"ontology_search","ontology_get_asset_info","ontology_list_domains","ontology_read_snippet_source"}
                result=await session.call_tool("ontology_search",{"query":"Revenue"})
                assert not result.isError
                assert "page:test" in json.dumps(result.model_dump())
    finally:
        server.shutdown(); server.server_close()
