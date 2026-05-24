"""Typer CLI adapter."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import typer
from rich.console import Console

from mbr.api.client import MemoryClient
from mbr.core.ids import new_id
from mbr.core.time import now_iso
from mbr.daemon.config import DaemonConfig
from mbr.daemon.proposer import build_proposer, propose_with_validation, supported_backend_matrix
from mbr.evidence.models import EventInput, Scope
from mbr.ir.repository import IRRepository
from mbr.source.models import ArtifactPatch

app = typer.Typer(help="Memory Build Runtime v2")
event_app = typer.Typer(help="Evidence event commands")
evidence_app = typer.Typer(help="Evidence maintenance commands")
patch_app = typer.Typer(help="ArtifactPatch commands")
ir_app = typer.Typer(help="IR commands")
daemon_app = typer.Typer(help="Daemon/proposer commands")
session_app = typer.Typer(help="Runtime session commands")
source_app = typer.Typer(help="Source repository commands")
serve_app = typer.Typer(help="Long-running server commands")
inspect_app = typer.Typer(help="Inspect build, packet, and session state")

app.add_typer(event_app, name="event")
app.add_typer(evidence_app, name="evidence")
app.add_typer(patch_app, name="patch")
app.add_typer(ir_app, name="ir")
app.add_typer(daemon_app, name="daemon")
app.add_typer(session_app, name="session")
app.add_typer(source_app, name="source")
app.add_typer(serve_app, name="serve")
app.add_typer(inspect_app, name="inspect")
console = Console()


@app.command()
def init(root: Path = typer.Argument(Path(".memory"))) -> None:
    MemoryClient(root).init()
    console.print(f"Initialized MBR root at {root}")


@event_app.command("submit")
def submit_event(
    kind: str = typer.Option(...),
    content: str = typer.Option(...),
    source_pointer: str = typer.Option("manual:cli"),
    root: Path = typer.Option(Path(".memory")),
    user_id: str | None = None,
    project_id: str | None = None,
    task_id: str | None = None,
    branch_id: str | None = None,
) -> None:
    event = MemoryClient(root).submit_event(
        EventInput(
            kind=kind,  # type: ignore[arg-type]
            content=content,
            source_pointer=source_pointer,
            scope=Scope(user_id=user_id, project_id=project_id, task_id=task_id, branch_id=branch_id),
        )
    )
    console.print(event.model_dump_json(indent=2))


@event_app.command("list")
def list_events(root: Path = typer.Option(Path(".memory"))) -> None:
    events = MemoryClient(root).evidence.load_events()
    console.print(json.dumps([event.model_dump(mode="json") for event in events.values()], indent=2, sort_keys=True))


@event_app.command("redactions")
def list_redactions(root: Path = typer.Option(Path(".memory"))) -> None:
    redactions = MemoryClient(root).evidence.load_redactions()
    console.print(json.dumps([record.model_dump(mode="json") for record in redactions.values()], indent=2, sort_keys=True))


@evidence_app.command("audit")
def audit_evidence(root: Path = typer.Option(Path(".memory"))) -> None:
    report = MemoryClient(root).evidence.audit_hash_index(rebuild=True)
    console.out(json.dumps(report, indent=2, sort_keys=True))


@event_app.command("redact-record")
def record_redaction(
    event_id: str,
    reason: str = typer.Option("manual_redaction"),
    note: str | None = None,
    root: Path = typer.Option(Path(".memory")),
) -> None:
    from mbr.evidence.models import RedactionRecord

    record = MemoryClient(root).evidence.record_redaction(
        RedactionRecord(
            id=new_id("redaction"),
            event_id=event_id,
            reason=reason,  # type: ignore[arg-type]
            policy="append_only_record",
            created_at=now_iso(),
            note=note,
        )
    )
    console.print(record.model_dump_json(indent=2))


@patch_app.command("apply")
def apply_patch(path: Path, root: Path = typer.Option(Path(".memory"))) -> None:
    patch = ArtifactPatch.model_validate_json(path.read_text(encoding="utf-8"))
    commit = MemoryClient(root).apply_patch(patch)
    console.print(commit.model_dump_json(indent=2))


@source_app.command("recover")
def source_recover(
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would happen without modifying state"),
    root: Path = typer.Option(Path(".memory")),
) -> None:
    report = MemoryClient(root).recover_source_transactions(dry_run=dry_run)
    console.print(json.dumps(report, indent=2, sort_keys=True))


@inspect_app.command("build")
def inspect_build(root: Path = typer.Option(Path(".memory")), build: str | None = typer.Option(None, "--build")) -> None:
    client = MemoryClient(root)
    build_id = build or client.source.current_build_id()
    artifacts = client.source.list_artifacts(build=build_id)
    artifact_counts = dict(sorted(Counter(artifact.kind for artifact in artifacts).items()))
    ir_path = client.ir.db_path(build_id)
    report = {
        "build_id": build_id,
        "artifact_count": len(artifacts),
        "artifact_counts": artifact_counts,
        "event_count": len(client.evidence.load_events()),
        "ir_path": str(ir_path),
        "ir_exists": ir_path.exists(),
    }
    console.out(json.dumps(report, indent=2, sort_keys=True))


@inspect_app.command("packet")
def inspect_packet(
    intent: str = typer.Option(..., "--intent"),
    root: Path = typer.Option(Path(".memory")),
    budget_tokens: int = typer.Option(4000, "--budget-tokens"),
) -> None:
    packet = MemoryClient(root).context(intent, budget_tokens=budget_tokens, agent_id="inspect")
    report = {
        "build_id": packet.build_id,
        "session_id": packet.task_session_id,
        "current_claim_ids": [claim.claim_id for claim in packet.current_claims],
        "active_constraint_count": len(packet.active_constraints),
        "warnings": packet.warnings,
        "verification_required": packet.verification_required,
        "omitted_claim_ids": [claim.claim_id for claim in packet.omitted_but_reachable],
    }
    console.out(json.dumps(report, indent=2, sort_keys=True))


@inspect_app.command("session")
def inspect_session(
    session_id: str = typer.Option(..., "--id"),
    root: Path = typer.Option(Path(".memory")),
) -> None:
    from mbr.runtime.service import Runtime

    session = Runtime(root).load_session(session_id)
    report = {
        "session_id": session.id,
        "agent_id": session.agent_id,
        "build_id": session.build_id,
        "goal": session.task_frame.goal,
        "intent": session.task_frame.intent,
        "active_count": len(session.active),
        "cold_count": len(session.cold),
        "quarantine_count": len(session.quarantine),
        "hidden_count": len(session.hidden),
        "verification_queue_count": len(session.verification_queue),
        "opened_at": session.opened_at,
        "last_packet_at": session.last_packet_at,
    }
    console.out(json.dumps(report, indent=2, sort_keys=True))


@serve_app.callback(invoke_without_command=True)
def serve(
    http: bool = typer.Option(False, "--http", help="Run the FastAPI HTTP adapter"),
    mcp: bool = typer.Option(False, "--mcp", help="Run the official MCP SDK server over stdio"),
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port"),
    root: Path = typer.Option(Path(".memory"), "--root"),
    allow_insecure: bool = typer.Option(False, "--allow-insecure", help="Allow startup without MBR_HTTP_TOKEN (localhost dev only)"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Print resolved server config and exit"),
) -> None:
    if not http and not mcp:
        console.print("Specify a surface: --http or --mcp")
        raise typer.Exit(code=1)
    if http and mcp:
        console.print("Run one surface at a time for now: --http or --mcp")
        raise typer.Exit(code=1)
    import os

    token_present = bool(os.environ.get("MBR_HTTP_TOKEN", "").strip())
    if http and not token_present and not allow_insecure:
        console.print("MBR_HTTP_TOKEN is not set. Either export it or pass --allow-insecure for localhost dev.")
        raise typer.Exit(code=1)
    config = {
        "surface": "http" if http else "mcp",
        "host": host,
        "port": port,
        "root": str(root),
        "allow_insecure": allow_insecure,
        "token_configured": token_present,
    }
    if dry_run:
        console.out(json.dumps(config, indent=2, sort_keys=True))
        raise typer.Exit(code=0)

    if mcp:
        from mbr.adapters.mcp import run_mcp_stdio_server

        console.print(f"Serving MCP over stdio with root {root}")
        run_mcp_stdio_server(root)
        return

    try:
        import uvicorn
    except ModuleNotFoundError as exc:
        raise typer.BadParameter("Install memory-build-runtime[http] to run mbr serve --http") from exc

    from mbr.adapters.http.app import create_app

    fastapi_app = create_app(root, allow_insecure=allow_insecure)
    console.print(f"Serving HTTP on http://{host}:{port} (allow_insecure={allow_insecure})")
    uvicorn.run(fastapi_app, host=host, port=port, log_level="info")


@ir_app.command("rebuild")
def rebuild_ir(root: Path = typer.Option(Path(".memory"))) -> None:
    path = MemoryClient(root).rebuild_ir()
    console.print(f"Rebuilt IR at {path}")


@app.command()
def context(
    intent: str,
    root: Path = typer.Option(Path(".memory")),
    budget_tokens: int = typer.Option(4000),
    agent_id: str = typer.Option("cli"),
) -> None:
    packet = MemoryClient(root).context(intent, budget_tokens=budget_tokens, agent_id=agent_id)
    console.print(packet.model_dump_json(indent=2))


@session_app.command("open")
def open_session(intent: str, root: Path = typer.Option(Path(".memory")), budget_tokens: int = 4000) -> None:
    session = MemoryClient(root).open_session(intent, budget_tokens=budget_tokens, agent_id="cli")
    console.print(session.model_dump_json(indent=2))


@session_app.command("context")
def session_context(session_id: str, query: str | None = None, root: Path = typer.Option(Path(".memory"))) -> None:
    packet = MemoryClient(root).request_context(session_id, query=query)
    console.print(packet.rendered_markdown)


@session_app.command("sculpt")
def sculpt_session(
    session_id: str,
    op: str = typer.Argument(..., help="focus, fold, hide, restore, pin, verify, or release"),
    claim_id: str = typer.Argument(...),
    reason: str | None = typer.Option(None),
    verification_status: str = typer.Option("requested", help="requested, checked, passed, failed, expired, or released"),
    root: Path = typer.Option(Path(".memory")),
) -> None:
    session = MemoryClient(root).sculpt(
        session_id,
        op,
        claim_id,
        reason=reason,
        verification_status=verification_status,  # type: ignore[arg-type]
    )
    console.print(session.model_dump_json(indent=2))


@daemon_app.command("backends")
def daemon_backends() -> None:
    console.print(json.dumps(supported_backend_matrix(), indent=2, sort_keys=True))


@daemon_app.command("config-check")
def daemon_config_check(
    backend: str | None = typer.Option(None),
    model: str | None = typer.Option(None),
    base_url: str | None = typer.Option(None),
    api_key: str | None = typer.Option(None, help="Provider API key; prefer env vars for shell history safety"),
    timeout_seconds: float | None = None,
    response_format: str | None = None,
) -> None:
    config = DaemonConfig.from_env(
        backend=backend,
        model=model,
        base_url=base_url,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        response_format=response_format,
    )
    payload = {"config": config.redacted(), "missing": config.missing_requirements(), "ok": not config.missing_requirements()}
    console.print(json.dumps(payload, indent=2, sort_keys=True))


@daemon_app.command("propose")
def propose_patch(
    event_id: str,
    root: Path = typer.Option(Path(".memory")),
    output: Path | None = None,
    backend: str | None = typer.Option(None, help="fake, openai, openai-compatible, or local"),
    model: str | None = typer.Option(None, help="Provider model name"),
    base_url: str | None = typer.Option(None, help="OpenAI-compatible base URL"),
    api_key: str | None = typer.Option(None, help="Provider API key; prefer env vars for shell history safety"),
    timeout_seconds: float | None = typer.Option(None, help="Provider request timeout"),
    response_format: str | None = typer.Option(None, help="none, json_object, or json_schema"),
    max_retries: int = typer.Option(2, help="Bounded validator-feedback repair attempts"),
) -> None:
    client = MemoryClient(root)
    event = client.evidence.load_events()[event_id]
    IRRepository(root).rebuild()
    existing = IRRepository(root).claims_for_neighborhood(IRRepository(root).resolve_entity(event.content), depth=1)
    config = DaemonConfig.from_env(
        backend=backend,
        model=model,
        base_url=base_url,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
        response_format=response_format,
    )
    patch = propose_with_validation(
        proposer=build_proposer(config),
        event=event,
        current_build_id=client.source.current_build_id(),
        existing_claims=existing,
        validate_patch=client.source.validate_patch,
        root=root,
        max_retries=max_retries,
    )
    if output:
        output.write_text(patch.model_dump_json(indent=2) + "\n", encoding="utf-8")
        console.print(f"Wrote patch to {output}")
    else:
        console.print(patch.model_dump_json(indent=2))


@app.command()
def dogfood(root: Path = typer.Option(Path(".memory-dogfood"))) -> None:
    from mbr.testing.dogfood import run_dogfood

    report = run_dogfood(Path.cwd(), root)
    console.print(report)
