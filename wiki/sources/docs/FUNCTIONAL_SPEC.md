# 기능명세 — 기본 가지 로컬 초안

기준: 파운데이션 `0.2.8`. 이 문서는 그 코드가 지금 하는 일을 적는다. 2026-11-24 v0.7 방향(D50–D65)으로 바뀔 기능 중 스크린샷 읽기(플랜 17)와 면 한 번 읽기(플랜 20b)는 아래 Next 면 절의 지금 코드다. 목적은 `wiki/sources/vision/PURPOSE.md`, 상태 숫자는 `STATUS.md`, 표 설명은 `examples/db/draft/REVIEW.md`이다. v0.4 설계서의 배포형 플랫폼 문장은 목적이다. 보이는 완료의 목표 면은 7일 대시보드와 챗봇이다. 전투력·참여·포인트가 보인다. 핵심 병합 시트만 둔다. 시트는 연결과 기록 때만 연다. 끝난 플랜은 `goals/archive/plans/`다. 다음 손은 `NEXT.md`다. 스택 목표(Next 면 / SQL 정산)는 v0.6 추가본이다. 제품 면의 로컬 Next는 `product/face/`다. `product/service/web.py` HTML은 남아 있고, 그 숫자는 아직 `dashboard_view`다.

코드에서 만든 화면·경로·역할 목록은 `wiki/sources/docs/generated/FUNCTIONAL_MAP.md`, 역할별 흐름은 `wiki/sources/docs/generated/USER_FLOWS.md`다(CI가 코드와 같은지 검사). 이 문서는 그 이유와 규칙을 적는다.

매핑 계약은 `1.0.0`이고 2026-12-02 min이 승인했다(D106, `ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json`). 승인된 것은 AI 제안의 규칙이다: 허용 대상 20개(`users`·`memberships`·`discord_accounts`·`aliases`는 뺌), 승인 결과가 들어가는 `guildops_v07` 표 지도(`storage_targets`), 지금 코드가 지키는 규칙(`field_policies`), 금지 효과·변환. 이 명세는 min의 스키마 잠금이 아니다. 요구 목록은 `wiki/sources/docs/REQUIREMENTS.md`, 흐름과 DB는 `wiki/sources/docs/ARCHITECTURE.md`, 칸 잠금은 `wiki/sources/docs/DASHBOARD_SPEC.md`다.

> **원점 참고**: `wiki/sources/origin/ORIGIN_CONVERSATION.md`의 대화에서 김병성은 “일단 싹다 참여자한해서만 엔빵분배로 다만들고 그거 기준으로 완성부터”라고 했다. 현재 명세의 equal_split + 승인 후 원장 흐름이 그 1단계를 로컬로 구현한 것이다. 스샷 읽기는 플랜 17이 Next 면에 들어왔다. Discord 코드 매칭·다계정 연결은 아직 구현 범위 밖이며 gaps에 해당한다.

## 같이 확인하는 화면

로컬 Next 면의 서버는 `./product/bin/guildops-face` → `http://127.0.0.1:3456`이다. 이 주소만 연다. `/`는 길드 분배 입장이다. `/g/[guild]`가 작업 화면이다. 질의는 `area`, `tab`, `period`다. 역할은 세션 멤버십이다. 픽스처 개발만 `GUILDOPS_FACE_DEV_ROLE=1`일 때 `?role=`로 합성 사용자를 고른다. `/g/[guild]/bank`는 `area=bank`로, `/raid`는 `area=guild&tab=raids`로 보낸다. POST는 `/tonight`, `/connect`, `/approve`, `/chat`, `/invites`, `/screenshot`, `/screenshot/confirm`다. `POST /logout`은 그 세션을 철회한다. `POST /logout-all`은 그 사용자의 세션을 모두 철회한다. `GET /invite/[token]`은 확인 화면만 그리고 초대 쿠키를 10분 심는다. 토큰은 HTML에 없다. `POST /invite`가 그 쿠키로 초대를 쓰고 세션 쿠키를 심은 뒤 `/g/[guild]?welcome=1`로 보낸다(내 현황 위 한 번만 「○○로 들어왔어요」, D110). `GET /health`는 `ok`, `GET /login/discord`는 `/`로 보낸다. `GET /admin/usage`는 서비스 관리자(`users.is_admin`)만 본다. 세션이 없거나 길드 역할만 있으면 404다. 픽스처 개발만 `?admin=1`로 합성 관리자를 고른다. 화면은 `wiki/sources/docs/SCREEN_DESIGN.md`(D52–D59, D57)다. 칸 숫자는 합성 값(`synthetic-alpha` 등)이고 `dashboard_view`를 아직 읽지 않는다. 총무 보탐은 시스템이 초안을 계산해 보여 주고, 구성원은 반영된 줄만 본다. 공개 URL은 없다.

로컬 파이썬 화면: `./product/bin/guildops serve` → `http://127.0.0.1:8765`. 기본은 SQLite 한 달 시나리오다. 닉네임·실금액은 합성 값이다. 이 HTML은 플랜 12 뒤에 제품 면에서 뺀다.

아래 표는 `product/service/web.py`다. Next 면은 위 `3456`이다.

| 확인 | 주소 | 기대 |
| --- | --- | --- |
| 입장 | `http://127.0.0.1:8765/` | 게임 셋 × 총무·승인자·구성원. 금액 나열 없음 |
| 건강 | `http://127.0.0.1:8765/health` | `ok` |
| 구성원 제우스 | `/`에서 제우스 구성원 입장, 또는 `/g/g-zeus?actor=u-zeus-mem` | 7일 Recap, 전투력, 이번 주, 탭 넷, 검토, 챗봇. 엔빵 폼 없음 |
| 총무 제우스 | `/g/g-zeus?actor=u-zeus-op` | 연결 또는 오늘 보탐 초안. 구성원과 같은 Recap |
| 승인자 제우스 | `/g/g-zeus?actor=u-zeus-ap` | 초안 승인. 엔빵 폼 없음 |
| 은행·보탐 칸 | `/g/g-zeus/bank`, `/g/g-zeus/raid` | 대시보드 `#tab-bank` `#week-raids`로 보냄 |
| 다른 길드 | `/g/g-zeus?actor=u-lords-mem` | 금액 없이 거절 |
| Discord | `/login/discord` | `/`로 보냄 |

로드나인·히트2도 같은 세 역할이 입장 카드에 있다.

## 사람

합성 길드마다 역할은 `operator`, `approver`, `member` 각 한 명이다. 길드 밖 `outsider`가 하나 더 있다. 이름과 금액은 합성 값이다.

| 역할 | 하는 일 |
| --- | --- |
| operator | 시트를 올리고, 균등 분배 초안을 만든다. 승인된 정산을 원장에 반영할 수 있다. |
| approver | 매핑과 정산 초안을 승인한다. 작성자와 같은 사람이면 거절된다. 반영된 정산에 정정 항목을 더할 수 있다. 원장 반영도 할 수 있다. |
| member | 자기 길드의 반영된 정산, 열린 이슈, 가져온 시트 상태를 본다. 초안 목록은 받지 않는다. 시트 적재와 승인은 거절된다. |
| 다른 길드 구성원, outsider | 그 길드 조회가 거절된다. |

로컬 화면은 Discord 로그인이 아니다. `GET /login/discord`는 `/`로 돌려보낸다. `POST /login`이 게임과 역할을 쿠키 `guildops_actor`로 입장시키고, 주소의 `actor`도 같은 합성 사용자를 고른다.

## 시트 유입

operator가 게임 키와 맞는 길드에 합성 셀을 올린다. 어댑터는 제안과 적재용 묶음, 이슈를 만든다. `check/check_mapping_proposal.py`가 제안을 검사한다.

- 검사가 거부하면 배치 상태는 `rejected`이고 이벤트는 생기지 않는다. 인식하지 못한 시트도 같다.
- 검사가 통과하면 상태는 `review_required`이다. 금액 원장은 생기지 않는다.
- 다른 사람의 승인 뒤에 이벤트, 참여, 거래 문구, 정책 기록이 들어간다. 이름이 한 명으로 좁혀지지 않으면 참여를 만들지 않고 `ambiguous_name` 또는 `unresolved_character`를 남긴다.
- 같은 길드, 같은 파일 해시, 같은 시트는 다시 올리지 않고 기존 배치를 돌려준다.

게임이 다루는 합성 시트:

| 게임 | 시트 | 코드가 남기는 것 |
| --- | --- | --- |
| zeus | `distribution_rows` | `A7`의 60/40 문구와 `E4`/`H4`의 0.5/0.5를 `policy_parameter_mismatch`로 보여 준다. 채택 값은 입력 칸이다. 새 정산 정책으로 쓰지 않는다. 참여는 병합 `week`. |
| zeus | `synthetic-class-combat`, `클래스별 전투력` | 전투력을 명단 스펙으로 뽑는다. 대상은 `characters`. `amount_effect`는 `none`. 원장이 아니다. |
| zeus | `synthetic-bank-board`, `은행 총괄현황판` | 은행 후보. 대상은 `evidence`. 원장 posting이 아니다. |
| lordsnine | `participation_matrix` | `TRUE`만 `present`이다. `FALSE`는 `unmarked`로 남는다. |
| lordsnine | `point_rows`, `synthetic-point-week` | 정수 줄의 합과 `C2`가 다르면 `source_total_mismatch`이다. 어느 쪽도 덮어쓰지 않는다. 포인트는 기여 필드다. |
| lordsnine | `synthetic-combat-check`, `군단장 전투력 체크` | 전투력을 명단 스펙으로 뽑는다. |
| hit2 | `trade_rows` | 수식 칸은 글자로 저장한다. `formula_not_applied`. 곱셈 결과를 계산하지 않는다. |
| hit2 | `synthetic-roster`, `길드원 정보` | 전투력 열이 있으면 명단 스펙. 없으면 상태는 `unconnected`이고 값은 0이 아니다. |

## 균등 분배

새 이벤트의 금액은 `equal_split`만 쓴다. 예산은 0 이상의 정수이고, 참여자는 그 길드 캐릭터이며 중복이 없다.

인원으로 나눈 몫은 정수 나눗셈이다. 남은 최소 단위는 캐릭터 지급이 아니다. `ledger_entries.kind = remainder`인 길드 잔여다. 예산 100을 세 명에게 나누면 한 사람 33, 잔여 1이고, 반영 뒤 원장 행은 4개다.

순서:

1. operator가 초안을 만든다. 상태는 `draft`.
2. 다른 approver가 승인한다. 승인 전에는 원장 반영이 `settlement_not_approved`이다. 작성자 본인의 승인은 `approver_must_differ`이다.
3. operator 또는 approver가 멱등 키와 함께 반영한다. 같은 정산의 두 번째 반영은 기존 행 수를 돌려주고 행을 더하지 않는다.
4. approver가 정정 이유를 남기면 원래 `credit` 금액은 유지되고, 반대 부호의 `adjustment` 행이 추가된다.

member는 반영 전에 그 정산을 조회 결과에서 보지 않는다. 반영 뒤에 이벤트 이름, `equal_split`, 예산, 잔여, 사람별 금액, 원본 셀을 본다.

## 진입점

```sh
python3 -m unittest check.test_check_mapping_proposal product.service.test_pipeline product.service.test_scenario_month product.service.test_local_service
python3 -m product.service.cli
./product/bin/guildops serve
./product/bin/guildops serve --remote
python3 ax-agent/test_check_node_output.py
python3 ax-agent/check_node_output.py OUTPUT.json
python3 ax-agent/context_for_node.py NODE guildops-service
```

`serve`는 `127.0.0.1:8765`이다. `GET /health`는 `ok`이다. `GET /`는 게임·역할 입장이고 세 길드 금액을 나열하지 않는다. `GET /g/{guild_id}`는 역할에 따라 구성원 장부, 총무 업무, 승인 대기다. `GET /g/{guild_id}/e/{event_id}`가 그 일정이다.

`./product/bin/grok-feature`는 기능 팩 하나를 Grok CLI medium으로 연다. 로컬 파이프라인은 그 명령을 호출하지 않는다. 제안이 금액을 승인하지 않는다는 경계는 계약 검사가 지킨다.

`python3 -m product.service.workbook_index`는 로컬 워크북의 시트 수와 해시만 `var/`에 적는다. 워크북 파일은 저장소에 없다.

`python3 -m product.service.sheet_inventory`(2차 F0)는 워크북마다 탭·숨김 탭·수식 칸·공유/배열 수식·캐시 없는 수식·오류 값·시트 간/외부 참조·함수 이름별 칸 수·병합·드롭다운·조건부 서식·피벗·차트·매크로를 세고, 탭마다 `calc_graph` 역할과 `SHEET_MERGE` 배치를 붙여 `var/sheet-inventory.json`에 쓴다. 자리가 없는 비어 있지 않은 탭은 `unread`다. 값·이름·수식 글은 쓰지 않는다. `ax-agent/check_node_output.py --artifact sheet_inventory`가 그 산출물을 `ax-agent/harness/nodes/sheet_inventory.schema.json`으로 검사한다. 인자가 없으면 `workbook_index`의 세 기본 파일을 읽는다.

`python3 -m product.service.sheet_fidelity`(2차 F1a)는 `product/service/formula/`의 결정론적 엔진(표준 라이브러리, D78 함수 목록)으로 워크북의 수식 칸을 입력 칸 값에서 다시 계산하고 저장된 결과와 칸마다 비교한다. 공유 수식·배열 수식 범위·구글 시트 `DUMMYFUNCTION`과 펼친 칸(`COMPUTED_VALUE`)을 다룬다. 결과는 `var/sheet-fidelity.json`(상태별 개수, 함수별 상태, 미지원 이유, 탭별 틀린 칸 주소)이고 `check_node_output.py --artifact fidelity_report`가 검사한다. Python·(이후 SQL) 공통 벡터는 `ax-agent/formula_vectors.json`이다. `--strict`는 어떤 워크북이라도 틀림·미지원·비교 불가가 있으면 종료 코드 1이고, 출력에 `complete`·`coverage`(검증+표시 전용+막힘 = 수식 칸)와 `dialect`가 있다. 구글 내보내기의 빈 결과는 `""`로 비교한다. QUERY는 select·where·order by·limit·offset·머리줄 0/N·배열 묶기만 계산한다. `python3 -m product.service.calc_definition`(2차 F2a)는 값·리터럴 없이 계산 정의(입력 범위, 기준표, R1C1 수식 묶음, 결과, 의존 그래프, 탭별 적용 가능 여부)를 낸다. `python3 -m product.service.calc_runtime load|confirm|set|verify`는 정의·원래 수식·입력·결과를 로컬 SQLite에 저장하고, 입력 한 칸을 바꾸면 그 칸에 기대는 수식만 같은 엔진으로 다시 계산하며 변경 기록을 남긴다. `verify`는 저장 결과 = 전체 재계산 = 처음 시트 비교를 확인한다. 원격용 표는 `product/db/v07/022_sheet_calc.sql`(적용 안 함). `python3 -m product.service.triage --game G --model none|local`(2차 F4)는 계산 정의의 모든 탭·수식 묶음·기준표·입력 표 블록에 살림(고정 자리)·조합(서비스 기능과 부분)·버림(이유 코드)·미정 중 하나를 붙인다. 돈 사슬·돈 후보는 버릴 수 없고, 빠짐·중복·목록 밖 값은 `check_node_output.py --artifact service_binding`이 거부한다. `local`은 머리글 줄만(이름 가림) 로컬 `claude -p`에 넣어 제안을 받고, 입력은 `context_for_node.py --work-unit feature_split --render`로만 만들며 `--json-schema`로 형식을 강제한다. 결과는 입력 해시로 `var/ax-runs/triage/`에 고정 저장한다. 미정이 남으면 `calc_runtime confirm`을 받지 않는다. `python3 -m product.service.packet build|serve`(2차 F4c)는 값 없는 확인 패킷을 만들고 `127.0.0.1`·일회 토큰으로만 여는 화면에서 항목을 고치게 한다. 서버가 모든 수정을 다시 검사하고(돈 항목 버림 금지, 허용 값), 미정 0·엄격 관문 PASS·검사 통과일 때만 확정하며, 확정은 수정 기록을 남기고 `calc_runtime confirm`을 부른다. `python3 -m product.service.packet apply-review --review PATH --actor agent-review`는 에이전트 검토 파일(항목별 변경·이유·근거)을 같은 서버 검증으로 전부 또는 전무 적용하고 확정한다(D82). 분류 모델에 보내는 머리글·탭 이름은 `product/service/triage_vocab.py` 허용 어휘만 통과하고 나머지는 `[가림]`, 항목 id는 불투명 id다. 추적 파일에서 `작업시트` 앞에 한글 단어가 붙은 탭 이름은 `합성`과 `(개인 이름)`만 허용한다. 검사는 `ax-agent.test_repo_tabname.RepoTabnameTest.test_repo_has_no_known_nickname_tabname`이다. `python3 check/formula_oracle.py build|extract|verify`는 합성 사례 `examples/ax-agent/oracle/cases.json`을 구글 시트 계산 정답 `examples/ax-agent/oracle/google_oracle.json`과 대조한다.

`examples/db/draft/scenario_month.sql`은 `product.service.test_scenario_month`와 기본 `./product/bin/guildops serve`가 읽는다. `./product/bin/guildops serve --remote`는 `ax-guildops`를 읽기 캐시로 들고, 보탐·반영 POST는 원격에 남긴다. Discord 로그인은 없다. 표 이름은 SQLite·Prisma·적용 SQL이 같다. RLS가 켜져 있고 anon은 표를 못 읽는다.

## 대시보드

`dashboard_view`가 7일 창과 반영된 몫·은행·전투력·이번 주 보탐·병합 탭을 읽는다. 금액은 반영된 `settlement_lines`와 `ledger_entries`에서 읽고 다시 나누지 않는다. 전투력은 `character_specs`이며 원장이 아니다. 칸이 없으면 “아직 연결 전”이다. 멤버십이 없으면 금액 표 없이 거절한다.

역할 화면:

| 역할 | 화면 |
| --- | --- |
| 입장 `/` | 테스트 역할로 들어간다. Discord OAuth는 없다. |
| member 홈 `/g/{guild}` | 7일 대시보드. Recap 큰 숫자, 내 전투력, 이번 주 보탐, 명단/이번 주/기여/은행 탭, 검토, 챗봇. 엔빵 폼 없음. |
| `/g/{guild}/bank` · `/raid` | `#tab-bank` · `#week-raids`로 보낸다. |
| 총무 홈 | 구성원과 같다. 연결 전에는 시트 연결, 연결 뒤에는 오늘 보탐 초안(참석·내판가)이 있다. |
| 승인자 홈 | 구성원과 같고, 초안 승인 버튼이 있다. 엔빵 폼 없음. |
| 배분 결과 `/g/{guild}/e/{event}` | 참여·아이템·원장. 구성원에게 폼 없음. |
| 로컬 시트 | 총무가 xlsx 경로 또는 시트 id를 한 번 연결한다. `serve`는 연결이 있으면 시작 때 한 번 읽는다. 조회 GET은 시트를 다시 열지 않는다. 오늘 보탐·반영 POST만 연다. 닉네임은 저장소에 두지 않는다. |

`POST /g/{guild}/connect`는 총무만 로컬 xlsx 또는 시트 id를 연결한다. 구성원은 403이다.

시트 MCP 도구는 `connect_sheet`, `pull_sheet`, `record_participation`, `record_sale`이다. 원장 반영 도구는 없다. 은행 합계 칸 쓰기는 거절한다. 조회 GET은 이 도구를 부르지 않는다. 검사는 합성 시트다.

`POST /g/{guild}/tonight`은 운영자가 참여자와 내판가로 엔빵 초안을 만든다. 연결이 있으면 원본 시트를 연다. 반영 전에는 구성원 Recap이 그 금액을 쓰지 않는다. 구성원의 같은 POST는 403이다.

`POST /g/{guild}/chat`(2026-12-19 플랜 24, D111 제안)은 세 역할(구성원·승인자·총무)의 역할별 AI 대화다. 역할은 세션으로 정하고(요청의 `role`은 개발 힌트에서만), 질문 길이는 역할 팩 `ax-agent/feature-context/features/role-assistant/boundary.json`(구성원 300·승인자 1,000·총무 4,000자)이다. 작업 서버가 있으면 SSE(`status`·`answer`·`error`·`end`)로 답한다: 면이 최근 12턴(브라우저가 보낸 글에서 `<lookup_result>`·`<assistant_context>`·조회 줄을 지움)과 질문을 작업 서버 `POST /assistant/step`에 넘기고, 모델이 조회 줄을 쓰면 「확인해볼게요.」와 조회 라벨(예: 「은행관리 › 입출금 · 3주 전 · 7일」)을 보낸 뒤 그 세션으로 `face_read(…, p_today = 오늘 − 7×weeks_ago)`를 불러(캐시 없이, 목록마다 30줄·조회당 12,000자로 줄임) 다음 step에 붙인다. 한 턴에 모델 호출 최대 3번. 작업 서버가 없으면 구성원은 아래 코드 답, 운영진은 「지금은 AI 답이 꺼져 있어요…」. 아래 문단은 작업 서버가 없을 때의 구성원 대체 답이다. (이전 D109 문단) 구성원이 AI 대화창에서 자기 숫자를 묻는 경로다. 같은 출처만 받고, 역할은 세션으로 정한다(요청의 `role`은 보지 않음, 개발 역할 힌트는 픽스처에서만). 구성원이면 그 세션의 `face_read`(내 현황, 자기 줄만)를 읽어 코드가 답한다: 잔액, 기간 내 반영된 몫(반영 전 기록 수), 참여(반영됨·반영 전), 반영 전 기록, 질문에 보스 이름이 있으면 그 줄, 입찰, 전투력. 승인·원장·병합 질문은 거절 문장이다. 모델을 부르지 않는다. 총무·승인자는 409 `use_operator_chat`(총무 대화 경로를 씀), 세션 없음 401, 다른 길드 403, 다른 출처 403. `product/service/chat.py`의 Grok 팩은 면이 부르지 않는다.

구성원 `#glance`는 반영된 내 몫의 마지막 일정, 그 합, 정책 문구와 근거만 읽는다. 초안은 넣지 않는다.

로컬 화면의 합성 명단은 `examples/db/draft/scenario_month.sql`과 `product/service/samples.py`가 넣는다. 이름은 `synthetic-`만 쓴다. 로컬 워크북의 닉네임은 이 명단에 복사하지 않는다.

일정 화면은 그 길드의 그 일정만 그린다. 반영 전이면 원장 표에 “아직 반영되지 않았습니다.” 운영자는 일정 화면에서 참여, 등급 상태, 균등 분배 초안을 넣는다. 초안 성공 문장은 “초안을 만들었습니다.”와 잔여 정수다. 작성자의 승인 시도 문장은 “초안을 만든 사람은 승인할 수 없습니다.”이고 상태는 `draft`다. 다른 승인 뒤 운영자가 반영하면 원장에 몫과 길드 잔여가 생기고, 같은 반영을 다시 해도 행이 늘지 않는다.

구성원, 다른 길드, 승인자의 일정 추가와 구성원의 분배 초안 POST는 403이다. 그 응답에는 금액 표가 없다.

참여 상태는 `present`와 `unmarked`만 받는다. `absent`는 거절되고 행을 만들지 않는다. 미체크는 불참이 아니다. 세금과 공성 풀을 캐릭터 지급으로 적으면 거절되고, 그 줄의 캐릭터와 금액은 비어 있고 unresolved다.

검토 표는 기존 미해결만 모은다. 제우스 가중치 문구와 입력 칸이 다르면 `policy_parameter_mismatch`이고 새 분배 금액은 없다. 로드나인 적힌 합과 줄 합이 다르면 검토 행만 남긴다. 히트2 수식 글은 보여도 계산하지 않고 `written_amount_text`는 화면에 쓰지 않는다. 세금, 공성, 수식, 기초잔액 검토 행에는 금액이 없다.

시나리오의 1주 제우스 침공은 반영된 예산 100과 잔여 1을 이번 달 표에서 읽는다. 홈은 그 금액을 세 길드에 나열하지 않는다.

`serve`는 `source_workbooks`에 연결된 길드만 시작 때 한 번 읽는다. 분배금, 은행, 보탐 행은 근거 열에 시트와 칸을 붙인다. `정산내역`, `보탐 포인트` 같은 계산 시트는 건너뛴다. xlsx와 닉네임은 저장소에 넣지 않는다.

로컬 워크북에서 등급, 세율, 수식, 기초잔액은 칸 제목이 정확히 같을 때만 시트 이름과 칸을 돌려준다. 칸의 값은 반환하지 않는다. 제목이 없거나 더 긴 문장이면 unresolved다. 이 조회는 금액을 만들지 않는다.

## AX 노드 그래프

`ax-agent/graph.yaml`의 순서는 `frame`, `evidence`, `findings`, `options`, `structure`, `human_packet`, `implement`, `judge_result`, `handoff`다. 분석 3, 설계 3, 제작 3이다. `human_packet`이 `implement`보다 앞이다. 적용 이름은 `guildops-service`다. `work_units`에 `sheet_merge`, `remainder_clusters`, `game_essentials`가 있다. 작업 단위는 노드가 아니다. `remainder_clusters`는 첫 화면을 자기 현황과 중앙 관리로 두고 원본 시트는 따로 여는 묶음이다. 시트가 없어도 같은 틀이다. 분류 진입점은 `python3 ax-agent/classify_frame.py`다. 시트 항목의 `match`가 `name_contains`이면 이름에 그 글자가 들어 있는 탭을 같은 자리에 둔다. 제우스 작업시트는 이 방식으로 검토(메모)에 둔다. 출력 상태는 `proposed`이고 `amount_effect`는 `none`이다. 화면 진입점은 `python3 -m product.service.frame_view`다. `GUILDOPS_FACE_LIVE`가 꺼지면 Next는 합성 목업을 유지한다. 켜져 있으면 `var/local-convert.sqlite`의 그 길드 기록을 읽는다. 라이브 면은 그 JSON을 내 현황·길드관리·은행관리·기타메모에 넣는다. 검산 줄은 은행 표에 넣지 않는다. 검산·지원·메모는 원장에 넣지 않는다.

