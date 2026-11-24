# UX 레퍼런스 v0.8 후보 — “prettier” 판단용

> **2026-11-24 min: 채택하지 않음(D66).** 디자인은 v0.7 원안 토큰을 유지한다. 이 문서와 `token-drafts-v0.8.html`은 나중에 다시 볼 참고 기록이다.

상태: **조사 초안. 채택 아님.** 조사일 2026-11-24. 조사자 Grok 4.6 (R01). 판단은 min.

이 문서는 v0.7 레퍼런스(`UX_REFERENCES_v0.7.md`, D57)를 덮어쓰지 않는다. 지금 면은 컴팩트·둥근·저채도다. min은 밀도는 잡혔고, 더 예쁘게 만들고 싶지만 기준이 아직 없다고 했다. 아래는 그 판단을 위한 후보 16개다.

지금 토큰 요약 (`face/app/globals.css`, `SCREEN_DESIGN.md` 3절): 카드 12px, 입력 8px, 본문 13px, 줄 높이 36px, 바탕 `#F5F6F8` / `#15171B`, 강조 `#5C7BA8`, Pretendard. 대상 화면은 내 현황, 길드관리, 은행관리, 기타메모, 보탐 기록, 입찰, 관리자 사용량이다. 375px과 데스크톱을 같이 본다.

수집 방법: 공개 웹만. 페이지를 연 뒤에만 본문을 적는다. 열리지 않으면 “미확인”. 이미지 파일은 저장소에 내려받지 않았고, 페이지가 공개한 URL만 적는다. 로고·브랜드 자산은 복제하지 않는다. 판단용 링크다.

네 방향:

1. 부드러운 파스텔 카드
2. 편집 톤, 글자가 먼저
3. 따뜻한 무채색에 강조색 하나
4. 게임 맛은 남기되 깨끗한 데이터 화면

---

## 방향 1. 부드러운 파스텔 카드

숫자와 상태가 이모지·알약·큰 여백 위에 앉는다. 지금 면보다 채도와 카드 그림자가 조금 올라간다.

### 1. Copilot Money

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Copilot Money. https://www.copilot.money 열람. |
| 이미지 | https://www.copilot.money/img/home/hero/screen-clean.webp (히어로 대시보드 목업) |
| 방향 | 부드러운 파스텔 카드 |
| 예쁜 점 | 아이폰 목업 한 장이 화면 기준이다. 예산 남은 돈 `$2,272 left`가 큰 숫자, 카테고리는 🥑🍔 이모지 칩. 초과는 `$130 over`처럼 짧은 빨강 배지, 남음은 연한 초록. 카드는 큰 둥근 모서리(대략 20px 이상), 그림자는 거의 없고 흰 면이 크림 바탕 위에 뜬다. 본문은 San Francisco 계열 산세리프, 숫자 굵기 세미볼드. 빈 칸은 “I recommend…” 한 줄 제안. 움직임은 페이지에 구체적 밀리초가 없다. |
| 맞는 화면 | 내 현황(요약 칩·내 은행), 은행관리(잔액·이번 주 합) |
| 휴대폰 | 랜딩이 아이폰 프레임을 기준으로 한다. 웹도 iPhone·iPad·Mac을 같이 판다. 375px에서 카드 한 장이 세로로 쌓이는 구조. |

### 2. Amie

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Amie. https://amie.so 열람. |
| 이미지 | https://amie.so/_next/image?url=%2F_next%2Fstatic%2Fmedia%2Fhero.f8205e72.png&w=3840&q=75 (히어로). 노트 카드 https://amie.so/_next/image?url=%2F_next%2Fstatic%2Fmedia%2Fnotes.aa26ad1c.png&w=3840&q=75 |
| 방향 | 부드러운 파스텔 카드 |
| 예쁜 점 | 떠 있는 알약 버튼, 구름·파스텔 배경 사진 위에 흰 카드. 노트 카드는 큰 제목 + 짧은 본문, 모서리 매우 둥글다. 캘린더 블록은 파스텔 색 면(분홍·노랑·민트)이 하루를 나눈다. 밀도는 GuildOps 표보다 낮다. 아이콘은 면 아이콘보다 실사·이모지 혼합. 빈 칸은 “Start recording in seconds”처럼 한 단계 안내. |
| 맞는 화면 | 내 현황의 입찰 카드, 기타메모 블록, 입찰 알약 버튼 |
| 휴대폰 | 랜딩에 iOS 다운로드가 있다. 히어로는 데스크톱 창 목업이 주이고, 로고 줄만 모바일 전용 이미지가 있다. 375px에서 카드가 한 줄로 내려오는 구조로 읽힌다. |

