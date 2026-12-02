# GuildOps 위키

이 위키는 살아있는 지도다. 처음 오는 사람은 이 페이지로 문서 종류를 찾는다. 위키는 지침, 스키마, 스킬을 덮어쓰지 않는다.

규칙의 원본은 `AGENTS.md`, `NEXT.md`, `ax-agent/feature-context/contracts/`, `ax-agent/feature-context/MODEL_CONTEXT.md`, `ax-agent/skills/`이다. 위키와 그 원본이 다르면 원본을 고치거나 차이를 결정 기록에 남긴다. 위키 문장만으로 계약을 바꾸지 않는다. 다음 작업의 원본은 `NEXT.md`이다.

이 저장소는 기존 GuildOps CORE 케이스의 작업 공간이다. 출시한 서비스가 아니다. 채용 패키지 문서(`ax-portfolio/docs/`, `control/BACKLOG.yaml`)는 별도다. GuildOps 작업은 이 저장소만으로 돈다.

## 읽는 순서

| 누구 | 순서 |
| --- | --- |
| 세션을 여는 사람 | `AGENTS.md` → 이 페이지 → 기획·설계 현재본(`wiki/sources/vision/PURPOSE.md`, `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md`, `goals/v0.7-direction.md`) → `NEXT.md` → `STATUS.md` |
| 처음 오는 사람 | `README.md` → 이 페이지 → 위 현재본 → `STATUS.md` → `NEXT.md` |
| 구현하는 사람 | 위 + 계약 JSON → 손댈 코드와 `wiki/sources/docs/FUNCTIONAL_SPEC.md` |
| PR을 마무리하는 사람 | `NEXT.md`, `STATUS.md`, `wiki/decisions.md`, `python3 check/check_pr_docs.py`, `python3 check/docgen.py --write` |
| 공유받는 사람(빠르게 전체 보기) | `wiki/sources/docs/generated/site/index.html`(기능 지도 → 유저 플로우 → DB 아키텍처 → 코드 트리) |

## 문서 종류와 집

목적과 지금 상태를 섞지 않는다. 최종 목적지와 지금 동작을 섞지 않는다.

