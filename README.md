# GuildOps

기존 GuildOps CORE 케이스의 작업 공간이다. 네 번째 포트폴리오 프로젝트가 아니다.

작업 규칙: `AGENTS.md`  
다음 작업: `NEXT.md`  
목적: `PURPOSE.md`  
지금 상태: `STATUS.md`  
위키: `wiki/INDEX.md`

v0.4 설계서는 구축 계약이고, v0.4 포트폴리오 원고는 목적이다. 둘 다 `sources/`에 있다. 이 디렉터리는 서비스를 출시하지 않았고, 측정값을 가지고 있지 않다.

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
- `CHANGELOG.md` — `0.1.0` 파운데이션.
