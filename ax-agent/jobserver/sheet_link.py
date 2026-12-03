"""POST /intake/sheet-link: 시트 넣기 by Google Sheets link (D108, min 2026-12-03; SQL 068).

The face (`product/face/app/g/[guild]/intake/sheet-link/route.js`) checks the session (the operator of the guild, D100),
the link's shape and the showcase caps (D107), then sends here, with the job token: the guild, the operator's user id,
and either the link or `refetch` (다시 가져오기: the guild's kept link). This router

1. reads the sheet id from the link before anything else: only `https://docs.google.com/spreadsheets/d/<id>/...`
   (`gid`, `usp`, any path after the id are ignored), id `[A-Za-z0-9_-]{20,128}`. Anything else is refused
   `not_sheet_link` with no fetch and no database call;
2. asks the database first (068 `ingest_sheet_link_prepare`): the operator of a guild that is not a demo, no job queued
   or running, fewer than five stored files, and for a re-fetch the kept sheet id. Refused before any fetch;
3. fetches `https://docs.google.com/spreadsheets/d/<id>/export?format=xlsx` itself: a fixed host, the id only from (1)
   or (2), redirects followed by hand (at most five) and only to https `docs.google.com` or `*.googleusercontent.com`.
   A redirect to the Google sign-in page, a 401/403 or an HTML page means the sheet is not shared for link viewers
   (`not_shared`); 404 is `sheet_not_found`; more than `max_bytes` (10 MiB, or the showcase's cap the face passes) is
   `file_too_large`; bytes that are not a zip are `not_xlsx`; the zip gets the face's queue limits (entries, sizes,
   ratio: `product/face/lib/intake/parse.js` QUEUE_ZIP_LIMITS);
4. normalizes the xlsx bytes (`xlsx_normalize.normalize_xlsx`) so a Google export of the same cells hashes the same
   (sharedStrings first-use order, zip timestamps fixed); unknown structure keeps the original bytes;
5. stores the bytes through the 052 chunked upload (068 begin / chunk / finish wrap 052 and 063), so they land where a
   chunked file upload lands: the same ingest_files row with its sha256, the same queued job for this server's runner.
   The same bytes as the guild's newest finished job answer `unchanged` instead (068 begin): no file, no job. File
   uploads skip this normalize.

The face then wakes the job server the way an upload does. Nothing here logs the link or the sheet id: the job log gets
a 12-character hash of the id, the outcome and the byte count.
"""

from __future__ import annotations

import base64
import hashlib
import io
import re
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from jobserver import joblog
from jobserver.xlsx_normalize import normalize_xlsx

SHEET_HOST = "docs.google.com"
SHEET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,128}$")
SHEET_PATH_RE = re.compile(r"^/spreadsheets/d/([A-Za-z0-9_-]{20,128})(?:/[^?#]*)?$")
GUILD_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
MAX_BYTES = 10 * 1024 * 1024  # 052/044: the same cap as a file upload
CHUNK_BYTES = 1024 * 1024  # 052 piece size
MAX_REDIRECTS = 5
FETCH_TIMEOUT_SECONDS = 20  # per hop; the face waits at most 55 s for the whole answer
# parse.js QUEUE_ZIP_LIMITS, the same numbers
ZIP_MAX_ENTRIES = 300
ZIP_MAX_ENTRY = 96 * 1024 * 1024
ZIP_MAX_TOTAL = 192 * 1024 * 1024
ZIP_MAX_RATIO = 100
SIGN_IN_HOSTS = frozenset({"accounts.google.com"})

# refusal code -> HTTP status of this router's answer (the face maps the code to its own words)
STATUS = {
    "not_sheet_link": 400,
    "bad_sheet_link": 400,
    "not_shared": 403,
    "sheet_not_found": 404,
    "no_sheet_link": 404,
    "file_too_large": 413,
    "file_empty": 400,
    "not_xlsx": 415,
    "fetch_failed": 502,
    "not_staff": 403,
    "actor_mismatch": 403,
    "demo_guild": 403,
    "unknown_guild": 404,
    "job_active": 409,
    "too_many_files": 409,
    "too_many_uploads": 409,
    "upload_hash_mismatch": 409,
    "upload_incomplete": 409,
    "upload_unknown": 409,
    "bad_runner": 503,
    "store_unavailable": 503,
    "sheet_link_off": 501,
}
DB_CODES = ("not_staff", "actor_mismatch", "demo_guild", "unknown_guild", "job_active", "too_many_files",
            "too_many_uploads", "no_sheet_link", "bad_sheet_link", "file_too_large", "file_empty", "not_xlsx",
            "upload_hash_mismatch", "upload_incomplete", "upload_unknown", "bad_runner", "bad_sha256", "bad_chunk")


