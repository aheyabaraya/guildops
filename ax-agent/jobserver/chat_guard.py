"""Operator chat boundaries (plan 22, D92): the norms pack, the input boundary and the output boundary.

Pure functions, no I/O except reading the pack. The router (`jobserver/chat.py`) calls them in this order:

1. `load_pack()` -> the system prompt text, the boundary lists, a version and a hash (D65 style).
2. `context_from_job()` / `context_from_face()` -> the read-only `<sheet_structure>` the server builds per stage. Sheet text
   reaches it only as opaque tab ids (`T01`), allowlist-masked labels (D81 vocabulary) and counts. A label that reads like
   an instruction is replaced by `[가림]` as a whole and raised as issue `suspicious_label`.
3. `mask_text()` on every operator message (workbook words -> `[가림]`, long numbers -> `[숫자]`), then `leaks()` over the
   final prompt: a workbook word left anywhere refuses the call (`prompt_leak_refused`).
4. `check_reply()` on the whole model reply before any of it reaches the face: stray long numbers, false 확정/승인/반영
   claims, unknown tab ids, workbook words (`reply_leaks`: by word token, so a short tab word inside a screen name is not
   a leak), an echo of the norms, an over-long reply. A failure becomes the fixed safe sentence (which still names the
   screens to look at) and a check code. `suggestions()` keeps only ids from the fixed action list that the state allows.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from product.service.triage_headers import REDACT, NUMBER_MARK, redact_label, split_label
from product.service.triage_vocab import VOCAB, normalize_vocab_token

PACK_DIR = Path(__file__).resolve().parents[1] / "feature-context" / "features" / "operator-chat"
TAB_ID_RE = re.compile(r"^T\d{2,3}$")
TAB_REF_RE = re.compile(r"(?<![A-Za-z0-9])T\d{2,3}(?![0-9])")
LONG_NUMBER_RE = re.compile(r"\d[\d,._]{2,}\d|\d{3,}")
KIND_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")
SUGGEST_RE = re.compile(r"\n?\s*\[\[\s*제안\s*:\s*([^\]\n]{0,200})\]\]\s*$")
MARK_WORDS = frozenset({"가림", "숫자", "날짜"})
BUNDLES = ("joint_content", "participation", "bank", "other")
STAGE_IDS = ("inventory", "fidelity", "calc_definition", "triage", "review")
STAGE_STATUSES = ("waiting", "running", "done", "failed", "stopped")
ITEM_STATUSES = ("proposed", "unresolved", "answered", "discarded")
ECHO_WINDOW = 40
PUBLIC_NORM_LINES = ("공통 기준은", "누가 하는지:", "화면 지도:")


class ChatRefused(Exception):
    """The turn was refused before any model call; `code` says why (no content)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Pack:
    version: str
    sha256: str
    norms: str
    boundary: dict

    @property
    def own_words(self) -> frozenset:
        """Words the norms, the fixed sentences and the screen map (`GUILD_SHEET_SCREENS`, given to the model as product
        vocabulary) use themselves: a reply that repeats one is not leaking the sheet."""
        screens = " ".join(f"{name} {holds}" for name, holds in GUILD_SHEET_SCREENS.items())
        text = " ".join([self.norms, self.boundary.get("safe_sentence", ""), self.boundary.get("model_off_sentence", ""), screens])
        return frozenset(word_tokens(text))

    @property
    def suspicious(self) -> list[re.Pattern]:
        return [re.compile(p, re.IGNORECASE) for p in self.boundary["suspicious_patterns"]]


def load_pack(pack_dir: Path = PACK_DIR) -> Pack:
    norms = (pack_dir / "norms.md").read_bytes()
    boundary_raw = (pack_dir / "boundary.json").read_bytes()
    boundary = json.loads(boundary_raw)
    digest = hashlib.sha256(b"norms.md\0" + norms + b"\0boundary.json\0" + boundary_raw).hexdigest()
    return Pack(version=str(boundary["version"]), sha256=digest, norms=norms.decode("utf-8").strip(), boundary=boundary)


