# guildops_v07

상태: `ax-guildops`의 스키마 `guildops_v07`. 결정 D58·D62·D64. 설계 `wiki/sources/docs/DB_TENANCY_v0.7.md`. `public` 초안 26표는 그대로 두고 이 스키마만 추가한다. Phase 0 잠금이 아니다.

대상 프로젝트는 조직 `guildops`의 `ax-guildops`만이다. `aheyabaraya_prod`는 GuildOps 데이터베이스가 아니다.

## 파일

| 파일 | 하는 일 |
| --- | --- |
| `001_tenancy.sql` | `create schema if not exists guildops_v07`와 묶음·하위 표, 복합 외래키, 기간 인덱스 |
| `002_rls.sql` | 길드 범위 표에 RLS, 멤버십 SELECT 정책, `anon`·`authenticated` 권한 회수. `public`은 건드리지 않는다 |
| `003_seed_synthetic.sql` | 게임 3, 길드 1씩, 합성 캐릭터 3씩, 일정과 참여. 이름은 `synthetic-*` |
| `004_demo_and_invites.sql` | `guilds.is_demo`, 초대 `character_id`, 데모 SELECT 정책, 합성 데모 길드 |
| `005_app_role.sql` | `guildops_app` 역할, `TO guildops_app` RLS, 세션·초대 디파이너 함수. 표 주인은 RLS를 건너뛰므로 앱이 `SET LOCAL ROLE`로 이 역할을 쓴다 |
| `006_usage_admin_only.sql` | `model_usage_logs`는 서비스 관리자만 읽는다 |
| `007_profiles_and_splits.sql` | 게임 프로필 칸, 분배·승인·반영 함수(`security invoker`). 잔여는 길드 잔여. 작성자 승인은 거절 |
| `008_seed_profiles.sql` | `python3 -m product.service.profile_seed`가 게임 JSON에서 만드는 멱등 시드. 등급·분류·클래스·전투력 이름. 실제 길드 기록이 아니다 |
| `016_read_models.sql` | 쓸 때 합계 표 `rm_*`, 트리거, `rebuild_read_models`. 금액은 반영된 원장만 |
| `017_face_read.sql` | 화면 한 장 `face_read`(invoker), 입찰 `auction_live`. 계약 `product/face/lib/contract/face_read.schema.json` |
| `018_login_role_default.sql` | `guildops_app_login`이 있으면 기본 역할을 `guildops_app`으로 둔다 |
| `038_upload_queue.sql` | 웹 업로드 대기열 `ingest_enqueue_upload`(플랜 23): 그 길드 총무·승인자만, 크기·zip 머리·진행 중 작업·보관 수 검사 뒤 `ingest_files`와 `ingest_jobs`에 쓴다. 앱 역할은 `ingest_files`를 읽지 못한다 |
| `040_reward_waits_roster.sql` | 참석자 없이 적은 보상의 조건 `events.reward_terms`(엔빵·전투력). `set_roster`가 실행 없는 행사의 조건을 첫 초안으로 돌려주고, `confirm_roster`가 조건만 있는 행사를 거절한다(F2) |
| `041_ratio_draft_any_guild.sql` | 분배 비율 초안 `propose_ratio_draft`: 승인된 시트 판, 작업 서버 시트 정책, 기본 방식(엔빵·전투력·참여·전투력 비율 합 100) 순으로 시작. `split_template_weights`(승인된 참여·전투력 비율의 몫), `distribution_policy_read`에 `basis`·`split_default`. 원격 미적용 |
| `042_auction_close_reasons.sql` | 경매 마감 이유: 유효 입찰이 B11로 모두 빠지면 `decided_by 'no_payable'`(`no_bids`는 유효 입찰이 없을 때만), 마감이 뺀 입찰자와 이유(`no_power`·`balance_short`)를 `auction_exclusions`에. `close_auction`은 019 본문에 기록만 더함. 원격 미적용 |
| `043_ratio_in_reward_drafts.sql` | 승인된 참여·전투력 비율이 보상 초안을 나눈다(G3, 규칙은 제안): `create_ratio_draft`(참여 w1%는 똑같이, 전투력 w2%는 마지막 전투력에 비례, 잔여는 길드, 판 번호를 `params`에 기록, 전투력 없으면 초안 없이 `reward_terms` `ratio_weights`), `split_weighted_pools`, `split_template_weights`를 같은 식으로, `settlement_run_basis`(화면의 방식·판 이름, 구성원은 반영된 줄만). 원격 미적용 |
| `044_job_runner.sql` | 작업은 보낸 서버에서만(G4): `ingest_jobs.runner`, 네 인자 `ingest_enqueue_upload`(면이 깨울 서버 이름), 두 인자 `ingest_claim_job`·`ingest_requeue_stale`과 세 인자 `ingest_job_rerun`은 자기 이름·이름 없는 작업만. 옛 서명은 이름 없는 작업만 다룬다. `ingest_job_read`에 `runner`. 권한은 그대로. 원격 미적용(적용 순서: 044 → 작업 서버 다시 배포 → 면) |
| `045_write_once.sql` | 되풀이 막기(G2): `write_guards`(RLS, 앱 권한 없음), `open_auction_once`(60초 안 같은 총무·아이템·종류·개수면 열린 그 경매), `request_withdrawal_once`(60초 안 같은 구성원·캐릭터·금액이면 요청 중인 그 요청), `claim_reward_record`·`release_reward_record`(보상 폼 키, 10분). 앞 함수는 바꾸지 않는다. 원격 미적용 |
| `046_sheet_combat_power.sql` | 전투력은 시트에서(H1): `combat_power_snapshots`에 출처 칸 `job_id`·`sheet_tab`·`sheet_cell`·`sheet_column`(시트 행은 필수), 열린 칸 `combat_power_sheet_gaps`(빈칸·0·숫자 아님·명단에 없는 이름 등, 0으로 저장하지 않음), 작업 서버 `ingest_job_store_power`(확정된 작업, 올린 사람이 그 길드 총무·승인자, 한 번만, 그 길드 캐릭터 이름만), 명단 읽기 `combat_power_roster`. 원격 미적용(적용 순서: 046 → 작업 서버 다시 배포 → 면) |
| `047_guild_uuid_case.sql` | `guild_uuid`가 슬러그를 uuid로 바꾸려다 실패하던 문제(색인 계획에서 순서 보장 없음): 형변환을 `case` 안으로 |
| `050_after_confirm_reads.sql` | 확정 업로드 뒤(QA 2026-12-01): 분배 비율은 총무 혼자 적용 `apply_ratio_draft`(D95, 총무만, 자기 초안도, 감사 `ratio_applied`, 029b의 승인자 ≠ 작성자 표 검사 삭제. 돈은 그대로 다른 승인자), 전투력 열 상태 `sheet_power_status`(구성원도, 최신 확정 작업의 `summary.power.status` 낱말만). 원격 미적용 |

