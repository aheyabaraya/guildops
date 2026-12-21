# 아키텍처 흐름 — 기본 가지 로컬 초안

기준: 파운데이션 `0.2.8`. 이 파일은 **지금 코드가 도는 흐름**이다. v0.4 설계서 10절이 이름만 적어 둔 배포형 `ARCHITECTURE.md`(FE, API, worker, Discord, 공식 일정, 배포)는 저장소에 없다. 최종 설계 목적지는 `wiki/sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md`다. 면 잠금은 v0.5, 스택 분리는 v0.6 추가본이다. 그 파일들을 덮어쓰지 않는다.

v0.7 DB의 최종 표·열·외래키·RLS·함수 권한·트리거는 코드에서 만든 `wiki/sources/docs/generated/DB_SCHEMA.md`, 폴더 구조는 `wiki/sources/docs/generated/CODE_TREE.md`다(CI가 코드와 같은지 검사). 맨 위 폴더가 곧 묶음이다: `product/`(face·service·db·bin), `ax-agent/`, `examples/`, `check/`·`.github/`, `wiki/`, `goals/`. Python 패키지는 `product.service`·`examples.adapters`이고 저장소 루트에서 `python3 -m product.service.<모듈>`로 돈다. Next 면은 `product/face`에서 돌고 저장소 루트를 `../..`로 본다(파일 추적 루트, Python 하위 프로세스 작업 폴더).

같이 보는 짝: 기능명세 `wiki/sources/docs/FUNCTIONAL_SPEC.md`, 요구사항 `wiki/sources/docs/REQUIREMENTS.md`, 칸 규격 `wiki/sources/docs/DASHBOARD_SPEC.md`. 표 설명은 `examples/db/draft/REVIEW.md`.

로컬 확인: `./product/bin/guildops serve` → `http://127.0.0.1:8765`. 기본은 프로세스 안 SQLite다. Discord 로그인은 없다.

## 화면과 역할

```mermaid
flowchart LR
  entry["GET / 게임·역할 입장"]
  login["POST /login 쿠키"]
  dash["GET /g/{guild} 7일 대시보드"]
  event["GET /g/{guild}/e/{event} 배분 결과"]
  bank["GET /g/{guild}/bank"]
  raid["GET /g/{guild}/raid"]

  entry --> login --> dash
  dash --> event
  bank -->|"302 #tab-bank"| dash
  raid -->|"302 #week-raids"| dash
```

| 역할 | 합성 사용자 | 홈에서 하는 일 |
| --- | --- | --- |
| 총무 `operator` | `u-zeus-op` | 시트 연결, 오늘 보탐 초안, 반영 |
| 승인자 `approver` | `u-zeus-ap` | 초안 승인. 작성자와 같으면 거절 |
| 구성원 `member` | `u-zeus-mem` | 반영된 몫·은행·전투력·이번 주. 엔빵 폼 없음 |
| 다른 길드 / 밖 | `u-lords-mem`, outsider | 금액 없이 거절 |

제우스 길드 id는 `g-zeus`. 로드나인·히트2도 같은 세 역할이 있다.

## 데이터가 표로 가는 길

시트 문장은 지시가 아니다. 어댑터는 제안을 만들고, 계약 검사가 거부하거나 대기시킨다. 금액은 초안 → 다른 사람 승인 → 반영 뒤에만 원장에 들어간다.

```mermaid
flowchart TD
  xlsx["로컬 xlsx 또는 시트 id"]
  connect["POST /g/{guild}/connect 총무만"]
  src["source_workbooks"]
  adapter["examples/adapters/zeus · lordsnine · hit2"]
  check["check/check_mapping_proposal.py"]
  rejected["import_batches rejected. 이벤트 없음"]
  pending["import_batches review_required"]
  approveMap["다른 approver의 매핑 승인"]
  specs["character_specs 전투력·포인트. amount_effect none"]
  rec["events · participations · trades"]
  tonight["POST /tonight 총무 엔빵 초안"]
  draft["settlement_runs draft"]
  approveRun["다른 approver 승인"]
  post["post_settlement"]
  ledger["ledger_entries credit + remainder"]
  dash["dashboard_view GET만 DB"]

  xlsx --> connect --> src
  src -->|"기록 POST만 다시 연다"| adapter
  adapter --> check
  check -->|거부| rejected
  check -->|통과| pending --> approveMap
  approveMap --> rec
  approveMap --> specs
  tonight --> draft --> approveRun --> post --> ledger
  rec --> dash
  specs --> dash
  ledger --> dash
  src -->|"GET은 파일을 다시 열지 않음"| dash
```

전투력과 포인트는 스펙/기여 필드다. 원장 credit이 아니다. 칸이 없으면 `unconnected`이지 0이 아니다.

## 저장 — SQLite와 DualConn

기본 `./product/bin/guildops serve`는 메모리 SQLite다. 시작 때 `examples/db/draft/schema.sql`과 `scenario_month.sql`을 넣는다. 연결된 로컬 xlsx가 있으면 그때 한 번 읽는다.

`./product/bin/guildops serve --remote`는 조직 `guildops`의 `ax-guildops`가 진실이다. 조회는 로컬 캐시, 쓰기는 커밋 때 `supabase db query --linked`로 원격에 남는다. 시작 때 로컬 xlsx를 원격에 올리지 않는다. `aheyabaraya_prod`는 거절한다.

```mermaid
flowchart TB
  subgraph localServe ["product/bin/guildops serve 기본"]
    web1["product/service/web.py"]
    mem["메모리 SQLite"]
    schema["examples/db/draft/schema.sql"]
    month["scenario_month.sql"]
    web1 --> mem
    schema --> mem
    month --> mem
  end

  subgraph remoteServe ["product/bin/guildops serve --remote"]
    web2["product/service/web.py"]
    dual["DualConn"]
    cache["SQLite 캐시 SELECT"]
    pending["INSERT UPDATE DELETE 대기"]
    cli["supabase db query --linked"]
    remote["ax-guildops Postgres 표 26"]
    rls["RLS. anon 권한 없음"]
    web2 --> dual
    dual --> cache
    dual -->|"쓰기 SQL"| pending
    pending -->|"commit / with 종료"| cli --> remote
    remote -->|"시작 때 dump"| cache
    rls --> remote
  end
```

GET은 DualConn에서 원격을 다시 치지 않는다. 보탐·반영 POST의 쓰기는 커밋 때 원격에 간다. `executescript`는 DualConn에서 거절한다.

v0.7 테넌트 SQL은 `product/db/v07/`이다. 적용은 `./product/bin/guildops-v07-apply`가 링크된 `ax-guildops`에 스키마 `guildops_v07`만 만든다. `public` 26표는 그대로다. 묶음 표는 UUID, 하위 표는 bigint identity, 길드 안 참조는 복합 외래키다. 세션 표는 `token_hash`만 둔다. 모델 호출은 `model_usage_logs`에 토큰·비용만 남긴다. 게임 프로필 시드는 `008_seed_profiles.sql`이다. 분배·승인·반영은 `007_profiles_and_splits.sql`의 invoker 함수다. 기본 `serve`는 아직 SQLite 초안을 읽는다. `007`/`008`은 이 변경에서 원격 적용하지 않았다.

## 표 묶음

게임마다 데이터베이스를 복제하지 않는다. 표 이름은 SQLite · Prisma · `examples/db/review/apply.sql`이 같다. Phase 0 잠금이 아니다.

```mermaid
erDiagram
  games ||--o{ guilds : has
  guilds ||--o{ memberships : has
  users ||--o{ memberships : has
  guilds ||--o{ characters : has
  guilds ||--o{ source_workbooks : connect
  characters ||--o{ character_specs : spec
  guilds ||--o{ events : schedule
  events ||--o{ participations : attend
  events ||--o{ settlement_runs : split
  settlement_runs ||--o{ settlement_lines : line
  settlement_runs ||--o{ ledger_entries : post
  import_batches ||--o{ validation_issues : issue
  import_batches ||--o{ source_refs : cell
```

| 묶음 | 표 | 화면에서 |
| --- | --- | --- |
| 범위 | `games` `guilds` `users` `memberships` `characters` | 입장, 길드 막기 |
| 연결 | `source_workbooks` | 총무 연결. GET은 이 표만 보고 파일을 다시 안 연다 |
| 스펙 | `character_specs` | 전투력·포인트. 원장 아님 |
| 일정 | `events` `participations` | 이번 주 보탐, 참석 |
| 가져오기 | `import_batches` `source_refs` `validation_issues` | 검토 칸 |
| 정산 | `settlement_runs` `settlement_lines` `ledger_entries` | 몫·은행. 잔여는 `remainder` |
| 거래 | `trades` | 수식 글. 계산하지 않음 |
| 감사 | `audit_events` | 누가 무엇을 |

