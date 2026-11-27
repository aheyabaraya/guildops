# UI-04 · 내 현황·모바일 홈
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`. 화면 36개와 Python 테스트 50개 확인.

- 선행: UI-03 · [App Shell·네비게이션](ui-03-app-shell.md)
- 다음: UI-05 · [길드관리·원본 보기](ui-05-guild-roster.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R03,R05,R08,R17 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
내 현황·모바일 홈을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/home/view.js, product/face/app/globals.css, 공통 컴포넌트. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 기존 4개 지표를 보존하되 은행 잔액과 기간 내 확정 분배를 하나의 강조 카드에, 참여 횟수·진행 중 입찰을 두 개 보조 카드로 배치(2:1:1). 전투력은 값/측정 정보가 있을 때만 보조 영역.
2. 12-column 그리드: 참여 기록 7/12, 아이템·입찰 5/12, 은행 내역 full width. 우선 노출은 내 잔액→기간 내 몫→입찰→참여→최근 거래. 모바일 한 열, 두 보조 지표만 2열.
3. 진행 중 입찰 CTA는 실제 입찰 진입점과 연결. 참여 상태와 금액은 서버 값만 렌더. 기간 합과 잔액(시점) 라벨을 명확하게 구분. 미반영 금액을 구성원에게 주지 않는다.
4. 그래프는 기존 확정 시계열이 없으므로 생략. 증감 비교 데이터 없으면 변화율/가짜 트렌드 금지. 빈 값은 '아직 연결 전' 또는 실제 빈 상태. 은행·홈 응답의 데이터 분리 보존.

## 완료 조건 (DoD)
- `test_member_home_has_status_and_no_forms`, `test_period_switch_keeps_posted_chip_and_filters_rows`, `test_home_and_bank_do_not_share_lists` 통과.
- 신규 `test_ui_home_missing_value_not_zero_and_no_draft` 및 375px 스크린샷. 카드 숫자는 기존 payload와 정확히 일치.
- 합성 데모 role별 동일 기본 홈, 권한별 기능은 별도 nav.

## 인계 산출물
홈 데스크톱/모바일 before-after, metric mapping. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 기존 브라우저 합성 기준은 7일 내 은행 120, 기간 내 몫 33, 참여 2회, 입찰 1건이다. `#combat`의 누락 표시는 기존 진입점 검증에서 읽으므로 작은 설명 영역에 유지한다. 잔액과 몫은 통합 카드 안에 둔다. 기존 행의 질문 동작과 셸의 기존 입찰 진입 링크를 재사용한다. 사용자가 기능 보존을 요청했으므로 새로운 서버 기능은 추가하지 않는다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- 구현은 `HomeArea`와 홈 전용 CSS가 중심이다. `GuildFace`에서 기존 `guild`·`state`를 내려줘 `faceHref` 입찰 링크가 현재 기간을 유지하도록 한다. 예시 구조는 `#my-chips > .home-balance + .home-participation + .home-bids`, `.home-activity > 최근 참여 + 아이템·입찰 + 은행 내역`이다. 은행 내역은 전체 폭과 별도 제목을 사용한다. 스펙에서 말한 다른 영역 화면은 손대지 않는다.
- 브라우저 캡처와 Next 빌드·테스트는 감독자가 맡는다. 반복 전체 테스트/문서 작성에 시간을 쓰지 않고 이 단계의 화면 및 새 회귀 단언만 수정한다. 기존 경로와 금액/서버 제어는 유지한다.
