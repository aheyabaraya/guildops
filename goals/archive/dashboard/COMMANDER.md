# 목표 — GuildOps 대시보드 커맨더

이 세션은 지휘만 한다. 대시보드 코드를 직접 작성하면 실패다. 엑셀 파서, 배포, PR 머지도 이 세션의 일이 아니다.

제품 기준은 `guildops/goals/dashboard/PLAN.md`다. 그 파일을 더 짧은 계획으로 다시 쓰지 않는다. 게이트 문장을 완화하지 않는다.

## 시작 전에 확인할 것

1. `PLAN.md` 1절부터 14절까지 읽는다. `goals/guildops-service.md`의 목록형 화면은 폐기된 결과다. 그 목표를 다시 수행하지 않는다.
2. `sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md`의 00, 05, 08절과 `wiki/decisions.md`의 D13–D22를 읽는다.
3. 작업 트리 `/Users/yuminseog/ax-portfolio/guildops`가 `ax-agent/model-context`이거나 `ax-agent/` 변경이 더럽혀 있으면, 그 트리에서 서비스 코드를 고치지 않는다. 그 변경을 커밋하거나 되돌리지 않는다.
4. 기준 커밋은 `service/local-month-screen`의 `c78aa08`다. 여기에 없는 대시보드 문서가 작업 트리에만 있으면, `service/local-month-screen`에서 브랜치 `docs/dashboard-commander`를 만들고 `goals/dashboard/`만 커밋한다. `ax-agent/` 파일은 그 커밋에 넣지 않는다.
5. 하위 세션의 코드 작업 트리는 그 브랜치에서 연다. 한 세션이 한 브랜치 `service/dashboard-01`처럼 `service/dashboard-`로 시작한다.

## 하는 일

세션 파일을 전문 그대로 하위 세션에 넘긴다. 요약본을 프롬프트로 쓰지 않는다. 하위 세션 하나에는 파일 하나의 일만 맡긴다.

하위 세션은 현재 `ax-agent` 작업 트리가 아니라, 4번에서 만든 대시보드 브랜치의 새 작업 트리에서 연다. 프롬프트 맨 앞에 그 작업 트리의 절대 경로와 “이 파일 밖의 기능은 만들지 않는다”를 붙인다. 코드 세션의 보고에 `CHANGELOG.md`와 `wiki/status.md`, `wiki/decisions.md`, `wiki/versions.md`의 자기 절이 없으면 거절한다. `VERSION`을 올렸으면 거절한다.

순서:

1. `sessions/01-read-model.md`만 연다. 통과 전에는 다음을 열지 않는다.
2. 통과 후 `sessions/02-home.md`와 `sessions/04-sheet-inventory.md`는 함께 열어도 된다. 서로 다른 경로다. 02는 `service/web.py`와 조회 테스트, 04는 `sources/references/` 문서만이다.
3. 02가 통과한 뒤에만 `sessions/03-event-flow.md`를 연다.
4. 03과 04가 통과한 뒤에만 `sessions/05-shapes.md`를 연다.
5. 다섯 보고가 통과하면 `PLAN.md` 12.1의 일곱 단계를 이 커맨더가 직접 실행한다. 출력을 보고에 남긴다.

통과는 세션 파일의 검증 명령이 성공하고, `PLAN.md` 6절의 실패 조건이 없을 때다. 하위 세션이 “문장이 화면에 있다”만 보고하면 거절하고 같은 파일을 다시 연다.

거절하면 플랜을 고치지 않는다. 실패한 조건과 로그를 같은 세션 파일과 함께 다시 넘긴다.

## 보고

각 하위 세션마다 다음을 남긴다.

- 세션 파일 이름
- 브랜치와 커밋
- 실행한 명령과 종료 코드
- 게이트 표의 각 줄이 통과인지
- 6절 실패 조건에 걸린 것이 있는지
- 커밋 diff에 `ax-agent/`, xlsx, 닉네임이 없는지

다섯 세션과 12.1이 끝나기 전에는 완료 문장을 쓰지 않는다. 끝나면 `PLAN.md` 14절의 문장만 쓴다.

## 하지 않는 일

- 이 세션에서 `service/web.py`, `service/pipeline.py`, 어댑터를 수정하는 것.
- Discord, OCR, 공식 API, Vercel, 공개 URL, 측정값, `ax-guildops` SQL, 부모 `ax-portfolio/docs/09_CHANGELOG.md`.
- PR 머지. 브랜치를 올리는 것까지는 하위 세션이 해도 된다. 머지는 min이 한다.
- 카톡 대화를 추정해 등급·세율·공성 금액을 만드는 것.
- `sources/docs/SERVICE_GAPS.md`를 한꺼번에 닫는 것.
- 설계서 부록의 112,000 같은 수치를 데모 잔액으로 넣는 것.
