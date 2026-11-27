# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-24. 기계 버전은 `0.3.1`이다(2026-11-25). 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금

2026-11-24 min이 방향을 바꾸고 v0.7 문서와 화면 설계를 채택했다(D50–D60). 방향 원문은 `sources/implementation/GuildOps_AX_Direction_v0.7.md`, 열린 목표는 `goals/v0.7-direction.md`(플랜 13–19)다. 요약: AI는 스크린샷을 읽어 입력하고 금액은 코드가 계산한다. 분배는 그 길드 시트 공식, 없으면 균등. 총무는 등급과 내판가만 적는다. 판매는 봉인 범위 입찰과 동률 공개 추첨. 메인은 내 현황, 영역은 길드관리·은행관리·기타메모. 웹 배포가 Discord보다 먼저. 화면은 둥근·컴팩트·저채도로 새로 그린다.

`face/`는 채택된 화면 설계(내 현황·세 영역·1일/7일/1달)다. 로컬 `serve` 정산은 `service/pipeline.py`의 균등 분배다. Next 면 정산은 `guildops_v07` 분배 함수다. `serve --remote`는 `ax-guildops`에 연결한다. 기본 `serve`는 SQLite다. Discord 로그인은 없다. 플랜 16a SQL·검사·적용 스크립트는 `schema/v07/`와 `./bin/guildops-v07-apply`다. 플랜 16 프로필 시드와 분배 함수는 `007`/`008`이다. 플랜 15a 세션·초대·데모 길드는 `face/lib/data/`다. 플랜 15b 사용량 화면은 `/admin/usage`다.

## 다음 손

**2차: 시트 그대로.** 새 세션은 먼저 [`goals/v2-handoff.md`](goals/v2-handoff.md)를 읽는다. 작업은 브랜치 `feat/v2-sheet-fidelity`의 초안 PR에 쌓는다. 흐름은 순차·결정론이고 사람 정지점은 엑셀을 모두 받은 뒤 최종 매칭 직전 한 번이다. 1차 화면 업데이트(UI-01~10, 04b, 14, 15a, 15b)는 PR #17로 합쳤다. 다음은 [2차 마스터 플랜](goals/v2-sheet-fidelity.md)의 F0 전수 조사 → F1 검사기 → F2 길드별 계산 정의 → F3 개인 은행·출금 요청 → F4 기능 분류 → F5 배포 가능이다. 잠금 변경은 2026-11-26 채택(D71–D75), 출금 D76, 사진 저장 D77(비공개 표), 엔진 D78(자체 구현). **F0 끝**(`python3 -m service.sheet_inventory`). **F1a 끝**(`python3 -m service.sheet_fidelity`, 세 워크북 틀린 칸 0, 결과는 `wiki/findings.md`). **F1c 끝**: 구글 시트 정답 벡터 625건 fail 0, QUERY, 빈 결과, 엄격 관문(`--strict`). 세 워크북 틀림 0, 막힘은 없는 탭 참조뿐(제우스 196, 로드나인 104). 2차 정답 사례도 끝(합계 723건 fail 0). F2a 끝(계산 정의·로컬 저장·쓸 때 부분 재계산, 세 워크북 사슬 검사 PASS, D80 엔진 하나). 없는 탭 규칙(구글 확인)과 적재 속도도 끝: **세 워크북 `--strict` PASS**(모든 수식 칸 검증, 모든 탭 적용 가능). 살림·조합·버림 분류 끝(`python3 -m service.triage --model local`, 노드·작업 단위 컨텍스트, 출력 스키마 강제, 표기 거절 0). 정지점 검토는 에이전트가 한다(D82): 세 길드 분류 확정(`service.packet apply-review --actor agent-review`), 사슬 검사 PASS. 머리글 가림은 허용 목록. **F4e 끝**: 추적 파일의 작업시트 탭 이름에서 개인 이름 접두를 뺐다. 제우스 작업시트는 `name_contains`로 검토에 둔다. 검사 `test_repo_has_no_known_nickname_tabname`. **남은 일은 세 갈래로 나눴다(D85, `goals/streams/README.md`)**: A `feat/v3-a-langgraph` ax-agent에 LangGraph·Anthropic API(D83, 오류·불일치 관리 설계), B `feat/v3-b-platform` 플랫폼 최종 기능·UX(공성을 보탐과 같은 분류 D84, 개인 은행·출금, 시트 계산 결과 연결, 오류 관리 화면, CSV), C `feat/v3-c-operator-chat` 총무 AI 대화창. 신생 길드 템플릿은 마무리 뒤(메모 PR). **min 결정:** Python 엔진 실행 위치(권장: 싱가포르 Python 작업 서버, README). 그 뒤 F2에서 계산 정의를 SQL로 옮긴다(D79, JS 엔진 없음). **min:** 두 워크북이 참조하는 없는 탭(`var/missing-sheets.json`)이 원본 구글 시트에 있는지 확인. 열린 화면 일: UI-16 임시 사진(D70·D77, A안), UI-11·12. UI-17은 F3에 흡수(보류). 화면 확인은 `npm run build` 뒤 `./bin/guildops-face start`(dev는 Node 26에서 500).

