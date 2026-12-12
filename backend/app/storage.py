"""Local project library: SQLite index + one folder per project on disk."""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
import uuid
from pathlib import Path

from .config import DB_PATH, PROJECTS_DIR

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created REAL NOT NULL,
    updated REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    category TEXT,
    data TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS images (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    ext TEXT NOT NULL,
    created REAL NOT NULL,
    view TEXT,
    view_source TEXT,
    excluded INTEGER NOT NULL DEFAULT 0,
    analysis TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0,
    stage TEXT,
    message TEXT,
    error TEXT,
    params TEXT NOT NULL DEFAULT '{}',
    created REAL NOT NULL,
    started REAL,
    finished REAL,
    log TEXT NOT NULL DEFAULT '[]'
);
"""


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA journal_mode=WAL")
    return c


_db = _conn()
with _lock:
    _db.executescript(SCHEMA)
    _db.commit()


def _q(sql, args=(), one=False, commit=False):
    with _lock:
        cur = _db.execute(sql, args)
        if commit:
            _db.commit()
        rows = cur.fetchall()
    rows = [dict(r) for r in rows]
    return (rows[0] if rows else None) if one else rows


def new_id() -> str:
    return uuid.uuid4().hex[:12]


# ---------------------------------------------------------------- projects
def project_dir(pid: str) -> Path:
    return PROJECTS_DIR / pid


def _decode_project(row: dict | None) -> dict | None:
    if row is None:
        return None
    row["data"] = json.loads(row["data"] or "{}")
    d = project_dir(row["id"])
    row["has_thumbnail"] = (d / "thumbnail.png").exists()
    row["image_count"] = _q("SELECT COUNT(*) n FROM images WHERE project_id=? AND excluded=0", (row["id"],), one=True)["n"]
    return row


def create_project(name: str) -> dict:
    pid = new_id()
    now = time.time()
    for sub in ("images/original", "images/processed", "geometry", "texture", "export"):
        (project_dir(pid) / sub).mkdir(parents=True, exist_ok=True)
    _q("INSERT INTO projects(id,name,created,updated,status,data) VALUES(?,?,?,?,?,?)",
       (pid, name, now, now, "new", "{}"), commit=True)
    return get_project(pid)


def get_project(pid: str) -> dict | None:
    return _decode_project(_q("SELECT * FROM projects WHERE id=?", (pid,), one=True))


def list_projects() -> list[dict]:
    return [_decode_project(r) for r in _q("SELECT * FROM projects ORDER BY updated DESC")]


def update_project(pid: str, *, name=None, status=None, category=None, data: dict | None = None,
                   merge: bool = True) -> dict:
    with _lock:
        p = get_project(pid)
        if p is None:
            raise KeyError(pid)
        newdata = p["data"]
        if data is not None:
            if merge:
                _deep_merge(newdata, data)
            else:
                newdata = data
        _q("UPDATE projects SET name=?, status=?, category=?, data=?, updated=? WHERE id=?",
           (name if name is not None else p["name"],
            status if status is not None else p["status"],
            category if category is not None else p["category"],
            json.dumps(newdata), time.time(), pid), commit=True)
    return get_project(pid)


def _deep_merge(dst: dict, src: dict):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict):
            _deep_merge(dst[k], v)
        else:
            dst[k] = v


def delete_project(pid: str):
    _q("DELETE FROM images WHERE project_id=?", (pid,), commit=True)
    _q("DELETE FROM jobs WHERE project_id=?", (pid,), commit=True)
    _q("DELETE FROM projects WHERE id=?", (pid,), commit=True)
    shutil.rmtree(project_dir(pid), ignore_errors=True)


# ---------------------------------------------------------------- images
def _decode_image(r):
    if r is None:
        return None
    r["analysis"] = json.loads(r["analysis"] or "{}")
    r["excluded"] = bool(r["excluded"])
    return r


def add_image(pid: str, filename: str, ext: str) -> dict:
    iid = new_id()
    _q("INSERT INTO images(id,project_id,filename,ext,created) VALUES(?,?,?,?,?)",
       (iid, pid, filename, ext, time.time()), commit=True)
    return get_image(iid)


def get_image(iid: str) -> dict | None:
    return _decode_image(_q("SELECT * FROM images WHERE id=?", (iid,), one=True))


def list_images(pid: str, include_excluded=True) -> list[dict]:
    sql = "SELECT * FROM images WHERE project_id=?" + ("" if include_excluded else " AND excluded=0")
    return [_decode_image(r) for r in _q(sql + " ORDER BY created", (pid,))]


def update_image(iid: str, **fields) -> dict:
    sets, args = [], []
    for k, v in fields.items():
        if k == "analysis":
            v = json.dumps(v)
        if k == "excluded":
            v = int(bool(v))
        sets.append(f"{k}=?")
        args.append(v)
    _q(f"UPDATE images SET {', '.join(sets)} WHERE id=?", (*args, iid), commit=True)
    return get_image(iid)


def delete_image(iid: str):
    img = get_image(iid)
    if not img:
        return
    d = project_dir(img["project_id"]) / "images"
    for p in (d / "original" / f"{iid}{img['ext']}", d / "processed" / f"{iid}.png", d / "processed" / f"{iid}_thumb.jpg"):
        p.unlink(missing_ok=True)
    _q("DELETE FROM images WHERE id=?", (iid,), commit=True)


def original_path(img: dict) -> Path:
    return project_dir(img["project_id"]) / "images" / "original" / f"{img['id']}{img['ext']}"


def processed_path(img: dict) -> Path:
    return project_dir(img["project_id"]) / "images" / "processed" / f"{img['id']}.png"


def thumb_path(img: dict) -> Path:
    return project_dir(img["project_id"]) / "images" / "processed" / f"{img['id']}_thumb.jpg"


# ---------------------------------------------------------------- jobs
def _decode_job(r):
    if r is None:
        return None
    r["params"] = json.loads(r["params"] or "{}")
    r["log"] = json.loads(r["log"] or "[]")
    return r


def create_job(pid: str, kind: str, params: dict) -> dict:
    jid = new_id()
    _q("INSERT INTO jobs(id,project_id,kind,status,params,created) VALUES(?,?,?,?,?,?)",
       (jid, pid, kind, "queued", json.dumps(params), time.time()), commit=True)
    return get_job(jid)


def get_job(jid: str) -> dict | None:
    return _decode_job(_q("SELECT * FROM jobs WHERE id=?", (jid,), one=True))


def list_jobs(pid: str | None = None, limit=50) -> list[dict]:
    if pid:
        rows = _q("SELECT * FROM jobs WHERE project_id=? ORDER BY created DESC LIMIT ?", (pid, limit))
    else:
        rows = _q("SELECT * FROM jobs ORDER BY created DESC LIMIT ?", (limit,))
    return [_decode_job(r) for r in rows]


def update_job(jid: str, **fields) -> dict:
    sets, args = [], []
    for k, v in fields.items():
        if k in ("params", "log"):
            v = json.dumps(v)
        sets.append(f"{k}=?")
        args.append(v)
    _q(f"UPDATE jobs SET {', '.join(sets)} WHERE id=?", (*args, jid), commit=True)
    return get_job(jid)


def mark_interrupted_jobs():
    """Jobs left 'running' by a crash/restart are marked so the user can retry them."""
    _q("UPDATE jobs SET status='failed', error='Interrupted (application restarted). Use Retry to resume.' "
       "WHERE status IN ('running','queued')", commit=True)
