# UI-01 · 현행 기준선·레퍼런스 캡처
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`. 합성 캡처 150개와 기존 테스트 기준선 확보.

- 선행: 없음
- 다음: UI-02 · [디자인 토큰·공통 컴포넌트](ui-02-design-system.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R01–R23 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
현행 기준선·레퍼런스 캡처을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
읽기 전용: AGENTS.md, wiki/INDEX.md, STATUS.md, NEXT.md, product/face/app/, product/face/features/, product/service/test_next_face.py. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. 현재 브랜치·작업 트리 확인. `git status --short`, `git rev-parse HEAD`, `git log -1 --oneline`. dirty면 사용자 작업을 지우지 말고 별도 worktree 사용. main과 다르면 diff를 보고 UI 범위에 영향 기록.
2. 로컬 합성 모드에서 실행하고 1440×900 / 1024×768 / 375×812, 라이트·다크를 캡처한다. 아래 명령 및 CAPTURE_PROTOCOL 참고. 기존 tests 실행; 실패는 baseline 실패로 기록. 실제 기능이 없는 화면은 placeholder로 표기.
3. Luna High Computer Use가 로컬 브라우저에 실제 접근 가능할 때만 직접 캡처. 접근 불가시 Playwright/브라우저 devtools로 합성 localhost 캡처; 외부 자료는 공개 페이지의 공개 이미지·데모만. 외부 사이트 실패는 공식 문서 링크와 이유로 대체.
4. `route-inventory.md`에 각 화면의 route, 역할, 렌더 컴포넌트, payload 필드, 상태, 폼 action, 기존 test를 대응. `baseline-report.md`에는 정상/빈/오류/미권한 기준과 화면별 3개 개선점 작성.
5. 캡처 파일 위치는 저장소 외부의 로컬 artifact root. 이미지 없는 경우에도 텍스트 레퍼런스와 와이어프레임으로 다음 단계 진행 가능; 핵심 baseline이 없으면 UI 변경은 보류.

## 완료 조건 (DoD)
- `test_member_home_has_status_and_no_forms`, `test_member_any_area_period_hides_operator_forms`, `test_home_and_bank_do_not_share_lists`, `test_shipped_css_uses_v07_tokens` baseline 결과 기록.
- `/g/[guild]?area=rules` placeholder임을 기록. `TopBar` 길드/캐릭터는 현재 표시용 pill; 실제 전환 데이터 확인 전 switcher 동작 약속 금지.
- 합성 역할별 화면 캡처 매트릭스 + refs 상태 + 기존 실패를 분리하고 다음 작업에 전달.

## 인계 산출물
baseline-report.md, route-inventory.md, capture-index.json (로컬), refs-review.md. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.
