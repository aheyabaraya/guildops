"""Structured job log: one JSON line per event on stderr (`var/remote-run/job.log` locally, the Modal log when hosted).

Events: `server_start` (model, store kind, runner, `jobs`: thread when this server runs jobs itself, spawn when the Modal
job function does), `wake` (requeued, expired, or `draining` when another wake already runs the queue, or `dispatched`
when it handed the queue to the job function), `wake_done` (how many jobs this wake ran), `job_claimed`, `node_start`, `node_end` (seconds = wall time of the
node from its start line, store_seconds = the step write after it, skipped, model_calls),
`job_finished` (status, fail_code, model calls, issue count), `binding_stored` (048: items, unplaced, candidates; `retry`
when an unchanged re-upload stored the binding an earlier store left out, 064), `write_refused` (064: a guild record
write refused with 409, `reason` job_running | job_started), `sheet_link` (068: a Google Sheets link fetch, `status`
queued | unchanged | refused, `code`, `sheet` = 12 hex of the id's sha256, `bytes`),
`worker_error` (where: poll | wake | power | binding | step | read | job | dispatch | reload | commit | write_guard, the exception class or refusal code, and for a
database error `cause`: its first line with no DSN, host, user or values, pgstore.clean_line).
Every job a server runs, from a wake or from the polling worker, writes claimed -> node lines -> finished, tagged with the
server's `runner` (local | modal), so a job that left no lines here ran on another server sharing the queue.
Allowlisted keys only, and every string value must be a short code (letters, digits, `_ . : -`). A value that is not a code, or that looks like a connection string, a secret or a path, is dropped and the line says
`"dropped": [key]`. So no DSN, token, workbook text, tab or member name, or amount ever reaches the log.
"""

from __future__ import annotations

import json
import re
import sys
import threading
from datetime import datetime, timezone

EVENTS = frozenset({"job_claimed", "node_start", "node_end", "job_finished", "wake", "wake_done", "server_start", "worker_error", "binding_stored",
                    "model_calls_logged", "write_refused", "sheet_link"})
# key -> kind: "code" (short identifier), "text" (a sanitized error line), "int", "num" (seconds), "bool"
FIELDS = {
    "job": "code",
    "game": "code",
    "node": "code",
    "status": "code",
    "fail_code": "code",
    "failed_node": "code",
    "model": "code",
    "store": "code",
    "rerun_of": "code",
    "runner": "code",
    "where": "code",
    "code": "code",
    "constraint": "code",  # 060: the broken constraint's name (a schema identifier, never a value)
    "cause": "text",
    "draining": "bool",
    "dispatched": "bool",  # 2026-12-02: the wake handed the queue to the Modal job function
    "jobs": "code",  # server_start: thread | spawn
    "fresh": "bool",
    "ok": "bool",
    "seconds": "num",
    "store_seconds": "num",
    "skipped": "bool",
    "model_calls": "int",
    "issues": "int",
    "block": "int",
    "requeued": "int",
    "expired": "int",
    "ran": "int",
    "items": "int",
    "unplaced": "int",
    "candidates": "int",
    "labels": "int",
    "logged": "int",
    "refused": "int",
    "reason": "code",  # write_refused (064): job_running | job_started
    "retry": "bool",  # binding_stored (064): an unchanged re-upload stored the binding its earlier store left out
    "sheet": "code",  # sheet_link (068): 12 hex characters of the sheet id's sha256, never the id or the link
    "bytes": "int",  # sheet_link: the fetched export's size
}
CODE_RE = re.compile(r"^[A-Za-z0-9_.:-]{0,80}$")
TEXT_RE = re.compile(r"^[A-Za-z0-9_ .:'|-]{0,160}$")  # a sanitized error line: words, no quotes, slashes or @
# Codes that still look like a secret or an address are dropped too (a DSN has "://" which the pattern already refuses;
# these catch `key=...`-free shapes such as a bare token or `user:password@host`).
SUSPECT_RE = re.compile(r"(@|password|passwd|secret|token|bearer|sk-ant|postgres|apikey|api_key)", re.IGNORECASE)
_lock = threading.Lock()
_stream = None  # tests swap the stream


def set_stream(stream) -> None:
    global _stream
    _stream = stream


def _clean(kind: str, value):
    if value is None:
        return None, True
    if kind == "bool":
        return (bool(value), True) if isinstance(value, bool) else (None, False)
    if kind == "int":
        return (int(value), True) if isinstance(value, int) and not isinstance(value, bool) else (None, False)
    if kind == "num":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return round(float(value), 3), True
        return None, False
    text = str(value) if isinstance(value, str) else None
    pattern = TEXT_RE if kind == "text" else CODE_RE
    if text is None or not pattern.match(text) or SUSPECT_RE.search(text):
        return None, False
    return text, True


def line(event: str, **fields) -> str | None:
    """The JSON text of one log line (no newline), or None for an unknown event."""
    if event not in EVENTS:
        return None
    out: dict = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z", "event": event}
    dropped = []
    for key, value in fields.items():
        kind = FIELDS.get(key)
        if kind is None:
            dropped.append(key if CODE_RE.match(key) else "?")
            continue
        clean, ok = _clean(kind, value)
        if not ok:
            dropped.append(key)
        elif clean is not None:
            out[key] = clean
    if dropped:
        out["dropped"] = sorted(set(dropped))
    return json.dumps(out, ensure_ascii=True, sort_keys=False)


def log(event: str, **fields) -> None:
    """Write one line. Logging never raises into the job."""
    try:
        text = line(event, **fields)
        if text is None:
            return
        stream = _stream or sys.stderr
        with _lock:
            stream.write(text + "\n")
            stream.flush()
    except Exception:
        pass
