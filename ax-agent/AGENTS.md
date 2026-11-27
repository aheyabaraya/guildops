# AX 에이전트 그래프

이 디렉터리는 GuildOps 안의 재사용 하네스다. 네 번째 포트폴리오 프로젝트가 아니다.

이 그래프와, 이 그래프가 만드는 길드 시스템은 둘 다 GuildOps AX다. 길드 시스템의 면과 적재는 루트 `product/face/`와 `product/service/`다. 금액·신원·권한은 여기서 바꾸지 않는다.

제품의 금액, 신원, 권한 규칙이 여기와 충돌하면 `guildops/AGENTS.md`와 매핑 계약이 이긴다. 이 파일은 그 규칙을 느슨하게 만들지 않는다.

노드 모델 컨텍스트는 `ax-agent/model-context/`다. 제품 팩 `ax-agent/feature-context/features/`와 합치지 않는다.

## 그래프

노드는 `graph.yaml`의 순서다. `frame`, `evidence`, `findings`, `options`, `structure`, `human_packet`, `implement`, `judge_result`, `handoff`.

`human_packet`을 건너뛰고 `implement`로 가지 않는다. 사람이 그 보고를 보기 전에 스키마 잠금, 원격 데이터베이스 적용, 금액 정책 채택을 하지 않는다.

적용 이름은 `guildops-service` 하나다. 다른 AX는 적용 이름을 추가한다. 노드와 출력 스키마는 그대로 쓴다.

GuildOps 적용의 `work_units`(게임 필수, 시트 병합, 7일 대시보드 등)는 노드를 늘리지 않는다. 모델 한계 때문에 한 입씩 도는 조각이다. 목록은 `graph.yaml`과 `ax-agent/model-context/applications/guildops-service.md`다. 설계 추가본은 `wiki/sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md`다.

## 판단

결정론적 계산은 코드가 한다. AI는 그 결과와, 결정론이 아닌 해석이 목적을 지키는지 판단한다. 판단에는 위험, 효율, 유지보수, 확장이 모두 있다.

출력 상태은 `proposed`, `needs_human`, `rejected`만 된다. `approved`, `posted`, `locked`는 실패다.

사람 최종 검토 전에 운영 정책을 잠그지 않는다.

## 검사

`python3 ax-agent/check_node_output.py <output.json>`

읽을 파일 목록은 `python3 ax-agent/context_for_node.py <node_id> <application>`이다.

근거에 연결되지 않은 출력, 판단 누락, 근거 누락, 승인된 금액 상태를 거부하면 통과다.
