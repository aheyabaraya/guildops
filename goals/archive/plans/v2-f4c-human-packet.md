# V2-F4c · 정지점 확인 패킷 (로컬 화면)
상태: 실행(2026-11-27). 근거: `goals/v2-sheet-fidelity.md` §5.2(유일한 정지점: 엑셀을 모두 받은 뒤 최종 매칭 직전 한 번), D72·D75·D80·D81, F4 분류 결과.

## 목표
min이 한 화면에서 길드 하나의 **검사 결과 + 살림·조합·버림 분류**를 보고, 항목을 고치고, 한 번 확인하면 그 길드의 계산 정의가 확정(`calc_runtime confirm`)된다. 확인 전에는 아무것도 적용되지 않는다. 화면은 이 맥 `127.0.0.1`에서만 열린다(실제 탭 이름·머리글이 보이므로 외부 공개·배포 금지).

## 읽지 않는 것 (Grok)
실제 워크북, `var/`, `~/Downloads`, `.env`, 토큰. 테스트는 합성 xlsx와 임시 폴더만. 실제 실행은 감독자.

## 진입점
```
python3 -m product.service.packet build --game G --guild SLUG --db var/calc.sqlite --binding var/triage-G.model.json <xlsx>   # 패킷 JSON 생성
python3 -m product.service.packet serve --guild SLUG [--port 8770]                                                            # 127.0.0.1만 바인드
```
- `build`: 패킷 = `{guild, definition_hash, fidelity:{formula_cells, verified, display_only, blocked, strict_pass}, missing_sheet_refs, binding_hash, items:[…], coverage, money_summary, unresolved:[ids]}`. 항목마다 `{id, type, tab, cells, decision, slot, feature, part, reason, proposed_by, money_chain, money_candidate, headers}`(머리글은 분류 때 쓴 가린 머리글 그대로). 저장 위치 `var/packets/<guild>/<packet_hash>.json`. 값(숫자·이름 데이터 칸)은 넣지 않는다.
- `serve`: 표준 라이브러리 `http.server`, `127.0.0.1` 고정(다른 주소면 시작 거절), 랜덤 일회 토큰을 URL 쿼리에 붙여 출력하고 모든 요청에서 확인(같은 맥 다른 프로세스·브라우저 탭 오용 방지), `POST`는 같은 출처·토큰·`Content-Type: application/json`만.

## 화면 (한 페이지, 375px에서도 읽힘 — D63 정신, 단순 HTML/CSS/바닐라 JS, 외부 CDN 없음)
1. 맨 위 요약: 수식 칸·검증·표시 전용·막힘, 엄격 관문 PASS/FAIL, 없는 탭 참조 수, 항목 수와 살림/조합/버림/미정 개수, 돈 항목 수와 그중 미정 수.
2. **미정 먼저**: 미정 항목 목록(고치지 않으면 확인 버튼이 비활성).
3. **기능별 보기(조합)**: 기능마다 재료를 부분(입력·기준표·계산·결과)별로. 공성·세금·포인트처럼 시트 기준이 그대로 가야 하는 기능(D72)은 "시트 기준 그대로 사용"이 표시된다.
4. **자리별 보기(살림)**, **버림 목록**(이유 코드, 원본 보기에는 남는다는 문구).
5. 항목 줄: 탭·범위, 머리글(최대 5개), 결정·자리/기능·부분 선택 상자(허용 값만, 상수에서 생성), 이유, 제안자(model/rule), 돈 표시. 돈 사슬·후보 항목의 선택 상자에는 "버림"이 없다.
6. 맨 아래 확인: "이 분류로 확정" 버튼 — 미정 0, 돈 항목 버림 0, 서버 쪽 `check_artifact("service_binding")` 통과일 때만 동작. 확인하면 수정본 binding 저장(`var/packets/<guild>/confirmed-<hash>.json`), 수정 기록(항목별 이전→이후, 누가, 언제) 저장, `calc_runtime confirm --hash <definition_hash> --actor <입력한 확인자>` 호출. 화면에 확정 해시 표시.
- 고친 항목은 `proposed_by: human`, 이유 `human_decision`(버림이면 사람만 쓰는 이유 코드 `stale_period`·`scratch`·`human_decision` 중 선택).

## 서버 검증 (화면을 믿지 않는다)
- 모든 `POST /items/<id>`: 허용 값, 돈 항목 버림 금지, 결정별 null 규칙을 서버가 다시 검사(`product.service.triage`의 같은 함수). 위반은 400과 이유 코드.
- `POST /confirm`: 패킷 해시가 서버의 현재 패킷과 같아야 하고(동시 수정 방지), 미정 0·검사 통과·엄격 관문 PASS일 때만. 아니면 409와 이유.
- 확인 후 같은 패킷 재확인은 거절(이미 확정).

## 완료 조건 (나쁜 경우를 실패시키는 테스트, 진입점 호출 — 서버를 실제로 띄우고 HTTP로 부른다)
- `test_packet_has_no_values` — 합성 데이터 표지 문자열이 패킷·HTML에 없다(머리글은 가린 것만).
- `test_serve_refuses_non_loopback`, `test_requests_without_token_rejected`.
- `test_money_item_cannot_be_discarded_via_post`.
- `test_confirm_blocked_while_unresolved`, `test_confirm_blocked_when_strict_fail`.
- `test_confirm_writes_binding_log_and_calls_runtime_confirm` — 확인 뒤 `calc_runtime verify` PASS, 정의 `confirmed_by` 기록, 수정 기록 파일에 이전→이후.
- `test_confirm_rejects_stale_packet_hash`, `test_second_confirm_rejected`.
- `test_html_375px_has_no_horizontal_overflow_markers` — 고정 폭 요소 없음(정적 검사: `width:` px 고정 금지, `overflow-x` 테이블 래퍼).
- `test_allowed_values_come_from_constants` — 선택 상자 값 = `product/service/triage.py` 상수.
통과 명령: 앞 단계 전체 + `python3 -m unittest product.service.test_packet`.

## 금지
실제 워크북·`var/` 읽기(테스트 임시 폴더 제외), 외부 네트워크·CDN, `0.0.0.0` 바인드, 배포·Artifact·공개 페이지, 값(숫자·이름 데이터) 표시, 문서 수정, `VERSION`·계약·`product/face/`·`examples/adapters/` 수정, 커밋·푸시.