### 3. Folk

| 항목 | 내용 |
| --- | --- |
| 이름, URL | folk. https://www.folk.app 열람. |
| 이미지 | 파이프라인 목업 인물 https://cdn.prod.website-files.com/626be00c396339c5a816353b/6ab132de9a591a6a3324a1bc_av-savannah.avif · 레코드 아이콘 https://cdn.prod.website-files.com/626be00c396339c5a816353b/6aad4b273eda28517733cae6_record-person.svg |
| 방향 | 부드러운 파스텔 카드 |
| 예쁜 점 | CRM 칸반이 파스텔 열(Qualified / Proposal sent)로 나뉜다. 카드 한 장에 이름, 금액 `$120,500`, 상태 칩 `Overdue`(주황), 다음 할 일 한 줄. 오른쪽 패널은 관계 요약 + 상호작용 타임라인. 모서리는 중간(대략 12–16px). 밀도는 Attio보다 낮고 Linear보다 카드가 두껍다. 빈 칸은 할 일 체크 원. |
| 맞는 화면 | 길드관리 명단을 카드로 볼 때, 은행관리 줄 상세 패널, 보탐 확인 줄 |
| 휴대폰 | 랜딩 목업은 데스크톱 표·칸반이 주. 반응형 브레이크포인트 설명은 페이지에 없다. 375px에서는 칸반이 세로 스택이 될 가능성이 크다. |

### 4. 토스 디자인 시스템 (TDS)

| 항목 | 내용 |
| --- | --- |
| 이름, URL | TDS 컴포넌트. https://developers-apps-in-toss.toss.im/design/components 열람. |
| 이미지 | 히어로 https://static.toss.im/3d-common/tds-kv-text-hero.png · ListRow 썸네일 https://3984554959-files.gitbook.io/~/files/v0/b/gitbook-x-prod.appspot.com/o/spaces%2FGK6CDpIZXnm3aqLRTFjB%2Fuploads%2FVtOA4BAmR6Ps2fj2EoRH%2Flistrow-thumb.webp?alt=media |
| 방향 | 부드러운 파스텔 카드 |
| 예쁜 점 | ListRow·Badge·Tab·BottomCTA가 휴대폰 폭을 전제로 한다. 한 줄에 제목 16px급, 오른쪽 숫자, 아래 보조 설명. 배지는 캡슐. 버튼은 큰 하단 CTA. 색 숫자는 이 페이지에 없다. 라이선스는 앱인토스 범위. **구조만 참고하고 자산은 복제하지 않는다.** |
| 맞는 화면 | 내 현황 목록, 보탐 확인 줄, 휴대폰 아래 탭 |
| 휴대폰 | 문서 자체가 모바일 컴포넌트다. 375px이 기본 폭. |

---

## 방향 2. 편집 톤, 글자가 먼저

표와 숫자 위에 제목 위계가 먼저 보인다. 여백이 넓고, 세리프 또는 강한 산세리프가  squareness를 만든다.

