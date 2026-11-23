# 아키텍처 흐름 — 기본 가지 로컬 초안

기준: 파운데이션 `0.2.8`. v0.4 설계서 10절이 이름만 적어 둔 `ARCHITECTURE.md`(FE, API, worker, Discord, 공식 일정, 배포)는 저장소에 없다. 이 파일이 그 확정본이 아니다. 설계서 원본은 `sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md`에 그대로 둔다.

> **원점 참고**: `docs/ORIGIN_CONVERSATION.md`. 대화에서 강조된 “Discord 봇 코드 또는 스샷 AI로 참여자 리스트업 → 내판가 입력 → 엔빵 → 은행 투명 조회” 흐름 중, 현재 아키텍처는 합성 시트 어댑터 → 매핑 검사 → 엔빵 초안 → 승인 → 원장 부분만 로컬로 닫고 있다. Discord/OCR 출석 경로는 아직 없다.

## 흐름

```mermaid
flowchart TD
  cells["합성 시트 셀"]
  adapter["adapters/zeus · lordsnine · hit2"]
  check["check/check_mapping_proposal.py"]
  rejected["배치 rejected, 이벤트 없음"]
  pending["배치 review_required"]
  approveMap["다른 approver의 매핑 승인"]
  records["events · participations · trades · policy_versions"]
  draft["operator의 equal_split 초안"]
  approveRun["다른 approver의 정산 승인"]
  ledger["ledger_entries credit와 remainder"]
  adjust["approver의 adjustment 행"]
  read["같은 길드 dashboard_view"]
  month["schema/draft/scenario_month.sql"]
  sheets["우선 source 시트, 계산 시트는 제외"]
  screen["127.0.0.1 시트·은행"]
  operator["총무 시트 엔빵 초안"]
  samples["service/samples.py 합성 셀"]
  pool["세금·공성 풀은 캐릭터 지급 거부"]

  cells --> adapter --> check
  check -->|거부 이유| rejected
  check -->|통과| pending --> approveMap --> records
  draft --> approveRun --> ledger --> read
  ledger --> adjust
  read --> screen
  pending --> screen
  month --> read
  sheets --> read
  operator --> draft
  samples --> read
  pool --> screen
```

금액이 원장에 들어가는 경로는 초안, 다른 사람의 승인, 반영뿐이다. 매핑 승인과 어댑터는 그 경로에 금액을 넣지 않는다. 가진 시트는 이 흐름으로 재조합되어 대시보드가 읽는다. 전투력은 스펙 필드이고 원장이 아니다. 조회는 DB, 시트는 연결과 기록 때만. 목표 화면은 7일 대시보드와 챗봇이다. 끝난 플랜은 `goals/archive/plans/`다. 다음 손은 `NEXT.md`다. 최종 설계 목적지는 `sources/implementation/` v0.4다.

## 구성

