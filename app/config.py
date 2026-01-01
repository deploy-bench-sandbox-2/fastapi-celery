import os

APP_ID = "fastapi-celery"
EXPECTED_MIGRATION = "002_health_and_pings"

DATABASE_URL = os.environ.get("DATABASE_URL", "postgres://postgres:postgres@localhost:5432/postgres")
REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
