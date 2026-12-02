"""Rewrite each link into a moved spec folder as a relative link into the sibling checkout `../skellyspecs`.

This script did the link repair of ADR-S008 (decisions/entries/S008-specs-pin-and-links-to-skellyspecs.md).
It is a one-off script. No test runs it.

    uv run python -B decisions/scripts/s008_relink_to_skellyspecs.py <skellyspecs checkout> <full SHA> [--write]

It reads each tracked `.md` and `.mdx` file of this repository that is not in a moved folder. A
relative link whose target is in `specs/model-sidecar/`, `specs/pipeline/` or
`specs/draft/exporter-guide/` gets the same file in `model-sidecars/`, `tracker-pipelines/` or
`exporter-guide/` of the sibling checkout. The script checks each new target against the tree of
`<full SHA>` in `<skellyspecs checkout>`: the file must be there, and the anchor must be a heading
of the file. It prints each target that fails. Without `--write`, it changes no file.
"""

import posixpath
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from check_links import github_slug  # noqa: E402  the anchor rule of the link check

MOVED = {
    "specs/model-sidecar/": "model-sidecars/",
    "specs/pipeline/": "tracker-pipelines/",
    "specs/draft/exporter-guide/": "exporter-guide/",
}
LINK = re.compile(r"(?<!!)(\[(?:[^\]\[]|\[[^\]]*\])*\]\()([^)\s]+)((?:\s+\"[^\"]*\")?\))")
FENCE = re.compile(r"^\s*(```|~~~)")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, check=True)  # noqa: S603, S607
    return done.stdout.decode("utf-8")


def anchors(text: str) -> set[str]:
    """Return the heading anchors of a Markdown text, as GitHub makes them."""
    seen: dict[str, int] = {}
    found: set[str] = set()
    fence = False
    for line in text.split("\n"):
        if FENCE.match(line):
            fence = not fence
            continue
        match = None if fence else HEADING.match(line)
        if match:
            slug = github_slug(match.group(2))
            count = seen.get(slug, 0)
            seen[slug] = count + 1
            found.add(slug if count == 0 else f"{slug}-{count}")
        found.update(re.findall(r"<a\s+(?:id|name)=\"([^\"]+)\"", line))
    return found


def main(argv: list[str]) -> int:
    specs, sha, write = Path(argv[0]).resolve(), argv[1], "--write" in argv
    names = set(git(specs, "ls-tree", "-r", "--name-only", sha).split("\n"))
    folders = {parent.as_posix() + "/" for name in names for parent in Path(name).parents if parent.as_posix() != "."}
    anchor_cache: dict[str, set[str]] = {}
    problems: list[str] = []
    total = files = 0
    for rel in filter(None, git(ROOT, "ls-files", "*.md", "*.mdx").split("\n")):
        if rel.startswith(tuple(MOVED)):
            continue
        path = ROOT / rel
        text = path.read_bytes().decode("utf-8")
        count = 0

        def repair(match: re.Match, path: Path = path, rel: str = rel) -> str:
            nonlocal count
            target = match.group(2)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.IGNORECASE) or target.startswith("#"):
                return match.group(0)
            file_part, _, anchor = target.partition("#")
            try:
                full = (path.parent / unquote(file_part)).resolve().relative_to(ROOT).as_posix()
            except ValueError:
                return match.group(0)
            if (ROOT / full).is_dir():
                full += "/"
            key = next((k for k in MOVED if full.startswith(k)), None)
            if key is None:
                return match.group(0)
            new = MOVED[key] + full[len(key) :]
            if new.endswith("/"):
                if new not in folders:
                    problems.append(f"{rel}: no folder {new}")
            elif new not in names:
                problems.append(f"{rel}: no file {new} ({target})")
                return match.group(0)
            elif anchor and new.endswith(".md"):
                if new not in anchor_cache:
                    anchor_cache[new] = anchors(git(specs, "show", f"{sha}:{new}"))
                if unquote(anchor) not in anchor_cache[new]:
                    problems.append(f"{rel}: no anchor #{anchor} in {new}")
            url = posixpath.relpath((ROOT.parent / "skellyspecs" / new).as_posix(), path.parent.as_posix())
            count += 1
            return match.group(1) + url + ("/" if new.endswith("/") else "") + (f"#{anchor}" if anchor else "") + match.group(3)

        lines, fence = [], False
        for line in text.split("\n"):
            if FENCE.match(line):
                fence = not fence
            lines.append(line if fence else LINK.sub(repair, line))
        if count:
            total += count
            files += 1
            if write:
                path.write_bytes("\n".join(lines).encode("utf-8"))
    print(f"links: {total} in {files} files; problems: {len(problems)}")
    for line in problems:
        print("  ", line)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