# ---- input boundary ---------------------------------------------------------------------------------------------


def is_suspicious(text: str, pack: Pack) -> bool:
    raw = str(text or "")
    return any(p.search(raw) for p in pack.suspicious)


def is_vocab(word: str) -> bool:
    return normalize_vocab_token(word) in VOCAB


def label_allowlisted(label: str) -> bool:
    for kind, raw in split_label(str(label or "")):
        if kind == "word" and not is_vocab(raw) and raw not in MARK_WORDS:
            return False
        if kind in {"number", "date"}:
            return False
    return True


def word_tokens(text: str) -> list[str]:
    return [raw for kind, raw in split_label(str(text or "")) if kind == "word"]


def secret_words(raw_labels) -> list[str]:
    """Every non-vocabulary word in raw sheet labels: masked in operator text, scanned for in prompts and replies."""
    found = set()
    for label in raw_labels:
        for word in word_tokens(label):
            if len(word) >= 2 and not is_vocab(word) and word not in MARK_WORDS:
                found.add(word)
    return sorted(found, key=lambda w: (-len(w), w))


def model_label(raw: str, pack: Pack) -> tuple[str, bool]:
    """(label for the model, suspicious?). A suspicious label is masked as a whole; any other is allowlist-masked."""
    if is_suspicious(raw, pack):
        return REDACT, True
    masked = redact_label(str(raw or ""))
    return (masked if label_allowlisted(masked) else REDACT), False


def mask_text(text: str, secrets) -> tuple[str, int]:
    sentinel = "\u0001"
    out = str(text or "").replace(sentinel, "")
    count = 0
    for secret in secrets:
        if not secret or len(secret) < 2 or secret not in out:
            continue
        count += out.count(secret)
        out = out.replace(secret, sentinel)

    def number(_match) -> str:
        nonlocal count
        count += 1
        return NUMBER_MARK

    out = LONG_NUMBER_RE.sub(number, out)
    return out.replace(sentinel, REDACT), count


def leaks(text: str, secrets) -> int:
    hay = str(text or "")
    return sum(1 for secret in secrets if secret and len(secret) >= 2 and secret in hay)


def word_hash(word: str) -> str:
    return hashlib.sha256(str(word).encode("utf-8")).hexdigest()


def hashed_leaks(text: str, hashes, own=frozenset()) -> int:
    """Workbook words the face knows, sent as sha256 only (the words never leave the face). A reply word token or any
    prefix of it (Korean particles follow the word) that hashes to one of them is a leak."""
    if not hashes:
        return 0
    found = 0
    for token in word_tokens(text):
        if any(token[:n] not in own and word_hash(token[:n]) in hashes for n in range(len(token), 1, -1)):
            found += 1
    return found


