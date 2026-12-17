# AgentFlow

AgentFlow is a production-grade LangGraph task orchestration runtime built with FastAPI, Redis Streams, and PostgreSQL (pgvector) with MCP tool servers and multi-tier session memory.

## Key Capabilities
- **Task Classes:** `single_tool`, `multi_step`, `memory_dependent`
- **Durable Execution:** Redis Streams consumer groups + LangGraph Postgres checkpointing
- **Memory Tiers:** Hot (Redis) -> Structured (Postgres JSONB) -> Semantic (pgvector HNSW)
- **Providers:** OpenAI, Anthropic, OpenRouter
