# 스키마 검토 초안

상태: 검토용. min의 Phase 0 잠금이 아니다. 실행 테스트는 `schema.sql`과 SQLite다. `prisma/schema.prisma`는 조직 `guildops`의 프로젝트 `ax-guildops`에 올릴 Postgres 모양이다. 적용 SQL은 `schema/review/apply.sql`이고 사람 패킷은 `schema/review/PACKET.md`다. 이 코드는 적용하지 않는다. `aheyabaraya_prod`에 연결하지 않는다. 표 이름은 SQLite·Prisma·적용 SQL이 같다.

금액은 정수 최소 단위다. 게임마다 데이터베이스를 만들지 않는다.

## 지금 코드가 쓰는 표

| 묶음 | 표 | 역할 |
| --- | --- | --- |
| 범위 | `games`, `guilds`, `users`, `memberships`, `characters` | 게임 하나, 길드 하나, 사람, 역할, 캐릭터. 역할은 `operator`, `approver`, `member`만이다. |
| 연결 | `source_workbooks` | 총무가 지정한 로컬 xlsx 경로와 마지막 동기화. 비밀 아님. GET은 이 표를 보고 파일을 다시 열지 않는다. |
| 스펙 | `character_specs` | 전투력·포인트·은행 후보. `amount_effect`는 `none`. 원장이 아니다. 칸이 없으면 `unconnected`. |
| 기록 | `events`, `participations` | 가져온 일정과 운영자가 만든 새 일정. 참여는 `present` 또는 `unmarked`이다. |
| 정책 | `policy_versions` | 새 이벤트용 `equal_split`과, 문구 불일치를 남긴 과거 가중치. |
| 가져오기 | `import_batches`, `source_refs`, `validation_issues` | 파일 해시, 시트, 셀 원문, 검사 결과, 열린 이슈. |
| 정산 | `settlement_runs`, `settlement_lines`, `ledger_entries` | 초안, 다른 사람의 승인, 원장. 잔여는 `remainder`이다. |
| 거래 | `trades` | 수식 문구와 적힌 금액을 계산하지 않은 채로 둔다. |
| 감사 | `audit_events` | 누가 무엇을 했는지. |

## 허용 목록 가운데 이 초안에 들어온 것

`aliases`, `character_links`, `evidence`, `items`, `loot_records`, `payouts`, `opening_balances`.

사람 지시에 맞춘 초안이다. 등급, 세금, 공성 분배금, 히트2 수식, 기초잔액은 값이 비어 있거나 `review_required`다. 한 달 가상 시나리오는 `scenario_month.sql`이다. Phase 0 잠금이 아니다.

`discord_accounts`는 아직 없다. 로그인과 길드 소속 확인은 그 표가 생기기 전의 일이다.

## 운영 규칙이 표에 미치는 영향

- 구성원 역할에는 수정 권한이 없다.
- 정산 초안의 `created_by`와 `approved_by`는 다른 사람이다.
- `ledger_entries.kind = remainder`인 행은 캐릭터 지급이 아니다.
- 제우스 가중치 문구와 입력 칸이 다르면 `policy_versions`에 입력 칸 값을 두고, `validation_issues`에 문구 불일치를 남긴다.
