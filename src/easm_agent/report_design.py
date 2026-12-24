"""생성된 15장 System 보고서에 보고 디자인을 입힌다. 텍스트·표·노트는 바꾸지 않는다.

표지 이미지·로고·바닥글 문구는 고객 자산이라 저장소에 두지 않는다. git에서 제외한
`.easm-agent/design-reference.pptx`가 있으면 자동으로 가져온다.
"""

from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.oxml.shapes.picture import CT_Picture
from pptx.presentation import Presentation as PresentationType
from pptx.slide import Slide, SlideLayout
from pptx.util import Emu, Inches, Pt

from easm_agent.report_story import DEFAULT_CUSTOMER

REFERENCE_PATH = Path(__file__).resolve().parents[2] / ".easm-agent" / "design-reference.pptx"
PROJECT_LABEL = "EASM 진단 프로젝트"
# 바닥글 위치(EMU): x, y, cx, cy
RULE_BOX = (502920, 6428232, 11183112, 16459)
FOOTER_BOX = (502920, 6510528, 5486400, 138499)
NUMBER_BOX = (11292840, 6501384, 393192, 153888)
LOGO_BOXES = ((9555616, 6523330, 818166, 175565), (10501798, 6501384, 672170, 219456))

NAVY, TEAL, BODY, CARD = "17334B", "007F86", "546576", "F3F5F7"
DIVIDER, PALE, MUTED, RED, BLUE, WHITE = "D5DEE4", "EAF2F3", "7A8896", "B4282E", "1F6FC0", "FFFFFF"
COLOR_MAP = {
    "000000": NAVY, "262626": "22384D", "292929": "22384D", "404040": NAVY, "595959": BODY,
    "7F7F7F": MUTED, "0070C0": TEAL, "9DC3E6": "A7D4D7", "C00000": RED, "D9D9D9": DIVIDER,
    "F2F2F2": CARD, "FBFBFB": "F8FAFB", "BFBFBF": "B9C5CE", "A6A6A6": "9AA8B5",
}
FONT = "Arial"
# 1/100 pt 단위 본문 글자 크기. 5pt 미만은 보이지 않는 간격용이라 유지한다.
SIZE_MAP = {
    700: 850, 800: 950, 850: 1000, 900: 1050, 950: 1100, 1000: 1150, 1050: 1200, 1100: 1250,
    1200: 1350, 1300: 1500, 1400: 1600, 1500: 1700, 1600: 1750, 1800: 1900, 2000: 2100,
}
# 첫 헤더 셀로 구분한 표 열 너비 비율
TABLE_RATIOS = {
    "코드 · 판정": (0.15, 0.22, 0.36, 0.27),
    "복합 지표": (0.21, 0.28, 0.23, 0.28),
    "관계 유형": (0.20, 0.25, 0.30, 0.25),
}
SLIDE_WIDTH = Emu(12192000)
# 템플릿 본문 열(0.41"-10.40")을 와이드 여백(0.55"-12.78")에 맞춘다.
X_SCALE = (12.78 - 0.55) / (10.40 - 0.41)
X_OFFSET = 0.55 - 0.41 * X_SCALE
CONTENT_LAYOUT = "내지 1"


@dataclass
class Brand:
    cover: bytes | None = None
    logos: list[bytes] = field(default_factory=list)
    footer: str | None = None


def apply_design(deck: Path, customer: str) -> None:
    presentation = Presentation(deck)
    brand = _load_brand()
    footer = (f"{customer}  |  {PROJECT_LABEL}" if customer != DEFAULT_CUSTOMER
              else brand.footer or PROJECT_LABEL)
    ratio = SLIDE_WIDTH / presentation.slide_width
    presentation.slide_width = SLIDE_WIDTH
    presentation.part._element.sldSz.attrib.pop("type", None)
    _scale_template_parts(presentation, ratio)
    _restyle_theme(presentation)

    layouts: list[SlideLayout] = []
    for index, slide in enumerate(presentation.slides):
        if index == 0:
            _restyle_cover(slide, brand)
        elif slide.slide_layout.name == CONTENT_LAYOUT:
            _restyle_content(slide)
            if slide.slide_layout not in layouts:
                layouts.append(slide.slide_layout)
        else:
            _restyle_appendix_cover(slide, brand)
    for layout in layouts:
        _restyle_layout(layout, brand, footer)
    _use_single_font(presentation)
    presentation.save(deck)


