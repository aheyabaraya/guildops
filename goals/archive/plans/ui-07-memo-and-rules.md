# UI-07 · 기타메모·길드 규칙·입장
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`.

- 선행: UI-06 · [은행관리·정산 상세](ui-06-bank-ledger.md)
- 다음: UI-08 · [AI 보탐 기록·전투력 워크스페이스](ui-08-ai-raid-and-power.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R15,R09,R08 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
기타메모·길드 규칙·입장을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/features/memo/view.js, product/face/features/staff/view.js (PlaceholderArea), product/face/app/page.js, invite UI 경로 확인. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 기타메모는 카테고리·본문·공개 범위 라벨, 검토 탭을 구분한다. 메모 편집은 기존에 있는 동작만 제공. 권한 없는 운영진 메모는 렌더하지 않는다.
2. 검토 목록은 수식 불일치/읽지 못한 공식/참조 오류와 출처만, 금액을 넣지 않는다. 기존 issue 분류를 유지.
3. `WorkBody`에서 rules가 `PlaceholderArea`인 상태를 확인했다. 이번 UI 범위에서는 읽기 가능한 안내/미구현 상태만 정돈; 규칙 편집·저장 버튼·새 API 금지. 기능 구현은 별도 gap.
4. `/` 진입은 데모 길드/초대 방식의 문구 개선, invite 확인/로그아웃/거부 상태를 공통 UI와 맞춤. 역할 선택은 dev fixture에서만. 공개 배포·OAuth 추가 금지.

## 완료 조건 (DoD)
- `test_memo_has_list_and_review_without_amounts`, `test_operator_rules_is_placeholder`, `test_entry_lists_roles_without_amounts`, `test_invite_is_one_time_and_sets_session_without_raw_token_in_redirect`, `test_logout_revokes_session` 통과.
- 신규 `test_ui_rules_placeholder_has_no_fake_save`, 모바일 빈 상태 캡처.

## 인계 산출물
메모/규칙/입장 화면, 미구현 gap 기록. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 입장, 기타메모, 길드 규칙의 기존 링크 및 경로를 유지한다. 초대 GET/POST 및 세션 코드는 읽기 전용이다. 작업 면 초대 폼과 기존 미연결 문구는 유지한다. 메모 본문이나 근거를 가진 상태만 표현한다.
- 현재 플랜에 해당하는 표현 계층과 회귀 검증만 수정한다. 기존 테스트 assertion, 서버 권한, 요청과 응답, 실제 데이터, 환경 변수에는 접근하거나 변경하지 않는다. 앞 단계의 변경을 보존한다. 문서는 전체 단계 감독자가 검증된 구현 사실을 같은 변경에서 기록한다. 외부 접속, 의존성 설치, remote 실행과 배포를 하지 않는다. 이 플랜 하나를 완료하고 종료한다.
- `MemoArea`는 데이터에 제공된 제목, 내용, 공개 범위와 검토 출처만 사용한다. 표에 없는 카테고리·메모 편집 기능은 만들지 않는다. `PlaceholderArea`에서 기존 rules 안내를 유지한다. `product/face/app/page.js`의 데모·초대 안내와 실제 역할 링크를 앱 스타일에 맞춘다. 초대 라우트/세션 흐름, 쿠키, 리다이렉트는 읽기 전용이다.
- 이 단계의 표현 계층·회귀 단언만 수정한 뒤 종료한다. 서버 기동, 의존성 설치, 테스트 실행, 문서는 감독자가 맡는다.
- 초대 확인은 `product/face/lib/http.js`의 `page()` 안에 이미 기본 인라인 CSS가 있다. 그 CSS만 라이트·다크/포커스/44px 기준으로 조정할 수 있다. 함수의 응답 상태·헤더와 초대 폼 action/method, 토큰·쿠키·세션 함수는 수정하지 않는다.
