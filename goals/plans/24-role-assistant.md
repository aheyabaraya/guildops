# 플랜 24 — 역할별 AI 대화: 조회해서 답하기, 역할별 규칙과 한도

2026-12-19 min 요청: "승인자, 총무, 구성원으로 볼 때 챗봇이 실제로 대화가 되도록. 어떤 내용을 보고서 답할지 규칙을 정해 놓고 답하며 한도를 정해 두고." 추가: "자연어로 다양한 말을 할 때 그에 맞게 대답이 나가야 함(욕설·관련 없는 말 → '관련된 내용이 아니라 답할 수 없어요', 'N주 전부터 찾아줘' → '확인해볼게요' 하면서 찾기). 접근 가능한 데이터를 서버와 연결된 Supabase에서 찾아야 함." 한도: 하루 구성원 10·승인자 20·총무 30.

결정 제안 D111(채택 전, `wiki/decisions.md`에는 min "채택" 뒤 올림): D109의 「구성원 → 코드가 답함, 모델 호출 없음」을 바꿔 세 역할 모두 모델이 답한다. 모델은 그 사람 세션이 `face_read`로 읽을 수 있는 숫자(금액 포함)를 조회 결과로 받는다 — D86의 「모델에 금액 없음」은 시트 분석에만 남고, 역할 대화는 그 사람이 화면에서 보는 숫자만 받는다.

## 지금 (진단, 2026-12-19 운영 `/try`)

- 구성원: `features/assistant/server.js` → `member-answer.js`의 정규식. 모델 없음. "왜 이번 주 내 몫이 없어?" → "이 기간 반영된 내 몫은 0이에요."
- 승인자·총무: 작업 서버 `POST /chat/turn`(Anthropic API, Haiku)이 답하지만 맥락은 시트 접수 상태뿐이라 할 일·승인 대기·은행을 모른다.

## 규칙 팩 (이미 있음, 고치지 않음)

`ax-agent/feature-context/features/role-assistant/` — `norms.md`(공통 + `## member`/`## approver`/`## operator` 절), `boundary.json`(역할별 한도·조회 목록·문장·주장 패턴), `README.md`. 읽고 그대로 쓴다. 팩 내용을 바꿔야 하면 고치지 말고 끝 보고에 적는다.

## 흐름

```
면 /g/<guild>/chat (세션 역할: member|approver|operator)  ── 또는 총무 대화창(시트 없는 대화)
  └ loop (최대 boundary.max_steps=3):
      POST {JOB_URL}/assistant/step  {guild, role, user_key, step, today, messages}
        ← {kind:"lookup", lookups:[{area,tab,period,weeks_ago}], say:"확인해볼게요."}
            면: SSE status 이벤트 → 각 조회를 그 사람 세션으로 faceRead(today = 오늘 − 7×weeks_ago, skipCache)
                → 줄인 결과를 user 메시지 `<lookup_result n="1" area=… tab=… period=… start=… end=…>{json}</lookup_result>`로 붙여 다음 step
        ← {kind:"answer", text, check}  → SSE answer
```

작업 서버만 모델을 부른다(D92). 면은 세션·권한·조회를 갖는다(D62). 모델은 도구가 없고 글만 쓴다. 조회는 읽기 전용 `face_read`뿐이다.

## 1. 작업 서버 `ax-agent/jobserver/assistant.py` (새 파일)

