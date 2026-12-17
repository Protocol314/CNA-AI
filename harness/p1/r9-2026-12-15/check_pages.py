"""Re-render cited local scans in memory. The optional renderer is not an engine dependency."""
import csv
from hashlib import file_digest, sha256
import json
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT/"reference_pack/.local"
P0 = ROOT/"harness/p0"
PINS = {
    "L": "b25e62c43a872820e5bc09756fea6f1e02e7380c95527dc0b3c4bff96f81bbf5",
    "S": "411668c02e8235273be78cd27f7b40d060065e499da3bbaf01628658790afaa9",
    "O": "0ea82d3cc17727f08d1f43c801835344b43a1e9a21002cc5587f877c3b921a2f",
    "C": "51364745548381315990c6d5ed924b695a4b37817873ac4fbb792a179e47e7cd",
}


def require(condition):
    if not condition:
        raise ValueError("page evidence mismatch")


def read(path,pin):
    require(path.resolve()==path and path.is_relative_to(ROOT))
    raw = path.read_bytes()
    require(sha256(raw).hexdigest()==pin)
    return raw


def references():
    approvals = read(LOCAL/"p1-r8/review-008/approvals-001.jsonl",
                     "03089ce0162906293dae36df75a66c5b92f8d35af2d9c52d6e670ea62217db59")
    pages = {p for line in approvals.splitlines() for p in json.loads(line)["pages"]}
    notes = {k:json.loads(read(LOCAL/f"p1-r9/{k}.json",h)) for k,h in PINS.items()}
    reviewed = {p for k in "LSO" for row in notes[k] for p in row[-1]}
    reviewed.update(notes["C"][-1])
    require(len(reviewed)==33)
    pages.update(reviewed)
    require(len(pages)==46 and sha256("\n".join(sorted(pages)).encode()).hexdigest()==
            "a3e71917020c6168461085dce3713f326422d9b812239c16e3b0d2ea030ac395")
    return pages


def check():
    index = read(P0/"2026-12-14/page-index.csv",
                 "f13c63de6a1260a1a48098749fb0bc6fba761724ec19821ed52f1e376dc81a7d")
    lock = read(P0/"final-2026-12-14/source-lock.json",
                "a27d73d36c40273629647c8aee60d1f8dfc4b8d0679af3be79736764d393248c")
    pins = {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"]
            for r in csv.DictReader(index.decode("utf-8-sig").splitlines())}
    pages = references()
    done = set()
    sources = json.loads(lock)["sources"]
    for source in sources:
        path = ROOT/source["local_path"]
        require(path.resolve()==path and path.is_relative_to(LOCAL))
        with path.open("rb") as f:
            require(file_digest(f,"sha256").hexdigest()==source["sha256"])
        with pdf.open(path) as doc:
            key = source["source_id"]
            for name in sorted(p for p in pages if p.startswith(key+":")):
                page = doc[int(name.split(":")[1])-1]
                pixels = page.get_pixmap(colorspace=pdf.csGRAY,alpha=False)
                require(sha256(pixels.samples).hexdigest()==pins[name])
                done.add(name)
    require(len(sources)==10 and done==pages)
    print(json.dumps(dict(renderer=pdf.__version__,sources=len(sources),pages=len(done),
                          cited_sources=len({p.split(":")[0] for p in done}),status="PASS")))


if __name__=="__main__":
    check()
