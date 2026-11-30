# 갈래 C · 총무 AI 대화창 (안에 ax-agent)

브랜치 `feat/v3-c-operator-chat`, worktree `../guildops-wt-c-chat`. 먼저 `goals/streams/README.md`(공통 규칙)를 읽는다. 이 갈래는 **별도 기능**으로 먼저 만들고, 플랫폼 연결은 나중에 한다(min 지시).

## 목표
총무가 **Claude 앱에서 대화하는 것과 같은 UI**로:
1. 길드 관리에 쓰던 엑셀을 대화창에 넣는다(파일 첨부).
2. 대화 안에서 ax-agent(갈래 A의 그래프)가 돈다 — 단계 진행(전수 조사→검사→계산 정의→분류→검토), 결과 요약, **미정·불일치 항목을 대화로 묻고 답한다**, 공통 기준 세 묶음(D84: 보탐·공성 공동 콘텐츠 / 참여 / 은행 + 기타)으로 어떻게 분류할지 제안·예시 템플릿을 보여 준다.
3. 시트가 없는 신생 게임 총무는 대화로 바로 표준 템플릿을 받아 시작한다(템플릿 자체는 마무리 뒤 — 메모 PR. 이 갈래는 대화 흐름과 자리만).
4. 결과(분류표·검사 요약)를 CSV로 받는다.
5. 예시 세 시트 밖의 양식에도 대응한다(그래프가 모르는 것을 정직하게 미정으로 남기고 대화로 해소).

## UI (Claude 앱과 같은 사용감)
- 왼쪽 대화 목록(길드별·시트 작업별), 가운데 대화(말풍선, 답이 실시간으로 이어짐), 아래 입력창(여러 줄, 파일 첨부, 보내기·멈춤), 첨부 파일 칩, 단계 진행 카드(접힘), 결과 표 카드, 확인 버튼 카드(확정은 에이전트 검토 규칙 D82와 서버 검증을 따른다). 375px에서 한 열.
- 디자인 토큰은 기존 `DESIGN_SPEC.md`와 맞추되 대화 화면 구조는 Claude 앱 패턴.

## 서버
- Next 라우트(대화 메시지 저장·스트리밍)와 Anthropic API. 모델은 최신 Claude(예: `claude-sonnet-5-5`, 비용 민감 단계는 `claude-haiku-5-5`) — 실제 선택은 claude-api 스킬 기준으로.
- 그래프 호출은 갈래 A의 함수(작업 서버의 `POST /jobs`)를 쓴다. A가 준비되기 전에는 **가짜 그래프**(합성 단계 이벤트)로 UI·흐름을 만든다.
- 모델 입력은 노드·작업 단위 팩 규칙(`context_for_node.py --render`)과 허용 목록 가림(D81)을 그대로. 대화 기록에 실제 이름·금액이 모델로 가지 않게 한다(시트 글은 가린 머리글·구조만, 사용자가 대화에 직접 친 글은 사용자 입력으로 다루되 저장·로그 정책을 둔다).
- 모델 호출 기록 `model_usage_logs`(D64). 키는 환경 변수.

## 하지 않는 것
- 그래프·엔진 자체(갈래 A), 플랫폼 화면 마감(갈래 B), 플랫폼 본 화면에 붙이기(나중).
- 대화가 금액을 계산·승인하거나 신원을 합치지 않는다.

## 완료 조건
- 로컬에서 대화창이 뜨고(가짜 그래프 또는 A의 그래프), 합성 워크북을 첨부해 단계 진행 → 미정 질문 → 답 → 확정 요약 → CSV 받기까지 된다.
- 프롬프트 토큰 검사 테스트, 스트리밍·멈춤·재시도·첨부 크기 제한 테스트, 375px.

## 진행 (이 갈래가 고친다)

순서: C1 엔진(가림·구조·가짜 그래프·프롬프트 검사·턴 처리·CSV) → C2 라우트(스트리밍·멈춤·재시도·첨부 제한) → C3 화면(Claude 앱 같은 대화, 375px) → C4 로컬 확인(합성 워크북 끝까지, 실제 워크북은 min 화면에서만).