시드는 실제 길드 기록이 아니다. 이미지·프롬프트·토큰 원문 칸은 없다.

## 적용

정적 검사 뒤에 한 번 실행한다. 링크된 프로젝트가 `ax-guildops`가 아니면 거절한다.

```sh
python3 check/check_v07_schema.py
./product/bin/guildops-v07-apply
GUILDOPS_V07_LIVE=1 python3 -m unittest product.service.test_v07_remote
```

사람이 min 승인한 범위는 이 스키마를 만드는 일이다. `public`을 바꾸거나 다른 프로젝트를 건드리는 승인이 아니다.

## 삭제

에이전트가 실행하지 않는다. 사람이 필요할 때만 `ax-guildops`에서 아래를 실행한다.

```sql
drop schema guildops_v07 cascade;
```


## 파일 전체 (적용 순서, `product/service/v07_apply.py`와 같다)

- `001_tenancy.sql`
- `002_rls.sql`
- `003_seed_synthetic.sql`
- `004_demo_and_invites.sql`
- `005_app_role.sql`
- `006_usage_admin_only.sql`
- `007_profiles_and_splits.sql`
- `008_seed_profiles.sql`
- `009_screenshot_writes.sql`
- `010_auctions.sql`
- `011_sheet_tabs.sql`
- `012_app_crypto_grants.sql`
- `013_auction_fixes.sql`
- `014_sheet_tab_calc_role.sql`
- `015_guild_slugs.sql`
- `016_read_models.sql`
- `017_face_read.sql`
- `018_login_role_default.sql`
- … `019`–`037`(`product/service/v07_apply.py`의 `APPLY_FILES`)
- `038_upload_queue.sql`
- `039_operator_chat.sql`
- `040_reward_waits_roster.sql`
- `041_ratio_draft_any_guild.sql`
- `042_auction_close_reasons.sql`
- `043_ratio_in_reward_drafts.sql` (042는 다른 갈래에 예약)
- `044_job_runner.sql`
- `045_write_once.sql` (042–044는 다른 갈래 몫)
- `046_sheet_combat_power.sql`
- `047_guild_uuid_case.sql`
- `048_sheet_binding_store.sql` (확정된 업로드 → 화면 칸·명단 후보, 작업 서버가 확정 직후 저장)
- `050_after_confirm_reads.sql` (049는 다른 갈래 몫. 비율 총무 적용, 전투력 열 상태)
- `051_member_own_sheet_rows.sql` (D96: 구성원은 확정 시트 표에서 자기 캐릭터 줄만, 잠정·이름 열 없는 표는 운영진만. 049·050은 다른 갈래 몫)
- `052_upload_chunks.sql` (시트 넣기를 1 MiB 조각으로: `ingest_upload_begin`→`ingest_upload_chunk`×n→`ingest_upload_tail`→`ingest_upload_finish`. 조각은 `ingest_uploads`·`ingest_upload_chunks`에 잠깐 두고, 끝에서 크기·sha256을 맞춘 뒤 044 `ingest_enqueue_upload`로 넘겨 같은 `ingest_files`·`ingest_jobs` 행을 쓴다. 작업 서버 `ingest_job_file` 그대로. 미완료 조각은 1시간 뒤 `ingest_files_expire`가 지운다. 적용 순서: 052 → 면 배포)
- `053_excluded_sheet_names.sql` (D97: 총무가 제외한 시트 이름은 다음 업로드에서 다시 후보가 되지 않음, `skipped_excluded`. 제외한 이름 보기·다시 후보로는 총무만. 052는 다른 갈래 몫)
- `054_power_side_by_side.sql` (나란히 놓인 공명방처럼 한 머리글 줄에 `이름 | 스펙` 묶음이 여럿인 전투력 표: `ingest_job_store_power`가 `columns`의 열을 모두 받는다. 052·053은 다른 갈래 몫)
- `056_binding_labels_own_rows.sql` (D96 보완, 2026-12-01: 확정 시트가 보여 주는 줄의 글자 칸(이름·머리글·합계·잠정 메모)을 `binding_labels`에 둔다. 작업 서버 `ingest_job_store_binding`이 같은 정의의 계산 행과 함께 갈아 끼운다(옛 업로드 이름이 남지 않음). `binding_cell_value`·`binding_text_cells`가 결과→입력→글자 순으로 읽고, `binding_screen_read`의 구성원 필터는 이름을 앞뒤 공백만 떼고 정확히 비교하며, 표 안에 이름 열이 없으면 같은 줄의 다른 열에서 찾는다. 운영진 규칙은 그대로)
- `057_pipeline_model_usage.sql` (D64, 2026-12-01: 시트 분석의 모델 호출을 호출마다 `model_usage_logs`에 남긴다. 새 열 `job_id`·`node`·`call_index`, 작업 서버 전용 `ingest_job_record_model_calls`(feature `mapping`, 작업의 길드). 같은 작업을 다시 써도 두 번 남지 않는다. 프롬프트·셀 값·이름은 없다)
- `058_member_side_by_side_groups.sql` (D96 보완, 2026-12-01 프리뷰 재시험: 한 시트 줄에 여러 묶음(공명방)이 나란히 있는 표에서 구성원이 다른 묶음의 이름·값과 근거를 보던 것. `binding_screen_read`가 첫 이름 줄 위(표 위 세 줄부터)에서 같은 라벨이 두 열 이상에 있는 줄을 라벨 줄로 보고, 이름 열 라벨이 놓인 열들을 묶음으로, 같은 자리에 같은 라벨이 되풀이되는 값 열을 묶음 칸으로 본다. 구성원은 자기 이름이 있는 묶음 칸만 받는다(합계 줄 없음). 묶음을 가르지 못하는 표와, 라벨 줄 없이 보이는 다른 열에 아는 이름이 있는 표는 운영진만 본다. 구성원 블록은 `own: true`이고 `cells`(근거)는 보여 주는 칸 주소만이다. 운영진 규칙은 그대로)
- `059_invite_character_link.sql` (2026-12-02 min "초대로 구성원↔캐릭터 연결": 총무가 화면에서 만든 초대가 캐릭터를 실을 수 있게 `insert_invite`가 그 캐릭터가 이 길드의 것이고 주인이 없는지 본다(`invite_character_missing`·`invite_character_taken`). `redeem_invite_create_session`은 캐릭터를 잠그고 그사이 주인이 생겼으면 거절한다(`invite_character_taken`, 아무것도 쓰지 않음). 예전처럼 주인이 있는 캐릭터의 초대로 그 주인으로 들어가지 않는다. 총무 전용 `member_link_read`(주인 없는 캐릭터·캐릭터 없는 구성원·연결된 구성원), `link_member_character`·`unlink_member_character`(구성원 한 명에 캐릭터 하나, 주인 둘 없음, `audit_events` `character_linked`·`character_unlinked`). 이름으로 맞추거나 자동 연결하지 않는다(D93))
- `060_reupload_binding_store.sql` (2026-12-02 프리뷰 `g-syn-web3`: 세 번째 업로드가 확정됐는데 화면 저장이 `calc_results` 고유 키에서 실패했다. 원인은 작업 서버 `build_payload`가 작업 폴더 `calc.sqlite`의 모든 정의를 읽은 것이라 거기서 고쳤다. `ingest_job_store_binding`은 056 본문에 더해, 아무것도 쓰기 전에 한 칸이 두 번(`duplicate_cell`)이나 같은 항목 id가 두 번(`duplicate_item`)이면 이름으로 거절한다(고르지 않음). 다음 업로드는 길드의 가장 새 바인딩이 되고 명단 후보·제외한 이름·캐릭터·전투력 기록은 지우지 않는다. `ingest_job_binding_failed`는 코드 전체(`[a-z0-9_:.-]` 80자)와 제약 이름을 받는 세 인자 판을 더하고, 048의 두 인자 호출은 그대로 돈다)
- `061_member_contribution_ledger_own.sql` (D96 보완, 2026-12-02 실제 시트 프리뷰: 구성원이 길드관리 › 기여에서 명단 전원의 포인트, 은행관리 › 입출금에서 다른 참석자 이름을 보던 것. `face_read`(029 본문 그대로)가 구성원에게 기여는 자기가 주인인 캐릭터 줄만, 입출금(`credit`)·지원(`adjustment`)은 자기 캐릭터 줄과 캐릭터 없는 길드 줄만 준다. 총무·승인자, 명단, 합계, 길드창고는 그대로. 표·권한·서명 변경 없음, 면 다시 배포 불필요)
- `063_operator_only_upload.sql` (D100, 2026-12-02 min "승인자라는 건 제외합니다": 시트 넣기는 총무만. `ingest_enqueue_upload`(044 네 인자, 038 세 인자 판은 이것을 부름)·`ingest_upload_begin`·`ingest_upload_owned`(052, 조각·끝·취소가 거침)를 본문 그대로 다시 만들고 역할 검사만 `operator`로 바꿨다. 승인자는 `not_staff`(면은 403). 돈의 다른 승인자 규칙과 승인자의 읽기는 그대로. 표·권한·서명 변경 없음. 062는 다른 갈래 몫)
- `064_job_write_guard_binding_retry.sql` (2026-12-02 NEXT 0·3: 작업 서버 전용 `ingest_guild_job_mark`(길드 slug·runner → 그 길드에 도는 작업이 있는지와 작업이 잡히거나 끝날 때마다 바뀌는 표지, 기록 쓰기 409 판정용)와 `ingest_job_binding_missing`(확정·`unchanged` 작업의 확정 해시 바인딩이 길드에 없는지). `ingest_job_store_binding`은 060 본문에 더해 `unchanged` 작업을 그 해시 바인딩이 없을 때만 받고(있으면 `binding_present`), `ingest_job_binding_failed`는 `unchanged` 작업에도 실패 메모를 남긴다. 062·063은 다른 갈래 몫. 면 다시 배포 불필요, 작업 서버 다시 배포 필요)
- `065_screenshot_read_worker.sql` (2026-12-02, D53·D61·D64·D65·D70: 배포 면의 스크린샷 읽기를 작업 서버가 한다. 작업 서버 전용 `screenshot_read_admit_worker`(없는 길드·다른 게임·그 길드 총무도 관리자도 아닌 사용자를 모델 호출 전에 거절)와 `screenshot_usage_record_worker`(feature `screenshot_read` 고정, 사용자는 그 길드 구성원일 때만, 개수와 코드만). 039 `model_usage_record_worker`는 `operator_chat`만 그대로. 표·RLS 변경 없음. Modal 배포 전에 적용한다)
- `066_labels_capped_issue.sql` (2026-12-02, NEXT 2: `ingest_issues` 종류에 `labels_capped`를 더함. 확정 시트의 글자 칸이 한도(40만 칸·16 MB)를 넘으면 조용히 버리지 않고 「처리할 것」에 알림. 049 목록 + 이 종류만, 표·함수 변경 없음. 062–065는 다른 갈래 몫. Modal 작업 서버 배포 전에 적용)
- `068_sheet_link_intake.sql` (2026-12-03, D108: 시트 넣기를 구글 시트 링크로. `ingest_sheet_links`(길드에 하나: 시트 id·마지막 가져온 때·sha256·작업·결과, RLS, 앱·일꾼 표 권한 없음), `ingest_uploads.sheet_id`. 일꾼 전용 `ingest_sheet_link_prepare`(가져오기 전: 총무·데모 아님·진행 중 작업 없음·보관 5 미만, 빈 시트면 남은 링크)·`ingest_sheet_link_begin`(길드의 마지막 끝난 작업과 같은 sha256이면 `unchanged`, 아니면 052 `ingest_upload_begin`)·`ingest_sheet_link_chunk`·`ingest_sheet_link_finish`(052 finish → 063 `ingest_enqueue_upload`, 링크 줄 씀): 자기 트랜잭션에서 `app.user_id`를 그 총무로 두고 052·063 함수를 부른다. 앱 역할 `ingest_sheet_link_read`(총무만, 시트 id 없음). 052·063·064 뒤. 작업 서버·면 다시 배포 필요)
- `069_pending_author_name.sql` (2026-12-03, ui-21, D16: 승인 카드가 만든 사람을 역할로만 「총무가 만듦」이라고 쓰던 것. `face_read`(061 본문 그대로) 총무·승인자 `staff.pending_runs` 줄마다 `author_name`: 그 길드에서 작성자(`settlement_runs.created_by`)가 주인인 캐릭터 이름, 여럿이면 이름 순 첫째, 없으면 null. 구성원 응답의 `staff`는 그대로 null. 표·권한·grant·다른 칸 변경 없음. 068 뒤. 면 다시 배포 필요, 원격 미적용)

