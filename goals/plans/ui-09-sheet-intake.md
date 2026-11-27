# UI-09 · 시트 가져오기·AX 매핑
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-08 · [AI 보탐 기록·전투력 워크스페이스](ui-08-ai-raid-and-power.md)
- 다음: UI-10 · [입찰·승인·AI 보조 패널](ui-10-bid-approval-assistant.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R07,R11,R18,R04 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
시트 가져오기·AX 매핑을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/intake/view.js 및 실제 intake child, 공통 StepIndicator/표; product/service/ 및 계약 읽기 전용. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 파일 업로드 → 시트 목록 → 영역 배치 확인 → 완료의 단계. 기존 route/action을 그대로 사용하며 현재 UI가 제공하는 단계만 연결.
2. 표는 원본 시트 이름 → 제안 영역 선택 → 상태/근거. 허용 대상 4개(길드관리/은행관리/기타메모/원본 보기) 유지. 자리 없는 탭 수 표시. 0이 아니면 완료 금지(실제 서버가 강제하는 조건과 동일).
3. 원본 보존 안내를 상단·확인에 고정. Flatfile의 unmapped discard 동작은 가져오지 않는다. 필드 매핑은 현재 contract/응답에 있는 정보만; 존재하지 않는 AI 신뢰 점수, 완료된 매핑, 신규 schema 자동 생성 금지.
4. '기본 틀로 시작해요'는 현재 action만 연결; 신규 기능이면 gap. 파일 유효성/지원하지 않는 형식/중복/부분실패를 기존 에러와 대응. 모바일 목록형, 선택 버튼은 터치 접근 가능.
5. 실제 워크북은 읽지 않음. synthetic 파일만 사용; 기존 원본 보관/변환 구조 및 계약 유지.

## 완료 조건 (DoD)
- `test_operator_convert_loads_a_matching_workbook_without_names`, `test_unconnected_operator_sees_connect_not_tonight`, `test_member_operator_posts_are_forbidden`, `python3 check/check_mapping_proposal.py` 통과.
- 신규 `test_ui_unplaced_sheet_cannot_complete`, `test_ui_import_preserves_source_and_denies_member` — 실제 진입점 검증; 기능이 아직 없으면 미구현으로 기록하고 실제 성공으로 표기 금지.
- 0/1/복수 누락, unsupported file, 연결 전, 완료 상태 표시.

## 인계 산출물
시트 배치 전후·상태 매트릭스, 원본 보존 검증. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 시트 없을 때 업로드를 중심으로 보여주고 업로드 뒤 현재 분류·미배치에 따라 목록을 보여 준다. 기존 onUpload/onPlace/onCommit/onRoster/onTemplate과 그 검증 경계를 유지한다. 파일 원본, 모델 매핑 정보 검증은 변경 금지. 진행 상태는 기존 state만으로 표현한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- 화면은 `product/face/components/IntakeScreen.js`와 같은 이름의 CSS 모듈이 주 진입점이다. 업로드 전에는 파일 입력이 첫 동작이고, 계산 역할 분류 설명이 있더라도 빈 목록을 반복하지 않는다. 기존 진입점 검사가 쓰는 `calc-used`, `calc-result`, `calc-unused`, `unplaced-count`, `intake-commit`, `intake-template` 및 S8 안내 문구를 유지한다.
- 새 UI 상태는 기존 `preview`, `unplacedCount`, `busy`, `notice`로만 도출한다. 새 API, 클라이언트 파일 전처리, 모델 호출은 추가하지 않는다. 이번 단계 JSX·CSS와 필요한 단언만 변경하고 종료한다. 테스트·브라우저·문서는 감독자가 맡는다.
- 선행 UI-08의 표현 검증 보완으로 `product/face/features/staff/view.js`의 두 StepIndicator의 `current`를 `0`으로 고정한다. 보탐 초안과 이전 전투력 스냅샷이 현재 업로드 단계의 완료를 의미하지 않는다. 두 줄 외 보탐 코드는 그대로 둔다.
