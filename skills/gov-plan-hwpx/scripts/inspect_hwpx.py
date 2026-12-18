#!/usr/bin/env python3
"""hwpx 서식 분석기 — 새 양식·모범 문서를 받았을 때 서식 규칙을 뽑아낸다 (표준 라이브러리만 사용).

사용법:
    python3 inspect_hwpx.py 문서.hwpx outline [구역번호=0] [최대문단수]
        문단마다 [정렬 왼쪽여백 내어쓰기 위간격 줄간격]과 글자 조각마다 «글꼴 크기 굵기 색 자간»을 보여 준다.
    python3 inspect_hwpx.py 문서.hwpx markers
        □ ○ - * ※ 등 줄머리 기호별로 어떤 글꼴·크기·내어쓰기를 썼는지 빈도순으로 집계한다.
    python3 inspect_hwpx.py 문서.hwpx borders 7,9,69
        표·상자의 테두리 번호(borderFill)별 선 종류·굵기·색, 바탕색·그라데이션을 보여 준다.
    python3 inspect_hwpx.py 문서.hwpx page
        용지·여백·쪽 번호 설정을 보여 준다.
단위: HWPUNIT(1pt = 100, 1mm ≒ 283.5). 내어쓰기는 음수로 나온다.
"""
import collections
import re
import sys
import zipfile
from defusedxml import ElementTree as ET  # 읽기는 defusedxml(저장소 CLAUDE.md 6장). 없으면 pip install defusedxml

NS = {"hh": "http://www.hancom.co.kr/hwpml/2011/head", "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
      "hc": "http://www.hancom.co.kr/hwpml/2011/core"}
HP = "{%s}" % NS["hp"]


def load(path):
    z = zipfile.ZipFile(path)
    head = ET.fromstring(z.read("Contents/header.xml"))
    secs = sorted([n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)],
                  key=lambda n: int(re.findall(r"\d+", n)[0]))
    return z, head, secs


def header_maps(head):
    fonts = {}
    for ff in head.iterfind(".//hh:fontface", NS):
        if ff.get("lang") == "HANGUL":
            fonts = {f.get("id"): f.get("face") for f in ff.iterfind("hh:font", NS)}
    chars = {}
    for c in head.iterfind(".//hh:charPr", NS):
        fr, ra, sp = c.find("hh:fontRef", NS), c.find("hh:ratio", NS), c.find("hh:spacing", NS)
        ul = c.find("hh:underline", NS)
        chars[c.get("id")] = dict(font=fonts.get(fr.get("hangul")) if fr is not None else "?",
                                  size=int(c.get("height")) / 100, color=c.get("textColor"),
                                  bold=c.find("hh:bold", NS) is not None,
                                  ul=ul is not None and ul.get("type") != "NONE",
                                  ratio=ra.get("hangul") if ra is not None else "100",
                                  spacing=sp.get("hangul") if sp is not None else "0")
    paras = {}
    for p in head.iterfind(".//hh:paraPr", NS):
        mg = p.find(".//hh:margin", NS)

        def g(t):
            e = mg.find("hc:" + t, NS) if mg is not None else None
            return int(e.get("value")) if e is not None else 0
        ls = p.find(".//hh:lineSpacing", NS)
        al = p.find("hh:align", NS)
        bs = p.find("hh:breakSetting", NS)
        paras[p.get("id")] = dict(align=al.get("horizontal") if al is not None else "?", left=g("left"),
                                  indent=g("intent"), prev=g("prev"), next=g("next"),
                                  ls=ls.get("value") if ls is not None else "?",
                                  keep=bs is not None and bs.get("keepWithNext") == "1")
    return chars, paras


def cdesc(c):
    s = f"{c['font']} {c['size']:g}pt"
    if c["bold"]:
        s += " 굵게"
    if c["color"] not in (None, "#000000"):
        s += " " + c["color"]
    if c["ul"]:
        s += " 밑줄"
    if c["ratio"] != "100":
        s += f" 장평{c['ratio']}"
    if c["spacing"] != "0":
        s += f" 자간{c['spacing']}"
    return s


def pdesc(p):
    s = f"{p['align']} 왼{p['left']} 내어{p['indent']} 위{p['prev']} 아래{p['next']} 줄{p['ls']}%"
    return s + (" 다음과함께" if p["keep"] else "")


def run_text(r):
    out = []
    for e in r:
        tag = e.tag.split("}")[1]
        if tag == "t":
            out.append("".join(e.itertext()))
        elif tag in ("tbl", "pic", "rect", "container", "ole", "equation"):
            out.append(f"[{tag}]")
    return "".join(out)