| 종류 | 집 | 하는 일 |
| --- | --- | --- |
| 작업 방법 | `AGENTS.md` | 어떻게 작업하는지. 채택 규칙, PR 확인, 완료 정의 |
| 다음 손 | `NEXT.md` | 매 PR마다 고친다. 지금 할 일만 |
| 목적 | `wiki/sources/vision/PURPOSE.md` | 누구의 어떤 문제, 만들려는 면. 출시 사실이 아님 |
| 지금 숫자 | `STATUS.md` | 매 PR마다 고친다. 버전·계약·있는 것 |
| 최종 설계 목적지 | `wiki/sources/implementation/` v0.4, v0.5 면 추가본, v0.6 스택 추가본, v0.7 방향 추가본(2026-11-24, 부딪히면 v0.7) | 덮어 쓰지 않는다. 지금 코드가 이 전체를 만들었다고 적지 않는다 |
| 목적 원고 원본 | `wiki/sources/vision/` v0.4 | PURPOSE의 자세한 문장 |
| 기원 | `wiki/sources/origin/` | 총무 최저 마찰, 엔빵 우선 |
| 채택 | `wiki/decisions.md` | PR 마무리 때 확인. 채팅 한 줄은 결정이 아님 |
| 조사 | `wiki/findings.md` | 채택 전 제안 |
| 화면 설계 | `wiki/sources/docs/SCREEN_DESIGN.md`, `wiki/sources/references/screen-design-v0.7.html` | 2026-11-24 채택 |
| 화면 업데이트 | `goals/ui-redesign-master.md`, `wiki/sources/references/ui-redesign/`, 2026-12-03 정비안 `goals/ui-ux-redesign-2026-12-03.md` | 합성 화면 기준선, 디자인 규격, 순차 구현 계획 |
| 2차 시트 그대로 | `goals/v2-sheet-fidelity.md`, 인계 `goals/v2-handoff.md` | 전수 조사, 검사기, 길드별 계산 정의, 개인 은행·출금 요청, ax-agent 공통 적용 |
| 디자인 후보 v0.8 | `wiki/sources/references/UX_REFERENCES_v0.8_candidates.md`, 비교 목업 `wiki/sources/references/token-drafts-v0.8.html` | Grok 조사 R01. 채택 안 함, 참고 기록(D66) |
| 게임 프로필 | `ax-agent/feature-context/features/screenshot-read/games/*.json` | Grok 조사 R01. `unverified`. 로드나인 '장인' 오기는 2026-11-24 고침 |
| 스크린샷 읽기 | `product/face/lib/screenshot/`, `ax-agent/feature-context/features/screenshot-read/` | 플랜 17. 사진은 저장하지 않음. `009`는 저장소에만 |
| DB 설계 | `wiki/sources/docs/DB_TENANCY_v0.7.md`, `product/db/v07/` | D58. 적용은 `./product/bin/guildops-v07-apply` |
| 생성 문서(코드에서 만듦) | `wiki/sources/docs/generated/FUNCTIONAL_MAP.md`, `USER_FLOWS.md`, `DB_SCHEMA.md`, `CODE_TREE.md`, HTML 사이트 `wiki/sources/docs/generated/site/index.html` | `python3 check/docgen.py --write`. 손으로 고치지 않는다. 입력은 `wiki/sources/docs/flows.json`, `tree-notes.json`. CI `.github/workflows/docs.yml` |
| 구현 위임 | `product/bin/grok-implement`, `AGENTS.md` 구현 위임 절 | D60. Grok 4.6 xhigh |
| 칸·병합 현재본 | `wiki/sources/docs/DASHBOARD_SPEC.md`, `wiki/sources/docs/SHEET_MERGE.md` | 첫 화면과 시트 배치. 세션을 열면 읽는다 |
| 구현 메모 | `goals/v0.7-direction.md` | ax-agent와 길드 면을 같이 만드는 다음 손. 코드가 아니다 |
| 지금 동작 | `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `wiki/sources/docs/REQUIREMENTS.md`, `wiki/sources/docs/ARCHITECTURE.md` | 지금 코드. 개발과 같은 PR |
| 열린 격차 | `wiki/sources/docs/SERVICE_GAPS.md` | 로컬 슬라이스가 닫지 않은 항목 |
| 비교·시트 역할 | `wiki/sources/references/` | 구현 완료가 아니다. 화면 레퍼런스는 `UX_REFERENCES_v0.7.md` (D57). `UX_FLOW_RESEARCH.md`(D47)는 철회된 기록. `GUILD_TOOL_REFERENCES.md`는 보관 브랜치에서 되살린 길드 도구 레퍼런스 기록 |
| 기계 계약 | `VERSION` + `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json` | 검사기가 비교. 버전의 원본은 `VERSION` |
| 제품 모델 팩 | `ax-agent/feature-context/features/` | `./product/bin/grok-feature`. 길드 매핑·칸 설명 |
| 그래프 노드 팩 | `ax-agent/model-context/` | `context_for_node.py`. 제작 세션 노드 |
| 열린 목표 | `goals/` | 지금 `goals/v0.7-direction.md`. 끝나면 `goals/archive/` |
| 끝난 목표 | `goals/archive/` | 플랜을 짜고 개발이 끝난 원문 |
| 개발 | `product/face/`, `product/service/`, `examples/adapters/`, `check/`, `schema/`, `ax-agent/mcp/`, `ax-agent/` | Next 면, 파이썬 런타임, 검사 |

원본 나무의 지도는 `wiki/sources/README.md`다.

## 근거 사슬

기원 대화 → `wiki/sources/vision/PURPOSE.md` → v0.4 설계서 → v0.5 면 추가본 → v0.6 스택 추가본 → v0.7 방향 추가본 → `wiki/decisions.md` D## → 칸·병합 규격 → 코드와 테스트 → `STATUS.md`.

금액·승인·allowlist 규칙은 계약 JSON과 `AGENTS.md`가 이긴다.

## 버전

기계가 읽는 원본은 루트 `VERSION` 하나다. 계약 JSON의 같은 키가 맞아야 한다. 사람용 창은 `wiki/versions.md`의 “지금” 표다. 변경 서사는 `CHANGELOG.md`다.

포트폴리오 계획 버전(`ax-portfolio/docs/09_CHANGELOG.md`)은 채용 패키지 문서다. GuildOps `VERSION`을 바꾸지 않는다.

## 모델 컨텍스트 두 나무

합치지 않는다. 한 파일의 두 버전이 아니다.

| 나무 | 경로 | 호출 |
| --- | --- | --- |
| 제품 팩 | `ax-agent/feature-context/features/` | `./product/bin/grok-feature mapping\|policy\|settlement\|member-read\|dashboard-ask` |
| 매핑 계약 | `ax-agent/feature-context/contracts/` | `python3 check/check_mapping_proposal.py` |
| 노드 팩 | `ax-agent/model-context/` | `python3 ax-agent/context_for_node.py <node> guildops-service` |

제품 팩은 길드 시트·칸·정산 제안이다. 노드 팩은 분석·설계·제작 세션이 글을 쓰는 방법이다. `serve`는 그래프를 호출하지 않는다. 노드 팩을 루트 `ax-agent/feature-context/`로 복사하지 않는다.

## 위키 페이지

| 페이지 | 역할 |
| --- | --- |
| `status.md` | 지금 있는 것, 없는 것. `STATUS.md`와 모순되면 안 된다 |
| `findings.md` | 조사와 제안. 채택 전에는 정책이 아니다 |
| `decisions.md` | 사람이 채택한 결정. PR 마무리 때 확인 |
| `versions.md` | `VERSION`의 지금 값. 이력은 CHANGELOG |

개발 변경이 있으면 같은 변경에서 상태, 결정, 버전 페이지를 고친다. 측정값이나 출시 사실을 여기에 새로 만들지 않는다.

비교한 제품 기능과 서비스 격차는 `wiki/sources/references/FEATURE_ANALYSIS.md`와 `wiki/sources/docs/SERVICE_GAPS.md`에 있다. 위키는 그 문서를 구현 완료로 다시 쓰지 않는다.

01–09 인계는 포트폴리오 `control/session-notes/2026-11-23-guildops-service-face.md`다. 세션 노트는 이 git 밖이다.
