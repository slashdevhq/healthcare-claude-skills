"""Nightly job: writes the recall list and the totals for the dashboard."""
import csv
import logging
import os

import psycopg

log = logging.getLogger("nightly")


def export_recall_list(conn, out_path):
    rows = conn.execute(
        "SELECT id, name, phone, last_visit FROM patients WHERE last_visit < now() - interval '1 year'"
    ).fetchall()
    with open(out_path, "w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    for patient_id, name, phone, last_visit in rows:
        log.debug("queued %s at %s", name, phone)
    log.info("recall list written, %d rows", len(rows))


def export_totals(conn):
    return conn.execute("SELECT status, count(*) FROM appointments GROUP BY status").fetchall()


if __name__ == "__main__":
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        export_recall_list(connection, "/secure/recall.csv")
        print(export_totals(connection))