- **C1 끝(2026-11-27).** `product/face/features/operator-chat/engine/`. 테스트 `node --test features/`(15개). 가림은 Python `redact_label`과 같은 벡터(`check/gen_operator_chat_vectors.py --check`, `check/test_operator_chat_vectors.py`).
- **C2 끝.** 라우트 `product/face/app/g/[guild]/operator-chat/api/`(목록·만들기, 읽기·지우기, `turn` SSE, `csv`). 처리 코드는 `features/operator-chat/server/routes.js` 하나이고 라우트 파일은 다시 내보내기만 한다. 총무·승인자만(구성원 404/403, 세션 없음 401), 쓰기는 같은 출처. 스트림 열기 전에 거절(413·400·404), 같은 대화 동시 턴은 `turn_busy`, 요청을 끊으면 모델이 멈추고 받은 만큼 `stopped`. 테스트 5개.
- **C3 끝.** 화면 `/g/[guild]/operator-chat`(플랫폼 메뉴에는 아직 안 붙임). 왼쪽 대화 목록, 가운데 말풍선·단계 카드(접힘)·분류 결과·정할 탭·확정·CSV, 아래 여러 줄 입력(Enter 보내기, Shift+Enter 줄바꿈, 한글 조합 중 Enter 무시)·`.xlsx` 첨부 칩·보내기/멈춤. 모델 글의 `T03`은 총무 화면에서 실제 탭 이름으로 바꿔 보인다. 767px 이하 한 열·목록 서랍, 375px 선택 버튼 두 열·터치 44px. 합성 워크북·가짜 모델로 1280px·375px 브라우저 확인: 콘솔 오류 0, 가로 넘침 0. 로컬 `claude -p` 스트리밍 한 번 확인(합성 질문).
- **C4 일부.** 실제 세 워크북 가림 검사(모델 호출 없음, 개수만 `wiki/findings.md`): 세 워크북 모두 잘림 0, 유출 0, 친 이름 40/40 가림. 2026-11-27 min 지시로 대화창 전용 읽기 한도를 늘렸다(`WORKBOOK_LIMITS`: 첨부 20MB, 압축 푼 시트 하나 96MB·합계 192MB·압축률 100배·항목 300, 탭 100, 행 20만, 열 4천; 1번 워크북 약 5초·약 350MB). 공용 기본값(`lib/zip.js`, `lib/intake/parse.js`)은 그대로이고 두 함수에 선택 인자만 더했다 — 플랫폼 `시트 넣기`(B)는 아직 옛 한도라 1번 워크북을 못 읽는다. 모델은 Haiku로 준비만 했다(실제 시트로 모델 대화는 아직 안 돌림). 남은 C4: min이 로컬 화면에서 실제 시트로 확인, A 그래프 연결.
- 로컬 실행: `cd face && npm run build && GUILDOPS_FACE_DEV_ROLE=1 GUILDOPS_FACE_BACKEND=fixture GUILDOPS_CHAT_BACKEND=fake npx next start --hostname 127.0.0.1 --port 3463` 뒤 `/g/g-zeus/operator-chat?role=operator`. 실제 모델은 `GUILDOPS_CHAT_BACKEND`를 빼면 로컬 `claude -p`.

## 연결 계약 (C가 쓰는 것)

- **그래프 이벤트(A → C).** `GUILDOPS_GRAPH_URL`이 있으면 `POST {url}/jobs` 본문 `{guild, game, workbook_ref, actor}` → `{job_id}`, 이어서 `GET {url}/jobs/{job_id}/events`의 NDJSON. 줄 하나가 이벤트 하나다: `{type:"stage", stage, status:"running"|"done"|"failed", summary?}`, `{type:"proposal", items:[{tab_id, bundle|null, status:"proposed"|"unresolved", basis:[허용 어휘]}]}`, `{type:"issue", issue:{kind, tab_id, apply:false, message}}`(값·이름 없음), `{type:"done", job_id}`. 단계 id는 `inventory`·`fidelity`·`calc_definition`·`triage`·`review`. 주소가 없으면 같은 모양의 가짜 그래프가 돈다. A가 다른 모양을 정하면 A 인계 문서의 연결 계약을 먼저 고치고 C의 `engine/graph.js`를 맞춘다.
- **모델 입력.** 시트에서 온 글은 불투명 id(`T01`), 허용 어휘 가림 라벨, 개수뿐이다. 엔진 목록 밖 함수 이름도 보내지 않는다(개수만). 총무가 친 글은 사용자 입력이지만 그 워크북에 있는 단어는 `[가림]`, 세 자리 이상 숫자는 `[숫자]`로 바꿔 보낸다. 마지막에 프롬프트를 검사해 시트 단어가 남거나 허용 목록 밖 라벨이 있으면 보내지 않는다(`prompt_leak_refused`·`prompt_label_not_allowlisted`).
- **모델.** 대화는 `claude-haiku-5-5`(2026-11-27 min "haiku가 일단 읽도록", `GUILDOPS_CHAT_MODEL`로 바꿈), effort `low`. 서버 쪽 거절 fallback은 그것이 있는 Opus·Sonnet·Fable에만 붙인다(Haiku 5.5에는 없음). 백엔드 `GUILDOPS_CHAT_BACKEND` = `anthropic_api`(배포 기본, 키는 환경 변수) | `claude_cli`(로컬 기본) | `fake` | `off`. 단계 진행·요약·질문·확정 문장은 결정론 문장이라 모델 없이도 흐름이 끝까지 간다.
- **공용 읽기 함수(B와 공유).** `inspectZip(buffer, limits)`·`assertZipLimits(entries, limits)`·`parseWorkbook(buffer, {zipLimits, maxSheets, maxRows, maxCols})`에 선택 인자를 더했다. 인자를 안 주면 이전과 같다. B가 시트 넣기 한도를 올리려면 대화창의 `WORKBOOK_LIMITS`를 같이 쓰면 된다.
- **호출 기록.** `model_usage_logs`의 `feature`는 지금 `other`다. DB 검사 제약(`product/db/v07/001_tenancy.sql`)에 `operator_chat`이 없어서다. 넣으려면 B(또는 min)가 제약을 고친 뒤 C가 바꾼다.
- **저장·로그 정책(제안, 채택 전).** 대화·첨부 워크북은 로컬 `var/operator-chat/`(git 밖)에만 둔다. 총무가 친 글과 실제 탭 이름은 그 로컬 파일에만 있고 모델로는 가린 글만 간다. 첨부는 대화별로 두고 대화를 지우면 같이 지운다. 사용량 기록은 개수만(`recordModelCall`이 내용 칸을 거절). 원격 저장(ax-guildops 표)은 플랫폼 연결 때 정한다.
- **확정.** 확정은 서버 검증(분석 끝, 미정 0, 돈 탭 버림 0, 이미 확정 아님)을 통과해야 되고 기록은 `ax-agent(chat)` 이름 + 답한 총무 + 검토 기록(이전→이후, 이유)이다(D82). 금액 적용은 하지 않는다.

