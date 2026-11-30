# UI-05 · 길드관리·원본 보기
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`. 합성 캡처 30개, Python 53개, JavaScript 102개.

- 선행: UI-04 · [내 현황·모바일 홈](ui-04-home-dashboard.md)
- 다음: UI-06 · [은행관리·정산 상세](ui-06-bank-ledger.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R04,R01,R09,R17 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
길드관리·원본 보기을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/guild/view.js, product/face/app/globals.css, 공통 DataTable/DetailPanel. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 명단/참여 기록/기여/원본 보기 탭 유지. 명단 상단 검색(현재 응답 범위의 검색임을 명시), 클래스 필터(필드 있는 경우), 기존 투력순/참여율순 링크 유지. 새 서버 검색은 범위 아님.
2. 표: 캐릭터·클래스/역할, 전투력(측정 시각), 기간 참여율(텍스트 + 선택적 bar), 부캐 표시. 미확정 값은 0이나 불참으로 변환 금지. 헤더·수치 우측 정렬.
3. 레코드 선택 시 400–480px detail drawer, 현재 제공 필드만. 기록 없는 이력은 '아직 연결 전'. 이미지 원본은 저장하지 않으므로 과거 스크린샷 재표시 금지, 확인된 text/시각/출처만. 기존 부캐 확인 기능 없으면 UI 추가 금지.
4. 원본 보기: 탭 목록 + 읽기 전용 grid. 시트 이름/셀 출처는 허용된 응답에서만. 모바일 명단은 핵심 3개 필드, 나머지는 상세; 원본 grid만 내부 수평 스크롤.

## 완료 조건 (DoD)
- `test_guild_tabs_sort_and_missing_combat`, `test_other_guild_has_no_zeus_amounts` 통과.
- 신규 `test_ui_roster_filter_does_not_change_values`, `test_ui_source_is_read_only`; keyboard drawer Escape/return focus.
- 다른 길드나 운영 전용 필드를 client props에 넣지 않는다.

## 인계 산출물
명단/상세/원본 비교 캡처, 필드 availability 목록. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 전체 명단에서 읽은 현재 값으로만 클라이언트 탐색한다. 기존 sort 입력과 SSR 순서 테스트를 보존한다. 범위 내 검색이 기존 값에만 작동하고 빈 입력 시 전체 명단을 되돌리도록 한다. 상세를 추가한다면 이미 같은 화면에서 공개한 명단 행의 필드만 쓰고 닫기·Escape·초점 복귀를 제공한다. 원본 UI는 편집 동작 없이 탭과 셀 근거를 유지한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- 구현은 `RosterSort.js`, `GuildArea`, `SourceTabs`와 필요한 공통 CSS를 우선한다. 현재 명단 필드는 ID·이름·클래스·전투력·참석 분자/분모다. 근거 날짜나 기록이 없는 경우 표시값을 만들지 않는다. 원본 보기의 기존 GET `view=source`/`view=tab`과 역할별 권한을 그대로 둔다.
- 브라우저 캡처와 Next 빌드·테스트는 감독자가 수행한다. 이 단계의 화면, 회귀 단언만 구현하고 종료한다. 서버 기동, 의존성 설치, 문서 갱신은 맡기지 않는다.
- 간단한 구현 예시는 기존 client RosterTable에서 `query`/`selectedClass` 상태를 쓰고 `ordered.filter()`를 적용한 뒤, 이름 버튼으로 `<dialog>`를 `showModal()`하는 것이다. 실제 접근 가능한 이름, 기본 Escape, 닫기 버튼과 호출 버튼 포커스 복귀를 준다. 네이티브 details/dialog을 활용하고 새 패키지나 공통 프레임워크를 만들 필요가 없다.
- 기존 테스트에서 `c-alpha` 전투력은 입력 뒤 채워지므로 새 테스트에서 최초값을 가정하지 않는다. 순수 화면 tests는 현재 제공 범위·권한에 집중한다. 감독자는 Chrome에서 실제 검색·정렬·상세·원본 보기를 확인한다.
