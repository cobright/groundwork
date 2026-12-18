#!/usr/bin/env python3
"""원고 점검기 — 보고서를 너저분하게 만드는 곳을 규칙으로 짚는다(고치지는 않는다).

사용법:
    python3 lint_manuscript.py 원고.txt [--preset report|compact|bosung]
build_hwpx.py 가 변환할 때 자동으로 함께 돌린다.

짚는 것
  1. 줄 끝 넘침   : 두 줄째에 한두 낱말만 남을 항목, 한 줄 끝이 빠듯한 항목, 3줄 넘는 항목, 두 줄 제목
  2. 강조 과다     : 한 항목에 굵게 3곳 이상·문장 통째 굵게, 상자 밖 파랑, 빨강 2곳 이상, 대제목당 상자 3개 이상
  3. 위계 군더더기 : 하위 항목이 하나뿐, 같은 하위 항목 7개 이상(표로)
  4. 문체·표기     : 서술형 종결, 억 원/억원 등 띄어쓰기 혼용, 날짜 표기 혼용, ○·ㅇ 기호 혼용
  5. 분량          : 쪽 수 추정, 쪽 아래 큰 빈 곳, 보고전 1쪽 초과

글자 폭은 글꼴 없이 어림한다(한글·전각 기호 1, 숫자·영문 0.55, 빈칸 0.5, 문장부호 0.33 글자).
그래서 줄 끝 판단은 '가능성'이고, 쪽 수 추정은 ±15% 정도 틀릴 수 있다.
"""
import argparse
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_hwpx import PRESETS, Builder, TEXT_W, MARGIN_TB, HEAD_FOOT  # noqa: E402  기호 폭·서식 값은 한 곳에서

PT_PER_MM = 2.8346

# ── 글자 폭(글자 크기 기준 em) ──
NARROW = set(".,:;'\"!|()[]`")


def cw(ch):
    if ch == " ":
        return 0.5
    if ord(ch) < 128:
        return 0.33 if ch in NARROW else 0.55
    return 1.0


def width(s):
    return sum(cw(c) for c in s)


INLINE = re.compile(r"\*\*(.+?)\*\*|\{\{(.+?)\}\}|__(.+?)__|!!(.+?)!!|\[\[(.+?)\]\]")


def plain(s):
    """강조 표시를 걷어 실제 찍힐 글자만"""
    s = re.sub(r"\[\[(.+?)\]\]", r"【\1】", s)
    s = re.sub(r"\[(\*{1,3})\]", lambda m: "\ue000" * len(m.group(1)), s)   # 각주 표시는 남긴다
    s = re.sub(r"\*\*|\{\{|\}\}|__|!!", "", s)
    s = s.replace("\ue000", "*")
    return re.sub(r"[‘’](?=\d)", "'", s)


def wrap(text, cap, small_ratio=1.0):
    """낱말 단위(KEEP_WORD)로 줄을 나눈다. 괄호 보충은 small_ratio 만큼 좁게 친다. → [줄 폭]"""
    words = re.split(r"(\s+)", text)
    lines, cur, depth = [], 0.0, 0
    for w in words:
        if not w:
            continue
        ww = 0.0
        for c in w:
            if c == "(":
                depth += 1
            ww += cw(c) * (small_ratio if depth else 1.0)
            if c == ")" and depth:
                depth -= 1
        if w.isspace():
            cur += ww
            continue
        if cur + ww > cap and cur > 0:
            lines.append(cur)
            cur = ww
        else:
            cur += ww
    lines.append(cur)
    return [l for l in lines if l > 0] or [0.0]


