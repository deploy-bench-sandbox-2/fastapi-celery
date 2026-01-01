import json
import statistics

from celery import Celery

from app.config import REDIS_URL
from app.db import connect

celery_app = Celery("fastapi_celery", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.task_default_queue = "reports"
celery_app.conf.broker_connection_retry_on_startup = True


@celery_app.task
def compute_report(report_id):
    with connect(timeout=5) as conn:
        row = conn.execute("SELECT numbers FROM reports WHERE id = %s", (report_id,)).fetchone()
        if row is None:
            return None
        numbers = row[0]
        summary = {
            "count": len(numbers),
            "sum": sum(numbers),
            "mean": statistics.fmean(numbers) if numbers else None,
            "min": min(numbers) if numbers else None,
            "max": max(numbers) if numbers else None,
        }
        conn.execute(
            "UPDATE reports SET status = 'done', summary = %s::jsonb, finished_at = now() WHERE id = %s",
            (json.dumps(summary), report_id),
        )
    return summary


@celery_app.task
def ping(token):
    with connect(timeout=5) as conn:
        conn.execute(
            "INSERT INTO worker_pings (token) VALUES (%s) ON CONFLICT (token) DO NOTHING", (token,)
        )
    return token
