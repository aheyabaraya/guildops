# 2차 인계 — 새 세션이 먼저 읽는 문서

작성: 2026-11-26. 브랜치 `feat/v2-sheet-fidelity`, 초안 PR #18. 이 문서는 세션 인계용이며 지침(AGENTS.md)·계약·스킬을 덮어쓰지 않는다.

## 1. 새 세션 시작 문구 (그대로 붙여 넣기)
```
guildops 2차 작업을 이어받는다. goals/v2-handoff.md를 먼저 읽고 거기 적힌 순서대로 문서를 읽어라.
브랜치 feat/v2-sheet-fidelity, 초안 PR #18에 계속 쌓는다. 코드를 치기 전에 "5. min 결정 대기"의 답이 있는지 확인하라.
```

## 2. 읽는 순서
1. `AGENTS.md` (저장소 지침. 특히 D60 Grok 위임, 완료의 정의, 비밀과 원본)
2. **`goals/v2-sheet-fidelity.md`** (2차 마스터 플랜. §0.1 흐름 원칙, §2 잠금 변경, §3 F0~F5, §5 하네스·노드 연결·레이아웃 고정)
3. `NEXT.md`, `STATUS.md`
4. `wiki/findings.md`의 2026-11-26 항 두 개("총무 일정·알림·공지 제안", "시트 그대로")
5. `wiki/decisions.md` D61, D65, D70
6. `ax-agent/graph.yaml`, `ax-agent/harness/nodes/`, `ax-agent/check_node_output.py`, `ax-agent/calc_graph.py`
7. 보류·대기 플랜: `goals/archive/plans/ui-16-temp-image-storage.md`(D70 구현), `goals/archive/plans/ui-17-operator-tasks.md`(보류, F3에 흡수)

## 3. min의 핵심 원칙 (절대 잊지 말 것)
- 시트를 가진 길드가 시트를 넣으면 **그 결과값이 그대로** 나와야 한다. 서비스 계산 = 시트 계산. **검사기 필수.**
- 시트의 **공성 분배 기준·포인트 기준은 절대 바꾸지 않는다.** 엔빵 등 서비스 규칙으로 대신하지 않는다.
- **등급·세율 숫자**까지 기능으로 완성한다. **읽지 못한 것은 모두** 찾아 반영한다.
- 은행 = 정산 내역 + 길드 보유금 + **개인 은행**. 구성원은 **출금을 요청**하고(게임 안에서 받으므로) 총무가 처리함에서 본다.
- 지금 만드는 것은 ① **AI가 어떤 기준으로 추출할지**에 대한 정보와 ② **고정된 서비스 플랫폼 안에 길드별 전용 플랫폼**(테넌트, D58)이 도는 구조다. ax-agent가 **어떤 길드든** 같은 과정으로 지금 서비스에 넣는다.
- 하네스(노드 스키마)는 **순차·결정론**으로 서비스에 들어간다. 사람 정지점은 **엑셀을 모두 받은 뒤 최종 매칭 직전 한 번뿐**, 그 뒤는 바로 적재. 검사기는 자동 관문.
- 지금 **레이아웃·디자인은 고정**하고 길드별 차이는 데이터로만. 서비스는 시트가 하던 일을 모두 하고 그 위에 기능을 더한다.
- min은 로컬 화면을 **실제 데이터**로 보고 싶어 한다(합성 이름 알파·브라보가 나오면 안 됨). 아래 7절.

## 4. 지금 상태
- main: PR #17 병합(`4170919`). 1차 화면 UI-01~10, 04b(홈 묶음), 14(보탐 단계형), 15a(메모·시트·전투력 문구), 15b(입찰 간소화·확정 시 경매 24시간 자동 열기), D70.
- 2차 브랜치: 플랜 커밋만 있다(`1f16aff`). 코드·SQL·계약·`VERSION` 변경 없음.
- 마지막 확인한 테스트(1차 병합 직전): `product.service.test_next_face`·`test_face_bids`·`test_face_intake` 348개, JS 133개, `npm run build`, `check_v07_schema.py`, `check_pr_docs.py`, `check_mapping_proposal.py` 통과.
- Vercel 미리보기: `https://guildops-7l4ktjz2h-yuminseoks-projects.vercel.app` (1차 main 결과, Vercel 로그인 필요, `/health`는 로그인 보호로 302). 운영 배포는 하지 않았다.
- 1차 브라우저 시각 확인(1440/1024/375 × 라이트·다크)은 min이 진행 중이었고 결과 보고는 아직 없다.

## 5. min 결정 대기 (F0 시작 전 최소 1·2번)

**2026-11-26 답:** 1 채택(D71–D75), 2 허가, 4 총무 처리 + 사후 확인(D76), 5 A 비공개 표(D77). 3 자체 구현(D78, F0 결과 함수 24종).

