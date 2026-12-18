#!/usr/bin/env python3
"""간이 마크업(.txt) → 대한민국 공문서 계획서 서식 한글(hwpx) 문서

사용법:
    python3 build_hwpx.py 원고.txt 결과.hwpx [--preset report|compact] [--table navy|gray|sky]

마크업 규칙은 references/markup.md 참고. 외부 라이브러리 없이 표준 라이브러리만 쓴다.
기반 서식 파일: ../assets/skeleton.hwpx (python-hwpx, Apache-2.0)
"""
import argparse
import random
import re
import sys
import zipfile
from pathlib import Path
from html import escape as _html_escape  # 표준 xml 모듈은 공공GitLab 보안 스캔이 막는다(저장소 CLAUDE.md 6장)


def escape(s):
    return _html_escape(s, quote=False)

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
SKELETON = HERE.parent / "assets" / "skeleton.hwpx"

PAGE_W, PAGE_H = 59528, 84188          # A4 (HWPUNIT, 1pt = 100, 1mm ≒ 283.5)
MARGIN_LR = 5669                         # 좌우 20mm
MARGIN_TB = 4252                         # 위아래 15mm
HEAD_FOOT = 2835                         # 머리말·꼬리말 10mm
TEXT_W = PAGE_W - 2 * MARGIN_LR          # 본문 폭 48190
TABLE_W = TEXT_W - 2

# ───────────────────────── 서식 묶음(프리셋) ─────────────────────────
PRESETS = {
    # 중앙부처 보고서·공고문형 (본문 15pt)
    "report":  dict(body=15, note=12, paren=13, h1=17, h2=16, h3=15, h4=15, table=12, caption=11, line=160),
    # 지자체 공모 예비계획서형 (본문 휴먼명조 13pt·줄간격 160%)
    "compact": dict(body=13, note=11, paren=11.5, h1=16, h2=14, h3=13, h4=13, table=11, caption=10, line=160),
    # 보성군 보고전형: ☐ 큰 항목(HY헤드라인M 17) → ❍(기호 HY헤드라인M) → -, 표는 돋움 11, 줄간격 180%
    "bosung":  dict(body=15, note=12, paren=13, h1=17, h2=17, h3=15, h4=15, table=11, caption=11, line=180,
                    page=dict(top=5668, bottom=0, header=0, footer=4252)),
}
# 기관 로고(보고전 머리 왼쪽). 실제 기관 로고는 공개 저장소에 넣지 않는다 —
# 각자 assets/logo.png 로 두거나 --logo 로 넘긴다. 없으면 로고 자리를 비워 둔다.
LOGO = HERE.parent / "assets" / "logo.png"

F_BODY = "휴먼명조"
F_HEAD = "HY헤드라인M"
F_GOTHIC = "맑은 고딕"
F_BOX = "한컴 윤고딕 240"

C_BLACK = "#000000"
# 색은 아래 PALETTES 한 벌에서만 꺼낸다(문서 안에서 색을 섞지 않는다). 보성 보고전 머리(정보 칸·제목 띠·요지 상자)도
# 한 벌을 따른다(head_key·title_bar·summary). 녹색 한 벌의 이 세 값은 군 공식 보고전 양식 그대로다.

# 색 한 벌 — 한 문서 안에서는 이 한 벌의 색만 쓴다(문서마다 고른다). 역할 이름으로만 부른다.
#   deep: 핵심 상자 제목띠   dark: 표 머리·꼬리표·대제목 선·흐름도 테두리·【증빙】   mid: 문서 제목 윗띠·표지 윗띠
#   bright: 소제목 띠 선   light: 띠·상자·결론 바탕   pale: 표 첫 열·흐름도 칸   grad: 대제목 띠 그라데이션 끝색
#   band: 문서 제목·표지 아랫띠 그라데이션   accent: 상자 안 핵심어   ref: 참고 상자 제목
PALETTES = {
    "파랑": dict(deep="#0D2B55", dark="#1F4E79", mid="#2E75B6", bright="#0089FF", light="#E8F0FB", pale="#F2F6FC",
               grad="#D6EAFE", band=("#0080C0", "#3CBFFF"), accent="#0000FF", ref="#0F71A1",
               head_key="#D6EAFE", title_bar=("#BDD7EE", "#2E75B6"), summary="#EAF2FB"),
    "녹색": dict(deep="#274E13", dark="#38761D", mid="#6A9E48", bright="#6AA84F", light="#E9F3E1", pale="#F4F9F0",
               grad="#D9EAD3", band=("#6A9E48", "#B6D7A8"), accent="#38761D", ref="#38761D",
               # 보성 보고전 머리: 녹색은 군 공식 양식 값 그대로(민트 칸·녹색 띠·미색 요지 상자)
               head_key="#CDF2E4", title_bar=("#C8E1A9", "#6A9E48"), summary="#FFF4D6"),
    "주황": dict(deep="#5E2A0A", dark="#A0470F", mid="#C55A11", bright="#E07B2A", light="#FBE9DB", pale="#FDF4EC",
               grad="#F8DCC6", band=("#C55A11", "#F4B183"), accent="#C55A11", ref="#A0470F",
               head_key="#F8DCC6", title_bar=("#F4B183", "#C55A11"), summary="#FDF0E4"),
    "흑백": dict(deep="#262626", dark="#404040", mid="#595959", bright="#7F7F7F", light="#EDEDED", pale="#F6F6F6",
               grad="#E0E0E0", band=("#595959", "#BFBFBF"), accent="#000000", ref="#262626",
               head_key="#E0E0E0", title_bar=("#BFBFBF", "#595959"), summary="#F2F2F2"),
}
COLOR_ALIASES = {"blue": "파랑", "green": "녹색", "orange": "주황", "gray": "흑백", "grey": "흑백", "mono": "흑백"}

TABLE_THEMES = {
    # 머리행 바탕, 머리글자색, 좌우 바깥선 열기, 머리행 아래 2중선
    "navy": dict(head_fill="dark", head_color="#FFFFFF", open_sides=False, double=False, line="#7F7F7F", first_col="pale"),
    "gray": dict(head_fill="#F2F2F2", head_color=C_BLACK, open_sides=True, double=True, line="#000000", first_col=None),
    "sky":  dict(head_fill="light", head_color=C_BLACK, open_sides=True, double=False, line="#000000", first_col=None),
    # 보성군 보고전 표: 바탕 없음, 바깥 0.4mm·안 0.12mm 실선, 돋움
    "plain": dict(head_fill=None, head_color=C_BLACK, open_sides=False, double=False, line="#000000", first_col=None,
                  outer=True, font="돋움", head_bold=False),
}


