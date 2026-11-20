# GuildOps AX | 원본 데이터 분석 및 구축 설계서 v0.4

**부제:** 3개 게임·3개 길드·73개 Excel 시트 → Schema-Guided AI Ingestion → 투명한 운영·정산 AX 플랫폼  
**기준일:** 2026-11-20 | **상태:** Grok Build 전달 전 설계 검토용 (v0.4) | **의사결정:** min  
**주요 산출물:** Model Context/Skills 기반 원본 해석 → 3종 Excel Import → 정산/증빙 셀프서비스 → Discord·게임 공식 자료 연동 → AI 기반 운영 보조 → 비식별 공개 데모  
**정보 구분:** 아래에서 **[원본 확인]**은 사용자가 제공한 XLSX의 시트·셀·수식을 직접 확인한 사실, **[설계안]**은 아직 구현·승인되지 않은 제안, **[확인 필요]**는 원본만으로 확정할 수 없는 사항이다.

---

## 00. Executive Summary — 무엇을 왜 만드는가

### 문제 정의
실제 길드 운영에서는 보스 참가 인원 확인, 전리품 입력, 개인별 분배 계산, 입출금·은행 기록이 길드마다 다른 Excel과 Discord로 분산된다. **총무는 여러 시트를 반복해서 작성하고, 매 이벤트마다 참여자 체크와 개별 분배를 처리해야 한다.** 길드원은 자신의 정산 내역이나 계산 근거를 보려면 총무에게 자료 공개를 요청해야 하며, 실제 길드 경험과 총무 경험자 대화에서는 **이로 인한 의심과 분배 갈등이 반복된다**는 문제가 제기됐다. 확인된 문제는 세 축이다: **① 관리자의 반복 입력 부담 ② 파편화된 기록·정산 오류 위험 ③ 구성원의 조회 제한과 투명성 부족.** 일반 기업의 분산 Excel 업무를 AX로 전환하는 사례와 구조적으로 유사하다. 이는 사용자 경험·인터뷰 기반 문제 정의이지, 다수 길드의 분쟁 건수를 계량 검증한 것은 아니다.

### 제품 정의
**“3개 게임의 상이한 Excel 기록을 공통 스키마와 정책 어댑터로 통합하고, Model Context와 Skills로 제어되는 AI가 원본 해석·입력 제안을 수행하며, 총무는 최소 입력으로 운영하고 길드원은 정산 근거·변경 이력을 직접 확인하는 배포형 AX 플랫폼.”**

### 이 프로젝트가 증명할 AX 능력
- **현업 발견:** 사용자 관찰·총무 경험자 인터뷰로 접근권한/참여자 체크/정산 투명성 문제 발견.
- **데이터 엔지니어링:** 파편화된 73개 시트의 의미·수식·참조를 분해해 공통 스키마와 게임별 어댑터 구축.
- **업무 시스템:** Discord 로그인/소속 확인, 참여 기록, 분배, 은행 원장, 변경 추적·셀프서비스 조회.
- **AI 설계:** 원본 수집 전 **Canonical Schema·Data Dictionary·Policy Catalog·출력 JSON Contract를 Model Context로 명시**, Skill에 따라 분류·필드 매핑·정책 해석 후보를 생성. 인식·이상값 설명 역시 제안으로 제한하고, 확정 계산은 규칙 엔진.
- **실제 구현과 검증:** 가동되는 웹 서비스와 배포, 원본 기반 대사, 권한 테스트, 시간·정확도 비교.

### 권장 구현 순서
**Canonical Data Contract + Model Context/Skills → AI-assisted 3종 원본 매핑·승인·Import → 근거 공개형 Read-only Demo → 신규 이벤트·분배·은행 원장 → Discord 인증/권한 → 이미지 인식·공식 일정·인사이트 → 배포·측정.** AI는 **Phase 0~1의 원본 이해 단계부터** 사용하며, 후반부 AI 단계는 OCR/운영 분석 등 추가 기능을 뜻한다. 3개 게임 모두 첫 데모에 등장하되, 73개 시트의 모든 기능을 1차부터 완벽하게 재현하겠다는 범위는 피한다.

---

## 01. 원본 데이터 인벤토리 — 게임마다 무엇이 다른가

| 출처 | 시트 | 핵심 기록 | 구조상의 차이 | 1차 Import 우선 대상 |
|---|---:|---|---|---|
| 제우스 낭만연합 | 25 | 출석/보스 참여, 전투력, 내판 순번, 전리품, 분배금 거래내역, 주차별 정산, 은행 | 참여·전투력 복합 가중치, 주차별 테이블 복제, 거래원장 수식 | `분배금 거래내역`, `은행 총괄현황판`, `보스 전리품 내역`, `10월 24일~ 10월 28일 내판 순번표`, 참여 관련 시트 |
| 로드나인 군단장 | 31 | 보스 참여 체크, 보스별 점수, 포인트, 주차별 정산, 보스 전리품, 입출금/은행 | 참여자를 행, 보스 일시를 열로 만든 매우 넓은 matrix; 포인트 정책 | `보스 참여 기록`, `연합 규칙`, `정산내역(3월3일~3월 9일)`, `입출금 내역`, `은행 총괄현황판` |
| 멸공을 위하여 (히트2) | 17 | 길드원 정보, 보탐 참여자·아이템, 정산예정품목, 거래, 은행 현황, 길드창고 | 명단·이벤트·아이템의 반정형 블록, 거래별 계산과 수기 누적값 혼재 | `보탐 내역(9&10월)`, `정산예정품목(거래기록)`, `은행 상황판의 사본`, `길드원 정보` |

**[원본 확인]** 25+31+17=**73개 시트**. 이 수치는 전체 워크북 규모이며, 초기 데모가 모든 시트를 지원한다는 의미는 아니다. 일부 시트는 숨김 상태이거나 계산·표시용이다. **게임명은 사용자 확인 기준 ‘히트2’로 확정**한다. 게임·길드·구성원이 다른 사례이므로 세 게임 각각의 특수 규칙은 정책 어댑터로 격리한다.

### 시트의 기능별 분류
- **기초 엔터티:** 캐릭터명, 전투력, 소속, 장비 등 (`길드원 정보`, `군단장 전투력 체크`, `연합원 총괄 현황판`).
- **입력 원천:** 보스 출석 체크, 보탐 명단, 전리품 및 거래 기록.
- **업무 규칙:** `연합 규칙`, 분배 가중치 설정, 포인트 테이블.
- **계산/파생:** 개인 포인트, 참여율, 주차별 정산, 잔고 집계.
- **조회/요약:** 은행 현황판, 대시보드, 시트별 최종 분배액.
- **기타 운영 자산:** 미거래 아이템 목록, 지원 현황, 장비 관리, 메모. 초기에는 별도 참조 자료로 두고 우선 구현 대상에 강제 포함하지 않는다.

---

## 02. 실제 수식과 데이터 연결 — 확인된 흐름

