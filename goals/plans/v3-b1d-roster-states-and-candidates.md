# v3-B1d · 명단 작성 중·확정과 신규 인원 승인 (D84 ②)

2026-11-27 min 지시: "분배가 반영된 것 저 경우를 생각해야 하구나. draft / 확정 두 가지로 나누어서 두면 될 것 같음. 그리고 신규 인원 추가의 경우도 있어야 하는데, 이건 총무 승인에 따라서 떨어져야 함." 감독 세션 직접 구현.

## 규칙
- 명단(행사의 참석 기록)은 `작성 중(draft)` → `확정(confirmed)` 두 상태다. 새 행사는 작성 중으로 시작한다(기존 원격 행사는 한 번 확정으로 옮긴다).
- 작성 중일 때만 총무가 명단을 고친다. 고치면 그 행사의 **승인 전** 분배 초안을 같은 방식·같은 내판가로 다시 계산한다(분배 함수는 그대로, 비율 분배는 비율이 저장되지 않아 지우고 다시 적게 한다).
- 총무가 `명단 확정`을 누르면 잠긴다(DB 트리거가 참여 줄 변경을 거절). 승인자는 명단이 확정된 행사의 분배만 승인·반영한다(DB 트리거 `roster_not_confirmed`). 그래서 반영된 분배의 명단은 고칠 수 없다.
- 신규 인원: 사진에서 읽혔는데 명단에 없는 이름, 총무·승인자가 올린 새 이름은 `신규 인원 후보`다. **총무만** 승인·거절한다. 승인하면 캐릭터가 생기고, 후보가 나온 행사가 작성 중이면 그 명단에도 들어간다(초안 재계산 포함). 같은 글자의 이름이 이미 있으면 거절한다. 비슷한 이름을 합치지 않는다.
- 구성원에게 후보 목록은 없다. 구성원 참여 내역은 작성 중 행사에 `작성 중` 표시만 붙는다.

## 바뀐 곳
- SQL `product/db/v07/024_roster_states.sql`(원격 적용 안 함): `events.roster_status`, 두 트리거, `set_roster`·`confirm_roster`·`propose_roster_candidate`·`decide_roster_candidate`, 표 `roster_candidates`(RLS, 총무·승인자만 읽기), `face_read`에 `roster_status`·`candidates`.
- `POST /g/[guild]/roster` `action` = `record`·`set`·`confirm`·`approve_candidate`·`reject_candidate`(총무), `candidate`(총무·승인자).
- 화면: 명단 기록 행에 `작성 중`/`확정`, 작성 중이면 체크 목록 고치기와 `명단 확정`, `신규 인원 후보` 묶음. 반영 대기는 명단 확정 전 행사에 승인 버튼 대신 `명단 확정 전이라 승인할 수 없어요`, 기본 선택은 확정된 가장 최근 초안.

## 테스트
`product.service.test_face_participation`의 `FaceRosterStateTest` 4개, JS `lib/roster-states.test.mjs` 6개, 스키마 검사 4개. 기존 `test_ui_approval_creator_forbidden`에 명단 확정 단계를 더했다(단언은 그대로).
