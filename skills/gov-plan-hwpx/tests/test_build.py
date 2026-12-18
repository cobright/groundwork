"""생성기 시험 — python3 tests/test_build.py
대제목 → 빈 줄 → 머리 문장 → 소제목 띠가 '다음 문단과 함께'로 이어져야 제목이 쪽 끝에 홀로 남지 않는다."""
import re
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from build_hwpx import build  # noqa: E402

SRC = "Ⅲ. 의사결정 틀\n시설별 관리 방향 결정\n## ❶ 공통 진단 지표\n○ 첫 항목\n○ 둘째 항목\n"


def keep_flags(path):
    z = zipfile.ZipFile(path)
    head = z.read("Contents/header.xml").decode()
    keep = {m.group(1): m.group(2) == "1" for m in
            re.finditer(r'<hh:paraPr id="(\d+)".*?keepWithNext="(\d)"', head)}
    sec = z.read("Contents/section0.xml").decode()
    # 맨 바깥 문단만(표 안 문단 제외): 표를 걷어 낸 뒤 문단 순서대로
    flat = re.sub(r"<hp:tbl .*?</hp:tbl>", "[표]", sec, flags=re.S)
    out = []
    for m in re.finditer(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>(.*?)</hp:p>', flat, flags=re.S):
        text = "".join(re.findall(r"<hp:t>(.*?)</hp:t>", m.group(2))) or ("[표]" if "[표]" in m.group(2) else "")
        out.append((text, keep[m.group(1)]))
    return out


def test_heading_lead_chain():
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "t.hwpx"
        build(SRC, out)
        paras = keep_flags(out)
    # [대제목 띠] [빈 줄] [머리 문장] [소제목 띠] 는 모두 다음과 함께, 첫 항목은 묶지 않는다
    lead = [i for i, (t, _) in enumerate(paras) if t.startswith("시설별")][0]
    assert all(k for _, k in paras[:lead + 2]), paras[:lead + 3]
    first_item = [i for i, (t, _) in enumerate(paras) if "첫 항목" in t][0]
    assert not paras[first_item][1], "본문 항목까지 묶으면 한글에서 쪽 잇기가 막힌다"




def test_note_line_sticks_to_its_item():
    src = "○ 첫 항목 시범 진단[*]\n* 대상: 행복마루 2곳\n○ 다음 항목\n| 가 | 나 |\n| 1 | 2[*] |\n* 표 칸 풀이\n"
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "t.hwpx"
        build(src, out)
        paras = keep_flags(out)
    flags = {t: k for t, k in paras}
    assert flags["○ 첫 항목 시범 진단*"], paras      # 풀이 줄과 함께
    assert flags["[표]"], paras                     # 표도 아래 풀이와 함께
    assert not flags["○ 다음 항목"], paras           # 풀이가 없는 항목은 묶지 않는다


def test_cover_brings_title_to_first_body_page():
    """표지가 있으면 본문 첫 쪽 맨 위에 문서 제목(장평 95)이 저절로 들어간다. @문서제목 을 쓰면 그것만."""
    def sec(src):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "t.hwpx"
            build(src, out)
            return zipfile.ZipFile(out).read("Contents/section0.xml").decode()
    auto = sec("@표지 공공시설 정책지원 플랫폼 구축 계획(안) | - 부제 - | 2026. 12. | 보성군\n@쪽나눔\nⅠ. 문제 정의\n○ 내용\n")
    body = auto[auto.index('pageBreak="1"'):]
    assert "<hp:t>공공시설 정책지원 플랫폼 구축 계획(안)</hp:t>" in body          # 새 쪽 맨 앞에 한 줄 제목
    assert body.index("공공시설 정책지원") < body.index("문제 정의")
    manual = sec("@표지 가 | | | \n@쪽나눔\n@문서제목 다른 제목\nⅠ. 개요\n○ 내용\n")
    assert "<hp:t>다른 제목</hp:t>" in manual and manual.count("<hp:t>가</hp:t>") == 1


def test_note_under_table_has_gap():
    """표 바로 아래 '* 출처' 줄은 표에 붙지 않게 위 간격을 둔다(사용자 지적). 항목 아래 각주는 붙인다."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "t.hwpx"
        build("| 가 | 나 |\n| 1 | 2 |\n* 출처: 예산서\n○ 항목[*]\n* 풀이\n", out)
        z = zipfile.ZipFile(out)
        head, sec = z.read("Contents/header.xml").decode(), z.read("Contents/section0.xml").decode()
    prev = {m.group(1): int(m.group(2)) for m in
            re.finditer(r'<hh:paraPr id="(\d+)".*?<hc:prev value="(-?\d+)"', head)}
    flat = re.sub(r"<hp:tbl .*?</hp:tbl>", "", sec, flags=re.S)
    def gap(text):
        for m in re.finditer(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>(.*?)</hp:p>', flat, flags=re.S):
            if text in "".join(re.findall(r"<hp:t>(.*?)</hp:t>", m.group(2))):
                return prev[m.group(1)]
    nxt = {m.group(1): int(m.group(2)) for m in
           re.finditer(r'<hh:paraPr id="(\d+)".*?<hc:next value="(-?\d+)"', head)}
    host = re.search(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>(?:(?!<hp:p ).)*?<hp:tbl ', sec, re.S).group(1)
    assert gap("출처: 예산서") + nxt[host] >= 300     # 띄움은 표 아래 간격이 맡는다
    assert gap("풀이") == 0


def test_blocks_breathe_after_tables():
    """표·흐름도 다음 덩어리(소제목 띠·표 제목·항목)는 6pt 이상 띄우고, 제목 띠는 다음 줄에 붙인다(사용자 지적: 상하 간격이 촘촘)."""
    src = "Ⅰ. 실행\n## ❶ 역할\n< 표 제목 >\n| 가 | 나 |\n| 1 | 2 |\n< 둘째 표 >\n| 가 | 나 |\n| 1 | 2 |\n## ❷ 단계\n@흐름 가 → 나\n○ 항목\n"
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "t.hwpx"
        build(src, out)
        z = zipfile.ZipFile(out)
        head, sec = z.read("Contents/header.xml").decode(), z.read("Contents/section0.xml").decode()
    nxt = {m.group(1): int(m.group(2)) for m in
           re.finditer(r'<hh:paraPr id="(\d+)".*?<hc:next value="(-?\d+)"', head)}
    hosts = re.findall(r'<hp:p [^>]*paraPrIDRef="(\d+)"[^>]*>(?:(?!<hp:p ).)*?<hp:tbl ', sec, re.S)
    # 로마자 띠·소제목 띠는 0, 자료 표 2개·흐름도는 6pt 이상 — 순서: Ⅰ, ❶, 표, 표, ❷, 흐름
    gaps = [nxt[h] for h in hosts]
    assert gaps[0] == 0 and gaps[1] == 0 and gaps[4] == 0
    assert min(gaps[2], gaps[3], gaps[5]) >= 600


NEUTRAL = {"#000000", "#FFFFFF", "#7F7F7F", "#A6A6A6", "#C0C0C0", "#F2F2F2", "#999999"}


def colors_used(path):
    z = zipfile.ZipFile(path)
    text = z.read("Contents/header.xml").decode() + z.read("Contents/section0.xml").decode()
    found = set(c.upper() for c in re.findall(r'(?:textColor|color|faceColor|value)="(#[0-9A-Fa-f]{6})"', text))
    # 빈 한글 문서(skeleton)가 원래 가진 기본 스타일 색은 본문에 쓰이지 않으므로 뺀다
    skel = zipfile.ZipFile(ROOT / "assets" / "skeleton.hwpx").read("Contents/header.xml").decode()
    base = set(c.upper() for c in re.findall(r'="(#[0-9A-Fa-f]{6})"', skel))
    return found - NEUTRAL - base


def test_one_color_set_per_document():
    """문서 안에서 색을 섞지 않는다 — 쓰인 색은 모두 고른 한 벌(PALETTES)에서 나와야 한다(사용자 원칙)."""
    from build_hwpx import PALETTES
    src = (ROOT / "assets" / "example.txt").read_text(encoding="utf-8") + "\n☞ 결론 {{핵심어}} !!경보!!\n"
    for name, pal in PALETTES.items():
        allowed = {v.upper() for v in pal.values() if isinstance(v, str)} | {c.upper() for c in pal["band"]}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "t.hwpx"
            build(src, out, "report", "navy", name)
            extra = colors_used(out) - allowed
        assert not extra, f"{name} 문서에 다른 색이 섞임: {sorted(extra)}"


def test_bogojeon_follows_color_set():
    """보성 보고전도 색 한 벌을 따른다. 녹색은 군 공식 양식 값 그대로, 다른 벌은 섞이지 않고 원고로 되돌아온다."""
    from build_hwpx import PALETTES
    from hwpx_to_markup import convert
    src = (ROOT / "assets" / "example_bogojeon.txt").read_text(encoding="utf-8")
    for name, pal in PALETTES.items():
        allowed = {v.upper() for v in pal.values() if isinstance(v, str)}
        allowed |= {c.upper() for k in ("band", "title_bar") for c in pal[k]}
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "b.hwpx"
            build(src, out, "bosung", "plain", name)
            extra = colors_used(out) - allowed
            assert not extra, f"{name} 보고전에 다른 색이 섞임: {sorted(extra)}"
            assert "[요약]" in convert(out), f"{name} 보고전의 요약 상자를 되돌리지 못함"
    g = PALETTES["녹색"]
    assert (g["head_key"], g["title_bar"], g["summary"]) == ("#CDF2E4", ("#C8E1A9", "#6A9E48"), "#FFF4D6")


def test_bogojeon_head_right_cell_margin():
    """보고전 머리 오른쪽 칸(정보 표를 품은 칸)은 좌우상하 여백 1mm — 0이면 안쪽 표가 칸에 붙는다(사용자 지적)."""
    src = (ROOT / "assets" / "example_bogojeon.txt").read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "b.hwpx"
        build(src, out, "bosung", "plain")
        sec = zipfile.ZipFile(out).read("Contents/section0.xml").decode()
    assert sec.count('hasMargin="1"') == 2   # 로고 칸(0)과 오른쪽 칸(1mm)만 제 여백을 가진다
    assert '<hp:cellMargin left="283" right="283" top="283" bottom="283"/>' in sec
    # 표 전체 여백도 1mm — 한글이 표 여백을 따르더라도 오른쪽 칸이 0이 되지 않게
    assert '<hp:inMargin left="283" right="283" top="283" bottom="283"/>' in sec


def test_round_trip_examples():
    """만든 hwpx 를 원고로 되돌리면 처음 원고와 같아야 한다(작은따옴표 ’→' 바꿈만 허용)."""
    from hwpx_to_markup import convert
    cases = (("example.txt", "report", "navy"), ("example_bogojeon.txt", "bosung", "plain"))
    for name, preset, table in cases:
        src = (ROOT / "assets" / name).read_text(encoding="utf-8")
        want = [l.replace("’", "'") for l in src.splitlines() if l.strip() and not l.startswith("%%")
                and not re.fullmatch(r"\|(\s*:?-{2,}:?\s*\|)+", l.strip())]
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "t.hwpx"
            build(src, out, preset, table)
            got = [l for l in convert(out).splitlines() if l.strip()]
        assert got == want, f"{name}: 되돌린 원고가 다름\n" + "\n".join(
            f"- {a}\n+ {b}" for a, b in zip(want, got) if a != b)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("통과", k)