| 조각 | 하는 일 |
| --- | --- |
| `adapters/` | 게임별 셀을 제안과 이슈로 바꾼다. 공통 파서에 게임 분기를 복사하지 않는다. 전투력·포인트·은행 후보는 병합 키 `roster`/`week`/`contribution`/`bank`/`review`를 단다. 전투력은 스펙이다. |
| `contracts/mapping-proposal.v0.1.unapproved.json` | 허용 엔터티와 버전. 검사기가 `VERSION`과 비교한다. |
| `check/` | 제안을 받아들이거나 거부한다. 파이프라인이 같은 모듈을 불러 쓴다. |
| `service/pipeline.py` | 적재, 승인, 균등 분배, 반영, 정정, 길드 범위 조회. |
| `service/store.py` | 기본은 메모리 SQLite. `GUILDOPS_STORE=remote`이면 링크된 `ax-guildops`가 진실이다. 조회는 로컬 캐시, 쓰기는 커밋 때 원격에 반영한다. `aheyabaraya_prod`는 거절한다. |
| `schema/review/rls.sql` | 공개 표 RLS. anon·authenticated 권한 회수. |
| `service/seed.py`, `service/samples.py` | `serve`와 `python3 -m service.cli`가 쓰는 합성 길드와 셀. |
| `service/pipeline.py` `dashboard_view`, `event_view` | 7일 Recap, 전투력, 병합 탭, 검토. 금액은 반영된 행에서만 읽는다. |
| `service/pipeline.py` `create_tonight_split` | 참여자·보스·내판가로 균등 분배 초안을 만든다. |
| `service/ingest.py` | 총무가 연결한 로컬 워크북 또는 시트 id만 읽는다. GET은 다시 열지 않는다. 기록 POST만 다시 연다. |
| `source_workbooks` | 길드별 xlsx 경로 또는 시트 id와 마지막 동기화. 저장소에 경로·토큰을 커밋하지 않는다. |
| `mcp/sheets.json` | 우리 MCP 도구 넷. 원장 반영 도구 없음. |
| `service/sheets.py` | 합성 시트에 참석·내판 칸만 쓴다. GET은 호출하지 않는다. |
| `service/web.py` | `/` 역할 입장, `/g/{guild}` 7일 대시보드, `/bank` `/raid`는 대시보드 칸, `/e/{event}` 배분 결과. |
| `service/chat.py` | 칸 요약 + Grok CLI 4.6 medium. 실패하면 결정론 안내. 승인·원장·병합 거절. |
| `service/bridge.py` | `raid.attendance` JSON. 로컬 테스트와 Discord 봇이 같은 POST. |
| `service/sheet_records.py` | 로컬 워크북의 우선 source 시트만 메모리 DB에 넣는다. 계산 시트는 건너뛴다. |
| `schema/draft/scenario_month.sql` | 한 달 가상 데이터. `service.test_scenario_month`와 `./bin/guildops serve`가 로컬 SQLite에 넣는다. |
| `adapters/*.py` `locate_review_cells` | 로컬 워크북에서 등급·세율·수식·기초잔액의 시트와 칸만 찾는다. 값은 반환하지 않는다. 제목 완전 일치만 본다. 전투력 탭은 시트 이름으로 고른다. |
| `schema/draft/character_specs` | 전투력·포인트·은행 후보. `amount_effect`는 `none`. 원장 행이 아니다. |
| `schema/review/apply.sql` | `ax-guildops`용 검토 DDL. INSERT 없음. 사람이 적용한다. |
| `schema/review/PACKET.md` | 사람 검토 패킷. 스키마 잠금이 아니다. |
| `check/check_remote_schema.py` | 표 이름 정렬, 잘못된 프로젝트, 사람 없는 적용, 토큰 파일을 거부한다. SQL을 실행하지 않는다. |
| `prisma/schema.prisma` | 원격 Postgres에 올릴 모양의 검토 초안. 이 프로세스가 연결하지 않는다. |
| `model-context/features/` | `./bin/grok-feature`의 기능 팩. 파이프라인 호출 그래프 밖에 있다. |
| `ax-agent/graph.yaml` | 재사용 노드 아홉 개. `human_packet` 다음에 `implement`다. 적용 이름은 `guildops-service`. `work_units`에 `sheet_merge`와 `game_essentials`가 있고 노드는 그대로다. |
| `ax-agent/check_node_output.py` | 노드 출력 검사. 모델을 호출하지 않고 금액을 승인하지 않는다. |
| `ax-agent/sessions/service-face-v0.5/` | 01~08 근거로 이은 아홉 노드 JSON. `serve`는 읽지 않는다. |
| `ax-agent/check_session.py` | 묶음 검사. 매핑·대시보드 근거, 금액 확정 상태, serve 그래프 호출을 본다. |
| `ax-agent/model-context/` | 공통 절차, 노드 산문, 적용 팩. 제품 팩 `model-context/features/`와 다른 파일이다. |
| `service/workbook_index.py` | 로컬 파일의 시트 수와 해시. 출력은 gitignore된 `var/`. |

## 저장

실행 중 기본 데이터베이스는 프로세스 안의 SQLite다. `bin/guildops serve --remote`는 `ax-guildops`에 연결한다. 조회 GET은 캐시다. 오늘 보탐·반영 쓰기는 커밋 때 원격에 남는다. 시작 때 로컬 xlsx를 원격에 다시 올리지 않는다. Discord 로그인은 없다. `aheyabaraya_prod`는 대상이 아니다.

초안 스키마에는 별칭, 아이템, 전리품, 지급, 기초잔액 표가 있다. 기본 `serve`는 한 달 시나리오를 그 표에 넣는다. `serve --remote`는 원격 덤프를 캐시에 넣는다. 등급, 세율, 기초잔액 숫자는 비어 있거나 검토 상태다.

## 이 기본 가지의 실행 경로에 없는 것

Discord OAuth, 봇, OCR, 공식 게임 API 클라이언트, 공개 URL, 측정 수집. 모델 팩을 붙여 금액을 승인하는 호출도 없다. 노드 검사기는 모델을 호출하지 않는다.

(원점 대화에서 언급된 스샷 AI 닉 인식, Discord 코드 매칭, 다계정/부캐 연결은 위 “없는 것”에 포함되며, 현재 로컬 루프 완료 후 우선 검토 대상이다.)