### 5. Resend 리브랜딩 (제품 대시보드 포함)

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Rebranding Resend. https://resend.com/blog/rebranding-resend 열람. |
| 이미지 | 글 대표 https://cdn.resend.com/posts/rebranding-resend.jpg · 타이포 https://cdn.resend.com/posts/rebranding-resend-2.jpg · 색 https://cdn.resend.com/posts/rebranding-resend-3.jpg · 대시보드 https://cdn.resend.com/posts/rebranding-resend-10.jpg · 버튼 재질 https://cdn.resend.com/posts/rebranding-resend-9.jpg |
| 방향 | 편집 톤, 글자가 먼저 |
| 예쁜 점 | 헤드라인 **Domaine**(세리프), 서브 **Favorit**, 본문 **Inter**. 다크 모드가 기본. 팔레트 이름 Eggshell / Iron / Stone / Zinc. 헥스는 글에 없다. 대시보드는 어두운 면, 얇은 표, 유리·금속 느낌 버튼. 모서리는 중간(예시 이미지 `rounded-xl`). 밀도는 이메 로그 표라 GuildOps 원장과 닮았다. |
| 맞는 화면 | 은행관리 검산 표, 관리자 사용량, 원본 보기 |
| 휴대폰 | 글은 데스크톱 와이드 이미지가 주. 모바일 대시보드 샷은 이 글에 없다. |

### 6. Stripe

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Stripe. https://stripe.com 열람. |
| 이미지 | 히어로 웨이브 https://b.stripecdn.com/mkt-ssr-statics/assets/_next/static/media/wave-fallback-desktop-1x.fba6fa88.webp · 결제 벤토 https://images.stripeassets.com/fzn2n1nzq965/vYmk6v8n7oDAwbDpwhjV6/846f9b3e214549b8f14e2b8c8cfe9343/payment-bento-background.jpg?w=860&q=80 |
| 방향 | 편집 톤, 글자가 먼저 |
| 예쁜 점 | 히어로 문장이 이탤릭 세리프에 가깝게 크게 간다. 제품 카드는 흰 면 + 큰 숫자(`$1.9T`, `99.999%`). 빌링 목업은 “Pro Plan / Tokens $0.01 per 1,000 units”처럼 작은 숫자와 큰 제목이 한 카드. 모서리는 중간. 보라 계열 악센트가 마케팅에 보이지만 대시보드 헥스는 이 페이지에 없다. |
| 맞는 화면 | 내 현황 요약 숫자, 은행관리 잔액 헤드, 관리자 사용량 |
| 휴대폰 | 같은 에셋의 모바일 컷이 있다. 예: Sessions 배경 https://images.stripeassets.com/fzn2n1nzq965/NRgo5Rfm6QXsF9v5qN7Gy/12ac459d83d061a71e45fc1953239e18/sessions-2027-homepage-bg-mobile.png?w=368&q=80 . 큰 제목이 줄바꿈되고 카드가 한 열로 쌓인다. |

### 7. Polar

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Polar. https://polar.sh 열람. 본문은 제품 랜딩보다 에이전트용 문서에 가깝다. |
| 이미지 | 공개 제품 스크린샷 URL을 이 응답에서 확보하지 못함. |
| 방향 | 편집 톤, 글자가 먼저 |
| 예쁜 점 | 페이지 글로 확인된 시각 토큰(헥스·반지름)은 없다. 요금 표(Starter / Pro / Growth / Scale)와 API 문서 위계가 편집 톤의 후보인 이유다. 시각 판단은 사람이 대시보드를 직접 봐야 한다. |
| 맞는 화면 | 관리자 사용량(호출·요금 표), 길드 규칙 표 |
| 휴대폰 | 이 페이지에서 확인되지 않음. |

### 8. Clerk

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Clerk. https://clerk.com 열람. 본문은 제품 마케팅·문서 혼합. |
| 이미지 | 공개 대시보드 스크린샷 URL을 이 응답에서 확보하지 못함. |
| 방향 | 편집 톤, 글자가 먼저 |
| 예쁜 점 | 페이지 글로 확인된 헥스·반지름은 없다. `<UserButton />`, 조직·역할 UI를 컴포넌트로 판다는 점만 확인. 시각 후보는 “계정·권한 화면을 제품처럼 보이게”일 때다. |
| 맞는 화면 | 길드 규칙, 역할 표시가 있는 상단 막대 |
| 휴대폰 | 이 페이지에서 확인되지 않음. |

