# GuildOps UI Redesign — MASTER PLAN

**상태:** 디자인 방향 사용자 동의(2026-11-25 대화), 실행 계획 미실행. 실제 정책·기능 변경 승인 아님. **기준:** `aheyabaraya/guildops` main `5e2b62af667ce20f1fa54073347cb73078a0da40`, foundation 0.3.1, 화면 v0.7. 이 계획의 UI-번호는 기존 Plan 13–21과 별도 네임스페이스다.

## 0. 한 문장 목표
GuildOps를 게임 스킨이 아닌 **Modern Guild Workspace**로 정리한다. Linear/Attio/Mercury의 정보 위계와 작업 흐름, Copilot/토스의 개인·모바일 사용성, Ramp/Flatfile의 사람 검토 중심 AI UX, Guild Manager의 게임 정보를 조합한다. 제안 비중 50/30/20은 스타일 가이드이지 계량 성과가 아니다.

### 잠금과 우선순위
- 기존 내 현황 → 길드관리 → 은행관리 → 기타메모, 역할별 메뉴, 기간 1일/7일/1달 기본 7일 유지. D52–D65 및 최신 보안 변경 우선. DB, SQL, 엔진, RLS, 승인, 입찰 규칙, AI 스키마, 권한, 원장, 모델 계약은 범위 제외.
- 사용자 동의 범위는 시각 방향. 컬러 상태 대비, 세부 치수, 컴포넌트 추출은 이 계획의 구현 기본값이며 실제 브라우저 확인 후 채택 기록. 신규 기능(검색 서버, 길드/캐릭터 전환, 이력 데이터, AI 좌표, 자연어 명령, 규칙 편집)이 없다면 placeholder/미지원 표시 또는 숨김. 새로운 API/가짜 버튼 금지.
- 현재 `WorkBody`의 `rules`는 `PlaceholderArea`. 기존 `TopBar`의 길드/캐릭터는 표시용 pill. `faceRead`는 작업 화면당 한 번, 홈과 은행 응답 분리. `product/face/features/shell/view.js`가 기존 Home/Guild/Bank/Memo/Staff/Intake/Bid를 연결한다. `product/face/lib/query.js`의 role/area/tab/period 계약과 서버의 `requireGuildRole` 유지.
- 기존 v0.7 문서에는 과거 스샷 근거를 표시하는 문구가 있지만 D61은 이미지 비저장이다. 실제 화면은 확인된 줄/출처/시각만 보여주고, 원본 미리보기는 현재 브라우저 처리 세션에서만. 사용자 실데이터를 이 계획 및 캡처에 포함하지 않는다.

## 1. 시작 방법
ZIP을 저장소 루트에 덮어쓰기 전에 목록을 확인한다. 이 패키지는 `goals/ui-redesign-master.md`, `goals/plans/ui-*.md`, `wiki/sources/references/ui-redesign/` 신규 경로만 제공한다. 기존 파일과 충돌 시 자동 덮어쓰기 금지. `README-START.md`는 패키지 안내로만 사용. 기존 AGENTS 문서를 먼저 읽고 main과 로컬 diff를 확인한다. 별도 worktree/branch 권장, 기존 작업 손대지 않음.

### 역할
- 감독자(로컬 Luna High 또는 사용 가능한 고수준 모델): UI-01 기준선·공개 레퍼런스 캡처, 각 단계 디자인 규격/검증/후속 brief. 로컬 Computer Use가 실제 사용 가능할 때만. 접근할 수 없는 화면은 미확인 기록; 모델명이 해당 환경에 없으면 사용 가능한 모델을 명시.
- 구현자: 저장소 D60 그대로 Grok 4.6 CLI xhigh (`product/bin/grok-implement`). UI-02~10의 코드 작업을 한 문서씩 위임. UI-01/11/12는 감독자 중심, 수정 필요 시 해당 brief 위임.
- 최종 결정: 사용자. 방향 재질문 없이 순차 구현 가능하지만 범위 변경/기능 정책/공개 배포/실제 데이터 처리/merge는 별도 승인.

