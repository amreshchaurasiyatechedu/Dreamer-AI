import json
import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from app.services.subtitles import render

_RENDER_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="dreamer-render")
_DB_LOCK = threading.Lock()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _database(export_dir):
    root = Path(export_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root / "export-jobs.sqlite3"


@contextmanager
def _connect(export_dir):
    connection = sqlite3.connect(_database(export_dir), timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def ensure_jobs(export_dir):
    with _DB_LOCK, _connect(export_dir) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS export_jobs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                filename TEXT NOT NULL,
                source_path TEXT NOT NULL,
                output_path TEXT,
                options_json TEXT NOT NULL,
                error TEXT
            )
            """
        )
        columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(export_jobs)")
        }
        if "user_id" not in columns:
            connection.execute("ALTER TABLE export_jobs ADD COLUMN user_id TEXT")


def initialise_jobs(export_dir):
    ensure_jobs(export_dir)
    with _DB_LOCK, _connect(export_dir) as connection:
        connection.execute(
            """
            UPDATE export_jobs
            SET status = 'failed', error = 'Render interrupted when the backend stopped.',
                updated_at = ?
            WHERE status IN ('queued', 'running')
            """,
            (_now(),),
        )


def _update(export_dir, job_id, **values):
    if not values:
        return
    columns = ", ".join(f"{key} = ?" for key in values)
    args = list(values.values()) + [_now(), job_id]
    with _DB_LOCK, _connect(export_dir) as connection:
        connection.execute(
            f"UPDATE export_jobs SET {columns}, updated_at = ? WHERE id = ?",
            args,
        )


def _serialise(row):
    if not row:
        return None
    return {
        "id": row["id"],
        "status": row["status"],
        "progress": row["progress"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "filename": row["filename"],
        "output_ready": bool(row["output_path"] and Path(row["output_path"]).is_file()),
        "options": json.loads(row["options_json"]),
        "error": row["error"],
    }


def get_export_job(export_dir, job_id, user_id=None):
    with _DB_LOCK, _connect(export_dir) as connection:
        if user_id:
            row = connection.execute(
                "SELECT * FROM export_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT * FROM export_jobs WHERE id = ?", (job_id,)
            ).fetchone()
    return _serialise(row)


def list_export_jobs(export_dir, limit=50, user_id=None):
    with _DB_LOCK, _connect(export_dir) as connection:
        if user_id:
            rows = connection.execute(
                "SELECT * FROM export_jobs WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, max(1, min(100, limit))),
            ).fetchall()
        else:
            rows = connection.execute(
                "SELECT * FROM export_jobs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(100, limit)),),
            ).fetchall()
    return [_serialise(row) for row in rows]


def get_output_path(export_dir, job_id, user_id=None):
    root = Path(export_dir).resolve()
    with _DB_LOCK, _connect(export_dir) as connection:
        if user_id:
            row = connection.execute(
                "SELECT output_path, status FROM export_jobs WHERE id = ? AND user_id = ?",
                (job_id, user_id),
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT output_path, status FROM export_jobs WHERE id = ?", (job_id,)
            ).fetchone()
    if not row or row["status"] != "completed" or not row["output_path"]:
        return None
    output = Path(row["output_path"]).resolve()
    if output.parent != root or not output.is_file():
        return None
    return output


def _run_job(job_id, source_path, payload, export_dir):
    _update(export_dir, job_id, status="running", progress=0)
    try:
        output = render(
            source_path,
            payload["segments"],
            export_dir,
            template=payload["template"],
            mode=payload["mode"],
            words_per_line=payload["words_per_line"],
            position=payload["position"],
            words=payload["words"],
            style=payload["style"],
            options=payload["options"],
            progress_callback=lambda progress: _update(
                export_dir, job_id, progress=progress
            ),
        )
        _update(
            export_dir,
            job_id,
            status="completed",
            progress=100,
            output_path=output,
            error=None,
        )
    except Exception as error:
        _update(
            export_dir,
            job_id,
            status="failed",
            error=str(error)[:2000],
        )
    finally:
        Path(source_path).unlink(missing_ok=True)


def submit_export_job(source_path, payload, export_dir, filename, user_id=None):
    ensure_jobs(export_dir)
    job_id = uuid.uuid4().hex
    root = Path(export_dir).resolve()
    safe_name = str(filename or "dreamer-ai").replace("\\", "/").rsplit("/", 1)[-1]
    output_name = f"{Path(safe_name).stem[:220]}-captioned.mp4"
    row = {
        "id": job_id,
        "user_id": user_id,
        "status": "queued",
        "progress": 0,
        "created_at": _now(),
        "updated_at": _now(),
        "filename": output_name,
        "source_path": str(Path(source_path).resolve()),
        "output_path": None,
        "options_json": json.dumps(payload["options"], ensure_ascii=False),
        "error": None,
    }
    with _DB_LOCK, _connect(export_dir) as connection:
        connection.execute(
            """
            INSERT INTO export_jobs
            (id, user_id, status, progress, created_at, updated_at, filename, source_path,
             output_path, options_json, error)
            VALUES (:id, :user_id, :status, :progress, :created_at, :updated_at, :filename,
                    :source_path, :output_path, :options_json, :error)
            """,
            row,
        )
    _RENDER_POOL.submit(_run_job, job_id, row["source_path"], payload, str(root))
    return _serialise(row)
