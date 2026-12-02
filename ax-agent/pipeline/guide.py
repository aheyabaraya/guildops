"""Operator guide (D88): what ax-agent found in the sheet, where it lives in GuildOps, how to run it.

Built in `handoff` from the bundles, the confirmed (or pending) classification and the issue rows.
The guide is tenant data: it names the operator's own tabs, so it stays in the guild's run folder
(and later the tenant DB), never in the repository or chat. The repository example is synthetic.
"""

from __future__ import annotations

import html

from pipeline import issues as issue_mod
from pipeline.bundles import AREAS, BUNDLES, FEATURE_BUNDLE, SLOT_BUNDLE

FEATURE_GUIDE = {
    "roster": ("길드관리 › 명단", "캐릭터가 들어오고 나가면 명단에서 고쳐요. 부캐는 본캐에 묶어요.", "전투력·출석률로 정렬해 보탐·공성 자리를 정할 때 봐요."),
    "attendance": ("길드관리 › 참여 기록", "보탐·공성·쟁이 끝나면 총무 메뉴 ‘보탐 기록’에 참여 스샷을 올려요. AI가 줄을 만들고 총무가 확인해요.", "참여 횟수가 분배와 입찰 자격의 근거가 돼요."),
    "combat_power": ("길드관리 › 기여 · 총무 ‘전투력 올리기’", "전투력 스샷을 올리면 측정 시각과 함께 쌓여요. 이전 값은 지우지 않아요.", "전투력 분배와 ‘전투력 우선’ 입찰 룰에 써요."),
    "points": ("길드관리 › 기여", "시트의 포인트 기준은 그대로 옮겨졌어요. 기준을 바꾸면 다음 기록부터 적용돼요.", "포인트 기준 분배에 그대로 써요."),
    "distribution": ("은행관리 › 분배", "보탐 기록 4단계에서 길드 기본 방식(시트 공식)으로 자동 계산돼요. 승인자가 반영해야 은행 숫자에 들어가요.", "구성원은 내 현황에서 자기 몫과 계산 근거를 봐요."),
    "siege_distribution": ("은행관리 › 분배(공성)", "공성 기록을 남기면 시트의 공성 분배 기준 그대로 계산돼요. 기준은 서비스 규칙으로 바꾸지 않아요.", "공성 몫도 내 현황과 은행 내역에 같이 보여요."),
    "auction": ("은행관리 › 판매·입찰", "보탐 기록에서 ‘입찰을 열어요’를 누르면 정한 시간 뒤 자동 마감돼요.", "구성원은 ‘입찰’ 화면에서 최소·최대값을 넣고, 마감 뒤 결과와 추첨 기록을 봐요."),
    "item_price": ("은행관리 › 판매·입찰", "아이템마다 내판가(시작가)를 적어요.", "입찰 시작가와 분배 기준 금액이 돼요."),
    "grade_table": ("은행관리 › 판매·입찰 · 등급표", "시트의 등급표 숫자가 그대로 옮겨졌어요.", "등급별 내판가와 분배 계산에 써요."),
    "tax": ("은행관리 › 입출금 · 세율", "시트의 세율 기준이 그대로 옮겨졌어요.", "분배 때 길드 몫(세금)을 떼는 데 써요."),
    "bank_ledger": ("은행관리 › 입출금", "들어오고 나간 돈을 줄로 남겨요. 틀린 줄은 지우지 않고 정정 줄을 더해요.", "길드 보유금과 검산의 근거예요."),
    "personal_bank": ("은행관리 › 개인 은행", "구성원이 출금을 요청하면 총무가 게임 안에서 준 뒤 처리해요. 다른 승인자가 나중에 확인해요.", "구성원은 내 은행 잔액과 출금 요청 상태를 봐요."),
}
SLOT_GUIDE = {
    "home": ("내 현황", "따로 관리할 것은 없어요.", "구성원이 자기 몫·참여·입찰을 한눈에 봐요."),
    "guild.roster": FEATURE_GUIDE["roster"],
    "guild.participation": FEATURE_GUIDE["attendance"],
    "guild.contribution": FEATURE_GUIDE["points"],
    "guild.source": ("길드관리 › 원본 보기", "원본 칸은 바꾸지 않아요.", "구성원도 읽기 전용으로 열어 봐요."),
    "staff.raid": ("총무 › 보탐 기록", "보탐이 끝날 때마다 스샷과 등급·내판가를 넣어요.", "분배 초안과 입찰이 여기서 만들어져요."),
    "staff.bids": FEATURE_GUIDE["auction"],
    "staff.tasks": ("기타메모", "할 일 메모로 남겨요.", "운영진끼리 봐요."),
    "bank.settlements": ("은행관리 › 분배", "반영된 분배가 정산 내역으로 쌓여요.", "구성원이 받은 몫의 이력이에요."),
    "bank.guild_balance": ("은행관리 › 위 요약", "길드 보유금은 반영된 줄만 더해요.", "길드 잔여를 확인해요."),
    "bank.personal": FEATURE_GUIDE["personal_bank"],
    "bank.withdrawals": ("은행관리 › 개인 은행 › 출금", "요청을 게임 안에서 준 뒤 처리해요.", "구성원은 요청 상태를 봐요."),
    "bank.check": ("은행관리 › 검산", "검산은 원장이 아니에요. 비교용으로만 둬요.", "원장과 시트 합계가 맞는지 봐요."),
    "bank.storage": ("은행관리 › 길드창고", "창고 아이템을 줄로 남겨요.", "구성원이 창고 현황을 봐요."),
    "memo": ("기타메모 › 메모", "메모 블록으로 옮겨졌어요. 공개·운영진만을 고를 수 있어요.", "규칙·공지처럼 읽는 글로 써요."),
}
BUNDLE_LINES = {
    "members": "길드원과 참여 기록(보탐·공성·쟁)은 길드관리에서 같이 관리해요. 참여가 분배와 입찰의 근거가 돼요.",
    "bank": "돈과 아이템은 은행관리에 모여요. 계산은 시트 공식 그대로이고, 승인자가 반영한 줄만 은행 숫자에 들어가요.",
    "other": "계산에 쓰이지 않는 탭은 기타메모나 원본 보기로 남아요. 지우지 않아요.",
}
# Sentences the operator can paste into the operator chat. No blanks to fill: each is a concrete
# question the system cannot answer by itself. Empty means "no question": the cause is shown
# by another issue row, or nothing is needed from the operator.
FIX_PROMPTS = {
    "wrong_cell": "‘{tab}’ 탭 {cells} 칸이 시트에 저장된 값과 수식으로 다시 계산한 값이 다르다고 나와요. 왜 다른지, 시트에서 무엇을 고치면 되는지 알려 주세요.",
    "rejected_function": "‘{tab}’ 탭은 서비스에서 계산하지 않는 함수({code})를 써서 원본 보기로 두었어요. 이 탭 값이 분배나 은행 계산에 들어가는지 확인해 주세요.",
    "uncomparable_cell": "‘{tab}’ 탭 {cells} 칸에 저장된 값이 없어 확인하지 못했어요. 구글 시트에서 xlsx로 다시 내려받아 올리면 되는지 알려 주세요.",
    "missing_tab_ref": {
        "needs_approval": "수식이 이 파일에 없는 탭을 가리켜요. ‘{tab}’ 탭을 뜻한 것으로 보이는데, 그렇게 고치면 필요한 결과 {count}칸이 바뀌어요. 바뀌는 칸을 보여 주고 고칠지 정하게 해 주세요.",
        "no_candidate": "수식 {count}칸이 이 파일에 없는 탭을 가리키는데, 남은 탭 중 대신할 탭을 찾지 못했어요. 원본 구글 시트에 그 탭이 있는지, 있다면 같이 올리는 방법을 알려 주세요.",
    },
    "view_only_tab": "",
    "external_value": {
        "upload_source": "‘{tab}’ 탭 {cells} 칸은 다른 구글 시트에서 값을 가져와요(IMPORTRANGE). 그 시트도 xlsx로 내려받아 같이 올리는 방법을 알려 주세요. 그전까지는 올린 날 값으로 계산해요.",
        "frozen_input": "‘{tab}’ 탭 {cells} 칸은 시트 밖 시세를 가져오던 칸이라 올린 날 값으로 고정했어요. 값이 바뀌면 은행관리 시세에서 어떻게 고치는지 알려 주세요.",
        "settlement_time": "‘{tab}’ 탭 {cells} 칸은 오늘 날짜·시각을 쓰던 칸이에요. 서비스에서는 정산 기준 시각이 들어가요. 기준 시각이 언제인지 알려 주세요.",
        "platform_draw": "‘{tab}’ 탭 {cells} 칸은 무작위 값을 쓰던 칸이에요. 서비스에서는 공개 추첨으로 정해요. 추첨 결과를 어디서 보는지 알려 주세요.",
    },
    "unresolved_item": "‘{tab}’ 탭이 무엇을 기록하는 탭인지 정하지 못했어요. 이 탭이 길드원·참여 기록, 은행, 기타 중 어디에 가까운지 같이 정해 주세요.",
    "model_failed": "AI 분류가 자동으로 두 번 다시 시도했는데도 실패했어요({code}). 다시 돌려 주세요.",
    "classification_failed": "AI 분류가 모든 묶음에서 실패해 규칙 분류만 남았어요({code}). 규칙 분류를 먼저 확인하고, 분류 단계를 다시 실행해 주세요.",
    "policy_unresolved": "분배 비율({code})의 이름을 정하지 못했어요. 시트의 비율 칸이 무엇을 뜻하는지 알려 주세요.",
    "policy_text_conflict": "‘{tab}’ 탭 {cells}의 글과 입력 칸의 분배 비율이 달라요. 입력 칸 값을 따랐는데, 어느 쪽이 맞는지 알려 주세요.",
    "power_unresolved": {
        "none": "이 시트에서 구성원 전투력(장비점수·스펙·아이템 레벨 같은 강함 척도)이 적힌 열을 찾지 못했어요. 어느 탭의 어느 머리글이 전투력인지 알려 주세요.",
        "ambiguous": "전투력처럼 보이는 열이 여러 탭에 있어 하나로 정하지 못했어요. 분배에 쓰는 전투력이 어느 탭의 어느 머리글인지 알려 주세요.",
        "empty": "‘{tab}’ 탭 {cells} 칸의 ‘{header}’ 머리글이 전투력 칸인데 비어 있어요(이름이 있는 {rows}줄 중 숫자가 있는 칸 {values}개). 전투력을 총무 ‘전투력 올리기’에서 사진으로 넣을지, 시트의 그 칸에 직접 적어 다시 올릴지 알려 주세요.",
    },
    "labels_capped": "원본 보기에 쓸 이름·머리글 칸 {count}개가 한도를 넘어 저장되지 않았어요. 쓰지 않는 탭이나 줄을 줄여 다시 올리는 방법을 알려 주세요.",
    "sibling_slot_mismatch": "‘{tab}’ 탭을 포함해 같은 모양의 탭 {count}개가 서로 다른 곳으로 나뉘었어요. 같은 종류의 기록이니 어디로 둘지 같이 정해 주세요.",
    "suspicious_label": "‘{tab}’ 탭의 이름이나 머리글이 지시문처럼 보여 AI에게 보내지 않았어요. 실제 탭 이름이 맞는지 확인해 주세요.",
    "model_rejected": "AI 제안 {count}건이 허용 값 밖이라 버려졌어요. 버려진 항목을 보여 주세요.",
    "review_rejected": "검토 결과가 서버 검증을 통과하지 못했어요({code}). 어떤 항목이 왜 거절됐는지 보여 주세요.",
    "review_missing": "정해지지 않은 항목이 남았어요. 하나씩 보여 주세요.",
    "confirm_refused": "",
    "chain_mismatch": "저장된 계산과 다시 계산한 값이 {count}칸 달라요. 마지막으로 바꾼 입력을 보여 주세요.",
    "artifact_rejected": "단계 검사({code})에서 멈췄어요. 파일을 어떻게 고쳐 다시 올리면 되는지 알려 주세요.",
    "workbook_unreadable": "파일을 읽지 못했어요. 구글 시트에서 xlsx로 다시 내려받아 올리면 되는지 알려 주세요.",
    "reupload_changed_tab": "‘{tab}’ 탭의 구조가 지난번과 달라졌어요. 무엇이 바뀌었는지 보여 주세요.",
    "reupload_unchanged": "",
    "service_input_drift": "서비스에서 바꾼 ‘{tab}’ 탭 {cells} 값이 새 시트와 달라 서비스 값을 썼어요. 시트 값이 맞는 경우 어떻게 바꾸는지 알려 주세요.",
    "unknown": "알 수 없는 오류가 났어요({code}). 다시 돌려도 되는지 알려 주세요.",
}
HEADLINES = {
    "confirmed": "시트를 그대로 옮겼어요. 아래 묶음별로 관리하면 돼요.",
    "needs_review": "거의 다 옮겼어요. 아래 확인할 것을 처리하면 적용돼요.",
    "unchanged": "지난번에 확정한 시트와 같아요. 바뀐 것이 없어 다시 적용하지 않았어요.",
    "failed": "시트를 끝까지 읽지 못했어요. 아래 안내대로 파일을 다시 올려 주세요.",
}
SEVERITY_LABEL = {"block": "확인 필요", "warn": "알림", "info": "참고"}


