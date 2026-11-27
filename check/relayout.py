"""Repo folder layout map and its guard (2026-11-27 min: 실제 폴더 이동).

The repo root holds six groups: product/ (사람이 쓰는 서비스), ax-agent/ (시트 분석과 모델),
examples/ (예시·합성 자료), check/ + .github/ (검사·CI), wiki/ (문서, 원문은 wiki/sources),
goals/ (플랜·갈래). MOVES is the one map from the old paths.

  python3 check/relayout.py --map              print the map
  python3 check/relayout.py --move             move folders (once; moves ignored files too)
  python3 check/relayout.py --rewrite [FILE..] rewrite old path references (default: all active files)
  python3 check/relayout.py --check            fail when an active file still names an old path

A branch made before the move merges, then runs --rewrite on its own changed files and
--check. Append-only logs and baseline originals (HISTORIC) keep the old names they were
written with.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]

# (old, new). Longer old paths first; map_path uses the longest matching prefix.
MOVES: tuple[tuple[str, str], ...] = (
    ("ax-agent/fixtures", "examples/ax-agent/fixtures"),
    ("ax-agent/oracle", "examples/ax-agent/oracle"),
    ("ax-agent/sessions", "examples/ax-agent/sessions"),
    ("schema/v07", "product/db/v07"),
    ("schema/draft", "examples/db/draft"),
    ("schema/review", "examples/db/review"),
    ("model-context", "ax-agent/feature-context"),
    ("adapters", "examples/adapters"),
    ("fixtures", "examples/mapping-proposal"),
    ("supabase", "product/db/supabase"),
    ("prisma", "product/db/prisma"),
    ("service", "product/service"),
    ("sources", "wiki/sources"),
    ("skills", "ax-agent/skills"),
    ("face", "product/face"),
    ("bin", "product/bin"),
    ("mcp", "ax-agent/mcp"),
)

# Python packages that moved with their folder.
MODULES: tuple[tuple[str, str], ...] = (
    ("service", "product.service"),
    ("adapters", "examples.adapters"),
)

# Append-only logs and baseline originals keep the names they were written with.
HISTORIC: tuple[str, ...] = (
    "CHANGELOG.md",
    "wiki/decisions.md",
    "wiki/findings.md",
    "wiki/sources/implementation/",
    "wiki/sources/origin/",
    "wiki/sources/references/",
    "wiki/sources/disagreements/",
    "wiki/sources/docs/generated/",
    "goals/archive/",
    "goals/reports/",
    "check/relayout.py",
    "check/test_relayout.py",
)

TEXT_SUFFIXES = {
    ".py", ".js", ".mjs", ".cjs", ".json", ".md", ".yml", ".yaml", ".sh", ".sql",
    ".txt", ".toml", ".html", ".css", ".prisma", "",
}
SKIP_NAMES = {"package-lock.json"}


def _sorted_moves(moves=MOVES):
    return sorted(moves, key=lambda pair: -len(pair[0]))


def map_path(path: str, moves=MOVES) -> str:
    """Old repo-relative path -> new path. Unknown paths come back unchanged."""
    for old, new in _sorted_moves(moves):
        if path == old or path.startswith(old + "/"):
            return new + path[len(old):]
    return path


def unmap_path(path: str, moves=MOVES) -> str:
    """New repo-relative path -> where it lived before the move."""
    for old, new in sorted(moves, key=lambda pair: -len(pair[1])):
        if path == new or path.startswith(new + "/"):
            return old + path[len(new):]
    return path


def is_historic(path: str) -> bool:
    return any(path == item or (item.endswith("/") and path.startswith(item)) for item in HISTORIC)


# ---- text references -------------------------------------------------------

# An old path at a word start: not after a letter, digit, dot, dash, slash or @,
# except right after "./" (not "../"), "$ROOT/" or "${ROOT}/".
_START = r"(?:(?<![\w.\-/@$])|(?<=(?<!\.)\./)|(?<=\$ROOT/)|(?<=\{ROOT\}/))"


def _path_pattern(moves=MOVES) -> re.Pattern:
    olds = "|".join(re.escape(old) for old, _ in _sorted_moves(moves))
    return re.compile(_START + r"(" + olds + r")(?=/)")


_MD_LINK = re.compile(r"(\]\()([^)\s#]+)((?:#[^)\s]*)?\))")


def _rewrite_links(text: str, file_new: str, exists, moves=MOVES) -> str:
    here_new = PurePosixPath(file_new).parent
    here_old = PurePosixPath(unmap_path(file_new, moves)).parent

    def fix(match: re.Match) -> str:
        target = match.group(2)
        if re.match(r"^[a-z]+:", target) or target.startswith("/"):
            return match.group(0)
        now = os.path.normpath(str(here_new / target))
        if not now.startswith("..") and exists(now):
            return match.group(0)
        before = os.path.normpath(str(here_old / target))
        if before.startswith(".."):
            return match.group(0)
        mapped = map_path(before.replace(os.sep, "/"), moves)
        if mapped == before and here_new == here_old:
            return match.group(0)
        rel = os.path.relpath(mapped, str(here_new) or ".").replace(os.sep, "/")
        return match.group(1) + rel + match.group(3)

    return _MD_LINK.sub(fix, text)


def _module_patterns(modules=MODULES):
    out = []
    for old, new in modules:
        # service.cli, -m service.web, "service.web.X", from service import, import service
        out.append((re.compile(r"(?<![\w.\-/])" + re.escape(old) + r"\.(?=[a-z_][a-z0-9_]*)"), new + "."))
        out.append((re.compile(r"\b(from|import)\s+" + re.escape(old) + r"\b(?![./-])"), r"\1 " + new))
    return out


def rewrite_text(text: str, file_new: str, exists=None, moves=MOVES, modules=MODULES) -> str:
    exists = exists or (lambda rel: (ROOT / rel).exists())
    if file_new.endswith(".md"):
        text = _rewrite_links(text, file_new, exists, moves)
    pattern = _path_pattern(moves)
    swap = lambda chunk: pattern.sub(lambda m: map_path(m.group(1), moves), chunk)
    if file_new.endswith(".md"):
        # Link targets were already resolved against the file; only the prose around them changes.
        pieces, last = [], 0
        for link in _MD_LINK.finditer(text):
            pieces.append(swap(text[last:link.start(2)]))
            pieces.append(link.group(2))
            last = link.end(2)
        pieces.append(swap(text[last:]))
        text = "".join(pieces)
    else:
        text = swap(text)
    if file_new.endswith((".py", ".md", ".yml", ".yaml", ".sh", ".json", ".html", ".sql")) or "." not in PurePosixPath(file_new).name:
        for regex, repl in _module_patterns(modules):
            text = regex.sub(repl, text)
    return text


# ---- python root-based path chains -------------------------------------------

_PARENTS = re.compile(r"Path\(__file__\)\.resolve\(\)\.parents\[(\d+)\]")
_ASSIGN_ROOT = re.compile(r"^(\w+)\s*=\s*Path\(__file__\)\.resolve\(\)\.parents\[(\d+)\]", re.M)
_ASSIGN_HERE = re.compile(r"^(\w+)\s*=\s*Path\(__file__\)\.resolve\(\)\.parent\s*$", re.M)
_ASSIGN_UP = re.compile(r"^(\w+)\s*=\s*(\w+)\.parent\s*$", re.M)
_ASSIGN_CHECK_ROOT = re.compile(r"^(\w+)\s*=\s*(?:CHECK_PATH|CHECK)\.parents\[1\]", re.M)
_CHAIN = r"\b({names})((?:\s*/\s*\"[^\"\n/]+\")+)"
_SEG = re.compile(r"\"([^\"\n/]+)\"")


def _depth(file_new: str) -> int:
    return len(PurePosixPath(file_new).parts) - 1


def fix_parents(text: str, file_new: str, moves=MOVES) -> str:
    """parents[K] that pointed at the repo root from the old place points there again."""
    old_depth = _depth(unmap_path(file_new, moves))
    new_depth = _depth(file_new)
    if old_depth == new_depth:
        return text
    return _PARENTS.sub(
        lambda m: m.group(0).replace(f"[{m.group(1)}]", f"[{new_depth}]") if int(m.group(1)) == old_depth else m.group(0),
        text,
    )


def _root_names(text: str, file_new: str) -> set[str]:
    depth = _depth(file_new)
    names = {m.group(1) for m in _ASSIGN_ROOT.finditer(text) if int(m.group(2)) == depth}
    here = {m.group(1) for m in _ASSIGN_HERE.finditer(text)}
    if depth == 1:
        names |= {m.group(1) for m in _ASSIGN_UP.finditer(text) if m.group(2) in here}
    if file_new.startswith("check/"):
        names |= {m.group(1) for m in _ASSIGN_CHECK_ROOT.finditer(text)}
    # ROOT imported from another module is that module's repo root.
    if re.search(r"^from [\w.]+ import (?:[^\n(]*\bROOT\b|\([^)]*\bROOT\b[^)]*\))", text, re.M):
        names.add("ROOT")
    if names and re.search(r"\broot: Path = (" + "|".join(sorted(names)) + r")\b", text):
        names.add("root")
    if file_new.startswith("check/") and re.search(r"def \w+\([^)]*\broot\b", text):
        names.add("root")
    return names


def rewrite_chains(text: str, file_new: str, moves=MOVES) -> str:
    names = _root_names(text, file_new)

    def fix(match: re.Match) -> str:
        segs = _SEG.findall(match.group(2))
        for keep in range(len(segs), 0, -1):
            old = "/".join(segs[:keep])
            new = map_path(old, moves)
            if new != old:
                new_segs = new.split("/") + segs[keep:]
                return match.group(1) + "".join(f' / "{s}"' for s in new_segs)
        return match.group(0)

    if names:
        text = re.sub(_CHAIN.format(names="|".join(sorted(names))), fix, text)
    if file_new.startswith("check/"):
        def fix_path_call(match: re.Match) -> str:
            segs = [match.group(1)] + _SEG.findall(match.group(2) or "")
            for keep in range(len(segs), 0, -1):
                old = "/".join(segs[:keep])
                new = map_path(old, moves)
                if new != old:
                    parts = new.split("/") + segs[keep:]
                    return f'Path("{parts[0]}")' + "".join(f' / "{s}"' for s in parts[1:])
            return match.group(0)

        text = re.sub(r"Path\(\s*\"([^\"\n/]+)\"\s*\)((?:\s*/\s*\"[^\"\n/]+\")*)", fix_path_call, text)
    return text


# ---- files ------------------------------------------------------------------

def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "--deduplicate"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    return sorted(path for path in out if (ROOT / path).is_file())


def is_text(path: str) -> bool:
    name = PurePosixPath(path).name
    return name not in SKIP_NAMES and PurePosixPath(path).suffix in TEXT_SUFFIXES and "node_modules/" not in path


def active_files() -> list[str]:
    return [path for path in tracked_files() if is_text(path) and not is_historic(path)]


def rewrite_file(path: str) -> bool:
    full = ROOT / path
    try:
        text = full.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False
    new = rewrite_text(text, path)
    if path.endswith(".py"):
        new = fix_parents(new, path)
        new = rewrite_chains(new, path)
    if new != text:
        full.write_text(new, encoding="utf-8")
        return True
    return False


def stale_references(text: str, path: str, moves=MOVES) -> list[str]:
    hits = [m.group(0) for m in _path_pattern(moves).finditer(text)]
    if path.endswith(".py"):
        names = _root_names(text, path)
        if names:
            for m in re.finditer(_CHAIN.format(names="|".join(sorted(names))), text):
                segs = _SEG.findall(m.group(2))
                if any(map_path("/".join(segs[:k]), moves) != "/".join(segs[:k]) for k in range(1, len(segs) + 1)):
                    hits.append(m.group(0))
    return hits


def broken_links(text: str, file_new: str, exists=None) -> list[str]:
    """Relative markdown links whose target is not in the tree."""
    exists = exists or (lambda rel: (ROOT / rel).exists())
    here = PurePosixPath(file_new).parent
    out = []
    for match in _MD_LINK.finditer(text):
        target = match.group(2)
        if re.match(r"^[a-z]+:", target) or target.startswith("/"):
            continue
        rel = os.path.normpath(str(here / target)).replace(os.sep, "/")
        if rel.startswith("..") or not exists(rel):
            out.append(target)
    return out


def check(paths=None) -> list[str]:
    reasons = []
    for path in paths or active_files():
        try:
            text = (ROOT / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        if path.endswith(".md"):
            reasons += [f"{path}: broken link {target!r}" for target in broken_links(text, path)]
        for hit in stale_references(text, path):
            reasons.append(f"{path}: old path {hit!r} -> {map_path(hit) if ' ' not in hit else 'map the chain'}")
    for old, _ in MOVES:
        if (ROOT / old).exists() and any(p.startswith(old + "/") for p in tracked_files()):
            reasons.append(f"{old}/: old folder still has tracked files")
    return reasons


def move() -> list[str]:
    done = []
    for old, new in _sorted_moves():
        src, dst = ROOT / old, ROOT / new
        if not src.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            for child in sorted(src.iterdir()):
                if (dst / child.name).exists():
                    raise SystemExit(f"move: {new}/{child.name} already exists")
                shutil.move(str(child), str(dst / child.name))
            src.rmdir()
        else:
            shutil.move(str(src), str(dst))
        done.append(f"{old} -> {new}")
    schema = ROOT / "schema"
    if schema.is_dir() and not any(schema.iterdir()):
        schema.rmdir()
    return done


def main(argv: list[str]) -> int:
    if not argv or argv[0] == "--map":
        for old, new in MOVES:
            print(f"{old}/ -> {new}/")
        return 0
    if argv[0] == "--move":
        for line in move():
            print(line)
        return 0
    if argv[0] == "--rewrite":
        paths = argv[1:] or active_files()
        changed = [path for path in paths if is_text(path) and not is_historic(path) and rewrite_file(path)]
        print(f"rewrote {len(changed)} files")
        return 0
    if argv[0] == "--check":
        reasons = check(argv[1:] or None)
        for reason in reasons:
            print(reason)
        print("PASS" if not reasons else f"FAIL {len(reasons)}")
        return 1 if reasons else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