# ───────────────────────── 머리 정보(header.xml) 관리 ─────────────────────────
class Registry:
    """글꼴·글자모양·문단모양·테두리·스타일을 필요할 때 만들어 번호를 준다."""

    def __init__(self, header_xml: str):
        self.h = header_xml
        self.font_ids = {}
        self.char_size = {}       # 글자모양 번호 → 크기(pt) — 빈 줄 높이를 셀 때 쓴다
        self.base_font = self._count(r'<hh:fontface lang="HANGUL" fontCnt="(\d+)"')
        self.chars, self.paras, self.borders, self.styles = {}, {}, {}, {}
        self.char_xml, self.para_xml, self.border_xml, self.style_xml = [], [], [], []
        self.next_char = self._count(r'<hh:charProperties itemCnt="(\d+)"')
        self.next_para = self._count(r'<hh:paraProperties itemCnt="(\d+)"')
        self.next_border = self._count(r'<hh:borderFills itemCnt="(\d+)"') + 1   # borderFill id는 1부터
        self.next_style = self._count(r'<hh:styles itemCnt="(\d+)"')
        self.plain_border = self.border()            # 테두리 없는 기본값

    def _count(self, pat):
        return int(re.search(pat, self.h).group(1))

    def font(self, face):
        if face not in self.font_ids:
            self.font_ids[face] = self.base_font + len(self.font_ids)
        return self.font_ids[face]

    def char(self, face=F_BODY, size=15, bold=False, color=C_BLACK, underline=False, spacing=0, ratio=100):
        key = (face, round(size * 100), bold, color, underline, spacing, ratio)
        if key in self.chars:
            return self.chars[key]
        cid = self.next_char
        self.next_char += 1
        self.char_size[str(cid)] = size
        fid = self.font(face)
        langs = ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user")
        a = lambda v: " ".join(f'{l}="{v}"' for l in langs)
        ul = f'<hh:underline type="BOTTOM" shape="SOLID" color="{color}"/>' if underline \
            else '<hh:underline type="NONE" shape="SOLID" color="#000000"/>'
        self.char_xml.append(
            f'<hh:charPr id="{cid}" height="{round(size * 100)}" textColor="{color}" shadeColor="none" '
            f'useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="{self.plain_border}">'
            f'<hh:fontRef {a(fid)}/><hh:ratio {a(ratio)}/><hh:spacing {a(spacing)}/>'
            f'<hh:relSz {a(100)}/><hh:offset {a(0)}/>' + ("<hh:bold/>" if bold else "") + ul +
            '<hh:strikeout shape="NONE" color="#000000"/><hh:outline type="NONE"/>'
            '<hh:shadow type="NONE" color="#C0C0C0" offsetX="10" offsetY="10"/></hh:charPr>')
        self.chars[key] = cid
        return cid

    def para(self, align="JUSTIFY", left=0, indent=0, prev=0, next=0, line=160, keep_next=False):
        key = (align, int(left), int(indent), int(prev), int(next), line, keep_next)
        if key in self.paras:
            return self.paras[key]
        pid = self.next_para
        self.next_para += 1
        def margin(k):
            # 한글은 여백 값을 두 번 적는다: hp:case(HwpUnitChar — 실제 값)와 hp:default(옛 단위 — 실제 값의 2배).
            # 실물 문서(국가 기본계획 3,334곳·공고문 245곳)가 모두 default = 2×case. 같은 값을 적으면
            # default 를 읽는 한글에서 들여쓰기·간격이 절반이 된다(사용자 지적: 줄 머리가 어긋남, 간격이 촘촘함).
            return (f'<hh:margin><hc:intent value="{int(indent) * k}" unit="HWPUNIT"/>'
                    f'<hc:left value="{int(left) * k}" unit="HWPUNIT"/>'
                    f'<hc:right value="0" unit="HWPUNIT"/><hc:prev value="{int(prev) * k}" unit="HWPUNIT"/>'
                    f'<hc:next value="{int(next) * k}" unit="HWPUNIT"/></hh:margin>'
                    f'<hh:lineSpacing type="PERCENT" value="{line}" unit="HWPUNIT"/>')
        self.para_xml.append(
            f'<hh:paraPr id="{pid}" tabPrIDRef="0" condense="0" fontLineHeight="0" snapToGrid="0" '
            f'suppressLineNumbers="0" checked="0"><hh:align horizontal="{align}" vertical="BASELINE"/>'
            f'<hh:heading type="NONE" idRef="0" level="0"/>'
            f'<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="KEEP_WORD" widowOrphan="0" '
            f'keepWithNext="{1 if keep_next else 0}" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>'
            f'<hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
            f'<hp:switch><hp:case hp:required-namespace="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar">{margin(1)}'
            f'</hp:case><hp:default>{margin(2)}</hp:default></hp:switch>'
            f'<hh:border borderFillIDRef="{self.plain_border if hasattr(self, "plain_border") else 1}" '
            f'offsetLeft="0" offsetRight="0" offsetTop="0" offsetBottom="0" connect="0" ignoreMargin="0"/></hh:paraPr>')
        self.paras[key] = pid
        return pid

    def border(self, left=None, right=None, top=None, bottom=None, fill=None, grad=None, angle=0):
        """각 변은 (종류, 굵기mm, 색) 또는 None(선 없음). fill='#RRGGBB', grad=(시작색, 끝색)."""
        key = (left, right, top, bottom, fill, grad, angle)
        if key in self.borders:
            return self.borders[key]
        bid = self.next_border
        self.next_border += 1

        def side(tag, v):
            if v is None:
                return f'<hh:{tag} type="NONE" width="0.1 mm" color="#000000"/>'
            t, w, c = v
            return f'<hh:{tag} type="{t}" width="{w} mm" color="{c}"/>'
        brush = ""
        if grad:
            brush = (f'<hc:fillBrush><hc:gradation type="LINEAR" angle="{angle}" centerX="50" centerY="50" step="50" '
                     f'colorNum="2" stepCenter="50" alpha="0"><hc:color value="{grad[0]}"/>'
                     f'<hc:color value="{grad[1]}"/></hc:gradation></hc:fillBrush>')
        elif fill:
            brush = f'<hc:fillBrush><hc:winBrush faceColor="{fill}" hatchColor="#000000" alpha="0"/></hc:fillBrush>'
        self.border_xml.append(
            f'<hh:borderFill id="{bid}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
            f'<hh:slash type="NONE" Crooked="0" isCounter="0"/><hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
            + side("leftBorder", left) + side("rightBorder", right) + side("topBorder", top)
            + side("bottomBorder", bottom) + '<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
            + brush + '</hh:borderFill>')
        self.borders[key] = bid
        return bid

    def style(self, name, para_id, char_id):
        """한글 [스타일](F6) 목록에 이름을 올려, 사용자가 같은 서식을 다시 쓸 수 있게 한다."""
        if name in self.styles:
            return self.styles[name]
        sid = self.next_style
        self.next_style += 1
        self.style_xml.append(
            f'<hh:style id="{sid}" type="PARA" name="{escape(name)}" engName="" paraPrIDRef="{para_id}" '
            f'charPrIDRef="{char_id}" nextStyleIDRef="{sid}" langID="1042" lockForm="0"/>')
        self.styles[name] = sid
        return sid

    def render(self):
        h = self.h
        # 글꼴: 7개 언어 묶음 모두에 같은 글꼴을 덧붙인다
        fonts_sorted = sorted(self.font_ids.items(), key=lambda kv: kv[1])

        def add_fonts(m):
            lang, cnt, body = m.group(1), int(m.group(2)), m.group(3)
            extra = "".join(
                f'<hh:font id="{fid}" face="{escape(face)}" type="TTF" isEmbedded="0">'
                f'<hh:typeInfo familyType="FCAT_GOTHIC" weight="6" proportion="4" contrast="0" strokeVariation="1" '
                f'armStyle="1" letterform="1" midline="1" xHeight="1"/></hh:font>' for face, fid in fonts_sorted)
            return f'<hh:fontface lang="{lang}" fontCnt="{cnt + len(fonts_sorted)}">{body}{extra}</hh:fontface>'
        h = re.sub(r'<hh:fontface lang="(\w+)" fontCnt="(\d+)">(.*?)</hh:fontface>', add_fonts, h, flags=re.S)

        def extend(h, tag, items, count):
            h = re.sub(rf'<hh:{tag} itemCnt="\d+">', f'<hh:{tag} itemCnt="{count}">', h, count=1)
            return h.replace(f"</hh:{tag}>", "".join(items) + f"</hh:{tag}>", 1)
        h = extend(h, "borderFills", self.border_xml, self.next_border - 1)
        h = extend(h, "charProperties", self.char_xml, self.next_char)
        h = extend(h, "paraProperties", self.para_xml, self.next_para)
        h = extend(h, "styles", self.style_xml, self.next_style)
        return h


# ───────────────────────── 글자 단위 강조 해석 ─────────────────────────
INLINE = re.compile(r"\*\*(.+?)\*\*|\{\{(.+?)\}\}|__(.+?)__|!!(.+?)!!|\[\[(.+?)\]\]")


ANCHOR = {"[***]": "\ue003", "[**]": "\ue002", "[*]": "\ue001"}   # 각주 표시 — 굵게(**)와 엉키지 않게 먼저 감춘다
ANCHOR_RE = re.compile("([\ue001-\ue003])")


def parse_inline(text):
    """**굵게** {{파랑}} __밑줄__ !!빨강!! [[증빙1]] 각주표시[*] → [(글, 속성)]"""
    text = re.sub(r"[‘’](?=\d)", "'", text)    # ’26 → '26 (휴먼명조의 ’는 전각이라 숫자 앞에 틈이 생김)
    for k, v in ANCHOR.items():
        text = text.replace(k, v)
    out = []
    for txt, at in _parse_marks(text):
        # 각주 표시는 낱말 바로 뒤에 본문과 같은 크기의 * 로 — 원문 자료(공고문·기본계획)의 방식
        for piece in ANCHOR_RE.split(txt):
            if not piece:
                continue
            if ANCHOR_RE.fullmatch(piece):
                out.append(("*" * (ord(piece) - 0xE000), {**at, "anchor": True}))
            else:
                out.append((piece, at))
    return out


def _parse_marks(text):
    out, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], {}))
        if m.group(1) is not None:
            out.append((m.group(1), {"bold": True}))
        elif m.group(2) is not None:
            out.append((m.group(2), {"color": "accent", "bold": True}))
        elif m.group(3) is not None:
            out.append((m.group(3), {"underline": True}))
        elif m.group(4) is not None:
            # 경보 강조도 같은 색 한 벌 안에서: 가장 진한 색 + 굵게 + 밑줄
            out.append((m.group(4), {"color": "deep", "bold": True, "underline": True}))
        else:
            out.append((f"【{m.group(5)}】", {"color": "dark", "bold": True}))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], {}))
    return out


def split_inline_note(segs):
    """본문 줄 안의 '  ※ …' 덧붙임은 작은 글자(주석 크기)로 — 보성군 보고전의 습관"""
    out, note = [], False
    for txt, at in segs:
        if not note and "※" in txt:
            k = txt.index("※")
            if txt[:k]:
                out.append((txt[:k], at))
            out.append((txt[k:], {**at, "note": True}))
            note = True
        else:
            out.append((txt, {**at, "note": True} if note else at))
    return out


def shrink_parens(segs, lead_label=True):
    """본문 중간 괄호 내용은 2pt 작게, 맨 앞 '(항목명)'은 굵게 — 정부 문서의 고유한 습관."""
    out = []
    first = True
    for txt, at in segs:
        if at.get("note"):
            out.append((txt, at))
            first = False
            continue
        if first and lead_label and not at:
            m = re.match(r"^(\s*\([^()]{1,20}\))", txt)
            if m:
                out.append((m.group(1), {"bold": True}))
                txt = txt[m.end():]
        first = False
        if at.get("small") is None:
            parts = re.split(r"(\([^()]*\))", txt)
            for p in parts:
                if not p:
                    continue
                # 요일 (월)·(안)처럼 한 글자 괄호는 줄이지 않는다 — 한 줄에 글자 크기가 자꾸 바뀌면 산만하다
                if p.startswith("(") and p.endswith(")") and len(p) > 3 and p[1:-1] not in ("안",):
                    out.append((p, {**at, "small": True}))
                else:
                    out.append((p, at))
        else:
            out.append((txt, at))
    return out


