# 세 갈래 작업 (D85, 2026-11-27)

| 갈래 | 브랜치 | worktree | 인계 문서 |
|---|---|---|---|
| A. ax-agent에 LangGraph | `feat/v3-a-langgraph` | `../guildops-wt-a-langgraph` | `goals/streams/A-langgraph-ax-agent.md` |
| B. 플랫폼 최종 기능·UX | `feat/v3-b-platform` | `../guildops-wt-b-platform` | `goals/streams/B-platform-final.md` |
| C. 총무 AI 대화창 | `feat/v3-c-operator-chat` | `../guildops-wt-c-chat` | `goals/streams/C-operator-chat.md` |

세 브랜치는 `feat/v2-sheet-fidelity`(PR #18)의 끝에서 갈라졌다. PR은 각 브랜치에서 **초안 PR**로 열었다. #18·#22가 `main`에 병합된 뒤 기준은 `main`이다(A #21은 2026-11-28 `main`으로 옮김, C #20은 아직 `feat/v2-sheet-fidelity`).

## 공통 규칙 (세 갈래 모두)
1. `AGENTS.md`, `goals/v2-handoff.md` §3(min 원칙), `wiki/decisions.md` D71–D85를 먼저 읽는다.
2. 실제 워크북·`var/`·이름·금액을 저장소·테스트·커밋·채팅에 넣지 않는다. 모델에는 탭 이름·머리글만 원문(한 줄, 60자)으로 보내고 숫자 칸·데이터 줄은 보내지 않는다(D86, D81 가림을 대신함, memory: model-input-allowlist). 보내기 전 관문(`ax-agent/pipeline/prompt_guard.py`)이 모양을 검사한다.
3. 금액은 결정론적 엔진만 계산한다. 신원 병합·권한 변경·원장 승인은 에이전트가 하지 않는다(D16, D82).
4. 코드 구현은 D60(플랜 → `./product/bin/grok-implement`) 또는 그 세션의 판단으로 하되, 감독자가 직접 테스트를 다시 돌리고 diff를 읽는다. Grok 대기 시 **실행한 그 프로세스 번호**를 기다린다(다른 프로젝트 Grok이 같은 맥에서 돈다).
5. 검증된 단계마다 자기 브랜치에 커밋·푸시. 병합·배포·원격 SQL 적용은 min이 말할 때만.
6. PR마다 `NEXT.md`, `STATUS.md`, `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, 기능 문서를 맞추고 `python3 check/check_pr_docs.py`. 세 갈래가 같은 문서를 고치므로 **자기 갈래 절만** 고치고, 충돌 나면 합칠 때 정리한다.
7. 갈래 사이 경계: A는 `ax-agent/`·`product/service/`의 시트 분석 파이프라인, B는 `product/face/`·`product/db/v07/`·`product/service/` 서비스 쪽, C는 대화창(`product/face/` 안 새 영역 `product/face/features/operator-chat/` 또는 별도 경로)과 대화 서버. 남의 경계를 고쳐야 하면 그 갈래 인계 문서의 "연결 계약"을 먼저 고치고 커밋 메시지에 적는다.
9. **폴더 이동(2026-11-27, 갈래 B에서 min 지시):** 맨 위가 `product/`(face·service·db·bin), `ax-agent/`(+feature-context·mcp·skills), `examples/`(adapters·ax-agent 예시·db 초안·mapping-proposal), `check/`, `wiki/`(+sources), `goals/`로 바뀌었다. Python 패키지는 `product.service`, `examples.adapters`. 이 브랜치와 합친 뒤 자기 갈래가 새로 만든 파일에 `python3 check/relayout.py --rewrite <파일…>`을 돌리고 `python3 check/relayout.py --check`가 PASS인지 본다(CI도 본다). git은 옮겨진 파일의 내용 변경을 따라가지만, 옛 폴더에 새로 만든 파일은 `--move`가 아니라 `git mv`로 새 자리에 옮긴다.
8. 실제 데이터 로컬 실행: 워크북은 `product/service/workbook_index.py`의 `DEFAULT_FILES`(절대 경로). worktree의 `var/`는 원본 저장소 `var/`로 연결(심볼릭 링크)돼 있다.

## Python 엔진 실행 위치 (권장, min 확정 전)
Next.js(Vercel)와 따로 **Python 작업 서버 하나**(`ax-agent/jobserver/`, FastAPI + LangGraph 그래프 + 모델 실행기)를 둔다. 임시 실행 위치는 **Modal**이다(D90: Vercel Hobby 함수 300초 한도로는 제우스 한 번이 안 됨, 계정·배포 준비는 min).
- **제안(min 채택 전):** 먼저 로컬 `product/bin/ax-pipeline serve`(127.0.0.1)로 작업 서버를 시험하고, 통과하면 Modal 웹 시험, Anthropic API 실제 호출도 그때 한다. D##가 아니다.
- 흐름: 총무가 업로드 → Next가 `guildops_v07.ingest_jobs`(새 표)에 작업을 넣음 → 작업 서버가 가져가 그래프 실행(분 단위 가능) → 결과·검사·분류·불일치를 DB에 씀 → Next는 읽기만(D68).
- 입력 한 칸 변경의 부분 재계산(수 초)도 같은 서버의 짧은 엔드포인트(`POST /recalc`)로.
- 이유: Vercel Python 함수는 실행 시간 제한(Hobby 300초)과 장시간 그래프·모델 호출에 맞지 않고, Supabase Edge Functions는 Deno라 Python 엔진이 못 돈다. 한 서버에 그래프·엔진·(이후) MCP 서버를 같이 둘 수 있다.
- A가 서버 코드(그래프·작업 처리), B가 Next의 작업 넣기·결과 읽기·상태 화면, 배포 자체는 min이 말할 때.
