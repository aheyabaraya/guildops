# 목표 — 서비스 이후 제작 그래프

이 파일은 **길드 서비스 면이 보인 뒤에** 손대는 계획이다. 플랜 09가 세션 묶음 `ax-agent/sessions/service-face-v0.5/`를 이었다. `serve`는 그래프를 호출하지 않는다. 제품 금액 규칙은 `AGENTS.md`가 이긴다.

## 왜 나중인가

`ax-agent/`의 아홉 노드는 설계 과정을 고정하려는 초안이다. 설계안 문장은 유지한다. 지금 코드는 서비스를 보여 주는 실행기가 아니다. 서비스를 만든 세션 기록이 있어야 그래프에 실제 흐름을 넣을 수 있다.

## 현재 구현 기준 (손대지 않고 읽는 것)

| 지금 있는 것 | 나중에 그래프가 쓰는 방식 |
| --- | --- |
| `ax-agent/graph.yaml` 아홉 노드, `human_packet_before_implement` | 노드 이름은 유지. 호출은 `serve`가 아니라 세션 하네스 |
| `ax-agent/check_node_output.py` | 서비스 PR의 사람 보고 JSON을 검사 |
| `model-context/features/mapping.md` + `./bin/grok-feature mapping` | 수집 도구. 제작 그래프의 한 스킬로 연결 |
| `adapters/` + `check/check_mapping_proposal.py` + `stage_sheet` | 시트 재조합의 결정론 구간. 그래프가 금액을 승인하지 않음 |
| `service/pipeline.py` equal_split, 승인, 원장 | 판단 대상. 그래프는 이 코드가 목적을 지키는지 검사 |
| `service/chat.py` | 인사이트 면. 승인 문장 거절은 계약 |
| `wiki/findings.md`, `wiki/decisions.md`, 세션 기록 | `frame`/`evidence`/`findings`/`human_packet`의 근거 |
| `service.test_*` | `judge_result`의 근거 |

## 연결 순서 (서비스 면 완료 후)

1. 대시보드+챗봇 세션의 채팅·PR·테스트를 한 묶음으로 모은다. 닉네임과 xlsx는 넣지 않는다.
2. 그 묶음을 노드 입력으로 나눈다. 문제 정의=`frame`, 시트·테스트=`evidence`, 조사=`findings`, 선택지=`options`, 구조=`structure`, 사람 채택=`human_packet`, 코드=`implement`, 테스트=`judge_result`, 다음 일=`handoff`.
3. 수집·매핑은 `source-to-schema` 도구로 그래프 뒤에 붙인다. 대시보드의 시트 넣기가 그 도구를 부른다.
4. 적용 이름은 계속 `guildops-service`다. 다른 AX는 적용 이름만 추가한다.
5. `serve`는 제작 그래프를 호출하지 않는다. 그래프는 개발 세션을 돌린다.

## 완료 (나중)

세션 기록 하나로 아홉 노드 JSON이 나오고, 검사기가 금액 승인 상태를 거부하고, 매핑 도구와 길드 서비스 코드가 근거로 연결되면 완료다. 그 전에는 `ax-agent/`를 고쳐서 서비스를 대체하지 않는다.

## 하지 않는 일

`ax-agent/`로 서비스를 대체하기, 노드 추가, `serve`에서 그래프 호출, 시트를 그래프에 통째로 넣기, 설계서 v0.4 덮어쓰기. `work_units`는 노드가 아니다.
