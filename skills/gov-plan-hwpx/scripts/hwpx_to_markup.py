#!/usr/bin/env python3
"""이 스킬로 만든 hwpx → 마크업 원고(.txt)로 되돌린다.

사용법:
    python3 hwpx_to_markup.py 문서.hwpx 원고.txt

원고 파일을 잃었을 때, 받은 hwpx 를 고쳐 다시 만들 때 쓴다. build_hwpx.py 가 만든 문서의 모양
(로마자 띠·소제목 띠·꼬리표·결론/핵심/참고 상자·흐름도·표지·보고전 머리)을 알아보고 마크업으로 바꾼다.
다른 프로그램으로 만든 hwpx 는 글과 표만 대략 옮겨진다(서식 이름표는 붙지 않는다).
"""
import re
import sys
import zipfile

from defusedxml import ElementTree as ET  # 읽기는 defusedxml(저장소 CLAUDE.md 6장)

NS = {"hh": "http://www.hancom.co.kr/hwpml/2011/head", "hp": "http://www.hancom.co.kr/hwpml/2011/paragraph",
      "hc": "http://www.hancom.co.kr/hwpml/2011/core"}
HP = "{%s}" % NS["hp"]
ROMAN = "ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ"
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from build_hwpx import PALETTES  # noqa: E402 — 보고전 요지 상자는 한 벌마다 바탕색이 다르다
SUMMARY_FILLS = {p["summary"].upper() for p in PALETTES.values()}


class Doc:
    def __init__(self, path):
        z = zipfile.ZipFile(path)
        head = ET.fromstring(z.read("Contents/header.xml"))
        fonts = {}
        for ff in head.iterfind(".//hh:fontface", NS):
            if ff.get("lang") == "HANGUL":
                fonts = {f.get("id"): f.get("face") for f in ff.iterfind("hh:font", NS)}
        self.chars = {}
        for c in head.iterfind(".//hh:charPr", NS):
            fr = c.find("hh:fontRef", NS)
            ra = c.find("hh:ratio", NS)
            ul = c.find("hh:underline", NS)
            self.chars[c.get("id")] = dict(ul=ul is not None and ul.get("type") not in (None, "NONE"),face=fonts.get(fr.get("hangul"), ""), size=int(c.get("height")) / 100,
                                           bold=c.find("hh:bold", NS) is not None, color=c.get("textColor"),
                                           ratio=int(ra.get("hangul")) if ra is not None else 100)
        self.align = {}
        for p in head.iterfind(".//hh:paraPr", NS):
            al = p.find("hh:align", NS)
            self.align[p.get("id")] = al.get("horizontal") if al is not None else "JUSTIFY"
        self.borders = {}
        for b in head.iterfind(".//hh:borderFill", NS):
            wb = b.find(".//hc:winBrush", NS)
            dash = any((b.find(f"hh:{s}Border", NS).get("type") == "DASH") for s in ("left", "top"))
            self.borders[b.get("id")] = dict(fill=wb.get("faceColor") if wb is not None else None, dash=dash)
        secs = sorted([n for n in z.namelist() if re.match(r"Contents/section\d+\.xml$", n)],
                      key=lambda n: int(re.findall(r"\d+", n)[0]))
        self.paras = []
        for s in secs:
            self.paras.extend(ET.fromstring(z.read(s)).findall("hp:p", NS))

    # ── 글자 ──
    def runs(self, p):
        """[(글, 글자모양)] — 표·그림이 든 run 은 빼고"""
        out = []
        for r in p.findall("hp:run", NS):
            t = "".join("".join(x.itertext()) for x in r.findall("hp:t", NS))
            if t:
                out.append((t, self.chars.get(r.get("charPrIDRef"), {})))
        return out

    def text(self, p, marks=True):
        segs = self.runs(p)
        if not marks:
            return "".join(t for t, _ in segs)
        # 줄 전체가 굵으면 서식이 저절로 굵힌 것(표 머리·→ 결과·표 제목) — 표시하지 않는다
        all_bold = all(c.get("bold") for t, c in segs if t.strip() and not re.fullmatch(r"\*{1,3}", t))
        out = []
        for i, (t, c) in enumerate(segs):
            color = (c.get("color") or "#000000").upper()
            if re.fullmatch(r"\*{1,3}", t):
                out.append(f"[{t}]")                       # 낱말 뒤 각주 표시
            elif re.fullmatch(r"【증빙\d+】", t.strip()):
                out.append(t.replace("【", "[[").replace("】", "]]"))
            elif c.get("bold") and color not in ("#000000", "#FFFFFF") and not all_bold:
                # 색 한 벌 어느 것이든: 색 + 굵게 + 밑줄 = 경보 강조, 색 + 굵게 = 핵심어
                out.append(("!!" + t + "!!") if c.get("ul") else ("{{" + t + "}}"))
            elif c.get("bold") and not all_bold and "헤드라인" not in c.get("face", "") and t.strip():
                lead = re.match(r"^(\s*)(.*?)(\s*)$", t)
                # 항목 머리 (이름) 은 생성기가 저절로 굵게 하므로 표시하지 않는다
                if i <= 1 and re.fullmatch(r"\([^()]{1,20}\)", lead.group(2)):
                    out.append(t)
                else:
                    out.append(f"{lead.group(1)}**{lead.group(2)}**{lead.group(3)}")
            else:
                out.append(t)
        s = "".join(out)
        s = re.sub(r"\*\*\s*\*\*", "", s)
        # 보고전 서식이 바꿔 단 기호를 원고 기호로
        return re.sub(r"^(\s*)☐", r"\1□", re.sub(r"^(\s*)❍", r"\1○", s))

    def tables(self, p):
        return [t for r in p.findall("hp:run", NS) for t in r.findall("hp:tbl", NS)]

    def cells(self, tbl):
        out = []
        for tr in tbl.findall("hp:tr", NS):
            for tc in tr.findall("hp:tc", NS):
                a, sp = tc.find("hp:cellAddr", NS), tc.find("hp:cellSpan", NS)
                out.append(dict(r=int(a.get("rowAddr")), c=int(a.get("colAddr")), cs=int(sp.get("colSpan")),
                                rs=int(sp.get("rowSpan")), bf=self.borders.get(tc.get("borderFillIDRef"), {}),
                                paras=tc.findall("hp:subList/hp:p", NS), tc=tc))
        return out