LEVELS = [
    (re.compile(r"^□\s*(.*)$"), "□"),
    (re.compile(r"^([○ㅇ◦])\s+(.*)$"), "○"),
    (re.compile(r"^-\s+(.*)$"), "-"),
    (re.compile(r"^[·ㆍ∙]\s*(.*)$"), "·"),
    (re.compile(r"^(\*{1,3})\s+(.*)$"), "*"),
    (re.compile(r"^※\s*(.*)$"), "※"),
    (re.compile(r"^[→⇒]\s*(.*)$"), "→"),
    (re.compile(r"^[①-⑳❶-❿➊-➓]\s*(.*)$"), "①"),
]
DEPTH = {"□": 1, "○": 2, "①": 2, "-": 3, "·": 4}


ANCHOR_IN = re.compile(r"\[(\*{1,3})\]")
NOTE_LINE = re.compile(r"^(\*{1,3})\s+(.*)$")


def check_anchors(lines):
    """각주 짝 맞추기: 본문 낱말 뒤 [*] ↔ 바로 아래 '* 풀이' 줄.
    주인(각주가 매달리는 줄)은 바로 앞의 항목·문단·표 묶음이다. ※ 줄은 끼어도 주인을 바꾸지 않는다."""
    out = []
    owner = None        # dict(n, kind, anchors=[k...], noted=set())

    def close():
        if not owner:
            return
        ks = owner["anchors"]
        for k in sorted(set(ks) - owner["noted"]):
            out.append((owner["n"], "오류", f"풀이 없는 각주 표시 {'*' * k} — 바로 아래에 '{'*' * k} 풀이' 줄을 둘 것"))
        if ks:
            uniq = sorted(set(ks))
            if len(uniq) > 3:
                out.append((owner["n"], "경고", f"한 곳에 각주 {len(uniq)}개 — 3개까지. 문장을 나눌 것"))
            if uniq != list(range(1, len(uniq) + 1)) or (owner["kind"] != "표" and ks != uniq):
                out.append((owner["n"], "경고", "각주 표시 순서 — * → ** → *** 차례로, 같은 표시를 두 번 쓰지 않음"))

    for n, raw in enumerate(lines, 1):
        line = raw.strip()
        if not line or line.startswith("%%") or line.startswith("※") or line.startswith(">"):
            continue
        m = NOTE_LINE.match(line)
        if m:
            k, body = len(m.group(1)), m.group(2)
            if re.match(r"^(출처|자료)\s*[:：]", body):
                if owner:
                    owner["noted"].add(k) if k in owner["anchors"] else None
                continue                                   # 출처 줄은 표시 없이 달아도 된다
            if not owner:
                out.append((n, "경고", "주인 없는 각주 줄 — 위에 [*] 를 단 항목이 없음"))
            elif k in owner["anchors"]:
                owner["noted"].add(k)
            elif owner["kind"] == "표":
                out.append((n, "참고", f"표 아래 각주에 짝 표시가 없음 — 특정 칸을 풀이하면 그 칸에 [{'*' * k}] 를 달 것"))
            else:
                out.append((n, "경고", f"짝 없는 각주 — 바로 위 줄(줄 {owner['n']})에 [{'*' * k}] 표시가 없음. "
                                       "풀이하는 낱말 바로 뒤에 [*] 를 달 것"))
            continue
        is_table = line.startswith("|") or re.match(r"^<.+>$", line) or line.startswith("(단위")
        anchors = [len(a) for a in ANCHOR_IN.findall(line)]
        if is_table and owner and owner["kind"] == "표":
            owner["anchors"].extend(anchors)
            continue
        close()
        owner = dict(n=n, kind="표" if is_table else "줄", anchors=anchors, noted=set())
        if line.startswith("@") or line.startswith("[") and not anchors:
            owner = None if not anchors else owner
    close()
    return out


