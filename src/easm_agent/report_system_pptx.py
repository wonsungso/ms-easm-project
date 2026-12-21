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
    ACCESS_CODES,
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
FOOTNOTE_LIMIT = "충족률: L1 0% · L2 0% 초과~80% 미만 · L3 80% 이상~90% 미만 · L4 90% 이상~100% 미만 · L5 100%"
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


QUESTION_SHORT = dict(zip(QUESTIONS, ("식별", "노출", "신원", "품질", "운영 관측"), strict=True))
AREAS = (("식별", (0, 1, 2)), ("책임·신원", (3, 4)), ("노출·접근", (5, 6, 7)), ("사용", (8, 9)))


def _ro(word: str) -> str:
    """Attach 로/으로 to a number, percent or Korean word."""
    last = word[-1]
    if last.isdigit():
        return word + ("으로" if last in "036" else "로")
    if "가" <= last <= "힣":
        return word + ("로" if (ord(last) - 0xAC00) % 28 in (0, 8) else "으로")
    return word + "로"


def _composite_text(deck: Deck, index: int) -> str:
    """Composite result; counts that need an account-level rather than a package-level verdict are named as such."""
    item = deck.composites[index]
    if not item.evaluated:
        return item.text
    base = f"{len(item.yes)}/{item.evaluated}"
    if not item.unknown:
        return base
    account = sum("OE-SY-27" in agent.account_states for agent in deck.agents)
    return f"{base} · {'계정 기준' if account >= item.unknown else '별도 확인'} {item.unknown} 별도"