## 로컬 Postgres로 먼저 확인

원격에 적용하기 전에 버리는 로컬 DB에서 001부터 순서대로 적용하고 SQL 테스트를 돌린다. 합성 시드만 쓴다.

```sh
brew install postgresql@17
initdb -D <임시>/data -U postgres --auth=trust
LC_ALL=en_US.UTF-8 pg_ctl -D <임시>/data -o "-p 54329 -c listen_addresses=127.0.0.1 -c unix_socket_directories=''" start
psql -h 127.0.0.1 -p 54329 -U postgres -c "create database guildops" \
  -c "create role anon nologin; create role authenticated nologin; create role service_role nologin"   # Supabase 기본 역할 대신
psql ... -d guildops -c "create schema extensions; create extension pgcrypto with schema extensions"
# product.service.v07_apply.APPLY_FILES 순서로 psql -v ON_ERROR_STOP=1 -f
GUILDOPS_V07_LIVE=1 GUILDOPS_V07_LOCAL_DSN=postgres://postgres@127.0.0.1:54329/guildops \
  python3 -m unittest product.service.test_v07_remote product.service.test_v07_session_remote \
  product.service.test_v07_splits_remote product.service.test_v07_auctions_remote \
  product.service.test_v07_intake_remote product.service.test_v07_read_models_remote \
  product.service.test_v07_hardening_remote product.service.test_v07_platform_remote
```

`GUILDOPS_V07_LOCAL_DSN`은 `127.0.0.1`·`localhost`만 받는다(`product/service/store.py` `local_dsn`). 2026-11-27 기준 001–025 적용 성공, SQL 테스트 48개 통과(023–025 시나리오 `test_v07_platform_remote` 5개 포함).

