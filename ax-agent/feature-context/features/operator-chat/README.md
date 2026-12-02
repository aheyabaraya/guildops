# Feature pack: operator-chat

결정 D92(2026-11-30 min 채택, 플랜 22). 총무 AI 대화창의 규범(시스템 프롬프트)과 입력·출력 경계 목록. 버전은 `boundary.json`의 `version`, 해시는 `norms.md`와 `boundary.json` 바이트의 sha256(`jobserver/chat_guard.py`의 `load_pack()`). 해시는 대화 모델 호출마다 `model_usage_logs.context_hash`에 남는다(SQL 039).

## 넣는 것 (이것만)

1. `norms.md` — 모델에게 그대로 주는 지시(시스템 프롬프트 앞부분)
2. `<sheet_structure>` — 작업 서버가 단계마다 만든 읽기 전용 맥락: 단계·작업 상태, 탭 id(`T01`), 허용 어휘로 가린 탭 이름·머리글, 개수, 묶음 제안, 이슈 종류, 확정 여부. 데이터 줄·금액·이름은 없다.
3. 최근 20턴의 대화(총무 글은 워크북 단어 `[가림]`, 세 자리 이상 숫자 `[숫자]`로 가린 글)

워크북, 다른 기능 팩, 노드 팩, `.env`, 토큰, MCP 설정, 도구는 넣지 않는다. 모델은 글만 쓰고 동작은 서버가 상태로 그린 버튼(카드)이다.

## 경계 (`boundary.json`)

- `suspicious_patterns`: 지시처럼 보이는 탭 이름·머리글(대소문자 무시). 맞으면 그 글 전체를 `[가림]`으로 바꾸고 이슈 `suspicious_label`을 올린다. 글은 모델로 가지 않는다.
- `claim_patterns`: 확정·승인·반영·병합을 끝냈다거나 하겠다는 말. 맥락이 확정이 아니면 거절(`false_claim`). 확정된 맥락에서는 `confirm_claim_patterns`(확정만)이 허용된다. 승인·반영·병합 주장은 언제나 거절이다.
- `actions`: 답의 마지막 줄 `[[제안: …]]`에서 받는 id와 그 버튼이 보이는 상태. 목록 밖 id와 상태가 맞지 않는 id는 버린다.
- `safe_sentence`: 출력 검사에 걸린 답 대신 보이는 정해진 문장. 원래 답은 저장하지도 보이지도 않고 검사 코드만 남긴다. 막혀도 어디를 볼지는 말한다(v3: 구성원 몫은 내 현황·은행관리 › 정산 내역·개인 은행, 이름·전투력·참여는 길드관리 › 명단).
- `model_off_sentence`: 모델이 꺼진 백엔드(`none`, Modal에 API 키가 없을 때)의 정해진 답.

## 모델

`claude-haiku-5-5`(D92), effort `low`. 로컬 작업 서버는 `claude -p`(`--tools ""`, `--strict-mcp-config`, `--no-session-persistence`, 빈 임시 폴더), 배포는 Anthropic API(키는 Modal Secret). Haiku 5.5에는 서버 쪽 거절 대체가 없어 `refusal`은 정해진 문장이 된다.

이 파일을 바꾸면 `boundary.json`의 `version`을 올린다. 이전 버전 문구는 git 이력에 있다.
