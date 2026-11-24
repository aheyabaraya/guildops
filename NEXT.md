# 다음에 할 일

이 파일은 매 PR마다 고친다. 다음 세션이 작업을 시작하기 전에 읽는 목록이다. `AGENTS.md` 바로 다음이다. 이 파일은 지침, 계약, 모델 컨텍스트, 스킬을 덮어쓰지 않는다. 여기 있는 항목을 했다고 적기 전에는 구현하지 않는다.

기준일: 2026-11-23. 기계 버전은 `0.2.8`이다. 매핑 계약은 `0.1.0-unapproved`이고 min 승인이 아니다.

## 지금

문서 원본은 `sources/` 아래다. 목적은 `sources/vision/PURPOSE.md`다. 지금 동작은 `sources/docs/FUNCTIONAL_SPEC.md`, `sources/docs/REQUIREMENTS.md`, `sources/docs/ARCHITECTURE.md`로 로컬 `serve`와 같이 본다. 매핑 계약은 `model-context/contracts/`다. 어댑터는 `adapters/zeus`·`lordsnine`·`hit2` 패키지와 그 `test/`다. 제품 팩과 노드 팩은 합치지 않는다. 플랜 01–09는 `goals/archive/plans/`에 있다. `serve --remote`는 `ax-guildops`에 연결한다. 조회는 캐시, 쓰기는 원격이다. 기본 `serve`는 SQLite다. `serve`는 그래프를 호출하지 않는다. Discord 로그인은 없다.

면의 목적은 `sources/vision/PURPOSE.md`다. 지금 숫자는 `STATUS.md`다. 최종 설계 목적지는 `sources/implementation/` v0.4다. 면 잠금은 v0.5, 스택 분리는 v0.6 추가본이다. 열린 플랜은 `goals/next-sql-face.md`다. 제품 면의 서버는 `face/` Next다. `./bin/guildops-face`는 `127.0.0.1:3456`만 연다. `/`는 입장이고 캡처의 껍질이 아니다. `/g/[guild]`가 작업 화면이다. 그 구역은 D47 캡처다. 색과 장식은 그 캡처에서 가져오지 않는다(D48). 테스트 면의 숫자는 합성이다. 라이브 면은 `python3 -m service.frame_view`로 `var/`를 읽는다. `service/web.py` HTML은 남아 있다.

## 다음 손

1. `./bin/guildops-face`로 `http://127.0.0.1:3456`을 연 뒤, 세 길드의 홈이 한 화면에 들어오는지 보고, 버튼을 연 목록의 이름과 수치가 시트와 맞는지 사람이 판단한다. 서버는 켜 두지 않는다. 분류는 `python3 ax-agent/classify_frame.py`, 화면 JSON은 `python3 -m service.frame_view`다. 기록은 `var/`만이다. 한 구역은 24줄까지 보여 주고, 칸 읽기는 첫 글자와 첫 숫자다. 원장 큰 숫자는 시트 은행이 아니다. 검산은 원장에 넣지 않는다. 남은 불일치는 `wiki/findings.md`의 2026-11-23 첫 화면이다.
2. 플랜 12. Postgres `equal_split`·길드 잔여·`approver_must_differ`. 그 다음에 `service/web.py` HTML을 제품 면에서 뺀다.
3. PR #11 머지는 사람 검토 뒤에 정한다. 이 파일이 머지를 대신하지 않는다.
4. Discord 로그인과 멤버십 단위 RLS는 사람 승인 뒤에 별도 항목으로 연다. 새 플랜은 `goals/`에 두고, 끝나면 `goals/archive/`로 옮긴다.
5. 등급, 세율, 수식, 기초잔액 칸은 로컬 워크북에서 unresolved다. 시트에 없는 숫자를 만들지 않는다.
6. Phase 0 스키마 잠금(`DATA_DICTIONARY`, `POLICY_CATALOG`, `ERD`, `SOURCE_MAPPING` 확정본)은 min 승인 전이다. 빈 표 적용은 잠금이 아니다.

## PR 확인

마무리할 때 같은 변경에서 맞춘다.

```sh
python3 check/check_pr_docs.py
python3 check/check_mapping_proposal.py
```

`NEXT.md`, `STATUS.md`, `wiki/decisions.md`를 이 PR 기준으로 확인하고, `VERSION`과 계약 JSON이 같은지 본다.

## 작업 순서

1. `AGENTS.md`, `wiki/INDEX.md`, 기획·설계 현재본(`sources/vision/PURPOSE.md`, `sources/docs/DASHBOARD_SPEC.md`, `sources/docs/SHEET_MERGE.md`, `goals/next-sql-face.md`), 이 파일, `STATUS.md`를 읽는다.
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
| Supabase | 조직 `guildops`, 프로젝트 `ax-guildops`. 표 26개, RLS, 합성 시드. `serve --remote`가 읽고 쓴다. | Discord 멤버십 RLS는 다음 손. 토큰은 저장소와 채팅에 붙이지 않는다. |
| Discord | 연결하지 않았다. | 로그인과 봇은 사람 승인 뒤에 별도 항목으로 연다. |
| Vercel | GuildOps 프로젝트는 없다. | 화면을 배포하기 전에 프로젝트를 만들지 않는다. |

## 아직 하지 않는 일

실제 XLSX 셀의 저장소 적재, Discord OAuth, 봇, OCR, 공식 게임 API 클라이언트, Vercel 프로젝트 생성, 다른 Supabase 프로젝트 생성, 공개 배포, 측정값 발표. 화면 배치는 D47 캡처를 따른다. 로고와 토스 SDK는 가져오지 않는다. Next를 공개 배포하지 않는다. `aheyabaraya_prod`를 GuildOps 데이터베이스로 쓰지 않는다. 포트폴리오 `control/BACKLOG.yaml` 측정 DoD를 이 저장소에서 완료로 표시하지 않는다.

셀 수치와 수식은 계획 메모이다. 공개 성과 수치가 아니다.

## 완료 확인

기능을 추가하면 출시된 진입점을 호출하는 테스트가 나쁜 경우를 실패시켜야 한다. 지금 진입점은 `python3 check/check_mapping_proposal.py`와 `python3 check/check_pr_docs.py`이다.