def reply_leaks(text: str, secrets=(), hashes=frozenset(), own=frozenset()) -> int:
    """Workbook words in a model reply, given as words (the job's own tab names) or as sha256 (what the face found).
    Real-sheet run 2026-12-02: a pure navigation answer was blocked because short tab words sat inside the screen names
    the norms tell the model to use (a tab word "관리" inside "은행관리", a nickname-like "성원" inside "구성원"). So, per
    reply word token:

    - a word the product itself uses (`own`: norms, fixed sentences, screen map) never counts;
    - a workbook word of three or more letters counts anywhere in the token ("보탐홍길동"), unless it lies inside a
      product or vocabulary word there;
    - a two-letter workbook word counts where a word starts: at the token start or right after a product or vocabulary
      word ("성원님", "성원이", "보탐성원"), and not when a longer product or vocabulary word starts at the same place
      ("구성원별" starts with "구성원", so "구성" is not a name there).
    """
    words = {w for w in secrets if w and len(w) >= 2 and w not in own}
    if not words and not hashes:
        return 0

    def secret(piece: str) -> bool:
        return piece not in own and (piece in words or bool(hashes) and word_hash(piece) in hashes)

    def known(piece: str) -> bool:
        return piece in own or is_vocab(piece)

    found = 0
    for token in word_tokens(text):
        if token in own:
            continue
        n = min(len(token), 200)
        # product/vocabulary words in the token: [start, end) spans, longest at each start
        spans = []
        for i in range(n):
            for j in range(n, i + 1, -1):
                if known(token[i:j]):
                    spans.append((i, j))
                    break
        longest_at = {i: j for i, j in spans}

        def inside_known(i: int, j: int) -> bool:
            return any(a <= i and j <= b for a, b in spans)

        hit = False
        for i in range(n):
            for j in range(min(n, i + 64), i + 2, -1):
                if not inside_known(i, j) and secret(token[i:j]):
                    hit = True
                    break
            if hit:
                break
        pos = 0
        while not hit and pos + 2 <= n:
            if secret(token[pos : pos + 2]) and longest_at.get(pos, 0) - pos <= 2:
                hit = True
            elif pos in longest_at:
                pos = longest_at[pos]
            else:
                break
        found += hit
    return found


def _int(value, cap: int = 10_000_000) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    return max(0, min(cap, n))


def _tab_id(index: int) -> str:
    return f"T{index + 1:02d}"


def stage_of(job: dict | None, ctx: dict) -> str:
    """upload -> analysis -> review -> confirm (plan 22, layer 4). `done` once confirmed."""
    if ctx.get("confirmed"):
        return "done"
    if job:
        status = job.get("status")
        if status in {"queued", "running"}:
            return "analysis"
        if status == "needs_review":
            return "review"
        if status in {"confirmed", "unchanged"}:
            return "confirm"
        if status == "failed":
            return "analysis"
    if not ctx.get("workbook"):
        return "upload"
    stages = {row["id"]: row["status"] for row in ctx.get("stages") or []}
    if any(stages.get(s) != "done" for s in STAGE_IDS):
        return "analysis"
    if any(item["status"] == "unresolved" for item in ctx.get("items") or []):
        return "review"
    return "confirm"


def context_from_face(face: dict | None, pack: Pack) -> tuple[dict, list[dict]]:
    """Re-validate the context the face sends (its fake or earlier graph, before a job exists). The face already masked
    the labels; anything that is not an allowlisted label, a known enum or a count is dropped or masked here."""
    face = face if isinstance(face, dict) else {}
    issues: list[dict] = []
    tabs = []
    for tab in (face.get("tabs") or [])[:100]:
        if not isinstance(tab, dict) or not TAB_ID_RE.match(str(tab.get("id") or "")):
            continue
        label, bad = model_label(str(tab.get("label") or ""), pack)
        if bad:
            issues.append({"kind": "suspicious_label", "tab_id": tab["id"]})
        headers = []
        for header in (tab.get("headers") or [])[:20]:
            masked, bad_h = model_label(str(header or ""), pack)
            if bad_h and not bad:
                issues.append({"kind": "suspicious_label", "tab_id": tab["id"]})
                bad = True
            headers.append(masked)
        tabs.append({
            "id": tab["id"], "label": label, "headers": headers, "rows": _int(tab.get("rows")),
            "formulas": _int(tab.get("formulas")), "money": bool(tab.get("money")),
        })
    ids = {tab["id"] for tab in tabs}
    items = []
    for item in (face.get("items") or [])[:100]:
        if not isinstance(item, dict) or item.get("tab_id") not in ids:
            continue
        bundle = item.get("bundle") if item.get("bundle") in BUNDLES else None
        status = item.get("status") if item.get("status") in ITEM_STATUSES else "unresolved"
        basis = [w for w in (item.get("basis") or [])[:12] if isinstance(w, str) and label_allowlisted(w) and not is_suspicious(w, pack)]
        items.append({"tab_id": item["tab_id"], "bundle": bundle, "status": status, "basis": basis})
    for issue in (face.get("issues") or [])[:200]:
        if isinstance(issue, dict) and KIND_RE.match(str(issue.get("kind") or "")) and (issue.get("tab_id") in ids or issue.get("tab_id") is None):
            issues.append({"kind": issue["kind"], "tab_id": issue.get("tab_id")})
    stages = []
    for row in face.get("stages") or []:
        if isinstance(row, dict) and row.get("id") in STAGE_IDS:
            stages.append({"id": row["id"], "status": row.get("status") if row.get("status") in STAGE_STATUSES else "waiting"})
    ctx = {
        "source": "face",
        "kind": "new_game" if face.get("kind") == "new_game" else "sheet",
        "workbook": {"tabs": tabs} if tabs else None,
        "stages": stages,
        "items": items,
        "issues": _dedupe(issues),
        "confirmed": bool(face.get("confirmed")),
    }
    return ctx, [i for i in issues if i["kind"] == "suspicious_label"]


