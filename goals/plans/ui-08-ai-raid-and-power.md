# UI-08 · AI 보탐 기록·전투력 워크스페이스
상태: 로컬 검증 통과. 기존 서버 확인 화면 유지. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-07 · [기타메모·길드 규칙·입장](ui-07-memo-and-rules.md)
- 다음: UI-09 · [시트 가져오기·AX 매핑](ui-09-sheet-intake.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R06,R12,R10,R22 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
AI 보탐 기록·전투력 워크스페이스을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/staff/view.js, 관련 screenshot UI 컴포넌트, product/face/app/globals.css; product/face/lib/screenshot/ 읽기 전용. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 기존 단계: 스샷 올리기 → AI 추출 확인 → 등급/내판가/분배 설정 → 결과 확인. 보탐/전투력은 동일 EvidencePanel 패턴. 실제 양식/action/id를 baseline에서 매핑 후 보존.
2. desktop 업로드 후 확인 5:7 분할, 원본(해당 브라우저 세션에서만)과 추출 행. sure/unsure/unresolved 텍스트, 불확실 행 강조, 행별 수정/확인. 좌표 계약이 없으므로 bounding box 연결·정확한 크롭 흉내 금지.
3. 이미지 미리보기가 기존 입력 수명과 호환될 때만 browser object URL을 만들고 교체/확인/실패/unmount 시 revoke. 서버 임시 파일 저장 기간 연장 금지; redirect 이후 원본 복원 금지. 이미지 없는 경우 추출 텍스트 근거만 표시.
4. 분배 설정·예상 결과는 현재 서버/계산기 값만 표시. 미지원 자연어 명령바·새 분석 호출·AI 승인 금지. 처리 대기/오류/중복 제출/파일 오류에 기존 동작 맞춤; 375px에서는 단계별 세로.
5. 배포 screenshot backend off, API 크레딧은 별도 기능 검증. fixture와 승인된 합성 이미지로 테스트하며 실데이터 사용 금지.

## 완료 조건 (DoD)
- `test_operator_raid_records_attendance_and_shows_draft_preview`, `test_operator_screenshot_read_and_confirm`, `test_operator_combat_power_confirm_inserts_snapshots`, `test_screenshot_pdf_is_rejected_before_read`, `test_member_screenshot_post_is_refused` 통과.
- 신규 `test_ui_screenshot_unresolved_blocks_confirm_if_required`, `test_ui_screenshot_preview_disposed`, `test_ui_no_draft_for_member` (기존 계약에 맞게). 
- 확실/불확실/모르는 캐릭터/업로드 실패/수정/확인/전투력 미연결 상태 캡처. `no-store` 및 이미지 저장 금지 유지.

## 인계 산출물
AI 입력/검토 흐름 캡처, 오류/근거 매트릭스. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 사진을 읽는 기존 visual renderer 및 수동 입력을 실제 상태 그대로 배치한다. type/name/method/target, 등급 후보·가격, 파일 입력 접근 경로는 유지한다. 단계를 임의로 완료시키거나 이미지나 위치를 합성하지 않는다. 기존 보탐 초안과 전투력 스냅샷만 표시한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- 기존 `ScreenshotDrop` 폼은 현재 서버 POST 뒤 별도 확인 화면으로 이동한다. 업로드 전만 브라우저 선택 미리보기를 줄 수 있다. 이미지가 없는 확인 상태는 기존 출력의 원문 줄과 불확실 표시를 그대로 사용한다. 미리보기는 읽기 모델 또는 저장을 추가할 이유가 아니다. 현재 단계 이름은 실제 버튼·서버 응답과 맞춘다.
- `product/face/lib/screenshot/`은 읽기 전용이다. 보탐 작성, 수동 입력, 전투력 스냅샷 및 업로드 컴포넌트의 표현 계층·새 단언만 수정하고 종료한다. 로컬 서버, 의존성 설치, 테스트·브라우저·문서는 감독자가 맡는다.
