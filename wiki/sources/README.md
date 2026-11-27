# sources 나무

이 폴더는 목적·설계 원본·지금 동작 문서·레퍼런스를 둔다. 런타임 코드와 위키 지도는 루트에 남긴다.

Markdown이 고칠 수 있는 원본이다. `.docx`와 내용이 다르면 한쪽을 지우지 않고 `disagreements/MD_VS_DOCX.md`에 적는다.

바이트는 2026-11-20에 `~/Downloads/GuildOps_AX_v0.4_Bundle/`와 SHA-256이 같았다. 실제 길드 워크북은 복사하지 않았다.

## 이 나무

| 집 | 하는 일 |
| --- | --- |
| `vision/` | 목적. 누구의 문제와 만들려는 면. 지금 숫자(`STATUS.md`)가 아니다 |
| `implementation/` | 최종 설계 목적지. v0.4, v0.5 면 추가본, v0.6 스택 추가본. 덮어 쓰지 않는다 |
| `origin/` | 기원 대화 정리와 원본 채팅 |
| `docs/` | 지금 코드가 하는 일. 기능명세·요구·아키텍처·칸·병합·격차 |
| `references/` | 비교·시트 역할·운영 흐름. 구현 완료가 아니다 |
| `disagreements/` | Markdown과 docx가 다를 때 |

## 목적 (`vision/`)

역할: 누구의 문제를 풀려는지. 구축 상태가 아니다. 제품 설계서 v0.4를 이 원고로 바꾸지 않는다.

- `vision/PURPOSE.md` — 지금 읽는 목적 페이지
- `vision/GuildOps_AX_Portfolio_Case_Copy_v0.4.md`
- `vision/GuildOps_AX_Portfolio_Case_Copy_v0.4.docx`
- SHA-256 md `934e87b52ea0a8286838b9433c1224366599a2a6303191f6a193d64422a793f2`
- SHA-256 docx `35ec4e01decd3a68f8681628d92629b758df136c63a21a16baea1e4897d70240`

## 구축 계약 (`implementation/`)

역할: 무엇을 어떤 순서로 만들지 적는 설계서. 완료 보고가 아니다.

- `implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md`
- `implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.docx`
- `implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md` — 면·그래프 추가본. v0.4 본문을 덮지 않는다
- `implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md` — Next 면·SQL 정산 추가본. v0.4·v0.5 본문을 덮지 않는다. 시각은 사람이 고른다
- `implementation/GuildOps_AX_Direction_v0.7.md` — 2026-11-24 방향 추가본(D50–D62). 이전 본문을 덮지 않고, 부딪히면 이것이 이긴다
- SHA-256 md `2e5430b6890891e7ad05e020afdc95bdbb3735a122f989f6d9a643f3f0e96582`
- SHA-256 docx `f53588adb63f454f355cb180b4ebdecb4b2c1855252435361b6ad026989a885b`

설계서와 원고 안에 있는 향후 측정·연동 문장은 그 문서의 계획이다. 이 워크스페이스의 측정 결과가 아니다.

## 지금 동작 (`docs/`)

역할: 지금 코드. 개발과 같은 변경에서 고친다. v0.4 목적지를 대신하지 않는다.

- `docs/FUNCTIONAL_SPEC.md`
- `docs/REQUIREMENTS.md`
- `docs/ARCHITECTURE.md`
- `docs/DASHBOARD_SPEC.md`
- `docs/SHEET_MERGE.md`
- `docs/SERVICE_GAPS.md`
- `docs/wireframes/` — 보관용 고르기. 지금 면 잠금이 아니다

## 비교 (`references/`)

역할: 비교·시트 역할·운영 흐름. 구현 완료가 아니다. 페이지 배치의 현재본은 `UX_FLOW_RESEARCH.md` (D47)다.

- `references/FEATURE_ANALYSIS.md`
- `references/LOCAL_OPERATING_FLOW.md`
- `references/EXTERNAL_REFERENCES.md`
- `references/UX_FLOW_RESEARCH.md` — 페이지와 캡처의 현재 잠금 (D47)
- `references/SHEET_ROLES.md`
- `references/WORKBOOK_CELL_CHECK.md`

## 기원 (`origin/`)

- `origin/ORIGIN_CONVERSATION.md`
- `origin/2026-11-22-KimByeongseong-Minseok-GuildOps-Origin-Chat.md`

## 모델 컨텍스트는 여기가 아니다

제품 팩과 노드 팩은 서로 다른 일이다. 한 파일의 두 버전이 아니다. 합치지 않는다.

| 나무 | 경로 | 호출 |
| --- | --- | --- |
| 제품 팩 | `ax-agent/feature-context/features/` + `ax-agent/feature-context/MODEL_CONTEXT.md` | `./product/bin/grok-feature`, `product/service/chat.py` |
| 매핑 계약 | `ax-agent/feature-context/contracts/` | `python3 check/check_mapping_proposal.py` |
| 노드 팩 | `ax-agent/model-context/` | `python3 ax-agent/context_for_node.py`, `check_node_output.py` |

`serve`는 그래프를 호출하지 않는다. 노드 팩을 `ax-agent/feature-context/`로 복사하지 않는다.