초안에만 있고 값이 비거나 검토인 표: `aliases` `character_links` `evidence` `items` `loot_records` `payouts` `opening_balances`. `discord_accounts`는 없다.

## 조회와 기록

```mermaid
sequenceDiagram
  participant U as 브라우저
  participant W as web.py
  participant D as SQLite 또는 DualConn 캐시
  participant X as xlsx 또는 Sheets
  participant R as ax-guildops

  U->>W: GET /g/g-zeus
  W->>D: dashboard_view
  D-->>W: 반영된 몫·은행·스펙
  W-->>U: HTML
  Note over W,X: GET은 시트를 열지 않는다

  U->>W: POST /g/g-zeus/tonight 총무
  W->>D: settlement_runs draft
  opt 연결됨
    W->>X: 참석·내판 칸만
  end
  opt serve --remote
    W->>R: commit 때 INSERT
  end
  W-->>U: 초안. 원장 아님
```

시트 MCP 도구는 `connect_sheet` `pull_sheet` `record_participation` `record_sale`이다. 원장 반영 도구와 은행 합계 칸 쓰기는 거절한다.

## 구성

| 조각 | 하는 일 |
| --- | --- |
| `product/face/` | 로컬 Next 면. `./product/bin/guildops-face`는 127.0.0.1만 연다. 데이터 층 `product/face/lib/data/`(fixture / postgres `guildops_v07`). 세션 쿠키와 초대 링크. 서비스 관리자 `/admin/usage`. 총무 보탐은 시스템이 초안을 계산하고, 구성원은 반영된 줄만 본다 |
| `product/service/web.py` | `/` 입장, `/g/{guild}` 7일 대시보드, `/e/{event}` 배분. `/bank` `/raid`는 대시보드 칸. 제품 면에서 빼는 일은 플랜 12 뒤 |
| `product/service/pipeline.py` | 적재, 승인, 균등 분배, 반영, 정정, `dashboard_view` |
| `product/service/store.py` | 기본 메모리 SQLite. `GUILDOPS_STORE=remote`이면 DualConn |
| `product/service/ingest.py` | 총무 연결·기록 POST만 시트를 연다 |
| `product/service/chat.py` | 칸 요약. 승인·원장·병합 거절 |
| `examples/adapters/` | 게임별 셀 → 제안. 전투력은 스펙 |
| `check/check_mapping_proposal.py` | allowlist, 출처, 승인된 금액 오인 거부 |
| `examples/db/draft/schema.sql` | 로컬 초안 표 |
| `examples/db/review/apply.sql` | `ax-guildops` `public` DDL. INSERT 없음 |
| `product/db/v07/` | `guildops_v07` 테넌트 DDL·RLS·합성 시드·데모 길드(`004_demo_and_invites.sql`)·앱 역할(`005_app_role.sql`) |
| `ax-agent/feature-context/features/` | 제품 팩. `./product/bin/grok-feature` |
| `ax-agent/` | 제작 그래프. `serve`는 호출하지 않는다 |

## 이 기본 가지의 실행 경로에 없는 것

Discord OAuth, 봇, OCR, 공식 게임 API 클라이언트, 공개 URL, 측정 수집. 모델 팩을 붙여 금액을 승인하는 호출도 없다. 노드 검사기는 모델을 호출하지 않는다. Postgres `equal_split` 함수는 아직 없다. `dashboard_view` JSON 진입점도 아직 없다.

## Next 면

목표 스택은 `wiki/sources/implementation/GuildOps_AX_Service_Face_Next_and_SQL_v0.6.md`다. 로컬 면은 `product/face/`다. `./product/bin/guildops-face`는 `127.0.0.1:3456`만 연다. 작업 화면은 `/g/[guild]` 하나이고 세션 역할과 질의 `area`·`tab`·`period`로 내 현황과 길드관리·은행관리·기타메모, 총무·승인자 칸을 가린다. 페이지 읽기는 `faceRead` 한 번이다. postgres는 `guildops_v07.face_read` 한 문장이고, 픽스처는 같은 계약 JSON이다. Vercel 함수 지역은 DB와 같은 `sin1`이다. 구성원은 그 영역에서 반영된 값만 본다. 총무 보탐은 `create_split_draft` 초안을 보여 주고, 승인자가 원장에 넣는다. `product/service/web.py` HTML과 SQLite/DualConn은 남아 있다. 열린 플랜은 `goals/v0.7-direction.md`다. JSON은 플랜 11, SQL 분배는 플랜 16이다. 한 번 읽기와 캐시는 플랜 20b다.

거절 모달은 클라이언트 한 곳(`features/shell/RefusalGuard.js`)에서 `data-refusal-form` 폼의 제출을 가로챈다. 같은 POST를 `fetch`로 보내고, 303이면 응답 주소로 옮기며, 403·400이면 거절 화면의 첫 문장만 모달에 싣는다. 서버는 상태 코드와 원장을 그대로 두므로 JS가 꺼져 있으면 돌아가기 링크가 있는 거절 화면이 남는다.

LIVE 결과 흐름(로컬): `var/ax-pipeline/<길드>/packets/<길드>/CURRENT`가 가리키는 확정 분류와 `calc.sqlite`를 `product.service.binding_view`가 읽어 JSON으로 낸다. `page.js`가 `lib/binding/live.js`로 부르고, 표는 원본 보기 격자(`SourceTabs`)만 그린다. `BoundSheets`는 구성원 은행의 D96 안내 한 줄만 남긴다. 접수 작업은 `jobs_view`가 가장 새 `runs/`의 `run.json`을 읽는다. 두 경로 모두 환경 `GUILDOPS_FACE_LIVE=1`에서만 돈다. 포스트그레스 쪽은 같은 규칙을 028 함수로 가진다. `binding_load`가 var의 확정 결과를 localhost 데이터베이스에 쓰고, `binding_screen_read`와 `export_rows`가 행위자와 멤버십을 먼저 본 뒤 거른다. 051부터 `binding_screen_read`는 구성원에게 표마다 이름 열(`binding_text_cells`로 찾음)이 내 캐릭터 이름과 같은 줄·머리글·합계 줄만 내고, 이름 열이 없거나 잠정 계산인 표는 `member_scope.hidden_screens`로만 센다. 면은 `cleanMemberScope` → `BoundSheets`의 안내로 그린다. 파이썬 경로와 SQL 경로의 블록 대조는 `test_binding_parity`가 한다. 임시 사진은 `temp_images` 표를 함수로만 쓴다(029). 분배 비율은 `distribution_policy_versions`(029b)가 승인 기록을 쓰고, A의 작업 서버 `POST /policy/apply`가 값을 바꾼 뒤에만 승인이 기록된다. 저장소 쪽 `guild_policies`는 승인된 판의 거울이다. 초안의 시작점은 041 `propose_ratio_draft`가 정한다(승인된 시트 판 → 앱 서버가 읽은 작업 서버 시트 정책 → 기본 방식). 기본 방식 초안은 작업 서버를 거치지 않고, 승인된 방식이 다음 보상 초안의 기본 방식이 된다.

배포 쿠키 `__Host-go_session`(로컬 `go_session`, 14일)은 sha256 해시로 `sessions`를 찾고, `requireGuildRole`이 멤버십 역할을 판정한다. `GET /invite/[token]`은 확인만 하고, `POST /invite`가 `redeem_invite_create_session`으로 세션을 만들고 `/g/<slug>?welcome=1`로 보낸다(첫 화면 한 줄, D110). 초대 링크는 총무가 명단 「초대」 시트에서 만든다. 메뉴의 「할 일」 숫자는 껍질이 `operator_inbox_read`(와 총무는 시트 후보 읽기)로 센다. 앱은 `insert_session`을 부르지 않는다. 다른 길드 멤버의 길드 읽기는 404다. 데모 길드는 세션 없이 읽는다(픽스처만, 운영 DB에는 없다). 공개 샘플 길드 `g-showcase`는 `/try`의 짧은 세션으로 들어간다(D107, 아래 「공개 샘플 길드」). 서비스 관리자(`users.is_admin`)만 `/admin/usage`를 본다. 길드 역할은 404다. 데이터 층 `getStore()`는 `GUILDOPS_DATABASE_URL`이 있으면 `postgres`(`guildops_v07`, 트랜잭션마다 `set local role guildops_app`와 `app.user_id`), 없으면 `fixture`다.

```mermaid
flowchart LR
  cookie["쿠키 __Host-go_session / go_session"] --> store["product/face/lib/data"]
  store --> fixture["fixture 합성"]
  store --> v07["postgres guildops_v07"]
  nextFace["Next 면 로컬"] --> store
  jsonView["dashboard_view JSON"]
  pg["Postgres ax-guildops"]
  adapters["Python 어댑터·계약·챗봇"]

  nextFace --> jsonView --> pg
  adapters -->|"xlsx 제안"| pg
  adapters -->|"칸 요약"| nextFace
  v07 --> pg
```

