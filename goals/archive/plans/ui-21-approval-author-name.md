# ui-21 승인 카드에 만든 사람 이름 (SQL 069, 2026-12-03)

## 왜
min 2026-12-03: "sql 업데이트" — 할 일의 승인 카드(#131)가 작성자를 역할로만 「총무가 만듦」이라고 쓴다(`product/face/features/tasks/todo-items.js` 34줄). 승인자가 누가 만든 초안인지 이름으로 봐야 한다(D16: 만든 사람과 승인자는 다른 사람).

## 할 일
- SQL `product/db/v07/069_pending_author_name.sql`: `face_read`의 `pending_runs` 줄마다 `author_name`을 더한다. 값은 그 길드에서 작성자가 소유한 캐릭터 이름(`characters.owner_user_id = 작성자`, 여럿이면 이름 순 첫째), 없으면 null. 가장 최근의 `face_read`/`pending_runs` 정의를 찾아(`017`, `024`, `029`, `061` 등 — 마지막에 적용되는 것) 그 함수를 그대로 다시 만들되 이 칸만 더한다. 다른 칸·권한·RLS·grant는 바꾸지 않는다. `pending_runs`는 지금처럼 총무·승인자에게만 간다(구성원 응답에는 없음, D96) — 이걸 바꾸지 않는다. `product/db/v07/README.md`와 `v07_apply.APPLY_FILES`(파일 순서 목록)에 069를 더한다.
- 픽스처 저장소(`product/face/lib/data/fixture.js`)의 pending run에도 합성 `author_name`을 넣는다.
- 면: 승인 카드 문장은 `author_name`이 있으면 「synthetic-zeus-bravo가 만듦」(조사 「이/가」는 받침에 맞춰), 내가 만든 것이면 지금처럼 「내가 만든 초안」, 이름이 없으면 지금처럼 「총무가 만듦」.

## 건드릴 파일
`product/db/v07/069_pending_author_name.sql`(새), `product/db/v07/README.md`, `product/db/v07_apply.py`의 순서 목록(경로는 저장소에서 찾는다), `product/face/features/tasks/todo-items.js`, `features/tasks/todo.test.mjs`, `lib/data/fixture.js`, 관련 live 시험(로컬 Postgres가 있으면 도는 것), 문서: `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `REQUIREMENTS.md`(새 R은 main 최대 다음), `ARCHITECTURE.md`(face_read 칸), `wiki/decisions.md`는 건드리지 않는다, `CHANGELOG.md`, `wiki/status.md`, `wiki/versions.md`, `STATUS.md`, `NEXT.md`(병합 뒤 감독: 069 원격 적용 → Vercel).

## 금지
- 원격 SQL 적용·배포 금지. 다른 칸·함수 변경 금지. 구성원 응답에 이름·초안 추가 금지.
- 읽지 않는다: `var/`, `*.xlsx`, 스크린샷, `.env*`, 토큰.

## 완료 조건 (고치기 전 실패)
1. `todo.test.mjs`: author_name이 있는 pending run → 카드에 「…가 만듦」/「…이 만듦」, 내가 만든 것 → 「내가 만든 초안」, 이름 없음 → 「총무가 만듦」.
2. `python3 check/check_v07_schema.py`, `python3 check/check_rls.py`(있으면) 통과, `test_ingest_contract`처럼 APPLY_FILES를 보는 시험 통과.
3. 로컬 Postgres(001–069)가 있으면: 승인자 face_read의 pending_runs에 author_name, 구성원 face_read에는 pending_runs 없음.
4. `cd product/face && npm test && npm run build`, `python3 -m unittest product.service.test_next_face`, `check_pr_docs`, `relayout --check`, `docgen --write` 뒤 `--check`.
