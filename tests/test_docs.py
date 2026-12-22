"""Docs go stale quietly. Check every local link, every ./solocast command and every make target they mention."""
import re
import subprocess
import unittest
from pathlib import Path

import fake_mic  # noqa: F401  (sets the import path)

ROOT = Path(__file__).resolve().parents[1]
FILES = [*ROOT.glob("*.md"), *ROOT.glob("docs/*.md"), *ROOT.glob("driver/*.md"), *ROOT.glob("firmware/*.md"), ROOT / "dsp" / "README.md"]


def anchors(path: Path) -> set[str]:
    heads = re.findall(r"^#+ (.+)$", path.read_text(), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


class Docs(unittest.TestCase):
    def test_links(self):
        for file in FILES:
            for target in re.findall(r"\]\(([^)\s]+)\)", file.read_text()):
                if re.match(r"[a-z]+:", target):
                    continue
                path, _, anchor = target.partition("#")
                full = (file.parent / path).resolve() if path else file
                with self.subTest(file=file.name, link=target):
                    self.assertTrue(full.exists(), "no such file")
                    if anchor:
                        self.assertIn(anchor, anchors(full))

    def test_commands_exist(self):
        listed = subprocess.run([ROOT / "solocast", "--help"], capture_output=True, text=True).stdout
        commands = set(re.findall(r"^    ([a-z-]+) ", listed, re.M))
        targets = set(re.findall(r"^([a-z-]+):", (ROOT / "Makefile").read_text(), re.M))
        for file in FILES:
            code = "\n".join(re.findall(r"```.*?```|`[^`\n]+`", file.read_text(), re.S))
            for command in re.findall(r"\./solocast ([a-z-]+)", code):
                self.assertIn(command, commands, file.name)
            for target in re.findall(r"(?:^|`|&& )make ([a-z-]+)", code, re.M):
                self.assertIn(target, targets, file.name)


if __name__ == "__main__":
    unittest.main()
