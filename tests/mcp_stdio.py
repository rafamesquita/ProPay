import sys
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


def test_mcp_over_stdio():
    async def verify():
        server = StdioServerParameters(command=sys.executable, args=["-m", "bookflow_mcp"], cwd=ROOT)
        with anyio.fail_after(110):
            async with stdio_client(server) as (reader, writer):
                async with ClientSession(reader, writer) as session:
                    init = await session.initialize()
                    assert init.serverInfo.name == "BookFlow"
                    assert {tool.name for tool in (await session.list_tools()).tools} == {
                        "project_context", "check_environment", "run_backend_tests",
                    }

                    context = await session.call_tool("project_context")
                    assert not context.isError
                    assert context.structuredContent["path"] == "AGENTS.md"
                    assert context.structuredContent["content"] == (ROOT / "AGENTS.md").read_text(encoding="utf-8")

                    review_path = ".agents/skills/bookflow-code-review/SKILL.md"
                    review = await session.call_tool("project_context", {"document": "review"})
                    assert not review.isError
                    assert review.structuredContent == {
                        "path": review_path,
                        "content": (ROOT / review_path).read_text(encoding="utf-8"),
                    }

                    invalid = await session.call_tool("project_context", {"document": ".env"})
                    assert invalid.isError

                    environment = await session.call_tool("check_environment")
                    assert not environment.isError
                    assert set(environment.structuredContent) == {"api", "frontend", "test_database"}

                    report = await session.call_tool("run_backend_tests", {"suite": "unit"})
                    assert not report.isError
                    assert set(report.structuredContent) == {"suite", "status", "exit_code", "counts"}
                    assert report.structuredContent["status"] == "passed"
                    assert report.structuredContent["counts"]["passed"] > 0

    anyio.run(verify)
