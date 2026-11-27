"""Tracked files must not store a personal name in front of 작업시트."""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_PREFIXES = frozenset({"합성", "(개인 이름)"})
# Tab-name tokens only: quoted, backticked, or markdown table cells.
# Prose like "제우스 작업시트는" or "파일의 작업시트 탭" does not match.
TAB_RE = re.compile(
    r"(?:[\"'`=\[]|\|\s*)"
    r"(?:(?P<hangul>[가-힣]+)|\(개인 이름\))"
    r"\s+작업시트"
    r"(?=[\"'`\],}]|\s*\|)"
)


def forbidden_prefixes(text: str) -> list[str]:
    found: list[str] = []
    for match in TAB_RE.finditer(text or ""):
        prefix = match.group("hangul") or "(개인 이름)"
        if prefix not in ALLOWED_PREFIXES:
            found.append(prefix)
    return found


class RepoTabnameTest(unittest.TestCase):
    def test_repo_has_no_known_nickname_tabname(self):
        listed = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=ROOT,
            capture_output=True,
            check=True,
        )
        paths = [item.decode("utf-8") for item in listed.stdout.split(b"\0") if item]
        bad: list[str] = []
        for rel in paths:
            path = ROOT / rel
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for prefix in forbidden_prefixes(text):
                bad.append(f"{rel}:{prefix}")
        self.assertEqual(bad, [])

    def test_scanner_keeps_allowed_prefixes_and_flags_others(self):
        quote = '"'
        allowed = quote + "합성" + " " + "작업시트" + quote
        placeholder = "|" + " " + "(개인 이름)" + " " + "작업시트" + " |"
        other = quote + "가명" + " " + "작업시트" + quote
        prose = "제우스" + " " + "작업시트는 검토다"
        self.assertEqual(forbidden_prefixes(allowed), [])
        self.assertEqual(forbidden_prefixes(placeholder), [])
        self.assertEqual(forbidden_prefixes(other), ["가명"])
        self.assertEqual(forbidden_prefixes(prose), [])
        self.assertEqual(forbidden_prefixes("작업시트2"), [])