| 층 | 목표 | 지금 |
| --- | --- | --- |
| 면 | Next.js. 일반 CSS. 칸은 `DASHBOARD_SPEC.md`. 작업 화면은 `SCREEN_DESIGN.md`(D57). 탭으로 칸을 가린다 | `product/face/`. `/` 입장, `/g/[guild]` 작업 화면(`faceRead` 한 번, 영역 이동은 `next/link`). bank·raid는 리다이렉트, 쓰기는 POST 뒤 `revalidateTag`. 함수 지역 `sin1`. 세션·초대·데모는 플랜 15a. `/admin/usage`는 플랜 15b. 보탐 분배 방식은 플랜 16. 스크린샷 읽기는 플랜 17. `product/service/web.py` HTML은 남아 있다 |
| 권한 | 세션 쿠키 → 해시 → 사용자 → 멤버십 → 역할. 길드 읽기 비멤버는 404. RLS는 `guildops_app` + `app.user_id`. 사용량 화면은 `is_admin` | `product/face/lib/data/session.js` `requireGuildRole`·`requireAdmin`. 초대 사용은 `redeem_invite_create_session`. postgres 트랜잭션은 `set local role guildops_app`. Discord OAuth는 없다 |
| 돈·조회 | Postgres 분배 함수, 길드 잔여, `approver_must_differ`, 원장 반영, `dashboard_view` 읽기 | `product/db/v07/007_profiles_and_splits.sql` invoker 함수. Next postgres는 그 함수를 부른다. 픽스처 JS는 면 검사용. 로컬 `serve`는 `product/service/pipeline.py` + SQLite. DualConn은 로컬 CLI. `007`/`008`/`009`는 이 변경에서 원격 적용하지 않았다 |
| 시트·AI | `examples/adapters/`, `check/check_mapping_proposal.py`, Grok 팩, 스크린샷 읽기 | 시트는 같음. 스크린샷은 `product/face/lib/screenshot/read.js`. 로컬 `claude_cli`, 배포 `job_server`(2026-12-02: 면 → 작업 서버 `POST /screenshot/read`(`ax-agent/jobserver/screenshot.py`) → Anthropic API, 키는 작업 서버 Secret에만, 길드 검사와 사용 기록은 SQL 065), 작업 서버 주소가 없는 Vercel은 `anthropic_api`. 작업 서버는 같은 팩을 디스크(`/app/ax-agent/...`, Modal 이미지의 `ax-agent` 마운트)에서 읽는다. 팩은 `ax-agent/feature-context/features/screenshot-read/`. 면은 그 팩을 빌드 전 `product/face/lib/screenshot/pack.generated.js`로 옮겨 번들에 넣는다(Vercel 함수에는 `product/face` 밖 파일이 없다). 이미지는 요청 안에만 있고 저장하지 않는다. 호출은 `model_usage_logs`에 남는다 |

페이지 배치는 `SCREEN_DESIGN.md`다. Next 화면의 공통 제목, 지표, 상태, 빈 목록과 버튼은 `product/face/components/ui/`에서 렌더한다. 테마와 포커스, 모바일 터치 높이는 `product/face/app/globals.css`에서 적용한다. `product/face/features/shell/`은 서버에서 받은 역할과 조회 조건으로 위치 줄, 기간 줄, 탐색 링크를 구성한다. 펼침 메뉴는 기본 HTML `details`를 사용한다. D47 캡처 구역은 철회다. 공개 URL은 없다. Vercel 프로젝트는 플랜 15에서 만든다.

내 현황의 `HomeArea`는 서버의 `data.chips`와 활동 목록을 렌더한다. 셸이 넘긴 조회 조건으로 기존 `faceHref`를 써서 입찰 주소를 만든다. P0-4(2026-12-03): 페이지(`app/g/[guild]/page.js`)는 `area=home`일 때 같은 세션·기간으로 `face_read` guild/raids와 bank/split을 함께 읽고(캐시 경로 그대로) `settlement_run_basis`로 방식 이름을 붙여, 복사한 응답의 `data.line_basis`에 둔다(`features/home/basis.js`). `features/home/ledger.js`가 행사·원장 줄을 한 목록으로 합치고 줄마다 계산(보상 ÷ 인원)을 만든다. 금액은 모두 반영된 값이고 화면은 금액을 만들지 않는다.

은행관리(P1-3, 2026-12-03)는 탭 「내 은행」(`tab=personal`, 저장소 `bankPersonal` 읽기)과 「길드 은행」이다. 길드 은행의 칩 값이 URL `tab`이자 `face_read` 탭(`split`·`sales`·`ledger`·`support`·`warehouse`)이라 칩 하나에 읽기 하나다. 검산은 기타메모로 옮겼다: `app/g/[guild]/page.js`의 `contractAreaTab`이 옛 `tab=checks`를 `area=memo`로 읽고, `area=memo`이고 역할이 총무·승인자면 같은 세션·기간으로 `face_read` bank/checks를 한 번 더 읽어 메모 응답 사본의 `checks`에 붙인다(캐시 응답 그대로, 실패하면 없이). 구성원에게는 그 읽기를 하지 않는다. `lib/query.js` `resolveView`도 같은 연결을 한다.

길드관리 서버 화면은 표시용 명단 필드를 골라 `RosterTable`에 전달한다. 이름·클래스 필터, 정렬, 상세 선택은 브라우저의 현재 명단에 적용한다. `SourceTabs`는 기존 읽기 전용 시트 GET을 사용한다.

은행 서버 화면은 정산 상세에 필요한 필드와 반영된 금액만 브라우저 표에 넘긴다. 상세는 현재 행 데이터로 열리며 조회를 추가하지 않는다.

메모의 공개 범위와 검토 상태는 표시 헬퍼로 렌더한다. 초대 확인과 직접 응답 페이지는 기존 HTML 템플릿의 인라인 라이트·다크 스타일을 쓴다.

`ScreenshotDrop`은 브라우저에서 파일을 기존 multipart 폼으로 제출한다. 보탐과 전투력 페이지는 서버가 받은 결과를 기존 확인 HTML과 스냅샷 영역에 보여 준다.

`IntakeScreen`은 기존 preview, 미배치 수, 요청 중 상태에 따라 업로드·배치·확정 화면을 그린다. 영역 버튼은 기존 intake 배치 요청을 쓴다.

### 쓰기 한 번 (G2)

브라우저: 제출 → `lib/submit-lock.js`(문서에 한 번, `RefusalGuard`의 `mountSubmitLock`) → 폼 잠금 → `fetch` POST(`data-refusal-form`, 헤더 `x-guildops-submit: 1`) 또는 브라우저 POST → 라우트 → `redirectFace`: 잠금의 요청이면 200 `{location, notice}`, 아니면 303 → 결과 문장 표시 → `location.assign(location)` 한 번(12초 안에 화면이 안 바뀌면 잠금 풀고 링크). 잠금 해제: 거절·오류·45초 시간 초과·`pageshow`·화면 안 경로 변경. 라우트: 경매 열기 → `guildops_v07.open_auction_once` → (60초 안 같은 열린 경매면 그것, 아니면) `open_auction`. 출금 요청 → `request_withdrawal_once` → `request_withdrawal`. 보상 적기 → `claim_reward_record(폼 키)` → `recordAttendance` → 실패면 `release_reward_record`. 감싼 함수는 `write_guards`(RLS, 앱 권한 없음)에 남기고 길드·사람·작업마다 트랜잭션 잠금을 잡는다(SQL 045).

### 공개 샘플 길드 (D107, SQL 067)

`/try` → 역할 버튼(같은 출처 POST `/try/enter`) → `lib/showcase-flow.js` → `createShowcaseSession` → `guildops_v07.showcase_create_session`(advisory 잠금, IP별·하루 `auth_attempts` kind `showcase`, 만료 두 시간으로 자름, provider `showcase`) → 세션 쿠키(Max-Age 7200) → `/g/g-showcase`. 그다음은 보통 세션과 같다: `requireGuildRole`이 멤버십을 보고, 샘플 사용자 셋(`showcase_users`)은 `g-showcase` 구성원뿐이다. 페이지는 `store.getGuild`의 `isShowcase`(067 `guilds.is_showcase`, 검사 제약으로 슬러그 `g-showcase`에만)로 배너를 그린다. 모델 호출 앞(조각 업로드 begin·whole, 한 번 업로드, 총무 AI 메시지·첨부, 스크린샷 읽기)에 `showcaseModelGate`가 `g-showcase` 참조일 때만 `showcase_quota_take`(길드·KST 날짜·종류마다 한 줄, 한도 아래일 때만 +1)를 부른다. 시드는 소유자 함수 `showcase_reset`(`guild_id` 칸이 있는 표를 FK 순서가 맞을 때까지 되풀이해 지움, 확정 명단을 먼저 엶)·`showcase_seed_session`·`showcase_link_characters`·`showcase_usage_clear`와 작업 서버 `POST /showcase/reset`(토큰, 고정 참조 두 개의 작업 폴더·대화 폴더만, Modal에서는 볼륨을 다시 읽고 지운 뒤 커밋)을 쓰고, 나머지는 면의 HTTP 경로로 한다.

