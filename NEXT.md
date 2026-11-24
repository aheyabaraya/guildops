# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-24. 기계 버전은 `0.2.8`이다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금

2026-11-24 min이 방향을 바꾸고 v0.7 문서와 화면 설계를 채택했다(D50–D60). 방향 원문은 `sources/implementation/GuildOps_AX_Direction_v0.7.md`, 열린 목표는 `goals/v0.7-direction.md`(플랜 13–19)다. 요약: AI는 스크린샷을 읽어 입력하고 금액은 코드가 계산한다. 분배는 그 길드 시트 공식, 없으면 균등. 총무는 등급과 내판가만 적는다. 판매는 봉인 범위 입찰과 동률 공개 추첨. 메인은 내 현황, 영역은 길드관리·은행관리·기타메모. 웹 배포가 Discord보다 먼저. 화면은 둥근·컴팩트·저채도로 새로 그린다.

`face/`는 채택된 화면 설계(내 현황·세 영역·1일/7일/1달)다. 로컬 `serve` 정산은 `service/pipeline.py`의 균등 분배다. Next 면 정산은 `guildops_v07` 분배 함수다. `serve --remote`는 `ax-guildops`에 연결한다. 기본 `serve`는 SQLite다. Discord 로그인은 없다. 플랜 16a SQL·검사·적용 스크립트는 `schema/v07/`와 `./bin/guildops-v07-apply`다. 플랜 16 프로필 시드와 분배 함수는 `007`/`008`이다. 플랜 15a 세션·초대·데모 길드는 `face/lib/data/`다. 플랜 15b 사용량 화면은 `/admin/usage`다.

## 다음 손

작업 방식(D60): 이 세션이 `goals/plans/NN-*.md` 플랜과 스니펫을 쓰고, `./bin/grok-implement goals/plans/NN-*.md`로 Grok 4.6 xhigh에 넘기고, 결과를 테스트로 검증한다. 실행 순서는 13 → 14 → 16a → 15a → 15b → 15 → 16 → 17 → 18 → 19다(`goals/v0.7-direction.md`).

0. **디자인은 v0.7 원안 유지(D66).** v0.8 토큰 초안은 참고만. 바로 기능 구현으로 간다.
1. **플랜 16a 완료.** 2026-11-24 `guildops_v07` 적용, 표 25개, 산 제약 테스트 4개 통과. 앱 `serve`는 아직 `public`을 쓴다.
2. **플랜 15a·15a2 완료.** `go_session` 쿠키, 해시 세션, `requireGuildRole`, 총무 초대 링크, 데모 길드 읽기. 데이터 층은 fixture와 postgres다. postgres 트랜잭션은 `set local role guildops_app` 뒤에 `app.user_id`를 싣는다. `004_demo_and_invites.sql`과 `005_app_role.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다.
3. **플랜 15b 완료.** 서비스 관리자만 `/admin/usage`를 본다. `model_usage_logs` 합계. 길드 역할로는 못 본다(D64).
4. **플랜 15 웹 배포.** Vercel GuildOps 프로젝트와 `ax-guildops`. 세션 없으면 데모만, 실제 길드는 세션으로.
5. **플랜 16 완료(저장소).** 게임 프로필 시드와 분배·승인·반영 함수, 보탐 방식 선택. `007_profiles_and_splits.sql`과 `008_seed_profiles.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다. 검증자가 `./bin/guildops-v07-apply`로 적용한다.
6. **플랜 17 완료(저장소).** 보탐 기록·전투력 올리기에 사진 올리기. 읽기는 한 번이고 사진은 저장하지 않는다. 로컬 `claude -p` Haiku, 배포 Anthropic API. 확인한 줄만 참석·전리품·전투력 스냅샷. `009_screenshot_writes.sql`은 저장소에 있고 이 변경에서 원격 적용하지 않았다.
7. 그다음 18 입찰·추첨·우선 룰(SQL은 `schema/v07/010_auctions.sql`), 19 시트 넣기 세 영역.
8. PR #11 머지는 사람 검토 뒤에 정한다. 이 파일이 머지를 대신하지 않는다.
9. Discord 로그인과 멤버십 RLS는 백로그다. 사람 승인 뒤에 별도 플랜으로 연다.
10. Phase 0 스키마 잠금(`DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본)은 min 승인 전이다. D58 DB 설계가 그 ERD의 바탕이 된다.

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
| Vercel | GuildOps 프로젝트는 없다. | v0.7 플랜 15에서 만든다(D56). 그 전에는 만들지 않는다. |

## 아직 하지 않는 일

실제 XLSX 셀·스크린샷의 저장소 적재, Discord OAuth, 봇, 공식 게임 API 클라이언트, 시세 크롤링, 다른 Supabase 프로젝트 생성, 측정값 발표. Vercel 배포는 v0.7 플랜 15가 오기 전에는 만들지 않는다. 로고와 토스 SDK는 가져오지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
