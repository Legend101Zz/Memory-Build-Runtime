# HTTP Adapter

Status: implemented as an optional FastAPI boundary, not production-hardened.

Current code lives in `src/mbr/adapters/http/app.py` and exposes health, init, event submission, patch apply, IR rebuild, session open/context, and one-shot context endpoints.

Still missing before production:

- authentication
- request IDs
- structured error envelope
- rate limiting
- server lifecycle CLI