# ───────────────────────── 문서 조립 ─────────────────────────
class Builder:
    def __init__(self, reg: Registry, preset: str, theme: str, color: str = "파랑"):
        self.r = reg
        self.p = PRESETS[preset]
        self.pal = PALETTES[COLOR_ALIASES.get(color, color)]
        t = dict(TABLE_THEMES[theme])
        for k in ("head_fill", "first_col"):
            t[k] = self.pal.get(t[k], t[k]) if t.get(k) else t.get(k)
        self.t = t
        self.out = []            # 본문 문단 XML
        self.first = True
        self.title = ""
        self.preview = []
        self.z = 0
        self.width = TABLE_W
        self.just_heading = False   # 바로 앞이 제목·띠였나 — 머리 문장을 제목에 묶는 데 쓴다
        self.parent_text = None     # 바로 앞 항목의 글자 시작점 — 각주 줄을 그 아래에 맞춘다(표·띠 뒤엔 None)
        self.images = []          # (아이디, 파일 이름, 바이트, 가로px, 세로px)

    # ── 기초 부품 ──
    def run(self, text, face, size, bold=False, color=C_BLACK, underline=False):
        cid = self.r.char(face, size, bold, color, underline)
        return f'<hp:run charPrIDRef="{cid}"><hp:t>{escape(text)}</hp:t></hp:run>'

    def runs(self, segs, face, size, base_bold=False, base_color=C_BLACK, small_size=None):
        xs = []
        for txt, at in segs:
            if not txt:
                continue
            sz = small_size if (at.get("small") and small_size) else size
            if at.get("note") and small_size:
                sz = small_size - 2
            if at.get("anchor"):
                sz = size                      # 표시는 괄호 안에 있어도 본문 크기
            color = at.get("color", base_color)
            xs.append(self.run(txt, face, sz, at.get("bold", base_bold), self.pal.get(color, color),
                               at.get("underline", False)))
        return "".join(xs)

    def para_xml(self, para_id, runs_xml, style_id=0, page_break=False, empty_size=None):
        if not runs_xml:
            cid = self.r.char(F_BODY, empty_size or self.p["body"])
            runs_xml = f'<hp:run charPrIDRef="{cid}"/>'
        return (f'<hp:p id="2147483648" paraPrIDRef="{para_id}" styleIDRef="{style_id}" '
                f'pageBreak="{1 if page_break else 0}" columnBreak="0" merged="0">{runs_xml}</hp:p>')

    def emit(self, xml, text=""):
        self.out.append(xml)
        if text and len(self.preview) < 40:
            self.preview.append(text)

    def keep_prev(self):
        """바로 앞 문단(항목·표)에 '다음 문단과 함께'를 건다 — 각주 풀이 줄이 혼자 다음 쪽으로 떨어지지 않게"""
        if not self.out:
            return
        m = re.search(r'paraPrIDRef="(\d+)"', self.out[-1])
        pid = m.group(1)
        key = next((k for k, v in self.r.paras.items() if str(v) == pid), None)
        if key is None or key[-1]:
            return
        new = self.r.para(*key[:-1], keep_next=True)
        self.out[-1] = self.out[-1].replace(f'paraPrIDRef="{pid}"', f'paraPrIDRef="{new}"', 1)

    def spacer(self, size=6, keep_next=False):
        """작은 빈 줄(2~8pt) — 상자·표 앞뒤 간격을 맞출 때 쓰는 공무원 문서의 기법.
        제목 바로 뒤의 빈 줄은 '다음 문단과 함께'를 이어 걸어야 제목이 쪽 끝에 홀로 남지 않는다."""
        pid = self.r.para(line=100, keep_next=keep_next)
        self.emit(self.para_xml(pid, "", empty_size=size))

    def normalize_spacing(self, paras):
        """본문(맨 바깥) 문단의 간격을 공무원 문서 조판 방식으로 다시 맞춘다.

        원문 실측(국가 기본계획 본문 문단·표 문단·빈 문단 전부): 문단 위·아래 간격은 0이고, 줄간격은 한 값
        (그 문서의 표준 — 160% 등)이며, 덩어리 사이 간격은 2~9pt 크기의 '빈 줄'로 만든다.
        한글에서 표 문단을 눌러 봐도 표준 줄간격이 보이고(사용자 지적: 표 문단 100%), 간격은 조판 부호로 보이는 빈 줄이라
        담당자가 그 자리에서 늘리고 줄일 수 있다.
        - 각 문단의 위 간격(prev)·아래 간격(next)을 떼어 그 높이만큼의 빈 줄로 바꾼다(이웃한 것은 하나로 합침).
        - 원래 있던 빈 줄은 높이를 그대로 두고 표준 줄간격으로 바꾼다(글자 크기를 그만큼 조정).
        - 쪽 나눔 바로 앞뒤의 빈 줄은 넣지 않는다. 표 칸 안 문단은 건드리지 않는다."""
        std = self.p["line"]
        rev = {str(v): k for k, v in self.r.paras.items()}
        out, pending = [], 0.0

        def spacer_xml(h, keep):
            """높이 h(HWPUNIT)의 빈 줄. 본문 두 줄보다 크면(표지 등) 본문 크기 빈 줄 여러 개 + 나머지로 나눈다 —
            100pt짜리 빈 줄 하나보다 한글에서 고치기 쉽다."""
            size = h / 100 / (std / 100)
            body = self.p["body"]
            pid = self.r.para(line=std, keep_next=keep)
            xs = []
            if size > 2 * body:
                n = int(size // body)
                xs = [self.para_xml(pid, "", empty_size=body)] * n
                size -= n * body
                if size < 1:
                    return "".join(xs)
            return "".join(xs) + self.para_xml(pid, "", empty_size=max(1, round(size)))

        for i, xml in enumerate(paras):
            m = re.search(r'paraPrIDRef="(\d+)"', xml)
            key = rev.get(m.group(1)) if m else None
            if key is None:
                out.append(xml)
                continue
            align, left, indent, prev, nxt, line, keep = key
            page_break = 'pageBreak="1"' in xml[:300]
            is_empty = "<hp:t" not in xml and "<hp:tbl" not in xml and "<hp:pic" not in xml and "<hp:ctrl" not in xml
            if is_empty and not page_break:
                # 원래 빈 줄: 높이 = 글자 크기 × 줄간격. 위아래 간격까지 더해 하나의 빈 줄로 합친다
                cm = re.search(r'charPrIDRef="(\d+)"', xml)
                size = self.r.char_size.get(cm.group(1), self.p["body"]) if cm else self.p["body"]
                pending += prev + size * 100 * line / 100 + nxt
                continue
            gap = 0.0 if page_break else pending + prev
            if gap > 0 and out:
                out.append(spacer_xml(gap, True))
            pending = 0.0
            new = self.r.para(align, left, indent, 0, 0, std, keep)
            out.append(xml.replace(f'paraPrIDRef="{m.group(1)}"', f'paraPrIDRef="{new}"', 1))
            pending = nxt
        return out

    # ── 표(1×1 상자 포함) ──
    def _rows(self, grid, widths, heights, in_margin):
        """grid: [[cell or None]] — cell=dict(paras=[xml], bf=id, cs=1, rs=1, va='CENTER', header=False)"""
        rows = len(grid)
        cols = len(widths)
        heights = heights or [1800] * rows
        self.z += 1
        tid = random.randint(10 ** 9, 2 * 10 ** 9)
        trs = []
        for ri, row in enumerate(grid):
            tcs = []
            for ci, cell in enumerate(row):
                if cell is None:
                    continue
                cs, rs = cell.get("cs", 1), cell.get("rs", 1)
                w = sum(widths[ci:ci + cs])
                h = sum(heights[ri:ri + rs])
                body = "".join(cell["paras"]) or self.para_xml(self.r.para(align="CENTER", line=130), "")
                own = cell.get("margin")          # 이 칸만의 여백(좌·우·위·아래) — 없으면 표 여백을 따른다
                m = own or in_margin
                tcs.append(
                    f'<hp:tc name="" header="{1 if cell.get("header") else 0}" hasMargin="{1 if own else 0}" protect="0" '
                    f'editable="0" dirty="0" borderFillIDRef="{cell["bf"]}">'
                    f'<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="{cell.get("va", "CENTER")}" '
                    f'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
                    f'{body}</hp:subList><hp:cellAddr colAddr="{ci}" rowAddr="{ri}"/>'
                    f'<hp:cellSpan colSpan="{cs}" rowSpan="{rs}"/><hp:cellSz width="{w}" height="{h}"/>'
                    f'<hp:cellMargin left="{m[0]}" right="{m[1]}" top="{m[2]}" bottom="{m[3]}"/></hp:tc>')
            trs.append("<hp:tr>" + "".join(tcs) + "</hp:tr>")
        tw, th = sum(widths), sum(heights)
        return trs, tw, th, rows, cols, tid

    def _table_xml(self, grid, widths, heights=None, outer_bf=None, in_margin=(510, 510, 280, 280), out_tb=0):
        trs, tw, th, rows, cols, tid = self._rows(grid, widths, heights, in_margin)
        return (f'<hp:tbl id="{tid}" zOrder="{self.z}" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
               f'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="1" '
               f'rowCnt="{rows}" colCnt="{cols}" cellSpacing="0" borderFillIDRef="{outer_bf or self.r.plain_border}" noAdjust="0">'
               f'<hp:sz width="{tw}" widthRelTo="ABSOLUTE" height="{th}" heightRelTo="ABSOLUTE" protect="0"/>'
               f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
               f'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
               f'<hp:outMargin left="0" right="0" top="{out_tb}" bottom="{out_tb}"/>'
               f'<hp:inMargin left="{in_margin[0]}" right="{in_margin[1]}" top="{in_margin[2]}" bottom="{in_margin[3]}"/>'
               + "".join(trs) + "</hp:tbl>")

    def table(self, grid, widths, heights=None, outer_bf=None, in_margin=(510, 510, 280, 280), page_break=False,
              align="CENTER", prev=300, out_tb=0, keep_next=False, after=None):
        """after: 표 아래 간격. 표·상자·흐름도 다음 덩어리가 표 테두리에 붙어 보이지 않게 기본 6pt(0.4×본문)를 둔다.
        제목 띠·표지·보고전 머리처럼 다음 줄과 붙어야 하는 표는 after=0."""
        tbl = self._table_xml(grid, widths, heights, outer_bf, in_margin, out_tb)
        self.parent_text = None
        if after is None:
            after = 0.4 * self.p["body"] * 100
        pid = self.r.para(align=align, prev=prev, next=after, line=100, keep_next=keep_next)
        cid = self.r.char(F_BODY, 10)
        self.emit(self.para_xml(pid, f'<hp:run charPrIDRef="{cid}">{tbl}<hp:t/></hp:run>', page_break=page_break))

    def cell_para(self, segs, face, size, align="CENTER", bold=False, color=C_BLACK, line=160, left=0, indent=0,
                  small=None, prev=0):
        pid = self.r.para(align=align, left=left, indent=indent, line=line, prev=prev)
        return self.para_xml(pid, self.runs(segs, face, size, bold, color, small_size=small), empty_size=size)

    # ── 수준별 문단 ──
    # 기호 + 빈칸 한 개의 폭(그 기호 글자 크기 기준 em). 휴먼명조: 빈칸 0.5em, □○·→① 1em, 하이픈 0.33em
    MARK_EM = {"□": 1.5, "○": 1.5, "-": 0.83, "·": 1.5, "→": 1.5, "①": 1.5,
               "*": 0.9, "**": 1.45, "***": 2.0, "※": 1.35}
    # 기호 시작 위치(본문 글자 크기 기준 em). 사용자가 한글에서 맞춘 수정본에 맞춘 값 — ○는 여백에 거의 붙고,
    # -는 반 글자 남짓 들어가 ○의 글자 시작점 아래쯤에서 글이 시작한다. (예전 값은 이것의 2배였는데, 여백을 절반으로
    # 읽는 한글에서 이 자리로 보였고 사용자가 이 기호 자리를 받아들였다 — 둘째 줄 머리만 고쳤다.)
    MARK_START = {"□": 0, "○": 0.25, "-": 0.75, "·": 1.0, "→": 1.0, "①": 0.25,
                  "*": 0.8, "**": 0.8, "***": 0.8, "※": 0.25}

    def level_geom(self, kind):
        """기호 시작 위치와 둘째 줄부터의 글 시작 위치(HWPUNIT) — 내어쓰기로 줄 머리를 맞춘다."""
        body = self.p["body"] * 100
        note = kind in ("*", "**", "***", "※")
        size = (self.p["note"] if note else self.p["body"]) * 100
        start = self.MARK_START[kind] * body
        return start, start + self.MARK_EM[kind] * size

    LEVEL_PREV = {"□": 1.0, "○": 0.6, "-": 0.3, "·": 0.2, "*": 0.0, "**": 0.0, "***": 0.0, "※": 0.3, "→": 0.2, "①": 0.6}
    LEVEL_NAME = {"□": "계획서 □ 1수준", "○": "계획서 ○ 2수준", "-": "계획서 - 3수준", "·": "계획서 · 4수준",
                  "*": "계획서 * 주석", "**": "계획서 * 주석", "***": "계획서 * 주석", "※": "계획서 ※ 참고",
                  "→": "계획서 → 결과", "①": "계획서 ○ 2수준"}

    def level(self, kind, marker, text, in_box=False):
        s = self.p
        if s.get("page") and kind == "□":           # 보성군 보고전형: ☐ 큰 항목
            pid = self.r.para(prev=0.6 * s["body"] * 100, line=s["line"], keep_next=True,
                              left=0, indent=-(1.5 * s["h2"] * 100))
            sid = self.r.style("보고전 ☐ 큰 항목", pid, self.r.char(F_HEAD, s["h2"]))
            return (self.para_xml(pid, self.run("☐ ", F_HEAD, s["h2"]) + self.runs(parse_inline(text), F_HEAD, s["h2"]),
                                  style_id=sid), "☐ " + text)
        note = kind in ("*", "**", "***", "※")
        face = F_GOTHIC if note else F_BODY
        size = s["note"] if note else s["body"]
        start, textpos = self.level_geom(kind)
        if note and kind != "※" and self.parent_text is not None:
            # 항목 아래 각주(*) 줄은 그 항목의 글자 시작점 아래에 둔다 — 어느 항목의 풀이인지 줄 위치로 드러나게(사용자 수정본)
            start, textpos = self.parent_text, self.parent_text + (textpos - start)
        if not note:
            self.parent_text = textpos
        prev = 0 if in_box and kind == "□" else self.LEVEL_PREV[kind] * s["body"] * 100
        # 표·상자 바로 아래 각주·출처 줄: 띄움은 표의 아래 간격(after, 6pt)이 맡는다 — 여기서 더하면 표와 멀어진다
        pid = self.r.para(left=start, indent=-(textpos - start), prev=prev, line=s["line"] if not note else 140)
        segs = parse_inline(text)
        if not note:
            segs = shrink_parens(split_inline_note(segs), lead_label=kind in ("□", "○", "-", "①"))
        bold_all = kind == "→"
        mface = face
        if s.get("page") and kind == "○":           # 보성군 보고전형: ❍ 기호만 HY헤드라인M
            marker, mface = "❍", F_HEAD
        xml = self.run(marker + " ", mface, size, bold_all) + self.runs(
            segs, face, size, bold_all, small_size=None if note else s["paren"])
        sid = self.r.style(self.LEVEL_NAME[kind], pid, self.r.char(face, size))
        return self.para_xml(pid, xml, style_id=sid), marker + " " + text

    def plain(self, text, align="JUSTIFY", face=F_BODY, size=None, bold=False, prev=0, line=None, keep_next=False):
        size = size or self.p["body"]
        self.parent_text = None
        pid = self.r.para(align=align, prev=prev, line=line or self.p["line"], keep_next=keep_next)
        segs = parse_inline(text)
        return self.para_xml(pid, self.runs(segs, face, size, bold, small_size=None)), text

    # ── 제목류 ──
    def heading_roman(self, num, title):
        """Ⅰ. 대제목 — 위아래 2중선 + 연한 그라데이션 띠(국가 기본계획형)"""
        s = self.p
        P = self.pal
        bf = self.r.border(top=("DOUBLE_SLIM", 0.5, P["dark"]), bottom=("DOUBLE_SLIM", 0.5, P["dark"]),
                           grad=("#FFFFFF", P["grad"]))
        pid = self.r.para(align="LEFT", line=150, keep_next=True)
        xml = self.run(num, F_BODY, s["h1"] + 2, True) + self.run(". " + title, F_HEAD, s["h1"])
        self.table([[dict(paras=[self.para_xml(pid, xml)], bf=bf)]], [self.width], [3000],
                   prev=s["body"] * 100, in_margin=(600, 600, 300, 300), keep_next=True, after=0)
        self.preview.append(f"{num}. {title}")
        self.spacer(4, keep_next=True)
        self.just_heading = True

    def heading(self, level, label, title, in_box=False):
        s = self.p
        size = {2: s["h2"], 3: s["h3"], 4: s["h4"]}[level]
        prev = ({2: 1.3, 3: 1.0, 4: 0.8}[level] if not in_box else 0.3) * s["body"] * 100
        left = {2: 0, 3: 0, 4: 0.5 * s["body"] * 100}[level]
        pid = self.r.para(left=left, prev=prev, line=s["line"], keep_next=True)
        face = F_HEAD
        sid = self.r.style({2: "계획서 1. 중제목", 3: "계획서 가. 소제목", 4: "계획서 (1) 세부제목"}[level],
                           pid, self.r.char(face, size))
        segs = parse_inline(f"{label} {title}")
        self.emit(self.para_xml(pid, self.runs(segs, face, size), style_id=sid), f"{label} {title}")
        self.just_heading = True

    def bar(self, title):
        """## 소제목 띠 — 파란 위아래선 + 연한 바탕(❶ 과제 소제목)"""
        s = self.p
        P = self.pal
        bf = self.r.border(top=("SOLID", 0.4, P["bright"]), bottom=("SOLID", 0.4, P["bright"]), fill=P["light"])
        pid = self.r.para(align="JUSTIFY", line=140, keep_next=True)
        segs = parse_inline(title)
        self.table([[dict(paras=[self.para_xml(pid, self.runs(segs, F_BOX, s["body"]))], bf=bf)]],
                   [self.width], [2200], prev=1.0 * s["body"] * 100, in_margin=(400, 400, 200, 200), keep_next=True, after=0)
        self.preview.append(title)
        self.just_heading = True

    def label_bar(self, label, title, page_break=False):
        """[붙임 1 | 제목], [핵심과제1 | 제목] — 남색 꼬리표 + 밑줄 제목"""
        s = self.p
        bf_lab = self.r.border(fill=self.pal["dark"])
        bf_gap = self.r.border()
        bf_tit = self.r.border(bottom=("SOLID", 0.4, self.pal["dark"]))
        pc = self.r.para(align="CENTER", line=130)
        pl = self.r.para(align="LEFT", line=130)
        lab_w = max(6800, int(len(label) * s["h1"] * 100 * 0.95) + 1400)
        grid = [[dict(paras=[self.para_xml(pc, self.run(label, F_HEAD, s["h1"] - 1, color="#FFFFFF"))], bf=bf_lab),
                 dict(paras=[], bf=bf_gap),
                 dict(paras=[self.para_xml(pl, self.run(title, F_HEAD, s["h1"] - 1))], bf=bf_tit)]]
        self.table(grid, [lab_w, 800, self.width - lab_w - 800], [2800], page_break=page_break, prev=0,
                   in_margin=(300, 300, 200, 200), keep_next=True, after=0)
        self.preview.append(f"{label} {title}")
        self.spacer(8, keep_next=True)
        self.just_heading = True

    def conclusion(self, lines):
        """☞ 결론 상자 — 옅은 녹색 바탕 실선"""
        s = self.p
        bf = self.r.border(*([("SOLID", 0.12, "#000000")] * 4), fill=self.pal["light"])
        paras = []
        for ln in lines:
            body = ln.lstrip("☞> ").strip()
            pid = self.r.para(left=0, indent=-(1.5 * s["body"] * 100), line=140)
            mark = "☞ " if ln.startswith("☞") else "   "
            paras.append(self.para_xml(pid, self.run(mark, F_BOX, s["body"]) +
                                       self.runs(parse_inline(body), F_BOX, s["body"])))
            self.preview.append(ln)
        self.table([[dict(paras=paras, bf=bf)]], [self.width], [2400], prev=0.6 * s["body"] * 100,
                   in_margin=(600, 600, 400, 400))

    def box(self, kind, title, inner_lines):
        """[참고 제목] 점선 상자 / [핵심 제목] 남색 제목띠 상자"""
        s = self.p
        sub = Builder(self.r, "report", "gray")
        sub.p, sub.t, sub.z, sub.pal = s, self.t, self.z, self.pal
        sub.width = self.width - 1500
        sub.render_lines(inner_lines, in_box=True)
        self.z = sub.z
        inner = sub.out or [self.para_xml(self.r.para(), "")]
        self.preview.extend(sub.preview)
        if kind == "참고":
            bf = self.r.border(*([("DASH", 0.12, "#000000")] * 4))
            pid = self.r.para(align="CENTER", line=150, prev=0)
            head = self.para_xml(pid, self.run(f"【 {title} 】", F_BOX, s["body"], color=self.pal["ref"]))
            self.table([[dict(paras=[head] + inner, bf=bf, va="TOP")]], [self.width], [3000],
                       prev=0.6 * s["body"] * 100, in_margin=(700, 700, 400, 500))
        else:  # 핵심
            bf_h = self.r.border(fill=self.pal["deep"])
            bf_b = self.r.border(left=("SOLID", 0.12, "#A6A6A6"), right=("SOLID", 0.12, "#A6A6A6"),
                                 bottom=("SOLID", 0.12, "#A6A6A6"), fill=self.pal["light"])
            pid = self.r.para(align="CENTER", line=130)
            head = self.para_xml(pid, self.run(f"【{title}】", F_HEAD, s["body"] - 1, color="#FFFFFF"))
            self.table([[dict(paras=[head], bf=bf_h)], [dict(paras=inner, bf=bf_b, va="TOP")]],
                       [self.width], [1900, 2500], prev=0.6 * s["body"] * 100, in_margin=(600, 600, 250, 350))
        self.spacer(4)

    def doc_title(self, title, sub="", page_break=False):
        """본문 첫머리 문서 제목 — 가는 파란 띠 / HY헤드라인M 제목(장평 95·자간 -3) / 부제 / 굵은 그라데이션 띠.
        표지가 있어도 본문 첫 쪽에 제목을 다시 둔다(넘겨 보지 않고도 무슨 문서인지 보이게)."""
        def em(t):
            return sum(0.5 if c == " " else (0.55 if ord(c) < 128 else 1.0) for c in t)
        size = max(18, min(26, int(470 / (em(title) * 0.95))))       # 한 줄에 들어가게
        bf_top = self.r.border(fill=self.pal["mid"])
        bf_mid = self.r.border()
        bf_bot = self.r.border(grad=self.pal["band"], angle=0)
        thin = self.para_xml(self.r.para(line=50), "", empty_size=1)
        pc = self.r.para(align="CENTER", line=125)
        tc = self.r.char(F_HEAD, size, spacing=-3, ratio=95)
        mid = [self.para_xml(pc, f'<hp:run charPrIDRef="{tc}"><hp:t>{escape(title)}</hp:t></hp:run>')]
        if sub:
            mid.append(self.para_xml(pc, self.run(sub, F_HEAD, max(14, size - 9))))
        self.table([[dict(paras=[thin], bf=bf_top)], [dict(paras=mid, bf=bf_mid)], [dict(paras=[thin], bf=bf_bot)]],
                   [self.width], [180, 1300 * len(mid) + 900, 560], prev=0, in_margin=(0, 0, 150, 150),
                   page_break=page_break, after=0)
        self.preview.append(title)
        self.spacer(8)
        self.title = self.title or title

    def cover(self, title, sub, date, org):
        """표지 — 파란 띠 사이 제목, 날짜, 기관명(글자 사이 띄움)"""
        def blank(n, size=16):
            for _ in range(n):
                self.emit(self.para_xml(self.r.para(align="CENTER", line=160), "", empty_size=size))
        blank(6)
        bf_top = self.r.border(fill=self.pal["band"][0])
        bf_mid = self.r.border()
        bf_bot = self.r.border(grad=self.pal["band"])
        pc = self.r.para(align="CENTER", line=130)
        # 긴 제목은 띄어쓰기 자리에서 두 줄로 나눈다(낱말 중간에서 줄이 바뀌지 않게)
        lines = [title]
        if len(title) > 17 and " " in title:
            cut = min((i for i, ch in enumerate(title) if ch == " "), key=lambda i: abs(i - len(title) / 2))
            lines = [title[:cut], title[cut + 1:]]
        size = 30 if max(len(x) for x in lines) <= 15 else 26
        mid = [self.para_xml(pc, self.run(x, F_HEAD, size)) for x in lines]
        if sub:
            mid.append(self.para_xml(pc, self.run(sub, F_HEAD, 18)))
        self.table([[dict(paras=[], bf=bf_top)], [dict(paras=mid, bf=bf_mid)], [dict(paras=[], bf=bf_bot)]],
                   [self.width], [400, 4400 + 1300 * (len(mid) - 1), 900], prev=0, in_margin=(0, 0, 0, 0), after=0)
        self.preview.append(title)
        blank(3)
        if date:
            self.emit(self.para_xml(pc, self.run(date, F_HEAD, 22)), date)
        blank(7)
        if org:
            spaced = "   ".join(" ".join(w) for w in org.split())   # 글자 사이 한 칸, 낱말 사이 세 칸
            # 기관명이 길면(예: 전남광주통합특별시 보성군) 25pt로는 한 줄을 넘칠 수 있다 — 한 줄에 들도록 글자를 줄인다
            units = sum(0.5 if c == " " else 1 for c in spaced)
            width_pt = self.width / 100
            osize = max(18, min(25, int(0.85 * width_pt / units)))
            self.emit(self.para_xml(pc, self.run(spaced, F_HEAD, osize)), org)
        self.pending_break = True

    # ── 보성군 보고전 머리 ──
    def picture(self, path, width, height):
        """그림을 글자처럼 넣는 hp:pic (width·height는 HWPUNIT)"""
        data = Path(path).read_bytes()
        iid = f"image{len(self.images) + 1}"
        self.images.append((iid, f"BinData/{iid}.png", data))
        ow, oh = width * 5, height * 5          # 원본 크기(배율 0.2로 축소해 표시)
        self.z += 1
        return (f'<hp:pic id="{random.randint(10 ** 9, 2 * 10 ** 9)}" zOrder="{self.z}" numberingType="PICTURE" '
                f'textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" href="" groupLevel="0" '
                f'instid="{random.randint(10 ** 8, 10 ** 9)}" reverse="0"><hp:offset x="0" y="0"/>'
                f'<hp:orgSz width="{ow}" height="{oh}"/><hp:curSz width="{width}" height="{height}"/>'
                f'<hp:flip horizontal="0" vertical="0"/><hp:rotationInfo angle="0"/><hp:renderingInfo>'
                f'<hc:transMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/>'
                f'<hc:scaMatrix e1="{width / ow:.6f}" e2="0" e3="0" e4="0" e5="{height / oh:.6f}" e6="0"/>'
                f'<hc:rotMatrix e1="1" e2="0" e3="0" e4="0" e5="1" e6="0"/></hp:renderingInfo>'
                f'<hp:imgRect><hc:pt0 x="0" y="0"/><hc:pt1 x="{ow}" y="0"/><hc:pt2 x="{ow}" y="{oh}"/>'
                f'<hc:pt3 x="0" y="{oh}"/></hp:imgRect><hp:imgClip left="0" right="{ow}" top="0" bottom="{oh}"/>'
                f'<hp:inMargin left="0" right="0" top="0" bottom="0"/><hp:imgDim dimwidth="{ow}" dimheight="{oh}"/>'
                f'<hc:img binaryItemIDRef="{iid}" bright="0" contrast="0" effect="REAL_PIC" alpha="0"/><hp:effects/>'
                f'<hp:sz width="{width}" widthRelTo="ABSOLUTE" height="{height}" heightRelTo="ABSOLUTE" protect="0"/>'
                f'<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
                f'vertRelTo="PARA" horzRelTo="PARA" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
                f'<hp:outMargin left="0" right="0" top="0" bottom="0"/><hp:shapeComment>녹차수도 보성 로고</hp:shapeComment></hp:pic>')

    def bosung_head(self, arg):
        """@보성머리 인구정책과 | 2026. 12. 3.(목) | 인구정책팀장 | 홍길동(5971) | 주무관 | 홍길순(5973)
        왼쪽 '녹차수도 보성' 로고 + 오른쪽 부서·날짜·보고자 칸(HY울릉도M 12, 점선 안쪽선, 부서 칸 민트색)"""
        f = [x.strip() for x in arg.split("|")]
        f += [""] * (2 - len(f) % 2 if len(f) % 2 else 0)
        rows = [f[i:i + 2] for i in range(0, len(f), 2)]
        n = len(rows)
        sol, dot = ("SOLID", 0.12, "#000000"), ("DOT", 0.12, "#000000")
        F_INFO = "HY울릉도M"
        pd_ = self.r.para(align="DISTRIBUTE", line=110)
        pc = self.r.para(align="CENTER", line=110)
        grid = []
        for i, (k, v) in enumerate(rows):
            top = sol if i == 0 else (dot if i == 1 else None)
            bot = sol if i == n - 1 else (dot if i == 0 else None)
            bk = self.r.border(sol, dot if i == 0 else None, top, bot, fill=self.pal["head_key"] if i == 0 else None)
            bv = self.r.border(dot if i == 0 else None, sol, top, bot)
            kc = self.r.char(F_INFO, 12, spacing=-10)
            vc = self.r.char(F_INFO, 12, spacing=-11)
            grid.append([dict(paras=[self.para_xml(pd_, f'<hp:run charPrIDRef="{kc}"><hp:t>{escape(k)}</hp:t></hp:run>')], bf=bk),
                         dict(paras=[self.para_xml(pc, f'<hp:run charPrIDRef="{vc}"><hp:t>{escape(v)}</hp:t></hp:run>')], bf=bv)])
        # 원본 6973+9804보다 넓게 잡고 칸 여백을 줄여, 날짜·직위가 두 줄로 꺾이지 않게 한다
        info = self._table_xml(grid, [7600, 11400], [1650] * n, in_margin=(140, 140, 60, 60))
        logo = self.picture(LOGO, 9028, 3638) if LOGO.exists() else ""
        none = self.r.border()
        pl = self.r.para(align="LEFT", line=100)
        pr = self.r.para(align="RIGHT", line=100)
        cid = self.r.char(F_BODY, 10)
        outer = [[dict(paras=[self.para_xml(pl, f'<hp:run charPrIDRef="{cid}">{logo}<hp:t/></hp:run>')], bf=none, va="CENTER",
                       margin=(0, 0, 0, 0)),                     # 로고 칸은 제 여백 0으로 못박는다
                  # 오른쪽 칸 여백 1mm(좌우상하) — 0이면 안쪽 정보 표가 칸 가장자리에 붙어 선이 겹쳐 보인다(사용자 지적)
                  dict(paras=[self.para_xml(pr, f'<hp:run charPrIDRef="{cid}">{info}<hp:t/></hp:run>')], bf=none, va="CENTER",
                       margin=(MM1, MM1, MM1, MM1))]]
        half = self.width // 2
        # 표 전체의 '모든 셀의 안 여백'도 1mm — 한글이 칸 여백 대신 표 여백을 보여 주거나 따르더라도 오른쪽 칸은 1mm가 된다
        self.table(outer, [half, self.width - half], [5100], prev=0, in_margin=(MM1, MM1, MM1, MM1), after=0)
        self.preview.append(" ".join(f))

    def report_title(self, title):
        """@보고전제목 — HY헤드라인M 24(장평 85·자간 -10) 가운데 + 연두→녹색 그라데이션 띠"""
        pid = self.r.para(align="CENTER", prev=500, line=130)
        cid = self.r.char(F_HEAD, 24, spacing=-10, ratio=85)
        self.emit(self.para_xml(pid, f'<hp:run charPrIDRef="{cid}"><hp:t>{escape(title)}</hp:t></hp:run>'), title)
        bf = self.r.border(grad=self.pal["title_bar"], angle=90)
        thin = self.para_xml(self.r.para(line=50), "", empty_size=1)     # 1pt 빈 문단 — 칸이 글자 높이로 커지지 않게
        self.table([[dict(paras=[thin], bf=bf)]], [self.width], [400], prev=100, in_margin=(0, 0, 0, 0), after=0)
        self.title = self.title or title

    def summary(self, lines):
        """[요약] … [/요약] — 보고 요지 상자: 0.4mm 테두리, 옅은 미색 바탕, HY헤드라인M 14 가운데"""
        bf = self.r.border(*([("SOLID", 0.4, "#000000")] * 4), fill=self.pal["summary"])
        pid = self.r.para(align="CENTER", line=135)
        paras = [self.para_xml(pid, self.runs(parse_inline(x.strip()), F_HEAD, self.p["body"] - 1))
                 for x in lines if x.strip()]
        self.table([[dict(paras=paras, bf=bf)]], [self.width], [4800], prev=0.8 * self.p["body"] * 100,
                   in_margin=(700, 700, 450, 450))
        self.preview.extend(x.strip() for x in lines if x.strip())

    def flow(self, arg):
        """@흐름 신청 → 자격 확인 → 결정 → 지급 — 절차도(한글 표로 그려 바로 고칠 수 있음)"""
        s = self.p
        steps = [x.strip() for x in re.split(r"\s*(?:→|->|▶)\s*", arg) if x.strip()]
        n = len(steps)
        arrow_w = 1300
        box_w = (self.width - arrow_w * (n - 1)) // n
        bf_box = self.r.border(*([("SOLID", 0.4, self.pal["dark"])] * 4), fill=self.pal["pale"])
        bf_arr = self.r.border()
        row, widths = [], []
        for k, st in enumerate(steps):
            paras = []
            for j, piece in enumerate(st.split("<br>")):
                paras.append(self.cell_para(parse_inline(piece.strip()), F_GOTHIC,
                                            s["table"] + (1 if j == 0 else -1), "CENTER", bold=(j == 0)))
            row.append(dict(paras=paras, bf=bf_box))
            widths.append(box_w)
            if k < n - 1:
                row.append(dict(paras=[self.cell_para([("▶", {})], F_GOTHIC, s["table"], "CENTER", color=self.pal["dark"])],
                                bf=bf_arr))
                widths.append(arrow_w)
        widths[-1] += self.width - sum(widths)
        self.table([row], widths, [2600], prev=0.5 * s["body"] * 100, in_margin=(150, 150, 250, 250))
        self.preview.append(" → ".join(steps))

    def _col_widths(self, span, ncol, nrow, dlen):
        """칸 너비: 짧은 칸은 한 줄에 들 만큼 먼저 주고, 남는 너비를 긴 칸에 준다.
        예전엔 글자 수 비례라 긴 칸 옆의 짧은 칸('실무 작업반')이 두 줄로 꺾였다(사용자 지적). 병합 칸은 재지 않는다."""
        unit = self.p["table"] * 50                     # dlen 1 = 한글 반 글자
        pad = 800 + 400                                 # 칸 좌우 여백 + 굵은 머리글·글꼴 차이 여유
        natural = []
        for c in range(ncol):
            longest = 0
            for r in range(nrow):
                cell = span[r][c]
                if cell and cell["cs"] == 1:
                    longest = max(longest, max((dlen(x) for x in cell["text"].split("<br>")), default=0))
            natural.append(max(longest, 4) * unit * (1.08 if longest else 1) + pad)
        total = self.width
        widths = [0] * ncol
        left = sorted(range(ncol), key=lambda c: natural[c])
        remain = total
        while left:
            share = remain / len(left)
            c = left[0]
            if natural[c] <= share:
                widths[c] = natural[c]
                remain -= natural[c]
                left.pop(0)
            else:                                       # 나머지는 모두 길다 — 고르게 나눠 그 칸 안에서 줄을 바꾼다
                for c in left:
                    widths[c] = share
                remain = 0
                left = []
        if remain > 0:                                  # 다 들어가면 남는 너비를 비례로 나눠 표를 본문 폭에 맞춘다
            tot = sum(widths)
            widths = [w + remain * w / tot for w in widths]
        widths = [int(w) for w in widths]
        widths[-1] += total - sum(widths)
        return widths

    def data_table(self, rows, caption=None, unit=None):
        s = self.p
        t = self.t
        # 구분선 행(|---|) 제거, 칸 나누기
        cells = []
        for r in rows:
            parts = [c.strip() for c in r.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in parts if c):
                continue
            cells.append(parts)
        ncol = max(len(r) for r in cells)
        cells = [r + [""] * (ncol - len(r)) for r in cells]
        nrow = len(cells)
        # 칸 너비: 글자 길이 비례(한글 2, 그 외 1), 최소·최대 제한
        def dlen(x):
            x = re.sub(r"\*\*|\{\{|\}\}|__|<br>", "", x)
            return sum(2 if ord(ch) > 127 else 1 for ch in x)
        # 병합: '<' 왼쪽과 합침, '^' 위와 합침
        span = [[None] * ncol for _ in range(nrow)]
        owner = {}
        for r in range(nrow):
            for c in range(ncol):
                v = cells[r][c]
                if v == "<" and c > 0:
                    o = owner[(r, c - 1)]
                    span[o[0]][o[1]]["cs"] = c - o[1] + 1
                    owner[(r, c)] = o
                elif v == "^" and r > 0:
                    o = owner[(r - 1, c)]
                    span[o[0]][o[1]]["rs"] = r - o[0] + 1
                    owner[(r, c)] = o
                else:
                    span[r][c] = {"cs": 1, "rs": 1, "text": v}
                    owner[(r, c)] = (r, c)
        widths = self._col_widths(span, ncol, nrow, dlen)

        def long_piece(x):
            return dlen(x) > 24 or x.startswith(("-", "·", "○", "※", "*"))
        # 한 열 안에서 정렬을 섞지 않는다 — 긴 글이 하나라도 있는 열은 본문 칸을 모두 양쪽 정렬(짧은 칸만 가운데로 튀지 않게)
        text_col = [any(span[r][c] and span[r][c]["cs"] == 1 and
                        any(long_piece(x.strip()) for x in span[r][c]["text"].split("<br>"))
                        for r in range(1, nrow)) for c in range(ncol)]
        line = ("SOLID", 0.12, t["line"])
        thick = ("SOLID", 0.4, "#000000") if (t["open_sides"] or t.get("outer")) else ("SOLID", 0.12, t["line"])
        tfont = t.get("font", F_GOTHIC)
        grid = []
        for r in range(nrow):
            row = []
            for c in range(ncol):
                cell = span[r][c]
                if cell is None:
                    row.append(None)
                    continue
                header = r == 0
                last_r = r + cell["rs"] - 1 == nrow - 1
                last_c = c + cell["cs"] - 1 == ncol - 1
                left = None if (c == 0 and t["open_sides"]) else (thick if (c == 0 and t.get("outer")) else line)
                right = None if (last_c and t["open_sides"]) else (thick if (last_c and t.get("outer")) else line)
                top = thick if r == 0 else line
                if header and t["double"]:
                    bottom = ("DOUBLE_SLIM", 0.5, "#000000")
                elif last_r:
                    bottom = thick
                else:
                    bottom = line
                fill = t["head_fill"] if header else (t["first_col"] if (c == 0 and t["first_col"]) else None)
                bf = self.r.border(left, right, top, bottom, fill=fill)
                paras = []
                for piece in cell["text"].split("<br>"):
                    piece = piece.strip()
                    long_txt = long_piece(piece) or (cell["cs"] == 1 and text_col[c])
                    align = "CENTER" if header or not long_txt else "JUSTIFY"
                    color = t["head_color"] if header else C_BLACK
                    hang = 0
                    m = re.match(r"^([-·○※*]+)\s", piece)
                    if m and not header:
                        hang = (len(m.group(1)) + 1) * s["table"] * 60
                    paras.append(self.cell_para(parse_inline(piece), tfont, s["table"], align,
                                                bold=(header and t.get("head_bold", True)) or (c == 0 and t["first_col"] is not None),
                                                color=color, indent=-hang))
                row.append(dict(paras=paras, bf=bf, cs=cell["cs"], rs=cell["rs"], header=header))
            grid.append(row)
        if caption:
            pid = self.r.para(align="CENTER", prev=0.5 * s["body"] * 100, line=130, keep_next=True)
            self.emit(self.para_xml(pid, self.runs(parse_inline(caption), F_GOTHIC, s["caption"] + 1, True)), caption)
        if unit:
            pid = self.r.para(align="RIGHT", line=120, keep_next=True)
            self.emit(self.para_xml(pid, self.run(unit, F_GOTHIC, s["caption"])), unit)
        # 원문 실측: 표 칸 줄간격 160%가 가장 많고(국가 기본계획 670곳), 행 높이는 27pt 안팎
        heights = [2400] * nrow
        self.table(grid, widths, heights, prev=200 if (caption or unit) else 0.5 * s["body"] * 100,
                   in_margin=(400, 400, 141, 141))
        self.preview.append(" | ".join(cells[0]))

    # ── 한 줄씩 해석 ──
    LEVEL_RE = [
        (re.compile(r"^□\s*(.*)$"), "□", "□"),
        (re.compile(r"^[○ㅇ◦]\s+(.*)$"), "○", None),
        (re.compile(r"^-\s+(.*)$"), "-", "-"),
        (re.compile(r"^[·ㆍ∙]\s*(.*)$"), "·", "·"),
        (re.compile(r"^(\*{1,3})\s+(.*)$"), "*", None),
        (re.compile(r"^※\s*(.*)$"), "※", "※"),
        (re.compile(r"^([→⇒])\s*(.*)$"), "→", None),
        (re.compile(r"^([①-⑳❶-❿➊-➓])\s*(.*)$"), "①", None),
    ]

    def render_lines(self, lines, in_box=False):
        i = 0
        self.pending_break = getattr(self, "pending_break", False)
        while i < len(lines):
            raw = lines[i].rstrip("\n")
            line = raw.strip()
            i += 1
            if not line or line.startswith("%%"):
                continue
            pb = self.pending_break
            lead = self.just_heading        # 이 줄이 제목 바로 아래 머리 문장인가
            self.just_heading = False
            # 지시어
            if line.startswith("@"):
                cmd, _, arg = line[1:].partition(" ")
                arg = arg.strip()
                if pb and cmd in ("흐름", "빈줄", "기관"):
                    self.emit(self.para_xml(self.r.para(line=100), "", page_break=True, empty_size=4))
                    self.pending_break = pb = False
                if cmd == "표지":
                    p = [x.strip() for x in arg.split("|")] + ["", "", "", ""]
                    self.title = self.title or p[0]
                    self.cover(p[0], p[1], p[2], p[3])
                    # 본문 첫 쪽 맨 위에 문서 제목을 저절로 — 원고에 @문서제목 이 따로 있으면 그것을 쓴다
                    if not any(l.strip().startswith("@문서제목") for l in lines):
                        self.auto_title = (p[0], p[1])
                    continue
                if cmd == "문서제목":
                    t, _, sub = arg.partition("|")
                    self.doc_title(t.strip(), sub.strip(), page_break=pb)
                    self.pending_break = False
                    continue
                if cmd == "제목":
                    self.title = self.title or arg
                    pid = self.r.para(align="CENTER", prev=600, next=600, line=150)
                    self.emit(self.para_xml(pid, self.run(arg, F_HEAD, self.p["h1"] + 3), page_break=pb), arg)
                elif cmd == "부제":
                    pid = self.r.para(align="CENTER", line=150, next=400)
                    self.emit(self.para_xml(pid, self.run(arg, F_HEAD, self.p["h2"]), page_break=pb), arg)
                elif cmd in ("오른쪽", "가운데", "왼쪽"):
                    al = {"오른쪽": "RIGHT", "가운데": "CENTER", "왼쪽": "LEFT"}[cmd]
                    x, t = self.plain(arg, align=al)
                    self.emit(x if not pb else x.replace('pageBreak="0"', 'pageBreak="1"', 1), t)
                elif cmd == "기관":
                    pid = self.r.para(align="RIGHT", line=160)
                    self.emit(self.para_xml(pid, self.run(arg, F_BODY, self.p["body"] + 1, True)), arg)
                elif cmd == "쪽나눔":
                    self.pending_break = True
                    continue
                elif cmd == "보성머리":
                    self.bosung_head(arg)
                elif cmd == "보고전제목":
                    self.report_title(arg)
                elif cmd == "흐름":
                    self.flow(arg)
                elif cmd == "빈줄":
                    self.spacer(int(arg or 8))
                elif cmd in ("붙임", "참고", "라벨"):
                    lab, _, tit = arg.partition("|")
                    label = (cmd + " " + lab.strip()) if cmd != "라벨" else lab.strip()
                    self.label_bar(label.strip(), tit.strip(), page_break=(cmd != "라벨") or pb)
                    self.pending_break = False
                    continue
                self.pending_break = False
                continue
            if pb:
                self.pending_break = False
                if getattr(self, "auto_title", None):
                    # 표지 다음 쪽: 문서 제목 블록이 새 쪽을 연다
                    self.doc_title(*self.auto_title, page_break=True)
                    self.auto_title = None
                else:
                    # 다음 요소 앞에 쪽 나눔: 빈 문단으로 처리(한글에서 Delete로 지울 수 있음)
                    pid = self.r.para(line=100)
                    self.emit(self.para_xml(pid, "", page_break=True, empty_size=4))
            if line == "[요약]":
                inner = []
                while i < len(lines) and lines[i].strip() != "[/요약]":
                    inner.append(lines[i])
                    i += 1
                i += 1
                self.summary(inner)
                continue
            # 상자
            m = re.match(r"^\[(참고|핵심)\s+(.+?)\]$", line)
            if m:
                inner = []
                while i < len(lines) and not re.match(r"^\[/(참고|핵심)\]", lines[i].strip()):
                    inner.append(lines[i])
                    i += 1
                i += 1
                self.box(m.group(1), m.group(2), inner)
                continue
            if line.startswith("☞"):
                grp = [line]
                while i < len(lines) and lines[i].strip().startswith(">"):
                    grp.append(lines[i].strip())
                    i += 1
                self.conclusion(grp)
                continue
            # 표
            if line.startswith("|"):
                rows = [line]
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i].strip())
                    i += 1
                self.data_table(rows)
                continue
            m = re.match(r"^<\s*(.+?)\s*>$", line)
            if m and i < len(lines):
                # 표 제목: 바로 다음(단위 줄 허용)에 표가 오면 함께 처리
                unit = None
                j = i
                if lines[j].strip().startswith("(단위"):
                    unit = lines[j].strip()
                    j += 1
                if j < len(lines) and lines[j].strip().startswith("|"):
                    rows = []
                    while j < len(lines) and lines[j].strip().startswith("|"):
                        rows.append(lines[j].strip())
                        j += 1
                    i = j
                    self.data_table(rows, caption=f"< {m.group(1)} >", unit=unit)
                    continue
            if line.startswith("(단위") and i < len(lines) and lines[i].strip().startswith("|"):
                rows = []
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(lines[i].strip())
                    i += 1
                self.data_table(rows, unit=line)
                continue
            # 제목
            m = re.match(r"^([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\.\s*(.+)$", line)
            if m:
                self.heading_roman(m.group(1), m.group(2))
                continue
            if line.startswith("## "):
                self.bar(line[3:].strip())
                continue
            m = re.match(r"^(\d{1,2}\.)\s+(.+)$", line)
            if m:
                self.heading(2, m.group(1), m.group(2), in_box)
                continue
            m = re.match(r"^([가-하]\.)\s+(.+)$", line)
            if m:
                self.heading(3, m.group(1), m.group(2), in_box)
                continue
            m = re.match(r"^(\(\d{1,2}\))\s+(.+)$", line)
            if m:
                self.heading(4, m.group(1), m.group(2), in_box)
                continue
            # 수준별 개조식
            done = False
            for rx, kind, mk in self.LEVEL_RE:
                m = rx.match(line)
                if not m:
                    continue
                if kind == "*":
                    stars, text = m.group(1), m.group(2)
                    x, t = self.level(stars, stars, text, in_box)
                    self.keep_prev()
                elif kind in ("→", "①"):
                    x, t = self.level(kind, m.group(1), m.group(2), in_box)
                elif kind == "○":
                    x, t = self.level("○", "○", m.group(1), in_box)
                else:
                    x, t = self.level(kind, mk, m.group(1), in_box)
                self.emit(x, t)
                done = True
                break
            if done:
                continue
            x, t = self.plain(line, prev=0.3 * self.p["body"] * 100, keep_next=lead)
            self.emit(x, t)


