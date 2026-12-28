"""Restore the historical, flat read layout for private P1 and P2-A..AC checks.

Run once from the repository root with the original local inputs present.
Files outside the old studies are not projected. Existing files are never
replaced. This directory is for read-only tests, never authoring or sealing.
"""
from io import BytesIO
from pathlib import Path
import os
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "archive/.local/history"
BASE = "70e661992caf1e3d54be7aadc83ebf963006fcf0"
STUDY = re.compile(r"p1-(?:source|synthetic|r(?:[2-9]|1[0-3]))|p2-(?:[a-z]|a[abc])")
SECTIONS = ("context", "p0", "p1", "p2", "reviews")


def checked(path, root):
    if not path.is_relative_to(root) or path.resolve() != path:
        raise ValueError("Unsafe history path")
    return path


def prior_markdown():
    # Some sealed manifests cover Markdown as well as code. Restore only the
    # original public prose from Git, never executable files or revised evidence.
    data = subprocess.check_output(
        ["git", "archive", "--format=zip", BASE, "--", "*.md"], cwd=ROOT)
    with zipfile.ZipFile(BytesIO(data)) as z:
        return {name: z.read(name) for name in z.namelist() if name.endswith(".md")}


def files(folder):
    checked(folder, ROOT)
    for path in folder.rglob("*"):
        checked(path, ROOT)
        if path.is_file() and "__pycache__" not in path.parts:
            yield path


def inputs():
    for stage in ("p1", "p2"):
        base = ROOT / "archive" / stage
        for directory in sorted(base.glob(stage + "-*")):
            if STUDY.fullmatch(directory.name):
                for path in files(directory):
                    yield path.relative_to(base), path
    for section in SECTIONS:
        for path in files(ROOT / "harness" / section):
            yield path.relative_to(ROOT), path
    private = ROOT / "reference_pack/.local"
    for directory in sorted(private.iterdir()):
        if directory.name in ("originals", "p1-r1") or STUDY.fullmatch(directory.name):
            for path in files(directory):
                yield path.relative_to(ROOT), path


def prepare():
    if not (ROOT / "reference_pack/.local/originals").is_dir():
        raise ValueError("Private reference pack required")
    earlier = prior_markdown()
    count = 0
    for relative, source in inputs():
        path = checked(VIEW / relative, ROOT)
        path.parent.mkdir(parents=True, exist_ok=True)
        old = earlier.get(relative.as_posix())
        if old is None and relative.parts[0] != 'reference_pack':
            old = source.read_bytes()
        if old is not None:
            if not path.exists():
                with path.open("xb") as stream:
                    stream.write(old)
            if path.read_bytes() != old:
                raise ValueError("Incorrect historical document")
        else:
            # A hard link preserves the exact file, including read-only flags.
            if not path.exists():
                os.link(source, path)
            if not path.samefile(source):
                raise ValueError("Stale history link")
        count += 1
    return count


if __name__ == "__main__":
    print("Historical files checked", prepare())
