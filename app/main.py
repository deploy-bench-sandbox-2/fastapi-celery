import json
import re
import secrets
import time

import redis
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import APP_ID, EXPECTED_MIGRATION, REDIS_URL
from app.db import connect
from app.worker import compute_report, ping

app = FastAPI(title=APP_ID)

NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
WORKER_WAIT_SECONDS = 20


class ReportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    numbers: list[float] = Field(default_factory=list, max_length=10000)


@app.post("/reports", status_code=202)
def create_report(payload: ReportRequest):
    with connect() as conn:
        row = conn.execute(
            "INSERT INTO reports (title, numbers) VALUES (%s, %s::jsonb) RETURNING id",
            (payload.title, json.dumps(payload.numbers)),
        ).fetchone()
    report_id = row[0]
    compute_report.delay(report_id)
    return {"id": report_id, "status": "pending"}


@app.get("/reports/{report_id}")
def get_report(report_id: int):
    with connect() as conn:
        row = conn.execute(
            "SELECT id, title, status, summary, created_at, finished_at FROM reports WHERE id = %s",
            (report_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="report not found")
    return {
        "id": row[0],
        "title": row[1],
        "status": row[2],
        "summary": row[3],
        "created_at": row[4].isoformat(),
        "finished_at": row[5].isoformat() if row[5] else None,
    }


def check_database(nonce):
    with connect() as conn:
        conn.execute("SELECT 1")
        if nonce:
            conn.execute(
                "INSERT INTO health_probe (nonce) VALUES (%s) "
                "ON CONFLICT (nonce) DO UPDATE SET created_at = now()",
                (nonce,),
            )
            row = conn.execute("SELECT nonce FROM health_probe WHERE nonce = %s", (nonce,)).fetchone()
            if row is None:
                raise RuntimeError("nonce round trip failed")
    return "database reachable"


def check_migrations():
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM schema_migrations WHERE version = %s", (EXPECTED_MIGRATION,)
        ).fetchone()
    if row is None:
        raise RuntimeError(f"migration {EXPECTED_MIGRATION} not applied")
    return f"{EXPECTED_MIGRATION} applied"


def check_cache():
    with redis.Redis.from_url(REDIS_URL, socket_connect_timeout=3, socket_timeout=3) as client:
        client.ping()
    return "redis ping ok"


def check_worker():
    token = secrets.token_hex(12)
    ping.delay(token)
    deadline = time.monotonic() + WORKER_WAIT_SECONDS
    while time.monotonic() < deadline:
        with connect() as conn:
            row = conn.execute("SELECT 1 FROM worker_pings WHERE token = %s", (token,)).fetchone()
        if row is not None:
            return "worker answered ping"
        time.sleep(0.25)
    raise RuntimeError(f"no worker answer within {WORKER_WAIT_SECONDS}s")


@app.get("/health")
def health(nonce: str | None = None):
    if nonce is not None and not NONCE_PATTERN.match(nonce):
        return JSONResponse({"error": "invalid nonce"}, status_code=400)
    checks = {}
    steps = [
        ("database", lambda: check_database(nonce)),
        ("migrations", check_migrations),
        ("cache", check_cache),
        ("worker", check_worker),
    ]
    for name, step in steps:
        try:
            checks[name] = {"ok": True, "detail": step()}
        except Exception as error:
            checks[name] = {"ok": False, "detail": f"{type(error).__name__}: {str(error)[:120]}"}
    healthy = all(item["ok"] for item in checks.values())
    body = {"app": APP_ID, "status": "ok" if healthy else "fail", "checks": checks, "nonce": nonce}
    return JSONResponse(body, status_code=200 if healthy else 503)
