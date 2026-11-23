# 세션 05 — 세 가지 모양을 검토 표에 올리기

이 세션은 합성 픽스처로 세 게임의 기록 모양이 같은 대시보드 검토 표에 나오게 한다. 로컬 xlsx의 값을 저장소에 넣지 않는다. 세션 03의 화면과 세션 04의 역할 문서가 있어야 한다. 없으면 멈추고 보고한다.

## 읽을 것

1. `goals/dashboard/PLAN.md` 3, 8, 9, 10절.
2. `sources/references/SHEET_ROLES.md`.
3. `adapters/zeus/__init__.py`, `adapters/lordsnine/__init__.py`, `adapters/hit2/__init__.py`와 `service/test_pipeline.py`의 기존 합성 시트.
4. 설계서 02절과 06.6절. 부록의 금액은 데모 잔액으로 복사하지 않는다.

브랜치 이름은 `service/dashboard-05`다. 세션 03 브랜치 위에서 시작한다. `ax-agent/`는 수정하지 않는다.

## 만들 것

저장소 안의 합성 입력만 사용한다. 이름은 `synthetic-`으로 시작한다.

세 모양이 각각 하나의 길드 검토 표에 보인다.

1. 제우스. 정책 문구와 입력 칸이 다르다. 검토 항목은 가중치 문구다. 이유는 두 기록이 다르다는 사실이다. 새 분배 금액은 생기지 않는다. 기존 `policy_parameter_mismatch`를 유지한다.
2. 로드나인. 참여 기록이 열 방향이다. 어댑터가 이벤트와 참여 행으로 바꾼다. 체크되지 않은 칸은 미체크다. 불참이 아니다. 시트에 적힌 합과 행의 합이 다르면 검토 행만 남기고, 그 차이를 개인 지급으로 나누지 않는다. 설계서의 112,000과 1,674.4를 픽스처 금액으로 쓰지 않는다. 합성 정수로 불일치만 재현한다.
3. 히트2. 거래 수식 문구와 직접 적은 금액이 같이 있다. 검토 항목은 수식이다. `formula_text`는 보여도 된다. 그 수식을 계산해 원장이나 내 금액에 넣지 않는다. `written_amount_text`는 화면에 쓰지 않는다.

각 모양은 출시 진입점 테스트가 증명한다. 구성원 HTML의 `#review-table`에 해당 항목이 있고, `#mine-table`과 `#ledger-table`에 그 항목의 계산 금액이 없다.

출처 열에는 합성 시트 이름과 칸만 둔다.

기존 20개 테스트와 `service.cli` 조건을 유지한다. 스키마를 바꾸면 `schema/draft/schema.sql`과 `prisma/schema.prisma`를 같이 고치고 로컬 SQLite에만 둔다. 원격에는 적용하지 않는다. 스키마 변경이 필요 없으면 바꾸지 않는다. 코드를 바꾸면 GuildOps `CHANGELOG.md`와 위키 상태, 결정, 버전의 이 세션 절만 고친다. `VERSION`은 올리지 않는다. `u-zeus-mem`의 내 정산은 `c-zeus-a`만 유지한다.

## 검증

```
python3 -m unittest -v service.test_pipeline service.test_scenario_month service.test_local_service
```

새로 추가한 테스트 이름이 출력에 있다. 브라우저에서 세 길드 구성원 홈의 검토 표를 연다. 각 표에 위 항목이 있고, 금액 열이 새로 생기지 않았다.

`git diff --name-only`와 추가 파일 목록에 xlsx가 없다. diff 본문에서 실제 워크북 닉네임을 검색해 없음을 확인한다. 검색어로 저장소에 없는 사람 이름을 새로 넣지는 않는다. `synthetic-`이 아닌 한글 닉 패턴이 픽스처에 있으면 실패다.

## 보고

- 브랜치, 커밋
- 세 모양과 그것을 증명하는 테스트 이름
- unittest 마지막 두 줄
- 검토 표에 금액이 생기지 않았다는 확인
- diff에 xlsx와 `ax-agent/`가 없는지

## 하지 않는 일

73개 시트 전체 적재, 로컬 xlsx 커밋, 과거 규칙을 새 균등 분배 대신 적용하는 것, 부록 수치를 데모에 넣는 것, Discord, 배포, 측정값, 카톡으로 등급 순서를 만드는 것.
