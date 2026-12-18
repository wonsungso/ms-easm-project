"""Read System-only report evidence from the delivered workbook, without manual inputs."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import TYPE_CHECKING, Literal

from openpyxl import load_workbook

from easm_agent.deck_model import _score, round1

if TYPE_CHECKING:
    from openpyxl.workbook.workbook import Workbook

GRADES = "3_SE 판정"
RAW = "2_SE 원천데이터"
PLATFORMS = "1a_플랫폼 기준"
EVIDENCE = "8_수집결과 근거"
FIELDS = "8a_수집 Raw 데이터"
STAGES = dict(zip(("DM", "DS", "BI", "DP", "OE", "OT"), ("수요", "설계", "개발", "배포", "운영", "최적화"), strict=True))
CODE = re.compile(r"[A-Z]{2}-SY-\d{2}")
QUESTIONS = {
    "자산 식별 · 추적": "01 02 03 04 06 11 12 16 17 21 22 26 34 35",
    "노출 · 접근 통제": "05 08 09 10 14 18 19 25 33",
    "신원 · 권한 · 책임": "20 23 24 27 31",
    "품질 · 보안": "07 13 15 37",
    "운영 관측 · 비용": "28 29 30 32 36 38 39 40 41",
}
UNITS = {
    "등록 Agent": "01 03 04 06 12 14 17 18 23 24 25 26 32 33 35 39 40 41",
    "Azure · Copilot 구성 대상": "07 08 09 10 13 15 27 28 29 30",
    "외부 연결 Agent": "02 11 21 22 34",
    "플랫폼 원천 Agent · ID": "16 20 31",
    "구독 · 비용": "36 37 38",
    "Power Platform 환경": "05",
    "도구 · 커넥터 카탈로그": "19",
}
SUMMARY_ROWS = {"L1": "L1", "L2": "L2", "L3": "L3", "L4~L5": "L45", "N/A": "NA"}
RECORDS = set("01 02 06 07 11 12 14 16 18 21 22 25 26 32 34 35".split())
OBSERVATION = {"39", "40", "41"}
MATRIX_CODES = (
    "DM-SY-03", "DM-SY-04", "BI-SY-17", "OE-SY-24", "DP-SY-23",
    "OE-SY-33", "DS-SY-08", "OE-SY-27", "OT-SY-39", "OT-SY-41",
)
MATRIX_LABELS = ("분류", "유형", "설명", "소유자", "Entra ID", "공개 제한", "접근 범위", "인증", "세션", "활성 사용자")
State = Literal["+", "-", "?", "제외"]
STATE: dict[str, State] = {"충족": "+", "미충족": "-", "계산 제외": "제외", "미대상": "제외"}
Number = int | float


def number(value: object) -> Number | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def level(value: int | None) -> str:
    return f"L{value}" if value is not None else "미확인"


def band(items: list[Metric]) -> tuple[str, int, int]:
    scores = [item.score for item in items if item.score is not None]
    return (f"L{round1(mean(scores)):.1f}" if scores else "미확인",
            sum(score < 3 for score in scores), len(items) - len(scores))


@dataclass(frozen=True)
class Metric:
    code: str
    title: str
    row: int
    raw_row: int | None
    score: int | None
    ratio: Number | None
    numerator: Number | None
    denominator: Number | None
    unit: str
    threshold: Number | None
    purpose: str
    limit: str
    reason: str
    final: int | None = None

    @property
    def suffix(self) -> str:
        return self.code[-2:]

    @property
    def nature(self) -> str:
        if self.suffix in RECORDS:
            return "자동 기록형"
        return "사용 관측형" if self.suffix in OBSERVATION else "설정 · 입력형"

    @property
    def reference(self) -> str:
        grade = f"{GRADES}!U{self.row}:V{self.row}"
        return (f"{grade}, {RAW}!F{self.raw_row}:H{self.raw_row}"
                if self.raw_row is not None else grade)

    @property
    def amount(self) -> str:
        if self.numerator is None or self.denominator is None or self.denominator <= 0:
            return "미확인"
        pair = f"{self.numerator:g}/{self.denominator:g}"
        return f"{pair} {self.unit}" if self.unit else pair

    @property
    def short(self) -> str:
        """Compact result: n/N for counts, a percentage for currency or other units."""
        if self.numerator is None or self.denominator is None or self.denominator <= 0:
            return "미확인"
        if self.unit in ("", "개"):
            return f"{self.numerator:g}/{self.denominator:g}"
        return f"{round(self.numerator / self.denominator * 100)}%"

    @property
    def percent(self) -> str:
        if self.numerator is None or self.denominator is None or self.denominator <= 0:
            return "미확인"
        return f"{round(self.numerator / self.denominator * 100)}%"

    @property
    def label(self) -> str:
        return f"L{self.score}" if self.score is not None else "미확인"


@dataclass(frozen=True)
class Agent:
    alias: str
    platform: str
    states: dict[str, State]
    rows: dict[str, int]
    identity_row: int | None


@dataclass(frozen=True)
class Composite:
    name: str
    formula: str
    yes: tuple[str, ...]
    evaluated: int
    unknown: int

    @property
    def text(self) -> str:
        value = f"{len(self.yes)}/{self.evaluated}" if self.evaluated else "미확인"
        return f"{value} · 미확인 {self.unknown}" if self.unknown else value


def _compound_state(values: tuple[bool | None, ...], *, either: bool = False) -> bool | None:
    if either:
        return True if True in values else None if None in values else False
    return False if False in values else None if None in values else True


def _flag(agent: Agent, code: str, *, missing: bool = False) -> bool | None:
    state = agent.states.get(code)
    if state not in ("+", "-"):
        return None
    return state == ("-" if missing else "+")


def composites(agents: list[Agent]) -> list[Composite]:
    labels = (
        ("식별 완결", "분류 ∧ 유형 ∧ 설명"),
        ("소유자·신원 동시 공백", "소유자 미지정 ∧ Entra Agent ID 미연결"),
        ("공개 우선 점검 후보", "전체 공개 ∧ (소유자 미지정 ∨ 인증 설정 미충족)"),
        ("조건부 액세스 명시 대상 미포함", "Entra Agent ID와 정책 대상을 식별자로 대사"),
        ("세션 관측 중 활성 사용자", "활성 사용자 양수 ∩ 세션 양수 / 확인된 세션 관측"),
        ("세션 관측 중 예외 0", "예외 0 ∩ 세션 양수 / 예외 확인된 세션 관측"),
    )
    targets: list[dict[str, bool | None]] = [{} for _ in labels]
    for agent in agents:
        identity = _flag(agent, "DP-SY-23")
        session = _flag(agent, "OT-SY-39")
        targets[0][agent.alias] = _compound_state(tuple(_flag(agent, code) for code in MATRIX_CODES[:3]))
        targets[1][agent.alias] = _compound_state((_flag(agent, "OE-SY-24", missing=True),
                                                    _flag(agent, "DP-SY-23", missing=True)))
        targets[2][agent.alias] = _compound_state((
            _flag(agent, "OE-SY-33", missing=True),
            _compound_state((_flag(agent, "OE-SY-24", missing=True), _flag(agent, "OE-SY-27", missing=True)),
                            either=True),
        ))
        if identity is True:
            targets[3][agent.alias] = _flag(agent, "OE-SY-31", missing=True)
        if session is True:
            targets[4][agent.alias] = _flag(agent, "OT-SY-41")
            targets[5][agent.alias] = _flag(agent, "OT-SY-40")
    return [Composite(name, formula, tuple(key for key, value in values.items() if value is True),
                      sum(value is not None for value in values.values()), sum(value is None for value in values.values()))
            for (name, formula), values in zip(labels, targets, strict=True)]


@dataclass(frozen=True)
class SystemReport:
    metrics: dict[str, Metric]
    platforms: list[tuple[str, str, str, str, Number | None, Number | None]]
    agents: list[Agent]
    collected_at: datetime | None
    evidence_count: Number | None
    summary: dict[str, Number | None] = field(default_factory=dict)

    def items(self, suffixes: str) -> list[Metric]:
        return [item for item in self.metrics.values() if item.suffix in suffixes.split()]

    def export(self) -> dict:
        return {
            "schema_version": 1,
            "method": "System PPT -> Excel evidence; saved API grades only",
            "excel_summary": self.summary,
            "system_table": [
                {"code": item.code, "title": item.title, "score": item.score, "final_score": item.final,
                 "ratio": item.ratio,
                 "numerator": item.numerator, "denominator": item.denominator, "unit": item.unit,
                 "nature": item.nature, "reason": item.reason, "limits": item.limit,
                 "excel_refs": item.reference.split(", ")}
                for item in self.metrics.values()
            ],
            "composites": [
                {"name": item.name, "formula": item.formula, "numerator": len(item.yes),
                 "known_denominator": item.evaluated, "unknown": item.unknown, "agent_aliases": item.yes}
                for item in composites(self.agents)
            ],
            "agent_matrix": [
                {"alias": agent.alias, "platform": agent.platform, "states": agent.states,
                 "excel_refs": {code: f"{EVIDENCE}!C{row}:L{row}" for code, row in agent.rows.items()},
                 "identity_ref": f"{FIELDS}!E{agent.identity_row}:K{agent.identity_row}" if agent.identity_row else None}
                for agent in self.agents
            ],
        }


def read_system_report(path: Path) -> SystemReport:
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        required = {GRADES, RAW, PLATFORMS, "1_진단 개요"}
        if not required <= set(book.sheetnames):
            raise ValueError("System 보고서에는 통합 수집 결과 Excel이 필요합니다.")
        raw: dict[str, tuple[int, tuple]] = {
            row[0]: (i, row)
            for i, row in enumerate(book[RAW].iter_rows(min_row=5, max_col=15, values_only=True), 5)
            if isinstance(row[0], str) and CODE.fullmatch(row[0])
        }
        metrics: dict[str, Metric] = {}
        summary: dict[str, Number | None] = {}
        for i, row in enumerate(book[GRADES].iter_rows(min_row=5, max_col=26, values_only=True), 5):
            code = row[0]
            if row[0] == "전체" and row[1] == "등급 대상 항목":
                summary["average"] = number(row[3])
            elif row[0] in SUMMARY_ROWS and row[1] and i >= 60:
                summary[SUMMARY_ROWS[row[0]]] = number(row[2])
            if not isinstance(code, str) or not CODE.fullmatch(code):
                continue
            if code in metrics:
                raise ValueError(f"{GRADES}!A{i}: SY 코드가 중복되었습니다.")
            raw_index, values = raw.get(code, (None, (None,) * 15))
            score = _score(row[20])
            n, d = number(values[5]), number(values[6])
            metrics[code] = Metric(
                code, str(row[3] or code), i, raw_index, score, number(row[21]) if score is not None else None,
                n, d, str(values[14] or values[7] or ""), number(row[13]),
                str(values[11] or ""), str(row[12] or values[11] or ""), str(row[23] or ""), _score(row[10]),
            )
        if not metrics:
            raise ValueError(f"{GRADES}: System Evidence 항목을 찾을 수 없습니다.")
        metrics = dict(sorted(metrics.items(), key=lambda entry: entry[1].suffix))
        platforms = [
            (str(row[0]), str(row[1]), str(row[2] or ""), str(row[3] or ""), number(row[5]), number(row[11]))
            for row in book[PLATFORMS].iter_rows(min_row=5, max_row=11, max_col=12, values_only=True)
            if isinstance(row[0], str) and re.fullmatch(r"P[1-7]", row[0])
        ]
        overview = book["1_진단 개요"]
        moment = overview["B9"].value
        evidence_count = number(overview["B12"].value)
        return SystemReport(metrics, platforms, _agents(book), moment if isinstance(moment, datetime) else None,
                            evidence_count, summary)
    finally:
        book.close()


def _agents(book: Workbook) -> list[Agent]:
    if EVIDENCE not in book.sheetnames:
        return []
    records: dict[str, dict[str, list[tuple[int, State]]]] = defaultdict(lambda: defaultdict(list))
    policy: dict[str, list[tuple[int, State]]] = defaultdict(list)
    platforms: dict[str, str] = {}
    for row_num, row in enumerate(book[EVIDENCE].iter_rows(min_row=4, max_col=12, values_only=True), 4):
        platform, _, code, _, status, _, _, _, scope, _, _, target = row
        if not isinstance(target, str) or not target or not isinstance(code, str):
            continue
        state = STATE.get(status, "?")
        if code == "OE-SY-31":
            policy[target.casefold()].append((row_num, state))
        if str(scope).split("\n", 1)[0] == "Agent 365 등록 패키지":
            records[target][code].append((row_num, state))
            if code == "DM-SY-01" and state != "제외":
                platforms[target] = str(platform or "플랫폼 미확인")
    identities: dict[str, list[tuple[str, int]]] = defaultdict(list)
    if policy and platforms and FIELDS in book.sheetnames:
        for index, row in enumerate(book[FIELDS].iter_rows(min_row=4, max_col=11, values_only=True), 4):
            source, field, value, status, target = row[3], row[4], row[5], row[6], row[10]
            if (source == "Agent365 등록" and field == "agent_identity_id" and status == "관측"
                    and isinstance(value, str) and isinstance(target, str) and target in platforms):
                identities[target].append((value.casefold(), index))
    identity_counts = Counter(values[0][0] for values in identities.values() if len(values) == 1)
    result = []
    for index, target in enumerate(sorted(platforms, key=lambda key: (platforms[key], key)), 1):
        states: dict[str, State] = {}
        references: dict[str, int] = {}
        for code in (*MATRIX_CODES, "OE-SY-32", "OT-SY-40"):
            matches = records[target].get(code, [])
            if len(matches) == 1:
                references[code], states[code] = matches[0]
            else:
                states[code] = "?"
        identity_row = None
        if len(identities[target]) == 1:
            identity, link_row = identities[target][0]
            if identity_counts[identity] == 1 and len(policy[identity]) == 1:
                references["OE-SY-31"], states["OE-SY-31"] = policy[identity][0]
                identity_row = link_row
        result.append(Agent(f"A{index:02}", platforms[target], states, references, identity_row))
    return result
