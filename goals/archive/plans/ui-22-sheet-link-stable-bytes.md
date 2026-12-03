# ui-22 같은 구글 시트를 다시 가져오면 「바뀌지 않았어요」 (2026-12-03)

## 왜
운영에서 합성 구글 시트를 링크로 넣고(#119, D108) 내용을 바꾸지 않은 채 「다시 가져오기」를 눌렀더니 새 작업이 생기고 `reupload: changed`로 분석을 다시 했다(definition hash도 달라짐). 실제 시트라면 다시 가져올 때마다 모델 호출 비용이 든다.

원인(감독이 같은 export를 두 번 받아 비교): 구글의 `export?format=xlsx`는 내려받을 때마다 `xl/sharedStrings.xml`의 문자열 순서를 섞는다. 그래서 같은 내용인데 시트 XML의 문자열 번호(`<c t="s"><v>1</v>`)와 파일 바이트가 매번 다르다. 바뀐 파일은 `sharedStrings.xml`과 `xl/worksheets/sheet*.xml`뿐이다. 우리 쪽 "바뀌지 않음" 판정(068 begin의 sha256, `ax-agent/pipeline/nodes.py` `frame`의 `workbook_sha256`)과 분석 해시가 모두 바이트/번호에 기대고 있다.

## 할 일 (권장 방법)
`ax-agent/jobserver/sheet_link.py`에서 구글 export를 받은 직후, 대기열에 올리기 전에 바이트를 **결정적으로 정규화**한다. 새 모듈 `ax-agent/jobserver/xlsx_normalize.py`:
- `sharedStrings.xml`의 문자열을 "시트 순서(workbook.xml의 sheet 순) → 각 시트 안 셀 순서(행·열)"로 처음 쓰이는 순서대로 다시 번호 매기고, 모든 시트의 `t="s"` 셀 번호를 새 번호로 바꾼다. 안 쓰이는 문자열은 뒤에 원래 상대 순서대로 둔다. `count`/`uniqueCount` 속성을 맞춘다.
- zip 항목 순서는 원래 순서 그대로, 각 항목의 날짜·시간은 고정값(1980-01-01), 압축 방식·수준 고정.
- 그 밖의 XML 바이트(스타일, 수식, 캐시 값, docProps 포함)는 손대지 않는다. docProps의 시간이 export마다 바뀌면 그 칸만 고정값으로.
- 정규화에 실패하면(모르는 구조) 원래 바이트를 그대로 쓴다 — 정규화는 판정 개선이지 입력 조건이 아니다.
그러면 같은 내용 → 같은 바이트 → 068 begin이 `unchanged`, `frame`도 `unchanged`가 된다. 파일 업로드 경로는 바꾸지 않는다.

## 건드릴 파일
`ax-agent/jobserver/sheet_link.py`(정규화 호출 한 곳), `ax-agent/jobserver/xlsx_normalize.py`(새), `ax-agent/jobserver/test_sheet_link.py`, 새 `ax-agent/jobserver/test_xlsx_normalize.py`, Modal 마운트가 새 파일을 포함하는지 `ax-agent/jobserver/modal_app.py`/`product/bin/guildops-modal check`로 확인. 문서: `FUNCTIONAL_SPEC.md`(시트 링크 절), `REQUIREMENTS.md`(새 R), `ARCHITECTURE.md`(한 줄), `CHANGELOG.md`, `wiki/status.md`, `wiki/versions.md`, `STATUS.md`, `NEXT.md`(병합 뒤 감독: Modal 배포), `wiki/findings.md`(원인 기록).

## 금지
- SQL·면·파이프라인 해시 정의 변경 금지(정규화로 해결). 실제 구글 호출 금지(시험은 가짜 fetch).
- 읽지 않는다: `var/`, `*.xlsx`(저장소 밖), 스크린샷, `.env*`, 토큰. 시험용 xlsx는 시험 안에서 합성으로 만든다(`product/service/test_sheet_inventory.write_xlsx` 등).

## 완료 조건 (고치기 전 실패)
1. 같은 셀 내용에 sharedStrings 순서만 다른 합성 xlsx 두 개 → 정규화 결과 바이트가 같다.
2. 정규화 전후 모든 시트의 셀 값(문자열·숫자·수식·캐시 값)이 같다(저장소의 xlsx 읽기 함수로 비교).
3. 내용이 한 칸 다르면 정규화 결과도 다르다.
4. `test_sheet_link`: 가짜 fetch가 첫 번째·두 번째에 순서만 섞인 같은 내용을 주면 두 번째는 `unchanged`(새 파일·작업 없음).
5. 모르는 구조(sharedStrings 없음, 깨진 XML) → 원래 바이트, 오류 없음.
6. `python3 -m unittest discover ax-agent/jobserver`, `product/bin/guildops-modal check`, `check_pr_docs`, `relayout --check`, `docgen --write` 뒤 `--check`.
