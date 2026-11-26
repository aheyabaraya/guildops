# V2-F4a · 살림·조합·버림 분류 (기능 누락 관문)
상태: 대기(F2a 추가 수정 3 뒤 실행). 근거: min 지시 2026-11-26("시트에 있는 게 그대로 가져올 수 있어야 기능 누락이 안 생긴다. 가져온 것 중에서 살리고 조합할 것과 버릴 것을 명확하게 구분"), `goals/v2-sheet-fidelity.md` §3 F4·§5.1 `service_binding`, D72(공성·포인트 기준 그대로), D75, D80.

## 목표
시트에서 가져온 **모든 것**(탭, 수식 묶음, 기준표, 입력 범위)이 정확히 하나의 처리를 갖는다.
- `keep` 살림: 지금 서비스의 고정 자리 하나에 그대로 둔다.
- `combine` 조합: 서비스 기능 하나의 재료가 된다(기능 이름과 역할: 입력/기준표/계산/결과).
- `discard` 버림: 정해진 이유 코드와 함께 서비스 기능에서 뺀다(원본 보기에는 남는다).
분류가 없거나 둘 이상이거나, 돈 결과로 이어지는 것을 버리면 검사기가 실패한다.

## 읽지 않는 것
실제 워크북, `~/Downloads`, `var/`(테스트 임시 폴더 제외), 스크린샷, `.env`, 토큰. 합성 xlsx만.

## 건드릴 파일
- `service/triage.py` (신규) — 진입점 `python3 -m service.triage --game G [--out PATH] <xlsx>`(기본 `var/triage.json`). 계산 정의(`service.calc_definition`)를 입력으로 결정론적 **제안**을 만든다.
- `ax-agent/harness/nodes/service_binding.schema.json` (신규), `check_node_output.py`의 `check_artifact`에 `service_binding`.
- `ax-agent/model-context/` 아래 `structure` 노드 팩에 분류 기준 산문 한 장(합성 예시만): `ax-agent/model-context/nodes/structure.triage.md`(경로는 기존 팩 구조를 따른다).
- `graph.yaml` work_unit `feature_split`.
- 테스트 `service/test_triage.py`, ax-agent 테스트.

## 서비스 자리 (고정, D57·§5.3 — 새 자리를 만들지 않는다)
`home`(내 현황), `guild.roster`, `guild.participation`, `guild.contribution`, `guild.source`(원본 보기), `bank.settlements`(정산 내역), `bank.guild_balance`, `bank.personal`(개인 은행), `bank.withdrawals`, `bank.check`(검산), `bank.storage`(창고), `memo`, `staff.raid`, `staff.bids`, `staff.tasks`. 이 목록 밖 자리는 `unresolved`.

## 서비스 기능 (조합 대상, 고정 목록)
`distribution`(보스 분배), `siege_distribution`(공성 분배), `points`(포인트 기준·적립), `tax`(세금·세율), `grade_table`(등급표), `bank_ledger`(은행 원장·잔액), `personal_bank`(개인 은행), `attendance`(참여 집계), `combat_power`, `roster`, `item_price`(내판가·시세표), `auction`(입찰). 목록 밖은 `unresolved`.

