"""원고 점검기 시험 — python3 tests/test_lint.py (pytest 로도 돈다)
일부러 너저분하게 쓴 원고에서 규칙마다 실제로 걸리는지, 깨끗한 견본은 통과하는지 본다."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from lint_manuscript import lint  # noqa: E402

MESSY = """Ⅰ. 추진 배경
□ 이 사업은 군민 모두에게 혜택이 돌아가도록 설계되었습니다.
○ **지원 대상** **월 20만 원** **지역사랑상품권** 지급
○ **군민 모두에게 기본소득을 지급하여 지역경제를 살리는 사업**
○ 사업비는 총 1,303억 원으로 국비 391억원, 도비 293억원, 군비 619억 원을 투입하여 군민 36,380명에게 지급하고 읍면 생활권 소비를 유도
- 하나뿐인 하위 항목
○ 지역 여건 {{파랑 본문}}
○ 대상 ㅇ 기호와
ㅇ 섞어 씀
○ 일정 2026. 4. 20. 시작, 2026.5.7. 마감 !!중요!! !!긴급!!
☞ 상자 하나
[핵심 상자 둘]
○ 내용
[/핵심]
[참고 상자 셋]
○ 내용
[/참고]
@쪽나눔
Ⅱ. 다음 장
○ 짧은 본문
"""


def kinds(out):
    return " / ".join(m for _, _, m in out)


def test_messy_manuscript_hits_every_rule():
    out, _ = lint(MESSY, "report")
    text = kinds(out)
    for needle in ("서술형 종결", "굵게 3곳", "문장 대부분이 굵게", "상자 밖 파랑", "하위 항목(-)이 하나뿐",
                   "기호 혼용", "단위 띄어쓰기 혼용", "날짜 표기 혼용", "경보 강조(!!) 2곳", "상자가 3개째"):
        assert needle in text, f"규칙이 걸리지 않음: {needle}\n{text}"


def test_half_empty_page_before_break():
    src = "Ⅰ. 개요\n○ 짧은 내용 하나\n○ 짧은 내용 둘\n@쪽나눔\nⅡ. 다음\n○ 내용"
    out, _ = lint(src, "report")
    assert any("쪽 아래가 크게 빔" in m for _, _, m in out), kinds(out)


def test_long_bogojeon_overflows_one_page():
    body = "\n".join(f"○ 항목 {i} 내용을 적당한 길이로 적어 한 줄을 채운다 사업 추진" for i in range(40))
    src = "@보성머리 과 | 날짜 | 팀장 | 이름\n@보고전제목 제목\n[요약]\n요지\n[/요약]\n□ 큰 항목\n" + body
    out, _ = lint(src, "bosung")
    assert any(lv == "오류" and "1쪽을 넘을" in m for _, lv, m in out), kinds(out)


def test_bogojeon_without_head_is_error():
    out, _ = lint("[요약]\n요지\n[/요약]\n□ 항목\n○ 내용\n○ 내용 둘", "bosung")
    assert any(lv == "오류" and "@보성머리" in m for _, lv, m in out)


def test_orphan_tail_is_flagged():
    # 15pt 본문 ○ 한 줄 ≈ 30.1글자. 31글자 + 짧은 꼬리 → 두 줄째에 한 낱말
    src = "○ " + "가나다라마 " * 5 + "가나 끝"
    out, _ = lint(src, "report")
    assert any("줄 끝 넘침" in m for _, _, m in out), kinds(out)


def test_noun_ending_is_not_narrative():
    out, _ = lint("□ 공모개요\n○ 사업 추진\n○ 예산 확보 필요", "report")
    assert not any("서술형" in m for _, _, m in out), kinds(out)


SEC3 = """Ⅲ. 의사결정 틀
모든 시설을 같은 지표로 진단하고, 결과에 따라 관리 방향을 정한다.
## ❶ 공통 진단 지표
➊ **(연간 총비용)** 인건비+운영비 → 판단 기준
➋ **(이용자 1인당 비용)** 총비용 ÷ 이용자 수 → 비교
➌ **(면적당 운영비)** 운영비 ÷ 연면적 → 효율 점검
➍ **(가동률)** 이용 시간 ÷ 운영 가능 시간 → 공유 대상
➎ **(노후도)** 준공 연도 → 재정계획 반영
## ❷ 신규 시설 사전 점검
- (운영 주체) 누가 운영하고, 운영비를 어느 재원으로 충당하는가
- (대체 가능성) 인근 시설의 빈 공간으로 대체 가능한지
| 구분 | 낮음 |
| 높음 | 전환·통합·정리 검토<br>의무 운영기간·국비 반환 조건 확인 후 기능 전환 |
"""


def test_section3_gaps_are_caught():
    # 실사용 문서(공공시설 정책지원 플랫폼 Ⅲ장)에서 점검기가 놓쳤던 네 가지
    text = kinds(lint(SEC3, "report")[0])
    for needle in ("표로 바꾸면", "띠 번호(## ❶)와 항목 번호", "묻는 말투", "머리 문장이 서술형", "표 칸에 제목+문장"):
        assert needle in text, f"규칙이 걸리지 않음: {needle}\n{text}"


FOOT = """○ (사업대상자) 「지방분권균형발전법」에 따른 인구감소지역 지정 군[*]
* 인구감소지역 지정('21.10) 69개 군 중 시범사업 기 추진 중인 10개 군 제외
○ (사업 내용) 주민등록 거주자 대상 1인당 **월 15만 원**[*]씩 지급
○ 연간 총비용 비교
* 떠 있는 주석
| 구분 | 금액[*] |
| 가 | 1 |
* 출처: 예산서
* 금액은 본예산 기준
○ 순서 틀림[**] 그리고[*]
** 둘
* 하나
"""


def test_footnote_pairing():
    out, _ = lint(FOOT, "report")
    text = kinds(out)
    assert any(lv == "오류" and n == 3 and "풀이 없는 각주" in m for n, lv, m in out), text   # 표시만 있고 풀이 없음
    assert any(n == 5 and "짝 없는 각주" in m for n, _, m in out), text                    # 풀이만 있고 표시 없음
    assert any(n == 10 and "순서" in m for n, _, m in out), text
    assert not any(n in (1, 2, 6, 8, 9) and "각주" in m for n, _, m in out), text            # 바른 짝·표 출처는 조용히


def test_anchor_does_not_tangle_with_bold():
    import build_hwpx
    segs = build_hwpx.parse_inline("**월 15만 원**[**] 씩 **지급**")
    assert segs == [("월 15만 원", {"bold": True}), ("**", {"anchor": True}), (" 씩 ", {}), ("지급", {"bold": True})], segs


def test_dense_page_over_25_lines():
    # 각주 줄은 작아서 한 쪽에 많이 들어간다 — 본문 글줄이 25줄을 넘는 쪽을 짚는다
    src = "○ 항목[*]\n" + "\n".join(f"* 풀이 {i} 가나다라마바사" for i in range(1, 2)) + "\n" + \
          "\n".join(f"- 짧은 항목 {i}" for i in range(14)) + "\n" + \
          "\n".join(f"※ 참고 {i} 가나다라마바사아자차카타" for i in range(16))
    out, _ = lint(src, "report")
    assert any("빽빽한 쪽" in m for _, _, m in out), kinds(out)
    sparse = "\n".join(f"○ 항목 {i} 가나다라" for i in range(10))
    assert not any("빽빽한 쪽" in m for _, _, m in lint(sparse, "report")[0])


def test_line_limit_is_25_for_report():
    from lint_manuscript import Linter
    assert Linter("report").line_limit == 25


def test_long_parenthesis_hint():
    out, _ = lint("○ 조성 후 10~20년 지난 시설(비봉 공룡공원, 산촌생태마을, 일반농산어촌개발 시설)의 처리 근거 부족\n"
                  "○ 운영비 136억 원('26 추경 후) 가운데 일부만 추적", "report")
    hits = [n for n, _, m in out if "긴 괄호 보충" in m]
    assert hits == [1], kinds(out)        # 나열은 짚고, 짧은 시점 괄호는 두고


def test_clean_examples_pass():
    for name, preset in (("example.txt", "report"), ("example_bogojeon.txt", "bosung")):
        out, _ = lint((ROOT / "assets" / name).read_text(encoding="utf-8"), preset)
        bad = [x for x in out if x[1] in ("오류", "경고")]
        assert not bad, f"{name}: {bad}"


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("통과", k)
