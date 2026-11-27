# 작업 단위 팩

상태: 현재본. 담당: GuildOps. 마지막 검토: 2026-11-26.

노드 하나에 작업 단위가 여러 개일 수 있다. 파일 이름은 `graph.yaml`의 work_unit 이름과 같다. 모델을 부르는 작업 단위만 이 폴더에 팩을 둔다.

노드와 작업 단위의 대응은 `ax-agent/graph.yaml`의 `work_unit_nodes`다. 읽는 진입점은 `python3 ax-agent/context_for_node.py NODE APPLICATION --work-unit UNIT`이다. 모델에 보낼 머리부는 `--render`다.

제품 팩 `ax-agent/feature-context/features/`와 이 나무를 합치지 않는다. 루트 `AGENTS.md`는 모델 입력에 넣지 않는다.
