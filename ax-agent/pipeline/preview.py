"""HTML previews of one run, in the face's look, for showing how ax-agent works (synthetic runs only).

Three pages from a run folder: the step progress (`preview_steps.html`), the bundle classification
(`preview_bundles.html`) and the distribution policy as an operator would see it (`preview_policy.html`). The
operator guide already has its own page (`operator_guide.html`). The platform draws the real screens; these
pages show the same data. Tenant data stays in the run folder: do not capture a real guild's pages.
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.guide import FACE_CSS, _e

NODE_LABEL = {
    "frame": ("접수", "파일 해시, 이전과 같은지"),
    "evidence": ("전수 조사", "탭·칸·수식 개수"),
    "findings": ("검사", "엔진 재계산 = 시트 저장값, 없는 탭"),
    "options": ("계산 정의", "구조만 저장"),
    "structure": ("분류", "묶음 셋 병렬 · AI"),
    "human_packet": ("검토", "미정 항목 · AI 검토"),
    "implement": ("서비스 계획", "쓰는 것만 증명 뒤 저장"),
    "judge_result": ("판정", "사슬 검사"),
    "handoff": ("인계", "오류 줄 · 운영 안내서"),
}
BUNDLE_LABEL = {"members": ("길드원·참여 기록", "길드관리"), "bank": ("은행", "은행관리"), "other": ("기타", "기타메모")}
METHOD_LABEL = {"equal_split": "엔빵", "combat_power": "전투력", "sheet_formula": "시트 공식", "custom": "기타(비율)"}
ROLE_LABEL = {"participation": "참여 비율", "power": "전투력 비율", "other": "기타", "unknown": "이름 없음"}
EXTRA_CSS = """
.steps2{display:grid;gap:8px;margin:0;padding:0;list-style:none}
.step{display:grid;grid-template-columns:28px 1fr auto;gap:10px;align-items:center;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);padding:10px 12px}
.step .dot{width:22px;height:22px;border-radius:50%;background:var(--ok-soft);color:var(--ok-ink);display:grid;place-items:center;font-size:12px;font-weight:700}
.step.model{border-color:var(--accent)}
.step .t{font-weight:600}.step .d{color:var(--muted);font-size:12.5px}.step .s{font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}
.cols3{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}
.ratio{display:grid;gap:6px;padding:10px 0;border-top:1px solid var(--line)}
.ratio:first-of-type{border-top:0}
.ratio .row{display:flex;justify-content:space-between;gap:8px;align-items:baseline}
.bar{height:10px;border-radius:99px;background:var(--surface2);overflow:hidden}.bar i{display:block;height:100%;background:var(--accent)}
.val{font-variant-numeric:tabular-nums;font-weight:600;font-size:18px}
.seg{display:flex;gap:6px;flex-wrap:wrap}.seg span{border:1px solid var(--line);border-radius:var(--r-ctl);padding:6px 12px;background:var(--surface)}
.seg span.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent-ink);font-weight:600}
.lock{color:var(--muted);font-size:12.5px}
"""


def _page(title: str, active: str, body: str) -> str:
    return (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_e(title)}</title><style>{FACE_CSS}{EXTRA_CSS}</style></head><body>"
        '<div class="topbar"><div class="left"><span class="pill">길드 <b>예시길드</b></span><span class="pill">합성 시트</span></div>'
        '<div class="right"><span class="pill">역할 <b>총무</b></span></div></div>'
        '<div class="layout"><nav class="side" aria-label="영역"><a href="#">내 현황</a><a href="#">길드관리</a><a href="#">은행관리</a><a href="#">기타메모</a>'
        f'<div class="group">총무</div><a href="#">보탐 기록</a><a class="{"on" if active == "sheet" else ""}" href="#">시트 넣기</a>'
        f'<a class="{"on" if active == "policy" else ""}" href="#">분배 비율</a></nav><main>{body}</main></div></body></html>\n'
    )


def render_steps(run: dict) -> str:
    cost = run.get("cost") or {}
    model_nodes = {"findings", "structure", "human_packet"}
    items = []
    for row in run.get("node_log") or []:
        label, note = NODE_LABEL.get(row["node"], (row["node"], ""))
        cls = "step model" if row["node"] in model_nodes else "step"
        mark = "✓" if row.get("ok") else "!"
        items.append(
            f'<li class="{cls}"><span class="dot">{mark}</span><div><div class="t">{_e(row["node"])} · {_e(label)}</div><div class="d">{_e(note)}</div></div>'
            f'<span class="s">{row.get("seconds", 0)}초</span></li>'
        )
    plan = run.get("plan") or {}
    before, after = plan.get("before") or {}, plan.get("after") or {}
    status = {"confirmed": ("ok", "확정됨"), "needs_review": ("wait", "확인할 것 있음"), "failed": ("warn", "멈춤")}.get(run.get("status"), ("wait", str(run.get("status"))))
    chips = (
        f'<div class="chips"><div class="chip"><span class="k">상태</span><span class="v">{_e(status[1])}</span></div>'
        f'<div class="chip"><span class="k">모델 호출</span><span class="v">{cost.get("calls", 0)}번</span></div>'
        f'<div class="chip"><span class="k">입력 칸 (시트 → 저장)</span><span class="v">{before.get("inputs", 0):,} → {after.get("inputs", 0):,}</span></div>'
        f'<div class="chip"><span class="k">증명</span><span class="v">{"차이 0" if plan.get("proof") else "—"}</span></div></div>'
    )
    head = f'<div class="head"><h1>시트 분석 진행 <span class="status {status[0]}">{_e(status[1])}</span></h1><p>아홉 단계를 한 번에 돌아요. 파란 테두리가 AI가 판단하는 단계예요.</p></div>'
    return _page("시트 분석 진행", "sheet", head + chips + f'<ul class="steps2">{"".join(items)}</ul>')


def render_bundles(bundles_doc: dict) -> str:
    cols = []
    for key in ("members", "bank", "other"):
        label, area = BUNDLE_LABEL[key]
        tabs = [t for t in bundles_doc.get("tabs") or [] if t.get("final") == key]
        chips = "".join(
            f'<span class="tabchip{" dashed" if t.get("changed") else ""}"><span class="n">{_e(t.get("tab_index"))}</span>{_e(t.get("name"))}</span>' for t in tabs
        ) or '<span class="note">들어온 탭이 없어요.</span>'
        cols.append(f'<section class="card"><h2>{_e(label)} <span>{_e(area)} · {len(tabs)}개</span></h2><div class="tabs">{chips}</div></section>')
    moved = sum(1 for t in bundles_doc.get("tabs") or [] if t.get("changed"))
    head = (
        '<div class="head"><h1>탭 분류 결과 <span class="status ok">묶음 3개</span></h1>'
        f'<p>탭을 읽어 길드관리·은행관리·기타메모로 나눴어요. 규칙이 먼저 나누고 AI가 묶음마다 확인해요. 점선은 AI가 규칙의 첫 묶음을 바꾼 탭({moved}개)이에요.</p></div>'
    )
    return _page("탭 분류 결과", "sheet", head + f'<div class="cols3">{"".join(cols)}</div>')


def render_policy(policy: dict) -> str:
    method = policy.get("method")
    seg = "".join(f'<span class="{"on" if key == method else ""}">{label}</span>' for key, label in METHOD_LABEL.items())
    rows = []
    for ratio in policy.get("ratios") or []:
        src = ratio.get("source") or {}
        if ratio.get("adjustable"):
            where = f'시트 {src.get("cell")} 칸' if src.get("kind") == "input_cell" else "기본값"
            rows.append(
                f'<div class="ratio"><div class="row"><span>{_e(ROLE_LABEL.get(ratio.get("role"), "기타"))}'
                f' <span class="lock">{_e(ratio.get("label") or "")} · {_e(where)}</span></span><span class="val">{ratio["pct"]:g}%</span></div>'
                f'<div class="bar"><i style="width:{max(0, min(100, ratio["pct"]))}%"></i></div></div>'
            )
        else:
            rows.append(
                f'<div class="ratio"><div class="row"><span>공식 안의 숫자 <span class="lock">{_e(src.get("cell"))} 칸 · 시트 수식에 적힌 값 {ratio["value"]:g}</span></span>'
                '<span class="status calc">조정 전 승인 필요</span></div></div>'
            )
    conflict = ""
    for c in policy.get("text_conflicts") or []:
        pcts = " / ".join(str(n) for n in c["text_pct"])
        conflict += (
            f'<div class="issue info"><div><span class="status calc">참고</span> 시트 {_e(c["text_cell"]["cell"])} 칸의 글은 {_e(pcts)}라고 적혀 있지만, '
            "계산이 읽는 입력 칸 값을 따랐어요.</div></div>"
        )
    proof = policy.get("proof") or {}
    proof_line = (
        f'<span class="status ok">시트와 차이 0 · 비율 {proof.get("ratios_checked", 0)}개 확인</span>' if proof.get("pass") else '<span class="status wait">기본 템플릿</span>'
    )
    excluded = "공성 · 포인트 · 세금"
    body = (
        '<div class="head"><h1>분배 비율 <span class="status wait">초안</span></h1>'
        "<p>길드마다 나누는 비율이 달라요. 시트가 있으면 시트의 비율 칸을 그대로 가져오고, 바꾸면 그 칸이 바뀌어 다시 계산돼요. 다른 승인자가 반영해야 은행 숫자에 들어가요.</p></div>"
        f'<section class="card"><h2>분배 방식 <span>보탐마다 바꿀 수 있어요</span></h2><div class="seg">{seg}</div>{proof_line}</section>'
        f'<section class="card"><h2>비율 <span>합 100%</span></h2>{"".join(rows) or "<p class=note>이 시트에는 비율 칸이 없어요.</p>"}'
        '<p class="lock">나누어 떨어지지 않는 잔여는 한 사람에게 몰아주지 않고 길드 잔여로 둬요.</p></section>'
        f'{conflict}<section class="card"><h2>바꿀 수 없는 것</h2><p class="note">{excluded}은 시트 기준 그대로예요. 서비스 규칙으로 바꾸지 않아요.</p></section>'
    )
    return _page("분배 비율", "policy", body)


def build(run_dir: Path, out_dir: Path | None = None) -> dict[str, Path]:
    run_dir = Path(run_dir)
    out_dir = Path(out_dir) if out_dir else run_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    files = {}
    pages = {"preview_steps.html": render_steps(run)}
    if (run_dir / "bundles.json").is_file():
        pages["preview_bundles.html"] = render_bundles(json.loads((run_dir / "bundles.json").read_text(encoding="utf-8")))
    if (run_dir / "distribution_policy.json").is_file():
        pages["preview_policy.html"] = render_policy(json.loads((run_dir / "distribution_policy.json").read_text(encoding="utf-8")))
    for name, html in pages.items():
        path = out_dir / name
        path.write_text(html, encoding="utf-8")
        files[name] = path
    return files
