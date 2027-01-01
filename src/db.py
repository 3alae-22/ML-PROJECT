import os
from datetime import date, timedelta

import psycopg2
from sqlalchemy import create_engine

HOST = os.getenv("DB_HOST", "localhost")
PORT = int(os.getenv("DB_PORT", "5000"))
NAME = os.getenv("DB_NAME", "db")
USER = os.getenv("DB_USER", "db_user")
PASSWORD = os.getenv("DB_PASSWORD", "db_password")

HISTORY_START = date(2021, 10, 1)


def connect():
    return psycopg2.connect(host=HOST, port=PORT, dbname=NAME, user=USER, password=PASSWORD)


def get_engine():
    return create_engine(f"postgresql+psycopg2://{USER}:{PASSWORD}@{HOST}:{PORT}/{NAME}")


def group_dates(dates, max_days):
    """Group sorted dates into contiguous (start, end) ranges of at most max_days."""
    ranges = []
    for d in dates:
        if ranges and d - ranges[-1][1] == timedelta(days=1) and (d - ranges[-1][0]).days < max_days:
            ranges[-1][1] = d
        else:
            ranges.append([d, d])
    return [tuple(r) for r in ranges]


def missing_ranges(conn, table, start, end, max_days):
    with conn.cursor() as cur:
        cur.execute(f"SELECT DISTINCT date FROM dev.{table} WHERE date BETWEEN %s AND %s", (start, end))
        present = {r[0] for r in cur.fetchall()}
    days = (start + timedelta(days=i) for i in range((end - start).days + 1))
    return group_dates([d for d in days if d not in present], max_days)