class Linter:
    def __init__(self, preset):
        self.pre = preset
        self.p = PRESETS[preset]
        self.out = []
        pg = {"top": MARGIN_TB, "bottom": MARGIN_TB, "header": HEAD_FOOT, "footer": HEAD_FOOT}
        pg.update(self.p.get("page", {}))
        self.page_h = 84188 / 100 - sum(pg.values()) / 100          # 본문이 들어가는 높이(pt)
        self.seg_h = 0.0          # 쪽 나눔 사이 구간의 높이(pt)
        self.segs = []            # (시작 줄, 높이)
        self.seg_start = 1
        self.events = []
        # 쪽당 본문 줄 상한: 최대 줄 수의 85% — 보고서형(15pt·160%)이면 25줄
        self.line_limit = round(0.85 * self.page_h / (self.p["body"] * self.p["line"] / 100))

    def say(self, n, level, msg):
        self.out.append((n, level, msg))

    # ── 높이 누적 ──
    def add(self, pt, lines=0, n=0):
        """높이(pt)를 쌓는다. lines 는 그중 본문 글줄 수(항목·문단·각주) — 쪽당 빽빽함을 센다"""
        self.seg_h += pt
        self.events.append((pt, lines, n))

    def page_break(self, n):
        self.segs.append((self.seg_start, n - 1, self.seg_h, self.events))
        self.events = []
        self.seg_h = 0.0
        self.seg_start = n

    # ── 항목 한 줄 점검 ──
    def item(self, n, kind, marker_key, text, in_box):
        s = self.p
        note = kind in ("*", "※")
        size = s["note"] if note else s["body"]
        mk = marker_key if kind == "*" else kind
        start = Builder.MARK_START[mk] * s["body"] * 100
        textpos = start + Builder.MARK_EM[mk] * size * 100
        avail = TEXT_W - (2900 if in_box else 0) - textpos
        cap = avail / (size * 100)
        body = plain(text)
        ratio = 1.0 if note else s["paren"] / s["body"]
        lines = wrap(body, cap, ratio)
        nl = len(lines)
        line_pct = (140 if note else s["line"]) / 100
        prev = Builder.LEVEL_PREV.get(mk, 0.3) * s["body"]
        if self.pre == "bosung" and kind == "□":
            size, line_pct = s["h2"], s["line"] / 100
        self.add(nl * size * line_pct + prev, nl, n)
        short = body[:24] + ("…" if len(body) > 24 else "")
        if nl >= 2:
            last = lines[-1]
            if last < max(3.0, 0.12 * cap):
                tail = body.split()[-1] if body.split() else ""
                self.say(n, "경고", f"줄 끝 넘침 — 마지막 줄에 「{tail}」 정도만 남을 수 있음({nl}줄). "
                                    f"낱말을 덜거나 더해 한 줄을 꽉 채우거나 두 줄째를 반 이상 채울 것: {short}")
        elif cap - lines[0] < 1.0:
            self.say(n, "참고", f"한 줄 끝이 빠듯함 — 한글에서 한두 글자 넘칠 수 있음: {short}")
        if nl > 3 and not note:
            self.say(n, "경고", f"{nl}줄 항목 — 한 항목은 1~2줄. 하위 항목(-)이나 주석(*)으로 나눌 것: {short}")
        # 강조
        bolds = re.findall(r"\*\*(.+?)\*\*", text)
        if len(bolds) > 2:
            self.say(n, "경고", f"굵게 {len(bolds)}곳 — 한 항목에 1~2곳(핵심어·수치)만: {short}")
        bw = sum(width(b) for b in bolds)
        if bolds and width(body) > 10 and bw / max(width(body), 1) > 0.6:
            self.say(n, "경고", f"문장 대부분이 굵게 — 굵게는 낱말 단위로: {short}")
        # 괄호 보충이 길거나 나열이면 각주 후보 — 짧은 시점·단위·약어 풀이는 괄호에 둔다
        if not note:
            inner = re.findall(r"\(([^()]*)\)", re.sub(r"^\s*\([^()]{1,20}\)", "", body))
            for x in inner:
                listy = len(re.findall(r"[,，]", x)) >= 2
                if listy or width(x) > 16:
                    self.say(n, "참고", f"긴 괄호 보충 「({x[:18]}{'…' if len(x) > 18 else ''})」 — "
                                        + ("예시 나열은" if listy else "근거·조건 설명은")
                                        + " 낱말[*] + 아래 '* 풀이' 로 내리면 본문이 짧아진다")
                    break
        if "{{" in text and not in_box:
            self.say(n, "경고", "상자 밖 파랑 강조 — 파랑은 상자·띠 안 핵심어에만. 본문은 굵게로")
        # 문체
        if not note and re.search(r"(습니다|니다|한다|이다|된다|있다|없다|했다|였다|겠다|해요|에요|예요|어요|아요|세요|네요)\.?\s*$", body):
            self.say(n, "경고", f"서술형 종결 — 개조식은 명사형(~추진·~필요·~예정)으로 끝낼 것: {short}")
        if re.search(r"(는가|은가|인가|한가|던가|는지|은지|인지|한지|할지|을지|을까|할까)\s*\??\.?\s*$", body):
            self.say(n, "경고", f"묻는 말투 종결 — 명사형(~확정·~추계·~검토)으로 바꿀 것: {short}")
        return nl

    def heading_width(self, n, text, size, ratio=1.0):
        cap = TEXT_W / (size * 100)
        if width(plain(text)) * ratio > cap:
            self.say(n, "경고", f"제목이 두 줄로 넘어감 — 한 줄로 줄일 것: {plain(text)[:30]}")

    def run(self, lines):
        s = self.p
        in_box = False
        reds = 0
        boxes_in_sec, sec_line = 0, 1
        stack = []                    # 위계: [(깊이, 줄번호, 자식수, 자식 기호)]
        children = {}                 # 부모 줄 → [자식 줄]
        markers_used = set()
        txt_all = "\n".join(lines)
        bosung_summary = bosung_conc = 0
        auto_title = False
        run_kind, run_lines = None, []     # 같은 기호가 잇달아 나오는 줄 묶음
        bar_nums = item_nums = 0           # 띠 번호 ❶ / 항목 번호 ❶·➊
        last_heading = 0                   # 바로 앞 줄이 대제목·소제목이었나

        def close_run():
            nonlocal run_kind, run_lines
            if run_kind and len(run_lines) >= 5:
                labeled = sum(1 for _, t in run_lines if re.match(r"^\s*(\*\*)?\(", t))
                if labeled >= len(run_lines) * 0.8:
                    self.say(run_lines[0][0], "경고", f"'(이름) 내용' 꼴 항목 {len(run_lines)}개가 나란함 — "
                                                      "'이름 | 내용' 표로 바꾸면 훨씬 깔끔함")
            run_kind, run_lines = None, []

        def note_box(n):
            nonlocal boxes_in_sec
            boxes_in_sec += 1
            if self.pre != "bosung" and boxes_in_sec == 3:
                self.say(n, "경고", f"이 대제목(줄 {sec_line}~) 안에 상자가 3개째 — 대제목 하나에 상자 2개까지. "
                                    "상자가 많으면 어느 것도 눈에 띄지 않는다")

        for n, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("%%"):
                continue
            was_heading, last_heading = last_heading, 0
            if not any(rx.match(line) for rx, _ in LEVELS):
                close_run()                  # 표·상자·제목 등 항목이 아닌 줄이 끼면 나란한 묶음이 끊긴다
            if line.startswith("## ") and re.match(r"^##\s*[❶-❿➊-➓①-⑳]", line):
                bar_nums += 1
            if re.match(r"^[❶-❿➊-➓]", line):
                item_nums += 1
            reds += len(re.findall(r"!!(.+?)!!", line))
            # 상자 열고 닫기
            m = re.match(r"^\[(참고|핵심)\s+(.+?)\]$", line)
            if m or line == "[요약]":
                in_box = True
                if line == "[요약]":
                    bosung_summary += 1
                    self.add(s["body"] * 0.8 + 18)
                else:
                    self.add(s["body"] * 0.6 + 30)
                note_box(n)
                continue
            if re.match(r"^\[/(참고|핵심|요약)\]$", line):
                in_box = False
                continue
            if in_box and not re.match(r"^([□○ㅇ◦\-·ㆍ※→⇒①-⑳❶-❿➊-➓]|\*{1,3}\s|\d+\.|[가-하]\.)", line):
                # 요약 상자 안 줄(HY헤드라인M, 가운데)
                cap = (TEXT_W - 1600) / ((s["body"] - 1) * 100)
                nl = len(wrap(plain(line), cap))
                self.add(nl * (s["body"] - 1) * 1.35)
                if nl > 1:
                    self.say(n, "참고", "요약 상자 한 줄이 넘침 — 요지는 한 줄씩 끊어 쓸 것")
                continue
            if line.startswith("@"):
                cmd, _, arg = line[1:].partition(" ")
                if cmd in ("쪽나눔",):
                    self.page_break(n + 1)
                    if auto_title:
                        self.add(72)              # 표지 다음 쪽 맨 위 문서 제목 블록
                        auto_title = False
                elif cmd in ("붙임", "참고"):
                    self.page_break(n)
                    self.add(40)
                elif cmd == "표지":
                    self.add(self.page_h)
                    auto_title = "@문서제목" not in txt_all
                elif cmd == "문서제목":
                    self.heading_width(n, arg.partition("|")[0].strip(), 18, 0.95)
                    self.add(72)
                elif cmd == "보성머리":
                    self.add(56)
                elif cmd == "보고전제목":
                    self.heading_width(n, arg.strip(), 24, 0.85)
                    self.add(24 * 1.3 + 5 + 6)
                elif cmd == "제목":
                    self.heading_width(n, arg.strip(), s["h1"] + 3)
                    self.add((s["h1"] + 3) * 1.5 + 12)
                elif cmd == "흐름":
                    self.add(26 + s["body"] * 0.5)
                elif cmd == "라벨":
                    self.add(36)
                else:
                    self.add(s["body"] * 1.6)
                continue
            if line.startswith("☞"):
                bosung_conc += 1
                note_box(n)
                cap = (TEXT_W - 1200) / (s["body"] * 100) - 1.5
                self.add(len(wrap(plain(line[1:].strip()), cap)) * s["body"] * 1.4 + 8 + s["body"] * 0.6)
                continue
            if line.startswith(">"):
                self.add(s["body"] * 1.4)
                continue
            if line.startswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    continue
                for c in cells:
                    longest = max((width(plain(x)) for x in c.split("<br>")), default=0)
                    if longest > 18 and "<br>" in c:
                        self.say(n, "참고", f"표 칸에 제목+문장 — 칸에는 이름만 두고 설명은 표 아래 항목으로: {plain(c)[:20]}…")
                        break
                k = max(c.count("<br>") + 1 for c in cells)
                self.add(max(k * s["table"] * 1.6 + 3, 24))
                continue
            if re.match(r"^<.+>$", line) or line.startswith("(단위"):
                self.add(s["caption"] * 1.4)
                continue
            m = re.match(r"^([ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ])\.\s*(.+)$", line)
            if m:
                boxes_in_sec, sec_line = 0, n
                stack.clear()
                last_heading = 1
                self.heading_width(n, m.group(2), s["h1"])
                self.add(s["h1"] * 1.5 + 6 + s["body"] + 4)
                continue
            if line.startswith("## "):
                close_run()
                last_heading = 1
                self.add(s["body"] * 1.4 + 4 + s["body"] * 0.8)
                continue
            m = re.match(r"^(\d{1,2}\.|[가-하]\.|\(\d{1,2}\))\s+(.+)$", line)
            if m:
                stack.clear()
                close_run()
                last_heading = 1
                lvl = 2 if m.group(1)[0].isdigit() else (3 if not m.group(1).startswith("(") else 4)
                size = {2: s["h2"], 3: s["h3"], 4: s["h4"]}[lvl]
                self.heading_width(n, line, size)
                self.add(size * s["line"] / 100 + {2: 1.3, 3: 1.0, 4: 0.8}[lvl] * s["body"] * (0.3 if in_box else 1))
                continue
            done = False
            for rx, kind in LEVELS:
                m = rx.match(line)
                if not m:
                    continue
                if kind == "○":
                    markers_used.add(m.group(1))
                    text, key = m.group(2), "○"
                elif kind == "*":
                    text, key = m.group(2), m.group(1)
                else:
                    text, key = m.group(1), kind
                self.item(n, kind, key, text, in_box)
                if kind != run_kind:
                    close_run()
                    run_kind = kind
                run_lines.append((n, text))
                # 위계 추적(주석·참고·결과 줄은 위계에서 뺀다)
                if kind in DEPTH:
                    d = DEPTH[kind]
                    while stack and stack[-1][0] >= d:
                        stack.pop()
                    if stack:
                        children.setdefault(stack[-1][1], []).append((n, kind))
                    stack.append((d, n))
                done = True
                break
            if not done:
                close_run()
                nl = len(wrap(plain(line), TEXT_W / (s["body"] * 100)))
                self.add(nl * s["body"] * s["line"] / 100 + s["body"] * 0.3, nl, n)
                if was_heading and re.search(r"(한다|이다|된다|정한다|있다|없다|니다)\.?\s*$", plain(line)):
                    self.say(n, "참고", "머리 문장이 서술형 — 개조식 문서면 명사형으로(~결정·~관리)")
        close_run()
        self.page_break(len(lines) + 2)
        if bar_nums and item_nums:
            self.say(0, "경고", "띠 번호(## ❶)와 항목 번호(❶·➊)를 함께 씀 — 화면에서 거의 같아 위계가 헷갈림. "
                                 "항목은 - 나 (1)(2) 로")

        # ── 위계 군더더기 ──
        for parent, kids in children.items():
            by_kind = {}
            for n, k in kids:
                by_kind.setdefault(k, []).append(n)
            for k, ns in by_kind.items():
                if len(ns) == 1:
                    self.say(ns[0], "참고", f"하위 항목({k})이 하나뿐 — 위 항목(줄 {parent})에 합치는 편이 깔끔함")
                elif len(ns) >= 7:
                    self.say(ns[0], "참고", f"하위 항목({k})이 {len(ns)}개 — 표로 바꾸는 것을 검토")
        # ── 문서 전체 ──
        if reds > 1:
            self.say(0, "경고", f"빨강 강조 {reds}곳 — 빨강은 문서 전체에 1곳 이하")
        if len(markers_used) > 1:
            self.say(0, "경고", f"같은 수준 기호 혼용: {' · '.join(sorted(markers_used))} — 하나로 통일")
        def unit_count(word):
            # '만원' 을 세면서 '백만원' 을 빼는 식으로 겹침을 덜어 낸다
            c = txt_all.count(word)
            for longer in ("백만 원", "백만원"):
                if longer != word and longer.endswith(word):
                    c -= txt_all.count(longer)
            return c
        for a, b in (("억 원", "억원"), ("만 원", "만원"), ("천 원", "천원"), ("백만 원", "백만원"), ("조 원", "조원")):
            na, nb = unit_count(a), unit_count(b)
            if na and nb:
                self.say(0, "경고", f"단위 띄어쓰기 혼용: '{a}' {na}회 · '{b}' {nb}회 — 하나로 통일")
        d1 = len(re.findall(r"\b20\d\d\. \d{1,2}\. \d{1,2}\.", txt_all))
        d2 = len(re.findall(r"\b20\d\d\.\d{1,2}\.\d{1,2}\.?", txt_all))
        if d1 and d2:
            self.say(0, "경고", f"날짜 표기 혼용: '2026. 4. 20.' 꼴 {d1}회 · '2026.4.20.' 꼴 {d2}회 — 하나로 통일")
        if "~" in txt_all and "∼" in txt_all:
            self.say(0, "참고", "물결표 혼용(~ · ∼) — 하나로 통일")
        if self.pre == "bosung":
            if bosung_summary != 1:
                self.say(0, "경고", f"보고전 요약 상자가 {bosung_summary}개 — 맨 위에 1개")
            if bosung_conc > 1:
                self.say(0, "경고", f"보고전 결론 상자(☞)가 {bosung_conc}개 — 1개까지")
            if "@보성머리" not in txt_all:
                self.say(0, "오류", "보고전 머리(@보성머리)가 없음 — 로고·부서·보고자 칸은 빼지 않는다")
        # ── 분량 ──
        H = self.page_h
        total_pages = 0
        for i, (a, b, h, events) in enumerate(self.segs):
            if h <= 0:
                continue
            # 구간을 쪽으로 나눠 쪽마다 본문 글줄을 센다(표·상자는 통째로 다음 쪽으로 간다고 본다)
            acc, lines, first, last = 0.0, 0, None, None
            pages_lines = []
            for pt, nl, ln in events:
                if acc + pt > H and acc > 0:
                    pages_lines.append((lines, first, last))
                    acc, lines, first, last = 0.0, 0, None, None
                acc += pt
                lines += nl
                if ln:
                    first = first or ln
                    last = ln
            pages_lines.append((lines, first, last))
            for cnt, f, l in pages_lines:
                if cnt > self.line_limit and f:
                    self.say(f, "경고", f"빽빽한 쪽 — 줄 {f}~{l} 이 든 쪽에 본문 약 {cnt}줄(상한 {self.line_limit}줄). "
                                        "덜어 내거나 표로 묶거나 세부는 붙임으로")
            pages = max(1, math.ceil(h / H))
            total_pages += pages
            fill = (h - (pages - 1) * H) / H
            last_seg = i == len(self.segs) - 1
            if self.pre == "bosung" and i == 0 and h > H * 1.0:
                self.say(a, "오류", f"보고전이 1쪽을 넘을 것으로 보임(추정 {h / H:.0%}) — 항목을 줄이고 세부는 기획서·붙임으로")
            elif not last_seg and fill < 0.5 and not (self.pre == "bosung" and i == 0):
                self.say(b, "경고", f"줄 {a}~{b} 구간의 마지막 쪽이 약 {fill:.0%}만 참 — 쪽 아래가 크게 빔. "
                                    "내용을 당겨 오거나 요약 표·흐름도로 채울 것")
        self.total_pages = total_pages
        return self.out