def convert(path):
    d = Doc(path)
    out = []
    cover = {}
    last_cover_title = None
    for p in d.paras:
        tbls = d.tables(p)
        if not tbls:
            raw = d.text(p, marks=False).strip()
            if not raw:
                if p.get("pageBreak") == "1" and not cover:
                    out.append("@쪽나눔")
                continue
            segs = d.runs(p)
            c = segs[0][1] if segs else {}
            face, size = c.get("face", ""), c.get("size", 0)
            al = d.align.get(p.get("paraPrIDRef"), "JUSTIFY")
            if cover is not None and cover.get("title") and "헤드라인" in face and size >= 18:
                # 기관명은 길면 글자를 줄여 넣으므로(18~25pt) 크기가 아니라 '숫자 없음'으로 날짜와 가른다
                if not re.search(r"\d", raw):
                    cover["org"] = " ".join(w.replace(" ", "") for w in re.split(r"\s{2,}", raw))
                    t = cover
                    out.append(f"@표지 {t['title']} | {t.get('sub', '')} | {t.get('date', '')} | {t.get('org', '')}")
                    cover = {}
                else:
                    cover["date"] = raw
                continue
            if "헤드라인" in face and size >= 23 and c.get("ratio", 100) < 100 and al == "CENTER":
                out.append(f"@보고전제목 {raw}")
                continue
            if "헤드라인" in face and al == "CENTER" and size >= 18:
                out.append(f"@제목 {raw}")
                continue
            body = d.text(p)
            if al == "RIGHT" and not raw.startswith("(단위"):
                out.append(f"@오른쪽 {body}")
            elif al == "CENTER" and not re.match(r"^[<(]", raw):
                out.append(f"@가운데 {body}")
            elif re.match(r"^[☞]", raw):
                out.append(body)
            else:
                out.append(body.strip())
            continue
        tbl = tbls[0]
        cells = d.cells(tbl)
        rows, cols = int(tbl.get("rowCnt")), int(tbl.get("colCnt"))
        texts = [[d.text(q).strip() for q in c["paras"]] for c in cells]
        flat = [t for ts in texts for t in ts if t]
        first_runs = [d.runs(q) for c in cells for q in c["paras"]]
        first_runs = [r for r in first_runs if r]
        # 본문 첫머리 문서 제목(장평 95) — 표지 제목과 같으면 생성기가 저절로 넣은 것이라 적지 않는다
        if rows == 3 and cols == 1 and first_runs and first_runs[0][0][1].get("ratio", 100) < 100:
            t = "".join(x for x, _ in first_runs[0]).strip()
            sub = " ".join("".join(x for x, _ in r) for r in first_runs[1:]).strip()
            if p.get("pageBreak") == "1":
                out.append("@쪽나눔")
            if t != last_cover_title:
                out.append(f"@문서제목 {t}" + (f" | {sub}" if sub else ""))
            continue
        # 표지
        if rows == 3 and cols == 1 and any(r[0][1].get("size", 0) >= 26 for r in first_runs):
            mid = [(t, r[0][1]["size"]) for r in first_runs for t in ["".join(x for x, _ in r)]]
            cover = {"title": " ".join(t for t, s in mid if s >= 26), "sub": " ".join(t for t, s in mid if s < 26)}
            last_cover_title = cover["title"]
            continue
        # 보고전 머리(로고 그림 + 안에 든 정보 표 — 로고가 없어도 안쪽 표로 알아본다)
        inner = [t for t in tbl.iter(HP + "tbl") if t is not tbl]
        if inner and rows == 1 and cols == 2:
            vals = []
            for t in inner:
                for c in d.cells(t):
                    vals.append(" ".join(d.text(q, marks=False).strip() for q in c["paras"]).strip())
            out.append("@보성머리 " + " | ".join(vals))
            continue
        if rows == 1 and cols == 1:
            if not flat:
                continue                                  # 보고전 제목 아래 녹색 띠
            r0 = first_runs[0]
            t0 = "".join(x for x, _ in r0)
            if r0[0][0].strip() in ROMAN:
                out.append(f"{r0[0][0].strip()}. {t0[1:].lstrip('. ').strip()}")
            elif t0.startswith("☞"):
                lines = [x for x in flat]
                out.append(lines[0])
                out.extend("> " + x.lstrip("> ").strip() for x in lines[1:])
            elif t0.startswith("【") and cells[0]["bf"].get("dash"):
                out.append(f"[참고 {t0.strip('【】 ').strip()}]")
                out.extend(_inner_lines(d, cells[0]["paras"][1:]))
                out.append("[/참고]")
            elif (cells[0]["bf"].get("fill") or "").upper() in SUMMARY_FILLS:
                out.append("[요약]")
                out.extend(flat)
                out.append("[/요약]")
            else:
                out.append("## " + d.text(cells[0]["paras"][0]).strip())
            continue
        if rows == 2 and cols == 1 and flat and flat[0].startswith("【"):
            out.append(f"[핵심 {flat[0].strip('【】 ').strip()}]")
            out.extend(_inner_lines(d, cells[1]["paras"]))
            out.append("[/핵심]")
            continue
        if rows == 1 and cols == 3 and not any(texts[1]):
            label, title = " ".join(texts[0]), " ".join(texts[2])
            m = re.match(r"^(붙임|참고)\s*(.*)$", label)
            out.append(f"@{m.group(1)} {m.group(2)} | {title}" if m else f"@라벨 {label} | {title}")
            continue
        if rows == 1 and any(t == ["▶"] for t in texts):
            steps = ["<br>".join(t) for t in texts if t != ["▶"]]
            out.append("@흐름 " + " → ".join(steps))
            continue
        # 일반 표
        grid = [[None] * cols for _ in range(rows)]
        for c, ts in zip(cells, texts):
            grid[c["r"]][c["c"]] = "<br>".join(ts)
            for rr in range(c["r"], c["r"] + c["rs"]):
                for cc in range(c["c"], c["c"] + c["cs"]):
                    if (rr, cc) != (c["r"], c["c"]):
                        grid[rr][cc] = "<" if rr == c["r"] else "^"
        for row in grid:
            out.append("| " + " | ".join((x or "").replace("|", "／") for x in row) + " |")
    return "\n".join(out) + "\n"


def _inner_lines(d, paras):
    return [d.text(q).strip() for q in paras if d.text(q, marks=False).strip()]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    open(sys.argv[2], "w", encoding="utf-8").write(convert(sys.argv[1]))
    print("원고:", sys.argv[2])