def section_xml(body_paras, reg, page=None):
    pg = dict(top=MARGIN_TB, bottom=MARGIN_TB, header=HEAD_FOOT, footer=HEAD_FOOT)
    pg.update(page or {})
    """구역 설정(용지·여백·쪽 번호)을 첫 문단에 넣어 section0.xml 생성"""
    sec = (f'<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" tabStopVal="4000" '
           f'tabStopUnit="HWPUNIT" outlineShapeIDRef="1" memoShapeIDRef="0" textVerticalWidthHead="0" masterPageCnt="0">'
           f'<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>'
           f'<hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
           f'<hp:visibility hideFirstHeader="0" hideFirstFooter="0" hideFirstMasterPage="0" border="SHOW_ALL" '
           f'fill="SHOW_ALL" hideFirstPageNum="0" hideFirstEmptyLine="0" showLineNumber="0"/>'
           f'<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
           f'<hp:pagePr landscape="WIDELY" width="{PAGE_W}" height="{PAGE_H}" gutterType="LEFT_ONLY">'
           f'<hp:margin header="{pg['header']}" footer="{pg['footer']}" gutter="0" left="{MARGIN_LR}" right="{MARGIN_LR}" '
           f'top="{pg['top']}" bottom="{pg['bottom']}"/></hp:pagePr>'
           f'<hp:footNotePr><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
           f'<hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>'
           f'<hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/>'
           f'<hp:numbering type="CONTINUOUS" newNum="1"/><hp:placement place="EACH_COLUMN" beneathText="0"/></hp:footNotePr>'
           f'<hp:endNotePr><hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
           f'<hp:noteLine length="14692344" type="SOLID" width="0.12 mm" color="#000000"/>'
           f'<hp:noteSpacing betweenNotes="0" belowLine="567" aboveLine="850"/>'
           f'<hp:numbering type="CONTINUOUS" newNum="1"/><hp:placement place="END_OF_DOCUMENT" beneathText="0"/></hp:endNotePr>'
           + "".join(
               f'<hp:pageBorderFill type="{t}" borderFillIDRef="1" textBorder="PAPER" headerInside="0" footerInside="0" '
               f'fillArea="PAPER"><hp:offset left="1417" right="1417" top="1417" bottom="1417"/></hp:pageBorderFill>'
               for t in ("BOTH", "EVEN", "ODD"))
           + '</hp:secPr>')
    cid = reg.char(F_BODY, 10)
    ctrl = (f'<hp:run charPrIDRef="{cid}">{sec}<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" '
            f'sameSz="1" sameGap="0"/></hp:ctrl></hp:run>'
            f'<hp:run charPrIDRef="{cid}"><hp:ctrl><hp:pageNum pos="BOTTOM_CENTER" formatType="DIGIT" sideChar="-"/>'
            f'</hp:ctrl></hp:run>')
    first = body_paras[0] if body_paras else '<hp:p id="0" paraPrIDRef="0" styleIDRef="0" pageBreak="0" columnBreak="0" merged="0"></hp:p>'
    # 첫 문단의 맨 앞에 구역·쪽번호 제어를 끼워 넣는다
    k = first.index(">") + 1
    first = first[:k] + ctrl + first[k:]
    first = first.replace('id="2147483648"', 'id="0"', 1)
    ns = ('xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
          'xmlns:hp10="http://www.hancom.co.kr/hwpml/2016/paragraph" xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
          'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
          'xmlns:hhs="http://www.hancom.co.kr/hwpml/2011/history" xmlns:hm="http://www.hancom.co.kr/hwpml/2011/master-page" '
          'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf" xmlns:dc="http://purl.org/dc/elements/1.1/" '
          'xmlns:opf="http://www.idpf.org/2007/opf/" xmlns:ooxmlchart="http://www.hancom.co.kr/hwpml/2016/ooxmlchart" '
          'xmlns:hwpunitchar="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar" xmlns:epub="http://www.idpf.org/2007/ops" '
          'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
            f'<hs:sec {ns}>' + first + "".join(body_paras[1:]) + "</hs:sec>")


