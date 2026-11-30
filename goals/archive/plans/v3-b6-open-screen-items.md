# v3-B6 · 열린 화면 일: 임시 사진(UI-16), 아이템 내판가·종류, 메모 날짜·출처

갈래 B(`goals/streams/B-platform-final.md` 7번). B1–B5 위에 쌓는다. UI-11 반응형·접근성 회귀의 브라우저 측정과 UI-12 인계는 감독자가 한다(이 플랜 밖).

## 1. UI-16 임시 사진 (D70·D77)
`goals/archive/plans/ui-16-temp-image-storage.md`를 **그대로** 실행하되 아래만 바꾼다.
- SQL 파일 번호는 `product/db/v07/029_images_loot_memo.sql`(020이 아님). 다른 내용은 그 플랜 그대로(표 `temp_images` bytea ≤ 2MB, 함수 `save_temp_image`·`read_temp_image`·`attach_temp_image_to_auction`·`purge_expired_temp_images`, 만료 읽기 거절, 구성원은 경매 `item_photo`만).
- 크론: `vercel.json`에 `crons`를 더하는 것은 **이 플랜에서 하지 않는다**(배포 설정은 min 확정 뒤). 대신 `product/face/app/api/purge-images/route.js`(Bearer `CRON_SECRET`이 맞을 때만, 값은 환경에서 읽기만)와, 모든 업로드 때 `purge_expired_temp_images()` 한 번. 크론이 없으면 물리 삭제는 다음 업로드 때까지 늦어질 수 있고, 그동안에도 읽기는 거절된다 — 보고서에 적는다.
- 그 플랜의 완료 조건 테스트 이름 7개를 새 파일 `product/service/test_face_images.py`(`NextFaceTest` 상속)에 둔다.

## 2. 포스트그레스 `loot_records` 내판가·종류 칸 (UI-15b gap)
- 같은 파일 `product/db/v07/029_images_loot_memo.sql`(사진·내판가·메모를 한 파일에, 030부터는 갈래 A 번호): `alter table guildops_v07.loot_records add column if not exists sale_minor bigint null check (sale_minor is null or sale_minor >= 0)`, `category text null`, `quantity int not null default 1 check (quantity >= 1)`.
- `product/face/lib/data/postgres.js` `recordAttendance`의 `loot_records` insert에 세 칸을 넣는다(픽스처는 이미 가진다). 나중에 여는 경매(`open_auction` 호출 쪽 `product/face/lib/data/bids-postgres.js`)가 시작가로 `sale_minor`, 종류로 `category`를 읽는다(지금 0, `—`). 경매 금액 규칙·SQL 함수는 바꾸지 않고 **넘기는 인자만** 채운다. 함수가 인자를 받지 않으면 바꾸지 말고 gap으로 보고.
- 테스트 `test_loot_sale_and_category_flow_to_auction`(픽스처: 위저드에서 내판가·종류를 적은 아이템으로 경매를 열면 시작가·종류가 그 값), `check_v07_schema.py` 단언(세 열, check).

## 3. `face_read` 메모 날짜·출처 (UI-15a gap)
- 같은 `029_images_loot_memo.sql`에서 `face_read`를 다시 만든다(직전 최신 정의 본문 복사). `memo.notes` 항목에 `date`(그 시트를 넣은 날, `sheet_intakes` 커밋 시각의 Asia/Seoul 날짜)와 `source`(`시트 · <탭 이름>`)를 넣는다. 계약 `face_read.schema.json`의 `memo.notes` 항목에는 이미 선택 필드 `date`·`source`가 있다 — 확인하고 없으면 선택 필드로 추가.
- 픽스처·라이브는 이미 날짜·출처를 준다. postgres 쪽만 맞춘다.
- 테스트: 기존 `test_ui_memo_rows_show_source_and_date`가 픽스처로 통과하는지 그대로 두고, `check_v07_schema.py`에 새 face_read가 notes에 `date`,`source`를 내보낸다는 단언.

## 읽지 않는다
`var/`, `*.xlsx`, 실제 스크린샷, `.env`, 토큰, `~/Downloads`, Vercel·Supabase 설정. 합성 PNG 바이트만.

## 완료 조건
위 테스트 + 기존 전부(`product.service.test_next_face`, `test_face_bids`, `test_face_intake`, B1–B5 테스트 파일), `cd face && npm test && npm run build`, `python3 check/check_v07_schema.py`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`. 기존 "사진 미저장" 단언은 UI-16 플랜 규칙대로 의미를 지키며 바꾸고 보고.

## 금지 범위
원격 SQL 적용, 배포·크론 설정, 금액·승인·입찰 규칙, 모델 입력·출력 스키마, 세션·권한 규칙, 기존 SQL 수정, `VERSION`, 문서, commit/push, 레이아웃·토큰 변경.

## 완료 보고
변경 파일, 명령과 결과, 바꾼 기존 단언, 029 원격 미적용, 크론 없음 한계, 새 gap.