def fix_prompt(issue: dict, tab_name: str | None, words: dict | None = None) -> str:
    """`words`: extra words for one kind's prompt (power_unresolved `empty`: the header text and the row and number
    counts of the empty column). The header text is the operator's own sheet label; it goes only into this guide."""
    template = FIX_PROMPTS.get(issue["kind"], FIX_PROMPTS["unknown"])
    if isinstance(template, dict):
        template = template.get(issue.get("code") or "", "")
    if not template:
        return ""
    cells = ", ".join(issue.get("cells") or []) or "해당"
    extra = {"header": "전투력", "rows": "-", "values": "-", **{k: v for k, v in (words or {}).items() if v not in (None, "")}}
    return template.format(tab=tab_name or "해당", cells=cells, count=issue.get("count") or 0, code=issue.get("code") or "-", **extra)


def _entry(item: dict) -> tuple[str, str, str, str] | None:
    feature = item.get("feature")
    if item.get("decision") == "combine" and feature in FEATURE_GUIDE:
        return (feature, *FEATURE_GUIDE[feature])
    slot = item.get("slot")
    if item.get("decision") == "keep" and slot in SLOT_GUIDE:
        return (slot, *SLOT_GUIDE[slot])
    return None


def build_guide(*, guild: str, status: str, bundles_doc: dict | None, items: list[dict], issues: list[dict],
                retries: dict, tab_names: dict[int, str], words: dict[str, dict] | None = None) -> dict:
    rows = (bundles_doc or {}).get("tabs") or []
    by_tab_items: dict[str, list[dict]] = {}
    for item in items:
        by_tab_items.setdefault(item.get("tab") or "", []).append(item)
    sections = []
    for bundle, label in BUNDLES.items():
        tabs = []
        uses: dict[str, dict] = {}
        for row in rows:
            if row.get("final") != bundle:
                continue
            entries = [entry for entry in (_entry(item) for item in by_tab_items.get(row.get("name") or "", [])) if entry]
            screens = sorted({entry[1] for entry in entries})
            undecided = sum(1 for item in by_tab_items.get(row.get("name") or "", []) if item.get("decision") == "unresolved")
            tabs.append({"tab_index": row.get("tab_index"), "name": row.get("name"), "screens": screens, "undecided": undecided,
                         "first": row.get("first"), "changed": bool(row.get("changed"))})
            for key, screen, manage, use in entries:
                if FEATURE_BUNDLE.get(key, SLOT_BUNDLE.get(key)) not in {bundle, None}:
                    continue
                uses.setdefault(screen, {"key": key, "screen": screen, "manage": manage, "use": use})
        sections.append({"bundle": bundle, "label": label, "area": AREAS[bundle], "summary": BUNDLE_LINES[bundle],
                         "tabs": tabs, "features": list(uses.values())})
    issue_rows = []
    for issue in issues:
        if issue["kind"] == "reupload_unchanged":
            continue
        name = tab_names.get(issue.get("tab_index")) if issue.get("tab_index") else None
        node = issue.get("node") or ""
        issue_rows.append({
            "kind": issue["kind"], "severity": issue["severity"], "label": SEVERITY_LABEL[issue["severity"]],
            "message": issue["message"], "tab_index": issue.get("tab_index"), "tab_name": name,
            "cells": issue.get("cells") or [], "count": issue.get("count") or 0,
            "auto_retries": int((retries or {}).get(node, 0)), "retry_limit": 2,
            "fix_prompt": fix_prompt(issue, name, (words or {}).get(issue["kind"])),
        })
    issue_rows.sort(key=lambda row: ("block", "warn", "info").index(row["severity"]))
    blocking = sum(1 for row in issue_rows if row["severity"] == "block")
    steps = []
    if blocking:
        steps.append(f"확인 필요 {blocking}건의 ‘대화창에 붙여 넣을 문장’을 복사해 총무 대화창에 넣어요.")
    if status == "confirmed":
        steps += ["보탐이 끝날 때마다 ‘보탐 기록’에 스샷을 올려요.", "승인자가 ‘반영 대기’에서 분배를 반영하면 구성원 화면에 보여요."]
    return {
        "kind": "operator_guide",
        "schema_version": "1",
        "guild": guild,
        "status": status,
        "headline": HEADLINES.get(status, HEADLINES["needs_review"]),
        "bundles": sections,
        "issues": issue_rows,
        "next_steps": steps,
    }