## 결정론적 제안 규칙 (AI 없이, 순서대로)
1. **돈 사슬**: 결과 탭(`calc_role` result/ledger)의 수식 묶음과, 그 묶음이 (직간접) 읽는 모든 묶음·기준표·입력 범위는 `money_chain: true`. 이것들은 `discard` 불가 — `keep` 또는 `combine`만.
2. 기준표(`reference_tables`) → `combine`, 기능은 그 표를 읽는 묶음의 기능(조회 열 이름·탭 배치에서 `grade_table`/`tax`/`item_price`/`points` 추정, 못 정하면 `unresolved`).
3. 결과·원장 탭의 묶음 → `combine` + 기능(배치 `destination`이 bank면 `bank_ledger`, 공성 배치면 `siege_distribution`, 분배면 `distribution`, 아니면 `unresolved`).
4. 입력 탭(참여·명단·전투력 배치) → `keep` + 자리(배치 `destination`에서 매핑, 표는 코드에 상수로).
5. `display_only`(SPARKLINE) 묶음 → `discard`, 이유 `display_only`.
6. 아무 묶음도 읽지 않고 돈 사슬 밖이며 배치가 `memo`/`none`인 수식 묶음 → `discard` 후보, 이유 `no_consumer` — **단, 제안 상태**이고 사람이 확인한다.
7. 같은 탭 안 R1C1이 같은 묶음이 다른 탭에도 있고 입력 범위가 같으면 → 뒤쪽 것 `discard` 이유 `duplicate_of:<id>`.
8. 위에 안 걸리는 것 → `unresolved`(이유 `no_rule`). `unresolved`는 실패가 아니라 정지점에서 사람이 정할 항목이다. 단 `unresolved`가 남은 상태로는 `confirm`(F2a 런타임)을 받지 않는다.

버림 이유 코드(고정): `display_only`, `no_consumer`, `duplicate_of:<id>`, `stale_period`(사람만), `scratch`(사람만), `human_decision`(사람만).

## 출력 `service_binding` (값·이름 없음)
```json
{"kind":"service_binding","schema_version":"1","definition_hash":"…","items":[
  {"id":"fam:f12","type":"family|tab|reference_table|input_range","tab":"…","cells":"…",
   "decision":"keep|combine|discard|unresolved","slot":"bank.personal"|null,"feature":"distribution"|null,
   "role":"input|reference|calc|result"|null,"reason":"…","money_chain":true,"proposed_by":"rule:3"}],
 "coverage":{"total":N,"keep":K,"combine":C,"discard":D,"unresolved":U},
 "features":{"distribution":{"inputs":[…ids],"reference":[…],"calc":[…],"result":[…]}, …}}
```
검사(`check_artifact("service_binding")`): 계산 정의의 모든 탭·묶음·기준표·입력 범위가 **정확히 한 번** 나온다(빠짐·중복이면 거부), `discard`인데 `money_chain` 참이면 거부, `discard`에 이유 코드가 목록 밖이면 거부, `keep`에 자리 없음·`combine`에 기능 없음이면 거부, 자리·기능이 목록 밖이면 거부, `coverage` 합이 `total`과 다르면 거부, 금지 키(값·리터럴).
화면 요약: `items N, keep K, combine C, discard D, unresolved U, money_chain M`.

## 완료 조건 (나쁜 경우를 실패시키는 테스트)
- `test_every_item_has_exactly_one_decision` — 정의 항목 수 = binding 항목 수, id 중복 없음.
- `test_money_chain_cannot_be_discarded` — 결과 탭이 (간접) 읽는 기준표를 손으로 `discard`로 바꾼 문서는 거부.
- `test_missing_item_is_rejected` — binding에서 항목 하나를 빼면 거부.
- `test_reference_table_combined_into_feature` — 합성 등급표(`VLOOKUP(…,$G:$H,…)`)를 읽는 분배 묶음 → 표는 `combine`·`grade_table` 또는 `unresolved`, 묶음은 `combine`·`distribution`.
- `test_sparkline_discarded_display_only`, `test_unreferenced_memo_formula_discard_proposed`, `test_duplicate_family_discarded`.
- `test_unresolved_blocks_confirm` — `unresolved`가 남은 정의는 `python3 -m service.calc_runtime confirm`이 거절(이유 `unresolved_items`).
- `test_binding_has_no_values` — 표지 문자열이 출력에 없다.
- `test_triage_is_deterministic`.
통과 명령: 위 단계의 전체 테스트 명령 + `python3 -m unittest service.test_triage`.

## 금지
실제 워크북·`var/` 읽기, 모델 호출(이 플랜은 결정론 제안만, AI 보강은 다음), 새 화면 자리·새 기능 이름 만들기, 돈 사슬 버리기, 문서 수정, `VERSION`·계약·`face/`·`adapters/` 수정, 커밋·푸시.
