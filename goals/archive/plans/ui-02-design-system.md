# UI-02 · 디자인 토큰·공통 컴포넌트
상태: 로컬 검증 통과. 기준 main `5e2b62af667ce20f1fa54073347cb73078a0da40`. 합성 화면 캡처 36개, 텍스트 대비 최저 4.69:1, Python 테스트 48개 통과.

- 선행: UI-01 · [현행 기준선·레퍼런스 캡처](ui-01-baseline-and-capture.md)
- 다음: UI-03 · [App Shell·네비게이션](ui-03-app-shell.md)
- 마스터: [UI Redesign Master](../ui-redesign-master.md)
- 레퍼런스: R01,R02,R08,R16 · [목록/이미지](../../wiki/sources/references/ui-redesign/README.md) · [레이아웃 초안](../../wiki/sources/references/ui-redesign/wireframes/layout-spec.html)

## 목표
디자인 토큰·공통 컴포넌트을 기존 GuildOps 기능·권한을 유지하면서 실제 사용할 수 있는 화면으로 정리한다. 현재 동작이 없는 기능은 시각적으로 구현 완료처럼 꾸미지 않는다.

## 변경 범위 / 파일
product/face/app/globals.css, product/face/components/ (신규 파일은 실제 구조 확인 후), product/service/test_next_face.py. 경로는 최신 main의 import 또는 문서 기준이며 정확한 확장자·child 파일은 UI-01 inventory에서 확인한다.

## 순차 작업
1. `DESIGN_SPEC.md`의 token 표를 기존 CSS와 대응. 기존 `--token-lock:#5C7BA8` 및 기존 토큰 검사 의미를 보존. 상태 foreground만 접근성 후보로 추가하고 원래 token 이름을 무단 삭제하지 않는다.
2. 공통 스타일: PageHeader, Section, MetricCard, StatusLabel, DataTable, DetailPanel, EmptyState, StepIndicator, EvidencePanel, Primary/SecondaryButton, Field. 기존 JSX부터 재사용하고 반복되는 순수 표현만 추출.
3. 라이트/다크, focus-visible, disabled/hover/pressed, prefers-reduced-motion. icon은 동일 세트의 자체/라이선스 허용 선형 아이콘. 새 패키지는 기본 금지; 필요 시 근거와 bundle 영향 보고.
4. CSS 변경은 먼저 공통 primitive만; 아직 각 화면 전체 레이아웃을 갈아엎지 않는다. 브라우저 fixture에서 표/버튼/폼/상태를 비교.

## 완료 조건 (DoD)
- 기존 `test_shipped_css_uses_v07_tokens` 통과 또는 실제 채택된 시각 변경에 한해 의미 보존하는 테스트 갱신(삭제 금지).
- 신규 제안 테스트 `test_ui_tokens_and_focus_states` (실제 스타일/브라우저 검사); 일반 텍스트 대비 ≥4.5:1, 큰 텍스트/필수 UI 경계 ≥3:1, 색만으로 상태를 전달하지 않음.
- 375px 입력/버튼 터치 최소 44px 목표; 표 자체 스크롤 외 body overflow 없음.

## 인계 산출물
token-map.md, 컴포넌트 목록·CSS 변경, test 결과. 공통 보고 템플릿은 마스터의 `gate` 형식 사용.

## 공통 실행 계약
- 먼저 `AGENTS.md`와 마스터 플랜, `wiki/sources/references/ui-redesign/DESIGN_SPEC.md`, 해당 레퍼런스 ID, 이전 단계의 승인/검증 보고를 읽는다. 충돌하면 기존 정책을 우선하고 기록한다.
- 이 문서에 적힌 테스트 이름 중 `신규`는 제안 이름이다. 기존 테스트와 실제 진입점 확인 후 구현할 것. 기존 테스트를 없애거나 assertion을 약화하지 않는다.
- UI 표현 계층 외 변경 금지. DB, RLS, 세션, API/POST 계약, 정산/원장, 모델 계약, game profile 수정 금지. 실제 파일·`var/`·스크린샷·.env·토큰·자격증명·Downloads를 Grok에 입력하지 않는다. 로컬 캡처는 감독자가만 열람한다. 외부 이미지/브랜드 자산을 제품에 복제하지 않는다.
- 완료 보고: 변경 파일, 실제 실행 명령과 PASS/FAIL, 전후 캡처 경로(로컬), 신규 gap, 다음 단계. 실패 시 다음 단계로 넘어가지 않고 좁은 수정으로 재검증. PR을 만들 경우 AGENTS.md 문서 갱신 규칙 적용. 자동 commit/push/merge/deploy 금지.

## UI-01 기준선에서 확인한 구현 브리프
- 제품 합성 화면 25개를 Chrome에서 1440/1024/375px와 두 테마로 확인했다. 기존 150개 캡처에 body 가로 넘침은 없었다. 기존 색 대비가 낮은 예는 승인·계산·대기 칩과 흰 글자 기본 CTA다. 기본 브라우저처럼 보이는 정렬 버튼, 작은 모바일 기간·영역 탭과 입력 높이를 공통 스타일로 다듬는다. 정보 배치 변경은 후속 플랜에 둔다.
- 기본 토큰의 이름과 검사값은 유지하고 상태 글자와 선택 링크, CTA, focus ring용 토큰을 나눈다. 예로 light `--accent-ink:#46678F`, `--ok-ink:#367253`, `--wait-ink:#87632C`, `--warn-ink:#A94E53`, `--calc-ink:#5B6470`. 색 대비는 실제 스타일 기준으로 확인한다.
- 회귀 검사는 출시 경로가 내려 주는 CSS의 focus-visible, reduced motion, 두 테마의 상태 토큰을 확인하는 `test_ui_tokens_and_focus_states`를 기존 파일에 추가한다. 기존 테스트는 유지한다. 이번 위임에서 공통 CSS와 검증에 집중한다. 기능 문서의 구현 사실은 전체 UI 단계 감독자가 같은 변경에서 기록한다.
- 프로젝트 밖 파일과 환경 변수, 로컬 캡처를 읽지 않는다. 외부 접속, 의존성 설치, 원격 실행, 배포를 하지 않는다. 정적 검사와 허용 경로 변경만 한다. 한 단계의 변경만 만들고 종료한다.