1. 잠금 변경 **"채택"**: R11, R19, R20, R23, G45 → D71~로 올리고 `REQUIREMENTS.md`를 고친다. min은 "이 규칙들은 개선을 위해 바꿔야 한다"고 말했으나 명시적 "채택"은 아직이다.
2. **F0 전수 조사 실행 허가**: 세 실제 워크북(`product/service/workbook_index.py`의 `DEFAULT_FILES`)에 감독자가 로컬로 돌리고 개수만 `var/`에 남긴다.
3. 계산 엔진: 자체 구현 vs 외부 라이브러리(G28). F0에서 쓰인 함수 종류를 보고 정하길 권함.
4. 출금 처리: 총무 처리 + 다른 승인자 사후 확인을 할지.
5. UI-16 저장 방식: A 비공개 표(`bytea`, 권장) vs B Supabase Storage.
- 보스 알림·패치 수집·공지는 AGENTS "하지 않는 일"(공식 게임 정보 수집·크롤링)과 부딪혀 제안으로만 있다(`wiki/findings.md`). 패치 요일·시각(`weekly_reset`)은 세 게임 모두 값이 없다.

## 6. 일하는 방식 (이 세션에서 확립)
- **D60 위임**: 코드는 플랜 `goals/plans/NN-*.md`를 쓰고 `./product/bin/grok-implement goals/plans/NN-*.md`로 Grok에 넘긴다(백그라운드 실행, 10분 넘게 걸릴 수 있음). Grok 보고를 믿지 말고 감독자가 **직접** 테스트를 다시 돌리고 diff를 읽는다(특히 금액·확인 경로, 계약 JSON, 계획에 없던 파일). 기존 단언을 약하게 만든 곳이 있는지 본다.
- 플랜에는 목표, 건드릴 파일, 나쁜 경우를 실패시키는 테스트 이름, 금지 범위, "실제 워크북·var/·스샷·.env를 읽지 않는다"를 적는다. 같은 CSS를 건드리는 플랜은 순서대로.
- PR마다 `NEXT.md`, `STATUS.md`, `CHANGELOG.md`, `wiki/status.md`, `wiki/decisions.md`, 기능 문서(`wiki/sources/docs/FUNCTIONAL_SPEC.md` 등)를 같은 변경에서 맞추고 `python3 check/check_pr_docs.py`.
- min은 질문이 많으면 답답해한다. 결정이 정말 min의 것일 때만 묻고, 나머지는 권장안으로 진행하고 알린다.
- 커밋·푸시·PR은 min이 말할 때. 병합·배포도 min이 말할 때만.

## 7. 로컬 실행·배포 메모
- 화면 확인: `cd face && npm run build` 뒤 `GUILDOPS_FACE_BACKEND=fixture GUILDOPS_FACE_DEV_ROLE=1 GUILDOPS_FACE_LIVE=1 ./product/bin/guildops-face start` → `http://127.0.0.1:3456/g/g-zeus?role=operator`. `LIVE=1`은 `var/local-convert.sqlite`(실제 데이터)를 읽는다. **`dev` 모드는 Node 26에서 스키마 경로 오류로 500**이라 쓰지 않는다.
- 실제 데이터 화면을 curl로 받아 출력하지 않는다(이름·금액이 대화에 들어온다). 상태 코드만 본다. 실제 데이터를 꼭 봐야 하면 값 없이 모양·개수만 집계한다.
- 테스트(`product.service.test_next_face` 등)는 자체적으로 `npm run build`하고 서버를 띄우므로 실행 중인 화면 서버가 깨진다. 테스트 뒤 다시 띄운다.
- Vercel 미리보기: 프로젝트 루트 디렉터리가 `face`라 **저장소 루트에서** `vercel deploy --yes`(운영 아님). 루트 `.vercel/project.json`은 `product/face/.vercel/project.json` 복사본이고 git에 안 들어간다. 루트 `.vercelignore`가 `var/`·xlsx·sqlite를 막는다. `.env` 파일은 없다.
- main에 오래된 stash `wip-local-a-screens-and-docs`가 있다. 건드리지 않았다.

## 8. 알려진 gap (2차에서 처리)
- 포스트그레스 `loot_records`에 내판가·종류 칸 없음 → 나중에 여는 경매 시작가 0, 종류 `—`.
- postgres `face_read` 메모에 날짜·출처 없음. 변환 프레임 메모 24줄 자름, 화면 계약 `notes` 최대 100.
- 분배 금액은 내판가 기준(낙찰가 반영 없음) → F2에서 길드 시트 기준으로.
- 시트 공식 분배는 참여·전투력 두 가중치만, 웹 DB 가중치는 시드 0.5/0.5(업로드 시트에서 자동 추출 경로 없음). 히트2 수식 미계산, 공성·세금 비움, 등급·세율 숫자 미추출.
- 보탐 위저드 입력 중 실시간 분배 미리보기 없음(제출 뒤 결과).