```mermaid
flowchart LR
  visitor["채용담당자"] --> tryPage["/try 역할 고르기"]
  tryPage -->|"POST /try/enter"| create["showcase_create_session<br/>IP·하루 한도, 2시간"]
  create --> face["/g/g-showcase<br/>배너 · 역할 바꾸기"]
  face -->|"모델 호출 앞"| quota["showcase_quota_take<br/>시트·AI·스샷 하루 횟수"]
  quota --> job["작업 서버(Modal)"]
  seed["guildops-showcase-seed"] -->|"SQL 067 reset"| db["ax-guildops"]
  seed -->|"POST /showcase/reset"| job
  seed -->|"앱 경로 그대로"| face
```

## 2차 시트 그대로 (F0)

워크북 → `product.service.sheet_inventory`(표준 라이브러리 zip·XML, 값 없음) → `var/sheet-inventory.json` → `check_node_output.py --artifact sheet_inventory`. 이 산출물이 `evidence` 노드의 work_unit `sheet_inventory`다. 다음 F1 검사기(`findings`, work_unit `sheet_fidelity_check`)는 워크북 → `product.service.sheet_fidelity`(엔진 `product/service/formula/`) → `var/sheet-fidelity.json` → `check_node_output.py --artifact fidelity_report`다. 계산 엔진은 저장소 안 자체 구현(D78)이고, 서비스 계산은 같은 엔진이 쓸 때 다시 계산하고 결과를 DB에 저장한다(D80): 워크북 → `product.service.calc_runtime load`(정의·수식·입력·결과 저장) → 입력 변경 `set`(의존 수식만 재계산) → `verify`(사슬 검사). 화면은 저장된 결과를 읽는다. `classify_frame.placement`는 `name_contains`로 이름 일부만 맞아도 자리를 정한다. 제우스 작업시트는 검토다. 추적 파일의 탭 이름에는 개인 이름 접두가 없다.

## 3차 갈래 B — 공동 콘텐츠 보상 (D84)

보상 등록 화면의 `content_kind`(`boss`|`siege`) → `screenshot/confirm` 또는 `tonight` 경로가 값 검사(목록 밖 400) → 스토어 `recordAttendance`가 `events.content_kind`에 저장 → 분배 초안은 보탐과 같은 경로 → `face_read`가 참여 기록·분배·승인 대기 줄에 `content_kind`를 싣는다(`product/db/v07/023_content_kind.sql`, 원격 적용 안 함). 참여 탭은 같은 `face_read` 응답에 행별 `attended_me`, 총무·승인자만 `roster`, `summary`(기간·전체 개수)를 싣고 화면이 역할에 따라 `명단 기록`/`참여 내역`으로 그린다. `POST /roster`는 `recordAttendance(rosterOnly)`로 이벤트·참여만 쓴다. 명단 상태는 `events.roster_status`이고, 참여 줄 잠금과 승인 전 확정 요구는 DB 트리거(`024_roster_states.sql`)가 지킨다. 명단 고치기는 `set_roster`(승인 전 초안 삭제·반환) → 스토어가 `create_split_draft`로 같은 방식 재계산. 참석자 없이 적은 엔빵·전투력 보상은 `recordAttendance`가 `events.reward_terms`에 조건만 쓰고, 실행이 없는 행사의 `set_roster`가 그 조건을 `from_terms` 초안으로 돌려줘 같은 `create_split_draft`로 만들어진다. `confirm_roster`는 조건이 있고 실행이 없으면 거절한다(`040_reward_waits_roster.sql`). 반영 대기는 `face_read.staff.pending_runs` → `lib/data/staff.js` → `TodoList`(승인 카드) 순서로 읽는다. 069부터 그 줄에 `author_name`(작성자가 그 길드에서 소유한 캐릭터 이름, 여럿이면 이름 순 첫째, 없으면 null)이 있다. 구성원 응답의 `staff`는 그대로 null(D96). 신규 인원은 `roster_candidates` → 총무 `decide_roster_candidate`가 캐릭터를 만든다. 개인 은행은 `ledger_entries`(새 종류 `withdrawal`·`opening`, `run_id` 없어도 됨) 합이고 출금·전달·시작 잔액은 `025_personal_bank.sql`의 definer 함수만 쓴다(표는 앱 역할 직접 접근 없음). 화면은 `bank_personal_read`·`operator_inbox_read`를 영역별로 한 번 더 읽는다(face_read 계약은 그대로). 새 기록을 길드 계산 정의의 기록 탭 입력 칸에 써서 엔진이 계산하게 하는 연결은 아직 없다(B1b, ax-agent 완료 뒤).

승인된 참여·전투력 비율(G3, 043): 비율 화면 승인(041 `approve_distribution_version`) → `distribution_policy_versions` 승인 판(origin template) → 면 `extrasFromStaff`가 `distribution_policy_read`로 판을 읽어 보상 등록의 방식 목록·기본값을 정함 → `tonight`/`screenshot/confirm` → `recordAttendance`(`ratio_weights`) → `create_ratio_draft`(판 확인, 참석자 전투력, `split_weighted_pools`, `settlement_runs.params`에 판 기록, 전투력 없으면 `reward_terms`만) → 명단 저장 `setRosterTx`가 같은 함수로 다시 만듦 → 반영 대기·정산 내역은 `settlement_run_basis`로 판 이름을 붙임 → 다른 승인자 `approve_settlement`·`post_settlement` → 원장.

시트 전투력(H1, 046): 면 업로드 → `ingest_enqueue_upload` → 작업 서버 `process_next` → 그래프 structure `_find_power`(D94: 첫 분석이 답함, 못 찾으면 이슈 `power_unresolved` → `ingest_issues`(049) → 접수 패널 「처리할 것」) → implement `_store_plan`이 그 답을 씀. 답은 `power_column.propose`(D94: 분배 수식의 `전투력 비중` 항 → 원래 열 `choose_by_formula` → 규칙 `power_column_rules.json`(나란히 놓인 묶음은 한 표 `groups_of`, 숫자 없는 열은 `empty`) → 못 정하면 모델 작업 단위 `power_column`, 머리글과 숫자 칸 수만, 버린 까닭은 `model_rejected` code) → 감독용 구조 출력 `product/bin/ax-power-explain` → 서비스 계획 `feature_inputs`·실행 요약 `power`(개수만)·로컬 `combat_power.json`(이름·값) → `ingest_job_finish`(작업 줄 `confirmed`) → `worker.store_power` → `ingest_job_store_power`(작업 서버 역할, 작업 길드의 캐릭터 이름만, 054부터 묶음 표의 `columns`) → `combat_power_snapshots`(source `sheet`, 탭·칸·머리글·작업 id) 또는 `combat_power_sheet_gaps` → 트리거로 `rm_character_power` → `face_read` 명단 `power`, `combat_power_roster`(출처·열린 칸, 055부터 총무가 제외한 이름은 `unmatched`에서 뺌) → 면 `withRosterPower`·`withSheetPowerStatus`(상태 `empty`이면 줄마다 빈 칸 사유). 보상 쪽은 그대로: `create_ratio_draft`(043)가 마지막 `combat_power_snapshots`를 읽는다.

확정된 업로드 → 화면·명단 후보(048): 그래프 implement `_store_plan` → `roster_names.propose`(D94: 전투력 열을 고른 구성원 표의 이름 중 숫자가 있는 줄, 없으면 확정 결과의 `guild.roster`·`roster` 탭 이름. 되풀이·묶음 낱말 이름은 뺀다) → 로컬 `roster_names.json`(이름·탭·칸)과 실행 요약 `roster`(개수만) → `ingest_job_finish` → `worker.store_power`(046, 모르는 이름은 값과 함께 열린 칸) → `worker.store_binding` → `binding_payload`(CURRENT 확정 해시 확인, `binding_load.build_payload`, 화면 지도 `screen-map.json`) → `PsqlRunner.rows_with_json`(stdin, 달러 인용) → `ingest_job_store_binding`(작업 서버 역할: `calc_definitions`·`calc_results`·`calc_inputs`·`service_bindings`·`service_binding_items` 같은 해시 교체, `roster_candidates` 출처 `sheet`, 작업 요약 `binding_store`) → 면 `binding_screen_read`(028) → `guildGate` ready. 명단: `page.js` → `store.sheetCandidates`(024 RLS, 운영진) → `Candidates`(모두 추가·추가·제외) → `/g/[guild]/roster` `approve_sheet_all` → `approve_sheet_candidates`(총무만) / `decide_roster_candidate`(048 판) → `attach_sheet_power` → `combat_power_snapshots`(source `sheet`). 실패하면 `ingest_job_binding_failed`. 같은 파일을 다시 올려 `unchanged`이면(064) `worker.store_binding(retry=True)` → `ingest_job_binding_missing`(그 확정 해시 바인딩이 길드에 없을 때만) → 마지막 확정 실행(`history.load_last` run_id)의 글자 칸·이름으로 같은 `binding_payload` → `ingest_job_store_binding`(064 판: `unchanged` 작업은 그 해시가 없을 때만, 있으면 `binding_present`). 노드는 다시 돌지 않는다.

