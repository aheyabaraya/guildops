# 면 흐름 조사 (시각 잠금이 아니다)

**상태:** 조사. 레이아웃·색·자산을 복사하는 잠금이 아니다. 사람이 보는 보드는 `sources/references/ux-select.html`다.  
**요청일:** 2026-11-23. 추가 조사를 사람이 요청했다.  
**쓰는 곳:** 사람이 시각을 고를 때, 플랜 10이 칸을 놓을 때. 고른 시각은 이 파일이 아니다.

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

## 이 조사가 아닌 것

시각 선택, Next 구현, 공개 URL, 측정값. 채택된 처리는 `wiki/decisions.md` D44다.