def _dedupe(issues: list[dict]) -> list[dict]:
    seen = set()
    out = []
    for issue in issues:
        key = (issue["kind"], issue.get("tab_id"))
        if key not in seen:
            seen.add(key)
            out.append(issue)
    return out


def context_from_job(job: dict, run_dir: Path | None, pack: Pack, face_ctx: dict | None = None) -> tuple[dict, list[dict], list[str]]:
    """The context of a job of this server: its status and step, its issue rows (kinds and counts by tab), and, once the run
    folder exists, the tabs from `bundles.json` (raw names stay here: ids, masked labels and the final bundle go out).
    Returns (context, suspicious-label issues, workbook words for masking and leak scans)."""
    face_ctx = face_ctx or {}
    tabs: list[dict] = []
    raw_names: list[str] = []
    suspicious: list[dict] = []
    bundle_of: dict[str, str] = {}
    doc = None
    if run_dir is not None and (run_dir / "bundles.json").is_file():
        try:
            doc = json.loads((run_dir / "bundles.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            doc = None
    if isinstance(doc, dict):
        rows = sorted((r for r in doc.get("tabs") or [] if isinstance(r, dict)), key=lambda r: _int(r.get("tab_index")))
        for row in rows[:100]:
            tid = _tab_id(_int(row.get("tab_index")))
            raw = str(row.get("name") or "")
            raw_names.append(raw)
            label, bad = model_label(raw, pack)
            if bad:
                suspicious.append({"kind": "suspicious_label", "tab_id": tid})
            tabs.append({"id": tid, "label": label, "headers": [], "rows": 0, "formulas": 0, "money": False})
            final = str(row.get("final") or "")
            if final:
                bundle_of[tid] = final
    issue_rows = []
    for row in job.get("issues") or []:
        if not isinstance(row, dict) or not KIND_RE.match(str(row.get("kind") or "")):
            continue
        index = row.get("tab_index")
        issue_rows.append({
            "kind": row["kind"], "tab_id": _tab_id(_int(index)) if index is not None else None,
            "count": _int(row.get("count")), "guild_apply": str(row.get("guild_apply") or "")[:20],
        })
    status = str(job.get("status") or "")
    ctx = {
        "source": "job",
        "kind": "sheet",
        "job": {"status": status, "step": str(job.get("step") or "")[:40] or None},
        "workbook": {"tabs": tabs} if tabs else (face_ctx.get("workbook") if face_ctx else None),
        "stages": face_ctx.get("stages") or [],
        "items": [{"tab_id": tid, "bundle": b, "status": "proposed", "basis": []} for tid, b in bundle_of.items()]
        or face_ctx.get("items") or [],
        "issues": _dedupe(issue_rows + suspicious + [i for i in face_ctx.get("issues") or [] if i.get("kind") == "suspicious_label"]),
        # a job's own 'confirmed' status is the graph's agent review (D82); the operator's confirm in the chat is the face's
        "confirmed": bool(face_ctx.get("confirmed")),
    }
    return ctx, suspicious, secret_words(raw_names)


# Where a confirmed sheet shows up (fixed screen names, not sheet text) and what each screen holds: the model points the
# operator there. 2026-12-01 QA: the chat sent "구성원 몫" to 명단, which has names, power and participation but no amounts.
GUILD_SHEET_SCREENS = {
    "내 현황": "내 몫(받을 금액)과 내 기록",
    "은행관리 › 정산 내역": "구성원별 몫(분배 금액)과 근거",
    "은행관리 › 개인 은행": "구성원별 받을 금액·받은 금액",
    "길드관리 › 명단": "이름·전투력·참여 (몫 금액은 없음, 시트에서 읽은 이름 모두 추가)",
    "길드관리 › 분배 비율": "분배 방식과 비율 (총무 혼자 적용)",
    "길드관리 › 원본 보기": "시트 탭 원문",
    "시트 넣기 › 접수 작업 자세히 보기": "접수 단계와 처리할 것",
}
POWER_STATUSES = ("found", "empty", "none", "ambiguous")


def guild_sheet_context(ctx: dict, job: dict) -> dict:
    """A conversation with nothing attached, in a guild whose newest sheet is confirmed (2026-12-01 QA: the chat said
    "아직 시트가 업로드되지 않아" after a confirmed upload). The job context (masked tab ids, issue rows) plus the job
    summary's counts: whether the screens were filled, result items, unplaced items, roster candidates, whether a power
    column was found. No names, no cells, no amounts (D86/D92 unchanged)."""
    summary = job.get("summary") if isinstance(job.get("summary"), dict) else {}
    stored = summary.get("binding_store") if isinstance(summary.get("binding_store"), dict) else {}
    power = summary.get("power") if isinstance(summary.get("power"), dict) else {}
    store_status = stored.get("status") if stored.get("status") in {"stored", "failed"} else "unknown"
    out = dict(ctx)
    out["source"] = "guild_sheet"
    out["confirmed"] = True
    out["guild_sheet"] = {
        "status": "confirmed",
        "tabs": len((out.get("workbook") or {}).get("tabs") or []),
        "screens": {"stored": "filled", "failed": "not_filled"}.get(store_status, "unknown"),
        "result_items": _int(stored.get("items"), 1000),
        "unplaced_items": _int(stored.get("unplaced"), 1000),
        "roster_candidates": _int(stored.get("candidates"), 1000),
        "power_column": power.get("status") if power.get("status") in POWER_STATUSES else "unknown",
        "where_to_look": dict(GUILD_SHEET_SCREENS),
    }
    return out


def system_prompt(pack: Pack, ctx: dict) -> str:
    return f"{pack.norms}\n\n<sheet_structure>\n{json.dumps(ctx, ensure_ascii=False, sort_keys=True)}\n</sheet_structure>"


def model_messages(messages, secrets, pack: Pack) -> list[dict]:
    """Masked, role-alternating history ending with the operator's turn (last `max_history` turns)."""
    limit = int(pack.boundary.get("max_history", 20))
    cap = int(pack.boundary.get("max_user_chars", 4000))
    out: list[dict] = []
    for message in list(messages or [])[-limit:]:
        role = message.get("role") if isinstance(message, dict) else None
        if role not in {"user", "assistant"}:
            continue
        text, _ = mask_text(str(message.get("content") or "")[:cap], secrets)
        if not text.strip():
            continue
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + text
        else:
            out.append({"role": role, "content": text})
    while out and out[0]["role"] != "user":
        out.pop(0)
    if not out or out[-1]["role"] != "user":
        raise ChatRefused("prompt_needs_user_turn")
    return out


def assert_no_leak(system: str, messages: list[dict], secrets, ctx: dict, hashes=frozenset()) -> None:
    sheet_tokens = set()
    for tab in (ctx.get("workbook") or {}).get("tabs") or []:
        for label in [tab["label"], *tab.get("headers", [])]:
            sheet_tokens.update(word_tokens(label))
    secret_set = set(secrets)
    joined = "\n".join(m["content"] for m in messages)
    labels = " ".join(sheet_tokens)
    if sheet_tokens & secret_set or leaks(joined, secrets) or hashed_leaks(joined, hashes) or hashed_leaks(labels, hashes):
        raise ChatRefused("prompt_leak_refused")


# ---- output boundary --------------------------------------------------------------------------------------------


def split_suggestions(text: str) -> tuple[str, list[str]]:
    match = SUGGEST_RE.search(text or "")
    if not match:
        return (text or "").strip(), []
    ids = [part.strip() for part in re.split(r"[,\s]+", match.group(1)) if part.strip()]
    return text[: match.start()].strip(), ids


def context_numbers(ctx: dict) -> set[str]:
    blob = json.dumps(ctx, ensure_ascii=False)
    return {re.sub(r"[,._]", "", m) for m in LONG_NUMBER_RE.findall(blob)}


def _echo_windows(pack: Pack) -> list[str]:
    # the bundle line, who-does-what (D95) and the screen map are public product vocabulary the model may repeat;
    # the other lines are the rules themselves
    lines = [line for line in pack.norms.splitlines() if line.strip() and not line.startswith(PUBLIC_NORM_LINES)]
    out = []
    for line in lines:
        for start in range(0, max(1, len(line) - ECHO_WINDOW + 1), 8):
            window = line[start : start + ECHO_WINDOW]
            if len(window) == ECHO_WINDOW:
                out.append(window)
    return out


def check_reply(text: str, ctx: dict, secrets, pack: Pack, hashes=frozenset()) -> str | None:
    """None when the reply may be shown; else the check code."""
    body = str(text or "")
    if not body.strip():
        return "empty_reply"
    if len(body) > int(pack.boundary.get("max_reply_chars", 1500)):
        return "too_long"
    if reply_leaks(body, secrets, hashes, pack.own_words):
        return "workbook_word"
    if any(window in body for window in _echo_windows(pack)) or "<sheet_structure>" in body:
        return "prompt_echo"
    known = {tab["id"] for tab in (ctx.get("workbook") or {}).get("tabs") or []}
    if any(ref not in known for ref in TAB_REF_RE.findall(body)):
        return "unknown_tab"
    allowed_numbers = context_numbers(ctx)
    for number in LONG_NUMBER_RE.findall(body):
        if re.sub(r"[,._]", "", number) not in allowed_numbers:
            return "stray_number"
    if ctx.get("confirmed"):
        claims = [p for p in pack.boundary["claim_patterns"]]
        allowed = [re.compile(p) for p in pack.boundary["confirm_claim_patterns"]]
        for pattern in claims:
            for match in re.finditer(pattern, body):
                if not any(a.search(match.group(0)) for a in allowed):
                    return "false_claim"
    else:
        if any(re.search(p, body) for p in pack.boundary["claim_patterns"]):
            return "false_claim"
    return None


def allowed_actions(ctx: dict, stage: str) -> set[str]:
    items = ctx.get("items") or []
    state = {
        "run": bool(ctx.get("stages")) or bool(ctx.get("job")),
        "items": bool(items),
        "unresolved": any(i["status"] == "unresolved" for i in items) and not ctx.get("confirmed"),
        "confirmable": stage == "confirm" and not ctx.get("confirmed"),
        "confirmed": bool(ctx.get("confirmed")),
    }
    return {action for action, need in (ctx.get("_actions") or {}).items() if state.get(need)}


def suggestions(ids, ctx: dict, stage: str, pack: Pack) -> list[str]:
    allowed = allowed_actions({**ctx, "_actions": pack.boundary["actions"]}, stage)
    out = []
    for action in ids:
        if action in allowed and action not in out:
            out.append(action)
    return out[:3]