MM1 = 283  # 1mm(HWPUNIT)


def build(src_text, out_path, preset="report", theme="navy", color=None):
    with zipfile.ZipFile(SKELETON) as z:
        files = {n: z.read(n) for n in z.namelist()}
    reg = Registry(files["Contents/header.xml"].decode("utf-8"))
    # 색을 고르지 않으면: 보성 보고전은 녹색(보고전 녹색 띠에 맞춤), 그 밖은 파랑
    b = Builder(reg, preset, theme, color or ("녹색" if preset == "bosung" else "파랑"))
    b.render_lines(src_text.splitlines())
    b.out = b.normalize_spacing(b.out)
    files["Contents/section0.xml"] = section_xml(b.out, reg, PRESETS[preset].get("page")).encode("utf-8")
    for iid, name, data in b.images:
        files[name] = data
    files["Contents/header.xml"] = reg.render().encode("utf-8")
    hpf = files["Contents/content.hpf"].decode("utf-8")
    hpf = re.sub(r"<opf:title/>|<opf:title>.*?</opf:title>", f"<opf:title>{escape(b.title)}</opf:title>", hpf)
    hpf = hpf.replace("synthetic-fixture-author", "")
    items = "".join(f'<opf:item id="{iid}" href="{name}" media-type="image/png" isEmbeded="1"/>'
                    for iid, name, _ in b.images)
    hpf = hpf.replace("</opf:manifest>", items + "</opf:manifest>", 1)
    files["Contents/content.hpf"] = hpf.encode("utf-8")
    files["Preview/PrvText.txt"] = "\r\n".join(b.preview).encode("utf-8")
    order = ["mimetype"] + [n for n in files if n != "mimetype"]
    with zipfile.ZipFile(out_path, "w") as z:
        for n in order:
            ct = zipfile.ZIP_STORED if n in ("mimetype",) or n.endswith(".png") else zipfile.ZIP_DEFLATED
            z.writestr(zipfile.ZipInfo(n, date_time=(2026, 1, 1, 0, 0, 0)), files[n], compress_type=ct)
    return len(b.out)


