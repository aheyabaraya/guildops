"""Resolve doc-only merge conflicts by keeping both sides (main's side first), for the given files."""
import re
import sys
from pathlib import Path

PAT = re.compile(r"^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n", re.S | re.M)

for name in sys.argv[1:]:
    p = Path(name)
    t = p.read_text(encoding="utf-8")

    def keep_both(m):
        ours, theirs = m.group(1), m.group(2)
        ours_lines = ours.splitlines(keepends=True)
        extra = [line for line in theirs.splitlines(keepends=True) if line not in ours_lines]
        joined = ours + "".join(extra)
        return joined

    t2, n = PAT.subn(keep_both, t)
    if "<<<<<<<" in t2 or "=======\n" in t2 and ">>>>>>>" in t2:
        sys.exit(f"unresolved markers left in {name}")
    p.write_text(t2, encoding="utf-8")
    print(f"{name}: {n} block(s) kept both")
