#!/usr/bin/env python3
"""Fail-closed check that PR handoff docs and VERSION stay aligned.

Every PR confirms NEXT.md, STATUS.md, wiki/decisions.md, and the contract
version. The machine source of version is the root VERSION file.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAPPING_CHECK = ROOT / "check" / "check_mapping_proposal.py"
CONTRACT_RELATIVE = Path("ax-agent") / "feature-context" / "contracts" / "mapping-proposal.foundation-0.4.0.json"
CONTRACT_PATH = ROOT / CONTRACT_RELATIVE
VERSION_PATH = ROOT / "VERSION"

REQUIRED_FILES = (
    "AGENTS.md",
    "NEXT.md",
    "STATUS.md",
    "VERSION",
    "CHANGELOG.md",
    "wiki/INDEX.md",
    "wiki/decisions.md",
    "wiki/status.md",
    "wiki/versions.md",
    "wiki/sources/vision/PURPOSE.md",
    "wiki/sources/docs/FUNCTIONAL_SPEC.md",
    "wiki/sources/docs/REQUIREMENTS.md",
    "wiki/sources/docs/ARCHITECTURE.md",
    "wiki/sources/docs/DASHBOARD_SPEC.md",
    "wiki/sources/docs/SHEET_MERGE.md",
    "wiki/sources/docs/SERVICE_GAPS.md",
    "ax-agent/feature-context/MODEL_CONTEXT.md",
    "ax-agent/feature-context/contracts/mapping-proposal.v0.1.unapproved.json",
    "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.0.json",
    "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.3.1.json",
    "ax-agent/feature-context/contracts/mapping-proposal.foundation-0.4.0.json",
    "ax-agent/model-context/SHARED.md",
    "wiki/sources/implementation/GuildOps_AX_Data_Architecture_Implementation_Plan_v0.4.md",
    "wiki/sources/implementation/GuildOps_AX_Service_Face_and_Graph_v0.5.md",
    "goals/archive/README.md",
)

REQUIRED_DIRS = (
    "ax-agent/feature-context/features",
    "ax-agent/model-context/nodes",
    "goals/archive/plans",
)

STALE_IN_NEXT = (
    "챗봇 안내는 아직 없다",
    "원격 데이터베이스에는 적용하지 않았다",
)

# Once VERSION says the contract is approved (D106), the handoff docs must not still call it unapproved.
STALE_WHEN_APPROVED = (
    "min 승인이 아니다",
    "min 승인 전인 초안",
    "매핑 계약은 `0.1.0-unapproved`",
    "매핑 계약 | `0.1.0-unapproved`",
)


def load_mapping_checker():
    spec = importlib.util.spec_from_file_location("guildops_check_mapping_proposal", MAPPING_CHECK)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {MAPPING_CHECK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluate(root: Path = ROOT) -> list[str]:
    reasons: list[str] = []
    mapping = load_mapping_checker()
    try:
        contract = mapping.load_json(root / mapping.current_contract_relative(root))
    except (OSError, ValueError):
        return ["contract_unreadable"]
    try:
        version_text = (root / "VERSION").read_text(encoding="utf-8")
    except OSError:
        return ["version_unreadable"]
    mismatches = mapping.version_mismatches(version_text, contract)
    if mismatches:
        reasons.append("version_sources_disagree")
    parsed = mapping.parse_version_file(version_text)
    foundation = parsed.get("foundation_version", "")
    contract_version = parsed.get("contract_version", "")

    for rel in REQUIRED_FILES:
        if not (root / rel).is_file():
            reasons.append(f"missing:{rel}")
    for rel in REQUIRED_DIRS:
        if not (root / rel).is_dir():
            reasons.append(f"missing:{rel}")

    status = _read(root / "STATUS.md")
    next_text = _read(root / "NEXT.md")
    versions = _read(root / "wiki/versions.md")
    index = _read(root / "wiki/INDEX.md")
    decisions = _read(root / "wiki/decisions.md")
    model_ctx = _read(root / "ax-agent/feature-context/MODEL_CONTEXT.md")
    agent_ctx = _read(root / "ax-agent/model-context/SHARED.md")

    if foundation and foundation not in status:
        reasons.append("status_missing_foundation_version")
    if contract_version and contract_version not in status:
        reasons.append("status_missing_contract_version")
    if "## 지금" not in versions:
        reasons.append("versions_missing_current_section")
    if foundation and foundation not in versions:
        reasons.append("versions_missing_foundation_version")
    if contract_version and contract_version not in versions:
        reasons.append("versions_missing_contract_version")
    if "다음 손" not in next_text and "## 다음" not in next_text:
        reasons.append("next_missing_upcoming")
    for stale in STALE_IN_NEXT:
        if stale in next_text:
            reasons.append("next_stale_current_claim")
            break
    if parsed.get("contract_status", "").startswith("approved"):
        if any(stale in text for text in (next_text, status) for stale in STALE_WHEN_APPROVED):
            reasons.append("contract_approval_stale")
    if "wiki/decisions.md" not in next_text and "decisions.md" not in next_text:
        reasons.append("next_missing_decision_check")
    if "D" not in decisions:
        reasons.append("decisions_empty")
    if "ax-agent/feature-context/features" not in index or "ax-agent/model-context" not in index:
        reasons.append("index_missing_model_context_trees")
    if "VERSION" not in index:
        reasons.append("index_missing_version_source")
    if "features/" not in model_ctx:
        reasons.append("product_pack_unexplained")
    if "제품" not in agent_ctx and "금액" not in agent_ctx:
        reasons.append("node_pack_unexplained")
    return list(dict.fromkeys(reasons))


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def render(reasons: list[str]) -> str:
    decision = "ACCEPT" if not reasons else "REJECT"
    lines = [
        "guildops-pr-docs-check",
        f"decision: {decision}",
        "reasons: " + (",".join(reasons) if reasons else "none"),
        "suite: PASS" if decision == "ACCEPT" else "suite: FAIL",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    reasons = evaluate()
    sys.stdout.write(render(reasons))
    return 0 if not reasons else 1


if __name__ == "__main__":
    raise SystemExit(main())