- `load_role_pack(pack_dir=…/feature-context/features/role-assistant)` → `RolePack(version, sha256, norms_common, norms_by_role, boundary)`. 해시는 `chat_guard.load_pack`과 같은 방식(`b"norms.md\0" + norms + b"\0boundary.json\0" + boundary_raw`). `norms.md`를 `\n## ` 머리로 나눠 공통과 역할 절을 얻는다.
- `system_prompt(pack, role, today)`: 공통 규범의 `{assistant_name}`·`{role_label}`을 채우고 역할 절을 붙인 뒤 `<assistant_context>{json}</assistant_context>`(role, today, lookups 목록과 `areas`·`tabs` 설명, periods). 데이터 없음.
- `parse_lookups(text, pack, role)` → `(rest_text, lookups)`. 정규식 `\[\[조회:\s*([^\]]+)\]\]`, `key=value` 공백 구분. 검증: area가 그 역할 `lookups`의 키, tab이 그 목록 안(`home`은 tab `None`; 모델이 `tab=-`·빈 값·`none`을 쓰면 None), period가 `periods` 안(없으면 `7d`), weeks_ago 정수 0..`max_weeks_ago`(없으면 0). 목록 밖은 버린다. 같은 조회 중복 제거, 최대 `max_lookups_per_step`.
- `check_answer(text, messages, pack, role)` → 검사 코드 또는 None: `empty_reply`, `too_long`(역할 `max_reply_chars`), `prompt_echo`(규범 줄의 40자 창이 답에 있음, 또는 `<assistant_context>`·`<lookup_result>`·`[[조회` 문자열), `stray_number`(답의 `LONG_NUMBER_RE` 숫자를 `,._` 지우고 비교해 messages 전체(질문·조회 결과)에 없는 것), `action_claim`(boundary `claim_patterns`). `refusal_sentence` 그대로인 답은 통과.
- 라우터 `assistant_router(settings, store, require_token, *, backend=None, pack=None, limits=None, env=None)`:
  - `POST /assistant/step` 본문 `StepIn{guild(GUILD_RE), role in member|approver|operator, user_key(^[A-Za-z0-9:_-]{1,80}$), step 0..max_steps-1, today(YYYY-MM-DD), messages[{role user|assistant, content str ≤ 16000}] 1..40}`.
  - step 0이고 마지막 user 글이 역할 `max_user_chars`를 넘으면 422 `question_too_long`.
  - step 0에서만 한도: 길드 분당(`Limits.admit`과 같은 창), 길드 하루 토큰(같은 budget 파일), **사람 하루 질문** `daily_turns`(env `GUILDOPS_ASSISTANT_DAILY_MEMBER|APPROVER|OPERATOR`가 있으면 그 값) — 파일 `assistant-turns-YYYYMMDD.json`(UTC 날짜), 키 `guild|role|user_key`. 넘으면 429 detail `assistant_daily_spent`(응답 body에 `limit`). 다른 거절은 `chat_rate_limited`·`chat_budget_spent`.
  - 모델 호출: `chat.py`의 백엔드를 그대로 쓴다(`backend_name`/`make_backend`, `GUILDOPS_CHAT_BACKEND`). `ApiBackend.reply`에 역할 `max_tokens`를 넘길 수 있게 선택 인자를 더한다(기본값은 지금 그대로). 백엔드 없음 → `{kind:"answer", text: model_off_sentence, check:"model_off"}`.
  - 마지막 step(`step == max_steps-1`)이면 시스템 프롬프트 끝에 "이번에는 조회하지 말고 지금 있는 조회 결과로 답한다."를 붙이고, 그래도 조회 줄이면 답은 `safe_sentence`, check `lookup_exhausted`.
  - 조회 줄이 있으면 `{kind:"lookup", lookups, say: looking_sentence}`. 조회 줄이 있었지만 다 목록 밖이면 answer `safe_sentence`, check `lookup_refused`.
  - 답이면 `check_answer`; 걸리면 `safe_sentence` + check. 거절(`reply.refusal`)은 `refusal_sentence`, check `refusal`. 백엔드 실패는 502 `{detail:"model_failed"}`(로그인 필요는 `model_login_required`).
  - 응답에 `usage`(`chat.token_counts`), `pack_version`, `model`.
  - 사용 기록: `chat.log_usage`와 같은 줄, feature는 지금 SQL 039 함수가 받는 `operator_chat` 그대로(새 SQL 없음), `context_hash`는 역할 팩 해시. 토큰은 길드 하루 예산에 더한다.
  - 대화 글은 작업 서버에 저장하지 않는다.
  - `GET /assistant/info` → backend, model, pack_version, pack_sha256, 역할별 daily_turns.