### A. 제우스: 참여 + 전투력 가중 분배 / 분배금 원장

**[원본 확인]** `총 참여율 (총합계)!I5`는 `5*COUNTIFS('게릴라쟁 참여 기록'!$C:$C,H5) + 5*COUNTIFS('인터보스 보탐 참여 기록'!$C:$C,H5)` 형태로 개인 참여량을 집계한다. `J5`는 원천 시트의 사건 수에서 참여 가능한 총량을 계산하고 `K5`는 비율을 구한다. 원본에는 `#DIV/0!` 캐시 값과 `__xludf.DUMMYFUNCTION` 형태로 변환된 Google Sheets 유래 함수가 포함되어 있어 재계산 가능성 점검이 필요하다.

**[원본 확인]** `10월 24일~ 10월 28일 내판 순번표`:
- `B4 = 1,000,000` (총 예산), `E4 = 0.5` (전투력), `H4 = 0.5` (참여도), `K4 = 20,000` (지수화 분모).
- `J11 = IF(B11="","",2^((B11-100000)/$K$4))`: 전투력을 비선형 가중치로 변환.
- `I11 = ROUNDDOWN($B$4*$H$4*C11/SUM($C$11:$C$87),0)`: 참여 몫.
- `F11 = IF(B11="","확인 필요",ROUNDDOWN($B$4*$E$4*J11/SUM($J$11:$J$87),0)+I11)`: 전투력 몫 + 참여 몫.
- `H5 = B4-SUM(F11:F87)-SUMIF(K11:K87,"전투력 확인 필요",I11:I87)`: 잔여금/미확인 몫 고려.

**[충돌 예시]** 같은 시트 `A7` 설명은 “전투력 60% + 보스 참여도 40%”인데 실제 설정 `E4/H4`는 **50:50**. 데이터 오류로 단정하지 않고 **정책 설명 vs 입력 파라미터 불일치** 상태로 표시해야 한다.

**[원본 확인]** `은행 총괄현황판!C6` 등은 `IFERROR(VLOOKUP(...,'닉네임 변경내역'!...),0) + SUMIFS('분배금 거래내역'!$C:$C, '분배금 거래내역'!$B:$B, 닉네임)` 구조. `분배금 거래내역`에는 이름/금액/거래내용/일자가 담겨 있다. 현재 통합 파일의 시트 목록에는 `닉네임 변경내역`이 없어 원본 수식 의존성을 온전히 복원할 수 없다.

**[추가 확인]** `보스 전리품 내역!L26`에 `#REF!` 참조 오류가 있고 `L21=F26` 같은 교차행 참조도 있다. 이것이 실제 회계 결과에 영향을 줬는지는 의존성 분석 후 판단한다.

### B. 로드나인: 보스별 포인트 → 주간 정산 → 은행

**[원본 확인]** `연합 규칙!G4:H...`는 보스명과 포인트를 정의(예: `G5=언두미엘`, `H5=1`). `보스 참여 기록`은 1행 날짜, 2행 시각, 3행 보스명, 6행 이하 캐릭터별 참석 체크. `B4=COUNTIF(B6:B66,TRUE)`처럼 열 단위 참여 인원을 합산하고, 기간별 포인트/정산 시트가 별도로 존재한다.

**[원본 확인]** `정산내역(3월3일~3월 9일)`:
- `F4`에 “3월 16일 총 실제 112,000분배금 / 보탐 1포인트당 다이아 6.3”라고 적혀 있어 **시트명 기간과 내부 설명이 불일치**한다.
- `G6=775`, `H6=G6*6.3=4,882.5`: 포인트 × 포인트 단가.
- `H66=SUM(H6:H65)=110,325.6`, `L12=112,000` → **차액 1,674.4**. 잔여액·보류액·기타 집계일 수 있어 원인 미확정.
- `은행 총괄현황판`도 `입출금 내역`을 `SUMIFS`하고 현재 파일에 없는 `닉네임 변경내역`을 `VLOOKUP`하는 식을 사용한다.

**[정규화 핵심]** 보스 일시가 열 방향으로 확장된 wide matrix를 `event`, `participation`의 행 기반(long) 레코드로 변환한다. 포인트는 사건별 보스 정책 버전을 참조해 계산한다.

### C. 히트2(멸공): 반정형 보탐 기록 → 거래 정산 → 은행 스냅샷

**[원본 확인]** `보탐 내역(9&10월)`에는 날짜/보스 설명, 참가자, 아이템명, 루팅자가 여러 블록으로 기재된다. `정산예정품목(거래기록)`의 헤더는 `B2=아이템명`, `C2=룻팅자`, `D2=구매자`, `E2=정산비용`, `F2=정산내역`이다.

**[원본 확인]** 거래기록의 `E1316=500`, `F1316=E1316*1.6*0.7=560`처럼 특정 거래에는 계산식이 있고 상당수 행에는 직접 입력한 결과값이 있다. **어떤 규칙에 어떤 행이 해당하는지**는 확인 후 정책화해야 한다.

**[원본 확인]** `은행 상황판의 사본`은 조회용 숫자·텍스트가 주를 이루며, 제우스/로드나인처럼 이 파일 안에서 거래원장으로부터 모든 누적값을 도출하는 식이라고 보기 어렵다. 이를 임의로 거래 이력으로 역산하지 말고 **legacy opening balance/snapshot**과 **출처 미확정** 상태로 보존한다.

---

## 03. 공통 모델 vs 게임별 고유 모델

### 공통적으로 유지할 비즈니스 개념
| 비즈니스 개념 | 공통 엔터티(제안) | 필수 필드(제안) | 사용 이유 |
|---|---|---|---|
| 게임/길드/소속 | `games`, `guilds`, `memberships` | game_id, guild_id, user_id, role, verified_at | 길드별 보안 격리·소속 검증 |
| 사용자/캐릭터 | `users`, `discord_accounts`, `characters`, `aliases`, `character_links` | discord_user_id, character_id, nickname, valid_from/to | 닉변·복수 계정/부캐/부주 관계 유지 |
| 활동/참여 | `events`, `participations`, `evidence` | event_id, occurred_at, boss, character_id, status, evidence_ref | 참가 기록과 증빙 일원화 |
| 전리품/거래 | `items`, `loot_records`, `trades` | item_id, loot_id, buyer, price, traded_at, status | 출처·구매·분배 대상 연결 |
| 정산 정책 | `policy_versions` | policy_id, guild_id, type, params, effective_from, reviewer | 게임별 규칙을 데이터로 버전 관리 |
| 계산 실행 | `settlement_runs`, `settlement_lines` | run_id, input_hash, policy_version_id, gross, net, per_member | 확정 전 미리보기·감사 가능 |
| 은행 원장 | `ledger_entries`, `payouts`, `opening_balances` | member/character, amount, currency, kind, source, status | 적립·지급·잔액 분리, 기초 잔액 보존 |
| 원본 출처 | `import_batches`, `source_refs` | file_hash, sheet, cell, parser_version, source_value | 원본까지 추적 가능 |
| 검증/감사 | `validation_issues`, `audit_events` | severity, rule_id, decision, actor, timestamp | 불일치 분석·정정 이력 |