def _load_brand() -> Brand:
    if not REFERENCE_PATH.is_file():
        return Brand()
    reference = Presentation(REFERENCE_PATH)
    pictures = [s for s in reference.slides[0].shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    cover = max(pictures, key=lambda s: s.width * s.height, default=None)
    logos = sorted((s for s in pictures if s is not cover), key=lambda s: s.left)
    footer = next(
        (s.text_frame.text for slide in reference.slides for s in slide.shapes
         if s.top > reference.slide_height * 0.9 and s.has_text_frame and "|" in s.text_frame.text),
        None,
    )
    return Brand(cover.image.blob if cover else None, [s.image.blob for s in logos], footer)


def _inches(value: int) -> float:
    return value / 914400


def _map_x(value: int) -> int:
    return int(Inches(X_OFFSET) + value * X_SCALE)


def _set_box(shape, left: float, top: float, width: float, height: float) -> None:
    shape.left, shape.top = Inches(left), Inches(top)
    shape.width, shape.height = Inches(width), Inches(height)


def _solid(parent: etree._Element | None) -> str | None:
    if parent is None:
        return None
    color = parent.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
    return None if color is None else color.get("val").upper()


def _line_color(shape) -> str | None:
    return _solid(shape._element.spPr.find(qn("a:ln")))


def _geometry(shape) -> str | None:
    preset = shape._element.spPr.find(qn("a:prstGeom"))
    return None if preset is None else preset.get("prst")


def _recolor(root: etree._Element, overrides: dict[str, str] | None = None) -> None:
    mapping = {**COLOR_MAP, **(overrides or {})}
    for node in root.iter(qn("a:srgbClr")):
        if any(parent.tag == qn("a:effectLst") for parent in node.iterancestors()):
            continue
        node.set("val", mapping.get(node.get("val").upper(), node.get("val")))


def _use_single_font(presentation: PresentationType) -> None:
    for part in presentation.part.package.iter_parts():
        if part.partname.startswith("/ppt/theme/"):
            root = etree.fromstring(part.blob)
            for tag in ("a:majorFont", "a:minorFont"):
                for font in root.iter(qn(tag)):
                    for child in font:
                        if (etree.QName(child).localname in ("latin", "ea", "cs")
                                or child.get("script") == "Hang"):
                            child.set("typeface", FONT)
                            child.attrib.pop("panose", None)
            part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8",
                                        standalone=True)
        elif hasattr(part, "_element"):
            tags = (qn(f"a:{tag}") for tag in ("latin", "ea", "cs", "sym", "buFont"))
            for node in part._element.iter(*tags):
                # "+mn-lt" 참조는 같은 글꼴로 바꾼 테마를 따른다.
                if not node.get("typeface", "").startswith("+"):
                    node.set("typeface", FONT)
                    for attr in ("panose", "pitchFamily", "charset"):
                        node.attrib.pop(attr, None)


def _restyle_theme(presentation: PresentationType) -> None:
    scheme = {
        "dk1": NAVY, "lt1": WHITE, "dk2": NAVY, "lt2": CARD, "accent1": TEAL, "accent2": NAVY,
        "accent3": BODY, "accent4": "A7D4D7", "accent5": DIVIDER, "accent6": RED, "hlink": TEAL,
        "folHlink": BODY,
    }
    for master in presentation.slide_masters:
        theme = master.part.part_related_by(RT.THEME)
        root = etree.fromstring(theme.blob)
        colors = root.find(f".//{qn('a:clrScheme')}")
        for name, value in scheme.items():
            node = colors.find(qn(f"a:{name}"))
            for child in list(node):
                node.remove(child)
            etree.SubElement(node, qn("a:srgbClr"), val=value)
        theme._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _style_runs(shape, size: float | None = None, color: str | None = None,
                bold: bool | None = None, spacing: int | None = None) -> None:
    for paragraph in shape.text_frame.paragraphs:
        for run in paragraph.runs:
            if run.font.size is not None and run.font.size < Pt(5):
                continue
            if size is not None:
                run.font.size = Pt(size)
            if color is not None:
                run.font.color.rgb = RGBColor.from_string(color)
            if bold is not None:
                run.font.bold = bold
            if spacing is not None:
                run._r.get_or_add_rPr().set("spc", str(spacing))