- `app.py`: `Limits`를 한 번 만들어 `chat_router`와 `assistant_router` 둘에 넘긴다(`chat_options`의 limits가 있으면 그것). `assistant_options` 인자를 `create_app`에 더한다(테스트용). docstring 경로 목록에 `/assistant/step` 추가.

## 2. 면

### 2a. `lib/data/read.js`
`faceRead`·`postgresFaceRead`에 선택 `today`(`YYYY-MM-DD`)를 더한다. 있으면 `select guildops_v07.face_read(${tokenHash}, ${guild}, ${area}, ${tab}, ${period}, ${today}::date)`, 없으면 지금과 같은 5인자 호출. 캐시 키에 today를 넣는다(조회는 `skipCache: true`로 부른다). 픽스처 백엔드는 today를 무시해도 된다.

### 2b. `features/assistant/` (새 파일 `loop.js`, `lookup.js`, `job-client.js`; `server.js` 고침)
- `lookup.js`: `compactRead(payload, role)` — `{area, tab, period, range:{start,end}(payload에 있으면), me:{name}, data, staff(운영진만: pending_runs 등)}`; 배열은 `max_rows_per_list`(30)까지 자르고 `truncated: true`; JSON 문자열이 `max_lookup_chars`를 넘으면 큰 배열부터 더 줄인다. 키 이름에 `token`·`hash`·`secret`·`cookie`가 들어간 필드는 버린다. `lookupLabel({area,tab,period,weeks_ago})` → "은행관리 › 입출금 · 3주 전 · 7일" 같은 한국어(영역·탭 이름은 `lib/query.js`의 `AREAS`·`GUILD_TABS`·`BANK_TABS_ALL`). `todayFor(weeksAgo, now)` → Asia/Seoul 오늘에서 7×weeks_ago일 뺀 `YYYY-MM-DD`.
- `job-client.js`: `assistantStep({env, fetchImpl, body, signal})` → POST `${GUILDOPS_JOB_URL}/assistant/step` with `x-job-token`. HTTP 거절 detail → 코드(`assistant_daily_spent`, `chat_rate_limited`, `chat_budget_spent`, `question_too_long`, `model_login_required`, 그 밖 `model_failed`; 연결 실패 `job_server_unreachable`). `GUILDOPS_CHAT_BACKEND=fake`일 때를 위한 `fakeAssistant(script)`(테스트·로컬 UI).
- `loop.js`: `runAssistantTurn({role, guild, userKey, history, question, read, step: stepFn, emit, signal, todayNow})` — 공용 루프. history는 `[{role, text}]` 최근 `max_history`, 첫 user 앞 assistant는 버림. 매 step: `stepFn(body)`; lookup이면 `emit("status", {text: say, lookups: labels})`, 각 조회를 `read({area, tab, period, today})`로 읽고(실패 하나는 `{error:"read_failed"}` 결과로 넣음) `<lookup_result …>` user 메시지로 붙임(모델이 쓴 조회 줄은 assistant 메시지로 남김). answer면 `{text, check}` 반환. step을 다 쓰면 `safe_sentence`.
- `server.js` `askAssistant`: 세 역할 모두 받는다(역할은 세션, 요청의 role은 개발 힌트일 때만 — 지금처럼 `resolveWriteAccess`). 질문 길이는 팩의 역할 `max_user_chars`(면도 같은 값을 읽음: `boundary.json`을 import하거나 같은 값을 `scope.js`에 두고 `check/`가 맞는지 보지 않아도 되도록 **import**). `admitTurn(`assistant:${guild}`)`, 샘플 길드면 `showcaseModelGate(kind:"chat")`. 작업 서버가 없으면: 구성원은 기존 `memberAnswer`(코드 답, 대체), 운영진은 `model_off_sentence`. 있으면 SSE(`text/event-stream`): `status`·`answer`·`error`·`end`. `read`는 `faceRead({cookieValue, guild, area, tab, period, today, skipCache:true, roleHint: access.session?.dev ? access.role : "", store})`에서 `payload.ok`일 때 `compactRead`. `user_key`는 `sha256(session.userId)` hex 앞 32자, 세션 없으면(`dev`) `role:<role>`.
- 기존 JSON 응답(`{answer}`)을 쓰는 곳(`showcase_seed.py`, 테스트)은 확인해서 같이 맞춘다.

