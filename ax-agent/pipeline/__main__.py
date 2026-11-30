"""CLI: .venv/bin/python ax-agent/pipeline run --game G --guild S [--model M] XLSX | serve | import-review FILE

Prints counts and hashes only (no tab names, no values). Exit 0 confirmed, 2 needs_review, 1 failed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1]))

from pipeline import (  # noqa: E402
    DEFAULT_MODEL_CACHE,
    DEFAULT_REVIEW_STORE,
    DEFAULT_WORK_DIR,
    MODES,
    run_pipeline,
)


def render(result: dict) -> str:
    lines = [f"run {result.get('run_id')} guild {result.get('guild')} game {result.get('game')}"]
    for row in result.get("node_log") or []:
        mark = "skip" if row.get("skipped") else ("ok" if row["ok"] else "STOP")
        lines.append(f"  {row['node']:<13} {mark} {row['seconds']}s")
    lines.append(
        "strict {strict}, review {review}, confirmed {confirmed}, verify {verify}".format(
            strict="PASS" if result.get("strict_pass") else "FAIL",
            review=result.get("review_source") or "-",
            confirmed=(result.get("confirmed_hash") or "-")[:12],
            verify="PASS" if result.get("verify_pass") else "FAIL",
        )
    )
    summary = result.get("issue_summary") or {}
    kinds = ", ".join(f"{k} {v}" for k, v in (summary.get("by_kind") or {}).items()) or "none"
    lines.append(f"issues {summary.get('total', 0)} (block {summary.get('block', 0)}): {kinds}")
    cost = result.get("cost") or {}
    lines.append(
        f"model calls {cost.get('calls', 0)}, cache_hits {cost.get('cache_hits', 0)}, "
        f"tokens {cost.get('input_tokens', 0)}/{cost.get('output_tokens', 0)}, usd {cost.get('cost_usd', 0)}"
    )
    if result.get("status") == "failed":
        lines.append(f"failed at {result.get('failed_node')}: {result.get('fail_code')}")
    lines.append(f"status {result.get('status')}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ax-agent/pipeline")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run_p = sub.add_parser("run")
    run_p.add_argument("--game", required=True)
    run_p.add_argument("--guild", required=True)
    run_p.add_argument("--model", choices=MODES, default="cache")
    run_p.add_argument("--profile", default="", help="haiku | sonnet-high | opus-low (default: models.DEFAULT_PROFILE)")
    run_p.add_argument("--actor", default="agent-review")
    run_p.add_argument("--work-dir", default=str(DEFAULT_WORK_DIR))
    run_p.add_argument("--model-cache", default=str(DEFAULT_MODEL_CACHE))
    run_p.add_argument("--review-store", default=str(DEFAULT_REVIEW_STORE))
    run_p.add_argument("--fresh-classify", action="store_true", help="read no cached classification answer (a person's re-run)")
    run_p.add_argument("--job-id", default="", help="tie this direct run to a work-server job id (default: none, origin cli)")
    run_p.add_argument("--json", action="store_true")
    run_p.add_argument("xlsx")
    rerun = sub.add_parser("rerun-classify", help="queue a fresh model classification for a job waiting for review, then run it")
    rerun.add_argument("--job", required=True)
    rerun.add_argument("--actor", default="operator-cli")
    rerun.add_argument("--queue-only", action="store_true", help="only queue the job (the serve worker picks it up)")
    serve = sub.add_parser("serve")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8790)
    sub.add_parser("example-guide")
    ex = sub.add_parser("example-run", help="run a synthetic guild workbook and write the HTML previews")
    ex.add_argument("--model", choices=MODES, default="none")
    ex.add_argument("--profile", default="")
    ex.add_argument("--out", default="")
    prev = sub.add_parser("preview", help="write the HTML previews of a run folder")
    prev.add_argument("run_dir")
    imp = sub.add_parser("import-review")
    imp.add_argument("--review-store", default=str(DEFAULT_REVIEW_STORE))
    imp.add_argument("review")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        import uvicorn

        from jobserver.app import create_app
        from jobserver.worker import Worker

        from jobserver import joblog

        app = create_app()
        joblog.log("server_start", model=app.state.settings.model, runner=app.state.settings.runner,
                   store="db" if hasattr(app.state.store, "read_file") else "sqlite")  # never the DSN or the token
        worker = Worker(app.state.store, app.state.settings, lock=app.state.job_lock)
        worker.start()
        try:
            uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
        finally:
            worker.stop()
        return 0
    if args.cmd == "rerun-classify":
        from jobserver.app import settings_from_env
        from jobserver.store import SqliteJobStore
        from jobserver.worker import RerunRefused, process_next, rerun_classify

        settings = settings_from_env()
        store = SqliteJobStore(Path(settings.work_dir) / "jobs.sqlite")
        try:
            new_id = rerun_classify(store, settings, args.job, args.actor)
        except RerunRefused as exc:
            sys.stderr.write(f"refused: {exc.code}\n")
            return 1
        sys.stdout.write(f"queued {new_id} (rerun of {args.job})\n")
        if args.queue_only:
            return 0
        result = process_next(store, settings) or {}
        sys.stdout.write(f"status {result.get('status')}\n")
        status = result.get("status")
        return 0 if status == "confirmed" else (2 if status == "needs_review" else 1)
    if args.cmd == "example-run":
        from pipeline.example_run import build as build_example

        run_dir = build_example(Path(args.out) if args.out else None, args.model, args.profile)
        sys.stdout.write(f"wrote {run_dir.name} previews in {run_dir}\n")
        return 0
    if args.cmd == "preview":
        from pipeline.preview import build as build_preview

        for name in build_preview(Path(args.run_dir)):
            sys.stdout.write(f"wrote {name}\n")
        return 0
    if args.cmd == "example-guide":
        from pipeline.example_guide import build

        sys.stdout.write(f"wrote {build().relative_to(HERE.parents[1])}\n")
        return 0
    if args.cmd == "import-review":
        from pipeline.review import store_review

        data = json.loads(Path(args.review).read_text(encoding="utf-8"))
        try:
            path = store_review(Path(args.review_store), data)
        except ValueError as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
        sys.stdout.write(f"stored {path.name}\n")
        return 0
    result = run_pipeline(
        {
            "guild": args.guild,
            "game": args.game,
            "workbook_ref": args.xlsx,
            "actor": args.actor,
            "model": args.model,
            "model_profile": args.profile,
            "fresh_classify": args.fresh_classify,
            "job_id": args.job_id,
            "work_dir": args.work_dir,
            "model_cache_dir": args.model_cache,
            "review_store": args.review_store,
        }
    )
    if args.json:
        sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    else:
        sys.stdout.write(render(result))
    status = result.get("status")
    return 0 if status == "confirmed" else (2 if status == "needs_review" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
