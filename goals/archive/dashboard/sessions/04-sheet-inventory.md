# 세션 04 — 시트 이름 분류

이 세션은 문서만 만든다. 파서, 화면, 스키마, 금액을 바꾸지 않는다. 세션 02와 동시에 열려도 된다. 코드 파일을 같이 고치면 실패다.

## 읽을 것

1. `goals/dashboard/PLAN.md` 4절과 8절.
2. `sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md` 01절.
3. `service/workbook_index.py`의 `DEFAULT_FILES`와 `sheet_names`.
4. `sources/references/WORKBOOK_CELL_CHECK.md`. 칸 검색 결과를 숫자로 덮지 않는다.

브랜치를 만든다면 `service/dashboard-04`다. 코드 브랜치에 이 문서를 섞지 않아도 된다. 커맨더가 문서 브랜치를 지정하면 그 브랜치에만 커밋한다. `ax-agent/`는 수정하지 않는다.

## 만들 것

`sources/references/SHEET_ROLES.md`.

로컬 파일 세 개를 연다. 각 시트 이름에 역할 하나를 붙인다.

역할은 `source`, `policy`, `derived`, `dashboard`, `ancillary` 중 하나다. 설계서 01절의 우선 시트는 그 절의 분류와 맞게 둔다. 설계서가 우선이라고 부르지 않은 시트는 `ancillary`로 두고 “이번 대시보드 표에 넣지 않음”이라고 적는다.

파일마다 시트 수가 25, 31, 17인지 적는다. 파일의 SHA-256은 적어도 된다. 셀 값, 닉네임, 수식 결과, 금액은 적지 않는다. 시트가 없거나 파일이 없으면 그 파일은 “없음”이고, 없는 시트를 만들어 채우지 않는다.

각 우선 시트 아래에 한 줄로, `PLAN.md` 8절의 공통 표 목적지(참여, 원장 후보, 정책, 검토)만 적는다. 새 업무 규칙을 제안하지 않는다.

등급, 세율, 수식, 기초잔액은 `WORKBOOK_CELL_CHECK.md`가 unresolved이면 이 문서에서도 unresolved다.

## 검증

- 세 파일의 시트 이름 수가 25, 31, 17이거나, 파일이 없으면 “없음”이다. 둘 중 하나가 보고서에 있다.
- `sources/references/SHEET_ROLES.md`에 금액 패턴으로 보이는 연속 숫자가 없다.
- `git diff --name-only`가 이 문서와, 필요하면 세션 절의 CHANGELOG·위키뿐이고, `service/`, `adapters/`, `ax-agent/`가 없다.
- xlsx가 커밋되지 않는다.

코드 테스트를 깨뜨릴 변경이 없으므로 unittest는 코드가 그대로일 때 통과한다고 적는다. 코드를 건드렸으면 실패다.

## 보고

- 파일별 시트 수 또는 없음
- 우선 시트와 역할 표
- diff 경로
- 적지 않은 것: 셀 값, 닉네임, 금액

## 하지 않는 일

파서 수정, 화면 수정, 원격 SQL, 부록 수치 복제, 카톡 규칙 추정, 73개 시트를 모두 1차 기능으로 승격하는 것.
