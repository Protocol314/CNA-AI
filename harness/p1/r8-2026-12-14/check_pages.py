"""Optional local PDF examination with the existing renderer. Saves no images."""
import csv
from hashlib import file_digest, sha256
import json
from pathlib import Path

import pymupdf as pdf

ROOT = Path(__file__).resolve().parents[3]
LOCAL = ROOT/"reference_pack/.local/p1-r8"
P0 = ROOT/"harness/p0"


def require(condition):
    if not condition:
        raise ValueError("source mismatch")


def check():
    index = P0/"2026-12-14/page-index.csv"
    lock = P0/"final-2026-12-14/source-lock.json"
    require(sha256(index.read_bytes()).hexdigest()==
            "f13c63de6a1260a1a48098749fb0bc6fba761724ec19821ed52f1e376dc81a7d")
    require(sha256(lock.read_bytes()).hexdigest()==
            "a27d73d36c40273629647c8aee60d1f8dfc4b8d0679af3be79736764d393248c")
    with index.open(encoding="utf-8-sig",newline="") as f:
        pins = {r["source_id"]+":"+r["pdf_page"]:r["gray72_sha256"] for r in csv.DictReader(f)}
    inputs = {}
    fingerprint = sha256()
    for name in ("X","Y","N","S","R","controls"):
        path = LOCAL/(name+".json")
        require(path.resolve()==path and 0<path.stat().st_size<=65536)
        raw = path.read_bytes()
        fingerprint.update(raw)
        inputs[name] = json.loads(raw)
    require(fingerprint.hexdigest()=="a8dfda44f036c6483bfdd253dc91261ea0c55c8f1bf18541c445a05edb238f26")
    pages = {p for owner in "XYNSR" for row in inputs[owner] for p in row[-1]}
    pages.update(p for row in inputs["controls"]["guards"].values() for p in row[-1])
    require(len(pages)==75 and pages<=pins.keys())
    require(sha256("\n".join(sorted(pages)).encode()).hexdigest()==
            "0ce9c17749be5f865f281864f444ccd741d173589a9f6f32b773db5c546afeb0")
    done = set()
    count = 0
    for source in json.loads(lock.read_bytes())["sources"]:
        key = source["source_id"]
        path = ROOT/source["local_path"]
        require(path.resolve()==path and path.is_relative_to(ROOT/"reference_pack/.local"))
        with path.open("rb") as f:
            require(file_digest(f,"sha256").hexdigest()==source["sha256"])
        count += 1
        with pdf.open(path) as doc:
            for number,page in enumerate(doc,1):
                ref = f"{key}:{number}"
                if ref in pages:
                    pix = page.get_pixmap(colorspace=pdf.csGRAY,alpha=False)
                    require(sha256(pix.samples).hexdigest()==pins[ref])
                    done.add(ref)
    require(done==pages and count==10)
    print(json.dumps(dict(renderer=pdf.__version__,sources=count,pages=len(done),
                          cited_sources=len({p.split(":")[0] for p in done}),status="PASS")))


if __name__=="__main__":
    check()
