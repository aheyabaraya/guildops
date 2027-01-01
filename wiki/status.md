# 위키 상태

갱신: 파운데이션 `0.4.0`(2026-12-02 매핑 계약 `1.0.0` min 승인, D106). 목적과 분리된 구현 상태는 `STATUS.md`와 같다. 문서 지도는 `wiki/INDEX.md`다. 끝난 플랜은 `goals/archive/`다. `ax-guildops`에 `public` 표가 있다. v0.7 테넌트 SQL은 `product/db/v07/`이다. 기본 `serve`는 SQLite다. `serve --remote`는 DualConn이다. 조회는 캐시, 쓰기는 원격이다.

## 있는 것

- 2026-12-23 테스트 · 시연 영상 7편(합성 데이터, 문서만): `examples/demo-videos/`
- 2026-12-19 역할별 AI 대화(플랜 24, D111 제안, 새 SQL 없음, 2026-12-21 병합·배포): 세 역할 모두 모델이 답하고, 필요하면 그 세션의 `face_read`를 조회(N주 전 `p_today`)해 답한다. 역할 팩 `role-assistant-norms-v1`, 하루 질문 10·20·30. R402–R405.
- 2026-12-14 총무 겸 승인자 플랜 25(제안, 코드 없음, 병합 전): 승인자 0명 길드의 돈 반영 대기 문제와 사람 단위 권한 `memberships.can_approve` 안(총무에게 승인 권한을 함께). min 채택 전이라 D16 그대로. `goals/plans/25-operator-can-approve.md`.
- 2026-12-03 같은 구글 시트를 다시 가져오면 「바뀌지 않았어요」(ui-22, D108, 작업 서버만, 새 SQL 없음, 병합 전): 구글 xlsx 내보내기를 대기열 전에 정규화한다. sharedStrings는 칸이 쓰인 순, zip 시각은 1980-01-01. 파일 올리기는 그대로. R401.
- 2026-12-03 승인 카드 만든 사람 이름(ui-21, SQL 069, 병합 전, 069 원격 미적용): 총무·승인자 `pending_runs.author_name`(작성자 캐릭터 이름, 여럿이면 이름 순 첫째). 카드는 「{이름}이/가 만듦」·「내가 만든 초안」·「총무가 만듦」. 구성원 `staff` 없음. R401.
- 2026-12-03 은행 화면 남은 것(ui-20, D110 P0-3·§4.4, 면만, 새 SQL 없음, 병합 전): 금액 `figureMinor`=`formatNumber` 천 단위 쉼표, 시트 조각 카드 없음, 분배·판매 「원본에서 보기」, 구성원 은행 D96 안내 한 줄. R399–R400.
- 2026-12-03 UI 정비 2차 S-F(D110 P1-2·P1-5, ui-14, 면만, 새 SQL 없음, 병합 전): 할 일 카드 한 목록(빈 묶음 숨김)·승인 카드(누가·얼마·사람별·반영/돌려보내기), 보상 등록 고른 쪽 하나만·결과 단계는 결과만·모르는 이름 줄만 강조, 입찰 목록에서 빈 「입찰 방법」·「직접 아이템 적기」·열기 폼 제거, 경매 열기는 「＋ 기록하기 › 입찰 열기」. R386–R389.
- 2026-12-03 은행관리 두 탭(UI 정비 P1-3, D110, 면만, 새 SQL 없음, 병합 전): 「내 은행」·「길드 은행」 + 칩 분배·판매·입출금·지원·창고(칩 = `face_read` 탭, 옛 주소 그대로), 검산은 기타메모 › 검토(총무·승인자만), 출금 폼은 시트, 5줄 뒤 「더 보기」, 주 미확인은 ⓘ. R353–R356.
- 2026-12-03 분배 방식 화면(ui-16, UI 정비 P1-4, 면만, 새 SQL 없음, 병합 전): 방식 카드·가중치 슬라이더·사람별 미리보기(`lib/data/splits.js`), 승인자·구성원 읽기만, 구성원 미리보기 이름 없음, 반복 문장 제거. 원본 보기 장비 점수 칸은 시트 전투력 값(046)으로 채움. R380–R385.
- 2026-12-03 샘플 길드 배너 36px 띠·첫 안내, 시드 승인 대기 초안 한 건(UI 정비 P1-7, D110 Q6, 면과 시드만, 새 SQL 없음, 병합 전): 「샘플 길드 · 합성 데이터」 + 역할 세그먼트, 375px 한 줄, 처음 한 번 3단계 안내, 시드 12단계. R353–R356.
- 2026-12-03 면 서버 시험을 지금 화면에 맞춤(ui-19, 시험·CI만, 병합 전): `product.service.test_next_face` 73개 통과(main은 18개 실패), 안전 단언 그대로, `.github/workflows/face.yml`이 면 `npm test`와 이 스위트를 PR마다 돌림.
- 2026-12-03 시트 넣기 화면(ui-17, D110 P1-6·P2-4, 면만, 새 SQL 없음, 병합 전): 「지금 쓰는 시트」 카드, 네 단계 중 지금 하나만 펼침, 노드 이름·작업 서버·분류는 「기록」 접힘 안, 알아 둘 것 문장 하나씩, 도는 작업 경과 초·skeleton, 데스크톱 두 카드 같은 높이·5줄 더 보기. R390–R394.
- 2026-12-03 내 현황 데스크톱 격자(ui-13, 면만, 새 SQL 없음, 병합 전): 한 격자 두 줄(1024px 이상), 761–1023px 두 칸, 760px 한 줄. 내역·아이템 5줄 뒤 「더 보기 (n)」/「접기」, 빈 아이템 카드 「아직 낙찰한 아이템이 없어요」. R352.
- 2026-12-03 UI 정비 1차 S-E(D110 P1-1·P0-6·P2-5, 면만, 새 SQL 없음, 병합 전): 메뉴 「할 일」(배지)·「＋ 기록하기」, 「입찰」·「길드 규칙」 메뉴 없음, 위 막대 한 줄, 초대는 명단 「초대」 시트로만, 초대 확인 세 줄과 첫 화면 한 줄.
- 2026-12-03 경매 카드 정비(UI 정비 P0-5, 면만, 새 SQL 없음, 병합 전): 마감 카드는 결과 한 문장과 B11 건너뜀 문장, 추첨 없는 경매는 추첨 칸 없음, 추첨 검증은 접기(해시 앞 8자 + 전체 복사), 낙찰 정정은 「⋯」 뒤. R335–R337.
- 2026-12-03 내 현황 재배치(UI 개선안 P0-4, 면만, 새 SQL 없음, 병합 전): 잔액 하나 + 이 기간 줄 한 목록, 줄을 누르면 보상 ÷ 인원 = 몫, 0건 입찰 카드 없음, 이름 줄바꿈, 천 단위 쉼표. R325–R329.
- 2026-12-03 원본 보기 격자·길드 화면 시트 조각 카드 제거(UI 개선 P0-2·P0-3 길드·P2-1–3, 면만, 새 SQL 없음, 병합 전): 탭마다 시트 격자 하나, 명단·참여 기록·기여는 서비스 숫자 + 「원본에서 보기」, 명단 줄 카드·전투력 팝오버, 참여 기록 목록 먼저, 기여 탭은 시트 칸 있을 때만.
- 2026-12-03 테마는 시스템 설정·§4 토큰·Pretendard·숫자 쉼표(D110, P0-1·P2-6, 브랜치 `claude/recursing-wu-acc20f`, 병합 전, 면만, 새 SQL 없음): 밝음·어두움 모두 §4 토큰과 4.5:1 대비, 옛 토큰 이름은 별칭, Pretendard 동적 부분집합 자체 호스팅(CSP `font-src 'self'`), `formatNumber`·`formatSigned`. 토큰 이름 `goals/ui-ux-redesign-2026-12-03.md` §4.5.
- 2026-12-03 UI/UX 최종 정비 개선안(문서·정적 프로토타입만, 채택 전): `goals/ui-ux-redesign-2026-12-03.md`, `goals/streams/ui-ux-redesign-2026-12-03.html`. 앱 코드 변경 없음.
- 2026-12-03 시트 넣기를 구글 시트 링크로(병합 전, SQL 068 원격 미적용, D108): 총무가 링크를 붙여 넣으면 작업 서버가 xlsx 내보내기를 가져와 파일 업로드와 같은 자리에 넣고 작업을 깨움. 공유 안 된 시트는 「링크가 있는 사람 보기로 공유해 주세요」, 같은 내용은 `unchanged`, 「다시 가져오기」. 파일 올리기는 접어 남김.
- 2026-12-03 AI 대화 진입 하나(D109, 면만, 새 SQL 없음, 병합 전): 오른쪽 아래 고정 런처 하나가 세션 역할로 총무 AI·승인자 AI·내 현황 AI를 연다. 「질문」 서랍과 「왜 이 숫자예요?」 진입 없앰. 구성원 질문은 자기 내 현황으로 코드가 답함. 설명 문장 20곳 뺌. UI/UX 목록 `goals/ui-ux-2026-12-03.md`(R308–R312).
- 2026-12-02 샘플 길드 시드의 원격 SQL에 `--yes`(새 SQL 없음): 운영 시드가 1단계에서 멈추던 것.
- 2026-12-02 공개 샘플 길드(브랜치 `claude/musing-benz-997e9a`, 병합 전, SQL 067 원격 미적용, D107): `/try`에서 총무·승인자·구성원을 골라 초대 없이 합성 길드 `g-showcase`에 두 시간 세션(IP별·하루 세션 한도), 배너와 역할 바꾸기, 샘플 길드의 시트 분석·총무 AI·스크린샷 하루 횟수, 초대·구성원 연결 막음. 결과는 `product/bin/guildops-showcase-seed`가 배포 앱 경로로 만든다(로컬 Postgres + 로컬 면에서 11단계 두 번 통과, 작업 서버 단계는 운영에서). 홈의 `/g/g-demo` 링크(운영 401)를 `/try`로(R303–R307).
- 2026-12-02 마무리 회차(문서만): #108–#113 병합, 원격 001–066, 계약 1.0.0 승인(D106). 미리보기에서 스샷 읽기·B11·제우스 첫 실행·작은 화면 통과. 세션 노트 `goals/streams/QA-2026-12-02.md`.
- 2026-12-02 매핑 계약 `1.0.0` 승인과 입찰 자격 문장(#113 병합, 새 SQL 없음, 미리보기 확인): 새 계약 파일 `mapping-proposal.foundation-0.4.0.json`(D106, 파운데이션 `0.4.0`). 허용 대상 20개(`users`·`memberships`·`discord_accounts`·`aliases` 뺌), `storage_targets`(승인 결과의 `guildops_v07` 표), `field_policies`(D15·D16·D86·D93–D105의 지금 규칙), 금지 변환은 `transform_not_allowed`. 검사기는 맞는 제안 하나를 받고 나쁜 세 경우를 거절한다. 입찰: 보상에 참석하지 않은 구성원의 거절이 「이 경매는 그 보상에 참석한 사람만 입찰할 수 있어요」와 이유를 말하고(정책 `members`면 그 문장, 캐릭터가 없으면 연결 안내), 열린 경매 카드가 입찰 칸 위에 같은 규칙을 보인다(R299–R302).
- 2026-12-02 수식 의존 그래프의 범위 노드와 글자 칸 한도(#110 병합, SQL 066 원격 적용, 배포): 범위 읽기는 열의 수식 줄 구간과 세그먼트 트리 노드(`product/service/formula/depgraph.py`), 자기 칸이 든 범위·범위 순환은 전처럼 `circular`, 합성 묶음·`big_shape` 해시 같음(R280–R281). 원본 보기 글자 칸은 40만 칸·16 MB까지, 넘으면 `labels_capped`(R282).
- 2026-12-02 배포 면 스크린샷 읽기는 작업 서버에서(#108 병합, SQL 065 원격 적용, 미리보기 확인): Vercel 면이 사진을 작업 서버 `POST /screenshot/read`로 보내고, 작업 서버가 길드·이미지를 보고 screenshot-read 팩으로 Haiku 5.5를 부르며 `model_usage_logs`(`screenshot_read`)를 쓴다. 합성 사진 생성기 `examples/ax-agent/screenshots/make_synthetic.py`.
- 2026-12-02 min의 답 D100–D105(#109 병합, SQL 063 원격 적용, 미리보기 확인): 시트 넣기는 총무만(승인자는 업로드·다시 돌리기·대화 첨부 403, 메뉴에 `시트 넣기` 없음, 063이 SQL에서도 거절). 시트 공식 초안은 몫을 재화 1 단위로 버림하고 나머지를 길드 잔여로(줄 + 잔여 = 금액, 금액이 1 단위가 아니면 `amount_not_whole`). 원본 보기 탭 제목·전투력 출처·분배 비율 해석·품목 판매/히트2 N은 지금 동작을 채택으로 닫음(D101–D104).
- 2026-12-02 경매 낙찰가는 모두 길드 은행에서(#111 병합, SQL 062 원격 적용, D99, 미리보기 확인): 전투력 우선 낙찰도 B11 잔액 검사(다음 전투력, 아무도 못 내면 `no_payable`), 낙찰가는 원장 `auction_payment`로 낙찰자 은행에서 빠지고 취소는 `auction_refund`, 마감 카드가 은행에서 빠졌다고 적음. 플랜 24 보관.
- 2026-12-02 작업이 도는 동안의 기록 쓰기와 같은 파일 다시 올리기(#112 병합, SQL 064 원격 적용, 배포): 길드에 도는 작업이 있으면 기록·비율 쓰기 409 `job_running`, 쓰는 사이 작업이 시작·끝나면 되돌리고 409 `job_started`, 작업 함수는 가져간 뒤 reload, `unchanged` 작업이 빠진 화면 저장을 다시 함, main에서 실패하던 옛 시험 정리.
- 2026-12-02 실제 시트 미리보기 풀플로우(문서만): 실제 제우스·히트2 워크북으로 배포 경로에서 총무 → 승인자 → 구성원 7단계 통과(#102–#106 뒤). 원격 001–061. 세션 노트 `goals/streams/QA-2026-12-02.md`.
- 2026-12-02 총무 AI가 길 안내 답을 막지 않음(#105 병합, 새 SQL 없음, Modal 배포·미리보기 확인): 답의 워크북 단어 검사가 낱말 단위(두 글자 단어는 낱말 시작에서만, 화면 지도 낱말은 제외), 막힐 때의 안전 문장이 몫·명단 화면을 말함(규범 팩 `operator-chat-norms-v3`).
- 2026-12-02 구성원의 기여·입출금·지원은 자기 줄만(#106 병합, SQL 061 원격 적용, D96 보완, 미리보기 확인): `face_read`가 구성원에게 기여는 자기 캐릭터 줄, 입출금·지원은 자기 원장 줄과 캐릭터 없는 길드 줄만 준다. 명단·합계·길드창고·운영진 읽기는 그대로. 모든 메인 영역·탭 훑기 시험.
- 2026-12-02 큰 시트는 Modal 작업 함수에서(#104 병합, 새 SQL 없음, Modal 배포·실제 제우스 시트 확인): 깨우기는 `run_job`(CPU 4·4096 MB·3600초)을 띄우고 바로 답함, 정체 창 70분(작업 한도보다 김)과 접수 패널의 「평소보다 오래」 문장, `implement`의 수식 그래프 한 번.
- 2026-12-02 배포 면 보상 등록 500 고침(#103 병합, 면만, 미리보기 확인): screenshot-read 팩이 실행 중 디스크 읽기 대신 빌드 전 생성 모듈 `product/face/lib/screenshot/pack.generated.js`로 번들에 들어감(팩이 원본, 다르면 시험 실패), 출시 면 코드의 저장소 파일 디스크 읽기를 시험이 막음.
- 2026-12-02 같은 길드의 다음 업로드도 화면에 실음(#102 병합, SQL 060 원격 적용, 배포): 저장 묶음은 확정된 정의의 계산 줄만(셋째 업로드의 `calc_results` 키 실패 원인), 060은 같은 칸·항목 두 번을 `duplicate_cell`·`duplicate_item`으로 거절하고 실패 요약에 코드 전체와 제약 이름, 접수 패널은 「확정됨 · 화면에 못 실음」과 처리할 것 하나.
- 2026-12-02 초대로 구성원↔캐릭터 연결(#101 병합, SQL 059 원격 적용, D98): 구성원 초대에 주인 없는 캐릭터를 실음(나중에 연결 가능), 그사이 주인이 생기면 초대 쓰기 거절, 명단 「구성원 연결」에서 총무가 연결·끊기(감사 줄).
- 2026-12-02 배포 경로(미리보기 → Modal → API) 화면 시험 마무리, 원격 001–058.
- 2026-12-01 구성원: 나란히 놓인 묶음과 근거(브랜치 `claude/member-privacy-groups-3b5c66`, 병합 전, SQL 058 원격 미적용, D96 보완): 한 시트 줄에 여러 묶음(공명방)이 있는 표에서 구성원은 자기 묶음 칸만, 묶음을 못 가르는 표는 운영진만, 구성원 근거는 보여 주는 칸 주소만.
- 2026-12-01 호스팅 재시험 작은 문제 셋(브랜치 `claude/intake-seconds-wording-89663b`, 병합 전, 새 SQL 없음): 시트 넣기 폼 위 접수 줄이 현재 단계와 경과·대기 초를 보임(R238), 접수 「알아 둘 것」과 분배 비율이 시트의 비율 칸에 대해 같은 문장(R239), 총무 AI 빈 화면이 확정된 시트가 있으면 그렇게 말함(R240).
- 2026-12-01 구성원 자기 줄·시트 분석 모델 호출 기록(브랜치 `claude/member-row-usage-log-d9ca44`, 병합 전, SQL 056·057 원격 미적용): 확정 시트의 글자 칸(`binding_labels`)으로 구성원이 원본 보기에서 자기 줄을 받고(D96), 그래프의 모델 호출이 호출마다 `model_usage_logs`에 남는다(D64).
- 2026-12-01 배포 면 총무 AI 대화 저장소(브랜치 `claude/hosted-chat-store-8d2ac0`, 병합 전, SQL 없음): 작업 서버가 있으면 대화는 작업 서버 `/chat/conversations`(길드·세션 사용자별, 가린 문서·단어 해시만, Modal Volume), Vercel에 작업 서버가 없으면 쓰지 않고 503, 로컬 파일 저장소는 작업 서버가 없는 로컬만. `operator_chat` 사용량의 입력 토큰에 캐시 읽기·쓰기 포함. 보내기 실패는 쓴 글을 되돌림. Modal 다시 배포가 있어야 배포 면에서 동작.
- 2026-12-01 접수 작업 패널 자동 갱신(브랜치 `claude/intake-auto-refresh-8957e8`, 병합 전, 새 SQL 없음): 대기·분석 중 작업 상태 읽기(`GET /g/<길드>/jobs/<작업>/status`), 알아 둘 것 분배 비율 문구, 빈 길드 배너 전체 링크.
- 2026-12-01 배포 면 총무 AI 500 고침(대화창 JSON을 Vercel 함수에 포함).
- 2026-12-01 Modal 이미지에 `screen-map.json`(배포 경로 화면 저장 실패 고침).
- 2026-12-01 QA 스킬 `apply-sql.sh`: CLI 실패를 적용 성공으로 보던 것 고침.
- 2026-12-01 속도(브랜치 `claude/speed-4c92d4`, 병합 전, 새 SQL 없음): 큰 워크북의 evidence·findings를 합성 같은 모양에서 44 → 7초·214 → 3초(빈 서식 칸은 좌표만, 한 번 읽기, 엔진 제곱 두 곳, 뒤 노드도 범위를 칸으로 펼치지 않음, 그래프 전체 227 → 8초), 시트 넣기 단계마다 35 → 1 왕복(문장 묶음 하나), 1 MiB 이하 파일은 한 요청, 깨우기 0.3초. 결과 해시 같음. 원격 측정은 배포 경로 시험에서.
- 2026-12-01 GuildOps 전용 Supabase CLI 토큰: `product/bin/guildops-wire-supabase`, `product/bin/guildops-supabase` (전역 로그인 대신).
- 2026-12-01 바뀐 화면 걷기 8건(브랜치 `claude/qa-changed-screens-fixes`, 병합 전, SQL 055 원격 미적용): 총무 AI D95 안내·화면 지도, 구성원 원본 보기 D96 안내, 전투력 칸 상태 한 문장, 명단 375px, 진행 중 경과 초, 제외한 이름은 전투력 열 목록에서도 빠짐, 문구 둘, 쓴 초대 시험 기대 409. 알려진 공백: 바인딩 저장에 이름 글자 칸이 없어 구성원은 자기 줄도 못 받음.
- 2026-12-01 작업 서버가 DB 연결이 잠깐 끊겨도 죽지 않음(브랜치 `claude/jobserver-db-retry-7974ce`, 병합 전, SQL 없음): 연결 실패는 세 번 다시 시도, SQL 오류는 다시 시도 안 함, 단계 기록 실패는 작업을 죽이지 않음, 이슈 코드 `db_connect`·`db_sql:<코드>`.
- 2026-12-01 053 제외한 시트 이름은 다음 업로드에서도 빠짐(브랜치 `claude/excluded-names-stay-out-c54b59`, 병합 전, 원격 미적용, D97): `skipped_excluded`, 명단의 「제외한 이름 N」과 「다시 후보로」(총무만, 감사 줄).
- 2026-12-01 052 시트 넣기는 1 MiB 조각으로(브랜치 `claude/big-upload-9bd486`, 병합 전, 원격 미적용): 조각마다 짧은 문장·요청, 진행 줄, 끝에서 크기·sha256 확인 뒤 044 대기열로. 작업 서버 읽기는 그대로. 적용 순서 052 → 면.
- 2026-12-01 히트2 전투력(브랜치 `claude/power-side-by-side-groups-ac1042`, 병합 전, SQL 054 원격 미적용): 한 머리글 줄에 나란히 놓인 `이름 | 스펙(공명방)` 묶음은 한 구성원 표, 전투력 칸이 비면 `empty`(머리글 칸과 함께 「처리할 것」, 사진·직접 적기 안내), 모델 입력에 머리글별 숫자 칸 수와 버린 까닭, 감독용 `product/bin/ax-power-explain`(구조만).
- 2026-12-01 실제 시트 시험 마무리: #75–#82 병합, 원격 001–051, Modal·Vercel 다시 배포, 세션 노트 `goals/streams/QA-2026-12-01.md`.
- 2026-12-01 051 구성원은 확정 시트 표에서 자기 캐릭터 줄만(브랜치 `claude/member-own-rows-4d2e40`, 병합 전, 원격 미적용, D96): 머리글·합계 줄은 함께, 이름 열 없는 표와 잠정 계산 표는 운영진만, 캐릭터 없는 구성원은 안내만. 데이터베이스(`binding_screen_read`)에서 거른다.
- 2026-12-01 확정 업로드 뒤 화면 다섯 건(브랜치 `claude/screens-after-confirm`, 병합 전, SQL 050 원격 미적용): 원본 보기 바인딩 탭, 대화창이 확정 시트를 앎, 분배 비율은 총무가 혼자 적용(D95, 진행·결과·상태 다시 읽기), 전투력 열 없음 안내.
- 2026-12-01 D94 전투력 열(브랜치 `claude/power-column-from-formula-ee6b04`, 병합 전, SQL 049 원격 미적용): 첫 분석(structure)이 답하고 못 찾으면 「처리할 것」 `power_unresolved`. 분배 수식의 「전투력 비중」 항 → 원래 열이 먼저, 머리글 낱말 넓힘(스펙 등)·순위표 거절, 명단 후보는 구성원 표의 숫자 있는 줄에서.
- 2026-12-01 비율 승인: lift·apply를 2분까지 기다림(큰 시트 75초), 실패 단계·접수 실패 원인을 서버 로그에.
- 2026-12-01 실제 시트 시험 작은 면 4건(브랜치 `fix/real-sheet-small-fixes`, 병합 전, 면만): 이미 쓴 초대는 500이 아니라 돌아갈 링크가 있는 화면(409), 승인자의 `?area=intake`가 시트 넣기로 열림, 접수 작업 줄과 본문이 같은 목록에서 셈("기록 N줄: 처리할 것 · 알아 둘 것 · 끝난 것"), 도는 작업의 돌리는 곳과 단계 경과 시간("evidence · 2분째").
- 2026-12-01 048 확정된 업로드 → 화면·명단 후보(브랜치 `claude/confirmed-sheet-to-screens-8c3be1`, 병합 전, 원격 미적용): 작업 서버가 확정 직후 확정 결과를 DB에 쓰고, 시트 이름은 명단 후보(출처 `sheet`)로만, 총무의 「모두 추가」·추가가 캐릭터를 만들고 시트 전투력을 붙인다(D93). 패널 단계는 도는 노드.
- 2026-12-01 새 길드(시트 없음)에서 총무·승인자에게 빈 틀과 시트 넣기 링크(`guildGate`), 구성원은 빈 안내.
- 2026-12-01 시트 넣기 대기열 경로의 zip 한도를 대화창과 같게(한 항목 96MB·합 192MB): 실제 워크북의 큰 시트가 거절되지 않게.
- 2026-12-01 047 `guild_uuid` 슬러그 형변환 수정(새 길드 500).
- 2026-11-30 시험 캡처 정리: 저장소 캡처 56장 삭제, 결과 화면은 최종 보고서 아티팩트에만.
- 2026-11-30 QA 절차 스킬 `.claude/skills/guildops-walkthrough-qa/`. 남은 일: 경매 B11 잔액 규칙, 서버 연결(초안 PR `feat/balance-and-hosted-path`).
- 2026-11-30 작은 화면 6건(브랜치 `feat/small-ui-six`, 병합 전, 면만): 대화 진입 둘을 머리 아래 한 줄로(떠 있지 않음), 측정 시각 KST, 전투력 = 시트 장비 점수 힌트, 접기 줄 펼치기 줄바꿈, 접수 작업 항목 세 묶음(처리할 것·알아 둘 것·끝난 것), 링크 이름 = 탭 이름. 캡처 (캡처는 2026-11-30 정리 때 저장소에서 지웠다).
- 2026-11-30 최종 점검 마무리: 세션 노트 `goals/streams/QA-2026-11-30.md`, 원격 001–046, 열린 PR 0. 다음은 min 결정과 실제 길드 QA.
- 2026-11-30 H2 화면 다듬기(브랜치 `claude/ui-polish-53f83e`, 병합 전, 면만): Haiku 시험의 문구·배치 11건. enum 값은 `lib/labels.js` 한 곳이 한국어로 바꾸고, 375px 반영 대기 카드·탭 줄, 첫 화면 제목, `전투력순`, 체크박스 이름, 채팅 진입 둘의 이름, 403 안내, 정산 내역 초기화 시각 안내, 보상 등록 두 선택지(사진·직접), 보상 결과에서 그 기록의 명단 확정(`record_event`)을 고쳤다. 금액·규칙은 그대로다.
- 2026-11-30 H1 전투력은 시트에서(브랜치 `claude/power-from-sheet-a8e954`, 병합 전, SQL 046 원격 미적용): ax-agent가 확정된 시트의 장비 점수 열(장비 점수·전투력·CP 같은 머리글, 규칙 → 머리글만 보는 모델)을 전투력 입력으로 서비스 계획에 넣고, 작업이 확정되면 캐릭터마다 출처(시트 탭·칸·머리글·작업 id)와 함께 저장한다. 빈칸·0·모르는 이름은 열린 칸으로 명단에 보인다. 참여·전투력 비율 초안이 그 전투력을 쓴다.
- 2026-11-30 H3(브랜치 `claude/pending-intake-log-eea426`, 병합 전): 제출 결과 문장이 바로 보이고 결과 화면은 한 번만 그린다(`redirectFace`가 잠금 요청에 200 `{location, notice}`), 이동이 막히면 12초 뒤 잠금 해제·링크, `pageshow`·경로 변경·시간 초과에 잠금 해제. 접수 작업 패널에 길드 최근 작업 10개와 작업별 상세. 작업 로그 노드 초는 벽시계 시간, 단계 기록 쓰기는 `store_seconds`. 새 SQL 없음.
- 2026-11-30 원격 `guildops_v07` 001–045 적용, Modal·Vercel 재배포, Haiku 5차 시험에서 돈 흐름·경매·중복 제출 막기 확인.
- 2026-11-30 G3 승인된 비율 → 보상 초안(브랜치 `claude/ratio-in-drafts-e22e99`, 병합 전): 승인된 참여·전투력 비율이 보상 등록 「참여·전투력 비율」 초안을 나눈다(참여 몫 균등, 전투력 몫 비례, 잔여는 길드), 판 번호 기록, 화면이 방식·판을 이름으로, 전투력 없으면 초안 없음. SQL 043(원격 미적용). 규칙은 제안(`findings.md`).
- 2026-11-30 G2 한 번 누르면 한 번(브랜치 `claude/fix-double-submit-ace4ae`, 병합 전): 첫 클릭은 처리됐지만 POST + 화면 두 번 그리기 동안 버튼이 그대로라 반응이 없어 보였고, 두 번째 클릭이 같은 경매를 두 번 열었다. 모든 POST 폼이 누른 즉시 "처리 중…"으로 잠기고(`lib/submit-lock.js`), SQL 045(원격 미적용)가 60초 안 같은 경매·출금 요청과 같은 보상 폼 키의 되풀이를 막는다. 입찰·경매·분배 비율 성공 문구.
- 2026-11-30 G4 작업은 보낸 서버에서만(브랜치 `claude/queue-per-server-4f204c`, 병합 전, SQL 044 원격 미적용): 면이 작업 줄에 깨울 서버 이름(`runner`)을 적고, 작업 서버는 자기 이름과 이름 없는 작업만 가져가고 되돌린다. 패널에 보낸 곳·돌린 곳.
- 2026-11-30 G1 경매 마감 이유(브랜치 `claude/fix-auction-close-2726d3`, 병합 전): 유효 입찰이 B11로 모두 빠진 마감은 `no_payable`, 빠진 입찰자와 이유는 `auction_exclusions`(SQL 042, 원격 미적용). 마감 카드는 이름·이유를 보이고 "입찰이 없어"는 유효 입찰이 없을 때만. 실시간 값이 마감을 보면 카드의 입찰·마감·연장 칸을 숨기고 다시 그린다.
- 2026-11-30 작업 서버 로그 후속(브랜치 `claude/joblog-every-run`, 병합 전): 줄·작업 줄에 서버 이름(`runner`·`summary.ran_on`), `wake_done`, `worker_error`. 원격 시험에서 로컬 로그에 없던 작업은 같은 대기열을 보는 Modal 서버가 돌린 것으로 보인다.
- 2026-11-30 F3 분배 비율 초안(브랜치 `claude/fix-ratio-draft-5ee167`, 병합 전): 시트 비율이 없는 길드도 기본 방식(엔빵·전투력·참여·전투력 비율 합 100)에서 초안을 만들고, 시트 길드는 시트 기본값에서 시작한다. SQL 041(원격 미적용), 다른 승인자 승인 → 다음 보상 초안 기본 방식. 금액 미리 보기는 주소에 넣지 않는다. 참여·전투력 비율을 보상 초안이 계산하는 연결은 인계(`NEXT.md`).
- 2026-11-30 F2 반영 대기 수정(브랜치 `claude/fix-approval-queue-798dd2`, 병합 전): 참석자 없이 적은 보상(엔빵·전투력)의 조건을 행사에 남기고 첫 명단 저장 때 초안으로 만든다(SQL 040, 원격 미적용). 초안 없는 확정 거절, `계산됨`·`승인 대기`·명단 안내 문구를 실제 상태대로, 반영 대기에 행사 이름. 로컬 Postgres와 fixture로 초안 → 확정 → 다른 승인자 → 원장 → 구성원 몫까지 확인.
- 2026-11-30 접수 작업 패널 F4(브랜치 `claude/fix-intake-actions-89b46e`, 병합 전): 이슈 항목마다 뜻·상태·할 일(다시 분류·다시 올리기·탭이 간 화면·원본 보기·분배 비율, 기존 경로만), 운영 안내(머리글·다음 할 일)를 작업 줄 `summary.guide`로 Postgres·로컬 모두 표시, `decisions`(제안 → 검토 → 확정본 개수), 노드별 `model_calls`, 작업 서버 JSON 로그(`joblog.py`, 코드·개수만). 새 SQL 없음. `CHANGELOG.md` 같은 날 절.
- 2026-11-30 F1 경매 열기 폼 수정(Haiku 시험 막힘): 폼이 닫힌 접기 안에 있어 경매 없는 길드에서 초대 폼만 보였다 → 열린 채로, 초대 폼은 모든 총무 화면에서 접기로. Postgres에서는 폼의 가짜 `event_id`(`e-open`)가 uuid 형변환에 실패해 열기가 403이던 것도 고쳤다(최근 일정 사용, 없으면 읽을 수 있는 거절). 로컬 Postgres로 총무 열기 → 구성원 목록 → 입찰까지 확인. `CHANGELOG.md` 같은 날 절.
- 2026-11-30 플랜 22 대화창 → ax-agent 작업 서버(D92, 브랜치 `claude/peaceful-feynman-ff05fc`, 병합 전): 작업 서버 `POST /chat/turn`(맥락만, 도구 없음, Haiku, 로컬 `claude -p`·배포 API·키 없으면 꺼짐 문장), 규범 팩 `operator-chat-norms-v1`, 입력·출력 경계, 길드별 턴·토큰 한도, `model_usage_logs`(`operator_chat`, 팩 해시), SQL 039(원격 미적용), 면은 전달만 하고 첨부는 업로드 대기열로(`POST /jobs` 제거), 가린 글로만 저장, 인젝션 합성 세트(가짜 모델 CI, 실제 `claude -p` 16턴 유출 0·상태 변화 0).
- 2026-11-30 초대 참가 수정: `Origin: null`(no-referrer 화면) + `Sec-Fetch-Site: same-origin` 허용, Postgres 초대 교환의 행 읽기 수정.
- 2026-11-30 `guildops-remote-run`: 웹을 빌드 뒤 start로 띄운다(`next dev`의 500 회피).
- 2026-11-30 작업 서버 Modal 첫 배포(모델 꺼짐): `https://aheayabaraya--guildops-ax-agent-serve.us-east.modal.run`, `/health` 200. 배포에서 드러난 전역 함수 이름과 컨테이너 안 저장소 위치 두 가지를 고쳤다.
- 2026-11-30 총무 AI 대화창을 떠 있는 창으로(브랜치 `claude/chat-widget-ecba89`): 플랫폼 길드 화면 오른쪽 아래 둥근 런처(총무·승인자만) → 둥근 창, 접기·크게·닫기, 빨간 점, Esc·포커스 가둠, 375px 아래 시트. 전체 화면 `/operator-chat`은 같은 대화 코드를 쓴다. 로컬 `claude -p`로 브라우저 확인. 서버·엔진은 그대로.
- 2026-11-30 API 키 없이 두 경로: `guildops-modal deploy --no-model`(모델 끈 Modal, 모델 단계는 `needs_review`), `guildops-wire-worker --skip-model-key`(Secret 두 키), `--local-env`(wire 두 스크립트가 600·git 무시 파일 `var/secrets/remote-run.env`에 씀), `product/bin/guildops-remote-run`(로컬 작업 서버 모델 `local` + 로컬 면, 원격 `ax-guildops`). 시험 `test_remote_run` 15, wire-worker 23, modal 12. 원격 실행은 min.
- 2026-11-30 작은 화면 마무리(브랜치 claude/small-ui-b68d73): 끝난 경매 추첨 검증 칸(시드·해시·다시 계산하는 법, 마감 전에는 어디에도 없음), fixture 분배·원장의 날짜 칸, fixture 화면 돈 숫자를 원장에서 읽기(내 은행 333·보유금 533 등), 얼굴 Postgres·fixture 비교 시드(`examples/db/parity/`)와 다섯 화면 같음, 반려 → 계산 되돌리기 시험. `CHANGELOG.md` 같은 날 절. SQL·계약·`VERSION`은 그대로다.
- 2026-11-30 플랜 23 웹 업로드 → 작업 대기열 → 깨우기(브랜치 claude/upload-queue-63b09c, 병합 전): SQL 038 `ingest_enqueue_upload`(원격 미적용), 작업 서버 `POST /jobs/wake`(멈춘 작업 되돌리기·만료 파일 삭제·요청 안에서 대기열 비우기), 면 업로드 대기열 경로와 DB 접수 작업 패널, 세션 없는 POST 401. 로컬 종단 확인. Modal 동작은 배포 뒤. `CHANGELOG.md` 같은 날 절.
- 2026-11-30 작업 서버 비밀 연결: `product/bin/guildops-wire-worker`(DB 로그인 역할 `guildops_worker_login`, Modal Secret `guildops-ax-agent` 세 키, Vercel `GUILDOPS_JOB_TOKEN`, 값은 출력하지 않음), 시험 17(로컬 Postgres 4). 원격 실행은 min.
- 2026-11-30 문서 점검: `NEXT.md`·`STATUS.md`를 지금 상태로 다시 썼고(끝난 일·중복 행 제거), 끝난 플랜 53개를 `goals/archive/plans/`로 옮겼고, CI 통합 브랜치 목록에서 지운 `feat/v2-sheet-fidelity`를 뺐다. 빠진 일(업로드 연결, `ingest_requeue_stale`·`ingest_files_expire` 호출 없음, 사진 정리 크론 없음, 추첨 시드 해시 표시 없음)을 `NEXT.md`에 올렸다. 총무 대화창을 작업 서버에 붙이는 플랜 22(제안, 맥락만·지킴 네 층)를 썼다.
- 2026-11-30 정리: #43·#19·#44를 main에 병합, #20 닫음, 병합된 갈래 브랜치와 하위 세션 정리. 다음 손은 `NEXT.md`(작업 서버 배포 → 웹 업로드 연결 → 실제 길드 QA).
- 2026-11-29 작업 서버 Modal 배포 준비(갈래 A, 브랜치 feat/v3-a-modal-deploy, D90): `ax-agent/jobserver/modal_app.py`(한 컨테이너에 FastAPI와 작업 일꾼, 작업 폴더는 Volume), `product/bin/guildops-modal`, Modal 없이 도는 시험. 배포는 안 했다. 원격 SQL 022–037은 2026-11-29 적용(표 54·함수 87, 로컬과 같음). min의 체크리스트는 `NEXT.md`.
- 2026-11-29 갈래 A 수식 안 숫자의 증거를 계속 찾기(브랜치 feat/v3-a-rate-evidence): 증거 패턴 목록(버전 있는 데이터), 같은 증명, 다시 올릴 때 이어받기·`rate_drift`, 모델 가리킴(`rate_hypothesis`, 기본 꺼짐). 남은 그룹은 지금 풀지 않음(min), 근거 칸 지정 경로는 뺌. 로드나인 8 중 6 풀림. `CHANGELOG.md` 같은 날 절. B 화면 연결은 남았다.
- 2026-11-29 갈래 A 수식 안 숫자를 판매 합계에서 되짚기(브랜치 feat/v3-a-derived-rate): 시트가 스스로 설명하는 그룹만 `derived`, `POST /records/calc`가 `total`을 받아 결과값까지 엔진이 계산, cut은 분배 정책의 비율 하나(`group: cut`). `CHANGELOG.md` 같은 날 절. B 화면 연결은 남았다.
- 2026-11-29 갈래 A 새 기록 배치(`record_layout.json`)와 작업 서버 `POST /records/calc`·`/records/restore`(엔진 분배, 브랜치 feat/v3-a-record-layout): `CHANGELOG.md` 같은 날 절. B 화면 연결(`GUILDOPS_FACE_SHEET_CALC`가 이 엔드포인트를 부르게)은 남았다.
- 2026-11-28 갈래 A 녹화·시트 기준 비교(브랜치 feat/v3-a-recording): 분배 결과 칸 시트=저장=엔진 전부 같음, API 키 없을 때 모델 실패 처리. `wiki/findings.md`, `CHANGELOG.md` 같은 날 절. 길드 × 콘텐츠 비율 비교와 합성 비율 사례(`examples/ax-agent/ratio_cases/`)도 같은 브랜치.
- 갈래 A(`feat/v3-a-langgraph`, D83·D85): `product/bin/ax-pipeline run`이 아홉 노드를 LangGraph 한 번으로 돈다. 세 실제 워크북이 수동 확정과 같은 확정 해시. 오류 목록 줄 `ingest_issues`(값·이름 없음). Anthropic API 실행기(`--model api`)와 보내기 전 허용 어휘 관문. 에이전트 검토 모델, 재업로드·서비스 입력 우선, 다른 양식 13종, 작업 서버 뼈대(`product/bin/ax-pipeline serve`). D86–D90 반영: 원문 전송, 묶음 셋·병렬, 자동 2회, 운영 안내서. D91: 칸째 적재를 없애고 서비스 계획(쓰는 것만, 증명 뒤 저장), 외부 값 고정, 없는 탭 참조 AI 처리, 엔진 INDIRECT·OFFSET·이름 범위. 테스트 `product/bin/ax-pipeline test`. 2026-11-28 `main` 합침(A16)·병합(#21)과 로컬 작업 서버 시험(A17) 끝. 모델 캐시는 새 열쇠로 이어 `--model cache` 세 길드 확정. 2026-11-28 실제 모델 새 호출(A18): 세 길드 `confirmed`·입력 206·75,963·8,639(D91과 같음), 모델 컨텍스트 목록 `ax-agent/jobserver/context_manifest.json`. A19: 모델 호출 전부 실패 → `needs_review`와 분류 단계 재실행(`POST /jobs/{id}/rerun-classify`), 로드나인 저장 입력 75,963 → 12,262(증명 차이 0), 발표 자료 `goals/streams/A-ax-agent-flow-deck.html`. A20: 히트2 분류 흔들림(날짜 탭 11개 = 지난 판매 기록) 조사와 노드 팩 판단 기준 초안, 33개 항목 6/6 원본 보기. A21: `run.json`에 `origin`·`job_id`·`rerun_of`, 멈춘 실행도 오류 줄·운영 안내서 파일을 씀. A22: 서비스 기준 분류와 길드 분배 정책 제안(`distribution_policy`, 총무 비율 조절 경로), 합성 시트 화면 캡처. A23: 수식 안 숫자 lift, SQL 030 작업 서버 DB 업로드 읽기, 같은 모양 탭 사후 검사.
- 2026-11-28 분배 비율(브랜치 feat/v3-b-ratio, A 계약 v0.1): 비율 탭, 029b 판·승인, 스크린샷 goals/streams/screens. 작업 서버 반영은 서버 연결 뒤.
- 2026-11-28 갈래 B 2차(B6-1~3, B1b 핵심, 포스트그레스 B3/B5): `CHANGELOG.md` 같은 날 절. 경매 사진 화면과 B1b 얼굴 연결은 남았다.
- 2026-11-28 갈래 B 계약·B3·B4·B5(LIVE): `CHANGELOG.md` 같은 날 절. B6·B1b·포스트그레스 경로는 남았다.
- 2026-11-28 갈래 B QA 후속: POST 리다이렉트를 같은 출처 경로로(localhost 튐 제거), HTTP 합성 시험 25/26. min 결정 반영(거절 모달, 정정 사유 선택, 스샷 명단 정확 일치)은 `CHANGELOG.md` 2026-11-28 절.
- 2026-11-28 갈래 B 연결(`feat/v3-b-wire`): 화면 고치기·구성원 결과 표, 경매 아이템 사진 첨부, B1b 화면 연결(플래그 뒤, 계산 불가 시 초안 없음). `CHANGELOG.md` 같은 날 절. 남은 것은 시트 기본값 연결, 작업 서버 종단 시험, 로컬 Postgres 패리티, 스크린샷.
- 2026-11-27 갈래 B 일단 마감·`main` 병합(min): B1·B1c·B1d·B2·생성 문서·CI·폴더 이동·로컬 Postgres 확인까지 PR #22 → `main`. Vercel 루트 `product/face`, main 미리보기 Ready. 원격 SQL 023–025 미적용. 최종 QA·기능 점검은 ax-agent 마무리 뒤. 진행 기록 `goals/streams/B-platform-final.md` 끝.
- 2026-11-27 폴더 이동(min 지시): 맨 위가 곧 묶음 — `product/`(face·service·db·bin), `ax-agent/`(feature-context·mcp·skills 포함), `examples/`, `check/`, `.github/`, `wiki/`(sources 포함), `goals/`. 지도·검사 `check/relayout.py`, CI가 옛 경로를 막는다. Vercel 루트 변경은 병합 때.
- 3차 갈래 B(`feat/v3-b-platform`): B1 공동 콘텐츠 보상(D84) — 보상 등록의 `보탐 | 공성` 선택, 같은 흐름·같은 계산 경로, 배지, `023_content_kind.sql`(원격 미적용). B1c 참여 기록(총무 `명단 기록`·구성원 `참여 내역`). B1d 명단 작성 중·확정과 신규 인원 총무 승인. B2 개인 은행·출금 요청·처리함·사후 확인. 생성 문서(`wiki/sources/docs/generated/`)와 첫 CI(`.github/workflows/docs.yml`). B1b는 ax-agent 완료 뒤. 남은 B 플랜은 `goals/plans/v3-b2…b6`.
- 2차 브랜치 `feat/v2-sheet-fidelity`(PR #18, #22와 함께 `main`에 병합). 정지점 하나·결정론 순차 흐름. D71–D78 채택. F0 전수 조사 도구(`product/service/sheet_inventory.py`, 하네스 스키마 `sheet_inventory.schema.json`, work_unit `sheet_inventory`)와 세 워크북 결과(개수만, `wiki/findings.md`). F1a 엔진·검사기(틀린 칸 0, 미지원·비교 불가 남음). F1c 구글 정답 벡터 fail 0, 엄격 관문(히트2 통과, 두 워크북은 없는 탭 참조로 막힘). F2a 계산 정의·로컬 저장·부분 재계산(사슬 검사 PASS). 세 워크북 엄격 관문 PASS. F4 살림·조합·버림 분류(모델 제안)와 정지점 확인 화면(로컬). 세 길드 분류 에이전트 검토로 확정(D82). 머리글 가림 허용 목록. F4e 추적 파일의 작업시트 탭 이름에서 개인 이름 접두를 뺐다(`name_contains`, 검사 `test_repo_has_no_known_nickname_tabname`).

- 갈래 C 총무 대화창(`feat/v3-c-operator-chat`): C1 엔진 `product/face/features/operator-chat/engine/`(가림·구조·가짜 그래프·프롬프트 토큰 검사·턴 처리·CSV), C2 라우트(SSE), C3 화면 `/g/[guild]/operator-chat`(375px 확인). 실제 워크북 확인과 A 그래프 연결은 다음 손. 계약은 `goals/streams/C-operator-chat.md`.
- 2026-11-26 2차 방향 `goals/v2-sheet-fidelity.md`(F0–F4 끝, F5 배포 가능은 열림). D70 임시 사진 보관 채택.
- UI-15b 입찰 간소화와 확정 시 경매 자동 열기(`goals/archive/plans/ui-15b-bid-simplify-and-hours.md`)는 자동 테스트까지 통과했다. 시각 확인은 미완료다.
- UI-15a 기타메모 묶음·시트 넣기·전투력 문구 정리(`goals/archive/plans/ui-15a-memo-intake-power-cleanup.md`)는 자동 테스트까지 통과했다. 시각 확인은 미완료다.
- UI-14 보탐 기록 단계형 입력(`goals/archive/plans/ui-14-raid-wizard.md`)은 자동 테스트까지 통과했다. 시각 확인은 미완료다.
- UI-04b 내 현황 묶음 배치(`goals/archive/plans/ui-04b-home-groups.md`)는 자동 테스트까지 통과했다. 시각 확인은 미완료다.
- UI-10 입찰·승인·질문 패널은 합성 fixture 테스트까지 통과했다. 시각 확인은 미완료다.

- UI-09 시트 가져오기와 구성원 원본 보기를 합성 브라우저에서 검증했다.

- UI-08 보탐과 전투력 사진 입력 및 기존 확인 화면을 합성 브라우저에서 검증했다.

- UI-07에서 메모·검토, 규칙 안내, 데모 입장과 세션 화면을 정리했다.

- UI-06 은행관리에서 잔액·잔여·확정 분배와 정산 상세를 합성 화면으로 확인했다.

- 2026-11-25 화면 업데이트 기준선. 합성 25개 화면을 1440px, 1024px, 375px의 라이트·다크에서 캡처했다. 실행 순서는 `goals/ui-redesign-master.md`다.
- 화면 UI-02에서 라이트·다크의 버튼과 상태 대비, 포커스 및 좁은 화면의 터치 높이를 적용했다. 공통 컴포넌트는 `product/face/components/ui/`에 있다.
- 화면 UI-03에서 데스크톱 사이드바와 위치·기간 표시를 구성했다. 모바일의 하단 네 탭과 권한별 상단 메뉴를 합성 화면에서 확인했다.
- 화면 UI-04에서 내 현황의 잔액·확정 몫, 참여·입찰, 은행 활동을 배치했다. 합성 375px 화면에서 기간을 보존한 입찰 링크를 확인했다.
- 화면 UI-05에서 명단의 화면 내 검색·클래스 선택과 캐릭터 상세, 읽기 전용 원본 보기를 적용했다.

- 2026-11-25 플랜 21b: 초대 확인 POST, `__Host-` 쿠키 14일, zip·이미지 상한, CSP, `face_read` v2 `staff`, 길드 읽기 404. D69는 기존 줄이다. 기계 버전은 `0.3.0` 그대로.
- 2026-11-24 플랜 20b: Next 면 `/g/[guild]`는 `faceRead` 한 번, 영역 이동은 `next/link`, 함수 지역 `sin1`, 쓰기 뒤 길드 캐시 무효화. D68은 기존 줄이다.
- 2026-11-24 v0.7 플랜 13–19 완료: 세션 권한, 관리자 사용량, 분배 방식 함수, 스샷 읽기, 입찰·추첨, 계산 역할 시트 넣기(D67). 배포 https://guildops-gray.vercel.app (합성 데모).

- 2026-11-24 v0.7 방향 추가본과 D50–D62. 열린 목표 `goals/v0.7-direction.md`(플랜 13–19). 화면 설계 `wiki/sources/docs/SCREEN_DESIGN.md`(채택)와 목업 `wiki/sources/references/screen-design-v0.7.html`(합성). 플랜 14가 `product/face/`를 그 화면에 맞췄다. DB 테넌트 설계 `wiki/sources/docs/DB_TENANCY_v0.7.md`. 구현 위임 진입점 `./product/bin/grok-implement`(D60). 새 레퍼런스 `wiki/sources/references/UX_REFERENCES_v0.7.md`.

- v0.4 설계서와 목적 원고, v0.5 면 추가본, v0.6 스택 추가본. 덮어 쓰지 않음
- 열린 플랜 `goals/v0.7-direction.md`. 플랜 10 로컬 Next 면은 `product/face/`. 11 JSON은 들어왔다. 12 SQL 함수는 플랜 16에 합쳤다
- 목적 `wiki/sources/vision/PURPOSE.md`, 지금 숫자 `STATUS.md`, 다음 손 `NEXT.md`, 작업 방법 `AGENTS.md`
- 매핑 제안 계약 `1.0.0`(2026-12-02 min 승인, D106; 이전 `0.1.0-unapproved` 파일은 기록)과 `python3 check/check_mapping_proposal.py`
- PR 문서·버전 검사 `python3 check/check_pr_docs.py`
- 합성 시트 어댑터, 매핑 승인, 균등 분배 원장, 길드 범위 조회
- 7일 대시보드와 칸 요약 챗봇. 시트는 연결·기록 POST만. 전투력은 스펙 필드
- 시트 MCP 넷. 원장 반영 도구 없음. 검사는 합성 시트
- 세션 묶음 `examples/ax-agent/sessions/service-face-v0.5/`. `serve`는 그래프를 호출하지 않음
- 제품 팩 `ax-agent/feature-context/features/`, 노드 팩 `ax-agent/model-context/`
- `ax-guildops` 공개 스키마 표 26개, RLS, 합성 시드. DualConn. v0.7 테넌트 SQL `product/db/v07/`(플랜 16a, 묶음 UUID·하위 bigint·복합 외래키)
- 칸 규격 `wiki/sources/docs/DASHBOARD_SPEC.md`, 병합 `wiki/sources/docs/SHEET_MERGE.md`
- 지금 동작 `wiki/sources/docs/FUNCTIONAL_SPEC.md`, `wiki/sources/docs/REQUIREMENTS.md`, `wiki/sources/docs/ARCHITECTURE.md`. 로컬 확인 주소와 DualConn·표 묶음 다이어그램이 있다
- 문서 원본은 `wiki/sources/`. 매핑 계약은 `ax-agent/feature-context/contracts/`. 어댑터는 게임 패키지와 그 `test/`
- 로컬 Next 면은 내 현황 메인과 길드관리·은행관리·기타메모다. 기간은 1일·7일·1달이다. 분류와 화면 JSON 진입점이 있다. 라이브 면은 `var/`를 읽는다. 테스트 면은 합성이다. 배포 쿠키 `__Host-go_session`(로컬 `go_session`, 14일)과 초대 확인 POST, 데모 길드 읽기는 플랜 15a·21b. postgres 트랜잭션은 `guildops_app` 역할로 RLS를 탄다(15a2, `005_app_role.sql`은 저장소에만). 데이터 층은 `product/face/lib/data/`. 서비스 관리자만 `/admin/usage`를 본다(15b). SQL 분배와 게임 프로필 시드는 플랜 16(`007`/`008`은 이 변경에서 원격 적용하지 않았다). 스크린샷 읽기는 플랜 17(`009`는 저장소에만). 새 D##는 없다.
- 채택 D14–D62. D26 한 시트 UI는 철회. D46 종이색은 철회. D47 캡처 구역은 철회(D57). D48은 Next 서버 경로와 입장. D49는 총무가 초안을 만들지 않고, 시트가 없으면 이 시스템에 참석을 적고, 시트가 있으면 로컬 워크북을 이 시스템으로 옮긴다. D44는 Next 면·SQL 정산·Python 어댑터. D45는 몫·은행·챗봇 / 명단 본문 / 줄 목록, 데스크톱 웹.
- 비공개 소스 원격 `https://github.com/aheyabaraya/guildops`

## 없는 것

- 작업 서버 배포(Modal 설정만 있음), 웹 업로드 → `ingest_files` → `ingest_jobs` 경로, 작업 서버 깨우기·멈춘 작업 되살리기·올린 파일 만료 호출
- 사진 정리 크론(`vercel.json`에 `crons` 없음)

- min이 승인한 canonical 필드 사전, 정책 카탈로그, ERD, SQL 잠금
- 실제 워크북 셀의 저장소 적재. 로컬 변환은 `var/`만 쓴다. Discord 로그인, OCR, 공식 게임 API
- 측정된 처리 시간, 매핑 적중, 운영 비용
- 공개 서비스 URL(운영 주소는 내렸고 미리보기만 있다)
- Discord 멤버십 단위 RLS
- `dashboard_view` JSON 진입점
- 로고와 토스 SDK는 가져오지 않는다
- `docs/review/` 보드, `product/service/ui.py` — 현재 트리에 없음

- 2026-12-03 오후: 승인 카드 작성자 이름(SQL 069)과 시트 다시 가져오기 정규화(ui-22)를 운영에 배포. 운영 확인: 「바뀌지 않았어요」, 승인 카드 「…가 만듦」.

## 다음으로 미룬 일

다음 손은 `NEXT.md`다(2026-11-30 다시 씀: 작업 서버 배포 → Supabase 링크 옮기기 → 웹 업로드 연결 → 실제 길드 QA → 대화창 마무리, min이 정할 것, 작은 남은 일). 원격 `guildops_v07`은 `001`–`037` 적용(2026-11-29). 지나간 갈래별 메모는 `CHANGELOG.md`와 `goals/streams/*.md` 세션 노트.
