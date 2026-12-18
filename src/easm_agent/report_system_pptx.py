"""Fill the approved System Evidence report template from workbook-backed results.

The template's masters, layouts and shape geometry are reused; this module only replaces text,
level colors, bar widths, table cells and agent dots by shape ID. Manual inputs (interviews,
document review) are never read, so process-linkage rows are shown as not linked.
"""

from __future__ import annotations

import copy
import re
from collections import Counter, defaultdict
from statistics import mean

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.shapes.autoshape import Shape
from pptx.slide import Slide
from pptx.util import Emu, Inches, Pt

from easm_agent.deck_model import round1
from easm_agent.report_pptx import add_bar, replace_text, shape
from easm_agent.report_system_data import (
    EVIDENCE,
    GRADES,
    MATRIX_CODES,
    QUESTIONS,
    STAGES,
    UNITS,
    Agent,
    Metric,
    SystemReport,
    band,
    composites,
)
from easm_agent.report_system_text import (
    CHAIN,
    CHIPS,
    DICTIONARY,
    NATURE_NAMES,
    PATH_LABELS,
    platform_short,
)

BLUE, SKY, GRAY, RED, TRACK, MID = "0070C0", "9DC3E6", "D9D9D9", "C00000", "F2F2F2", "A6A6A6"
LEVEL_STYLE = {1: (RED, "FFFFFF"), 2: (GRAY, "000000"), 3: (SKY, "000000"), 4: (BLUE, "FFFFFF"), 5: (BLUE, "FFFFFF")}
PROCESS_NOTE = "프로세스 진단 · 문서 실사 결과 미연계"
FOOTNOTE_LIMIT = "판정 : 충족률 0% L1 · 0% 초과 80% 미만 L2 · 80~90% L3(목표) · 90~100% L4 · 100% L5"
AGENT_COLUMNS = ("분류", "유형", "설명", "소유", "ID", "공개", "접근", "인증", "세션", "사용")
PATTERN_ROWS = (
    (159713, 160021), (160055, 160495), (160541, 161113), (161171, 161875), (161945, 162781),
    (162863, 163831), (163925, 165025),
)
COUNT_IDS = (165238, 165346, 165455, 165565, 165676, 165788, 165901, 166015, 166130, 166246)
EXPOSURE_ROWS = (
    ("BI-SY-14", 174417, 174430, 174690, 174717), ("OE-SY-25", 174444, 174459, 174804, 174835),
    ("OE-SY-33", 174475, None, 174934, 174969), ("BI-SY-19", 174492, None, 175080, 175119),
    ("DS-SY-05", 174510, None, 175242, 175285), ("DS-SY-08", 174529, 174549, 175420, 175467),
    ("OE-SY-27", 174570, 174592, 175614, 175665),
)
UNIT_ROWS = (
    (138650, 138692, 138735, 138779), (138824, 138870, 138917, 138965), (139014, 139064, 139115, 139167),
    (139220, 139274, 139329, 139385), (139442, 139500, 139559, 139619), (139680, 139742, 139805, 139869),
    (139934, 140000, 140067, 140135),
)