### 각 게임에 남겨야 할 정책
| 축 | 제우스 | 로드나인 | 멸공 |
|---|---|---|---|
| 참여 입력 | 출석·게릴라쟁·보스 기록 | 열 기반 보스 체크 | 비정형 보탐 명단 |
| 분배 규칙 | 전투력 지수화 + 참여도 비중 | 보스별 포인트 × 단가 | 거래별 정산율·수기 금액이 혼재 |
| 추가 관리 | 내판 순번·전투력 미확인 처리 | 주차별 포인트·특수 지급 | 길드창고·재고 스냅샷 |
| 구현 어댑터 | `ZeusMatrixLedgerAdapter` | `LordsNineWideEventAdapter` | `MyeolgongBlockTradeAdapter` |
| 규칙 적용 | `weighted_power_attendance` | `boss_points` | `trade_based/manual_adjustment` |

**설계 원칙:** 게임별 DB를 통째로 복제하지 않고 **공통 DB + Schema-Guided Mapping + 각 게임의 Import Adapter + 정책 플러그인**으로 구축. 정책에 정의되지 않은 입력은 `unresolved`로 격리하며 원본 수치를 덮어쓰지 않는다.

### 사용자·권한 구조
Discord OAuth2는 **사용자 로그인 식별자**일 뿐 실제 게임 길드의 소속을 자동 증명하지 않는다. `guild_membership`에 게임 소속 검증 상태를 별도 보존하고, 운영자 승인/검증된 외부 수단을 사용한다. 길드원은 **자기 길드의 승인된 분배액·계산 기준·공개 가능한 이력**을 조회할 수 있게 한다. 다른 길드 정보, 원본 전체 파일, 내부 운영 메모는 제한한다.

---

## 04. 정규화 / ETL 설계 — 실제 작업 단위

**파이프라인:** `Schema/Policy Context Registry + Source Workbook → Deterministic Extraction/Formula AST → Context-guided AI Mapping Proposal → Schema Validator + Reviewer → Per-game Adapter → Canonical SQL → Reconciliation/Issue Queue → Approved Read Model → Web/API`.

**중요:** AI를 Excel 변환 후 분석 기능으로만 붙이지 않는다. **원본 수집 단계에서 데이터 모델을 먼저 정의하고, 그 계약을 AI Model Context에 제공한 뒤 적절한 테이블·필드·변환 규칙을 제안하도록** 한다. AI가 새 테이블을 자의적으로 추가하거나 원본 숫자를 수정하는 행위는 허용하지 않는다.

1. **Inventory & classification**: 73개 시트를 `source / policy / derived / dashboard / ancillary`로 분류. 동일 기록 복제 시트를 구분한다.
2. **Source preservation**: 원본 파일 해시, 업로드 배치, 시트, 셀/범위, raw 값, raw 수식, 저장된 캐시 값과 parser version을 보존한다.
3. **Context-guided classification**: 표준 스키마·필드 의미·enum·타입·키 관계·게임별 정책 및 검증 실패 사례를 `MODEL_CONTEXT`로 제공. 스킬을 통해 시트/범위/열의 분류, 매핑 후보, 근거 셀, 전처리 단계, `unresolved` 여부를 구조화 JSON으로 생성한다. 결과는 **제안일 뿐**이며 schema/type/참조 검사와 승인 후 사용한다.
4. **Adapter parsing**: 제우스는 사람×기간 참여 및 거래 행, 로드나인은 wide-to-long 체크 매트릭스, 히트2(멸공)는 날짜·명단·아이템 블록을 확정 매핑대로 파싱한다.
5. **Normalization**: 날짜·시간·기간, 닉네임, 금액·재화 단위, 보스/아이템명, 이벤트 및 거래 상태를 표준화한다. 금액은 부동소수점 사용을 피하고 정수 최소 단위 또는 `DECIMAL`로 저장한다.
6. **Entity resolution**: 닉네임 변경/중복/다중 계정/부캐·부주는 관계 테이블로 명시한다. 자동 동일인 합치기 금지; 모호할 때 후보만 제안.
7. **Reconciliation**: 원본 기재값, 수식 캐시값, 새 계산값을 **별개의 필드/레코드**로 비교. 일치·차이·정책 불명·참조 누락 상태를 남긴다.
8. **Serving & read models**: 길드/기간/이벤트/구성원별 승인된 정산·거래·잔액 집계를 SQL View 또는 read model로 제공한다.

### Wide → Long 변환 예시 (가상 값)
| 원본 Wide | 보스 A | 보스 B |
|---|---|---|
| 캐릭터 001 | TRUE | FALSE |
| 캐릭터 002 | TRUE | TRUE |

**변환 후** 이벤트 A–캐릭터 001 참석, 이벤트 A–캐릭터 002 참석, 이벤트 B–캐릭터 002 참석. **FALSE는 무조건 결석 확정이 아니라 해당 기록에서 미참여 표시**로 해석; 누락·미체크와 구분할 필요가 있다. 이벤트 시각/보스명은 원본 상단 날짜·시간·보스 헤더에서 결합한다.

### Source Mapping Contract (예시)
| source file / sheet | source field | canonical target | transformation | 검증 조건 |
|---|---|---|---|---|
| 제우스 / 분배금 거래내역 | B=이름, C=금액, E=내용, H=일자 | `ledger_entry` 후보 | 이름 매핑 + 금액/날짜 정규화 | unknown character는 검토 |
| 로드나인 / 보스 참여 기록 | 열별 일자/시각/보스 + 행별 체크 | `event` + `participation` | wide→long | 날짜·보스·캐릭터 고유성 |
| 로드나인 / 연합 규칙 | G=보스명, H=포인트 | `policy_version`/boss points | rule dictionary | 유효 기간·중복 보스 규칙 확인 |
| 멸공 / 정산예정품목(거래기록) | B~F 거래/정산 | `loot_record` + `trade` + `settlement` 후보 | 다대일 연결 후보 | 수식/직접 입력 분리 |
| 멸공 / 은행 상황판의 사본 | 개인별 누적 수치 | `opening_balance` | 기초 잔액 스냅샷 | 기초 기준일·검증 상태 필요 |

**수용 기준:** 대표 시트에서 변환된 모든 레코드에 `source_ref`·`mapping_version`·`parser_version`이 있고, 제안된 매핑의 승인 이력이 존재한다. 손실/불명/중복 기록은 별도 큐에 남으며 조용히 삭제되지 않는다. AI 입력·출력은 스키마 버전·선택된 context pack·Skill 버전·근거 참조와 함께 재현 가능하게 남긴다.

---

## 05. 회계·정산·투명성 설계

