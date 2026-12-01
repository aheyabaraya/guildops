"""The operator chat's conversation store, inside the job server (D92, plan 22 "not done here", 2026-12-01).

The face on Vercel cannot write a disk, so when a job server is configured the face keeps its conversations here, behind
the job token. One conversation is one JSON document the face already masked (`maskedForStore` in the face): tab names
are the masked labels, the operator's own header text is gone, file names are masked, no local file path. Workbook words
never come here; the face stores only their sha256 hashes (and the lengths it scans for) so it can mask later turns.

Layout under the chat folder (local `var/operator-chat/server`, Modal Volume `/data/operator-chat/server`):

    store/<guild>/<sha256(owner)[:32]>/<conversation id>.json        the document
    store/<guild>/<sha256(owner)[:32]>/<conversation id>.words.json  {"hashes": [...], "lengths": [...]}

Every request names the guild and the owner (the face's session user). The path is built from both, so another guild's or
another user's conversation reads as not found; a document whose `guild`/`owner`/`id` does not match its path is refused.
Not in the database and not on Vercel (D92).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

GUILD_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CONV_RE = re.compile(r"^[a-f0-9-]{36}$")
OWNER_RE = re.compile(r"^[A-Za-z0-9:@._-]{1,128}$")
HASH_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_DOC_BYTES = 4 * 1024 * 1024
MAX_HASHES = 60_000
MAX_LENGTH = 64


class DocIn(BaseModel):
    guild: str = Field(min_length=1, max_length=64)
    owner: str = Field(min_length=1, max_length=128)
    conversation: dict


class WordsIn(BaseModel):
    guild: str = Field(min_length=1, max_length=64)
    owner: str = Field(min_length=1, max_length=128)
    hashes: list[str] = Field(default_factory=list, max_length=MAX_HASHES)
    lengths: list[int] = Field(default_factory=list, max_length=MAX_LENGTH)


def owner_key(owner: str) -> str:
    return hashlib.sha256(owner.encode("utf-8")).hexdigest()[:32]


def unmasked_reason(doc: dict) -> str | None:
    """What a face-masked document never holds. A document that has it is refused (defence in depth, D92)."""
    structure = doc.get("structure") or {}
    for tab in (structure.get("tabs") or []) if isinstance(structure, dict) else []:
        if not isinstance(tab, dict):
            return "bad_tab"
        if tab.get("raw_headers"):
            return "raw_headers"
        if tab.get("name") != tab.get("label"):
            return "raw_tab_name"
    for att in doc.get("attachments") or []:
        if not isinstance(att, dict) or att.get("ref"):
            return "attachment_ref"
    return None


class ChatStore:
    """Files under `folder/store`. One lock: the server runs in one container (`max_containers` 1)."""

    def __init__(self, folder: Path):
        self.root = Path(folder) / "store"
        self.lock = threading.Lock()

    def _dir(self, guild: str, owner: str) -> Path:
        if not GUILD_RE.match(guild):
            raise HTTPException(status_code=400, detail="bad_guild")
        if not OWNER_RE.match(owner):
            raise HTTPException(status_code=400, detail="bad_owner")
        return self.root / guild / owner_key(owner)

    def _path(self, guild: str, owner: str, conv: str, suffix: str = ".json") -> Path:
        if not CONV_RE.match(conv):
            raise HTTPException(status_code=400, detail="bad_conversation")
        return self._dir(guild, owner) / f"{conv}{suffix}"

    @staticmethod
    def _write(path: Path, data: dict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        tmp.replace(path)

    @staticmethod
    def _read(path: Path) -> dict | None:
        try:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        except (OSError, json.JSONDecodeError):
            return None

    def _check(self, guild: str, owner: str, conv: str, doc: dict) -> None:
        if doc.get("id") != conv or doc.get("guild") != guild or doc.get("owner") != owner:
            raise HTTPException(status_code=422, detail="doc_mismatch")
        reason = unmasked_reason(doc)
        if reason:
            raise HTTPException(status_code=422, detail=f"unmasked_doc:{reason}")
        if len(json.dumps(doc, ensure_ascii=False).encode("utf-8")) > MAX_DOC_BYTES:
            raise HTTPException(status_code=413, detail="doc_too_large")

    def create(self, guild: str, owner: str, doc: dict) -> dict:
        conv = str(doc.get("id") or "")
        path = self._path(guild, owner, conv)
        self._check(guild, owner, conv, doc)
        with self.lock:
            if path.exists():
                raise HTTPException(status_code=409, detail="conversation_exists")
            self._write(path, doc)
        return doc

    def save(self, guild: str, owner: str, conv: str, doc: dict) -> dict:
        path = self._path(guild, owner, conv)
        self._check(guild, owner, conv, doc)
        with self.lock:
            if not path.is_file():
                raise HTTPException(status_code=404, detail="conversation_not_found")
            self._write(path, doc)
        return doc

    def get(self, guild: str, owner: str, conv: str) -> dict | None:
        doc = self._read(self._path(guild, owner, conv))
        if not doc or doc.get("guild") != guild or doc.get("owner") != owner:
            return None
        return doc

    def list(self, guild: str, owner: str) -> list[dict]:
        folder = self._dir(guild, owner)
        out = []
        if not folder.is_dir():
            return out
        for path in folder.glob("*.json"):
            if path.name.endswith(".words.json"):
                continue
            doc = self._read(path)
            if not doc or doc.get("guild") != guild or doc.get("owner") != owner:
                continue
            out.append({
                "id": doc.get("id"),
                "title": doc.get("title"),
                "kind": doc.get("kind"),
                "updated_at": doc.get("updated_at"),
                "confirmed": bool(doc.get("confirmed")),
                "unresolved": sum(1 for i in doc.get("items") or [] if isinstance(i, dict) and i.get("status") == "unresolved"),
            })
        return sorted(out, key=lambda row: str(row.get("updated_at") or ""), reverse=True)

    def remove(self, guild: str, owner: str, conv: str) -> bool:
        path = self._path(guild, owner, conv)
        with self.lock:
            if self.get(guild, owner, conv) is None:
                return False
            path.unlink(missing_ok=True)
            self._path(guild, owner, conv, ".words.json").unlink(missing_ok=True)
        return True

    def save_words(self, guild: str, owner: str, conv: str, hashes: list[str], lengths: list[int]) -> dict:
        if self.get(guild, owner, conv) is None:
            raise HTTPException(status_code=404, detail="conversation_not_found")
        if any(not HASH_RE.match(h) for h in hashes):
            raise HTTPException(status_code=422, detail="bad_hash")
        clean = sorted({int(n) for n in lengths if 1 <= int(n) <= MAX_LENGTH}, reverse=True)
        data = {"hashes": sorted(set(hashes)), "lengths": clean}
        with self.lock:
            self._write(self._path(guild, owner, conv, ".words.json"), data)
        return {"count": len(data["hashes"]), "lengths": clean}

    def words(self, guild: str, owner: str, conv: str) -> dict:
        if self.get(guild, owner, conv) is None:
            raise HTTPException(status_code=404, detail="conversation_not_found")
        data = self._read(self._path(guild, owner, conv, ".words.json")) or {}
        return {"hashes": list(data.get("hashes") or []), "lengths": list(data.get("lengths") or [])}


def chat_store_router(folder: Path, require_token) -> APIRouter:
    store = ChatStore(folder)
    router = APIRouter(dependencies=[Depends(require_token)])

    @router.get("/chat/conversations")
    def list_conversations(guild: str = Query(...), owner: str = Query(...)) -> dict:
        return {"conversations": store.list(guild, owner)}

    @router.post("/chat/conversations", status_code=201)
    def create_conversation(body: DocIn) -> dict:
        return {"conversation": store.create(body.guild, body.owner, body.conversation)}

    @router.get("/chat/conversations/{conv}")
    def read_conversation(conv: str, guild: str = Query(...), owner: str = Query(...)) -> dict:
        doc = store.get(guild, owner, conv)
        if doc is None:
            raise HTTPException(status_code=404, detail="conversation_not_found")
        return {"conversation": doc}

    @router.put("/chat/conversations/{conv}")
    def save_conversation(conv: str, body: DocIn) -> dict:
        return {"conversation": store.save(body.guild, body.owner, conv, body.conversation)}

    @router.delete("/chat/conversations/{conv}")
    def delete_conversation(conv: str, guild: str = Query(...), owner: str = Query(...)) -> dict:
        if not store.remove(guild, owner, conv):
            raise HTTPException(status_code=404, detail="conversation_not_found")
        return {"ok": True}

    @router.put("/chat/conversations/{conv}/words")
    def save_words(conv: str, body: WordsIn) -> dict:
        return store.save_words(body.guild, body.owner, conv, body.hashes, body.lengths)

    @router.get("/chat/conversations/{conv}/words")
    def read_words(conv: str, guild: str = Query(...), owner: str = Query(...)) -> dict:
        return store.words(guild, owner, conv)

    return router
