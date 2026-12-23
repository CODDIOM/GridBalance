"""FastAPI Control Core entrypoint for GridBalance-IoT.

Wires MQTT v5, the 2-second closed-loop engine, REST routers, WebSockets, and static Web UI.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import math
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.backup import scheduled_backup, upload_backup
from backend.control_core import ControlCoreState
from backend.leader_election import acquire_leader, release_leader
from backend.logging_config import configure_logging
from backend.mqtt_worker import MQTTWorker
from backend.ocpp_ws import handle_ocpp_websocket
from backend.routers.agent import router as agent_router
from backend.routers.ai import router as ai_router
from backend.routers.control import router as control_router
from backend.routers.evse import router as evse_router
from backend.routers.leader import router as leader_router
from backend.routers.migrations import router as migrations_router
from backend.routers.restore import router as restore_router
from backend.routers.security import authenticate_read_request, verify_ws_token
from backend.routers.sites_auth import router as sites_auth_router
from backend.routers.system import router as system_router
from backend.routers.telemetry import router as telemetry_router
from backend.settings import (
    backup_compressed,
    backup_directory,
    backup_interval_hours,
    backup_keep,
    backup_offsite_enabled,
    backup_s3_bucket,
    configured_worker_count,
    cors_origins,
    docs_enabled,
    enforce_runtime_config,
    environment,
    is_production,
    leader_election_enabled,
    leader_instance_id,
    leader_lease_seconds,
    retention_days,
)
from shared.config import APP_VERSION, GRID_CONFIG, load_dotenv

configure_logging()
logger = logging.getLogger("gridbalance.core")
access_logger = logging.getLogger("gridbalance.access")
_REQUEST_ID_RE = re.compile(r"[^A-Za-z0-9_.-]")


def _request_id(raw: str) -> str:
    cleaned = _REQUEST_ID_RE.sub("", raw or "")[:64]
    return cleaned or uuid.uuid4().hex[:16]

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

state = ControlCoreState()
state.is_leader = True



async def retention_task() -> None:
    """Prune operational history once at startup and then hourly."""
    while True:
        try:
            windows = retention_days()
            deleted = await asyncio.to_thread(
                state.db.prune_retention,
                telemetry_days=windows["telemetry_days"],
                session_days=windows["session_days"],
                agent_days=windows["agent_days"],
            )
            if any(deleted.values()):
                logger.info("Retention pruned %s", deleted)
        except Exception as exc:  # noqa: BLE001 - maintenance must never kill the app
            logger.warning("Retention pruning failed: %s", exc)
        await asyncio.sleep(3600.0)


async def backup_task() -> None:
    """Write a timestamped database backup on a fixed interval with rotation."""
    directory = backup_directory()
    interval_h = backup_interval_hours()
    if not directory or interval_h <= 0:
        return
    while True:
        try:
            result = await asyncio.to_thread(
                scheduled_backup,
                directory,
                db_path=getattr(state.db, "db_path", None),
                database_url=state.db.database_url,
                compress=backup_compressed(),
                keep=backup_keep(),
            )
            logger.info(
                "Scheduled backup written to %s (%s bytes, %s pruned)",
                result["destination"],
                result["bytes"],
                len(result["removed"]),
            )
            if backup_offsite_enabled():
                try:
                    up = await asyncio.to_thread(
                        upload_backup, result["destination"], bucket=backup_s3_bucket()
                    )
                    logger.info("Offsite backup uploaded to %s/%s", up["bucket"], up["key"])
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Offsite backup upload failed: %s", exc)
        except Exception as exc:  # noqa: BLE001 - maintenance must never kill the app
            logger.warning("Scheduled database backup failed: %s", exc)
        await asyncio.sleep(interval_h * 3600.0)


async def control_loop_task() -> None:
    while True:
        try:
            snapshot = state.run_control_cycle()
            payload = snapshot.model_dump_json()
            dead_clients: list[WebSocket] = []
            for ws in list(state.ws_clients):
                try:
                    await ws.send_text(payload)
                except (RuntimeError, ConnectionError, OSError) as exc:
                    logger.debug("WebSocket send failed, pruning client: %s", exc)
                    dead_clients.append(ws)
            for ws in dead_clients:
                state.ws_clients.discard(ws)
        except Exception as exc:
            logger.exception("Error in 2s control loop: %s", exc)
        await asyncio.sleep(GRID_CONFIG.control_loop_interval_s)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if "PYTEST_CURRENT_TEST" not in os.environ:
        load_dotenv(FRONTEND_DIR.parent / ".env")
        if not state.db.get_agent_setting("mode"):
            env_mode = os.getenv("GRIDBALANCE_AGENT_MODE", "").strip().lower()
            if env_mode in ("off", "shadow", "auto"):
                state.ai_agent.mode = env_mode
    enforce_runtime_config()
    if is_production():
        logger.info("Starting GridBalance-IoT in production mode.")
    if configured_worker_count() > 1:
        logger.warning(
            "%s workers configured: every worker runs its own control loop and MQTT client. "
            "Run a single control-core worker (or scale the API behind a separate controller).",
            configured_worker_count(),
        )

    is_leader = True
    if leader_election_enabled():
        try:
            is_leader = await asyncio.to_thread(
                acquire_leader,
                state.db,
                leader_instance_id(),
                leader_lease_seconds(),
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Leader election failed (%s); assuming leader.", exc)
            is_leader = True
    state.is_leader = is_leader
    app.state.is_leader = is_leader
    if is_leader:
        logger.info("This instance is the LEADER (%s).", leader_instance_id())
    else:
        logger.info("This instance is a FOLLOWER (%s); standing by.", leader_instance_id())

    loop = asyncio.get_running_loop()
    state.mqtt = None
    tasks: list[asyncio.Task] = []
    if is_leader:
        state.mqtt = MQTTWorker(
            on_meter_telemetry=state.on_meter_telemetry,
            on_evse_telemetry=state.on_evse_telemetry,
            on_evse_status=state.on_evse_status,
            on_alert=state.on_alert,
        )
        state.mqtt.start(loop)
        tasks = [
            asyncio.create_task(control_loop_task()),
            asyncio.create_task(retention_task()),
            asyncio.create_task(backup_task()),
        ]
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        with contextlib.suppress(asyncio.CancelledError):
            await task
    if state.mqtt:
        state.mqtt.stop()
    if leader_election_enabled() and is_leader:
        try:
            await asyncio.to_thread(release_leader, state.db, leader_instance_id())
        except Exception:  # noqa: BLE001
            pass
    state.db.close()


_docs = docs_enabled()
app = FastAPI(
    title="GridBalance-IoT Control Core",
    version=APP_VERSION,
    lifespan=lifespan,
    description=f"GridBalance-IoT control core ({environment()}) v{APP_VERSION}",
    docs_url="/docs" if _docs else None,
    redoc_url="/redoc" if _docs else None,
    openapi_url="/openapi.json" if _docs else None,
)
app.state.core = state


def _finite_json(value: object) -> object:
    """Replace NaN/Infinity before JSON encoding: json.dumps(allow_nan=False) would raise a 500."""
    if isinstance(value, float) and not math.isfinite(value):
        return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
    if isinstance(value, dict):
        return {key: _finite_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite_json(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Return a clean 422 even when a rejected input contained a non-finite JSON float."""
    return JSONResponse(status_code=422, content={"detail": _finite_json(jsonable_encoder(exc.errors()))})