확정된 업로드의 글자 칸(056): implement `_store_plan` → `_sheet_labels` → `sheet_labels.collect`(keep·combine 항목 줄과 위 세 줄의 모든 열, 탭 항목은 탭 전체; 40만 칸·16 MB, 넘으면 `capped_issue` → 이슈 `labels_capped`(066)) → 런 폴더·길드 폴더 `sheet_labels.json` → `worker.binding_payload`(이 실행의 파일) → `binding_load.build_payload(labels=)` → `label_rows`(같은 정의 해시, 계산 칸이 있는 자리는 뺌) → 페이로드 `labels` → `ingest_job_store_binding`(056 판: 같은 정의의 `binding_labels`를 지우고 다시 넣음, `skipped_label`) → `binding_cell_value`·`binding_text_cells`(결과 → 입력 → 글자) → `binding_screen_read`(056 판: 이름 btrim 정확 비교, 항목 열에 이름이 없으면 같은 줄의 탭 열). 로컬: `binding_load.build_sql`·`binding_view.build`가 길드 폴더 `sheet_labels.json`을 읽는다(`test_binding_parity`).

수식 의존 그래프(2026-12-02): 수식 칸마다 `collect_read_refs` → `_clip_ref_spans`(탭 크기로 자름, 모든 탭 참조는 탭마다) → `RangeGraph.add_range`(열마다 정렬된 수식 줄의 구간, 자기 칸은 `finish`에서 구간을 둘로 나눠 뺌) / `add_single`(펼침·배열 기준 칸) → 걷기는 열마다 세그먼트 트리(`_cover`: 구간 하나 = O(log n) 노드, 노드는 두 반쪽에 기댐): `topo`(먼저 준비된 칸 먼저 = 평가 순서, `sort_key` = 정의의 최소 힙 순서; 트리 노드는 마지막 대기 칸이 끝나는 순간 풀림), `down`(읽는 칸 모두: 미지원 전파, `dependents_of_input`, `blocked_families`, `repoint_impact`), `up`(읽히는 칸 모두: `calc_plan._closure`), `direct_dependents`. `deps`·`reverse`는 `DepsView`·`ReverseView`(칸 하나의 집합을 그때 만듦). 쓰는 곳: `sheet_fidelity._compute_workbook`(결과의 `graph`), `workbook.formula_graph`, `workbook.build_calc_definition`(`edge_count`, `topo(sort_key=)`).

구성원 읽기의 묶음(058, D96): `binding_screen_read`(보안 정의자) 구성원 쪽 → 이름 열(056) → 첫 이름 줄 위 라벨 줄(`binding_text_cells`, 같은 라벨이 두 열 이상) → 있으면 묶음(이름 라벨 열들 + 같은 자리 같은 라벨 값 열) → 자기 이름 자리마다 그 묶음 칸만(`binding_cell_value`) → 근거 `binding_cell_range`·`binding_own_refs`(칸 주소만); 없으면 보이는 다른 열의 아는 이름 검사 → 056 자기 줄·합계 줄. 묶음을 못 가르면 `hidden_screens`. 면 `cleanBlock`(`own`) → `evidenceCells`(칸 주소만) → 원본 보기 격자. `BoundSheets`는 표를 그리지 않는다.

원본 보기 격자(2026-12-03, UI P0-2·P0-3, 새 SQL 없음): `page.js`의 `bindingScreens`(028/058 `binding_screen_read`) → `cleanBlock` → `GuildArea` → `features/guild/sheet-grid.js` `sheetGrids`(같은 탭 블록을 `cells` 칸 주소로 한 격자에; 구성원은 `own` 블록만, 줄은 058 칸 주소에) → `components/SourceTabs.js`(클라이언트, 탭 고르기·`#sheet=…&range=…` 해시) → `components/SheetGrid.js`. 명단·참여 기록·기여·은행 분배·판매는 `screenSourceLinks` → `SourceLinks`로 그 해시 링크만 그리고, `BoundSheets`는 어느 화면에도 시트 결과 카드를 그리지 않는다(`sheetCardsShown` 항상 false). 구성원 은행에는 D96 안내 한 줄만 남긴다.

구성원 읽기의 기여·원장(061, D96): 면 `app/g/[guild]/page.js` → `lib/data/read.js` `faceRead` → `guildops_v07.face_read`(보안 호출자) → `guild_contribution`은 `characters.owner_user_id = 세션 사용자`인 줄만, 은행 `ledger`(`credit`)·`support`(`adjustment`)는 그 캐릭터 줄과 `character_id`가 없는 길드 줄만(총무·승인자는 `v_can_draft`로 전부). 명단(`guild_roster`)·합계·길드창고는 그대로. 픽스처 저장소 `face-read-fixture.js` `buildGuildContribution`도 같은 규칙.

승인 카드 만든 사람 이름(069, D16): `face_read`(061 본문 그대로) 총무·승인자 `staff.pending_runs` 줄마다 `author_name` — `characters.owner_user_id = settlement_runs.created_by`인 그 길드 캐릭터 이름, `order by name limit 1`, 없으면 JSON null. 면 `lib/data/staff.js`가 그 칸을 승인 카드 `authorLine`에 넘긴다. 구성원 `staff`는 그대로 null. 표·grant·다른 칸 변경 없음.

시트 분석 모델 호출 기록(057, D64): `worker.process_next` → `call_log.collect()` 안에서 `run_pipeline` → 노드마다 `timed`가 `call_log.set_node` → 러너(`AnthropicJsonRunner._log`·`guarded_local_runner`)의 `UsageMeter.add` → `call_log.add`(backend·모델·토큰·비용·지연·ok·코드만) → 작업 행 뒤 `worker.record_model_calls` → `PostgresJobStore.record_model_calls`(stdin JSON) → `ingest_job_record_model_calls`(작업 서버 역할, 작업의 길드·작업자, feature `mapping`, `(job_id, call_index)` 유일) → `model_usage_logs` → 면 `/admin/usage`. 실패는 `worker_error` where=usage, 작업 결과는 그대로.

## 2차 갈래 A — 시트 분석 그래프

