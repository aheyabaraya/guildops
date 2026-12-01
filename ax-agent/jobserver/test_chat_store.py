"""The operator chat's conversation store on the job server (D92; 2026-12-01 hosted chat). Synthetic documents only."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for extra in (str(HERE.parent), str(ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from fastapi.testclient import TestClient  # noqa: E402

from jobserver.app import create_app  # noqa: E402
from jobserver.store import SqliteJobStore  # noqa: E402
from jobserver.worker import Settings  # noqa: E402

TOKEN = "synthetic-test-token"
H = {"x-job-token": TOKEN}


def doc(guild="g-synth", owner="user-a", conv=None, **extra):
    base = {
        "id": conv or str(uuid.uuid4()), "guild": guild, "owner": owner, "kind": "sheet", "title": "[가림] 정산",
        "updated_at": "2026-12-01T00:00:00Z", "attachments": [{"name": "[가림].xlsx", "size": 10, "sha256": "a" * 64, "ref": None}],
        "structure": {"tabs": [{"id": "T01", "name": "보탐 [가림]", "label": "보탐 [가림]", "headers": ["보스"], "raw_headers": []}]},
        "items": [{"tab_id": "T01", "status": "unresolved"}], "messages": [{"role": "user", "text": "T01 [숫자]"}],
    }
    base.update(extra)
    return base


class ChatStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.chat_dir = base / "chat"
        settings = Settings(token=TOKEN, work_dir=base / "pipeline", upload_roots=[base / "up"], model="none")
        app = create_app(settings, store=SqliteJobStore(base / "jobs.sqlite"),
                         chat_options={"backend": None, "env": {"GUILDOPS_CHAT_STORE_DIR": str(self.chat_dir)}})
        self.client = TestClient(app)

    def tearDown(self):
        self.tmp.cleanup()

    def create(self, d):
        return self.client.post("/chat/conversations", json={"guild": d["guild"], "owner": d["owner"], "conversation": d}, headers=H)

    def read(self, conv, guild="g-synth", owner="user-a"):
        return self.client.get(f"/chat/conversations/{conv}", params={"guild": guild, "owner": owner}, headers=H)

    def test_every_route_needs_the_token(self):
        d = doc()
        conv = d["id"]
        q = {"guild": "g-synth", "owner": "user-a"}
        calls = [
            self.client.get("/chat/conversations", params=q),
            self.client.post("/chat/conversations", json={"guild": "g-synth", "owner": "user-a", "conversation": d}),
            self.client.get(f"/chat/conversations/{conv}", params=q),
            self.client.put(f"/chat/conversations/{conv}", json={"guild": "g-synth", "owner": "user-a", "conversation": d}),
            self.client.delete(f"/chat/conversations/{conv}", params=q),
            self.client.get(f"/chat/conversations/{conv}/words", params=q),
            self.client.put(f"/chat/conversations/{conv}/words", json={"guild": "g-synth", "owner": "user-a", "hashes": []}),
            self.client.get("/chat/conversations", params=q, headers={"x-job-token": "wrong"}),
        ]
        self.assertEqual([r.status_code for r in calls], [401] * len(calls))
        self.assertFalse((self.chat_dir / "store").exists())

    def test_create_append_list_read_delete(self):
        d = doc()
        self.assertEqual(self.create(d).status_code, 201)
        self.assertEqual(self.create(d).status_code, 409)
        d["messages"].append({"role": "assistant", "text": "T01은 보스 머리글이 있어요."})
        d["updated_at"] = "2026-12-01T00:01:00Z"
        res = self.client.put(f"/chat/conversations/{d['id']}", json={"guild": "g-synth", "owner": "user-a", "conversation": d}, headers=H)
        self.assertEqual(res.status_code, 200)
        got = self.read(d["id"]).json()["conversation"]
        self.assertEqual([m["text"] for m in got["messages"]], ["T01 [숫자]", "T01은 보스 머리글이 있어요."])
        listed = self.client.get("/chat/conversations", params={"guild": "g-synth", "owner": "user-a"}, headers=H).json()["conversations"]
        self.assertEqual([(c["id"], c["unresolved"], c["confirmed"]) for c in listed], [(d["id"], 1, False)])
        self.assertEqual(self.client.delete(f"/chat/conversations/{d['id']}", params={"guild": "g-synth", "owner": "user-a"}, headers=H).status_code, 200)
        self.assertEqual(self.read(d["id"]).status_code, 404)

    def test_saving_a_conversation_that_was_never_created_is_not_found(self):
        d = doc()
        res = self.client.put(f"/chat/conversations/{d['id']}", json={"guild": "g-synth", "owner": "user-a", "conversation": d}, headers=H)
        self.assertEqual(res.status_code, 404)

    def test_another_guild_or_user_never_reads_lists_writes_or_deletes_it(self):
        d = doc()
        self.create(d)
        conv = d["id"]
        for guild, owner in (("g-other", "user-a"), ("g-synth", "user-b")):
            self.assertEqual(self.read(conv, guild, owner).status_code, 404)
            listed = self.client.get("/chat/conversations", params={"guild": guild, "owner": owner}, headers=H).json()
            self.assertEqual(listed["conversations"], [])
            self.assertEqual(self.client.delete(f"/chat/conversations/{conv}", params={"guild": guild, "owner": owner}, headers=H).status_code, 404)
            self.assertEqual(self.client.get(f"/chat/conversations/{conv}/words", params={"guild": guild, "owner": owner}, headers=H).status_code, 404)
            moved = dict(d, guild=guild, owner=owner)
            put = self.client.put(f"/chat/conversations/{conv}", json={"guild": guild, "owner": owner, "conversation": moved}, headers=H)
            self.assertEqual(put.status_code, 404)
        # a document that names another guild or user than the request is refused
        stolen = dict(d, guild="g-other")
        res = self.client.put(f"/chat/conversations/{conv}", json={"guild": "g-synth", "owner": "user-a", "conversation": stolen}, headers=H)
        self.assertEqual((res.status_code, res.json()["detail"]), (422, "doc_mismatch"))
        self.assertEqual(self.read(conv).json()["conversation"]["guild"], "g-synth")

    def test_owner_is_not_a_path(self):
        owner_dir = hashlib.sha256(b"user-a").hexdigest()[:32]
        d = doc()
        self.create(d)
        self.assertTrue((self.chat_dir / "store" / "g-synth" / owner_dir / f"{d['id']}.json").is_file())
        res = self.client.get("/chat/conversations", params={"guild": "g-synth", "owner": "../x"}, headers=H)
        self.assertEqual(res.status_code, 400)
        res = self.client.get("/chat/conversations", params={"guild": "../g", "owner": "user-a"}, headers=H)
        self.assertEqual(res.status_code, 400)

    def test_an_unmasked_document_is_refused(self):
        raw_name = doc(structure={"tabs": [{"id": "T01", "name": "길드원 정산", "label": "[가림] 정산", "headers": [], "raw_headers": []}]})
        raw_headers = doc(structure={"tabs": [{"id": "T01", "name": "보탐", "label": "보탐", "headers": [], "raw_headers": ["캐릭터명"]}]})
        local_path = doc(attachments=[{"name": "[가림].xlsx", "size": 1, "sha256": "b" * 64, "ref": "/var/task/product/var/x.xlsx"}])
        for bad, reason in ((raw_name, "raw_tab_name"), (raw_headers, "raw_headers"), (local_path, "attachment_ref")):
            res = self.create(bad)
            self.assertEqual((res.status_code, res.json()["detail"]), (422, f"unmasked_doc:{reason}"))
        self.assertFalse(list((self.chat_dir / "store").rglob("*.json")) if (self.chat_dir / "store").exists() else [])

    def test_word_hashes_round_trip_and_only_hashes_are_taken(self):
        d = doc()
        self.create(d)
        url = f"/chat/conversations/{d['id']}/words"
        hashes = [hashlib.sha256(w.encode()).hexdigest() for w in ("합성이름", "합성아이템")]
        res = self.client.put(url, json={"guild": "g-synth", "owner": "user-a", "hashes": hashes, "lengths": [4, 5, 99]}, headers=H)
        self.assertEqual(res.json(), {"count": 2, "lengths": [5, 4]})
        got = self.client.get(url, params={"guild": "g-synth", "owner": "user-a"}, headers=H).json()
        self.assertEqual((sorted(got["hashes"]), got["lengths"]), (sorted(hashes), [5, 4]))
        res = self.client.put(url, json={"guild": "g-synth", "owner": "user-a", "hashes": ["합성이름"]}, headers=H)
        self.assertEqual((res.status_code, res.json()["detail"]), (422, "bad_hash"))

    def test_writes_persist_the_work_folder(self):
        """A hosted Volume is committed after PUT and DELETE too, not only POST."""
        commits = []
        base = Path(self.tmp.name)
        settings = Settings(token=TOKEN, work_dir=base / "pipeline2", upload_roots=[base / "up"], model="none")
        app = create_app(settings, store=SqliteJobStore(base / "jobs2.sqlite"), on_change=lambda: commits.append(1),
                         chat_options={"backend": None, "env": {"GUILDOPS_CHAT_STORE_DIR": str(base / "chat2")}})
        client = TestClient(app)
        d = doc()
        client.post("/chat/conversations", json={"guild": "g-synth", "owner": "user-a", "conversation": d}, headers=H)
        client.put(f"/chat/conversations/{d['id']}", json={"guild": "g-synth", "owner": "user-a", "conversation": d}, headers=H)
        client.delete(f"/chat/conversations/{d['id']}", params={"guild": "g-synth", "owner": "user-a"}, headers=H)
        self.assertEqual(len(commits), 3)


if __name__ == "__main__":
    unittest.main()