---

## 방향 3. 따뜻한 무채색에 강조색 하나

지금 면과 가장 가깝다. 회색을 차갑게 두지 않고 종이·크림으로 바꾸거나, 강조를 회청 하나에서 더 선명한 하나로 올린다.

### 9. Linear

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Linear. https://linear.app 열람. |
| 이미지 | 랜딩이 제품 UI를 인라인으로 그린다(Backlog / Todo / In Progress / Done 목록). 별도 CDN 파일 URL은 이 응답에 고정되지 않음. |
| 방향 | 따뜻한 무채색에 강조색 하나 |
| 예쁜 점 | 한 줄 이슈: ID `ENG-2085` + 제목 + 배지 `Bug`/`Design`. 그룹 헤더에 개수 `Backlog 8`. 줄 높이는 촘촘하다. 배지는 작은 캡슐, 모서리는 지금 면보다 각진 편. 색은 상태 배지 몇 개만 채도가 있다. 빈 칸은 이 랜딩에 없다. 움직임은 상태 이동 한 줄. |
| 맞는 화면 | 길드관리 명단 표, 은행관리 분배 줄, 보탐 확인 목록 |
| 휴대폰 | 체인지로그에 Mobile Diffs가 있다. 랜딩 목업은 데스크톱 목록. 375px에서는 속성 패널이 접히고 줄만 남을 구조. |

### 10. Attio

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Attio. https://attio.com 열람. |
| 이미지 | 호스트 상대 경로. 예: https://attio.com/_next/image?url=%2F_next%2Fstatic%2Fimmutable%2Fmedia%2Fgranola-cover.347g2ung0q2xn.webp&w=3840&q=75 (고객 스토리 커버). 표 히어로는 같은 `/_next/image` 묶음. |
| 방향 | 따뜻한 무채색에 강조색 하나 |
| 예쁜 점 | 회사 표: 로고 + 이름 + ICP Score `98` + Owner 아바타. 파이프라인 열 Discovery / Demo / Proposal에 금액 `$20,800`과 날짜. 레코드 페이지는 하이라이트 요약 + 활동 피드. 모서리는 중간, 밀도는 높다. 배지보다 숫자 정렬이 예쁘다. |
| 맞는 화면 | 길드관리 표, 은행관리 레코드 패널, 보탐 확인 |
| 휴대폰 | 랜딩 목업은 데스크톱 표. 375px 전용 레이아웃 설명은 없다. 표는 가로 스크롤 위험이 있다. |

### 11. Mercury

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Mercury. https://mercury.com 열람. 데모 https://demo.mercury.com/dashboard 는 본문이 거의 비어 “Mercury \| Banking for Startups”만 확인. |
| 이미지 | 히어로 https://mercury.com/_next/image?url=%2F_next%2Fstatic%2Fmedia%2Fhero_start_frame_sm.0d826rk29ctg2.jpg&w=3840&q=75 · 카드 https://www.datocms-assets.com/115132/1764181747-2025_fem_homepage-virtual-cards_3x2.webp?auto=format&fit=crop · 인보이스 https://www.datocms-assets.com/115132/1764016774-2025_fem_homepage-invoicing_3x2.webp?auto=format&fit=crop |
| 방향 | 따뜻한 무채색에 강조색 하나 |
| 예쁜 점 | 크림·모래 사진 위에 얇은 UI. 카드 코너 클로즈업, 인보이스 날짜·반복 설정. 제품 화면보다 재질 사진이 먼저다. 대시보드 헥스는 랜딩에 없다. 원장·승인 흐름(“AI reads bills… approve and pay”)이 은행관리와 맞다. |
| 맞는 화면 | 은행관리(잔액·승인), 내 현황 은행 줄 |
| 휴대폰 | 4:5 세로 에셋이 따로 있다. 예: https://www.datocms-assets.com/115132/1764173362-2025_fem_testimonial-gainful_9x16.webp . 제품 표의 375px 동작은 데모가 비어 미확인. |

