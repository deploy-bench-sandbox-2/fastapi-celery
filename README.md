# fastapi-celery

A small report service. A client posts a title and a list of numbers, the web process stores the request in Postgres and hands the computation to a Celery worker, and the worker writes back a summary (count, sum, mean, min, max).

The web process and the worker run from the same code; the worker module is `app.worker`. Redis is both the Celery broker and the result backend. Schema migrations live in `app/migrate.py`, which records applied versions in a `schema_migrations` table. They are not applied when the web process starts.

## Endpoints

- `POST /reports` with JSON `{"title": "...", "numbers": [1, 2, 3]}` creates a report request and returns 202 with its id.
- `GET /reports/{id}` returns the report status (`pending` or `done`) and its summary once computed.
- `GET /health` returns JSON with checks `database`, `migrations`, `cache` and `worker`. The worker check enqueues a ping task carrying a fresh token and waits up to 20 seconds for the worker to record it. The status is 200 when every check passes and 503 otherwise. An optional `?nonce=` (1 to 64 characters, letters, digits, `_`, `-`) is written to and read back from the database and echoed in the response.

## Environment variables

- `DATABASE_URL`: Postgres connection URL. Default `postgres://postgres:postgres@localhost:5432/postgres`.
- `REDIS_URL`: Redis URL used as Celery broker and result backend. Default `redis://localhost:6379/0`.
- `PORT`: HTTP port of the web process. Default 8080.
