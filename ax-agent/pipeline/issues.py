"""Error and mismatch catalog for the ax-agent pipeline. Rows go to ingest_issues (no values, no names).

Each kind fixes three things before any run: whether the guild applies the affected part,
the sentence an operator sees, and whether the job retries by itself. A node never invents a
kind; unknown problems use `unknown` so they stay visible instead of disappearing.
"""

from __future__ import annotations

import re

# guild_apply:
#   blocked        nothing from this workbook is confirmed until the issue is closed (severity block), or, with
#                  severity warn, the named part alone (power_unresolved: combat power) stays out until then
#   tab_view_only  the tab is kept as an original view, not applied (D75)
#   applied        the guild data is applied; the issue is a record or a notice
#   pending        the run waits for a later step (agent review, retry)
CATALOG: dict[str, dict] = {
    "wrong_cell": {
        "severity": "block",
        "guild_apply": "tab_view_only",
        "retry": False,
        "message": "시트에 저장된 값과 엔진 계산이 다른 칸이 있습니다. 이 탭은 적용하지 않고 원본 보기로 둡니다.",
    },
    "rejected_function": {
        "severity": "block",
        "guild_apply": "tab_view_only",
        "retry": False,
        "message": "엔진이 계산하지 않는 함수가 있습니다(예: QUERY group by, 로캘 날짜). 이 탭은 원본 보기로 두고 정답 사례를 추가한 뒤 다시 검사합니다.",
    },
    "uncomparable_cell": {
        "severity": "block",
        "guild_apply": "tab_view_only",
        "retry": False,
        "message": "시트에 저장된 값이 없어 엔진 계산과 비교하지 못한 칸이 있습니다. 이 탭은 원본 보기로 둡니다.",
    },
    "missing_tab_ref": {
        "severity": "warn",
        "guild_apply": "applied",
        "retry": False,
        "message": "수식이 이 시트에 없는 탭을 참조합니다. 구글 시트 규칙대로 계산했고, AI가 뜻했던 탭을 고른 뒤 필요한 결과가 바뀌지 않으면 고쳐 두고, 바뀌면 승인자에게 묻습니다.",
    },
    "external_value": {
        "severity": "info",
        "guild_apply": "applied",
        "retry": False,
        "message": "시트 밖에서 값을 가져오는 칸이 있습니다(외부 함수). 올린 때의 값으로 고정해 계산하고, 이후에는 정해진 곳(같이 올린 시트, 정산 기준 시각, 공개 추첨, 총무 입력)에서 값을 받습니다.",
    },
    "view_only_tab": {
        "severity": "warn",
        "guild_apply": "tab_view_only",
        "retry": False,
        "message": "검사기 100% 일치 전인 탭입니다. 적용하지 않고 원본 보기로만 둡니다.",
    },
    "unresolved_item": {
        "severity": "block",
        "guild_apply": "pending",
        "retry": False,
        "message": "분류가 정해지지 않은 항목이 있습니다. 에이전트 검토가 근거로 정하기 전에는 적용하지 않습니다.",
    },
    "model_failed": {
        "severity": "warn",
        "guild_apply": "pending",
        "retry": True,
        "message": "AI 분류 호출이 실패했습니다. 규칙 분류로 대신 두고, 자동으로 다시 시도합니다.",
    },
    "classification_failed": {
        "severity": "block",
        "guild_apply": "pending",
        "retry": False,
        "message": "AI 분류 호출이 모든 묶음에서 실패했습니다. 규칙 분류만 남아 있어 자동으로 확정하지 않습니다. 사람이 검토하고 분류 단계를 다시 실행합니다.",
    },
    "policy_unresolved": {
        "severity": "warn",
        "guild_apply": "applied",
        "retry": False,
        "message": "분배 비율의 이름이나 근거를 정하지 못했습니다. 시트 계산은 그대로이고, 총무가 비율 화면에서 정합니다.",
    },
    "policy_text_conflict": {
        "severity": "info",
        "guild_apply": "applied",
        "retry": False,
        "message": "시트의 설명 글과 입력 칸의 분배 비율이 다릅니다. 입력 칸을 따르고 글은 기록으로 남깁니다.",
    },
    "power_unresolved": {
        "severity": "warn",
        "guild_apply": "blocked",
        "retry": False,
        "message": "시트에서 구성원 전투력 열(장비점수·스펙 같은 강함 척도)을 찾지 못했거나, 찾은 전투력 칸이 비어 있습니다. 나머지는 적용하고, 전투력은 총무가 열을 알려 주거나 사진으로 넣거나 직접 적기 전까지 비워 둡니다.",
    },
    "sibling_slot_mismatch": {
        "severity": "block",
        "guild_apply": "pending",
        "retry": False,
        "message": "같은 모양의 탭(날짜마다 한 장씩 만든 탭 등)이 서로 다른 자리로 나뉘었습니다. 한 종류의 기록이므로 사람이 같은 자리로 정한 뒤 적용합니다.",
    },
    "model_rejected": {
        "severity": "info",
        "guild_apply": "pending",
        "retry": False,
        "message": "AI 제안 일부가 허용 값 밖이라 버리고 규칙 분류를 남겼습니다.",
    },
    "review_rejected": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "에이전트 검토가 서버 검증을 통과하지 못했습니다. 적용하지 않습니다.",
    },
    "review_missing": {
        "severity": "block",
        "guild_apply": "pending",
        "retry": True,
        "message": "에이전트 검토 결과가 없습니다. 검토가 끝나야 적용합니다.",
    },
    "confirm_refused": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "확정 조건(미정 0, 엄격 검사 통과, 산출물 검사 통과)을 채우지 못해 확정하지 않았습니다.",
    },
    "chain_mismatch": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "저장된 계산 결과와 엔진 전체 재계산이 다릅니다. 적용을 멈춥니다.",
    },
    "artifact_rejected": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "단계 산출물이 규격 검사를 통과하지 못해 다음 단계로 가지 않았습니다.",
    },
    "workbook_unreadable": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "올린 파일을 엑셀 통합 문서로 읽지 못했습니다.",
    },
    "reupload_changed_tab": {
        "severity": "info",
        "guild_apply": "pending",
        "retry": False,
        "message": "시트를 다시 올렸습니다. 이전 확정본과 바뀐 탭만 다시 검토합니다.",
    },
    "reupload_unchanged": {
        "severity": "info",
        "guild_apply": "applied",
        "retry": False,
        "message": "이전에 확정한 시트와 같은 내용입니다. 다시 적용하지 않습니다.",
    },
    "service_input_drift": {
        "severity": "warn",
        "guild_apply": "applied",
        "retry": False,
        "message": "적용 뒤 서비스에서 바꾼 입력이 시트와 다릅니다. 서비스 입력을 따르고 시트는 이력으로 둡니다.",
    },
    "suspicious_label": {
        "severity": "warn",
        "guild_apply": "applied",
        "retry": False,
        "message": "지시문처럼 보이는 탭 이름이나 머리글이 있습니다. 그 글은 가리고 AI에게 보내지 않았습니다. 원본은 그대로 두니 총무가 확인해 주세요.",
    },
    "labels_capped": {
        "severity": "warn",
        "guild_apply": "applied",
        "retry": False,
        "message": "원본 보기에 쓸 시트 글자 칸(이름·머리글)이 한도를 넘어 일부를 저장하지 않았습니다. 계산과 분배는 적용했지만, 빠진 줄의 구성원은 원본 보기에서 자기 줄을 못 찾을 수 있습니다. 쓰지 않는 탭이나 줄을 줄여 다시 올려 주세요.",
    },
    "unknown": {
        "severity": "block",
        "guild_apply": "blocked",
        "retry": False,
        "message": "분류되지 않은 오류가 났습니다. 적용하지 않고 기록만 남깁니다.",
    },
}

