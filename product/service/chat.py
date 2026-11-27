"""Dashboard chatbot. Slots only. Approval, ledger post, and identity merge are refused."""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACK_PATH = ROOT / "ax-agent" / "feature-context" / "features" / "dashboard-ask.md"
MODEL_ID = "grok-4.6"
REFUSE_TEXT = "승인·원장 반영·신원 병합은 할 수 없어요."
REFUSE_QUESTION = ("승인", "원장", "병합", "합쳐", "approve", "merge")
REFUSE_OUTPUT = ("승인했", "원장에 반영", "신원을 합", "posted", "approved")


def load_pack() -> str:
    return PACK_PATH.read_text(encoding="utf-8")


def refuses_question(question: str) -> bool:
    text = (question or "").lower()
    return any(token.lower() in text for token in REFUSE_QUESTION)


def refuses_output(draft: str) -> bool:
    text = (draft or "").lower()
    return any(token.lower() in text for token in REFUSE_OUTPUT)


def _mine_names(view: dict) -> set[str]:
    names = set()
    for row in view.get("personal_payouts") or []:
        name = row.get("display_name")
        if name:
            names.add(name)
    for row in view.get("personal_bank") or []:
        name = row.get("display_name")
        if name:
            names.add(name)
    return names


def peer_from_question(view: dict, question: str) -> dict | None:
    asked = question or ""
    mine = _mine_names(view)
    hits = []
    for row in view.get("roster") or []:
        name = row.get("display_name") or ""
        if not name or name in mine:
            continue
        if name in asked:
            hits.append(row)
    if len(hits) != 1:
        return None
    row = hits[0]
    return {
        "display_name": row["display_name"],
        "combat": row.get("combat_label") or "아직 연결 전",
        "attendance": row.get("attendance_count"),
    }


def slot_summary(view: dict, question: str) -> str:
    recap = view.get("recap") or {}
    combat = view.get("combat") or {}
    reviews = []
    for item in view.get("review") or []:
        title = item.get("kind") or item.get("reason_code") or ""
        if title:
            reviews.append(str(title))
    lines = [
        f"week: {view.get('week_label') or ''}",
        f"share: {recap.get('share')}",
        f"bank: {recap.get('bank')}",
        f"attendance: {recap.get('attendance')}",
        f"combat: {combat.get('label') or '아직 연결 전'}",
        f"reviews: {', '.join(reviews) if reviews else 'none'}",
        "guild_remainder_is_not_my_bank: yes",
        "new_week_policy: equal_split",
    ]
    peer = peer_from_question(view, question)
    if peer:
        lines.append(f"peer_name: {peer['display_name']}")
        lines.append(f"peer_combat: {peer['combat']}")
        if peer["attendance"] is not None:
            lines.append(f"peer_attendance: {peer['attendance']}")
    lines.append(f"question: {question}")
    text = "\n".join(lines)
    if re.search(r"\.xlsx|\.xls|\.env|token|credential", text, re.I):
        raise ValueError("refusing extra input")
    return text


def glance_answer(view: dict, question: str) -> str:
    recap = view.get("recap") or {}
    asked = question or ""
    if "은행" in asked:
        bank = recap.get("bank")
        return f"내 은행은 {bank}이에요. 길드 잔여는 내 잔액이 아니에요."
    if any(token in asked for token in ("왜", "적", "비교")):
        peer = peer_from_question(view, asked)
        if peer:
            extra = f" 상대 {peer['display_name']} 전투력은 {peer['combat']}이에요."
            if peer["attendance"] is not None:
                extra += f" 이번 주 참여는 {peer['attendance']}이에요."
            return "이번 주는 엔빵이라 온 사람만 같은 몫이에요. 예전 주와 섞지 않아요." + extra
        return "이번 주는 엔빵이라 온 사람만 같은 몫이에요. 예전 주와 섞지 않아요."
    share = recap.get("share")
    bank = recap.get("bank")
    combat = (view.get("combat") or {}).get("label") or "아직 연결 전"
    return f"내 몫은 {share}이고 내 은행은 {bank}이에요. 전투력은 {combat}이에요."


def grok_command(pack_path: Path, prompt_path: Path, cwd: Path) -> list[str]:
    return [
        "grok",
        "--model",
        MODEL_ID,
        "--reasoning-effort",
        "medium",
        "--single",
        "--verbatim",
        "--no-subagents",
        "--max-turns",
        "1",
        "--permission-mode",
        "dontAsk",
        "--system-prompt-file",
        str(pack_path),
        "--prompt-file",
        str(prompt_path),
        "--cwd",
        str(cwd),
    ]


def call_grok(pack: str, prompt: str, runner=subprocess.run) -> str:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        pack_path = root / "pack.md"
        prompt_path = root / "prompt.md"
        pack_path.write_text(pack, encoding="utf-8")
        prompt_path.write_text(prompt, encoding="utf-8")
        result = runner(
            grok_command(pack_path, prompt_path, root),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr or "grok failed")
        return (result.stdout or "").strip()


GROK = call_grok


def answer(view: dict, question: str, *, grok=None) -> str:
    asked = (question or "").strip()
    if not asked:
        return glance_answer(view, asked)
    if refuses_question(asked):
        return REFUSE_TEXT
    prompt = slot_summary(view, asked)
    pack = load_pack()
    runner = grok if grok is not None else GROK
    try:
        draft = runner(pack, prompt)
    except Exception:
        return glance_answer(view, asked)
    if refuses_output(draft) or refuses_question(draft):
        return REFUSE_TEXT
    return draft or glance_answer(view, asked)