워크북 → `ax-agent/pipeline`(LangGraph `StateGraph`, 상태는 경로·해시·오류 줄·비용만) → 노드마다 기존 부품 호출과 산출물 검사 → `var/ax-pipeline/<길드>/calc.sqlite`(계산 정의·결과), `packets/`(정지점 패킷·확정 바인딩·검토 기록), `runs/<run_id>/`(노드 산출물, `ingest_issues.json`, `run.json`). 모델 노드는 `findings`(없는 탭 후보, `missing_tab`), `structure`(분류 제안)와 `human_packet`(에이전트 검토)뿐이다. 둘 다 입력·패킷 해시로 결과를 고정 저장하고 같은 해시면 다시 쓴다. 엔진 전체 계산은 `findings`에서 한 번 하고 `options`가 같이 쓴다. `implement`는 서비스 계획 저장 뒤 확정된 분배 수식에서 길드 분배 정책(`distribution_policy.json`: 입력 칸 가중치, 출처 칸, 시트와 차이 0 증명)을 제안으로 쓰고, 총무의 비율 조정은 작업 서버 `POST /policy/apply`가 그 입력 칸을 서비스 입력으로 바꾸는 것이다. 작업 서버의 저장소는 로컬 SQLite 또는 `GUILDOPS_JOB_DB_DSN`의 Postgres(SQL 030 함수만 호출, 업로드 파일은 `ingest_files`에서 읽어 임시 폴더에서 돌리고 지운다)다. 수식 안 분배 숫자의 승인된 lift는 `calc_lift`가 같은 탭 입력 칸으로 옮기며 새 줄 전체 재계산 차이 0일 때만 적는다. 분류 모델이 모든 묶음에서 실패하면 `structure`가 `classification_failed`를 남기고 `handoff`가 확정하지 않는다(`needs_review`). 사람의 분류 재실행은 작업 서버 `POST /jobs/{id}/rerun-classify`(새 작업, 캐시 안 읽음)다. 계산 표 적재(D91): `options`는 정의만 → `implement`가 확정 바인딩으로 서비스 계획(쓰는 수식 묶음·읽는 입력·결과, 외부 값 고정, 없는 탭 고침)을 만들고 저장할 줄만으로 다시 계산해 증명한 뒤 `calc_rules`·`calc_formulas`(예외)·`calc_inputs`·`calc_results`에 넣는다 → `judge_result`가 저장된 것만 다시 계산해 사슬 검사. 작업 서버·MCP는 `run_pipeline` 함수 하나를 부른다. 확정되면 `confirmed.json`(워크북 해시, 확정 해시, 탭 구조 서명)을 남기고, 다음 업로드는 이것과 비교해 다시 적재·검토할 범위를 정한다. 작업 서버(권장안: 싱가포르 Python 서버 하나, min 확정 전): Next → `POST /jobs` → 대기열(`ingest_jobs`) → 처리기가 `run_pipeline` → 상태·오류 줄 쓰기 → Next는 읽기만. 지금은 로컬 SQLite 대기열이고 원격 표는 제안 SQL이다. 노드 안 흐름: evidence가 1차 묶음을 정하고(어댑터 배치·탭 이름·위쪽 줄), structure가 묶음마다 모델 호출을 병렬 스레드로 돌린 뒤 합친다. handoff가 안내서를 쓰고, 그 요약(머리글·다음 할 일·이슈 문장·탭이 간 화면)을 실행 요약 `guide`로, 제안 → 검토 → 확정본 개수를 `decisions`로 낸다. 작업 저장소는 둘을 작업 줄 `summary`에 쓰고 면의 접수 작업 패널이 읽는다. `timed`는 노드마다 늘어난 `cost.calls`를 `node_log`의 `model_calls`로 적고, 작업 일꾼(`step_logger`)은 노드마다 `node_start` 뒤 벽시계 시간을 재서 `node_end.seconds`로, 단계 기록 쓰기(`store.step`) 시간을 `store_seconds`로 쓰고, 그 쓰기가 끝난 뒤 다음 `node_start`를 쓴다(`jobserver/joblog.py`, stderr JSON 한 줄, 코드·개수만, H3). 임시 실행 위치는 Modal(D90).

읽기 한 번(2026-12-01): `evidence`가 `load_prepared`로 읽은 워크북(빈 서식 칸은 줄 구간 좌표로만, `sheet_fidelity._read_sheet`)을 실행 메모에 두고 `findings`의 `build_definition(loaded=)`가 그대로 쓴다. 같은 sha256이 아니거나 메모가 없으면 다시 읽는다.

새 기록의 판매 합계 → `POST /records/calc`(`total`, `value:<이름>`) → `product/service/record_layout.py`가 그룹의 `derived`와 정책의 cut `r<n>`·lift된 입력 칸을 읽는다 → 수 = 자른(`total × (1 − cut) ÷ 점수 합`)을 그 입력 칸에 쓰고 기록에 없는 줄은 0 → 엔진이 영향받은 칸만 다시 계산 → 사람별 몫·합계·잔여(`derived` 포함)를 돌려준다. 거절하면 쓴 칸을 모두 되돌린다. `derived`는 구현 노드가 시트의 합계·분배 칸으로 증명했을 때만 붙고(`ax-agent/pipeline/record_layout.py`), cut은 같은 노드가 분배 정책에 올리며(`policy.attach_cuts`) 이후 `/policy/apply`로만 바뀐다. 새 저장소·계산기는 없다.

구현 노드의 증거 단계(`ax-agent/pipeline/nodes.py` `_explain_rates`) → 이전 배치(`record_layout.json`)를 읽어 두고 → 그룹마다 수식 안 숫자의 사실을 모은다(한 계열의 수 하나, 점수 합) → 이전에 증명된 근거를 새 시트에서 다시 증명(깨지면 `rate_drift`) → 패턴 목록(`rate-evidence.v1.unapproved.json`)을 차례로(같은 탭 → 형제 탭 → 판매·거래 열 합, 새로 증명되는 게 없을 때까지) → 모델이 켜져 있고 `GUILDOPS_RATE_HYPOTHESIS=1`이면(기본 꺼짐) 남은 그룹에 `rate_hypothesis`(탭·머리글만)로 가리킴을 받아 같은 증명으로 채택 또는 버림 → `derived`와 `rate`를 배치에 쓰고 cut을 정책의 비율로 올린다(`policy.attach_cuts`, `carry_cuts`). 이슈는 기존 `policy_unresolved`(code `rate_unexplained`·`rate_drift`)와 `model_rejected`(code `rate_hypothesis`)다.

### 웹 업로드 → 작업 대기열 → 깨우기 (플랜 23)

```mermaid
flowchart LR
  U[총무·승인자 .xlsx] --> C["시트 넣기 패널: 1 MiB 조각 (052)<br/>POST /g/[guild]/intake/upload<br/>1 MiB 이하 whole 한 번, 그 밖 begin → chunk × n → finish<br/>단계마다 문장 묶음 하나(세션·역할 확인 안에)"]
  C -->|409 intake_chunks_off| R["POST /g/[guild]/intake<br/>세션 먼저(없으면 401)"]
  C --> S["ingest_upload_begin · ingest_upload_chunk<br/>ingest_uploads · ingest_upload_chunks<br/>(조각마다 짧은 문장, 1시간 만료)"]
  S --> T["finish: ingest_upload_tail → zip 한도<br/>ingest_upload_finish: 수·크기·sha256"]
  T --> Q
  R -->|작업 서버 설정 + Postgres| Q["ingest_enqueue_upload (038, 044)<br/>ingest_files + ingest_jobs queued<br/>runner = 깨울 서버"]
  R -->|그 밖| O[예전 Node 읽기<br/>sheet_intakes · 자리 · 넣기]
  Q --> W["POST /jobs/wake (토큰, 답은 0.3초까지, 요청은 after로 2.5초)"]
  W --> H["ingest_requeue_stale(70, runner)<br/>ingest_files_expire()"]
  H -->|로컬 서버| D[요청 안에서 대기열 비우기<br/>780초까지 · 잠금 하나<br/>자기 runner·이름 없는 작업만]
  H -->|Modal| M["run_job.spawn() 하고 바로 답<br/>run_job: 4 CPU · 4 GB · 3600초<br/>호출 하나 = 작업 하나, 다음 작업은 다음 호출<br/>가져간 뒤 reload · 그동안 길드 기록 쓰기 409"]
  D --> J[(ingest_jobs · ingest_issues)]
  M --> J
  J --> P[접수 작업 패널 B4<br/>최근 작업 목록 · 상태 · 운영 안내 · 항목별 할 일]
  P -->|대기·진행 중이면 after| W
```

시트 넣기 패널은 조각 경로(052)를 먼저 쓴다. 조각 하나가 요청 하나·문장 하나라 풀러를 몇 분씩 붙잡는 문장이 없고, 요청 본문은 Vercel 한도(약 4.5 MB) 안이다. finish가 DB 안에서 조각을 이어 붙여 `ingest_enqueue_upload`에 넘기므로 그 뒤(파일·작업 줄, 작업 서버 읽기)는 같다.

### 구글 시트 링크 → 작업 서버가 가져옴 → 같은 조각 업로드 (D108, SQL 068)

```mermaid
flowchart LR
  L["시트 넣기 패널: 구글 시트 링크<br/>parseSheetLink (docs.google.com/spreadsheets/d/id 만)"] --> F["POST /g/[guild]/intake/sheet-link<br/>같은 출처 · 총무만(D100) · 샘플 길드 하루 횟수(D107)"]
  F -->|"토큰 · 길드 · 총무 id · 링크 또는 refetch · max_bytes"| J["작업 서버 POST /intake/sheet-link<br/>링크 다시 읽기"]
  J --> P["068 ingest_sheet_link_prepare<br/>총무 · 데모 아님 · 진행 중 작업 없음 · 보관 5 미만<br/>refetch면 남은 링크"]
  P --> G["GET docs.google.com/spreadsheets/d/id/export?format=xlsx<br/>넘겨주기는 docs.google.com · *.googleusercontent.com만 · 5번<br/>로그인·401·403·HTML = not_shared · 10MB · zip 한도"]
  G --> N["xlsx 정규화: sharedStrings 칸 순 · zip 시각 고정<br/>모르는 구조는 받은 바이트"]
  N --> B["068 begin (같은 내용이면 unchanged, 끝)<br/>chunk × n (1 MiB, stdin) · finish<br/>= 052 ingest_upload_begin/chunk/finish를 그 총무로"]
  B --> Q["ingest_enqueue_upload (063)<br/>ingest_files + ingest_jobs queued<br/>ingest_sheet_links (길드에 하나)"]
  Q --> W["면: POST /jobs/wake (업로드와 같음)"]
```

