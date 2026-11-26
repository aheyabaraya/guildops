# UI-04a · 전체 테스트의 전투력 픽스처 상태

실패는 `test_ui_home_missing_value_not_zero_and_no_draft` 하나다. 전체 suite에서 앞선 `test_operator_combat_power_confirm_inserts_snapshots`가 `c-alpha` 전투력을 222로 기록한다. 따라서 member 홈의 `#combat`은 실제 기록을 올바르게 보여 주는데 신규 테스트가 미연결을 기대한다. 승인자 `c-charlie`는 그 테스트에서 기록하지 않는다.

- `service/test_next_face.py`의 신규 UI-04 테스트만 수정한다. 기존 member 금액·입찰·권한 단언은 모두 유지한다. 미연결 전투력 단언 3줄의 regex 조회가 `/g/g-zeus?role=approver`의 렌더된 HTML을 보도록 옮긴다. 데이터 층과 제품 코드는 읽기 전용이다. 추가 신원이나 픽스처를 만들지 않는다.
- 예시 `unlinked = _visible(self.get("/g/g-zeus?role=approver"))` 뒤에 현재와 같은 `re.search(..., unlinked, re.S)`.
- 실제 워크북, var/, 스크린샷, .env, Downloads, 토큰, 자격증명과 환경변수는 읽지 않는다. 이 한 변경만 반영하고 종료한다. 브라우저·테스트·빌드는 감독자가 맡는다.
