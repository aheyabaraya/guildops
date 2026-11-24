# 면 배치 잠금

> **철회 2026-11-24 (D57).** 이 캡처 구역 잠금(D47)은 더 이상 화면 기준이 아니다. 새 레퍼런스는 `UX_REFERENCES_v0.7.md`, 화면은 `../docs/SCREEN_DESIGN.md`. 이 파일은 기록으로 남긴다.

**상태:** 현재본. 작업 화면 구역은 D47, 서버와 입장은 D48. 2026-11-23 사람이 채택했다.  
**담당:** 화면 기획. 구현은 `face/`다.  
**대신하는 것:** D46의 “색·여백만”. 캡처의 색과 장식을 제품 색으로 잠그지도 않는다.  
**마지막 검토:** 2026-11-23.

작업 화면의 구역은 아래 캡처다. 한 줄 원칙으로 줄여 다른 화면을 그리지 않는다. 색, 로고, 장식은 이 캡처에서 가져오지 않는다. 색과 디자인 레퍼런스는 따로 온다. `/` 입장은 이 표가 아니다. 로고, 브랜드 아이콘, 토스 SDK는 가져오지 않는다(D35).

| 페이지 | 캡처 | 그대로 둘 구역 |
| --- | --- | --- |
| 구성원 홈 | `ui-captures/splitwise-dashboard.png` | 어두운 상단 막대, 왼쪽 목록, 가운데 왼쪽 빨간 막대와 오른쪽 초록 막대 |
| 구성원 홈 아래 | `ui-captures/splitwise-group.png` | 날짜 칸, 일정 이름, 오른쪽 내 몫 |
| 이번 주, 은행 | `ui-captures/splitwise-all-expenses.png` | 월 머리, 한 줄에 날짜·이름·금액 |
| 챗봇 | `ui-captures/crisp-widget.png` | 우측 하단 둥근 런처, 말풍선, 아래 입력칸 |
| 총무 오늘 보탐 | 위 셸 | 명단 줄이 본문이다. 보스와 내판가는 목록 위 어두운 막대 |

칸이 HTML에 있는 것만으로 이 페이지가 끝난 것이 아니다. 만든 화면을 위 캡처 옆에 놓고 구역이 같은지 본다.

**채택 축 (D45, 내용 순서):** 구성원 홈에 몫·은행·챗봇이 있다. 총무 보탐은 명단이 본문이다. 왜는 줄 목록이고 챗봇은 그 위를 덮는 패널이다. **데스크톱 웹.** 모바일 앱이 아니다.

이미 있는 비교와 흐름을 다시 쌓지 않는다. 아래 파일을 같이 읽는다.

- `sources/references/FEATURE_ANALYSIS.md` — adopt / later / reject
- `sources/references/LOCAL_OPERATING_FLOW.md` — That's My BIS에서 가져온 흐름
- `sources/references/EXTERNAL_REFERENCES.md` — CoGM, GuildManager, Raid-Helper
- `sources/docs/DASHBOARD_SPEC.md` — 7일 칸 잠금

캡처의 배치를 따른다. D35: 해요체. 토스 자산·SDK와 제품 로고는 가져오지 않는다.

## 재사용할 흐름

### Splitwise / 토스·카카오 더치페이

가져오는 것:

- 큰 숫자가 표보다 앞이다. 내 몫, 받을 것, 보낼 것.
- Activity로 **왜**를 본다. 계산 근거가 한눈에 이어진다.
- 엔빵이 기본이다.
- 총무 입력은 최소다. 참석과 금액(내판가) 정도.

가져오지 않는 것:

- 토스·카카오 로고, 아이콘 팩, SDK, 색 시스템.
- 실계좌 송금, 카드, 광고·바텀시트 진입.

### That's My BIS

`LOCAL_OPERATING_FLOW.md`와 같다. 확인일 2026-11-21.

가져오는 것:

- 일정 → 참여 → **검토 뒤** 이력.
- 프로필에 받은 것이 보인다.
- 불러오기만으로는 저장이 아니다.
- 빈 참여는 불참이 아니다. 불참을 넣으려면 따로 줄을 남긴다.
- 기록하는 사람, 승인하는 사람, 결과만 보는 사람을 나눈다.

가져오지 않는 것:

- 그 제품의 메뉴 이름, 버튼 문구. 페이지 배치는 D47 캡처가 잠근다.
- Discord 역할로 권한을 나누는 일. Warcraft Logs·위시리스트·경매.

### Raid-Helper / RaidSignup

가져오는 것:

- 구성원은 버튼 하나(참석).
- 임원은 대시보드에서 명단과 빈칸을 본다.

가져오지 않는 것:

- Discord 봇·이모지 리액션 구현. 봇은 아직 만들지 않는다. 흐름만 쓴다.

### CoGM / GuildManager

가져오는 것:

- 임원 대시보드와 구성원 `/me` 한눈을 나눈다.
- 구성원 홈을 임원 작업 화면으로 쓰지 않는다.

가져오지 않는 것 (FEATURE_ANALYSIS `reject`):

- DKP 경매, 보이스 채널 출석 자동, OCR 장비 인식, 자동 지급.