### 12. Ramp

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Ramp. https://ramp.com 열람. |
| 이미지 | 워크플로 https://ramp.com/_next/image?url=%2F_next%2Fstatic%2Fimmutable%2Fmedia%2Fhome-refresh-enterprise-workflow.0tqmzq1sbq-62.webp&w=2048&q=75 · 글로벌 지출 https://ramp.com/_next/image?url=%2F_next%2Fstatic%2Fimmutable%2Fmedia%2Fhome-refresh-global-spend-globe.2qh2zv3jsxtvm.webp&w=3840&q=75 |
| 방향 | 따뜻한 무채색에 강조색 하나 |
| 예쁜 점 | 검은 글 + 흰 면 +  consice 산세리프. 영수증·승인 줄이 제품의 기본 단위. 워크플로 이미지는 금액 임계·부서 승인 칸. 모서리는 작게. 강조는 블랙 버튼 하나. 밀도는 Linear와 비슷하고 색은 더 적다. |
| 맞는 화면 | 은행관리 입출금, 반영 대기, 보탐의 내판가 입력 |
| 휴대폰 | 모바일 전용 컷이 있다: treasury 카드 https://ramp.com/_next/image?url=%2F_next%2Fstatic%2Fimmutable%2Fmedia%2Fplatform-treasury-card-mobile.2xu1oesi8aium.webp&w=3840&q=75 . 한 열 카드. |

---

## 방향 4. 게임 맛은 남기되 깨끗한 데이터 화면

아이템 아이콘·등급 색·출석 숫자는 남기고, 돌판·청동 재질은 쓰지 않는다.

### 13. That's My BiS

| 항목 | 내용 |
| --- | --- |
| 이름, URL | That's My BIS. https://thatsmybis.com 열람. |
| 이미지 | 사이트 로고 https://thatsmybis.com/images/WoW_Forever_Logo_Vector_White_enUS_small.png (로고는 복제하지 않음, 링크만). 아이템 아이콘은 wow.zamimg.com 경로. 예: https://wow.zamimg.com/images/wow/icons/small/inv_sword_39.jpg |
| 방향 | 게임 맛은 남기되 깨끗한 데이터 화면 |
| 예쁜 점 | 캐릭터 이름 옆에 스펙 아이콘, 그 아래 아이템 한 줄 + “1h ago”. 위시리스트는 번호 매긴 목록. 감사 로그는 시간순 문장. 표 비교(출석 100% · 아이템 12개). 바탕은 어두운 편. 등급 색은 WoW 아이콘에 실려 있고, 페이지 CSS 헥스는 추출하지 않았다. 빈 칸은 “Start tracking now”. |
| 맞는 화면 | 길드관리(명단·출석·원본), 기타메모 노트, 내 현황 참여 줄 |
| 휴대폰 | 랜딩은 데스크톱 2열 비교가 주. 375px에서는 비교 표가 세로로 깨질 위험이 있다. |

### 14. OP.GG

| 항목 | 내용 |
| --- | --- |
| 이름, URL | OP.GG. https://op.gg 열람. |
| 이미지 | 로고 https://meta-static.op.gg/logo/image/70d3c3d4b96e007bb6ec8fd355b8f027.png?image=q_auto:good,f_png,w_auto,h_448&v=1795496038 (로고 복제 금지). 카운터 배너 캐릭터 https://c-lol-web.op.gg/app-router/releases/production-760-1-12f802f6/assets/images/home/expertise-banner/champion-left.webp?image=q_auto:good,f_png,w_398 |
| 방향 | 게임 맛은 남기되 깨끗한 데이터 화면 |
| 예쁜 점 | 검색창이 화면의 중심. 어두운 바탕, 큰 워드마크, 게임 전환 아이콘 그리드. 데이터 제품이 검색 → 전적 표로 들어가는 입구. 랜딩에서 표 밀도·헥스는 충분히 안 보인다. 전적 페이지는 이 조사에서 소환사 검색을 하지 않았다(실제 닉네임 금지). |
| 맞는 화면 | 길드관리 검색·정렬, 내 현황의 “내 캐릭터” 전환 |
| 휴대폰 | 상단 검색과 게임 아이콘 그리드가 좁은 폭에 맞춰 줄바꿈된다. |

