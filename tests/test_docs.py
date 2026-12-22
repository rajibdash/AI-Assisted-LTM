# Author: Rajib Dash

"""Check Markdown links and the repository layout shown in the README."""

import re
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = [
    ROOT / "README.md",
    ROOT / "standards/references/README.md",
    *sorted((ROOT / "docs").glob("*.md")),
]
LINK = re.compile(r"\]\(([^)\s]+)\)")


class MarkdownLinkTests(unittest.TestCase):
    def test_relative_links_resolve(self) -> None:
        for document in DOCUMENTS:
            for target in LINK.findall(document.read_text(encoding="utf-8")):
                if re.match(r"[a-z]+:|#", target):
                    continue
                with self.subTest(document=document.name, target=target):
                    path = document.parent / unquote(target.split("#")[0])
                    self.assertTrue(path.exists(), f"broken link: {target}")

    def test_section_links_resolve(self) -> None:
        for document in DOCUMENTS:
            text = document.read_text(encoding="utf-8")
            prose = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
            anchors = {
                re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
                for heading in re.findall(r"^#+ (.+)$", prose, flags=re.MULTILINE)
            }
            for target in re.findall(r"\]\(#([^)]+)\)", prose):
                with self.subTest(document=document.name, target=target):
                    self.assertIn(target, anchors)


class RepositoryLayoutTests(unittest.TestCase):
    def test_readme_layout_matches_the_repository(self) -> None:
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        section = text.split("## Repository layout", 1)[1]
        tree = section.split("```text\n", 1)[1].split("```", 1)[0]
        parents: list[str] = []
        listed = set()
        for line in tree.splitlines()[1:]:
            prefix, name = re.split(r"[├└]── ", line)
            depth = len(prefix) // 4
            parents = parents[:depth]
            if name.endswith("/"):
                parents.append(name)
            else:
                listed.add("".join(parents) + name)

        for path in listed:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file(), "listed but missing")
        for folder in ("config", "docs", "native", "src", "standards", "tests", "tools"):
            for file in (ROOT / folder).rglob("*"):
                path = file.relative_to(ROOT)
                if (
                    file.suffix in {".cpp", ".hpp", ".json", ".md", ".pdf", ".py"}
                    and "build" not in path.parts
                ):
                    with self.subTest(path=path.as_posix()):
                        self.assertIn(path.as_posix(), listed, "not in the layout")


if __name__ == "__main__":
    unittest.main()
