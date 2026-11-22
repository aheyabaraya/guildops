# guildops-service

이 파일은 GuildOps에 그래프를 붙일 때의 적용 팩이다. 노드가 조사하는 순서는 `ax-agent/model-context/nodes/`에 있다.

## 목적

GuildOps의 현업은 길드 운영이다. 입력과 설명이 한 사람에게 몰리는 일과, 구성원이 분배 근거를 보지 못하는 일을 줄인다. 적용 목적 문장은 `PURPOSE.md`와 `AGENTS.md`의 판단 순서에 있다. 이 팩은 그 문장을 금액 규칙으로 다시 풀지 않는다.

## 제품 규칙

금액, 신원, 권한의 문장은 `AGENTS.md`와 매핑 계약이 정한다. `structure_amount_effect`는 `none`이다. 노드 출력은 금액을 확정하지 않는다.

## 근거 범위

저장소 근거의 상대 경로는 `guildops-service.json`의 `evidence_repo_prefixes` 안에 있는 파일만 가리킨다. 접두사는 `ax-agent/`, `goals/`, `schema/draft/`, `check/`, `contracts/`, `model-context/`, `service/`, `adapters/`다.

## 사람 검토

스키마 잠금, 금액 확정, 권한 변경은 사람이 `human_packet`을 본 뒤에 정한다. 이 팩의 출력은 그 잠금을 대신하지 않는다.
