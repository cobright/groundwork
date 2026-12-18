# 05. hwpx 기술 메모 (직접 XML을 고칠 때)

## 파일 구조

hwpx는 ZIP이다. `mimetype`(압축 없음, 맨 앞) → `version.xml` → `Contents/header.xml`(글꼴·글자모양·문단모양·테두리·스타일 정의) → `Contents/section0.xml…`(본문) → `Contents/content.hpf`(목록) → `settings.xml`, `META-INF/*`, `Preview/PrvText.txt·PrvImage.png`, 그림은 `BinData/`.

## 번호 참조 구조

- 본문 `<hp:p paraPrIDRef styleIDRef>` → header의 `<hh:paraPr id>`·`<hh:style id>`
- `<hp:run charPrIDRef>` → `<hh:charPr id>` → `<hh:fontRef hangul="n">` → `<hh:fontface lang="HANGUL"><hh:font id="n" face>`
- 표 `<hp:tbl borderFillIDRef>`, 칸 `<hp:tc borderFillIDRef>` → `<hh:borderFill id>` (1부터 시작)
- 정의를 덧붙이면 상위 요소의 `itemCnt`(fontface는 `fontCnt`, 7개 언어 묶음 모두)를 함께 늘려야 한다.

## 단위·값

- 글자 크기 `height="1500"` = 15pt. 자간 `spacing hangul="-5"` = −5%. 장평 `ratio`.
- 문단 여백 `<hc:left>`, 들여쓰기 `<hc:intent>`(음수 = 내어쓰기: 첫 줄은 left, 둘째 줄부터 left+|intent|), `<hc:prev>` 위 간격, `<hh:lineSpacing type="PERCENT" value="160">`.
- 문단모양은 `<hp:switch><hp:case …HwpUnitChar>`와 `<hp:default>`에 두 번 쓰되, **default 의 여백 값(intent·left·right·prev·next)은 case 의 2배**다.
  실물 문서 전부가 그렇다(국가 기본계획 3,334곳·공고문 245곳). 같은 값을 적으면 default 를 읽는 한글에서 들여쓰기·간격이 절반으로 보인다
  (사용자 지적: 둘째 줄 머리가 어긋나고 간격이 촘촘함). 줄간격(lineSpacing)은 두 곳 같은 값.
- 테두리 선 종류: `SOLID`, `DASH`, `DOT`, `DOUBLE_SLIM`, `NONE` / 굵기 `"0.12 mm"`, `"0.4 mm"`, `"0.5 mm"`.
- 바탕: `<hc:winBrush faceColor>` 또는 `<hc:gradation type="LINEAR">` + `<hc:color>` 2개.

## 표

- 글자처럼 취급(`treatAsChar="1"`)한 표를 한 문단에 넣는다. 표 뒤에 `<hp:t/>`.
- `<hp:tr>`에는 병합의 기준 칸만 넣는다(병합돼 사라진 칸은 쓰지 않음). 칸마다 `cellAddr`·`cellSpan`·`cellSz`.
- `repeatHeader="1"` + 머리행 칸 `header="1"` → 쪽을 넘으면 머리행 반복. `pageBreak="CELL"` → 칸 단위로 쪽 나눔.
- 1칸 표가 곧 "상자". 상자 안 문단도 같은 문단모양 체계를 쓴다.

## 안정성 원칙

- `<hp:linesegarray>`(줄 배치 캐시)는 넣지 않는다 — 한글이 열 때 다시 계산한다.
- 첫 문단 첫 run에 `<hp:secPr>`(용지·여백)와 `<hp:colPr>`, 이어서 `<hp:pageNum>`을 넣는다.
- 기반 서식은 한글이 만든 빈 문서(assets/skeleton.hwpx)를 쓰고, 필요한 정의만 덧붙인다 — 처음부터 header를 만들면 열리지 않을 위험이 크다.
- 문단 `keepWithNext`는 제목에만 켠다. 본문에 '문단 보호·다음 문단과 함께'를 넓게 걸면 한글에서 쪽을 잇거나 당기는 편집이 막힌다(사용자 지적 사항).
- 한컴 전용 문자(U+F0000대 사용자 영역)는 쓰지 않는다.

## 검증 방법

```bash
pip install python-hwpx            # 검증 도구(선택)
hwpx-validate 결과.hwpx            # 스키마 검사
hwpx-validate-package 결과.hwpx    # 패키지 검사
python3 scripts/preview_hwpx.py 결과.hwpx 미리보기.html   # 눈으로 확인(어림 조판)
```
미리보기는 비슷한 글꼴로 그리므로 줄바꿈 위치는 한글과 조금 다르다. 최종 확인은 한글에서 한다.

## 양식(hwpx)을 받았을 때

양식 파일이 주어지면 새로 만들지 말고 **양식을 채운다**:
1. `inspect_hwpx.py 양식.hwpx outline`으로 문단·표 구조와 서식 번호를 본다.
2. 채울 자리의 문단을 복제해 `<hp:t>` 글만 바꾸고, 그 문단의 `linesegarray`는 지운다.
3. 표 칸은 `<hp:subList>` 안 문단의 글만 바꾼다(행 추가는 같은 행 `<hp:tr>`을 복제하고 `rowAddr`·`rowCnt`·표 높이 갱신).