def main():
    ap = argparse.ArgumentParser(description="간이 마크업 → 공문서 계획서 서식 hwpx")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--preset", default="report", choices=PRESETS)
    ap.add_argument("--table", default="navy", choices=TABLE_THEMES)
    ap.add_argument("--logo", help="보고전 머리 왼쪽에 넣을 로고 그림(png)")
    ap.add_argument("--color", choices=list(PALETTES) + list(COLOR_ALIASES),
                    help="문서 색 한 벌: 파랑(기본)·녹색·주황·흑백 — 띠·상자·표 머리·강조 글자가 모두 이 한 벌에서 나온다")
    ap.add_argument("--no-lint", action="store_true", help="원고 점검을 건너뛴다")
    a = ap.parse_args()
    if a.logo:
        global LOGO
        LOGO = Path(a.logo)
    n = build(Path(a.src).read_text(encoding="utf-8"), a.out, a.preset, a.table, a.color)
    print(f"완료: {a.out} (문단 {n}개, 서식 {a.preset}, 표 {a.table}, 색 {a.color or '기본'})")
    if not a.no_lint:
        from lint_manuscript import report       # 너저분해질 곳을 함께 알린다(고치지는 않는다)
        report(Path(a.src).read_text(encoding="utf-8"), a.preset)


if __name__ == "__main__":
    sys.exit(main())
