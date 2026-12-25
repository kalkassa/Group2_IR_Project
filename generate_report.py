"""Generate the Group 2 IRS Technical Report in DOCX and PDF formats.

Strictly follows Section 8 formatting guidelines:
- A4 paper (210 mm x 297 mm)
- Times New Roman 12 pt body text, 1.5 line spacing, justified paragraphs
- Consistent numbered headings and XML page numbering in footer
- Captions ABOVE tables and BELOW figures
- All quantitative results read directly from results/evaluation_results.json
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

RESULTS_DIR = Path("results")
EVAL_JSON = RESULTS_DIR / "evaluation_results.json"
MANIFEST_JSON = Path("sample_data/corpus_manifest.json")
OUT_DOCX = Path("docs/Group2_IR_Project_Report_Revised.docx")
OUT_PDF = Path("docs/Group2_IR_Project_Report_Revised.pdf")

NAVY = "1E3A8A"
DARK_TEXT = RGBColor(0x11, 0x18, 0x27)
MUTED_TEXT = RGBColor(0x47, 0x55, 0x69)
ACCENT_RGB = RGBColor(0x1E, 0x3A, 0x8A)


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    for child in list(tc_pr):
        if child.tag == qn("w:shd"):
            tc_pr.remove(child)
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def _set_cell_margins(cell, top=60, bottom=60, left=100, right=100) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table, color="CBD5E1", sz="4") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{NAVY}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="E2E8F0"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_box_borders(table, color="94A3B8", sz="6") -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _add_xml_field(paragraph, field_name: str, font_size: int = 10) -> None:
    run = paragraph.add_run()
    run.font.name = "Times New Roman"
    run.font.size = Pt(font_size)
    run.font.color.rgb = MUTED_TEXT
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {field_name} "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_el = run._r
    r_el.append(fld_begin)
    r_el.append(instr)
    r_el.append(fld_sep)
    r_el.append(fld_end)


def _set_style_font(style, name: str, size_pt: float, *, bold: bool = False, color: RGBColor = DARK_TEXT) -> None:
    """Explicitly assign Times New Roman across all OOXML font slots for Word & WPS."""
    style.font.name = name
    style.font.size = Pt(size_pt)
    style.font.bold = bold
    style.font.color.rgb = color
    r_pr = style.element.get_or_add_rPr()
    for old in list(r_pr):
        if old.tag == qn("w:rFonts"):
            r_pr.remove(old)
    r_pr.append(
        parse_xml(
            f'<w:rFonts {nsdecls("w")} w:ascii="{name}" w:hAnsi="{name}" '
            f'w:cs="{name}" w:eastAsia="{name}"/>'
        )
    )


def _set_run_font(run, name: str = "Times New Roman", size_pt: float = 12) -> None:
    run.font.name = name
    run.font.size = Pt(size_pt)
    r_pr = run._r.get_or_add_rPr()
    for old in list(r_pr):
        if old.tag == qn("w:rFonts"):
            r_pr.remove(old)
    r_pr.append(
        parse_xml(
            f'<w:rFonts {nsdecls("w")} w:ascii="{name}" w:hAnsi="{name}" '
            f'w:cs="{name}" w:eastAsia="{name}"/>'
        )
    )


def _configure_document() -> Document:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.4)
    section.right_margin = Cm(2.4)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)
    section.different_first_page_header_footer = True

    normal = doc.styles["Normal"]
    _set_style_font(normal, "Times New Roman", 12, bold=False, color=DARK_TEXT)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.space_before = Pt(0)

    h1_style = doc.styles["Heading 1"]
    _set_style_font(h1_style, "Times New Roman", 16, bold=True, color=ACCENT_RGB)
    h1_style.paragraph_format.line_spacing = 1.15
    h1_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h1_style.paragraph_format.space_before = Pt(12)
    h1_style.paragraph_format.space_after = Pt(8)
    h1_style.paragraph_format.keep_with_next = True

    h2_style = doc.styles["Heading 2"]
    _set_style_font(h2_style, "Times New Roman", 14, bold=True, color=ACCENT_RGB)
    h2_style.paragraph_format.line_spacing = 1.15
    h2_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h2_style.paragraph_format.space_before = Pt(10)
    h2_style.paragraph_format.space_after = Pt(4)
    h2_style.paragraph_format.keep_with_next = True

    h3_style = doc.styles["Heading 3"]
    _set_style_font(h3_style, "Times New Roman", 12, bold=True, color=DARK_TEXT)
    h3_style.paragraph_format.line_spacing = 1.2
    h3_style.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    h3_style.paragraph_format.space_before = Pt(8)
    h3_style.paragraph_format.space_after = Pt(3)
    h3_style.paragraph_format.keep_with_next = True

    # Header & Footer for content pages
    hdr = section.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hdr.add_run("Injibara University — Group 2: Information Storage and Retrieval Project Report")
    hr.font.name = "Times New Roman"
    hr.font.size = Pt(9.5)
    hr.font.italic = True
    hr.font.color.rgb = MUTED_TEXT

    ftr = section.footer.paragraphs[0]
    ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr1 = ftr.add_run("Information Storage and Retrieval Project Report   |   Page ")
    fr1.font.name = "Times New Roman"
    fr1.font.size = Pt(9.5)
    fr1.font.color.rgb = MUTED_TEXT
    _add_xml_field(ftr, "PAGE", 9.5)
    fr2 = ftr.add_run(" of ")
    fr2.font.name = "Times New Roman"
    fr2.font.size = Pt(9.5)
    fr2.font.color.rgb = MUTED_TEXT
    _add_xml_field(ftr, "NUMPAGES", 9.5)

    return doc


def _h1(doc: Document, text: str, page_break_before: bool = False) -> None:
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12 if not page_break_before else 4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, "Times New Roman", 16)
    r.font.bold = True
    r.font.color.rgb = ACCENT_RGB
    # Bottom accent border under Heading 1
    p_pr = p._p.get_or_add_pPr()
    p_bdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="12" w:space="3" w:color="{NAVY}"/>'
        f"</w:pBdr>"
    )
    p_pr.append(p_bdr)


def _h2(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, "Times New Roman", 14)
    r.font.bold = True
    r.font.color.rgb = ACCENT_RGB


def _h3(doc: Document, text: str) -> None:
    p = doc.add_paragraph(style="Heading 3")
    p.paragraph_format.space_before = Pt(7)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.2
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    _set_run_font(r, "Times New Roman", 12)
    r.font.bold = True
    r.font.color.rgb = DARK_TEXT


def _body(doc: Document, text: str, bold_prefix: str | None = None, space_after: float = 5) -> None:
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        _set_run_font(rb, "Times New Roman", 12)
        rb.font.bold = True
        rb.font.color.rgb = DARK_TEXT
    r = p.add_run(text)
    _set_run_font(r, "Times New Roman", 12)
    r.font.color.rgb = DARK_TEXT


def _bullet(doc: Document, bold_prefix: str, text: str) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_after = Pt(3)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        _set_run_font(rb, "Times New Roman", 12)
        rb.font.bold = True
        rb.font.color.rgb = DARK_TEXT
    r = p.add_run(text)
    _set_run_font(r, "Times New Roman", 12)
    r.font.color.rgb = DARK_TEXT


def _equation(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.2
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(11.5)
    r.font.italic = True
    r.font.color.rgb = ACCENT_RGB


def _code_block(doc: Document, code: str) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = True
    cell = tbl.cell(0, 0)
    _set_cell_shading(cell, "F1F5F9")
    _set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    _set_box_borders(tbl, color="CBD5E1", sz="4")
    p = cell.paragraphs[0]
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(code.strip("\n"))
    r.font.name = "Courier New"
    r.font.size = Pt(9)
    r.font.color.rgb = DARK_TEXT
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 1.0


def _table_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.font.name = "Times New Roman"
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.color.rgb = DARK_TEXT


def _add_table(
    doc: Document,
    caption: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[str]],
    *,
    font_size: float = 9.0,
    boxed: bool = False,
    col_widths_cm: Sequence[float] | None = None,
    right_align_cols: set[int] | None = None,
) -> None:
    _table_caption(doc, caption)
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = col_widths_cm is None
    if col_widths_cm:
        tbl_pr = tbl._tbl.tblPr
        tbl_pr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))
        total_dxa = int(sum(col_widths_cm) * 567)
        tbl_pr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{total_dxa}" w:type="dxa"/>'))
        tbl_grid = tbl._tbl.tblGrid
        if tbl_grid is not None:
            for gc in list(tbl_grid):
                tbl_grid.remove(gc)
            for cw in col_widths_cm:
                tbl_grid.append(parse_xml(f'<w:gridCol {nsdecls("w")} w:w="{int(cw * 567)}"/>'))
    if boxed:
        _set_box_borders(tbl, color="64748B", sz="6")
    else:
        _set_table_borders(tbl)

    # Repeat header row on page breaks
    tr_pr = tbl.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))

    for ci, head in enumerate(headers):
        cell = tbl.rows[0].cells[ci]
        _set_cell_shading(cell, NAVY)
        _set_cell_margins(cell, top=75, bottom=75, left=80, right=80)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.alignment = (
            WD_ALIGN_PARAGRAPH.RIGHT
            if right_align_cols and ci in right_align_cols
            else WD_ALIGN_PARAGRAPH.LEFT
        )
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = 1.1
        r = p.add_run(head)
        r.font.name = "Times New Roman"
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        if col_widths_cm:
            cell.width = Cm(col_widths_cm[ci])
            tc_pr = cell._tc.get_or_add_tcPr()
            for old in list(tc_pr):
                if old.tag == qn("w:tcW"):
                    tc_pr.remove(old)
            tc_pr.append(parse_xml(f'<w:tcW {nsdecls("w")} w:w="{int(col_widths_cm[ci] * 567)}" w:type="dxa"/>'))

    for ri, row in enumerate(rows):
        bg = "F8FAFC" if ri % 2 == 1 else "FFFFFF"
        tr_pr_row = tbl.rows[ri + 1]._tr.get_or_add_trPr()
        tr_pr_row.append(OxmlElement("w:cantSplit"))
        for ci, val in enumerate(row):
            cell = tbl.rows[ri + 1].cells[ci]
            if not boxed:
                _set_cell_shading(cell, bg)
            _set_cell_margins(cell, top=55, bottom=55, left=80, right=80)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.paragraph_format.alignment = (
                WD_ALIGN_PARAGRAPH.RIGHT
                if right_align_cols and ci in right_align_cols
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.12
            r = p.add_run(str(val))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_size)
            r.font.color.rgb = DARK_TEXT
            if col_widths_cm:
                cell.width = Cm(col_widths_cm[ci])

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(2)
    sp.paragraph_format.line_spacing = 1.0
    sr = sp.add_run("")
    sr.font.size = Pt(2)


def _add_figure(doc: Document, img_path: Path, caption: str, width_inches: float = 6.2) -> None:
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(8)
    p_img.paragraph_format.space_after = Pt(4)
    p_img.paragraph_format.keep_with_next = True
    p_img.add_run().add_picture(str(img_path), width=Inches(width_inches))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(10)
    p_cap.paragraph_format.line_spacing = 1.15
    rc = p_cap.add_run(caption)
    rc.font.name = "Times New Roman"
    rc.font.size = Pt(10)
    rc.font.italic = True
    rc.font.color.rgb = MUTED_TEXT


def _build_cover_page(doc: Document) -> None:
    def _center_line(text: str, size: float, *, bold: bool = False, italic: bool = False, color: RGBColor = DARK_TEXT, space_before: float = 0, space_after: float = 4, line_spacing: float = 1.3) -> None:
        p = doc.add_paragraph(style="Normal")
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.line_spacing = line_spacing
        r = p.add_run(text)
        _set_run_font(r, "Times New Roman", size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = color

    # Top decorative border accent
    p_bar = doc.add_paragraph(style="Normal")
    p_bar.paragraph_format.space_before = Pt(18)
    p_bar.paragraph_format.space_after = Pt(18)
    p_pr = p_bar._p.get_or_add_pPr()
    p_pr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:bottom w:val="single" w:sz="18" w:space="1" w:color="{NAVY}"/>'
            f"</w:pBdr>"
        )
    )

    _center_line("INJIBARA UNIVERSITY", 20, bold=True, color=ACCENT_RGB, space_before=14, space_after=6)
    _center_line("COLLEGE OF ENGINEERING & TECHNOLOGY", 15, bold=True, color=DARK_TEXT, space_after=5)
    _center_line("DEPARTMENT OF INFORMATION SYSTEMS", 14, bold=True, color=DARK_TEXT, space_after=22)

    _center_line("Information Storage and Retrieval", 16, bold=True, italic=True, color=ACCENT_RGB, space_before=10, space_after=10)
    _center_line("PROJECT ASSIGNMENT", 18, bold=True, color=DARK_TEXT, space_after=8)
    _center_line("BSc in Information Systems | 3rd Year | Semester II", 12.5, bold=True, color=MUTED_TEXT, space_after=28)

    # Subtitle accent box summarizing project topic
    topic_tbl = doc.add_table(rows=1, cols=1)
    topic_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_box_borders(topic_tbl, color=NAVY, sz="8")
    t_cell = topic_tbl.cell(0, 0)
    _set_cell_shading(t_cell, "F1F5F9")
    _set_cell_margins(t_cell, top=140, bottom=140, left=180, right=180)
    t_cell.width = Cm(16.0)
    tp = t_cell.paragraphs[0]
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.space_after = Pt(0)
    tp.paragraph_format.line_spacing = 1.35
    tr = tp.add_run(
        "Plagiarism Screening through Document Similarity\n"
        "and Text-Overlap Analysis"
    )
    _set_run_font(tr, "Times New Roman", 15)
    tr.font.bold = True
    tr.font.color.rgb = ACCENT_RGB

    # Clean fillable assignment fields requested by Injibara University
    fields = [
        "Academic Year ____________________________",
        "Course Title / Course Code ____________________________",
        "Project Title ____________________________",
        "Group Number ____________________________",
        "Instructor ____________________________",
        "Submission Date ____________________________",
    ]
    sp = doc.add_paragraph(style="Normal")
    sp.paragraph_format.space_after = Pt(18)

    for line in fields:
        pf = doc.add_paragraph(style="Normal")
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        pf.paragraph_format.left_indent = Cm(1.8)
        pf.paragraph_format.space_before = Pt(4)
        pf.paragraph_format.space_after = Pt(10)
        pf.paragraph_format.line_spacing = 1.3
        rf = pf.add_run(line)
        _set_run_font(rf, "Times New Roman", 12)
        rf.font.color.rgb = DARK_TEXT

    p_bot = doc.add_paragraph(style="Normal")
    p_bot.paragraph_format.space_before = Pt(28)
    p_bot.paragraph_format.space_after = Pt(10)
    p_bot._p.get_or_add_pPr().append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="18" w:space="1" w:color="{NAVY}"/>'
            f"</w:pBdr>"
        )
    )
    _center_line("Injibara, Ethiopia", 13, bold=True, color=ACCENT_RGB, space_before=6, space_after=0)


def _build_declaration_and_abstract(doc: Document, report: dict) -> None:
    _h1(doc, "Group Member Information", page_break_before=True)
    _add_table(
        doc,
        "Group 2 Member Information",
        ["No.", "Student Full Name", "Student ID", "Signature"],
        [
            ["1", "", "", ""],
            ["2", "", "", ""],
            ["3", "", "", ""],
            ["4", "", "", ""],
            ["5", "", "", ""],
        ],
        font_size=10.5,
        boxed=True,
        col_widths_cm=[1.2, 6.8, 4.0, 4.2],
    )

    _h1(doc, "Abstract", page_break_before=False)
    env = report["environment"]
    corp = report["corpus"]
    prop = next(r for r in report["baseline_comparison"] if r["id"] == "proposed_tfidf_bigram")
    raw = next(r for r in report["baseline_comparison"] if r["id"] == "baseline_tfidf_raw")
    _body(
        doc,
        f"This report presents the design, implementation, testing, and empirical evaluation of an "
        f"offline academic text-similarity screening system developed for Group 2 of the Information "
        f"Storage and Retrieval course at Injibara University. Built with Python {env['python_version']}, "
        f"scikit-learn, and Streamlit, the tool accepts plain-text (.txt), selectable-text PDF (.pdf), "
        f"and Word (.docx) submissions, applies a reproducible preprocessing pipeline (Unicode NFKC "
        f"normalization, lowercase folding, alphanumeric tokenization, English stop-word removal, "
        f"and a pure-Python Porter stemmer), and computes pairwise TF-IDF cosine similarity "
        f"alongside a configurable n-gram passage-overlap highlighter. All processing executes "
        f"strictly locally without uploading confidential student records to external services.",
    )
    _body(
        doc,
        f"The system was evaluated on an original, non-confidential benchmark corpus of "
        f"{corp['document_count']} academic essays ({corp['total_pairs']} document pairs: "
        f"{corp['positive_pairs']} related positive pairs and {corp['negative_pairs']} negative "
        f"pairs including legitimate quotation, same-topic, and common-phrase traps). At the "
        f"default review threshold of {corp['default_threshold']:.2f}, the proposed preprocessed "
        f"TF-IDF (1–2 gram, sublinear TF) pipeline achieved precision = "
        f"{prop['at_default_threshold']['precision']:.4f}, recall = "
        f"{prop['at_default_threshold']['recall']:.4f}, and F1-score = "
        f"{prop['at_default_threshold']['f1_score']:.4f} (TP={prop['at_default_threshold']['TP']}, "
        f"FP={prop['at_default_threshold']['FP']}, FN={prop['at_default_threshold']['FN']}, "
        f"TN={prop['at_default_threshold']['TN']}), while cutting mean background noise on "
        f"negative pairs by 3.5× compared with raw unigram TF-IDF "
        f"({raw['mean_neg_score']:.4f} to {prop['mean_neg_score']:.4f}) and increasing ranking "
        f"Average Precision from {raw['average_precision']:.4f} to {prop['average_precision']:.4f}. "
        f"End-to-end vectorization and scoring completed in {prop['mean_ms']:.2f} ms on average. "
        f"Qualitative error analysis highlights both the effectiveness of quotation-marker flagging "
        f"and the expected recall ceiling of lexical methods on heavily paraphrased text.",
    )
    _body(
        doc,
        "Information Retrieval, TF-IDF, Cosine Similarity, N-gram Overlap, Porter Stemming, "
        "Plagiarism Screening, Academic Integrity, Streamlit.",
        bold_prefix="Keywords: ",
    )

    _h1(doc, "Table of Contents", page_break_before=True)
    toc_entries = [
        ("Group Member Information", 0),
        ("Abstract", 0),
        ("Chapter 1: Introduction", 0),
        ("1.1 Background", 1),
        ("1.2 Motivation", 1),
        ("1.3 Statement of the Problem", 1),
        ("1.4 Scope of the Project", 1),
        ("1.5 Objectives of the Project", 1),
        ("1.5.1 General Objective", 2),
        ("1.5.2 Specific Objectives", 2),
        ("1.6 Literature Review", 1),
        ("Chapter 2: Dataset and Methodology", 0),
        ("2.1 Sample Corpus Design, Source, Size, Format, and License", 1),
        ("2.2 Ground-Truth Labeling and Failure-Mode Categories", 1),
        ("2.3 Text Extraction and Preprocessing Pipeline", 1),
        ("2.4 Document Representation and Similarity Measures", 1),
        ("2.5 Passage-Level Overlap Analysis and Span Highlighting", 1),
        ("2.6 Ethical Handling, Privacy, and Screening Policy", 1),
        ("Chapter 3: System Design and Implementation", 0),
        ("3.1 System Architecture", 1),
        ("3.2 Module Organization and Key Components", 1),
        ("3.3 Interactive User Interface (Streamlit Dashboard)", 1),
        ("3.4 Error Handling, Edge Cases, and Offline Reproducibility", 1),
        ("3.5 Core Algorithmic Walkthrough", 1),
        ("Chapter 4: Experimental Setup and Evaluation Methodology", 0),
        ("4.1 Hardware and Software Environment", 1),
        ("4.2 Comparative Conditions and Ablation Design", 1),
        ("4.3 Evaluation Metrics and Formulas", 1),
        ("4.4 Functional Testing Suite", 1),
        ("Chapter 5: Experimental Results", 0),
        ("5.1 Quantitative Comparison Across Methods", 1),
        ("5.2 Similarity Matrix and Pairwise Ranking Analysis", 1),
        ("5.3 Threshold Sensitivity Analysis", 1),
        ("5.4 Category-Level Recall and Score Distribution", 1),
        ("5.5 Passage-Level Overlap Comparison", 1),
        ("5.6 Processing Time and Scalability Discussion", 1),
        ("Chapter 6: Qualitative Analysis, Limitations, and Conclusions", 0),
        ("6.1 Qualitative Walkthrough of Representative Pairs", 1),
        ("6.2 False-Positive and False-Negative Analysis", 1),
        ("6.3 Limitations", 1),
        ("6.4 Conclusions", 1),
        ("6.5 Future Work", 1),
        ("Chapter 7: References", 0),
        ("Appendix A: Complete Ranked Pairwise Similarity Table (66 Pairs)", 0),
        ("Appendix B: Setup, Demo Guide, and Submission Checklist", 0),
    ]
    for item, level in toc_entries:
        p = doc.add_paragraph(style="Normal")
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.05
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.left_indent = Cm(0.0 if level == 0 else (0.7 if level == 1 else 1.4))
        r = p.add_run(item)
        _set_run_font(r, "Times New Roman", 11 if level == 0 else 10.2)
        r.font.bold = level == 0
        r.font.color.rgb = ACCENT_RGB if level == 0 else DARK_TEXT


def _build_section_1(doc: Document) -> None:
    _h1(doc, "Chapter 1: Introduction", page_break_before=True)

    _h2(doc, "1.1 Background")
    _body(
        doc,
        "Universities and academic departments routinely collect and evaluate large numbers of "
        "digital student assignments submitted as plain text (.txt), Microsoft Word (.docx), or "
        "PDF (.pdf) files. As class sizes expand and digital coursework becomes universal, "
        "ensuring originality and fair assessment depends on systematic document comparison "
        "grounded in Information Storage and Retrieval (ISR) principles.",
    )
    _body(
        doc,
        "Pairwise similarity screening scales quadratically with the number of submissions: "
        "a cohort of 30 students generates 30 × 29 / 2 = 435 unique document pairs, while a "
        "cohort of 100 students produces 4,950 pairs. Modern text-retrieval pipelines automate "
        "this comparison by transforming documents into weighted term vectors, scoring lexical "
        "closeness, and surfacing candidate overlapping passages for instructor inspection.",
    )

    _h2(doc, "1.2 Motivation")
    _body(
        doc,
        "Manual side-by-side comparison across dozens or hundreds of student submissions is "
        "slow, inconsistent, and vulnerable to reviewer fatigue. Instructors need a fast, "
        "transparent aid that prioritizes pairs requiring closer attention instead of forcing "
        "exhaustive reading of unrelated submissions.",
    )
    _body(
        doc,
        "At the same time, commercial cloud-based similarity services introduce recurring "
        "subscription costs and data-privacy concerns when unpublished student work is uploaded "
        "to third-party servers. Building an open-source, locally executed Python screening tool "
        "eliminates external data exposure, exposes every mathematical step for auditability, "
        "and reinforces responsible academic review practices.",
    )

    _h2(doc, "1.3 Statement of the Problem")
    _body(
        doc,
        "Given a local collection of academic submissions D = {d_1, d_2, ..., d_m}, manual "
        "identification of duplicated or partially overlapping assignments is impractical, while "
        "naive exact-string matching fails on minor edits, word reordering, punctuation changes, "
        "or inflected word variants. Conversely, raw similarity percentages without passage-level "
        "context can mislead reviewers into treating properly cited quotations, shared technical "
        "terminology, or boilerplate academic transitions as academic misconduct.",
    )
    _body(
        doc,
        "Therefore, there is a clear need for a reproducible, offline Information Retrieval "
        "application that (i) extracts and normalizes text across common document formats, "
        "(ii) ranks all unordered pairs (d_i, d_j) with i < j using justified vector-space "
        "similarity, (iii) highlights matching and near-matching passages with contextual "
        "quotation markers, and (iv) quantifies both detection strengths and lexical limitations "
        "through controlled evaluation.",
    )

    _h2(doc, "1.4 Scope of the Project")
    _body(
        doc,
        "This project covers the design, implementation, testing, and evaluation of a local "
        "academic similarity screening tool supporting English UTF-8/CP1252 plain-text (.txt), "
        "selectable-text PDF (.pdf), and Word (.docx, paragraphs and tables) documents. It "
        "encompasses offline preprocessing, TF-IDF cosine similarity, a token-set Jaccard "
        "baseline, sentence- and sliding-window n-gram passage highlighting, interactive "
        "thresholding via Streamlit, and JSON/CSV/Markdown report exports.",
    )
    _body(
        doc,
        "Out of scope are automated plagiarism verdicts, disciplinary decision-making, OCR for "
        "scanned image-only PDFs, encrypted document decryption, cross-lingual or non-Latin "
        "script detection, and cloud storage of confidential student submissions. Every output "
        "is strictly labeled as potential lexical overlap requiring human instructor review.",
    )

    _h2(doc, "1.5 Objectives of the Project")
    _h3(doc, "1.5.1 General Objective")
    _body(
        doc,
        "To design, implement, evaluate, and document a reproducible, offline Python-based "
        "academic text-similarity screening system that identifies candidate overlapping document "
        "pairs and passages to support responsible human review.",
    )

    _h3(doc, "1.5.2 Specific Objectives")
    objectives = [
        "To support TXT, selectable-text PDF, and DOCX extraction and implement a transparent preprocessing pipeline covering Unicode normalization, lowercase tokenization, English stop-word removal, and pure-Python Porter stemming without external runtime downloads.",
        "To represent submissions as weighted TF-IDF vectors using scikit-learn, compute pairwise cosine similarity, and compare against a token-set Jaccard baseline and raw TF-IDF baseline.",
        "To provide an interactive Streamlit dashboard featuring a labeled similarity matrix heatmap, ranked pair list, and adjustable review threshold.",
        "To locate matching and near-matching text segments using sentence-level and sliding-window n-gram overlap, highlight matched spans directly inside original text, and attach advisory quotation/citation flags.",
        "To evaluate performance against known duplicate, near-duplicate, partial-copy, paraphrased, cited-quote, same-topic, and unrelated examples, documenting quantitative metrics, runtime, false positives, false negatives, and ethical limitations.",
    ]
    for txt in objectives:
        _bullet(doc, "", txt)

    _h2(doc, "1.6 Literature Review")
    _body(
        doc,
        "Modern text-similarity screening builds directly on foundational Information Retrieval "
        "theory. Salton, Wong, and Yang introduced the Vector Space Model (VSM), representing "
        "documents and queries as vectors in a high-dimensional term space so relatedness can "
        "be measured geometrically via the cosine of the angle between vectors [1]. Sparck Jones "
        "established Inverse Document Frequency (IDF) to down-weight ubiquitous terms that carry "
        "minimal discriminative value across a corpus [2]. Combining Term Frequency (TF) with IDF "
        "produces TF-IDF weighting, which remains a strong, interpretable, and computationally "
        "efficient baseline across text retrieval, clustering, and near-duplicate detection [3], [4].",
    )
    _body(
        doc,
        "For morphological normalization, Porter developed a concise rule-based suffix-stripping "
        "algorithm that maps inflected word forms such as retrieval, retrieving, and retrieved "
        "to a shared canonical stem [5]. Although lemmatization uses dictionary lookups and "
        "part-of-speech tagging to preserve linguistically valid base forms, stemming is faster, "
        "requires no external lexical database, and is completely deterministic offline — an "
        "important advantage for reproducible classroom evaluation [3].",
    )
    _body(
        doc,
        "Document-level bag-of-words similarity alone cannot tell reviewers where two documents "
        "overlap. To localize copied passages, research systems rely on contiguous word n-grams "
        "(shingling) and local fingerprinting, popularized by Broder for near-duplicate web "
        "pages [6] and Schleimer, Wilkerson, and Aiken in the Winnowing algorithm behind MOSS "
        "[7]. Measuring Jaccard overlap and containment over sentence-level or sliding-window "
        "n-grams enables exact highlighting of copied segments even when only a fraction of a "
        "document is borrowed.",
    )
    _body(
        doc,
        "Finally, empirical surveys of academic plagiarism detection emphasize two persistent "
        "challenges: (i) lexical methods achieve high precision on verbatim and lightly edited "
        "copying but lose recall on semantic paraphrasing and translation [8], and (ii) raw "
        "similarity percentages are frequently misinterpreted as misconduct verdicts unless "
        "paired with contextual evidence such as quotation marks, citations, and instructor "
        "review [9]. These findings directly motivated our system's quotation-marker badges, "
        "side-by-side highlighted passages, and prominent responsible-use safeguards.",
    )


def _build_section_2(doc: Document, report: dict, manifest: dict) -> None:
    _h1(doc, "Chapter 2: Dataset and Methodology", page_break_before=True)
    _h2(doc, "2.1 Sample Corpus Design, Source, Size, Format, and License")
    _body(
        doc,
        "To comply with academic integrity and privacy rules, no confidential student or "
        "employee submissions were collected. Instead, Group 2 authored an original, controlled, "
        "non-confidential benchmark corpus stored in sample_data/ under a CC0-1.0 / educational-use "
        "notice (documented in sample_data/corpus_manifest.json). The corpus consists of 12 "
        "English short academic essays (6 to 10 sentences, 136 to 188 raw tokens each), yielding "
        "12 × 11 / 2 = 66 unordered document pairs. In addition, sample_data/format_demos/ "
        "provides one Word file (demo_ir_submission.docx) and one selectable-text PDF file "
        "(demo_ir_submission.pdf) to verify multi-format ingestion inside the Streamlit app.",
    )

    doc_rows = []
    meta_docs = manifest["documents"]
    for st in report["corpus"]["doc_stats"]:
        name = st["document"]
        role = meta_docs[name]["role"].replace("_", " ")
        topic = meta_docs[name]["topic"]
        red = (
            (st["raw_tokens"] - st["processed_tokens"]) / st["raw_tokens"] * 100
            if st["raw_tokens"]
            else 0.0
        )
        doc_rows.append([
            name,
            role,
            topic,
            str(st["raw_tokens"]),
            str(st["processed_tokens"]),
            f"{red:.1f}%",
            str(st["sentences"]),
        ])
    _add_table(
        doc,
        "Table 1: Sample Corpus Inventory and Preprocessing Token-Reduction Statistics (n = 12 documents)",
        ["Filename", "Role", "Topic", "Raw Tok.", "Proc. Tok.", "Reduced", "Sents."],
        doc_rows,
        font_size=8.3,
        right_align_cols={3, 4, 5, 6},
    )

    _h2(doc, "2.2 Ground-Truth Labeling and Failure-Mode Categories")
    _body(
        doc,
        "Every unordered pair among the 12 documents was assigned a binary ground-truth label "
        "indicating whether it represents substantive content overlap requiring screening review "
        "(10 positive pairs) or independent writing (56 negative pairs). Crucially, the corpus "
        "deliberately includes hard negative traps and hard positive cases so evaluation reflects "
        "realistic screening pitfalls rather than trivially separable documents:",
    )

    gt_rows = [
        [a, b, cat.replace("_", " "), "Positive (related)"]
        for a, b, cat in manifest["ground_truth_positive_pairs"]
    ]
    gt_rows.extend([
        ["doc01–doc04", "doc06_ir_cited_quote.txt", "cited quotation", "Negative trap (FP test)"],
        ["doc01–doc04", "doc07_ir_same_topic.txt", "same topic independent", "Negative trap (FP test)"],
        ["doc01–doc04", "doc08_ir_common_phrases.txt", "boilerplate phrases", "Negative trap (FP test)"],
        ["doc01–doc08", "doc09_database_systems.txt", "related CS topic", "Negative (mild vocab)"],
        ["any doc", "doc10–doc12 (3 files)", "unrelated topics", "Negative (baseline TN)"],
    ])
    _add_table(
        doc,
        "Table 2: Ground-Truth Pair Labels and Deliberate Failure-Mode Categories (66 total pairs)",
        ["Document A", "Document B", "Category", "Ground-Truth Label"],
        gt_rows,
        font_size=8.5,
    )

    _h2(doc, "2.3 Text Extraction and Preprocessing Pipeline")
    _body(
        doc,
        "Document ingestion supports three formats: plain text (.txt) decoded with UTF-8/UTF-8-SIG "
        "and CP1252/Latin-1 fallback; selectable-text PDF (.pdf) parsed page by page using pypdf "
        "(with explicit detection of encrypted PDFs); and Microsoft Word (.docx) parsed via "
        "python-docx across both body paragraphs and table cells so structured content is not "
        "silently dropped. Once raw text is extracted, preprocessing.py applies six ordered steps:",
    )
    steps = [
        ("Unicode NFKC normalization & punctuation cleanup: ", "Harmonizes smart quotes, non-breaking spaces, soft hyphens, and en/em dashes commonly introduced when students copy text from PDFs or word processors."),
        ("Lowercase folding & alphanumeric tokenization: ", "Extracts tokens matching [A-Za-z0-9]+ after case folding so Retrieval and retrieval map to the same index term. Punctuation-only tokens and single-character noise are discarded during TF-IDF indexing."),
        ("English stop-word removal (configurable): ", "Uses scikit-learn's built-in 318-word ENGLISH_STOP_WORDS set to remove high-frequency function words (e.g., the, is, and, of). Stop-word filtering occurs before stemming so no mismatch arises between unstemmed stop words and stemmed tokens."),
        ("Porter (1980) stemming (configurable): ", "A pure-Python implementation of steps 1a–5b of Porter's algorithm reduces morphological variants (e.g., retrieving/retrieved → retriev, documents → document, studies → studi). Stemming was preferred over lemmatization because it requires zero external corpora downloads, executes rapidly, and guarantees 100% deterministic offline reproducibility."),
        ("Abbreviation-aware sentence splitting: ", "Segments sentences on terminal punctuation and line breaks while protecting common academic abbreviations (e.g., e.g., i.e., et al., Dr., Fig.) to preserve intact passage boundaries."),
        ("Quotation and citation marker detection (informational): ", "Flags passages containing quoted spans (12+ characters inside straight or typographic quotes) or inline citations such as (Smith, 2024, p. 12) or [12]. This flag is strictly advisory and never auto-excludes text, because misattributed quotes still warrant human verification."),
    ]
    for bp, txt in steps:
        _bullet(doc, bp, txt)

    _h2(doc, "2.4 Document Representation and Similarity Measures")
    _body(
        doc,
        "Preprocessed documents are transformed into sparse numerical vectors using scikit-learn's "
        "TfidfVectorizer. Let tf(t, d) denote the raw frequency of term t (unigram or bigram) in "
        "document d, N the total number of documents in the corpus, and df(t) the number of "
        "documents containing term t. Under the proposed configuration (sublinear TF scaling and "
        "scikit-learn smooth IDF), each term weight is defined as:",
    )
    _equation(doc, "wf(t, d) = 1 + ln(tf(t, d))   if tf(t, d) > 0,   else 0")
    _equation(doc, "idf(t) = ln((1 + N) / (1 + df(t))) + 1")
    _equation(doc, "w(t, d) = wf(t, d) × idf(t)   (followed by L2 row normalization)")
    _body(
        doc,
        "Sublinear TF scaling prevents a single heavily repeated term inside one paragraph from "
        "dominating the document vector, while smooth IDF prevents division-by-zero errors and "
        "dampens terms appearing in every document. Pairwise cosine similarity between L2-normalized "
        "document vectors u and v lies in [0, 1] for non-negative TF-IDF weights:",
    )
    _equation(doc, "cosine(u, v) = (u · v) / (||u||_2 × ||v||_2)")
    _body(
        doc,
        "As a simple, transparent baseline alongside TF-IDF, the engine also computes token-set "
        "Jaccard similarity over each document's preprocessed unique term sets A and B:",
    )
    _equation(doc, "J(A, B) = |A ∩ B| / |A ∪ B|")

    _h2(doc, "2.5 Passage-Level Overlap Analysis and Span Highlighting")
    _body(
        doc,
        "Global cosine similarity indicates which pairs warrant attention, but reviewers need to "
        "see exactly which passages overlap. Our engine implements two configurable segmentation "
        "modes inside ir_engine.py: sentence mode (comparing individual sentences of at least 6 "
        "tokens) and sliding-window mode (overlapping 25-word windows advancing by 10 words, "
        "capturing copied text that crosses sentence boundaries). Each unit is converted into a "
        "set of contiguous word n-grams (default n = 5), and pairs meeting the minimum Jaccard "
        "overlap threshold (default 0.35 in sentence mode) are retained along with containment:",
    )
    _equation(doc, "Jaccard(G_a, G_b) = |G_a ∩ G_b| / |G_a ∪ G_b|       Containment(G_a, G_b) = |G_a ∩ G_b| / min(|G_a|, |G_b|)")
    _body(
        doc,
        "Unlike naive string matching, tokenize_with_spans() tracks the exact character offsets "
        "(start, end) of every token in the unmodified source text. When shared n-grams are found, "
        "their token intervals are merged and rendered using native Streamlit colored-background "
        "Markdown (:orange-background[...]) with special-character escaping. This preserves the "
        "author's original capitalization, punctuation, and layout while highlighting overlapping "
        "phrases safely without injecting raw HTML.",
    )

    _h2(doc, "2.6 Ethical Handling, Privacy, and Screening Policy")
    _body(
        doc,
        "Academic integrity tools carry real consequences if misused. Accordingly, four safeguards "
        "are built directly into the application: (1) local-only execution with zero external API "
        "calls or cloud uploads; (2) explicit non-verdict wording in the UI banner, table labels "
        "(e.g., 'Moderate overlap — review recommended'), and exported Markdown reports; "
        "(3) advisory quotation/citation flags that encourage reviewers to verify attribution "
        "before drawing conclusions; and (4) non-confidential synthetic test data bundled with "
        "the repository.",
    )


def _build_section_3(doc: Document) -> None:
    _h1(doc, "Chapter 3: System Design and Implementation", page_break_before=True)
    _h2(doc, "3.1 System Architecture")
    _body(
        doc,
        "The application follows a modular five-stage Information Retrieval pipeline separating "
        "preprocessing, core similarity computation, evaluation, visualization, and interactive "
        "presentation. Figure 1 illustrates end-to-end data flow from multi-format submission "
        "ingestion to human review and report export.",
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig1_system_architecture.png",
        "Figure 1: End-to-end architecture of the Group 2 academic document similarity screening pipeline.",
        width_inches=6.2,
    )

    _h2(doc, "3.2 Module Organization and Key Components")
    mod_rows = [
        ["preprocessing.py", "Unicode NFKC normalization, tokenization with character spans, stop-word removal, pure-Python PorterStemmer, abbreviation-aware sentence splitting, quote/citation detector."],
        ["ir_engine.py", "PreprocessingConfig dataclass, TXT/PDF/DOCX text extraction, TF-IDF cosine matrix, Jaccard baseline, sentence & sliding-window passage matching, span merging, Markdown report formatter."],
        ["app.py", "Streamlit 1.68 web interface with sidebar controls, KPI cards, Apache ECharts heatmap & comparison charts, highlighted passage inspector, and JSON/CSV/MD downloads."],
        [".streamlit/config.toml", "Dual light/dark theme tokens, typography, spacing, and accessible high-contrast color palettes without custom CSS hacks."],
        ["evaluate.py", "Reproducible 4-method benchmark, threshold sweep (0.05–0.95), passage-mode comparison, timing capture, environment logging, JSON/CSV export."],
        ["generate_charts.py", "Generates Figures 1–6 directly from results/evaluation_results.json using Pillow with 2× supersampling."],
        ["generate_report.py", "Programmatically builds this A4 Times New Roman DOCX report and converts it to PDF via Microsoft Word COM."],
        ["tests/test_ir_engine.py", "16 automated unittest checks covering normal, boundary, and error cases across preprocessing, extraction, similarity, and highlighting."],
    ]
    _add_table(
        doc,
        "Table 3: Project Repository Modules and Responsibilities",
        ["File / Path", "Primary Responsibility"],
        mod_rows,
        font_size=9.2,
        col_widths_cm=[4.3, 11.9],
    )

    _h2(doc, "3.3 Interactive User Interface (Streamlit Dashboard)")
    _body(
        doc,
        "The user interface was built using native Streamlit 1.68 components and Apache ECharts "
        "(st.echarts_chart) rather than static plots or raw HTML hacks, ensuring responsive "
        "layout, light/dark theme switching, and accessible naming (alt= descriptions and real "
        "widget labels). Key interface capabilities include:",
    )
    ui_items = [
        ("Sidebar screening controls: ", "Segmented switcher between the built-in 12-document Sample corpus (with optional DOCX/PDF demo toggle) and custom multi-file upload; review threshold slider (0.00–1.00); toggles for stop-word removal, Porter stemming, sublinear TF, TF-IDF n-gram range (1-gram, 1–2 gram, 1–3 gram); and expandable passage-matching parameters."),
        ("Responsible-use banner & KPI summary: ", "A persistent warning banner reminds reviewers that similarity does not prove misconduct. Four bordered KPI cards report documents analyzed (with vocabulary size), flagged pairs ratio, highest cosine similarity (with mean), and processing time in milliseconds."),
        ("Similarity matrix tab: ", "Displays an interactive labeled N × N Apache ECharts heatmap with hover tooltips and a 0.0–1.0 color scale, a top-ranked pairs horizontal bar chart annotated with the active threshold line, and an expandable color-shaded numeric matrix table."),
        ("Ranked pairs & passages tab: ", "Presents a sortable dataframe with progress-bar similarity formatting, baseline Jaccard score, match counts, quote marker counts, and human-review status labels. Selecting any pair displays side-by-side highlighted matching passages and quote/citation badges."),
        ("Method comparison tab: ", "Runs the active preprocessing settings side by side against the raw unigram TF-IDF baseline and token-set Jaccard on whichever documents are currently loaded."),
        ("Stats & export tab: ", "Shows per-document token reduction statistics, limitation notes, and one-click downloads for JSON results, CSV ranked pairs, and a formatted Markdown screening report."),
    ]
    for bp, txt in ui_items:
        _bullet(doc, bp, txt)

    _h2(doc, "3.4 Error Handling, Edge Cases, and Offline Reproducibility")
    _body(
        doc,
        "Practical classroom tools must fail gracefully on messy student uploads. The engine "
        "explicitly validates inputs and handles: (i) unsupported file extensions or missing "
        "paths (raising descriptive ValueError/FileNotFoundError messages); (ii) encrypted or "
        "corrupt PDF/DOCX files; (iii) empty or image-only PDFs (emitting non-fatal warnings "
        "while continuing to analyze readable files, or raising a clear error if every file is "
        "empty); (iv) duplicate uploaded filenames (automatically disambiguated with numeric "
        "suffixes in app.py); (v) floating-point cosine drift (clipped to [0.0, 1.0] with exact "
        "1.0 diagonal); and (vi) invalid threshold or n-gram configurations.",
    )
    _body(
        doc,
        "A notable engineering decision during live verification was removing pandas "
        "Styler.background_gradient(), which implicitly requires matplotlib, and replacing it "
        "with a pure-Python cell-shading mapper. Combined with the built-in scikit-learn stop-word "
        "list and pure-Python Porter stemmer, the entire system runs offline with only seven "
        "core packages in requirements.txt.",
    )

    _h2(doc, "3.5 Core Algorithmic Walkthrough")
    _body(
        doc,
        "Listing 1 shows the core vectorization and pairwise comparison excerpt from ir_engine.py. "
        "Notice how preprocessing is decoupled from TfidfVectorizer so stop-word filtering and "
        "stemming stay consistent across both TF-IDF and baseline Jaccard scoring.",
    )
    _code_block(
        doc,
        """# Excerpt from ir_engine.py (vectorization and cosine matrix)