class SheetLinkError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def sheet_id_of(url: str) -> str:
    """The sheet id of a Google Sheets link, or SheetLinkError('not_sheet_link'). No network."""
    text = (url or "").strip()
    if not text or len(text) > 2048 or any(ch.isspace() for ch in text):
        raise SheetLinkError("not_sheet_link")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as exc:
        raise SheetLinkError("not_sheet_link") from exc
    if parts.scheme.lower() != "https" or (parts.hostname or "").lower() != SHEET_HOST:
        raise SheetLinkError("not_sheet_link")
    if parts.username or parts.password or port not in (None, 443) or "@" in parts.netloc:
        raise SheetLinkError("not_sheet_link")
    found = SHEET_PATH_RE.match(parts.path)
    if not found:
        raise SheetLinkError("not_sheet_link")
    return found.group(1)


def export_url(sheet_id: str) -> str:
    if not SHEET_ID_RE.match(sheet_id or ""):
        raise SheetLinkError("bad_sheet_link")
    return f"https://{SHEET_HOST}/spreadsheets/d/{sheet_id}/export?format=xlsx"


def sheet_tag(sheet_id: str) -> str:
    """What the log may say about a sheet: 12 hex characters of its id's sha256."""
    return hashlib.sha256((sheet_id or "").encode()).hexdigest()[:12]


def _allowed_hop(url: str) -> bool:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() != "https" or parts.username or parts.password or port not in (None, 443):
        return False
    return host == SHEET_HOST or host.endswith(".googleusercontent.com")


@dataclass
class Hop:
    """One HTTP answer, redirects not followed: status, headers (lower-case names), and a reader of the body."""
    status: int
    headers: dict
    read: callable  # read(n) -> bytes


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # every redirect comes back as an answer; fetch_export decides
        return None


def urllib_get(url: str, timeout: float = FETCH_TIMEOUT_SECONDS) -> Hop:
    """The real GET: no cookies, no redirects followed, no proxy from the environment."""
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, headers={"User-Agent": "guildops-sheet-link/1", "Accept": "*/*"})
    try:
        response = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as exc:  # 3xx (not followed), 4xx, 5xx
        return Hop(exc.code, {k.lower(): v for k, v in (exc.headers or {}).items()}, lambda n=-1: b"")
    return Hop(response.status, {k.lower(): v for k, v in response.headers.items()}, response.read)


def fetch_export(sheet_id: str, max_bytes: int = MAX_BYTES, get=urllib_get) -> bytes:
    """The sheet's xlsx export bytes, or SheetLinkError(code). `get(url) -> Hop` is swapped in tests."""
    url = export_url(sheet_id)
    for _ in range(MAX_REDIRECTS + 1):
        try:
            hop = get(url)
        except SheetLinkError:
            raise
        except Exception as exc:
            raise SheetLinkError("fetch_failed") from exc
        if hop.status in (301, 302, 303, 307, 308):
            target = urljoin(url, hop.headers.get("location") or "")
            host = (urlsplit(target).hostname or "").lower()
            if host in SIGN_IN_HOSTS or "/ServiceLogin" in target:
                raise SheetLinkError("not_shared")
            if not _allowed_hop(target):
                raise SheetLinkError("fetch_failed")  # never another host
            url = target
            continue
        if hop.status in (401, 403):
            raise SheetLinkError("not_shared")
        if hop.status == 404:
            raise SheetLinkError("sheet_not_found")
        if hop.status != 200:
            raise SheetLinkError("fetch_failed")
        kind = (hop.headers.get("content-type") or "").lower()
        if kind.startswith("text/html"):
            raise SheetLinkError("not_shared")  # Google answers a sign-in page with 200 for a private sheet
        length = hop.headers.get("content-length")
        if length and length.isdigit() and int(length) > max_bytes:
            raise SheetLinkError("file_too_large")
        data = hop.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise SheetLinkError("file_too_large")
        if not data:
            raise SheetLinkError("file_empty")
        if data[:4] != b"PK\x03\x04":
            raise SheetLinkError("not_xlsx")
        return data
    raise SheetLinkError("fetch_failed")  # too many redirects


