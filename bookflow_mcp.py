import json
import os
import re
import socket
import subprocess
import sys
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from threading import Lock
from typing import Literal

from anyio import to_thread
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

ROOT = Path(__file__).resolve().parent
DOCUMENTS = {
    "agents": "AGENTS.md",
    "readme": "README.md",
    "challenge": "CHALLENGE.md",
    "review": ".agents/skills/bookflow-code-review/SKILL.md",
}
Document = Literal["agents", "readme", "challenge", "review"]
Suite = Literal["unit", "integration", "all"]
EnvironmentStatus = dict[str, dict[str, int | bool | None]]
TestReport = dict[str, str | int | dict[str, int]]
SUITE_ARGS = {"unit": ["-m", "not integration"], "integration": ["-m", "integration"], "all": []}
TEST_TIMEOUT = 90
HOST = "127.0.0.1"
TEST_RUN = Lock()
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)

mcp = FastMCP(
    "BookFlow",
    instructions=(
        "Use project_context com document=agents para consultar os padrões de código e commits. "
        "Para revisar alterações, consulte também document=review."
    ),
)


@mcp.tool(annotations=READ_ONLY)
def project_context(document: Document = "agents") -> dict[str, str]:
    """Consulta os padrões do BookFlow, o README, o enunciado ou a skill de code review."""
    filename = DOCUMENTS[document]
    source = ROOT / filename
    if source.resolve() != source:
        raise ValueError("A documentação deve ser um arquivo local do repositório.")
    return {"path": filename, "content": source.read_text(encoding="utf-8")}


def configured_port(service: str, default: int) -> int:
    variable = f"BOOKFLOW_MCP_{service}_PORT"
    try:
        port = int(os.environ.get(variable, str(default)))
        if 1 <= port <= 65535:
            return port
    except ValueError:
        pass
    raise ValueError(f"{variable} deve indicar uma porta de 1 a 65535.")


def http_probe(port: int, path: str) -> tuple[int | None, bytes]:
    connection = HTTPConnection(HOST, port, timeout=2)
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        return response.status, response.read(64 * 1024)
    except (OSError, HTTPException):
        return None, b""
    finally:
        connection.close()


def probe_environment() -> EnvironmentStatus:
    api_port = configured_port("API", 8000)
    frontend_port = configured_port("FRONTEND", 4200)
    test_port = configured_port("TEST_DB", 55432)
    api_status, api_body = http_probe(api_port, "/health")
    try:
        health = json.loads(api_body)
        database_connected = isinstance(health, dict) and health.get("database") == "connected"
    except (ValueError, UnicodeError):
        database_connected = False

    frontend_status, frontend_body = http_probe(frontend_port, "/")
    try:
        with socket.create_connection((HOST, test_port), timeout=2):
            test_db_port_reachable = True
    except OSError:
        test_db_port_reachable = False

    return {
        "api": {"port": api_port, "http_status": api_status, "database_connected": database_connected},
        "frontend": {
            "port": frontend_port,
            "http_status": frontend_status,
            "bookflow_page": frontend_status == 200 and b"<bookflow-root" in frontend_body,
        },
        "test_database": {"port": test_port, "tcp_reachable": test_db_port_reachable},
    }


@mcp.tool(annotations=READ_ONLY)
async def check_environment() -> EnvironmentStatus:
    """Verifica o health da API, a página Angular e a porta TCP do PostgreSQL de teste."""
    return await to_thread.run_sync(probe_environment)


def run_tests(suite: Suite) -> TestReport:
    if not TEST_RUN.acquire(blocking=False):
        return {"suite": suite, "status": "busy"}
    try:
        # The child never receives the host's database URLs or API credentials.
        child_env = {
            name: os.environ[name]
            for name in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE")
            if name in os.environ
        }
        child_env.update(
            PYTHONUTF8="1",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            DATABASE_URL=f"postgresql+psycopg://unused:unused@{HOST}/unused",
        )
        if suite != "unit":
            port = configured_port("TEST_DB", 55432)
            child_env["TEST_DATABASE_URL"] = (
                f"postgresql+psycopg://bookflow_test:bookflow_test@{HOST}:{port}/bookflow_test?connect_timeout=5"
            )
        completed = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", *SUITE_ARGS[suite]],
            cwd=ROOT,
            env=child_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
            timeout=TEST_TIMEOUT,
            check=False,
        )
        # Return counters only. A test report can contain input values or SQL.
        summary = next((line for line in reversed(completed.stdout.splitlines()) if " in " in line), "")
        counts = {
            status: int(count)
            for count, status in re.findall(r"\b(\d+) (passed|failed|errors?|skipped|deselected)\b", summary)
        }
        return {
            "suite": suite,
            "status": "passed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "counts": counts,
        }
    except subprocess.TimeoutExpired:
        return {"suite": suite, "status": "timeout", "timeout_seconds": TEST_TIMEOUT}
    finally:
        TEST_RUN.release()


@mcp.tool(annotations=ToolAnnotations(destructiveHint=False, openWorldHint=False))
async def run_backend_tests(suite: Suite = "unit") -> TestReport:
    """Roda a suíte unitária, de integração ou completa e devolve apenas o resumo."""
    return await to_thread.run_sync(run_tests, suite)


if __name__ == "__main__":
    mcp.run(transport="stdio")
