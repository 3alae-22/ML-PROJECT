import argparse
from datetime import date, timedelta

from psycopg2.extras import execute_values

from src.db import HISTORY_START, connect, missing_ranges


def snap(value, resolution=0.25):
    return round(round(value / resolution) * resolution, 2)


def ingest(table, ddl, columns, fetch_rows, start=None, end=None, lag_days=5, max_days=31):
    """Load only the dates missing from dev.<table>, one commit per range."""
    start = start or HISTORY_START
    end = min(end or date.max, date.today() - timedelta(days=lag_days))
    conn = connect()
    try:
        with conn.cursor() as cur:
            # parallel tasks may create the schema at the same time
            cur.execute("SELECT pg_advisory_xact_lock(1)")
            cur.execute("CREATE SCHEMA IF NOT EXISTS dev")
            cur.execute(ddl)
        conn.commit()
        ranges = missing_ranges(conn, table, start, end, max_days)
        print(f"{table}: {len(ranges)} missing range(s) between {start} and {end}")
        total = 0
        for first, last in ranges:
            rows = fetch_rows(first, last)
            if rows:
                with conn.cursor() as cur:
                    execute_values(
                        cur,
                        f"INSERT INTO dev.{table} ({', '.join(columns)}) VALUES %s ON CONFLICT DO NOTHING",
                        rows,
                        page_size=5000,
                    )
                conn.commit()
            total += len(rows)
            print(f"{table}: {first} -> {last}: {len(rows)} rows", flush=True)
        return total
    finally:
        conn.close()


def run_cli(main):
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    args = parser.parse_args()
    main(args.start, args.end)
