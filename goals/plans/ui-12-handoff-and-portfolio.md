# UI-12 · 최종 검수·인계·포트폴리오
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-11 · [반응형·접근성·보안 회귀](ui-11-responsive-and-regression.md)
- 다음: 종료 · master gate 확인
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: 전체 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
최종 검수·인계·포트폴리오을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
goals/ 및 위키 문서, wiki/sources/docs/ (변경 사실만), 로컬 artifact outputs. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 같은 합성 데이터·동일 viewport의 before/after 4대 화면: 내 현황, 길드관리, 은행관리, 보탐, 시트 가져오기(총 5개 권장). mobile 홈 추가. 실제 구현된 상태만 캡처.
2. 사용자/검증자 확인용 `release-review.md`: 변경 파일, 테스트 명령·출력, 캡처 인덱스, 기능 gap, 접근성 결과, 실제 모델 검증 미실시 여부. 측정하지 않은 절감률/성능/사용자 수 금지.
3. UI 신규 채택 사항은 기존 v0.7 본문을 덮지 않고 별도 화면 추가본/결정 기록으로 적는다. 기존 D66의 미채택 후보를 채택했다고 소급 수정 금지. 계획 번호는 기존 13–21과 분리 UI-01~12.
4. `AGENTS.md`의 PR 문서 규칙 수행. `NEXT.md`에는 실제 남은 작업만, `STATUS.md` 실제 결과만, CHANGELOG/wiki/status/decisions/versions + 기능 문서 세 개 업데이트. VERSION/계약은 UI-only라 그대로; 변경 필요하면 별도 승인.
5. 포트폴리오 산출물은 로컬 artifact로만 전달(실제 데이터 없음). repo commit/push/merge/deploy는 자동 실행하지 않는다. 사용자가 따로 승인할 때만. 완료 플랜은 검증 후 archive 정책에 따라 이동.

## 완료 조건 (DoD)
- `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`, `python3 -m unittest product.service.test_next_face`, `cd face && npm run build` 성공 확인.
- 최종 시각/기능/보안 gate 서명; UI 완료≠서비스 출시. `NEXT.md`의 API credits, 게임 프로필, 실제 워크북, SQL 21a, Discord backlog 유지.
- 인계: 다음 세션에서 README와 QA 증빙만으로 재현 가능.

## 인계 산출물
release-review.md, portfolio-capture-index.md, 최종 변경 제안 및 로컬 증빙. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.