def _set_insets(shape, anchor: str | None = None, wrap: str | None = None) -> None:
    body = shape.text_frame._txBody.find(qn("a:bodyPr"))
    for attr in ("lIns", "tIns", "rIns", "bIns"):
        body.set(attr, "0")
    if anchor:
        body.set("anchor", anchor)
    if wrap:
        body.set("wrap", wrap)
    for tag in ("a:spAutoFit", "a:normAutofit"):
        for node in body.findall(qn(tag)):
            body.remove(node)


def _set_align(shape, align: str) -> None:
    for paragraph in shape.text_frame.paragraphs:
        paragraph._p.get_or_add_pPr().set("algn", align)


def _clear_fill(shape) -> None:
    shape.fill.background()
    shape.line.fill.background()


def _add_rect(slide: Slide, name: str, box: tuple[int, int, int, int], color: str):
    rect = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *box)
    rect.name = name
    rect.fill.solid()
    rect.fill.fore_color.rgb = RGBColor.from_string(color)
    rect.line.fill.background()
    rect._element.remove(rect._element.find(qn("p:style")))
    return rect


def _add_shadow(shape) -> None:
    properties = shape._element.spPr
    for node in properties.findall(qn("a:effectLst")):
        properties.remove(node)
    effects = etree.SubElement(properties, qn("a:effectLst"))
    shadow = etree.SubElement(
        effects, qn("a:outerShdw"),
        blurRad="38100", dist="19050", dir="5400000", algn="t", rotWithShape="0",
    )
    color = etree.SubElement(shadow, qn("a:srgbClr"), val=NAVY)
    etree.SubElement(color, qn("a:alpha"), val="14000")
    extensions = properties.find(qn("a:extLst"))
    if extensions is not None:
        properties.append(extensions)


def _text_width_inches(text: str, size: float) -> float:
    """굵은 글꼴의 대략적 폭. 부제목을 제목 바로 뒤에 놓는 데만 쓴다."""
    def em(char: str) -> float:
        if char in " .,·:()":
            return 0.3
        # 원문자(①) 같은 모호한 폭 문자는 전각으로 표시된다.
        if unicodedata.east_asian_width(char) in ("W", "F", "A"):
            return 0.95
        return 0.7 if char.isupper() else 0.58

    return sum(em(char) for char in text) * size / 72


def _style_table(shape, padding: float) -> None:
    properties = shape._element.graphic.graphicData.tbl.find(qn("a:tblPr"))
    properties.set("firstRow", "0")
    properties.set("bandRow", "0")
    for row_index, row in enumerate(shape.table.rows):
        for column_index, cell in enumerate(row.cells):
            current = _solid(cell._tc.tcPr)
            if row_index == 0:
                fill = NAVY
            elif column_index == 0:
                fill = PALE
            elif current in (None, WHITE, "F8FAFB"):
                fill = CARD
            else:
                fill = current
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(fill)
            cell.margin_top = cell.margin_bottom = Inches(padding)
            _set_cell_borders(cell)
            if row_index == 0:
                for paragraph in cell.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.color.rgb = RGBColor.from_string(WHITE)