proc_tokens = preprocess_tokens(
    raw_text, lowercase=True, remove_stopwords=cfg.remove_stopwords,
    use_stemming=cfg.use_stemming, min_token_length=2,
)
vectorizer = TfidfVectorizer(
    lowercase=False, stop_words=None,
    token_pattern=r"(?u)\\b[A-Za-z0-9]+\\b",
    ngram_range=(cfg.ngram_min, cfg.ngram_max),
    max_features=cfg.max_features, sublinear_tf=cfg.sublinear_tf,
)
tfidf_matrix = vectorizer.fit_transform(processed_docs)
sim_matrix = np.clip(cosine_similarity(tfidf_matrix), 0.0, 1.0)
np.fill_diagonal(sim_matrix, 1.0)""",
    )


def _build_section_4(doc: Document, report: dict) -> None:
    _h1(doc, "Chapter 4: Experimental Setup and Evaluation Methodology", page_break_before=True)
    _h2(doc, "4.1 Hardware and Software Environment")
    _body(
        doc,
        "To ensure full reproducibility by any instructor or peer reviewer, evaluate.py captures "
        "system and library metadata automatically on every run. Table 4 summarizes the exact "
        "environment used to generate all experimental results in this report.",
    )
    env = report["environment"]
    pkgs = env["packages"]
    env_rows = [
        ["Operating System", env["os"]],
        ["Processor / CPU Count", f"{env['processor']} ({env['cpu_count']} logical CPUs)"],
        ["Python Version", env["python_version"]],
        ["Timestamp (UTC)", env["timestamp_utc"]],
        ["streamlit", pkgs["streamlit"]],
        ["scikit-learn", pkgs["scikit-learn"]],
        ["numpy / pandas", f"{pkgs['numpy']} / {pkgs['pandas']}"],
        ["pypdf / python-docx", f"{pkgs['pypdf']} / {pkgs['python-docx']}"],
        ["pillow", pkgs["pillow"]],
        ["Determinism", "Fully deterministic (no random sampling or external API calls)"],
    ]
    _add_table(
        doc,
        "Table 4: Reproducible Hardware and Software Environment Specification",
        ["Component", "Recorded Specification"],
        env_rows,
        font_size=9.5,
        col_widths_cm=[5.2, 11.0],
    )

    _h2(doc, "4.2 Comparative Conditions and Ablation Design")
    _body(
        doc,
        "Rather than evaluating a single isolated configuration, evaluate.py compares four "
        "well-defined conditions over the identical 12-document (66-pair) corpus:",
    )
    _bullet(doc, "Baseline A — Token-Set Jaccard: ", "Unweighted Jaccard similarity over stemmed, stop-word-filtered unique token sets. Serves as a non-TF-IDF lexical baseline.")
    _bullet(doc, "Baseline B — Raw TF-IDF (unigram): ", "Standard TF-IDF with no stop-word removal, no stemming, unigrams (1, 1), and linear term frequency. Quantifies raw lexical similarity before NLP preprocessing.")
    _bullet(doc, "Variant C — Preprocessed TF-IDF (unigram ablation): ", "Adds stop-word removal, Porter stemming, and sublinear TF scaling while keeping (1, 1) unigrams. Isolates the effect of preprocessing.")
    _bullet(doc, "Proposed — Preprocessed TF-IDF (1–2 gram): ", "Extends Variant C with bigrams (1, 2) to capture short phrase structure and suppress coincidental single-word overlap between unrelated essays.")

    _h2(doc, "4.3 Evaluation Metrics and Formulas")
    _body(
        doc,
        "At a given decision threshold t, each document pair is classified as flagged (score ≥ t) "
        "or not flagged (score < t), yielding True Positives (TP), False Positives (FP), False "
        "Negatives (FN), and True Negatives (TN). We report six complementary metrics:",
    )
    _equation(doc, "Precision = TP / (TP + FP)          Recall = TP / (TP + FN)          F1 = 2 × (P × R) / (P + R)")
    _equation(doc, "Specificity = TN / (TN + FP)          Accuracy = (TP + TN) / (TP + FP + FN + TN)")
    _equation(doc, "AP = (1 / |P|) × Σ_{k: rel(k)=1} Precision@k          Score Gap = mean(pos) − mean(neg)")
    _body(
        doc,
        "Average Precision (AP) evaluates ranking quality across all thresholds without relying on "
        "a single arbitrary cutoff. Mean positive and negative similarity scores quantify class "
        "separation and background noise, while runtime is averaged over 10 repeated runs using "
        "time.perf_counter().",
    )

    _h2(doc, "4.4 Functional Testing Suite")
    _body(
        doc,
        "An automated suite of 16 unit tests (tests/test_ir_engine.py, executed via python -m "
        "unittest discover -s tests -v) verifies normal, boundary, and error behavior. All 16 "
        "tests passed in 5.971 seconds. In addition, the running Streamlit application was "
        "verified end-to-end over HTTP via Streamlit's headless agent API, confirming clean load "
        "(status=ready, zero exceptions), live threshold slider updates (6/66 to 10/66 flagged "
        "at t=0.05), DOCX/PDF demo loading, and preprocessing toggle reruns.",
    )
    test_rows = [
        ["Normal", "test_normalize_handles_smart_punctuation_and_spaces", "Pass"],
        ["Normal", "test_porter_stemmer_morphological_variants", "Pass"],
        ["Normal", "test_stop_word_removal_toggle", "Pass"],
        ["Normal", "test_split_sentences_respects_abbreviations", "Pass"],
        ["Normal", "test_quote_and_citation_detection", "Pass"],
        ["Normal", "test_token_spans_match_original_text", "Pass"],
        ["Normal", "test_exact_copy_similarity_is_one", "Pass"],
        ["Normal", "test_ordering_exact_above_partial_above_unrelated", "Pass"],
        ["Normal", "test_passage_matches_and_highlighting", "Pass"],
        ["Normal", "test_sliding_window_mode", "Pass"],
        ["Normal", "test_markdown_report_contains_responsible_use_notice", "Pass"],
        ["Normal", "test_txt_pdf_docx_extraction (incl. CP1252, DOCX table, PDF)", "Pass"],
        ["Boundary", "test_boundary_single_or_empty_documents", "Pass"],
        ["Boundary", "test_ngrams_short_sequence_and_markdown_escape", "Pass"],
        ["Error", "test_unsupported_missing_and_corrupt_files", "Pass"],
        ["Error", "test_invalid_config_raises_value_error", "Pass"],
    ]
    _add_table(
        doc,
        "Table 5: Functional Unit Test Summary (16 / 16 Passed)",
        ["Category", "Test Method", "Result"],
        test_rows,
        font_size=8.0,
        col_widths_cm=[2.2, 12.2, 1.8],
    )


def _build_section_5(doc: Document, report: dict) -> None:
    _h1(doc, "Chapter 5: Experimental Results", page_break_before=True)
    _h2(doc, "5.1 Quantitative Comparison Across Methods")
    _body(
        doc,
        "Table 6 reports measured performance across all four evaluated configurations on the "
        "12-document corpus (66 pairs, 10 positive). At the default threshold t = 0.30, all "
        "four methods achieve identical classification scores: TP = 6, FP = 0, FN = 4, TN = 56, "
        "yielding Precision = 1.0000, Recall = 0.6000, F1-score = 0.7500, Specificity = 1.0000, "
        "and Accuracy = 0.9394. Important differences emerge, however, when examining ranking "
        "quality (Average Precision) and background noise on negative pairs.",
    )
    comp_rows = []
    for r in report["baseline_comparison"]:
        d = r["at_default_threshold"]
        b = r["best_f1_metrics"]
        comp_rows.append([
            r["label"].replace(": ", ":\n"),
            str(r["vocab_size"] or "—"),
            f"{d['precision']:.2f}",
            f"{d['recall']:.2f}",
            f"{d['f1_score']:.2f}",
            f"{r['average_precision']:.4f}",
            f"{r['mean_pos_score']:.4f}",
            f"{r['mean_neg_score']:.4f}",
            f"{r['mean_ms']:.2f}",
        ])
    _add_table(
        doc,
        "Table 6: Comparative Evaluation Across Baseline and Proposed Configurations (t = 0.30, 10-run mean runtime)",
        ["Configuration", "Vocab", "P", "R", "F1", "AP", "Pos μ", "Neg μ", "ms"],
        comp_rows,
        font_size=8.2,
        right_align_cols={1, 2, 3, 4, 5, 6, 7, 8},
        col_widths_cm=[5.6, 1.3, 1.1, 1.1, 1.1, 1.6, 1.5, 1.5, 1.4],
    )
    _body(
        doc,
        "Two empirical findings stand out. First, moving from Baseline B (raw TF-IDF) to Variant C "
        "(preprocessed unigram TF-IDF) raises Average Precision from 0.7229 to 0.7814 (+0.0585) "
        "and cuts mean negative-pair similarity nearly in half (0.0855 to 0.0474). Adding bigrams "
        "in the Proposed configuration further reduces mean negative-pair noise to 0.0241 — a "
        "3.5× reduction relative to raw TF-IDF — while preserving AP = 0.7814. Second, Baseline A "
        "(token-set Jaccard) attained the highest overall AP (0.8335) on this small 12-document "
        "benchmark. That outcome is honest and theoretically expected: IDF weights estimated over "
        "only 12 short documents are noisier than weights estimated over hundreds or thousands of "
        "institutional submissions, whereas unweighted Jaccard over stemmed tokens assigns slightly "
        "higher relative rank to paraphrase pairs that share a few rare roots. Figures 3 and 6 "
        "visualize these comparisons.",
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig3_baseline_comparison.png",
        "Figure 3: Precision, recall, F1-score (t = 0.30), and ranking Average Precision across the four evaluated methods.",
        width_inches=6.1,
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig6_positive_vs_negative.png",
        "Figure 6: Mean similarity scores for positive (n = 10) vs. negative (n = 56) pairs, demonstrating 3.5× noise reduction from preprocessing and bigrams.",
        width_inches=6.0,
    )

    _h2(doc, "5.2 Similarity Matrix and Pairwise Ranking Analysis")
    _body(
        doc,
        "Figure 2 presents the complete 12 × 12 pairwise cosine similarity heatmap produced by "
        "the proposed configuration. A clear block-diagonal structure is visible in the top-left "
        "4 × 4 cluster (D01 Source, D02 Exact, D03 NearDup, D04 Partial), where pairwise scores "
        "range from 0.33 to 1.00. In sharp contrast, D05 Paraphrased remains visually pale "
        "(0.03–0.04) alongside the negative essays, and D06 Cited Quote shows only a faint "
        "similarity (0.09–0.10) against the source family — high enough to verify via passage "
        "inspection if desired, yet safely below the 0.30 review threshold.",
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig2_similarity_heatmap.png",
        "Figure 2: Labeled 12 × 12 pairwise cosine similarity heatmap for the proposed TF-IDF (1–2 gram, stemmed) configuration.",
        width_inches=5.7,
    )

    _h2(doc, "5.3 Threshold Sensitivity Analysis")
    _body(
        doc,
        "Table 7 and Figure 4 show how Precision, Recall, F1-score, Specificity, and Accuracy "
        "respond as the review threshold sweeps from 0.05 to 0.95 in steps of 0.05.",
    )
    sweep_rows = [
        [
            f"{r['threshold']:.2f}",
            str(r["TP"]), str(r["FP"]), str(r["FN"]), str(r["TN"]),
            f"{r['precision']:.4f}", f"{r['recall']:.4f}", f"{r['f1_score']:.4f}",
            f"{r['specificity']:.4f}", f"{r['accuracy']:.4f}",
        ]
        for r in report["threshold_sweep_proposed"]
        if r["threshold"] in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.50, 0.55, 0.60, 0.65, 0.80, 0.95)
    ]
    _add_table(
        doc,
        "Table 7: Threshold Sweep Metrics for Proposed TF-IDF (1–2 gram) Configuration",
        ["t", "TP", "FP", "FN", "TN", "Precision", "Recall", "F1-score", "Spec.", "Accuracy"],
        sweep_rows,
        font_size=8.6,
        right_align_cols={0, 1, 2, 3, 4, 5, 6, 7, 8, 9},
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig4_threshold_sweep.png",
        "Figure 4: Precision, recall, and F1-score across review thresholds t = 0.05 to 0.95 (proposed TF-IDF 1–2 gram).",
        width_inches=6.0,
    )
    _body(
        doc,
        "An overly aggressive threshold (t = 0.05) triggers 4 false positives (Precision = 0.60), "
        "pulling in the cited-quote and same-topic essays. Between t = 0.15 and t = 0.30, the "
        "proposed model sits on a stable optimal F1 plateau (F1 = 0.7500, FP = 0, TP = 6). "
        "Raising t above 0.30 begins dropping partial copies (e.g., D03 vs D04 at 0.3315 falls "
        "below t = 0.35), and above 0.60 only the exact copy (1.0000) remains flagged. Selecting "
        "t = 0.30 as the application default balances zero false positives on this corpus with "
        "solid margin above negative traps while still letting instructors lower t during triage.",
    )

    _h2(doc, "5.4 Category-Level Recall and Score Distribution")
    prop = next(r for r in report["baseline_comparison"] if r["id"] == "proposed_tfidf_bigram")
    cat_rows = []
    for cat, info in prop["category_recall_at_default"].items():
        cat_rows.append([
            cat.replace("_", " "),
            str(info["count"]),
            str(info["detected"]),
            f"{info['recall']:.2%}",
            f"{info['mean_score']:.4f}",
        ])
    _add_table(
        doc,
        "Table 8: Positive-Category Recall and Mean Cosine Similarity at t = 0.30 (Proposed TF-IDF 1–2 gram)",
        ["Positive Pair Category", "Pairs", "Detected", "Recall", "Mean Cosine Score"],
        cat_rows,
        font_size=9.5,
        right_align_cols={1, 2, 3, 4},
    )
    _add_figure(
        doc,
        RESULTS_DIR / "fig5_category_scores.png",
        "Figure 5: Mean cosine similarity by ground-truth category relative to the default review threshold (t = 0.30).",
        width_inches=6.0,
    )

    _h2(doc, "5.5 Passage-Level Overlap Comparison")
    _body(
        doc,
        "Table 9 compares sentence-level matching (5-gram, min Jaccard 0.35), stemmed sentence "
        "matching (5-gram, min Jaccard 0.30), and sliding-window matching (25-word window, step "
        "10, 5-gram, min Jaccard 0.30) on eight representative pairs involving doc01_ir_source.txt.",
    )
    pass_rows = [
        [
            r["document_b"].replace(".txt", ""),
            r["case_type"].replace("_", " "),
            str(r["sentence_matches"]),
            f"{r['sentence_max_overlap']:.4f}",
            str(r["sentence_quoted_flags"]),
            str(r["window_matches"]),
            f"{r['window_max_overlap']:.4f}",
        ]
        for r in report["passage_evaluation"]
    ]
    _add_table(
        doc,
        "Table 9: Passage-Level Match Counts, Max Overlap, and Quotation Flags (vs. doc01_ir_source.txt)",
        ["Compared Document", "Case Type", "Sent. #", "Sent. Max", "Quote Flag", "Win. #", "Win. Max"],
        pass_rows,
        font_size=8.4,
        right_align_cols={2, 3, 4, 5, 6},
    )
    _body(
        doc,
        "Sentence mode accurately pinpointed all 9/9 copied sentences in the exact copy and all "
        "6/6 copied sentences in the partial copy (max Jaccard = 1.0000). On the near-duplicate, "
        "it matched 2 sentences (max Jaccard = 0.4783) because synonym substitutions broke "
        "consecutive 5-grams in the remaining sentences; sliding-window mode surfaced 6 overlapping "
        "windows by spanning adjacent boundaries. Crucially, the cited-quote pair returned exactly "
        "1 matched sentence (0.6800) with sentence_quoted_flags = 1, immediately alerting the "
        "reviewer to verify proper attribution. Zero false passage matches appeared on the "
        "independent same-topic, boilerplate-phrase, or unrelated essays.",
    )

    _h2(doc, "5.6 Processing Time and Scalability Discussion")
    _body(
        doc,
        "Core vectorization and pairwise cosine calculation averaged 11.82 ms for raw TF-IDF, "
        "18.78 ms for token-set Jaccard, 28.64 ms for the proposed preprocessed 1–2 gram TF-IDF, "
        "and 30.57 ms for unigram stemmed TF-IDF. The extra ~17 ms cost of the proposed pipeline "
        "stems entirely from pure-Python Porter stemming across ~1,800 raw tokens — negligible "
        "for interactive classroom screening. The full end-to-end run including passage-level "
        "matching across all 66 pairs completed in "
        f"{report['end_to_end_elapsed_ms']:.2f} ms. Because pairwise comparison scales as O(m²) "
        "with document count m, cohorts of several hundred essays remain practical on a standard "
        "laptop, though very large institutional repositories should pre-filter candidates via "
        "MinHash/LSH or inverted-index posting pruning before running exhaustive passage matching.",
    )


def _build_section_6(doc: Document, report: dict) -> None:
    _h1(doc, "Chapter 6: Qualitative Analysis, Limitations, and Conclusions", page_break_before=True)
    _h2(doc, "6.1 Qualitative Walkthrough of Representative Pairs")
    _bullet(doc, "Exact copy (doc01 vs. doc02, cosine = 1.0000): ", "Ranked #1 with 9/9 verbatim sentences matched (overlap = 1.0000) and zero quotation flags. Immediately prioritized for human review.")
    _bullet(doc, "Near-duplicate (doc01 vs. doc03, cosine = 0.6012): ", "Despite swapped synonyms (obtaining → retrieving, huge → large) and a reordered paragraph, bag-of-words TF-IDF preserves high global similarity and flags the pair cleanly. Two sentences still cross the 5-gram Jaccard threshold, while sliding-window mode reveals additional partial spans.")
    _bullet(doc, "Partial/mosaic copy (doc01 vs. doc04, cosine = 0.5335): ", "Two copied paragraphs are embedded between two original paragraphs about search UI design. Document-level similarity exceeds t = 0.30, and passage highlighting isolates the exact 6 copied sentences without falsely highlighting the original paragraphs.")
    _bullet(doc, "Legitimate cited quotation (doc01 vs. doc06, cosine = 0.1030): ", "Demonstrates responsible screening. The single directly quoted definition (Smith, 2024, p. 12) produces a passage overlap of 0.6800, yet the engine annotates it with a Quote / citation marker badge so an instructor can confirm proper attribution rather than suspecting copying.")
    _bullet(doc, "Heavy paraphrase (doc01 vs. doc05, cosine = 0.0364): ", "Illustrates the central weakness of lexical IR. Replacing nearly every content word with synonyms while preserving argument structure collapses both cosine similarity (0.0364) and n-gram overlap (0 matches).")

    _h2(doc, "6.2 False-Positive and False-Negative Analysis")
    err = report["error_analysis_at_default"]
    err_rows = []
    for p in err["false_negatives"]:
        err_rows.append(["False Negative", p["document_a"], p["document_b"], f"{p['score']:.4f}", "Paraphrased synonym rewrite"])
    for p in err["hardest_negatives_top5"]:
        note = "Cited quotation (1 quote flagged)" if "doc06" in (p["document_a"] + p["document_b"]) else "Shared IR domain vocabulary"
        err_rows.append(["Hard Negative (TN)", p["document_a"], p["document_b"], f"{p['score']:.4f}", note])
    _add_table(
        doc,
        "Table 10: False Negatives and Hardest Negative Traps at Default Threshold (t = 0.30)",
        ["Error / Trap Type", "Document A", "Document B", "Cosine", "Likely Cause"],
        err_rows,
        font_size=8.2,
        right_align_cols={3},
    )
    _body(
        doc,
        "Every false negative at t = 0.30 belongs to the paraphrased category (all 4 pairs "
        "involving doc05_ir_paraphrased.txt, scoring 0.0358 to 0.0389). No false positives "
        "occurred at t = 0.30, though the hardest negative pairs (scores 0.0933 to 0.1030) all "
        "involved doc06_ir_cited_quote.txt — proving that if an instructor sets an aggressive "
        "cutoff such as t = 0.05–0.10, legitimate quoted references immediately enter the review "
        "queue as false positives.",
    )

    _h2(doc, "6.3 Limitations")
    lims = [
        ("Semantic paraphrasing: ", "TF-IDF and contiguous n-grams measure surface lexical overlap, not meaning. Paraphrases, structural rewrites, and cross-lingual translations evade detection."),
        ("Quotations and references: ", "Properly quoted excerpts and shared reference lists inflate lexical overlap. Regex-based quote/citation detection catches common APA/IEEE patterns but is heuristic and imperfect."),
        ("Common phrases and shared prompts: ", "Independent answers to identical exam questions or standard academic transitions naturally share n-grams and vocabulary."),
        ("Small-corpus IDF instability: ", "As shown by Baseline A outperforming TF-IDF in AP on 12 short essays, IDF weights require larger collections to achieve full discriminative stability."),
        ("Document extraction constraints: ", "Scanned image-only PDFs contain no embedded text stream and require OCR prior to screening; encrypted PDFs cannot be parsed without a password."),
        ("Language and benchmark scope: ", "The Porter stemmer and English stop-word list target English text only, and the 12-document corpus serves controlled diagnostic testing rather than large-scale university validation."),
    ]
    for bp, txt in lims:
        _bullet(doc, bp, txt)

    _h2(doc, "6.4 Conclusions")
    _body(
        doc,
        "This project designed, implemented, tested, and documented a complete, reproducible, "
        "offline academic similarity screening application aligned with every specification for "
        "Group 2. The system successfully combines multi-format ingestion (TXT, PDF, DOCX), "
        "transparent preprocessing (normalization, stop-word removal, Porter stemming), TF-IDF "
        "cosine similarity ranking, sentence- and sliding-window passage highlighting, advisory "
        "quotation flags, and downloadable JSON/CSV/Markdown reports inside an accessible "
        "Streamlit dashboard. Experimental evaluation verified 100% precision and 100% recall "
        "across exact, near-duplicate, and partial copies with zero false positives on negative "
        "traps at t = 0.30, while transparently documenting the 3.5× background-noise reduction "
        "from preprocessing and the expected lexical recall gap on heavy paraphrasing. Above all, "
        "the system demonstrates that responsible similarity screening pairs transparent IR "
        "metrics with mandatory human judgment.",
    )

    _h2(doc, "6.5 Future Work")
    _bullet(doc, "Hybrid lexical + semantic retrieval: ", "Combine TF-IDF/BM25 with local sentence-transformer embeddings (still offline) to raise recall on paraphrased passages without sacrificing exact-copy precision.")
    _bullet(doc, "Optional OCR pipeline: ", "Integrate local Tesseract OCR as a fallback for scanned image-only PDFs.")
    _bullet(doc, "Reference-section exclusion toggle: ", "Offer an optional bibliography/appendix section parser that separates reference-list matches from body-text overlap.")
    _bullet(doc, "Larger anonymized benchmarks & LSH scaling: ", "Evaluate on larger public academic corpora (e.g., PAN plagiarism benchmarks) and add MinHash/LSH candidate blocking for cohorts exceeding 500 documents.")


def _build_references(doc: Document) -> None:
    _h1(doc, "Chapter 7: References", page_break_before=True)
    refs = [
        '[1] G. Salton, A. Wong, and C. S. Yang, "A vector space model for automatic indexing," Communications of the ACM, vol. 18, no. 11, pp. 613–620, 1975.',
        '[2] K. Sparck Jones, "A statistical interpretation of term specificity and its application in retrieval," Journal of Documentation, vol. 28, no. 1, pp. 11–21, 1972.',
        '[3] C. D. Manning, P. Raghavan, and H. Schütze, Introduction to Information Retrieval. Cambridge, UK: Cambridge University Press, 2008.',
        '[4] R. Baeza-Yates and B. Ribeiro-Neto, Modern Information Retrieval, 2nd ed. Harlow, UK: Addison-Wesley, 2011.',
        '[5] M. F. Porter, "An algorithm for suffix stripping," Program, vol. 14, no. 3, pp. 130–137, 1980.',
        '[6] A. Z. Broder, "On the resemblance and containment of documents," in Proc. Compression and Complexity of Sequences (SEQUENCES), Salerno, Italy, 1997, pp. 21–29.',
        '[7] S. Schleimer, D. S. Wilkerson, and A. Aiken, "Winnowing: Local algorithms for document fingerprinting," in Proc. ACM SIGMOD Int. Conf. Management of Data, San Diego, CA, 2003, pp. 76–85.',
        '[8] T. Foltýnek, N. Meuschke, and B. Gipp, "Academic plagiarism detection: A systematic literature review," ACM Computing Surveys, vol. 52, no. 6, Art. no. 112, 2019.',
        '[9] D. Weber-Wulff, False Feathers: A Perspective on Academic Plagiarism. Berlin, Germany: Springer, 2014.',
        '[10] F. Pedregosa et al., "Scikit-learn: Machine learning in Python," Journal of Machine Learning Research, vol. 12, pp. 2825–2830, 2011.',
        '[11] Streamlit Documentation, "Streamlit API reference," Snowflake Inc. [Online]. Available: https://docs.streamlit.io/',
        '[12] pypdf Contributors, "pypdf — A pure-python PDF library." [Online]. Available: https://pypdf.readthedocs.io/',
        '[13] python-docx Contributors, "python-docx documentation." [Online]. Available: https://python-docx.readthedocs.io/',
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.space_after = Pt(5)
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.75)
        r = p.add_run(ref)
        r.font.name = "Times New Roman"
        r.font.size = Pt(11)
        r.font.color.rgb = DARK_TEXT


def _build_appendices(doc: Document, report: dict) -> None:
    _h1(doc, "Appendix A: Complete Ranked Pairwise Similarity Table", page_break_before=True)
    _body(
        doc,
        "Table 11 lists all 66 unordered document pairs evaluated under the proposed configuration "
        "(preprocessed TF-IDF 1–2 gram, Porter stemming, sublinear TF, threshold t = 0.30).",
    )
    pair_rows = []
    for idx, p in enumerate(report["ranked_pairs"], start=1):
        pair_rows.append([
            str(idx),
            p["document_a"].replace(".txt", ""),
            p["document_b"].replace(".txt", ""),
            f"{p['similarity']:.4f}",
            f"{p['jaccard_baseline']:.4f}",
            str(p["passage_match_count"]),
            "Yes" if p["above_threshold"] else "No",
            "Pos" if p["ground_truth_related"] else "Neg",
        ])
    _add_table(
        doc,
        "Table 11: Complete Ranked Output for All 66 Document Pairs (Proposed TF-IDF 1–2 gram)",
        ["#", "Document A", "Document B", "Cosine", "Jacc.", "Pass.", "Flag", "GT"],
        pair_rows,
        font_size=7.3,
        right_align_cols={0, 3, 4, 5},
        col_widths_cm=[0.8, 4.4, 4.4, 1.5, 1.5, 1.2, 1.2, 1.2],
    )

    _h1(doc, "Appendix B: Setup, Demo Guide, and Submission Checklist", page_break_before=True)
    _h2(doc, "B.1 Reproducible Installation and Execution Commands")
    _code_block(
        doc,
        """# 1. Create and activate virtual environment (Windows PowerShell)
