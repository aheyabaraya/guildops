# v3-B5 · CSV 내보내기

갈래 B(`goals/streams/B-platform-final.md` 6번). B1–B4 위에 쌓는다.

## 목표
참여 기록·분배 결과·은행 원장·개인 잔액을 CSV로 내려받는다. 총무·승인자는 길드 전체, 구성원은 **자기 것만**. CSV 수식 주입 방지(G17): 칸 값이 `=`, `+`, `-`, `@`, 탭(`\t`), CR(`\r`)로 시작하면 앞에 `'`를 붙인다. 숫자 칸(금액)은 정수 그대로 내보내되 음수 금액(출금)은 문자열이 아니라 숫자 열이므로 `'`를 붙이지 않는다 — 열 종류(`num`/`text`)를 정해 두고 `text` 열에만 방지 규칙을 적용한다.

## 읽지 않는다
`var/`, `*.xlsx`, 스크린샷, `.env`, 토큰. 합성 값만.

## 작업
- `product/face/lib/csv.js`(신규, 순수): `toCsv(columns, rows)` — RFC 4180 따옴표(쉼표·따옴표·줄바꿈), UTF-8 BOM(엑셀 한글), 줄 끝 `\r\n`, `text` 열 주입 방지, `num` 열은 정수만(아니면 빈 칸). `csvFilename(guild, kind, period)` — `guildops-<guild>-<kind>-<YYYYMMDD>.csv`(ASCII만).
- `product/face/app/g/[guild]/export/route.js`(신규) `GET ?kind=participation|splits|ledger|balances&period=1d|7d|30d|all`:
  - 권한은 기존 세션 판정(`resolveGuildAccess`) 한 번. 세션 없음 401, 다른 길드 404, 데모 길드는 구성원 범위(합성 데이터)만.
  - 구성원: `participation`=내 캐릭터의 참여 줄, `splits`=내 캐릭터에 **반영된**(posted) 분배 줄만(초안 금액 없음), `ledger`=내 개인 은행 원장 줄(B2), `balances`=내 잔액 한 줄. 남의 이름이 응답에 없다.
  - 총무·승인자: 길드 전체. `splits`에 초안은 `상태` 열로 구분(`반영됨`/`계산됨`).
  - 열(한국어 머리글): participation `날짜,콘텐츠,보스,캐릭터,참여`; splits `날짜,콘텐츠,보스,분배 방식,캐릭터,금액,상태`; ledger `날짜,종류,캐릭터,금액,확인`; balances `캐릭터,잔액,요청 중 출금`. 콘텐츠는 B1 `보탐`/`공성`.
  - 응답 헤더: `Content-Type: text/csv; charset=utf-8`, `Content-Disposition: attachment; filename="..."`, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`.
  - 데이터는 스토어 메서드 `exportRows({guild, userId, role, kind, period})`(픽스처·포스트그레스 각각, 포스트그레스는 새 SQL 함수 `export_rows(p_guild,p_actor,p_kind,p_period) returns jsonb`를 `product/db/v07/028_export.sql`에 — 역할에 따라 거르는 일은 SQL 안에서, `app.user_id` 확인).
  - 한 번에 최대 5000줄, 넘으면 마지막 줄 대신 응답 헤더 `X-Truncated: 1`과 화면 안내.
- 화면: 길드관리 `참여 기록` 탭, 은행 `정산 내역`·`입출금`·`개인 은행` 탭 머리에 작은 링크 `CSV 내려받기`(`class="export-link"`, `download` 속성, 현재 기간 유지). 레이아웃 고정, 새 토큰 없음.

## 완료 조건
`product/service/test_face_export.py`(`NextFaceTest` 상속):
- `test_export_member_only_own_rows` — 구성원 CSV 네 종류 모두에 다른 캐릭터 이름 없음, splits에 초안 줄 없음.
- `test_export_staff_full_guild` — 총무 splits에 두 명 이상 캐릭터와 `계산됨` 상태 줄.
- `test_export_formula_injection_neutralized` — 픽스처에 `=HYPERLINK(...)`, `+1`, `-2`, `@SUM`으로 시작하는 합성 이름/보스 이름을 넣어 내보내면 그 칸이 `'`로 시작한다. 금액 열 음수(출금)는 `'` 없이 숫자.
- `test_export_other_guild_404_and_no_session_401`.
- `test_export_headers_no_store_attachment` — 응답 헤더 확인.
JS `product/face/lib/csv.test.mjs`: 따옴표·쉼표·줄바꿈, BOM, 주입 문자 여섯 종류, `num` 열 정수 아닌 값은 빈 칸, 파일 이름 ASCII.
SQL `python3 check/check_v07_schema.py` 통과(027 단언: `app.user_id` 확인, 구성원 거름, guildops_v07 밖 없음).
기존 전부 통과, 기존 단언 약화 금지.

## 금지 범위
금액 계산·승인·원장 규칙, 기존 SQL 수정, 원격 적용, 배포, `VERSION`, 문서, commit/push, 레이아웃·토큰 변경.

## 완료 보고
변경 파일, 명령과 결과, 027 원격 미적용, 새 gap.
