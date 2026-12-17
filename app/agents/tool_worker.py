from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.config import get_settings
from app.orchestrator.state import TaskState, WorkerResult

STUB_TOOL_NAME = "stub.echo"


async def execute_step(state: TaskState, step: dict[str, str]) -> WorkerResult:
    """Execute one plan step.

    Routes to MCPClient when step specifies server+tool and MCP servers are configured,
    calls OpenRouter when OPENROUTER_API_KEY is available, and falls back to stub echo.
    """
    server = step.get("server")
    tool = step.get("tool")

    if server and tool and _mcp_available():
        return await _mcp_step(state, step, server, tool)
    if _openrouter_api_key():
        return _openrouter_step(state, step)
    return _stub_step(state, step)


def _mcp_available() -> bool:
    return bool(get_settings().mcp_servers)


def _openrouter_api_key() -> str:
    settings = get_settings()
    try:
        prov = settings.provider("openrouter")
        env_name = prov.api_key_env or "OPENROUTER_API_KEY"
    except KeyError:
        env_name = "OPENROUTER_API_KEY"
    return (os.getenv(env_name) or os.getenv("OPENROUTER_API_KEY") or "").strip()


def _openrouter_step(state: TaskState, step: dict[str, str]) -> WorkerResult:
    settings = get_settings()
    try:
        prov = settings.provider("openrouter")
        base_url = (prov.base_url or "https://openrouter.ai/api/v1").rstrip("/")
        default_model = prov.default_model or "openrouter/auto"
    except KeyError:
        base_url = "https://openrouter.ai/api/v1"
        default_model = "openrouter/auto"

    api_key = _openrouter_api_key()
    model = (
        state.input.get("model")
        if isinstance(state.input, dict) and state.input.get("model")
        else default_model
    )
    prompt = (
        state.input.get("prompt")
        if isinstance(state.input, dict) and state.input.get("prompt") is not None
        else json.dumps(state.input)
    )

    payload = {
        "model": model,
        "messages": [
            {"role": "user", "content": str(prompt)},
        ],
    }

    req = Request(
        url=f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "AgentFlow-Local",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        choices = body.get("choices") or []
        content = ""
        if choices:
            msg = choices[0].get("message") or {}
            content = msg.get("content") or ""
        output: dict[str, Any] = {
            "step": step.get("step", "execute"),
            "provider": "openrouter",
            "model": body.get("model", model),
            "response": content,
        }
        tool_calls = [
            {
                "server": "openrouter",
                "tool": "chat.completions",
                "input": {"model": model, "prompt": prompt},
                "output": output,
            }
        ]
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output=output,
            tool_calls=tool_calls,
        )
    except HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output={},
            error=f"OpenRouter HTTP {exc.code}: {err_body}",
        )
    except (URLError, TimeoutError, Exception) as exc:
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output={},
            error=f"OpenRouter request failed: {exc}",
        )


async def _mcp_step(
    state: TaskState,
    step: dict[str, str],
    server_name: str,
    tool_name: str,
) -> WorkerResult:
    from app.mcp.client import MCPClient, MCPUnauthorizedError
    from app.mcp.registry import MCPRegistry

    registry = MCPRegistry()
    client = MCPClient(registry)
    agent_role = step.get("agent_role", "tool_worker")

    tool_input: dict[str, Any] = dict(state.input)

    try:
        output = await client.execute_tool(
            server_name=server_name,
            tool_name=tool_name,
            tool_input=tool_input,
            agent_role=agent_role,
            task_id=state.task_id,
        )
        tool_calls = [
            {
                "server": server_name,
                "tool": tool_name,
                "input": tool_input,
                "output": output,
            }
        ]
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output=output,
            tool_calls=tool_calls,
        )
    except MCPUnauthorizedError as exc:
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output={},
            error=str(exc),
        )
    except Exception as exc:
        return WorkerResult(
            worker=step.get("worker", "tool_worker"),
            output={},
            error=str(exc),
        )


def _stub_step(state: TaskState, step: dict[str, str]) -> WorkerResult:
    output: dict[str, Any] = {
        "step": step.get("step", "unknown"),
        "echo": state.input,
    }
    tool_calls = [{"server": "stub", "tool": STUB_TOOL_NAME, "input": state.input, "output": output}]
    return WorkerResult(worker=step.get("worker", "tool_worker"), output=output, tool_calls=tool_calls)
