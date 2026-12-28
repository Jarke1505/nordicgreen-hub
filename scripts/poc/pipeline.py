"""End-to-end PoC orchestration with audit logging and idempotent batch reload."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime, timezone

from poc.bronze import derive_batch_id, load_bronze
from poc.config import DB_PATH, PII_SALT, DEFAULT_PII_SALT
from poc.db import connect, delete_batch, init_schema, table_counts
from poc.dq import run_dq
from poc.gold import build_gold
from poc.silver import build_silver


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _log_step(conn, batch_id, step_name, status, started, rows_in=None, rows_out=None, rows_quarantine=None, error=None):
    finished = _now()
    duration_ms = int((time.time() - started) * 1000)
    conn.execute(
        """
        INSERT INTO etl_audit_log (
            batch_id, step_name, status, rows_in, rows_out, rows_quarantine,
            started_at, finished_at, duration_ms, error_message
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            batch_id,
            step_name,
            status,
            rows_in,
            rows_out,
            rows_quarantine,
            datetime.fromtimestamp(started, timezone.utc).replace(microsecond=0).isoformat(),
            finished,
            duration_ms,
            error,
        ),
    )
    conn.commit()


def run_pipeline(batch_id: str | None = None, db_path=DB_PATH) -> dict:
    resolved_batch = batch_id or derive_batch_id()
    conn = connect(db_path)
    init_schema(conn)

    if PII_SALT == DEFAULT_PII_SALT:
        print("WARNING: using default PoC PII salt. Set NORDICGREEN_PII_SALT for a non-default key.")

    print(f"batch_id={resolved_batch}")
    print(f"database={db_path}")

    # Idempotent reload: replace all artefacts for this batch_id, keep audit history.
    delete_batch(conn, resolved_batch)

    steps = [
        ("bronze_load", lambda: load_bronze(conn, resolved_batch)),
        ("silver_conform", lambda: build_silver(conn, resolved_batch)),
        ("gold_publish", lambda: build_gold(conn, resolved_batch)),
        ("dq_checks", lambda: {"results": run_dq(conn, resolved_batch)}),
    ]

    summary = {"batch_id": resolved_batch, "db_path": str(db_path), "steps": {}, "dq": []}
    try:
        for step_name, fn in steps:
            started = time.time()
            try:
                result = fn()
                summary["steps"][step_name] = result
                if step_name == "dq_checks":
                    summary["dq"] = result["results"]
                    failed = [item for item in result["results"] if item["status"] != "PASS"]
                    status = "FAILED" if failed else "SUCCESS"
                    _log_step(
                        conn,
                        resolved_batch,
                        step_name,
                        status,
                        started,
                        rows_out=len(result["results"]),
                        error=None if not failed else f"{len(failed)} DQ checks failed",
                    )
                    if failed:
                        raise RuntimeError(f"DQ failed: {[item['check_name'] for item in failed]}")
                else:
                    _log_step(
                        conn,
                        resolved_batch,
                        step_name,
                        "SUCCESS",
                        started,
                        rows_in=result.get("rows_in"),
                        rows_out=result.get("rows_out"),
                        rows_quarantine=result.get("rows_quarantine"),
                    )
            except Exception as exc:
                if step_name != "dq_checks":
                    _log_step(conn, resolved_batch, step_name, "FAILED", started, error=str(exc))
                raise
        conn.execute("VACUUM")
        summary["table_counts"] = table_counts(conn)
        summary["db_size_bytes"] = db_path.stat().st_size
        return summary
    finally:
        conn.close()


def print_report(summary: dict) -> None:
    print()
    print("=== NordicGreen Hub PoC report ===")
    print(f"batch_id: {summary['batch_id']}")
    print(f"database: {summary['db_path']}")
    print(f"db_size_bytes: {summary['db_size_bytes']}")
    print(f"db_size_mb: {summary['db_size_bytes'] / (1024 * 1024):.2f}")
    print()
    print("Tables by layer:")
    for name, count in summary["table_counts"]:
        if name.startswith("bronze_"):
            layer = "bronze"
        elif name.startswith("silver_") or name.startswith("restricted_"):
            layer = "silver"
        elif name.startswith("gold_"):
            layer = "gold"
        else:
            layer = "control"
        print(f"  [{layer:<7}] {name:<42} {count:>8}")
    print()
    print("DQ checks:")
    for item in summary["dq"]:
        print(f"  {item['status']:<4} {item['check_name']}: expected={item['expected']} actual={item['actual']}")
