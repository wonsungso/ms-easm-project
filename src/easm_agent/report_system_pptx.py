"""Render the System Evidence storyline using only workbook-backed observations."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.slide import Slide
from pptx.text.text import TextFrame
from pptx.util import Inches, Pt

from easm_agent.report_system_data import (
    EVIDENCE,
    MATRIX_CODES,
    MATRIX_LABELS,
    QUESTIONS,
    STAGES,
    UNITS,
    Agent,
    Metric,
    SystemReport,
    band,
    composites,
    level,
)

COVER = "System 증적 분석"
TITLES = (
    COVER, "1. System 증적 보고 구성", "2. 수집 대상 및 방식", "3. 종합 현황",
    "4. 항목 구조", "5. 항목 간 관계", "6. 단일 · 복합 항목 해석", "7. Agent 단위 결합",
    "8. 단위 분석 포맷", "9. 단위 분석 ① 노출 · 접근", "10. 단위 분석 ② 사용 · 가치",
    "Appendix", "A1. 항목 해석 사전 (1/3)", "A2. 항목 해석 사전 (2/3)", "A3. 항목 해석 사전 (3/3)",
)
NAVY, BLUE, INK, SOFT, MUTED = "173152", "0068A8", "192B3C", "EAF1F7", "415970"
LEVEL_COLORS = {1: "A52D43", 2: "965100", 3: "006C70", 4: "27668C", 5: "194A76"}
STATUS_COLORS = {"+": "D4EAE5", "-": "F8DFE0", "?": "F5E9CA", "제외": "EEF1F4"}
SUBHEADS = (
    "",
    "스토리라인과 분석 논리", "플랫폼 · 측정 범위 · 분모", "생명주기와 관리 관점별 판정 분포",
    "5개 관리 질문 × 3개 측정 성격", "통제 체인과 관계 유형", "상태에서 위험 구조로", "동일 등록 패키지 기준",
    "관리 질문 1개 = 1장", "수단 · 적용 · 우선 확인 대상", "운영 관측 · 사용 · 비용 귀속",
    "", "자산 식별 · 추적", "노출 · 접근 / 신원 · 권한", "품질 · 보안 / 운영 관측 · 비용",
)


def _rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def _fit(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _frame(frame: TextFrame, content: str, size: float, color: str = INK, bold: bool = False) -> None:
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = Inches(.065)
    frame.margin_top = frame.margin_bottom = Inches(.01)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, line in enumerate(content.split("\n")):
        p = frame.paragraphs[0] if not i else frame.add_paragraph()
        p.text = line
        p.space_after = Pt(0)
        p.font.name = "맑은 고딕"
        p.font.size = Pt(size)
        p.font.bold = bold
        p.font.color.rgb = _rgb(color)


def _box(slide: Slide, x: float, y: float, w: float, h: float, color: str) -> None:
    rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    rect.fill.solid()
    rect.fill.fore_color.rgb = _rgb(color)
    rect.line.fill.background()


def _text(
    slide: Slide, x: float, y: float, w: float, h: float, content: str, *,
    size: float = 14, color: str = INK, bold: bool = False,
) -> None:
    shape = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    _frame(shape.text_frame, content, size, color, bold)


def _heading(slide: Slide, title: str, *, x: float = .55, y: float = 1.65, w: float = 12.2) -> None:
    _text(slide, x, y, w, .29, title, size=15, color=BLUE, bold=True)


def _table(
    slide: Slide, headers: list[str], rows: list[list[str]], widths: tuple[float, ...], *,
    x: float = .55, y: float = 2.0, height: float = .39, size: float = 12,
    colors: dict[tuple[int, int], str] | None = None,
) -> None:
    table = slide.shapes.add_table(
        len(rows) + 1, len(headers), Inches(x), Inches(y), Inches(sum(widths)), Inches(height * (len(rows) + 1)),
    ).table
    for col, width in zip(table.columns, widths, strict=True):
        col.width = Inches(width)
    for index, values in enumerate([headers, *rows]):
        table.rows[index].height = Inches(height)
        for column, value in enumerate(values):
            cell = table.cell(index, column)
            cell.margin_left = cell.margin_right = Inches(.055)
            cell.margin_top = cell.margin_bottom = Inches(.014)
            cell.fill.solid()
            shade = (colors or {}).get((index - 1, column), "F1F5F9" if index % 2 else "FFFFFF")
            cell.fill.fore_color.rgb = _rgb(NAVY if not index else shade)
            _frame(cell.text_frame, value, size, INK if index else "FFFFFF", not index)


def _callout(slide: Slide, x: float, y: float, width: float, title: str, detail: str) -> None:
    _box(slide, x, y, width, .84, SOFT)
    _text(slide, x + .12, y + .07, width - .24, .26, title, size=14, bold=True, color=NAVY)
    _text(slide, x + .12, y + .35, width - .24, .42, detail, size=11.5)


def _headline(slide: Slide, text: str) -> None:
    _text(slide, .55, 1.04, 12.15, .55, text, size=16, color=NAVY, bold=True)


def _foot(slide: Slide, text: str) -> None:
    _text(slide, .55, 6.85, 11.6, .35, text, size=9.5, color=MUTED)


def create_template(output: Path) -> None:
    deck = Presentation()
    deck.slide_width, deck.slide_height = Inches(13.333), Inches(7.5)
    deck.core_properties.title = COVER
    deck.core_properties.author = deck.core_properties.last_modified_by = ""
    deck.core_properties.comments = ""
    for index, title in enumerate(TITLES):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        notes = slide.notes_slide.notes_text_frame
        if notes is None:
            raise ValueError(f"{title}: 발표자 노트 자리표시자가 없습니다.")
        if index in (0, 11):
            slide.background.fill.solid()
            slide.background.fill.fore_color.rgb = _rgb(NAVY)
            _text(slide, .83, 2.02, 11.7, .85, title, size=44, bold=True, color="FFFFFF")
            _text(slide, .88, 1.49, 11.6, .3, "AI AGENT GOVERNANCE READINESS", size=13, color="A8D9F0")
            continue
        _box(slide, 0, 0, 13.333, .96, NAVY)
        _text(slide, .55, .115, 12, .51, title, size=28, color="FFFFFF", bold=True)
        _text(slide, .57, .645, 12, .21, SUBHEADS[index], size=11.5, color="C1E2F2")
        page = f"{index} / 10" if index < 11 else f"A{index - 11} / 3"
        _text(slide, 12.18, 7.12, .75, .21, page, size=9, color=MUTED)
    deck.save(output)


def _metric_value(item: Metric | None) -> str:
    if item is None:
        return "미확인"
    ratio = f"{item.ratio:.1%}" if item.ratio is not None else "미확인"
    return f"{item.amount} · {ratio}" if item.amount != "미확인" else ratio


def _metric_rows(report: SystemReport, codes: tuple[str, ...]) -> list[list[str]]:
    return [[code, _fit(item.title, 37) if item else "기준 미포함",
             _metric_value(item), level(item.score if item else None)]
            for code in codes for item in (report.metrics.get(code),)]


def _bands(items: list[Metric]) -> str:
    avg, gaps, unknown = band(items)
    return f"{avg} · 목표 미만 {gaps} · 미확인 {unknown}"


def _nature_rows(report: SystemReport) -> list[list[str]]:
    return [[nature, str(len(items)), _bands(items)]
            for nature in ("자동 기록형", "설정 · 입력형", "사용 관측형")
            for items in ([item for item in report.metrics.values() if item.nature == nature],)]


EXPOSURE = ("BI-SY-14", "OE-SY-25", "OE-SY-33", "BI-SY-19", "DS-SY-05", "DS-SY-08", "OE-SY-27")
USAGE = ("OE-SY-32", "OT-SY-39", "OT-SY-41", "OT-SY-40", "OT-SY-36", "OT-SY-38")
CHAIN = (
    ("등록", ("DM-SY-01", "BI-SY-12")),
    ("식별", ("DM-SY-03", "DM-SY-04", "BI-SY-17")),
    ("책임 · 신원", ("OE-SY-24", "DP-SY-23")),
    ("접근 통제", ("OE-SY-31", "OE-SY-33", "BI-SY-19")),
    ("사용 관측", ("OE-SY-32", "OT-SY-39", "OT-SY-41")),
    ("비용 · 가치", ("OT-SY-38", "OT-SY-36")),
)


def _bar_table(slide: Slide, report: SystemReport, codes: tuple[str, ...]) -> None:
    rows = [line[:2] + [""] + line[2:] for line in _metric_rows(report, codes)]
    _table(slide, ["코드", "수집 항목", "충족률", "충족 / 대상", "판정"], rows,
           (1.0, 2.27, 1.45, 1.95, .63), height=.46, size=10.4)
    for index, code in enumerate(codes):
        item = report.metrics.get(code)
        y = 2.60 + .46 * index
        if not item or item.ratio is None or not 0 <= item.ratio <= 1:
            _text(slide, 3.93, y, 1.25, .19, "미확인", size=9, color=MUTED)
            continue
        x, width = 3.92, 1.22
        _box(slide, x, y, width, .14, "E1E9F0")
        if item.ratio > 0:
            _box(slide, x, y, width * item.ratio, .14, LEVEL_COLORS.get(item.score, BLUE))
        if item.threshold is not None and 0 <= item.threshold <= 1:
            _box(slide, x + width * item.threshold, y - .025, .025, .19, NAVY)


def _patterns(slide: Slide, agents: list[Agent]) -> None:
    counts = Counter((agent.platform, tuple(agent.states[code] for code in MATRIX_CODES)) for agent in agents)
    patterns = sorted(counts, key=lambda pair: (-pair[1].count("-"), pair[0], pair[1]))
    rows = [[_fit(platform, 21), str(counts[(platform, states)]), *states, str(states.count("-"))]
            for platform, states in patterns[:10]]
    if len(patterns) > 10:
        rows.append(["기타 조합 (노트 참조)", str(sum(counts[key] for key in patterns[10:])), *([""] * 11)])
    if not rows:
        rows = [["대사 가능한 등록 패키지 미확인", "", *(["?"] * 10), ""]]
    rows.append(["충족 기록 수", str(len(agents)), *[
        str(sum(agent.states[code] == "+" for agent in agents)) if agents else "?"
        for code in MATRIX_CODES
    ], ""])
    colors = {(i, j): STATUS_COLORS[value] for i, row in enumerate(rows)
              for j, value in enumerate(row) if value in STATUS_COLORS}
    _table(slide, ["플랫폼", "건수", *MATRIX_LABELS, "공백"], rows, (2.18, .66, *(.87,) * 10, .66),
           height=.34, size=10.9, colors=colors)


def _dictionary(slide: Slide, groups: tuple[str, ...], report: SystemReport) -> list[Metric]:
    items = [item for group in groups for item in report.items(QUESTIONS[group])]
    rows = [[f"{item.code} · {level(item.score)}", _fit(item.title, 32), _metric_value(item),
             _fit(item.limit or item.purpose or "현행 항목의 측정 단위만 해석", 63)]
            for item in items]
    _heading(slide, " / ".join(groups))
    _table(slide, ["항목 · 판정", "측정 항목", "관측 결과", "해석 한계"], rows,
           (1.55, 3.02, 2.15, 5.48), height=.312, size=10)
    _foot(slide, "표에 줄인 설명과 미확인 사유의 전체 내용은 발표자 노트 참조. 자동 판정은 정책 실효성 평가가 아님.")
    return items


def populate_system_deck(slides: list[Slide], report: SystemReport, customer: str) -> None:
    if any(title not in {shape.text for shape in slide.shapes if shape.has_text_frame}
           for title, slide in zip(TITLES, slides, strict=True)):
        raise ValueError("System 보고서 PPT의 장·절 제목 또는 순서가 템플릿과 다릅니다.")
    n = len(report.metrics)
    items = list(report.metrics.values())
    summary = _bands(items)
    joins = composites(report.agents)
    timestamp = report.collected_at.strftime("%Y-%m-%d %H:%M (KST)") if report.collected_at else "수집 일시 미확인"
    note_items: dict[int, list[Metric]] = {}
    note_extra = {
        2: [f"1_진단 개요!B9, B12 / 1a_플랫폼 기준!A5:L11 / {EVIDENCE}!C:L",
            "수집 대상: 플랫폼별 관측 에이전트와 등록 패키지는 서로 다른 모집단일 수 있음."],
        7: [f"{EVIDENCE}!C:L / 8a_수집 Raw 데이터!E:K",
            "같은 등록 패키지 식별자로만 결합. 소속 리소스나 이름을 근거로 에이전트에 결과를 전파하지 않음."],
        9: ["전체 공개는 검토 후보. ‘미확인’은 인증 미구성 또는 소유자 부재로 변환하지 않음."],
        10: ["세션 0은 해당 기간 기록. 예외 0의 여집합을 결측까지 포함해 예외 발생으로 역산하지 않음."],
    }

    _text(slides[0], .87, 2.96, 11.5, .61, f"{customer} · {n}개 System Evidence", size=23, color="FFFFFF")
    _text(slides[0], .87, 4.01, 11.5, .4, timestamp, size=15, color="C1E2F2")
    _text(slides[0], .87, 5.37, 11.5, .45, "수집 대상 → 항목 관계 → 개선 우선순위", size=18, color="FFFFFF")

    _headline(slides[1], "관측한 범위부터 확인하고, 개별 판정과 관계를 읽은 뒤 개선 대상을 정합니다.")
    _heading(slides[1], "I. 보고 흐름", w=6.0)
    _heading(slides[1], "II. 측정 성격별 판정", x=7.15, w=5.6)
    for i, (title, body) in enumerate((
        ("Ⅰ. 수집 대상 · 종합 현황", "p.2~3: 플랫폼, 항목별 분모와 판정 분포"),
        ("Ⅱ. 항목 의미 · 관계", "p.4~7: 관리 질문, 통제 체인, 등록 패키지 결합"),
        ("Ⅲ. 핵심 단위 분석", "p.8~10: 노출·접근과 사용·가치의 개선 방향"),
    )):
        _callout(slides[1], .55, 2.05 + i * 1.09, 6.15, title, body)
    _table(slides[1], ["측정 성격", "항목", "API 판정"], _nature_rows(report), (1.43, .56, 3.55),
           x=7.15, height=.60, size=12)
    _callout(slides[1], 7.15, 4.65, 5.54, "측정 범위", f"{n}개 중 {sum(x.score is not None for x in items)}개 판정")
    _foot(slides[1], "데이터 → 의미 → 시사점 → 개선. 인터뷰·문서 실사·수동 점수·보정은 사용하지 않음.")

    _headline(slides[2], f"지원 범위와 분모를 구분합니다. 관측 등록 패키지: {len(report.agents) if report.agents else '미확인'}.")
    _heading(slides[2], "I. 플랫폼과 수집 경로", w=7.0)
    _heading(slides[2], "II. 분모 분류", x=8.12, w=4.5)
    _table(slides[2], ["플랫폼", "수집 경로", "관측 건수", "대상 항목"],
           [[_fit(name, 29), _fit(method, 26), str(count) if count is not None else "미확인",
             str(total) if total is not None else "미확인"] for _, name, method, count, total in report.platforms],
           (2.57, 2.45, 1.03, 1.10), height=.47, size=11.5)
    _table(slides[2], ["분모 분류", "항목"], [[kind, str(len(report.items(codes)))] for kind, codes in UNITS.items()],
           (3.77, .70), x=8.12, height=.47, size=11.5)
    _foot(slides[2], f"{timestamp} · 증적 참조 {report.evidence_count if report.evidence_count is not None else '미확인'}"
                    " · 미지원 플랫폼 공란은 0개 에이전트를 뜻하지 않음. 비용과 구독 건수는 합산하지 않음.")

    _headline(slides[3], f"전체 자동 판정 {summary}. 평균과 함께 목표 미만 및 미확인 분포를 확인합니다.")
    _heading(slides[3], "I. 생명주기 단계별 판정 맵", w=7.1)
    _heading(slides[3], "II. 관리 질문별 편차", x=7.68, w=5.0)
    for i, (prefix, title) in enumerate(STAGES.items()):
        members = [item for item in items if item.code.startswith(prefix)]
        y = 2.05 + i * .61
        _text(slides[3], .55, y, .73, .37, title, size=12, bold=True)
        for j, item in enumerate(members):
            x = 1.33 + j * min(.42, 4.73 / max(len(members), 1))
            _box(slides[3], x, y + .03, .37, .30, LEVEL_COLORS.get(item.score, "D7DFE6"))
            _text(slides[3], x, y + .03, .37, .30, item.suffix, size=10,
                  color="FFFFFF" if item.score else INK)
        _text(slides[3], 6.08, y, 1.31, .37, band(members)[0], size=12, bold=True)
    _table(slides[3], ["관리 질문", "평균", "목표 미만", "미확인"],
           [[name, avg, str(gaps), str(unknown)] for name, codes in QUESTIONS.items()
            for avg, gaps, unknown in (band(report.items(codes)),)],
           (2.13, .76, 1.01, .82), x=7.68, height=.57, size=11)
    distribution = Counter(item.score for item in items)
    _callout(slides[3], 7.68, 5.75, 4.72, "판정 분포",
             " · ".join(f"L{i} {distribution[i]}" for i in range(1, 6)) + f" · 미확인 {distribution[None]}")
    _foot(slides[3], "평균은 판정된 항목만 포함. 목표 미만 = L1~L2. 칸 = SY 끝 두 자리. 빨강 L1 · 갈색 L2 · 청록 L3 · 파랑 L4~L5 · 회색 미확인.")

    _headline(slides[4], "같은 관리 질문 안에서도 기록의 존재, 통제 설정, 사용 관측은 서로 다른 의미입니다.")
    rows = []
    for name, codes in QUESTIONS.items():
        group = report.items(codes)
        avg, gaps, unknown = band(group)
        rows.append([name, *["  ".join(f"{item.suffix}/{level(item.score)}" for item in group if item.nature == nature)
                             for nature in ("자동 기록형", "설정 · 입력형", "사용 관측형")],
                     f"{avg}\n미달 {gaps} · 미확인 {unknown}"])
    _table(slides[4], ["관리 질문", "자동 기록형", "설정 · 입력형", "사용 관측형", "API 판정"],
           rows, (2.12, 3.43, 3.23, 1.32, 2.10), height=.77, size=11.5)
    _foot(slides[4], "측정 성격은 이 보고서의 분석 분류이며 점수 가중치가 아님. 항목명과 한계는 부록 A1~A3 참조.")

    _headline(slides[5], "등록에서 비용까지 이어지는 항목을 함께 봅니다. 연결 구조만으로 인과를 확정하지 않습니다.")
    _heading(slides[5], "I. 통제 체인", w=7.3)
    _heading(slides[5], "II. 항목을 함께 읽는 방법", x=8.31, w=4.5)
    _table(slides[5], ["고리", "코드", "관측 결과 (코드 순서)"],
           [[chain, " · ".join(codes), " | ".join(
               f"{level(item.score)} {item.amount}" if item else "미확인"
               for item in (report.metrics.get(code) for code in codes)
           )] for chain, codes in CHAIN],
           (1.26, 2.67, 3.46), height=.52, size=10.4)
    for i, (title, detail) in enumerate((
        ("전제", "신원 연결과 정책 대상 여부를 구분"),
        ("수단과 적용", "차단 상태 기록과 공개 범위 제한을 비교"),
        ("위험 중첩", "같은 등록 패키지에 공백이 겹치는지 확인"),
        ("교차 확인", "운영 지표 가용성과 세션·사용자를 구분"),
    )):
        _callout(slides[5], 8.31, 2.0 + i * .94, 4.33, title, detail)
    _foot(slides[5], "고리별 판정은 서로 다른 분모를 평균해 한 등급으로 만들지 않음. 각 코드의 원천 범위를 함께 확인.")

    _headline(slides[6], "단일 항목은 확인된 상태를, 복합 지표는 같은 대상에서 겹친 공백을 보여 줍니다.")
    _heading(slides[6], "I. 단일 항목 해석", w=4.0)
    _heading(slides[6], "II. 결합 결과", x=5.10, w=7.6)
    for i, (title, detail) in enumerate((
        ("0% · L1", "확인 대상에서 조건 충족 기록 없음"),
        ("0% 초과 ~ 100% 미만 · L2~L4", "부분 충족. 원인은 단일 지표로 판단 불가"),
        ("100% · L5", "측정 조건 충족. 통제 실효성은 미검증"),
        ("미확인", "필수 필드·대상·결합 키 미확보. 0점 아님"),
    )):
        _callout(slides[6], .55, 2.0 + .98 * i, 4.22, title, detail)
    _table(slides[6], ["복합 지표", "결합 조건", "확인 결과"],
           [[item.name, item.formula, item.text] for item in joins]
           + [["비용 귀속 격차", "예산 구성과 Agent 귀속은 별도 분모",
               f"{_metric_value(report.metrics.get('OT-SY-38'))} / {_metric_value(report.metrics.get('OT-SY-36'))}"]],
           (2.35, 3.05, 2.15), x=5.10, height=.56, size=10.8)
    _foot(slides[6], "분모는 결합 조건을 판정할 수 있는 대상. 연결되지 않거나 값이 없는 대상은 ‘미확인’으로 분리.")

    _headline(slides[7], "동일 패키지 식별자로 핵심 항목을 결합합니다. 이름이나 소속 계정만으로 연결하지 않습니다.")
    _patterns(slides[7], report.agents)
    _foot(slides[7], "+ 충족 · - 미충족 · ? 미확인 · 제외 계산 제외. 공백은 확인된 미충족 수만 집계. 전체 패턴은 노트 참조.")

    _headline(slides[8], "관리 질문 하나를 근거, 결합 결과, 해석 한계, 조치 제안으로 연결합니다.")
    _heading(slides[8], "I. 작성 순서", w=4.25)
    _heading(slides[8], "II. 관리 질문별 분석 후보", x=5.10, w=7.6)
    for i, (title, detail) in enumerate((
        ("① 데이터 현황", "API 충족률·분자·분모·판정·기준선"),
        ("② 복합 지표", "동일 등록 패키지 단위로만 대사"),
        ("③ 의미와 한계", "무엇이 확인됐고 무엇은 검증이 필요한지 구분"),
        ("④ 개선 방향", "Step 1~3과 검토할 담당 역할을 제안"),
    )):
        _callout(slides[8], .55, 2.0 + .98 * i, 4.22, title, detail)
    _table(slides[8], ["분석 단위", "핵심 코드", "보조 지표"],
           [["U1 자산 식별", "DM-SY-03 · DM-SY-04 · BI-SY-17", "식별 완결"],
            ["U2 노출 · 접근", "OE-SY-33 · BI-SY-19 · DS-SY-05", "공개 우선 점검"],
            ["U3 신원 · 책임", "OE-SY-24 · DP-SY-23 · OE-SY-31", "정책 대상 미포함"],
            ["U4 사용 · 품질", "OT-SY-39 · OT-SY-41 · OT-SY-40", "세션 집합 내 사용자·예외"],
            ["U5 가치 · 비용", "OT-SY-36 · OT-SY-38", "비용 귀속 격차"],
            ["U6 기록 · 보존", "OE-SY-30 · OE-SY-26", "지역·보존과 변경 이력"]],
           (1.66, 3.23, 2.66), x=5.10, height=.56, size=11)
    _foot(slides[8], "조치 우선순위 및 담당 역할은 제안. 확인하지 않은 절차 부재·승인·책임 확정을 보고하지 않음.")

    _headline(slides[9], f"공개 우선 점검 후보: {len(joins[2].yes)}건 확인 · {joins[2].unknown}건 미확인."
                         if joins[2].evaluated else "공개 우선 점검 후보 미확인. 등록 패키지별 결합 근거를 추가 확인합니다.")
    _heading(slides[9], "I. 수단과 적용 상태", w=7.5)
    _heading(slides[9], "II. 의미와 개선 방향", x=8.2, w=4.6)
    _bar_table(slides[9], report, EXPOSURE)
    for index, (title, detail) in enumerate((
        ("확인된 후보", f"전체 공개와 책임·인증 공백 대사: {joins[2].text}"),
        ("해석 한계", "전체 공개는 정책 위반이 아님. 연결 불가 인증 기록은 미확인."),
        ("Step 1 · 보안 및 플랫폼 운영", "소유자·인증 근거와 공유 대상의 적정성을 검토하고, 필요한 제한을 적용."),
    )):
        _callout(slides[9], 8.2, 2.05 + index * 1.10, 4.49, title, detail)
    _foot(slides[9], "막대 = API 충족률, 기준선 = 해당 항목의 L3 하한. 전체 공개 판정과 실제 차단·승인은 별개.")
    note_items[9] = [report.metrics[code] for code in EXPOSURE if code in report.metrics]

    _headline(slides[10], f"세션 관측 대상 중 활성 사용자 확인: {joins[4].text}. 비용 귀속은 별도 단위입니다.")
    _heading(slides[10], "I. 운영 지표와 비용 기록", w=7.5)
    _heading(slides[10], "II. 의미와 개선 방향", x=8.2, w=4.6)
    _bar_table(slides[10], report, USAGE)
    for index, (title, detail) in enumerate((
        ("운영 품질", f"세션 관측 대상 중 예외 0: {joins[5].text}. 오류율·원인은 의미하지 않음."),
        ("Step 2 · 운영 및 서비스 책임자", "세션과 실제 활성 사용자 정의를 정리하고 테스트 호출과 구분."),
        ("Step 3 · FinOps", "확인된 비용 단위와 연결 키로 귀속 범위를 검증. 예산 경보는 비용 귀속 증거가 아님."),
    )):
        _callout(slides[10], 8.2, 2.05 + index * 1.10, 4.49, title, detail)
    _foot(slides[10], "세션 0은 관측 기간 값이며 휴면·폐기를 뜻하지 않음. 예외 미반환은 0 또는 예외 발생으로 해석하지 않음.")
    note_items[10] = [report.metrics[code] for code in USAGE if code in report.metrics]

    _text(slides[11], .87, 3.02, 11.5, .59, f"System 증적 {n}개 항목 해석 사전", size=26, color="FFFFFF")
    questions = tuple(QUESTIONS)
    for index, groups in enumerate((questions[:1], questions[1:3], questions[3:]), 12):
        note_items[index] = _dictionary(slides[index], groups, report)
        _headline(slides[index], _bands(note_items[index]))

    for index, slide in enumerate(slides):
        section = note_items.get(index, items if index in range(1, 7) else [])
        lines = [TITLES[index], f"원천: 동일 실행의 결과 Excel / {timestamp}",
                 "자동 판정·충족률만 사용. 인터뷰·문서 실사·수동 점수 및 보정 없음.", *note_extra.get(index, [])]
        for item in section:
            lines.append(f"{item.code} {item.title}: {level(item.score)} · {_metric_value(item)} | "
                         f"{item.reference} | {item.limit or item.purpose} {item.reason}".strip())
        if index in (6, 9, 10):
            selected = joins if index == 6 else joins[2:3] if index == 9 else joins[4:]
            for item in selected:
                lines.append(f"{item.name}: {item.formula}; {item.text}; 확인 대상 별칭: {', '.join(item.yes) or '없음'}")
            lines.append(f"별칭·결합 근거: p.7 노트 및 {EVIDENCE}!C:L 참조")
        if index == 7:
            for agent in report.agents:
                states = " · ".join(f"{code}: {state}" for code, state in agent.states.items())
                refs = ", ".join(f"{code}→{EVIDENCE}!C{row}:L{row}" for code, row in agent.rows.items())
                if agent.identity_row is not None:
                    refs += f", ID 대사→8a_수집 Raw 데이터!E{agent.identity_row}:K{agent.identity_row}"
                lines.append(f"{agent.alias} · {agent.platform} | {states} | {refs}")
        frame = slide.notes_slide.notes_text_frame
        if frame is None:
            raise ValueError(f"{TITLES[index]}: 발표자 노트 자리표시자가 없습니다.")
        frame.text = "\n".join(lines)