`sources/docs/wireframes/refs/real/`의 CoGM 스크린샷은 보관용이다. D27: 그 고르기는 지금 면 잠금이 아니다.

## 이미 잠근 우리 칸

흐름을 가져와도 칸은 `DASHBOARD_SPEC.md`다. 7일, 전투력, 탭 넷, 검토, 챗봇. 구성원에게 엔빵 폼 없음. 로컬 Next 면은 `face/`다. 탭은 한 응답에 표를 쌓지 않고 칸을 가린다.

## 데스크톱 웹 레퍼런스 (와이어프레임용, 2026-11-23 추가)

토스·카카오 더치페이는 **앱**이다. 면은 데스크톱 웹이므로 아래 캡처의 배치를 쓴다. 로고는 가져오지 않는다.

### 구성원 홈 — 큰 숫자 + 챗봇 자리

| 서비스 | 왜 데스크톱 와이에 쓰나 | 가져오는 배치 | 안 가져오는 것 |
| --- | --- | --- | --- |
| [Stripe Dashboard Home](https://docs.stripe.com/dashboard/basics) | 웹 어드민의 표준. 홈에 숫자 카드가 한 줄 | 위쪽 3–5개 메트릭 카드, 아래는 할 일·알림 | 차트 위젯 커스터마이즈, 결제 도메인 |
| [Splitwise 웹](https://www.splitwise.com/) | 같은 제품의 **웹**. 왼쪽 그룹, 가운데 잔액 | 사이드바 + 대시보드 순잔액 + 왼쪽 위 Recent activity | Simplify Debts, 송금 |


구성원 홈은 `splitwise-dashboard.png`와 `splitwise-group.png`의 구역이다. 챗봇은 `crisp-widget.png` 패널이다.

### 미감 범위 (2026-11-23 정정)

Linear, Vercel, Attio, Raycast, Dub는 **넣지 않는다.** 하는 일이 다르다. 예쁜 SaaS를 길드 화면에 붙인 것이었다.

미감도 **같은 일**만 본다. 몫·은행 한눈, 참석 명단, 지급 이력, 우측 챗봇.

| 화면 | 보는 제품 |
| --- | --- |
| 구성원 한눈 | Splitwise 웹. 토스/카카오 더치페이는 앱이라 흐름만 |
| 총무 명단 | Raid-Helper 대시보드, WowAudit, RaidSignup, TMB 출석, GuildManager, CoGM |
| 이력 | TMB Assigned Loot, Splitwise All expenses, Stripe Transactions |
| 챗봇 패널 | Intercom, Crisp |

길드 도구 중에 미감이 뛰어난 제품은 적다. 없는 일을 하는 예쁜 앱으로 메우지 않는다. D46 종이색은 철회다. D47이 위 캡처를 잠근다. `ux-select.html`은 캡처를 모아 보는 보드이고, 종이색 초안은 현재 면이 아니다.

### 총무 오늘 보탐 — 명단이 본문

| 서비스 | 왜 | 가져오는 배치 | 안 가져오는 것 |
| --- | --- | --- | --- |
| [Raid-Helper 웹 대시보드](https://raid-helper.dev/) | 임원이 웹에서 일정을 만들고 명단을 봄 | 한 화면에 참석 목록이 큼. 설정은 옆 | Discord 봇, 이모지 |
| [WowAudit](https://wowaudit.com/) / [WowUtils Roster Report](https://wowutils.com/roster-audit) | 데스크톱 한 표에 한 행=한 캐릭터 | 체크 가능한 로스터가 본문 | 전투력 감사, WCL, 위시 |
| [RaidSignup](https://raidsignup.com/) | 임원 웹, 구성원은 Discord | 그룹 플래너. 명단이 작업면 | Discord 게시 |
| TMB 레이드 상세 출석 표 | 이미 채택한 흐름의 웹 화면 | 일정 제목 아래 출석 표 | 위시·prio |

총무 스케치: 왼쪽(또는 위)에 보스·날짜·내판가 한 줄. 가운데 전체 높이 명단 체크. 아래 초안 숫자.

### “왜” — 이력 표가 본문

| 서비스 | 왜 | 가져오는 배치 | 안 가져오는 것 |
| --- | --- | --- | --- |
| [TMB Assigned Loot History](https://thatsmybis.com/wiki/assigned-loot) | 데스크톱 배치 이력. 불러오기≠저장 | 배치·날짜·금액·상태 열. 클릭하면 상세 | 위시리스트 |
| [Stripe Transactions / All activity](https://docs.stripe.com/dashboard/basics) | 웹 원장 표 | 필터 + 행 클릭 상세. 홈 카드와 표가 다른 페이지 | 결제 수수료 열 |
| Splitwise 웹 All expenses | 그룹의 모든 줄을 한 표 | 날짜·설명·금액·누가 | 개인 간 빚 그래프 |

“왜”는 `splitwise-all-expenses.png`의 줄 목록이다. 챗봇은 표를 밀어내지 않는 Crisp 패널이다.

## 이 조사가 아닌 것

색·글꼴 시스템, Next 구현, 공개 URL, 측정값. 채택은 D44·D45.