def inspect_zip(data: bytes) -> None:
    """The face's queue limits (parse.js QUEUE_ZIP_LIMITS): entries, entry and total sizes, compression ratio."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            infos = book.infolist()
    except (zipfile.BadZipFile, ValueError, OSError) as exc:
        raise SheetLinkError("not_xlsx") from exc
    if not infos or len(infos) > ZIP_MAX_ENTRIES:
        raise SheetLinkError("not_xlsx")
    total = 0
    for info in infos:
        if info.file_size > ZIP_MAX_ENTRY:
            raise SheetLinkError("not_xlsx")
        if info.compress_size and info.file_size / info.compress_size > ZIP_MAX_RATIO:
            raise SheetLinkError("not_xlsx")
        total += info.file_size
    if total > ZIP_MAX_TOTAL:
        raise SheetLinkError("not_xlsx")


def _db_code(exc: Exception) -> str:
    text = f"{getattr(exc, 'message', '')} {exc}"
    for code in DB_CODES:
        if code in text:
            return code
    return ""


def store_bytes(store, *, guild: str, actor: str, sheet_id: str, data: bytes, runner: str) -> dict:
    """068 begin / chunk / finish. Returns {unchanged, job_id, sha256}. Raises SheetLinkError(code) on a refusal."""
    digest = hashlib.sha256(data).hexdigest()
    began = store.sheet_link_begin(guild, actor, sheet_id, len(data), digest)
    if began.get("unchanged"):
        return {"unchanged": True, "job_id": str(began.get("job_id") or ""), "sha256": digest}
    upload = str(began["upload_id"])
    piece = int(began.get("chunk_bytes") or CHUNK_BYTES)
    for seq, start in enumerate(range(0, len(data), piece)):
        store.sheet_link_chunk(upload, actor, seq, base64.b64encode(data[start:start + piece]).decode("ascii"))
    done = store.sheet_link_finish(upload, actor, runner)
    return {"unchanged": False, "job_id": str(done.get("job_id") or ""), "sha256": str(done.get("sha256") or digest)}


class SheetLinkIn(BaseModel):
    guild: str = Field(min_length=1, max_length=80)
    actor: str = Field(min_length=36, max_length=36)
    url: str | None = Field(default=None, max_length=2048)
    refetch: bool = False
    max_bytes: int | None = Field(default=None, ge=1, le=MAX_BYTES)


def sheet_link_router(settings, store, require_token, *, get=None) -> APIRouter:
    """`get` (tests): the fetch, `get(url) -> Hop`. Never the real Google in tests."""
    router = APIRouter()
    fetch_get = get or urllib_get

    def refuse(code: str, sheet: str = "", started: float | None = None) -> HTTPException:
        joblog.log("sheet_link", runner=settings.runner, status="refused", code=code, sheet=sheet_tag(sheet) if sheet else None,
                   seconds=(time.monotonic() - started) if started else None)
        return HTTPException(status_code=STATUS.get(code, 400), detail=code)

    @router.post("/intake/sheet-link", dependencies=[Depends(require_token)])
    def sheet_link(body: SheetLinkIn) -> dict:
        started = time.monotonic()
        sheet = ""
        if not body.refetch:
            try:
                sheet = sheet_id_of(body.url or "")  # (1) before any database call or fetch
            except SheetLinkError as exc:
                raise refuse(exc.code, started=started) from exc
        if not GUILD_RE.match(body.guild) or not UUID_RE.match(body.actor):
            raise refuse("not_staff", sheet, started)
        if not all(hasattr(store, name) for name in ("sheet_link_prepare", "sheet_link_begin", "sheet_link_chunk", "sheet_link_finish")):
            raise refuse("sheet_link_off", sheet, started)  # the local SQLite store has no uploads table
        try:
            prepared = store.sheet_link_prepare(body.guild, body.actor, sheet or None)  # (2)
        except Exception as exc:
            code = _db_code(exc)
            raise refuse(code or "store_unavailable", sheet, started) from exc
        sheet = str(prepared.get("sheet_id") or sheet)
        if not SHEET_ID_RE.match(sheet):
            raise refuse("bad_sheet_link", "", started)
        try:
            data = fetch_export(sheet, body.max_bytes or MAX_BYTES, get=fetch_get)  # (3)
            inspect_zip(data)
            data = normalize_xlsx(data)  # (4) same cells → same bytes; unknown structure keeps the fetch
        except SheetLinkError as exc:
            raise refuse(exc.code, sheet, started) from exc
        try:
            out = store_bytes(store, guild=body.guild, actor=body.actor, sheet_id=sheet, data=data, runner=settings.runner)  # (5)
        except Exception as exc:
            code = _db_code(exc)
            if code in {"bad_sha256", "bad_chunk"}:
                code = "upload_incomplete"
            raise refuse(code or "store_unavailable", sheet, started) from exc
        joblog.log("sheet_link", runner=settings.runner, status="unchanged" if out["unchanged"] else "queued",
                   sheet=sheet_tag(sheet), job=out["job_id"] or None, bytes=len(data), seconds=time.monotonic() - started)
        return {"ok": True, "queued": not out["unchanged"], "unchanged": out["unchanged"], "job_id": out["job_id"],
                "sha256": out["sha256"], "size": len(data)}

    return router