def _rgb(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def _find(slide: Slide, identifier: int):
    for target in slide.shapes:
        if target.shape_id == identifier:
            return target
    raise KeyError(f"보고서 원본 도형을 찾을 수 없습니다: {identifier}")


def _drop(slide: Slide, identifiers) -> None:
    for identifier in identifiers:
        element = _find(slide, identifier)._element
        element.getparent().remove(element)


def _put(slide: Slide, identifier: int, text: str) -> None:
    replace_text(shape(slide, identifier), text)


def _swap(slide: Slide, identifier: int, old: str, new: str) -> None:
    """Replace inside one paragraph so the other runs keep their own formatting."""
    for paragraph in _find(slide, identifier)._element.iter(qn("a:p")):
        runs = [node for node in paragraph.iter(qn("a:t"))]
        joined = "".join(node.text or "" for node in runs)
        if old not in joined:
            continue
        for node in runs:
            if node.text and old in node.text:
                node.text = node.text.replace(old, new)
                return
        runs[0].text = joined.replace(old, new)
        for node in runs[1:]:
            node.text = ""
        return
    raise ValueError(f"보고서 원본 문구가 달라졌습니다: {identifier} / {old}")


def _paint(target: Shape, fill: str | None = None, ink: str | None = None, line: str | None = None) -> None:
    if fill is not None:
        target.fill.solid()
        target.fill.fore_color.rgb = _rgb(fill)
    if ink is not None and target.has_text_frame:
        for paragraph in target.text_frame.paragraphs:
            for run in paragraph.runs:
                run.font.color.rgb = _rgb(ink)
    if line is not None:
        target.line.color.rgb = _rgb(line)
        target.line.width = Pt(.75)


def _level(target: Shape, score: int | None) -> None:
    if score is None:
        _paint(target, "FFFFFF", "7F7F7F", MID)
    else:
        fill, ink = LEVEL_STYLE[score]
        _paint(target, fill, ink)


def _bar(slide: Slide, track_id: int, fill_id: int | None, ratio: float | None, color: str) -> None:
    track = shape(slide, track_id)
    usable = ratio is not None and ratio > 0
    if fill_id is not None and not usable:
        _drop(slide, [fill_id])
        return
    if not usable:
        return
    target = shape(slide, fill_id) if fill_id is not None else add_bar(slide, track._element)
    target.left, target.top, target.height = track.left, track.top, track.height
    target.width = max(int(track.width * min(ratio, 1)), Emu(9144))
    _paint(target, color)
    target.line.fill.background()


def _unlinked(slide: Slide, identifiers) -> None:
    for identifier in identifiers:
        target = shape(slide, identifier)
        replace_text(target, "미연계", size=7)
        target.text_frame.margin_left = target.text_frame.margin_right = 0
        _paint(target, "FFFFFF", "7F7F7F", MID)


def _pct(part: float, whole: float) -> str:
    return f"{round(part / whole * 100)}%" if whole else "-"


def _ratio(item: Metric | None) -> float | None:
    if item is None or item.numerator is None or not item.denominator:
        return None
    return item.numerator / item.denominator


def _score(item: Metric | None) -> int | None:
    return item.score if item is not None else None


def _label(item: Metric | None) -> str:
    return item.label if item is not None else "미확인"


def _short(item: Metric | None) -> str:
    return item.short if item is not None else "미확인"


def _fmt(value: float | int | None) -> str:
    return f"{value:g}" if value is not None else "미확인"


def _codes(codes: list[str]) -> str:
    result, previous = [], ""
    for code in codes:
        head, _, tail = code.rpartition("-")
        result.append(tail if head == previous else code)
        previous = head
    return " · ".join(result)


def _names(items: list[Metric], limit: int = 5) -> str:
    return " · ".join(DICTIONARY[item.code][0] for item in items[:limit])


def _by_platform(agents: list[Agent]) -> str:
    counts = Counter(platform_short(agent.platform) for agent in agents)
    return " · ".join(f"{name} {count}" for name, count in counts.most_common())


def _table(slide: Slide, identifier: int):
    target = _find(slide, identifier)
    if not target.has_table:
        raise ValueError(f"보고서 원본 표가 아닙니다: {identifier}")
    return target.table


def _resize(table, rows: int) -> None:
    """Keep the header and the closing row; add or drop body rows in between."""
    while len(table.rows) < rows:
        table._tbl.insert(len(table._tbl.tr_lst) - 1, copy.deepcopy(table._tbl.tr_lst[1]))
    while len(table.rows) > rows:
        table._tbl.remove(table._tbl.tr_lst[1])


def _is_oval(target) -> bool:
    return (isinstance(target, Shape) and target.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE
            and target.auto_shape_type == MSO_SHAPE.OVAL)


class Deck:
    def __init__(self, report: SystemReport, customer: str) -> None:
        self.report = report
        self.customer = customer
        self.metrics = report.metrics
        self.items = list(report.metrics.values())
        scores = [item.score for item in self.items if item.score is not None]
        self.scored = len(scores)
        self.avg = f"L{round1(mean(scores)):.1f}" if scores else "미확인"
        self.low = sum(score < 3 for score in scores)
        self.groups = [(name, report.items(codes)) for name, codes in QUESTIONS.items()]
        self.composites = composites(report.agents)
        self.agents = report.agents

    def m(self, code: str) -> Metric | None:
        return self.metrics.get(code)

    def distribution(self) -> dict[str, int]:
        counts = Counter(item.score for item in self.items)
        return {"45": counts[4] + counts[5], "3": counts[3], "2": counts[2], "1": counts[1], "none": counts[None]}

    def nature(self, name: str) -> list[Metric]:
        return [item for item in self.items if item.nature == name]

    def above_target(self) -> bool:
        return self.avg != "미확인" and float(self.avg[1:]) >= 3

    def reconcile(self) -> tuple[list[str], list[str]]:
        """Compare this deck's tallies with the workbook's saved aggregates (3_SE average and distribution)."""
        summary, dist = self.report.summary, self.distribution()
        scores = [item.score for item in self.items if item.score is not None]
        lines, problems = [], []
        average = summary.get("average")
        if average is not None and scores:
            lines.append(f"평균 {mean(scores):.2f} / Excel {GRADES}!D56 {average:.2f}")
            if abs(average - mean(scores)) > .01:
                problems.append("평균")
        for key, label in (("L1", "1"), ("L2", "2"), ("L3", "3"), ("L45", "45")):
            if summary.get(key) is not None:
                lines.append(f"{key} {dist[label]} / Excel {summary[key]:g}")
                if summary[key] != dist[label]:
                    problems.append(key)
        diverged = [item.code for item in self.items if item.final is not None and item.score is not None and item.final != item.score]
        if diverged:
            lines.append(f"수동 점수 반영으로 Excel 최종 판정과 API 등급이 다른 항목: {', '.join(diverged)}")
            problems.append("수동 점수 반영 " + str(len(diverged)) + "개")
        return lines, problems


def _notes(slide: Slide, title: str, deck: Deck, lines: list[str]) -> None:
    if not slide.has_notes_slide:
        return
    frame = slide.notes_slide.notes_text_frame
    if frame is None:
        raise ValueError(f"{title}: 발표자 노트 자리표시자가 없습니다.")
    moment = deck.report.collected_at
    stamp = moment.strftime("%Y-%m-%d %H:%M") if moment else "수집 시각 미확인"
    header = [title, f"원천: 동일 실행의 결과 Excel (수집 {stamp})",
              "자동 판정 · 충족률만 사용. 인터뷰 · 문서 실사 · 수동 점수는 사용하지 않음.", ""]
    frame.text = "\n".join(header + lines)


def _metric_lines(items: list[Metric | None]) -> list[str]:
    return [
        f"{item.code} {item.title}: {item.label} · {item.amount} | {item.reference} | {item.limit or item.purpose} {item.reason}".strip()
        for item in items if item is not None
    ]


def _composite_lines(deck: Deck, selected: slice = slice(None)) -> list[str]:
    return [
        f"{item.name}: {item.formula}; {item.text}; 확인 대상 별칭: {', '.join(item.yes) or '없음'}"
        for item in deck.composites[selected]
    ]


def _cover(slide: Slide, deck: Deck) -> None:
    _put(slide, 44723, deck.customer)
    _put(slide, 44735, "System 증적 분석 결과")
    _put(slide, 44748, "- AI Agent Governance Readiness 진단 · System 증적 결과 보고 -")
    moment = deck.report.collected_at
    _put(slide, 44762, f"{moment.year}년 {moment.month}월 {moment.day}일" if moment else "수집 시각 미확인")
    _drop(slide, [137822])


def _flow(slide: Slide, deck: Deck) -> None:
    records, settings, observed = (deck.nature(name) for name in ("자동 기록형", "설정 · 입력형", "사용 관측형"))
    record_top = sum(item.score == 5 for item in records)
    low_settings = sum(item.score is not None and item.score < 3 for item in settings)
    low_observed = sum(item.score is not None and item.score < 3 for item in observed)
    strong = bool(records) and record_top >= .8 * len(records) and low_settings >= .3 * max(len(settings), 1)
    if strong:
        message = ("기록은 자동, 통제는 수동\n시스템은 Agent를 빠짐없이 '기록'하지만 공개 범위 · 신원 정책 · 비용 귀속처럼 "
                   "사람이 정해야 하는 값이 비어, 기록이 '통제'로 이어지지 않는 상태")
        close = "→ 보고 결론 : 기록을 통제로 연결하는\n    Step 1~3 개선 방향"
    else:
        message = "자동 기록과 설정 · 입력의 결과가 항목별로 다름\n측정 성격별 판정 분포를 항목 단위로 확인"
        close = "→ 보고 결론 : 미충족 항목 중심의\n    Step 1~3 개선 방향"
    _put(slide, 138127, message)
    _put(slide, 138355, close)
    _put(slide, 138152, f"자동 기록형 {len(records)}개")
    _put(slide, 138178, f"L5 {record_top}개 ({_pct(record_top, len(records))})")
    _put(slide, 138205, f"설정 · 입력형 {len(settings)}개")
    _put(slide, 138233, f"L1~L2 {low_settings}개 ({_pct(low_settings, len(settings))})")
    _put(slide, 138262, f"사용 관측형 {len(observed)}개")
    _put(slide, 138292, f"L1~L2 {low_observed}개 ({_pct(low_observed, len(observed))})")
    _swap(slide, 138058, " (가설)", "")
    _swap(slide, 137863, "예시 ①", "①")
    _swap(slide, 137863, "예시 ②", "②")
    _put(slide, 138388, "1) 측정 성격(자동 기록형 · 설정 · 입력형 · 사용 관측형)은 System 항목의 수집 특성에 따른 분석 분류\n"
                        "2) 판정은 동일 실행 결과 Excel의 API 충족률 기준이며 인터뷰 · 문서 실사 결과는 포함하지 않음")
    _notes(slide, "1. System 증적 보고 구성", deck, _metric_lines(deck.items))


def _platforms(slide: Slide, deck: Deck) -> None:
    report = deck.report
    supported = [row for row in report.platforms if row[4]]
    missing = [row for row in report.platforms if not row[4]]
    rows = []
    for _, name, kind, method, count, items in supported:
        rows.append([platform_short(name), f"{kind.replace(' ', '')} · {PATH_LABELS.get(method, method)}",
                     f"{count:g}", _fmt(items) + "개"])
    if missing:
        names = [row[1].replace(" Enterprise", "") for row in missing]
        names[-1] += " Ent." if missing[-1][1].endswith(" Enterprise") else ""
        rows.append([" · ".join(names), f"{missing[0][2].replace(' ', '')} · {PATH_LABELS.get(missing[0][3], missing[0][3])}",
                     "-", f"{sum(row[5] or 0 for row in missing):g}개"])
    total = sum(row[4] or 0 for row in report.platforms)
    rows.append([f"합계 ({len(report.platforms)}개 플랫폼)", "Agent 365 등록부 기준", f"{total:g}", f"{len(deck.items)}개"])
    table = _table(slide, 9)
    _resize(table, len(rows) + 1)
    for index, values in enumerate(rows, 1):
        for column, value in enumerate(values):
            replace_text(table.cell(index, column), value)
    _put(slide, 31839, f"Agent 365 등록부를 공통 기준으로 {len(supported)}개 지원 플랫폼의 Agent(등록 패키지) {total:g}개를 API로 수집했으며, "
                       f"{len(deck.items)}개 항목의 측정 단위가 {len(UNITS)}종으로 달라 '무엇을 분모로 본 결과인지'를 함께 읽어야 함")
    _put(slide, 138457, f": {len(report.platforms)}개 플랫폼 · {len(deck.items)}개 항목 · {len(UNITS)}종 측정 단위")
    _put(slide, 138530, f"수집 대상 플랫폼 ({len(report.platforms)}개) · 수집 경로")
    sizes = {name: len(report.items(codes)) for name, codes in UNITS.items()}
    basis = {"등록 Agent": "DM-SY-01", "외부 연결 Agent": "DM-SY-02", "구독 · 비용": "OT-SY-38",
             "Power Platform 환경": "DS-SY-05", "도구 · 커넥터 카탈로그": "BI-SY-19"}

    def detail(name: str) -> str:
        item = deck.m(basis.get(name, ""))
        if item is None or not item.denominator:
            return ""
        return f" (구독 {item.denominator:g}개 · USD)" if name == "구독 · 비용" else f" ({item.denominator:g}개)"

    ordered = sorted(sizes.items(), key=lambda entry: -entry[1])
    top = max(sizes.values())
    for (name, count), (label_id, track_id, fill_id, value_id) in zip(ordered, UNIT_ROWS, strict=True):
        _put(slide, label_id, f"{name}{detail(name)}")
        _bar(slide, track_id, fill_id, count / top, BLUE if count == top else MID)
        track = shape(slide, track_id)
        shape(slide, value_id).left = track.left + int(track.width * count / top) + Inches(.05)
        _put(slide, value_id, f"{count}개")
    moment, evidence = report.collected_at, report.evidence_count
    second = (f"2) 수집 {moment:%Y.%m.%d} · 증적 {evidence:,.0f}건(화면 캡처 + CSV) · 측정 항목 = 플랫폼별 수집 대상 항목 수({len(deck.items)}개 중)"
              if moment and evidence is not None else f"2) 측정 항목 = 플랫폼별 수집 대상 항목 수({len(deck.items)}개 중)")
    _put(slide, 140564, f"1) {FOOTNOTE_LIMIT}, 조회 실패 · 분모 없음은 '미확인'으로 분리\n{second}")
    _put(slide, 184404, f"결과는 '관측 범위' 기준\n수집기 미지원 {len(missing)}개 플랫폼은 {len(deck.items)}개 중 0개 측정 - "
                        f"전사 총량이 아닌 등록부에 보이는 {total:g}개의 상태")
    _put(slide, 184407, f"{len(deck.items)}개 중 {top}개만 같은 분모\n나머지 {len(deck.items) - top}개는 리소스 · 환경 · 카탈로그 · "
                        "비용 단위 - 단순 합산 대신 관리 질문별로 해석")
    _notes(slide, "2. 수집 대상 및 방식", deck,
           [f"{name}: {count}개 항목 ({UNITS[name]})" for name, count in ordered]
           + [f"{code} {name}: {method}, 등록 {_fmt(count)}, 측정 {_fmt(items)}" for code, name, _, method, count, items in report.platforms])


def _overview(slide: Slide, deck: Deck) -> None:
    cells = {}
    for target in slide.shapes:
        if (isinstance(target, Shape) and target.has_text_frame and re.fullmatch(r"\d\d", target.text_frame.text.strip())
                and abs(target.width - Inches(.47)) < Inches(.02)):
            cells[target.text_frame.text.strip()] = target
    for item in deck.items:
        _level(cells[item.suffix], item.score)
    for prefix, identifier in zip(STAGES, (145790, 145917, 146045, 146174, 146304, 146435), strict=True):
        _put(slide, identifier, f"평균 {band([item for item in deck.items if item.code.startswith(prefix)])[0]}")
    dist = deck.distribution()
    scored = max(deck.scored, 1)
    left, span = Inches(.43), Inches(6.07)
    for key, identifier, label in (("45", 146834, "L4~5"), ("3", 146969, "L3"), ("2", 147105, "L2"), ("1", 147242, "L1")):
        count = dist[key]
        if not count:
            _drop(slide, [identifier])
            continue
        target = shape(slide, identifier)
        target.left, target.width = left, int(span * count / scored)
        left += target.width
        if target.width < Inches(.7):
            _put(slide, identifier, str(count))
        else:
            _put(slide, identifier, f"{label}  {count}개" + (f" ({_pct(count, scored)})" if key != "1" else ""))
    unknown = f" · 미확인 {dist['none']}개 제외" if dist["none"] else ""
    _put(slide, 146700, f"판정 분포 ({deck.scored}개 · 평균 {deck.avg}{unknown})")
    ids = ((147659, 147800, 147942, 148085), (148229, 148374, 148520, 148667), (148815, 148964, 149114, 149265),
           (149417, 149570, 149724, 149879), (150035, 150192, 150350, 150509))
    rows = []
    for (name, members), (label_id, track_id, fill_id, value_id), number in zip(deck.groups, ids, "①②③④⑤", strict=True):
        avg, gaps, none = band(members)
        value = None if avg == "미확인" else float(avg[1:])
        _put(slide, label_id, f"{number} {name} ({len(members)})")
        _bar(slide, track_id, fill_id, value / 5 if value is not None else None, BLUE if value and value >= 3 else RED)
        _put(slide, value_id, f"{avg} · 미충족 {gaps}" + (f" · 미확인 {none}" if none else ""))
        rows.append((name, members, avg, gaps, value))
    record_high = sum(item.score is not None and item.score >= 4 for item in deck.nature("자동 기록형"))
    high = dist["45"]
    if high and record_high >= high / 2:
        _put(slide, 150992, f"평균 {deck.avg}은 자동 기록 항목의 효과\nL4~L5 {high}개 중 {record_high}개가 시스템이 자동으로 남기는 기록 - "
                            "종합 점수가 통제 수준을 과대 표현할 수 있음 (확인 필요)")
    else:
        _put(slide, 150992, f"평균 {deck.avg}, L4~L5 {high}개\n자동 기록 {record_high}개 포함 - 점수 구성은 관점별로 확인")
    gapped = sorted(((gaps, name) for name, _, _, gaps, _ in rows if gaps), reverse=True)
    zero = [name for name, _, _, gaps, _ in rows if not gaps]
    summary = " · ".join(f"{name} {gaps}" for gaps, name in gapped) + (f", {' · '.join(zero)}은 0" if zero else "")
    _put(slide, 151155, f"미충족 {deck.low}개는 {len(gapped)}개 관점에 집중\n{summary}" if gapped
         else "미충족 항목 없음\n모든 관점의 판정 항목이 L3 이상")
    focus = max(rows, key=lambda row: (row[3], -(row[4] if row[4] is not None else 5)))
    levels = Counter(item.score for item in focus[1])
    _put(slide, 151319, f"{focus[0]}은 평균 {focus[2]}, {len(focus[1])}개 중 {focus[3]}개 미충족\n"
                        f"L5 {levels[5]}개 · L1 {levels[1]}개 등 항목별 편차 - 평균보다 항목 단위로 확인해야 함")
    _put(slide, 31839, f"{len(deck.items)}개 평균은 {deck.avg}로 목표(L3)를 {'넘지만' if deck.above_target() else '밑돌며'} "
                       f"L1~L2 {deck.low}개({_pct(deck.low, deck.scored)})가 {', '.join(name for _, name in gapped[:4]) or '특정 관점 없이'} "
                       "영역에 있어, 종합 점수보다 분포와 관점별 편차로 읽어야 함")
    lines, problems = deck.reconcile()
    _put(slide, 151650, "1) 칸 번호 = 항목 코드의 SY 번호(예: 03 = DM-SY-03), 단계 평균 = 단계별 최종 판정 평균, 세로 파랑 선 = 목표 L3\n"
                        "2) 관점 = 41개 항목을 5개 관리 질문으로 재분류한 분석 기준(p.4) · 판정되지 않은 항목은 평균에서 제외"
         + (f" · Excel 집계와 다름: {', '.join(problems)}" if problems else ""))
    _notes(slide, "3. 종합 현황", deck, ["Excel 집계 대조: " + (" | ".join(lines) or "대조할 저장 집계 없음")] + _metric_lines(deck.items))


def _structure(slide: Slide, deck: Deck) -> None:
    chips = {target.text_frame.text.strip(): target for target in slide.shapes
             if isinstance(target, Shape) and target.has_text_frame and target.text_frame.text.strip() in CHIPS
             and abs(target.height - Inches(.21)) < Inches(.02)}
    if set(chips) != set(CHIPS):
        raise ValueError("보고서 원본의 항목 칩이 달라졌습니다.")
    by_suffix = {item.suffix: item for item in deck.items}
    for label, suffix in CHIPS.items():
        _level(chips[label], by_suffix[suffix].score)
    for (_, members), identifier in zip(deck.groups, (152412, 152993, 153528, 154095, 155138), strict=True):
        avg, gaps, _ = band(members)
        _put(slide, identifier, f"{avg}\n미충족 {gaps}/{len(members)}")
    records, settings, observed = (deck.nature(name) for name in ("자동 기록형", "설정 · 입력형", "사용 관측형"))
    for identifier, group, name in ((151895, records, "자동 기록형"), (151908, settings, "설정 · 입력형"), (151922, observed, "사용 관측형")):
        _put(slide, identifier, f"{name} ({len(group)})")
    top = sum(item.score == 5 for item in records)
    _put(slide, 155303, (f"{len(records)}개 모두 L5" if top == len(records) else f"L5 {top}/{len(records)}개") + "\n등록 · 상태 · 이력은 자동으로 남음")
    low_settings = [item for item in settings if item.score is not None and item.score < 3]
    names = _names(sorted(low_settings, key=lambda item: item.score or 0), 3)
    _put(slide, 155387, f"{len(low_settings)}개 L1~L2 ({_pct(len(low_settings), len(settings))})\n" + (f"{names} 미충족" if names else "미충족 없음"))
    low_observed = [item for item in observed if item.score is not None and item.score < 3]
    same = len({item.score for item in observed}) == 1 and bool(observed)
    _put(slide, 155472, (f"{len(observed)}개 모두 L{observed[0].score}" if same else f"{len(low_observed)}/{len(observed)}개 L1~L2")
         + "\n사용 근거 " + ("부족" if low_observed else "확인"))
    _put(slide, 155558, f"{deck.avg}\n미충족 {deck.low}")
    weak = len(low_settings) + len(low_observed)
    strong = bool(records) and top >= .8 * len(records) and weak >= .3 * (len(settings) + len(observed))
    _put(slide, 155645, "→ 보고 포인트 : '기록은 충분, 통제 설정과 사용 관측이 공백' - 관리 질문별로 미충족 항목을 단위 분석(p.8~10)" if strong
         else f"→ 보고 포인트 : 미충족 {deck.low}개 항목을 관리 질문별로 단위 분석(p.8~10)")
    _put(slide, 31839, f"{len(deck.items)}개 항목은 5개 관리 질문으로 묶이며, 시스템이 자동으로 남기는 '기록형' {len(records)}개는 "
                       f"{'모두 L5' if top == len(records) else f'L5가 {top}개'}이고, '설정형'과 '관측형'의 L1~L2는 {weak}개임")
    _put(slide, 155733, "1) 칸 = 항목 약칭(코드 · 정의는 Appendix A1~A3), 색 = 판정 수준 · 측정 성격은 System 항목의 수집 특성에 따른 분석 분류\n"
                        "2) 흰색 칸 = 조회 실패 · 분모 없음(미확인), 평균 · 미충족 집계에서 제외")
    _notes(slide, "4. 41개 항목 구조", deck, _metric_lines(deck.items))


def _chain(slide: Slide, deck: Deck) -> None:
    boxes = (156188, 156473, 156767, 157070, 157382, 157703)
    chips = (156282, 156570, 156867, 157173, 157488, 157812)
    for (_, entries), box_id, chip_id in zip(CHAIN, boxes, chips, strict=True):
        found = [(label, deck.m(code), code) for label, code in entries]
        _put(slide, box_id, "\n".join([f"{label}  {_short(item)}" for label, item, _ in found] + [_codes([code for *_, code in found])]))
        scores = [_score(item) for _, item, _ in found]
        chip = shape(slide, chip_id)
        if 1 in scores:
            _put(slide, chip_id, "단절")
            _paint(chip, RED, "FFFFFF")
        elif None in scores:
            _put(slide, chip_id, "미확인")
            _paint(chip, "FFFFFF", "7F7F7F", MID)
        elif all(score == 5 for score in scores):
            _put(slide, chip_id, "정착")
            _paint(chip, BLUE, "FFFFFF")
        else:
            _put(slide, chip_id, "부분")
            _paint(chip, GRAY, "000000")
    identity, policy = deck.m("DP-SY-23"), deck.m("OE-SY-31")
    block, public = deck.m("BI-SY-14"), deck.m("OE-SY-33")
    metrics, sessions, users = deck.m("OE-SY-32"), deck.m("OT-SY-39"), deck.m("OT-SY-41")
    risk, gap = deck.composites[1], deck.composites[2]
    rows = [
        (f"Entra ID {_short(identity)} → 조건부 접근 {_short(policy)}",
         "ID는 있으나 정책 대상 아님" if _ratio(identity) and not _ratio(policy) else "앞 항목과 뒤 통제의 충족 범위 비교"),
        (f"차단 기록 {_short(block)} ↔ 공개 제한 {_short(public)}",
         "수단은 있으나 적용 안 함" if (_score(block) or 0) >= 4 and (_score(public) or 5) <= 2 else "수단 기록과 적용 범위 비교"),
        (f"소유자 · 신원 동시 공백 {risk.text} · 공개 우선 점검 {gap.text}", "같은 Agent에 공백이 겹치는지 확인 (p.7)"),
        (f"지표 {_short(metrics)} ↔ 세션 {_short(sessions)} · 사용자 {_short(users)}",
         "지표는 있으나 실사용 미확인" if (_score(metrics) or 0) >= 4 and (_score(users) or 5) <= 2 else "같은 사실을 다른 항목으로 확인"),
    ]
    table = _table(slide, 4)
    replace_text(table.cell(0, 2), "대표 조합 → 결과")
    for index, (example, reading) in enumerate(rows, 1):
        replace_text(table.cell(index, 2), example)
        replace_text(table.cell(index, 3), reading)
    _put(slide, 158035, "1) 정착 = 체인 내 항목 모두 L5, 부분 = L2~L3 혼재, 단절 = 0% 항목 포함 · 괄호는 항목 코드\n"
                        "2) 미확인 = 조회 실패 · 분모 없음, 항목별 분모(Agent · 환경 · 카탈로그)가 다름")
    _notes(slide, "5. 항목 간 관계", deck, _metric_lines([deck.m(code) for _, entries in CHAIN for _, code in entries])
           + _composite_lines(deck, slice(1, 3)))


def _single(slide: Slide, deck: Deck) -> None:
    def example(items: list[Metric], limit: int) -> str:
        return " · ".join(f"{DICTIONARY[item.code][0]} {item.short}" for item in items[:limit]) or "해당 항목 없음"

    settled = [item for item in deck.items if item.score == 5]
    preferred = [item for code in ("DM-SY-01", "BI-SY-12", "OE-SY-26", "BI-SY-14", "BI-SY-16")
                 for item in [deck.m(code)] if item is not None and item.score == 5]
    _put(slide, 158610, f"기준 · 설정 자체가 없음\n예) {example([i for i in deck.items if i.score == 1], 4)}\n→ 정책 · 기준 수립 (즉시 조치 대상)")
    _put(slide, 158847, f"플랫폼 · 담당자별로 기준이 다름\n예) {example([i for i in deck.items if i.score in (2, 3)], 3)}\n→ 입력 기준 표준화 · 필수값 지정")
    _put(slide, 159088, f"자동 기록 또는 기본값으로 충족\n예) {example(preferred or settled, 3)}\n→ 유의 : 기록 존재 ≠ 통제 작동")
    c = deck.composites
    meanings = (
        f"완결 {len(c[0].yes)}개 외에는 식별 정보 부족" if c[0].yes else "용도 · 위험 판단 정보 없음",
        "사고 시 책임자 공백" if c[1].yes else "공백 동시 발생 없음 (확인된 범위)",
        "우선 점검 대상 특정 (p.9)" if c[2].yes else "우선 점검 대상 없음 (확인된 범위)",
        "ID는 있으나 정책 대상 아님" if c[3].yes else "정책 대상 포함 확인",
        f"활성 사용자 미관측 {c[4].evaluated - len(c[4].yes)}개" if c[4].evaluated else "세션 관측 Agent 없음",
    )
    results = [item.text for item in c[:4]] + [f"{c[4].text}" + (f" ({_pct(len(c[4].yes), c[4].evaluated)})" if c[4].evaluated else "")]
    cost_a, cost_b = deck.m("OT-SY-38"), deck.m("OT-SY-36")
    results.append(f"{_short(cost_a)} vs {_short(cost_b)}")
    meanings += ("Agent별 가치 판단 불가" if (_score(cost_a) or 0) >= 4 and (_score(cost_b) or 5) <= 2 else "총액 통제와 Agent 귀속 단위 비교",)
    table = _table(slide, 6)
    replace_text(table.cell(0, 2), "결과")
    for index, (result, meaning) in enumerate(zip(results, meanings, strict=True), 1):
        replace_text(table.cell(index, 2), result)
        replace_text(table.cell(index, 3), meaning)
    _put(slide, 159335, "1) 해석 한계 : 세션 0 ≠ 휴면 · 폐기, 전체 공개 = 검토 후보(위반 단정 금지), 콘텐츠 필터 연결 ≠ 차단 테스트, 유형 기록 ≠ 위험 등급\n"
                        "2) ∧ = 모두 해당, ∨ = 하나 이상 해당 · 미확인 = 결합 근거 부족 대상(분모 제외)")
    _notes(slide, "6. 단일 · 복합 항목 해석", deck, _composite_lines(deck) + _metric_lines([cost_a, cost_b]))


def _patterns(agents: list[Agent]) -> list[tuple[str, tuple[str, ...], list[Agent]]]:
    groups: dict[tuple[str, tuple[str, ...]], list[Agent]] = defaultdict(list)
    for agent in agents:
        groups[(platform_short(agent.platform), tuple(agent.states.get(code, "?") for code in MATRIX_CODES))].append(agent)
    return sorted(((name, signature, members) for (name, signature), members in groups.items()),
                  key=lambda row: (-row[1].count("-"), -len(row[2]), row[0]))


def _describe(pattern: tuple[str, tuple[str, ...], list[Agent]]) -> str:
    name, signature, members = pattern
    missing = [AGENT_COLUMNS[i] for i, state in enumerate(signature) if state == "-"]
    unknown = [AGENT_COLUMNS[i] for i, state in enumerate(signature) if state == "?"]
    return (f"{name} {len(members)}개 : 공백 {len(missing)}개\n" + (f"미충족 {' · '.join(missing)}" if missing else "미충족 없음")
            + (f" / 미확인 {' · '.join(unknown)}" if unknown else ""))


def _matrix(slide: Slide, deck: Deck) -> None:
    agents = deck.agents
    patterns = _patterns(agents)
    shown = patterns[:len(PATTERN_ROWS)]
    label_tops = [shape(slide, label_id).top for label_id, _ in PATTERN_ROWS]
    grid: list[list[Shape]] = [[] for _ in PATTERN_ROWS]
    for target in (t for t in slide.shapes if _is_oval(t)):
        row = max(index for index, top in enumerate(label_tops) if target.top >= top - Inches(.05))
        grid[row].append(target)
    foundry_note = False
    for index, (label_id, separator_id) in enumerate(PATTERN_ROWS):
        if index >= len(shown):
            _drop(slide, [label_id, separator_id, *[oval.shape_id for oval in grid[index]]])
            continue
        name, signature, members = shown[index]
        gaps, unknown = signature.count("-"), signature.count("?")
        marker = " ¹⁾" if "?" in signature[6:8] else ""
        foundry_note = foundry_note or bool(marker)
        _put(slide, label_id, f"{name}{marker}\n×{len(members)} · 공백 {gaps}" + (f" · 미확인 {unknown}" if unknown else ""))
        middle = shape(slide, label_id).top + Inches(.20)
        for column, (target, state) in enumerate(zip(sorted(grid[index], key=lambda t: t.left), signature, strict=True)):
            size = Inches(.10) if state == "제외" else Inches(.16)
            target.width = target.height = size
            target.left, target.top = Inches(2.13 + .46 * column) - size // 2, middle - size // 2
            if state == "?":
                _paint(target, "FFFFFF", line=MID)
                continue
            _paint(target, {"+": BLUE, "-": RED}.get(state, GRAY))
            target.line.fill.background()
    totals = [sum(agent.states.get(code) == "+" for agent in agents) for code in MATRIX_CODES]
    for identifier, count in zip(COUNT_IDS, totals, strict=True):
        _put(slide, identifier, str(count))
        _paint(shape(slide, identifier), ink=RED if agents and count * 4 < len(agents) else "000000")
    _put(slide, 167210, "공백 = 미충족 수 · ○ = 미확인")
    _put(slide, 159461, f": {len(agents)}개 Agent × 핵심 10개 항목")
    _put(slide, 35778, f"I. Agent × 핵심 항목 결합 ({len(shown)}개 패턴)")
    complete = sum(all(agent.states.get(code) == "+" for code in MATRIX_CODES) for agent in agents)
    unchecked = [any(agent.states.get(code) == "?" for agent in agents) for code in MATRIX_CODES]
    empty = [AGENT_COLUMNS[i] for i, count in enumerate(totals) if count == 0 and not unchecked[i]]
    partial = [AGENT_COLUMNS[i] for i, flag in enumerate(unchecked) if flag]
    _put(slide, 167335, f"모든 항목을 충족한 Agent {complete}개\n" + (
        f"{' · '.join(empty)}은 충족한 Agent가 0개 - 개별 조치보다 공통 기준(필수값 · 공유 기본값)이 먼저" if empty
        else "충족 Agent 수가 낮은 항목부터 공통 기준을 확인") + (f" / {' · '.join(partial)}은 미확인 포함" if partial else ""))
    picks = shown[:2] + ([shown[-1] if len(shown) > 3 else shown[2]] if len(shown) > 2 else [])
    for identifier, pattern in zip((167461, 167588, 167716), picks, strict=False):
        _put(slide, identifier, _describe(pattern))
    _drop(slide, (167461, 167588, 167716)[len(picks):])
    lead = ", ".join(f"{pattern[0]} {len(pattern[2])}개(공백 {pattern[1].count('-')})" for pattern in shown[:2])
    _put(slide, 31839, f"항목 결과를 Agent 단위로 결합하면 {lead} 순으로 공백이 겹쳐 우선 점검 대상이 드러남" if shown
         else "Agent 단위 결합 근거가 없어 항목 결과만 확인")
    mark = (f"1) 접근 · 인증은 Azure AI 계정(Foundry) · Copilot 환경 단위로 평가되며 대상 식별자가 등록 패키지와 달라 연결하지 않고 미확인으로 표시 - 공식 판정은 "
            f"DS-SY-08 {_short(deck.m('DS-SY-08'))} · OE-SY-27 {_short(deck.m('OE-SY-27'))}\n" if foundry_note else "")
    hidden = len(patterns) - len(shown)
    _put(slide, 167975, f"{mark}{'2' if mark else '1'}) 열 항목의 코드 · 정의는 Appendix A1~A3 참조"
         + (f" · 그 외 {hidden}개 패턴은 노트 참조" if hidden else ""))
    notes = [f"{name} x{len(members)}: " + " · ".join(f"{code}={state}" for code, state in zip(MATRIX_CODES, signature, strict=True))
             + f" | 별칭 {', '.join(agent.alias for agent in members)}" for name, signature, members in patterns]
    for agent in agents:
        references = ", ".join(f"{code}->{EVIDENCE}!C{row}:L{row}" for code, row in agent.rows.items())
        notes.append(f"{agent.alias} · {agent.platform} | {references}")
    _notes(slide, "7. Agent 단위 결합", deck, notes)


def _format(slide: Slide, deck: Deck) -> None:
    _swap(slide, 170045, " ('노출 · 접근 : 통제 미구현')", "")
    _swap(slide, 174339, "예시는 p.9", "사례는 p.9")
    _notes(slide, "8. 단위 분석 포맷", deck, ["단위 분석 후보 6종은 관리 질문별 핵심 항목과 대표 복합 지표를 연결한 고정 구성입니다."])


def _trim(text: str) -> str:
    return re.split(r"\s+[—-]\s+", text.split("\n")[0])[0].strip()


def _exposure(slide: Slide, deck: Deck) -> None:
    for code, track_id, fill_id, value_id, chip_id in EXPOSURE_ROWS:
        item, score = deck.m(code), _score(deck.m(code))
        _put(slide, value_id, f"{item.short} ({item.percent})" if item is not None and item.percent != "미확인" else "미확인")
        _put(slide, chip_id, _label(item))
        chip = shape(slide, chip_id)
        if score is None:
            _level(chip, None)
        elif score == 1:
            _paint(chip, RED, "FFFFFF")
        elif score == 2:
            _paint(chip, TRACK, "000000")
        else:
            _paint(chip, BLUE, "FFFFFF")
        _bar(slide, track_id, fill_id, _ratio(item), RED if score == 1 else MID if score == 2 else BLUE)
    agents = deck.agents
    total = len(agents)
    public = [agent for agent in agents if agent.states.get("OE-SY-33") == "-"]
    known = [agent for agent in agents if agent.states.get("OE-SY-33") in ("+", "-")]
    no_owner = [agent for agent in public if agent.states.get("OE-SY-24") == "-"]
    no_auth = [agent for agent in public if agent.states.get("OE-SY-27") == "-"]
    unknown_auth = sum(agent.states.get("OE-SY-27") == "?" for agent in public)
    unknown_public = total - len(known)
    focus = deck.composites[2]
    _bar(slide, 175935, 175992, len(public) / total if total else None, MID)
    _bar(slide, 176169, 176230, len(no_owner) / total if total else None, RED)
    _bar(slide, 176419, 176484, len(no_auth) / total if total else None, RED)
    _put(slide, 176050, (f"{len(public)}개 (전부)" if known and len(public) == len(known) and not unknown_public
                         else f"{len(public)}개 / 확인 {len(known)}개") + (f" · 미확인 {unknown_public}" if unknown_public else ""))
    _put(slide, 176292, f"{len(no_owner)}개" + (f" - {_by_platform(no_owner)}" if no_owner else ""))
    _put(slide, 176550, f"{len(no_auth)}개" + (f" - {_by_platform(no_auth)}" if no_auth else "")
         + (f" · 미확인 {unknown_auth}" if unknown_auth else ""))
    _put(slide, 176617, f"→ 우선 점검 대상 {len(focus.yes)}개")
    for identifier in (177040, 177265):
        _put(slide, identifier, f"{_trim(shape(slide, identifier).text_frame.text)} - {PROCESS_NOTE}")
    _unlinked(slide, (176895, 177114))
    block, target, public_item, catalog, dlp = (deck.m(code) for code in ("BI-SY-14", "OE-SY-25", "OE-SY-33", "BI-SY-19", "DS-SY-05"))
    ready = (_score(block) or 0) >= 4 and (_score(target) or 0) >= 4
    open_gap = all((_score(item) or 5) <= 2 for item in (public_item, catalog, dlp))
    if ready and open_gap:
        _put(slide, 177420, f"⑥ 수단은 갖췄으나 통제 적용은 비어 있음\n차단 상태 {_short(block)} · 대상 구분 {_short(target)} 기록 대비 "
                            f"공개 제한 {_short(public_item)} · 커넥터 통제 {_short(catalog)} · DLP {_short(dlp)}")
        _put(slide, 177499, f"수단은 이미 갖춰져 있음\n차단 상태 {_short(block)} · 대상 구분 {_short(target)} 기록 - 정책 설정으로 개선 가능한 영역")
        _put(slide, 177742, "→ 갖춰진 수단을 정책 적용으로\n    연결하는 것이 1순위")
    else:
        _put(slide, 177420, f"⑥ 수단 · 적용 현황\n차단 상태 {_short(block)} · 대상 구분 {_short(target)} / 공개 제한 {_short(public_item)} · "
                            f"커넥터 통제 {_short(catalog)} · DLP {_short(dlp)}")
        _put(slide, 177499, f"수단 항목 현황\n차단 상태 {_label(block)} · 대상 구분 {_label(target)}")
        _put(slide, 177742, "→ 미충족 항목부터 정책 적용\n    범위를 확인")
    pending = f" (인증 미확인 {unknown_auth}개 별도)" if unknown_auth else ""
    if focus.evaluated:
        _put(slide, 177579, f"확인된 우선 점검 대상 {len(focus.yes)}개\n전체 공개 Agent 중 소유자 없음 {len(no_owner)}개 · "
                            f"인증 없음 {len(no_auth)}개" + (f" - 인증 미확인 {unknown_auth}개는 판정에서 제외" if unknown_auth else ""))
    else:
        _put(slide, 177579, "우선 점검 대상 미확인\n결합 근거가 부족해 대상을 특정하지 못함")
    first = (f"우선 {len(focus.yes)}개 : 소유자 · 인증 지정 후 {'재승인' if unknown_auth else '공개 범위 재승인'}" if focus.yes
             else "우선 대상 : 확인된 범위에서는 없음" if focus.evaluated else "우선 대상 : 결합 근거 확보 후 확인")
    _put(slide, 177660, f"⑦ 시사점 · 개선 방향\nStep 1(즉시) : 공유 범위 기본값 제한 · 커넥터 허용목록 · DLP 적용\n{first}"
         + (f" (미확인 {unknown_auth})" if unknown_auth else ""))
    _put(slide, 31839, f"전체 공개 제한 {_short(public_item)} · 커넥터 공개 통제 {_short(catalog)} · DLP 적용 환경 {_short(dlp)}로 노출 · 접근 통제를 확인했고, "
                       f"전체 공개 Agent 중 소유자 · 인증 공백이 겹친 {len(focus.yes) if focus.evaluated else '미확인'}개를 우선 점검 대상으로 확인{pending}")
    _put(slide, 174340, ": 수단 · 적용 · 우선 점검 대상")
    _swap(slide, 31921, "예시 ", "")
    _put(slide, 177825, "1) 전체 공개(OE-SY-33)는 검토 후보이며 정책 위반을 뜻하지 않음 - 승인 적합성은 별도 확인\n"
                        "2) 공개된 고위험 후보 = 전체 공개 ∧ (소유자 미지정 ∨ 인증 미구성) Agent · 연결 불가 항목은 미확인으로 분리")
    _notes(slide, "9. 단위 분석 ① 노출 · 접근", deck,
           _metric_lines([deck.m(code) for code, *_ in EXPOSURE_ROWS]) + _composite_lines(deck, slice(2, 3))
           + [f"{agent.alias} · {agent.platform}: 공개 {agent.states.get('OE-SY-33')}, 소유자 {agent.states.get('OE-SY-24')}, "
              f"인증 {agent.states.get('OE-SY-27')}" for agent in agents])


def _usage(slide: Slide, deck: Deck) -> None:
    registered = deck.m("DM-SY-01")
    total = registered.denominator if registered is not None else None
    metrics, sessions, users = deck.m("OE-SY-32"), deck.m("OT-SY-39"), deck.m("OT-SY-41")
    _put(slide, 178525, _fmt(total))
    _bar(slide, 178344, 178434, 1 if total else None, MID)
    for item, track_id, fill_id, value_id in ((metrics, 178710, 178804, 178899), (sessions, 179092, 179190, 179289),
                                              (users, 179490, 179592, 179695)):
        score = _score(item)
        ratio = item.numerator / total if item is not None and item.numerator is not None and total else None
        _bar(slide, track_id, fill_id, ratio, RED if score == 1 else MID if score == 2 else BLUE)
        _put(slide, value_id, f"{_short(item)} · {_label(item)}")
    exceptions = deck.m("OT-SY-40")
    rest = (sessions.numerator - exceptions.numerator
            if sessions is not None and exceptions is not None and None not in (sessions.numerator, exceptions.numerator) else None)
    _put(slide, 179799, f"세션 관측 {_fmt(sessions.numerator if sessions else None)}개 중 예외 지표 0 확인 "
                        f"{_fmt(exceptions.numerator if exceptions else None)}개 (OT-SY-40 · {_label(exceptions)})"
         + (f" → 나머지 {rest:g}개는 예외 발생 또는 미확인" if rest is not None else ""))
    real, quality = deck.composites[4], deck.composites[5]
    cost_a, cost_b = deck.m("OT-SY-38"), deck.m("OT-SY-36")
    _put(slide, 180225, f"{len(real.yes)}/{real.evaluated}\n실사용 확인율\n활성 사용자 ÷ 세션 관측" + (f" · 미확인 {real.unknown}" if real.unknown else ""))
    _put(slide, 180334, f"{len(quality.yes)}/{quality.evaluated}\n운영 품질 (예외 0)\n예외 0 Agent ÷ 세션 관측"
         + (f" · 미확인 {quality.unknown}" if quality.unknown else ""))
    _put(slide, 180444, f"{_short(cost_a)} vs {_short(cost_b)}\n비용 귀속 격차\n예산 경보(OT-SY-38) vs 귀속(OT-SY-36)")
    _unlinked(slide, (180780, 181125, 181479))
    for text_id in (181009, 181360, 181720):
        _put(slide, text_id, f"{_trim(shape(slide, text_id).text_frame.text)} - {PROCESS_NOTE}")
    _put(slide, 181965, (f"⑥ 세션 ≠ 사용 : 실사용 확인율 {len(real.yes)}/{real.evaluated}\n세션이 관측된 {real.evaluated}개 중 "
                         f"{real.evaluated - len(real.yes)}개는 활성 사용자 0 - 테스트 · 자동 호출인지 확인 필요") if real.evaluated
         else "⑥ 세션 ≠ 사용 : 실사용 확인율 미확인\n세션 관측 대상이 없어 활성 사용자와 대조하지 못함")
    _put(slide, 182089, (f"세션 관측 Agent 중 {quality.evaluated - len(quality.yes)}/{quality.evaluated}에서 예외 발생\n"
                         f"예외 지표 0은 {len(quality.yes)}개 - 발생 여부 기준이며 원인 · 오류율은 추정하지 않음") if quality.evaluated
         else "예외 지표 미확인\n세션 관측 Agent의 예외 지표가 확인되지 않음")
    if (_score(cost_a) or 0) >= 4 and (_score(cost_b) or 5) <= 2:
        _put(slide, 182214, f"총액 통제 ↔ Agent 귀속 단절\n구독 예산 · 경보는 {_label(cost_a)}이나 AI 비용의 Agent 귀속 {_short(cost_b)} - "
                            "확대 시 비용 증가 원인을 Agent별로 추적 불가")
    else:
        _put(slide, 182214, f"총액 통제 ↔ Agent 귀속\n구독 예산 · 경보 {_label(cost_a)}, AI 비용의 Agent 귀속 {_short(cost_b)} ({_label(cost_b)})")
    weak = (_score(users) or 5) <= 2 or (_score(cost_b) or 5) <= 2
    _put(slide, 31839, f"운영 지표는 {_short(metrics)}에서 수집되고 30일 세션은 {_short(sessions)}, 활성 사용자는 {_short(users)}에서 관측되며 "
                       f"AI 비용의 Agent 귀속은 {_short(cost_b)}로, '누가 얼마나 쓰고 얼마가 드는지'를 "
                       f"{'판단할 근거가 부족한 상태' if weak else '확인할 수 있는 상태'}")
    _put(slide, 177994, ": 수집 · 사용 · 비용 귀속")
    _put(slide, 178167, f"③ 핵심 · 연계 항목 현황 : 관측 깔때기 (등록 Agent {total:g}개)" if total else "③ 핵심 · 연계 항목 현황 : 관측 깔때기")
    _swap(slide, 31921, "예시 ", "")
    _swap(slide, 182340, "비용 배분(Chargeback)", "비용 배분")
    amount = f"{cost_b.denominator:.4g}" if cost_b is not None and cost_b.denominator is not None else "미확인"
    attributed = f"{cost_b.numerator:.4g}" if cost_b is not None and cost_b.numerator is not None else "미확인"
    _put(slide, 182595, "1) 세션 0은 보고 기간 내 세션 없음이며 휴면 · 폐기를 뜻하지 않음, 예외 지표는 0 여부만 확인(오류율 · 원인 추정 안 함)\n"
                        f"2) OT-SY-36 : 진단 기간 Azure AI 비용 {amount} USD 중 단일 Agent 귀속 {attributed} USD")
    _notes(slide, "10. 단위 분석 ② 사용 · 가치", deck,
           _metric_lines([deck.m(code) for code in ("OE-SY-32", "OT-SY-39", "OT-SY-41", "OT-SY-40", "OT-SY-38", "OT-SY-36")])
           + _composite_lines(deck, slice(4, 6)))


def _dictionary(slide: Slide, deck: Deck, tables: tuple[int, ...], callouts: dict[int, int]) -> list[Metric]:
    covered: list[Metric] = []
    for identifier in tables:
        table = _table(slide, identifier)
        for row in range(1, len(table.rows)):
            code = table.cell(row, 0).text_frame.text.split(" · ")[0].strip()
            item = deck.m(code)
            if item is None or code not in DICTIONARY:
                raise ValueError(f"해석 사전 표의 항목 코드를 찾을 수 없습니다: {code}")
            name, sees, caution = DICTIONARY[code]
            for column, text in enumerate((f"{code} · {item.label}", f"{name} ({item.short})", sees, caution)):
                replace_text(table.cell(row, column), text)
            covered.append(item)
    for identifier, index in callouts.items():
        name, members = deck.groups[index]
        avg, gaps, _ = band(members)
        natures = Counter(item.nature for item in members)
        missing = [item for item in members if item.score is not None and item.score < 3]
        lines = [f"{'①②③④⑤'[index]} {name}", f"{len(members)}개 · 평균 {avg} · 미충족 {gaps}"]
        if missing:
            lines.append(f"미충족 : {_names(missing, 6)}")
        lines.append("측정 성격 : " + " · ".join(f"{NATURE_NAMES[kind]} {natures[kind]}" for kind in ("자동 기록형", "설정 · 입력형", "사용 관측형")))
        _put(slide, identifier, "\n".join(lines))
    return covered


def _headline(indexes: tuple[int, ...], deck: Deck) -> str:
    parts = []
    for index in indexes:
        name, members = deck.groups[index]
        avg, gaps, _ = band(members)
        missing = [item for item in members if item.score is not None and item.score < 3]
        parts.append(f"{name} {len(members)}개는 평균 {avg}, L5 {sum(item.score == 5 for item in members)}개 · 미충족 {gaps}개"
                     + (f"({_names(missing, 4)})" if 0 < len(missing) <= 4 else ""))
    return ", ".join(parts) + " - 항목별로 '보는 것'과 '유의점'을 함께 읽어야 함"


def _appendix(slides: list[Slide], deck: Deck) -> None:
    pages = (
        (slides[12], (4,), {184468: 0}, (0,), 183119, "A1. 항목 해석 사전 (1/3)"),
        (slides[13], (5, 8), {184484: 1, 184502: 2}, (1, 2), 183669, "A2. 항목 해석 사전 (2/3)"),
        (slides[14], (5, 8), {184522: 3, 184544: 4}, (3, 4), 184251, "A3. 항목 해석 사전 (3/3)"),
    )
    for slide, tables, callouts, groups, footer, title in pages:
        covered = _dictionary(slide, deck, tables, callouts)
        _put(slide, 31839, _headline(groups, deck))
        _put(slide, footer, f"1) {FOOTNOTE_LIMIT} · 미확인 = 조회 실패 · 분모 없음")
        _notes(slide, title, deck, _metric_lines(covered))


def populate_system_deck(slides: list[Slide], report: SystemReport, customer: str) -> None:
    deck = Deck(report, customer)
    _cover(slides[0], deck)
    _flow(slides[1], deck)
    _platforms(slides[2], deck)
    _overview(slides[3], deck)
    _structure(slides[4], deck)
    _chain(slides[5], deck)
    _single(slides[6], deck)
    _matrix(slides[7], deck)
    _format(slides[8], deck)
    _exposure(slides[9], deck)
    _usage(slides[10], deck)
    _appendix(slides, deck)
    for slide in slides:
        for target in list(slide.shapes):
            if target.has_text_frame and target.text_frame.text.strip() == "예시":
                target._element.getparent().remove(target._element)
