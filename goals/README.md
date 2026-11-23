# 목표 플랜

이 폴더는 **아직 개발 중인** 플랜만 둔다. `AGENTS.md`, 계약, 스키마를 덮어쓰지 않는다.

면의 목적은 `sources/vision/PURPOSE.md`다. 지금 숫자는 `STATUS.md`다. 다음 손은 `NEXT.md`다. 최종 설계 목적지는 `sources/implementation/` v0.4다. 면 잠금은 v0.5, 스택 분리는 v0.6 추가본이다.

## 아카이브 규칙

플랜을 짜고 그 개발이 끝나면 이 폴더에서 `goals/archive/`로 옮긴다. 01–09 서비스 면, 로컬 엔진, 대시보드 커맨더, 그래프·노드 컨텍스트 원문은 이미 그 안에 있다.

새 플랜 파일은 여기 루트 또는 `goals/` 아래 하위 폴더에 만든다. 한 플랜이 끝나기 전에 다음 플랜의 코드를 치지 않는다.

## 지금 열린 플랜

목표: `goals/next-sql-face.md` — 로컬 Next 면, `dashboard_view` JSON, Postgres 균등 분배. 그 다음 `web.py` HTML을 제품 면에서 뺀다.

| 단계 | 파일 | 한 줄 |
| --- | --- | --- |
| 10 | `goals/plans/10-next-face.md` | 로컬 Next. 칸 규격. 시각은 사람 선택. **코드 아직 없음** |
| 11 | `goals/plans/11-json-api.md` | `dashboard_view` JSON |
| 12 | `goals/plans/12-sql-split.md` | Postgres `equal_split`·잔여·승인 분리 |

다음 손은 사람이 시각을 고른 뒤 플랜 10이다. Discord 로그인과 멤버십 RLS는 사람 승인 뒤에 별도 파일로 연다.