면은 시트를 가져오지 않는다(Vercel 함수의 본문·시간 한도). 작업 서버가 고정 호스트에서 가져와 바이트를 정규화한 뒤(같은 칸이면 같은 해시) 052의 조각 함수로 넣으므로, 그 뒤(파일·작업 줄, 같은 내용 다시 올리기의 `unchanged`, 작업 서버 읽기)는 파일 업로드와 같다. 068의 일꾼 함수 넷(`prepare`·`begin`·`chunk`·`finish`)은 `guildops_worker`에만 열려 있고, 자기 트랜잭션에서 `app.user_id`를 그 총무로 두고 052·063 함수를 부르므로 역할 검사·잠금·한도가 하나다. 면은 `ingest_sheet_link_read`(앱 역할, 총무만)로 마지막 가져온 때만 읽고 시트 id는 받지 않는다. 조각은 1.4 MB base64라 psql `-v` 인자 한도(128 KB) 대신 stdin의 달러 인용 글자로 간다(`PsqlRunner.rows_with_text`).

왕복(2026-12-01): postgres.js는 `prepare: false`(트랜잭션 풀러)에서 인자 있는 문장마다 Parse+Describe, 기다림, Bind+Execute로 왕복 둘을 쓰고 뒤 문장이 따라가지 못한다. 그래서 업로드 단계는 인자 없는 문장 묶음 하나(`set local role` → 세션 사용자 → 행위자 식을 넣은 052·044 함수)로 왕복 한 번이고, 값은 `lib/data/sql-literal.js`의 글자 집합만 지난다. `asUser`의 설정 두 문장도 인자 없이 본문 첫 문장과 함께 나간다.

작업 서버 둘(Modal `modal`, 로컬 `guildops-remote-run`의 `local`)이 같은 대기열을 본다(044, G4). 면은 `GUILDOPS_JOB_RUNNER`(없으면 Vercel `modal`·그 밖 `local`)를 작업 줄 `runner`에 적고, 작업 서버는 `ingest_claim_job(일꾼, runner)`·`ingest_requeue_stale(분, runner)`로 자기 이름과 이름 없는 작업만 가져가고 되돌린다(깨우기 비우기·일꾼 폴링 모두). 이름 없는 작업은 044 전의 줄이고 어느 서버든 가져간다. 한 인자 함수(다시 배포하지 않은 서버)는 이름 없는 작업만 본다. 적용 순서는 044 → 작업 서버 다시 배포 → 면이다.

작업 저장소는 호출마다 `psql`을 새로 띄운다. 연결을 열지 못한 실패는 모든 호출을, 문장을 보낸 뒤 끊긴 실패는 두 번 해도 같은 호출만 0.5·1.5·4초 뒤 다시 시도하고, SQL 오류는 다시 시도하지 않는다(`PsqlRunner`, 2026-12-01). 단계 기록 쓰기 실패는 작업을 죽이지 않고, 작업이 DB 오류로 실패하면 이슈 코드는 `db_connect`·`db_lost`·`db_sql:<코드>`다. 작업 하나에 psql 하나(읽기 연결 재사용)나 고정 버전 드라이버는 다음 단계다(`wiki/findings.md`).

Modal에서는 그래프가 깨우기 요청 안에서 돌지 않는다(2026-12-02). 깨우기는 정리(되돌리기·만료) 뒤 작업 함수 `run_job`을 띄우고(`spawn`) 바로 답한다. `run_job`은 웹 함수와 같은 이미지·Volume·Secret에 자기 한도(시간 3600초, CPU 4, 메모리 4096 MB, 컨테이너 하나, 재시도 없음)를 가진다. 호출 하나가 `ingest_claim_job`으로 작업 하나를 가져가고 바로 Volume을 다시 읽어(`reload`, 064: 가져가기 전이 아니라 뒤) 그래프를 돌리고 commit한 뒤, 작업을 돌렸으면 다음 호출을 띄운다(대기열이 비면 거기서 끝). 그래서 작업마다 한도 전체를 쓰고, 한 번에 한 작업이다. 웹 함수는 일꾼 스레드를 띄우지 않고, 길드 파일 경로(`/records`, `/policy`, `/recalc`) 앞에서 Volume을 다시 읽어 작업이 commit한 것을 본다. 로컬 서버(`ax-pipeline serve`)는 예전처럼 요청 안에서 비우고 일꾼 스레드도 돈다. 멈춘 작업(한도를 넘긴 실행, 끊긴 연결, 충돌)은 `running`으로 남고, 단계가 70분(`GUILDOPS_JOB_STALE_MINUTES`, 작업 한도 60분보다 길어야 하고 짧으면 배포 설정이 거절) 움직이지 않은 뒤의 다음 깨우기가 대기로 되돌린다(세 번째면 `failed`). 접수 패널은 같은 70분이 지나면 "평소보다 오래 걸리고 있어요 … 새로 고치면 다시 대기열"을 보인다(`lib/jobs/db-view.js` `JOB_STALE_MINUTES`). 면은 깨우기의 답을 기다리지 않는다.

### 작업 서버 호스팅(Modal, 준비만, D90)

Vercel(`product/face`) → `GUILDOPS_JOB_URL`의 Modal 웹 함수 `serve`(`ax-agent/jobserver/modal_app.py`, 한 컨테이너, CPU 1·메모리 2048 MB) → FastAPI 라우트(`/records/*`, `/policy/*`, `/recalc`, `/jobs`, `/health`). 깨우기는 작업 함수 `run_job`(컨테이너 하나, CPU 4·메모리 4096 MB·3600초)을 띄우고 → `run_job`은 `ingest_jobs`에서 작업을 가져가(`claim`) `ingest_files`에서 통문서를 읽어 그래프를 한 번 돌리고 결과·이슈를 DB에 쓴다(2026-12-02 전에는 웹 컨테이너의 일꾼 스레드와 깨우기 요청 안에서 돌았고, Zeus 크기 실제 시트가 기본 CPU에서 900초 요청 한도에 걸려 `implement` 중에 컨테이너가 내려갔다). 작업 폴더(길드별 계산 저장소·정책·배치·모델 캐시·검토 저장소)는 Volume `/data`다. 작업 함수는 작업 앞에서 reload·뒤에서 commit하고, 웹 함수는 쓰기 요청 뒤 commit·길드 파일 요청 앞 reload한다. 두 함수 모두 컨테이너가 하나인 이유는 길드별 파일의 쓰는 쪽을 함수마다 하나로 두기 위해서다. Volume은 파일마다 마지막 commit이 남으므로 같은 길드의 기록 쓰기와 작업이 겹치지 않게 한다(064): 작업 함수는 작업을 가져간 바로 뒤에 reload하고, 웹 함수의 길드 기록 쓰기(`/records/calc`·`/records/restore`·`/policy/apply`·`/policy/lift`·`/recalc`)는 작업 저장소의 길드 표지(`ingest_guild_job_mark`: 도는 작업이 있는지, 작업이 가져가지거나 끝날 때 바뀌는 값)를 쓰기 앞뒤로 본다. 앞에서 도는 작업이 있으면 409 `job_running`(아무것도 안 씀), 뒤에서 표지가 바뀌었으면 컨테이너의 길드 파일을 쓰기 전 사본으로 되돌리고 409 `job_started`(commit 없음). 남은 창은 뒤 검사와 commit 사이(초 단위)다. 읽기는 막지 않는다. 쓰지 않을 때는 컨테이너 0개이고 요청이 오면 켜진다(마지막 요청 600초 뒤 꺼짐). `ingest_jobs` 행만으로는 깨어나지 않으므로, 작업을 쌓는 쪽이 작업 서버를 부른다(아래 웹 업로드 흐름). 비밀은 Modal Secret `guildops-ax-agent`(이름만 코드에 있음). 값은 `product/bin/guildops-wire-worker`가 넣는다: Supabase 링크(`ax-guildops`만) → 로그인 역할 `guildops_worker_login`(`guildops_worker` 상속, 표 접근 없음) → 풀러 6543 DSN·작업 토큰·숨김 입력 API 키 → Modal Secret(임시 파일 `--from-json`) → Vercel `GUILDOPS_JOB_TOKEN`(표준 입력). 작업 저장소는 psql 한 번에 함수 하나를 부르므로 역할 전환 없이 상속 권한으로 돈다. 배포는 `product/bin/guildops-modal deploy`(min). API 키가 없는 동안(2026-11-30)은 `deploy --no-model`(이미지 모델 `none`, Secret 두 키 `guildops-wire-worker --skip-model-key`)이고 모델 단계는 `needs_review`에서 멈춘다. 모델 경로는 로컬이다: `product/bin/guildops-remote-run` → 로컬 작업 서버(`ax-pipeline serve`, 모델 `local` = `claude -p`, 작업 로그인 DSN) + 로컬 면(Postgres 백엔드, 웹 로그인 URL, `GUILDOPS_JOB_URL`=로컬 작업 서버) → 같은 `ax-guildops`. 두 값은 wire 스크립트의 `--local-env`가 600·git 무시 파일 `var/secrets/remote-run.env`에 쓴다.

