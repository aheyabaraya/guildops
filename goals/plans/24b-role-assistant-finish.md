# 플랜 24b — 플랜 24 마무리 (실패와 남은 일만)

플랜 `goals/plans/24-role-assistant.md`의 첫 실행이 시간 초과로 멈췄다. 작업 서버(`ax-agent/jobserver/assistant.py`, `test_assistant.py` 12개 통과)는 끝났다. 손대지 말고 아래만 한다. 플랜 24의 금지 범위가 그대로 적용된다.

## 1. 문법 오류 (지금 면 시험 7 파일이 안 돈다)

`product/face/features/operator-chat/engine/conversation.js` `runTurn`의 새 인자 `assistant`가 같은 함수 안의 `const assistant = addMessage(...)`(첨부 가지)와 겹친다: `SyntaxError: Identifier 'assistant' has already been declared`. 인자 이름을 `roleAssistant`로 바꾸고 `runModelTurn`·`runAssistantModelTurn`까지 같은 이름으로 넘긴다. `message` 가지 끝의 `runModelTurn(...)` 호출에도 `roleAssistant`를 넘긴다(지금 retry 가지에만 있다). `handleTurn`이 받은 인자를 그대로 넘기는지 확인한다.

## 2. 라우트 연결

`product/face/features/operator-chat/server/routes.js` `postTurn`: `deps.roleAssistant`가 주어지면 그것, 아니면 작업 서버가 있을 때(`GUILDOPS_JOB_URL`·`GUILDOPS_JOB_TOKEN`, 또는 `GUILDOPS_CHAT_BACKEND=fake`) `features/assistant/`의 함수로 `{ role: gate.access.role, userKey, read, step }`을 만들어 `handleTurn`에 `roleAssistant`로 넘긴다. `read`·`userKey`·`step`은 `features/assistant/server.js`가 쓰는 것과 같은 함수를 import해 쓴다(같은 코드 두 벌 금지: 필요하면 server.js에서 export). 작업 서버가 없으면 `null`(지금 동작 그대로).

## 3. 면 시험 `product/face/features/assistant/role-assistant.test.mjs` (새)

플랜 24 완료 조건 11–16을 그대로. 출시된 진입점(`askAssistant`, `runAssistantTurn`, `compactRead`, `handleTurn`/`postTurn`)을 부르고, 작업 서버는 `fetchImpl` 가짜, 읽기는 가짜 `read`. 합성 값만.

## 4. 기존 시험·시드

- `cd product/face && npm test`가 모두 통과해야 한다(이 브랜치 전 main은 821 통과 0 실패). 바뀐 동작에 묶인 기존 기대(`d109.test.mjs`, `client/assistant.test.mjs`: 승인자가 이제 `RoleBody`, `/g/<guild>/chat`이 SSE)는 새 동작에 맞춘다. 구성원 답이 운영진에게 새지 않는다는 기대는 지우지 않는다.
- `product/service/showcase_seed.py`가 `/g/<guild>/chat`의 JSON `answer`를 읽으면 SSE를 읽게 맞추고 `python3 -m unittest product.service.test_showcase_seed`를 통과시킨다.
- `python3 -m unittest product.service.test_next_face`: main에서도 실패하던 D108·D109 문구 기대(NEXT.md에 적힌 9개)는 그대로 두되, 이 변경으로 새로 실패하는 것은 없어야 한다. 실행 전후 실패 이름 목록을 보고에 적는다.

## 5. 검사

`cd product/face && npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`, `python3 check/relayout.py --check`, `cd ax-agent && ../.venv/bin/python -m unittest jobserver.test_assistant jobserver.test_chat`.

문서(FUNCTIONAL_SPEC·REQUIREMENTS·ARCHITECTURE·NEXT·STATUS·CHANGELOG·wiki)는 고치지 않는다(감독 세션이 한다). 커밋·푸시 금지.
