"""Check public Markdown and cited observations without reading private inputs."""
import csv
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ("연구 질문", "자료와 방법", "결과", "한계", "재현과 근거")
STATUS = {"NOT_RUN", "PARTIAL", "BLOCKED", "VERIFIED"}
LINK = re.compile(r"\[[^\]\n]*\]\(([^()\s]+)\)")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inventory():
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT)
    return {p for p in raw.decode("utf-8").split("\0") if p and (ROOT / p).is_file()}


def anchors(text):
    names = set(re.findall(r'<a (?:id|name)="([^"]+)"', text))
    for title in re.findall(r"^#+ (.+)$", text, re.M):
        name = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        names.add(name)
    return names


def links(docs, paths):
    count = 0
    folders = {str(d) for p in paths for d in PurePosixPath(p).parents}
    for name, body in docs.items():
        for match in LINK.finditer(body):
            raw = match[1]
            url = urlsplit(raw)
            if url.scheme in ("http", "https", "mailto"):
                continue
            require(not url.scheme and not url.netloc, f"{name} unsafe URL")
            dest = posixpath.normpath(posixpath.join(
                posixpath.dirname(name), unquote(url.path))) if url.path else name
            line = body.count("\n", 0, match.start()) + 1
            require(dest in paths or dest in folders, f"{name}:{line} broken link {raw}")
            if dest in docs and url.fragment:
                require(unquote(url.fragment) in anchors(docs[dest]),
                        f"{name}:{line} unknown anchor {raw}")
            count += 1
    return count


def structure(docs):
    index = docs["docs/README.md"]
    goals = dict(re.findall(r"^- (RQ\d+): (.+)$", docs["GOALS.md"], re.M))
    questions = {}
    specs = set()
    for name, body in docs.items():
        match = re.fullmatch(r"docs/(?:research/(RQ\d+)|(\d+)-[^/]+)\.md", name)
        if not match and name != "templates/STUDY.md":
            continue
        text = re.sub(r"^```.*?^``` *$", "", body, flags=re.M | re.S)
        require(tuple(re.findall(r"^## (.+)$", text, re.M)) == SECTIONS, name + " headings")
        if not match:
            continue
        study, number = match.groups()
        key = study or "S" + number
        require(body.startswith("# " + key + " · "), name + " title")
        target = f"[{key}]({name.removeprefix('docs/')})"
        require(target in index, name + " missing from index")
        if study:
            row = next(line for line in index.splitlines() if line.startswith("| " + target))
            status = body.splitlines()[4].split("|")[1].strip()
            require(status in STATUS and status == row.split("|")[3].strip(), name + " status")
            require(goals.get(study) in body.splitlines(), name + " question differs from GOALS")
            questions[study] = status
        else:
            require(number not in specs, "duplicate spec " + number)
            specs.add(number)
    require(goals and set(goals) == set(questions), "research question inventory")
    require({f"{n:02}" for n in range(1, 18)} <= specs, "missing original spec")
    return questions, len(specs)


def observations(paths, questions):
    seen = set()
    with (ROOT / "docs/research/evidence.csv").open(encoding="utf-8", newline="") as src:
        for row in csv.DictReader(src):
            key, study, stage = (row[k] for k in ("claim_id", "study", "stage"))
            require(all(row.values()) and key not in seen, "incomplete or repeated " + key)
            require(study in questions and questions[study] != "NOT_RUN", key + " status")
            require(key.startswith(f"{study}-{stage}-"), key + " ID")
            name = row["source"]
            require(name.startswith("harness/") and name in paths, key + " source")
            raw = (ROOT / name).read_bytes()
            require(sha256(raw).hexdigest() == row["source_sha256"], key + " digest")
            item = json.loads(raw)
            phase = item["stage"]
            if type(phase) is int and name.startswith("harness/p1/"):
                phase = f"P1-R{phase}"
            require(phase == stage, key + " stage")
            for part in row["field"].split("."):
                item = item[int(part)] if isinstance(item, list) else item[part]
            require(str(item) == row["value"], key + " value")
            seen.add(key)
    require(seen, "empty evidence table")
    return len(seen)


def main():
    paths = inventory()
    for p in paths:
        require(not re.match(r"^p\d+-[^/]+/", p, re.I), "stage directory at root " + p)
    docs = {p: (ROOT / p).read_text(encoding="utf-8") for p in sorted(paths)
            if p.endswith(".md")}
    studies, specs = structure(docs)
    rows = observations(paths, studies)
    total = links(docs, paths)
    print(f"PASS {len(docs)} documents | {total} links | {specs} specs | "
          f"{len(studies)} studies | {rows} observations")


if __name__ == "__main__":
    main()
