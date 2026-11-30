# UI-11 · 반응형·접근성·보안 회귀
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-10 · [입찰·승인·AI 보조 패널](../archive/plans/ui-10-bid-approval-assistant.md)
- 다음: UI-12 · [최종 검수·인계·포트폴리오](ui-12-handoff-and-portfolio.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R08,R01,R16 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
반응형·접근성·보안 회귀을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/ 전반 표현 계층, 실제 test files; DB/auth/engine 수정 금지. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 375×812 / 390×844 / 768×1024 / 1024×768 / 1440×900에서 3역할과 주요 화면 라이트/다크 검사. viewport overflow, sticky, tab, drawer, safe-area, 200% zoom, keyboard-only, reduced motion.
2. 빈/오류/로딩/disabled/미권한/긴 캐릭터 이름/큰 금액/누락 전투력/빈 시트/중복 요청 상태. 내부 표만 가로 스크롤 허용; body overflow hidden으로 버그 숨기지 않음.
3. 새 색상의 대비 측정, 명확한 focus, aria-current 및 label, live region(필요할 때), 에러와 input 연결, 버튼/링크 semantics. 기존 ID/action hooks 유지.
4. 모든 기존 테스트와 새 UI 테스트 실행. 실제 browser fixture를 호출하며 assertion을 약화하지 않는다. API/HTML 응답 payload 권한 및 이전 값과 비교. baseline 성능은 같은 fixture/환경에서 비교하고 불필요한 추가 fetch 금지.
5. blocker는 해결하거나 명시적으로 `blocked` 처리. 원격 DB/실서비스/Vercel 검증은 이 단계에서 수행하지 않는다.

## 완료 조건 (DoD)
- 아래 공통 회귀 명령 전체 성공 또는 baseline 실패와 차이 문서화; 새로운 fail/권한 노출은 절대 승인 불가.
- `test_admin_usage_is_404_without_session_or_guild_role`, `test_admin_usage_html_has_no_prompt_image_result`, `test_admin_usage_css_has_mobile_fold` 유지. 관리자 usage 화면은 공통 스타일만 정리.
- 375px body scrollWidth ≤ viewport(실제 측정), 색 대비 pass, 키보드 탐색 및 모든 핵심 CTA 실제 연결.

## 인계 산출물
QA-matrix.md, accessibility-results.md, regression-results.md, final captures. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## 앞 단계에서 남긴 접근성 점검
- 모바일 상단 총무·승인자 펼침 버튼을 표시용 역할 칩과 구분한다. 펼침 텍스트나 아이콘을 주고 `details` 기본 키보드 동작을 유지한다.
- 위치·기간 헤더의 높이와 고정 하단 탭 위 질문 버튼이 홈 은행 줄을 가리지 않는지 실제 스크롤에서 확인한다. 필요하면 범위를 좁혀 화면 코드 수정에 위임한다.
- 포커스 가능한 원본 표의 가로 스크롤 영역을 스크린리더가 이름으로 찾을 수 있도록 영역 의미를 확인한다.
- 감독자가 합성 Chrome 매트릭스와 회귀 테스트를 실행한다. 구현 위임은 확인된 결함만 다룬다. `SourceTabs`의 초점 가능한 원본 칸 스크롤에 이름 있는 영역 역할을 부여한다. 모바일 작업 메뉴는 표시 역할 칩과 구분하고 메뉴의 펼침을 알아볼 수 있게 한다.
- 이전 단계에서 쓰이지 않은 공통 컴포넌트나 CSS를 검색해 실제 미사용인 경우만 제거한다. 기존 화면에 연결된 컴포넌트와 독립 단위 테스트는 유지한다. 새 의존성이나 기능은 추가하지 않는다. 테스트·브라우저·문서는 감독자가 맡는다.
- UI-10 스테이징의 `product/face/lib/data/staff.js`에는 화면 바깥 변경이 있어 작업 트리에 적용하지 않았다. 스테이징도 HEAD의 기존 파일을 복원하고 제공된 화면 필드에 맞춘다.
- 질문 패널에서 1일·1달 조회가 '이번 주 칸'으로 보이지 않게 현재 기간을 쓰고, 행에서 질문을 연 경우 실제 행 버튼으로 초점을 돌린다. 질문 POST와 응답 렌더는 기존과 같다.
- 입찰 자격은 길드 정책으로 변경할 수 있으므로 사용자별 자격 정보가 없는 카드의 단정적인 '이 보탐에 참석한 사람만'을 '입찰 자격은 길드의 입찰 규칙을 따라요'로 고친다. 기존 자격 검증은 유지한다.