def lint(text, preset="report"):
    L = Linter(preset)
    out = L.run(text.splitlines()) + check_anchors(text.splitlines())
    order = {"오류": 0, "경고": 1, "참고": 2}
    out.sort(key=lambda x: (order[x[1]], x[0]))
    return out, L.total_pages


def report(text, preset="report", stream=sys.stdout):
    out, pages = lint(text, preset)
    cnt = {k: sum(1 for x in out if x[1] == k) for k in ("오류", "경고", "참고")}
    print(f"[원고 점검] 추정 {pages}쪽 · 오류 {cnt['오류']} · 경고 {cnt['경고']} · 참고 {cnt['참고']}"
          " (글자 폭·쪽 수는 어림값)", file=stream)
    for n, lv, msg in out:
        where = f"줄 {n}" if n else "문서"
        print(f"  {lv} [{where}] {msg}", file=stream)
    return cnt


def main():
    ap = argparse.ArgumentParser(description="원고 점검기 — 너저분해질 곳을 규칙으로 짚는다")
    ap.add_argument("src")
    ap.add_argument("--preset", default="report", choices=PRESETS)
    a = ap.parse_args()
    cnt = report(Path(a.src).read_text(encoding="utf-8"), a.preset)
    sys.exit(1 if cnt["오류"] else 0)


if __name__ == "__main__":
    main()
