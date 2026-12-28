"""Offline review aid. No executable or externally loaded content."""
from collections import Counter
from html import escape

STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f5f3ed;color:#202d30;font:16px/1.58 system-ui,sans-serif;word-break:keep-all}
main{max-width:1180px;margin:auto;padding:28px}
header{padding:28px;background:#17383b;color:#f5f3ed;border-radius:12px}
header small{color:#b4e3d1;letter-spacing:.09em}
h1,h2,p{margin:.35em 0}
header p{color:#d8e3de}
div{display:grid;grid-template-columns:290px minmax(0,1fr);gap:24px;margin-top:24px}
nav{position:sticky;top:10px;max-height:95vh;overflow:auto;align-self:start}
nav a{display:block;padding:5px 8px;border-bottom:1px solid #d4d7d0;font-size:14px}
a{color:#00645f;text-decoration:none}
a:hover,a:focus{background:#d7ece2;text-decoration:underline}
article{scroll-margin-top:12px;border-radius:10px;padding:20px 24px;background:white;
margin-bottom:15px;border:1px solid #dde1d9}
article:target{border-color:#00766b;box-shadow:inset 5px 0 #00766b}
h2{font-size:1.15rem}
b{font:600 14px ui-monospace,monospace;color:#00645f}
small{color:#586868}
aside{margin-top:8px;background:#fff0db;padding:8px 12px;color:#80421a;font-size:14px}
footer{border-top:1px solid #dde1d9;margin-top:12px;padding-top:7px}
footer a{display:block;font-size:14px;overflow-wrap:anywhere;padding:4px}
@media(max-width:760px){main{padding:12px}div{display:block}nav{position:static;max-height:30vh;margin-bottom:16px}}
"""
AUX = {"REACT":"반응 창","RESOLVE":"양측 확인 후 처리","REPEAT":"반복 선택",
       "HANDOFF":"역할 교대와 단계 경계","LIMIT":"표본의 시간 상한"}
OWNERS = {"HOLDER":"주도권자","BOTH":"양측 결합 표본","ACTIVE":"진행 측","OTHER":"상대 측",
          "CW":"영연방","AUTO":"자동 진행","STOP":"정지","FIXTURE":"표본 지정"}


def render(doc):
    counts = Counter((e["node"],e["choice"],e["target"]) for e in doc["trace"])
    visits = Counter(e["node"] for e in doc["trace"])
    visits["LIMIT"] = sum(sample["stop"]=="LIMIT" for sample in doc["samples"])
    nodes = {n["id"]:n for n in doc["nodes"]}
    labels = {k:escape(AUX.get(k,n["label"])) for k,n in nodes.items()}
    # First visit order is linear for browsing. Every branch has its own link.
    order = list(dict.fromkeys([e["node"] for e in doc["trace"]]+list(nodes)))
    chunks = ['<!doctype html><html lang="ko"><meta charset="utf-8">',
              '<meta name="viewport" content="width=device-width,initial-scale=1">',
              """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">""",
              '<title>P2-A 육상 절차 검토</title>',f'<style>{STYLE}</style><main>',
              '<header><small>CNA-AI · P2-A · PRIVATE · DEV-LAND-TRACE</small>',
              '<h1>육상 절차와 분기</h1>',
              f'<p>노드 {len(nodes)}개 · 전이 {len(counts)}개 · 표본 {len(doc["samples"])}개 · 사건 {len(doc["trace"]):,}건</p>',
              '<p>첫 방문 순으로 정렬했습니다. 각 분기를 누르면 대상 단계로 이동합니다. ',
              '횟수는 고정 표본의 관측치입니다. 실제 규칙 효과와 승패 판정은 차단했습니다.</p></header>',
              '<div><nav aria-label="절차 목록">']
    for key in order:
        k = escape(key)
        chunks.append(f'<a href="#{k}"><b>{k}</b> {labels[key]}</a>')
    chunks.append('</nav><section>')
    reasons = {r["id"]:escape(r["reason"]) for r in doc["issues"]}
    for key in order:
        n,k = nodes[key],escape(key)
        refs = " · ".join(escape(s.removeprefix("LAND-")) for s in n["rule_ids"])
        owner = OWNERS[n["owner"]]
        if key in {"III.C","III.L"}:
            owner += " 또는 조건부 자동 진행"
        provenance = "절차" if n["kind"]=="PRINTED" else "보조"
        chunks.extend([f'<article id="{k}"><small>{provenance} · {owner} · {escape(n["mode"])} · {visits[key]}회</small>',
                       f'<h2><b>{k}</b> {labels[key]}</h2>',
                       f'<p>{escape(n["summary"])}</p>',
                       f'<small>PDF {n["page"]}면 · § {refs}</small>'])
        if n["holds"]:
            chunks.append('<aside>P1 의존 조건 · '+escape(" / ".join(n["holds"]))+'</aside>')
        for issue in n["issues"]:
            chunks.append(f'<aside>{escape(issue)} · {reasons[issue]}</aside>')
        chunks.append('<footer>')
        for e in doc["edges"]:
            if e["source"]==key:
                target = e["target"]
                count = counts[key,e["choice"],target]
                guard = "" if e["guard"]=="ALWAYS" else " ["+escape(e["guard"])+"]"
                chunks.append(f'<a href="#{escape(target)}">{escape(e["choice"])}{guard} → '
                              f'{escape(target)} {labels[target]} · {count}회</a>')
        chunks.append('</footer></article>')
    chunks.append('</section></div></main></html>')
    return "\n".join(chunks).encode()
