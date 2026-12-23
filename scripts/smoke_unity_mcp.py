"""Exercise the live authorized UC demo's native ontology and SQL MCP servers.

Requires run_demo.sh up --server-only --auth and sync in an isolated state
directory. Uses the generated demo analyst token, never prints it, and does not
call mutation tools. A result here is not a production security audit.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from urllib.parse import urlsplit

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamablehttp_client


def payload(result):
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)


async def checks(base: str, unity_root: Path, token: str) -> None:
    url = base + "/api/2.1/unity-catalog/mcp/ontology"
    async with streamablehttp_client(url, headers={"Authorization": f"Bearer {token}"}) as streams:
        async with ClientSession(streams[0], streams[1]) as session:
            await session.initialize()
            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {"ontology_search", "ontology_get_asset_info", "ontology_list_domains"} <= tools
            result = await session.call_tool(
                "ontology_search", {"search_query": "net revenue", "max_results": 5}
            )
            assert not result.isError, result
            search = payload(result)
            assert search["results"] and search["partial"] is False
            titles = [entry["title"] for entry in search["results"]]
            print("PASS: live ontology search (analyst):", titles)
            # The net revenue snippet links refunds, which the demo analyst
            # cannot read. Metadata visibility and snippet visibility differ.
            assert "Net revenue" not in titles, titles
            result = await session.call_tool(
                "ontology_get_asset_info",
                {"asset_type": "table", "asset_id": "acme.sales.orders"},
            )
            assert not result.isError, result
            print("PASS: live orders asset lookup")

    parameters = StdioServerParameters(
        command=str(unity_root / "ai/knowledge/.venv/bin/python"),
        args=[
            str(unity_root / "examples/knowledge-demo/eval/sql_server.py"),
            "--uri", base, "--catalog", "acme",
        ],
        env={"UC_TOKEN": token, "NO_PROXY": "127.0.0.1,localhost"},
    )
    async with stdio_client(parameters) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = {tool.name for tool in (await session.list_tools()).tools}
            assert {"run_sql", "list_tables", "describe_table"} <= tools
            result = await session.call_tool(
                "run_sql", {"sql": "SELECT count(*) AS orders FROM acme.sales.orders"}
            )
            assert not result.isError, result
            rows = payload(result)["rows"]
            assert len(rows) == 1 and rows[0][0] > 0, rows
            print("PASS: analyst SQL count:", rows[0][0])
            result = await session.call_tool(
                "run_sql", {"sql": "SELECT count(*) FROM acme.sales.refunds"}
            )
            assert result.isError and "error" in payload(result), result
            print("PASS: unreadable refunds denied via SQL MCP")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uri", default="http://127.0.0.1:18080")
    parser.add_argument("--unity-root", type=Path, required=True)
    parser.add_argument("--analyst-token-file", type=Path, required=True)
    args = parser.parse_args()
    parsed = urlsplit(args.uri)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        parser.error("use the isolated local demo's loopback URI")
    token = args.analyst_token_file.read_text(encoding="utf-8").strip()
    if not token:
        parser.error("empty analyst token")
    asyncio.run(checks(args.uri.rstrip("/"), args.unity_root.resolve(), token))


if __name__ == "__main__":
    main()
