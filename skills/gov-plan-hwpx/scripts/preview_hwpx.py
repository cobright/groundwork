#!/usr/bin/env python3
"""hwpx → 어림 미리보기 HTML (한글이 없는 곳에서 조판을 눈으로 확인하는 용도)

사용법:
    python3 preview_hwpx.py 문서.hwpx 미리보기.html
    # PDF로 보려면(크롬이 있을 때):
    google-chrome --headless --no-pdf-header-footer --print-to-pdf=미리보기.pdf 미리보기.html

글꼴은 비슷한 것으로 바꿔 그리므로 줄바꿈·쪽 나눔 위치는 한글과 조금 다를 수 있다.
문단모양(여백·내어쓰기·간격·줄간격), 글자모양(크기·굵기·색·자간), 표 테두리·바탕은 그대로 옮긴다.
"""
import re
import sys
import zipfile
from html import escape
from defusedxml import ElementTree as ET  # 읽기는 defusedxml(저장소 CLAUDE.md 6장). 없으면 pip install defusedxml

NS = {"hh": "http://www.hancom.co.kr/hwpml/2011/head", "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
      "hc": "http://www.hancom.co.kr/hwpml/2011/core", "hs": "http://www.hancom.co.kr/hwpml/2011/section"}
HP = "{%s}" % NS["hp"]

FONT_MAP = [  # (글꼴 이름에 든 말, CSS 글꼴)
    ("명조", "'Noto Serif CJK KR', serif"), ("바탕", "'Noto Serif CJK KR', serif"),
    ("헤드라인", "'Noto Sans CJK KR', sans-serif;font-weight:900"), ("견고딕", "'Noto Sans CJK KR', sans-serif;font-weight:900"),
    ("견명조", "'Noto Serif CJK KR', serif;font-weight:700"),
]


def css_font(face):
    for k, v in FONT_MAP:
        if k in (face or ""):
            return v
    return "'Noto Sans CJK KR', sans-serif"


def load_header(z):
    h = ET.fromstring(z.read("Contents/header.xml"))
    fonts = {}
    for ff in h.iterfind(".//hh:fontface", NS):
        if ff.get("lang") == "HANGUL":
            fonts = {f.get("id"): f.get("face") for f in ff.iterfind("hh:font", NS)}
    chars = {}
    for c in h.iterfind(".//hh:charPr", NS):
        fr = c.find("hh:fontRef", NS)
        sp = c.find("hh:spacing", NS)
        ra = c.find("hh:ratio", NS)
        ul = c.find("hh:underline", NS)
        chars[c.get("id")] = dict(
            face=fonts.get(fr.get("hangul")) if fr is not None else "", size=int(c.get("height")) / 100,
            color=c.get("textColor") or "#000", bold=c.find("hh:bold", NS) is not None,
            spacing=int(sp.get("hangul")) if sp is not None else 0, ratio=int(ra.get("hangul")) if ra is not None else 100,
            ul=ul is not None and ul.get("type") not in (None, "NONE"))
    paras = {}
    for p in h.iterfind(".//hh:paraPr", NS):
        mg = p.find(".//hh:margin", NS)

        def g(t):
            e = mg.find("hc:" + t, NS) if mg is not None else None
            return int(e.get("value")) / 100 if e is not None else 0
        ls = p.find(".//hh:lineSpacing", NS)
        al = p.find("hh:align", NS)
        bs = p.find("hh:breakSetting", NS)
        paras[p.get("id")] = dict(keep=bs is not None and bs.get("keepWithNext") == "1",
                                  align=(al.get("horizontal") if al is not None else "JUSTIFY").lower(),
                                  left=g("left"), indent=g("intent"), prev=g("prev"), next=g("next"),
                                  ls=(ls.get("type"), int(ls.get("value"))) if ls is not None else ("PERCENT", 160))
    borders = {}
    for b in h.iterfind(".//hh:borderFill", NS):
        d = {}
        for side in ("left", "right", "top", "bottom"):
            e = b.find(f"hh:{side}Border", NS)
            t, w, c = e.get("type"), e.get("width", "0.1 mm"), e.get("color", "#000")
            wmm = float(w.split()[0])
            if t == "NONE":
                d[side] = "none"
            else:
                style = {"DASH": "dashed", "DOT": "dotted", "DOUBLE_SLIM": "double", "DOUBLE": "double"}.get(t, "solid")
                px = max(wmm * 3.78, 3 if style == "double" else 0.8)
                d[side] = f"{px:.1f}px {style} {c}"
        wb = b.find(".//hc:winBrush", NS)
        gr = b.find(".//hc:gradation", NS)
        if gr is not None:
            cols = [c.get("value") for c in gr.iterfind("hc:color", NS)]
            ang = int(gr.get("angle", "0"))
            d["bg"] = f"linear-gradient({'180deg' if ang == 90 else '90deg'},{','.join(cols)})"
        elif wb is not None and wb.get("faceColor") not in (None, "none"):
            d["bg"] = wb.get("faceColor")
        borders[b.get("id")] = d
    return chars, paras, borders