def guide_reasons(guide: dict) -> list[str]:
    reasons = []
    if [section.get("bundle") for section in guide.get("bundles") or []] != list(BUNDLES):
        reasons.append("bundles")
    for row in guide.get("issues") or []:
        if row.get("kind") not in issue_mod.CATALOG:
            reasons.append("issue_kind")
        if row.get("auto_retries", 0) > 2:
            reasons.append("retry_limit")
    return reasons


# ---------------------------------------------------------------- HTML (GuildOps face tokens)

FACE_CSS = """
:root{--bg:#F5F6F8;--surface:#FFFFFF;--surface2:#F0F2F5;--line:#E3E6EB;--text:#1E2229;--muted:#6A717D;
--accent:#5C7BA8;--accent-soft:#E6ECF5;--accent-ink:#46678F;--ok:#5E9478;--ok-soft:#E5F0EA;--ok-ink:#367253;
--wait:#B8904F;--wait-soft:#F5EDE0;--wait-ink:#87632C;--warn:#B86E6E;--warn-soft:#F5E6E6;--warn-ink:#A2474C;
--calc:#8A919C;--calc-soft:#ECEEF1;--calc-ink:#5B6470;--nav:#ECEEF2;--cta:#46678F;--cta-ink:#FFFFFF;--focus:#46678F;
--r-card:12px;--r-ctl:8px;--shadow:0 1px 2px rgba(20,24,32,.06),0 1px 1px rgba(20,24,32,.03)}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#15171B;--surface:#1D2026;--surface2:#23272E;--line:#2E333B;
--text:#E6E8EC;--muted:#9AA1AC;--accent:#88A2C8;--accent-soft:#263042;--accent-ink:#88A2C8;--ok:#7DB396;--ok-soft:#1F3229;--ok-ink:#7DB396;
--wait:#D1AC6E;--wait-soft:#3A3122;--wait-ink:#D1AC6E;--warn:#D08C8C;--warn-soft:#3A2626;--warn-ink:#D08C8C;--calc:#9AA1AC;--calc-soft:#2A2E35;
--calc-ink:#9AA1AC;--nav:#1A1D22;--cta:#88A2C8;--cta-ink:#15171B;--focus:#A8BDD8;--shadow:0 1px 2px rgba(0,0,0,.4);color-scheme:dark}}
:root[data-theme="dark"]{--bg:#15171B;--surface:#1D2026;--surface2:#23272E;--line:#2E333B;--text:#E6E8EC;--muted:#9AA1AC;--accent:#88A2C8;
--accent-soft:#263042;--accent-ink:#88A2C8;--ok:#7DB396;--ok-soft:#1F3229;--ok-ink:#7DB396;--wait:#D1AC6E;--wait-soft:#3A3122;--wait-ink:#D1AC6E;
--warn:#D08C8C;--warn-soft:#3A2626;--warn-ink:#D08C8C;--calc:#9AA1AC;--calc-soft:#2A2E35;--calc-ink:#9AA1AC;--nav:#1A1D22;--cta:#88A2C8;
--cta-ink:#15171B;--focus:#A8BDD8;--shadow:0 1px 2px rgba(0,0,0,.4);color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--text);font:13px/1.55 -apple-system,BlinkMacSystemFont,"Pretendard","Apple SD Gothic Neo",sans-serif;margin:0}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.topbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;justify-content:space-between;padding:10px max(16px,env(safe-area-inset-right,0px)) 10px max(16px,env(safe-area-inset-left,0px));background:var(--surface);border-bottom:1px solid var(--line)}
.topbar .left,.topbar .right{display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.pill{display:inline-flex;align-items:center;gap:4px;padding:3px 10px;border:1px solid var(--line);border-radius:999px;background:var(--surface);color:var(--muted);font-size:12px;white-space:nowrap}
.pill b{color:var(--text);font-weight:600}
.layout{display:grid;grid-template-columns:200px minmax(0,1fr);min-height:100%}
nav.side{background:var(--nav);padding:16px 10px;display:grid;gap:2px;align-content:start}
nav.side a{display:block;padding:8px 10px;border-radius:var(--r-ctl);text-decoration:none;color:var(--text)}
nav.side a.on{background:var(--surface);box-shadow:var(--shadow);font-weight:600}
nav.side .group{margin-top:12px;padding:0 10px;color:var(--muted);font-size:11px;letter-spacing:.04em}
main{padding:20px max(16px,env(safe-area-inset-right,0px)) 40px max(16px,env(safe-area-inset-left,0px));display:grid;gap:16px;align-content:start;min-width:0}
.head{display:grid;gap:6px}
.head h1{font-size:18px;margin:0}
.head p{margin:0;color:var(--muted)}
.chips{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px}
.chip{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);padding:10px 12px;display:grid;gap:2px}
.chip .k{color:var(--muted);font-size:12px}
.chip .v{font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}
.card{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);box-shadow:var(--shadow);padding:14px 16px;display:grid;gap:10px;min-width:0}
.card h2{font-size:14px;margin:0;display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.card h2 span{font-weight:400;color:var(--muted);font-size:12px}
.status{display:inline-flex;align-items:center;gap:5px;font-size:12px;padding:2px 8px;border-radius:999px;white-space:nowrap}
.status::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.status.ok{background:var(--ok-soft);color:var(--ok-ink)}
.status.wait{background:var(--wait-soft);color:var(--wait-ink)}
.status.warn{background:var(--warn-soft);color:var(--warn-ink)}
.status.calc{background:var(--calc-soft);color:var(--calc-ink)}
.tabs{display:flex;flex-wrap:wrap;gap:6px}
.tabchip{display:inline-flex;gap:6px;align-items:center;border:1px solid var(--line);border-radius:var(--r-ctl);padding:4px 8px;background:var(--surface2)}
.tabchip .n{color:var(--muted);font-variant-numeric:tabular-nums}
.tabchip.dashed{border-style:dashed;border-color:var(--wait)}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid var(--line)}
th{color:var(--muted);font-weight:500;font-size:12px;white-space:nowrap}
tr:last-child td{border-bottom:0}
.scroll{overflow-x:auto}
.issue{border:1px solid var(--line);border-radius:var(--r-card);padding:12px;display:grid;gap:8px;background:var(--surface)}
.issue.block{border-left:4px solid var(--warn)}
.issue.warn{border-left:4px solid var(--wait)}
.issue.info{border-left:4px solid var(--calc)}
.issue .meta{color:var(--muted);font-size:12px}
.prompt{background:var(--accent-soft);border-radius:var(--r-ctl);padding:10px 12px;display:grid;gap:6px}
.prompt .t{font-size:12px;color:var(--accent-ink);font-weight:600}
.prompt p{margin:0}
.copy{justify-self:start;min-height:32px;padding:4px 12px;border-radius:var(--r-ctl);border:0;background:var(--cta);color:var(--cta-ink);font:inherit;cursor:pointer}
ol.steps{margin:0;padding-left:18px;display:grid;gap:4px}
.launcher{position:fixed;right:calc(16px + env(safe-area-inset-right,0px));bottom:calc(16px + env(safe-area-inset-bottom,0px));background:var(--cta);color:var(--cta-ink);border-radius:999px;padding:10px 14px;box-shadow:var(--shadow);font-weight:600}
.note{color:var(--muted);font-size:12px}
@media (max-width:760px){.layout{grid-template-columns:1fr}nav.side{display:flex;overflow-x:auto;gap:4px;padding:8px}nav.side .group{display:none}nav.side a{white-space:nowrap}.chips{grid-template-columns:repeat(2,minmax(0,1fr))}}
"""

