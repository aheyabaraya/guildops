# GuildOps

기존 GuildOps CORE 케이스의 작업 공간이다. 네 번째 포트폴리오 프로젝트가 아니다.

작업 규칙: `AGENTS.md`  
다음 작업: `NEXT.md`  
목적: `PURPOSE.md`  
지금 상태: `STATUS.md`  
위키: `wiki/INDEX.md`

v0.4 설계서는 구축 계약이고, v0.4 포트폴리오 원고는 목적이다. 둘 다 `sources/`에 있다. 이 디렉터리는 서비스를 출시하지 않았고, 측정값을 가지고 있지 않다.

## 로컬 슬라이스

합성 데이터만 사용한다. 서버는 이 컴퓨터의 `127.0.0.1:8765`에만 연다.

```sh
python3 -m unittest check.test_check_mapping_proposal service.test_pipeline
python3 -m service.cli
./bin/guildops serve
```

`serve`를 연 뒤 `/`에서 게임별 길드원 보기와 운영자 보기를 연다. 운영자 화면에서 예산 100을 세 명에게 나누면 잔여 1이 남고, 다른 사람의 승인 뒤에 원장 항목 4개가 생긴다.

## 계약 검사

Python 표준 라이브러리만 사용한다.

```sh
python3 check/check_mapping_proposal.py
python3 check/test_check_mapping_proposal.py
./bin/check
```

맞는 매핑 제안 하나를 받아들이고, 허용 목록 밖 대상, 출처 누락, 승인된 금액으로 적힌 제안을 거부하면 통과한다.

## 같이 읽을 문서

- `references/FEATURE_ANALYSIS.md` — 아이돌과 공개 제품의 기능 비교. 비교한 기능은 구현하지 않았다.
- `gaps/SERVICE_GAPS.md` — 서비스에 필요하지만 아직 열려 있는 항목.
- `CHANGELOG.md` — `0.1.0` 파운데이션, `0.2.0` 로컬 초안, `0.2.5` 두 세션 목표.
- `goals/` — 다음 두 세션의 목표 원문.
- `docs/FUNCTIONAL_SPEC.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md` — 기본 가지가 지금 하는 일. 개발 변경과 같은 PR에서 고친다.
