# Feature pack: role-assistant

역할별 AI 대화(D111 제안, 2026-12-19 min 요청 "승인자, 총무, 구성원으로 볼 때 챗봇이 실제로 대화가 되도록, 어떤 내용을 보고서 답할지 규칙과 한도를"). 플랜 `goals/plans/24-role-assistant.md`. 시트 넣기 대화(`operator-chat`, D92)와 다른 팩이다. 두 팩을 합치지 않는다.

버전은 `boundary.json`의 `version`, 해시는 `norms.md`와 `boundary.json` 바이트의 sha256(`jobserver/assistant.py`의 `load_role_pack()`). 해시는 호출마다 `model_usage_logs.context_hash`에 남는다.

## 누가 무엇을 보고 답하는가

| 역할 | 이름 | 조회할 수 있는 화면 | 하루 질문 | 질문 길이 | 답 길이 |
|---|---|---|---|---|---|
| 구성원 | 내 현황 AI | 내 현황, 길드관리(명단·참여 기록·기여), 은행관리(분배·판매·입출금) — SQL `face_read`가 자기 줄만 준다(D96) | 10 | 300자 | 600자 |
| 승인자 | 승인자 AI | 위 + 은행관리(지원·창고·검산), 승인 대기 초안(`staff.pending_runs`) | 20 | 1,000자 | 900자 |
| 총무 | 총무 AI | 승인자와 같음 | 30 | 4,000자 | 900자 |

하루 질문 수는 사람(세션 사용자)마다 센다. 길드 단위의 분당 6회·하루 토큰 20만(D92 `Limits`)은 시트 대화와 같이 쓴다. 환경 변수 `GUILDOPS_ASSISTANT_DAILY_MEMBER`·`_APPROVER`·`_OPERATOR`로 바꾼다.

## 넣는 것 (이것만)

1. `norms.md`의 공통 부분과 그 역할의 절(`## member` 등). `{assistant_name}`·`{role_label}`은 `boundary.json`의 역할 값으로 채운다.
2. `<assistant_context>`: 역할, 오늘 날짜(Asia/Seoul), 조회할 수 있는 영역·탭과 설명, 기간 목록. 데이터 줄은 없다.
3. 최근 12턴의 대화(글만).
4. `<lookup_result>`: 면이 그 사람의 세션으로 `face_read`를 부른 결과를 줄인 것(목록마다 30줄, 한 조회 12,000자). 모델이 조회 줄을 쓴 턴에만 들어간다.

워크북, 시트 원문(`원본 보기`), 기타메모, 다른 기능 팩, `.env`, 토큰은 넣지 않는다.

## 조회 (읽기 전용)

모델은 도구를 갖지 않는다. 답 대신 `[[조회: area=… tab=… period=… weeks_ago=…]]` 줄을 쓰면, 작업 서버가 목록 안의 것만 골라 면에 돌려주고, 면이 그 사람의 세션으로 `face_read(…, p_today = 오늘 − 7×weeks_ago)`를 부른다. 권한은 SQL이 세션으로 정한다(D62). 한 턴에 모델 호출은 최대 세 번, 호출마다 조회 최대 세 개. 마지막 호출에서는 조회를 받지 않는다.

## 출력 검사

작업 서버가 보이기 전에 검사한다: 빈 답, 너무 긴 답, 규범 되풀이, 조회 결과·질문에 없는 세 자리 이상 숫자(`stray_number`), 했다·하겠다는 동작 주장(`claim_patterns`, `action_claim`), 답에 남은 조회 줄. 걸리면 `safe_sentence`와 검사 코드만 보인다.

이 파일을 바꾸면 `boundary.json`의 `version`을 올린다.
