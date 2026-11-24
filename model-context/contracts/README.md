# 매핑 제안 계약

파일: `mapping-proposal.v0.1.unapproved.json`  
버전: `0.1.0-unapproved`  
상태: 승인 전 초안. 운영 스키마 잠금이 아니다.

검사기는 이 JSON의 allowlist, 상태 값, 출처 필드, 금액·신원·권한 효과를 읽는다. 규칙을 검사 코드 안에만 숨겨 두지 않는다.

맞는 제안은 `fixtures/conforming-mapping-proposal.json`이다. 거절 픽스처는 허용 목록 밖 대상, 파일 해시·근거 셀 누락, 제안을 승인된 원장 금액으로 적은 경우이다.

실행:

```sh
python3 check/check_mapping_proposal.py
python3 check/test_check_mapping_proposal.py
```

`guildops`에서 `./bin/check`로도 같은 검사를 실행한다. 의존 패키지와 가상환경은 쓰지 않는다.
