# R03 — PR #13 병합 시험 (`feat/v07-functions` → `main`)

**상태:** 시험만. push / PR 열기 / 실제 병합 / 원격 SQL / 배포 없음.  
**작업 트리:** detached `origin/main` (`1f33145`).  
**시험일:** 2026-11-24.

## 한 줄 결론

**지금 팁은 그대로 병합하면 안 된다.** `check` 스위트가 G3·G4 상태 토큰 때문에 실패한다. 그 두 줄을 `열림`으로 되돌린 뒤에 병합한다.

## 병합 결과

| 항목 | 값 |
| --- | --- |
| `origin/main` | `1f33145` Merge pull request #12 (`docs/v0.7-direction`) |
| 시험한 병합 대상 | `6038a43` 목표 표의 배포·스샷 상태를 사실대로 고치고 플랜 20 줄을 더한다 |
| 시험 중 움직인 현재 팁 | `44dd8e4` 파운데이션을 0.3.0으로 올린다 |
| 조상 | `origin/main`은 두 팁 모두의 조상. fast-forward 가능 |
| `main`에만 있는 커밋 | 없음 |
| 브랜치에만 있는 커밋 | 40개 (`1f33145..44dd8e4`) |
| `git merge --no-ff --no-commit origin/feat/v07-functions` | 충돌 0. 자동 병합 후 커밋 전에 멈춤 |
| 자동 병합 파일 (시험 트리 `6038a43`) | 174 (추가 136, 수정 38) |

명령:

```
git merge-base --is-ancestor origin/main origin/feat/v07-functions
# exit 0 → fast-forward 가능
```

`--no-ff`라서 Git은 fast-forward 대신 병합 커밋을 준비했다. GitHub의 merge/squash도 충돌 없이 된다. 양쪽이 갈라진 이력은 아니다.

시험 중에 원격 팁이 두 번 움직였다.

1. fetch 직후 `4af1b7f` → 병합 시점 `6038a43` (목표 표 한 파일).
2. 테스트 도중 `44dd8e4` (파운데이션 `0.3.0`). `6038a43`의 자손이라 충돌은 없다.

전체 스위트는 `6038a43` 병합 트리에서 돌렸다. `44dd8e4`는 `git archive`로 문서·계약 검사와 `check`/`adapters` 스위트만 다시 돌렸다. 면·서비스 테스트는 `44dd8e4`에서 다시 돌리지 않았다. 그 커밋은 버전·계약 경로·검사기만 바꾼다.

## 충돌 표

충돌 없음. hunk를 고를 일 없음. `git merge --abort`로 시험 병합을 되돌렸다.

`main`에도 있고 브랜치에서 고친 파일은 38개다. `main` 쪽이 그 사이 바뀌지 않아서 자동으로 브랜치 쪽이 들어온다.

수정 38개: `CHANGELOG.md`, `NEXT.md`, `STATUS.md`, `check/check_v07_schema.py`, `check/test_check_v07_schema.py`, `face/app/g/[guild]/{approve,chat,connect,page,tonight}/route.js` 및 `page.js`, `face/app/{globals.css,page.js}`, `face/components/{GuildFace.js,areas.js}`, `face/lib/{fixture,http,model,query}.js`, `face/{next.config.mjs,package-lock.json,package.json}`, `goals/v0.7-direction.md`, `model-context/features/screenshot-read/games/{hit2,lordsnine,zeus}.json`, `schema/v07/README.md`, `service/{test_next_face.py,test_v07_remote.py,v07_apply.py}`, `sources/docs/{ARCHITECTURE,DB_TENANCY_v0.7,FUNCTIONAL_SPEC,REQUIREMENTS,SERVICE_GAPS}.md`, `wiki/{INDEX,decisions,status,versions}.md`.

## 테스트 표

라이브 원격 테스트는 `GUILDOPS_V07_LIVE`가 없어 건너뛴다. 기대한 동작이다. 서비스 스위트에서 36개 skip.

첫 번째 파이썬 실행은 `npm ci`와 겹쳐 `next: command not found`(exit 127)로 면 테스트 `setUpClass` 4개가 ERROR였다. 아래 숫자는 `npm ci` 이후 다시 돌린 결과다.

