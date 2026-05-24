.PHONY: install sync test test-unit test-integration lint format typecheck coverage build docs-check dogfood smoke-cli smoke-http smoke-mcp architecture-sim

install:
	UV_CACHE_DIR=.uv-cache uv pip install -e ".[dev]"

sync:
	UV_CACHE_DIR=.uv-cache uv pip install -e ".[dev]"

test:
	pytest

test-unit:
	pytest tests -m "not integration"

test-integration:
	pytest tests -m integration || [ $$? -eq 5 ]

lint:
	ruff check src tests

format:
	ruff format src tests

typecheck:
	mypy src/mbr

coverage:
	pytest --cov=mbr --cov-report=term-missing

build:
	python -m build --no-isolation

docs-check:
	test -f docs/v2-architecture.md
	test -f docs/v2-noob-codebase-walkthrough.md
	test -f docs/v2-advanced-python-techniques.md
	test -f docs/v2-production-readiness-audit.md
	test -f docs/next-session-production-prompt.md
	test -f docs/next-session-real-client-verification-prompt.md
	test -f CLAUDE.md

dogfood:
	mbr dogfood

smoke-cli:
	mbr init /tmp/mbr-smoke-cli

smoke-http:
	python -c "from mbr.adapters.http import create_app; print(create_app)"

smoke-mcp:
	python -c "from mbr.adapters.mcp import create_mcp_server; print(create_mcp_server().tools())"

architecture-sim:
	python scripts/mbr_architecture_simulation.py