SEVERITIES = ("block", "warn", "info")
GUILD_APPLY = ("blocked", "tab_view_only", "applied", "pending")
ISSUE_FIELDS = (
    "kind",
    "node",
    "severity",
    "guild_apply",
    "retry",
    "message",
    "code",
    "tab_index",
    "cells",
    "count",
)
MAX_CELLS = 50
A1_RE = re.compile(r"^\$?[A-Z]{1,3}\$?[0-9]{1,7}$")
CODE_RE = re.compile(r"^[a-z0-9_:.\-]{0,80}$")


def clean_code(code: str) -> str:
    text = re.sub(r"[^a-z0-9_:.\-]", "_", str(code or "").lower())
    return text[:80]


def make_issue(
    kind: str,
    node: str,
    *,
    code: str = "",
    tab_index: int | None = None,
    cells: list[str] | None = None,
    count: int = 1,
) -> dict:
    """Build one issue row. Tabs are positions (1-based), never names. Cells are A1 only."""
    spec = CATALOG.get(kind) or CATALOG["unknown"]
    if kind not in CATALOG:
        code = code or kind
        kind = "unknown"
    clean_cells = [cell for cell in (cells or []) if isinstance(cell, str) and A1_RE.match(cell)]
    return {
        "kind": kind,
        "node": node,
        "severity": spec["severity"],
        "guild_apply": spec["guild_apply"],
        "retry": bool(spec["retry"]),
        "message": spec["message"],
        "code": clean_code(code),
        "tab_index": int(tab_index) if isinstance(tab_index, int) else None,
        "cells": clean_cells[:MAX_CELLS],
        "count": max(int(count or 0), 0),
    }