# Health and login probes stay public for orchestrators; every other /api route requires
# an authenticated identity in production (frontend requests already carry Bearer/X-API-Key).
READ_PUBLIC_PATHS = {"/api/health", "/api/health/ready", "/api/auth/login"}


@app.middleware("http")
async def enforce_production_read_auth(request, call_next):
    path = request.url.path
    guarded = path.startswith("/api/") or path == "/metrics"
    if (
        is_production()
        and guarded
        and path not in READ_PUBLIC_PATHS
        and request.method != "OPTIONS"
    ):
        try:
            authenticate_read_request(request)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return await call_next(request)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if is_production():
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    return response


@app.middleware("http")
async def request_context(request, call_next):
    request_id = _request_id(request.headers.get("x-request-id", ""))
    request.state.request_id = request_id
    client = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        access_logger.exception(
            "request_failed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "client": client,
            },
        )
        raise
    access_logger.info(
        "request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "client": client,
        },
    )
    response.headers["X-Request-ID"] = request_id
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(telemetry_router)
app.include_router(system_router)
app.include_router(sites_auth_router)
app.include_router(control_router)
app.include_router(evse_router)
app.include_router(agent_router)
app.include_router(ai_router)
app.include_router(leader_router)
app.include_router(migrations_router)
app.include_router(restore_router)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    if not verify_ws_token(ws.query_params.get("token")):
        await ws.close(code=1008)
        return
    await ws.accept()
    core = ws.app.state.core
    core.ws_clients.add(ws)
    try:
        snapshot = core.run_control_cycle()
        await ws.send_text(snapshot.model_dump_json())
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        core.ws_clients.discard(ws)


@app.websocket("/ocpp/{evse_id}")
async def ocpp_endpoint(ws: WebSocket, evse_id: str) -> None:
    token = ws.query_params.get("token")
    authorization = ws.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if is_production() and not verify_ws_token(token):
        await ws.close(code=1008)
        return
    await handle_ocpp_websocket(ws, evse_id, ws.app.state.core)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    def serve_index():
        return FileResponse(
            str(FRONTEND_DIR / "index.html"),
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
