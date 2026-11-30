"""After merging main into a PR branch: give this branch's new requirement rows fresh numbers where they clash with main."""
import re
import subprocess

Q = "wiki/sources/docs/REQUIREMENTS.md"
ROW = re.compile(r"^\| (R\d+) \|")
main_txt = subprocess.run(["git", "show", "origin/main:" + Q], capture_output=True, text=True).stdout
base = subprocess.run(["git", "merge-base", "HEAD", "origin/main"], capture_output=True, text=True).stdout.split()[0]
base_txt = subprocess.run(["git", "show", base + ":" + Q], capture_output=True, text=True).stdout
base_ids = {ROW.match(l).group(1) for l in base_txt.split("\n") if ROW.match(l)}
main_rows = {l for l in main_txt.split("\n") if ROW.match(l)}
main_ids = {ROW.match(l).group(1) for l in main_rows}
lines = open(Q, encoding="utf-8").read().split("\n")
nxt = max(int(ROW.match(l).group(1)[1:]) for l in lines if ROW.match(l)) + 1
seen, ren = set(), {}
for i, l in enumerate(lines):
    m = ROW.match(l)
    if not m:
        continue
    rid = m.group(1)
    if l not in main_rows and rid not in base_ids and (rid in main_ids or rid in seen):
        lines[i] = l.replace(f"| {rid} |", f"| R{nxt} |", 1)
        ren[rid] = f"R{nxt}"
        nxt += 1
        seen.add(f"R{nxt - 1}")
    else:
        seen.add(rid)
open(Q, "w", encoding="utf-8").write("\n".join(lines))
dups = [r for r in seen if sum(1 for l in lines if l.startswith(f"| {r} |")) > 1]
print("renumbered", ren, "dups left", dups)