class Render:
    def __init__(self, chars, paras, borders, z=None):
        self.c, self.p, self.b, self.z = chars, paras, borders, z

    def run(self, r):
        cp = self.c.get(r.get("charPrIDRef"), {})
        out = []
        for e in r:
            tag = e.tag.split("}")[1]
            if tag == "t":
                txt = "".join(e.itertext())
                if not txt:
                    continue
                st = (f"font-family:{css_font(cp.get('face'))};font-size:{cp.get('size', 10)}pt;"
                      f"color:{cp.get('color')};letter-spacing:{cp.get('spacing', 0) / 100:.2f}em;")
                if cp.get("bold"):
                    st += "font-weight:700;"
                if cp.get("ul"):
                    st += "text-decoration:underline;"
                if cp.get("ratio", 100) != 100:
                    st += f"display:inline-block;transform:scaleX({cp['ratio'] / 100});transform-origin:left;"
                out.append(f"<span style=\"{st}\">{escape(txt)}</span>")
            elif tag == "tbl":
                out.append(self.table(e))
            elif tag == "pic" and self.z is not None and e.find(".//hc:img", NS) is not None:
                ref = e.find(".//hc:img", NS).get("binaryItemIDRef")
                names = [n for n in self.z.namelist() if n.startswith(f"BinData/{ref}.")]
                sz = e.find("hp:sz", NS)
                if names and names[0].lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif")):
                    import base64
                    ext = names[0].rsplit(".", 1)[1].lower().replace("jpg", "jpeg")
                    b64 = base64.b64encode(self.z.read(names[0])).decode()
                    out.append(f'<img src="data:image/{ext};base64,{b64}" style="width:{int(sz.get("width")) / 100}pt;'
                               f'height:{int(sz.get("height")) / 100}pt;vertical-align:middle">')
                    continue
            if tag in ("pic", "ole"):
                sz = e.find("hp:sz", NS)
                if sz is None:
                    sz = e.find(".//hp:curSz", NS)
                w = int(sz.get("width", 20000)) / 100 if sz is not None else 200
                h = int(sz.get("height", 10000)) / 100 if sz is not None else 100
                out.append(f'<span style="display:inline-block;width:{w}pt;height:{h}pt;background:#ddd;'
                           f'border:1px dashed #999;text-align:center;font:9pt sans-serif;line-height:{h}pt">[그림]</span>')
            elif tag in ("rect", "container", "ellipse", "polygon"):
                inner = "".join(self.para(p) for p in e.iter(HP + "p"))
                out.append(f'<div style="border:1px dotted #aaa;margin:2pt 0">{inner}</div>')
        return "".join(out)

    def para(self, p):
        pp = self.p.get(p.get("paraPrIDRef"), {})
        runs = p.findall("hp:run", NS)
        body = "".join(self.run(r) for r in runs)
        sizes = [self.c.get(r.get("charPrIDRef"), {}).get("size", 10) for r in runs] or [10]
        lt, lv = pp.get("ls", ("PERCENT", 160))
        lh = f"{lv / 100:.2f}" if lt == "PERCENT" else f"{lv / 100}pt"
        hang = -pp.get("indent", 0) if pp.get("indent", 0) < 0 else 0
        first = pp.get("indent", 0) if pp.get("indent", 0) > 0 else -hang
        st = (f"text-align:{'justify' if pp.get('align') in ('justify', 'distribute') else pp.get('align', 'justify')};"
              + ("text-align-last:justify;" if pp.get("align") == "distribute" else "") +
              f"padding-left:{pp.get('left', 0) + hang}pt;text-indent:{first}pt;margin:{pp.get('prev', 0)}pt 0 "
              f"{pp.get('next', 0)}pt 0;line-height:{lh};min-height:{max(sizes) * (lv / 100 if lt == 'PERCENT' else 1)}pt;")
        if pp.get("keep"):
            st += "break-after:avoid;page-break-after:avoid;"   # 한글의 '다음 문단과 함께'
        brk = '<div class="pb"></div>' if p.get("pageBreak") == "1" else ""
        if not body:
            # 빈 줄: 한글처럼 그 글자 크기 × 줄간격 높이로 — 공무원 문서는 2~9pt 빈 줄로 덩어리 사이를 띄운다
            h = max(sizes) * (lv / 100 if lt == "PERCENT" else 1)
            st += f"height:{h:.2f}pt;font-size:{max(sizes)}pt;line-height:{h:.2f}pt;overflow:hidden;"
            return f'{brk}<div style="{st}">&nbsp;</div>'
        return f'{brk}<div style="{st}">{body}</div>'

    def table(self, t):
        rows = t.findall("hp:tr", NS)
        ncol = int(t.get("colCnt", 1))
        widths = [None] * ncol
        for tr in rows:
            for tc in tr.findall("hp:tc", NS):
                a = tc.find("hp:cellAddr", NS)
                sp = tc.find("hp:cellSpan", NS)
                if sp is not None and sp.get("colSpan") == "1":
                    widths[int(a.get("colAddr"))] = int(tc.find("hp:cellSz", NS).get("width")) / 100
        tw = int(t.find("hp:sz", NS).get("width")) / 100
        known = sum(w for w in widths if w)
        rest = [i for i, w in enumerate(widths) if not w]
        for i in rest:
            widths[i] = (tw - known) / max(len(rest), 1)
        cols = "".join(f'<col style="width:{w}pt">' for w in widths)
        im = t.find("hp:inMargin", NS)
        trs = []
        for tr in rows:
            tds = []
            for tc in tr.findall("hp:tc", NS):
                sp = tc.find("hp:cellSpan", NS)
                sz = tc.find("hp:cellSz", NS)
                cm = tc.find("hp:cellMargin", NS) if tc.get("hasMargin") == "1" else im
                bd = self.b.get(tc.get("borderFillIDRef"), {})
                sl = tc.find("hp:subList", NS)
                va = (sl.get("vertAlign") or "CENTER").lower() if sl is not None else "middle"
                va = {"center": "middle"}.get(va, va)
                pad = (f"{int(cm.get('top')) / 100}pt {int(cm.get('right')) / 100}pt {int(cm.get('bottom')) / 100}pt "
                       f"{int(cm.get('left')) / 100}pt") if cm is not None else "1.4pt 5pt"
                st = (f"border-left:{bd.get('left', 'none')};border-right:{bd.get('right', 'none')};"
                      f"border-top:{bd.get('top', 'none')};border-bottom:{bd.get('bottom', 'none')};"
                      f"background:{bd.get('bg', 'transparent')};vertical-align:{va};padding:{pad};"
                      f"height:{int(sz.get('height')) / 100}pt;")
                inner = "".join(self.para(p) for p in sl.findall("hp:p", NS)) if sl is not None else ""
                tds.append(f'<td colspan="{sp.get("colSpan")}" rowspan="{sp.get("rowSpan")}" style="{st}">{inner}</td>')
            trs.append("<tr>" + "".join(tds) + "</tr>")
        om = t.find("hp:outMargin", NS)
        mt = int(om.get("top")) / 100 if om is not None else 0
        return (f'<table style="border-collapse:collapse;table-layout:fixed;width:{tw}pt;margin:{mt}pt 0;'
                f'display:inline-table;text-indent:0">{cols}{"".join(trs)}</table>')


