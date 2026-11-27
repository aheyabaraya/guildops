# UI-10 · 입찰·승인·AI 보조 패널
상태: READY FOR LOCAL EXECUTION / 미실행. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-09 · [시트 가져오기·AX 매핑](ui-09-sheet-intake.md)
- 다음: UI-11 · [반응형·접근성·보안 회귀](ui-11-responsive-and-regression.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R13,R14,R23,R20,R06,R21 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
입찰·승인·AI 보조 패널을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/bid/server.js (실제 파일 확인), product/face/features/staff/view.js, product/face/components/ChatLauncher, 공통 drawer. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 입찰 카드에는 아이템·등급 텍스트·시작가·마감 시각·자격·우선 규칙. 최소/최대 입력 범위와 안내를 기존 서버 validation과 일치. 표시용 합성 단위는 실제 UI에 넣지 않는다.
2. 마감 전 타인 금액 미전송. 본인 값만, 마감 후 기존 결과/추첨 근거만 표시. 낮은 잔액/자격 없음/마감/동률/우선 룰/수정·철회는 이미 지원하는 경우만. eBay는 설명 패턴만 참고하고 B1–B15 구현을 변경하지 않는다.
3. 승인 대기: 목록 + 선택한 건의 승인 근거. 작성자와 승인자 다름, 기존 action 및 서버 검증 유지. 대량 승인/자동 승인/가짜 확인 금지.
4. AI 보조: ChatLauncher의 area/tab/period/reply/event context 유지. 데스크톱 drawer와 모바일 sheet; 현재 보고 있는 화면 이름, 기존 질의 예시, 근거 없는 데이터는 미확인. read-only, 승인/원장 쓰기/신원 병합 거절. AI 신규 권한·MCP·모델 변경 없음.
5. 동시 drawer 하나만, Escape/포커스 복귀 및 오류/로딩. UI 변경만 하고 승인/입찰 로직을 client에 옮기지 않는다.

## 완료 조건 (DoD)
- `test_approver_desk_and_creator_cannot_approve`, `test_chat_refuses_approval_and_answers_from_slots`, `test_member_tonight_post_is_refused_without_amounts` 및 실제 bid tests inventory를 찾아 실행.
- 신규 `test_ui_bid_sealed_before_close`, `test_ui_approval_creator_forbidden`, `test_ui_chat_context_and_focus` (기존 endpoint로 검증).
- 권한 경계 회귀, 마감 전 타인 max/min이 HTML/JSON에 없는지 확인.

## 인계 산출물
입찰 전/후, 승인자/작성자, AI panel 캡처 및 권한 검증. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 활성 입찰 입력은 기존 name/action 및 봉인 경계를 그대로 사용한다. 승인 근거는 허용된 현재 응답으로만 구성한다. 질문 패널이 375px 하단 탐색이나 은행 값을 가리는 문제를 처리하고 닫기 및 초점 복귀를 확인한다. `#chat-form`, `#chat-question`, `#chat-answer`와 기존 질문 context를 보존한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- `product/face/features/bid/view.js`와 해당 CSS는 표현 계층이다. 서버·polling payload·게시·마감·봉인 코드는 읽기 전용이다. `ChatLauncher`의 마운트와 `guildops-row` 이벤트는 유지한다. `ref` 기반 native dialog처럼 포커스 경계가 있는 간단한 접근을 우선하고, 폼 POST와 기존 닫기·답변 상태를 유지한다.
- 375px 홈에서 질문 버튼이 실제 행 질문을 덮는 현상을 확인했다. 닫힌 버튼과 열린 패널이 일반 내용을 가리지 않도록 위치/여백을 조정한다. 새 모델, 에이전트, 툴은 만들지 않는다. JSX·CSS·새 단언만 넘기고 종료한다. 테스트·브라우저·문서는 감독자가 맡는다.
