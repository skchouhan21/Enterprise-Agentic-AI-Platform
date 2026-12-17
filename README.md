# AgentFlow

AgentFlow is a production-grade LangGraph task orchestration runtime. It exposes a FastAPI control plane for submitting structured tasks, routes them through a configurable LangGraph execution graph, integrates MCP (Model Context Protocol) tool servers, and persists results with memory across sessions using Postgres + pgvector.

## Key capabilities
- Three task classes: single_tool (one MCP call), multi_step (sequential planning), memory_dependent (retrieves prior session context)
- Durable execution: Redis Streams consumer groups + LangGraph Postgres checkpointing survive worker restarts
- MCP tool layer: local stdio + remote HTTP MCP servers, per-agent allowlists, retry policies, full audit trail
- Memory: hot (Redis) -> structured (Postgres JSONB) -> semantic (pgvector HNSW cosine) retrieval chain
- Concurrency: per-session + per-tool semaphores, backpressure via 429, dead-letter queue
- Observability: structlog structured logs, Prometheus metrics, OpenTelemetry traces spanning API -> worker -> graph node -> MCP call
- SSE streaming: real-time task lifecycle events over GET /stream/{session_id}
- Multi-provider LLMs: OpenAI, Anthropic, OpenRouter - selectable per agent role

## Table of Contents
1. Architecture
2. Prerequisites
3. Quickstart
4. Local Dev Without Docker
5. Configuration
6. API Reference
7. Task Classes
8. MCP Tool Servers
9. Memory System
10. Streaming (SSE)
11. Observability
12. Benchmarks
13. Testing
14. Make Targets
15. Project Layout

## Architecture
Client -> FastAPI (app/main.py) -> Redis Streams (queue:tasks) -> Worker (app/workers/runner.py) -> LangGraph StateGraph <-> Postgres checkpointer (checkpoint_metadata)
Nodes: ingest -> route -> retrieve_memory -> plan -> execute_workers -> validate -> persist_memory -> respond
Two processes run from the same Docker image, different CMD: api (uvicorn FastAPI server) and worker (Redis Streams consumer loop).

## Prerequisites
- Docker + Docker Compose: v2.x
- Python: 3.11 - 3.13
- uv: any recent
- k6 (benchmarks only): v0.50+

At least one LLM provider API key is needed for multi-step and memory-dependent tasks:
- OPENAI_API_KEY - required for semantic memory embeddings (text-embedding-3-small)
- ANTHROPIC_API_KEY (optional)
- OPENROUTER_API_KEY (optional)

## Quickstart
1. Clone and enter the repo: git clone <repo-url> agentflow && cd agentflow
2. Create env file: cp deploy/.env.example deploy/.env
3. Start full stack: make dev
4. Smoke test: curl -s -H "Authorization: Bearer $AF_KEY" http://localhost:8000/health/ready | jq

## Local Dev Without Docker
1. uv sync --extra dev
2. docker compose -f deploy/docker-compose.yml up -d postgres redis
3. Set DATABASE_URL, DATABASE_DSN_SYNC, REDIS_URL, OPENAI_API_KEY
4. alembic upgrade head
5. python -m app.cli seed-key --user-id dev
6. Run make api and make worker in separate terminals

## Configuration
Core (ENV, LOG_LEVEL, SERVICE_NAME, API_HOST, API_PORT), Database (DATABASE_URL, DATABASE_DSN_SYNC, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB), Redis / Queue (REDIS_URL, QUEUE_STREAM, QUEUE_DLQ_STREAM, QUEUE_CONSUMER_GROUP), Concurrency (per_session_max_inflight=4, per_tool_max_inflight=8, dead_letter_after_attempts=5, worker_batch_size=4, worker_consumer_block_ms=5000), LLM Providers (OPENAI_API_KEY, ANTHROPIC_API_KEY, OPENROUTER_API_KEY), Validator (VALIDATOR_MODE=rules|llm|hybrid), Observability (OTEL_EXPORTER_OTLP_ENDPOINT, OTEL_TRACES_SAMPLER_ARG=1.0), Streaming (STREAM_KEEPALIVE_SECONDS=15).

## API Reference
- Health: GET /health/live, GET /health/ready
- Sessions: POST /sessions
- Tasks: POST /tasks (202 Accepted), GET /tasks/{id}, GET /tasks, POST /tasks/{id}/cancel
- Streaming: GET /stream/{session_id} (SSE events: task.status, task.token, task.tool, task.done, task.error, keepalive)
- Metrics: GET /metrics (Prometheus text format)

## Task Classes
- single_tool: routes input to one MCP tool, returns output
- multi_step: supervisor plans sequence of tool calls executed in order
- memory_dependent: retrieves prior session context before planning
Set memory_disabled: true in payload to skip retrieval and persistence.

## MCP Tool Servers
Integrated via langchain-mcp-adapters: echo_stdio (local stdio) and echo_http (http://mcp_http:9000/mcp). Supports custom MCPServerConfig, per-role mcp_allowlists, and tool_runs audit table.

## Memory System
Retrieval chain: 1. Hot cache (Redis sorted set) -> 2. Structured (Postgres JSONB) -> 3. Semantic (pgvector HNSW cosine, text-embedding-3-small, 1536-d). Gated by should_persist rubric; app/workers/cleanup.py handles expired semantic memory cleanup.

## Observability, Benchmarks, Testing, Make Targets & Project Layout
Logs via structlog, Prometheus metrics at GET /metrics, OpenTelemetry traces (task.execute -> graph.<node> -> mcp.tool_call). Benchmarks: make bench-load (k6), make bench-acc (30 scenarios), make demo. Tests: pytest tests/unit -q, make test, pytest --cov=app --cov-report=term-missing -q. Make targets: dev, up, down, migrate, seed, api, worker, test, lint, format, demo, bench-load, bench-acc. Project layout under app/, migrations/, deploy/, mcp_servers/, benchmarks/, scripts/, tests/.