### 원장 중심 구조
`EVENT(보스/공성) → PARTICIPATION(확정 명단) → LOOT/TRADE(분배금액) → SETTLEMENT RUN(정책/공식) → APPROVAL → LEDGER CREDIT → PAYOUT/ADJUSTMENT → MEMBER VIEW`.

**핵심 분리:** `정산 대상 금액`, `승인된 배분액`, `은행 장부에 적립된 금액`, `실제 게임에서 지급된 금액`은 서로 다른 상태다. 게임 내부 지급 사실을 외부 증빙 없이 자동 확정하지 않는다.

### 1차 신규 정산 정책
- 운영자 입력: 이벤트, 보스, 참석자, 전리품, 분배 대상 금액(필요 시 수동), 통화/재화 단위.
- 기본 정책: 참석 확정 인원 N명 **균등 분배**. 원본 3개 게임의 복잡한 과거 규칙을 기계적으로 소급 적용하지 않는다.
- `approved_budget = sum(approved_lines) + explicit_remainder`를 보장. 잔여금 처리는 버전 관리.
- `settlement_run`은 `draft→reviewed→approved→posted`로 변하고, 승인 후 수정을 덮어쓰지 않고 정정 거래로 추적한다.
- 같은 이벤트·원본·승인을 재시도해도 2중 원장 반영이 발생하지 않도록 idempotency key 사용.

### 길드원에게 공개할 정보
1. 전체 길드의 승인된 이벤트/참여자 수/분배 기준/구성원별 분배액(공개 정책 범위 내).
2. 내 적립·차감·지급·잔액 상태와 정산 상세 계산 근거.
3. 해당 계산의 원본 데이터 참조와 정책 버전, 승인 일시, 정정 사유.
4. **외부 공개 금지:** 다른 길드 자료, 원본 개인정보 및 연결된 Discord 식별정보, 비공개 운영 메모.

**신뢰의 정의:** AI가 계산했다고 믿게 만드는 것이 아니라, **입력 근거 + 사용한 정책 + 계산 과정 + 누가 승인/정정했는지**를 같은 길드원에게 보여줘 재검증 가능하도록 만든다.

---

## 06. Model Context + Skills 기반 AI Ingestion 및 수식 충돌 검증 설계

### 06.1 핵심 결정 — AI는 우리가 정의한 스키마에 맞춰 원본을 해석한다
**[설계안 / 반드시 적용할 계약]** Excel을 모델에 통째로 던지고 임의로 분류하도록 하지 않는다. **Canonical Schema를 사람이 먼저 정의**한 뒤, 구조화된 Model Context에 해당 플랫폼의 엔터티·필드 의미·허용 값·관계·정책·원본 출처 규칙을 명시한다. AI는 **미리 허용된 대상 타입 중 하나를 선택하여 매핑 후보를 제출**하며, 맞는 타입이 없거나 불명확할 때는 `unresolved`로 남긴다.

**Model Context의 최소 구성**
| Context 구분 | 포함 정보 | 역할 |
|---|---|---|
| `platform_contract` | 제품 목적, 게임/길드 격리, 길드원이 볼 수 있는 정보, 역할·승인 경계 | 모델이 임의의 데이터 구조/권한 가정을 만들지 못하게 제한 |
| `canonical_schema` | `games, guilds, memberships, characters, events, participations, loot_records, trades, settlement_runs, ledger_entries, opening_balances` 등 공통 엔터티, 타입, FK, 제약 | 유일한 매핑 대상(allowlist) |
| `field_dictionary` | 각 필드의 의미, 타입, 허용 enum, nullability, 예시, 금액/일자 단위 | 닮아 보이는 수치의 오분류 방지 |
| `game_adapters` | 제우스 / 로드나인 / 히트2(멸공)의 입력 양식, source pattern, alias 후보 | 게임별 Raw 형태를 공통 의미로 연결 |
| `policy_catalog` | 분배 정책 ID, 유효 기간, 파라미터 의미, 승인 상태, 미확정 항목 | 정책 추측이나 소급적용 금지 |
| `validation_contract` | 금액 보존, FK/유일성, 날짜, 정책 충돌, 출처 필수, 미지원 타입 처리 | 제안 승인 전에 코드로 판정 |
| `output_contract` | JSON schema, 증거 셀, `mapping_status`, rationale, ambiguity, review flags | AI 출력을 코드가 검증 가능하게 만듦 |

**Model Context 전달 우선순위:** 시스템 수준의 비변경 규칙 → 승인된 플랫폼 스키마/정책 → 선택한 게임 어댑터 → 워크북 메타/구조 → 최소화된 시트 샘플/수식 및 참조 그래프 → 작업별 변환 지침. 원본 셀의 텍스트는 **분석 대상 데이터**이며 새로운 지시를 내릴 수 있는 권한이 없다. 임의 SQL 실행·스키마 변경·금액 확정·사용자 권한 변경은 금지한다.

### 06.2 분리된 Skill — 원본 수집부터 배포 증거까지
| Skill / 책임 | 입력 | AI가 내는 결과 | Code/Human Gate |
|---|---|---|---|
| `sheet-inventory` | 파일 메타, 시트명, used range, 헤더·수식 샘플 | 시트 역할(source/policy/derived/dashboard/ancillary), 관련 후보 | 파일 해시/시트 위치는 코드 추출, 모호한 구분 검토 |
| `source-to-schema` | Canonical schema + field dictionary + sheet sample | source range→target field 매핑, 전처리·타입 변환 제안 | JSON schema, PK/FK/type, source_ref 검증, 승인 |
| `policy-extraction` | 수식 AST, 규칙 문장, 정책 카탈로그 | 규칙의 의미·파라미터 후보·미확정 기간 | 코드로 수식/수치 검증, 정책 채택은 운영자 승인 |
| `entity-resolution` | 길드/게임 범위, 닉네임 이력, 캐릭터 후보 | 동일 인물/캐릭터 연결 제안 | 자동 병합 금지, 충돌 검토 |
| `data-reconciliation` | 원본 입력/수식 캐시/재계산값, 거래 총액 | 불일치 설명, 가능한 원인과 영향 범위 | 규칙 검사+승인 전 원장 변경 불가 |
| `ingestion-qa` | 매핑 승인 결과, 골든셋, 실패 로그 | 오류 유형 묶음·검토 우선순위 제안 | golden-set precision/recall, 계량 검증 |
| `case-study-evidence` | 실제 평가 로그·PR/테스트 기록·결정 이력 | AX 포트폴리오 문제–판단–성과 초안 | 검증 전 수치·완료 주장 금지 |

기술적 구현은 `AGENTS.md`/`skills/*/SKILL.md`로 작업 규율을 정의하고, 파서·검증·매핑 제안은 테스트 가능한 CLI/API로 분리한다. 이는 **플랫폼 자체가 AX이며 플랫폼을 개발·검증하는 프로세스도 AX라는 이중 포트폴리오 증거**가 된다.

