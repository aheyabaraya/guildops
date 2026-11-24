# UX 레퍼런스 v0.7

수집일 2026-11-24. 결정 D57. 이 문서가 `UX_FLOW_RESEARCH.md`(D47 캡처 구역)와 `ui-captures/`의 Splitwise·Crisp·Stripe 캡처, 11-24 히트2 돌판·청동 재질을 대신한다. 이전 파일은 기록으로 남기고 화면 기준으로 쓰지 않는다.

수집 방법: 웹 검색과 페이지 열람. 이미지 파일은 내려받지 않았다. 페이지에서 직접 본 기능만 적었다. 열리지 않은 페이지는 "미확인"이다. **모서리 둥글기와 채도는 페이지 글로 확인되지 않았다.** 시각 메모는 사람이 실제 화면을 보고 확인해야 한다.

원칙: 기능이 닮은 레퍼런스를 먼저 쓴다. 시각 레퍼런스는 둥근·컴팩트·저채도 톤만 빌리고 로고·아이콘·자산은 가져오지 않는다(D35).

## A. 기능이 닮은 서비스

| 이름 | 링크 | 본 기능 | GuildOps 화면 |
| --- | --- | --- | --- |
| 141.kr 우리팟 계산기 (메이플 보스 분배) | 소개 https://www.inven.co.kr/board/maple/2304/33138 · 사이트 https://141.kr (미확인) | 파티원 등록, 보스별 아이템 등록, 가격 입력 → 1/N 자동, 분배 비율, 이름 누르면 분배 완료(선분배금 차감), 미지급금, 분배금 복사 공유 | 아이템 등급·내판가 입력, 분배 결과, 지급 완료 처리 |
| devcomma 보스 분배금 계산기 | https://tools.devcomma.com/calculators/maple-boss-split | 경매장 수수료, 공통 공제, 균등/가중치 분배, 개인 정산, 송금 수수료 역산 | 분배 계산 패널(공식 보기) |
| softres.it | https://www.method.gg/wow-classic/how-to-use-softres-it-for-your-raids-in-wow-classic-soft-reserve-hard-reserve-explained | 레이드 생성, 링크로 참여, 캐릭터명과 원하는 아이템 선택, 시트 잠금(Lock sheet), Raid Audit | 사전 입찰 열기·마감, 구성원 입찰 |
| That's My BiS | https://thatsmybis.com | 루팅 기록, 예약, 감사 로그, 위시리스트·우선순위, 출석률, 공개/임원 노트, 캐릭터 비교, 외부 도구 가져오기, Discord 역할 권한 | 길드관리(명단·출석률), 기타메모(공개/임원 노트), 내 현황 |
| Gargul (WoW 애드온) | https://www.curseforge.com/wow/addons/gargul | GDKP 경매, 여러 아이템 동시 경매, 골드 분배 계산, 주사위 굴림 추적 | 입찰·추첨, 분배 |
| eBay 자동 입찰 | https://www.ebay.com/help/buying/auctions-bidding/automatic-bidding?id=4014 | 최대 입찰가만 넣으면 한도 안에서 자동으로 올려 입찰. 동률 처리는 페이지에 없음 | 범위 입찰 입력 문구, B1 낙찰가 규칙의 참고 |
| RANDOM.ORG 제3자 추첨 | https://www.random.org/draws/ | 참가자 목록, 추첨 공개 기록, 나중에 결과 검증 | 동률 추첨 기록 화면(B12) |
| Splitwise Itemize | https://thepaypers.com/payments/news/splitwise-launches-itemize-receipt-splitting-feature-in-the-us-and-uk | 한 명이 영수증을 찍으면 각자 자기 항목을 고름. 인식 결과 검수 화면은 미확인 | 스샷 올리기 → 줄 확인 |
| Expensify SmartScan | https://use.expensify.com/receipt-scanning-app | 가맹점·날짜·금액 추출, 불확실한 건만 되물음 | 스샷 인식 확인: 확실하지 않은 줄만 강조 |
| 토스뱅크 모임통장 | https://www.tossbank.com/articles/group-bank-account | 모임원 전원이 내역·사용처 열람, 납부 이력, 권한자만 출금 | 은행관리(모두 보고 승인자만 반영), 내 현황 |
| Tricount | https://www.tricount.com | 누가 누구에게 얼마, 누가 냈는지 | 내 은행 잔액 줄 |
| Glide | https://www.glideapps.com | 엑셀·구글 시트를 수식·메모까지 읽고 앱을 만듦, 역할별로 자기 정보만 보이는 화면 | 시트 투입 → 세 영역 재구성 |
| Airtable Interface Designer | https://www.airtable.com/platform/interface-designer | 같은 데이터 위에 사람별 인터페이스, 권한 제어 | 역할별 화면(총무/승인자/구성원) |
| OneSchema / Flatfile | https://www.oneschema.co · https://flatfile.com/platform/ | 실패한 행을 수정안으로, AI 필드 자동 매칭(매핑 화면 미확인) | 시트 탭 → 영역 배치 확인, 누락 탭 표시 |