### 15. Maxroll

| 항목 | 내용 |
| --- | --- |
| 이름, URL | Maxroll. https://maxroll.gg 열람. |
| 이미지 | 브랜치 배너 https://assets-ng.maxroll.gg/images/branch-banner/branch-banner-landing.webp · 뉴스 썸네일 예 https://assets-ng.maxroll.gg/wordpress/WoW_Forever_Announce_Dungeon_Dalaran_074.webp |
| 방향 | 게임 맛은 남기되 깨끗한 데이터 화면 |
| 예쁜 점 | 어두운 뉴스 그리드, 게임 아이콘 한 줄, 카드에 날짜·작성자·제목. 공략 사이트라 표·빌드가 본편이다. 랜딩에서 빌드 표의 반지름·헥스는 안 보인다. 밀도는 카드 뉴스 수준. |
| 맞는 화면 | 기타메모, 길드 규칙 문서 블록, 보탐 단계 안내 |
| 휴대폰 | 게임 아이콘 가로 스크롤 + 뉴스 카드 한 열로 읽힌다. |

### 16. 141.kr 우리팟 계산기

| 항목 | 내용 |
| --- | --- |
| 이름, URL | 소개글 https://www.inven.co.kr/board/maple/2304/33138 열람. 사이트 본편 https://141.kr 는 이 조사에서 열리지 않음 → **미확인**. |
| 이미지 | 141.kr 공개 스크린샷 URL 없음. |
| 방향 | 게임 맛은 남기되 깨끗한 데이터 화면 |
| 예쁜 점 | v0.7에서 기능만 채택됨(파티원·보스 아이템·1/N). 시각 토큰은 이번에도 페이지를 못 열어 적지 않는다. |
| 맞는 화면 | 보탐 기록 3단계(등급·내판가), 은행관리 분배 결과 |
| 휴대폰 | 미확인. |

참고로 Raider.IO https://raider.io 는 봇 확인 벽에 막혀 본문을 보지 못했다. 시각 후보에서 뺀다.

---

## 방향별 한 줄 정리

**부드러운 파스텔 카드.** Copilot·Amie·Folk·TDS는 큰 숫자와 알약, 이모지 칩, 둥근 카드로 “귀엽고 만져지는” 느낌을 만든다. 내 현황과 입찰 카드에 바로 옮길 수 있다. 길드관리 표는 줄이 두꺼워져 375px에서 한 화면에 덜 들어간다.

**편집 톤, 글자가 먼저.** Resend·Stripe는 제목 위계와 돌·철·달걀껍질 회색으로 제품을 잡지처럼 보이게 한다. 검산·사용량·원장처럼 “숫자 설명이 긴” 화면에 맞다. Polar·Clerk는 페이지가 문서라 시각 확정이 약하다. 세리프 헤드라인을 한국어 해요체에 붙이면 이질감이 생길 수 있다.

**따뜻한 무채색에 강조색 하나.** Linear·Attio·Mercury·Ramp는 지금 면과 가장 가깝고, 예쁨의 차이를 밀도·종이색·강조 하나로 설명한다. 표·원장·승인 줄에 안전하다. 지금보다 예쁘게 가려면 바탕을 차가운 `#F5F6F8`에서 종이색으로 옮기거나, `#5C7BA8`을 조금 더 선명하게 올리는 쪽이 이 방향이다.

**게임 맛은 남기되 깨끗한 데이터 화면.** That's My BiS·OP.GG·Maxroll은 아이콘·검색·출석 숫자로 길드 운영 화면처럼 보인다. 돌판 재질 없이 아이템 한 줄이 예쁠 수 있는지 보는 방향이다. 141.kr은 기능 레퍼런스이지 이번 시각 확인이 아니다. 아이콘을 게임에서 그대로 가져오면 안 된다.

---

## min이 고를 토큰 초안 셋

