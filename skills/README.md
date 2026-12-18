# skills/ — Claude 스킬(참조 구현)

그라운드워크 앱의 기능이 아니라, Claude(Claude Code·claude.ai)에 올려 쓰는 **스킬**을 둔다.
CLAUDE.md 원칙 4 대로 담당자에게 "스킬을 설치해 쓰세요"를 해법으로 내밀지 않는다.
앱 기능(예: `tools/md2hwpx.py`, `services/hwpx_fill.py`)을 고칠 때 서식 규칙을 확인하는 **참조**로 읽는다.

| 스킬 | 하는 일 |
|---|---|
| `gov-plan-hwpx/` | 공무원 계획서·보고전 서식(□○-· 개조식, 휴먼명조·HY헤드라인M, 로마자 제목 띠, 붙임 꼬리표)을 실물 문서에서 실측한 규칙 + 마크업 → hwpx 변환·미리보기·서식 분석 스크립트 |

- 스크립트는 표준 라이브러리 + `defusedxml` 만 쓴다(6장 XML 규칙).
- 실제 기관 로고·양식 파일은 넣지 않는다. 보고전 로고는 각자 `gov-plan-hwpx/assets/logo.png` 로 둔다.
- `gov-plan-hwpx/assets/skeleton.hwpx` 는 python-hwpx(Apache-2.0)의 빈 한글 문서다(`assets/NOTICE.txt`).
