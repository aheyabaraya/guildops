# 매핑 제안 계약

파일: `mapping-proposal.foundation-0.4.0.json`  
버전: `1.0.0`  
상태: `approved` — 2026-12-02 min 승인(D106). 승인된 것은 AI 제안의 모양·허용 대상·금지 효과다. 운영 DB 스키마는 `product/db/v07/` SQL이 정한다.

검사기는 이 JSON의 allowlist, 상태 값, 출처 필드, 금액·신원·권한 효과, 금지 변환(`forbidden_transforms`), 저장 표 지도(`storage_targets`가 allowlist와 같은 이름을 덮는지)를 읽는다. 규칙을 검사 코드 안에만 숨겨 두지 않는다.

맞는 제안은 `examples/mapping-proposal/conforming-mapping-proposal.json`이다. 거절 픽스처는 허용 목록 밖 대상, 파일 해시·근거 셀 누락, 제안을 승인된 원장 금액으로 적은 경우이다.

실행:

```sh
python3 check/check_mapping_proposal.py
python3 check/test_check_mapping_proposal.py
```

`guildops`에서 `./product/bin/check`로도 같은 검사를 실행한다. 의존 패키지와 가상환경은 쓰지 않는다.


## 파일

- `mapping-proposal.foundation-0.4.0.json` — 현재(2026-12-02, 파운데이션 0.4.0, 계약 1.0.0 승인, D106). 0.1.0과 다른 점: `users`·`memberships`·`discord_accounts`·`aliases`를 허용 대상에서 뺐다(D93·D97·D98·D100), `storage_targets`(승인 결과가 들어가는 `guildops_v07` 표), `field_policies`(지금 코드가 지키는 규칙과 결정 번호), `forbidden_transforms`, 금지 효과 추가(`create_character`·`link_owner`·`assign_role`, 정산 승인·반영).
- `mapping-proposal.foundation-0.3.1.json` — 0.3.1 기록(2026-11-25). 규칙은 0.1.0-unapproved.
- `mapping-proposal.foundation-0.3.0.json` — 0.3.0 기록.
- `mapping-proposal.v0.1.unapproved.json` — 0.2.8 때 파일. 지우지 않고 기록으로 둔다.

어느 파일이 현재인지는 `VERSION`의 `contract_file`이 정한다. 검사기는 그 값을 읽는다.
- `distribution-policy.v0.1.unapproved.json` — 길드 분배 정책 제안의 모양·저장 위치·규칙(2026-11-28, 갈래 A). 매핑 제안 계약과 별개이고 `VERSION`의 `contract_file`은 그대로다. 검사기는 `ax-agent/pipeline/policy.py`의 `policy_reasons`.
- `distribution-policy.v0.2.unapproved.json` — v0.1에 비율 그룹 `cut`(소스 `derived`)과 `derived_by`를 더한 제안(2026-11-29, 갈래 A). v0.1은 그대로 남기고, 이 파일도 `VERSION`의 `contract_file`을 바꾸지 않는다. 검사기는 같은 `policy_reasons`.
- `distribution-policy.v0.3.unapproved.json` — v0.2에 증거 규칙(다른 탭의 근거, 다시 증명, 모델 가리킴, 사람이 칸을 지정)을 더한 제안(2026-11-29, 갈래 A). v0.1·v0.2는 그대로 둔다. `VERSION`의 `contract_file`은 그대로다.
- `rate-evidence.v1.unapproved.json` — 수식 안 숫자의 증거 패턴 목록(버전 있는 데이터). 패턴은 확인 장소일 뿐이고 증명은 모두 같다(`ax-agent/pipeline/rate_evidence.py`). 제안이다.