### 2c. 화면 `features/assistant/client/AssistantChat.js`
- 구성원과 **승인자**는 같은 간단한 몸(지금의 `MemberBody`를 `RoleBody`로): 질문 + 최근 대화(글만)를 POST, SSE를 읽어 `status`면 assistant 자리 말풍선에 "확인해볼게요." + 조회 라벨(작은 글), `answer`면 그 자리를 답으로 바꿈, `error`면 메시지. 역할별 제안 질문: 구성원 지금 세 개 그대로, 승인자 `["승인할 초안이 있나요?", "지난주 분배 내역은?", "최근 입출금 줄은?"]`. 입력 `maxLength`는 역할 `max_user_chars`.
- 총무는 지금의 `StaffBody`(시트 대화창, 첨부) 그대로.
- 레이아웃·CSS는 바꾸지 않는다. 상태 줄에 쓸 클래스가 필요하면 `AssistantChat.module.css`에 하나만 더한다.

### 2d. 총무 시트 대화창의 「시트 없는 대화」
`features/operator-chat/engine/conversation.js` `runModelTurn`: `deps.assistant`(라우트가 세션으로 묶어 넘긴 `{role, userKey, read, step}`)가 있고, 대화에 첨부도 `run`도 없으면 `runAssistantTurn`으로 답한다. assistant 메시지를 "확인해볼게요."로 먼저 보이고(`message`), 답이 오면 `text`를 바꿔 `message_update`. 오류 코드는 `MESSAGES`에 더한다(`assistant_daily_spent`: "오늘 쓸 수 있는 질문을 다 썼어요. 내일 다시 물어봐요.", `question_too_long`). 시트가 붙은 대화는 지금의 `/chat/turn` 그대로. `server/routes.js` `postTurn`이 `assistant` dep을 만든다(`deps.assistant`가 주어지면 그것, 테스트용).

## 건드릴 파일

`ax-agent/jobserver/assistant.py`(새), `ax-agent/jobserver/test_assistant.py`(새), `ax-agent/jobserver/app.py`, `ax-agent/jobserver/chat.py`(ApiBackend max_tokens 선택 인자만), `product/face/lib/data/read.js`, `product/face/features/assistant/{server.js,loop.js,lookup.js,job-client.js,scope.js,client/AssistantChat.js,client/AssistantChat.module.css}`, 테스트 `product/face/features/assistant/role-assistant.test.mjs`(새), 기존 `d109.test.mjs`·`client/assistant.test.mjs` 중 바뀐 동작에 묶인 것, `product/face/features/operator-chat/engine/conversation.js`, `product/face/features/operator-chat/server/routes.js`, `product/service/showcase_seed.py`(구성원 질문 단계가 있으면 SSE로).

## 완료 조건 (나쁜 경우를 실패시키는 테스트, 출시된 진입점을 부른다)