**갈래 A 진행**(`feat/v3-a-langgraph`, 인계 `goals/streams/A-langgraph-ax-agent.md`의 "진행"): A1 그래프 끝. `bin/ax-pipeline run --game G --guild S XLSX`가 아홉 노드를 한 번에 돌고 세 실제 워크북이 수동 확정과 같은 확정 해시에 닿는다. A2 Anthropic API 실행기 끝(`--model api`, 실제 키 호출은 크레딧 뒤). A3 검토 모델 끝(다 가려진 탭은 미정으로 남김). A4 오류·불일치 끝(재업로드·서비스 입력 우선, 종류표는 인계 문서, 채택 전 제안). A5 다른 양식 합성 세트 끝. A6 작업 서버 뼈대 끝(`bin/ax-pipeline serve`, 배포 안 함, 원격 표는 제안 SQL `ax-agent/jobserver/ingest_tables.sql`). D86–D90 채택(원문 전송, 묶음 셋·병렬, 자동 2회, 모델 비교, 임시 Modal) 뒤 A7–A10 끝(운영 안내서·화면 예시 `goals/streams/A-operator-guide-example.html`). A11 모델 비교 끝(기본 `sonnet-high`, 표는 `wiki/findings.md`). 세션 노트는 인계 문서 끝 "세션 노트 2026-11-27". D91 채택 뒤 A12–A15 끝: 시트를 칸째 DB로 옮기지 않고 확정 기능이 쓰는 것만 서비스 계획(`service_plan.json`)으로 증명 뒤 저장, 외부 값은 고정 입력 + 제공처 + 안내서, 없는 탭 참조는 AI 후보 → 결과가 그대로일 때만 고침, 엔진에 INDIRECT·OFFSET·이름 붙인 범위(구글 정답 v5). 남은 손: **B** 원격 `022_sheet_calc.sql`에 `calc_rules`를 더하고 기록 범위(`service_plan.records`)를 기록 표로 넣은 뒤 계산이 거기서 읽게 하기(그때 계산 표의 기록 입력을 뺌, 로드나인 75,590칸), **min** **min** Modal 계정·배포 준비 → 작업 서버를 "요청 안에서 그래프 실행"으로 바꿔 Modal에 올리기, 원격 `ingest_jobs`·`ingest_issues` 적용 여부.

파운데이션 0.3.0. v0.7 플랜 13–20은 2026-11-24 끝났다. Vercel 프로젝트 `guildops`(root `face`, 지역 `sin1`). 운영 공개 주소는 2026-11-24 min 지시로 내렸고 미리보기만 있다(Vercel 로그인 필요). 공개 서비스 URL은 없다. `guildops_v07` 001–018 적용(2026-11-24). `public` 표는 그대로.