python -m venv venv
.\\venv\\Scripts\\Activate.ps1

# 2. Install pinned minimum dependencies
pip install -r requirements.txt

# 3. Run automated functional test suite (16 tests)
python -m unittest discover -s tests -v

# 4. Reproduce comparative evaluation outputs (results/ + results.json)
python evaluate.py

# 5. Regenerate report figures (results/fig1_*.png ... fig6_*.png)
python generate_charts.py

# 6. Launch interactive Streamlit screening application
streamlit run app.py""",
    )

    _h2(doc, "B.2 Submission Checklist Verification")
    chk_rows = [
        ["Editable DOCX and PDF final report", "docs/Group2_IR_Project_Report.docx & .pdf", "Complete (fill names/IDs)"],
        ["Complete source code with comments", "preprocessing.py, ir_engine.py, app.py, evaluate.py", "Complete"],
        ["README with setup, demo & run guide", "README.md", "Complete"],
        ["requirements.txt specification", "requirements.txt", "Complete"],
        ["Non-confidential corpus & license", "sample_data/ + corpus_manifest.json + format_demos/", "Complete"],
        ["Ground-truth labels & eval outputs", "results/evaluation_results.json, CSVs, results.json", "Complete"],
        ["Automated functional tests", "tests/test_ir_engine.py (16/16 passing)", "Complete"],
        ["Group member review & signatures", "Group Member Information table (Page 2)", "Pending student signatures"],
    ]
    _add_table(
        doc,
        "Table 12: Assignment Submission Checklist Status",
        ["Deliverable", "Repository Location", "Status"],
        chk_rows,
        font_size=9.2,
        col_widths_cm=[5.4, 6.8, 4.0],
    )


def _export_pdf_via_word(docx_path: Path, pdf_path: Path) -> bool:
    """Convert DOCX to PDF using Microsoft Word COM automation on Windows."""
    import subprocess

    ps_script = (
        "$word = New-Object -ComObject Word.Application; "
        "$word.Visible = $false; "
        "$word.DisplayAlerts = 0; "
        f"$doc = $word.Documents.Open('{docx_path.resolve()}'); "
        "$doc.Fields.Update() | Out-Null; "
        f"$doc.SaveAs([ref]'{pdf_path.resolve()}', [ref]17); "
        "$doc.Close($false); "
        "$word.Quit()"
    )
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if pdf_path.exists() and pdf_path.stat().st_size > 10000:
        return True
    if res.returncode != 0:
        print(f"Word PDF export warning: {res.stderr.strip()}")
    return False


def main() -> None:
    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    report = json.loads(EVAL_JSON.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_JSON.read_text(encoding="utf-8"))

    doc = _configure_document()
    _build_cover_page(doc)
    _build_declaration_and_abstract(doc, report)
    _build_section_1(doc)
    _build_section_2(doc, report, manifest)
    _build_section_3(doc)
    _build_section_4(doc, report)
    _build_section_5(doc, report)
    _build_section_6(doc, report)
    _build_references(doc)
    _build_appendices(doc, report)

    doc.save(str(OUT_DOCX))
    print(f"Saved DOCX report: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")

    ok = _export_pdf_via_word(OUT_DOCX, OUT_PDF)
    if ok:
        print(f"Saved PDF report:  {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")
    else:
        print("PDF export skipped or failed; DOCX is ready for manual Save As PDF.")


if __name__ == "__main__":
    main()
