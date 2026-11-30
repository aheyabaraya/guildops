# UI-06 · 은행관리·정산 상세
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-05 · [길드관리·원본 보기](ui-05-guild-roster.md)
- 다음: UI-07 · [기타메모·길드 규칙·입장](ui-07-memo-and-rules.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R05,R04,R06,R08,R19 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
은행관리·정산 상세을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/bank/view.js, product/face/app/globals.css, 공통 DataTable/DetailPanel. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 은행 잔액·길드 잔여·기간 확정 반영 합을 구분. 기간 라벨과 단위는 데이터 출처에 맞춤. 합산/재계산은 금지.
2. 탭 `split/sales/ledger/support/checks/warehouse` 유지. 게임별 탭 제한 유지. 필터/정렬은 현재 허용된 데이터 내에서만. 표는 상태·날짜·항목·금액·근거 순서로 설계하되 기존 필드를 누락하지 않는다.
3. 행 선택 상세 drawer: 해당 응답에 제공된 참여자/분배 방식/낙찰 규칙/개인 몫/길드 잔여/승인 이력. 존재하지 않는 값은 누락 표기. 계산됨·승인 대기·반영됨 명확 분리, 멤버 미승인 금액 미노출.
4. 검산 상단 '검산은 원장이 아니에요' 고정. 정정은 원래 기록 유지, 기존 action 있으면 그대로. graph는 확정 시계열 있을 때만; 기본 제외.

## 완료 조건 (DoD)
- `test_bank_tabs_and_check_copy`, `test_home_and_bank_do_not_share_lists`, `test_live_frame_maps_areas_and_keeps_checks_off_the_ledger` 통과.
- 신규 `test_ui_bank_pending_amount_not_in_member_response`, `test_ui_bank_check_not_ledger`; 직접 URL/역할 테스트 포함.
- 상태별 숫자와 서버 응답 일치, 계산·검산·원장 데이터 혼합 없음.

## 인계 산출물
은행 탭/상세 캡처, 권한별 표시 목록. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 은행 응답에 현재 잔액이나 확정 합계가 없으면 화면에서 합계나 잔액을 만들어 내지 않는다. 기존 탭 payload만 사용한다. 상세는 현재 응답에서 이미 보이는 필드로 한정하며 member의 미반영 금액이나 미승인 줄을 props에 전달하지 않는다. `#bank-table`, `#ledger`, `#checks`와 검산 설명을 유지한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- 실제 `data.totals`에는 `guild_bank_minor`, `remainder_minor`, `posted_in_range_minor`가 있다. 이 세 값을 각각 현재 잔액, 길드 잔여, 기간 확정 분배 라벨로 쓰며 새 합계는 만들지 않는다. 선택 상세에 넘길 값은 기존 화면의 날짜·항목·상태와 이미 승인돼 표시되는 금액, 제공된 분배 방식·근거만 명시적으로 고른다. 현재 표는 승인 전 금액을 모든 역할에서 가리므로 그대로 유지한다.
- 기존 sales 탭의 안내는 실제 판매·입찰 진입 링크를 추가하는 경우에만 현행 링크로 갱신한다. 권한·입찰·원장 진입점은 수정하지 않는다. 새 서버 필터·레이아웃 라이브러리 없이 단계 작업만 끝낸다. 테스트·브라우저·문서는 감독자가 맡는다.