## v0.7 목표 흐름

2026-11-24 D50–D65. 위 절들은 지금 코드다. Next 면은 플랜 14 화면(D57), 플랜 15a 세션, 플랜 17 스크린샷 읽기다. 아래 그림의 올리기→확인→참석·전리품·전투력 스냅샷은 지금 코드다. 입찰·추첨과 Vercel 배포는 아직 코드가 아니다. Vercel 프로젝트는 플랜 15에서 만든다(D56).

```mermaid
flowchart LR
  subgraph 총무
    S1[참여 스샷] --> U[올리기]
    S2[아이템 스샷] --> U
    G[등급 선택] --> K
    P[내판가] --> K
  end
  U --> AI[AI 인식<br/>제안 줄 + 근거 위치]
  AI --> C{총무 확인}
  C -->|모르는 닉| UR[unresolved]
  C -->|확정 줄| K[아이템·참여 기록]
  K --> B[봉인 범위 입찰<br/>최대 최고 낙찰 · 동률 추첨]
  B --> F[Postgres 분배 함수<br/>게임 프로필의 시트 공식 / 기본 균등]
  F --> D[분배 초안<br/>즉시 보임]
  D --> A{승인자 ≠ 작성자}
  A -->|승인| L[원장·은행 반영]
  L --> M[내 현황 · 길드관리 · 은행관리 · 기타메모]
  SH[기존 시트] --> AG[ax-agent 분류<br/>누락 탭 0 · 원본 보존] --> M
```

| 층 | v0.7 목표 | 지금 |
| --- | --- | --- |
| 면 | Next.js, Vercel GuildOps 프로젝트. 메인 내 현황, 영역 셋. 둥근·컴팩트·저채도 토큰(`SCREEN_DESIGN.md`) | 로컬 `product/face/`. 배포는 플랜 15 |
| 돈 | Postgres. 게임 프로필의 분배 공식 함수, 기본 균등, 길드 잔여, `approver_must_differ`, 입찰 낙찰·추첨 기록 | 분배 함수는 플랜 16. 입찰은 플랜 18 |
| AI | 스크린샷 인식 제안, 시트 탭 분류, 챗봇. 금액 승인·신원 병합·표 생성 없음 | 스크린샷 읽기는 플랜 17. 분류·챗봇은 기존 |
| 데이터 | `ax-guildops`만. 이미지는 저장하지 않는다. 실제 이름은 DB·배포에만. git에는 합성만 | 이미지는 요청 안에만. `009`는 저장소에만 |

## 갈래 B 연결의 시트 계산 흐름 (로컬, 플래그 뒤)

보상 기록 → `fixture.recordAttendance`(플래그가 켜진 때) → `lib/record/sheet_calc.js`가 `python3 -m product.service.record_calc apply`를 부른다 → 계산 정의의 입력 칸(예산, 구성원별 표시)을 쓰고 엔진이 다시 계산 → 이름별 몫을 읽는다 → 몫이 정수가 아니거나 이름이 명단에 없으면 입력 칸을 되돌리고 미정 → 맞으면 초안(`sheet_formula`, 잔여 = 예산 − 몫). 작업 서버 호출은 없다.

## 총무 AI 대화창 흐름 (갈래 C)

```mermaid
flowchart LR
  OP[총무 대화창] -->|글 + .xlsx| T[handleTurn]
  T --> P[parseWorkbook → 구조<br/>불투명 id · 가린 라벨 · 개수]
  P --> G{작업 서버 + 대기열 저장소}
  G -->|있음| A[ingest_enqueue_upload 038·044 runner<br/>POST /jobs/wake · GET /jobs/id]
  G -->|없음| FG[가짜 그래프<br/>같은 이벤트 모양]
  A --> S[단계 · 제안 · 불일치]
  FG --> S
  S --> Q[미정 카드 → 총무 답]
  Q --> V[서버 검증 확정<br/>ax-agent(chat)]
  V --> CSV[분류표 · 검사 요약 CSV]
  T -->|자유 질문| M[가린 턴 · 구조 맥락 · 단어 해시<br/>첨부 없으면 최근 확정 작업 id]
  M -->|POST /chat/turn 토큰| J[작업 서버 chat.py<br/>맥락 다시 만듦 · 규범 팩]
  J --> B{모델}
  B -->|로컬| CL[claude -p 도구 없음]
  B -->|배포| API[Anthropic API]
  B -->|키 없음| OFF[꺼짐 문장]
  CL --> CK[출력 검사 → SSE]
  API --> CK
  CK --> M
  T --> ST{대화 저장소 chatStoreKind}
  ST -->|작업 서버 있음| RS[remote-store.js 다시 가린 문서<br/>/chat/conversations 길드·사용자별<br/>단어는 해시만]
  ST -->|Vercel · 작업 서버 없음| NO[쓰지 않음 · 503 chat_store_off]
  ST -->|로컬| FS[var/operator-chat 파일]
  RS --> VOL[작업 서버 chat_store.py<br/>Modal Volume /data/operator-chat/server/store]
```

모델 호출은 작업 서버 안에서만 한다(D92). 첨부한 시트가 없는 대화는 그 길드의 최근 확정 작업 id(`sheet_job_id`)를 같이 보내고, 작업 서버가 길드로 다시 읽어 확정 여부·가린 탭 id·개수만 맥락에 넣는다(2026-12-01). 면은 가린 턴·구조 맥락·워크북 단어 해시를 넘기고, 작업 서버가 작업의 상태·이슈·`bundles.json`으로 맥락을 다시 만들어 규범 팩(`ax-agent/feature-context/features/operator-chat/`)과 함께 부른 뒤 답 전체를 검사하고 SSE로 돌려준다. 모델은 도구가 없고 글만 쓴다. 대화 문서는 작업 서버가 있으면 작업 서버 저장소(`chat_store.py`, 길드·세션 사용자별 폴더, 로컬 `var/operator-chat/server/store`, Modal Volume `/data/operator-chat/server/store`; PUT·DELETE 뒤에도 Volume을 커밋)에, 작업 서버가 없는 로컬에서만 면의 `var/operator-chat/`에 있다. Vercel 함수는 디스크에 쓰지 않는다(2026-12-01 `ENOENT mkdir /var/task/product/var` 500). 작업 서버로 가는 문서는 면이 다시 가린다(원래 탭 이름·머리글·파일 이름·경로 없음, 워크북 단어는 해시만). 사용량은 작업 서버가 `model_usage_logs`(`operator_chat`)에 쓴다. Next 라우트는 `features/operator-chat/server/routes.js`를 다시 내보내고 턴은 SSE로 흘린다. 화면은 `state` 이벤트로 카드를 다시 그린다. 첨부 분석은 작업 서버가 있으면 업로드 대기열로, 없으면 가짜 그래프다. 화면 쪽은 `useOperatorChat`(상태·서버 호출) 하나를 전체 화면과 플랫폼 셸의 떠 있는 창이 같이 쓰고, 창의 열림·접힘·빨간 점·포커스는 `features/assistant/client/widget-state.js`의 순수 함수다. D109(2026-12-03)부터 그 창은 모든 역할의 오른쪽 아래 AI 창 하나(`features/assistant/client/AssistantChat.js`)이고, 페이지가 서버에서 받은 세션 역할로 대화를 고른다: 총무·승인자는 이 총무 대화, 구성원은 `POST /g/<길드>/chat`(`features/assistant/server.js`) → 세션으로 역할 확인(요청의 역할 값은 보지 않음) → 그 세션의 `face_read` 내 현황 → `member-answer.js`가 코드로 답(모델 없음). 2026-12-19(플랜 24, D111 제안)부터 역할 대화는 루프다: 면 `features/assistant/loop.js`가 작업 서버 `POST /assistant/step`(`ax-agent/jobserver/assistant.py`, 역할 팩 `role-assistant/`, Haiku, 도구 없음)을 부르고, 답 대신 조회 줄이 오면 그 세션으로 `face_read`(`lib/data/read.js`의 `today` → `p_today`)를 읽어 다음 step에 붙인다(최대 3 step). 권한은 SQL이 세션으로 정하고(D62·D96), 작업 서버는 역할 목록 밖 조회를 버리고, 사람마다 하루 질문(구성원 10·승인자 20·총무 30)·길드 분당·하루 토큰(시트 대화와 같은 `Limits`)을 세고, 답의 숫자·동작 주장을 검사한다. 총무 시트 대화창에서 시트가 붙지 않은 대화도 같은 루프(`routes.js` → `conversation.js` `roleAssistant`)다. 작업 서버가 없을 때만 구성원 코드 답이 대체로 남는다.