def issue_reasons(issue: dict) -> list[str]:
    """Reasons an issue row is not storable. Empty list means storable."""
    reasons: list[str] = []
    if not isinstance(issue, dict):
        return ["type:issue"]
    extra = set(issue) - set(ISSUE_FIELDS)
    if extra:
        reasons.append("extra_field")
    missing = set(ISSUE_FIELDS) - set(issue)
    if missing:
        reasons.append("missing_field")
    kind = issue.get("kind")
    spec = CATALOG.get(kind) if isinstance(kind, str) else None
    if spec is None:
        reasons.append("unknown_kind")
        return reasons
    if issue.get("severity") != spec["severity"]:
        reasons.append("severity")
    if issue.get("guild_apply") != spec["guild_apply"]:
        reasons.append("guild_apply")
    if issue.get("retry") is not bool(spec["retry"]):
        reasons.append("retry")
    if issue.get("message") != spec["message"]:
        reasons.append("message")
    if not isinstance(issue.get("code"), str) or not CODE_RE.match(issue.get("code") or ""):
        reasons.append("code")
    tab_index = issue.get("tab_index")
    if tab_index is not None and (not isinstance(tab_index, int) or isinstance(tab_index, bool) or tab_index < 1):
        reasons.append("tab_index")
    cells = issue.get("cells")
    if not isinstance(cells, list) or len(cells) > MAX_CELLS:
        reasons.append("cells")
    elif any(not isinstance(cell, str) or not A1_RE.match(cell) for cell in cells):
        reasons.append("cells")
    count = issue.get("count")
    if not isinstance(count, int) or isinstance(count, bool) or count < 0:
        reasons.append("count")
    if not isinstance(issue.get("node"), str) or not CODE_RE.match(issue.get("node") or ""):
        reasons.append("node")
    return reasons


def blocks_confirm(issues: list[dict]) -> bool:
    return any(issue.get("severity") == "block" for issue in issues)


def summary(issues: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for issue in issues:
        counts[issue["kind"]] = counts.get(issue["kind"], 0) + 1
    return {
        "block": sum(1 for issue in issues if issue["severity"] == "block"),
        "by_kind": dict(sorted(counts.items())),
        "total": len(issues),
    }