def _set_cell_borders(cell) -> None:
    properties = cell._tc.get_or_add_tcPr()
    tags = ("a:lnL", "a:lnR", "a:lnT", "a:lnB")
    for tag in tags:
        for node in properties.findall(qn(tag)):
            properties.remove(node)
    # 테두리는 CT_TableCellProperties에서 채우기보다 앞에 온다.
    for index, tag in enumerate(tags):
        line = etree.Element(qn(tag), w=str(int(Pt(1))))
        fill = etree.SubElement(line, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=WHITE)
        properties.insert(index, line)


def _set_column_ratios(shape) -> None:
    ratios = TABLE_RATIOS.get(shape.table.cell(0, 0).text)
    if ratios:
        # 표 프레임 폭이 열 합계보다 좁을 수 있어 열 합계를 기준으로 한다.
        total = sum(column.width for column in shape.table.columns)
        for column, ratio in zip(shape.table.columns, ratios, strict=True):
            column.width = int(total * ratio)


def _remap_geometry(shape) -> None:
    if shape.has_table:
        shape.left, shape.width = _map_x(shape.left), int(shape.width * X_SCALE)
        for column in shape.table.columns:
            column.width = int(column.width * X_SCALE)
        return
    width, height = _inches(shape.width), _inches(shape.height)
    if abs(width - height) < 0.03 and width <= 0.3:  # 점·아이콘은 크기를 유지한다.
        shape.left = _map_x(shape.left + shape.width // 2) - shape.width // 2
    else:
        shape.left, shape.width = _map_x(shape.left), int(shape.width * X_SCALE)


def _is_card(shape) -> bool:
    if not shape.has_text_frame or not shape.text_frame.text.strip() or _geometry(shape) != "rect":
        return False
    if _inches(shape.left) < 6.4 or _inches(shape.width) < 2.4 or _inches(shape.height) < 0.35:
        return False
    scheme = shape._element.spPr.find(f"{qn('a:solidFill')}/{qn('a:schemeClr')}")
    return (_line_color(shape) in ("C00000", "D9D9D9")
            or _solid(shape._element.spPr) == "F2F2F2" or scheme is not None)


def _style_card(slide: Slide, shape, emphasized: bool) -> None:
    shape.fill.solid()
    shape.fill.fore_color.rgb = RGBColor.from_string(CARD)
    if emphasized:
        shape.line.color.rgb = RGBColor.from_string(RED)
        shape.line.width = Pt(1.25)
    else:
        shape.line.fill.background()
    _add_shadow(shape)
    body = shape.text_frame._txBody.find(qn("a:bodyPr"))
    body.set("lIns", str(int(Inches(0.16))))
    bar = _add_rect(slide, "Design card bar",
                    (shape.left, shape.top, Inches(0.06), shape.height), RED if emphasized else TEAL)
    shape._element.addnext(bar._element)


def _restyle_header(slide: Slide) -> None:
    title = subtitle = message = None
    for shape in slide.shapes:
        if not shape.has_text_frame:
            continue
        text = shape.text_frame.text.strip()
        top = _inches(shape.top)
        if top < 0.35 and text.startswith(":"):
            subtitle = shape
        elif top < 0.35 and re.match(r"^(\d+|A\d)\.", text):
            title = shape
        elif 0.55 < top < 0.8 and _inches(shape.width) > 9 and text:
            message = shape
    if not (title and subtitle and message):
        raise ValueError(f"본문 머리글 도형을 찾지 못했습니다: slide id {slide.slide_id}")

    title_width = _text_width_inches(title.text_frame.text.strip(), 15) + 0.15
    _set_box(title, 0.55, 0.12, title_width, 0.33)
    _set_insets(title, anchor="b", wrap="none")
    _set_align(title, "l")
    _style_runs(title, size=15, color=TEAL, bold=True)

    _set_box(subtitle, 0.55 + title_width + 0.08, 0.12, 7.0, 0.33)
    _set_insets(subtitle, anchor="b")
    _set_align(subtitle, "l")
    _style_runs(subtitle, size=13.5, color=BODY, bold=False)

    _set_box(message, 0.55, 0.50, 12.23, 0.78)
    _clear_fill(message)
    _set_insets(message, anchor="ctr")
    _set_align(message, "l")
    for paragraph in message.text_frame.paragraphs:
        paragraph.line_spacing = 1.05
    _style_runs(message, size=18, color=NAVY, bold=True, spacing=-50)

    _add_rect(slide, "Design divider",
              (Inches(0.55), Inches(1.33), Inches(12.23), Inches(0.025)), DIVIDER)


def _enlarge_text(slide: Slide) -> None:
    tags = (qn("a:rPr"), qn("a:endParaRPr"), qn("a:defRPr"))
    for node in slide.shapes._spTree.iter(*tags):
        size = node.get("sz")
        if size and int(size) in SIZE_MAP:
            node.set("sz", str(SIZE_MAP[int(size)]))


def _reclaim_padding(slide: Slide) -> None:
    """글자 위치가 바뀌지 않는 쪽 여백을 줄여 커진 글자의 줄바꿈을 줄인다."""
    narrow = Inches(0.02)
    for shape in slide.shapes:
        if shape.has_table or not shape.has_text_frame or not shape.text_frame.text.strip():
            continue
        frame = shape.text_frame
        align = {p._p.pPr.get("algn") if p._p.pPr is not None else None for p in frame.paragraphs}
        if align == {"ctr"}:
            if shape.height <= Inches(0.45):
                frame.margin_left = frame.margin_right = min(frame.margin_left, narrow)
        elif align <= {None, "l", "just"}:
            frame.margin_right = min(frame.margin_right, narrow)


def _keep_words_whole(slide: Slide) -> None:
    for paragraph in slide.shapes._spTree.iter(qn("a:p")):
        properties = paragraph.find(qn("a:pPr"))
        if properties is None:
            properties = etree.Element(qn("a:pPr"))
            paragraph.insert(0, properties)
        properties.set("eaLnBrk", "0")
        properties.set("latinLnBrk", "0")


def _restyle_page_number(slide: Slide) -> None:
    for shape in list(slide.shapes):
        if not shape.has_text_frame or _inches(shape.top) < 7.1:
            continue
        # 전체 쪽수("/ 10")는 지우고 현재 페이지 번호만 남긴다.
        if shape.text_frame.text.strip().startswith("/"):
            shape._element.getparent().remove(shape._element)
            continue
        number = _footer_text_box(shape.shape_id, shape.name, NUMBER_BOX,
                                  shape.text_frame.text.strip(), 1000, "r")
        shape._element.addprevious(number)
        shape._element.getparent().remove(shape._element)


def _xfrm(box: tuple[int, int, int, int]) -> str:
    x, y, cx, cy = box
    return (f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>')


def _footer_text_box(shape_id: int, name: str, box: tuple[int, int, int, int], text: str,
                     size: int, align: str) -> etree._Element:
    return parse_xml(
        f'<p:sp {nsdecls("p", "a")}>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/><p:cNvSpPr txBox="1"/>'
        f"<p:nvPr/></p:nvSpPr><p:spPr>{_xfrm(box)}<a:noFill/></p:spPr>"
        '<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0"><a:spAutoFit/>'
        f'</a:bodyPr><a:lstStyle/><a:p><a:pPr algn="{align}"/>'
        f'<a:r><a:rPr lang="ko-KR" sz="{size}" b="0"><a:solidFill><a:srgbClr val="{BODY}"/>'
        f'</a:solidFill><a:latin typeface="{FONT}"/></a:rPr><a:t>{escape(text)}</a:t></a:r>'
        "</a:p></p:txBody></p:sp>"
    )


def _footer_rule(shape_id: int) -> etree._Element:
    return parse_xml(
        f'<p:sp {nsdecls("p", "a")}>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="Design footer rule"/><p:cNvSpPr/><p:nvPr/>'
        f'</p:nvSpPr><p:spPr>{_xfrm(RULE_BOX)}<a:solidFill><a:srgbClr val="{DIVIDER}"/>'
        '</a:solidFill><a:ln><a:noFill/></a:ln><a:effectLst><a:outerShdw blurRad="40000" '
        'dist="23000" dir="5400000" rotWithShape="0"><a:srgbClr val="000000">'
        '<a:alpha val="35000"/></a:srgbClr></a:outerShdw></a:effectLst></p:spPr></p:sp>'
    )


def _restyle_content(slide: Slide) -> None:
    cards, stack, target_lines, footnotes = [], [], [], []
    for shape in list(slide.shapes):
        if shape.has_table:
            continue
        width, height = _inches(shape.width), _inches(shape.height)
        if width <= 0.04 and height > 0.3 and _solid(shape._element.spPr) == "0070C0":
            target_lines.append(shape)
        card = _is_card(shape)
        if card:
            cards.append((shape, _line_color(shape) == "C00000"))
        # 오른쪽 열의 강조 카드와 회색 테두리 상자가 분석 상자 묶음을 이룬다.
        if card or (_inches(shape.left) >= 6.4 and height >= 0.35
                    and _line_color(shape) == "7F7F7F"):
            stack.append(shape)
        if 6.55 <= _inches(shape.top) < 7.1 and shape.has_text_frame:
            footnotes.append(shape)
        if height <= 0.035 and _solid(shape._element.spPr) == "000000":
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string(TEAL)
            shape.line.fill.background()
            shape.height = Inches(0.025)
        if (_geometry(shape) in ("chevron", "homePlate")
                and _solid(shape._element.spPr) == "F2F2F2"):
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string(PALE)

    # 각주에서 '파랑 선'으로 부르는 L3 목표선은 파랑으로 유지한다.
    protected = {shape.shape_id for shape in target_lines}
    for shape in slide.shapes:
        text = shape.text_frame.text if shape.has_text_frame else ""
        keep_blue = shape.shape_id in protected or re.fullmatch(r"\s*L3 80%\s*", text)
        _recolor(shape._element, {"0070C0": BLUE} if keep_blue else None)
    _enlarge_text(slide)

    # 행이 많은 장은 표 여백을 줄여 다음 소제목과 겹치지 않게 한다.
    rows = sum(len(shape.table.rows) for shape in slide.shapes if shape.has_table)
    padding = 0.035 if rows >= 14 else 0.05
    for shape in list(slide.shapes):
        if shape.has_table:
            _style_table(shape, padding)
        _remap_geometry(shape)
        if shape.has_table:
            _set_column_ratios(shape)
        elif shape.has_text_frame and shape.text_frame.text.startswith("→ 단일 항목은"):
            shape.top += Inches(0.3)

    for shape in slide.shapes:
        if not shape.has_table and _geometry(shape) == "ellipse" and shape.text_frame.text.strip():
            _set_insets(shape, anchor="ctr", wrap="none")
            _set_align(shape, "ctr")
    _restyle_header(slide)
    for shape in footnotes:
        _style_runs(shape, color=MUTED)
        shape.top -= Inches(0.04)
    # 분석 상자 묶음 아래에는 여유가 있어 각 상자 높이를 늘린다.
    analysis = any(s.has_text_frame and s.text_frame.text.startswith("II. 분석 의미")
                   for s in slide.shapes)
    if analysis and len(stack) >= 3:
        for order, shape in enumerate(sorted(stack, key=lambda item: item.top)):
            shape.top += Inches(0.12) * order
            shape.height += Inches(0.12)
    for shape, emphasized in cards:
        _style_card(slide, shape, emphasized)
    _reclaim_padding(slide)
    _keep_words_whole(slide)
    # 바닥글 번호 서식이 앞 단계에 바뀌지 않도록 마지막에 적용한다.
    _restyle_page_number(slide)


def _add_cover_art(slide: Slide, brand: Brand) -> None:
    box = (Inches(7.0), Inches(0.06), Inches(6.27), Inches(7.38))
    if brand.cover:
        picture = slide.shapes.add_picture(io.BytesIO(brand.cover), *box)
        picture.name = "Design cover image"
    else:
        _add_rect(slide, "Design cover panel", box, TEAL)
    for blob, left, width in zip(brand.logos, (0.80, 3.02), (1.86, 1.23), strict=False):
        logo = slide.shapes.add_picture(
            io.BytesIO(blob), Inches(left), Inches(6.36), Inches(width), Inches(0.40)
        )
        logo.name = "Design logo"


def _place_text(shape, box: tuple[float, float, float, float], size: float, color: str,
                bold: bool) -> None:
    _set_box(shape, *box)
    _clear_fill(shape)
    _set_insets(shape, anchor="t", wrap="square")
    _set_align(shape, "l")
    _style_runs(shape, size=size, color=color, bold=bold)


def _restyle_cover(slide: Slide, brand: Brand) -> None:
    texts = []
    for shape in list(slide.shapes):
        _recolor(shape._element)
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:  # 템플릿의 빈 로고 자리표시
            shape._element.getparent().remove(shape._element)
        elif _inches(shape.height) <= 0.05:
            _set_box(shape, 0.80, 5.20, 5.91, 0.03)
            shape.fill.solid()
            shape.fill.fore_color.rgb = RGBColor.from_string(DIVIDER)
            shape.line.fill.background()
        else:
            texts.append(shape)
    customer, title, subtitle, date = sorted(texts, key=lambda item: item.top)
    _place_text(customer, (0.78, 0.60, 5.9, 0.4), 20, NAVY, True)
    _place_text(title, (0.78, 2.00, 5.95, 1.3), 40, NAVY, True)
    _place_text(subtitle, (0.80, 3.10, 6.1, 0.6), 14, BODY, False)
    _place_text(date, (0.80, 5.48, 5.9, 0.34), 14, BODY, False)
    _add_cover_art(slide, brand)


def _restyle_appendix_cover(slide: Slide, brand: Brand) -> None:
    texts = []
    for shape in slide.shapes:
        _recolor(shape._element)
        texts.append(shape)
    title, subtitle = sorted(texts, key=lambda item: item.top)
    _place_text(title, (0.78, 2.45, 5.9, 0.8), 40, NAVY, True)
    _place_text(subtitle, (0.80, 3.55, 5.9, 0.45), 17, BODY, False)
    _add_cover_art(slide, brand)


def _scale_template_parts(presentation: PresentationType, ratio: float) -> None:
    kinds = (qn("p:sp"), qn("p:pic"), qn("p:cxnSp"), qn("p:grpSp"), qn("p:graphicFrame"))
    for master in presentation.slide_masters:
        for part in [master, *master.slide_layouts]:
            tree = part.shapes._spTree
            for child in tree.iterchildren(*kinds):
                if child.tag == qn("p:grpSp"):
                    xfrm = child.find(f"{qn('p:grpSpPr')}/{qn('a:xfrm')}")
                elif child.tag == qn("p:graphicFrame"):
                    xfrm = child.find(qn("p:xfrm"))
                else:
                    xfrm = child.find(f"{qn('p:spPr')}/{qn('a:xfrm')}")
                if xfrm is None:
                    continue
                offset, extent = xfrm.find(qn("a:off")), xfrm.find(qn("a:ext"))
                offset.set("x", str(int(int(offset.get("x")) * ratio)))
                extent.set("cx", str(int(int(extent.get("cx")) * ratio)))
            _recolor(tree)


def _restyle_layout(layout: SlideLayout, brand: Brand, footer: str) -> None:
    tree = layout.shapes._spTree
    for shape in list(layout.shapes):
        if not shape.is_placeholder:
            tree.remove(shape._element)
    next_id = max(int(node.get("id")) for node in tree.iter(qn("p:cNvPr"))) + 1
    tree.append(_footer_rule(next_id))
    tree.append(_footer_text_box(next_id + 1, "Design footer text", FOOTER_BOX, footer, 900, "l"))
    for offset, (blob, box) in enumerate(zip(brand.logos, LOGO_BOXES, strict=False), start=2):
        _, relation = layout.part.get_or_add_image_part(io.BytesIO(blob))
        tree.append(CT_Picture.new_pic(next_id + offset, "Design footer logo", "logo", relation,
                                       *box))