def _weak_areas(signature: tuple[str, ...]) -> list[str]:
    names = []
    for name, columns in AREAS:
        checked = [signature[i] for i in columns if signature[i] in ("+", "-")]
        if checked and sum(state == "-" for state in checked) * 2 >= len(checked):
            names.append(name)
    return names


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
        message = (f"자동 기록과 설정의 판정 차이\n자동 기록형 {record_top}/{len(records)}개 항목은 L5, "
                   f"설정·입력형 {low_settings}/{len(settings)}개 항목은 L1~L2. 기록 충족은 통제 작동을 뜻하지 않음")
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
    missing = [row for row in report.platforms if PATH_LABELS.get(row[3]) == "수집기 미지원"]
    supported = [row for row in report.platforms if row not in missing]
    rows = []
    for _, name, kind, method, count, items in supported:
        rows.append([platform_short(name), f"{kind.replace(' ', '')} · {PATH_LABELS.get(method, method)}",
                     _fmt(count), f"{items:g}개" if items is not None else "미확인"])
    if missing:
        names = [row[1].replace(" Enterprise", "") for row in missing]
        names[-1] += " Ent." if missing[-1][1].endswith(" Enterprise") else ""
        rows.append([" · ".join(names), f"{missing[0][2].replace(' ', '')} · {PATH_LABELS.get(missing[0][3], missing[0][3])}",
                     "-", f"{sum(row[5] or 0 for row in missing):g}개"])
    total = sum(row[4] or 0 for row in report.platforms)
    observed = f"{total:g}" if any(row[4] is not None for row in supported) else "미확인"
    rows.append(["관측 합계 / 전체 평가", "플랫폼별 관측 합계", observed, f"{len(deck.items)}개"])
    table = _table(slide, 9)
    _resize(table, len(rows) + 1)
    replace_text(table.cell(0, 2), "관측 수 (Agent·등록 패키지)")
    replace_text(table.cell(0, 3), "플랫폼별 적용 항목")
    for index, values in enumerate(rows, 1):
        for column, value in enumerate(values):
            replace_text(table.cell(index, column), value)
    registered = deck.m("DM-SY-01")
    registered_count = registered.denominator if registered is not None else None
    registered_text = f"{registered_count:g}" if registered_count is not None else f"{total:g}"
    _put(slide, 31839, f"Agent 365 등록부를 공통 기준으로 {len(supported)}개 지원 플랫폼의 Agent(등록 패키지) {registered_text}개를 API로 수집했으며, "
                       f"{len(deck.items)}개 항목의 측정 단위가 {len(UNITS)}종으로 달라 '무엇을 분모로 본 결과인지'를 함께 읽어야 함")
    _put(slide, 138457, f": {len(report.platforms)}개 플랫폼 · {len(deck.items)}개 항목 · {len(UNITS)}종 측정 단위")
    _put(slide, 138530, f"수집 대상 플랫폼 ({len(report.platforms)}개) · 수집 경로")
    _put(slide, 138609, "측정 대상 범주와 평가 항목 수 (막대)")
    sizes = {name: len(report.items(codes)) for name, codes in UNITS.items()}
    basis = {"등록 Agent": "DM-SY-01", "외부 연결 Agent": "DM-SY-02", "구독 · 비용": "OT-SY-38",
             "Power Platform 환경": "DS-SY-05", "도구 · 커넥터 카탈로그": "BI-SY-19"}

    def detail(name: str) -> str:
        item = deck.m(basis.get(name, ""))
        if item is None or not item.denominator:
            return ""
        return f" (구독 {item.denominator:g}개 · USD)" if name == "구독 · 비용" else f" (기준 {item.denominator:g}개)"

    ordered = sorted(sizes.items(), key=lambda entry: -entry[1])
    top = max(sizes.values())
    for (name, count), (label_id, track_id, fill_id, value_id) in zip(ordered, UNIT_ROWS, strict=True):
        label = "등록 패키지" if name == "등록 Agent" else name
        _put(slide, label_id, f"{label}{detail(name)}")
        _bar(slide, track_id, fill_id, count / top, BLUE if count == top else MID)
        track = shape(slide, track_id)
        value = shape(slide, value_id)
        value.left = track.left + int(track.width * count / top) + Inches(.05)
        value.width = max(value.width, Inches(.72))
        _put(slide, value_id, f"{count}개 항목")
    moment, evidence = report.collected_at, report.evidence_count
    second = "2) 플랫폼별 적용 항목은 서로 중복되므로 합산하지 않음"
    if moment and evidence is not None:
        second += f" · 수집 {moment:%Y.%m.%d} · 증적 출처 {evidence:,.0f}건"
    _put(slide, 140564, f"1) {FOOTNOTE_LIMIT}, 조회 실패 · 분모 없음은 '미확인'으로 분리\n{second}")
    _put(slide, 184404, f"결과는 '관측 범위' 기준\n수집기 미지원 {len(missing)}개 플랫폼은 {len(deck.items)}개 중 0개 측정 - "
                        "전사 에이전트 총량이나 고유 수가 아님")
    _put(slide, 184407, f"{sizes['등록 Agent']}개는 등록 패키지 관련 항목\n같은 범주라도 전체 등록부 또는 하위 집합을 사용하므로 "
                        "각 항목의 충족 수와 분모를 따로 확인")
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
    _put(slide, 146700, f"API 판정 분포 ({deck.scored}개 항목 · 평균 {deck.avg}{unknown})")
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
    _put(slide, 151319, f"{focus[0]}: 평균 {focus[2]}, {len(focus[1])}개 항목 중 {focus[3]}개 목표 미달\n"
                        f"L5 {levels[5]}개 · L1 {levels[1]}개 등 항목별 편차 - 평균보다 항목 단위로 확인해야 함")
    areas = " · ".join(QUESTION_SHORT[name] for _, name in gapped[:4])
    if deck.avg == "미확인":
        _put(slide, 31839, f"판정된 항목이 없어 {len(deck.items)}개 항목의 평균과 분포를 산출하지 못했으며, 항목별 미확인 사유를 먼저 확인해야 함")
    elif not deck.low:
        _put(slide, 31839, f"{len(deck.items)}개 평균은 {_ro(deck.avg)} 목표(L3) 이상이며 L1~L2 항목이 없어, "
                           "종합 점수와 함께 관점별 분포를 확인해야 함")
    else:
        reach = "넘지만" if float(deck.avg[1:]) >= 3 else "밑돌며"
        _put(slide, 31839, f"{len(deck.items)}개 평균은 {_ro(deck.avg)} 목표(L3)를 {reach} L1~L2 {deck.low}개({_pct(deck.low, deck.scored)})가 "
                           f"{areas} 영역에 몰려 있어, 종합 점수보다 분포와 관점별 편차로 읽어야 함")
    lines, problems = deck.reconcile()
    _put(slide, 151650, "1) 칸 = SY 항목 번호 · 평균과 분포는 API 판정 항목만 포함 · 파랑 선 = 목표 L3\n"
                        "2) 관점은 5개 관리 질문(p.4) · 미충족은 목표 미달(L1~L2), 미확인은 별도"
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
        item = by_suffix[suffix]
        short_name = DICTIONARY[item.code][0]
        if short_name != label:
            replace_text(chips[label], short_name)
        _level(chips[label], item.score)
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
    manual = len(settings) + len(observed)
    lead = f"{len(deck.items)}개 항목은 5개 관리 질문으로 묶이며, 시스템이 자동으로 남기는 '기록형' {len(records)}개는 "
    if records and top == len(records) and weak * 10 >= manual * 3:
        _put(slide, 31839, f"{lead}모두 L5인 반면 사람이 정하는 '설정형'과 '관측형'은 {manual}개 중 {weak}개가 L1~L2로 미충족이 몰려 있음")
    else:
        done = "모두 L5" if records and top == len(records) else f"{top}개가 L5"
        _put(slide, 31839, f"{lead}{done}이고, '설정형'과 '관측형' {manual}개 중 L1~L2는 {weak}개임")
    _put(slide, 155733, "1) 칸 = 항목 약칭(코드 · 정의는 Appendix A1~A3), 색 = 판정 수준 · 측정 성격은 System 항목의 수집 특성에 따른 분석 분류\n"
                        "2) 흰색 칸 = 조회 실패 · 분모 없음(미확인), 평균 · 미충족 집계에서 제외")
    _notes(slide, "4. 41개 항목 구조", deck, _metric_lines(deck.items))


def _chain(slide: Slide, deck: Deck) -> None:
    _put(slide, 35778, "I. 통제 체인 : 앞 고리의 기록이 없으면 뒤 통제를 확인할 수 없음")
    boxes = (156188, 156473, 156767, 157070, 157382, 157703)
    chips = (156282, 156570, 156867, 157173, 157488, 157812)
    broken = []
    for (stage, entries), box_id, chip_id in zip(CHAIN, boxes, chips, strict=True):
        found = [(label, deck.m(code), code) for label, code in entries]
        _put(slide, box_id, "\n".join([f"{label}  {_short(item)}" for label, item, _ in found] + [_codes([code for *_, code in found])]))
        scores = [_score(item) for _, item, _ in found]
        chip = shape(slide, chip_id)
        if 1 in scores:
            broken.append(stage)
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
    chain_lead = "항목은 '등록 → 식별 → 책임 · 신원 → 접근 통제 → 사용 관측 → 비용'의 통제 체인으로 이어지며, 앞 고리의 기록이 없으면 뒤 통제를 확인할 수 없어"
    _put(slide, 31839, f"{chain_lead} L1이 있는 {', '.join(broken)} 고리를 관계로 읽어야 함" if broken
         else f"{chain_lead} 고리별 항목을 함께 읽어야 미충족의 원인 후보가 보임")
    identity, policy = deck.m("DP-SY-23"), deck.m("OE-SY-31")
    block, public = deck.m("BI-SY-14"), deck.m("OE-SY-33")
    metrics, sessions, users = deck.m("OE-SY-32"), deck.m("OT-SY-39"), deck.m("OT-SY-41")
    rows = [
        (f"Entra ID {_short(identity)} → 조건부 접근 {_short(policy)}",
         "명시 정책 대상 0개" if _ratio(identity) and _ratio(policy) == 0 else "ID 연결과 정책 대상 비교"),
        (f"차단 기록 {_short(block)} ↔ 공개 제한 {_short(public)}",
         "차단 상태 기록과 공개 제한은 별개"),
        (f"소유자 · 신원 모두 없음 {_composite_text(deck, 1)}", "같은 Agent에서 미충족이 겹치는지 확인 (p.7)"),
        (f"지표 {_short(metrics)} ↔ 세션 {_short(sessions)} · 사용자 {_short(users)}",
         "지표 제공과 사용자 관측은 별개"),
    ]
    table = _table(slide, 4)
    replace_text(table.cell(0, 2), "대표 조합 → 결과")
    replace_text(table.cell(1, 1), "앞 항목과 뒤 항목의 범위를 비교")
    replace_text(table.cell(3, 1), "같은 Agent에 미충족이 겹치면 증폭")
    _swap(slide, 184423, "겹친 공백 해소", "겹친 미충족 해소")
    for index, (example, reading) in enumerate(rows, 1):
        replace_text(table.cell(index, 2), example)
        replace_text(table.cell(index, 3), reading)
    _put(slide, 158035, "1) 정착 = 모두 L5, 단절 = L1 포함, 미확인 = L1 없이 판정 불가 포함, 부분 = 그 외\n"
                        "2) 미확인 = 조회 실패 · 분모 없음, 항목별 분모(Agent · 환경 · 카탈로그)가 다름")
    _notes(slide, "5. 항목 간 관계", deck, _metric_lines([deck.m(code) for _, entries in CHAIN for _, code in entries])
           + _composite_lines(deck, slice(1, 3)))


def _single(slide: Slide, deck: Deck) -> None:
    def example(items: list[Metric], limit: int) -> str:
        return " · ".join(f"{DICTIONARY[item.code][0]} {item.short}" for item in items[:limit]) or "해당 항목 없음"

    zero = [i for i in deck.items if i.score == 1]
    partial = [i for i in deck.items if i.score in (2, 3, 4)]
    full = [i for i in deck.items if i.score == 5]
    _put(slide, 31839, f"단일 항목은 0% 충족 {len(zero)}개 · 부분 충족 {len(partial)}개 · 전부 충족 {len(full)}개로 "
                       "'무엇이 미충족인가'를 보여 주고, 복합 지표는 미충족이 겹치는 대상과 경로를 특정해 "
                       "'어떤 위험이고 무엇부터 점검하나'를 보여 줌")
    settled = full
    preferred = [item for code in ("DM-SY-01", "BI-SY-12", "OE-SY-26", "BI-SY-14", "BI-SY-16")
                 for item in [deck.m(code)] if item is not None and item.score == 5]
    _put(slide, 158493, "0% · L1 = 충족 대상 0")
    _put(slide, 158610, f"관측 대상에서 충족 기준을 만족한 사례 없음\n예) {example([i for i in deck.items if i.score == 1], 4)}\n→ 미충족 근거 검토")
    _put(slide, 158728, "0% 초과~100% 미만 · L2~L4 = 부분 충족")
    _put(slide, 158847, f"관측 대상 일부가 평가 기준 충족\n예) {example([i for i in deck.items if i.score in (2, 3, 4)], 3)}\n→ 미충족 대상과 설정 확인")
    _put(slide, 158967, "100% · L5 = 관측 대상 모두 충족")
    _put(slide, 159088, f"해당 항목의 평가 기준 충족\n예) {example(preferred or settled, 3)}\n→ 유의 : 기록 존재 ≠ 통제 작동")
    c = deck.composites
    meanings = (
        "세 가지 기록 모두 충족",
        "소유자와 신원 연결 기록이 모두 없음",
        "공개·소유자·인증 점검",
        "활성 정책에 명시되지 않은 ID",
        "사용자 1명 이상 관측",
    )
    results = [_composite_text(deck, i) for i in range(4)] + [f"{c[4].text}" + (f" ({_pct(len(c[4].yes), c[4].evaluated)})" if c[4].evaluated else "")]
    cost_a, cost_b = deck.m("OT-SY-38"), deck.m("OT-SY-36")
    results.append(f"구독 {_short(cost_a)} · 금액 {_short(cost_b)}")
    meanings += ("구독 수와 비용 금액 비율은 별개",)
    table = _table(slide, 6)
    replace_text(table.cell(0, 2), "일치/판정 가능 (또는 단위 표기)")
    for row, name in ((2, "소유자 · 신원 기록 없음"), (3, "공개 우선 점검 후보"),
                      (4, "정책 명시 대상 미포함"), (5, "활성 사용자 관측 비율")):
        replace_text(table.cell(row, 0), name)
    replace_text(table.cell(5, 1), "사용자 양수 ÷ 세션·사용자 확인")
    for index, (result, meaning) in enumerate(zip(results, meanings, strict=True), 1):
        replace_text(table.cell(index, 2), result)
        replace_text(table.cell(index, 3), meaning)
    _put(slide, 159335, "1) 해석 한계 : 세션 0 ≠ 휴면 · 폐기, 전체 공개 = 검토 후보(위반 단정 금지), 콘텐츠 필터 연결 ≠ 차단 테스트, 유형 기록 ≠ 위험 등급\n"
                        "2) ∧ = 모두 해당, ∨ = 하나 이상 해당 · 미확인 = 결합 근거 부족 대상(분모 제외)")
    _notes(slide, "6. 단일 · 복합 항목 해석", deck, _composite_lines(deck) + _metric_lines([cost_a, cost_b]))


def _patterns(agents: list[Agent]) -> list[tuple[str, tuple[str, ...], list[Agent]]]:
    groups: dict[tuple[str, tuple[str, ...]], list[Agent]] = defaultdict(list)
    for agent in agents:
        signature = tuple(f"계정{agent.account_states[code]}" if code in agent.account_states
                          else agent.states.get(code, "?") for code in MATRIX_CODES)
        groups[(platform_short(agent.platform), signature)].append(agent)
    return sorted(((name, signature, members) for (name, signature), members in groups.items()),
                  key=lambda row: (-row[1].count("-"), -len(row[2]), row[0]))


def _access_label(
    pattern: tuple[str, tuple[str, ...], list[Agent]], report: SystemReport,
) -> tuple[str, int]:
    name, signature, members = pattern
    separate = sum(
        state == "?" and all((agent.platform, code) in report.access_evidence for agent in members)
        for code, state in zip(MATRIX_CODES, signature, strict=True) if code in ACCESS_CODES
    )
    label = "소속 계정 기준" if any(state.startswith("계정") for state in signature) else ""
    if not label and separate:
        label = "계정 단위 확인" if name == "Foundry" else "수집 완료·미연결"
    return label, signature.count("?") - separate


def _describe(pattern: tuple[str, tuple[str, ...], list[Agent]], report: SystemReport) -> str:
    name, signature, members = pattern
    missing = [AGENT_COLUMNS[i] for i, state in enumerate(signature) if state == "-"]
    label, unknown = _access_label(pattern, report)
    each = "각각 " if len(members) > 1 else ""
    return (f"{name} {len(members)}개 : {each}{len(missing)}개 항목 미충족\n"
            + (f"미충족 항목: {' · '.join(missing)}" if missing else "미충족 항목 없음")
            + (f" / {label}" if label else "") + (f" / 미확인 {unknown}개" if unknown else ""))


def _matrix(slide: Slide, deck: Deck) -> None:
    agents = deck.agents
    patterns = _patterns(agents)
    shown = patterns[:len(PATTERN_ROWS)]
    label_tops = [shape(slide, label_id).top for label_id, _ in PATTERN_ROWS]
    grid: list[list[Shape]] = [[] for _ in PATTERN_ROWS]
    for target in (t for t in slide.shapes if _is_oval(t)):
        row = max(index for index, top in enumerate(label_tops) if target.top >= top - Inches(.05))
        grid[row].append(target)
    access_labels: set[str] = set()
    for index, (label_id, separator_id) in enumerate(PATTERN_ROWS):
        if index >= len(shown):
            _drop(slide, [label_id, separator_id, *[oval.shape_id for oval in grid[index]]])
            continue
        name, signature, members = shown[index]
        label, unknown = _access_label(shown[index], deck.report)
        if label:
            access_labels.add(label)
        short_label = {"수집 완료·미연결": "미연결", "계정 단위 확인": "계정 확인", "소속 계정 기준": "계정 기준"}.get(label, "")
        details = " · ".join(filter(None, (short_label, f"미확인 {unknown}" if unknown else "")))
        _put(slide, label_id, f"{name}\n×{len(members)} · 미충족 {signature.count('-')}" + (f" · {details}" if details else ""))
        middle = shape(slide, label_id).top + Inches(.20)
        for column, (target, state) in enumerate(zip(sorted(grid[index], key=lambda t: t.left), signature, strict=True)):
            size = Inches(.10) if state == "제외" else Inches(.16)
            target.width = target.height = size
            target.left, target.top = Inches(2.13 + .46 * column) - size // 2, middle - size // 2
            if state == "?":
                _paint(target, "FFFFFF", line=MID)
                continue
            _paint(target, {"+": BLUE, "-": RED, "계정+": BLUE, "계정-": RED}.get(state, GRAY))
            target.line.fill.background()
    totals = [sum(agent.states.get(code) == "+" for agent in agents) for code in MATRIX_CODES]
    unchecked = [any(agent.states.get(code, "?") == "?" and code not in agent.account_states for agent in agents)
                 for code in MATRIX_CODES]
    for identifier, count, pending in zip(COUNT_IDS, totals, unchecked, strict=True):
        withheld = count == 0 and pending
        _put(slide, identifier, "-" if withheld else str(count))
        ink = MID if withheld else RED if agents and count * 4 < len(agents) else "000000"
        _paint(shape(slide, identifier), ink=ink)
    for identifier in (166481, 166720, 166963):
        shape(slide, identifier)._element.spPr.prstGeom.set("prst", "ellipse")
    _put(slide, 167210, "○ = 미확인" if any(unchecked) else "")
    if "소속 계정 기준" in access_labels:
        _put(slide, 165131, "개별 충족 수")
    _put(slide, 159461, f": 등록 패키지 {len(agents)}개 × 10개 항목")
    _put(slide, 35778, f"I. Agent × 핵심 항목 결합 ({len(shown)}개 패턴)")
    complete = sum(all(agent.states.get(code) == "+" for code in MATRIX_CODES) for agent in agents)
    empty = [AGENT_COLUMNS[i] for i, count in enumerate(totals) if count == 0 and not unchecked[i]]
    partial = [AGENT_COLUMNS[i] for i, flag in enumerate(unchecked) if flag]
    _put(slide, 167335, f"10개 항목 모두 충족 확인: {complete}개\n" + (
        f"{' · '.join(empty)}의 충족 Agent는 0개 - 공통 기준부터 점검" if empty
        else "충족 Agent 수가 낮은 항목부터 공통 기준을 확인") + (f" / {' · '.join(partial)}은 개별 판정 보류 포함" if partial else ""))
    picks = shown[:2] + ([shown[-1] if len(shown) > 3 else shown[2]] if len(shown) > 2 else [])
    for identifier, pattern in zip((167461, 167588, 167716), picks, strict=False):
        _put(slide, identifier, _describe(pattern, deck.report))
    _drop(slide, (167461, 167588, 167716)[len(picks):])
    groups: dict[str, dict[str, int]] = {}
    for name, signature, members in shown:
        areas = _weak_areas(signature)
        if "-" in signature and areas:
            label = "모든 영역" if len(areas) == len(AREAS) else f"{' · '.join(areas)} 영역"
            groups.setdefault(label, {})
            groups[label][name] = groups[label].get(name, 0) + len(members)
    lead = ", ".join(f"{' · '.join(f'{name} {count}개' for name, count in names.items())}는 {label}"
                     for label, names in list(groups.items())[:2])
    _put(slide, 31839, f"항목 결과를 Agent 단위로 결합하면 {lead}에서 미충족이 함께 나타나 우선 점검 대상이 드러남" if lead
         else "등록 패키지별로 함께 미충족한 영역은 확인되지 않았으며, 개별 판정과 별도 범위를 구분해 확인해야 함" if shown
         else "Agent 단위 결합 근거가 없어 항목 결과만 확인")
    _put(slide, 167845, "→ 미충족 항목을 기준으로\n    점검 대상·담당자 지정")
    scopes = []
    if "수집 완료·미연결" in access_labels:
        scopes.append("Copilot: 원본 Agent 수집 완료·등록부 개별 연결 안 됨")
    if "계정 단위 확인" in access_labels:
        scopes.append("Foundry: Azure AI 계정 단위 확인")
    if "소속 계정 기준" in access_labels:
        scopes.append("Foundry의 접근·인증은 연결된 Azure AI 계정 결과(계정 기준)이며, 개별 미충족·충족 수에서 제외")
    hidden = len(patterns) - len(shown)
    footnote = ("미충족 수는 패키지 1개당 항목 수(보류·미대상 제외) · - = 보류 포함으로 충족 수 미표시"
                if any(unchecked) else "미충족은 패키지당 항목 수(계정 기준·미대상 제외)")
    if scopes:
        footnote = (f"1) 접근·인증: {' / '.join(scopes)}\n2) {footnote} · 전체 판정: "
                    f"접근 {_short(deck.m('DS-SY-08'))}, 인증 {_short(deck.m('OE-SY-27'))}")
    _put(slide, 167975, footnote + (f" · 그 외 {hidden}개 패턴은 노트 참조" if hidden else ""))
    notes = [f"{name} x{len(members)}: " + " · ".join(f"{code}={state}" for code, state in zip(MATRIX_CODES, signature, strict=True))
             + f" | 별칭 {', '.join(agent.alias for agent in members)}" for name, signature, members in patterns]
    for agent in agents:
        references = ", ".join(f"{code}->{EVIDENCE}!C{row}:L{row}" for code, row in agent.rows.items())
        links = ", ".join(f"8a_수집 Raw 데이터!E{row}:K{row}" for row in agent.access_refs)
        notes.append(f"{agent.alias} · {agent.platform} | {references}" + (f" | 연결 근거: {links}" if links else ""))
    for (platform, code), rows in deck.report.access_evidence.items():
        references = ", ".join(f"{EVIDENCE}!C{row}:L{row}" for row in rows)
        notes.append(f"{platform} · {code} | 개별 등록 패키지에 반영하지 않은 원천 판정: {references}")
    _notes(slide, "7. Agent 단위 결합", deck, notes)


def _format(slide: Slide, deck: Deck) -> None:
    _put(slide, 171863, "관련 문항은 연계 후보로 표시 · 원인 확인에는 별도 증적 필요")
    table = _table(slide, 4)
    replace_text(table.cell(2, 2), "공개 우선 점검 후보")
    replace_text(table.cell(4, 2), "활성 사용자 관측 비율")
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
    auth_applicable = sum(agent.states.get("OE-SY-27") != "제외" for agent in public)
    auth_known = sum(agent.states.get("OE-SY-27") in ("+", "-") for agent in public)
    account_only = sum("OE-SY-27" in agent.account_states for agent in public)
    unknown_auth = auth_applicable - auth_known - account_only
    unknown_public = total - len(known)
    focus = deck.composites[2]
    _bar(slide, 175935, 175992, len(public) / total if total else None, MID)
    _bar(slide, 176169, 176230, len(no_owner) / total if total else None, RED)
    _bar(slide, 176419, 176484, len(no_auth) / total if total else None, RED)
    _put(slide, 176050, (f"{len(public)}개 (전부)" if known and len(public) == len(known) and not unknown_public
                         else f"{len(public)}개 / 확인 {len(known)}개") + (f" · 미확인 {unknown_public}" if unknown_public else ""))
    _put(slide, 176292, f"{len(no_owner)}개" + (f" - {_by_platform(no_owner)}" if no_owner else ""))
    _put(slide, 175824, "④ 복합 지표 : 공개 우선 점검 후보 ²⁾")
    _put(slide, 176355, "∧ 인증 구성 미충족")
    auth_result = f"{len(no_auth)}/{auth_known}개" if auth_known else "개별 판정 보류" if auth_applicable else "미대상"
    if unknown_auth:
        auth_result += f" · 보류 {unknown_auth}개" if auth_known else f" {unknown_auth}개"
    if account_only:
        auth_result = f"{len(no_auth)}/{auth_known}개 · 계정 기준 {account_only}개 별도" if auth_known else f"계정 기준 {account_only}개 별도"
    _put(slide, 176550, auth_result)
    _put(slide, 176617, f"→ 우선 점검 대상 {len(focus.yes)}개" if focus.evaluated else "→ 우선 점검 대상 보류")
    for identifier in (177040, 177265):
        _put(slide, identifier, f"{_trim(shape(slide, identifier).text_frame.text)} - {PROCESS_NOTE}")
    _unlinked(slide, (176895, 177114))
    block, target, public_item, catalog, dlp = (deck.m(code) for code in ("BI-SY-14", "OE-SY-25", "OE-SY-33", "BI-SY-19", "DS-SY-05"))
    ready = (_score(block) or 0) >= 4 and (_score(target) or 0) >= 4
    open_gap = all((_score(item) or 5) <= 2 for item in (public_item, catalog, dlp))
    if ready and open_gap:
        _put(slide, 177420, f"⑥ 차단 상태 기록과 통제 적용은 별개\n차단 상태 {_short(block)} · 대상 구분 {_short(target)} 기록 대비 "
                            f"공개 제한 {_short(public_item)} · 커넥터 통제 {_short(catalog)} · DLP {_short(dlp)}")
        _put(slide, 177499, "기록 ≠ 실제 차단\n차단 상태나 대상 구분이 기록되어도 실제 차단이나 통제 효과를 확인한 것은 아님")
        _put(slide, 177742, "→ 갖춰진 수단을 정책 적용으로\n    연결하는 것이 1순위")
    else:
        _put(slide, 177420, f"⑥ 수단 · 적용 현황\n차단 상태 {_short(block)} · 대상 구분 {_short(target)} / 공개 제한 {_short(public_item)} · "
                            f"커넥터 통제 {_short(catalog)} · DLP {_short(dlp)}")
        _put(slide, 177499, f"수단 항목 현황\n차단 상태 {_label(block)} · 대상 구분 {_label(target)}")
        _put(slide, 177742, "→ 미충족 항목부터 정책 적용\n    범위를 확인")
    if focus.evaluated:
        other = f" · 별도 확인 범위 {focus.unknown}개" if focus.unknown else ""
        _put(slide, 177579, f"확인된 우선 점검 대상 {len(focus.yes)}개\n개별 결합 {focus.evaluated}개{other}")
    else:
        _put(slide, 177579, "우선 점검 대상 미확인\n결합 근거가 부족해 대상을 특정하지 못함")
    first = (f"우선 {len(focus.yes)}개 : 소유자·인증 기록과 공개 범위 검토" if focus.yes
             else "우선 대상 : 확인된 범위에서는 없음" if focus.evaluated else "우선 대상 : 결합 근거 확보 후 확인")
    _put(slide, 177660, f"⑦ 시사점 · 개선 방향\nStep 1: 공유 제한·커넥터 허용목록·DLP 검토\n{first}")
    focus_agents = [agent for agent in agents if agent.alias in focus.yes]
    if not public:
        opening = f"전체 공개 제한이 {_short(public_item)}이고"
    else:
        all_public = bool(known) and len(public) == len(known) and not unknown_public
        opening = f"Agent {len(public)}개{' 모두' if all_public else ''} 전체 공개이고"
    if catalog is not None and dlp is not None and catalog.numerator == 0 and dlp.numerator == 0:
        limits = f"커넥터 {_fmt(catalog.denominator)}개 · DLP 환경 {_fmt(dlp.denominator)}개에 제한이 없으며"
    else:
        limits = f"커넥터 통제 {_short(catalog)} · DLP 환경 {_short(dlp)}이며"
    if focus.evaluated and focus.yes:
        picked = f"개별 판정이 가능한 {focus.evaluated}개 중 소유자 또는 인증 기록이 없는 {len(focus.yes)}개({_by_platform(focus_agents)})를 우선 점검해야 하는 상태"
    elif focus.evaluated:
        picked = f"개별 판정이 가능한 {focus.evaluated}개에서는 소유자 또는 인증 기록이 없는 대상이 확인되지 않은 상태"
    else:
        picked = "우선 점검 대상은 결합 근거가 부족해 특정하지 못한 상태"
    _put(slide, 31839, f"{opening} {limits}, {picked}")
    _put(slide, 174340, ": 수단 · 적용 · 우선 점검 대상")
    _swap(slide, 31921, "예시 ", "")
    _put(slide, 177825, "1) 비율 = 충족/측정 대상. 분모: 등록 패키지·카탈로그 항목·환경·플랫폼별 구성 대상\n"
                        "2) 후보 = 전체 공개 + (소유자 또는 인증 기록 미충족). 복합 막대 = 등록 패키지 기준 · 후보는 정책 위반이 아님")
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
    _put(slide, 180225, f"{real.text}\n활성 사용자 관측 패키지\n세션 관측·사용자 확인 대상 기준")
    _put(slide, 180334, f"{quality.text}\n예외 지표가 0인 패키지\n세션 관측·예외 확인 대상 기준")
    _put(slide, 180444, f"{_short(cost_a)} · {_short(cost_b)}\n예산 경보 / Agent 비용 귀속\n왼쪽: 구독 수 · 오른쪽: 비용 금액 비율")
    _unlinked(slide, (180780, 181125, 181479))
    for text_id in (181009, 181360, 181720):
        _put(slide, text_id, f"{_trim(shape(slide, text_id).text_frame.text)} - {PROCESS_NOTE}")
    _put(slide, 181965, (f"⑥ 활성 사용자 관측: {real.text}\n세션과 사용자 지표를 모두 확인한 등록 패키지 기준. "
                         "세션 수를 실제 사용자 수로 해석하지 않음") if real.evaluated
         else "⑥ 활성 사용자 관측 비율 미확인\n비율을 계산할 수 있는 결합 증적 없음")
    _put(slide, 182089, (f"예외 지표 양수: 확인된 {quality.evaluated}개 중 {quality.evaluated - len(quality.yes)}개\n"
                         f"예외 지표 0은 {len(quality.yes)}개 - 발생 여부 기준이며 원인 · 오류율은 추정하지 않음") if quality.evaluated
         else "예외 지표 미확인\n세션 관측 Agent의 예외 지표가 확인되지 않음")
    if (_score(cost_a) or 0) >= 4 and (_score(cost_b) or 5) <= 2:
        _put(slide, 182214, f"총액 통제 ↔ Agent 귀속 단절\n구독 예산 · 경보는 {_label(cost_a)}이나 AI 비용의 Agent 귀속 {_short(cost_b)} - "
                            "확대 시 비용 증가 원인을 Agent별로 추적 불가")
    else:
        _put(slide, 182214, f"총액 통제 ↔ Agent 귀속\n구독 예산 · 경보 {_label(cost_a)}, AI 비용의 Agent 귀속 {_short(cost_b)} ({_label(cost_b)})")
    pct = cost_b.percent if cost_b is not None else "미확인"
    weak = (_score(users) or 5) <= 2 or (_score(cost_b) or 5) <= 2
    served = _fmt(metrics.numerator if metrics else None)
    everything = metrics is not None and metrics.numerator == metrics.denominator and bool(metrics.denominator)
    _put(slide, 31839, (f"운영 지표는 {served}개{' 모두' if everything else ''} 수집되지만 30일 세션은 {_fmt(sessions.numerator if sessions else None)}개, "
                        f"활성 사용자는 {_fmt(users.numerator if users else None)}개에서만 관측되고 AI 비용의 Agent 귀속은 {_ro(pct)}, "
                        "'누가 얼마나 쓰고 얼마가 드는지'를 판단하기 어려운 상태") if weak
         else (f"운영 지표는 {served}개{' 모두' if everything else ''} 수집되고 30일 세션은 {_fmt(sessions.numerator if sessions else None)}개, "
               f"활성 사용자는 {_fmt(users.numerator if users else None)}개에서 관측되며 AI 비용의 Agent 귀속은 {_ro(pct)}, "
               "사용과 비용을 Agent 단위로 확인할 수 있는 상태"))
    _put(slide, 177994, ": 수집 · 사용 · 비용 귀속")
    _put(slide, 178167, "③ 등록 패키지 기준 관측 현황 (막대는 단계 전환율 아님)")
    _put(slide, 178255, "등록 패키지 수")
    _put(slide, 179389, "활성 사용자가 있는 패키지")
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
        top = [item for item in members if item.score == 5]
        automatic = [item for item in top if item.nature == "자동 기록형"]
        missing = [item for item in members if item.score is not None and item.score < 3]
        if len(top) == len(members):
            part = f"{name} {len(members)}개는 모두 L5"
        elif not top:
            part = f"{name} {len(members)}개는 L5가 없고"
        else:
            how = "시스템이 자동으로 기록해 L5" if len(automatic) == len(top) else "L5"
            part = f"{name} {len(members)}개 중 {len(top)}개는 {how}"
        if missing:
            shown = _names(missing, 3) + (" 등" if len(missing) > 3 else "")
            part += f"{'' if not top and len(top) != len(members) else '이며'}, {shown} {len(missing)}개가 미충족"
        elif len(top) != len(members):
            part += "이고, 목표 미달(L1~L2) 항목은 없음"
        parts.append(part)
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
