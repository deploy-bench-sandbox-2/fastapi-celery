from app.db import connect

MIGRATIONS = [
    (
        "001_reports",
        """
        CREATE TABLE reports (
            id SERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            numbers JSONB NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            summary JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            finished_at TIMESTAMPTZ
        )
        """,
    ),
    (
        "002_health_and_pings",
        """
        CREATE TABLE health_probe (
            nonce TEXT PRIMARY KEY,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        CREATE TABLE worker_pings (
            token TEXT PRIMARY KEY,
            seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """,
    ),
]


def run():
    with connect(timeout=10) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for version, sql in MIGRATIONS:
            if version in applied:
                continue
            with conn.transaction():
                conn.execute(sql)
                conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            print(f"applied {version}")
        print("migrations up to date")


if __name__ == "__main__":
    run()