| 명령 | 결과 | 수 | 첫 실패 |
| --- | --- | --- | --- |
| `cd face && npm ci` | 설치 성공. audit 4건(high 1, moderate 3) | 패키지 231 | 실패 없음. high는 `postcss` (Next 15가 끌어옴). `npm audit fix --force`는 Next 16으로 올린다 |
| `cd face && node --test lib/` | PASS | 83 pass / 0 fail / 0 skip | — |
| `cd face && npx next build` | PASS | Next 15.5.29, 동적 라우트 포함 빌드 성공 | — |
| `python3 -m unittest discover -s service -p "test_*.py"` | PASS | Ran 298, skipped 36 | — |
| `python3 -m unittest discover -s check -p "test_*.py"` | FAIL | Ran 51, failures 2 | `test_cli_accepts_aligned_packet_and_does_not_apply` → `reasons: security_gap_closed`. 둘째 `test_security_gaps_stay_open` → `['security_gap_closed'] != []` |
| `python3 -m unittest discover -s ax-agent -p "test_*.py"` | PASS | Ran 45 | — |
| `python3 -m unittest discover -s adapters -p "test_*.py"` | PASS | Ran 9 | — |
| `python3 check/check_pr_docs.py` | PASS (`6038a43`와 `44dd8e4` 둘 다) | ACCEPT | — |
| `python3 check/check_mapping_proposal.py` | PASS | ACCEPT 1 / REJECT 3 (기대한 거부 픽스처) | — |
| `python3 check/check_v07_schema.py` | PASS | ACCEPT, 네트워크 없음 | — |

`44dd8e4` archive에서 다시 돌린 `check` 스위트도 같은 두 실패다. `check_pr_docs.py`와 매핑 검사는 파운데이션 `0.3.0`에서도 PASS다.

### check 실패 메시지 (그대로)

```
FAIL: test_cli_accepts_aligned_packet_and_does_not_apply
AssertionError: 1 != 0 : guildops-remote-schema-check
project: ax-guildops
decision: REJECT
applied: no
source_of_truth: sqlite
reasons: security_gap_closed
suite: FAIL

FAIL: test_security_gaps_stay_open
AssertionError: Lists differ: ['security_gap_closed'] != []
```

원인: `check/check_remote_schema.py`의 `OPEN_GAPS = ("G1","G2","G3","G4")`는 표 상태 칸이 `열림`일 때만 통과한다. 브랜치는 G3·G4를 `진행`으로 바꿨다. 정규식은 `열림|닫힘`만 보므로 `진행`은 없는 것과 같고 `security_gap_closed`가 난다.

`main`의 같은 줄은 `열림`이다. 파일 머리말도 아직 “G1–G4·G18은 열림이다”다. `AGENTS.md`는 이 초안이 보안 격차를 닫았다고 적지 말라고 한다. Discord 멤버십 RLS는 아직 없다.

고치는 길(새 결정을 만들지 않는 쪽): G3·G4 상태 칸을 다시 `열림`으로 두고, 뒤에 있는 진행 문장은 그대로 둔다. `STATUS.md`의 “G3·G4는 진행”도 같은 토큰에 맞춘다. 검사기를 느슨하게 만드는 일은 사람 채택 전이다.

## 위험 목록

### blocker

1. **G3·G4 상태 토큰 `진행` → `check` 스위트 실패.** 파일 `sources/docs/SERVICE_GAPS.md`. 현재 팁 `44dd8e4`에도 남아 있다. 병합 후 `python3 -m unittest discover -s check`가 빨간다.

### should-fix

2. **죽은 화면 복사본.** `face/components/areas.js`는 `HomeArea`/`GuildArea`/`BankArea`를 아직 가지고, HTML id도 `face/features/*/view.js`와 같다. 실제 페이지는 `face/features/shell/view.js`만 쓴다. `areas.js`를 import하는 코드는 없다. 플랜 19는 이 파일을 고치라고 했고, 플랜 20b가 면을 옮긴 뒤 지우지 않았다. 이후 수정이 빈 파일로 갈 수 있다.

3. **문서가 배포를 서로 다르게 적는다.** `NEXT.md`는 `https://guildops-gray.vercel.app`과 “Vercel 프로젝트는 없다”를 같이 둔다. `STATUS.md`는 “서비스 URL은 없다”, “공개 URL은 없다”. `wiki/status.md`의 있는 것은 배포 URL과 플랜 13–19 완료를 적고, 없는 것은 아직 “사전 입찰·추첨, 웹 배포”와 “출시된 서비스와 공개 URL”을 적는다. `goals/v0.7-direction.md`는 운영 배포를 내리고 미리보기만 둔다고 한다.

4. **`.gitignore`에 `*.xlsx`/`*.xls`가 없다.** `.vercelignore`에만 있다. `var/` 아래 xlsx는 `var/` 규칙으로 막히지만, 저장소 루트나 다른 경로의 실제 워크북은 `git add`가 받는다. 이번 병합 인덱스에는 xlsx가 없다.