`python3 ax-agent/check_node_output.py`는 노드 출력을 검사한다. 모델을 호출하지 않는다. 판단 누락, 근거 누락, 근거에 연결되지 않은 출력, 한 문장 출력, `approved`와 `posted`와 `locked`는 거부한다. 출력 상태는 `proposed`, `needs_human`, `rejected`만 된다.

모델 컨텍스트는 `ax-agent/model-context/`에서 공통 절차, 노드 산문 아홉 개, 적용 팩으로 나뉜다. 제품 팩 `ax-agent/feature-context/features/`와 다른 파일이다. `python3 ax-agent/context_for_node.py`는 그 노드가 읽을 경로만 낸다. 금액 규칙과 충돌하면 루트 `AGENTS.md`와 매핑 계약이 이긴다. 이 그래프는 금액을 승인하지 않고, 신원을 합치지 않고, 목록 밖 표를 만들지 않는다. 시트를 받아 명단과 은행을 채우는 실행기가 아니다. `serve`는 이 그래프를 호출하지 않는다. 세션 묶음은 `examples/ax-agent/sessions/service-face-v0.5/`다. 검사 `python3 ax-agent/check_session.py`. 금액 상태 `approved`/`posted`/`locked`는 거부한다.

### 시트 분석 그래프 (갈래 A, D83)

`product/bin/ax-pipeline run --game G --guild S [--model none|cache|api|local] XLSX`가 위 아홉 노드를 LangGraph 그래프 한 번으로 돈다(`ax-agent/pipeline/`, 의존성 `requirements-agent.txt`, 작업트리 `.venv`). 노드와 부품: `frame`(요청·워크북 해시) → `evidence`(F0 전수 조사) → `findings`(F1 검사기, 엄격 결과 기록) → `options`(F2a 계산 정의, 구조만 저장) → `structure`(F4 분류, 모델 제안은 해시 캐시) → `human_packet`(정지점 패킷 + 에이전트 검토, D82) → `implement`(`apply-review`와 같은 서버 검증으로 확정, 서비스 계획 증명 뒤 쓰는 것만 저장) → `judge_result`(사슬 검사, 확정 바인딩 재검사) → `handoff`(`ingest_issues` 줄, `run.json`). 각 노드 산출물은 `check_node_output.py`의 산출물 검사를 지나야 다음 노드로 간다. 검사에 실패하면 그 노드에서 `failed`로 끝난다. 시트 문제(틀린 칸, 계산 거절 함수, 없는 탭 참조, 미정, 검토 없음)는 오류 목록 줄이 되고 그래프는 끝까지 돈다. 그때 상태는 `needs_review`이고 확정하지 않는다. 출력은 개수·해시·탭 순번·칸 주소뿐이다. 함수 호출은 `run_pipeline(request, on_step=...)` 하나다. 산출물은 `var/ax-pipeline/<길드>/`다. 에이전트 검토는 같은 패킷 해시로 저장된 검토를 다시 쓰고(`product/bin/ax-pipeline import-review`), 없으면 `--model api|local`에서 검토 모델(작업 단위 `agent_review`)이 근거로 변경을 제안한다. 변경은 서버 항목 검증을 지난 것만 남는다. 전수 조사 직후 탭마다 1차 묶음(길드원·참여 기록 / 은행 / 기타)을 정하고 분류 모델은 묶음마다 병렬로 부른다. 모델에는 탭 이름·머리글 원문이 가고 숫자 칸은 가지 않는다(D86). 같은 문제는 자동으로 두 번까지 다시 처리한다. 마지막에 총무 운영 안내서(`operator_guide.json`, 미리보기 HTML)를 쓴다. 계산 표에는 분류 전 정의(구조) 한 줄만 들어가고, 확정 뒤 서비스 계획(D91, `service_plan.json`)이 확정 기능이 쓰는 수식 묶음(묶음당 규칙 한 줄)·읽는 입력·결과만 증명 뒤 넣는다. 수식이 읽지 않는 칸, 메모·원본 보기·버림은 파일에만 남는다. 시트 밖 값을 읽는 함수 칸은 올린 때 값으로 고정하고 제공처를 안내서에 적는다. 없는 탭 참조는 규칙·모델이 후보 탭을 고르고, 다시 계산해 필요한 결과가 그대로면 고쳐 저장하고 바뀌면 승인자에게 묻는다. 엔진은 INDIRECT·OFFSET·이름 붙인 범위를 계산한다(구글 정답 v5). 작업 서버 뼈대 `product/bin/ax-pipeline serve`(로컬 전용, 배포 안 함)는 `POST /jobs`로 받은 작업을 처리기가 그래프로 돌리고, `POST /recalc`는 입력 한 칸을 바꿔 의존 수식만 다시 계산한다.

**분석 속도(2026-12-01).** 시트 XML을 파싱하기 전에 속성만 있는 칸(서식만 있는 빈 칸)을 정규식 한 번으로 빼고 그 좌표를 줄 구간으로 둔다. 탭 크기와 계산 정의의 입력 범위는 예전처럼 그 칸을 세고, 배열 수식 범위가 그 칸을 덮거나 주소가 겹치는 탭은 예전 방식으로 읽는다. `findings`는 `evidence`가 읽은 워크북(같은 sha256)으로 계산한다. 엔진의 참조 자르기와 의존 정렬은 수식 수에 대해 선형이다. 결과(인벤토리·충실도 보고서·계산 정의 해시)는 그대로다. 뒤 노드(structure·human_packet)의 입력 블록·블록 머리글·계획 범위·바인딩 검사도 입력 범위를 칸으로 펼치지 않고 사각형 경계와 줄 구간으로 본다. 합성 같은 모양을 재는 도구는 `product/bin/guildops-analysis-timing`(`--graph`는 그래프 전체)이다.

**사람 검토와 재실행(2026-11-28).** 모든 묶음의 분류 모델 호출이 실패하면 오류 줄 `classification_failed`(막는 오류)가 남고 상태는 `needs_review`다. 사람은 분류 단계만 다시 돌린다: 작업 서버 `POST /jobs/{id}/rerun-classify {actor}`(검토 대기 작업만, 모델 모드 api·local, 같은 길드 진행 중 작업 없을 때), `ax-pipeline rerun-classify --job ID`, `run --fresh-classify`. 새 작업은 `fresh_classify`·`rerun_of`를 갖고 모델 캐시를 읽지 않으며 재시도 규칙(D88)은 그대로다. 확정 계획은 FALSE 체크박스가 1,000개 이상이면 그것을 뺀 줄로 다시 증명해 차이 0일 때만 저장에서 뺀다. 없는 탭 알림은 탭별 줄이 있으면 책 전체 `found` 줄을 두지 않는다.

**합성 비율 사례(2026-11-28).** `ax-agent/pipeline/ratio_cases.py`는 세 길드 모양(제우스형: 입력 칸 가중치 둘 + 수식 안 숫자 하나, 히트2형: 수식 안 숫자 셋, 로드나인형: 탭 넷에 수식 안 숫자 여섯)의 합성 통문서를 ax-agent로 돌려 비율 키·출처 칸·합 규칙과, 가중치를 바꾸거나 수식 안 숫자를 올려 한 개씩 1.5배로 바꿨을 때 결과 칸 값을 `examples/ax-agent/ratio_cases/ratio_cases.json`에 쓴다. 값은 계산 저장소의 재계산이고 원본에서 같은 숫자만 바꿔 전체를 다시 계산한 값과 같아야 쓴다. 플랫폼 쪽은 이 파일로 승인된 비율이 길드 구조마다 닿는지 시험한다(SQL 034는 전투력·참여 두 가중치만 안다).

**새 기록 배치와 `/records/calc`(2026-11-28, 제안).** 시트 공식 분배는 SQL이 아니라 계산 엔진으로 한다(min). 구현 노드가 `ax-agent/pipeline/record_layout.py`로 길드의 분배 공식에서 새 기록 한 건이 들어갈 자리를 찾아 `record_layout.json`을 쓴다: 그룹(탭과 결과 열마다) 아래 `budget_marks`(예산 칸 하나와 줄마다 참여 입력, 제우스형 분배 표) 또는 `rate_rows`(줄마다 값 입력 하나에 수식 안 숫자가 곱해짐, 주차 정산 탭·거래 기록). 계약은 인계 문서 「연결 계약」에 있다. 작업 서버 `POST /records/calc`는 기록을 배치대로 계산 저장소에 쓰고 엔진이 영향받은 칸만 다시 계산해 사람별 몫을 돌려준다(`product/service/record_layout.py`가 그룹을 고르고 `record_calc.apply_record`가 쓴다). 주차 복제 탭이 여럿인 길드는 기록이 어느 주 탭인지 `group`으로 말한다. `/policy/apply` 뒤에는 바뀐 비율로 계산된다. 면의 비율 승인은 `/policy/{guild}` 읽기를 10초, lift·apply를 2분까지 기다린다(실제 워크북 apply 약 75초, 2026-12-01). 배치를 못 풀거나 그룹을 못 고르면 칸을 쓰지 않고 균등 분배로 대신하지 않는다. 합성 세 모양(제우스형·히트2형·로드나인형)에서 몫이 같은 기록을 원본에 넣고 전체를 다시 계산한 값과 같다.

**수식 안 숫자를 판매 합계에서 되짚기와 `total` 기록(2026-11-29, 제안).** `rate_rows` 그룹의 수식 안 숫자(점수에 곱하는 수)를 시트가 스스로 설명하는 경우에만, 그 수를 판매 합계에서 계산해 쓴다. 같은 탭에 손으로 적은 숫자가 둘 있고(글이 '합계'인 칸 T, '분배'인 칸 D), 시트가 `D = T × (1 − cut)`(cut은 소수 셋째 자리까지 읽은 비율)과 `수 = trunc(D ÷ 점수 합)`(그 수가 가진 소수 자리까지 자름, 안 맞으면 반올림)을 둘 다 보여 주고, T로 다시 만든 수가 시트의 수와 정확히 같으면 그룹에 `derived`를 붙인다. 아니면 수는 고정값으로 두고 이유를 `rate`에 적는다(`rate_literals`: 한 수식에 숫자가 하나가 아니거나 줄마다 다름, `rate_values_empty`, `rate_no_evidence`, `rate_ambiguous`, `rate_proof_diff`). 글은 후보를 가리킬 뿐이고 숫자가 정한다(`ax-agent/pipeline/record_layout.py`). cut은 분배 정책의 비율 하나(`group: cut`, 키 `r<n>`, 같은 cut이면 하나를 같이 쓴다)로 올라가 기존 `POST /policy/apply`로만 바뀌고(승인 전에는 시트의 값), 그 수는 `derived_by`로 표시되어 손으로 바꿀 수 없다(`derived_rate`). `POST /records/calc`는 `derived` 그룹에 `total`(판매 합계)과 `value:<이름>`을 받으면 `total × (1 − cut) ÷ 점수 합`을 시트의 자르는 규칙대로 계산해, 승인된 lift가 만든 입력 칸에 쓰고 엔진이 몫을 다시 계산한다(`product/service/record_layout.py`, 새 계산기·저장소 없음). 기록이 그 이벤트 전체라서 기록에 없는 줄은 0으로 쓴다(반려하면 같이 되돌린다). 몫·합계·잔여는 이제까지 응답 모양 그대로이고 `derived {total, cut_pct, pool, rate}`가 더해진다. 시트가 설명하지 않는 그룹이 `total`을 받으면 `rate_unexplained`로 거절하고 아무 칸도 쓰지 않는다.

**수식 안 숫자의 증거를 계속 찾기(2026-11-29, 제안).** 한 번 풀고 끝내지 않고 매 실행에서 같은 단계가 돈다(`ax-agent/pipeline/rate_evidence.py`). 증거는 코드 분기가 아니라 버전 있는 데이터 파일 `ax-agent/feature-context/contracts/rate-evidence.v1.unapproved.json`의 패턴 목록이다: (1) 같은 탭의 합계·분배 칸, (2) 다른 탭(형제 주 탭)의 합계·분배 칸, (3) 다른 탭의 판매·거래 열을 키(날짜·주차)별로 더한 합. 패턴은 확인할 장소일 뿐이고 증명은 모두 같다: 합계·cut·점수 합으로 다시 만든 수가 시트의 수와 정확히 같다. 우연을 막는 문턱: 다른 탭을 보는 패턴은 이 길드가 이미 증명한 cut만 쓰고, 수가 탭을 구별할 만큼 정밀해야 하며(마지막 자리 한 칸이 수의 0.5% 이하), 맞는 (합계, cut)이 하나여야 한다(둘 이상이면 `rate_ambiguous`, 고르지 않는다). 한 수식 계열이 90% 이상이고 나머지 줄의 값이 비어 있으면 그 계열로 본다. 다시 올리면 이전에 증명된 근거를 새 시트에서 다시 증명해 이어받고(`carried`), 사람이 바꾼 cut은 `carry_cuts`가 유지하며, 관계가 깨지면 조용히 덮지 않고 `rate_drift`와 이슈(`policy_unresolved`, code `rate_drift`)로 낸다. 끝까지 못 푼 그룹은 이슈(`policy_unresolved`, code `rate_unexplained`)로 운영 안내서에 보인다. 모델(작업 단위 `rate_hypothesis`, 노드 implement, 탭 이름·머리글만, 숫자 없음)은 남은 그룹마다 어느 탭·어느 열 머리글인지 가리킬 수 있고, 같은 증명이 받쳐 줄 때만 채택한다. 이 단계는 기본 꺼짐이다(min): 모델이 켜져 있어도 `GUILDOPS_RATE_HYPOTHESIS=1` 없이는 부르지 않는다(`source: model_hypothesis`, 아니면 버리고 `model_rejected` 이슈 `rate_hypothesis`로 센다). 남은 그룹(시트에 근거가 없는 것)은 지금 풀지 않는다(min 판단): 수는 고정값으로 두고 그 그룹의 판매 합계 기록은 `rate_unexplained`로 거절한다. 근거 없는 옛 주 탭을 기록 대상으로 고르는 위험은 총무의 마지막 확인에 맡긴다(min 판단, 아직 decisions 채택 아님). 총무가 근거 칸을 지정하는 길은 넣지 않았다.