## 2. 실행 그래프

2026-11-25에 기준선을 확보했고 2026-11-26에 UI-09 시트 가져오기까지 로컬 검증했다. 다음은 UI-10이다.
```mermaid
flowchart TD
 U01[01 기준선/캡처] --> U02[02 디자인 시스템]
 U02 --> U03[03 App Shell]
 U03 --> U04[04 내 현황]
 U04 --> U05[05 길드관리]
 U05 --> U06[06 은행관리]
 U06 --> U07[07 메모/규칙/입장]
 U07 --> U08[08 보탐/전투력 AI]
 U08 --> U09[09 시트 매핑]
 U09 --> U10[10 입찰/승인/AI 패널]
 U10 --> U11[11 회귀/접근성]
 U11 --> U12[12 인계/포트폴리오]
```

| 순서 | 작업 | Gate | 담당 |
|---|---|---|---|
| UI-01 | [현행 기준선·레퍼런스 캡처](archive/plans/ui-01-baseline-and-capture.md) | 기준선 | 감독자 |
| UI-02 | [디자인 토큰·공통 컴포넌트](archive/plans/ui-02-design-system.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-03 | [App Shell·네비게이션](archive/plans/ui-03-app-shell.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-04 | [내 현황·모바일 홈](archive/plans/ui-04-home-dashboard.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-05 | [길드관리·원본 보기](archive/plans/ui-05-guild-roster.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-06 | [은행관리·정산 상세](archive/plans/ui-06-bank-ledger.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-07 | [기타메모·길드 규칙·입장](archive/plans/ui-07-memo-and-rules.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-08 | [AI 보탐 기록·전투력 워크스페이스](archive/plans/ui-08-ai-raid-and-power.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-09 | [시트 가져오기·AX 매핑](archive/plans/ui-09-sheet-intake.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-10 | [입찰·승인·AI 보조 패널](archive/plans/ui-10-bid-approval-assistant.md) | 시각·동작·권한 | Grok + 감독자 |
| UI-11 | [반응형·접근성·보안 회귀](plans/ui-11-responsive-and-regression.md) | 최종 회귀 | 감독자 |
| UI-12 | [최종 검수·인계·포트폴리오](plans/ui-12-handoff-and-portfolio.md) | 인계 | 감독자 |

### 작업 배치
- P0: UI-01~03 기준선, 공통 shell·tokens. UI-04~06 핵심 화면. UI-08~09 AX 화면. UI-10 승인/입찰/챗봇. UI-11~12 QA·인계. UI-07도 흐름상 순서대로 처리하되 미구현 기능은 확대하지 않는다.
- P1 (별도 백로그): sidebar collapse, 고급 필터·saved view, 실제 데이터가 뒷받침되는 차트, 상세 이력, 키보드 단축키. 이 패키지의 완료를 위해 강제 구현하지 않는다.
- 단계별 캡처/테스트 통과 후에만 다음 단계. 한 에이전트 세션에 한 plan; 같은 CSS 파일을 병렬 변경하지 않는다.

## 3. 로컬 실행 및 검증
```sh
# 저장소 루트. 실제 환경 변수나 var/를 읽지 말 것.
git status --short
git rev-parse HEAD
# 의존성이 설치되지 않았다면 lockfile과 기존 지침 확인 후 product/face/에서 설치.
GUILDOPS_FACE_BACKEND=fixture GUILDOPS_FACE_DEV_ROLE=1 GUILDOPS_FACE_LIVE=0 ./product/bin/guildops-face
# 별도 터미널: http://127.0.0.1:3456/ 에서 fixture 역할 진입 링크 확인
# 한 단계씩 위임 (01 완료 후)
./product/bin/grok-implement goals/archive/plans/ui-02-design-system.md
# 이후 각 단계 파일명으로 동일하게 실행
```
Grok wrapper는 `goals/plans/*.md`를 받는다. 외부/로컬 스크린샷, 실제 xlsx, var/, .env는 입력에 넣지 않는다. 감독자는 이미지에서 확인한 구체적 UI 관찰만 텍스트로 계획에 기록한다. Work/Computer Use를 쓸 경우에도 로컬 접근 불가면 사용자의 로컬 도구로 전환한다. 브라우저 세션/계정/프로덕션 자료 접근을 자동으로 요구하지 않는다.

공통 테스트(기존 진입점):
```sh
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
python3 -m unittest product.service.test_pipeline
python3 -m unittest product.service.test_next_face
(cd face && npm run test)
(cd face && npm run build)
```
필요 시 repo의 기존 bid/fixture 테스트를 inventory로 찾아 실행. 실행하지 않은 명령은 PASS로 표시하지 않는다. 기존 상태와 동일한 fixture에서 테스트. UI-only이므로 원격 SQL 적용, `serve --remote`, Vercel 재배포, 실제 워크북 입력, 실제 AI API 호출은 금지. API credits/실제 게임 프로필/실제 시트 및 초대/21a SQL/Discord는 기존 NEXT 과제로 남긴다.

## 4. Gate 및 인계 형식
각 단계 `report-ui-NN.md`를 저장소 바깥 artifact root에 기록하고 다음 감독 세션에서 읽는다. 본문:
```yaml
plan: UI-NN
base_sha: <actual>
status: pass | blocked | fail
changed_files: []
commands: [] # 실제 명령, exit code, 핵심 결과
captures: [] # 상대 경로, viewport, theme, role, state
contracts_unchanged: true
new_gaps: []
known_baseline_failures: []
next_plan: UI-NN
```
Gate: 시각 확인(계층, 대비, 레이아웃), 동작 확인(실제 route/actions), 보안 확인(역할/금액/데이터 경계), 기존 테스트 비교. 실패 시 동일 단계 수정. 실데이터를 필요로 하는 검증은 `blocked_external`로 별도 기록한다. 문서만으로 통과 주장 금지.

## 5. 시각 규격·레퍼런스
- [디자인 규격](../wiki/sources/references/ui-redesign/DESIGN_SPEC.md) — 치수, typography, state, responsive, 접근성, 컴포넌트 규칙
- [페이지 레이아웃 초안](../wiki/sources/references/ui-redesign/wireframes/layout-spec.html) — 자체 제작 정적 스펙, 합성 데이터, 구현 코드 아님
- [레퍼런스 이미지·링크 목록](../wiki/sources/references/ui-redesign/README.md) · [HTML board](../wiki/sources/references/ui-redesign/reference-board.html) · [manifest](../wiki/sources/references/ui-redesign/manifest.json)
- [로컬 캡처 프로토콜](../wiki/sources/references/ui-redesign/CAPTURE_PROTOCOL.md)

## 6. 최종 Definition of Done
1. 핵심 화면 전부 사용 가능, 모바일 375px에서 body overflow 없음, 라이트/다크, 접근성 기준 검증. 실제 미지원 기능은 명시하고 가짜 동작 없음.
2. 금액/권한/테넌트/원장/매핑 계약 불변, 미승인 금액 미전송, 원본 보존, 이미지 비저장, AI read-only 유지.
3. 모든 해당 기존 테스트 및 새 UI 검증 결과 기록. 기존 baseline fail은 별도, 새 회귀 없음. 실제 제품 캡처 기준으로 판단.
4. 기존 AGENTS.md 기준 문서(STATUS, NEXT, CHANGELOG, wiki, 기능 문서) 같은 PR에서 정합성 확인. VERSION/계약 변경 없음. UI 정책 채택 사항은 별도 추가본에 기록하고 기존 문서 원본 보존.
5. 포트폴리오용 합성 화면과 변경 증거, 미검증·미구현 gap 목록을 인계. 출시/효율 개선 수치를 허위로 적지 않는다. 자동 commit/push/merge/deploy 금지.
