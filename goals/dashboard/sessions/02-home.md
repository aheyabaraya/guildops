# 세션 02 — 길드 홈

이 세션은 길드 홈만 만든다. 일정 화면의 입력 폼, 엑셀 적재, 배포는 만들지 않는다. 세션 01의 `dashboard_view`가 있어야 한다. 없으면 멈추고 그 사실을 보고한다. 조회를 화면 안에 다시 구현하지 않는다.

## 읽을 것

1. `goals/dashboard/PLAN.md` 6절과 7.1–7.4, 7.6.
2. `service/web.py`의 현재 홈. 그 목록형 본문은 교체한다.
3. 세션 01이 추가한 `dashboard_view`.

브랜치 이름은 `service/dashboard-02`다. 세션 01 브랜치 위에서 시작한다. `ax-agent/`는 수정하지 않는다.

## 만들 것

`GET /`는 게임 셋 zeus, lordsnine, hit2와 각 길드의 구성원 링크만 둔다. 세 길드의 예산과 잔여를 이 페이지에 나열하지 않는다.

`GET /g/{guild_id}?actor=`는 `dashboard_view`의 결과만 그린다.

길드 홈의 본문은 네 덩어리다.

- `#mast`: 게임, 길드, 기간, 역할 한국어, 테스트 세션 고지 한 줄, 역할 링크, 게임 링크.
- `#mine`과 `table#mine-table`: 열은 날짜, 일정, 내 상태, 내 금액, 근거. 근거는 시트와 칸만. 행이 없으면 “반영된 내 몫이 없습니다.” 길드 잔여가 있으면 표 아래 “길드 잔여 {n}”.
- `#month`와 `table#month-table`: 열은 날짜, 일정, 종류, 들어온 곳, 참석, 미체크, 예산, 잔여, 상태. 들어온 곳은 `시트` 또는 `이후 입력`만이다. 일정 이름은 `/g/{guild}/e/{event_id}?actor=`로 간다. 그 주소는 세션 03 전에 열려도 된다. 세션 03 전에는 일정 이름과 “이 일정 화면은 다음 세션에서 연다”는 한 줄을 허용한다. 금액 표를 일정 페이지에 미리 만들지 않는다.
- `#review`와 `table#review-table`: 열은 항목, 상태, 이유, 출처. 상태는 `미해결`. 금액 열은 없다.

상태 글자는 `PLAN.md` 7.3과 7.6만 쓴다. 본문에 `unresolved`, `draft`, `review_required`를 쓰지 않는다.

구성원 응답에는 `form`이 없다. 다른 길드 사람의 응답은 “이 세션은 {guild_id} 를 볼 수 없다.”이고 표가 없다.

스타일은 한 블록이다. 표 테두리, 여백, 머리글 구분이 있어야 한다. 외부 폰트와 스크립트는 없다. 새 프레임워크는 없다.

기존 20개 테스트를 통과시킨다. `test_local_pages`가 목록형 문장만 보면, 그 단언을 이 절의 표 id와 구성원 격리로 바꾼다. `python3 -m service.cli`의 `remainder_minor: 1`과 `other_guild: denied`는 유지한다. 코드를 바꾸면 GuildOps `CHANGELOG.md`와 위키 상태, 결정, 버전의 이 세션 절만 고친다. `VERSION`은 올리지 않는다.

## 검증

```
python3 -m unittest -v service.test_pipeline service.test_scenario_month service.test_local_service
```

그 다음 출시 진입점으로 서버를 띄운다. 포트는 8765가 비어 있을 때만 `./bin/guildops serve`다. 다른 작업이 8765를 쓰면 테스트가 쓰는 임시 포트의 같은 핸들러로 확인한다.

확인할 응답:

- `GET /`에 zeus, lordsnine, hit2가 있고 `예산 100`이 없다.
- 구성원 `/g/g-zeus?actor=u-zeus-mem`에 `#mine-table`, `#month-table`, `#review-table`이 있다. 내 정산에는 33과 30이 있고 다른 캐릭터 금액은 없다. 전체 표에 예산 100과 잔여 1이 있고, `시트`와 `이후 입력`이 둘 다 보인다. `form`이 없다. 다른 길드 이름이 금액과 함께 없다.
- `/g/g-zeus?actor=u-lords-mem`에 예산 100이 없다.

브라우저에서 구성원 홈을 연다. 표 세 개가 보이고, 본문이 주차 문장 목록이면 실패다. 콘솔 오류가 있으면 실패다.

## 보고

- 브랜치, 커밋
- unittest 마지막 두 줄
- 구성원 HTML에서 표 id 세 개가 있다는 명령 출력
- 브라우저에서 본 것. 스크린샷 경로가 있으면 적는다.
- `git diff --name-only`

## 하지 않는 일

일정 입력, 승인 버튼, 분배 계산의 재구현, 엑셀, Discord, 배포, `VERSION` 상승, 부록 금액을 화면에 하드코딩하는 것.