1. **min:** Anthropic API 크레딧이 들어오면 Vercel의 `GUILDOPS_SCREENSHOT_BACKEND`(=off)를 지우고 미리보기를 다시 올려, 배포본 스샷 읽기(API 경로)를 한 번 실제로 돌린다. 그 전까지는 로컬 `claude -p`.
2. **min:** 게임 프로필 세 개(`unverified`)를 실제 게임과 대조한다.
3. **min:** 미리보기에서 실제 길드 시트를 시트 넣기로 올리고 초대 링크로 길드원을 들인다. `./bin/guildops-wire-db`는 실행할 때마다 비밀번호를 바꾸므로 그 뒤 다시 배포한다.
4. R04 점검의 면 쪽(플랜 21b)은 이 변경에 들어왔다. SQL 쪽(플랜 21a)은 다른 worktree다. 21a 원격 적용은 검증자.
5. 남은 작은 일: 세션 없는 시트 넣기 POST가 401이 아니라 400, 미리보기 로그에서 `[face_read]` 줄 확인.
6. Discord 로그인·멤버십은 백로그다(세션 표 provider `discord`).
7. `wiki/decisions.md`는 D70까지다(D70: 스샷 임시 보관 24시간, D61 개정). 임시 보관 구현은 `goals/plans/ui-16-temp-image-storage.md`(미실행)다.

## PR 확인

마무리할 때 같은 변경에서 맞춘다.

```sh
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

`NEXT.md`, `STATUS.md`, `wiki/decisions.md`를 이 PR 기준으로 확인하고, `VERSION`과 계약 JSON이 같은지 본다.

## 작업 순서

1. `AGENTS.md`, `wiki/INDEX.md`, 기획·설계 현재본(`sources/vision/PURPOSE.md`, `sources/docs/DASHBOARD_SPEC.md`, `sources/docs/SHEET_MERGE.md`, `goals/v0.7-direction.md`), 이 파일, `STATUS.md`를 읽는다.
2. 손댈 계약, 모델 컨텍스트, 스킬을 읽는다.
3. `schema/draft/schema.sql`과 `adapters/`는 로컬 초안이다. min 승인 없이 확정본으로 바꾸지 않는다.
4. 게임별 동작은 `adapters/zeus`, `adapters/lordsnine`, `adapters/hit2`에 둔다. 데이터베이스는 하나다.
5. 금액 계산은 `service/pipeline.py`의 균등 분배만 새 이벤트에 쓴다. 매핑 제안은 금액을 승인하지 않는다.
6. `sources/docs/SERVICE_GAPS.md`의 항목은 그 항목을 구현하는 변경에서만 닫는다. 로컬 화면과 테스트 세션은 그 격차를 닫지 않는다.
7. 문서만 바뀌어도 `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`를 같은 변경에서 고친다.

## 외부 연결

토큰, 연결 문자열, 서비스 롤 키는 이 저장소에 없다.

| 서비스 | 확인 | 다음 사람이 할 일 |
| --- | --- | --- |
| GitHub | 원격은 비공개 `https://github.com/aheyabaraya/guildops` | 제품 코드를 올리기 전에 이 파일의 순서를 따른다. |
| Supabase | 조직 `guildops`, 프로젝트 `ax-guildops`. `public` 표 26개. v0.7 스키마 `guildops_v07` 적용됨(2026-11-24). `serve --remote`가 `public`을 읽고 쓴다. | Discord 멤버십 RLS는 백로그. `007`·`008` 원격 적용은 검증자. 토큰은 저장소와 채팅에 붙이지 않는다. |
| Discord | 연결하지 않았다. | 백로그. 로그인과 봇은 사람 승인 뒤에 별도 플랜으로 연다. |
| Vercel | 프로젝트 `guildops`(root `face`, `sin1`). 운영 주소는 내렸고 미리보기만. | 환경변수 `GUILDOPS_DATABASE_URL`(wire 스크립트), `GUILDOPS_SCREENSHOT_BACKEND=off`, `GUILDOPS_FACE_LIVE=0`. |

## 아직 하지 않는 일

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. Vercel 배포는 v0.7 플랜 15가 오기 전에는 만들지 않는다. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
