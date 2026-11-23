# 목표 — 로컬 Next 면과 SQL 정산

**상태: 열림.** 코드는 이 파일이 치지 않는다. 면의 목적은 `sources/vision/PURPOSE.md`다. 칸 잠금은 `sources/docs/DASHBOARD_SPEC.md`다. 스택 분리는 `sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md`다.

01–09는 `goals/archive/plans/`에 있다. 그 슬라이스의 화면은 `service/web.py`다. 이 목표가 그 HTML을 제품 면에서 뺀다.

## 목적

로컬에서 Next가 7일 칸을 그리고, JSON은 지금 `dashboard_view`를 내보내며, 금액 규칙이 Postgres 함수로 옮긴 뒤에 `web.py` HTML을 폐기한다. 시각은 사람이 고른 뒤에 입힌다.

## 순서

한 플랜이 끝나기 전에 다음 플랜의 코드를 치지 않는다.

| 단계 | 파일 | 한 줄 |
| --- | --- | --- |
| 10 | `goals/plans/10-next-face.md` | 로컬 Next. CSS modules 또는 일반 CSS. 칸은 규격 그대로. 시각은 사람 선택 |
| 11 | `goals/plans/11-json-api.md` | `dashboard_view`를 JSON으로 Next가 읽는다 |
| 12 | `goals/plans/12-sql-split.md` | `equal_split`·잔여·`approver_must_differ`를 Postgres 함수로 |

12까지 칸을 지키면 제품 면에서 `service/web.py` HTML을 뺀다. SQLite/DualConn CLI는 로컬에 남을 수 있다. 기본 진실은 `ax-guildops`다.

## 하지 않는 일

- 시각(색·글꼴·목업)을 에이전트가 고르기
- Vercel 프로젝트 생성, 공개 배포
- Discord OAuth, 봇, OCR, 공식 게임 API
- 토스 자산·SDK 복제
- 닉네임·xlsx·토큰을 저장소에 넣기
- v0.4·v0.5 본문 덮어쓰기
- 측정값을 만들어 적기
- `serve` 프로세스 죽이기

## 완료

구성원이 로컬 Next에서 7일·전투력·큰 숫자를 보고, 오늘 보탐 폼이 없으며, 은행·보탐이 탭으로 가려지고, JSON이 `dashboard_view`와 같고, 나눗셈·잔여·작성자 승인 거절이 Postgres 함수 진입점을 호출하는 테스트로 실패하면 완료다. 공개 URL은 완료 조건이 아니다.
