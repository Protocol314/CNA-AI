"""Optional remeasurement against the pinned PDF. Read-only. Uses existing PyMuPDF/Pillow."""
import hashlib
import io
import json
from pathlib import Path

import pymupdf as fitz
from PIL import Image

BASE = Path(__file__).resolve().parent
LOCAL = BASE.parent / "reference_pack/.local"
PIN = "8830ec78df489607a2cc7e2cbc8ddcc9457ecbad3b11df071a60d825dadfd030"
INPUT = LOCAL / "p1-r6/R/map.json"


def samples(pdf,ids):
    sheets='ABCDE'
    for k in range(5):
        page=pdf[k]
        xref=page.get_images()[0][0]
        with Image.open(io.BytesIO(pdf.extract_image(xref)["image"])) as im:
            for label in ids:
                a,b=label[:2]
                if sheets[k] not in (a,b):
                    continue
                left=sheets[k]==a
                center=round(dict(A=435,B=432,C=455,D=444,E=425)[sheets[k]]+162.7*(int(label[2:])-1))
                x=im.height-650 if left else 0
                width=650 if left else 340
                if k in (1,4):
                    x=im.height-x-width
                    center=im.width-center
                crop=im.crop((center-110,x,center+110,x+width))
                if k in (1,4):
                    crop=crop.transpose(Image.Transpose.ROTATE_180)
                yield label,left,crop


def observe(k,left,im):
    mid= dict(A=314,B=251,C=195,D=200)[k[0]] if left else dict(B=245,C=203,D=206,E=246)[k[1]]

    def signal(y):
        return sorted(im.getpixel((x,y))[0] for x in range(67,136))[34]

    pos=min(range(mid-18,mid+19),key=signal)
    side=list(range(pos-14,pos-7))+list(range(pos+8,pos+15))
    local=sorted(signal(y) for y in side)[len(side)//2]
    boundary=dict(B=59,C=17,D=18,E=59)[k[1]]
    out=[pos,signal(pos),local]
    if not left:
        out.append([signal(y) for y in range(boundary-6,boundary+7)])
    return out


def measure():
    path,=(LOCAL/"originals").rglob("CNA_Maps.pdf")
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=PIN:
            raise ValueError("MAP")
    ids={k:{} for k in "AB01 AB15 AB21 AB39 AB41 AB49 AB55 BC11 BC29 BC31 BC33 BC43 BC49 CD01 CD05 CD15 DE15 DE21 DE27 DE31".split()}
    with fitz.open(path) as pdf:
        for key,left,patch in samples(pdf,ids):
            ids[key]["west" if left else "east"]=observe(key,left,patch)
    return ids


if __name__=="__main__":
    result=measure()
    if result!=json.loads(INPUT.read_bytes())["profiles"]:
        raise SystemExit("BLOCKED")
    print("PASS map profiles",len(result))
