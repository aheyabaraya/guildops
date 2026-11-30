# v3-B1 · 공동 콘텐츠 보상: 보탐과 공성을 같은 분류로 (D84)

갈래 B(`goals/streams/B-platform-final.md` 1번). 브랜치 `feat/v3-b-platform`. 2026-11-27 min 지시로 Grok 위임 없이 감독 세션이 직접 구현한다.

## 목표
D84: 공통 관리 기준 ① 공동 콘텐츠 보상 등록·분배는 **보탐과 공성을 같은 분류**로 둔다. 공성도 보탐과 같은 기록 → 보상 등록 → 분배 초안 → 작성자≠승인자 승인 → 원장 반영 흐름을 탄다. 레이아웃·컴포넌트·ID는 그대로(DESIGN_SPEC 고정), 이름과 데이터만 이 구조로 정리한다.

## 계산 규칙 (이미 정해짐 — 새로 만들지 않는다)
D72·D80: 길드 계산 정의(시트 기준 그대로)를 Python 엔진이 계산하고, 시트가 없으면 길드 기본 분배 방식이다. 공성은 보탐과 같은 분류라 계산 경로도 보탐과 **완전히 같다**. 공성 전용 정책·분배 방식·대기 상태를 만들지 않는다.
- 세 실제 길드의 확정 바인딩에는 공성 전용 기준(`siege_distribution`)이 없고, 보상 기록 탭(`staff.raid` 자리)의 기록이 분배 수식으로 들어간다. 공성 기록도 같은 기록 탭에 들어간다.
- 새 기록을 그 기록 탭에 써서 엔진이 계산하게 하는 연결(보탐·공성 공통)은 B1b `goals/archive/plans/v3-b1b-record-to-sheet-calc.md`다. B1에서는 지금 경로(보탐과 같은 경로)를 그대로 쓴다.

## 데이터 이름
- 콘텐츠 종류 `content_kind` = `boss`(보탐) | `siege`(공성). 폼 필드 `kind`는 스크린샷 종류라 재사용하지 않는다.
- 라벨 한 곳: `product/face/lib/display.js` `contentKindLabel`.

## 바꾸는 것
- SQL `product/db/v07/023_content_kind.sql`(새 파일, 원격 적용 안 함): `events.content_kind`(기본 `boss`, check). `face_read`를 019 본문 복사로 다시 만들고 `guild_raids` 행·`bank` `split` 행·`staff.pending_runs` 항목에 `content_kind`.
- 계약 `face_read.schema.json`: 위 세 곳에 `content_kind` 필수. 픽스처·라이브 face_read가 채운다.
- 스토어(픽스처·포스트그레스) `recordAttendance({..., contentKind})`: 없으면 `boss`, 목록 밖이면 `content_kind_unknown` 거절. 이벤트·run에 저장. 분배는 보탐과 같은 경로.
- 경로 `screenshot/confirm`, `tonight`: 폼 `content_kind`를 넘기고, 목록 밖이면 400.
- 화면: 영역 라벨 `보탐 기록` → `보상 등록`, 위저드와 예전 폼에 `보탐 | 공성` 라디오(`name="content_kind"`, 기본 `boss`), 참여 기록·정산(분배) 표·승인 대기 줄에 `kind-badge` 글자 배지.

## 완료 조건
`product/service/test_face_content_kind.py`:
- `test_siege_uses_same_draft_and_approval_flow`, `test_siege_author_cannot_approve`, `test_siege_and_boss_use_identical_split` (같은 참여·내판가면 보탐과 공성의 초안 금액이 같다 — 공성 전용 규칙 없음), `test_unknown_content_kind_is_rejected`, `test_member_cannot_post_siege`, `test_raids_and_split_rows_show_content_kind`, `test_reward_area_label_and_wizard_toggle`.
JS: `raid-wizard` 기본·전환, `contentKindLabel`, 계약에서 `content_kind` 빠진 행 거절. `check_v07_schema.py` 023 단언. 기존 전부 통과, 기존 단언 약화 금지(`보탐 기록` → `보상 등록` 라벨 교체만).

## 금지
분배 금액 함수·승인·원장·입찰·세션 규칙 변경, 공성 전용 계산 규칙, 기존 SQL 수정, 원격 적용, `VERSION`, 레이아웃·토큰·기존 ID 변경.