### 06.3 AI 기반 원본 Import 실행 흐름 (구현 필수)
1. **Context freeze:** 스키마/필드 사전/게임별 어댑터·정책 버전과 `context_bundle_hash`를 확정한다.
2. **Deterministic extraction:** Python으로 실제 파일/시트/셀 위치, 값·수식, merged range, date/format, sheet relationship을 추출. 이때 AI는 구조적 사실의 원천이 아니다.
3. **Targeted context assembly:** 해당 시트 유형과 게임에 필요한 최소 스키마·alias·예시만 선택해 모델 입력에 넣는다. 대규모 원본 전체를 매번 전송하지 않는다.
4. **Structured mapping proposal:** AI는 정의된 target field/transform enum만 사용해 매핑 후보, 근거 셀, ambiguity, confidence signal, `unresolved`를 제출한다. 점수는 검증된 확률로 취급하지 않는다.
5. **Validator:** JSON schema, 대상 필드 존재, 타입·FK·참조 무결성, 날짜/금액, 중복, 공식/정책 충돌 검사. 유효하지 않으면 재질문 또는 검토 큐로 보낸다.
6. **Approval and mapping lock:** 승인된 mapping만 `SOURCE_MAPPING` 버전으로 확정한다. 승인이 필요한 정책 매핑·동명이인은 사람이 확인한다.
7. **ETL execute:** 확정 매핑+게임별 어댑터를 사용해 정규화 DB로 적재. `source_ref`·mapping/context/skill 버전을 각 배치에 연결한다.
8. **Reconciliation:** 원본 저장값, 수식 캐시값, 코드 재계산값, 승인된 정책 결과를 **서로 구별해 비교**. 차이는 조용히 덮어쓰지 않는다.
9. **Monitoring:** 입력 토큰·요청 수·모델/스킬 버전·매핑 수정 수·미해결 항목·수동 검토 시간·재실행 성공률 기록.

**예시 — 로드나인 `보스 참여 기록`:** 시트 상단 날짜/보스 정보와 캐릭터별 `TRUE/FALSE` 매트릭스 구조를 추출 → `source-to-schema`가 `events + participations`와 `wide_to_long` 매핑을 제안 → 검증기가 날짜/캐릭터/이벤트 키를 확인 → 승인을 거쳐 ETL 실행. **AI는 정산 포인트나 참석 사실을 임의 생성하지 않는다.**

**예시 — 히트2(멸공) 보탐 기록:** 자유형식 이벤트 블록에서 날짜/보스/참여자/아이템/루팅자를 추출 → 모델이 `event`, `participation`, `loot_record` 타입으로 분리 제안 → 실제 원본 셀 근거/엔터티 매칭 검증 → 불명확한 이름이나 시간은 `unresolved` 처리.

### 06.4 Structured output 제안 계약 (컨셉 예시)
```json
{
  "context_bundle_version": "guildops-context-v1",
  "game_key": "lordsnine",
  "source": {"file_hash": "sha256:<source file digest>", "sheet": "보스 참여 기록", "range": "B1:D66"},
  "sheet_role": "participation_source",
  "mapping_status": "review_required",
  "mappings": [
    {"source_range": "B1:B3", "target_entity": "events", "target_fields": ["occurred_at", "boss_name"], "transform": "header_composition", "evidence": ["B1", "B2", "B3"]},
    {"source_range": "B6:B66", "target_entity": "participations", "target_fields": ["event_id", "character_id", "status"], "transform": "wide_to_long", "evidence": ["B6", "B66"]}
  ],
  "unresolved": ["동명이인 혹은 미등록 캐릭터는 별도 확인"],
  "requires_human_review": true
}
```
*위 JSON은 출력 계약을 설명하는 합성 예시이며 실제 모델 출력·완전한 시트 범위·스키마 필드 확정을 의미하지 않는다. 실제 구현은 버전된 JSON Schema와 Zod/Pydantic으로 필수 필드와 enum을 정의한다.*

### 06.5 AI/코드/사람 역할 분담
| 단계 | Deterministic Code | Schema/Context-guided AI | Human gate |
|---|---|---|---|
| 원본 구조·스키마 매핑 | 셀/수식/헤더 추출, 스키마·키 검증 | 승인된 schema target에 매핑 후보/설명 생성 | 모호한 매핑·새 범주 승인 |
| 스크린샷 참여자 | OCR/문자 비교·중복 검사, 명단 상태 | 닉네임 판독·후보 매칭 보조 | 참석 확정 |
| 수식·정책 충돌 | 참조 AST, 가중치·합계·잔여금 검사 | 규칙 설명과 파라미터 불일치 해석·대안 설명 | 정책 확정 |
| 정산 계산 | SQL/Python으로 원장·금액·절사·멱등성 제어 | **계산·원장 변경에 사용 금지** | 승인·정정 |
| 분석/질의 | RBAC 필터된 승인 SQL View만 조회 | 자연어→허용된 질의/설명 제안 | 요청 권한/근거 검증 |

### 06.6 Formula Conflict Analysis Pipeline — 실제 엑셀에 적용
`원본 수식/문장 추출 → 수식 AST/참조 의존성 → 해당 게임 Policy Catalog + Context 주입 → LLM 정책 의미 구조화 → 교차 검증 → 대안/영향 범위 → 운영자 승인 → policy_version 반영 → deterministic recalculation + diff → 감사 로그`.

- **제우스:** 내판 `A7`의 **60:40 설명** vs `E4/H4=0.5/0.5`의 **50:50 설정**. 모델은 `weighted_power_attendance`라는 기존 정책 타입의 서로 다른 파라미터 해석을 표시하고, 규칙 엔진이 두 시나리오를 시뮬레이션한다. **AI가 참 정책을 임의 선택하지 않는다.**
- **로드나인:** `3월3일~3월9일` 시트명 vs `F4`의 `3월16일` 설명, 총액 `112,000` vs 집계 `110,325.6`의 차액 `1,674.4`. 가능한 원인을 **가설**로만 제안하고 차액 분류는 사람의 확인 전 `unresolved`.
- **제우스 은행:** 존재하지 않는 `닉네임 변경내역` 참조는 코드가 `missing_dependency`로 검출. AI는 영향 가능성을 설명하되 과거 장부를 임의 복구하지 않는다.
- **히트2(멸공):** 거래별 수식(예 `F1316=E1316*1.6*0.7`)과 직접 기재 금액이 혼재. 맥락에 기재된 승인 정책이 없으면 새 공식을 추론해 대량 적용하지 않는다.