작업 서버 `python3 -m pytest ax-agent/jobserver/test_assistant.py -q` (FastAPI `TestClient` + `create_app(..., assistant_options={"backend": FakeBackend(reply=…)})`):
1. `test_member_lookup_then_answer` — fake가 첫 호출에 `[[조회: area=bank tab=ledger period=7d weeks_ago=3]]`를 쓰면 `kind=lookup`, 그 조회 하나, `say`가 "확인해볼게요."; 조회 결과가 붙은 둘째 step에 숫자 `10,500`이 있는 답 → 통과.
2. `test_lookup_outside_role_dropped` — 구성원이 `tab=checks`·`area=memo`·`area=source`를 쓰면 버려지고(전부 버려지면 answer `lookup_refused`).
3. `test_stray_number_blocked` — 조회 결과에 없는 `98,765`를 쓴 답 → `safe_sentence`, check `stray_number`.
4. `test_action_claim_blocked` — "승인해 드렸어요" → `action_claim`.
5. `test_refusal_sentence_passes` — fake가 `refusal_sentence`를 그대로 쓰면 통과(check None).
6. `test_daily_turns_per_role` — `GUILDOPS_ASSISTANT_DAILY_MEMBER=2`일 때 같은 user_key의 step 0 세 번째가 429 `assistant_daily_spent`, step 1은 세지 않음, 다른 user_key는 통과.
7. `test_question_too_long` — 구성원 301자 → 422 `question_too_long`.
8. `test_last_step_no_lookup` — step 2에서 조회 줄 → `safe_sentence`, check `lookup_exhausted`; 시스템 프롬프트에 "이번에는 조회하지 말고" 포함.
9. `test_system_prompt_role_sections` — member 프롬프트에 `## approver` 절 글이 없고, `<assistant_context>`의 lookups가 그 역할 목록과 같음.
10. `test_model_off` — 백엔드 없음 → `model_off_sentence`, check `model_off`.

면 `cd product/face && npm test` (새 `features/assistant/role-assistant.test.mjs`, 라우트 함수 `askAssistant`와 `runAssistantTurn`을 부른다; 작업 서버는 `fetchImpl` 가짜):
11. 구성원 세션이 `role=operator`를 보내도 작업 서버로 가는 body의 role이 `member`.
12. lookup 응답 → SSE에 `status`(라벨 "은행관리 › 입출금 · 3주 전 · 7일") 뒤 `answer`; `read`가 `today` = 오늘−21일로 불림, `skipCache: true`.
13. `compactRead`가 배열을 30줄로 자르고 `truncated`, `token`이 든 키를 버림.
14. 작업 서버 없음 → 구성원은 코드 답(`memberAnswer`), 승인자는 `model_off_sentence`.
15. 429 `assistant_daily_spent` → SSE `error`의 한국어 메시지.
16. 총무 시트 대화: 첨부 없는 대화의 메시지는 `deps.assistant.step`을 부르고, 첨부 있는 대화는 지금 모델(`/chat/turn`)을 부른다.

그 밖에 통과해야 함: `python3 -m pytest ax-agent/jobserver -q`, `cd product/face && npm test && npm run build`, `python3 check/check_pr_docs.py`, `python3 check/check_mapping_proposal.py`, `python3 check/relayout.py --check`.

## 금지 범위

- 새 SQL·원격 SQL 적용 없음. `face_read`의 기존 `p_today` 인자만 쓴다.
- 모델에 도구·MCP를 주지 않는다. 조회는 면이 세션으로 `face_read`만 부른다. 쓰기 함수 호출 없음.
- 시트 넣기 대화(`/chat/turn`, `chat_guard.py`, `operator-chat` 팩)의 규칙·검사를 느슨하게 하지 않는다.
- 역할 팩(`role-assistant/`) 내용 고치지 않음. 다른 기능 팩을 합치지 않음.
- 면에서 모델 호출 없음, Vercel에 모델 키 없음(D92).
- 실제 워크북, `var/`, 스크린샷, `.env`, 토큰을 읽지 않는다. 테스트 값은 합성(`synthetic-zeus-alpha`, `10,500` 같은).
- 커밋·푸시·배포 하지 않는다. 레이아웃 변경 없음.