아래는 후보를 섞어 만든 초안이다. 채택이 아니다. 라이트/다크 각 8색, 글꼴, 크기, 반지름, 그림자.

### 초안 A — 파스텔 카드 (Copilot + Amie + Folk)

- 글꼴: Pretendard. 본문 15px/1.5, 표 14px, 숫자 강조 28px, 캡션 12px.
- 반지름: 카드 20px, 입력·버튼 12px, 칩 999px.
- 그림자: `0 8px 24px rgba(40, 28, 20, 0.08)`.
- 라이트: 바탕 `#FBF6EF`, 면 `#FFFFFF`, 선 `#E8DFD4`, 글 `#2A2420`, 보조 `#7A7068`, 강조 `#E08A6A`, 반영 `#6AAE8B`, 대기 `#E0B15A`.
- 다크: 바탕 `#1C1814`, 면 `#26201B`, 선 `#3A322C`, 글 `#F3EDE6`, 보조 `#A89A8E`, 강조 `#E39A7C`, 반영 `#7FBF99`, 대기 `#D4A85A`.

내 현황·입찰에 강하다. 표는 줄 높이를 44px로 올려야 한다.

### 초안 B — 편집 톤 (Resend + Stripe)

- 글꼴: 제목 `"Source Serif 4", "Noto Serif KR", serif` 22–28px. 본문 Inter/Pretendard 14px. 표 13px 탭큘러.
- 반지름: 카드 8px, 입력 6px, 칩 4px.
- 그림자: 거의 없음. 구분선 1px.
- 라이트: 바탕 `#F4F1EA`(Eggshell 추정 대체), 면 `#FFFdf8`, 선 `#D9D3C9`, 글 `#1A1A18`, 보조 `#6F6A62`, 강조 `#2F2A26`(Iron), 반영 `#3F6B54`, 대기 `#A67C3D`.
- 다크: 바탕 `#161513`, 면 `#1E1C1A`, 선 `#2E2B27`, 글 `#EDE8E0`, 보조 `#9A948A`, 강조 `#C4B8A8`(Stone), 반영 `#7FAE93`, 대기 `#C4A15A`.

검산·사용량·원본 보기에 강하다. 해요체 버튼과 세리프 제목의 이질감을 사람이 봐야 한다.

### 초안 C — 따뜻한 무채색, 강조 하나 (Linear + Attio + 지금 면)

- 글꼴: Pretendard. 본문 13px 유지, 화면 제목만 18px 세미볼드. 표 줄 높이 36px 유지.
- 반지름: 카드 12px, 입력 8px, 칩 999px. 지금과 같음.
- 그림자: `0 1px 2px rgba(40, 28, 18, 0.06)`.
- 라이트: 바탕 `#F7F3EC`, 면 `#FFFFFF`, 선 `#E6E0D6`, 글 `#1E1B16`, 보조 `#6E675C`, 강조 `#C45C3A`(테라코타 하나), 반영 `#4F8F6E`, 대기 `#C4923A`.
- 다크: 바탕 `#161410`, 면 `#1F1C18`, 선 `#2F2B24`, 글 `#EDE8E0`, 보조 `#A39A8C`, 강조 `#E07A58`, 반영 `#6EAE8C`, 대기 `#D4A45A`.

길드관리·은행관리·보탐 줄에 강하다. “prettier”가 색온도와 강조 선명도만의 문제인지 이 초안으로 검증할 수 있다.

---

## 열지 못한 페이지

- https://141.kr — 요청 실패.
- https://raider.io — 봇 확인 벽.
- https://demo.mercury.com/dashboard — 본문 거의 없음.
- https://linear.app/now/the-method — 404.
- https://polar.sh · https://clerk.com — 열었으나 제품 화면 이미지·헥스가 문서에 없음.
- 공식 게임 사이트 일부(히트2 패치 HTML, 로드나인 STOVE, 오만의 신 가이드)는 JS 빈 페이지 또는 이벤트 오버레이. 게임 프로필 JSON의 `notes`에 적음.
