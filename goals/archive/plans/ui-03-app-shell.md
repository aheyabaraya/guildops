# UI-03 · App Shell·네비게이션
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`. 합성 캡처 42개, Python 테스트 49개, Chrome 탐색 검증 통과.

- 선행: UI-02 · [디자인 토큰·공통 컴포넌트](ui-02-design-system.md)
- 다음: UI-04 · [내 현황·모바일 홈](ui-04-home-dashboard.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R01,R02,R16,R08 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
App Shell·네비게이션을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/shell/view.js, AreaNav, PeriodNav, InviteForm, product/face/app/globals.css, product/face/lib/query.js (read-only 기본). 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. App shell: 224px nav, 52–56px location bar, 별도 view bar. 데스크톱 nav에는 길드 identity, WORKSPACE 4개, 권한별 운영 메뉴, 하단 캐릭터·역할. 현재 실제 값만 표시.
2. 기존 `faceHref`/`linkState`/`PeriodNav` 유지. 기간 1d/7d/30d 기본 7d, 실제 range 표기 유지. 전환 가능 근거 없으면 switcher처럼 보이는 가짜 dropdown 금지. 검색도 실제로 연결할 화면에만 배치.
3. 모바일 4개 하단 탭(내 현황/길드/은행/메모), 총무/승인자 추가 메뉴는 상단 접근 가능한 메뉴. 64px 접힌 nav는 P1: 키보드/툴팁/상태 보존 가능할 때만.
4. notice/gaps/emptyFrame 및 operator InviteForm을 기존대로 연결. ChatLauncher는 기존 동작을 보존하며 UI-10에서 정리. sticky 헤더·footer가 콘텐츠를 가리지 않도록 safe-area 적용.

## 완료 조건 (DoD)
- `test_member_any_area_period_hides_operator_forms`, `test_home_and_bank_do_not_share_lists`, `test_security_headers_and_period_prefetch` 통과.
- 신규 `test_ui_shell_navigation_preserves_period_and_role`: 탭, 브라우저 back, 권한 없는 URL, 375px 탭 및 포커스.
- 가짜 검색/가짜 전환/생성 버튼 없음. 운영 메뉴를 숨겨도 서버 권한 검사는 그대로.

## 인계 산출물
shell before/after, route matrix 업데이트, 반응형 검사. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 기준선은 `#area-nav`, `#topbar`, `#period`, `#range`와 `data-nav`를 사용한다. 기존 링크와 역할별 추가 메뉴, 나가기 및 초대 폼을 유지한다. 모바일 질문 버튼은 새 safe-area 탭 위에 위치하도록 공통 CSS만 조정한다. 현재 영역 제목을 텍스트로 두고 실제 링크만 상호작용하도록 한다. JSX의 동일 링크가 두 군데 있는 경우 하나만 키보드로 접근 가능한 레이아웃인지 확인한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- UI-02가 통과했다. 현재 토큰을 사용한다. 375px에서 채팅을 하단 탭 위로 올리고 운영 메뉴에는 펼쳐지는 실제 링크를 둔다. 데스크톱 작업 네비 224px, 모바일 하단 네 탭 최소 44px. CSS 파일과 셸 JSX의 최소 변경이 이 단계의 목표다. 기존 페이지 제목과 `#period`/`#range` 테스트를 그대로 유지하고 권한 테스트와 이름이 있는 네비게이션 검사를 추가한다. 브라우저 캡처와 Next 빌드·테스트는 감독자가 수행하므로 로컬 서버를 띄우거나 의존성을 설치하지 않는다. 이 단계에서 문서 갱신은 감독자에게 맡긴다.