def outline(z, head, secs, sec_no=0, maxp=10 ** 9):
    chars, paras = header_maps(head)
    root = ET.fromstring(z.read(secs[sec_no]))
    n = [0]

    def walk(p, d):
        if n[0] >= maxp:
            return
        n[0] += 1
        ind = "    " * d
        print(f"{ind}문단[{pdesc(paras.get(p.get('paraPrIDRef'), {'align': '?', 'left': 0, 'indent': 0, 'prev': 0, 'next': 0, 'ls': '?', 'keep': False}))}]"
              + (" ⟪쪽나눔⟫" if p.get("pageBreak") == "1" else ""))
        for r in p.findall("hp:run", NS):
            t = run_text(r)
            if t:
                print(f"{ind}   «{cdesc(chars[r.get('charPrIDRef')])}» {t[:150]}")
            for tbl in r.findall("hp:tbl", NS):
                print(f"{ind}  ▦ 표 {tbl.get('rowCnt')}행×{tbl.get('colCnt')}열 테두리={tbl.get('borderFillIDRef')}")
                for ri, tr in enumerate(tbl.findall("hp:tr", NS)):
                    for tc in tr.findall("hp:tc", NS):
                        sp, sz = tc.find("hp:cellSpan", NS), tc.find("hp:cellSz", NS)
                        print(f"{ind}    칸 {ri}행 테두리={tc.get('borderFillIDRef')} 병합={sp.get('colSpan')}×{sp.get('rowSpan')} 폭={sz.get('width')}")
                        for sp_ in tc.findall("hp:subList/hp:p", NS):
                            walk(sp_, d + 2)
            for shape in r:
                if shape.tag.split("}")[1] in ("rect", "container"):
                    for sp_ in shape.iter(HP + "p"):
                        walk(sp_, d + 2)

    for p in root.findall("hp:p", NS):
        walk(p, 0)


MARK = re.compile(r"^\s*(Ⅰ|Ⅱ|Ⅲ|Ⅳ|Ⅴ|Ⅵ|Ⅶ|Ⅷ|Ⅸ|Ⅹ|\d+\.|\(\d+\)|[가-하]\.|[①-⑳]|[❶-❿]|[➊-➓]|[\U000F02B1-\U000F02B9]|□|■|○|ㅇ|◦|◇|◆|▶|▷|▪|▸|-|·|\*+|※|☞|【|<|⇒|→)")


def markers(z, head, secs):
    chars, paras = header_maps(head)
    tally = collections.defaultdict(collections.Counter)
    ex = {}
    for sname in secs:
        root = ET.fromstring(z.read(sname))
        parent = {c: p for p in root.iter() for c in p}
        for p in root.iter(HP + "p"):
            segs = [(r.get("charPrIDRef"), "".join("".join(t.itertext()) for t in r.findall("hp:t", NS)))
                    for r in p.findall("hp:run", NS)]
            segs = [s for s in segs if s[1]]
            full = "".join(s for _, s in segs)
            m = MARK.match(full)
            if not m:
                continue
            mk = m.group(1)
            for pat, name in ((r"\d+\.", "1."), (r"\(\d+\)", "(1)"), (r"[가-하]\.", "가."), (r"[①-⑳]", "①"),
                              (r"[❶-❿]", "❶"), (r"[➊-➓]", "➊"), (r"[\U000F02B1-\U000F02B9]", "󰊱(한컴 전용 문자)"),
                              (r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]", "Ⅰ")):
                if re.fullmatch(pat, mk):
                    mk = name
            body = max(segs, key=lambda s: len(s[1].strip()))
            c, pp = chars[body[0]], paras.get(p.get("paraPrIDRef"))
            e, inside = p, False
            while e in parent:
                e = parent[e]
                if e.tag == HP + "tc":
                    inside = True
                    break
            key = ("표·상자 안" if inside else "본문", cdesc(c), pp["left"], pp["indent"], pp["prev"], pp["ls"])
            tally[mk][key] += 1
            ex.setdefault((mk, key), full.strip()[:60])
    for mk, cnt in sorted(tally.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"== {mk}  (모두 {sum(cnt.values())}회)")
        for key, n in cnt.most_common(5):
            print(f"   {n:4d}회  {key[0]} «{key[1]}» 왼{key[2]} 내어{key[3]} 위{key[4]} 줄{key[5]}%   예: {ex[(mk, key)]}")


def borders(head, ids):
    want = set(ids.split(",")) if ids else None
    for b in head.iterfind(".//hh:borderFill", NS):
        if want and b.get("id") not in want:
            continue
        d = []
        for side, nm in (("left", "왼"), ("right", "오른"), ("top", "위"), ("bottom", "아래")):
            e = b.find(f"hh:{side}Border", NS)
            d.append(f"{nm}:{e.get('type')}/{e.get('width')}/{e.get('color')}")
        wb, gr = b.find(".//hc:winBrush", NS), b.find(".//hc:gradation", NS)
        fill = f" 바탕={wb.get('faceColor')}" if wb is not None else ""
        if gr is not None:
            fill += " 그라데이션=" + "→".join(c.get("value") for c in gr.iterfind("hc:color", NS))
        print(b.get("id"), " ".join(d) + fill)


def page(z, secs):
    for s in secs:
        x = z.read(s).decode("utf-8")
        pp = re.search(r"<hp:pagePr[^>]*>", x)
        mg = re.search(r"<hp:margin [^>]*>", x)
        pn = re.search(r"<hp:pageNum [^>]*>", x)
        print(s, pp.group(0) if pp else "", mg.group(0) if mg else "", pn.group(0) if pn else "")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    z, head, secs = load(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == "outline":
        outline(z, head, secs, int(sys.argv[3]) if len(sys.argv) > 3 else 0,
                int(sys.argv[4]) if len(sys.argv) > 4 else 10 ** 9)
    elif cmd == "markers":
        markers(z, head, secs)
    elif cmd == "borders":
        borders(head, sys.argv[3] if len(sys.argv) > 3 else "")
    elif cmd == "page":
        page(z, secs)