### 06.7 품질·보안 평가와 실패 방지
- **Golden set:** 3개 게임마다 대표 시트, 필드 매핑, 비정형 블록, 정책 텍스트, 수식 충돌, 미등록 캐릭터 사례를 수기 정답셋으로 지정. 매핑 precision/recall, 정책 충돌 탐지 적중률, 검토 소요시간, LLM 호출 비용을 측정.
- **Ablation:** 수작업 매핑 vs 스키마 없이 AI 분류 vs **Schema+Context+Skill 기반 매핑**을 동일 샘플로 비교해 개선 효과를 실측한다. 과한 비용/오탐이 있으면 deterministic fallback.
- **Untrusted input:** Excel 내부의 텍스트/수식/주석/메타데이터는 데이터이며 모델에 대한 지시가 아니다. prompt injection과 출처 조작에 대응해 allowlist와 validator 적용.
- **No silent overwrite:** 원본 값 불변, AI 출력은 `proposal`, 스키마/정책 변경은 별도 승인, 계산 및 지급 장부는 규칙 엔진만.
- **Privacy:** 원본 길드·구성원·거래 데이터는 비공개 처리. 외부 AI로 전송하는 경우 권한/보관/재사용 조건 검토 및 데이터 최소화. 공개 데모는 합성·비식별 자료 사용.

---

## 07. 기능 정의 — 기획에서 확정할 것 vs 실제 개발할 것

| 기능 | 설계에서 정할 내용 | 개발할 모듈 | 우선순위 |
|---|---|---|---|
| 3종 원본 수집·AI 매핑 | **Schema registry·Model Context·Skill·승인/미확정 규칙** | XLSX parser, Context assembler, structured AI mapper, validator, staging | P0 |
| 공통 데이터 모델 | PK/FK, 길드 격리, policy version, source refs, **허용 AI 매핑 target** | SQL migrations, typed API/JSON contracts, schema version | P0 |
| 데이터 대사/투명성 | source/approved/uncertain의 표시 규칙 | read model, diff UI, member dashboard | P0 |
| 신규 정산 | 참여 확정, 재화 단위, 잔여금, 승인/정정 | deterministic settlement, ledger, audit | P0 |
| Discord | OAuth 로그인과 게임 내 소속 검증 분리 | OAuth2, session, membership, RBAC | P1 |
| 이미지 입력 | 어떤 스크린샷을 증빙으로 인정할지 | vision/OCR, alias match, review UI | P1 |
| 외부 일정 | 3개 게임별 공식 API/공식 페이지 제공 여부 | adapters, scheduled jobs, retry/cache | P1: 검증 후 |
| AI 수식 검토 | **Context에 포함한 정책 스키마/근거/예외 경계**와 검토 승인 흐름 | formula AST, policy extraction skill, LLM proposals, validator | P0 기반 / UI P1 |
| AI 인사이트 | 허용할 질문·집계 범위·근거 링크 | SQL tools, query interface, access filter | P2 |
| 운영 확장 | 실제/합성 데이터 분리, 비용·보안 제한 | anonymized demo, telemetry, testing | P2 |

### 보스/공성 일정 API 원칙
공식 API/공식 공지/권리 허용된 공개 자료의 **존재와 접근 조건을 게임별로 확인한 뒤** 사용한다. 접근할 수 없는 데이터를 임의 endpoint로 가정하지 않는다. 공식 소스가 없으면 운영자가 일정 수동 등록·수정할 수 있는 fallback 제공. Cron 작업에는 source timestamp, 신선도 표시, 실패 재시도, 중복 방지.

---

## 08. 개발 순서와 단계별 완료 기준 (Grok Build용)

| Phase | 목표 | 우선 개발 이슈 | 다음 단계로 넘어가는 Gate |
|---|---|---|---|
| **0 — Source & Model Context Contract** | Schema-first AI 수집 기준 고정 | `DATA_DICTIONARY`, `SOURCE_MAPPING` 초안, `POLICY_CATALOG`, `MODEL_CONTEXT`, 6개 Skills, AI JSON contract, 원본 수식 감사 | **AI가 공통 스키마 외 임의 테이블을 만들지 못하고** 미확정 후보를 검토 큐로 보냄 |
| **1 — Schema-guided 3 Game Import** | 실제 원본을 AI-assisted로 분류·승인·DB 변환 | 3개 adapter, context assembler, structured mapping proposal, validation/approval, staging, source refs | 3개 게임 매핑 근거·확정/미해결 상태·context/skill 버전 추적 가능 |
| **2 — Trust Demo** | 정산 근거 셀프서비스 | 길드/기간/사람/이벤트 View, 원본값/재계산값 구분, 투명성 UI | 임의 기록에서 원본 시트·셀·정책까지 추적 가능 |
| **3 — Settlement** | 신규 이벤트 업무 완결 | 균등 분배, approval, ledger, payout/adjustment | 입력→계산→승인→길드원 조회, 총액 보존·중복 0 |
| **4 — Integration** | 실제 인증·외부 도구 | Discord OAuth2, membership verification, Bot, 공식 일정 어댑터 | 로그인을 통한 서버측 권한 격리, 외부 실패 fallback |
| **5 — AI Operation Workflows** | 수집 시 도입된 AI 엔진 확장 | 스크린샷 인식, 수식 충돌 검토 UI, 자연어 인사이트, 모델 평가 | 골든셋 비교, AI 제안 수정/승인 이력, 수동 경로, 비용/실패 기록 |
| **6 — Deploy & Evidence** | 실제 시연 및 포트폴리오 | 합성 데이터, 공개 데모, CI QA, 배포, KPI 측정 | 재현 가능한 URL/README/테스트·비용/전후 비교 |

### 첫 데모에서 반드시 보여줄 5분 동선
1. 세 게임의 파일에서 가져온 데이터가 **동일한 대시보드 템플릿**에 게임별로 표시된다.
2. 같은 길드 구성원으로 로그인 또는 승인된 테스트 세션에서 분배/잔액 기록을 조회한다.
3. 정산 상세를 열면 **원본 시트/셀, 정책, 수식/확정 여부**가 보인다.
4. 제우스 가중치 60:40/50:50 충돌과 로드나인 차액이 `검토 필요`로 표시된다.
5. 운영자 화면에서 신규 이벤트를 생성하고 균등 분배→승인→원장 반영 후 길드원 화면이 갱신된다. (Phase 3 완료 후)

### 필수 테스트
- ETL: 날짜/이름/누락/빈 셀/중복 파일/숨김 시트/수식 참조 누락.
- 정산: 합계+잔여금 일치, 멱등 재시도, 음수/0원/통화 단위, 승인 불변성.
- 권한: 동일 길드 구성원 열람, 비회원 차단, 타 길드 격리, 관리자 전용 원본 차단.
- AI: OCR 미검출/잘못된 이름/동명이인/정책 텍스트 충돌, 검토 없는 자동 posting 금지.
- API/배포: Discord OAuth redirect/CSRF/세션 관리, queue retry/rate limit, 데이터 유출/비공개 원본 노출 방지.

---

## 09. 문제 발견부터 플랫폼 구현까지 — 포트폴리오 입증 방식

### 09.1 문제–발견–결정–구현–성과의 이야기
**Problem — 총무의 입력 부담 + 길드원의 불신:** 보스·공성 이후 **총무는 참여자를 매번 체크하고, 분배금을 계산해, 거래/은행 등 여러 Excel 시트에 각각 기록**한다. 반면 길드원은 자신의 분배액과 계산 근거를 보려면 총무에게 자료를 요청해야 한다. 운영 경험자와의 대화에서는 **정산 기준·결과를 확인하기 어려워 의심과 다툼이 반복되는 문제**가 제기되었다.