미확인: wowaudit.com, raid-helper.dev, settleup.app(제목만), RCLootCouncil 웹, raidres(열지 않음). 로드나인·히트2·오만의 신 전용 분배 사이트는 검색되지 않았다.

## B. 시각 톤

| 이름 | 링크 | 빌릴 점 | 주의 |
| --- | --- | --- | --- |
| Toss TDS (앱인토스) | https://developers-apps-in-toss.toss.im/design/components | ListRow, ListHeader, Badge, Tab의 촘촘하고 부드러운 목록 | 라이선스상 앱인토스 용도. 구조만 참고, 자산 복제 금지 |
| Attio | https://attio.com | 표·카드·레코드 페이지·활동 피드를 한 화면에 | 데이터 밀도 기준 |
| Notion Calendar | https://www.notion.com/product/calendar | 드래그 같은 직접 조작, 명령 바 | 인터랙티브 느낌 |
| Linear | https://linear.app | 상태별 그룹 목록, 개수 헤더, 한 줄 행 | 각진 톤. 밀도만 |
| Amie | https://amie.so | 부드러운 카드, 떠 있는 알약 버튼 | 둥근 톤 |
| Raycast · Tally | https://www.raycast.com · https://tally.so | 명령형 입력(Raycast), 폼 단순함(Tally) | Raycast는 어두운 광택, Tally는 밀도 낮음. 우선순위 낮음 |

Mobbin은 403, Dribbble·Refero는 내용이 비어 있었다.

## C. 화면별 고른 레퍼런스

| GuildOps 화면 | 기능 기준 | 시각 기준 |
| --- | --- | --- |
| 내 현황(메인) | 토스 모임통장(내역 투명), That's My BiS(캐릭터별 기록) | Toss ListRow·Badge, Amie 카드 |
| 길드관리 | That's My BiS(명단·출석률·정렬) | Attio 표, Linear 밀도 |
| 은행관리 | 토스 모임통장(모두 보고 권한자만 반영), Tricount(잔액) | Attio 레코드·피드 |
| 기타메모 | That's My BiS(공개/임원 노트) | Notion 류 문서 블록 |
| 스샷 올리기·확인 | Splitwise Itemize, Expensify(불확실한 줄만 강조) | Toss ListRow |
| 등급·내판가 입력 | 141.kr(가격 넣으면 1/N 즉시) | 컴팩트 폼 |
| 입찰·추첨 | softres.it(열기·잠금), eBay 최대가, RANDOM.ORG 기록, Gargul | Amie 알약 버튼 |
| 시트 투입 | Glide, Airtable Interface, OneSchema/Flatfile(누락 표시) | Attio |
| 총무 AI 입력 | Raycast 명령 바 | — |
