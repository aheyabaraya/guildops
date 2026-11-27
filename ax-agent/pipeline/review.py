"""Agent review at the single stop point (D82).

Order: a stored review for this exact packet hash (fixed output, reused) -> the review model
(api/local) -> nothing. The result is always an apply-review file
`{packet_hash, reviewer, changes[]}`; the server validation in product.service.packet decides.
"""

from __future__ import annotations

import json
from pathlib import Path

REVIEWER = "agent-review"


def review_store(state) -> Path:
    return Path(state["review_store"])


def stored_review(state, digest: str) -> dict | None:
    path = review_store(state) / f"{digest}.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("packet_hash") != digest:
        return None
    return data


def store_review(store: Path, review: dict) -> Path:
    digest = str(review.get("packet_hash") or "")
    if len(digest) != 64 or not all(ch in "0123456789abcdef" for ch in digest):
        raise ValueError("bad_packet_hash")
    if not isinstance(review.get("changes"), list):
        raise ValueError("bad_review")
    store.mkdir(parents=True, exist_ok=True)
    path = store / f"{digest}.json"
    path.write_text(json.dumps(review, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def empty_review(digest: str) -> dict:
    return {"changes": [], "packet_hash": digest, "reviewer": REVIEWER}


def agent_review(state, packet: dict, definition: dict) -> tuple[dict, str, dict, list]:
    """Returns (review, source, cost, issue_codes). source: stored | model | empty | missing."""
    from product.service.packet import packet_hash

    digest = packet_hash(packet)
    cost = dict(state.get("cost") or {})
    found = stored_review(state, digest)
    if found is not None:
        return found, "stored", cost, []
    codes: list = []
    mode = state.get("model") or "none"
    if mode in {"api", "local"}:
        from pipeline.review_model import model_review

        review, cost, codes, attempts = model_review(state, packet, definition, digest, cost)
        if attempts > 1:
            retries = dict(state.get("retries") or {})
            retries["human_packet"] = retries.get("human_packet", 0) + attempts - 1
            state["retries"] = retries  # read back by the node, kept in the returned update
        if review is not None:
            store_review(review_store(state), review)
            return review, "model", cost, codes
    if not packet.get("unresolved"):
        return empty_review(digest), "empty", cost, codes
    return empty_review(digest), "missing", cost, codes