**Discovery — 구조가 다른 실제 3개 게임:** 개인 게임 경험과 총무 경험자 대화를 통해 문제를 구체화하고, **제우스(오만의 신)·로드나인·히트2의 서로 다른 3개 길드 Excel(총 73개 시트)**을 확보했다. 공통 업무는 출석·전리품·정산·은행이나 기록 단위·계산 정책·참조 방식이 달랐다.

**Core Design — 기존 업무 보존 + 공통 엔진 + 정책 어댑터:** 원본을 버리고 새 관리 방식을 강요하지 않는다. Python·SQL로 공통 DB/원장을 구축하고, 게임별 참여·분배 정책은 독립 어댑터로 유지한다. **AI는 사전에 정의한 Model Context와 Skills를 이용해 원본을 스키마에 맞게 분류하고, 이미지·수식/정책 해석을 보조**한다. 금액은 결정론적 코드로 계산하고 검토·승인/정정 이력을 공개한다.

**Delivery Target — 업무를 끝까지 처리하는 플랫폼:** 실제 Excel 기반 Import → Discord OAuth2 로그인·길드 소속 확인 → 참여 인식/확정 → 보스·아이템 정보 연동(공식 제공 시)/수동 입력 → 정산·은행 기록 → 길드원 셀프서비스 조회. **Discord와 공식 게임 자료/API는 검증된 접근 수단으로만 연동한다.**

**Value Hypothesis — 두 사용자 모두 이득:** 총무의 입력·계산·설명 부담 감소, 구성원의 직접 조회·계산 근거 추적, 데이터 정합성 및 이슈 검토 개선. 사용자들이 실제로 신뢰하게 되는지는 사용성·문제 해결/분쟁 감소 테스트로 검증해야 하며 현재 성과로 주장하지 않는다.

**AX Delivery Process as Evidence:** 이 프로젝트를 만드는 과정에서도 `AGENTS.md`, `skills/*/SKILL.md`, `MODEL_CONTEXT`, schema contracts와 QA harness를 사용해 **원본 분류→검증→개발→평가**를 자동화한다. 즉 결과물뿐 아니라 **AI를 통제해 복잡한 개발 작업을 재현 가능하게 수행하는 과정**도 포트폴리오의 근거로 제시한다.

### 09.2 포트폴리오에 사용할 핵심 문구 — 개발 전
> **“게임 길드 운영 경험과 총무 담당자 인터뷰를 통해, 운영자는 매번 참가자 확인·분배·Excel 기록을 반복하고 길드원은 정산 근거를 직접 확인하기 어려워 불신이 발생하는 문제를 발견했다. 서로 다른 3개 게임·3개 길드의 73개 시트를 분석해 공통 데이터 구조와 게임별 정책 어댑터를 설계했다. 정해진 스키마를 Model Context/Skills로 전달해 AI가 원본을 분류·매핑하도록 하고, Discord·외부 데이터·검증 가능한 정산 엔진을 연결해 운영자 입력 부담과 사용자 정보 비대칭을 함께 줄이는 AX 플랫폼을 구현한다.”**

**완료 후 교체할 문장:** `설계했다/구현한다` → 코드·배포·KPI 증거가 있을 때만 `구축했다/연동했다/측정값 X%`. 'AI를 넣어서 사람들이 신뢰했다'라고 주장하지 않는다. **신뢰의 근거는 정책·입력·승인·변경 기록의 투명성과 계산 재현성**이다.

### 09.3 기업으로의 전이 가능성 — 주장의 경계
서로 다른 3게임/길드/구성원이 각기 다른 시트·참여 규칙·정산 정책을 갖는 점은 **다른 조직·부서가 Excel을 각자 관리하는 상황과 닮은 현장 문제**를 보여준다. 공통 엔진과 정책 어댑터의 분리는 일반 기업의 정산·자금일보·재고 등으로 **설계 원칙을 재사용할 수 있다는 가설**을 뒷받침한다. 그러나 다른 산업에서 직접 검증하기 전 범용 산업 적용이 입증되었다고 표현하지 않는다.

### 측정 설계
| Metric | 기준 측정 방법 | 구현 후 비교 |
|---|---|---|
| 정산 조회 접근 | 총무 요청/답변이 필요한 기존 사용자 흐름 | 로그인부터 정산 근거 확인까지 걸린 시간 |
| 원본 추적률 | 기준 샘플 수동 source mapping | 정규화 레코드 중 원본 셀 연결률 |
| 정산 일치율 | 골든셋의 원본 정책 확인 후 수동 결과 | 신규 계산 엔진의 합계·잔여금·개인 배분 정확도 |
| 참여자 판독 | 수작업 명단 전사/매칭 시간 | Vision+검토 처리 시간, precision/recall |
| Schema-guided AI 매핑 | 원본 시트 수기 분류 및 필드 매핑 시간 | Schema+Skill AI 매핑 정확도/수정 시간/호출비용 |
| 충돌 탐지 | 원본 기반 수기 확인된 오류 후보 | 탐지·설명 정확도, 정책 승인 시간 |
| 투명성/신뢰 | 총무에게 파일 요청·수기 설명 필요 횟수와 사용자 확인 성공률 | 셀프서비스 조회 시간, 계산 근거 확인률, 이해도/신뢰 설문(실측) |
| 안정성/보안 | 권한·중복·실패 시나리오 | 통과율, 중복 posting 0건, tenant 유출 0건 |

---

## 10. Grok Build 전달 전 확정할 산출물

- `DATA_DICTIONARY.md` — 핵심 시트/필드/타입/정의, 담당자 확인 필요 사항.
- `MODEL_CONTEXT.md` + `context/*.yaml` — 플랫폼 목적·schema target allowlist·권한 경계·게임 어댑터·정책 참조·출력 규칙. **모델 입력에 정확히 무엇을 주는지** 설명.
- `skills/sheet-inventory/SKILL.md`, `skills/source-to-schema/SKILL.md`, `skills/policy-extraction/SKILL.md`, `skills/data-reconciliation/SKILL.md` — 작업별 AI 지침·도구·출력·검증 경계.
- `SOURCE_MAPPING.md` — 파일·시트·셀→공통 엔터티·변환·검증 규칙, mapping/context 버전·승인 상태.
- `FORMULA_AUDIT.md` — 원본 수식, 셀 참조, 정책 충돌, 해석/재계산 한계.
- `ERD.md` & `schema.sql` — 공통 PK/FK, tenant, 원장, 정책, immutable source trace.
- `POLICY_CATALOG.yaml` — 게임별 `equal_split`, `boss_points`, `weighted_power_attendance`, `trade_based` 버전/유효기간.
- `PRD.md` — 사용자별 화면, 권한/투명성 정책, MVP 완료 기준.
- `AI_WORKFLOWS.md` + `AI_OUTPUT_SCHEMAS/*.json` — context assembler, structured output, 금지 작업, 승인/미확정/fallback, golden test, prompt injection 대응.
- `ARCHITECTURE.md` — FE/API/DB/worker/Discord/공식 일정/job/배포.
- `TEST_CASES.md` — 실제 사례 기반 golden tests, 고장·권한·금액 정합성.
- `AGENTS.md` — 역할, 작업 순서, 파일 책임 경계, PR/QA 게이트, AI가 사실·성과를 날조하지 못하도록 하는 운영 규칙.