5. **`check_v07_schema.py`의 `REQUIRED_V07_SQL`이 적용 목록보다 짧다.** `service/v07_apply.py`는 `001`–`018`을 순서대로 쓴다. 디스크의 sql도 같다. 중복 번호·빠진 번호는 없다. 그런데 `REQUIRED_V07_SQL`에 `006_usage_admin_only.sql`, `011_sheet_tabs.sql`, `012_app_crypto_grants.sql`, `014_sheet_tab_calc_role.sql`, `015_guild_slugs.sql`이 없다. 그 다섯이 사라져도 이 필수 목록은 통과할 수 있다. glob은 모든 `*.sql`을 읽는다.

6. **`schema/v07/README.md` 표가 `009`–`015`를 빠뜨린다.** 적용 스크립트에는 있다.

### note

7. **VERSION.** 시험 트리 `6038a43`은 파운데이션이 아직 `0.2.8`이었다. `AGENTS.md`는 계약 값이 바뀔 때 새 계약 파일을 두고 `VERSION`을 맞추라고 한다. 매핑 계약 규칙 문자열은 `0.1.0-unapproved`로 그대로다. `check_pr_docs.py`는 `0.2.8`에서도 통과했다. 스키마는 `schema/v07/00N_*.sql` 번호로 이미 버전이 있다. 시험 중에 올라온 `44dd8e4`가 파운데이션을 `0.3.0`으로 올리고 `mapping-proposal.foundation-0.3.0.json`을 추가했다. 이전 `mapping-proposal.v0.1.unapproved.json`은 남긴다. 지금 팁은 그 규칙과 맞다. **지금 팁 기준으로 VERSION 미인상은 더 이상 병합 막개가 아니다.**

8. **도우미가 두 벌.** `face/lib/fixture.js`(화면 문구)와 `face/lib/data/fixture.js`(데이터 층, 전자를 import). `ax-agent/calc_graph.py`와 `face/lib/intake/calc_graph.js`, `ax-agent/classify_any.py`와 `face/lib/intake/classify.js`는 합의 테스트가 있다.

9. **CSS 클래스 이름.** `globals.css`와 `BidArea.module.css`/`IntakeScreen.module.css`에 `badge`/`card`/`chip`/`notice`/`wrap`이 같이 있다. CSS module이라 전역과 섞이지 않는다.

10. **AREAS 키.** 원본은 `face/lib/query.js` 하나다. 중복 키 없음. `MAIN_AREAS`는 그 부분집합.

11. **섞이면 안 되는 파일.** 병합 인덱스에 루트 `package-lock.json`, `.vercel/`, `supabase/.temp`, `var/`, xlsx, env 없음. `face/package-lock.json`은 `face/` 안이고 정상. `sources/references/ui-captures/*.png`는 `main`에 이미 있는 레퍼런스 캡처다. `ax-agent/calc_real_expected.json`은 탭 이름 73개와 역할·영역만 있고 셀 값·닉네임·금액은 없다(플랜 19c).

12. **ignore 구멍.** 루트 `.gitignore`에 `.xlsx`, `.png`, 루트 `.vercel/`이 없다. `face/.gitignore`는 `.vercel`만. `supabase/.temp/`와 `var/`는 있다.

13. **`/login/discord`.** GET이 `/`로 302만 한다. OAuth가 아니다. `NEXT.md`는 Discord 로그인이 없다고 적는다.

14. **npm audit high `postcss`.** Next 15 의존. force fix는 Next 16. 이번 병합을 막을 정도는 아니다.

15. **G41·G42는 `닫힘`.** 검사기의 `OPEN_GAPS` 밖이라 스위트는 통과한다. G44는 아직 “플랜 18”을 다음처럼 적는데 플랜 18은 이 PR에 들어 있다.

16. **SQL 원격 적용 서술.** `CHANGELOG`는 001–014 적용, `STATUS`는 007/008/009는 이 변경에서 적용하지 않음, `NEXT`는 20a SQL 적용이 다음 손, `goals/v0.7-direction.md`는 016–018 적용. 운영자가 무엇이 이미 `guildops_v07`에 있는지 이 저장소만으로 확정할 수 없다. 이번 시험은 SQL을 적용하지 않았다.

## 판정

**G3·G4 상태 칸을 `열림`으로 되돌리고 `check` 스위트가 통과한 뒤에 병합한다.**

충돌은 없다. fast-forward 가능하다. 면 빌드, 면 단위 테스트 83, 서비스 298(skip 36), ax-agent 45, adapters 9, 매핑 검사, v0.7 스키마 검사, PR 문서 검사는 통과한다. 막개는 `python3 -m unittest discover -s check`의 `security_gap_closed` 두 건이다. 현재 팁 `44dd8e4`의 0.3.0 인상은 그 막개를 없애지 않는다.

## 정리

시험 병합은 `git merge --abort`로 되돌렸다. 이 보고서는 untracked로 남긴다. 커밋·push·PR 조작·원격 SQL 없음.
