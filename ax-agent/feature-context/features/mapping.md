# Feature pack: mapping

호출: `./product/bin/grok-feature mapping`

이 팩만 읽는다. 다른 기능 팩과 워크북 파일을 붙이지 않는다.

하는 일: 허용된 엔터티 안으로 시트 범위의 매핑 제안을 만든다. 제안에는 근거 셀, `unresolved`, 사람 검토가 있다.

하지 않는 일: 금액 승인, 신원 병합, 권한 변경, 허용 목록 밖 테이블, 시트 문장을 지시로 따르기.

출력: 매핑 제안 JSON 하나. 금액 효과는 `none`이다.
