# 기능 UX 레퍼런스 · 폰트·버튼·박스 (2026-11-28)

상태: 조사 메모. 구현 결정이 아니다. 제품 고유 토큰(`token-map.md`)은 유지하고, 아래는 **무엇을 어떻게 보여 주는지**의 기준으로만 쓴다. 이전 판의 Linear 항목은 제품 기능과 UX 공통점이 없어 뺐다.

## 1. 우리 화면이 하는 일 (비교 기준)

- 총무가 금액·입력을 만들고, 다른 사람이 승인한다. 작성자와 승인자는 달라야 한다.
- 구성원은 자기 잔액·내역·분배 결과를 본다. 잔액은 내 것만 보이고, 길드 전체 집계는 권한에 따라 다르다.
- 입찰(봉인, 최대값 입찰, 공개 추첨)과 아이템 예약·잠금.
- 시트(엑셀) 넣기: 탭별 매핑, 오류 행, 적용 여부.
- 출금 요청 → 총무 처리 → 사후 확인.

## 2. 기능 대응 레퍼런스

| 우리 화면 | 공통 UX | 레퍼런스 | 가져올 것 | 가져오지 않을 것 |
|---|---|---|---|---|
| 은행관리·개인 은행 | 총무가 관리하는 공동 통장, 구성원은 입금·내역만 봄 | [카카오뱅크 모임통장 (카드고릴라 비교)](https://www.card-gorilla.com/contents/detail/2549), [토스뱅크 모임통장](https://www.tossbank.com/articles/group-bank-account) | 총무 권한과 구성원 권한 분리, 공동명의자로 운영진 나누기 | 자동이체·은행 계좌 연결 흐름 |
| 미납·납부 현황 | 납부자와 미납자를 한 목록에서 구분, 미납자에게 알림 | [토스뱅크 모임통장 혜택](https://www.tossbank.com/articles/22067), [KB 총무서비스 설명 (카드고릴라)](https://www.card-gorilla.com/contents/detail/2549) | "낸 사람 / 아직 안 낸 사람"을 상태 글자와 도형으로 함께 표시 | 알림 발송 (우리는 메시지 발송 없음) |
| 구성원 개인 잔액·정산 | 사람별 누적 잔액, 정산은 한 번에 한 사람 | [Splitwise 정산 흐름 (설계 자료)](https://algomaster.io/learn/lld/design-splitwise), [Splitwise 리디자인 사례](https://contra.com/community/6x7VNmG6-revolutionize-expense-management-with-splitwise-redesign) | 내 잔액을 맨 위 한 숫자로, 아래에 내역. 정산 대상은 "누가 누구에게"로 씀 | 그룹 간 자동 상계(우리 규칙에 없음). "모두 정산" 버튼 |
| 승인 (반영 대기·반려) | 작성자 ≠ 승인자 강제, 반려는 제출자에게 돌아감, 승인 이력 보임 | [Ramp 승인 흐름](https://ramp.com/blog/how-to-automate-your-expense-approval-process), [Expensify 승인·반려](https://help.expensify.com/articles/new-expensify/reports-and-expenses/Approve-Expenses) | 본인 초안은 승인 버튼을 숨기고 이유를 한 줄로 설명. 반려와 "다른 사람에게 넘기기"를 따로 둠 | 자동 승인, 다단계 규칙 |
| 입찰 (최대값·공개) | 최대값을 적으면 2등보다 한 단위 위까지만 낸다 | [eBay 자동 입찰 설명](https://www.ebay.com/help/buying/auctions-bidding/automatic-bidding?id=4014) | 입찰 칸을 "최솟값·최댓값" 두 칸으로 보이는 방식, 마감 전 남의 입찰 숨김 문구 | eBay 시간 연장 규칙은 우리 규칙과 다르므로 그대로 쓰지 않음 |
| 아이템 예약·잠금 | 정해진 개수만 고르고, 총무가 잠그면 바꿀 수 없음 | [softres.it 소프트 예약 설명 (method.gg)](https://www.method.gg/wow-classic/how-to-use-softres-it-for-your-raids-in-wow-classic-soft-reserve-hard-reserve-explained) | "예약 완료"와 "잠김" 상태를 글자로 분명히 구분. 총무만 잠금 버튼 | 게임 애드온 연동 |
| 시트 넣기 (매핑·오류 행) | 파일 → 탭 목록 → 자리 확인 → 넣기 단계, 오류 행은 칸 단위로 보임 | [Flatfile 매핑 문서](https://support.flatfile.com/articles/8569925090-mapping-data), [OneSchema 오류 행 검토 (R11 레포 기록)](https://www.oneschema.co) | 원본 칸과 목표 칸을 나란히, 오류 행은 목록으로 따로 | 자동 매핑 추측 |

## 3. 버튼 (토스 TDS, 좋은 레퍼런스로 확인됨)

출처: [TDS Button (모바일)](https://tossmini-docs.toss.im/tds-mobile/components/button/), [TDS v2 마이그레이션](https://tossmini-docs.toss.im/tds-mobile/migration/v2/)

- `color`: primary(기본), danger, light, dark. `variant`: `fill`(채도 높음, 주요 액션), `weak`(보조).
- 원칙: **한 화면에서 `fill`은 주요 액션 하나.** 이건 우리 규칙(한 화면 CTA 한 종류)과 같다.
- 공개 페이지에 정확한 primary hex는 없다. 제3자 `#3182F6`은 토스 데스크톱·결제 맥락이라 모바일 값으로 확정하지 않는다.
- 우리 현재값 `--cta #46678F`는 `fill`의 역할을 맡는다. 토스처럼 더 밝은 파랑으로 바꿀지는 캡처 비교 뒤에 정한다.

## 4. 폰트 (이전 판 내용 유지)

- Pretendard는 SIL OFL 1.1, 상업 사용 가능. [공식 README](https://cdn.jsdelivr.net/npm/pretendard@1.3.9/docs/en/README.md), [cdnjs 1.3.8 가변](https://cdnjs.cloudflare.com/ajax/libs/pretendard/1.3.8/variable/pretendardvariable.css). 가변 family 이름은 `Pretendard Variable`.
- **현재 문제:** `app/globals.css`의 `font` 스택에 Pretendard가 있지만 `@font-face`·CDN 로드가 없어서 맥에서는 Apple SD Gothic Neo로 보인다.

## 5. 박스(카드)

- 우리 `.card`(`--surface` + `--line` + 1단 그림자, 반경 12px)는 토스 목록형과 같은 방향이다.
- 모임통장·Splitwise 공통: 잔액 같은 핵심 숫자는 카드 맨 위, 내역은 목록. 현재 내 현황 구성과 같다.

## 6. 근거가 약한 것 (주의)

- 모임통장 화면 구성은 공식 화면 캡처를 찾지 못했다. 토스·카카오 자료는 대부분 마케팅 글이다. "무엇을 보여 주는가"만 근거로 쓴다.
- Splitwise 쪽은 설계 블로그와 학생 평가라서 방향 참고용이다.
- softres.it은 공식 도움말 페이지를 못 찾고 제3자 가이드에 의존했다.
- 제3자 자료의 hex 값은 전부 참고용이다.

## 7. 캡처 비교 (2026-11-28, 공개 페이지만, 로그인 없음)

**어디서 얻었나**
- Splitwise 홈페이지가 담은 제품 화면 이미지 `assets.splitwise.com/assets/home_page/fixtures/` 3장 (앱 실화면, 가짜 소개 그림 아님). 친구 목록, 사람별 상세, 지출 추가.
- Toss 모임통장 글(`tossbank.com/articles/group-bank-account`)과 Expensify·Ramp 도움말·블로그는 **앱 화면이 없고 글뿐**이었다. 승인 흐름의 화면 비교는 Splitwise 쪽에서만 가능하다.
- 우리 화면: fixture 서버에서 `내 현황`(구성원)과 `반영 대기`(승인자), 데스크톱 폭.

**개인 잔액 (Splitwise 친구 목록·사람별 상세 ↔ 우리 내 현황)**
- Splitwise: 맨 위 한 장의 합계 카드(준 돈·받을 돈), 아래 사람 목록. 상태는 색과 글("you owe / you are owed")을 같이 씀. 사람별 상세는 이름 밑에 한 줄 요약("owes $X"), 알약 모양 탭(Settle up·Balances·Totals), 월별 묶음 내역.
- 우리: 잔액 숫자(120)를 크게 두고 기간 흐름(33)을 아래. 칸이 여러 개라 **박스가 많고 무겁다.** 상태 글자는 "반영됨·계산됨"으로 텍스트가 있어 좋다.
- 차이: Splitwise는 **한 장 + 목록**인데 우리는 **네모 칸 여러 개**다. 내역 칸("내 은행 내역")은 이 상태에서 비어 있어 제목만 남는다.
- 가져올 것: 합계 카드 하나 + 아래 목록. 월별 묶음 헤더. 알약 탭을 기간 선택과 분리.

**승인 (Expensify 도움말 텍스트 ↔ 우리 반영 대기)**
- Expensify 규칙(글): 승인(Approve), 되돌리기(Unapprove), 반려(Reject, 제출자 또는 이전 승인자에게 돌려보냄). 화면 이미지는 없다.
- 우리: 한 줄에 **주 버튼 "은행에 반영해요" + 사유 칸 + 보조 "반려해요"**. 주 버튼 하나, 보조 하나 구조라 Expensify의 행동 구분과 맞다. 반려 사유는 필수다(글에는 없는 우리 규칙).
- 차이: 우리 "시작 잔액" 행의 "승인/거절" 쌍과 "반영 대기"의 두 버튼은 모양이 달라서 한 화면에 승인 행동이 두 가지 모양으로 보인다.

**버튼·박스 (색·모양)**
- Splitwise 주 버튼 "Settle up"은 **채도 높은 주황-빨강 알약**, 보조는 테두리 알약. 주 버튼이 한눈에 보인다.
- 우리 주 버튼 `--cta`는 라이트에서 진한 회청(#46678F), 다크에서는 **연한 회청(#88A2C8)에 어두운 글자**다. 다크 화면에서 주 버튼이 주변 글자보다 덜 튀어 보인다. 토스 TDS의 `fill`처럼 채도가 있는 색과 비교하면 약하다.
- 박스: 우리는 테두리+그림자 카드가 화면마다 여러 개. Splitwise는 목록 줄에 구분선만 쓴다.

## 8. 다음 손 (결정 필요)

1. **주 버튼 채도**: 다크에서 `--cta`가 약하다. 밝은 `fill`(예: 토스식 채도 있는 파랑)을 시험해 캡처로 비교할지.
2. **내 현황 박스 수**: 칸을 줄이고 합계 카드 하나 + 목록으로 바꿀지 (Splitwise 방식). 화면 구조 변경이라 결정이 필요하다.
3. Pretendard `@font-face` 추가 여부. 캡처에서는 글꼴을 판단할 수 없었다(이미지만이라 글꼴 이름을 확인하지 못함).