def main(src, out):
    z = zipfile.ZipFile(src)
    chars, paras, borders = load_header(z)
    r = Render(chars, paras, borders, z)
    secs = sorted([n for n in z.namelist() if re.match(r"Contents/section\d+\.xml", n)],
                  key=lambda n: int(re.findall(r"\d+", n)[0]))
    body = []
    margins = (20, 20, 15, 15)
    for si, n in enumerate(secs):
        sec = ET.fromstring(z.read(n))
        pm = sec.find(".//hp:pagePr/hp:margin", NS)
        if pm is not None and si == 0:
            margins = tuple(int(pm.get(k)) / 283.465 for k in ("left", "right", "top", "bottom"))
        if si:
            body.append('<div class="pb"></div>')
        body.extend(r.para(p) for p in sec.findall("hp:p", NS))
    l, rgt, t, b = margins
    html = f"""<!doctype html><html lang="ko"><meta charset="utf-8"><title>미리보기</title>
<style>@page {{ size: A4; margin: {t:.1f}mm {rgt:.1f}mm {b:.1f}mm {l:.1f}mm; }}
body {{ margin:0; }} div {{ white-space:pre-wrap; }} table {{ white-space:normal; }} .pb {{ break-before: page; height:0; }}
@media screen {{ body {{ width:210mm; padding:{t:.1f}mm {rgt:.1f}mm {b:.1f}mm {l:.1f}mm; box-sizing:border-box;
  margin:auto; background:#fff; box-shadow:0 0 6px #999; }} .pb {{ border-top:2px dashed #c00; margin:8mm 0; }} }}
td > div:first-child {{ margin-top:0 !important; }}</style>
<body>{''.join(body)}</body></html>"""
    open(out, "w", encoding="utf-8").write(html)
    print("미리보기:", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
