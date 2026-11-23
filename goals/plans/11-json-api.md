# 플랜 11 — dashboard_view JSON

**상태: 열림. 플랜 10이 끝나기 전에 코드를 치지 않는다.** 작업 단위 `dashboard_json`. Next가 읽는 값은 지금 `dashboard_view`와 같다.

## 이 세션에서 꼭 고려할 것

- JSON은 `service/pipeline.py` `dashboard_view`가 이미 만드는 딕셔너리다. 새 금액을 만들지 않는다.
- 멤버십이 없으면 `allowed: false`이고 금액 표가 없다. 다른 길드도 같다.
- 구성원 JSON에 초안 금액·엔빵 폼 필드가 있으면 실패다. `work_runs`는 총무·승인자만.
- 조회 GET은 시트를 열지 않는다. 연결 메타만 본다.
- Discord 로그인은 이 플랜이 아니다. 지금은 테스트 역할 `actor`다.
- 테스트는 출시 진입점을 호출한다. JSON을 테스트 안에서 다시 조립하지 않는다.

## 이 플랜에서 할 일

1. Next가 부르는 JSON 진입점을 둔다. 본문은 `dashboard_view` 결과다.
2. 역할별로 같은 뷰를 쓰되, 구성원에게 초안 키를 빼거나 빈 값으로 둔다. 지금 HTML이 숨기는 것과 같다.
3. Recap·combat·week_raids·roster·contribution·bank_tab·review·sheet_connected를 칸 이름과 맞춘다.
4. 챗봇 POST는 칸 요약만 받는다. 승인·원장·병합은 거절한다. 기존 `service/chat.py` 경계를 유지한다.
5. 검사: 다른 길드 403, 구성원 초안 없음, 반영된 몫만 Recap.

## 완료

로컬 Next가 JSON으로 7일 칸을 채우고, 구성원 응답에 초안이 없고, `dashboard_view`와 필드가 같으면 완료다. Postgres 함수는 12다.