## 세션 노트 2026-11-30 (main 병합)

#20은 옛 기준 브랜치(`feat/v2-sheet-fidelity`)와 옮기기 전 옛 폴더 구조 위에 있어 main과 문서 10개가 충돌했다. 감독 세션이 같은 변경을 `product/face/`·`wiki/sources/` 경로로 다시 적용해 #44로 main에 넣고 #20은 닫았다. 코드는 그대로다. main 어휘가 바뀌어 가림 벡터를 다시 만들었고(JS 가림 일치), `npm test`는 `lib/`과 `features/`를 둘 다 돈다. 옮긴 뒤 브라우저 확인은 하지 않았다. 화면은 플랫폼 메뉴에 아직 연결되어 있지 않다. min 결정 세 가지(플랫폼 시트 넣기 한도, `model_usage_logs.feature`의 `operator_chat`, 대화 저장 정책)는 그대로다.

다음 손(2026-11-30, 제안): 대화창을 ax-agent 작업 서버에 붙인다. 로컬은 `claude -p`, 배포는 Modal 작업 서버 안에서 모델을 부르고, MCP 대신 맥락만 준다. 지킴 네 층과 완료 조건은 `goals/plans/22-operator-chat-via-ax-agent.md`. 이 문서의 그래프 연결 계약(`POST /jobs`)은 배포된 작업 서버에서 501로 거절되므로 업로드 경로(`ingest_files` → `ingest_jobs`)로 바뀐다.

## 세션 노트 2026-11-30 (떠 있는 창)

min 지시로 대화창을 플랫폼 길드 화면 오른쪽 아래의 떠 있는 창으로 붙였다(총무·승인자만). 둥근 런처 → 둥근 창(접기·크게·닫기), 접힌 동안 답이 오면 빨간 점, Esc 접기·Tab 가둠·포커스 런처로, 760px 이하 아래 시트. 대화 상태·호출은 `client/useOperatorChat.js` 하나를 전체 화면과 창이 같이 쓴다. 서버·엔진은 손대지 않았다(플랜 22 세션 몫). 로컬 `claude -p`로 첨부·스트리밍·멈춤·다시 시도·접기·빨간 점을 브라우저에서 확인했다(개수는 `CHANGELOG.md` 같은 날 절). 화면 `screens/C-widget-1440-open.png`, `-1440-expanded`, `-1440-minimized-unread`, `-375-open`, `-375-minimized`, `-375-empty`(합성 데이터). 확인 못 한 것: 실제 휴대폰의 화면 키보드 위 입력창(데스크톱 375px 흉내만), 다크 모드 화면 캡처(토큰은 같이 씀, 내장 브라우저 다크에서 육안만).

## 세션 노트 2026-11-30 (플랜 22 구현, D92)

모델 호출을 작업 서버로 옮겼다. 위의 "연결 계약"의 `POST /jobs` + NDJSON 그래프와 면의 `anthropic_api`·`claude_cli` 백엔드는 없어졌다: 첨부는 업로드 대기열(`ingest_enqueue_upload` → `POST /jobs/wake` → `GET /jobs/{id}`), 자유 질문은 작업 서버 `POST /chat/turn`. 면의 `GUILDOPS_CHAT_BACKEND`는 이제 `fake`만 뜻이 있고, 작업 서버 쪽 `GUILDOPS_CHAT_BACKEND`(`local`·`api`·`none`·`fake`)가 모델을 고른다. `model_usage_logs.feature`는 `operator_chat`(039). 저장 정책은 D92(가린 글만). 남은 것: 배포 면의 대화 저장소(Vercel 파일 시스템은 읽기 전용이라 대화 목록·저장을 작업 서버로 옮겨야 배포에서 돈다), 작업 서버의 탭별 묶음 제안을 화면에 쓰기, 작업 서버가 깨는 동안의 "켜는 중" 표시. 자세한 표는 `goals/plans/22-operator-chat-via-ax-agent.md`.