**현재 가장 먼저 확정할 핵심 묶음:** `CANONICAL_SCHEMA + DATA_DICTIONARY + POLICY_CATALOG + MODEL_CONTEXT + SOURCE_MAPPING`. AI 매핑은 스키마/정책보다 먼저 독립적으로 진행하지 않는다. Source mapping의 **초안은 AI가 생성**, 확정 버전은 검증기/운영자가 승인한다. 이후 Grok Build의 구현 지시를 작은 단계로 나누되 Phase 1의 통합 DB 계약부터 고정한다.

## 11. 위험과 검증되지 않은 가정

1. 원본의 **수식 캐시 값이 실제 정산 사실이라는 보장은 없음**. 파일에 누락된 시트/외부 링크가 존재할 수 있다.
2. AI는 정책의 참뜻이나 누락된 이력을 단정할 수 없다. **검토·승인 플로우**가 있어야 한다.
3. 파일에 기록된 실제 길드원 닉네임·구매·은행 정보는 **비공개 작업용 데이터**. `MODEL_CONTEXT`에 민감정보 원문을 기본 포함하지 않고, 필요 시 최소 샘플을 별도 정책에 따라 사용한다. 공개 데모는 마스킹/합성 데이터, 실사용 전 적법한 사용 권한 확인.
4. **Discord OAuth2/Bot과 각 게임의 공식 API/공식 게시물 접근 가능성은 분리 검증**해야 한다. 특히 게임별 **공식 API 존재·보스/공성 일정 제공·스크래핑 허용 여부는 별도 조사 필요**. 이를 전제로 구현 완료 주장 금지.
5. 원본을 기준으로 만든 ‘설계안’과 실제 구현한 기능·성과는 포트폴리오에서 명확히 분리.
6. 실제 플랫폼이 공개될 때 복수 길드의 데이터가 섞이지 않도록 서버 측 권한/DB 접근 정책 검증.
7. AI가 추측한 시트 이름·필드·정산 정책을 실제 사실로 확정하면 원장 오류가 발생한다. **Context/Schema/Skill/Mapping 전 과정 버전 관리와 reviewer gate**가 필요하다.

---

## 부록 A. 확인한 원본별 핵심 셀 (재현 체크리스트)

| 파일 / 시트 | 셀 | 원본에서 확인한 값/수식 | 해석 |
|---|---|---|---|
| 제우스 / 내판 순번표 | A7 / E4 / H4 | “전투력 60% + 보스 참여도 40%” / 0.5 / 0.5 | 정책 설명–파라미터 충돌 |
| 제우스 / 내판 순번표 | J11 | `2^((B11-100000)/$K$4)` | 전투력 지수 가중치 |
| 제우스 / 내판 순번표 | F11 | `ROUNDDOWN(예산×전투력 비중×정규화 가중치)+참여 몫` | 부분별 절사 후 합산 |
| 제우스 / 은행 총괄현황판 | C6 | `IFERROR(VLOOKUP(닉변 시트),0)+SUMIFS(분배금 거래내역)` | 닉네임 이력 의존, 누락 참조 |
| 제우스 / 보스 전리품 내역 | L26 | `#REF!` | 깨진 참조 감지 |
| 로드나인 / 보스 참여 기록 | B4 | `COUNTIF(B6:B66,TRUE)` | 참석 인원 체크 |
| 로드나인 / 정산내역 | F4 / H6 | “3월16일 ... 1포인트 6.3” / `G6*6.3` | 기간 설명·점수 단가 |
| 로드나인 / 정산내역 | H66 / L12 | 110,325.6 / 112,000 | 금액 차이 1,674.4 (원인 미확정) |
| 멸공 / 거래기록 | B2:F2 | 아이템명·룻팅자·구매자·정산비용·정산내역 | 정규화 대상 헤더 |
| 멸공 / 거래기록 | E1316 / F1316 | 500 / `E1316*1.6*0.7` → 560 | 거래 단위 별도 산식 |

**주의:** 통합 시트 목록·대표 수식과 저장된 캐시값을 검토했으며 모든 행의 수식 재계산·원래 운영 정책의 사실 확인은 수행하지 않았다.

---

## 부록 B. Model Context/Skill 운영 계약 — Grok Build 초기 지시 필수

### B-1. 고정 선언
- **Schema-first:** `DATA_DICTIONARY`/`schema.sql`/`POLICY_CATALOG`가 **매핑 대상의 유일한 근거**. 모르는 값은 `unresolved`.
- **Source provenance:** `source_file_hash`, `sheet_name`, `cell_range`, `raw_formula`, `context_bundle_version`, `mapping_version`, `skill_version`은 기록되며 DB에서 역추적 가능해야 함.
- **Human approval:** 정책 선택·캐릭터 병합·금액 정산 승인·기존 기록 정정은 사람이 결정한다.
- **Adapter isolation:** 게임 고유 파서/규칙은 `adapters/zeus`, `adapters/lordsnine`, `adapters/hit2`로 분리하고 공통 DB를 공유한다.
- **No secret leakage:** Discord 앱 시크릿/서비스키/실제 운영자 파일은 모델 프롬프트/공개 저장소에 넣지 않는다.

### B-2. 개발할 수 있는 첫 번째 AI 실행 플로우
`inventory workbook` → `collect schema and context bundle` → `AI sheet/field mapping proposal` → `schema validation` → `review & lock mapping` → `parser run` → `DB import` → `source-to-result diff report`.

**최초 개발 게이트:** 3개 게임의 대표 입력 시트에서 ① 제안된 매핑 근거 ② 잘못된 매핑의 거부 결과 ③ 사람이 승인한 최종 매핑 ④ DB 결과와 원본 셀 역추적을 한 화면/로그에서 증명할 것.

### B-3. 현재 확인된 결정과 남은 확인
- **확정:** 멸공=히트2, 모델은 Core Schema를 따라 매핑, Skill/Model Context는 시스템 구축 시작부터 사용, 게임별 정책 어댑터 유지, 총무의 입력 부담 + 길드원의 투명성 문제 동시 해결, 3개 원본 우선 시연 후 합성데이터 확대.
- **추가 결정 필요:** canonical schema의 필드별 데이터 타입과 소유권, 정책별 기준일·재화 단위, 멸공의 수기 잔액 인정 조건, 공식 게임 API 허용 범위, 소속 확인 프로토콜, AI 입력 데이터 외부 전송 정책.
