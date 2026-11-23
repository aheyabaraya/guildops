# 면 흐름 조사 (시각 잠금이 아니다)

**상태:** 조사. 레이아웃·색·자산을 복사하는 잠금이 아니다. 사람이 보는 보드는 `sources/references/ux-select.html`다.  
**요청일:** 2026-11-23. 추가 조사를 사람이 요청했다.  
**쓰는 곳:** 플랜 10이 칸을 놓을 때. 색·글꼴은 아직 열린다.  
**채택 축 (D45):** 구성원 홈 = 큰 숫자 + 챗봇. 총무 보탐 = 명단 본문. 왜 = 이력 표, 챗봇은 보조. **데스크톱 웹.** 모바일 앱이 아니다.

이미 있는 비교와 흐름을 다시 쌓지 않는다. 아래 파일을 같이 읽는다.

- `sources/references/FEATURE_ANALYSIS.md` — adopt / later / reject
- `sources/references/LOCAL_OPERATING_FLOW.md` — That's My BIS에서 가져온 흐름
- `sources/references/EXTERNAL_REFERENCES.md` — CoGM, GuildManager, Raid-Helper
- `sources/docs/DASHBOARD_SPEC.md` — 7일 칸 잠금

픽셀·스크린샷·브랜드 자산을 제품 잠금으로 쓰지 않는다. D35: 해요체. 토스 자산·SDK 복제 금지.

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

- 그 제품의 메뉴 이름, 버튼 문구, 페이지 배치.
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

흐름을 가져와도 칸은 `DASHBOARD_SPEC.md`다. 7일, 전투력, 탭 넷, 검토, 챗봇. 구성원에게 엔빵 폼 없음. 구현 면은 Next로 옮긴다(다음 손). 탭은 한 화면에 표를 쌓지 않고 칸을 가린다.

## 데스크톱 웹 레퍼런스 (와이어프레임용, 2026-11-23 추가)

토스·카카오 더치페이는 **앱**이다. 면은 데스크톱 웹이므로 아래를 와이에 쓴다. 레이아웃·색·로고는 복사하지 않는다.

### 구성원 홈 — 큰 숫자 + 챗봇 자리

| 서비스 | 왜 데스크톱 와이에 쓰나 | 가져오는 배치 | 안 가져오는 것 |
| --- | --- | --- | --- |
| [Stripe Dashboard Home](https://docs.stripe.com/dashboard/basics) | 웹 어드민의 표준. 홈에 숫자 카드가 한 줄 | 위쪽 3–5개 메트릭 카드, 아래는 할 일·알림 | 차트 위젯 커스터마이즈, 결제 도메인 |
| [Splitwise 웹](https://www.splitwise.com/) | 같은 제품의 **웹**. 왼쪽 그룹, 가운데 잔액 | 사이드바 + 대시보드 순잔액 + 왼쪽 위 Recent activity | Simplify Debts, 송금 |
| Linear / Notion 데스크톱 | 본문 표 + 오른쪽 보조 패널이 흔함 | 챗봇을 오른쪽 레일. 본문을 가리지 않음 | 이슈 트래커·문서 앱 메뉴 |

구성원 홈 스케치: 넓은 캔버스. 위는 큰 타이포 숫자. 가운데 이번 주·이력. 챗봇은 우측 하단 패널.

### 미감 (2026-11-23)

흐름용 Splitwise/Stripe와 **생긴 것**을 나눈다. 미감은 디자인에 공을 들이는 제품을 본다.

| 제품 | 보는 이유 | 우리 화면에 |
| --- | --- | --- |
| [Linear](https://linear.app/) | 데스크톱 SaaS 미감의 기준. 여백, Inter, 테두리 최소, 목록이 본문 | 명단·이력 밀도, 숫자 타이포 |
| [Vercel Dashboard](https://vercel.com/try/new-dashboard) | 프로젝트 홈, 사이드바, 탭이 같음 | 길드 홈 크롬 |
| [Attio](https://attio.com/) | 예쁜 표·레코드. Linear에 가까운 CRM | 이력 표, 총무 명단 |
| [Mercury](https://mercury.com/) | 금융인데 예쁨. 잔액이 타이포 | 구성원 Recap 숫자 |
| [Resend](https://resend.com/) · [Dub](https://dub.co/) · [Cal.com](https://cal.com/) · [Raycast](https://www.raycast.com/) | 작은 팀,  denseness 낮음 | 여백·타이포 |
| [Mobbin](https://www.mobbin.com/) · [Refero](https://refero.design/) · [Nicelydone](https://nicelydone.club/apps/attio) | 실제 화면을 모아 둔 라이브러리 | 캡처를 더 모을 때 |

토스 앱·Splitwise 2012 웹은 미감 잠금이 아니다. 로고·색 토큰을 제품에 심지 않는다.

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

“왜” 스케치: 본문은 반영된 줄 표(일정, 내 몫, 참석, 상태). 챗봇은 표 옆 좁은 칸.

## 이 조사가 아닌 것

색·글꼴 시스템, Next 구현, 공개 URL, 측정값. 채택은 D44·D45.
