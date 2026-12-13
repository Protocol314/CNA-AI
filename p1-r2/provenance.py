"""Fixed local evidence only. No caller-selected file, source, path or permission."""
from hashlib import sha256
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
PRIVATE = ROOT / "reference_pack/.local/p1-r2"
R1 = ROOT / "p1-source/src"
PREVIOUS = "d3d9bee40aaac68e27382145f4a54548966e0293a8e760a24d7f3f1ef52dd822"
# Verify the R1 Python dependencies before importing their code.
for name, expected in {
    "inputs.py": "62bc84bb0d742320d116f706f70e4f1c9d8d7eb56393dfbd0d4742672b5b4731",
    "seams.py": "bcbf13f39eeb25cdb294612e3dff130fc2ed7684330017d202567ce0380cf04b",
    "timeline.py": "08d5aa03135a978683c925822dd0b962ab8d83c5a42ad5aeb96cebd8709bff98",
    "staging.py": "3dd2bbb8154f49a46d354bed01f6b78a8acb75c64274728777a223e2729aafba",
    "review_archive.py": "217683ee31a40f6395f4638858e9aac754694777f56f9d0aa6d95315e72e678f",
}.items():
    path = R1 / name
    if (path.resolve() != path or not path.is_file() or path.stat().st_size > 65536
            or sha256(path.read_bytes()).hexdigest() != expected):
        raise ValueError("R1_CODE")
sys.path.insert(0, str(R1))
import inputs
import review_archive
import staging
from inputs import IntegrityError, canonical, digest, parse, file_hash, pinned

AX, CW = "charts-axis", "charts-cw"
AIR, LAND, SEP = "air-logistics-rules", "land-rules", "errata-1979-09"
CATEGORIES = {"roster": (AX, CW, AIR, SEP), "errata": (LAND, AIR, SEP)}
READERS_PIN = "9a0b6e8a838e922dd94c8e08af9be176a064019e9447d1256a4d6ac05f24d453"


def exact(obj, keys):
    if type(obj) is not dict or obj.keys() != set(keys):
        raise IntegrityError("FIELDS")


def foundation():
    previous = review_archive.load("review-001", PREVIOUS)
    staging.compare_package(previous, staging.build())
    pins = previous["sources"].copy()
    lock = parse(pinned(inputs.P0/"final-2026-12-14/source-lock.json", inputs.LOCK))
    rights = inputs._csv(inputs.AP/"rights.csv", inputs.RIGHTS)
    for key in (LAND, "charts-shared"):
        right, = [r for r in rights if r["source_id"] == key]
        source, = [s for s in lock["sources"] if s["source_id"] == key]
        pdf = ROOT / source["local_path"]
        if (any(right[k] != "YES" for k in ("private_review", "private_transcription", "private_conversion"))
                or right["publication"] != "EXCLUDED" or right["redistribution"] != "EXCLUDED"
                or right["sha256"] != source["sha256"]
                or file_hash(pdf, 64*1024*1024) != source["sha256"] or pdf.stat().st_size != source["bytes"]):
            raise IntegrityError("SCOPE_OR_HASH")
        pins[key] = source["sha256"]
    links = inputs._csv(inputs.P0/"decisions-2026-12-14/errata-routing.csv", inputs.ROUTES)
    routes = {r["link_id"]: r for r in links}
    if len(routes) != len(links):
        raise IntegrityError("DUPLICATE_ROUTE")
    return previous, pins, routes


def reader_files(pins):
    manifest = parse(pinned(BASE/"readers.json", READERS_PIN))
    exact(manifest, "AB")
    batches = {k: [] for k in ("seams", *CATEGORIES)}
    for who in ("A", "B"):
        exact(manifest[who], batches)
        for kind in batches:
            path = PRIVATE / who / (kind + ".json")
            batch = parse(pinned(path, manifest[who][kind]))
            if kind != "seams":
                exact(batch, ("reader", "hashes", "rows"))
                if (batch["reader"] != who or
                        batch["hashes"] != {k: pins[k] for k in CATEGORIES[kind]}):
                    raise IntegrityError("PROVENANCE")
                batch = batch["rows"]
            batches[kind].append(batch)
    return manifest, batches
