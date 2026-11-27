# V2-F4e · 저장소의 탭 이름 속 닉네임 제거
상태: 실행(2026-11-27). 근거: AGENTS "이름·금액을 커밋에 옮기지 않는다", D81, 감독자 점검(이전 세션부터 저장소 파일 6곳에 제우스의 `<닉네임> 작업시트` 탭 이름이 들어 있다).

## 할 일
1. 아래 파일에서 `<닉네임> 작업시트` 문자열을 없앤다. 닉네임은 이 플랜에 적지 않는다 — `git grep -n "작업시트"`로 찾고, `작업시트` 앞에 붙은 한 단어(공백 앞)가 대상이다. 감독자가 문서 2개(`wiki/sources/docs/SHEET_MERGE.md`, `wiki/sources/references/SHEET_ROLES.md`)는 이미 `(개인 이름) 작업시트`로 바꿨다.
   - `ax-agent/model-context/applications/guildops-service.json`: 그 시트 항목을 `{"name": "작업시트", "match": "name_contains", "game": "zeus", "destination": "review"}`로(배치 매칭이 계속 되게). `classify_frame.placement`가 `name_contains`를 지원하는지 확인(지원함).
   - `ax-agent/calc_real_expected.json`, `ax-agent/calc_real_structure.json`: 그 탭 이름을 `작업시트`(접두 없음)로. 두 파일을 쓰는 테스트(`ax-agent/test_calc_graph.py` 등)가 같은 기대로 통과하게 한다.
   - `product/service/test_frame_view.py`: 합성 탭 이름 `합성 작업시트`로.
2. 테스트 `test_repo_has_no_known_nickname_tabname`(신규, `check/` 또는 `ax-agent/` 테스트): `git ls-files` 전체에서 `작업시트` 앞에 한글 단어가 붙은 탭 이름이 `합성`·`(개인 이름)` 외에는 없음을 검사.
3. 실제 워크북·`var/` 읽지 않는다. 커밋·푸시·이력 재작성 금지.
통과 명령: `python3 -m unittest discover -s ax-agent -p 'test_*.py'`, `python3 -m unittest product.service.test_frame_view product.service.test_triage`, `python3 check/check_pr_docs.py`.

