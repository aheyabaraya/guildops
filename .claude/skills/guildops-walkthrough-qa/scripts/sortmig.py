"""Sort contiguous runs of migration file lines by their number (v07_apply.py list, README table and list)."""
import re

PATS = {
    "product/service/v07_apply.py": re.compile(r'^\s*V07_DIR / "(\d{3}[a-z]?)_'),
    "product/db/v07/README.md": re.compile(r"^(?:\| |- )`(\d{3}[a-z]?)_"),
}
for path, pat in PATS.items():
    lines = open(path, encoding="utf-8").read().split("\n")
    out, run = [], []

    def flush():
        # keep table rows and list items apart: sort each kind within the run
        out.extend(sorted(run, key=lambda l: pat.match(l).group(1)))
        run.clear()

    prev_kind = None
    for line in lines:
        m = pat.match(line)
        kind = line.lstrip()[:1] if m else None
        if m and (not run or kind == prev_kind):
            run.append(line)
            prev_kind = kind
            continue
        if run:
            flush()
        if m:
            run.append(line)
            prev_kind = kind
        else:
            out.append(line)
            prev_kind = None
    if run:
        flush()
    seen = set()
    dedup = []
    for line in out:
        m = pat.match(line)
        if m and line in seen:
            continue
        if m:
            seen.add(line)
        dedup.append(line)
    open(path, "w", encoding="utf-8").write("\n".join(dedup))
    print(path, "ok")