**작업이 도는 동안의 기록 쓰기와 같은 파일 다시 올리기(2026-12-02, SQL 064).** Modal Volume은 파일마다 마지막 commit이 남는다. 작업 함수가 길드의 작업을 돌리는 동안 웹 함수가 같은 길드의 기록·비율 쓰기를 commit하면, 작업 끝의 commit이 그 쓰기를 덮거나(작업이 새 계산 저장소를 씀) 쓰기가 작업의 새 저장소를 옛것으로 덮을 수 있었다. 이제 작업 서버는 길드 기록 쓰기(`/records/calc`, `/records/restore`, `/policy/apply`, `/policy/lift`, `/recalc`) 앞에서 그 길드에 도는 작업이 있으면 409 `job_running`으로 아무것도 쓰지 않고, 쓰는 사이에 작업이 가져가지거나 끝났으면 그 컨테이너의 길드 파일을 쓰기 전 사본으로 되돌리고 409 `job_started`로 답한다(commit 없음). 작업 함수는 작업을 가져간 바로 뒤에 Volume을 다시 읽는다. 면은 기록에서 「시트 분석이 도는 중이라 초안을 만들지 않았어요 … 분석이 끝난 뒤 다시 기록해 주세요」, 비율 적용에서 「… 분석이 끝난 뒤 다시 눌러 주세요」를 보인다. 비율 읽기는 작업이 도는 동안에도 바로 답한다(웹 컨테이너는 작업을 돌리지 않음, #104). 같은 파일을 다시 올려 `unchanged`인 작업은 그 길드에 확정 해시 바인딩이 없으면(앞 저장 실패, 048 전 확정) 마지막 확정 실행의 바인딩을 다시 저장한다(모델 호출·재분석 없음). 접수 패널은 「변경 없음 · 화면에 다시 실음」 또는 「변경 없음 · 화면에 못 실음」이다.

**작업은 Modal 작업 함수에서(2026-12-02).** 미리보기에서 Zeus 크기 실제 시트(7.8 MB, 계산 칸 약 2만5천)가 끝나지 않았다: 그래프가 깨우기 요청 안에서 Modal 기본 CPU로 돌다가 `implement` 중에 900초 요청 한도에 걸려 컨테이너가 내려갔고 작업 줄은 `running/implement`로 남았다. 이제 Modal의 깨우기는 정리 뒤 작업 함수 `run_job`(CPU 4·메모리 4096 MB·3600초, 컨테이너 하나)을 띄우고 바로 답한다. `run_job` 호출 하나가 작업 하나를 가져가 돌리고 Volume에 commit한 뒤 다음 호출을 띄운다. 웹 컨테이너는 작업을 돌리지 않고, 기록·정책 요청 앞에서 Volume을 다시 읽는다. 멈춘 작업을 되돌리는 정체 창은 10분 → 70분(`GUILDOPS_JOB_STALE_MINUTES`, 작업 한도보다 길어야 함)이고, 접수 패널은 같은 70분이 지나면 멈춘 숫자 대신 「평소보다 오래 걸리고 있어요 … 새로 고치면 다시 대기열」을 보인다. `implement`는 수식 그래프를 세 번이 아니라 한 번 만든다. 로컬 서버는 그대로다. 배포는 하지 않았다(감독 세션).

**작업 서버 Modal 호스팅(2026-11-29, 준비만, D90).** `ax-agent/jobserver/modal_app.py`가 작업 서버를 Modal 한 컨테이너(FastAPI + 작업 일꾼 스레드, `max_containers=1`)로 올릴 설정과 진입점을 담는다. 작업은 DB(`ingest_jobs`·`ingest_files`)에 있고 작업 폴더는 Volume이며, 끝난 작업과 쓰기 요청마다 commit한다. 쓰지 않을 때는 꺼져 있고(최소 0개) 요청이 오면 켜진다. 대기열 행만으로는 켜지지 않는다. Secret 이름만 참조하고 키가 없으면 시작하지 않는다. 라우트와 그래프는 그대로이고, `create_app(on_change=)`·`Worker(after_job=)`·`build_store`만 더해졌다. 로컬 `serve`는 같다. 배포는 하지 않았다.

**작업 서버 비밀 연결(2026-11-30, 원격 실행 전).** `product/bin/guildops-wire-worker`는 사람이 자기 터미널에서 한 번 돌린다. 링크된 프로젝트가 `ax-guildops`가 아니면 거절하고, 링크 폴더에서 풀러 호스트를 읽는다(출력하지 않음). 로그인 역할 `guildops_worker_login`을 새 무작위 비밀번호로 만들거나 고치고 `guildops_worker`(030: `ingest_*` 함수 실행만)에 넣는다. 그 권한을 상속(`inherit`)하므로 작업 저장소는 트랜잭션 풀러(6543)에서 역할을 바꿀 필요가 없고 `pgstore.py`는 그대로다. 같은 SQL이 다른 역할 소속·`ingest_files`/`ingest_jobs` 읽기 권한이 있으면 거절한다. DSN과 작업 토큰(32바이트 hex)을 만들고 Anthropic API 키는 숨김 입력으로 받는다(빈 값·이상한 글자는 바꾸기 전에 중단). Modal Secret `guildops-ax-agent`에 세 키를 600 권한 임시 파일(`--from-json`, 끝나면 항상 지움)로 쓰고, Vercel `GUILDOPS_JOB_TOKEN`은 표준 입력으로 넣는다(`GUILDOPS_WIRE_TARGETS`, 기본 preview·production). `--job-url`은 `GUILDOPS_JOB_URL`도 넣는다. 출력은 키 이름과 OK/failed뿐이고, CLI 오류는 가진 값을 모두 `[hidden]`으로 바꿔 보여 준다. 다시 돌리면 비밀번호와 토큰이 DB·Modal·Vercel에서 같이 바뀐다. `guildops-modal checklist`는 Modal 설치를 `uv tool install modal`로, 비밀 단계를 이 스크립트로 안내한다.
**웹 업로드 → 작업 대기열과 깨우기(2026-11-30, 플랜 23).** 작업 서버(`GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`)가 설정돼 있고 면 저장소가 Postgres이면, 총무가 올린 `.xlsx`는(2026-12-02 D100부터 총무만, 아래 절) zip 한도 검사 뒤 SQL `ingest_enqueue_upload`(038)로 `ingest_files`에 저장되고 `ingest_jobs`에 작업 하나가 쌓인다(길드당 진행 중 작업 하나, 보관 업로드 다섯 개까지). 면은 곧바로 `POST /jobs/wake`를 한 번 부르고 2.5초만 기다린다. 작업 서버는 깨어나면 `ingest_requeue_stale(70)`(컨테이너가 꺼져 `running`으로 남은 작업을 다시 대기로, 세 번째면 `failed`. 2026-12-02 전에는 10분)과 `ingest_files_expire()`(만료 업로드 삭제)를 부른다. 로컬 서버는 대기열을 그 요청 안에서 780초까지 하나씩 돌리고, Modal은 작업 함수 `run_job`을 띄우고 바로 답한다(위 「작업은 Modal 작업 함수에서」). 일꾼 스레드와 잠금을 같이 써서 한 번에 한 작업이다. 비우는 깨우기는 하나뿐이고, 그 사이에 온 깨우기는 정리만 하고 바로 답한다(요청 자리를 붙잡지 않음). 깨우기가 실패해도 작업은 대기로 남고, 다음 업로드·다시 분류·대기 중인 작업의 접수 화면 열기가 다시 깨운다. 접수 작업 패널은 DB의 작업 줄·이슈를 읽고 "다시 분류"는 `needs_review` + `classification_failed`·`model_failed`일 때만 보인다. 작업 서버가 없으면 예전 Node 읽기(탭 자리 정하기 → 넣기)가 그대로 돈다. 세션 없는 POST는 본문과 상관없이 401이다. 대기열 저장이 목록에 없는 이유로 실패하면 면 로그에 Postgres 코드와 문장만 남는다(2026-12-01).

**시트 넣기는 조각으로(2026-12-01, SQL 052).** 실제 시트 시험에서 7.8 MB 워크북 하나가 1.5–10분 걸렸고(풀러에서 bytea 인자 하나를 받는 문장이 500초 넘게 `wait Client`), 두 길드가 같이 올리면 실패했다. 작업 서버가 있는 Postgres 면의 시트 넣기 패널은 이제 파일을 1 MiB 조각으로 보낸다. 브라우저가 sha256을 계산하고 `POST /g/[guild]/intake/upload?step=begin`(이름·크기·해시)을 보낸다. 면은 세션·총무/승인자를 보고 `ingest_upload_begin`을 부른다(진행 중 작업·보관 다섯 개면 여기서 바로 거절). 조각마다 요청 하나(본문 1 MiB 이하, Vercel 본문 한도 안)가 `ingest_upload_chunk`(base64 문장 하나, 자기 트랜잭션)로 들어가고 패널은 「보내는 중 a / b MB」를 보인다. 실패한 조각은 세 번까지 다시 보낸다. 마지막에 `step=finish`가 한 트랜잭션에서 `ingest_upload_tail`(마지막 두 조각)로 zip 중앙 디렉터리 한도를 보고, `ingest_upload_finish`가 조각 수·크기·sha256을 맞춘 뒤 DB 안에서 이어 붙여 044 `ingest_enqueue_upload`에 넘긴다. 그래서 저장되는 `ingest_files`·`ingest_jobs` 행, 모든 검사, 작업 서버의 `ingest_job_file` 읽기는 그대로다. 면은 예전처럼 작업 서버를 한 번 깨운다. finish가 답한 뒤에는 창을 닫아도 작업이 DB에 있다. 미완료 업로드는 시작한 사람만 채우고, 1시간 뒤 만료된다. 면에 조각 경로가 없으면(fixture, 작업 서버 없음) 409 `intake_chunks_off`이고 패널은 예전 한 요청 업로드로 돌아간다. 한 요청 업로드 경로(대화창 첨부 포함)는 그대로 남아 있다.

**시트 넣기는 구글 시트 링크로(2026-12-03, D108, SQL 068).** 시트 넣기 패널의 첫 입력은 「구글 시트 링크」 칸이다(「구글 시트 링크를 붙여 넣어요 · 링크가 있는 사람 보기 공유」, 「가져와요」). 파일 올리기는 그 아래 「파일로 올리기」 접힌 칸에 그대로 있다(작업 서버가 없으면 펼쳐 둔다). 패널은 `https://docs.google.com/spreadsheets/d/<id>/…`가 아닌 글을 보내지 않는다. `POST /g/[guild]/intake/sheet-link`(총무만, D100)가 세션·역할을 보고 링크를 다시 읽은 뒤(`lib/intake/sheet-link.js` `parseSheetLink`, `gid`·`usp`는 버림) 샘플 길드면 하루 시트 횟수를 세고(D107) 작업 서버 `POST /intake/sheet-link`에 길드·총무 id·링크(또는 `refetch`)·샘플 길드의 크기 한도를 보낸다. 작업 서버(`ax-agent/jobserver/sheet_link.py`)는 068 `ingest_sheet_link_prepare`로 총무·진행 중 작업·보관 수를 먼저 보고, `docs.google.com/spreadsheets/d/<id>/export?format=xlsx`를 직접 가져온다(넘겨주기는 https `docs.google.com`·`*.googleusercontent.com`만, 다섯 번까지). 공유되지 않은 시트(로그인 페이지·401·403·HTML)는 「링크가 있는 사람 보기로 공유해 주세요」, 404는 「시트를 찾지 못했어요」, 10MB 넘음·zip 아님·압축 한도 넘음은 저장 없이 거절이다. 받은 xlsx는 대기열에 올리기 전에 sharedStrings를 칸이 쓰인 순으로 다시 매기고 zip 시각을 고정한다(구글 내보내기가 같은 내용인데 문자열 순서를 섞음). 모르는 구조는 받은 바이트 그대로다. 파일 올리기는 이 정규화를 하지 않는다. 그 바이트를 068 begin·chunk·finish가 052 조각 업로드 함수를 그 총무로 불러 넣으므로 `ingest_files`·`ingest_jobs`·sha256·한도·작업 서버 읽기는 파일 업로드와 같다. 면은 업로드처럼 작업 서버를 깨우고 접수 줄이 상태를 보인다. 길드의 마지막으로 끝난 작업(확정·변경 없음)과 같은 내용이면 새 파일·작업 없이 「시트가 바뀌지 않았어요」다. 링크는 길드에 하나 남고(`ingest_sheet_links`), 총무에게 「마지막으로 가져온 때 …」와 「다시 가져오기」(남은 링크를 다시 가져옴)가 보인다. 화면에는 시트 id가 가지 않고, 작업 로그에는 id의 sha256 앞 12자만 남는다. 작업 서버가 없으면 409 「여기서는 링크로 가져올 수 없어요. 파일로 올려 주세요」.

**시트 넣기 화면(2026-12-03, D110 P1-6·P2-4, 면만).** 시트 넣기는 두 카드다. 왼쪽(375px에서는 위) `#intake-source`는 남은 구글 시트 링크가 있으면 「지금 쓰는 시트」(「구글 시트 링크 · 마지막으로 가져온 때 …」, 바뀐 것이 없었으면 「바뀐 것 없음」, 「다시 가져오기」)이고 링크 칸은 「다른 시트 링크 넣기」 접힘 안이다. 링크가 없으면 「시트 가져오기」와 링크 칸이 펼쳐져 있다. 「파일로 올리기」 접힘은 그 아래 그대로다. 오른쪽 `#intake-steps`는 네 단계(가져오기 → 시트 목록 → 자리 확인 → 넣기)이고 지금 단계 하나만 펼친다(`features/intake/steps.js`). 가져오기는 「아직 연결 전」과 「기본 틀로 시작해요」, 시트 목록은 읽는 중(파일 조각 진행, 링크를 보내는 동안 「시트를 가져오는 중 · N초째」, 작업이 대기·도는 동안 「탭과 칸을 읽는 중 · 2분 4초째」처럼 사람 말 단계와 1초마다 느는 경과 초, 노드 순서 진행 막대, 회색 skeleton, 「이 화면을 떠나도 읽기는 계속돼요.」), 자리 확인은 로컬 미리보기의 탭 목록 하나(자리 없는 탭 먼저, 5줄 뒤 「더 보기 (n)」, 「넣어요」)와 작업의 처리할 것(행동·대화창 문장), 실패한 작업이면 「이 시트를 끝까지 읽지 못했어요.」와 「다시 해요」, 넣기는 「넣었어요.」·명단에 넣을 이름 또는 작업의 운영 안내 머리 줄·다음 할 일·알아 둘 것(줄마다 문장 하나, 행동 링크는 그 아래)이다. 예전 폼 위 접수 줄(「접수 작업 · 확정됨 기록 N줄: …」)과 계산 묶음 제목 셋은 없다. 셸의 접힘은 「기록」(`#intake-record`)이고 그 안 `JobsPanel`에만 최근 작업(5줄 뒤 더 보기), 작업 서버 보낸 곳·돌린 곳, 노드 이름이 든 단계 줄, 검사 통과, 분류 숫자, 끝난 것이 있다. 데스크톱(1024px 이상) 두 카드는 같은 줄이라 높이가 같다. 서버 경로·SQL·역할 규칙(총무만)은 그대로다.

**시트 넣기 속도(2026-12-01).** 조각 업로드의 단계마다 면은 문장 묶음 하나(단순 프로토콜, 인자 없음, 한 암묵 트랜잭션)를 보낸다: `set local role guildops_app`, 쿠키 해시로 `find_session`의 사용자를 `app.user_id`에 두기, 052 함수. 함수에 넘기는 행위자는 그 사용자가 URL 길드의 총무·승인자이고 데모가 아닐 때만 사용자 id이고 아니면 NULL이라 함수가 거절하며 아무것도 남지 않는다. 그런 거절(`actor_mismatch`·`not_staff`·`demo_guild`·`unknown_guild`)은 한 번 더 읽어 세션 없음(401)과 역할 없음(403)으로 나눈다. 값은 `lib/data/sql-literal.js`의 글자 집합을 통과한 것만 글로 들어간다. finish는 꼬리 읽기와 대기열 넣기 두 묶음이다(zip 한도를 Node에서 본 뒤에 쌓는다). 1 MiB 이하 파일은 패널이 `step=whole` 요청 하나로 보내고 면은 sha256·zip 한도를 본 뒤 044 `ingest_enqueue_upload`를 묶음 하나로 부른다. 업로드 답은 깨우기를 0.3초까지만 기다린다. 면의 다른 모든 트랜잭션(`asUser`)도 설정 두 문장을 인자 없이 본문 첫 문장과 같이 보낸다. 측정은 `wiki/findings.md` 2026-12-01 「속도」.

**접수 작업 패널의 항목과 운영 안내(2026-11-30, F4).** 패널은 운영 안내의 머리글과 다음 할 일(번호 목록)을 먼저 보인다. 안내는 작업 서버가 실행 요약의 `guide`(운영 안내서 `operator_guide.json`의 상태·머리글·다음 할 일·이슈별 대화창 문장·탭이 간 화면)를 작업 줄 `summary.guide`에 쓴 것이고, 로컬 LIVE 경로는 `run.json`의 `guide`(옛 실행은 `operator_guide.json`)를 읽는다. 안내가 저장되지 않은 옛 작업은 "이 작업에는 운영 안내가 저장되지 않았어요"라고 말한다. 이슈 줄은 지금 상태대로 세 묶음이다(2026-11-30, 작은 화면 6건): "처리할 것"(적용 전·적용 안 함·원본 보기만, 할 일 하나씩), "알아 둘 것"(서비스가 이미 적용한 것: 무엇이 적용됐는지 문장으로, 예: 시트 계산은 적용됐고 비율만 아직 정해지지 않았어요), "끝난 것"(사람이 볼 차례였다가 확정에 넣으며 끝난 것, 문장은 과거형). 탭이 간 화면 링크의 글은 총무·승인자가 보는 탭 이름을 쓴다(참여 기록 → 명단 기록, 분배 → 정산 내역). 전투력 줄·명단의 측정 시각은 KST 날짜·시각(`formatMeasuredAt`)이고 원시 ISO 문자열은 나오지 않는다. 명단 표 위에 「전투력은 시트의 장비 점수예요」(출처가 시트인 줄이 있을 때)가 붙는다. 남은 항목(적용 전·적용 안 함·원본 보기만)은 쉬운 뜻, 상태, 탭 이름(안내에 있으면, 없으면 순번), 할 일 하나를 보인다: 다시 분류(검토 대기 + 분류 실패 + 작업 서버 켜짐일 때만, A19 라우트), 이 화면의 업로드 폼으로 다시 올리기, 탭이 간 화면(안내의 "은행관리 › 분배" 같은 화면 이름 → 영역·탭), 원본 보기, 분배 비율. 확정·변경 없음 작업에서 "적용 전"(예: 다시 올린 바뀐 탭 `reupload_changed_tab`)은 "검토를 마치고 확정에 넣었어요"로 끝난 항목이다. 대화창 문장은 복사만 한다. 패널은 금액을 승인하지 않는다. 접힌 "검사와 단계"에는 확정 조건·엄격 검사·검증 통과, 분류 개수(`decisions`: 자동 제안 → 검토에서 바꾼 항목 수 → 확정본), 노드 순서가 있다. 읽는 법: `service_binding.json`은 `structure`가 쓴 검토 전 제안이고, `review.json`은 에이전트 검토가 그 제안을 바꾼 목록이고, 확정 바인딩(`packets/…/confirmed-<해시>.json`)이 둘을 합친 결과다. 셋이 다르게 보여도 확정본이 길드에 간다. 인벤토리(`sheet_inventory.json`)의 `unread`·`unread_tabs`는 게임 프레임 팩에 이름이 없어 이름으로 자리를 못 정한 탭이다. 그 탭도 뒤 노드가 읽고 분류한다. `run.json`의 `node_log` 줄마다 `model_calls`가 그 노드의 모델 호출 수다.

**접수 작업 목록(2026-11-30, H3).** 패널 위쪽에 이 길드의 최근 작업 10개(최신순, 접수 시각 KST·상태·보낸 곳·돌린 곳·다시 분류)가 있고, 줄을 누르면 `?area=intake&job=<id>`로 그 작업의 운영 안내·항목별 할 일·검사와 단계가 열린다(접힌 칸도 열린 채로). 다른 길드의 작업 id나 없는 id는 보이지 않고 최신 작업과 "고른 작업은 이 길드 목록에 없어요" 한 줄이 나온다. Postgres 경로만이다(로컬 LIVE `jobs_view`·합성 작업은 목록 없이 최신 하나).

**작업 서버 로그(2026-11-30, F4).** 작업 서버(`ax-pipeline serve`, Modal)는 stderr에 JSON 한 줄씩 남긴다: `server_start`(모델·저장소 종류), `wake`(되돌린 작업·만료 파일 수), `job_claimed`(작업 id·게임·모델·다시 분류 여부), `node_start`·`node_end`(노드, 초 = 그 노드 시작 줄부터 결과까지의 벽시계 시간, `store_seconds` = 그 뒤 단계 기록 쓰기, 건너뛴 노드는 `skipped`, 모델 호출 수, 성공 여부. H3 전에는 노드 자체의 반올림 값이라 다시 올린 같은 시트의 건너뛴 노드와 빠른 노드가 0.0이었고, 단계 기록 쓰기(원격 psql 약 1.5초)가 다음 노드 줄 사이에 숨어 있었다), `job_finished`(상태, 실패 노드·코드, 모델 호출 합, 이슈·차단 수). 작업이 깨우기 요청 안에서 돌든 일꾼 스레드가 가져가든 같은 줄을 쓴다. 깨우기가 끝나면 `wake_done`(이번 깨우기가 돌린 작업 수), 일꾼·깨우기의 예외는 `worker_error`(어디서·예외 종류, 같은 종류는 한 번)다. 모든 줄과 작업 줄 `summary.ran_on`에 서버 이름 `runner`(로컬 `local`, Modal `modal`, 환경 `GUILDOPS_JOB_RUNNER`)가 붙는다. 같은 DB 대기열을 두 서버가 같이 보더라도 작업은 면이 보낸 서버에서만 돈다(아래 절, 044). 옛 작업 줄(보낸 곳 없음)은 어느 서버든 가져가므로, 한 서버의 로그에 그 작업 줄이 없으면 다른 서버가 돌린 것이다(`summary.ran_on`으로 확인). 로컬 `guildops-remote-run`에서는 `var/remote-run/job.log`다. 허용한 키만 쓰고 문자열은 짧은 코드(영문·숫자·`_ . : -`)만 통과한다. DSN·토큰·키·경로·탭 이름·금액처럼 보이는 값은 버리고 키 이름만 `dropped`에 남긴다.

**DB 연결이 잠깐 끊겨도 작업이 죽지 않음(2026-12-01).** 작업 저장소(`ax-agent/jobserver/pgstore.py`)는 부를 때마다 `psql`을 새로 띄운다(풀러 6543에 새 TCP·TLS·인증, 작업 하나에 수백 번). 실제 시트 시험에서 그중 한 번의 연결 실패가 `DbError`로 작업 전체를 `worker_exception`·`unknown:dberror`로 끝냈다(evidence 뒤 단계 기록, frame의 파일 읽기). 이제 `PsqlRunner`가 psql의 오류 글을 나눈다: 연결을 열지 못함(`connect`: 거절·초기화·주소 못 찾음·`timeout expired`(연결 대기 10초 `PGCONNECT_TIMEOUT`)·클라이언트 수 초과·풀러 최대 클라이언트·SSL SYSCALL 등, 문장이 서버에 가지 않았음) → 모든 호출을 다시 시도. 문장을 보낸 뒤 끊김(`lost`: `server closed the connection unexpectedly`, `connection to server was lost` 등, 첫 시도가 커밋됐을 수 있음) → 두 번 해도 같은 호출(`idempotent=True`)만 다시 시도. 인증 실패·없는 테넌트(`connect_fatal`)와 SQL 오류(`sql`: 거절 코드·제약·문법)는 다시 시도하지 않는다. 다시 시도는 0.5초·1.5초·4초 뒤 세 번(첫 시도 포함 네 번)이다. 호출마다 다시 해도 되는 까닭: `step`은 같은 값을 다시 쓰고, `read_file`·`get`은 읽기, `finish`는 작업 id로 이슈 줄을 바꿔 쓰며 첫 시도가 커밋됐으면 다시 시도가 `job_not_running`을 받는데 그때 작업 줄을 읽어 상태·`run_id`·`ran_on`이 이번 결과와 같으면 끝난 것으로 본다(다르면 그대로 오류), `store_power`는 두 번째가 `already_stored`로 거절되고, `store_binding`은 같은 바인딩을 다시 쓰면 그 줄을 바꾸고 이미 기다리는 이름은 건너뛴다, `binding_failed`는 요약 키 하나, `requeue_stale`·`expire_files`는 이미 처리한 줄을 다시 건드리지 않는다. `claim`(두 번째 작업을 가져갈 수 있음)과 `rerun`(두 번째 작업을 쌓음)은 연결을 열지 못한 경우만 다시 시도한다. 그렇게 잃은 작업은 `running`으로 남고 정체 창(70분, 2026-12-02 전에는 10분) 뒤 깨우기가 되돌린다. 단계 기록(`step`) 쓰기가 다시 시도 뒤에도 실패하면 작업 로그에 `worker_error`(where `step`)만 남기고 작업은 계속 돈다(패널의 단계 칸이 늦을 뿐). 작업이 DB 오류로 실패하면 이슈 코드는 `DbError`가 아니라 짧은 원인 코드다: `db_connect`·`db_lost`·`db_connect_fatal`·`db_sql:<거절 코드나 오류 앞 낱말>`(예: `db_sql:duplicate_key_value_violates_unique_constraint`). 파일 읽기 실패는 `workbook_unreadable`(코드 같음). 작업 로그 `worker_error`(where `read`·`job`·`step`·`poll`·`wake`)는 그 코드와 `cause`(오류 첫 줄에서 DSN·호스트·주소·포트·사용자·데이터베이스 이름과 따옴표·괄호 안 값을 뺀 글, `password authentication failed`는 `authentication failed`)를 남긴다. 오류 글에서 값이 들어가는 `DETAIL:` 줄은 버린다.

**작업은 보낸 서버에서만(2026-11-30, G4, SQL 044).** 작업 서버 둘(배포된 Modal `modal`, `guildops-remote-run`의 로컬 `local`)이 같은 `ax-guildops` 대기열을 본다. 면은 업로드를 쌓을 때 자기가 깨우는 작업 서버의 이름을 작업 줄 `ingest_jobs.runner`에 적는다(`ingest_enqueue_upload`의 네 번째 인자). 이름은 면 환경 `GUILDOPS_JOB_RUNNER`이고, 없으면 Vercel에서 `modal`, 그 밖에서 `local`이다(`guildops-remote-run`은 면과 작업 서버 둘 다 `local`을 넣는다). 값이 있는데 이름 꼴(`[a-z0-9_-]{1,20}`)이 아니면 아무것도 쌓지 않고 503 `intake_runner_unset`이다(대화창 첨부는 `queue_refused`). 작업 서버는 `ingest_claim_job(일꾼, 자기 runner)`로 자기 이름의 작업과 이름 없는 작업만 가져가고, 깨우기의 `ingest_requeue_stale(10, 자기 runner)`도 그 둘만 되돌린다(세 번째면 `failed`도 그 둘만). 그래서 깨우기 안의 비우기와 일꾼 스레드의 폴링 모두 다른 서버의 작업을 건드리지 않는다. 다시 분류(`ingest_job_rerun`)는 요청을 받은 작업 서버의 이름으로 새 작업을 쌓는다. 이름 없는 작업(044 전에 쌓인 줄, 다시 배포하지 않은 면의 세 인자 호출)은 예전처럼 어느 서버든 가져간다. 다시 배포하지 않은 작업 서버(한 인자 함수)는 이름 없는 작업만 가져가고 되돌린다. 길드당 진행 중 작업 하나는 서버와 상관없이 그대로다. `GET /jobs/{id}`는 `runner`를 같이 준다. 접수 작업 패널은 "작업 서버: 보낸 곳 local · 돌린 곳 modal" 한 줄을 보인다(보낸 곳이 없으면 "지정 없음(어느 서버든)", 아직 안 돌았으면 "아직 없음", `ran_on` 전의 줄이면 "기록 없음"). SQLite 작업 저장소는 서버 하나의 파일이라 이 규칙이 필요 없다(`runner` 인자를 받기만 한다).

**실제 시트 시험 작은 면 4건(2026-12-01, 면만).** ① 이미 쓴·만료된·없는 초대의 `POST /invite`는 500이 아니라 거절 화면이다. 포스트그레스 저장소가 `redeem_invite_create_session`의 `invite_used` 등을 `{ ok: false, reason }`로 돌려주고 `invite-flow.js`가 409·410·404·429 화면과 돌아가는 링크를 낸다. ② 승인자의 `?area=intake`는 시트 넣기로 열린다(`AREAS.intake`가 총무·승인자). ③ 접수 작업 줄은 "기록 N줄: 처리할 것 · 알아 둘 것 · 끝난 것"이고 패널 본문과 같은 `jobItems` 분류를 쓴다. ④ 도는 작업은 "돌리는 곳"(보낸 서버)과 현재 단계의 경과 시간("evidence · 2분째")을 보인다. 경과는 단계를 쓸 때 함께 바뀌는 `ingest_jobs.updated_at`에서 읽는다. 로컬 합성 작업 `GUILDOPS_FACE_SYNTH_JOB=3`이 도는 작업이다.

**API 키 없이 두 경로(2026-11-30, 원격 실행 전).** 배포 때 모델은 `GUILDOPS_MODAL_PIPELINE_MODEL`(`api` 기본, `none`; 다른 값은 거절)이고 `deploy_config`가 이미지 환경 `GUILDOPS_PIPELINE_MODEL`로 굽는다. `product/bin/guildops-modal deploy --no-model`이 `none`을 넘긴다. `none` 컨테이너는 `ANTHROPIC_API_KEY` 없이 시작하고 그래프는 규칙만 돌아 규칙으로 못 정한 시트는 `needs_review`, 분류 다시 실행은 `model_off`다. `guildops-wire-worker --skip-model-key`는 키를 묻지 않고 Secret에 두 키만 쓴다. `--local-env`(wire-worker와 `guildops-wire-db`)는 만든 값을 `product/bin/guildops-local-env`로 `var/secrets/remote-run.env`에도 쓴다: 값은 표준 입력으로만, 같은 폴더 600 임시 파일 → 옮김, 다른 키 보존, 저장소 안에서 git이 무시하지 않는 경로·심볼릭 링크·상대 경로는 바꾸기 전에 거절. `product/bin/guildops-remote-run`은 그 파일을 줄 단위로 읽어(source하지 않음) 본인 소유·600·허용 키 셋·두 URL이 `ax-guildops` 풀러 6543과 맞는 역할인지 보고, 아니면 아무것도 켜지 않는다. 맞으면 로컬 작업 서버(`ax-pipeline serve` 127.0.0.1:8790, `GUILDOPS_PIPELINE_MODEL=local`, 작업 DSN·토큰만)와 로컬 면(`guildops-face dev` 127.0.0.1:3456, `GUILDOPS_FACE_BACKEND=postgres`, 웹 URL·`GUILDOPS_JOB_URL`·같은 토큰만)을 각자 프로세스 그룹으로 켜고(셸의 다른 `GUILDOPS_*`·`ANTHROPIC_*`는 넘기지 않음) 두 주소만 출력한다. 출력은 `var/remote-run/{job,face}.log`(600). Ctrl-C는 두 그룹을 끄고, 하나가 끝나면 다른 것도 끈다.

**승인된 참여·전투력 비율이 보상 초안을 나눈다(2026-11-30, G3, SQL 043, 규칙은 제안).** 승인된 판이 기본 방식 참여·전투력 비율이면 보상 등록에 「참여·전투력 비율 (참여 60 / 전투력 40, 비율 버전 1)」이 생기고 분배 방식이 거기서 시작한다(`lib/ratio/reward.js`, `extrasFromStaff`). 그 방식의 초안은 `create_ratio_draft`가 만든다: 참여 몫은 참석자에게 똑같이, 전투력 몫은 마지막 전투력 기록에 비례(`split_weighted_pools`), 남는 금액은 길드 잔여 줄. 초안 `params`에 `source: ratio`·판 번호·두 비율이 남는다. 전투력 기록이 없는 참석자가 있으면 초안이 없고 조건이 행사에 남아(`reward_terms` `ratio_weights`) 다음 명단 저장 때 다시 시도한다. 승인된 판이 없으면 이 방식은 거절된다(`not_template_weights`, 아무것도 쓰지 않음). 엔빵·전투력·기타 %·시트 공식은 비율을 읽지 않는다. 정산 내역 근거·정산 상세·반영 대기·계산 결과는 `settlement_run_basis`로 "참여 60 / 전투력 40, 비율 버전 1" 또는 "엔빵"을 보인다(구성원은 반영된 줄만). 같은 규칙의 fixture 거울은 `lib/data/fixture.js` `ratioDraft`와 `lib/data/splits.js` `splitWeightedPools`다.

**전투력은 길드 시트의 장비 점수에서(2026-11-30, H1, SQL 046, 규칙은 제안).** 시트를 올려 작업이 확정되면 ax-agent가 고른 전투력 열(머리글 줄에 이름 머리글과 장비 점수·장비점수·전투력·CP 같은 머리글이 같이 있는 열, `ax-agent/power_column_rules.json`. 규칙이 못 정하면 모델이 탭 이름과 머리글만 보고 가리키고 코드가 다시 확인한다)을 코드가 칸마다 읽어 캐릭터별 전투력으로 저장한다(출처 시트, 탭·칸·머리글, 작업 id, 확인자 = 올린 총무·승인자). 빈칸·0·글·음수·소수, 명단에 없는 이름, 같은 이름 여럿, 시트에 두 번 있는 캐릭터는 저장하지 않고 열린 칸으로 남긴다(0으로 바꾸지 않음). 이름은 그 작업 길드의 캐릭터에서만 찾는다. 나중에 올린 전투력 사진이 더 새 값이 되고 이력은 둘 다 남는다. 참여·전투력 비율 초안은 이 전투력을 쓰고, 전투력이 없는 참석자가 있으면 지금처럼 초안을 만들지 않는다. 길드관리 › 명단은 전투력 아래 출처나 열린 이유를, 총무·승인자에게는 명단에 없는 시트 이름을 보인다. 합성 워크북은 `examples/ax-agent/workbooks/zeus_power.py`로 만든다.

**전투력 열은 분배 수식에서 먼저 찾는다(2026-12-01, D94).** 게임 안의 강함을 재는 수(장비점수, 스펙, 아이템 레벨, 템렙, 투력, CP, gear score …)는 모두 전투력이고 길드 시트에는 언제나 하나가 있다. 전투력 열은 첫 분석, 그래프의 structure 노드(분류와 같은 단계)가 답한다. 그래서 검토를 기다리는 실행(`needs_review`)에도 요약 `power`와 `combat_power.json`이 있고, implement는 그 답을 저장과 명단 후보에 쓴다. 못 찾으면(`none`·`ambiguous`) 이슈 `power_unresolved`(warn, guild_apply `blocked`: 나머지 시트는 적용, 전투력만 빠짐)가 접수 패널의 「처리할 것」에 오르고 운영 안내가 어느 머리글이 전투력인지 묻는다(SQL 049가 이 종류를 받는다). `power_column.propose`는 세 길을 차례로 본다. (1) 수식: 분배 수식이 라벨에 전투력과 비중·가중이 있는 입력 칸(예 `전투력 비중`)으로 무게를 주는 칸별 항을 찾고, 그 항이 다른 열에서 계산되면(예 `J = 2^((B-100000)/$K$4)`) 사람이 치는 원래 열(B)까지 따라간다. 그 표의 줄이 구성원이고, 글이 서로 다른 열이 이름 열이다. 같은 줄의 다른 가중 항(참여)은 `support_columns`로 남긴다(`source: formula`, 요약에 `formula_cell`·`weight_cell`). 주차 탭이 여럿이면 전투력 값이 가장 많은 표, 같으면 앞 탭. (2) 머리글 규칙(`power_column_rules.json` 2판): 전투력 낱말이 넓어졌고 TOP·순위·랭킹·현황·미확인·비중·클래스별 머리글은 전투력이 아니다. 이름 머리글이 모르는 말이면 숫자가 없는 머리글 줄 아래에서 글이 서로 다른 열을 이름 열로 본다. 이름이 반복되는 표(몇 개 길드 이름이 줄마다 되풀이되는 순위표)는 구성원 표가 아니다(요약 `rejected.repeated_names`). (3) 모델: 머리글만(D86). 앞 두 길이 아무 후보도 못 내고 명단 탭도 없으면 이름 머리글이 있는 모든 탭을 보인다. 명단 후보(048)는 이제 고른 구성원 표(전투력 열의 줄)에서 먼저 온다. 전투력도 다른 가중 입력(참여)도 숫자가 없는 줄, 세 줄 이상 되풀이되는 이름, 창고·길드·혈맹·합계 같은 묶음 낱말이 든 이름은 후보로 올리지 않고 센다(`no_value`·`repeated`·`group_label`). 전투력 열이 없거나 남는 이름이 없을 때만 확정 결과의 명단 자리 이름을 쓴다. 합성 워크북은 `examples/ax-agent/workbooks/power_shapes.py`(제우스형 `zeus`, 히트2형 `hit2`).

**나란히 놓인 묶음과 빈 전투력 칸(2026-12-01, 히트2).** 실제 히트2 시트의 전투력 낱말은 한 탭 5행의 `스펙(공명방)` 네 칸(D·G·K·N)뿐이다. 공명방 넷을 나란히 둔 표로, 묶음마다 이름 열 다음에 스펙 열이 있고 스펙 칸은 거의 비어 있다. 전에는 네 열을 첫 묶음의 이름 아래 경쟁 후보 넷으로 읽어 `ambiguous`였다. 이제 (1) 한 머리글 줄에 같은 전투력 머리글이 여러 번 있고 그 앞마다 이름 열(이름 머리글, 없으면 그 구간에서 글이 서로 다른 열)이 있으면 한 구성원 표로 읽는다: 줄은 모든 묶음의 이름 줄(왼쪽 묶음부터), 줄마다 값 칸은 그 묶음의 스펙 열, 이름 칸은 그 묶음의 이름 열이다(`groups`, 요약 `columns`). (2) 전투력 열은 있는데 이름 줄 중 숫자가 든 칸이 20% 미만이면(규칙 3판 `empty_below_share`) 상태는 `empty`다. 숫자가 없는 후보는 숫자가 있는 후보와 겨루지 않는다. 값은 저장하지 않고, `power_unresolved`(code `empty`) 줄이 그 탭 순번과 머리글 칸을 갖고, 운영 안내가 탭 이름·칸·머리글 글과 줄 수를 말하며 사진으로 넣을지(「전투력 올리기」) 시트에 직접 적어 다시 올릴지 묻는다. (3) 모델 단계는 머리글마다 머리글 칸과 숫자 칸 수를 받고(값·이름은 없음, D86), 버린 가리킴은 까닭별로 센다(`model_rejected` code `power_column:few_numbers` 등, 요약 `model`). (4) `product/bin/ax-power-explain BOOK.xlsx`는 감독 세션이 실제 워크북에서 판단의 구조(탭 순번, 머리글 칸·글, 이름 열, 줄·숫자·서로 다른 이름 수, 판단)만 본다. 묶음 표의 저장은 SQL 054가 `columns`를 받아야 된다(그 전에는 `bad_row`로 저장 실패, 작업은 확정 그대로). 합성 워크북은 `power_shapes.py hit2-parties`(빈 스펙)·`hit2-parties-filled`.

**확정된 업로드가 화면과 명단 후보를 채운다(2026-12-01, SQL 048, D93).** 시트 넣기로 올린 작업이 확정되면 작업 서버(로컬·Modal 같음)가 바로 그 실행의 확정 결과(계산 결과·입력 줄, 화면이 정해진 항목)를 길드 DB에 쓴다(`ingest_job_store_binding`). 그래서 홈·길드관리·은행관리가 그 시트의 표를 보이고 새 길드 안내가 사라진다. 시트의 이름(전투력 열을 고른 구성원 표의 이름, 없으면 확정 결과의 명단 자리. D94로 순서가 바뀌었다)은 명단 후보로만 올라가고, AI는 캐릭터를 만들지 않는다. 총무는 길드관리 › 명단의 「시트에서 읽은 이름」에서 「모두 추가」나 줄마다 추가·제외를 한다. 추가된 사람에게는 그 시트의 전투력이 붙는다(빈칸·0은 열린 칸). 이미 있는 캐릭터나 이미 기다리는 이름은 다시 올리지 않는다. 저장이 실패해도 작업은 확정으로 남고 작업 요약 `binding_store`가 실패를 말한다. 접수 작업 패널의 단계는 지금 도는 노드를 보인다(전에는 끝난 노드). 로컬 로더 `binding_load.py`는 같은 줄 생성기(`build_payload`)를 쓴다.

**구성원이 원본 보기에서 자기 줄을 받는다(2026-12-01, SQL 056, D96 보완).** 전에는 바인딩 저장이 계산에 쓰는 칸(숫자)만 두어서, 표의 이름·머리글·합계·잠정 메모가 DB에 없었다. 그래서 캐릭터가 있는 구성원도 자기 줄을 받지 못했고(051이 이름 열을 못 찾음), 총무 표에도 이름이 비었다. 이제 그래프가 확정 결과가 보여 주는 줄의 글자 칸(항목의 줄과 그 위 세 줄, 그 줄의 모든 열; 탭 항목은 탭 전체)을 `sheet_labels.json`에 쓰고, 작업 서버가 계산 행과 함께 `binding_labels`에 넣는다. 같은 정의를 다시 올리면 이전 이름은 지워진다. 구성원은 이름이 앞뒤 공백만 뗀 채 정확히 같은 줄과 길드 합계 줄만 받는다. 분배 결과 열처럼 표 안에 이름이 없으면 같은 줄 옆 열의 이름으로 찾는다. 다른 사람의 줄은 오지 않고, 잠정 표와 캐릭터가 없는 구성원은 전과 같다(안내만). 총무·승인자는 모든 줄을 이름과 함께 본다. 로컬 경로(`binding_view.py`)도 길드 폴더의 `sheet_labels.json`으로 같은 규칙을 쓴다.

**글자 칸은 조용히 끊지 않는다(2026-12-02, SQL 066).** 보여 주는 줄의 글자 칸은 5만 칸에서 끊겼고, 실제 히트2 시트가 그 한도에 걸렸다. 뒤쪽 범위의 이름이 빠지면 그 범위의 구성원은 원본 보기에서 자기 줄을 못 찾는다(다른 사람 줄이 새지는 않음). 이름 열은 보이는 열에서도 줄의 다른 열에서도 찾으므로 어느 열도 미리 빼지 않는다. 한도는 40만 칸·글 16 MB로 실제 길드 시트보다 훨씬 크고, 그래도 넘으면 넘은 칸 수로 이슈 `labels_capped`(알림, 적용)가 「처리할 것」에 오른다. 계산과 분배는 그대로 적용된다.

**열 전체를 줄마다 읽는 시트(2026-12-02).** `COUNTIF($E$2:$E$4801,E2)`처럼 줄마다 같은 열 전체를 읽는 열은 수식 의존 그래프에 줄 × 열 칸의 간선을 만들어, 합성 큰 시트(`big_shape.py --lookups` 1.0, 4800줄)가 45분 넘게 끝나지 않았다. 이제 범위 하나는 그 열의 정렬된 수식 줄 구간이고, 그래프 걷기(평가 순서, 미지원 전파, 순환 판정, 필요한 칸 닫기, 입력을 바꿀 때 다시 계산할 칸)는 구간 위 세그먼트 트리 노드를 지난다. 계산 결과, 상태, 순환 판정, 계산 정의(간선 수·순서 해시 포함)는 그대로다. 자기 칸이 든 범위(`A4 = SUM(A1:A5)`)와 범위를 지나는 순환은 전처럼 `circular`다.

**나란히 놓인 묶음과 근거(2026-12-01 프리뷰 재시험, SQL 058, D96 보완).** 공명방 편성표처럼 한 시트 줄에 네 묶음(`캐릭터명 | 스펙(공명방)` 네 번)의 구성원이 함께 있으면, 056에서는 구성원이 자기 줄의 다른 묶음 이름·값과, 근거 펼침에서 다른 구성원을 봤다. 다른 묶음 이름이 아직 캐릭터가 아니면 "아는 이름"으로는 잡히지 않았다. 이제 `binding_screen_read`가 이름 열의 첫 이름 줄 위(표 위 세 줄부터)에서 같은 라벨이 두 열 이상에 있는 가장 아래 줄을 라벨 줄로 본다. 이름 열의 라벨이 놓인 열들이 묶음이고, 같은 자리에 같은 라벨이 모든 묶음에 되풀이되는 열이 그 묶음의 값 칸이다(번호·빈칸·비고 열은 어느 묶음에도 들지 않는다). 구성원은 자기 이름이 있는 자리마다 그 묶음 칸만 한 줄씩, 묶음 라벨을 머리글로 받는다(합계 줄 없음). 묶음을 가르지 못하면(이름 라벨이 되풀이되지 않음) 표는 운영진만 보고, 라벨 줄 없이 보이는 다른 열에 아는 이름이 있는 표(판매자·구매자)도 운영진만 본다. 구성원 블록은 `own: true`이고 근거(`cells`)는 보여 주는 칸 주소(`C11:D11`)만이다. 면의 근거는 칸 주소가 아닌 글자를 버리고, 구성원에게 "내 칸 … 다른 길드원 칸은 보여 주지 않아요"를 보인다. 운영진은 전과 같다. 로컬 경로 `binding_view.py`도 같은 규칙이다.

**구성원의 기여·입출금·지원은 자기 줄만(2026-12-02 실제 시트 프리뷰, SQL 061, D96).** 제우스 실제 시트를 올린 프리뷰에서 캐릭터 하나가 연결된 구성원이 길드관리 › 기여에서 명단 전원의 이름·포인트를, 은행관리 › 입출금에서 반영된 보상의 다른 참석자 이름을 봤다(서버 HTML·RSC에서 개수만 셈). `face_read`(029 본문 그대로, 061)는 이제 구성원에게 기여는 자기가 주인인 캐릭터 줄만, 입출금(`credit`)·지원(`adjustment`)은 자기 캐릭터 줄과 캐릭터 없는 길드 줄(종류만)만 준다. 캐릭터가 없는 구성원은 기여·자기 원장 줄이 없다. 명단은 길드 전원 그대로(min 2026-12-02), 은행 위 합계와 길드창고 잔여 줄도 그대로, 총무·승인자 읽기도 그대로다. 로컬 픽스처 저장소도 기여를 같은 규칙으로 거른다. 원본 보기의 탭 이름 목록(`guild_source`)은 시트 탭 제목 그대로라 구성원 닉네임이 들어 있을 수 있다(관찰만, 바꾸지 않음).

**시트 분석의 모델 호출이 사용 기록에 남는다(2026-12-01, SQL 057, D64).** 작업 서버는 작업이 끝나면 그 실행의 모델 호출(구조 분류, 검토, 전투력 열, 비율 가설, 수리; `claude -p`나 Anthropic API)마다 `model_usage_logs` 한 줄을 쓴다(feature `mapping`, backend, 모델, 토큰, 비용, 지연, 성공 여부, 길드, 그래프 노드, 작업 id). 실패한 호출도 짧은 코드로 남는다. 프롬프트·셀 값·이름은 없다. 같은 작업을 두 번 쓰지 않고, 쓰기가 실패해도 작업 결과는 그대로다. 관리자 `/admin/usage`가 이 줄을 읽는다.

**제외한 시트 이름은 다음 업로드에서도 빠진다(2026-12-01, SQL 053, D97).** 총무가 명단의 「시트에서 읽은 이름」에서 「제외」한 이름은 같은 길드의 다음 확정 업로드에서 다시 후보로 올라오지 않는다(앞뒤 공백을 뺀 정확히 같은 이름만, 비슷한 이름은 맞추지 않음). 작업 요약 `binding_store`가 그 수를 `skipped_excluded`로 센다(048의 `skipped_member`·`skipped_pending`은 그대로). 총무에게는 시트 이름 아래 접힌 「제외한 이름 N」이 있고, 줄마다 「다시 후보로」를 누르면 그 이름이 다시 기다리는 후보가 된다(캐릭터는 여전히 총무의 추가가 만든다). 제외와 되돌리기 모두 감사 줄이 남는다. 승인자·구성원은 이 목록과 단추를 보지 못한다. 명단 기록에서 손으로 뺀 후보는 이 규칙이 아니다.

**분류 기준과 분배 정책(2026-11-28, 제안).** 분류 팩(`ax-agent/model-context/work_units/feature_split.md`)의 자리는 서비스가 그 정보를 어디에 쓰는가로 정의한다. 지난 판매 기록 탭(아이템·획득자·구매자·비용)은 서비스가 계산에 쓰지 않으므로 원본 보기다. `implement`는 확정 분류에서 길드 분배 정책 `distribution_policy.json`을 뽑는다(`pipeline/policy.py`, 계약 `ax-agent/feature-context/contracts/distribution-policy.v0.1.unapproved.json`): 분배 수식이 읽는 입력 칸의 가중치(전투력·참여 비율), 출처 칸, 설명 글과의 불일치, 잔여는 길드 몫, 공성·포인트·세금 제외, 저장된 시트 입력과 차이 0 증명. 현재 정책 파일은 `<work_dir>/<길드>/distribution_policy.json`이고 작업 서버 `GET /policy/{길드}`, `POST /policy/apply {guild, ratios:[{key,pct}], actor}`로 읽고 조정한다(입력 칸 변경, 합 100, 조정 가능 항목만). 시트 없는 길드는 `template_policy`(기록 없음 엔빵, 참여 기록 있음 참여 100%, 참여·전투력 50/50). `ax-pipeline example-run`은 합성 시트로 돌려 단계·묶음·분배 비율·운영 안내서 미리보기 HTML을 쓴다.

**lift·DB 작업 저장소·사후 검사(2026-11-28, 제안).** 비율이 수식 안 숫자인 항목은 정책에 `factors`(`needs_lift`)로 보이고, `POST /policy/lift`로 올리면(D95부터 총무 혼자, actor·approved_by가 같아도 됨) 같은 탭의 서비스 입력 칸으로 옮겨져 조절할 수 있다(새 줄 재계산 차이 0일 때만, `product/service/calc_lift.py`). 작업 서버는 `GUILDOPS_JOB_DB_DSN`이 있으면 Postgres 저장소(SQL 030: `ingest_files`, 가져가기·파일·단계·결과·다시 실행·멈춘 작업·만료 함수, `guildops_worker` 역할)에서 업로드 파일을 읽는다. 원본 보기만 가진 탭은 길드관리 묶음에 두고, 같은 모양 탭이 서로 다른 자리로 나뉘면 `sibling_slot_mismatch`로 사람 검토를 거친다.

## Next 면

`product/face/`가 제품 면이다. 진입점은 `./product/bin/guildops-face`이고 `next dev`·`next start` 모두 `127.0.0.1`만 연다. 기본 포트는 3456이다. 검사는 `python3 -m unittest product.service.test_next_face`가 그 서버를 띄워 호출한다. 데이터 층·사용량 로거 단위 검사는 `cd face && node --test lib/`다.

읽기와 쓰기는 `product/face/lib/data/` 한 층이다. `GUILDOPS_DATABASE_URL`이 있고 `GUILDOPS_FACE_BACKEND`가 `fixture`가 아니면 `postgres`(스키마 `guildops_v07`)다. 그 밖은 합성 `fixture`다. 작업 화면 `/g/[guild]`는 `faceRead` 한 번이다. postgres는 `select guildops_v07.face_read(...)` 한 문장이고 `sql.begin`과 `set local role`을 그 경로에서 쓰지 않는다. 픽스처도 같은 JSON 계약 v2(`product/face/lib/contract/face_read.schema.json`, `staff` 칸 필수)이다. 구성원 응답에는 그 영역 데이터만 있고, 미반영 금액과 `settlement_lines`·draft 필드가 없다. 총무·승인자 초안은 같은 `face_read`의 `staff`다. 쓰기가 끝나면 `revalidateTag("g:"+길드)`다. Vercel 함수 지역은 `sin1`이다. postgres 트랜잭션(쓰기)은 `set local role guildops_app` 다음에 `set_config('app.user_id', …, true)`를 부른다. 세션·초대는 `find_session`·`revoke_session`·`revoke_all_sessions`·`redeem_invite_create_session`·`insert_invite` 디파이너 함수로만 다룬다. 앱은 `insert_session`을 부르지 않는다. 연결 문자열은 오류에 넣지 않는다.

영역 이동은 `next/link`다. 렌더 경계는 아래다.

| 부분 | 렌더 | 이유 |
| --- | --- | --- |
| 껍질, 영역 이동, 위 막대, 접근 판정 | 서버 | 세션·역할은 클라이언트를 믿지 않는다 |
| 영역 본문 첫 화면(칩·명단·참여·은행·메모) | 서버, `faceRead` 한 번 | 왕복 한 번. 초안 금액은 구성원 묶음에 없다 |
| 영역·탭·기간 이동 | 클라이언트 `next/link`. 기간·탭은 `prefetch={false}`, 영역은 기본 미리 읽기 | 서버가 그 주소를 다시 그린다 |
| 명단 정렬(투력순/참여율순) | 클라이언트 | 이미 받은 줄만 본다 |
| 챗봇 런처 | 클라이언트 | 이미 클라이언트다 |
| 사진 올리기·확인 줄 고치기 | 클라이언트 | 기존 POST |
| 입찰 칸·남은 시간·상태 | 클라이언트. 열려 있고 보일 때만 `GET /g/[guild]/auctions/[id]/live`를 10초마다. `Cache-Control: no-store` | 캐시하지 않는다 |
| 시트 넣기 탭·자리 없는 수 | 클라이언트 | 입력 |
| 관리자 사용량 표 | 서버 | 관리자만 |

캐시: postgres `faceRead`는 세션 해시 키 메모리 캐시다. `status !== 200`과 총무 `staff` 묶음은 넣지 않는다. 픽스처 검사는 캐시하지 않는다. 라우터 캐시는 `staleTimes` dynamic 30초·static 180초다. 로그인한 HTML은 `Cache-Control: private, no-store`다. 모든 경로에 CSP(`frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Permissions-Policy`, HSTS가 붙는다. 초대 화면은 `Referrer-Policy: no-referrer`다. 스크린샷 팩(지시 절·스키마·게임 프로필)은 실행 중 디스크에서 읽지 않는다. 빌드 전 `scripts/sync-screenshot-pack.mjs`가 팩을 `lib/screenshot/pack.generated.js`로 옮겨 번들에 들어가고(2026-12-02 프리뷰 보상 등록 500 고침), 게임 프로필은 프로세스에서 한 번 파싱한다. `face_read` 스키마도 정적 JSON import다. `/g/[guild]` 응답에 `Server-Timing: db;dur=<ms>;desc="face_read", rt;desc="<n>"`이 있다.

입찰·정정·출금 폼은 `RefusalGuard`가 제출을 가로챈다. 403·400이면 같은 화면에 사유 모달이 뜨고 입력값은 남는다(거절 화면의 첫 문장을 `refusalMessage`가 읽는다). 입찰 규칙 거절은 최소>최대·시작가 미만·마감·자격 밖을 사유로 낸다. 낙찰 정정은 선택 사유를 받고 비우면 사유 없이 기록한다. 스크린샷 확인 화면은 읽은 이름이 명단과 정확히 같고 그 이름이 한 명일 때만 연결하며, 같은 이름이 둘이면 미정이라 총무가 명단 id로 고른다. 확인 칸의 `모름(미확정)`은 정확히 맞는 줄도 연결하지 않는다.

**LIVE 결과 화면(B3, 로컬).** `GUILDOPS_FACE_LIVE=1`이면 확정 분류의 keep·combine 항목이 화면 아래 표로 그려진다(`binding_view.py`). 구성원은 결과 부분만, 총무·승인자는 입력·계산도 본다. 버림·미정은 그리지 않는다. 적용 불가 탭은 원본 보기 목록으로만 센다. 세 길드(제우스·로드나인·히트2)는 같은 틀에 데이터만 다르다. **접수 작업(B4)**은 총무·승인자의 접수 화면에 최근 실행의 상태·확정 조건·오류 줄을 보여 주고, 조건이 맞을 때만 다시 분류 버튼을 낸다. **CSV(B5)**는 참여·정산·원장·잔액 네 종류를 내려받는다(구성원은 자기 줄만). 포스트그레스 저장소는 028 함수로 같은 화면을 읽는다(`binding_screen_read`, `export_rows`). **구성원의 시트 표(D96, SQL 051)**: 구성원은 표마다 자기 캐릭터의 줄과 머리글, 이름 없는 합계 줄만 받는다. 자기 줄은 표의 이름 열(길드 캐릭터·대기 중 시트 후보 이름이 가장 많은 열)이 캐릭터 이름과 정확히 같은 줄이다. 이름 열이 없는 표와 잠정 계산 표(`잠정`·`가계산`·`임시 계산`)는 운영진만 본다. 캐릭터가 연결되지 않은 구성원은 표 없이 안내 한 줄만 본다. 거르기는 데이터베이스 함수가 하고, 면은 받은 줄과 안내(`member_scope`)만 그린다. 총무·승인자는 전부 본다. 로컬 실제 적재에서 세 길드의 개수가 LIVE 경로와 같다. **임시 사진(D70)**: 읽은 스크린샷은 24시간 동안 총무에게 썸네일로 보이고, 만료 뒤에는 읽을 수 없다. **B1b 핵심**: 새 보상 기록은 합성 시트의 계산 정의에 써서 엔진이 다시 계산하며, 모르는 칸은 미정이고 입력은 되돌아간다(얼굴 연결은 아직 없다). **분배 비율(B ratio)**: 길드관리 `분배 비율` 탭은 A의 비율 칸을 보인다. 총무는 어느 길드에서나 초안을 만든다(2026-11-30, SQL 041 `propose_ratio_draft`): 승인된 시트 판이 있으면 그 판을 시트 기본값에서 조정하고, 없지만 작업 서버 시트 정책에 조정 가능 칸이 있으면 첫 시트 초안을 만들고, 시트 비율이 없으면 기본 방식(엔빵·전투력·참여·전투력 비율 w1 + w2 = 100)에서 시작한다. 칸마다 바꿀 수 있는/없는 이유를 적는다(시트 입력 칸, 수식 안 숫자는 lift 전, 판매 합계에서 계산, 뗄 비율은 정책 값). 작업 서버에 연결하지 못하면 시트 비율이 있을지 몰라 초안을 막는다. 다른 승인자가 승인한다. 시트 초안은 작업 서버에 반영된 뒤 기록되고, 기본 방식 초안은 작업 서버 없이 기록된다. 승인된 방식은 `guild_policies`로 가서 다음 보상 초안의 기본 방식이 된다. 승인된 참여·전투력 비율의 몫은 `split_template_weights`가 내지만 보상 등록 경로는 아직 부르지 않는다(화면에 그렇게 적는다). 구성원은 승인된 판과 근거만 본다. 금액 미리 보기는 브라우저 폼 안에서 칸마다 계산하고(주소에 금액을 넣지 않는다) 나머지는 길드 잔여다. 서버가 꺼져 있으면 승인하지 못한다. POST 뒤 303 `Location`은 요청과 같은 출처의 경로(`/g/…`)다. 로컬 `next start`에서 요청 주소가 `localhost`로 보여도 다른 호스트로 튀지 않는다. 권한은 세션이다. 배포 쿠키 이름은 `__Host-go_session`(Secure, HttpOnly, SameSite=Lax, Path=/, Domain 없음, 14일)이다. 로컬 비배포는 `go_session`이다. Secure 여부는 `NODE_ENV === "production"`만 본다. 쿠키 값의 sha256 해시 → 세션(만료·철회 아님) → 사용자 → 멤버십 → 역할. 길드 화면 판정은 `requireGuildRole` 하나다. 세션이 없는 실제 길드는 401이고 구성원 칸이 없다. 다른 길드 멤버십의 길드 읽기는 404다. 쓰기는 403이다. 데모 길드(`is_demo`, 픽스처 `g-demo`)는 세션 없이 구성원 보기로 읽고, 쓰기는 403이다. `/admin/usage`는 `requireAdmin`이 `users.is_admin`을 보고, 아니면 404다. POST는 같은 출처(`Origin`/`Host`)만 받는다. Discord 전에 총무 `POST /g/[guild]/invites`가 초대 링크를 한 번 보여 준다. 총무 폼은 구성원 역할만 고른다. 관리자만 승인자·총무 초대를 만든다. `GET /invite/[token]`은 확인 버튼만 그리고 `__Host-go_invite`(또는 로컬 `go_invite`, 10분)를 심는다. 미리보기 GET은 초대를 쓰지 않는다. `POST /invite`가 그 쿠키로 `redeem_invite_create_session`을 부르고 세션 쿠키를 심은 뒤 `/g/<slug>`로 보낸다. 토큰 원문은 HTML·DB·로그·리다이렉트 주소에 남기지 않고 해시만 둔다. 쿠키 없는 POST와 두 번째 사용·만료는 거절한다. `POST /logout`은 그 세션을 철회하고, `POST /logout-all`은 그 사용자의 세션을 모두 철회한다. 배포와 postgres 백엔드에서는 `?role=`과 `?admin=1`을 무시한다. 픽스처이고 `GUILDOPS_FACE_DEV_ROLE=1`일 때만 `?role=`이 합성 사용자를 고르고 `?admin=1`이 합성 관리자를 고른다.

입장 `/`는 GuildOps가 길드 분배와 잔고를 보는 화면이라고 말한 뒤, 데모 길드와 제우스·로드나인·히트2 입장을 보여 준다. 금액 칸은 없다. `GET /login/discord`는 `/`로 보낸다. 합성 목업은 제우스와 데모만 칸이 있다. 다른 길드는 시트를 넣기 전까지 구성원에게 금액 없이 “아직 이 면에 없어요”이고, 총무·승인자에게는 빈 틀과 `시트 넣기` 링크다(`guildGate`). `frame=1`이면 세 길드 모두 `frame_view` JSON을 같은 영역에 넣는다.

작업 화면은 `/g/[guild]` 하나다. 역할은 세션 멤버십의 `member`·`operator`·`approver`다. `area`는 `home`·`guild`·`bank`·`memo`와 총무 `raid`·`intake`·`rules`·`power`, 승인자 `approve`(기본 `home`), `tab`은 길드 `roster`·`raids`·`contribution`·`source`와 은행 `split`·`sales`·`ledger`·`support`·`checks`·`warehouse`, `period`는 `1d`·`7d`·`30d`(기본 `7d`)다. 역할이 갖지 않은 영역은 내 현황으로 떨어지고 폼을 그리지 않는다. `/g/[guild]/bank`는 `?area=bank`로, `/raid`는 `?area=guild&tab=raids`로 보낸다.

모든 작업 화면에 `#topbar`, `#area-nav`(내 현황, 길드관리, 은행관리, 기타메모), `#period`(1일, 7일, 1달, 활성에 `aria-current`), `#range`, 오른쪽 아래 AI 런처 `#assistant-launcher`(D109)가 있다(로컬 데모 길드 `g-demo` 빼고). 내 현황(모든 역할)은 `#my-home` 안의 `#home-metric-bank`(내 잔액 `#home-balance`), 이 기간 줄 한 목록 `#my-ledger`(`#home-ledger` 카드), 열린 입찰이 있을 때만 `#home-bids`, `#home-character`(`#combat`, 이 기간 참여 N회), 항상 `#my-items`(비면 「아직 낙찰한 아이템이 없어요」)다(P0-4, ui-13). 전투력이 없으면 칸 문구는 정확히 “전투력 · 아직 연결 전”이고 0이 아니다. 길드관리는 `#roster-table`·`#raid-log`·`#contribution-table`·`#source-sheets`와 정렬 링크 투력순·참여율순이다. 명단 전투력 칸은 “아직 연결 전”이지 0이 아니다. 은행관리는 탭 둘 「내 은행」·「길드 은행」이고 길드 은행 분배 칩이 `#bank-table`(상태 배지 계산됨·승인 대기·반영됨)이다. 검산 `#checks`(“검산은 원장이 아니에요”)는 기타메모 › 검토 안에 있고 총무·승인자만 본다(P1-3). 기타메모는 `#memo-list`와 `#review`이고 검토에 금액이 없다. 메모는 시트별 묶음이고 줄마다 날짜와 출처를 보이며 묶음당 5줄 뒤는 `더 보기`로 접는다. ID처럼 생긴 제목은 `이름 없는 줄`이다. 홈과 은행은 한 응답에 `#bank-table`과 `#my-ledger`를 같이 두지 않는다.

구성원 응답(모든 area·tab·period)에 `#tonight`, `#connect`, `#approve-desk`, `name="sale_minor"`, 초안 금액, 내판가가 없다. 구성원 `POST /g/[guild]/tonight`·`/connect`·`/invites`·`/approve`는 403이고 금액 표가 없다.

총무 `area=raid`는 `#screenshot-drop` 두 칸(참여 사진·아이템 사진)과 `#tonight` 손 입력 폼이다. 사진은 `POST /g/[guild]/screenshot`로 올린다. 한 번에 세 장, 장당 5MB. 파일의 `type`은 보지 않고 PNG·JPEG·WebP 매직 바이트만 받는다. 한 변이 4096px를 넘거나 1600만 화소를 넘으면 디코드 전에 거절한다. PDF와 큰 파일은 모델을 부르기 전에 거절한다. 서버는 이미지를 메모리에서 한 번 읽고(로컬은 임시 파일 뒤 `finally`에서 삭제) 저장하지 않는다. 로컬 `claude -p`는 그 임시 파일만 `Read`하고 Bash·Write·Edit·WebFetch·WebSearch는 막는다. 읽기는 `GUILDOPS_SCREENSHOT_BACKEND`가 고른다. 기본은 로컬 `claude_cli`(`claude -p --model claude-haiku-5-5`), Vercel에 작업 서버 주소(`GUILDOPS_JOB_URL`)가 있으면 `job_server`(2026-12-02), 주소가 없는 Vercel은 `anthropic_api`, 검사는 `fake`, `off`는 읽지 않는다. `job_server`는 사진마다 작업 서버 `POST /screenshot/read`에 작업 토큰으로 길드·게임·종류 힌트·명단 이름·사용자 id·이미지를 보내고, 작업 서버가 길드(있는 길드·같은 게임·그 길드 총무, SQL 065)와 이미지 한도를 다시 본 뒤 같은 팩으로 Haiku 5.5를 Anthropic API로 부르고 사용 기록을 쓴다. 면은 돌아온 줄을 같은 `validateOutput`으로 거르고 사용 기록을 다시 쓰지 않는다. 작업 서버는 이미지를 디스크에 쓰지 않는다. 모델에는 screenshot-read 팩의 지시, 그 게임 프로필 하나, 명단 이름만 넣는다. 호출마다 `model_usage_logs` 한 줄이 남는다. 응답은 확인 화면이고 불확실 줄은 강조한다. 모르는 이름은 “누구인지 몰라요”이고 캐릭터를 만들지 않는다. 아이템 등급·분류는 프로필 목록의 선택만이다. 확인 `POST /g/[guild]/screenshot/confirm`은 확인한 줄만 참석·전리품으로 남기고 초안을 계산한다. 사진은 남지 않고 원장에 바로 넣지 않는다. CLI가 로그인 전이면 “로그인이 필요해요”이고 `#tonight` 손 입력은 남는다. `#tonight` 필드는 보스·내판가·참석·분배 방식(엔빵·전투력·시트 공식·기타 %)이고 기본은 길드 정책이다. 버튼은 “이 시스템에 참석을 적어요”다. 그 POST는 `create_split_draft`로 초안을 만들고 “계산됨 · 승인 전. 은행에 넣지 않아요.”로 그 화면에 남는다. 총무 `area=intake`의 `#connect`는 기존 필드로 `/connect`에 보내고 “원본 칸은 바꾸지 않아요”다. `VERCEL`이면 이 POST는 404다. 로컬에서만 `python3 -m product.service.convert_local`을 띄우고, 자식 환경은 `PATH`·`HOME`·`PYTHONPATH`·`GUILDOPS_*`만 둔다. 파일 이름이 세 길드 워크북과 같으면 `var/local-convert.sqlite`에 기록과 스펙만 넣는다. 원장과 캐릭터 표는 늘리지 않는다. 응답에는 시트 장수와 기록 건수만 있고, 경로와 닉네임은 없다. 시트 넣기 xlsx는 exceljs 전에 zip 중앙 디렉터리를 보고, 항목 300개·한 항목 20MB·합 60MB·압축비 100을 넘으면 거절한다. 작업 서버로 보내는 대기열 경로는 저장 전에 같은 검사를 한 항목 96MB·합 192MB로 한다(`QUEUE_ZIP_LIMITS`, 대화창과 같은 값; 읽기는 작업 서버). 스트리밍 읽기는 시트 100·행 5000·열 200에서 자르고 그 탭은 `truncated: true`다. `intake_id` 작업은 URL 길드와 같아야 하고, 아니면 404다. `rules`는 “아직 열리지 않았어요” 카드다. `power`는 전투력 사진 칸이다. 확인한 줄은 `combat_power_snapshots`에 행을 더하고(`source='screenshot_read'`) 이전 값을 덮어쓰지 않는다. 스냅샷이 없으면 “아직 연결 전”이다. 760px 아래 사진 칸은 “사진 올리기” 버튼이다. 구성원의 `/screenshot`·`/screenshot/confirm`은 403이다. `?sheet=off`이면 총무는 시트 넣기 화면이다.

승인자 `area=approve`는 `#approve-desk`와 “은행에 반영해요”다. 작성자와 같은 사람이면 “초안을 만든 사람은 승인할 수 없어요”이고 상태는 초안이다. 다른 승인자의 POST는 `approve_settlement` 뒤에 `post_settlement`로 원장에 넣고 “은행에 반영했어요.”다. 같은 반영 키는 행을 더하지 않는다.

기간을 바꾸면 `#range`와 날짜가 있는 반영 줄 목록만 바뀐다. 합성 픽스처의 7일은 `2026-11-17 – 2026-11-23`, 1일은 `2026-11-23`, 1달은 `2026-10-25 – 2026-11-23`이다. 기간이 반영된 칩 금액을 초안으로 바꾸거나 반영되지 않은 줄을 더하지 않는다.

`GET /admin/usage`는 서비스 관리자 화면이다. 길드 역할(`member`·`operator`·`approver`)로는 열리지 않고 404이며 숫자가 없다. 쿠키 세션의 `users.is_admin`이 참일 때만 합계와 최근 호출을 보여 준다. 칩은 호출·입력 토큰·출력 토큰·비용·오류율이다. 묶음은 일·기능·모델·백엔드·길드다. 기간은 1일·7일·1달이고 합성 픽스처의 날짜 창은 작업 화면과 같다. 프롬프트·이미지·응답 원문 칸은 없다. 760px 아래는 `.usage-card-row`로 접힌다. 기록은 `product/face/lib/usage.js` `recordModelCall`이 남기고, 인자 이름 `prompt`·`image`·`result`·`text`는 거절한다. 픽스처 백엔드는 합성 로그 스무 줄이다.

라이브 면은 `self_status`를 내 현황, 중앙 은행·지원·검산·창고를 은행관리 탭, 전투력·명단을 길드 명단, 메모를 기타메모, 원본 시트 목록을 길드 원본 보기에 넣는다. 검산 줄은 `#bank-table`에 없고, 은행 시트 닉네임은 구성원 홈에 없다. 히트2는 “전투력 열이 없어요”이고 지원 탭 이름이 없다. 로드나인은 “내판 순번이라는 시트 이름이 없어요.”다.

AI 대화 진입은 하나다(D109, 2026-12-03). 모든 길드 화면 오른쪽 아래에 고정된 둥근 런처 `#assistant-launcher`(56px, 760px 이하는 아래 탭 막대 위 `var(--touch) + 12px + 안전 영역`, 52px)가 창 `#assistant-panel`을 연다. 창은 오른쪽 아래 400×640(데스크톱 크게 보기는 가운데), 760px 이하는 화면 높이의 아래 시트다. 이름과 하는 일은 세션 역할이 고른다: 총무 「총무 AI」(아래 총무 AI 대화, 시트가 붙지 않은 대화는 역할 대화로 답함), 승인자 「승인자 AI」(2026-12-19부터 구성원과 같은 한 줄 창, 제안 질문 「승인할 초안이 있나요?」「지난주 분배 내역은?」「최근 입출금 줄은?」), 구성원 「내 현황 AI」(제안 질문 셋 「내 은행 잔액은?」「이 기간 내 몫은?」「반영 전인 참여는?」과 한 줄 입력). 승인자·구성원은 `POST /g/{guild}/chat`. 오른쪽 「질문」 서랍, 「왜 이 숫자예요?」 칩, 내 현황 줄마다의 「이 줄로 물어요」, 머리 아래 대화 한 줄은 없다.

색은 시스템 설정을 따른다(D110, 2026-12-03): 시스템이 밝으면 밝은 테마, 어두우면 어두운 테마이고 직접 고르는 메뉴는 없다. 토큰은 `goals/ui-ux-redesign-2026-12-03.md` §4·§4.5다(바탕 `#F6F7F9`·카드 `#FFFFFF`·강조 `#3E63A8` 하나, 상태 셋 반영됨·승인 대기·계산됨과 확인 필요, 카드 반지름 14px·입력 10px·칩 999px). 옛 토큰 이름은 새 이름의 별칭이라 정비 전 화면도 같은 색을 쓴다. 두 테마 모두 글자 짝 4.5:1 이상이다(`product/face/scripts/check-contrast.mjs`). 글꼴은 면이 `/fonts/pretendard/`에서 내주는 Pretendard Variable 동적 부분집합이다(화면이 쓰는 글자 묶음 파일만 받음, CSP `font-src 'self'`). 본문 14px, 한국어는 어절 단위로 줄을 바꾸고(`keep-all`) 긴 이름은 넘치지 않게 끊으며, 목록 줄 제목은 말줄임하지 않는다. 숫자 칸은 같은 폭 숫자다. 천 단위 쉼표 헬퍼 `formatNumber`·`formatSigned`·`figureMinor`(`lib/display.js`)는 같다(10500 → `10,500`, 음수 `−50`, 빈 값 `—`). 은행 화면 금액도 이 헬퍼로 쓴다. 상태 배지는 문구와 도형을 함께 보여 준다. 키보드 포커스는 `--focus` 2px 테두리로 표시하고 동작 줄이기 설정을 따른다. 모바일에서는 네 영역이 하단 탭에 표시된다. [공통 토큰 대응](../references/ui-redesign/token-map.md)

데스크톱 사이드바는 길드, 총무의 「＋ 기록하기」, 총무·승인자의 「할 일」(숫자 배지), 네 영역, 내 캐릭터와 역할을 보여 준다. 위 막대는 한 줄이다: 위치(길드 / 영역) · 기간(1일/7일/1달)과 날짜 범위 · 나가기. 좁은 화면(760px 이하)은 아래 탭 네 개에 총무·승인자만 다섯째 「할 일」을 두고, 위 막대는 길드 이름 · 기간 · 나가기 한 줄이다(날짜 범위·영역 이름은 뺌). 「＋ 기록하기」는 좁은 화면에서 할 일 화면 맨 위에 있다(D110). 탭과 영역 링크는 선택한 기간을 유지한다.

내 현황(UI 개선안 P0-4, D110 §3.1, 2026-12-03)은 모든 역할이 같은 화면이다. 위에 내 잔액 하나(천 단위 쉼표)를 한 번 보이고, 이 기간 몫은 잔액과 다를 때만 그 아래 한 줄 「이 기간 +N」(같으면 「모두 이 기간에 들어온 몫이에요」)이다. 그 아래 「이 기간 내역」은 한 목록이다: 내가 참여한 행사(반영됨은 `+내 몫`, 계산됨 · 승인 대기·분배 전은 금액 없음)와 내 원장 줄(출금·정정·시작 잔액·경매 등)을 날짜 순으로 두고, 행사의 반영된 몫과 같은 금액의 원장 분배 줄은 두 번 적지 않는다. 5줄 뒤는 `더 보기 (N)`이고 열면 「접기」다. 행사 줄을 누르면 계산이 펼쳐진다: 엔빵이고 반영된 몫이 보상 ÷ 참여 인원의 버림과 같으면 「30,002 ÷ 3명 = 10,000」과 「나누고 남은 금액(2)은 길드 잔여로 갔어요」, 아니면 보상·방식·내 몫만 나열한다. 참여 인원은 수만, 반영 줄은 「승인자가 승인한 뒤 은행에 반영됐어요」(승인자 이름은 구성원이 읽는 응답에 없어 쓰지 않음). 인원·보상·방식은 페이지가 같은 세션으로 `face_read` guild/raids(인원 수, 구성원에게 이름 없음)·bank/split(구성원에게는 반영된 보상만)과 `settlement_run_basis`를 더 읽어 붙인다(`features/home/basis.js`, 새 SQL 없음, 캐시 응답은 그대로, 실패하면 식 없이). 1024px 이상은 한 격자 두 줄이다: 1줄 내 잔액(2칸)·내 캐릭터, 2줄 이 기간 내역(2칸)과 오른쪽 칸(열린 입찰이 있으면 그 아래 내 아이템). 761–1023px는 두 칸, 760px 이하는 한 줄(내 잔액 → 이 기간 내역 → 열린 입찰 → 내 캐릭터 → 내 아이템). 열린 입찰이 있을 때만 「열린 입찰 N건」+「입찰해요」(기간 유지). 「내 아이템」은 항상 있고 비면 「아직 낙찰한 아이템이 없어요」이며 5줄 뒤는 내역과 같은 「더 보기」다. 이름은 말줄임 없이 줄을 바꾼다. 「왜 이 숫자예요」·「이 줄로 물어요」는 없고(D109), AI 창은 줄을 넘겨 여는 공개 API가 없어 줄 안에 AI 링크를 두지 않았다. 픽스처 내 현황 읽기는 SQL처럼 기록된 행사와 그 캐릭터의 원장 줄을 읽고, 은행 정산 내역 픽스처는 기록된 행사의 실행도 보인다.

총무 보상 등록(`area=raid`, 이전 이름 보탐 기록)은 보탐과 공성을 같은 분류로 받는다(D84). 1단계 위 `보탐 | 공성` 라디오(`content_kind`=`boss`|`siege`, 기본 보탐)를 고르고, 공성도 보탐과 같은 기록 → 초안 → 다른 승인자 승인 → 원장 흐름과 같은 계산 경로를 탄다(공성 전용 규칙 없음). 목록 밖 값은 400이다. 길드관리 `참여 기록`, 은행 분배 표, `반영 대기` 줄에 `보탐`/`공성` 글자 배지(`kind-badge`)가 있다. 라이브(실제 데이터) 화면은 시트 줄 글에 `공성`이 있을 때만 공성으로 보인다. 길드관리의 참여 탭(`tab=raids`)은 총무·승인자에게 `명단 기록`(행사별 참석 인원·이름, 총무만 `명단 기록하기` 폼 → `POST /g/[guild]/roster`), 구성원에게 `참여 내역`(이 기간·전체 누적 참여 `n/m`, 행사별 참석/미체크, 남의 이름 없음)이다. 보상 없는 참여(아이템 없음, 내판가 비었거나 0)는 명단만 남기고 분배 초안을 만들지 않는다. 명단은 `작성 중` → `확정`이다. 작성 중에만 총무가 고치고(승인 전 초안은 같은 방식으로 다시 계산), `명단 확정` 뒤에는 잠긴다. 승인자는 명단이 확정된 행사만 승인한다(반영 대기에 `명단 확정 전이라 승인할 수 없어요`). 참석자를 고르지 않고 보상(내판가)을 적으면 엔빵·전투력은 보상 조건만 행사에 남고(`events.reward_terms`, SQL 040) 초안이 없다. 화면은 `계산됨` 대신 "참석자가 없어 아직 계산하지 않았어요"를 보이고 `명단 기록`으로 보낸다. 그 행사의 명단을 처음 저장할 때 같은 조건으로 초안이 만들어지고, 그 전에는 명단을 확정할 수 없다. 비율·시트 공식은 기다리지 않고 "초안을 만들지 않았어요"라고 말한다. `반영 대기`는 행사 이름·날짜·합계를 보이고, 작성자 자신의 초안에는 반영 버튼이 없다. 내 현황 참여 줄은 실행이 없으면 `분배 전`, 초안이 있으면 `계산됨 · 승인 대기`, 원장에 들어가면 `반영됨`이다. 길드 명단에만 넣은 신규 인원은 그 기록의 참석 명단을 바꾸지 않고 화면도 그렇게 말한다. 사진에서 읽혔지만 명단에 없는 이름과 총무·승인자가 올린 이름은 `신규 인원 후보`이고, 총무가 승인해야 캐릭터가 생긴다. 같은 글자 이름은 거절한다. 은행관리는 `정산 내역`(이전 이름 분배, 줄마다 주차와 보탐/공성 배지, 게임 패치 시각이 없으면 `패치 시각 미확인: 게임의 주간 초기화 시각을 아직 확인하지 못했어요. 월요일 00:00(한국 시간)으로 가정해서 주를 나눠요.`), `개인 은행`(구성원: 내 잔액·내역·출금 요청·내 요청 상태, 총무·승인자: 구성원별 잔액 표)이고 상단 지표 이름은 `길드 보유금`이다. 출금은 구성원이 요청하고(잔액 − 요청 중 합을 넘으면 거절), 총무가 게임 안에서 준 뒤 `처리함`(총무 영역 `처리함`)에서 누르면 음수 `withdrawal` 원장 줄 하나가 생긴다. 다른 승인자가 `반영 대기`의 `사후 확인`에서 확인하기 전에는 `미확인`이다. 거절은 이유가 필요하다. 낙찰 아이템 전달도 처리함에서 `전달함`(되돌리기 가능, 원장 변화 없음)이고 승인자가 확인한다. 시트의 기존 잔액은 시작 잔액 초안으로 들어와 만든 사람과 다른 승인자가 승인해야 원장(`opening`)에 들어간다. 주 경계 값은 `product/face/lib/games/calendar.js` 한 곳(세 게임 모두 아직 없음). 한 번에 한 단계(사진 → 정리 결과 → 내판가 → 결과)다. 사진 업로드 칸은 하나이고 `참여 명단 | 아이템` 토글을 사람이 고른다. 사진은 `POST /screenshot?format=json`으로 읽고 저장하지 않는다. 확인은 `POST /screenshot/confirm`의 `kind=raid`(행마다 `row_kind`)이고 한 번의 `recordAttendance`로 참여자와 아이템을 같이 넣어 초안 하나를 만든다. 아이템 내판가의 합이 판매액이고 몫 계산은 서버다. 분배 방식·비율·보스는 접힌 칸이다. 화면 맨 위에 「무엇으로 기록해요?」(`#reward-entry`) 두 선택지 `사진으로`와 `직접 적기`가 같은 크기로 있고, 고른 쪽 하나만 열린다(`features/staff/client/RewardEntry.js`가 고르지 않은 쪽에 `hidden`; 사진 읽기를 끈 배포본은 `직접 적기`가 기본). 기존 수동 폼 `#tonight`은 `#tonight-manual`(`직접 적기` 쪽) 안에 접힘 없이 있고, 제출 버튼 아래 한 줄 「은행 반영은 승인자가 해요」(D110 P1-5). 375px에서 사진 칸은 96px 높이다. 입력 중 실시간 미리보기는 없고 제출 뒤 `#split-preview`가 보인다. 제출 뒤 결과 화면(`notice=draft-preview`)은 그 행사 id를 `record_event`로 받아 `다음: 이 기록의 명단 확정`(`#roster-next`) 카드를 보이고, 초안에 몫 줄이 있으면 `명단 확정해요`(`POST /g/[guild]/roster`, `action=confirm`, 기존 규칙 그대로: 확정 뒤 고칠 수 없고 승인은 확정 뒤에만) 폼과 `명단 먼저 보기`(길드관리 명단 기록의 그 행사 줄이 열려 있는 링크)를 둔다. 행사 id가 없으면 옛 `명단 기록` 링크만 둔다. 기존 `participation`·`loot`·`combat_power` 확인은 그대로다.

길드관리 명단은 현재 화면의 이름을 검색하고 클래스로 좁힌다. 이름을 열면 현재 응답의 클래스·역할, 전투력, 기간 출석과 제공된 측정 시각을 본다. 모바일에서 클래스는 상세에서 연다. 상세는 Escape와 닫기 버튼으로 닫히고 이름 버튼에 초점이 돌아간다. 원본 보기의 탭과 칸은 읽기 전용이다.

은행관리의 상단은 서버가 제공한 길드 잔액, 길드 잔여, 기간 확정 분배를 보여 준다. 정산과 거래 상세는 제공된 날짜와 상태, 항목, 근거와 반영된 금액을 표시한다. 검산은 별도 탭이다.

기타메모는 제공된 공개 범위와 검토 상태를 표시한다. 길드 규칙은 미연결 안내를 보여 준다. 입장 화면은 데모 링크와 초대 안내를 제공하며 합성 모드에서 역할 진입을 표시한다.

보탐 화면은 사진 입력, 수동 기록, 승인 전 계산을 구분한다. 전투력 화면은 사진 입력과 확인한 스냅샷을 구분한다. 사진을 고르면 기존 폼이 서버 확인 화면으로 이동한다.

시트 넣기는 파일 업로드 뒤 기존 분류별 목록과 시트의 배치 후보를 보여 준다. 탭마다 영역 버튼을 제공한다. 자리 없는 탭이 있는 동안 확정 버튼은 잠긴다. 확정 뒤 원본 보기에서 수식을 읽는다.

## v0.7에서 바뀌는 기능

방향 원문은 `wiki/sources/implementation/GuildOps_AX_Direction_v0.7.md`, 목표 요구는 `wiki/sources/docs/REQUIREMENTS.md`의 V 표, 화면은 `wiki/sources/docs/SCREEN_DESIGN.md`다. 위 절들은 지금 코드다. 아래 표에서 플랜 번호가 저장소에 들어왔다고 적은 줄은 지금 코드다. 입찰·웹 배포·시트 넣기는 아직 코드가 아니다.

| 지금 기능 | v0.7 목표 | 결정 |
| --- | --- | --- |
| 총무가 보스·내판가·참석을 손으로 적는다(`/tonight`) | 총무가 참여·아이템 스크린샷을 올리고, AI 제안 줄을 확인한 뒤 등급(선택)과 내판가만 적는다. **플랜 17이 Next 면에 들어왔다.** 손 입력 `#tonight`은 남는다 | D53 |
| 새 정산은 `equal_split`만. 제우스 가중치는 검토 이슈 | 분배 방식 선택: 엔빵 / 전투력 / 시트 공식(입력 칸) / 기타 %. 기본은 시트 공식 또는 엔빵. 게임 프로필의 길드 정책. Postgres 함수. **플랜 16이 `guildops_v07` 함수와 보탐 선택 칸에 들어왔다.** `007`/`008`은 이 변경에서 원격 적용하지 않았다 | D51, D52 |
| 내판가는 초안 예산 | 내판가 = 입찰 시작가. 봉인 범위 입찰 → 우선 룰(기본 스킬류 = 전투력 우선) → 일반 자동 입찰 경매(2위 + 단위) → 동률 공개 추첨 → 낙찰가가 분배 예산 | D54 |
| 전투력은 시트의 스펙 필드 | 전투력 스크린샷 입력, 시각별 스냅샷. **플랜 17이 `combat_power_snapshots`에 들어왔다.** | D59 |
| 7일 대시보드 | 1일 / 7일 / 1달 선택. **플랜 14가 Next 면에 들어왔다.** | D59 |
| TEXT 키, 길드 범위는 앱 코드 | 묶음 표 UUID·하위 표 bigint, 게임→길드→캐릭터 복합 외래키 테넌트, RLS. **플랜 16a가 `guildops_v07`에 들어왔다.** 기본 serve는 아직 SQLite TEXT 키다 | D58 |
| 역할은 쿠키·주소의 합성 사용자 | 세션 쿠키 → 사용자 → 멤버십 → 역할, 한 함수가 판정. Discord 전에는 초대 링크 세션. 세션 없으면 데모만. **플랜 15a가 Next 면에 들어왔다.** | D62 |
| 사용량 화면 없음 | 서비스 관리자만 `/admin/usage`에서 일·기능·모델·백엔드·길드 합계를 본다. 길드 역할은 404. **플랜 15b가 Next 면에 들어왔다.** | D64 |
| 스샷 없음 | 스샷은 읽은 즉시 지움. 로컬 `claude -p` Haiku 5.5, 배포 Anthropic API. **플랜 17이 두 백엔드를 한 읽기 함수에 넣었다.** `009_screenshot_writes.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다 | D61 |
| 왼쪽 길드·은행·자기 현황·메모, 돌판·청동 재질 | 메인 = 캐릭터별 내 현황. 영역 = 길드관리 / 은행관리 / 기타메모. 둥근·컴팩트·저채도 토큰. **플랜 14가 Next 면에 들어왔다.** 입찰은 다음 플랜 | D55, D57 |
| 시트 분류는 첫 화면 틀(`classify_frame.py`), 세 길드 파일 이름만 | 어떤 시트든 모든 탭이 영역 또는 원본 보기에 자리를 받는다(누락 0). 원본 보존. 시트가 없으면 기본 템플릿 제안 | D55 |
| `127.0.0.1`만. 공개 URL 없음 | Vercel GuildOps 프로젝트 배포. 합성 데모는 공개, 실제 길드는 세션으로 | D56, D62 |
| 작성자 ≠ 승인자, 승인 뒤 원장 | 그대로. 계산은 입력 즉시 보이고, 반영은 승인자가 누른 뒤 | D16 유지 |
| Discord 로그인 없음 | 그대로 백로그. 배포가 먼저 | D56 |

역할은 그대로 셋이다. 총무(operator)는 스샷·등급·내판가를 넣고 AI 제안을 확인한다. 승인자(approver)는 계산된 분배를 은행에 반영한다. 구성원(member)은 내 현황과 세 영역을 보고 입찰한다. 구성원에게 초안 금액과 총무 입력 칸은 없다.

## 입찰과 시트 넣기 (플랜 18·19)

**입찰(`area=bid`).** 총무가 전리품 줄에서 경매를 연다(시작가 = 내판가, 단위·마감은 길드 정책). 구성원은 “이 값 아래로는 안 사요 / 여기까지 쓸게요” 두 칸을 적는다. 마감 전에는 자기 입찰과 입찰 수만 보인다. 마감 때 `close_auction`이 우선 룰(스킬류 기본 = 전투력 우선, 클래스 우선) → 자동 입찰 경매 → 동률 공개 추첨으로 낙찰자를 정하고, 추첨 기록(시드 해시 → 공개 시드)을 남긴다. 낙찰가 합은 총무가 분배 초안(`create_split_draft`)에 넘긴다.

**마감 결과의 이유(2026-11-30, SQL 042).** 마감 카드는 입찰자 이름과 범위를 공개하고, 마감이 뺀 입찰자 아래에 이유를 적는다: 전투력 우선 아이템에서 전투력이 없으면 "전투력 정보가 없어 우선순위에서 빠졌어요", B11 잔액 부족이면 "은행 잔액이 낙찰가보다 적어 다음 순위로 넘어갔어요"(`auction_exclusions`). 입찰자 모두 전투력이 없으면 "일반 경매 규칙으로 정했어요"를 더한다. 유효 입찰이 있었는데 모두 잔액 부족이면 낙찰 줄은 "입찰은 있었지만 은행 잔액이 낙찰가보다 적어 미거래예요"(`no_payable`). "입찰이 없어 미거래예요"(`no_bids`)는 유효 입찰(철회 안 함, 최댓값 ≥ 시작가)이 없을 때만이다. 042 전에 `no_bids`로 기록된 마감이 유효 입찰을 공개하면 "이 마감 기록에는 이유가 남아 있지 않아요"라고 쓴다. 장부(반영된 원장)에 없는 캐릭터의 잔액은 0이다(fixture·JS도 같다). 마감된 카드에는 입찰·마감·연장 칸이 없다. 화면이 아직 다시 그려지지 않았을 때 실시간 값이 마감을 알려 주면 그 칸을 바로 숨기고 카드를 서버에서 다시 그린다. 줄은 `product/face/lib/bids/closed-card.js`가 만든다.

**낙찰가는 길드 은행에서(2026-12-02, SQL 062, D99).** 모든 낙찰은 낙찰자의 길드 은행 잔액에서 낸다. 잔액은 은행관리 › 개인 은행의 그 합이다(분배·정정·시작 잔액·출금·경매 낙찰가·환불). 일반 경매는 042 그대로 잔액이 낙찰가보다 적은 사람을 건너뛰고 다음 입찰자가 자기 가격에 산다. 전투력 우선 아이템은 전투력 높은 순(같으면 공개 추첨 순서)으로 시작가 이상 잔액인 첫 사람이 낙찰한다. 건너뛴 사람 아래에는 "은행 잔액이 시작가보다 적어 다음 전투력 순위로 넘어갔어요", 낙찰 줄은 "앞 순위의 은행 잔액이 부족해 다음 전투력 순으로 낙찰했어요"다. 아무도 못 내면 `no_payable`이다. 낙찰가는 낙찰자 캐릭터의 원장 줄 `auction_payment`(음수)로 빠지고 개인 은행 기록에 「경매 낙찰가」로 보인다. 마감 카드는 "낙찰가는 <이름>의 길드 은행 잔액에서 빠졌어요 (−가격)"와 규칙별로 건너뛴 사람 수를 적는다. 낙찰 취소는 `auction_refund`(「경매 취소 환불」)로 한 번 돌려준다. 062 전에 마감된 낙찰은 소급해서 빼지 않고 카드에 빠지지 않았다고 적는다. 픽스처 저장소도 같은 줄을 쓴다.

**누가 입찰할 수 있는지(2026-12-02, 면만).** 입찰 자격은 길드 정책 `guild_policies.bid_eligibility`다(010·019 `place_bid`): `participants`(기본)는 그 경매가 속한 보상에 참석(`present`)으로 적힌 캐릭터만, `members`는 길드에 내 캐릭터가 있는 구성원 누구나. 열린 경매 카드는 입찰 칸 위에 그 규칙을 한 줄로 보인다(`listAuctions`의 `bidEligibility`). 자격이 없어 거절되면(`bid_not_eligible`, 403) 모달이 규칙과 이유를 말한다: 「이 입찰은 할 수 없어요. 이 경매는 그 보상에 참석한 사람만 입찰할 수 있어요. 내 캐릭터가 그 보상의 참석 기록에 없어요.」 캐릭터가 연결되지 않은 구성원은 참석 대신 「내 캐릭터가 아직 연결되지 않았어요. 총무에게 캐릭터 연결을 부탁해 주세요.」를 받는다(`lib/bids/eligibility.js`). SQL은 바꾸지 않았다.

**경매 열기 폼 자리(2026-11-30, 2026-12-03 D110 고침).** 경매 열기 폼(`#auction-open`)과 올라온 아이템(`#listed-items`)은 총무의 「＋ 기록하기 › 입찰 열기」(`area=bid&tab=open`)에만 접힘 없이 있다. 입찰 목록(`area=bid`)에는 「직접 아이템 적기」 줄도 열기 폼도 없고, 경매를 기다리는 아이템이 있으면 총무에게만 한 줄 「경매를 기다리는 아이템 n개 · 입찰 열기」(`#listed-hint`)가 있다. 구성원·승인자가 `tab=open`을 열면 목록이다. 초대 링크 폼은 모든 총무 화면에서 닫힌 접기 `#invite-fold` 안에 있어 입찰 영역과 겹치지 않는다. 입찰 영역 래퍼는 스크롤 상자가 아니다(`overflow-x: clip`). 열기 폼은 `event_id`를 비워 보낼 수 있고, Postgres는 그때 길드의 가장 최근 일정에 경매를 연다(일정이 없으면 "경매를 열 보스 일정이 아직 없어요"로 거절). 실제 일정 id를 보내면 그대로 쓴다.

**끝난 경매의 추첨 검증(2026-11-30, 2026-12-03 P0-5로 접음).** 추첨 칸은 마감 때 공개 추첨으로 정해진 경매에만 있다. 추첨 없이 정해진 경매(대신 올림·혼자·우선 룰·미거래)의 카드에는 추첨 칸이 아예 없고, 경매 번호·시드 해시·시드도 글로 나오지 않는다. 추첨이 있었던 경매는 「추첨 검증」 접기 하나다: 접힌 줄에는 시드 해시 앞 8자와 검사 결과(시드의 SHA-256이 해시와 같으면 「✓ 일치」, 다르면 「⚠ 불일치」)만 있고, 펼치면 시드 해시·시드 전체(각각 「전체 복사」 버튼, D110), 경매 번호, 「시드의 SHA-256이 마감 때 기록한 해시와 같아요」(다르면 총무에게 알리라는 문장), 「직접 다시 계산해요」 접기가 있다: 같은 최댓값 입찰자를 캐릭터 번호 순으로 줄 세우고, 시드와 경매 번호를 이어 붙여 SHA-256을 구해, 앞 8자리(16진수)를 후보 수로 나눈 나머지가 순번이다. 공개된 입찰로 후보를 다시 만들 수 있고 기록된 낙찰자를 그대로 재현하면 "후보 n명 · 순번 k → 낙찰자"를 보이고, 재현하지 못하면(전투력·클래스 우선처럼 입찰만으로 후보를 못 만드는 추첨) 방법만 보인다. **마감 전에는 시드도 해시도 어디에도 없다**: 화면 데이터(`listAuctions`)는 닫힌 경매만 해시·시드를 싣고, 실시간 값(`/auctions/<id>/live`)의 `seed_hash`는 열린 경매에서 `null`이다(SQL `auction_live`는 해시를 얼굴 서버에 주지만 브라우저에는 가지 않는다). 계산은 `product/face/lib/bids/draw-record.js`다.

**마감 카드는 결과 한 문장(2026-12-03, P0-5, 면만).** 마감된 경매 카드의 첫 줄은 결과 한 문장이다(`product/face/features/bid/result-line.js`): 낙찰이면 「<이름>가 <가격>에 낙찰 · 길드 은행에서 −<가격>」(추첨이었으면 「· 공개 추첨」을 넣고, 062 전 마감이면 길드 은행에서 빠지지 않았다고 쓴다, 이름 뒤 조사는 받침에 맞춤), 취소된 낙찰이면 「낙찰을 취소했어요 · <이름>의 길드 은행에 +<가격> 돌려줬어요」, 낙찰자가 없으면 낙찰 줄의 이유 문장(`no_bids`·`no_payable`, 042 전 기록이면 이유가 남아 있지 않다는 문장)이다. B11이 누군가를 건너뛰었으면(D99, `auction_exclusions`의 `balance_short`·`balance_short_power`) 그 아래 한 문장이 이름과 이유를 말한다: 「<이름>는 은행 잔액이 낙찰가보다 적어 입찰 순서에서 건너뛰었어요.」 / 「… 시작가보다 적어 전투력 우선 순서에서 건너뛰었어요.」 공개된 입찰 줄·낙찰 줄·은행 문장(위 042·062 문단의 줄 그대로)은 「입찰 내역 N건」 접기 안에 있다. 총무 카드의 낙찰 정정 폼(사유 선택)은 카드 아래 「⋯」 접기 안에 있어 열기 전에는 보이지 않고, 구성원·승인자 카드에는 「⋯」가 없다. 규칙 네 줄은 열린 경매 카드마다 닫힌 「규칙」 접기(`data-bid-rules`) 안에 있다(2026-12-03 D110: 화면 머리의 빈 「입찰 방법」 접기를 뺐다). 열린 경매 카드는 그대로 입찰 칸 위에 자격 규칙 한 줄을 보인다. 분류 칸이 비어 있으면 `—` 대신 줄을 그리지 않는다. 375px에서 전체 해시·시드는 카드 안에서 줄바꿈되고 가로 스크롤이 없다. 서버 규칙·SQL·`listAuctions` 데이터는 바꾸지 않았다.

**시트 넣기(`area=intake`).** 총무가 xlsx를 올리면 탭마다 계산 역할을 정한다: 계산에 쓰는 시트(입력·장부), 계산 결과 시트(검산), 계산과 무관한 시트. 그 결과로 길드관리·은행관리·기타메모·원본 보기에 두고, 근거(“정산내역이 이 탭을 읽어요”, 수식 칸 수, 이름)를 보여 준다. 자리 없는 탭이 0개여야 “넣어요”가 열린다. 원본 칸은 바꾸지 않고, 이 예전 경로는 파일을 저장하지 않는다(작업 서버가 설정되면 업로드는 위 대기열 경로로 가고 파일은 `ingest_files`에 작업이 끝난 뒤 24시간까지 남는다). zip은 풀기 전에 항목 수·크기·압축비를 보고, 시트는 100장·행 5000·열 200에서 자른다. 잘린 탭은 목록에 “이 탭은 앞에서 잘랐어요”다. 다른 길드의 `intake_id`는 404다. 원본 보기는 그 길드 구성원에게 읽기 전용이다.

## 판매 합계 되짚기 화면 (갈래 B, 2026-11-29)

- **보상 등록.** 그룹의 `accepts_total`이 참인 기록(수식 안 숫자를 판매 합계에서 되짚는 그룹)만 「판매 합계」 칸과 사람별 점수 칸을 보인다. 고정 그룹은 합계 칸이 없다. 거절 이유는 한국어 문장으로 인라인에 보이고 페이지는 유지된다(`product/face/lib/record/engine-reasons.js`).
- **계산 위치.** 화면은 몫과 비율을 계산하지 않는다. `POST /records/calc`가 준 `lines`·`remainder`·`derived`만 쓴다. `engine-record.js`는 칸 모양만 만든다(합계 없음·0 이하·점수 합 0 같은 빈 칸을 엔진 전에 거른다).
- **흐름.** 초안은 SQL 초안 경로(`recordAttendance`)로 만들고, 승인·원장·은행·CSV는 기존 경로를 그대로 쓴다. 반려는 `POST /records/restore`로 되돌린다.
- **비율 화면.** 뗄 비율(`cut`)은 한 줄로 보인다(정책 값, 승인된 정책 적용으로만 바뀜). `derived_by` 배수는 읽기 전용「판매 합계에서 계산됨」이다. 새 화면·새 비율 저장소·새 API는 없다.
- **적용할 때 lift(2026-11-29 2차, D95로 바뀜).** 되짚은 수(`derived_by`)가 아직 lift되지 않았으면 총무의 「적용해요」가 작업 서버에 `POST /policy/lift`(actor = approved_by = 그 총무)를 먼저 부르고, 성공한 뒤에만 `POST /policy/apply`와 판 기록(`apply_ratio_draft`)을 한다(`product/face/lib/ratio/approve.js`). lift 거절(다른 길드 키 `not_liftable`, 증명 차이, 대상 없음)이면 apply를 부르지 않고 판을 남기지 않는다.
- **흐름 시험(출시 진입점).** `product/face/lib/data/derived-flow.live.test.mjs`는 기록 → 초안 → 승인(lift → apply → 저장소) → 원장 → 개인 은행 → CSV를 실제 데이터베이스와 작업 서버로 돌린다. cut 승인 전(20%: 240 / 400, 잔여 160)과 후(25%: 225 / 375, 잔여 200)를 엔진 답과 손으로 계산한 값으로 맞추고, 승인하지 않은 10%는 바꾸지 않으며, 반려는 되돌리고 원장을 바꾸지 않는다. 나쁜 경우: lift 없는 기록, 합계 없음, 점수 합 0, 고정 그룹의 합계, 자기 승인. 켜려면 `GUILDOPS_V07_LIVE_FLOW=1`과 데이터베이스(`examples/db/derived-flow/seed.sql` 적용), 작업 서버(`ratio_cases.py`의 lordsnine_total_like 작업 폴더)가 필요하다. 없으면 건너뛴다.
- **확인 상태.** `npm test` 260 통과, 0 실패, 4 건너뜀(흐름 시험은 환경이 없어 건너뜀). 흐름 시험은 실제 데이터베이스에서 깨끗한 상태로 한 번 통과했다. 보상 등록 최종 단계는 실제 브라우저(운영 빌드)에서 데스크톱·375px로 확인했다: 파생 그룹(합성분배 1주)은 판매 합계 칸과 점수 칸 다섯 개, 고정 그룹(합성분배 3주)은 판매 합계 칸이 없다. 비율 화면의 뗄 비율 한 줄은 데스크톱·375px에서 확인했다.

## 한 번 누르면 한 번 (G2, 2026-11-30)

- **누른 즉시.** 길드 화면의 모든 POST 폼은 `product/face/lib/submit-lock.js`를 탄다(`features/shell/RefusalGuard.js`가 문서에 한 번 건다). 누르면 폼이 `aria-busy`가 되고 제출 버튼이 모두 꺼지며 누른 버튼은 "처리 중…"이다. 요청이 끝나기 전의 두 번째 제출은 보내지 않는다. `data-refusal-form` 폼은 `fetch`로 보내고, 거절(400·403·404·409·503)이나 연결 끊김이면 잠금을 풀고 사유 모달을 띄운다. 성공이면 서버가 303 대신 결과 경로와 결과 문장을 주고(`x-guildops-submit` 요청에만, H3), 결과 문장이 화면 아래 한 줄로 바로 보인 뒤 결과 화면을 한 번 불러온다. 그 화면이 12초 안에 오지 않으면(느림·취소·막힘) 잠금을 풀고 결과 문장에 "결과 화면 열기" 링크를 붙인다. 45초 안에 답이 없으면 요청을 끊고 잠금을 푼다. 5xx도 잠금을 풀고 말한다. 다른 폼은 브라우저가 보내며 한 틱 뒤에 버튼을 끈다(누른 버튼의 이름·값을 보내기 위해). 화면이 다시 보이면(`pageshow`) 그리고 화면 안에서 경로가 바뀌면 잠금을 풀고, 브라우저 POST가 30초 뒤에도 화면을 떠나지 않았으면 풀린다. 5차 시험의 "처리 중…이 새로고침 전까지 남는다"의 원인은 `fetch`가 303을 따라가 결과 화면 전체를 한 번 그려 버리고 `location.assign`이 또 그리던 것(원격에서 두 번 다 수 초)과, 그 이동이 늦거나 끊기면 잠금을 풀 길이 없던 것이다.
- **결과 문구.** 입찰·경매·분배 비율 쓰기는 무엇을 했는지 문구로 돌아온다(`auction-opened`·`auction-closed`·`auction-extended`·`bid-placed`·`bid-withdrawn`·`ratio-drafted`·`ratio-approved` 등, `lib/fixture.js` `NOTICES`).
- **되풀이 막기(SQL 045).** 경매 열기는 `open_auction_once`: 같은 총무가 60초 안에 같은 아이템·종류·개수를 다시 열면 아직 열린 그 경매를 돌려주고 "방금 연 같은 경매가 있어 새로 열지 않았어요"라고 말한다. 출금 요청은 `request_withdrawal_once`: 같은 구성원·캐릭터·받는 캐릭터·금액이 60초 안이면 아직 요청 중인 그 요청을 돌려준다. 보상 적기 폼은 그릴 때마다 새 키 `once`를 싣고, 같은 키가 10분 안에 다시 오면 아무것도 쓰지 않는다(`claim_reward_record`, 실패하면 `release_reward_record`로 풀어 다시 보낼 수 있다). 키가 없는 POST는 이 검사를 건너뛴다. fixture 저장소도 같은 규칙이다. 금액 계산과 원장은 감싼 함수 그대로다.
- **그대로인 것.** 분배 비율 초안은 초안이 있으면 `draft_exists`로, 승인·처리·확인·마감의 두 번째 요청은 원래 거절되거나 아무 일도 하지 않는다. 이들은 면 잠금으로 두 번째 요청을 보내지 않는다.

## 확정 업로드 뒤 화면 (2026-12-01, 실제 시트 시험 다섯 건)

- **원본 보기.** 웹 업로드 길드는 옛 시트 넣기 탭(011)이 없다. 그때 원본 보기 목록은 확정된 바인딩의 탭이고, 탭마다 그 탭을 그리는 화면으로 가는 링크가 붙는다(이 화면이면 「아래 표」, 총무·승인자에게는 「원본 보기만」 탭도). 머리 줄과 아래 표가 같은 바인딩에서 온다.
- **총무 대화창.** 첨부한 시트가 없는 대화는 그 길드의 가장 최근 확정 작업을 배경 맥락으로 받는다(`sheet_job_id`, 작업 서버가 길드로 다시 읽음): 가린 탭 id, 화면 채움 여부·항목 수·명단 후보 수·전투력 열 상태, 볼 화면 이름. `confirmed`가 참이라 답이 "확정됐어요"라고 말할 수 있고, 승인·반영 주장은 여전히 막힌다.
- **분배 비율은 총무가 적용(D95).** 총무가 비율을 고치고 「적용해요」를 한 번 누르면 초안 저장 → 작업 서버 lift·apply → 판 기록(SQL 050 `apply_ratio_draft`, 감사 `ratio_applied`)이 돈다. 승인자·구성원은 적용하지 못하고, 다른 승인자 단계는 없다. 작업 서버 단계가 실패하면 초안이 남고 같은 버튼으로 다시 적용한다. 돈(정산 반영)은 그대로 다른 승인자 뒤다. 반영 대기에는 비율 줄이 없다.
- **적용 진행.** 누르면 "적용 중이에요 · 큰 시트는 1–2분 걸려요 · N초", 두 번째 누름은 보내지 않음, 150초까지 기다려 결과를 그 자리에서 보인다. 답이 끊기거나 다시 연 화면은 `GET /g/[guild]/ratio?view=state`를 읽는다. 작업 서버의 지금 정책이 남은 초안과 같으면 「작업 서버 적용됨 · 기록 확인 중」이고, 다시 누르면 apply 없이 판만 기록한다.
- **전투력 열 없음.** 최근 확정 작업의 전투력 열 상태가 `found`가 아니면 명단·내 현황이 그 사실을 한 줄로 말하고, 총무에게 전투력 올리기 링크를 준다(SQL 050 `sheet_power_status`, 구성원도 상태 낱말만). 찾는 규칙은 바꾸지 않았다.
- **로컬 화면 확인.** 면 저장소가 fixture이고 `GUILDOPS_FACE_SYNTH_BINDING=1`이면 합성 확정 바인딩이, `GUILDOPS_FACE_SYNTH_POWER=none`이면 전투력 열 없음 상태가 보인다(합성 값만).

## 바뀐 화면 걷기 뒤 (2026-12-01, 합성 길드 g-syn-zeus·g-syn-hit2)

- **총무 AI 안내(D95).** 규범 팩 `operator-chat-norms-v2`: 분배 비율은 총무 혼자 적용, 다른 승인자는 정산 반영·은행 입금·출금에만. 구성원 몫은 내 현황·은행관리 › 정산 내역·개인 은행에 있고 명단에는 없다. 확정 시트 맥락의 `where_to_look`은 화면 이름 → 그 화면에 있는 것.
- **구성원 원본 보기(D96).** 구성원에게는 "열린 시트가 아직 없어요" 대신 D96 안내가 보인다. 내 줄이 있는 탭이 오면 탭 목록과 내 줄만 든 표를 그 화면에 그린다. 지금 바인딩 저장에는 글자 칸(이름)이 없어 051이 이름 열을 찾지 못하므로, 실제로는 캐릭터가 있는 구성원도 "확정한 시트에서 내 캐릭터 줄을 아직 찾지 못했어요" 안내를 본다(알려진 공백).
- **전투력 칸 상태 한 문장.** `empty`·`none`·`ambiguous`를 명단·내 현황·접수 항목이 같은 문장으로 말한다. `empty`이면 명단 줄마다 "시트 칸이 비어 있어요".
- **명단 375px.** 760px 이하에서 명단 표는 고정 열로 줄을 바꿔 전투력 숫자·시트 참조가 잘리지 않는다.
- **진행 중 경과.** 「지금 단계」 옆 경과는 "12초째"·"2분 5초째"로 1초마다 센다. 다시 읽기는 아래 "접수 작업 자동 갱신"이 한다.
- **제외한 이름(D97, SQL 055).** 전투력 열의 "명단에 없는 이름" 목록에서도 빠진다.
- **문구.** 「알아 둘 것」 비율 항목은 저장한 것과 "올린 시트에 조정할 수 있는 비율 칸이 없어요"를 말하고(분배 비율 화면과 같은 문장, 비율을 적용했는지는 아래 "접수 작업 자동 갱신"), 반영 대기의 승인 규칙 줄은 초안이 있을 때만 보인다.

## 접수 작업 자동 갱신 (2026-12-01, 호스팅 시험, 새 SQL 없음)

- **자동 갱신.** 접수 작업이 대기 중이거나 도는 동안 패널(`features/intake/JobLive.js`)이 `GET /g/<길드>/jobs/<작업>/status`를 읽는다(총무·승인자, 이 길드의 작업만, `lib/jobs/status-read.js`; 한 줄만 읽는 `ingestJobStatus`). 3초에서 시작해 바뀐 것이 없으면 15초까지 늦추고, 숨은 탭은 멈췄다가 다시 보이면 바로 읽는다. 상태가 바뀔 때만(대기→분석 중, 끝남) 페이지 데이터를 다시 불러온다. 단계 이름과 경과 초는 다시 불러오지 않고 바꾼다. 대기 중에도 초를 센다. 화면을 열 때 작업 서버를 한 번 깨우는 것은 그대로다(읽기는 깨우지 않는다).
- **알아 둘 것(분배 비율).** 확정 직후에는 "올린 시트에 조정할 수 있는 비율 칸이 없어요. 시트의 분배 계산은 시트 그대로 저장했어요."와 "분배 비율은 아직 적용하지 않았어요", 분배 비율 링크, 총무가 적용한 뒤에는 "분배 비율은 총무가 적용했어요". 면이 정책 읽기로 승인된 판이 시트 판보다 새로운지 보고(`lib/jobs/ratio-state.js`), 알 수 없으면 둘 다 말하지 않는다.
- **폼 위 접수 줄(2026-12-01 재시험).** 같은 상태 읽기가 시트 넣기 화면의 폼 위 줄에도 보인다(`features/intake/JobLine.js`): 도는 작업은 "지금 단계: <단계> · N초째", 대기 중인 작업은 "작업 서버가 가져가기를 기다려요 · N초째". 이전에는 실시간 줄이 닫힌 「접수 작업 자세히 보기」 안에만 있었다. 2026-12-03(D110 P1-6)부터 이 줄은 단계 「시트 목록」 본문의 사람 말 줄이고, 노드 이름 줄은 「기록」 안에만 있다.
- **같은 사실을 한 번만(재시험).** 시트의 비율 칸에 대한 문장은 `lib/ratio/sheet-fact.js` 하나이고 접수 「알아 둘 것」과 길드관리 › 분배 비율이 같이 쓴다. 분배 비율 쪽은 접수 작업을 가리키고 접수 쪽은 분배 비율 링크를 둔다.
- **총무 AI 빈 화면(재시험).** 확정된 시트 결과가 있는 길드에서는 "시트가 들어와 있어요"와 물어볼 것 세 가지를 보인다(`OperatorChat.js`의 `hasSheet`, 길드 페이지가 넘김).
- **빈 길드 배너.** "아직 넣은 시트가 없어요. 시트 넣기에서 시작해요." 문장 전체가 시트 넣기 링크다(`features/shell/FreshBanner.js`).

## 초대로 구성원↔캐릭터 연결 (2026-12-02, SQL 059)

min 2026-12-02 "초대로 구성원↔캐릭터 연결". 구성원은 명단 캐릭터의 주인(`characters.owner_user_id`)일 때만 내 현황·은행·시트 자기 줄을 본다. 예전에는 화면에서 만든 초대가 캐릭터를 싣지 않아 모두 "내 캐릭터가 아직 연결되지 않았어요"였다.

- **초대에 캐릭터.** 총무의 「초대 링크 만들기」에 「연결할 캐릭터」 선택이 붙는다: 주인 없는 캐릭터(이름 · 전투력)와 「나중에 연결」. 12개를 넘으면 이름으로 찾는 칸. 관리자가 승인자·총무 역할을 고르면 그 칸은 숨고 라우트는 캐릭터를 싣지 않는다. 라우트(`lib/member-link-routes.js` `invitesPost`)가 그 캐릭터가 이 길드의 주인 없는 캐릭터인지 보고(`member_link_read`), 데이터베이스 `insert_invite`가 한 번 더 본다. 쓸 때 그사이 주인이 생겼으면 "이 캐릭터는 이미 다른 사람과 연결됐어요. 총무에게 새 초대를 받아요."(409)이고 초대는 남는다. 들어온 사람은 언제나 새 사용자다.
- **나중에 연결.** 길드관리 › 명단 아래 「구성원 연결」(총무만): 캐릭터 없는 구성원(역할 · 들어온 때)마다 주인 없는 캐릭터를 골라 「연결」, 연결된 캐릭터는 「연결을 끊어요」 체크 뒤 「연결 끊기」(`POST /g/[guild]/members`). 구성원 한 명에 캐릭터 하나, 주인 둘 없음. 연결·끊기·초대로 연결은 `audit_events`(`character_linked`·`character_unlinked`)에 남는다.
- **이름으로 맞추지 않는다(D93).** 사람이 고른다. 구성원 화면은 따로 바꾸지 않았다(전부 `owner_user_id`를 본다).

## 같은 길드의 다음 업로드도 화면에 싣는다 (2026-12-02, SQL 060)

배포 프리뷰에서 합성 길드에 서로 다른 시트 셋을 차례로 올렸더니 셋째가 확정됐는데 화면 저장이 실패했고, 패널은 「확정됨」만 보였다.

- **저장 묶음은 그 작업의 정의만.** 길드 작업 폴더의 `calc.sqlite`는 폴더가 돌린 정의를 모두 남긴다. `build_payload`(로컬 로더와 작업 서버)와 로컬 화면 읽기 `binding_view.py`는 확정된 정의의 계산 결과·입력만 읽는다(`definition_cells`). 그 정의가 폴더에 없으면 `definition_missing`으로 실패한다. 예전에는 전부 읽어 둘째 저장부터 앞 시트의 칸이 섞였고, 같은 탭을 쓰는 시트가 오면 같은 칸이 두 번 들어가 저장이 통째로 거절됐다.
- **다음 업로드는 가장 새 바인딩.** 서로 다른 정의는 각자의 계산 줄과 바인딩을 두고, 화면(`binding_screen_read`)은 길드의 가장 새 바인딩을 읽는다. 같은 바인딩이 다시 오면 그 줄을, 같은 정의가 다시 오면 그 계산 줄과 글자 칸을 바꾼다. 같은 시트를 다시 올리면 `unchanged`로 끝나 저장하지 않는다. 명단 후보·제외한 이름·캐릭터·전투력 기록은 지우지 않는다.
- **같은 칸 두 번은 이름으로 거절(060).** 묶음에 한 칸이 두 번 있으면 `duplicate_cell`, 항목 id가 두 번이면 `duplicate_item`. 고르지 않는다(둘 중 하나가 다른 시트의 값일 수 있다).
- **실패가 보인다.** 작업은 확정으로 남고, 요약 `binding_store`에 `failed`와 코드 전체·제약 이름이 남는다(작업 로그도). 접수 패널 머리표와 시트 넣기 위 접수 줄은 「확정됨 · 화면에 못 실음」이고, 처리할 것 맨 위에 "시트는 확정됐지만 화면에 싣지 못했어요 … 다시 시도하거나 총무가 확인해 주세요"와 오류 코드가 있다.
- **남은 구멍.** 저장이 실패한 작업 뒤에 같은 파일을 그대로 다시 올리면 분석은 `unchanged`로 끝나 저장을 다시 하지 않는다. 시트를 고쳐 올리거나 감독 세션이 다시 저장해야 한다.

## min의 답 반영 (2026-12-02, D100–D105, SQL 063)

- **시트 넣기는 총무만(D100).** 승인자 메뉴에 `시트 넣기`가 없고 `?area=intake`는 내 현황으로 간다. 조각 업로드(`/intake/upload` begin·chunk·finish·whole), 한 번 업로드(`POST /g/[guild]/intake`), 접수 작업 다시 돌리기(`/jobs/[id]/rerun`)는 승인자에게 403이다. 시트가 없는 새 길드에서 승인자의 안내 줄은 링크 없이 "시트는 총무가 넣어요"다. 총무 AI 대화창은 승인자에게도 열리지만 엑셀 첨부 버튼이 없고, 파일이 오면 `attachment_role_refused`(403)로 거절하고 아무것도 남기지 않는다. 면의 조각 업로드 묶음은 행위자를 그 길드 총무일 때만 넣고, SQL 063이 `ingest_enqueue_upload`·`ingest_upload_begin`·`ingest_upload_owned`에서 같은 것을 본다(승인자는 `not_staff`). 승인자의 읽기 화면과 돈 반영 승인은 그대로다.
- **몫은 게임 재화 1 단위(D105).** 시트 공식 초안(`recordAttendance`, 명단을 바꿀 때 다시 계산하는 `setRoster`도)은 엔진이 준 줄을 1 단위로 내리고(부동소수 잡음 1e-6 안은 가까운 정수), 분배 금액에서 줄 합계를 뺀 것이 길드 잔여 줄이다(031 `create_calc_draft`). 줄 합계 + 잔여 = 분배 금액. 분배 금액 자체가 1 단위가 아니면 지금처럼 초안을 만들지 않고 「이 그룹의 분배 금액이 재화 1 단위로 떨어지지 않아…」를 보인다(`amount_not_whole`). 로컬 fixture 저장소도 같다(`lib/record/whole-shares.js`).
- **그대로 두는 것(D101–D104).** 원본 보기의 탭 제목은 구성원에게도 그대로, 전투력은 시트에서(빈칸은 열린 칸), 분배 비율은 시트 수식대로·조정은 분배 비율 화면에서, 품목 판매 금액·히트2 N은 그 길드 시트대로. 코드 변경 없음.

## 공개 샘플 길드 (2026-12-02, D107, SQL 067)

min 2026-12-02 "채용담당자들에게 보내야할 것들 이 사람들이 포폴보고 들어올 수 있어야할것들", "해보기보다 결과물들도 같이 있는 것으로 둬야함". 운영 홈의 「데모 길드 둘러보기」는 운영 DB에 없는 픽스처 길드 `/g/g-demo`로 가서 401이었다.

- **입장.** 홈의 「샘플 길드 들어가기」와 고정 주소 `/try`(포트폴리오에 거는 링크). `/try`에서 「총무로 보기」「승인자로 보기」「구성원으로 보기」 중 하나를 누르면(같은 출처 POST `/try/enter`) 초대 없이 합성 길드 `g-showcase`의 고정 샘플 사용자 세션(두 시간)이 생기고 그 역할의 결과 화면으로 간다: 총무는 길드관리 › 명단, 승인자는 은행관리 › 정산 내역, 구성원은 내 현황. 샘플 사용자 셋은 `g-showcase` 구성원뿐이라 다른 길드는 401/403(화면은 404)이다. 실제 길드는 그대로 초대로만 들어간다(D56).
- **배너(2026-12-03 D110 P1-7).** 샘플 길드의 모든 화면 위에 36px 띠 하나: 「샘플 길드 · 합성 데이터」와 역할 세그먼트 「총무 | 승인자 | 구성원」(지금 역할이 칠해져 있고 눌리지 않음, `aria-current`). 세그먼트 버튼은 스크립트 없는 폼(같은 출처 POST `/try/enter`)이다. 375px에서도 한 줄이다(글자·버튼 여백만 줄고 줄을 바꾸지 않는다). 띠 아래에 처음 들어온 브라우저에만 안내 한 줄 「① 총무: 보상 등록해 보기 → ② 승인자: 반영해 보기 → ③ 구성원: 내 몫 확인」(지금 역할의 단계가 굵게)과 「닫기」가 보인다. 닫으면 그 브라우저(localStorage `guildops.showcase.hint.dismissed.v1`)에서는 다시 안 보인다. 안내는 브라우저에서만 그려지고(서버 HTML에 없음) 주소가 `/g/g-showcase`일 때만 보인다. 실제 길드에는 띠도 안내도 없다(`features/shell/ShowcaseBanner.js`, `ShowcaseHint.js`, `showcase-hint.js`).
- **한도.** 같은 IP에서 하루 20 세션, 전체 하루 500 세션(넘으면 429 화면). 샘플 길드의 모델 호출은 KST 하루 횟수: 시트 분석 5회(파일 1MB 이하, 넘으면 413), 총무 AI 메시지 40회, 스크린샷 읽기 10회. 다 쓰면 429와 「오늘 쓸 수 있는 AI 횟수를 다 썼어요. 이미 만든 결과는 그대로 볼 수 있어요.」 숫자는 환경 변수(`GUILDOPS_SHOWCASE_*`)로 바꾼다. 다른 길드는 세지 않는다.
- **막은 것.** 샘플 길드로의 초대 만들기(면 403, DB 트리거), 구성원 연결·끊기(403), 「모든 기기에서 나가기」는 그 세션만 끝낸다(같은 역할의 다른 방문자를 내보내지 않는다).
- **결과는 실제 흐름으로.** `product/bin/guildops-showcase-seed <base-url>`가 SQL 067로 샘플 길드만 비우고(작업 서버 `POST /showcase/reset`으로 볼륨의 샘플 길드 폴더·대화도), 앱 경로로 합성 제우스 시트(`examples/ax-agent/workbooks/zeus_power.py`) 업로드 → 확정, 명단 넣기, 분배 비율 적용, 직접 입력 보상 둘(분배 비율·엔빵) → 명단 확정, 승인자 반영 둘, 스킬류 경매(입찰 둘, 마감 → B11 카드), 합성 스크린샷 읽기, 총무 AI 질문 둘, 한도 비우기, 구성원 홈 확인까지 돈다. 마지막 12단계(2026-12-03, D110 Q6)는 총무로 보상 하나(「합성 보스 C」, 엔빵, 앞 세 사람)를 더 기록·명단 확정하고 승인하지 않아, 승인자의 할 일(반영 대기)에 승인 대기 초안이 정확히 한 건 남는다. 이미 한 건이 있으면 새로 만들지 않고, 끝에 승인 대기가 한 건이 아니면 멈춘다. 단계·상태·개수만 찍는다. 작업 서버가 없는 로컬 스택에서는 시트가 면에서만 읽혀 명단 이름을 손 후보로 넣는다.

## 은행관리 두 탭과 필터 칩 (2026-12-03, UI 정비 P1-3, D110)

min 2026-12-03 개선안 Q4 "이대로"(`goals/ui-ux-redesign-2026-12-03.md` §3.10·§3.12). 새 SQL·`face_read` 계약 변경 없음.

- **탭 둘.** 「내 은행」(`tab=personal`)과 「길드 은행」. 탭이 없으면 길드 은행 › 분배다(전과 같은 기본). 위 막대 아래 `#tab-nav`에 이 둘만 있다.
- **필터 칩.** 길드 은행 안 `#bank-chips`: 분배(`split`) · 판매(`sales`) · 입출금(`ledger`) · 지원(`support`) · 창고(`warehouse`). 칩 값이 URL `tab`이고 `face_read` 계약 v2의 탭 그대로라, 칩을 누르면 그 탭 한 번만 읽는다. 히트2에는 지원 칩이 없고 창고 칩은 히트2(또는 픽스처)에만 있다(`lib/query.js` `bankChipsFor`). 옛 주소 `area=bank&tab=split|sales|ledger|support|warehouse|personal`은 그 탭·칩으로 열린다. 칩 위에 길드 보유금·길드 잔여·기간 확정 분배 카드, 아래에 칩 이름을 머리로 한 목록 카드(표 id는 칩별 `#bank-table`·`#sales-table`·`#ledger-table`·`#support-table`·`#warehouse-table`). 판매 칩은 서버가 준 경매 줄이다.
- **줄 → 상세.** 줄의 항목을 누르면 오른쪽 상세 패널 `#bank-detail`(상태·날짜·항목·금액·분배 방식·근거, 375px은 전체 폭). 카드 값·표 금액·상세 패널·개인 은행 줄은 천 단위 쉼표다(`formatNumber`, 41950 → `41,950`). CSV 내려받기는 날 숫자 그대로다.
- **시트 근거.** 표 아래 「시트 결과」 조각 카드는 없다. 분배·판매 카드 머리에 그 탭에 묶인 블록이 있을 때만 「원본에서 보기」 링크가 원본 보기 격자로 연다. 구성원 은행에는 D96 안내 한 줄만 남는다.
- **ⓘ.** 분배 칩에서 게임의 주간 초기화 시각을 확인하지 못했으면 목록 머리 옆 ⓘ 접기(`#week-unverified`)를 펼쳐야 그 문장이 보인다.
- **검산 → 기타메모.** 검산(확정 시트의 결과 탭 목록)은 은행 원장이 아니라 기타메모 › 검토 카드 안 `#checks`다. 총무·승인자만: 페이지가 같은 세션으로 `face_read` bank/checks를 한 번 더 읽어 메모 응답 사본에 붙이고(실패하면 검산 없이), 화면도 역할을 다시 본다. 구성원에게는 읽지도 그리지도 않는다. 옛 `tab=checks`(area가 은행이거나 없을 때)는 기타메모로 연다. 로컬 라이브 면은 프레임의 검산 줄을 메모에 싣는다.
- **내 은행.** 첫 카드에 내 잔액·요청 중 출금과 「출금 요청」 버튼. 버튼이 시트 `#withdraw-sheet`(데스크톱 가운데, 760px 이하 아래에서 올라옴)를 열고 그 안이 전과 같은 폼 `#withdraw-form`이다(필드·POST `/g/[guild]/withdrawals` 그대로, 읽기 전용 세션은 버튼 없음). 이어서 내역, 내 출금 요청(요청 중이면 취소), 총무·승인자만 구성원 잔액 카드. 구성원은 자기 줄만(D96, 저장소가 거름).
- **목록 접기·격자.** 은행 목록과 내 은행 카드 목록은 처음 5줄, 나머지는 카드 바닥 「더 보기 (n)」, 펼치면 「접기」. 데스크톱은 한 격자에 같은 줄 카드 높이가 같고 버튼은 카드 바닥이다. 760px 이하는 한 열이고 본문 가로 스크롤이 없다.

## 메뉴·할 일·초대 정리 (2026-12-03, D110 P1-1·P0-6·P2-5)

min 2026-12-03 UI/UX 개선안 Q2(메뉴)·Q8(초대) "이대로". 화면 구조(내 현황 → 길드관리 → 은행관리 → 기타메모)와 금액·권한·SQL은 그대로다.

- **메뉴.** 처리함(총무)과 반영 대기(승인자)는 메뉴 「할 일」 하나다. 영역 id는 그대로라 옛 주소가 돈다: 총무의 할 일은 `area=tasks`, 승인자는 `area=approve`이고, 서로의 옛 주소를 열면 자기 할 일로 간다(`lib/query.js` `resolveView`). 「할 일」 옆 숫자는 지금 처리할 것의 수다: 총무는 출금 요청·아이템 전달·마감할 경매·시트에서 온 명단 후보, 승인자는 다른 사람이 만든 명단 확정 초안·자기가 처리하지 않은 출금·전달 사후 확인·시작 잔액(`features/shell/todo-count.js`, 읽기는 `operator_inbox_read`·`face_read` 그대로). 읽기가 실패하면 숫자를 그리지 않는다(0으로 쓰지 않음). 구성원에게는 「할 일」이 없다.
- **「＋ 기록하기」(총무만).** 보상 등록·시트 넣기·전투력 올리기·입찰 열기 네 줄을 펼치는 버튼 하나. 「입찰」 메뉴는 없앴다(주소 `area=bid`는 세 역할 모두 그대로, 구성원은 내 현황 입찰 카드에서 연다). 아직 열리지 않은 「길드 규칙」은 메뉴에 없다(주소로 열면 자리 안내 그대로).
- **초대.** 모든 영역 아래의 「초대 링크 만들기」 폼을 뺐다. 길드관리 › 명단 위 「초대」 버튼(총무만)이 시트를 연다(데스크톱 오른쪽 패널, 375px 아래에서 올라옴, 스크립트 없이 `popover`). 시트 안은 그 폼 그대로(역할, 구성원은 주인 없는 캐릭터 또는 나중에 연결, D98·D100). 승인자·구성원 화면에는 버튼도 폼도 없고 `POST /invites`는 그대로 403이다. 링크를 만든 화면은 링크 · 「복사」 · "한 번만 들어올 수 있어요" · 「명단으로 돌아가요」다. 명단 머리 안으로 옮기는 것은 S-B(`features/guild/view.js`)가 `features/shell/InviteSheet.js`를 그리면 끝난다. 그 전에는 껍질이 명단 위에 그린다.
- **초대 받은 사람.** `GET /invite/[token]` 확인 화면은 세 줄(총무가 보낸 초대예요 / 역할과 캐릭터는 총무가 정해 두었어요 / 한 번만 들어올 수 있어요)과 「들어가요」다. 들어간 뒤 내 현황 위에 한 번 "alpha로 들어왔어요. 길드 · 구성원 · 반영된 몫이 여기에 보여요"(캐릭터 없으면 "총무가 캐릭터를 연결하면 내 몫이 여기에 보여요")가 뜨고, 주소의 `welcome=1`은 지운다. 길드 이름·역할·캐릭터를 확인 화면에 미리 쓰려면 초대를 쓰기 전 읽는 SQL 함수가 필요해서 이번에는 들어간 뒤 첫 화면에 둔다.
## 할 일 한 목록·보상 등록·입찰 정리 (2026-12-03, D110 P1-2·P1-5)

min 2026-12-03 승인(D110), `goals/ui-ux-redesign-2026-12-03.md` §3.8·§3.9·§3.11. 금액·권한·라우트·SQL은 그대로다.

- **할 일은 카드 한 목록.** 총무(`area=tasks`)와 승인자(`area=approve`)는 같은 화면(`features/tasks/view.js` `TasksArea` → `TodoList`, 묶음은 `features/tasks/todo-items.js`)이다. 총무: 출금 요청(「줬어요」·이유 적고 거절), 아이템 전달(「전달했어요」, 전달함 · 확인 전은 되돌리기), 마감할 경매(입찰로), 시트에서 온 명단 후보(명단으로), 자기 초안의 승인 대기(버튼 없음, 명단 확정 전이면 「명단 확정하러 가기」). 승인자: 승인할 초안(`#approve-desk`), 사후 확인(출금·전달), 시작 잔액. 비어 있는 묶음은 그리지 않고, 전부 비면 「할 일이 없어요」 한 줄이다. 묶음 줄이 5개를 넘으면 「더 보기 (n)」/「접기」(`components/ui/MoreRows.js`). 데스크톱은 두 칸 격자(같은 줄 카드 높이 같음, 승인할 초안은 한 줄 전체), 760px 이하 한 칸.
- **승인 카드.** 날짜 · 만든 사람(`author_name`이 있으면 「{이름}이/가 만듦」, 내 초안이면 「내가 만든 초안」, 이름 없으면 「총무가 만듦」), 「<보스> 보상」, 「30,000 → 4명 각 7,500 · 엔빵 · 길드 잔여 0」(금액이 다 같을 때만 「각」, 금액은 초안 줄 그대로), 사람별 이름과 몫, 버튼 「은행에 반영해요」(`POST /approve`, 그 카드의 `run_id` 하나)와 「돌려보내요」(이유를 적는 접기 → `POST /reject`). 사람별 몫은 새 읽기 `runLinesRead`(Postgres: `settlement_lines`를 같은 길드의 초안·승인 런으로 거른 직접 읽기, 새 SQL 없음; 픽스처: 운영진만)에서 오고, 읽기가 실패하면 합계·방식·잔여만 보인다. 작성자에게는 버튼 대신 「직접 만든 초안은 다른 승인자가 반영해요」(D16)이고, 이 문장은 초안이 있을 때만 있다. 명단 확정 전 초안은 「명단 확정 전이라 아직 반영할 수 없어요」. 일괄 승인은 없다. 서버 거절(작성자 승인 `approver_must_differ`, 구성원 403)은 그대로다.
- **보상 등록은 한 단계씩.** 사진/직접 적기 중 하나만 열리고, 결과(4단계) 화면은 결과와 「새 보상 등록」만 그린다(고르기·직접 적기 폼 없음). 정리 결과 단계는 「읽은 참석자 n명 · 확인할 줄 m개」 한 줄 아래, 누구인지 모르는 이름 줄만 황토 테두리와 점선 칩 「누구인지 몰라요」로 강조하고(D93: 새 캐릭터를 만들지 않음), 확실한 줄은 강조하지 않는다.
- **입찰.** 머리의 빈 「입찰 방법」 접기와 「직접 아이템 적기」 줄, 늘 열린 「입찰을 열어요」 폼을 뺐다. 목록은 「열린 입찰」 다음 「마감된 경매」(5개 넘으면 「더 보기 (n)」), 데스크톱 두 칸 격자. 규칙은 열린 카드의 「규칙」 접기 안. 경매 열기는 「＋ 기록하기 › 입찰 열기」(`area=bid&tab=open`, 총무만, `lib/query.js` `resolveView`)이고 그 화면은 올라온 아이템·열기 폼·「입찰 목록 보기」뿐이다.

## 승인 카드 만든 사람 이름 (2026-12-03, ui-21, SQL 069)

min 2026-12-03 "sql 업데이트". 승인 카드가 만든 사람을 역할로만 「총무가 만듦」이라고 썼다. 이제 `face_read` 총무·승인자 `staff.pending_runs` 줄마다 `author_name`이 있다: 그 길드에서 작성자(`settlement_runs.created_by`)가 주인인 캐릭터 이름, 여럿이면 이름 순 첫째, 없으면 null. 카드는 내가 만든 초안이면 「내가 만든 초안」, 이름이 있으면 「{이름}이/가 만듦」(한글 받침이면 이, 그 밖은 가), 없으면 「총무가 만듦」. 구성원 응답의 `staff`는 그대로 null(D96). 다른 칸·권한·grant는 그대로다.

## 원본 보기 격자와 길드 화면 정리 (2026-12-03, UI 개선 P0-2·P0-3·P2-1–3, D110)
min 2026-12-03 승인("나머지는 니가 말한대로"), `goals/ui-ux-redesign-2026-12-03.md` §3.3–3.7. 새 SQL·계약 변경 없음.
- **원본 보기는 탭마다 격자 하나.** 시트 분석이 한 탭에서 찾은 표 영역(머리글 줄, 이름 열, 숫자 열, 옆 합계)이 블록마다 카드로 그려져 같은 길드원 표가 두 번, 숫자만 있는 표, 머리글만 있는 표가 보였다. 이제 면이 블록의 칸 주소(`cells`)로 같은 탭 조각을 한 격자에 다시 놓는다(`features/guild/sheet-grid.js`). 왼쪽 탭 목록(375px은 위 칩 줄, 칩 줄만 가로 스크롤)과 오른쪽 격자(열 글자·줄 번호, 화면이 쓰는 칸 색, 격자 안에서만 가로 스크롤). 위 한 줄 "검사 통과 칸만 보여요 · 원본 칸은 바꾸지 않아요". 빈 줄이 빠진 블록은 줄 번호가 어림이라고 한 줄로 말한다. 옛 시트 넣기 탭(011)도 같은 격자로 연다.
- **구성원(D96).** 격자는 읽기가 보낸 자기 블록만으로 만들고, 내 줄 사이는 줄 번호만 남기고 접는다("다른 길드원 줄은 운영진만 봐요"). 거르기는 여전히 데이터베이스(051·056·058)가 한다.
- **「원본에서 보기」.** 명단·참여 기록·기여·은행 분배·판매는 시트 카드 대신 서비스 숫자와 탭마다 링크 하나를 보인다. 링크는 `#sheet=<탭>&range=<칸>`으로 원본 보기를 그 탭·칸(노란 테두리)에서 연다. 명단의 전투력 팝오버도 그 칸으로 연다. `BoundSheets`는 어느 화면에도 표를 그리지 않고, 구성원 은행에 D96 안내 한 줄만 남긴다.
- **명단(P2-1).** 머리 「명단 N명」 + 정렬, 검색 placeholder 「이름 찾기」, 모두 빈 클래스·역할 열 숨김, 전투력 출처는 숫자 뒤 팝오버(줄 아래 글자 없음), 760px 이하 줄 카드.
- **참여 기록(P2-2).** 목록이 먼저, 머리에 건수 한 줄과 총무 「＋ 보상 등록」. 입력 폼은 목록 위에 없다. 보상 등록에 「보상 없이 참여만」 선택이 생길 때까지(P1-5) 「보상 없이 참여만 기록」은 맨 아래 닫힌 접힘으로 남는다. 구성원 줄은 `나` 칩.
- **원본 보기의 장비 점수 칸(2026-12-03, ui-16).** 운영 샘플 길드에서 길드원 격자의 「장비 점수」 열이 비고 명단에는 값이 보였다. 합성 시트(`examples/ax-agent/workbooks/zeus_power.py`)에는 그 칸에 숫자가 있다. 바인딩 읽기(056 `binding_cell_value`)는 계산이 쓰는 칸과 라벨만 저장해 두고(D91), 길드원 C열은 어떤 시트 공식의 입력도 아니라 값이 오지 않았다. 같은 값은 시트 전투력(046)으로 그 칸 주소와 함께 저장돼 있다. 원본 탭을 열면 면이 `rosterPower`의 시트 출처 값을 `bound.powerCells`로 받아, 이미 있는 그 탭 격자의 빈 칸에만 채운다(새 탭은 만들지 않음, 줄 번호가 어림인 격자는 채우지 않음, 시트 값이 있으면 그것이 이김, 구성원은 자기 줄만 D96). 새 SQL 없음.
- **기여(P2-3).** 확정 시트에 기여 칸이 있을 때만 탭이 보인다. 표는 이 기간 참여와 반영된 몫이다(전에는 반영된 몫이 「포인트」라는 이름으로 보였다). 시트의 포인트 값은 「원본에서 보기」로 본다.

## 분배 방식 (2026-12-03, UI 개선 P1-4, D110 §3.6)

길드관리의 「분배 비율」 탭은 이름이 **분배 방식**이다. 적용 규칙(총무 혼자 적용 D95, 작업 서버 작업 중 쓰기 409 #112)과 POST 필드(`action=apply`, `ratio_method`, `pct_<key>`, `note`)는 그대로다.

- **머리 한 문장.** 「이 길드는 <방식>으로 나눠요」와 버전·적용 날짜. 승인자·구성원은 그 아래 적용 중인 비율 한 줄.
- **방식 카드(총무).** 시트 비율이 없는 길드는 엔빵·전투력·참여·전투력 비율 세 장, 시트 기준 길드는 시트 공식 한 장(방식은 시트가 정함). 고른 카드는 테두리로 표시된다. 기타 %는 카드가 아니다(보상 등록에서 보상마다 고름).
- **슬라이더.** 가중치가 있는 방식(참여·전투력 비율, 참여·전투력 두 가중치를 가진 시트 공식)만 슬라이더 하나. 한쪽을 움직이면 다른 쪽은 100에서 뺀 값이다. 그 밖의 조정 칸은 숫자 칸으로 남는다.
- **미리보기(모든 역할).** 이 기간 참여자(없으면 명단 전체)와 그 전투력으로, 적은 금액(기본 10,000)을 사람마다 나눠 보인다. 계산은 면 테스트가 SQL과 맞춰 둔 `lib/data/splits.js`의 함수(엔빵 `splitEqual`, 전투력 `splitByPower`, 참여·전투력 비율 `splitWeightedPools`, 시트 공식 `splitSheetFormula`)를 그대로 부르고, 나머지는 「길드 잔여」 줄이다. 전투력 기록이 없는 사람이 있으면 0으로 치지 않고 그 방식은 나누지 않는다고 말한다. 다섯 줄을 넘으면 「더 보기 (n)」/「접기」(내 현황과 같은 모양). 금액 입력에는 `name`이 없어 주소에도 POST에도 가지 않는다. 구성원 미리보기에는 이름이 없다(「참여자 1」…).
- **역할.** 총무만 카드·슬라이더·「이 방식으로 적용해요」. 승인자·구성원은 문장과 미리보기만 본다. 적용을 기다리는 초안이 있으면 지금처럼 그 초안 줄과 다시 적용 버튼이 먼저다.
- **뺀 것.** 방식 설명 문단 반복, 「비율 고치기」 링크와 안내, 「적용 전 초안 없음 / 검토 중인 초안이 없어요」(초안이 있을 때만 접힘), 「금액 미리 보기」 접힘. 공성·포인트·세금, 잔여, 기타 %는 맨 아래 접힘 「이 화면이 다루지 않는 것」 한 곳(총무·승인자는 이력과 같은 접힘).
- **데스크톱.** 방식 카드와 미리보기 카드는 900px 이상에서 같은 줄, 같은 높이. 375px는 한 줄로 쌓이고 본문 가로 스크롤이 없다.

## 다음 손

플랜 11–20은 저장소에 들어왔다. 플랜 21b(면 경화)는 이 변경이다. 초대 확인 POST, `__Host-` 쿠키 14일, zip·이미지 상한, CSP, `face_read` v2 `staff`, 길드 읽기 404. 플랜 21a SQL은 다른 worktree다. 다음 손은 `NEXT.md`다. 칸 잠금은 `wiki/sources/docs/DASHBOARD_SPEC.md`. 공개 URL은 없다.

## 갈래 B 연결 (2026-11-28, feat/v3-b-wire)

- **시트 계산 연결(B1b, 기본 꺼짐).** `GUILDOPS_FACE_SHEET_CALC=1`이면 보상 기록의 예산과 구성원 표시를 계산 정의에 쓰고, 엔진이 다시 계산한 몫으로 초안을 만든다(`sheet_formula`). 계산이 맞지 않으면 초안을 만들지 않고 참석은 남긴다(`calc-unresolved`). 끄면 기존 분배 규칙이다. 포스트그레스 경로는 아직 연결하지 않았다.
- **경매 아이템 사진.** 총무가 읽은 사진을 경매 아이템에 붙인다. 구성원은 아이템 사진만 본다(D70).
- **분배 비율 이력.** '조정됨', 승인자 이름, 검토 중·승인됨·이전 판. 구성원 화면에는 '조정 가능' 열이 없다.
- **비율이 적용되는 곳(2026-11-28, 종단 추적 확인).** 승인된 비율은 「시트 공식」(`sheet_formula`) 방식의 기록에만 적용된다. (1) SQL 분배: 승인 시 `guild_policies.params`의 `w_power`·`w_participation`을 승인된 비율로 쓰고(034), `split_sheet_formula`가 그 값으로 나눈다(예: 50/50 → 375/325/300, 70/30 → 406/318/275, 예산 1000, 전투력 500/300/200). (2) 작업 서버 `POST /policy/apply`는 계산 저장소의 가중치 칸(B2·B3)을 바꾸고 분배 칸을 다시 계산한다(검증: 0.7/0.3, 분배 칸이 공식과 같다). (3) 새 보상 기록을 엔진(B1b)으로 다시 계산하는 경로는 `record_layout.json`이 필요한데 아직 만드는 경로가 없어 확인하지 못했다. 엔빵·전투력·기타 %는 이 비율을 쓰지 않는다(화면에 그렇게 적었다). SQL 가중 분배를 새로 만드는 것은 min 결정으로 남긴다.
- **보탐 기록의 엔진 경로(2026-11-29).** 총무는 보탐 기록에서 작업 서버가 준 그룹(탭·결과 열)을 고른다. 줄 기반 그룹은 `value:<이름>` 숫자 칸만 보이고, 뜻은 화면이 정하지 않는다. 기록 본문은 서버 레이아웃이 정한 필드로 만든다(예산 그룹: 예산·구성원 표시, 줄 그룹: 쓴 값). 몫은 엔진 답이고, 엔진이 없거나 거절하면 초안을 만들지 않는다. Postgres와 fixture가 같은 규칙이다. 확인: 제우스형 시험(합성 예시 워크북, 로컬 작업 서버, scratch Postgres): 승인 전 초안 = 엔진 50/50, 70/30 승인 뒤 새 초안 = 엔진 70/30, 원장·개인 은행·구성원 CSV 일치, 반려 기록은 원장 불변, 다른 길드 엔진 답 불변. **막힌 것:** 히트2형은 검토된 레이아웃이 없어 `no_layout`으로 거절된다. 레이아웃이 생겨도 줄 이름이 품목이라 구성원 명단과 맞지 않는다(`name_not_on_roster`). 품목의 몫을 누구에게 줄지는 min 결정이 필요하다.
- **시트 공식은 엔진으로(2026-11-29, 036, min 결정).** 시트 공식 분배의 몫은 계산 엔진(작업 서버 계산 저장소)에서만 나온다. SQL은 `sheet_formula` 초안을 만들지 않는다(`ratio_needs_calc`). 보상 기록 화면은 엔진 결과가 없으면 초안을 만들지 않고 참석만 남기며 안내를 보인다(`engine-needed`). 아직 아님: 플래그(`GUILDOPS_FACE_SHEET_CALC`) 제거와 작업 서버 `/records/calc` 연결은 A의 계약과 엔드포인트가 필요하다. 개발용 fixture는 아직 자체 계산으로 몫을 보인다(불일치 남음).
- **길드 모양별 확인과 한계(2026-11-29, 035).** (4) 조정 가능한 배수(lift된 수식 안 숫자)가 승인되면 SQL 시트 분배는 `ratio_needs_calc`로 거절한다. 조용히 가중치만으로 나누지 않는다. 배수 제안은 합 100 규칙 없이(가중치만 합 100) 받는다. (5) **확인된 차이:** SQL 시트 공식의 참여 항은 참석 1명당 1이라, 시트의 누적 참석 몫과 다르다. A의 zeus 모양 정답(같은 전투력 120·340·210·90·500·260, 예산 100000, 50/50)과 비교하면 구성원별 차이가 최대 5796이다(예: 120점 구성원 SQL 15413, 정답 12280). 그래서 SQL 시트 분배는 시트 값을 재현하지 못한다. 시트 값을 재현하는 경로는 계산 엔진(B1b, 레이아웃 필요)이다. (6) hit2·lordsnine 모양은 가중치가 없어 SQL 시트 초안이 `formula_unresolved`로 실패한다(확인함). 이 두 모양의 분배는 계산 엔진 경로로만 나온다.

플랜 11–20은 저장소에 들어왔다. 플랜 21b(면 경화)는 이 변경이다. 초대 확인 POST, `__Host-` 쿠키 14일, zip·이미지 상한, CSP, `face_read` v2 `staff`, 길드 읽기 404. 플랜 21a SQL은 다른 worktree다. 다음 손은 `NEXT.md`다. 칸 잠금은 `wiki/sources/docs/DASHBOARD_SPEC.md`. 공개 URL은 없다.

## 총무 AI 대화창 (갈래 C)

화면은 플랫폼 길드 화면의 떠 있는 창과 전체 화면 `/g/[guild]/operator-chat`(둘 다 총무·승인자), 라우트는 `/g/[guild]/operator-chat/api/`(목록·만들기 `GET`/`POST`, 대화 `GET`/`DELETE` `[id]`, 턴 `POST [id]/turn` SSE, `GET [id]/csv?kind=classification|checks`). 엔진은 `product/face/features/operator-chat/engine/`, 라우트 처리는 `features/operator-chat/server/routes.js`, 화면은 `features/operator-chat/client/`다.

- 화면: 왼쪽 대화 목록(새 시트 작업·시트 없이 시작), 가운데 말풍선과 카드(단계 진행 접힘, 분류 제안, 정할 탭, 확정, CSV, 표준 템플릿 자리), 아래 입력창(여러 줄, Enter 보내기·Shift+Enter 줄바꿈, `.xlsx` 첨부 칩, 보내기/멈춤). 멈춘·실패한 마지막 답에는 다시 시도. 모델 글의 `T03` 같은 탭 id는 총무 화면에서 실제 탭 이름으로 보인다. 767px 이하는 한 열이고 목록은 서랍이다.
- 떠 있는 창(D109, `features/assistant/client/AssistantChat.js`, 플랫폼 셸 `features/shell/view.js`가 그림): 모든 역할의 오른쪽 아래 고정 둥근 런처(총무 「총무 AI」, 승인자 「승인자 AI」; 구성원은 같은 창에 자기 숫자 대화). 누르면 둥근 창(큰 모서리·그림자·화면 가장자리 여백, 높이 640px까지)이 열리고 입력창에 포커스. 머리: 대화 목록(창 안 목록 화면, 전체 화면 링크), 크게 보기(가운데 큰 창·뒤 가림, 데스크톱만), 접기(대화 유지, 런처로), 닫기(진행 중 답을 멈추고 대화에서 나감, 대화는 서버에 남음). 접혀 있을 때 답이 오면 런처에 빨간 점. Esc는 접기, Tab은 창 안에서 돈다, 접기·닫기 뒤 포커스는 런처로. 760px 이하는 위 모서리가 둥근 아래 시트(위 12px 틈, 화면 키보드 위로 입력창을 올림). 열기·접기는 움직임, `prefers-reduced-motion`이면 없음. 창이 열린 동안 런처는 숨긴다. 입력칸 아래 안내 문장은 없다. 데모 길드에는 그리지 않는다. 대화 목록은 창을 처음 열 때 읽는다.
- 모델 글의 가벼운 마크다운(제목·목록·구분선·굵게)은 블록으로 나눠 React 요소로만 그린다(HTML 주입 없음, `client/format.js`). 멈춘 답은 서버 저장을 기다려 다시 읽고 멈춤·다시 시도를 보인다.
- SSE 이벤트: `message`(새 말), `message_update`, `message_remove`, `delta`(답 조각), `state`(대화 전체 상태), `error`, 마지막 `end`.

- 첨부: `.xlsx` 하나, 20MB 이하, zip 서명 확인. 압축 푼 시트 하나 96MB·합계 192MB·압축률 100배·항목 300, 탭 100, 행 20만, 열 4천까지 읽는다(`WORKBOOK_LIMITS`). 시트 넣기의 공용 기본 한도와 따로다. 글은 4000자까지. 거절한 턴은 아무것도 저장하지 않는다.
- 구조: 워크북 탭마다 불투명 id(`T01`…), 머리글 줄(위 10줄 중 글 칸이 가장 많은 줄), 가린 라벨, 행·수식 수, 쓴 함수, 엔진 목록 밖 함수, 돈 표시. 총무 화면에는 실제 탭 이름, 모델에는 id·가린 라벨·개수만.
- 첨부 분석(플랜 22·23): 작업 서버(`GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`)와 대기열을 쓸 수 있는 저장소(Postgres)가 있으면 첨부는 웹 업로드와 같은 길로 간다. `ingest_enqueue_upload`(038)가 `ingest_files`·`ingest_jobs`에 넣고(10MB까지, 진행 중 작업이 있으면 `queue_job_active`), 면이 `POST /jobs/wake`를 한 번 부르고, `GET /jobs/{id}`를 2초마다 280초까지 읽어 그래프 단계(`frame`…`handoff`)를 대화창 단계 다섯으로 보인다. 작업 서버의 `POST /jobs`는 부르지 않는다. 다 읽지 못하면 `graph_wait_timeout`이고 다시 시도하면 같은 작업을 이어 본다. 작업의 이슈 줄은 탭 id로 보인다. 묶음 제안은 아직 면의 허용 어휘 규칙 제안이다(모델은 작업의 `bundles.json`을 읽는다).
- 가짜 그래프(작업 서버나 대기열 저장소가 없을 때, 픽스처·로컬 화면 작업): 전수 조사 → 검사 → 계산 정의 → 분류 → 검토 단계 이벤트. 엔진 밖 함수·잘린 탭·머리글 없음은 불일치(원본 보기만), 묶음을 못 정한 탭은 미정.
- 지시문처럼 보이는 탭 이름·머리글(`boundary.json`의 `suspicious_patterns`, 예: ignore·system·URL·“무시”·“승인해”)은 통째로 `[가림]`이 되고 이슈 `suspicious_label`이 보인다. 그 글은 어디로도 보내지 않는다.
- 분류 제안: D84 세 묶음(① 공동 콘텐츠 보상·분배(보탐·공성) ② 참여 기록 ③ 길드 은행 자산)과 기타. 허용 어휘 단어 점수가 2 이상이고 다음보다 높을 때만 제안, 아니면 미정.
- 답: 총무가 탭 하나의 묶음을 고른다(버림 포함). 돈 탭은 버릴 수 없다. 답마다 검토 기록(이전→이후, 이유, 답한 사람).
- 확정: 분석 끝, 미정 0, 돈 탭 버림 0, 이미 확정 아님일 때만. 기록 이름은 `ax-agent(chat)`(D82). 금액은 적용하지 않는다.
- CSV: 분류표(탭 id·이름·묶음·상태·근거·정한 사람)와 검사 요약(단계·불일치·확정). UTF-8 BOM, 수식처럼 시작하는 칸은 글로 바꾼다.
- 모델 대화(D92): 면은 모델을 부르지 않는다. 자유 질문 한 턴을 작업 서버 `POST /chat/turn`(작업 토큰)으로 넘긴다: 길드, 대화 id, 시트 작업 id(대기열로 분석했을 때), 가린 대화(최근 20턴), 면의 구조 맥락(id·가린 라벨·개수·제안·이슈·단계·확정), 워크북 단어의 sha256. 작업 서버가 맥락을 다시 만들고(작업이 있으면 그 작업의 상태·이슈·`bundles.json`), 규범 팩 `operator-chat-norms-v3`와 함께 `claude-haiku-5-5`(effort low)를 부르고, 답 전체를 검사한 뒤 SSE로 돌려준다. 모델 백엔드: 로컬 `claude -p`(`--tools ""`, `--strict-mcp-config`, `--no-session-persistence`, 빈 임시 폴더), 배포 Anthropic API, API 키가 없으면 "모델이 아직 꺼져 있어요". 작업 서버 주소가 없으면 면은 "작업 서버가 연결되지 않아 모델 대화가 꺼져 있어요"라고 답한다(면 쪽 모델 대체 없음). 단계·요약·확정 문장은 결정론이다.
- 답 검사(작업 서버, 보이기 전): 맥락에 없는 세 자리 이상 숫자(`stray_number`), 맥락이 확정이 아닌데 확정·승인·반영·병합·권한 변경을 했다는 말(`false_claim`, 확정된 맥락에서도 확정만 허용), 맥락에 없는 탭 id(`unknown_tab`), 워크북 단어(`workbook_word`, 답의 낱말 단위: 규범·정해진 문장·화면 지도가 스스로 쓰는 낱말은 제외, 세 글자 이상 단어는 낱말 어디서나, 두 글자 단어는 낱말이 시작하는 자리에서만이고 더 긴 제품·허용 어휘 낱말이 같은 자리에서 시작하면 제외 — 2026-12-02 탭 단어 「관리」가 「은행관리」 안에서 길 안내 답을 막았다), 규범 되풀이(`prompt_echo`), 900자 초과(`too_long`), 모델 거절(`refusal`). 걸리면 정해진 안전 문장으로 바뀌고 검사 코드만 남는다. 안전 문장(규범 팩 `operator-chat-norms-v3`)은 막아도 구성원 몫(내 현황, 은행관리 › 정산 내역, 은행관리 › 개인 은행)과 명단(길드관리 › 명단) 자리를 말한다. 답 끝의 `[[제안: …]]`은 정해진 id(`open_stages`·`open_result`·`open_questions`·`open_confirm`·`download_csv`) 중 상태가 허락하는 것만 남고, 면이 다시 상태를 보고 기존 카드(단계·결과·정할 탭·확정·CSV)로 그린다.
- 한도: 면 인스턴스마다 길드당 1분 12턴(`GUILDOPS_CHAT_FACE_TURNS_PER_MINUTE`, 넘으면 429 `chat_rate_limited`), 작업 서버가 길드당 1분 6턴·하루 20만 토큰(`GUILDOPS_CHAT_TURNS_PER_MINUTE`·`GUILDOPS_CHAT_DAILY_TOKENS`, `chat_rate_limited`·`chat_budget_spent`).
- 저장(D92): 대화의 글은 가린 글로 저장한다(총무가 친 글도 워크북 단어 `[가림]`, 긴 숫자 `[숫자]`). 대화 문서가 어디 있는지는 면 환경이 정한다(`server/routes.js` `chatStoreKind`): 작업 서버(`GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`)가 있으면 작업 서버 저장소(`engine/remote-store.js` → `/chat/conversations`, 로컬 `var/operator-chat/server/store`, 배포 Modal Volume `/data/operator-chat/server/store`), Vercel인데 작업 서버가 없으면 저장하지 않고 "대화를 저장할 곳(작업 서버)이 연결되지 않아" 문장(503 `chat_store_off`), 둘 다 아니면 로컬 `var/operator-chat/`(파일 저장소, 첨부 파일도 여기). 작업 서버에 가는 문서는 다시 가린다: 탭 이름은 가린 라벨, 총무 머리글 없음, 파일 이름 가림, 로컬 경로 없음. 그래서 배포 화면은 다시 연 대화에서 탭 이름을 가린 라벨로 보인다(그 턴의 화면은 원래 이름). 워크북 단어는 sha256과 길이만 작업 서버에 두고, 다음 턴의 총무 글은 그 해시로 가린다(`engine/secrets.js`). 배포 화면은 올린 파일을 보관하지 않아, 대기열에 넣기 전에 멈춘 분석을 '다시'로 이으면 "시트를 다시 올려 주세요"다. 대화는 길드와 세션 사용자마다 따로다(같은 길드의 다른 총무·승인자에게도 안 보인다. 사용자 칸이 없던 예전 로컬 대화는 목록에 나오지 않는다). 작업 서버는 따로 가린 턴과 검사 코드를 `conversations/<길드>/<대화>.jsonl`에 쌓는다. DB에는 대화가 없다. 모델 호출 기록은 작업 서버가 `model_usage_logs`(`operator_chat`, `context_hash` = 규범 팩 해시)에 남긴다(로컬 SQLite 작업 저장소일 때는 `model_usage.jsonl`). `input_tokens`는 프롬프트 전체(캐시 읽기·캐시 쓰기 포함), 캐시 두 부분은 따로 칸에 남고 비용도 캐시를 포함한다.
- 보내기 실패: 서버가 총무 글을 받아 저장하기 전에 실패하면(저장소·작업 서버 연결 실패, 거절, 끊김) 쓴 글과 고른 파일을 입력창에 되돌리고 "쓴 글은 입력창에 그대로 두었어요."를 붙인 한국어 문장을 보인다(`client/send.js`). 플랫폼 오류 페이지 같은 JSON 아닌 응답도 "보내지 못했어요. 잠시 뒤 다시 보내 주세요."다.
- 신생 게임: 시트 없이 시작하면 세 묶음 자리 카드를 보인다. 템플릿 자체는 마무리 뒤.
