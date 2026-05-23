# V2 Package Choices

- Python 3.12+ is the target runtime.
- Pydantic v2 validates events, artifacts, patches, commits, runtime sessions, and packets.
- Typer + Rich provide the CLI adapter.
- FastAPI/Uvicorn are optional HTTP extras, imported only by the HTTP adapter.
- The MCP adapter exposes a concrete local registry and can be wired to the official MCP SDK later.
- SQLite and FTS5 power the local IR without making vector search source truth.
- The current writer lock uses `fcntl`, which is appropriate for this local macOS/Linux MVP. A cross-platform lock package can replace it later.
- Rendering is deterministic Python string rendering. Jinja2 can be introduced when templates grow, but markdown remains derived either way.
- Live daemon calls use an OpenAI-compatible HTTP boundary with standard-library `urllib` so provider support does not become a required install dependency. Hosted OpenAI, OpenRouter, generic OpenAI-compatible APIs, and local servers share this boundary. A richer `httpx` client can replace it later.
- Tests use pytest and avoid live provider calls.
