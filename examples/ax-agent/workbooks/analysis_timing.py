"""Time the evidence and findings nodes on the synthetic big-book shape (speed work, 2026-12-01). Synthetic only.

Writes the workbook of big_shape.py under var/speed/ (once per scale) and runs frame -> evidence -> findings of the
ax-agent graph on it, printing seconds and peak memory per node. --root runs another checkout's code on the same
book (an older commit to compare). Never reads a real workbook.

    product/bin/guildops-analysis-timing [--scale 1.0] [--root <other checkout>] [--nodes evidence,findings] [--graph]
"""

from __future__ import annotations

import argparse
import importlib.util
import resource
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def peak_gb() -> float:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1e9 if sys.platform == "darwin" else 1e6)


def book(scale: float) -> Path:
    out = ROOT / "var" / "speed" / f"big-shape-{scale:g}.xlsx"
    if not out.exists():
        spec = importlib.util.spec_from_file_location("speed_big_shape", HERE / "big_shape.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.build(out, scale)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--root", default=str(ROOT), help="checkout whose code runs (default: this one)")
    parser.add_argument("--nodes", default="evidence,findings")
    parser.add_argument("--graph", action="store_true", help="run the whole graph (model none) and time every node")
    args = parser.parse_args(argv)
    code = Path(args.root).resolve()
    for extra in (code / "ax-agent", code):
        sys.path.insert(0, str(extra))
    from pipeline import nodes

    path = book(args.scale)
    work = Path(tempfile.mkdtemp(prefix="guildops-speed-"))
    if args.graph:
        from pipeline import run_pipeline

        marks = [("start", time.perf_counter())]
        try:
            result = run_pipeline({"guild": "g-speed", "game": "zeus", "workbook_ref": str(path), "model": "none", "work_dir": str(work / "work"),
                                   "model_cache_dir": str(work / "cache"), "review_store": str(work / "reviews")},
                                  on_step=lambda node, _summary: marks.append((node, time.perf_counter())))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        print(f"{path.name} ({path.stat().st_size / 1e6:.1f} MB), code {code}, graph status {result.get('status')}")
        for (_prev, t0), (node, t1) in zip(marks, marks[1:]):
            print(f"  {node:12s} {t1 - t0:7.1f} s")
        print(f"  {'total':12s} {marks[-1][1] - marks[0][1]:7.1f} s   peak {peak_gb():.2f} GB")
        return 0
    try:
        state = {"guild": "g-speed", "game": "zeus", "workbook_path": str(path), "run_id": "speed", "work_dir": str(work),
                 "artifacts": {}, "issues": [], "cost": {}, "model": "none"}
        state.update(nodes.frame(state))
        print(f"{path.name} ({path.stat().st_size / 1e6:.1f} MB), code {code}")
        total = 0.0
        for name in args.nodes.split(","):
            start = time.perf_counter()
            state.update(getattr(nodes, name)(state))
            took = time.perf_counter() - start
            total += took
            print(f"  {name:10s} {took:7.1f} s   peak {peak_gb():.2f} GB", flush=True)
        print(f"  {'total':10s} {total:7.1f} s")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
