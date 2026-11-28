"""Staff view of the newest intake run for one guild (B4, LIVE/local path). Synthetic tests only.

Reads var/ax-pipeline/<guild>/runs/<newest>/run.json. Prints one JSON object: the run's status,
gates and issue lines. Node names are kept (they are step names); no cell values, no member names.
Issue lines carry A's catalog sentence, the tab position and the cell addresses, never the values.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIPELINE_DIR = ROOT / "var" / "ax-pipeline"
GUILD_RE = re.compile(r"g-[a-z0-9-]{1,40}")
ISSUE_KEYS = ("kind", "severity", "guild_apply", "retry", "message", "code", "tab_index", "count")
RERUN_KINDS = ("classification_failed", "model_failed")


def _newest_run(guild_dir: Path) -> Path | None:
    runs = sorted(p for p in (guild_dir / "runs").glob("*") if (p / "run.json").exists()) if (guild_dir / "runs").exists() else []
    return runs[-1] if runs else None


def _guide(run_dir: Path) -> dict | None:
    """Stream A's operator guide (D88), when A has written one for this run. Only the headline and
    the bundle labels are shown; a missing or unreadable file is simply no guide."""
    path = run_dir / "operator_guide.json"
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict) or raw.get("kind") != "operator_guide":
        return None
    labels = [str(b.get("label") or "") for b in raw.get("bundles", []) if isinstance(b, dict)][:10]
    return {"headline": str(raw.get("headline") or "")[:200], "bundles": labels}


def build(guild: str, pipeline_dir: Path = PIPELINE_DIR) -> dict:
    run_dir = _newest_run(pipeline_dir / guild)
    if run_dir is None:
        return {"run": None}
    run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    issues = []
    for issue in run.get("issues", []) or []:
        line = {key: issue.get(key) for key in ISSUE_KEYS}
        line["cells"] = list(issue.get("cells") or [])[:50]
        issues.append(line)
    by_kind = (run.get("issue_summary") or {}).get("by_kind") or {}
    kinds = {issue["kind"] for issue in issues} | {str(k) for k, v in by_kind.items() if v}
    status = run.get("status")
    origin = run.get("origin") or ""
    job_id = run.get("job_id")
    guide = _guide(run_dir)
    return {
        "run": {
            "run_id": run.get("run_id"),
            "guide": guide,
            "status": status,
            "origin": origin,
            "job_id": job_id,
            "rerun_of": run.get("rerun_of"),
            "gates": {
                "confirmed_ok": bool(run.get("confirmed_ok")),
                "strict_pass": bool(run.get("strict_pass")),
                "verify_pass": bool(run.get("verify_pass")),
            },
            "steps": [str(node.get("node") or node.get("name") or "") for node in run.get("node_log", []) or [] if isinstance(node, dict)],
            "issues": issues,
            "issue_total": int((run.get("issue_summary") or {}).get("total") or len(issues)),
            # A's contract: only a job-started run has the button, and only when the run waits for review
            # with a classification failure. A cli run has no job id, so it never shows the button.
            "can_rerun": origin == "job" and status == "needs_review" and bool(kinds & set(RERUN_KINDS)) and bool(job_id),
        }
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Newest intake run for a guild (staff view).")
    parser.add_argument("--guild", required=True)
    args = parser.parse_args(argv)
    if not GUILD_RE.fullmatch(args.guild):
        print(json.dumps({"error": "bad_guild"}))
        return 2
    print(json.dumps(build(args.guild), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