STATUS_CLASS = {"confirmed": "ok", "needs_review": "wait", "unchanged": "calc", "failed": "warn"}
STATUS_TEXT = {"confirmed": "확정됨", "needs_review": "확인할 것 있음", "unchanged": "바뀐 것 없음", "failed": "멈춤"}


def _e(text) -> str:
    return html.escape(str(text if text is not None else ""))


def render_html(guide: dict, *, standalone: bool = True, example_note: str = "") -> str:
    status = guide.get("status") or "needs_review"
    total_tabs = sum(len(section["tabs"]) for section in guide["bundles"])
    blocking = sum(1 for row in guide["issues"] if row["severity"] == "block")
    parts = []
    if standalone:
        parts.append('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">')
    parts.append("<title>시트 분석 안내</title>")
    if not standalone:
        parts.append('<meta name="claude:viewport-fit-sides" content="cover">')
    parts.append(f"<style>{FACE_CSS}</style>")
    if standalone:
        parts.append("</head><body>")
    parts.append(
        '<div class="topbar"><div class="left">'
        f'<span class="pill">길드 <b>{_e(guide.get("guild"))}</b></span><span class="pill">기간 <b>7일</b></span></div>'
        '<div class="right"><span class="pill">역할 <b>총무</b></span></div></div>'
    )
    parts.append('<div class="layout"><nav class="side" aria-label="영역">'
                 '<a href="#">내 현황</a><a href="#">길드관리</a><a href="#">은행관리</a><a href="#">기타메모</a>'
                 '<div class="group">총무</div><a href="#">보탐 기록</a><a href="#">전투력 올리기</a>'
                 '<a class="on" href="#" aria-current="page">시트 넣기</a><a href="#">길드 규칙</a></nav><main>')
    parts.append(
        f'<div class="head"><h1>시트 분석 결과 <span class="status {STATUS_CLASS.get(status, "wait")}">{_e(STATUS_TEXT.get(status, status))}</span></h1>'
        f"<p>{_e(guide.get('headline'))}</p>{f'<p class=\"note\">{_e(example_note)}</p>' if example_note else ''}</div>"
    )
    counts = {section["bundle"]: len(section["tabs"]) for section in guide["bundles"]}
    parts.append('<div class="chips">'
                 f'<div class="chip"><span class="k">읽은 탭</span><span class="v">{total_tabs}</span></div>'
                 f'<div class="chip"><span class="k">길드원·참여 기록</span><span class="v">{counts.get("members", 0)}</span></div>'
                 f'<div class="chip"><span class="k">은행</span><span class="v">{counts.get("bank", 0)}</span></div>'
                 f'<div class="chip"><span class="k">확인 필요</span><span class="v">{blocking}</span></div></div>')
    for section in guide["bundles"]:
        tabs_html = "".join(
            f'<span class="tabchip{" dashed" if tab["undecided"] else ""}"><span class="n">{_e(tab["tab_index"])}</span>{_e(tab["name"])}'
            f'{" · 정해지지 않음 " + str(tab["undecided"]) if tab["undecided"] else ""}</span>'
            for tab in section["tabs"]
        ) or '<span class="note">이 묶음에 들어온 탭이 없어요.</span>'
        rows = "".join(
            f"<tr><td>{_e(row['screen'])}</td><td>{_e(row['manage'])}</td><td>{_e(row['use'])}</td></tr>"
            for row in section["features"]
        )
        table = (f'<div class="scroll"><table><thead><tr><th>어디서</th><th>어떻게 관리해요</th><th>이렇게 써요</th></tr></thead><tbody>{rows}</tbody></table></div>'
                 if rows else "")
        parts.append(f'<section class="card"><h2>{_e(section["label"])} <span>{_e(section["area"])}</span></h2>'
                     f'<p class="note">{_e(section["summary"])}</p><div class="tabs">{tabs_html}</div>{table}</section>')
    if guide["issues"]:
        items = []
        for index, row in enumerate(guide["issues"]):
            where = f"탭 {row['tab_index']}" + (f" · {row['tab_name']}" if row.get("tab_name") else "") if row.get("tab_index") else "파일 전체"
            cells = f" · {', '.join(row['cells'])}" if row["cells"] else ""
            retry = f" · 자동 재시도 {row['auto_retries']}/{row['retry_limit']}" if row["auto_retries"] else ""
            prompt = ""
            if row["fix_prompt"]:
                prompt = (f'<div class="prompt"><span class="t">대화창에 붙여 넣을 문장</span><p id="fix-{index}">{_e(row["fix_prompt"])}</p>'
                          f'<button class="copy" type="button" data-target="fix-{index}">복사해요</button></div>')
            items.append(f'<div class="issue {row["severity"]}"><div><span class="status {"warn" if row["severity"] == "block" else "wait" if row["severity"] == "warn" else "calc"}">{_e(row["label"])}</span></div>'
                         f'<div>{_e(row["message"])}</div><div class="meta">{_e(where)}{_e(cells)}{_e(retry)}</div>{prompt}</div>')
        parts.append(f'<section class="card"><h2>확인할 것 <span>자동으로 두 번까지 고치고, 그다음은 총무에게 안내해요</span></h2>{"".join(items)}</section>')
    if guide["next_steps"]:
        steps = "".join(f"<li>{_e(step)}</li>" for step in guide["next_steps"])
        parts.append(f'<section class="card"><h2>다음에 할 일</h2><ol class="steps">{steps}</ol></section>')
    parts.append('</main></div><div class="launcher" aria-hidden="true">왜 이 숫자예요?</div>')
    parts.append("""<script>
document.addEventListener('click', function (event) {
  var button = event.target.closest('.copy');
  if (!button) return;
  var text = document.getElementById(button.dataset.target).textContent;
  var done = function () { button.textContent = '복사했어요'; };
  try { navigator.clipboard.writeText(text).then(done, function () { select(button.dataset.target); }); }
  catch (error) { select(button.dataset.target); }
  function select(id) { var range = document.createRange(); range.selectNodeContents(document.getElementById(id)); var sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range); button.textContent = '선택했어요 · 복사하세요'; }
});
</script>""")
    if standalone:
        parts.append("</body></html>")
    return "\n".join(parts) + "\n"
